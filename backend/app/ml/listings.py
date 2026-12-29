"""Normalize, qualify and de-duplicate classified listing samples for authorised exports.

Only operator-supplied exports from permitted sources (official feeds, cooperation
exports or manually prepared classifieds data) are accepted. No network access.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, replace
from datetime import date
from statistics import median

CITY_ALIASES = {
    "ساری": "ساری", "sari": "ساری", "sary": "ساری",
    "بابلسر": "بابلسر", "babolsar": "بابلسر", "بندر بابلسر": "بابلسر",
}
# Representative neighbourhoods used as alias hints; any other text is kept as-is.
REGIONS: dict[str, tuple[str, ...]] = {
    "ساری": (
        "منطقه ۱", "منطقه ۲", "منطقه ۳", "ارگ", "چهل‌دست", "قلیچ", "امیریه", "مهدیه",
        "سعدی", "خیام", "فردوسی", "فرهنگ‌شهر", "طبرستان", "بهارستان", "ولیعصر",
        "شهرک نفت", "امامیه", "رازی", "کشاورز", "شهریار", "ملت", "آفتاب", "صافات",
    ),
    "بابلسر": (
        "مرکز شهر", "امیرآباد", "کلمو", "عرب‌خیل", "باغ فلاحت", "بندر", "شهرک دانشگاه",
        "بهنمیر", "فریدون‌کنار", "دریاکنار", "رودبست",
    ),
}
REGION_ALIASES = {
    "کوی قلیچ": "قلیچ", "قلیچ": "قلیچ", "شهرک بهارستان": "بهارستان", "برج‌های بابلسر": "مرکز شهر",
    "دانشگاه مازندران": "شهرک دانشگاه", "کاله": "دریاکنار", "بندر بابلسر": "بندر",
}
SOURCES = {
    "sheypoor": "sheypoor", "شیپور": "sheypoor",
    "divar": "divar", "دیوار": "divar",
    "classified": "classified", "classifieds": "classified", "آگهی": "classified",
    "آگهی نامه": "classified", "آگهی‌نامه": "classified", "آگهینامه": "classified", "آدرس": "classified",
    "office": "office", "دفتر": "office", "دفتر مشاور": "office", "مشاور": "office", "املاک": "office",
    "official": "official", "رسمی": "official",
}
SOURCE_PRIORITY = {"official": 4, "office": 3, "divar": 2, "sheypoor": 2, "classified": 1}
MIN_QUALITY_DEFAULT = 60
HORIZON_DAYS = 540

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789..")
_UNITS = {"میلیارد": 1e9, "میلیون": 1e6, "هزار": 1e3}


@dataclass(frozen=True)
class Listing:
    source: str
    source_id: str
    market: str
    city: str
    neighborhood: str
    address: str
    area: float
    age: float | None
    parking: bool | None
    price: float
    deposit: float
    observed: date
    reference: str
    quality: int = 0


@dataclass(frozen=True)
class Rejection:
    row: int
    reason: str


def _key(value: str) -> str:
    """Fold Persian/Arabic spelling, ZWNJ and spaces for lookups."""
    value = value.translate(str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه"}))
    return re.sub(r"[\s\u200c\u200d\u200e\u200f]+", "", value.casefold())


_CITY = {_key(k): v for k, v in CITY_ALIASES.items()}
_SOURCE = {_key(k): v for k, v in SOURCES.items()}
_REGION = {}
for _city, _names in REGIONS.items():
    for _name in _names:
        _REGION[(_key(_city), _key(_name))] = _name
for _alias, _canonical in REGION_ALIASES.items():
    for _city, _names in REGIONS.items():
        if _canonical in _names:
            _REGION[(_key(_city), _key(_alias))] = _canonical


def city_name(raw: object) -> str | None:
    if raw is None:
        return None
    return _CITY.get(_key(str(raw)))


def neighborhood_name(city: str, raw: object) -> str:
    text = clean_text(raw)
    if not text:
        return ""
    known = _REGION.get((_key(city), _key(text)))
    if known:
        return known
    return text[:60]


def clean_text(raw: object, limit: int = 200) -> str:
    if raw is None:
        return ""
    text = " ".join(str(raw).replace("\u200c", "\u200c").split())
    return text[:limit]


def parse_amount(raw: object) -> float | None:
    """Parse Persian/English amounts in toman; supports '۲ میلیارد و ۵۰۰ میلیون'."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return value if value >= 0 else None
    text = str(raw).translate(DIGITS).replace(",", "").replace(" ", "")
    if not text:
        return None
    if any(unit in text for unit in _UNITS):
        total = 0.0
        matched = False
        for number, unit in re.findall(r"(\d+(?:\.\d+)?)(میلیارد|میلیون|هزار)", text):
            total += float(number) * _UNITS[unit]
            matched = True
        trailing = re.search(r"و(\d+(?:\.\d+)?)(?:تومان)?$", text)
        if trailing:
            total += float(trailing.group(1))
        return total if matched else None
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(?:تومان)?", text)
    return float(match.group(1)) if match else None


