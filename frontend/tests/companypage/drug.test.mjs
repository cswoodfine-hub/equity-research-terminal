import test from "node:test";
import assert from "node:assert/strict";
import {packed, salesYears} from "../../components/companypage/core.js";

const row = (h, head) => ({h, head});

test("a list turns pages rather than running past its panel, and loses nothing", () => {
  const items = Array.from({length: 7}, (_, i) => ({h: 10, i}));
  const pages = packed(items, 35);
  assert.deepEqual(pages.map((p) => p.length), [3, 3, 1]);
  assert.deepEqual(pages.flat().map((q) => q.i), [0, 1, 2, 3, 4, 5, 6]);
});
test("a heading goes over with the rows under it", () => {
  const pages = packed([row(10, true), row(10), row(10), row(10, true), row(10), row(10)], 45);
  assert.deepEqual(pages.map((p) => p.map((q) => Boolean(q.head))), [[true, false, false], [true, false, false]]);
});
test("an item taller than the panel still has a page", () => assert.equal(packed([row(90), row(10)], 40).length, 2));

test("a year nobody filed is a gap in the chart, not a nought", () => {
  const ys = salesYears({past: [[2022, 100], [2024, 120]], ahead: [[2025, 130]]});
  assert.deepEqual(ys.map((q) => [q.y, q.v]), [[2022, 100], [2023, null], [2024, 120], [2025, 130]]);
  assert.deepEqual(ys.map((q) => q.past), [true, true, true, false]);
});
test("the chart stops when the forecast has stopped selling", () => {
  const ys = salesYears({past: [], ahead: [[2027, 0], [2028, 500], [2029, 1000], [2030, 1], [2031, 0]]});
  assert.deepEqual(ys.map((q) => q.y), [2028, 2029]);
});
