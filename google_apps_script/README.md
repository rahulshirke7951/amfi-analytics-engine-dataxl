# AMFI Daily Database Google Drive Upload

This Apps Script endpoint receives the daily SQLite database from GitHub Actions and stores it in the AMFI database folder as `mf.db`.

## Update the existing Google setup

The Apps Script project and Web App were already created. Do not create another project.

1. Open the existing **AMFI Daily DB Upload** project.
2. Replace the complete contents of `Code.gs` with the latest version in this folder:
   https://github.com/rahulshirke7951/amfi-analytics-engine-dataxl/blob/main/google_apps_script/Code.gs
3. Keep the existing Script Properties unchanged:
   - `AMFI_FOLDER_ID` = `1Kz4nYfFFMxIhOqIir8uaUlxSfSnZ6ju3`
   - `AMFI_UPLOAD_TOKEN` = your existing private token
4. Save the script. Run `testDriveAccess` once from the editor and approve any new Google permissions. A successful run should log both the folder name and Drive API access verification.
5. Open **Deploy → Manage deployments**, edit the existing Web App deployment, select **New version**, and deploy. Keep:
   - Execute as: **Me**
   - Who has access: **Anyone**
6. Keep the same Web App URL. The script automatically creates and remembers the Drive file ID on its first successful upload. Later uploads update that same file, so its ID remains stable.

## GitHub Actions secrets

In the `rahulshirke7951/amfi-daily-api` repository, keep these existing Actions repository secrets:

- `AMFI_DRIVE_UPLOAD_URL` = the existing Web App URL
- `AMFI_DRIVE_UPLOAD_TOKEN` = the same private token already stored in Apps Script

In the `rahulshirke7951/amfi-analytics-engine-dataxl` repository, add this Actions repository secret:

- `AMFI_DRIVE_UPLOAD_TOKEN` = the same private token already stored in Apps Script

The analytics repository already has the Web App URL in `config.json`; the token must remain a GitHub secret. Do not paste the token into chat or commit it to GitHub files.

## How the upload works

The daily pipeline sends the SQLite file as Base64 in an authenticated request. Apps Script verifies the token, writes the database to Drive, and checks the final file size. It returns the stable Drive file ID and uploaded size.

The analytics engine uses the same Web App URL with an authenticated `action: download` request. Apps Script verifies the same token before returning the private `mf.db` content. The analytics downloader checks the response size, SQLite integrity, and required table columns before using the file.

The endpoint updates only `mf.db`. It does not modify `historic.db` or `amfi2026.db`.

## Important

- The daily GitHub Release is retained temporarily as a rollback copy while Drive upload and analytics-engine reading are tested.
- Before upload, the pipeline trims `mf.db` to the current calendar month in India.
- Do not remove the GitHub Release backup until the analytics engine has successfully read the Drive database and several scheduled runs have succeeded.
- If the upload token is exposed, replace it in both Apps Script Script Properties and GitHub Actions secrets.
