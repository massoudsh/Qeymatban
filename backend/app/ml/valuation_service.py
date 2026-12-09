from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from pathlib import Path

import joblib
import pandas as pd

from .comparables import ADJUSTABLE_FEATURES, ComparablesFinder, build_adjustment_grid
from .confidence import ConfidenceEstimator
from .explain import explain_prediction
from .features import NeighborhoodEncoder
from .market_index import MarketIndex
from .pricing_pipeline import STRUCTURAL_FEATURES, PricingModel
from .rental import RentalModel, rental_estimate
from .uncertainty import UncertaintyEstimator

logger = logging.getLogger(__name__)


class ValuationService:
    """Single entry point: price, band, comparables, adjustments, confidence, rent.

    ``valuate`` returns a dict shaped for ``ValuationResponse``. When the
    confidence gate rejects the request it returns ``supported=False`` with the
    reasons and no price, rather than a number that looks better founded than it is.
    """

    def __init__(self, model_version: str = "unversioned", model_family: str = "xgboost") -> None:
        self.model_version = model_version
        self.model_family = model_family
        self.pricing_model = PricingModel(model_family=model_family)
        self.uncertainty = UncertaintyEstimator()
        self.comparables = ComparablesFinder()
        self.market_index = MarketIndex()
        self.confidence = ConfidenceEstimator()
        self.rental_model = RentalModel(model_family=model_family)

    # ------------------------------------------------------------------ fit

    def fit(
        self,
        historical_df: pd.DataFrame,
        target_col: str = "sold_price",
        rental_frame: pd.DataFrame | None = None,
    ) -> None:
        self.pricing_model.fit(historical_df, target_col)
        feature_names = self.pricing_model.feature_names

        enriched = self.pricing_model.transform(historical_df)
        # Keep the target alongside the features: the uncertainty and confidence
        # models need the label, not just the matrix the price model consumes.
        training_frame = enriched.copy()
        training_frame[feature_names] = training_frame[feature_names].fillna(self.pricing_model.feature_baseline)

        self.uncertainty.fit(training_frame, target_col, feature_names)
        self.comparables.fit(enriched, feature_names)
        self.market_index.fit(historical_df, target_col)
        self.confidence.fit(training_frame, feature_names)

        if rental_frame is not None:
            self.rental_model.fit(rental_frame, "monthly_rent", feature_names)

    # -------------------------------------------------------------- valuate

    def valuate(self, target_property: pd.DataFrame, valuation_date: date | None = None) -> dict:
        valuation_date = valuation_date or datetime.now(UTC).date()
        feature_names = self.pricing_model.feature_names
        matrix, imputed = self.pricing_model.prepare(target_property)

        price_mid = float(self.pricing_model.predict(target_property)[0])
        low_predictions, high_predictions = self.uncertainty.predict_interval(matrix)
        price_low = min(float(low_predictions[0]), price_mid)
        price_high = max(float(high_predictions[0]), price_mid)

        contributions = explain_prediction(
            self.pricing_model.model,
            matrix,
            feature_baseline=self.pricing_model.feature_baseline,
            feature_names=feature_names,
        )

        comparables = self._comparables_with_adjustments(matrix, valuation_date)
        adjusted_prices = [item["final_adjusted_price"] for item in comparables if item["final_adjusted_price"]]

        assessment = self.confidence.score(
            matrix,
            _first(target_property, "neighborhood"),
            adjusted_prices,
            imputed,
            feature_names,
        )

        supported = bool(assessment["supported"])
        rental = rental_estimate(self.rental_model, matrix, price_mid if supported else None)

        return {
            "price_low": price_low if supported else None,
            "price_mid": price_mid if supported else None,
            "price_high": price_high if supported else None,
            "confidence_level": assessment["confidence_level"],
            "confidence_factors": assessment["factors"],
            "supported": supported,
            "refusal_reasons": assessment["refusal_reasons"],
            "neighborhood_rows": assessment["neighborhood_rows"],
            "imputed_features": assessment["imputed_features"],
            "model_version": self.model_version,
            "valuation_date": valuation_date.isoformat(),
            "feature_contributions": contributions,
            "comparables": comparables,
            "rental": rental,
        }

    # ------------------------------------------------------------ internals

    def _comparables_with_adjustments(self, matrix: pd.DataFrame, valuation_date: date) -> list[dict]:
        subject = matrix.iloc[0]
        feature_names = self.pricing_model.feature_names
        output: list[dict] = []

        for candidate in self.comparables.candidates(matrix):
            row = candidate["row"]
            sold_date = candidate["sold_date"]
            time_factor = 1.0
            months_ago = None
            if sold_date:
                time_factor = self.market_index.adjustment_factor(sold_date, valuation_date)
                months_ago = _months_between(sold_date, valuation_date)

            grid, grid_total = build_adjustment_grid(
                self.pricing_model.predict, subject, row, feature_names, features=ADJUSTABLE_FEATURES
            )

            sold_price = candidate["sold_price"]
            adjusted_for_time = sold_price * time_factor if sold_price else None
            final_price = adjusted_for_time + grid_total if adjusted_for_time is not None else None

            output.append(
                {
                    "id": candidate["id"],
                    "similarity": candidate["similarity"],
                    "rank": candidate["rank"],
                    "neighborhood": candidate["neighborhood"],
                    "sold_price": sold_price,
                    "sold_date": sold_date,
                    "months_ago": months_ago,
                    "time_adjustment_factor": time_factor,
                    "adjusted_for_time": adjusted_for_time,
                    "grid_adjustment": grid_total,
                    "final_adjusted_price": final_price,
                    "adjustments": grid,
                }
            )
        return output

    # ------------------------------------------------------------- artifact

    def save(self, path: str | Path) -> None:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, destination)

    @classmethod
    def load(cls, path: str | Path) -> ValuationService:
        service = joblib.load(path)
        if not isinstance(service, cls):
            raise TypeError("Model artifact is not a ValuationService")
        # Artifacts trained before the market index and confidence model existed
        # still load; the missing pieces degrade to neutral behaviour.
        for attribute, factory in (
            ("market_index", MarketIndex),
            ("confidence", ConfidenceEstimator),
            ("rental_model", lambda: RentalModel(service.model_family)),
        ):
            if not hasattr(service, attribute):
                setattr(service, attribute, factory())

        # A pricing model pickled before feature encoding existed lacks the
        # attributes serving now relies on. Repair them so an older artifact keeps
        # answering requests instead of raising AttributeError on the first call.
        pricing = service.pricing_model
        if not hasattr(pricing, "feature_names"):
            # The booster is the authority on what it was trained with; guessing
            # the structural list would mismatch an artifact trained on more.
            pricing.feature_names = _trained_feature_names(pricing) or list(STRUCTURAL_FEATURES)
        if not hasattr(pricing, "feature_defaults"):
            # feature_baseline is a pandas Series, whose truthiness is ambiguous,
            # so it must be checked against None explicitly.
            baseline = getattr(pricing, "feature_baseline", None)
            pricing.feature_defaults = (
                {key: float(value) for key, value in baseline.items()} if baseline is not None else {}
            )
        if not hasattr(pricing, "encoder"):
            pricing.encoder = NeighborhoodEncoder()
        if not hasattr(pricing, "prepare"):
            pricing.prepare = _legacy_prepare.__get__(pricing, type(pricing))
        return service


