// What is on screen: the company's data, the reader's choices, and the years the page runs over.
// `setData` is the only writer of the data; everything else reads the live bindings.

export const S = {
  side: "m", // marketed or pipeline
  chose: false, // whether the reader picked that side, so it holds from company to company
  by: "product",
  shape: "wave",
  pipe: "odds",
  med: "d",
  bk: null, // what the lists are narrowed to: a phase on the map, one of its areas,
  cell: null,
  area: null, // or an area or phase picked above the cards
  ph: null,
  rest: [], // the areas the map draws as one row
  pg: 0,
  tall: false,
  notes: false,
  sheet: null,
  from: null,
  sort: null,
  one: 0, // in a small window, the panel shown: on the page, and on an open card
  oneOver: 0,
};

export let D = null;
export let Y0 = 0; // the first forecast year
export let NOW = new Date(0);
export let TODAY = 0; // the same day as a year and its fraction
export let HY = [], // the reported and the forecast years the sales build draws
  FY = [];
export const TIPS = [];

export const range = (a, b) => Array.from({ length: Math.max(0, b - a + 1) }, (_, i) => a + i);
export const yearOf = d => new Date(d).getTime() / 31557600000 + 1970;

export function setData(d) {
  D = d;
  Y0 = d.first;
  NOW = new Date(d.day);
  TODAY = yearOf(d.day);
  HY = range(Y0 - 5, Y0 - 1);
  FY = range(Y0, Math.min(d.end, Y0 + 10));
}

/** A new company: the side the reader chose where it holds something, else where the value is. */
export function fresh() {
  const full = { m: D.products.length, p: D.compounds.length };
  if (!S.chose || !full[S.side]) S.side = full.m && (D.mk[1] >= D.pp[1] || !full.p) ? "m" : "p";
  if (S.side === "p" && S.pipe === "off") S.pipe = "odds";
  Object.assign(S, {
    bk: null,
    cell: null,
    area: null,
    ph: null,
    pg: 0,
    sheet: null,
    from: null,
    sort: null,
    one: 0,
    oneOver: 0,
  });
}
