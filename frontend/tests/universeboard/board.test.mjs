import test from "node:test";
import assert from "node:assert/strict";
import {existsSync, readFileSync} from "node:fs";
import * as K from "../../components/universeboard/core.js";

// The payloads come from the Python builders: test_universe_board_view.py writes them.
const dir = process.env.ER_BOARD_DIR;
const held = dir && existsSync(`${dir}/board.json`);
const load = (name) => JSON.parse(readFileSync(`${dir}/${name}.json`, "utf8"));
const skip = held ? false : "run by backend/tests/test_universe_board_view.py";
const BAD = /NaN|undefined|Infinity|\bnull\b|—/;

const small = () => ({engine: "biotech", order: ["A", "B"], dates: ["2026-12-21", "2026-12-22", "2026-12-23"],
  today: "2026-12-28", starts: {y: "2026-12-21", w: "2026-12-21"}, bench: {week: .01, closes: [["2026-12-21", 50], ["2026-12-23", 55]]},
  market: [], stories: [], sector: [], stakes: [], watch: [], days: [], late: [],
  cos: {A: {cl: [10, 11, 12], w: .2, y: .1, nw: 1}, B: {cl: [20, 20, 18], w: -.1, y: null, nw: 3, nx: {iso: "2027-01-01"}}}});

test("a missing figure is said to be missing and is never a zero", () => {
  assert.equal(K.pc(null), "no data");
  assert.equal(K.pc(-.0504), "−5.0%");
  assert.equal(K.pc(1.283), "+128%");
  assert.equal(K.heat2(null, .1), "transparent");
});

test("the index is the plain average of closes set to 100 on the first day", () => {
  K.use(small()); K.S.w = "y";
  const i = K.idx();
  assert.deepEqual(i.avg.map((v) => +v.toFixed(2)), [100, 105, 105]);
  assert.deepEqual(i.b.map((v) => +v.toFixed(2)), [100, 100, 110]);     // a day with no close carries the last
  assert.deepEqual(i.k, [100, 100, 100]);
});

test("the map's boxes fill the panel in proportion", () => {
  const out = K.treemap([{a: 6000}, {a: 3000}, {a: 1000}], 100, 100);
  assert.ok(Math.abs(out.reduce((q, b) => q + b.w * b.h, 0) - 10000) < 1e-6);
  out.forEach((b) => assert.ok(b.x >= -1e-9 && b.y >= -1e-9 && b.x + b.w <= 100.001 && b.y + b.h <= 100.001));
});

test("the board sorts as picked and counts who beat the sector fund", () => {
  K.use(small());
  K.S.sort = "w"; assert.deepEqual(K.boardRows(), {rows: ["A", "B"], ahead: 1});
  K.S.sort = "nw"; assert.deepEqual(K.boardRows(), {rows: ["B", "A"], ahead: -1});
  K.S.sort = "w";
});

test("a readout already past, or whose odds are settled, is not ahead", () => {
  const s = (d, p = .5) => ({t: "A", d, p, w: .1, f: -.1});
  K.use({...small(), stakes: [s("2026-12-01"), s("2027-01-05"), s("2027-02", 1), s("2028-06-01"), s("2030-01-01")]});
  assert.deepEqual(K.stakesAhead(1).map((x) => x.d), ["2027-01-05"]);
  assert.deepEqual(K.stakesAhead(2).map((x) => x.d), ["2027-01-05", "2028-06-01"]);
});

test("sector news leaves out our companies and what the week already told", () => {
  const n = (h, tk, tier = 2) => ({h, tk, tier, tone: "deal"});
  K.use({...small(), sector: [n("ours", ["A"]), n("told", []), n("minor", [], 4), n("new", ["ZZ"])]});
  assert.deepEqual(K.beyond([{si: 1}], 5).map((x) => x.h), ["new"]);
});

test("what a source wrote is escaped", () => {
  assert.equal(K.E('<img src="x">'), "&lt;img src=&quot;x&quot;&gt;");
});

test("a card draws for every company, while its read is on the way, failed or in", {skip}, async () => {
  const {card, strip} = await import("../../components/universeboard/card.js");
  const board = load("board"), detail = load("card");
  K.use(board);
  for (const t of board.order)
    for (const d of [null, {failed: true}, {...detail, t}, {t, ...{}}]) {
      const m = card(t, d);
      assert.equal((m.match(/class="kp[ "]/g) || []).length, 10, t);
      assert.ok(!BAD.test(m), `${t}: ${(m.match(new RegExp(`.{60}(${BAD.source}).{30}`)) || [])[0]}`);
      assert.ok(m.includes("data-cx") && !/Key insights|Comps</.test(m));   // Close, and no links to other tabs
    }
  assert.ok(board.order.every((t) => !BAD.test(strip(t))));
});

