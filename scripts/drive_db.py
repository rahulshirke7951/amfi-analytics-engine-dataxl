"""Securely download the private daily AMFI SQLite database from Apps Script."""
import base64
import os
import sqlite3
from pathlib import Path

import requests


def download_daily_db(download_url: str, destination: str = "mf.db") -> None:
    token = os.environ.get("AMFI_DRIVE_UPLOAD_TOKEN", "").strip()
    if not download_url:
        raise RuntimeError("Daily database download URL is missing from config.json.")
    if not token:
        raise RuntimeError(
            "Missing AMFI_DRIVE_UPLOAD_TOKEN secret. Add it to the analytics repository Actions secrets."
        )

    response = requests.post(
        download_url,
        json={"action": "download", "token": token, "filename": "mf.db"},
        timeout=(30, 180),
    )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Apps Script returned an unreadable response.") from exc

    if not payload.get("ok"):
        raise RuntimeError("Google Drive download failed: " + str(payload.get("error", "Unknown error")))
    if payload.get("filename") != "mf.db" or not payload.get("contentBase64"):
        raise RuntimeError("Google Drive response did not contain the expected mf.db file.")

    try:
        database_bytes = base64.b64decode(payload["contentBase64"], validate=True)
    except Exception as exc:
        raise RuntimeError("Downloaded database content is not valid Base64.") from exc

    expected_size = int(payload.get("sizeBytes", -1))
    if expected_size != len(database_bytes) or len(database_bytes) < 100:
        raise RuntimeError(
            f"Downloaded database size check failed (reported {expected_size}, received {len(database_bytes)} bytes)."
        )

    target = Path(destination)
    temporary = target.with_suffix(target.suffix + ".download")
    temporary.write_bytes(database_bytes)
    try:
        with sqlite3.connect(str(temporary)) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"SQLite integrity check failed: {integrity}")
            columns = {row[1] for row in conn.execute("PRAGMA table_info(nav_history)")}
            required = {"scheme_code", "nav_value", "nav_date"}
            if not required.issubset(columns):
                raise RuntimeError("Downloaded mf.db is missing required nav_history columns.")
        temporary.replace(target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    print(f"Daily mf.db downloaded and verified: {len(database_bytes):,} bytes (Drive file ID: {payload.get('fileId', 'not supplied')}).")
