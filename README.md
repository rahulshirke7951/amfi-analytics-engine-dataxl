# AMFI Analytics Engine

## Download historical NAV for multiple schemes

The repository includes `scripts/fetch_multiple_scheme_nav.py` to download NAV history for multiple AMFI scheme codes in one run.

### Default run (ELSS watchlist)

From the repository root:

```bash
pip install -r requirements.txt
python scripts/fetch_multiple_scheme_nav.py
```

By default, the script reads scheme codes from the `ELSS` group in `watchlist.json` and downloads NAV from **01-Jan-2025 through 20-Dec-2026**. The current ELSS watchlist contains these 12 scheme codes:

```text
105628, 107745, 112323, 111569, 111710, 150156,
111722, 104772, 151076, 104636, 135784, 100480
```

### Output files

The script creates the following files in `output/`:

- `multiple_scheme_nav_2025-01-01_2026-12-20.xlsx`
  - `NAV_History`: consolidated NAV records for all requested schemes
  - `Scheme_Summary`: record count and available date range per scheme
  - `Missing_Schemes`: requested codes for which AMFI returned no records
- `multiple_scheme_nav_2025-01-01_2026-12-20.csv`: consolidated NAV records

AMFI's historical report returns data for all schemes for each requested date chunk. The script downloads the date range in chunks, filters the requested codes locally, validates the NAV/date fields, removes duplicate scheme-date records, and sorts the final dataset.

### Custom date range or scheme list

```bash
python scripts/fetch_multiple_scheme_nav.py --start-date 2025-01-01 --end-date 2026-12-20
python scripts/fetch_multiple_scheme_nav.py --scheme-codes 105628 107745 112323
python scripts/fetch_multiple_scheme_nav.py --watchlist-group Gold
```

The existing analytics pipeline and database schema are not changed by this standalone export.
