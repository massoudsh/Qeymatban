"""Location features, neighborhood encoding, market index, confidence, rentals."""

import numpy as np
import pandas as pd
import pytest

from app.ml.confidence import ConfidenceEstimator
from app.ml.features import NEIGHBORHOOD_FEATURE, NeighborhoodEncoder
from app.ml.location import haversine_km, location_features
from app.ml.market_index import MarketIndex
from app.ml.pricing_pipeline import MODEL_FEATURES, STRUCTURAL_FEATURES, PricingModel
from app.ml.rental import MIN_RENTAL_ROWS, RentalModel, rental_estimate
from app.ml.valuation_service import ValuationService


def base_row(**overrides) -> dict:
    row = {
        "area_sqm": 100,
        "year_built": 1395,
        "floor": 3,
        "total_floors": 6,
        "rooms": 2,
        "has_parking": True,
        "has_elevator": True,
        "has_storage": False,
        "renovated": False,
        "light_score": 4,
        "view_score": 3,
        "access_score": 4,
    }
    row.update(overrides)
    return row


def frame(rows: int = 60, neighborhoods=("نیاوران", "پونک")) -> pd.DataFrame:
    records = []
    for index in range(rows):
        neighborhood = neighborhoods[index % len(neighborhoods)]
        area = 70 + index % 60
        price_multiplier = 180_000_000 if neighborhood == "نیاوران" else 90_000_000
        records.append(
            {
                "id": f"tx-{index}",
                "neighborhood": neighborhood,
                "city": "تهران",
                "sold_date": f"2024-{1 + index % 12:02d}-10",
                "sold_price": float(area * price_multiplier),
                **base_row(area_sqm=area),
            }
        )
    return pd.DataFrame(records)


# ---------------------------------------------------------------- location


def test_haversine_matches_known_distance():
    # Tehran Milad Tower to Azadi Tower is roughly 12 km.
    distance = haversine_km(35.7448, 51.3753, 35.6997, 51.3380)
    assert 5 < distance < 15


def test_location_features_without_coordinates_are_none():
    features = location_features(None, None, [{"kind": "metro", "latitude": 35.7, "longitude": 51.4}])
    assert all(value is None for value in features.values())


def test_location_features_compute_nearest_and_density():
    pois = [
        {"kind": "metro", "latitude": 35.7005, "longitude": 51.4005},
        {"kind": "park", "latitude": 35.7050, "longitude": 51.4050},
    ]
    features = location_features(35.7, 51.4, pois)

    assert features["metro_distance_km"] == pytest.approx(0.07, abs=0.05)
    assert features["park_distance_km"] is not None
    # No arterial in the reference data: None, not a misleading zero.
    assert features["arterial_distance_km"] is None
    assert features["poi_density"] == 2


# ------------------------------------------------------------- encoding


def test_neighborhood_encoder_separates_districts():
    encoder = NeighborhoodEncoder().fit(frame())
    encoded = encoder.transform(frame().iloc[[0, 1]])

    niavaran = encoded.iloc[0][NEIGHBORHOOD_FEATURE]
    punak = encoded.iloc[1][NEIGHBORHOOD_FEATURE]
    assert niavaran > punak * 1.5


def test_neighborhood_encoder_falls_back_for_unseen_district():
    encoder = NeighborhoodEncoder().fit(frame())
    encoded = encoder.transform(pd.DataFrame([{"neighborhood": "محلهٔ ناشناس", "area_sqm": 100}]))

    assert encoded.iloc[0][NEIGHBORHOOD_FEATURE] == encoder.fallback
    assert encoder.seen("محلهٔ ناشناس") is False


def test_model_uses_neighborhood_feature_when_available():
    model = PricingModel()
    model.fit(frame())

    assert NEIGHBORHOOD_FEATURE in model.feature_names


def test_model_predictions_differ_by_neighborhood():
    service = ValuationService(model_version="loc-test")
    service.fit(frame())

    niavaran = pd.DataFrame([{**base_row(), "neighborhood": "نیاوران"}])
    punak = pd.DataFrame([{**base_row(), "neighborhood": "پونک"}])

    assert service.pricing_model.predict(niavaran)[0] > service.pricing_model.predict(punak)[0]


def test_model_records_imputed_features():
    model = PricingModel()
    model.fit(frame())

    _, imputed = model.prepare(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]))

    # Location columns were never in the training data, so they are not required.
    assert all(column in MODEL_FEATURES for column in imputed)


# ------------------------------------------------------------ market index


def test_market_index_adjusts_older_sales_upward():
    index = MarketIndex()
    frame_rising = frame().copy()
    frame_rising["sold_date"] = ["2023-01-10"] * 30 + ["2024-12-10"] * 30
    # The index is price per square metre, so price must scale with area; holding
    # the total price constant would make the per-m² median depend on the area mix.
    per_sqm = np.where(np.arange(len(frame_rising)) < 30, 1_000_000.0, 2_000_000.0)
    frame_rising["sold_price"] = frame_rising["area_sqm"].to_numpy() * per_sqm
    index.fit(frame_rising)

    factor = index.adjustment_factor("2023-01-10", "2024-12-10")
    assert factor == pytest.approx(2.0, rel=0.05)


