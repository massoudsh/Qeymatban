import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.db import (
    IS_POSTGRES,
    ModelVersion,
    Property,
    ReviewRequest,
    SessionLocal,
    Valuation,
    ValuationComparable,
    ValuationFeedback,
    create_tables,
    seed_demo_properties,
    upgrade_postgres_schema,
)
from app.logging_config import RequestContextMiddleware, configure_logging
from app.ml.dataset import load_points_of_interest
from app.ml.decision import decide
from app.ml.insights import compute_accuracy, neighborhood_supply, neighborhood_trend
from app.ml.location import location_features
from app.ml.valuation_service import ValuationService
from app.schemas.decision import DecisionRequest
from app.schemas.valuation import (
    AccuracyDisclosure,
    DashboardStatsResponse,
    FeedbackCreate,
    FeedbackResponse,
    MarketSupplyResponse,
    ModelStatusResponse,
    ModelVersionItem,
    ModelVersionsResponse,
    NeighborhoodTrendResponse,
    PropertyFeatures,
    ReviewRequestCreate,
    ReviewRequestItem,
    ReviewRequestListResponse,
    ReviewRequestResponse,
    ValuationHistoryItem,
    ValuationHistoryResponse,
    ValuationRequest,
    ValuationResponse,
)
from app.scripts.import_decision_feeds import load_snapshot


def _configured_api_keys() -> set[str]:
    return {key.strip() for key in os.getenv("QEYMATBAN_API_KEYS", "").split(",") if key.strip()}


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    keys = _configured_api_keys()
    if keys and x_api_key not in keys:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key نامعتبر است")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger = logging.getLogger("qeymatban.startup")

    # Table creation is the one step the API cannot serve without, so it is
    # allowed to fail loudly with the real error instead of a bare exit code.
    try:
        create_tables()
        if IS_POSTGRES:
            applied = upgrade_postgres_schema()
            if applied:
                logger.info("schema upgraded: %s", ", ".join(applied))
    except Exception:
        logger.exception(
            "database initialisation failed; check DATABASE_URL and that the "
            "database is reachable, then restart"
        )
        raise

    # Demo rows are optional. A legacy schema constraint must not take the API
    # down, which is what happened when seeding ran against migrations/001_init.sql.
    try:
        inserted = seed_demo_properties()
        if inserted:
            logger.info("seeded %s demo properties", inserted)
    except Exception:
        logger.exception("demo seeding skipped; the API will start without demo data")

    model_path = Path(os.getenv("QEYMATBAN_MODEL_PATH", "models/current.joblib"))
    app.state.valuation_service = None
    if model_path.is_file():
        try:
            app.state.valuation_service = ValuationService.load(model_path)
            logger.info("loaded model artifact %s", model_path)
        except Exception:
            # A corrupt or incompatible artifact must not stop the API: the health
            # endpoint and the dashboard stay usable, and valuations return 503
            # until a valid model is trained.
            logger.exception("could not load model artifact %s; valuations will return 503", model_path)
    else:
        logger.warning("no model artifact at %s; POST /v1/valuations will return 503", model_path)
    yield


app = FastAPI(
    title="Qeymatban API",
    description="ارزش‌گذاری توضیح‌پذیر املاک ایران",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("QEYMATBAN_CORS_ORIGINS", "http://localhost:3000").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@lru_cache(maxsize=2)
def _decision_snapshot(path: Path, revision: tuple[int, int, int]):
    return load_snapshot(path)


@app.post("/v1/decisions", dependencies=[Depends(require_api_key)])
def market_decision(payload: DecisionRequest) -> dict:
    path = Path(os.getenv("QEYMATBAN_DECISION_SNAPSHOT", "data/decisions.json"))
    try:
        info = path.stat()
        observations, outcomes = _decision_snapshot(path, (info.st_ino, info.st_mtime_ns, info.st_size))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="فید تأییدشدهٔ بازار در دسترس نیست") from exc
    return decide(observations, outcomes, today=datetime.now(UTC).date(), **payload.model_dump())


def _history_item(valuation: Valuation, property_record: Property) -> ValuationHistoryItem:
    return ValuationHistoryItem(
        valuation_id=valuation.id,
        property_id=property_record.id,
        title=property_record.title,
        neighborhood=property_record.neighborhood,
        created_at=valuation.created_at.isoformat(),
        price_low=valuation.price_low,
        price_mid=valuation.price_mid,
        price_high=valuation.price_high,
        confidence_level=valuation.confidence_level,
        model_version=valuation.model_version,
    )


