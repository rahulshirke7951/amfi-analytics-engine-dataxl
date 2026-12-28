# AMFI Google Drive file service

This Apps Script Web App provides authenticated access to the two AMFI files used by the data pipeline and personal dashboard:

- `mf.db` — current-month NAV database.
- `dashboard_data.xlsx` — integrated analytics workbook.

## Deployment

Use the existing Apps Script project and Web App URL. Do not create a second deployment.

1. Review `Code.gs` in this branch.
2. In the existing Apps Script project, replace the complete contents of `Code.gs` with this version.
3. Keep the existing Script Properties:
   - `AMFI_FOLDER_ID`
   - `AMFI_UPLOAD_TOKEN`
4. Save, then run `testDriveAccess` once and approve any requested Google permissions.
5. Open **Deploy → Manage deployments**, edit the existing Web App, choose **New version**, and deploy.
6. Keep **Execute as: Me** and the existing access setting. Keep the same Web App URL.

The script automatically creates and remembers these file IDs as needed:

- `AMFI_DAILY_DB_FILE_ID`
- `AMFI_DASHBOARD_XLSX_FILE_ID`

No token or file ID should be committed to GitHub or pasted into chat.

## Request format

Send a POST request with JSON.

### Upload

```json
{
  "action": "upload",
  "token": "YOUR_PRIVATE_TOKEN",
  "filename": "dashboard_data.xlsx",
  "contentBase64": "BASE64_FILE_CONTENT"
}
```

The same action supports `mf.db`.

### Download

```json
{
  "action": "download",
  "token": "YOUR_PRIVATE_TOKEN",
  "filename": "dashboard_data.xlsx"
}
```

The same action supports `mf.db`.

Successful downloads return `ok`, `filename`, `fileId`, `sizeBytes`, and `contentBase64`. Uploads return `ok`, `filename`, `fileId`, and `sizeBytes`.

## Safety and validation

- Only the two explicitly listed filenames are accepted.
- Every request requires the existing shared token.
- Each file has its own Script Property for its Drive file ID.
- Upload replaces the existing file's binary contents and preserves its Drive file ID.
- The script verifies the final Drive filename and byte size.
- The dashboard application must independently validate the returned byte count and XLSX package before reading it.

## Important

This branch is a proposed code update only. It does not change the deployed Apps Script or production workflows. Review and deploy it only after the dashboard branch has been tested.
