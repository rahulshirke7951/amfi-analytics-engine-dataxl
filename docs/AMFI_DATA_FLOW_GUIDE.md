# AMFI Data Flow — Operating Guidance

Last reviewed: 27 December 2026

This note documents the current production flow. It is a guide to the system as it operates today, not a proposal to automate historical data maintenance.

## 1. Current end-to-end workflow

```mermaid
flowchart TD
    A["AMFI daily NAV feed"] --> B["Daily NAV pipeline"]
    B --> C["Update mf.db"]
    C --> D["Apps Script: upload with token"]
    D --> E["Google Drive: mf.db"]

    F["Google Drive: historic.db"] --> H["Analytics integration"]
    G["Google Drive: amfi2026.db"] --> H
    E --> H
    H --> I["Combined dashboard_data.xlsx"]
    I --> J["Apps Script: upload with token"]
    J --> K["Google Drive: dashboard_data.xlsx"]

    K --> L["Ranking engine: download with token"]
    L --> M["Hybrid / Equity / Other"]
    M --> N["Apps Script: upload_ranking"]
    N --> O["Google Drive: three ranking workbooks"]

    P["AMFI historical report"] --> Q["Manual historical NAV fetch workflow"]
    Q --> R["CSV / Excel GitHub artifacts"]
```

## 2. Apps Script file-sharing mechanism

Apps Script is deployed as a Google Web App and runs as the deploying Google account. GitHub Actions calls its URL with an action name, a filename and (for protected operations) a shared token.

- GitHub Actions stores the secret as `AMFI_DRIVE_UPLOAD_TOKEN`.
- Apps Script stores the expected value as the Script Property `AMFI_UPLOAD_TOKEN`.
- These values must match. The token authorizes file-transfer requests; it is not an AMFI data-source credential.
- Apps Script uses configured Google Drive folders and stored file IDs to create or update the managed files.
- Python checks the response and validates downloaded database integrity or uploaded file size where implemented.

Current operations used by the workflows:

| Action | Purpose |
|---|---|
| `upload` | Upload the daily `mf.db` or analytics `dashboard_data.xlsx` |
| `download` | Download the daily `mf.db` for analytics |
| `download_dashboard` | Download the analytics workbook for downstream use, where configured |
| `upload_ranking` | Publish Hybrid, Equity and Other ranking workbooks |

Do not put token values in source code, logs, documentation or committed configuration files. Rotate the GitHub secret and Apps Script property together if the token is changed.

## 3. Where the data comes from

### Daily NAV database

The daily pipeline obtains current NAV data directly from AMFI, updates `mf.db`, and sends that database to Google Drive through Apps Script. The analytics workflow downloads this daily database through the token-protected `download` action and checks SQLite integrity and required columns.

### Historical and current-year databases

`historic.db` and `amfi2026.db` are maintained as source files in Google Drive. The analytics workflow downloads them directly using the Drive URLs in `config.json` when its local cache needs refreshing.

**Historical database maintenance remains manual by design.** This project does not automatically backfill historical NAV into these databases. When a historical source file is intentionally updated in Drive, the analytics workflow will pick up the new copy at its next weekly cache refresh, or after the cache version is deliberately changed.

### Separate historical NAV export

The manual workflow `Fetch Multiple Scheme NAV` calls AMFI's historical report directly for a selected date range and scheme group/codes. It exports CSV and Excel files as GitHub Actions artifacts (30-day retention). This export is separate from the main SQLite databases and does not automatically merge records into `historic.db` or `amfi2026.db`.

## 4. Analytics integration

The analytics workflow combines these three SQLite inputs:

1. `historic.db`
2. `amfi2026.db`
3. `mf.db` (downloaded fresh for each run)

It deduplicates scheme/date records with daily data taking precedence, builds `output/dashboard_data.xlsx`, validates the output, uploads the workbook to Drive through Apps Script, and retains a short-lived GitHub artifact for troubleshooting.

The historical and current-year source databases are cached for one ISO week. On the first workflow run in a new week, the cache key changes and the source files are downloaded again from their configured Drive URLs. During the rest of that week, the cached copies are reused. The daily `mf.db` is always downloaded fresh.

## 5. Ranking output publishing

The ranking workflow uses the analytics workbook as its input, generates three workbooks (Hybrid, Equity and Other), and publishes them to the configured Google Drive output folder through Apps Script using `upload_ranking`. GitHub Actions artifacts are retained as a fallback/troubleshooting copy.

## 6. Operational checks and recovery

- If an upload or download fails with an authentication error, compare the GitHub Actions secret and Apps Script token property. Do not expose either value.
- If a database download fails, check the Drive file URL/ID and file access, then rerun the workflow.
- If the analytics output is unexpectedly stale after a deliberate manual update to `historic.db` or `amfi2026.db`, wait for the next weekly cache refresh or bump `CACHE_VERSION` in `.github/workflows/analytics.yml` to force a fresh cache generation.
- Confirm the workflow log reports the expected database files and that `dashboard_data.xlsx` is uploaded successfully.
- For SQLite issues, the daily downloader runs `PRAGMA integrity_check` and checks the required `nav_history` columns before accepting `mf.db`.

## 7. Deliberate scope

Keep historical AMFI source-file maintenance manual. Do not add automatic historical backfills or token-based historical database transfers unless that is explicitly agreed as a later phase. The current token mechanism is for controlled file sharing between GitHub Actions and Google Drive.
