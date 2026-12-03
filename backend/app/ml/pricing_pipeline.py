import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from .features import NEIGHBORHOOD_FEATURE, NeighborhoodEncoder
from .location import LOCATION_FEATURES

# Structural attributes every property has.
STRUCTURAL_FEATURES = [
    "area_sqm",
    "year_built",
    "floor",
    "total_floors",
    "rooms",
    "has_parking",
    "has_elevator",
    "has_storage",
    "renovated",
    "light_score",
    "view_score",
    "access_score",
]

# Kept as the public alias used across scripts and the import schema.
FEATURE_COLUMNS = STRUCTURAL_FEATURES

# Everything a model may train on. Location features are included only when the
# training frame actually carries them, so artifacts stay compatible with data
# that predates coordinate collection.
MODEL_FEATURES = [*STRUCTURAL_FEATURES, NEIGHBORHOOD_FEATURE, *LOCATION_FEATURES]

MODEL_FAMILIES = ("xgboost", "catboost", "lightgbm", "tabpfn")


def create_regressor(model_family: str):
    if model_family == "xgboost":
        return xgb.XGBRegressor(
            n_estimators=400,
            max_depth=6,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.9,
            objective="reg:squarederror",
            random_state=42,
            n_jobs=1,
        )
    if model_family == "catboost":
        from catboost import CatBoostRegressor

        return CatBoostRegressor(
            iterations=400,
            depth=7,
            learning_rate=0.04,
            loss_function="MAE",
            random_seed=42,
            verbose=False,
            thread_count=1,
        )
    if model_family == "lightgbm":
        from lightgbm import LGBMRegressor

        return LGBMRegressor(
            n_estimators=400,
            learning_rate=0.04,
            num_leaves=31,
            subsample=0.85,
            colsample_bytree=0.9,
            random_state=42,
            n_jobs=1,
            verbosity=-1,
        )
    if model_family == "tabpfn":
        from tabpfn import TabPFNRegressor

        return TabPFNRegressor(random_state=42)
    raise ValueError(f"Unsupported model family: {model_family}")


class PricingModel:
    """A selected tabular regressor plus the encoding needed to feed it.

    ``feature_names`` is recorded on the artifact so a model trained without
    coordinates still predicts, and one trained with them does not silently drop
    them at serving time.
    """

    def __init__(self, model_family: str = "xgboost") -> None:
        if model_family not in MODEL_FAMILIES:
            raise ValueError(f"model_family must be one of: {', '.join(MODEL_FAMILIES)}")
        self.model_family = model_family
        self.model = create_regressor(model_family)
        self.feature_baseline: pd.Series | None = None
        self.feature_defaults: dict[str, float] = {}
        self.feature_names: list[str] = list(STRUCTURAL_FEATURES)
        self.encoder = NeighborhoodEncoder()

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add encoded columns to a raw frame without touching the model."""
        return self.encoder.transform(df)

    def fit(self, df: pd.DataFrame, target_col: str = "sold_price") -> None:
        self.encoder.fit(df, target_col)
        enriched = self.encoder.transform(df)

        # Train on a feature only when the data actually contains it; a column
        # that is entirely missing would otherwise be filled with a constant and
        # the model would claim to use something it never saw.
        available = [
            column for column in MODEL_FEATURES if column in enriched.columns and enriched[column].notna().any()
        ]
        self.feature_names = available or list(STRUCTURAL_FEATURES)

        features = enriched[self.feature_names]
        self.feature_baseline = features.median(numeric_only=True).reindex(self.feature_names).fillna(0)
        self.feature_defaults = {key: float(value) for key, value in self.feature_baseline.items()}
        self.model.fit(features, df[target_col])

    def prepare(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        """Build the model matrix and report which columns had to be imputed.

        Imputation is explicit because it is a real loss of information: the
        confidence model counts these columns and lowers the score.
        """
        enriched = self.transform(df)
        matrix = pd.DataFrame(index=enriched.index)
        imputed: list[str] = []
        for column in self.feature_names:
            if column in enriched.columns and enriched[column].notna().all():
                matrix[column] = enriched[column]
            elif column in enriched.columns:
                matrix[column] = enriched[column].fillna(self.feature_defaults.get(column, 0.0))
                imputed.append(column)
            else:
                matrix[column] = self.feature_defaults.get(column, 0.0)
                imputed.append(column)
        return matrix, imputed

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        matrix, _ = self.prepare(df)
        return np.asarray(self.model.predict(matrix))

    def save(self, path: str) -> None:
        joblib.dump(self, path)

    def load(self, path: str) -> None:
        loaded = joblib.load(path)
        if not isinstance(loaded, PricingModel):
            raise TypeError("Model artifact is not a PricingModel")
        self.model_family = loaded.model_family
        self.model = loaded.model
        self.feature_baseline = loaded.feature_baseline
        self.feature_defaults = getattr(loaded, "feature_defaults", {})
        self.feature_names = getattr(loaded, "feature_names", list(STRUCTURAL_FEATURES))
        self.encoder = getattr(loaded, "encoder", NeighborhoodEncoder())
