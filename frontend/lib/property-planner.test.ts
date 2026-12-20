import assert from "node:assert/strict";
import test from "node:test";
import { blankProperty, costs, emptyPlanner, headroom, isReady, parseNumber, restorePlanner } from "./property-planner";

test("cash purchase separates initial costs from monthly costs and calculates price per metre", () => {
  assert.deepEqual(costs({ ...blankProperty(), price: 6000, area: 100, upfront: 50, monthly: 2 }, "buy", 3), {
    entry: 6050, monthly: 2, equivalent: null, firstYear: 6074, perMetre: 60,
  });
});

test("rent distinguishes the refundable deposit from monthly payments and conversion", () => {
  const option = { ...blankProperty(), price: 12, deposit: 800, monthly: 2, upfront: 5 };
  assert.deepEqual(costs(option, "rent", 3), { entry: 805, monthly: 14, equivalent: 38, firstYear: 973, perMetre: null });
  const noConversion = costs(option, "rent", 0);
  assert.equal(noConversion.equivalent, 14);
  assert.equal(noConversion.firstYear, 973);
});

test("headroom distinguishes a budget shortfall, exact match and unset limit", () => {
  assert.equal(headroom(50, 60), -10);
  assert.equal(headroom(60, 60), 0);
  assert.equal(headroom(0, 60), null);
});

test("rental options can be deposit-only; incomplete purchase options are excluded", () => {
  const option = { ...blankProperty(), deposit: 500 };
  assert.equal(isReady(option, "rent"), true);
  assert.equal(isReady(option, "buy"), false);
});

test("number input accepts local digits and rejects negative, ambiguous or oversized values", () => {
  for (const raw of ["۱۲٫۵", "١٢.٥", "12.5"]) assert.equal(parseNumber(raw, 100), 12.5);
  assert.equal(parseNumber("٫۵", 100), 0.5);
  assert.equal(parseNumber("", 100), 0);
  for (const raw of ["1e2", "۱٬۲۳۴", "-1", "101", "0.0009"]) assert.equal(parseNumber(raw, 100), null);
});

test("saved plans are bounded, versioned and tolerate corrupted storage", () => {
  for (const raw of [null, "!", "null", '{"version":2}', '{"version":1,"options":{}}']) assert.deepEqual(restorePlanner(raw), emptyPlanner());
  const raw = JSON.stringify({ version: 1, options: [...Array(4)].map(() => ({ name: "x".repeat(90), deposit: -7, price: "50", demo: true })), budget: { cash: 500, depositRate: 0 } });
  const plan = restorePlanner(raw);
  assert.equal(plan.options.length, 3);
  assert.deepEqual(plan.options[0], { ...blankProperty(), name: "x".repeat(60), demo: true });
  assert.deepEqual(plan.budget, { cash: 500, monthly: 0, depositRate: 0 });
});
