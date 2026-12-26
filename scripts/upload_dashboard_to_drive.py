"""Upload the generated analytics workbook to the existing AMFI Google Drive folder."""
import base64
import json
import os
import zipfile
from pathlib import Path

import requests

FILE_PATH = Path("output/dashboard_data.xlsx")
DRIVE_FILENAME = "dashboard_data.xlsx"


def main():
    endpoint = os.environ.get("AMFI_DRIVE_UPLOAD_URL", "").strip()
    token = os.environ.get("AMFI_DRIVE_UPLOAD_TOKEN", "").strip()

    if not endpoint or not token:
        raise SystemExit(
            "Google Drive upload cannot run: configure AMFI_DRIVE_UPLOAD_URL "
            "and AMFI_DRIVE_UPLOAD_TOKEN in GitHub Actions secrets."
        )
    if not FILE_PATH.is_file() or FILE_PATH.stat().st_size < 100:
        raise SystemExit("dashboard_data.xlsx is missing or unexpectedly small.")

    # An XLSX file is a ZIP package. Check its structure before sending it.
    if not zipfile.is_zipfile(FILE_PATH):
        raise SystemExit("dashboard_data.xlsx is not a valid Excel workbook.")
    with zipfile.ZipFile(FILE_PATH) as workbook:
        bad_member = workbook.testzip()
        if bad_member:
            raise SystemExit(f"Excel workbook integrity check failed: {bad_member}")

    raw = FILE_PATH.read_bytes()
    payload = {
        "action": "upload",
        "token": token,
        "filename": DRIVE_FILENAME,
        "contentBase64": base64.b64encode(raw).decode("ascii"),
    }

    response = requests.post(
        endpoint,
        data=json.dumps(payload),
        headers={"Content-Type": "application/json"},
        timeout=180,
    )
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError as exc:
        raise SystemExit(
            f"Apps Script returned an unreadable response: {response.text[:500]}"
        ) from exc

    if not result.get("ok"):
        raise SystemExit(
            f"Google Drive upload failed: {result.get('error', 'Unknown error')}"
        )
    if int(result.get("sizeBytes", -1)) != len(raw):
        raise SystemExit(
            f"Drive size verification failed: local={len(raw)}, "
            f"Drive={result.get('sizeBytes')}"
        )

    print("Google Drive analytics workbook upload successful.")
    print(f"Drive file ID: {result.get('fileId')}")
    print(f"Uploaded file: {DRIVE_FILENAME}")
    print(f"Uploaded size: {len(raw):,} bytes")


if __name__ == "__main__":
    main()