def _market_context(features: ValuationRequest) -> dict:
    with SessionLocal() as session:
        records = session.query(Property).filter(
            Property.city == features.city,
            Property.neighborhood == features.neighborhood,
            Property.listed_price.is_not(None),
            Property.area_sqm > 0,
        ).all()
    prices_per_sqm = sorted(record.listed_price / record.area_sqm for record in records if record.listed_price)
    return {
        "neighborhood": features.neighborhood,
        "sample_size": len(prices_per_sqm),
        "median_price_per_sqm": prices_per_sqm[len(prices_per_sqm) // 2] if prices_per_sqm else None,
        "source": "ثبت‌شده در قیمت‌بان" if prices_per_sqm else "دادهٔ محله هنوز کافی نیست",
        "measured_at": datetime.now(UTC).isoformat(),
    }


def _request_frame(features: ValuationRequest) -> pd.DataFrame:
    """Build the single-row frame the engine expects, including location features.

    Coordinates are optional. When present the POI reference table turns them into
    distance and density features; when absent those columns stay null and the
    engine imputes them while lowering confidence.
    """
    row = PropertyFeatures.model_validate(features.model_dump()).model_dump()
    row["neighborhood"] = features.neighborhood
    row["city"] = features.city
    row.update(location_features(features.latitude, features.longitude, load_points_of_interest()))
    return pd.DataFrame([row])


def _persist_valuation(features: ValuationRequest, result: dict) -> str:
    with SessionLocal() as session:
        property_record = Property(**features.model_dump())
        session.add(property_record)
        session.flush()

        valuation = Valuation(
            property_id=property_record.id,
            price_low=result["price_low"],
            price_mid=result["price_mid"],
            price_high=result["price_high"],
            confidence_level=result["confidence_level"],
            confidence_factors=result.get("confidence_factors"),
            shap_values=result["feature_contributions"],
            model_version=result["model_version"],
        )
        session.add(valuation)
        session.flush()

        comparable_ids = [item["id"] for item in result["comparables"]]
        existing_ids = set(session.query(Property.id).filter(Property.id.in_(comparable_ids)).all())
        existing_ids = {row[0] for row in existing_ids}
        for rank, comparable in enumerate(result["comparables"], start=1):
            if comparable["id"] in existing_ids:
                session.add(
                    ValuationComparable(
                        valuation_id=valuation.id,
                        comparable_id=comparable["id"],
                        similarity=comparable["similarity"],
                        rank=rank,
                    )
                )
        session.commit()
        return valuation.id


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/model/status", response_model=ModelStatusResponse)
def model_status(request: Request) -> ModelStatusResponse:
    service = request.app.state.valuation_service
    return ModelStatusResponse(
        ready=service is not None,
        model_version=service.model_version if service else None,
    )


@app.get(
    "/v1/model/versions",
    response_model=ModelVersionsResponse,
    dependencies=[Depends(require_api_key)],
)
def model_versions(limit: int = 20) -> ModelVersionsResponse:
    with SessionLocal() as session:
        rows = (
            session.query(ModelVersion)
            .order_by(ModelVersion.trained_at.desc())
            .limit(max(1, min(limit, 100)))
            .all()
        )
    items = [
        ModelVersionItem(
            version=row.version,
            model_family=row.model_family,
            trained_at=row.trained_at.isoformat(),
            training_rows=row.training_rows,
            validation_rows=row.validation_rows,
            mae=row.mae,
            mape=row.mape,
            data_source=row.data_source,
            dataset_sha256=row.dataset_sha256,
            promoted=row.promoted,
            notes=row.notes,
        )
        for row in rows
    ]
    current = next((item for item in items if item.promoted), None)
    # Compare the promoted version with the newest different one, which is what
    # an operator wants to see after a retrain.
    previous = next((item for item in items if current and item.version != current.version), None)
    mape_delta = (
        current.mape - previous.mape
        if current and previous and current.mape is not None and previous.mape is not None
        else None
    )
    return ModelVersionsResponse(
        current=current.version if current else None,
        items=items,
        mape_delta=mape_delta,
    )


@app.get(
    "/v1/valuations/stats",
    response_model=DashboardStatsResponse,
    dependencies=[Depends(require_api_key)],
)
def valuation_stats() -> DashboardStatsResponse:
    thirty_days_ago = (datetime.now(UTC) - timedelta(days=30)).replace(tzinfo=None)
    with SessionLocal() as session:
        all_valuations = session.query(Valuation).all()
    mids = sorted(item.price_mid for item in all_valuations)
    median = mids[len(mids) // 2] if mids else None
    return DashboardStatsResponse(
        total_valuations=len(all_valuations),
        average_confidence=(
            sum(item.confidence_level for item in all_valuations) / len(all_valuations) if all_valuations else None
        ),
        last_30_days=sum(1 for item in all_valuations if item.created_at >= thirty_days_ago),
        median_price_mid=median,
    )


@app.get(
    "/v1/valuations",
    response_model=ValuationHistoryResponse,
    dependencies=[Depends(require_api_key)],
)
def list_valuations(limit: int = 20) -> ValuationHistoryResponse:
    with SessionLocal() as session:
        rows = (
            session.query(Valuation, Property)
            .join(Property, Valuation.property_id == Property.id)
            .order_by(Valuation.created_at.desc())
            .limit(max(1, min(limit, 100)))
            .all()
        )
    return ValuationHistoryResponse(items=[_history_item(valuation, property_record) for valuation, property_record in rows])


@app.post(
    "/v1/valuations",
    response_model=ValuationResponse,
    dependencies=[Depends(require_api_key)],
)
def create_valuation(features: ValuationRequest, request: Request) -> ValuationResponse:
    service = request.app.state.valuation_service
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="مدل آماده نیست؛ ابتدا pipeline آموزش را اجرا کنید",
        )

    feature_frame = _request_frame(features)
    result = service.valuate(feature_frame)
    result["market_context"] = _market_context(features)

    if not result.get("supported", True):
        # Refusing to price is a real outcome, not an error: return the reasons
        # and skip persistence so no unsupported estimate enters the history.
        result["valuation_id"] = None
        return ValuationResponse.model_validate(result)

    result["price_per_sqm"] = result["price_mid"] / features.area_sqm
    result["valuation_id"] = _persist_valuation(features, result)
    return ValuationResponse.model_validate(result)


@app.get(
    "/v1/model/accuracy",
    response_model=AccuracyDisclosure,
    dependencies=[Depends(require_api_key)],
)
def model_accuracy(request: Request) -> AccuracyDisclosure:
    """Published accuracy, computed by backtesting the served artifact on recent sales."""
    service = request.app.state.valuation_service
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="مدل آماده نیست؛ ابتدا pipeline آموزش را اجرا کنید",
        )
    return AccuracyDisclosure.model_validate(compute_accuracy(service))


