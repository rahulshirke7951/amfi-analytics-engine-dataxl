import unittest

import pandas as pd

from scripts.risk_consistency import build_risk_consistency


def nav_frame(values, start="2021-01-01", freq="7D"):
    dates = pd.date_range(start, periods=len(values), freq=freq)
    return pd.DataFrame({
        "scheme_code": ["1001"] * len(values),
        "nav_date": dates,
        "nav_value": values,
    })


class RiskConsistencyTests(unittest.TestCase):
    def test_short_history_keeps_metrics_blank(self):
        frame = nav_frame([10 + i * 0.1 for i in range(20)])
        result = build_risk_consistency(frame).iloc[0]
        self.assertEqual(result["risk_metric_status"], "Insufficient history")
        self.assertTrue(pd.isna(result["volatility_1y_pct"]))
        self.assertTrue(pd.isna(result["drawdown_3y_pct"]))

    def test_drawdown_is_negative_for_peak_to_trough_fall(self):
        values = [10 + i * 0.1 for i in range(220)]
        values[150:] = [values[149] * (1 - 0.003 * i) for i in range(70)]
        result = build_risk_consistency(nav_frame(values)).iloc[0]
        self.assertLess(result["drawdown_3y_pct"], 0)

    def test_volatility_uses_trailing_year_only(self):
        dates = pd.date_range("2021-01-01", "2025-01-03", freq="7D")
        values = []
        for i, date in enumerate(dates):
            if date < pd.Timestamp("2024-01-03"):
                values.append(10 * (1.08 if i % 2 else 0.92))
            else:
                values.append(20 + (i - next(j for j, d in enumerate(dates) if d >= pd.Timestamp("2024-01-03"))) * 0.001)
        frame = pd.DataFrame({"scheme_code": ["1001"] * len(dates), "nav_date": dates, "nav_value": values})
        result = build_risk_consistency(frame).iloc[0]
        self.assertLess(result["volatility_1y_pct"], 5)

    def test_invalid_and_duplicate_observations_are_cleaned(self):
        frame = nav_frame([10, 11, 12, 13])
        frame.loc[1, "nav_value"] = 0
        frame = pd.concat([frame, frame.iloc[[2]]], ignore_index=True)
        result = build_risk_consistency(frame)
        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["risk_metric_status"], "Data quality issue")
        self.assertGreaterEqual(result.iloc[0]["weekly_return_observations"], 0)


if __name__ == "__main__":
    unittest.main()