def parse_number(raw: object) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).translate(DIGITS).replace(",", "").replace(" ", "")
    match = re.fullmatch(r"\d+(?:\.\d+)?", text)
    return float(match.group(0)) if match else None


def parse_bool(raw: object) -> bool | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    text = _key(str(raw))
    if text in {"1", "yes", "true", "دارد", "بلی", "بله", "هست"}:
        return True
    if text in {"0", "no", "false", "ندارد", "خیر", "نیست"}:
        return False
    return None


def market_name(raw: object) -> str | None:
    text = _key(str(raw or ""))
    if text in {"sale", "فروش", "خرید", "فروشی", "خریدوفروش"}:
        return "sale"
    if text in {"rent", "اجاره", "رهن", "اجاره‌ای", "اجارهای", "رهنواجاره"}:
        return "rent"
    return None


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    months = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > months[gm]:
        gd -= months[gm]
        gm += 1
    return date(gy, gm, gd)


def parse_date(raw: object) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    text = str(raw).translate(DIGITS).strip()[:10]
    match = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    if 1300 <= year <= 1500:
        gregorian = jalali_to_gregorian(year, month, day)
        return gregorian if 1900 <= gregorian.year <= 2100 else None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def sanitize_address(raw: object) -> str:
    """Keep only locality/street text; strip contact details and URLs."""
    text = clean_text(raw, 240)
    if not text:
        return ""
    text = re.sub(r"(https?://\S+|www\.\S+|\S+@\S+)", " ", text)
    text = re.sub(r"[0-9۰-۹٠-٩]{7,}", " ", text)
    text = re.sub(r"(پلاک|واحد|طبقه)\s*[0-9۰-۹٠-٩]+", " ", text)
    return clean_text(text, 120)


def _ratio_band(value: float, reference: float) -> int:
    if reference <= 0 or value <= 0:
        return 0
    ratio = value / reference
    if 0.6 <= ratio <= 1.67:
        return 15
    if 0.35 <= ratio <= 2.5:
        return 8
    return 0


def quality_score(row: Listing, medians: dict[tuple[str, str], float], today: date) -> int:
    score = 0
    score += 20 if row.area else 0
    score += 20 if (row.price > 0 or row.deposit > 0) else 0
    score += 10 if row.neighborhood else 0
    score += 10 if row.address else 0
    score += 5 if row.age is not None else 0
    score += 5 if row.parking is not None else 0
    score += 10 if row.observed else 0
    score += 5 if row.source_id or row.reference else 0
    if row.price > 0 and row.area > 0:
        score += _ratio_band(row.price / row.area, medians.get((row.city, row.market), 0))
    age_days = (today - row.observed).days
    if age_days <= 30:
        score += 10
    elif age_days <= 90:
        score += 7
    elif age_days <= 180:
        score += 4
    elif age_days <= 365:
        score += 1
    if row.neighborhood and (row.city, _key(row.neighborhood)) in {
        (_city, _key(name)) for _city, names in REGIONS.items() for name in names
    }:
        score += 5
    return min(100, score)


def _identity(row: Listing) -> str:
    area = round(row.area / 5) * 5
    price_bucket = round(row.price / (1e8 if row.market == "sale" else 5e6))
    deposit_bucket = round(row.deposit / 5e6) if row.deposit else 0
    raw = "|".join([row.market, row.city, _key(row.neighborhood), str(area), str(price_bucket), str(deposit_bucket)])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def normalize(row: dict, *, today: date) -> tuple[Listing | None, str | None]:
    source = _SOURCE.get(_key(str(row.get("source") or "")))
    if not source:
        return None, "unknown source"
    city = city_name(row.get("city"))
    if not city:
        return None, "outside scope city"
    market = market_name(row.get("market"))
    if not market:
        return None, "unknown market"
    area = parse_number(row.get("area"))
    if area is None or not 10 <= area <= 3000:
        return None, "invalid area"
    price = parse_amount(row.get("price"))
    deposit = parse_amount(row.get("deposit")) or 0
    if price is None or price < 0 or deposit < 0 or price > 1e15 or deposit > 1e15:
        return None, "invalid price"
    if market == "rent" and price == 0 and deposit == 0:
        return None, "empty rental price"
    if market == "sale":
        if price <= 0:
            return None, "empty sale price"
        deposit = 0
    age = parse_number(row.get("age"))
    if age is not None and not 0 <= age <= 150:
        age = None
    observed = parse_date(row.get("observed"))
    if observed is None:
        return None, "missing date"
    if observed > today:
        return None, "future date"
    if (today - observed).days > 730:
        return None, "stale"
    listing = Listing(
        source=source,
        source_id=clean_text(row.get("source_id"), 80),
        market=market,
        city=city,
        neighborhood=neighborhood_name(city, row.get("neighborhood")),
        address=sanitize_address(row.get("address")),
        area=area,
        age=age,
        parking=parse_bool(row.get("parking")),
        price=price,
        deposit=deposit,
        observed=observed,
        reference=clean_text(row.get("reference"), 200),
    )
    return listing, None