@app.get(
    "/v1/neighborhoods/{neighborhood}/trend",
    response_model=NeighborhoodTrendResponse,
    dependencies=[Depends(require_api_key)],
)
def neighborhood_price_trend(neighborhood: str, months: int = 12) -> NeighborhoodTrendResponse:
    return NeighborhoodTrendResponse.model_validate(neighborhood_trend(neighborhood, months=max(1, min(months, 60))))


@app.get(
    "/v1/neighborhoods/{neighborhood}/supply",
    response_model=MarketSupplyResponse,
    dependencies=[Depends(require_api_key)],
)
def neighborhood_supply_endpoint(neighborhood: str) -> MarketSupplyResponse:
    """Active listings against the recent sales rate, the usual months-of-supply read."""
    return MarketSupplyResponse.model_validate(neighborhood_supply(neighborhood))


def _get_valuation_or_404(session, valuation_id: str) -> tuple[Valuation, Property]:
    row = (
        session.query(Valuation, Property)
        .join(Property, Valuation.property_id == Property.id)
        .filter(Valuation.id == valuation_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ارزش‌گذاری یافت نشد")
    return row


@app.post(
    "/v1/valuations/{valuation_id}/feedback",
    response_model=FeedbackResponse,
    dependencies=[Depends(require_api_key)],
)
def submit_feedback(valuation_id: str, payload: FeedbackCreate) -> FeedbackResponse:
    """Record the price the property actually fetched, closing the correction loop."""
    with SessionLocal() as session:
        valuation, _ = _get_valuation_or_404(session, valuation_id)
        feedback = ValuationFeedback(
            valuation_id=valuation_id,
            reported_price=payload.reported_price,
            notes=payload.notes,
        )
        session.add(feedback)
        session.commit()
        recorded_at = feedback.created_at.isoformat()
        error = abs(payload.reported_price - valuation.price_mid) / payload.reported_price
    return FeedbackResponse(
        valuation_id=valuation_id,
        recorded_at=recorded_at,
        reported_price=payload.reported_price,
        model_error_percent=error,
    )


@app.post(
    "/v1/valuations/{valuation_id}/review",
    response_model=ReviewRequestResponse,
    dependencies=[Depends(require_api_key)],
)
def request_review(valuation_id: str, payload: ReviewRequestCreate) -> ReviewRequestResponse:
    """Queue a human appraisal for a valuation, the way Kilid and Aloomelk do."""
    with SessionLocal() as session:
        _get_valuation_or_404(session, valuation_id)
        review = ReviewRequest(valuation_id=valuation_id, note=payload.note)
        session.add(review)
        session.commit()
        return ReviewRequestResponse(
            item=ReviewRequestItem(
                id=review.id,
                valuation_id=review.valuation_id,
                status=review.status,
                created_at=review.created_at.isoformat(),
                note=review.note,
            )
        )


@app.get(
    "/v1/review-requests",
    response_model=ReviewRequestListResponse,
    dependencies=[Depends(require_api_key)],
)
def list_review_requests(status_filter: str | None = None, limit: int = 20) -> ReviewRequestListResponse:
    with SessionLocal() as session:
        query = session.query(ReviewRequest)
        if status_filter:
            query = query.filter(ReviewRequest.status == status_filter)
        rows = query.order_by(ReviewRequest.created_at.desc()).limit(max(1, min(limit, 100))).all()
        items = [
            ReviewRequestItem(
                id=row.id,
                valuation_id=row.valuation_id,
                status=row.status,
                created_at=row.created_at.isoformat(),
                note=row.note,
            )
            for row in rows
        ]
    return ReviewRequestListResponse(items=items)


@app.get(
    "/v1/valuations/{valuation_id}/report",
    dependencies=[Depends(require_api_key)],
)
def valuation_report(valuation_id: str, request: Request) -> Response:
    """Self-contained JSON report for archival or handing to a client."""
    with SessionLocal() as session:
        valuation, property_record = _get_valuation_or_404(session, valuation_id)
        comparable_rows = (
            session.query(ValuationComparable, Property)
            .join(Property, ValuationComparable.comparable_id == Property.id)
            .filter(ValuationComparable.valuation_id == valuation_id)
            .order_by(ValuationComparable.rank)
            .all()
        )
        comparables = [
            {
                "property_id": link.comparable_id,
                "title": property_record.title,
                "neighborhood": property_record.neighborhood,
                "area_sqm": property_record.area_sqm,
                "similarity": link.similarity,
                "rank": link.rank,
            }
            for link, property_record in comparable_rows
        ]

    service = request.app.state.valuation_service
    accuracy = AccuracyDisclosure.model_validate(compute_accuracy(service)) if service else None

    report = {
        "report_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "valuation": {
            "valuation_id": valuation.id,
            "created_at": valuation.created_at.isoformat(),
            "price_low": valuation.price_low,
            "price_mid": valuation.price_mid,
            "price_high": valuation.price_high,
            "confidence_level": valuation.confidence_level,
            "model_version": valuation.model_version,
            "feature_contributions": valuation.shap_values,
        },
        "property": {
            "property_id": property_record.id,
            "title": property_record.title,
            "neighborhood": property_record.neighborhood,
            "city": property_record.city,
            "area_sqm": property_record.area_sqm,
            "year_built": property_record.year_built,
            "floor": property_record.floor,
            "total_floors": property_record.total_floors,
            "rooms": property_record.rooms,
        },
        "comparables": comparables,
        "accuracy_disclosure": accuracy.model_dump() if accuracy else None,
        "disclaimer": "این گزارش برآورد آماری است، نه ارزیابی رسمی کارشناس.",
    }
    return Response(
        content=json.dumps(report, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="qeymatban-{valuation_id}.json"'},
    )
