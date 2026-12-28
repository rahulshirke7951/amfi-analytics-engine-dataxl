"""Risk and consistency metrics from original observed NAV records.

Do not pass a forward-filled daily NAV grid to this module. It deliberately
uses observed values only, so missing NAV dates cannot artificially suppress
volatility or drawdown.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MAX_WEEKLY_GAP_DAYS = 14
MAX_ANNUAL_LOOKBACK_GAP_DAYS = 10
MIN_WEEKLY_RETURNS = 40
MIN_DRAWDOWN_YEARS = 2
MIN_ROLLING_MONTHS = 36


def _clean_observations(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"scheme_code", "nav_date", "nav_value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError("NAV observations missing columns: " + ", ".join(sorted(missing)))

    clean = frame[list(required)].copy()
    clean["nav_date"] = pd.to_datetime(clean["nav_date"], errors="coerce")
    clean["nav_value"] = pd.to_numeric(clean["nav_value"], errors="coerce")
    clean = clean.dropna(subset=["scheme_code", "nav_date", "nav_value"])
    clean = clean[clean["nav_value"] > 0]
    clean = clean.sort_values(["scheme_code", "nav_date"])
    # Source priority and duplicate-date resolution must happen before this
    # function. Keep the final observed value if duplicates remain.
    return clean.drop_duplicates(["scheme_code", "nav_date"], keep="last")


def _metrics_for_scheme(group: pd.DataFrame, as_of: pd.Timestamp) -> dict:
    group = group[group["nav_date"] <= as_of].sort_values("nav_date")
    if group.empty:
        return {}

    dates = group["nav_date"]
    nav = group.set_index("nav_date")["nav_value"].astype(float)
    end_date = dates.max()
    start_date = end_date - pd.DateOffset(years=3)
    trailing_3y = nav[nav.index >= start_date]

    # Volatility is a trailing-one-year measure, not the full-history measure.
    volatility_start = end_date - pd.DateOffset(years=1)
    volatility_nav = nav[nav.index >= volatility_start]

    # Weekly samples are the last actually observed NAV in each week.
    weekly = volatility_nav.resample("W-FRI").last().dropna()
    weekly_gap = weekly.index.to_series().diff().dt.days
    weekly_returns = weekly.pct_change(fill_method=None)
    valid_weekly = weekly_returns[(weekly_gap <= MAX_WEEKLY_GAP_DAYS) & weekly_gap.notna()].dropna()
    volatility = np.nan
    if len(valid_weekly) >= MIN_WEEKLY_RETURNS:
        volatility = float(valid_weekly.std(ddof=1) * np.sqrt(52) * 100)

    drawdown = np.nan
    if len(trailing_3y) >= 2:
        coverage_years = (trailing_3y.index.max() - trailing_3y.index.min()).days / 365.25
        if coverage_years >= MIN_DRAWDOWN_YEARS:
            running_peak = trailing_3y.cummax()
            drawdown = float(((trailing_3y / running_peak) - 1).min() * 100)

    # Month-end NAVs remain observed values. Skip months after a long gap
    # so a sparse history cannot masquerade as monthly consistency.
    monthly = nav.resample("ME").last().dropna()
    monthly_gap = monthly.index.to_series().diff().dt.days
    rolling_returns = []
    nav_dates = nav.index
    nav_values = nav.to_numpy()
    for month_end, current_nav in monthly.items():
        month_pos = monthly.index.get_loc(month_end)
        if month_pos > 0 and monthly_gap.iloc[month_pos] > 45:
            continue
        target = month_end - pd.Timedelta(days=365)
        pos = nav_dates.searchsorted(target, side="right") - 1
        if pos < 0:
            continue
        prior_date = nav_dates[pos]
        if (target - prior_date).days > MAX_ANNUAL_LOOKBACK_GAP_DAYS:
            continue
        if current_nav > 0 and nav_values[pos] > 0:
            rolling_returns.append((current_nav / nav_values[pos] - 1) * 100)

    # Report consistency over the latest 36 valid rolling windows so older
    # market regimes do not dominate a current three-year assessment.
    rolling_returns = rolling_returns[-MIN_ROLLING_MONTHS:]
    rolling_positive = np.nan
    rolling_worst = np.nan
    if len(rolling_returns) >= MIN_ROLLING_MONTHS:
        rolling_positive = float(np.mean(np.asarray(rolling_returns) > 0) * 100)
        rolling_worst = float(np.min(rolling_returns))

    available = [not np.isnan(x) for x in (volatility, drawdown, rolling_positive, rolling_worst)]
    if all(available):
        status = "OK"
    elif any(available):
        status = "Partial history"
    else:
        status = "Insufficient history"

    return {
        "risk_data_start_date": dates.min().date().isoformat(),
        "risk_data_end_date": end_date.date().isoformat(),
        "weekly_return_observations": int(len(valid_weekly)),
        "volatility_1y_pct": volatility,
        "drawdown_3y_pct": drawdown,
        "rolling_1y_windows": int(len(rolling_returns)),
        "rolling_1y_positive_pct": rolling_positive,
        "rolling_1y_worst_pct": rolling_worst,
        "risk_metric_status": status,
    }


def build_risk_consistency(observations: pd.DataFrame) -> pd.DataFrame:
    """Return one risk/consistency row per scheme from observed NAV history."""
    raw = observations.copy()
    raw_dates = pd.to_datetime(raw.get("nav_date"), errors="coerce")
    raw_nav = pd.to_numeric(raw.get("nav_value"), errors="coerce")
    invalid = raw_dates.isna() | raw_nav.isna() | (raw_nav <= 0)
    quality_issue_codes = set(raw.loc[invalid, "scheme_code"].dropna().astype(str))
    duplicate_mask = raw.duplicated(["scheme_code", "nav_date"], keep=False)
    quality_issue_codes.update(raw.loc[duplicate_mask, "scheme_code"].dropna().astype(str))
    clean = _clean_observations(observations)
    columns = [
        "scheme_code", "risk_data_start_date", "risk_data_end_date",
        "weekly_return_observations", "volatility_1y_pct", "drawdown_3y_pct",
        "rolling_1y_windows", "rolling_1y_positive_pct",
        "rolling_1y_worst_pct", "risk_metric_status",
    ]
    if clean.empty:
        return pd.DataFrame(columns=columns)

    as_of = clean["nav_date"].max()
    rows = []
    for scheme_code, group in clean.groupby("scheme_code", sort=False):
        metrics = _metrics_for_scheme(group, as_of)
        if metrics:
            if str(scheme_code) in quality_issue_codes:
                metrics["risk_metric_status"] = "Data quality issue"
            rows.append({"scheme_code": scheme_code, **metrics})
    return pd.DataFrame(rows, columns=columns)
