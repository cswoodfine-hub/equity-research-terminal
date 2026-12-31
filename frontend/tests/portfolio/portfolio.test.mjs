import test from "node:test";
import assert from "node:assert/strict";

// The drawings read the root's font size; the rest needs no page.
globalThis.document = { documentElement: {}, querySelector: () => null };
globalThis.getComputedStyle = () => ({ fontSize: "12px" });
globalThis.window = globalThis;
globalThis.innerWidth = 1440;
globalThis.requestAnimationFrame = () => 0;

const state = await import("../../components/portfolio/state.js");
const C = await import("../../components/portfolio/core.js");
const P = await import("../../components/portfolio/panels.js");
const H = await import("../../components/portfolio/sheets.js");
const { S, setData, fresh } = state;

const FY = [2026, 2027, 2028, 2029, 2030, 2031, 2032, 2033, 2034, 2035];
const same = v => FY.map(() => v);
const product = (id, name, over = {}) => ({
  id,
  name,
  gen: `${name}-ab`,
  area: "Oncology",
  appr: "2015-03-02",
  loe: "2031-09-08",
  vloe: null,
  basis: "drug substance patent",
  rev: 2,
  hist: { 2024: 1, 2025: 2 },
  g: 1,
  mv: [],
  nt: 0,
  st: [],
  ps: 10,
  peak: 3,
  py: 2030,
  my: 2031,
  fy: FY,
  fr: same(3),
  wacc: 0.08,
  share: 1,
  prov: [],
  regions: [],
  ...over,
});
const compound = (id, name, over = {}) => ({
  id,
  name,
  area: "Metabolic",
  ph: "Phase 3",
  n: 1,
  enr: 1,
  pts: 900,
  next: ["Phase 3 readout", "2027-06-30", false],
  mv: [],
  done: 0,
  st: [["NCT01", "A trial", "Phase 3", "Recruiting", "2027-06-30", 900]],
  ps: 4,
  pos: 0.5,
  up: 8,
  dn: -0.1,
  peak: 2,
  py: 2033,
  my: 2040,
  l0: 2028,
  fy: FY,
  fr: same(2),
  wacc: 0.09,
  ...over,
});
const company = (over = {}) => ({
  t: "AAA",
  name: "Alpha <b>",
  day: "2026-12-29",
  first: 2026,
  end: 2035,
  y0: 2025,
  fx: null,
  none: "",
  failed: [],
  waiting: [],
  mk: [1, 10],
  pp: [1, 4, 8],
  tot: { 2024: 1.5, 2025: 2.5 },
  products: [product(1, "Bigdrug")],
  compounds: [compound(2, "Nextdrug")],
  lines: [],
  risk: [[2031, 2]],
  riskTot: 2,
  late: 1,
  due: null,
  loose: [],
  slipDays: 30,
  medY: 2024,
  typical: null,
  payer: null,
  pal: { 1: "#4C9A7A" },
  area: { Oncology: "#111111", Metabolic: "#222222" },
  short: {},
  tier: "Tier 2",
  ...over,
});
const use = over => {
  Object.assign(S, { side: "m", chose: false, by: "product", shape: "wave", pipe: "odds", med: "d" });
  setData(company(over));
  fresh();
};
const total = y => {
  const { ys, se } = P.buildSeries();
  return C.sum(se.map(s => s.v[ys.indexOf(y)]));
};

test("the build adds up: reported to the company's total, forecast to products plus pipeline at its odds", () => {
  use();
  assert.equal(total(2025), 2.5); // the half the filing gives to no product is drawn as "Not split out"
  assert.equal(total(2030), 3 + 2 * 0.5);
  S.pipe = "all";
  assert.equal(total(2030), 3 + 2);
  S.pipe = "off";
  assert.equal(total(2030), 3);
});

test("a drug the company total leaves out is on the page and in no sum", () => {
  use({ products: [product(1, "Bigdrug"), product(3, "Dealdrug", { nc: 1 })] });
  assert.equal(total(2030), 4);
  assert.match(P.prodCard(product(3, "Dealdrug", { nc: 1 })), /not in the total/);
});

test("a partnered drug is drawn at the company's share on both sides of the forecast", () => {
  const p = product(1, "Shared", { share: 0.5, hist: { 2025: 2 }, whole: 6 });
  use({ products: [p] });
  assert.equal(C.own(p, 2025), 1);
  assert.equal(total(2025), 2.5);
  assert.match(H.prodSheet(p), /50%; the whole drug peaks at \$6\.0bn/);
});

test("the years come from the data, and the build stops where a forecast does", () => {
  use();
  assert.deepEqual(state.HY, [2021, 2022, 2023, 2024, 2025]);
  assert.equal(state.FY[state.FY.length - 1], 2035);
  setData(company({ day: "2028-02-01", first: 2028, end: 2050 }));
  assert.deepEqual([state.HY[0], state.FY[0], state.FY[state.FY.length - 1]], [2023, 2028, 2038]);
});

