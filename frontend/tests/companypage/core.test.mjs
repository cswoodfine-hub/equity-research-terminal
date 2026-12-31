import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../../components/companypage/core.js";
import {eventWords, lane} from "../../components/companypage/events.js";

const {returns, smooth} = C;

const five = C.toBars([
  ["2026-12-24 09:30", 10, 11, 9, 10.5, 100], ["2026-12-24 09:35", 10.5, 12, 10, 11, 50],
  ["2026-12-24 09:45", 11, 11.5, 8, 9, 25], ["2026-12-28 09:30", 9, 9.5, 8.5, 9.2, 10],
]);
const day = C.toBars([["2026-12-24", 10, 12, 8, 9, 175], ["2026-12-28", 9, 9.5, 8.5, 9.2, 10],
  ["2026-12-29", 9.2, 10, 9, 9.8, 20], ["2027-01-04", 9.8, 11, 9.7, 10.9, 30]]);

test("a longer bar keeps the first open, the last close, the extremes and all the volume", () => {
  const q = C.barsFor("15m", {day, hour: [], five});
  assert.equal(q.length, 3);
  assert.deepEqual([q[0].o, q[0].h, q[0].l, q[0].c, q[0].v], [10, 12, 9, 11, 150]);
  const w = C.barsFor("week", {day, hour: [], five});
  assert.deepEqual(w.map((b) => [b.d, b.c]), [["2026-12-24", 9], ["2026-12-29", 9.8], ["2027-01-04", 10.9]]);
  assert.deepEqual(C.barsFor("month", {day}).map((b) => b.d), ["2026-12-29", "2027-01-04"]);
  assert.equal(day[0].v, 175);                       // the bars it was made from are untouched
});

test("a four-hour bar is counted from the session's own open", () => {
  const hour = C.toBars(["09:30", "10:30", "11:30", "12:30", "13:30", "14:30"].map((h, i) => [`2026-12-24 ${h}`, i, i, i, i, 1]));
  assert.deepEqual(C.barsFor("4h", {hour}).map((b) => b.v), [4, 2]);
});

test("a bar with no close is left out and nothing is made up for it", () => {
  assert.deepEqual(C.toBars([["2026-12-24", 1, 2, 0, null, 5]]), []);
  assert.equal(C.toBars([["2026-12-24", null, null, null, 3, null]])[0].v, null);
});

test("a moment and its place among the bars undo each other, past both ends too", () => {
  for (const t of [day[0].t - 5000, day[1].t + 300, day[3].t, day[3].t + 9000]) {
    assert.ok(Math.abs(C.timeAt(day, C.indexAt(day, t)) - t) < 1e-6);
  }
});

test("a range takes the bars since its first day, and is offered only where held", () => {
  assert.equal(C.barsInRange(five, "1D"), 1);
  assert.equal(C.barsInRange(five, "5D"), 4);
  const long = C.toBars([["2016-12-24", 1, 1, 1, 1, 1], ["2026-12-24", 1, 1, 1, 1, 1]]);
  assert.ok(C.rangesHeld(long).includes("10Y"));
  assert.ok(!C.rangesHeld(day).includes("5Y"));
});

test("the sector stands beside each day at its last close, and is nothing before the first", () => {
  const s = C.withSector([{d: "2026-12-22"}, {d: "2026-12-24"}, {d: "2026-12-28"}], [["2026-12-23", 1], ["2026-12-24", 2]]);
  assert.deepEqual(s.map((b) => b.s), [null, 2, 2]);
});

test("a measured move reads the same whichever end was drawn first", () => {
  const p = [C.dayMinutes("2026-12-24"), 10], q = [C.dayMinutes("2026-12-29"), 11], held = C.withSector(day, [["2026-12-24", 100], ["2026-12-29", 102]]);
  for (const m of [C.measure(p, q, held), C.measure(q, p, held)]) {
    assert.equal(m.days, 5);
    assert.ok(Math.abs(m.change - 0.1) < 1e-9 && Math.abs(m.sector - 0.02) < 1e-9);
  }
});

test("figures carry a true minus and no sign on nothing", () => {
  assert.equal(C.pct(-0.0123), "\u22121.2%");
  assert.equal(C.pct(0.0001), "0.0%");
  assert.equal(C.price(0.024), "0.0240");
  assert.equal(C.dayWords("2026-12-07"), "7 Dec 2026");
  assert.equal(C.esc('<a href="x">'), "&#60;a href=&#34;x&#34;&#62;");
});

test("a scale's steps are round and printed with the decimals they need", () => {
  assert.equal(C.niceStep(100, 5), 20);
  assert.equal(C.decimalsFor(2.5), 1);
  assert.equal(C.decimalsFor(20), 0);
});

test("a return is the price's own, with the sector's where both ends have one", () => {
  assert.equal(returns([["a", 1, null]]), null);
  const r = returns([["a", 100, 50], ["b", 126, 55]]);
  assert.ok(Math.abs(r.own - 0.26) < 1e-9 && Math.abs(r.sector - 0.1) < 1e-9);
  assert.equal(returns([["a", 100, null], ["b", 126, 55]]).sector, null);
});

test("a smoothed line never leaves the range of its points", () => {
  const ys = [...smooth([[0, 10], [10, 10], [20, 0], [30, 0], [40, 8]]).matchAll(/-?[\d.]+ (-?[\d.]+)/g)].map((m) => +m[1]);
  assert.ok(Math.min(...ys) >= 0 && Math.max(...ys) <= 10);
});

test("days too close to tell apart share one mark, the one that matters most first", () => {
  const mark = (x, kind, label) => ({e: {kind, label, date: "2026-12-07", text: "", url: ""}, x});
  const got = lane([mark(130, "readout", "Beta met"), mark(125, "results", "Q3 results"), mark(400, "deal", "Gamma")], 20);
  assert.deepEqual(got.map((c) => c.all.map((m) => m.e.label)), [["Beta met", "Q3 results"], ["Gamma"]]);
  assert.equal(got[0].x, 127.5);
  assert.equal(lane([mark(100, "deal", "a"), mark(115, "deal", "b"), mark(130, "deal", "c")], 20).length, 2);   // no run-on
  const many = eventWords(Array.from({length: 7}, (_, i) => mark(i, "deal", `D${i}`)), () => [0.021, true]);
  assert.ok(many.includes("D4") && !many.includes("D5") && many.includes("and 2 more"));
  assert.ok(eventWords(got[1].all, () => [-0.03, false]).includes("next session"));
});
