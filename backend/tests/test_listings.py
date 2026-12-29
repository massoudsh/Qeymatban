from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

import pytest

from app.ml import listings
from app.scripts import import_listings

FIXTURE = Path(__file__).parent / "fixtures" / "listings-sari-babolsar-synthetic.csv"
TODAY = date(2026, 12, 29)


def _row(**overrides) -> dict:
    base = {
        "source": "sheypoor", "source_id": "A-1", "market": "sale", "city": "ساری",
        "neighborhood": "كوي قليچ", "address": "بلوار طالقانی، قلیچ", "area": "۹۵",
        "age": "8", "parking": "دارد", "price": "۳ میلیارد و ۵۰۰ میلیون", "deposit": "0",
        "observed": "2026-11-01", "reference": "https://example.test/a-1",
    }
    base.update(overrides)
    return base


def test_parsers_handle_persian_text():
    assert listings.parse_amount("۲ میلیارد و ۵۰۰ میلیون") == 2_500_000_000
    assert listings.parse_amount("850,000,000") == 850_000_000
    assert listings.parse_number("۱۲۰") == 120
    assert listings.parse_bool("ندارد") is False
    assert listings.parse_date("1404/09/08") == date(2025, 11, 29)
    assert listings.jalali_to_gregorian(1403, 1, 1) == date(2024, 3, 20)


def test_normalize_aliases_and_address_privacy():
    listing, reason = listings.normalize(_row(), today=TODAY)
    assert reason is None and listing is not None
    assert listing.city == "ساری"
    assert listing.neighborhood == "قلیچ"          # Arabic kaf/yeh + alias folded
    assert listing.area == 95 and listing.parking is True
    dirty = listings.sanitize_address("خیابان آزادی پلاک ۱۲ تلفن ۰۹۱۲۱۲۳۴۵۶۷ www.example.com")
    assert "0912" not in dirty and "www" not in dirty and "پلاک" not in dirty


@pytest.mark.parametrize(("change", "reason"), [
    ({"city": "تهران"}, "outside scope city"),
    ({"source": "unknown"}, "unknown source"),
    ({"area": "5"}, "invalid area"),
    ({"price": "0"}, "empty sale price"),
    ({"observed": "2020-01-01"}, "stale"),
    ({"observed": "2030-01-01"}, "future date"),
    ({"market": "barter"}, "unknown market"),
])
def test_invalid_rows_are_rejected(change, reason):
    listing, got = listings.normalize(_row(**change), today=TODAY)
    assert listing is None and got == reason


def test_duplicates_and_priority_keep_best_source():
    rows = [
        _row(source="classified", source_id="C-1"),
        _row(source="divar", source_id="D-1", observed="2026-12-01"),
        _row(source="office", source_id="O-1", observed="2026-11-20"),
    ]
    accepted, rejections, summary = listings.qualify(rows, today=TODAY)
    assert len(accepted) == 1 and not rejections
    assert accepted[0].source == "office"
    assert summary["duplicates_removed"] == 2


def test_synthetic_1000_fixture_passes_qualification():
    raw = import_listings.read_rows(FIXTURE, {})
    accepted, _, summary = listings.qualify(raw, today=TODAY, limit=1000)
    assert len(accepted) == 1000
    assert summary["duplicates_removed"] > 0
    assert set(summary["by_city"]) == {"ساری", "بابلسر"}
    assert summary["by_source"].keys() >= {"sheypoor", "divar", "classified", "office"}
    assert summary["average_quality"] >= 70
    assert all(row.quality >= listings.MIN_QUALITY_DEFAULT for row in accepted)
    assert all(row.city in {"ساری", "بابلسر"} for row in accepted)
    feed = listings.decision_csv_rows(accepted[:5])
    assert {"provider", "kind", "market", "city", "neighborhood", "key", "observed", "reference",
            "amount", "area", "age", "parking", "deposit"} <= set(feed[0])


def test_cli_import_emits_snapshot_and_decision_csv(tmp_path, monkeypatch):
    snapshot = tmp_path / "samples.json"
    feed = tmp_path / "feed.csv"
    monkeypatch.setattr(sys, "argv", [
        "import_listings", "--input", str(FIXTURE), "--output", str(snapshot),
        "--decision-csv", str(feed), "--limit", "1000", "--today", "2026-12-29",
    ])
    import_listings.main()
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    assert payload["schema"] == 1
    assert "no live scraping" in payload["policy"]
    assert payload["summary"]["accepted"] == 1000
    assert len(payload["listings"]) == 1000
    with feed.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1000 and rows[0]["kind"] == "listing"


def test_cli_rejects_oversized_rows_and_bad_map(tmp_path, monkeypatch):
    oversized = tmp_path / "many.csv"
    oversized.write_text("city\n" + "ساری\n" * (import_listings.MAX_ROWS + 1), encoding="utf-8")
    with pytest.raises(ValueError):
        import_listings.read_rows(oversized, {})
    with pytest.raises(SystemExit):
        import_listings.parse_overrides(["x=not-a-field"])
    assert import_listings.parse_overrides(["ستون قیمت=price"]) == {import_listings._header("ستون قیمت"): "price"}
