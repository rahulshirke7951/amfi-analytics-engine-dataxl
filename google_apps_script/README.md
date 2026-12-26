# AMFI Daily Database Google Drive Upload

This Apps Script endpoint accepts a database upload from the AMFI scheduled pipeline and stores it in the shared AMFI database folder as `mf.db`.

## One-time Google setup

1. Open [Google Apps Script](https://script.google.com/) and create a new project named **AMFI Daily DB Upload**.
2. Copy the complete contents of `Code.gs` from this folder into the Apps Script editor, replacing the starter code.
3. Open **Project Settings → Script Properties** and add:
   - `AMFI_FOLDER_ID` = `1Kz4nYfFFMxIhOqIir8uaUlxSfSnZ6ju3`
   - `AMFI_UPLOAD_TOKEN` = a long, random secret that you generate. Do not share it in chat or commit it to GitHub.
4. Save the project. Run `testDriveAccess` once from the editor and approve the Google Drive permission request.
5. Choose **Deploy → New deployment → Web app**:
   - Execute as: **Me**
   - Who has access: **Anyone**
6. Deploy and copy the Web App URL. If Google asks for authorization, complete it.
7. In the GitHub repository that runs the daily database builder, add these Actions repository secrets:
   - `AMFI_DRIVE_UPLOAD_URL` = the Web App URL
   - `AMFI_DRIVE_UPLOAD_TOKEN` = the same token as the Apps Script property

## Upload contract

Send an HTTP POST with JSON fields:

```json
{
  "action": "upload",
  "token": "<secret>",
  "filename": "mf.db",
  "contentBase64": "<base64-encoded SQLite database>"
}
```

The endpoint creates the new `mf.db` first, verifies the uploaded byte size, and only then moves older same-name copies to Drive trash. It does not modify `historic.db` or `amfi2026.db`.

## Important

- Do not enable the production daily schedule until the pipeline has passed a manual upload and the engine has successfully read the resulting database.
- The endpoint checks authentication and file size, but the Python pipeline must validate the SQLite database before upload.
- Keep the upload token private. If it is exposed, replace it in Script Properties and GitHub Actions secrets.