def qualify(
    raw_rows: list[dict], *, today: date, min_quality: int = MIN_QUALITY_DEFAULT, limit: int | None = None,
) -> tuple[list[Listing], list[Rejection], dict]:
    normalized: list[Listing] = []
    rejections: list[Rejection] = []
    for index, raw in enumerate(raw_rows, start=2):
        listing, reason = normalize(raw, today=today)
        if listing is None:
            rejections.append(Rejection(index, reason or "invalid"))
        else:
            normalized.append(listing)

    medians: dict[tuple[str, str], float] = {}
    for city in REGIONS:
        for market in ("sale", "rent"):
            values = [row.price / row.area for row in normalized
                      if row.city == city and row.market == market and row.area and row.price > 0]
            if values:
                medians[(city, market)] = median(values)

    scored: list[Listing] = []
    for row in normalized:
        reference = medians.get((row.city, row.market), 0)
        if reference and row.price > 0 and not 0.25 <= (row.price / row.area) / reference <= 4:
            rejections.append(Rejection(0, "price per sqm outlier"))
            continue
        score = quality_score(row, medians, today)
        if score < min_quality:
            rejections.append(Rejection(0, "below quality threshold"))
            continue
        scored.append(replace(row, quality=score))

    unique: dict[str, Listing] = {}
    duplicates = 0
    for row in sorted(scored, key=lambda item: (-item.quality, -SOURCE_PRIORITY[item.source], -item.observed.toordinal())):
        key = _identity(row)
        if key in unique:
            duplicates += 1
            continue
        unique[key] = row

    ranked = sorted(unique.values(), key=lambda item: (-item.quality, -item.observed.toordinal(), item.city))
    if limit is not None:
        ranked = ranked[:limit]
    summary = {
        "rows_read": len(raw_rows),
        "accepted": len(ranked),
        "rejected": len(rejections),
        "duplicates_removed": duplicates,
        "rejection_reasons": _count(item.reason for item in rejections),
        "by_city": _count(row.city for row in ranked),
        "by_source": _count(row.source for row in ranked),
        "by_market": _count(row.market for row in ranked),
        "average_quality": round(sum(row.quality for row in ranked) / len(ranked), 1) if ranked else 0,
        "median_price_per_sqm": {
            f"{city}:{market}": round(value) for (city, market), value in medians.items()
        },
    }
    return ranked, rejections, summary


def _count(values) -> dict[str, int]:
    result: dict[str, int] = {}
    for value in values:
        result[value] = result.get(value, 0) + 1
    return dict(sorted(result.items()))


def snapshot_payload(listings: list[Listing], summary: dict, *, today: date) -> dict:
    return {
        "schema": 1,
        "generated_at": today.isoformat(),
        "policy": "operator-supplied authorised exports only; no live scraping",
        "summary": summary,
        "listings": [{**asdict(row), "observed": row.observed.isoformat()} for row in listings],
    }


def decision_csv_rows(listings: list[Listing]) -> list[dict]:
    """Map qualified listings to the observation feed accepted by import_decision_feeds."""
    return [{
        "provider": row.source,
        "kind": "listing",
        "market": row.market,
        "city": row.city,
        "neighborhood": row.neighborhood or row.city,
        "key": row.source_id or _identity(row),
        "observed": row.observed.isoformat(),
        "reference": row.reference or f"export:{row.source}",
        "amount": str(round(row.price)),
        "area": str(row.area),
        "age": "" if row.age is None else str(row.age),
        "parking": "" if row.parking is None else "yes" if row.parking else "no",
        "deposit": str(round(row.deposit)) if row.market == "rent" else "0",
    } for row in listings]
