import test from "node:test";
import assert from "node:assert/strict";
import {panel as p, row, col, leaves, fresh, bare, shape, tidy, remove, put, move, swap, carry} from "../../components/tradingboard/tree.js";
import {READY, burns, priced} from "../../components/tradingboard/boards.js";
import {reached, PANELS as FUNNEL} from "../../components/tradingboard/opportunities.js";
import {aimInk, peersOf, PANELS as COMPANY} from "../../components/tradingboard/panels.js";
import {markdown} from "../../components/tradingboard/ask.js";
import {cost} from "../../components/tradingboard/kit.js";

const kinds = (n) => leaves(n).map((x) => x.p);
// Shares are relative, so a branch may add to any total; each child has to have one.
const sound = (n) => !!n.p || (n.k.length > 1 && n.w.length === n.k.length && n.w.every((w) => w > 0) && n.k.every(sound));

test("a panel taken off gives its space back and leaves no empty branch", () => {
  const b = row([60, 40], col([50, 50], p("price"), p("news")), p("ask"));
  const news = leaves(b)[1].id;
  assert.equal(shape(remove(b, news)), "r[60.0,40.0](price,ask)");
  const one = remove(row([50, 50], p("price"), p("ask")), 0);
  assert.deepEqual(kinds(one), ["price", "ask"]);
});

test("a panel put beside another splits its space, and a row inside a row is one row", () => {
  const b = row([60, 40], p("price"), p("ask")), on = leaves(b)[0].id;
  const right = put(b, on, p("news"), "r");
  assert.equal(shape(right), "r[30.0,30.0,40.0](price,news,ask)");
  assert.equal(shape(put(b, on, p("news"), "t")), "r[60.0,40.0](c[50.0,50.0](news,price),ask)");
});

test("moving a panel onto itself changes nothing, and elsewhere loses nothing", () => {
  const b = row([60, 40], col([50, 50], p("price"), p("news")), p("ask")), [price, news, ask] = leaves(b);
  assert.equal(move(b, price.id, price.id, "l"), b);
  assert.deepEqual(kinds(move(b, price.id, ask.id, "b")).sort(), ["ask", "news", "price"]);
  swap(news, ask);
  assert.deepEqual(kinds(b), ["price", "ask", "news"]);
});

test("a kept board has no ids, opens as fresh panels and carries its settings", () => {
  const b = row([60, 40], p("price", "AZN", {span: "3M"}), p("ask")), kept = bare(b);
  assert.deepEqual(kept.k[0], {p: "price", c: "AZN", o: {span: "3M"}});
  const again = fresh(kept);
  assert.equal(shape(again), shape(b));
  assert.notEqual(leaves(again)[0].id, leaves(b)[0].id);
  assert.equal(leaves(carry(b, row([50, 50], p("price", "AZN"), p("price"))))[0].o.span, "3M");
  assert.equal(tidy({t: "r", w: [], k: []}), null);
});

const whole = (over = {}) => ({whole: true, hold: {}, next: [1, 2, 3, 4, 5, 6], filings: [1], trendQ: [1], trendA: [1, 2],
  report: {report: {}, history: [1], drivers: [1, 2]}, paths: [], ...over});

test("every ready board fills its space with panels that exist, whatever is on file", () => {
  const known = new Set([...Object.keys(FUNNEL), ...Object.keys(COMPANY), "ask"]);
  const cases = [undefined, whole(), whole({hold: null, next: [], filings: [], trendQ: [], trendA: [], report: null}),
    whole({runway: {runway_months: 14, burn_annual: -9}, grow: {}, paths: [{r: [["d", 0.1]]}]})];
  for (const d of cases) for (const trust of [true, false]) for (const peers of [[], ["AAA"], ["AAA", "BBB", "CCC"]])
    for (const [name, make] of Object.entries(READY)) {
      const b = make(d, {trust, peers});
      assert.ok(sound(b), name);
      assert.deepEqual(kinds(b).filter((k) => !known.has(k)), [], name);
      assert.ok(leaves(b).length <= 12);
    }
});

test("a panel with nothing on file makes way, and only once the company is read", () => {
  const over = (d) => kinds(READY.Overview(d, {trust: true}));
  assert.ok(over(undefined).includes("owners") && over(whole()).includes("owners"));
  assert.ok(over(whole({hold: null})).includes("trades"));
  assert.ok(!kinds(READY.Results(whole({report: null}), {})).includes("results"));
  assert.ok(burns({runway: {runway_months: 9, burn_annual: -1}}) && !burns({runway: {runway_months: null}}) && !burns(null));
  assert.ok(priced({paths: [{r: [["d", 0.2]]}]}) && !priced({paths: [{r: [["d", 0.001]]}]}) && !priced(undefined));
});

test("the list is the moves that stopped short, furthest first, or all that reached a step", () => {
  const co = (st, d, trust = true) => ({trust, mv: {st, d}});
  const F = {co: {A: co(2, "2026-12-01"), B: co(4, "2026-12-01"), C: co(5, "2026-12-01"), D: co(1, "2026-12-01"),
    E: co(4, "2026-12-09"), F: {mv: null}}};
  assert.deepEqual(reached(F, null).map(([t]) => t), ["E", "B", "A"]);
  assert.deepEqual(reached(F, 4).map(([t]) => t), ["C", "E", "B"]);
  assert.deepEqual(reached(F, 0).map(([t]) => t).length, 5);
});

test("peers are the four closest in size on the same engine with a year of closes", () => {
  const c = Array(250).fill(1), of = (cap, e = "pharma", line = c) => ({cap, e, c: line});
  const A = {co: {ME: of(100), A: of(90), B: of(50), C: of(400), D: of(105), E: of(110), F: of(100, "biotech"), G: of(100, "pharma", [1])}};
  assert.deepEqual(peersOf(A, "ME", {}), ["D", "E", "A", "B"]);
  assert.deepEqual(peersOf(A, "ME", {peers: {ME: ["C"]}}), ["C"]);
});

test("an answer is drawn from the marks a model writes and nothing it writes is run", () => {
  assert.equal(markdown("## Read\n- **One**\n- two\n\n| a | b |\n|---|---|"),
    '<p><b>Read</b></p><ul><li><b>One</b></li><li>two</li></ul><p class="tr"><span>a</span><span>b</span></p>');
  const bad = markdown('<img src=x onerror=alert(1)> [x](javascript:alert(1)) [ok](https://example.com/a)');
  assert.ok(!bad.includes("<img") && !bad.includes('href="javascript'));
  assert.ok(bad.includes('href="https://example.com/a"'));
});

test("a price under a dollar keeps its places and none is drawn for no price", () => {
  assert.equal(cost(null), "");
  assert.equal(cost(0.0412), "0.041");
  assert.equal(cost(1234.5, true), "1,235");
  assert.equal(cost(12.3), "12.30");
});

test("our 12-month target is green above the price and red below it", () => {
  assert.equal(aimInk(110, 100), "#62B08F");
  assert.equal(aimInk(90, 100), "#E07C65");
});
