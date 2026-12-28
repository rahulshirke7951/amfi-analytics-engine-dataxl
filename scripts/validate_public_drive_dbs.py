"""Validate the three public Google Drive NAV databases without modifying them."""
from __future__ import annotations

import sqlite3
from pathlib import Path
import sys

import gdown
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from risk_consistency import build_risk_consistency  # noqa: E402

FOLDER_URL = "https://drive.google.com/drive/folders/1Kz4nYfFFMxIhOqIir8uaUlxSfSnZ6ju3?usp=drive_link"
EXPECTED = ["mf.db", "historic.db", "amfi2026.db"]
OUT = ROOT / "output"
DOWNLOAD = ROOT / "validation_download"


def locate_databases() -> dict[str, Path]:
    DOWNLOAD.mkdir(parents=True, exist_ok=True)
    result = gdown.download_folder(
        url=FOLDER_URL,
        output=str(DOWNLOAD),
        quiet=False,
        use_cookies=False,
        remaining_ok=True,
    )
    if result is None:
        raise RuntimeError("Google Drive folder download returned no files. Check link access and folder listing limits.")
    found = {}
    for path in DOWNLOAD.rglob("*.db"):
        if path.name in EXPECTED:
            found[path.name] = path
    missing = [name for name in EXPECTED if name not in found]
    if missing:
        present = sorted(p.name for p in DOWNLOAD.rglob("*") if p.is_file())
        raise FileNotFoundError(f"Missing database file(s): {missing}. Files downloaded: {present}")
    return found


def inspect_database(name: str, path: Path) -> tuple[dict, pd.DataFrame]:
    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "nav_history" not in tables:
            raise RuntimeError(f"{name}: required table nav_history not found; tables={sorted(tables)}")
        columns = {r[1] for r in conn.execute("PRAGMA table_info(nav_history)")}
        required = {"scheme_code", "nav_value", "nav_date"}
        if not required.issubset(columns):
            raise RuntimeError(f"{name}: nav_history missing columns {sorted(required - columns)}")
        count, min_date, max_date = conn.execute(
            "SELECT COUNT(*), MIN(nav_date), MAX(nav_date) FROM nav_history"
        ).fetchone()
        data = pd.read_sql_query(
            "SELECT scheme_code, nav_value, nav_date FROM nav_history", conn
        )
    info = {
        "database": name,
        "file_size_mb": round(path.stat().st_size / (1024 * 1024), 2),
        "integrity_check": integrity,
        "nav_rows": int(count),
        "scheme_count": int(data["scheme_code"].nunique()),
        "min_nav_date": min_date,
        "max_nav_date": max_date,
        "invalid_nav_rows": int((pd.to_numeric(data["nav_value"], errors="coerce").isna() |
                                 (pd.to_numeric(data["nav_value"], errors="coerce") <= 0) |
                                 pd.to_datetime(data["nav_date"], errors="coerce").isna()).sum()),
    }
    data["source"] = name
    return info, data


def main() -> None:
    databases = locate_databases()
    infos, frames = [], []
    priority = {"mf.db": 1, "amfi2026.db": 2, "historic.db": 3}
    for name in EXPECTED:
        info, frame = inspect_database(name, databases[name])
        if info["integrity_check"] != "ok":
            raise RuntimeError(f"{name}: SQLite integrity check failed: {info['integrity_check']}")
        infos.append(info)
        frames.append(frame)

    combined = pd.concat(frames, ignore_index=True)
    combined["nav_date"] = pd.to_datetime(combined["nav_date"], errors="coerce")
    combined["nav_value"] = pd.to_numeric(combined["nav_value"], errors="coerce")
    combined["priority"] = combined["source"].map(priority)
    # Match the production builder's source precedence: daily, then AMFI, then historic.
    combined = (combined.sort_values(["scheme_code", "nav_date", "priority"])
                .drop_duplicates(["scheme_code", "nav_date"], keep="first"))
    observations = combined[["scheme_code", "nav_date", "nav_value"]].copy()
    risk = build_risk_consistency(observations)

    OUT.mkdir(exist_ok=True)
    report = OUT / "risk_validation.xlsx"
    with pd.ExcelWriter(report, engine="xlsxwriter") as writer:
        pd.DataFrame(infos).to_excel(writer, sheet_name="Database_Checks", index=False)
        risk.to_excel(writer, sheet_name="Risk_Consistency", index=False)
        pd.DataFrame([{
            "source_rows_after_priority_dedup": len(observations),
            "schemes_assessed": int(risk["scheme_code"].nunique()) if not risk.empty else 0,
            "risk_status_ok": int((risk["risk_metric_status"] == "OK").sum()) if not risk.empty else 0,
            "partial_history": int((risk["risk_metric_status"] == "Partial history").sum()) if not risk.empty else 0,
            "insufficient_history": int((risk["risk_metric_status"] == "Insufficient history").sum()) if not risk.empty else 0,
            "data_quality_issues": int((risk["risk_metric_status"] == "Data quality issue").sum()) if not risk.empty else 0,
            "overall_nav_date_min": observations["nav_date"].min(),
            "overall_nav_date_max": observations["nav_date"].max(),
        }]).to_excel(writer, sheet_name="Summary", index=False)
    print(f"VALIDATION_REPORT={report}")
    print(pd.DataFrame(infos).to_string(index=False))
    print("Risk status counts:")
    print(risk["risk_metric_status"].value_counts(dropna=False).to_string())


if __name__ == "__main__":
    main()
