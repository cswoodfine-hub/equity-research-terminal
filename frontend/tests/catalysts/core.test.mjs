import test from "node:test";
import assert from "node:assert/strict";
import * as K from "../../components/catalysts/core.js";

const row = (id, over = {}) => ({
  id,
  q: "Q1 2027",
  day: ["2027-02", 0],
  when: "Feb 2027",
  drug: "Drug " + id,
  ph: "Ph 3",
  area: "Oncology",
  ...over,
});
const priced = (id, gain, risk, over = {}) => row(id, { g: { gain, risk, p: 0.6 }, ...over });
const company = (rows) => ({ t: "AAA", cur: "$", today: "2026-12-29", rows, rng: { phases: {} } });
const open = (c, over = {}) => K.hold(c, { ...K.fresh(c), ...over });

test("a company opens on its biggest readouts, whichever way they cut", () => {
  const c = company([priced("a", 1, -2), priced("b", 3, -1), row("c"), priced("d", 0.5, -9)]);
  open(c);
  assert.equal(K.S.id, "d");
  assert.deepEqual(
    K.picked().map((r) => r.id),
    ["d", "b", "a", "c"],
  );
  assert.equal(K.S.show, "all"); // few carry a value, so all are listed
});

test("the list can be cut to the valued ones, an area, a month or a quarter", () => {
  const c = company([
    priced("a", 1, -2),
    row("b", { area: "Neurology", day: ["2027-05", 0] }),
    row("c", { od: true }),
    row("d", { day: null }),
  ]);
  open(c, { show: "priced" });
  assert.deepEqual(
    K.picked().map((r) => r.id),
    ["a"],
  );
  open(c, { area: "Neurology" });
  assert.deepEqual(
    K.picked().map((r) => r.id),
    ["b"],
  );
  open(c, { month: "2027-Q1" });
  assert.deepEqual(
    K.picked().map((r) => r.id),
    ["a"],
  );
  assert.deepEqual(c.rows.map(K.slot), ["2027-02", "2027-05", "od", "later"]);
});

test("every row is on exactly one page", () => {
  const rows = Array.from({ length: 31 }, (_, i) => row(String(i), { q: "Q" + (i % 4) }));
  const pages = K.paged(rows, 200, 20, 12);
  assert.deepEqual(pages.flat(), rows);
  assert.ok(pages.every((p) => p.length));
  assert.deepEqual(K.paged([], 200, 20), [[]]);
});

test("an amount below nought keeps its sign and nought has none", () => {
  open(company([row("a")]));
  assert.equal(K.signed(-0.09), "−$0.09");
  assert.equal(K.signed(49.79), "$49.79");
  assert.equal(K.signed(-0.001), "$0.00");
  assert.equal(K.sg(0), "0.00");
  assert.equal(K.val(-0.09), "−0.09");
});

test("text from a source is escaped and only a web link is a link", () => {
  assert.equal(K.esc(`<b a="1">'&`), "&lt;b a=&quot;1&quot;&gt;&#39;&amp;");
  assert.equal(K.http("javascript:alert(1)"), null);
  assert.equal(K.http("https://a.example/?x=1&y=2"), "https://a.example/?x=1&amp;y=2");
});

test("a date is put in words and an accession number is not read as one", () => {
  assert.equal(K.plainDate("due 2027-03-05"), "due 5 Mar 2027");
  assert.equal(K.plainDate("in the filing, 0001171843-26-008183"), "in the filing");
  assert.equal(K.plainDate("the 10-Q (0001082554-26-000035): accepted"), "the 10-Q: accepted");
  assert.equal(K.plainDate(null), "");
});

test("the verdict is the odds, moved by the evidence unless the odds carry it already", () => {
  const r = (p, ph = "Ph 3") => ({ ph, g: { p } });
  assert.equal(K.verdict(r(0.5), null)[0], "Could go either way");
  assert.equal(K.verdict(r(0.61), { lean: 2 })[0], "Likely to pass");
  assert.equal(K.verdict(r(0.61), { lean: 2, in_odds: true })[0], "Leans to a pass");
  assert.equal(K.verdict(r(0.5), { lean: -2 })[0], "Likely to miss");
  assert.equal(K.verdict(r(0.9, "FDA"), null)[0], "Likely to be approved");
  assert.equal(K.verdict(r(0.5), { lean: null })[0], "Too early to say");
  assert.equal(K.verdict({ ph: "Ph 2" }, null)[0], "Not in our value");
  assert.equal(K.verdict(r(0.2), { done: "Approved" })[0], "Approved");
});

test("the outcome can be recorded only where the book will take one", () => {
  assert.equal(K.recordable({ g: { rec: 0 } }), true);
  assert.equal(K.recordable({ g: {} }), false);
  assert.equal(K.recordable({}), false);
});
