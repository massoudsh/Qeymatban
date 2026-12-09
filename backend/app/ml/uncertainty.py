import numpy as np
import pandas as pd
import xgboost as xgb

from .pricing_pipeline import STRUCTURAL_FEATURES


class UncertaintyEstimator:
    """Quantile-regression price band.

    Two XGBoost models are fitted at the lower and upper quantiles. The band is
    the model's own uncertainty, a different and complementary signal from the
    confidence score in ``confidence.py``.
    """

    def __init__(self, lower_q: float = 0.1, upper_q: float = 0.9) -> None:
        self.lower_q = lower_q
        self.upper_q = upper_q
        self.feature_names: list[str] = list(STRUCTURAL_FEATURES)
        self.lower_model = xgb.XGBRegressor(
            objective="reg:quantileerror",
            quantile_alpha=lower_q,
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
        )
        self.upper_model = xgb.XGBRegressor(
            objective="reg:quantileerror",
            quantile_alpha=upper_q,
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
        )

    def fit(self, df: pd.DataFrame, target_col: str = "sold_price", feature_names: list[str] | None = None) -> None:
        self.feature_names = feature_names or list(STRUCTURAL_FEATURES)
        X = df[self.feature_names]
        y = df[target_col]
        self.lower_model.fit(X, y)
        self.upper_model.fit(X, y)

    def predict_interval(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        X = df[self.feature_names]
        return self.lower_model.predict(X), self.upper_model.predict(X)