test("a company opens on the side its value is on, until the reader picks one", () => {
  use({ mk: [1, 1], pp: [1, 9, 12] });
  assert.equal(S.side, "p");
  S.chose = true;
  S.side = "m";
  fresh();
  assert.equal(S.side, "m");
  setData(company({ products: [], mk: [0, 0] }));
  fresh();
  assert.equal(S.side, "p");
});

test("one date in every place: what the forecast uses, else what the register lists", () => {
  use();
  assert.equal(C.loeOf({ vloe: "2030-01-01", loe: "2035-01-01" }), "2030-01-01");
  assert.equal(C.day("2030-12-31"), "2030");
  assert.equal(C.day("2030-09-08"), "Sep 2030");
  assert.equal(C.opened({ loe: "2020-05-01" }), true);
});

test("the odds take their colour from the level", () => {
  assert.match(P.oddsC(0.7), /upt/);
  assert.match(P.oddsC(0.4), /flag/);
  assert.match(P.oddsC(0.39), /down/);
});

test("figures read as they are: nothing missing becomes a nought", () => {
  assert.equal(C.bn(null), "");
  assert.equal(C.bn(0), "$0");
  assert.equal(C.bn(0.0001), "<$1mm");
  assert.equal(C.bn(-1.25), "$−1.3bn");
  assert.equal(C.pc(null), "");
  assert.equal(C.pc(0.12), "+12%");
  assert.equal(C.pc(1507.12), "1,508×");
});

test("every name from the book is escaped", () => {
  const x = '<img src=x onerror="1">';
  use({
    name: x,
    products: [product(1, x, { gen: x, area: x })],
    compounds: [compound(2, x, { area: x })],
    fx: [x, 1.2, x],
    failed: [x],
    waiting: [x],
    none: x,
  });
  for (const side of ["m", "p"]) {
    S.side = side;
    const page = P.strip() + (side === "m" ? P.marketed() : P.pipeline());
    assert.doesNotMatch(page, /<img/);
  }
  const box = { clientHeight: 300, clientWidth: 600, dataset: {}, classList: { add() {}, toggle() {} } };
  S.side = "m";
  for (const k of ["build", "loe", "med", "cards"])
    assert.doesNotMatch(P.DRAW[k](600, 300, box) || "", /<img/, k);
  S.side = "p";
  P.DRAW.map(600, 300, box);
  assert.doesNotMatch(box.innerHTML + P.DRAW.road(600, 300) + P.DRAW.cards(600, 300, box), /<img/);
  assert.doesNotMatch(H.prodSheet(state.D.products[0]) + H.compSheet(state.D.compounds[0]), /<img/);
  for (const k of Object.keys(H.TAB)) assert.doesNotMatch(H.tableSheet(k), /<img/, k);
});

test("a company with nothing on file is still a page", () => {
  use({
    products: [],
    compounds: [],
    tot: {},
    risk: [],
    riskTot: 0,
    mk: [0, 0],
    pp: [0, 0, null],
    none: "Nothing on the market.",
  });
  const box = { clientHeight: 300, clientWidth: 600, dataset: {}, classList: { add() {}, toggle() {} } };
  S.side = "m";
  const m =
    P.strip() + P.marketed() + P.DRAW.build(600, 300) + P.DRAW.loe(600, 300, box) + P.DRAW.med(600, 300, box);
  assert.match(m, /Nothing on the market/);
  S.side = "p";
  const p =
    P.strip() +
    P.pipeline() +
    P.DRAW.cards(600, 300, box) +
    P.DRAW.road(600, 300) +
    P.DRAW.gap(600, 300, box);
  assert.doesNotMatch(m + p, /NaN|undefined|Infinity/);
});

test("a read that failed or is still coming is named", () => {
  use({ failed: ["the trials"], waiting: [] });
  assert.match(P.strip(), /Some figures did not load/);
  use({ waiting: ["Medicare access"] });
  assert.match(P.strip(), /Still filling in/);
  use();
  assert.doesNotMatch(P.strip(), /did not load|filling in/);
});

test("the access view carries the library's statement and what it covers", () => {
  use({
    products: [product(1, "Bigdrug", { pay: [2024, 900, 5000, 200, 285, 40] })],
    payer: { cover: "Medicare Part D only", nlm: "Uses publicly available data from the NLM" },
  });
  S.med = "a";
  const box = {
    clientHeight: 300,
    clientWidth: 600,
    querySelectorAll: () => [],
    classList: { add() {}, toggle() {} },
  };
  const html = P.DRAW.med(600, 300, box);
  assert.match(html, /Medicare Part D only/);
  assert.ok(state.TIPS.some(t => /publicly available data from the NLM/.test(t)));
});
