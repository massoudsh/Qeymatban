"""Feature encoding shared by every model in the pipeline.

Neighborhood used to reach the model only as a split key, never as a feature, so
two identical units in different districts scored the same. ``NeighborhoodEncoder``
turns the label into a number by encoding each neighborhood's median price per
square metre, with a global fallback for districts unseen during training.
"""

from __future__ import annotations

import pandas as pd

NEIGHBORHOOD_FEATURE = "neighborhood_encoded"


class NeighborhoodEncoder:
    """Encode a neighborhood by its median price per square metre.

    The statistic is computed on the training frame only, which keeps it from
    leaking validation prices into the model. An unseen neighborhood maps to the
    global median, which is the least surprising fallback and is recorded as
    ``seen=False`` so callers can penalize confidence.
    """

    def __init__(self) -> None:
        self.mapping: dict[str, float] = {}
        self.fallback: float | None = None
        self.fitted = False

    def fit(self, frame: pd.DataFrame, target_col: str = "sold_price") -> NeighborhoodEncoder:
        if "neighborhood" not in frame.columns or target_col not in frame.columns or "area_sqm" not in frame.columns:
            return self

        usable = frame[frame["area_sqm"] > 0].copy()
        if usable.empty:
            return self

        usable["_per_sqm"] = usable[target_col] / usable["area_sqm"]
        medians = usable.groupby("neighborhood")["_per_sqm"].median()
        self.mapping = {str(key): float(value) for key, value in medians.items()}
        self.fallback = float(medians.median()) if not medians.empty else None
        self.fitted = bool(self.mapping) and self.fallback is not None
        return self

    def transform(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Return a copy with ``neighborhood_encoded`` added when encoding is possible."""
        if not self.fitted or "neighborhood" not in frame.columns:
            return frame
        output = frame.copy()
        output[NEIGHBORHOOD_FEATURE] = [
            self.mapping.get(str(value), self.fallback) for value in output["neighborhood"]
        ]
        return output

    def seen(self, neighborhood: str) -> bool:
        return str(neighborhood) in self.mapping
