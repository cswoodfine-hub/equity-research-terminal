// Runs the frame's rules over real pages: node real_pages.js PAGES.json, a map of name to the
// payload of GET /companies/{ticker}/footprint. Every state a reader can reach by one choice of
// view with one medicine or one filter is drawn, and what comes out is checked. Prints how many.
// Called by backend/tests/test_footprint_ui.py.
import assert from "node:assert/strict";
import fs from "node:fs";

import * as core from "../../components/footprint/core.js";

const pages = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const flat = (a, b) => 4 * Math.hypot(a.lat - b.lat, a.lon - b.lon);
let states = 0;

function check(name, page, s) {
  states += 1;
  const say = (what) => `${name}: ${what} (${JSON.stringify(s)})`;
  const items = core.marks(page, s), lit = items.filter((i) => !i.mark.dim), most = core.largest(page);
  for (const {site, mark} of items) {
    assert.ok(Number.isFinite(site.lat) && Number.isFinite(site.lon), say(`${site.id} has no place`));
    assert.ok(mark.r >= core.SMALL_R && mark.r <= core.LARGE_R, say(`${site.id} is drawn at ${mark.r}`));
    assert.ok(mark.title && !/undefined|NaN|null/.test(`${mark.title} ${mark.figure}`), say(`${site.id} reads ${mark.title} ${mark.figure}`));
    assert.ok(mark.r < core.LARGE_R || s.view !== "plants" || core.sizeOf(site, s.product && core.productOf(page, s.product)) >= most, say(`${site.id} is too large`));
  }
  const sets = core.groups(items, flat, s.view, page);
  assert.equal(sets.reduce((n, g) => n + g.members.length, 0), lit.length, say("a site is lost or drawn twice"));
  const seen = new Set();
  for (const g of sets) assert.ok(!/undefined|NaN|null/.test(core.spoken(g, s.view) + JSON.stringify(core.labelFor(g, s.view, page, seen))), say(core.spoken(g, s.view)));
  const rows = core.table(page, s, {by: "sales", down: true});
  assert.equal(rows.length, lit.length, say("the table and the map differ"));
  for (const x of core.matters(page, s)) assert.ok(x, say("the summary names a site that is not on the page"));
  const open = core.opening(items);
  assert.ok([open.lon, open.lat, open.k].every(Number.isFinite), say("the globe has nowhere to open"));
  core.countries(page, s, items); core.hidden(items, () => false);
}

for (const [name, page] of Object.entries(pages)) {
  const offered = core.options(page);
  for (const {id: view} of core.VIEWS) {
    const base = {...core.start(), view};
    check(name, page, base);
    for (const p of page.products) check(name, page, {...base, product: p.key});
    for (const kind of ["types", "steps", "statuses"]) for (const t of offered[kind]) check(name, page, {...base, [kind]: [t.id]});
    check(name, page, {...base, sure: true});
    assert.ok(page.answers[view].lead, `${name}: the ${view} view has no answer`);
  }
  for (const x of page.sites) {
    for (const m of core.made(page, x)) assert.ok(core.productOf(page, m.key), `${name}: ${m.name} at ${x.name} opens nothing`);
    core.row(page, x); core.others(x); core.countryOf(page, x.country);
  }
  for (const p of core.supply(page)) assert.ok(p.revenue.value > 0, `${name}: ${p.name} is on sale at nothing`);
  // The figure at a plant is its medicines' own, each once. A medicine whose last row is from
  // another year is listed beside the figure and never in it.
  for (const x of page.sites) {
    const sold = core.made(page, x).filter((m) => m.counted && m.revenue);
    const named = (list) => sold.filter((m) => list.includes(m.name));
    const sum = named(x.revenue.products).reduce((n, m) => n + m.revenue.value, 0);
    assert.ok(Math.abs(sum - x.revenue.value) < 1, `${name}: ${x.name} is ${x.revenue.value} and its medicines ${sum}`);
    for (const m of named(x.revenue.others.map((o) => o.name))) assert.ok(!x.revenue.products.includes(m.name), `${name}: ${m.name} is counted twice at ${x.name}`);
  }
}
console.log(JSON.stringify({pages: Object.keys(pages).length, states}));
