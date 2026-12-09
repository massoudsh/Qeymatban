"""Market price index used to bring historical comparables to the valuation date.

Comparing a sale from two years ago to today's price without adjustment is the
most common error in manual appraisals, and it was a real gap here: the
comparables finder ignored ``sold_date`` entirely. The index is the monthly
median price per square metre over the training window, interpolated between
months and extrapolated flat at the edges.
"""

from __future__ import annotations

import bisect
from datetime import date

import pandas as pd


class MarketIndex:
    """Monthly price-per-square-metre index, keyed by ``YYYY-MM``."""

    def __init__(self) -> None:
        self.months: list[str] = []
        self.values: list[float] = []
        self.fitted = False

    def fit(self, frame: pd.DataFrame, target_col: str = "sold_price") -> MarketIndex:
        required = {"sold_date", "area_sqm", target_col}
        if not required.issubset(frame.columns):
            return self

        usable = frame[frame["area_sqm"] > 0].copy()
        if usable.empty:
            return self

        usable["_per_sqm"] = usable[target_col] / usable["area_sqm"]
        usable["_month"] = pd.to_datetime(usable["sold_date"], errors="coerce").dt.strftime("%Y-%m")
        monthly = usable.dropna(subset=["_month"]).groupby("_month")["_per_sqm"].median().sort_index()

        self.months = list(monthly.index)
        self.values = [float(value) for value in monthly.values]
        self.fitted = len(self.months) >= 2 and all(value > 0 for value in self.values)
        return self

    def level_at(self, value: date | str) -> float | None:
        """Index level for a date, linearly interpolated between known months."""
        if not self.fitted:
            return None
        month = value.strftime("%Y-%m") if isinstance(value, date) else str(value)[:7]
        if month <= self.months[0]:
            return self.values[0]
        if month >= self.months[-1]:
            return self.values[-1]

        position = bisect.bisect_left(self.months, month)
        if self.months[position] == month:
            return self.values[position]

        lower_month, upper_month = self.months[position - 1], self.months[position]
        lower_value, upper_value = self.values[position - 1], self.values[position]
        span = _month_distance(lower_month, upper_month)
        if span == 0:
            return lower_value
        offset = _month_distance(lower_month, month)
        return lower_value + (upper_value - lower_value) * (offset / span)

    def adjustment_factor(self, sold_date: date | str, valuation_date: date | str) -> float:
        """Multiplier that moves a past price to the valuation date."""
        past = self.level_at(sold_date)
        current = self.level_at(valuation_date)
        if past is None or current is None or past <= 0:
            return 1.0
        return current / past

    def change_since(self, start: date | str, end: date | str) -> float | None:
        past = self.level_at(start)
        current = self.level_at(end)
        if past is None or current is None or past <= 0:
            return None
        return (current - past) / past


def _month_distance(start: str, end: str) -> int:
    start_year, start_month = (int(part) for part in start.split("-"))
    end_year, end_month = (int(part) for part in end.split("-"))
    return (end_year - start_year) * 12 + (end_month - start_month)