test("a company with nothing on file still has a card, a strip and a row", {skip}, async () => {
  const {card, strip} = await import("../../components/universeboard/card.js");
  const board = load("board"), t = board.order[0];
  board.cos[t] = {name: "Only a name", cl: [], nw: 0, news: [], sb: [0, 0, 0], cap: 0};
  K.use(board);
  for (const m of [card(t, null), card(t, {t}), strip(t)]) assert.ok(!BAD.test(m), m.match(/.{60}(NaN|undefined|null|Infinity).{20}/)?.[0]);
});

test("every panel draws at each window and each switch", {skip}, async () => {
  globalThis.getComputedStyle = () => ({fontSize: "12px"});
  const box = () => ({style: {}, children: [], classList: {add() {}, toggle() {}}, addEventListener() {}, setAttribute() {},
    getBoundingClientRect: () => ({top: 0, left: 0, width: 10, height: 10}), scrollHeight: 0, clientHeight: 100, offsetHeight: 90});
  globalThis.document = {documentElement: {}, body: box(), getElementById: box, querySelectorAll: () => [],
    createElement: () => ({getContext: () => ({measureText: (s) => ({width: s.length * 6})})})};
  const {P, cells} = await import("../../components/universeboard/panels.js");
  K.use(load("board"));
  for (const w of Object.keys(K.WINDOWS)) for (const col of ["move", "ours", "st"]) for (const wk of ["lead", "type"]) {
    Object.assign(K.S, {w, col, wk, yrs: col === "st" ? 1 : 2});
    for (const [name, draw] of Object.entries(P)) {
      const el = {...box(), innerHTML: "", querySelector: box, querySelectorAll: () => [], insertAdjacentHTML() {}, firstChild: box()};
      draw(el, 480, 200);
      assert.ok(el.innerHTML && !BAD.test(el.innerHTML), `${name} ${w} ${col}: ${el.innerHTML.match(/.{60}(NaN|undefined|null|Infinity|—).{20}/)?.[0]}`);
    }
    assert.ok(!BAD.test(cells()));
  }
});

test("what to watch keeps to its window, and what is late or just in is always there", () => {
  const w = (by, st = "ahead", k = 1) => ({by, st, k});
  K.use({...small(), watch: [w("2026-12-14", "landed", 3), w("2026-12-20", "due", 3), w("2027-01-10"), w("2027-02-20"), w("9999")]});
  assert.deepEqual(K.watching(30).map((r) => r.by), ["2026-12-14", "2026-12-20", "2027-01-10"]);
  assert.deepEqual(K.watching(90).map((r) => r.by), ["2026-12-14", "2026-12-20", "2027-01-10", "2027-02-20"]);
});

test("a short panel keeps the rows most worth a line, still in date order", () => {
  const rows = [["a", 1], ["b", 3], ["c", 1], ["d", 2], ["e", 3]].map(([x, k]) => ({x, k}));
  assert.deepEqual(K.worth(rows, 3).map((r) => r.x), ["b", "d", "e"]);
  assert.deepEqual(K.worth(rows, 4).map((r) => r.x), ["a", "b", "d", "e"]);
  // Four readouts do not crowd out the one meeting, and a row of little weight does not get in.
  const mixed = [["a", 3, "Data"], ["b", 3, "Data"], ["m", 2, "Management"], ["c", 3, "Data"], ["o", 1, "Ownership"]].map(([x, k, sig]) => ({x, k, sig, st: "ahead"}));
  assert.deepEqual(K.worth(mixed, 3).map((r) => r.x), ["a", "b", "m"]);
});

test("the sector's fortnight is told by day, whole or one kind", () => {
  const n = (h, d, kw) => ({h, d, kw, tk: [], tier: 3, tone: "deal"});
  K.use({...small(), sector: [n("a", "2026-12-28", "Trial"), n("b", "2026-12-28", "Deal"), n("c", "2026-12-24", "Trial")]});
  assert.deepEqual(K.sectorDays().map((d) => [d.d, d.rows.length]), [["2026-12-28", 2], ["2026-12-24", 1]]);
  assert.deepEqual(K.sectorDays("Trials").map((d) => d.rows.map((x) => x.h)), [["a"], ["c"]]);
});

test("the day strip, a day's list, the sector's and the calendar's draw whole and escaped", {skip}, async () => {
  const Q = await import("../../components/universeboard/panels.js");
  K.use(load("board"));
  const strip = Q.dayStrip();
  assert.equal((strip.match(/data-drop=/g) || []).length, 14);
  assert.equal((strip.match(/ disabled/g) || []).length, 13);          // a day with nothing cannot be pressed
  const day = Q.dayList("2026-09-22"), watch = Q.watchList();
  assert.ok(day.includes("−1.9%") && day.includes('href="https://x.test/2"') && !day.includes("<i>Zen"));
  assert.ok(watch.includes("FDA: Enspryng") && !watch.includes("<b>A list"));
  for (const m of [strip, day, watch, Q.sectorList(""), Q.sectorList("Trials")]) assert.ok(!BAD.test(m), m.match(/.{60}(NaN|undefined|null|Infinity|—).{20}/)?.[0]);
});
