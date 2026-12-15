"""Comparable-based decision support, independent of the appraisal artifact."""

from dataclasses import dataclass
from datetime import date
from math import exp, isfinite, log1p
from statistics import median

PRIORS = {"contract": 1.0, "broker": 0.55, "community": 0.25, "listing": 0.3}
CONTEXT = {"statistics", "housing", "guild"}
MIN_CALIBRATION = 8


def locality(value: str) -> str:
    return " ".join(value.translate(str.maketrans("يكى‌", "یکی ")).casefold().split())


@dataclass(frozen=True)
class Observation:
    provider: str
    kind: str
    market: str
    city: str
    neighborhood: str
    key: str  # Canonical deal/file ID shared by feeds, never a personal identifier.
    observed: date
    reference: str
    amount: float
    area: float = 0
    age: float | None = None
    parking: bool | None = None
    deposit: float = 0


@dataclass(frozen=True)
class Outcome:
    provider: str
    market: str
    key: str
    predicted_on: date
    closed_on: date
    predicted: float
    actual: float
    reference: str


def calibration(outcomes: list[Outcome], market: str, today: date) -> dict[str, tuple[int, float]]:
    errors: dict[str, dict[str, float]] = {}
    for row in outcomes:
        if row.market == market and row.predicted_on < row.closed_on < today and (today - row.closed_on).days <= 365:
            errors.setdefault(row.provider, {})[row.key] = abs(row.predicted / row.actual - 1)
    return {provider: (len(values), median(values.values())) for provider, values in errors.items()}


def weighted_quantile(rows: list[tuple[float, float]], fraction: float) -> float:
    threshold = sum(weight for _, weight in rows) * fraction
    total = 0.0
    for value, weight in sorted(rows):
        total += weight
        if total >= threshold:
            return value
    return max(value for value, _ in rows)


def decide(
    observations: list[Observation], outcomes: list[Outcome], *, mode: str, city: str, neighborhood: str,
    area: float, age: float | None, parking: bool | None, offer: float | None, today: date,
    deposit: float = 0, deposit_rate: float = 0.03,
) -> dict:
    market = "rent" if mode == "rent" else "sale"
    horizon = 180 if market == "rent" else 270
    scores = calibration(outcomes, market, today)
    eligible: dict[str, tuple[Observation, float]] = {}
    context: dict[tuple[str, str], Observation] = {}
    for row in observations:
        days = (today - row.observed).days
        if row.market != market or locality(row.city) != locality(city) or days < 0:
            continue
        if row.kind in CONTEXT:
            if days <= 365 and (not row.neighborhood or locality(row.neighborhood) == locality(neighborhood)):
                key = (row.provider, locality(row.neighborhood))
                if key not in context or context[key].observed < row.observed:
                    context[key] = row
            continue
        if locality(row.neighborhood) != locality(neighborhood) or days > horizon or not 0.65 <= row.area / area <= 1.45:
            continue
        quality = exp(-days / (horizon / 2) - abs(row.area / area - 1) * 2)
        quality *= (1 / (1 + abs(age - row.age) / 18) if row.age is not None else 0.8) if age is not None else 1
        quality *= (1 if row.parking == parking else 0.8) if parking is not None else 1
        previous = eligible.get(row.key)
        if previous is None or (PRIORS[row.kind], quality, row.provider) > (
            PRIORS[previous[0].kind], previous[1], previous[0].provider
        ):
            eligible[row.key] = (row, quality)

    groups: dict[tuple[str, str], list[tuple[Observation, float]]] = {}
    for row, quality in eligible.values():
        groups.setdefault((row.provider, row.kind), []).append((row, quality))

    sources = []
    signals = []
    for (provider, kind), rows in sorted(groups.items()):
        count, error = scores.get(provider, (0, 0.0))
        # Shrink toward the prior, and never let a small or noisy sample dominate.
        learned = min(1.35, max(0.55, 0.15 / max(error, 0.05))) if count >= MIN_CALIBRATION else 1
        weight = PRIORS[kind] * (1 + count / (count + 16) * (learned - 1))
        weight *= min(1, log1p(len(rows)) / log1p(6)) * sum(q for _, q in rows) / len(rows)
        row_weights = sum(q for _, q in rows)
        for row, quality in rows:
            equivalent = row.amount + (row.deposit * deposit_rate if market == "rent" else 0)
            signals.append((equivalent * area / row.area, weight * quality / row_weights, kind))
        latest = max((row for row, _ in rows), key=lambda row: row.observed)
        sources.append({"provider": provider, "kind": kind, "count": len(rows), "weight": weight,
                        "cases": count, "error": round(error, 3) if count else None,
                        "observed": latest.observed.isoformat(), "reference": latest.reference})

    # Asking prices inform the estimate, but cannot provide market support or exceed 20% influence.
    base = sum(weight for _, weight, kind in signals if kind != "listing")
    asking = sum(weight for _, weight, kind in signals if kind == "listing")
    cap = min(1, base / (4 * asking)) if asking else 1
    for source in sources:
        if source["kind"] == "listing":
            source["weight"] *= cap
        source["weight"] = round(source["weight"] / (base + cap * asking), 4) if base else 0
    prices = [(value, weight * (cap if kind == "listing" else 1)) for value, weight, kind in signals if base]
    contract_count = sum(row.kind == "contract" for row, _ in eligible.values())
    supported = contract_count >= 3 and sum(q for row, q in eligible.values() if row.kind == "contract") >= 1.25
    mid = weighted_quantile(prices, 0.5) if supported else None
    low = min(weighted_quantile(prices, 0.2), mid * 0.94) if mid is not None else None
    high = max(weighted_quantile(prices, 0.8), mid * 1.06) if mid is not None else None
    comparable_offer = offer + deposit * deposit_rate if offer is not None and market == "rent" else offer
    action = "insufficient"
    if mid is not None:
        action = "reference" if comparable_offer is None else (
            "above" if comparable_offer > high else "below" if comparable_offer < low else "within"
        )
    return {
        "mode": mode, "supported": supported, "action": action, "low": round(low) if low is not None else None,
        "mid": round(mid) if mid is not None else None, "high": round(high) if high is not None else None,
        "offer": round(comparable_offer) if comparable_offer is not None else None,
        "gap": round(comparable_offer / mid - 1, 4) if comparable_offer is not None and mid else None,
        "rent_rate": deposit_rate if market == "rent" else None, "comparable_count": len(eligible),
        "contract_count": contract_count, "sources": sources,
        "context": [{"provider": row.provider, "kind": row.kind, "change": row.amount,
                     "observed": row.observed.isoformat(), "reference": row.reference,
                     "scope": "neighborhood" if row.neighborhood else "city"} for row in context.values()],
        "as_of": today.isoformat(),
    }


def finite_number(value: str | float, low: float, high: float) -> float:
    number = float(str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789.,")).replace(",", ""))
    if not isfinite(number) or not low <= number <= high:
        raise ValueError("number out of bounds")
    return number