def test_market_index_returns_one_without_data():
    assert MarketIndex().adjustment_factor("2023-01-01", "2024-01-01") == 1.0


# -------------------------------------------------------------- confidence


def test_confidence_is_not_constant():
    service = ValuationService(model_version="conf-test")
    service.fit(frame(rows=120))

    dense = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "نیاوران"}]))
    sparse = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "محلهٔ نادر"}]))

    assert dense["confidence_level"] != sparse["confidence_level"]
    assert dense["confidence_level"] > sparse["confidence_level"]


def test_confidence_refuses_unknown_neighborhood():
    service = ValuationService(model_version="conf-test")
    service.fit(frame(rows=120))

    result = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "محلهٔ نادر"}]))

    assert result["supported"] is False
    assert result["price_mid"] is None
    assert result["refusal_reasons"]


def test_confidence_factors_are_reported():
    service = ValuationService(model_version="conf-test")
    service.fit(frame(rows=120))
    result = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]))

    assert set(result["confidence_factors"]) == {"dispersion", "density", "distribution", "completeness"}
    assert all(0 <= value <= 1 for value in result["confidence_factors"].values())


def test_estimator_without_neighborhood_data_does_not_refuse_everything():
    estimator = ConfidenceEstimator()
    estimator.fit(frame().drop(columns=["neighborhood"]), list(STRUCTURAL_FEATURES))
    matrix = pd.DataFrame([{column: 1.0 for column in STRUCTURAL_FEATURES}])

    result = estimator.score(matrix, None, [1e9, 1.01e9], [], list(STRUCTURAL_FEATURES))

    assert result["supported"] is True


# ----------------------------------------------------------------- rentals


def rental_frame(rows: int = 40) -> pd.DataFrame:
    records = []
    for index in range(rows):
        area = 70 + index % 50
        records.append(
            {
                "id": f"rent-{index}",
                "neighborhood": "پونک" if index % 2 else "نیاوران",
                "city": "تهران",
                "listed_date": f"2024-{1 + index % 12:02d}-05",
                "monthly_rent": float(area * 1_500_000),
                "sold_price": float(area * 120_000_000),
                **base_row(area_sqm=area),
            }
        )
    return pd.DataFrame(records)


def test_rental_model_needs_enough_rows():
    model = RentalModel()
    model.fit(rental_frame(rows=MIN_RENTAL_ROWS - 1))
    assert model.fitted is False
    assert model.predict_rent(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}])) is None


def test_rental_estimate_includes_yield():
    model = RentalModel()
    model.fit(rental_frame())

    estimate = rental_estimate(model, pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]), sale_price=10_000_000_000)

    assert estimate is not None
    assert estimate["monthly_rent"] > 0
    assert estimate["gross_yield"] == pytest.approx(estimate["annual_rent"] / 10_000_000_000)


def test_service_includes_rental_when_trained_with_rentals():
    service = ValuationService(model_version="rent-test")
    service.fit(frame(rows=120), rental_frame=rental_frame())

    result = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]))

    assert result["rental"] is not None
    assert result["rental"]["monthly_rent"] > 0


def test_service_without_rentals_reports_none():
    service = ValuationService(model_version="no-rent")
    service.fit(frame(rows=120))

    result = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]))

    assert result["rental"] is None


# --------------------------------------------------- comparables & grid


def test_comparables_are_time_adjusted():
    service = ValuationService(model_version="comp-test")
    service.fit(frame(rows=120))

    result = service.valuate(pd.DataFrame([{**base_row(), "neighborhood": "پونک"}]))

    comps = result["comparables"]
    assert comps
    assert all(item["time_adjustment_factor"] is not None for item in comps)
    assert all(item["months_ago"] is not None for item in comps)


def test_adjustment_grid_explains_price_difference():
    service = ValuationService(model_version="grid-test")
    service.fit(frame(rows=120))

    result = service.valuate(pd.DataFrame([{**base_row(area_sqm=140, rooms=3), "neighborhood": "پونک"}]))

    first = result["comparables"][0]
    assert first["adjustments"]
    # Every line item carries a direction and a value, so it can be shown as a grid.
    for item in first["adjustments"]:
        assert "feature" in item and "delta" in item
    assert first["grid_adjustment"] == pytest.approx(sum(item["delta"] for item in first["adjustments"]))
    assert first["final_adjusted_price"] == pytest.approx(
        first["adjusted_for_time"] + first["grid_adjustment"]
    )


def test_prediction_is_finite_with_location_features():
    service = ValuationService(model_version="loc-pred")
    service.fit(frame(rows=120))
    result = service.valuate(
        pd.DataFrame(
            [
                {
                    **base_row(),
                    "neighborhood": "پونک",
                    "metro_distance_km": 0.4,
                    "arterial_distance_km": 0.8,
                    "park_distance_km": 0.3,
                    "poi_density": 12,
                }
            ]
        )
    )
    assert np.isfinite(result["price_mid"])
