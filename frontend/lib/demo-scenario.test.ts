import assert from "node:assert/strict";
import test from "node:test";
import data from "./decision-demo.json";
import { chartPositions, offerPosition, scenarioOffer } from "./demo-scenario";

for (const { subject, modes } of Object.values(data)) {
  for (const [mode, result] of Object.entries(modes)) {
    test(`${subject.neighborhood}: ${mode} presets match their labels`, () => {
      const { low, mid, high } = result;
      assert.ok(low !== null && mid !== null && high !== null);
      const range = { low, mid, high };
      const step = mode === "rent" ? 100_000 : 10_000_000;
      for (const preset of ["below", "within", "above"] as const) {
        const offer = scenarioOffer(range, result.offer ?? mid, preset, step);
        assert.equal(offerPosition(range, offer), preset);
        const positions = chartPositions(range, offer);
        assert.ok(positions.offer !== null && positions.offer > 0 && positions.offer < 100);
        assert.equal(offerPosition({ low: positions.low, mid: positions.mid, high: positions.high }, positions.offer), preset);
      }
      if (result.offer !== null) {
        assert.equal(offerPosition(range, scenarioOffer(range, result.offer, "example", step)), result.action);
      }
    });
  }
}

test("range endpoints count as inside and a reference-only chart has no offer marker", () => {
  const range = { low: 10, mid: 16, high: 18 };
  assert.equal(offerPosition(range, 10), "within");
  assert.equal(offerPosition(range, 18), "within");
  const chart = chartPositions(range, null);
  assert.equal(chart.offer, null);
  assert.ok(chart.mid - chart.low > chart.high - chart.mid);
});
