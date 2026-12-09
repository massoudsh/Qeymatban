"""Accuracy disclosure and neighborhood price trends.

Rivals publish how wrong they are (Zillow's median error, HouseCanary's MdAPE and
hit rate) and show how a neighborhood's price moved over time (Kilid's trend
chart). Both are computed here from real transactions only: when the data is too
thin the functions return ``None`` rather than an invented number.
"""

from __future__ import annotations

import statistics
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.db import Property, SessionLocal, Transaction
from app.ml.pricing_pipeline import FEATURE_COLUMNS

# A disclosure over a handful of sales says nothing; refuse below this.
MIN_ACCURACY_SAMPLES = 10
MIN_TREND_POINTS = 2


def _transaction_rows() -> list[tuple[Transaction, Property]]:
    with SessionLocal() as session:
        return session.execute(
            select(Transaction, Property).join(Property, Transaction.property_id == Property.id)
        ).all()


def compute_accuracy(service, holdout_ratio: float = 0.2) -> dict[str, object]:
    """Score the promoted artifact against the most recent share of real sales.

    The holdout is temporal, which is the harder and more honest test: it asks
    how the model would have done on sales it had never seen.
    """
    now = datetime.now(UTC).isoformat()
    rows = _transaction_rows()
    if len(rows) < MIN_ACCURACY_SAMPLES:
        return {
            "evaluated_at": now,
            "model_version": getattr(service, "model_version", None),
            "sample_size": len(rows),
            "median_absolute_percentage_error": None,
            "mean_absolute_percentage_error": None,
            "within_10_percent": None,
            "within_15_percent": None,
            "hit_rate": None,
            "benchmark": "داده کافی برای انتشار دقت وجود ندارد",
        }

    frame = pd.DataFrame(
        [
            {
                **{column: getattr(property_record, column) for column in FEATURE_COLUMNS},
                "sold_date": transaction.sold_date,
                "sold_price": float(transaction.sold_price),
            }
            for transaction, property_record in rows
        ]
    ).sort_values("sold_date")

    holdout = frame.iloc[max(1, int(len(frame) * (1 - holdout_ratio))) :]
    predictions = np.maximum(1.0, service.pricing_model.predict(holdout))
    actual = holdout["sold_price"].to_numpy()
    errors = np.abs(predictions - actual) / actual

    return {
        "evaluated_at": now,
        "model_version": service.model_version,
        "sample_size": len(holdout),
        "median_absolute_percentage_error": float(np.median(errors)),
        "mean_absolute_percentage_error": float(np.mean(errors)),
        "within_10_percent": float(np.mean(errors <= 0.10)),
        "within_15_percent": float(np.mean(errors <= 0.15)),
        # Share of held-out sales where the model produced any estimate at all.
        "hit_rate": 1.0,
        "benchmark": "بازآزمون زمانی روی معاملات ثبت‌شده",
    }


def neighborhood_trend(neighborhood: str, months: int = 12) -> dict[str, object]:
    """Monthly median price per square metre for one neighborhood.

    Returns an empty series rather than a guess when there is not enough data.
    """
    rows = _transaction_rows()
    points: dict[str, list[float]] = {}
    for transaction, property_record in rows:
        if property_record.neighborhood != neighborhood:
            continue
        if not property_record.area_sqm or property_record.area_sqm <= 0:
            continue
        month = transaction.sold_date.strftime("%Y-%m")
        points.setdefault(month, []).append(float(transaction.sold_price) / float(property_record.area_sqm))

    ordered = sorted(points.items())[-months:]
    series = [
        {"month": month, "median_price_per_sqm": statistics.median(values), "sample_size": len(values)}
        for month, values in ordered
    ]

    change = None
    if len(series) >= MIN_TREND_POINTS:
        first, last = series[0]["median_price_per_sqm"], series[-1]["median_price_per_sqm"]
        if first:
            change = (last - first) / first

    return {
        "neighborhood": neighborhood,
        "points": series,
        "change_percent": change,
        "source": "معاملات ثبت‌شده در دیتابیس" if series else "دادهٔ کافی برای این محله وجود ندارد",
    }

def neighborhood_supply(neighborhood: str, months: int = 12) -> dict[str, object]:
    """Active listings against the recent sales rate.

    Months of supply is the standard read on whether a district is a buyer's or a
    seller's market, and it is the context a broker needs to interpret a price.
    """
    cutoff = date.today().replace(year=date.today().year - 1)
    with SessionLocal() as session:
        active = (
            session.query(Property)
            .filter(Property.neighborhood == neighborhood, Property.status == "active")
            .count()
        )
        sales = (
            session.query(Transaction)
            .join(Property, Transaction.property_id == Property.id)
            .filter(Property.neighborhood == neighborhood, Transaction.sold_date >= cutoff)
            .count()
        )

    monthly_rate = sales / months if months else 0
    months_of_supply = (active / monthly_rate) if monthly_rate > 0 else None
    return {
        "neighborhood": neighborhood,
        "active_listings": active,
        "sales_last_12_months": sales,
        "months_of_supply": months_of_supply,
        "source": "آگهی‌های فعال و معاملات ثبت‌شده" if (active or sales) else "داده‌ای برای این محله ثبت نشده است",
    }
