#!/usr/bin/env python3
"""Download historical AMFI NAV for a selected list of schemes.

Default request:
    01-Jan-2025 through 20-Dec-2026
    Scheme codes from the ELSS section of watchlist.json

Outputs:
    output/multiple_scheme_nav_2025-01-01_2026-12-20.xlsx
    output/multiple_scheme_nav_2025-01-01_2026-12-20.csv

AMFI's historical report returns records for all schemes. This script downloads
date chunks and filters the requested scheme codes locally, avoiding one
request per scheme.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"
DEFAULT_START_DATE = date(2025, 1, 1)
DEFAULT_END_DATE = date(2026, 12, 20)
DEFAULT_SCHEME_CODES = [
    "105628", "107745", "112323", "111569",
    "111710", "150156", "111722", "104772",
    "151076", "104636", "135784", "100480",
]
CHUNK_DAYS = 89
REQUEST_PAUSE_SECONDS = 1.0
OUTPUT_DIR = Path("output")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("multi_scheme_nav")


def get_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; AMFI-NAV-Downloader/1.0)"})
    return session


def generate_chunks(start_date: date, end_date: date) -> Iterable[tuple[date, date]]:
    current = start_date
    while current <= end_date:
        chunk_end = min(current + timedelta(days=CHUNK_DAYS - 1), end_date)
        yield current, chunk_end
        current = chunk_end + timedelta(days=1)


def load_scheme_codes(args: argparse.Namespace) -> list[str]:
    if args.scheme_codes:
        codes = args.scheme_codes
    else:
        watchlist_path = Path(args.watchlist)
        if watchlist_path.exists():
            with watchlist_path.open("r", encoding="utf-8") as handle:
                watchlist = json.load(handle)
            codes = watchlist.get(args.watchlist_group, {}).get("scheme_codes", [])
            if not codes:
                raise ValueError(
                    f"No scheme codes found for watchlist group '{args.watchlist_group}' "
                    f"in {watchlist_path}"
                )
        else:
            log.warning("watchlist.json not found; using the built-in 12 scheme codes.")
            codes = DEFAULT_SCHEME_CODES

    # Keep codes as strings (including any leading zeroes) and preserve order.
    return list(dict.fromkeys(str(code).strip() for code in codes if str(code).strip()))


def parse_amfi_response(text: str, requested_codes: set[str]) -> tuple[list[dict], dict]:
    records: list[dict] = []
    stats = {
        "lines": 0,
        "invalid_structure": 0,
        "invalid_scheme_code": 0,
        "invalid_nav": 0,
        "invalid_date": 0,
    }

    for line in text.splitlines():
        stats["lines"] += 1
        line = line.strip()
        if not line:
            continue

        fields = [field.strip() for field in line.split(";")]

        # Current AMFI layout:
        # 0=scheme code, 1/2=ISIN, 3=scheme name, 4=plan,
        # 5=option, 6=NAV, 7=NAV date.
        if len(fields) < 8:
            stats["invalid_structure"] += 1
            continue

        scheme_code = fields[0]
        if not scheme_code.isdigit():
            stats["invalid_scheme_code"] += 1
            continue
        if scheme_code not in requested_codes:
            continue

        try:
            nav_value = float(fields[6].replace(",", ""))
        except (TypeError, ValueError):
            stats["invalid_nav"] += 1
            continue

        try:
            nav_date = datetime.strptime(fields[7], "%d-%b-%Y").date()
        except ValueError:
            stats["invalid_date"] += 1
            continue

        records.append({
            "scheme_code": scheme_code,
            "scheme_name": fields[3],
            "nav_date": nav_date,
            "nav_value": nav_value,
        })

    return records, stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch historical NAV for multiple AMFI scheme codes."
    )
    parser.add_argument("--start-date", default=DEFAULT_START_DATE.isoformat(),
                        help="Start date in YYYY-MM-DD format.")
    parser.add_argument("--end-date", default=DEFAULT_END_DATE.isoformat(),
                        help="End date in YYYY-MM-DD format.")
    parser.add_argument("--scheme-codes", nargs="+",
                        help="Scheme codes. If omitted, use watchlist.json.")
    parser.add_argument("--watchlist", default="watchlist.json",
                        help="Watchlist JSON path (default: watchlist.json).")
    parser.add_argument("--watchlist-group", default="ELSS",
                        help="Watchlist group to use (default: ELSS).")
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR),
                        help="Output directory (default: output).")
    parser.add_argument("--chunk-days", type=int, default=CHUNK_DAYS,
                        help="Maximum days per AMFI request (default: 89).")
    return parser.parse_args()


def main() -> None:
    run_started = time.perf_counter()
    args = parse_args()
    start_date = date.fromisoformat(args.start_date)
    end_date = date.fromisoformat(args.end_date)
    if start_date > end_date:
        raise ValueError("Start date must be on or before end date.")
    if args.chunk_days < 1:
        raise ValueError("--chunk-days must be at least 1.")

    scheme_codes = load_scheme_codes(args)
    if not scheme_codes:
        raise ValueError("At least one scheme code is required.")

    requested_codes = set(scheme_codes)
    chunks = list(generate_chunks(start_date, end_date)) if args.chunk_days == CHUNK_DAYS else []
    if args.chunk_days != CHUNK_DAYS:
        chunks = []
        current = start_date
        while current <= end_date:
            chunk_end = min(current + timedelta(days=args.chunk_days - 1), end_date)
            chunks.append((current, chunk_end))
            current = chunk_end + timedelta(days=1)

    log.info("Requested schemes: %s", len(scheme_codes))
    log.info("Date range: %s to %s", start_date, end_date)
    log.info("AMFI request chunks: %s", len(chunks))

    session = get_session()
    all_records: list[dict] = []
    total_stats = {
        "lines": 0,
        "invalid_structure": 0,
        "invalid_scheme_code": 0,
        "invalid_nav": 0,
        "invalid_date": 0,
    }

    for index, (chunk_start, chunk_end) in enumerate(chunks, start=1):
        params = {
            "frmdt": chunk_start.strftime("%d-%b-%Y"),
            "todt": chunk_end.strftime("%d-%b-%Y"),
        }
        log.info("Downloading chunk %s/%s: %s to %s",
                 index, len(chunks), chunk_start, chunk_end)
        request_started = time.perf_counter()
        response = session.get(BASE_URL, params=params, timeout=90)
        request_seconds = time.perf_counter() - request_started
        response.raise_for_status()

        log.info(
            "Chunk %s/%s HTTP completed in %.2f sec | status=%s | response=%.2f MB",
            index, len(chunks), request_seconds, response.status_code,
            len(response.content) / (1024 * 1024),
        )

        if len(response.content) < 20:
            raise RuntimeError(
                f"AMFI returned an unexpectedly short response for "
                f"{chunk_start} to {chunk_end}."
            )

        parse_started = time.perf_counter()
        records, stats = parse_amfi_response(response.text, requested_codes)
        parse_seconds = time.perf_counter() - parse_started
        all_records.extend(records)
        log.info(
            "Chunk %s/%s parsed in %.2f sec | matched=%s | lines=%s",
            index, len(chunks), parse_seconds, len(records), stats["lines"],
        )
        for key, value in stats.items():
            total_stats[key] += value

        log.info("Matched NAV rows in this chunk: %s", len(records))
        if index < len(chunks):
            time.sleep(REQUEST_PAUSE_SECONDS)

    columns = ["scheme_code", "scheme_name", "nav_date", "nav_value"]
    df = pd.DataFrame(all_records, columns=columns)

    if not df.empty:
        df = df[
            (df["nav_date"] >= start_date) &
            (df["nav_date"] <= end_date)
        ].copy()
        df = (
            df.sort_values(["scheme_code", "nav_date"])
              .drop_duplicates(["scheme_code", "nav_date"], keep="last")
              .reset_index(drop=True)
        )
        df["nav_date"] = pd.to_datetime(df["nav_date"]).dt.strftime("%Y-%m-%d")

    found_codes = set(df["scheme_code"].unique()) if not df.empty else set()
    missing_codes = [code for code in scheme_codes if code not in found_codes]

    summary_rows = []
    for code in scheme_codes:
        scheme_df = df[df["scheme_code"] == code] if not df.empty else df
        summary_rows.append({
            "scheme_code": code,
            "scheme_name": scheme_df["scheme_name"].iloc[0] if not scheme_df.empty else None,
            "records": len(scheme_df),
            "first_nav_date": scheme_df["nav_date"].min() if not scheme_df.empty else None,
            "last_nav_date": scheme_df["nav_date"].max() if not scheme_df.empty else None,
            "status": "Downloaded" if not scheme_df.empty else "No records returned",
        })
    summary_df = pd.DataFrame(summary_rows)
    missing_df = pd.DataFrame({"scheme_code": missing_codes})

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"multiple_scheme_nav_{start_date.isoformat()}_{end_date.isoformat()}"
    csv_path = output_dir / f"{stem}.csv"
    excel_path = output_dir / f"{stem}.xlsx"

    export_started = time.perf_counter()
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(excel_path, engine="xlsxwriter") as writer:
        df.to_excel(writer, sheet_name="NAV_History", index=False)
        summary_df.to_excel(writer, sheet_name="Scheme_Summary", index=False)
        missing_df.to_excel(writer, sheet_name="Missing_Schemes", index=False)
    export_seconds = time.perf_counter() - export_started

    log.info("CSV/Excel export completed in %.2f sec", export_seconds)
    log.info("Completed. NAV rows: %s", len(df))
    log.info("Schemes with data: %s/%s", len(found_codes), len(scheme_codes))
    log.info("Missing schemes: %s", ", ".join(missing_codes) if missing_codes else "None")
    log.info("Parse statistics: %s", total_stats)
    log.info("Excel output: %s", excel_path)
    log.info("CSV output: %s", csv_path)
    log.info("Total script runtime: %.2f sec (%.2f min)",
             time.perf_counter() - run_started,
             (time.perf_counter() - run_started) / 60)


if __name__ == "__main__":
    main()
