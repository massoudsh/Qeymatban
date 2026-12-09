"""Confidence scoring and refusal gates.

The previous implementation reported ``upper_q - lower_q`` as "confidence", which
is a constant 0.8 for every property regardless of how well supported the
estimate is. That is worse than reporting nothing, because it looks like
evidence. This module scores four things that actually vary per request:

* comparable dispersion — how tightly the adjusted comparables agree,
* data density — how many sales exist for this neighborhood,
* out-of-distribution distance — how far the subject sits from what was trained on,
* imputation — how many model inputs had to be filled in.

Below ``REFUSAL_THRESHOLD`` the service declines to price the property and says
why, instead of returning a confident-looking number.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REFUSAL_THRESHOLD = 0.35
MIN_NEIGHBORHOOD_ROWS = 5
# Weights sum to 1.0; dispersion dominates because it is the direct evidence.
WEIGHTS = {"dispersion": 0.35, "density": 0.30, "distribution": 0.20, "completeness": 0.15}


class ConfidenceEstimator:
    """Fits the training distribution and scores individual requests against it."""

    def __init__(self) -> None:
        self.means: dict[str, float] = {}
        self.stds: dict[str, float] = {}
        self.neighborhood_counts: dict[str, int] = {}
        self.total_rows = 0

    def fit(self, frame: pd.DataFrame, feature_names: list[str]) -> ConfidenceEstimator:
        usable = frame[frame[feature_names].notna().all(axis=1)]
        for column in feature_names:
            series = pd.to_numeric(usable[column], errors="coerce").dropna()
            self.means[column] = float(series.mean()) if not series.empty else 0.0
            std = float(series.std(ddof=0)) if len(series) > 1 else 0.0
            # A zero standard deviation would make every z-score infinite.
            self.stds[column] = std if std > 0 else 1.0

        if "neighborhood" in frame.columns:
            self.neighborhood_counts = {
                str(key): int(value) for key, value in frame["neighborhood"].value_counts().items()
            }
        self.total_rows = len(frame)
        return self

    def neighborhood_rows(self, neighborhood: str | None) -> int:
        return self.neighborhood_counts.get(str(neighborhood), 0) if neighborhood else 0

    def out_of_distribution(self, matrix: pd.DataFrame) -> float:
        """Largest standardized distance from the training mean, capped at 1."""
        if matrix.empty or not self.means:
            return 1.0
        z_scores = []
        for column in matrix.columns:
            mean = self.means.get(column)
            std = self.stds.get(column)
            if mean is None or not std:
                continue
            z_scores.append(abs(float(matrix[column].iloc[0]) - mean) / std)
        if not z_scores:
            return 1.0
        return float(np.clip(max(z_scores) / 6.0, 0.0, 1.0))

    def score(
        self,
        matrix: pd.DataFrame,
        neighborhood: str | None,
        adjusted_prices: list[float],
        imputed: list[str],
        feature_names: list[str],
    ) -> dict[str, object]:
        rows = self.neighborhood_rows(neighborhood)
        # A model trained without any neighborhood data cannot judge density at
        # all, which is different from knowing a district is thin. Treat it as
        # neutral rather than refusing every request.
        has_density_data = bool(self.neighborhood_counts)

        density = float(np.clip(rows / 50.0, 0.0, 1.0)) if has_density_data else 0.5

        dispersion = 0.0
        coefficient = None
        if len(adjusted_prices) >= 2:
            values = np.asarray([value for value in adjusted_prices if value > 0], dtype=float)
            if len(values) >= 2 and values.mean() > 0:
                coefficient = float(values.std(ddof=0) / values.mean())
                # 0% spread is ideal, 35% or worse is unusable.
                dispersion = float(np.clip(1.0 - coefficient / 0.35, 0.0, 1.0))

        distribution = float(np.clip(1.0 - self.out_of_distribution(matrix), 0.0, 1.0))

        # Imputed location features cost more than a missing amenity flag.
        penalty = sum(0.25 if column in feature_names else 0.15 for column in imputed)
        completeness = float(np.clip(1.0 - penalty, 0.0, 1.0))

        factors = {
            "dispersion": dispersion,
            "density": density,
            "distribution": distribution,
            "completeness": completeness,
        }
        confidence = sum(WEIGHTS[name] * value for name, value in factors.items())

        reasons: list[str] = []
        if has_density_data and rows < MIN_NEIGHBORHOOD_ROWS:
            reasons.append(f"برای این محله فقط {rows} معامله ثبت شده است")
        if not adjusted_prices:
            reasons.append("فایل مشابهی برای مقایسه پیدا نشد")
        elif coefficient is not None and coefficient > 0.30:
            reasons.append("پراکندگی قیمت فایل‌های مشابه زیاد است")
        if distribution < 0.25:
            reasons.append("مشخصات ملک از محدودهٔ دادهٔ آموزشی فاصله دارد")
        if len(imputed) >= 3:
            reasons.append("چند ویژگی کلیدی وارد نشده و جای‌گذاری شده است")

        return {
            "confidence_level": float(np.clip(confidence, 0.0, 1.0)),
            "supported": confidence >= REFUSAL_THRESHOLD and (rows >= MIN_NEIGHBORHOOD_ROWS or not has_density_data),
            "factors": {name: round(value, 4) for name, value in factors.items()},
            "coefficient_of_variation": coefficient,
            "neighborhood_rows": rows,
            "imputed_features": list(imputed),
            "refusal_reasons": reasons,
        }
