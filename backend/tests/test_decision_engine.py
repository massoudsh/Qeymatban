import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from app.ml.decision import Observation, Outcome, decide
from app.scripts.build_decision_demo import OUTPUT, demo
from app.scripts.import_decision_feeds import load_snapshot, observation, outcome, write_snapshot

TODAY = date(2026, 12, 15)


def row(key, *, provider="registry", kind="contract", amount=12e9, **changes):
    sample = Observation(provider, kind, "sale", "تهران", "پونک", key, TODAY - timedelta(days=10), "example", amount, 80)
    return replace(sample, **changes)


def run(rows, outcomes=None, **changes):
    values = dict(mode="buy", city="تهران", neighborhood="پونک", area=80, age=None, parking=None, offer=None, today=TODAY)
    return decide(rows, outcomes or [], **(values | changes))


class DecisionEngineTests(unittest.TestCase):
    def setUp(self):
        self.contracts = [row(str(i), amount=(11 + i) * 1e9) for i in range(3)]

    def test_orders_range_and_classifies_offer(self):
        result = run(self.contracts, offer=17e9)
        self.assertTrue(result["supported"])
        self.assertLess(result["low"], result["mid"])
        self.assertLess(result["mid"], result["high"])
        self.assertEqual(result["action"], "above")
        self.assertEqual(run(self.contracts, offer=9e9)["action"], "below")
        self.assertEqual(run(self.contracts, mode="price")["action"], "reference")

    def test_filters_stale_future_wrong_market_and_outside_area(self):
        rejected = [row("stale", observed=TODAY - timedelta(days=271)), row("future", observed=TODAY + timedelta(days=1)),
                    row("wrong-market", market="rent"), row("outside-area", area=190), row("other-city", city="مشهد")]
        self.assertEqual(run(self.contracts + rejected), run(self.contracts))

    def test_listing_only_refused_and_listing_influence_is_capped(self):
        asking = [row(str(i + 10), provider=f"feed-{i}", kind="listing", amount=60e9) for i in range(30)]
        self.assertIsNone(run(asking)["mid"])
        sources = run(self.contracts + asking)["sources"]
        self.assertLessEqual(sum(item["weight"] for item in sources if item["kind"] == "listing"), .202)

    def test_duplicate_listing_cannot_override_same_contract(self):
        asking = row("0", provider="feed", kind="listing", amount=60e9)
        self.assertEqual(run(self.contracts + [asking]), run(self.contracts))
        doubled = self.contracts[:2] * 5
        self.assertFalse(run(doubled)["supported"])

    def test_official_series_is_displayed_without_biasing_price(self):
        official = row("index", provider="statistics", kind="statistics", amount=.40, neighborhood="", area=0)
        result = run(self.contracts + [official])
        self.assertEqual(result["mid"], run(self.contracts)["mid"])
        self.assertEqual(result["context"][0]["scope"], "city")
        self.assertEqual(result["context"][0]["change"], .40)

    def test_calibration_is_bounded_and_only_uses_prior_verified_outcomes(self):
        brokers = [row("broker-file", provider="broker", kind="broker")]
        data = self.contracts + brokers
        outcomes = [Outcome("broker", "sale", str(i), TODAY - timedelta(days=20), TODAY - timedelta(days=10),
                            12e9, 12e9, "verified-example") for i in range(8)]
        def weight(result):
            return next(source["weight"] for source in result["sources"] if source["kind"] == "broker")

        self.assertEqual(weight(run(data, outcomes[:7])), weight(run(data)))
        self.assertGreater(weight(run(data, outcomes)), weight(run(data)))
        inaccurate = [replace(item, predicted=20e9) for item in outcomes]
        self.assertLess(weight(run(data, inaccurate)), weight(run(data)))
        future = [replace(item, closed_on=TODAY) for item in outcomes]
        self.assertEqual(weight(run(data, future)), weight(run(data)))

    def test_rent_compares_deposit_adjusted_rent(self):
        leases = [replace(entry, market="rent", amount=20e6, deposit=1e9) for entry in self.contracts]
        result = run(leases, mode="rent", offer=20e6, deposit=1e9)
        self.assertEqual(result["mid"], 50_000_000)
        self.assertEqual(result["offer"], 50_000_000)
        self.assertEqual(result["action"], "within")

    def test_import_can_stage_multiple_sources_and_read_them_back(self):
        lease = replace(self.contracts[0], amount=0, market="rent", parking=False, age=0, deposit=1e9)
        verified = Outcome("registry", "rent", "0", TODAY - timedelta(days=20), lease.observed, 30e6, 32e6, "audit")
        with TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "snapshot.json"
            write_snapshot(path, [lease], [verified])
            self.assertEqual(load_snapshot(path), ([lease], [verified]))
            with self.assertRaisesRegex(ValueError, "duplicate provider outcome"):
                write_snapshot(path, [lease], [verified, verified])
            self.assertEqual(load_snapshot(path), ([lease], [verified]))

    def test_import_rejects_nonfinite_price_and_looks_only_at_past_outcomes(self):
        source = dict(provider="feed", kind="listing", market="sale", city="تهران", neighborhood="پونک", key="1",
                      observed="2026-12-10", reference="feed-code", amount="NaN", area="۸۰")
        with self.assertRaises(ValueError):
            observation(source)
        listing = observation(source | {"amount": "۱۲٬۰۰۰٬۰۰۰٬۰۰۰"})
        self.assertEqual(listing.amount, 12e9)
        with self.assertRaisesRegex(ValueError, "prediction must predate close"):
            outcome(dict(provider="feed", market="sale", key="1", predicted_on="2026-12-11", closed_on="2026-12-10"))

    def test_demo_matches_checked_in_output(self):
        import json

        self.assertEqual(demo(), json.loads(OUTPUT.read_text(encoding="utf-8")))