def _trained_feature_names(pricing) -> list[str] | None:
    """Read the feature order the underlying estimator was fitted on."""
    model = getattr(pricing, "model", None)
    if model is None:
        return None

    get_booster = getattr(model, "get_booster", None)
    if callable(get_booster):
        # Probing metadata on an artifact of unknown vintage; a model that cannot
        # report its feature names simply falls through to the next strategy.
        try:
            names = get_booster().feature_names
        except Exception as error:  # noqa: BLE001 - any estimator failure means "unknown"
            logger.debug("booster feature names unavailable: %s", error)
        else:
            if names:
                return [str(name) for name in names]

    for attribute in ("feature_name_", "feature_names_"):  # LightGBM, CatBoost
        names = getattr(model, attribute, None)
        if names:
            return [str(name) for name in names]
    return None


def _legacy_prepare(self, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """``PricingModel.prepare`` for artifacts pickled before it existed."""
    enriched = self.transform(df)
    matrix = enriched.reindex(columns=self.feature_names)
    imputed = [column for column in self.feature_names if column not in enriched.columns]
    return matrix.fillna(self.feature_defaults), imputed


def _first(frame: pd.DataFrame, column: str):
    if column not in frame.columns or frame.empty:
        return None
    value = frame[column].iloc[0]
    return None if pd.isna(value) else str(value)


def _months_between(sold_date: str | date, valuation_date: date) -> int:
    sold = sold_date if isinstance(sold_date, date) else date.fromisoformat(str(sold_date)[:10])
    return (valuation_date.year - sold.year) * 12 + (valuation_date.month - sold.month)
