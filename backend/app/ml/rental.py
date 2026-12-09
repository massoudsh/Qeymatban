"""Rental valuation and gross yield.

International AVMs (HouseCanary among them) ship a rental estimate alongside the
sale price. For this market the number investors and lenders actually argue
about is gross yield, so the rental model reports both and refuses to guess when
there is not enough rental data to fit anything.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .features import NeighborhoodEncoder
from .pricing_pipeline import MODEL_FAMILIES, create_regressor

MIN_RENTAL_ROWS = 15


class RentalModel:
    """Monthly rent regressor sharing the price model's feature encoding."""

    def __init__(self, model_family: str = "xgboost") -> None:
        if model_family not in MODEL_FAMILIES:
            raise ValueError(f"Unsupported model family: {model_family}")
        self.model_family = model_family
        self.model = create_regressor(model_family)
        self.feature_names: list[str] = []
        self.encoder = NeighborhoodEncoder()
        self.fitted = False

    def fit(self, frame: pd.DataFrame, target_col: str = "monthly_rent", feature_names: list[str] | None = None) -> RentalModel:
        if target_col not in frame.columns or len(frame) < MIN_RENTAL_ROWS:
            return self

        self.encoder.fit(frame, target_col)
        enriched = self.encoder.transform(frame)
        candidates = feature_names or [column for column in enriched.columns if column not in {target_col}]
        available = [
            column
            for column in candidates
            if column in enriched.columns
            and enriched[column].notna().any()
            and pd.api.types.is_numeric_dtype(enriched[column])
        ]
        if not available:
            return self

        self.feature_names = available
        self.model.fit(enriched[available], enriched[target_col])
        self.fitted = True
        return self

    def predict_rent(self, frame: pd.DataFrame) -> float | None:
        if not self.fitted:
            return None
        enriched = self.encoder.transform(frame)
        matrix = enriched.reindex(columns=self.feature_names).fillna(0)
        return max(1.0, float(np.asarray(self.model.predict(matrix))[0]))


def rental_estimate(model: RentalModel, frame: pd.DataFrame, sale_price: float | None) -> dict[str, object] | None:
    """Monthly rent plus gross yield, or ``None`` when the model is not fitted."""
    monthly = model.predict_rent(frame)
    if monthly is None:
        return None
    annual = monthly * 12
    gross_yield = annual / sale_price if sale_price and sale_price > 0 else None
    return {
        "monthly_rent": monthly,
        "annual_rent": annual,
        "gross_yield": gross_yield,
        "model_family": model.model_family,
    }
