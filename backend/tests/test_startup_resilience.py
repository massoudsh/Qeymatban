"""Startup resilience: a schema mismatch in optional steps must not stop the API."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_api_starts_when_demo_seeding_fails(monkeypatch, capsys):
    """A legacy NOT NULL column made seeding raise; the API must still come up."""

    def broken_seed():
        raise RuntimeError("null value in column \"location\" violates not-null constraint")

    monkeypatch.setattr("app.main.seed_demo_properties", broken_seed)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

    # configure_logging() replaces the root handlers, so caplog cannot see these
    # records; the JSON lines on stdout are the real output.
    output = capsys.readouterr().out
    assert "demo seeding skipped" in output


def test_api_does_not_start_when_table_creation_fails(monkeypatch):
    """Table creation is required, so its failure must surface rather than hide."""

    def broken_create():
        raise RuntimeError("could not connect to server")

    monkeypatch.setattr("app.main.create_tables", broken_create)

    with pytest.raises(RuntimeError, match="could not connect"), TestClient(app):
        pass


def test_seed_returns_zero_when_rows_exist():
    from app.db import Base, Property, SessionLocal, engine, seed_demo_properties

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        session.add(
            Property(
                title="موجود",
                neighborhood="پونک",
                city="تهران",
                area_sqm=100,
                year_built=1398,
                floor=2,
                total_floors=6,
                rooms=2,
                light_score=4,
                view_score=3,
                access_score=4,
            )
        )
        session.commit()

    assert seed_demo_properties() == 0


def _training_frame(rows: int = 60):
    records = []
    for index in range(rows):
        area = 70 + index % 50
        records.append(
            {
                "id": f"t{index}",
                "neighborhood": ["A", "B"][index % 2],
                "sold_date": f"2024-{1 + index % 12:02d}-05",
                "area_sqm": area,
                "year_built": 1395,
                "floor": 2,
                "total_floors": 6,
                "rooms": 2,
                "has_parking": True,
                "has_elevator": True,
                "has_storage": False,
                "renovated": False,
                "light_score": 4,
                "view_score": 3,
                "access_score": 4,
                "sold_price": float(area * 100_000_000),
            }
        )
    return pd.DataFrame(records)


def test_artifact_missing_encoding_attributes_is_repaired(tmp_path):
    """Unpickling skips __init__, so an older artifact lacks the new attributes."""
    import joblib
    import numpy as np

    from app.ml.pricing_pipeline import STRUCTURAL_FEATURES
    from app.ml.valuation_service import ValuationService

    service = ValuationService(model_version="legacy")
    service.fit(_training_frame())
    for attribute in ("feature_names", "feature_defaults", "encoder"):
        del service.pricing_model.__dict__[attribute]
    path = tmp_path / "legacy.joblib"
    joblib.dump(service, path)

    loaded = ValuationService.load(path)
    assert loaded.pricing_model.feature_names
    assert loaded.pricing_model.feature_defaults

    result = loaded.valuate(
        pd.DataFrame([{**dict.fromkeys(STRUCTURAL_FEATURES, 1), "neighborhood": "A", "area_sqm": 100}])
    )
    assert np.isfinite(result["price_mid"])


def test_artifact_feature_names_come_from_the_booster(tmp_path):
    """The repaired order must match what the estimator was fitted on."""
    import joblib

    from app.ml.valuation_service import ValuationService

    service = ValuationService(model_version="legacy")
    service.fit(_training_frame())
    expected = list(service.pricing_model.feature_names)
    del service.pricing_model.__dict__["feature_names"]
    path = tmp_path / "legacy.joblib"
    joblib.dump(service, path)

    assert ValuationService.load(path).pricing_model.feature_names == expected


def test_corrupt_artifact_does_not_stop_the_api(tmp_path, monkeypatch, capsys):
    broken = tmp_path / "current.joblib"
    broken.write_text("not a model", encoding="utf-8")
    monkeypatch.setenv("QEYMATBAN_MODEL_PATH", str(broken))

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert app.state.valuation_service is None

    assert "could not load model artifact" in capsys.readouterr().out
