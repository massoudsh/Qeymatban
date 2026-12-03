"""Competitive features: accuracy disclosure, trend, feedback, review, report."""

import json
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.db import Base, Property, SessionLocal, Transaction, engine
from app.main import app
from app.ml.valuation_service import ValuationService


def transaction_rows(rows: int = 40) -> list[tuple[Property, Transaction]]:
    """Real-shaped rows: monthly soled dates so the trend series has several points."""
    pairs = []
    for index in range(rows):
        area = 80 + index % 40
        property_record = Property(
            title=f"واحد {index}",
            neighborhood="پونک",
            city="تهران",
            area_sqm=area,
            year_built=1390 + index % 12,
            floor=index % 6,
            total_floors=7,
            rooms=2,
            has_parking=True,
            has_elevator=True,
            has_storage=False,
            renovated=False,
            light_score=1 + index % 5,
            view_score=1 + (index + 1) % 5,
            access_score=1 + (index + 2) % 5,
            status="sold",
        )
        transaction = Transaction(
            sold_price=float(area * 100_000_000),
            sold_date=date(2024, 1 + index % 12, 5 + index % 20),
            source="test",
        )
        pairs.append((property_record, transaction))
    return pairs


def training_frame(rows: int = 40) -> pd.DataFrame:
    records = []
    for index in range(rows):
        area = 80 + index % 40
        records.append(
            {
                "id": f"row-{index}",
                "area_sqm": area,
                "year_built": 1390 + index % 12,
                "floor": index % 6,
                "total_floors": 7,
                "rooms": 2,
                "has_parking": True,
                "has_elevator": True,
                "has_storage": False,
                "renovated": False,
                "light_score": 1 + index % 5,
                "view_score": 1 + (index + 1) % 5,
                "access_score": 1 + (index + 2) % 5,
                "sold_price": float(area * 100_000_000),
            }
        )
    return pd.DataFrame(records)


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    service = ValuationService(model_version="competitive-v1")
    service.fit(training_frame())

    with SessionLocal() as session:
        for property_record, transaction in transaction_rows():
            property_record.transactions.append(transaction)
            session.add(property_record)
        session.commit()

    app.state.valuation_service = service
    return TestClient(app)


def create_valuation(client) -> str:
    response = client.post(
        "/v1/valuations",
        json={
            "title": "واحد تست",
            "neighborhood": "پونک",
            "city": "تهران",
            "area_sqm": 92,
            "year_built": 1395,
            "floor": 3,
            "total_floors": 7,
            "rooms": 2,
            "has_parking": True,
            "has_elevator": True,
            "has_storage": False,
            "renovated": False,
            "light_score": 4,
            "view_score": 3,
            "access_score": 4,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["valuation_id"]


def test_accuracy_disclosure_reports_real_holdout_metrics(client):
    payload = client.get("/v1/model/accuracy").json()

    assert payload["sample_size"] > 0
    assert payload["model_version"] == "competitive-v1"
    assert 0 <= payload["within_10_percent"] <= 1
    assert payload["median_absolute_percentage_error"] is not None
    assert payload["hit_rate"] == 1.0


def test_accuracy_is_unavailable_without_a_model():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.state.valuation_service = None
    try:
        assert TestClient(app).get("/v1/model/accuracy").status_code == 503
    finally:
        app.state.valuation_service = None


def test_neighborhood_trend_returns_monthly_medians(client):
    payload = client.get("/v1/neighborhoods/پونک/trend").json()

    assert payload["neighborhood"] == "پونک"
    assert len(payload["points"]) > 1
    assert all(point["median_price_per_sqm"] > 0 for point in payload["points"])
    assert payload["change_percent"] is not None


def test_neighborhood_trend_is_empty_for_unknown_area(client):
    payload = client.get("/v1/neighborhoods/ناموجود/trend").json()

    assert payload["points"] == []
    assert payload["change_percent"] is None
    assert "کافی" in payload["source"]


def test_feedback_records_outcome_without_overwriting_estimate(client):
    valuation_id = create_valuation(client)

    response = client.post(f"/v1/valuations/{valuation_id}/feedback", json={"reported_price": 9_900_000_000})

    assert response.status_code == 200
    payload = response.json()
    assert payload["valuation_id"] == valuation_id
    assert payload["reported_price"] == 9_900_000_000
    assert payload["model_error_percent"] is not None


def test_feedback_rejects_unknown_valuation(client):
    response = client.post("/v1/valuations/does-not-exist/feedback", json={"reported_price": 1_000_000})

    assert response.status_code == 404


def test_review_request_is_queued_and_listed(client):
    valuation_id = create_valuation(client)

    created = client.post(f"/v1/valuations/{valuation_id}/review", json={"note": "نیاز به بازدید"})
    assert created.status_code == 200
    assert created.json()["item"]["status"] == "pending"

    listed = client.get("/v1/review-requests").json()
    assert [item["valuation_id"] for item in listed["items"]] == [valuation_id]


def test_report_export_is_complete_json(client):
    valuation_id = create_valuation(client)

    response = client.get(f"/v1/valuations/{valuation_id}/report")

    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    report = json.loads(response.text)
    assert report["report_version"] == "1.0"
    assert report["valuation"]["valuation_id"] == valuation_id
    assert report["property"]["neighborhood"] == "پونک"
    assert report["valuation"]["feature_contributions"]
    assert report["accuracy_disclosure"]["sample_size"] > 0
    assert report["disclaimer"]


def test_valuation_accepts_coordinates(client):
    response = client.post(
        "/v1/valuations",
        json={
            "title": "واحد با مختصات",
            "neighborhood": "پونک",
            "city": "تهران",
            "area_sqm": 95,
            "year_built": 1396,
            "floor": 2,
            "total_floors": 7,
            "rooms": 2,
            "has_parking": True,
            "has_elevator": True,
            "has_storage": False,
            "renovated": False,
            "light_score": 4,
            "view_score": 3,
            "access_score": 4,
            "latitude": 35.7448,
            "longitude": 51.3753,
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["supported"] is True
    assert payload["confidence_factors"]


def test_valuation_rejects_out_of_range_coordinates(client):
    response = client.post(
        "/v1/valuations",
        json={
            "area_sqm": 90,
            "year_built": 1396,
            "floor": 2,
            "total_floors": 6,
            "rooms": 2,
            "light_score": 4,
            "view_score": 3,
            "access_score": 4,
            "latitude": 120,
            "longitude": 51.4,
        },
    )

    assert response.status_code == 422


def test_neighborhood_supply_endpoint(client):
    payload = client.get("/v1/neighborhoods/پونک/supply").json()

    assert payload["neighborhood"] == "پونک"
    assert payload["sales_last_12_months"] >= 0
    assert "source" in payload
