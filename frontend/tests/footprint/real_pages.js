// Runs the frame's rules over real pages: node real_pages.js PAGES.json, a map of name to the
// payload of GET /companies/{ticker}/footprint. Every state a reader can reach by one choice of
// view with one medicine or one filter is drawn, and what comes out is checked. Prints how many.
// Called by backend/tests/test_footprint_ui.py.
import assert from "node:assert/strict";
import fs from "node:fs";

import * as core from "../../components/footprint/core.js";
import {MIDDLES} from "../../components/footprint/middles.js";
import * as people from "../../components/footprint/people.js";
import * as trials from "../../components/footprint/trials.js";
import * as views from "../../components/footprint/views.js";

const pages = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const flat = (a, b) => 4 * Math.hypot(a.lat - b.lat, a.lon - b.lon);
let states = 0;

function check(name, page, s) {
  states += 1;
  const say = (what) => `${name}: ${what} (${JSON.stringify(s)})`;
  const scene = views.scene(page, s), {items} = scene, lit = items.filter((i) => !i.mark.dim), most = core.largest(page);
  for (const {site, mark} of items) {
    assert.ok(Number.isFinite(site.lat) && Number.isFinite(site.lon), say(`${site.id} has no place`));
    assert.ok(mark.r >= core.SMALL_R && mark.r <= core.LARGE_R, say(`${site.id} is drawn at ${mark.r}`));
    assert.ok(mark.title && !/undefined|NaN|null/.test(`${mark.title} ${mark.figure}`), say(`${site.id} reads ${mark.title} ${mark.figure}`));
    assert.ok(mark.r < core.LARGE_R || s.view !== "plants" || core.sizeOf(site, s.product && core.productOf(page, s.product), s.sure) >= most, say(`${site.id} is too large`));
  }
  const sets = core.groups(items, flat, s.view, page);
  assert.equal(sets.reduce((n, g) => n + g.members.length, 0), lit.length, say("a site is lost or drawn twice"));
  const seen = new Set();
  for (const g of sets) assert.ok(!/undefined|NaN|null/.test(core.spoken(g, s.view) + JSON.stringify(core.labelFor(g, s.view, page, seen))), say(core.spoken(g, s.view)));
  if (s.view === "trials") towns(page, s, scene, say);
  else if (s.view === "people") shares(page, s, scene, say);
  else assert.equal(core.table(page, s, {by: "sales", down: true}).length, lit.length, say("the table and the map differ"));
  for (const x of core.matters(page, s)) assert.ok(x, say("the summary names a site that is not on the page"));
  for (const d of scene.dots) assert.ok(d.n > 0 && Number.isFinite(d.lat) && Number.isFinite(d.lon), say(`${d.name} has no place`));
  for (const {site, mark} of scene.points) assert.ok(site.country_name && !/undefined|NaN/.test(mark.figure) && Number.isFinite(site.lat + site.lon), say(`${site.country} is not placed`));
  for (const [id, c] of scene.countries) assert.ok(id && c.code && c.name, say(`country ${id} has no name`));
  const open = core.opening([...items, ...scene.points]);
  assert.ok([open.lon, open.lat, open.k].every(Number.isFinite), say("the globe has nowhere to open"));
  core.hidden([...items, ...scene.points], () => false);
}

/** The towns drawn hold every site being read, and the table lists the same trials. */
function towns(page, s, scene, say) {
  const read = trials.focus(page, s), placed = scene.dots.filter((d) => d.lit).reduce((n, d) => n + d.n, 0);
  assert.equal(placed + trials.unplaced(page, read), scene.tested, say("the towns and the count of sites differ"));
  assert.equal(trials.tally(page, read).reduce((n, c) => n + c.n, 0), scene.tested, say("the countries and the count of sites differ"));
  if (s.at) return;
  const rows = trials.table(page, s, {by: "sites", down: true});
  assert.equal(rows.length, read.length, say("the table and the map differ"));
  for (const r of rows) assert.ok(r.name && !/undefined|NaN|null/.test(`${r.name} ${r.medicine} ${r.reads}`), say(`${r.id} reads ${r.name}, ${r.medicine}, ${r.reads}`));
}

/** The parts of a total stay inside it, no country is in two of them, and each opens a panel that
 * can say what it is. */
function shares(page, s, scene, say) {
  const m = core.measureOf(page, s), list = people.parts(page, m), drawn = scene.parts.flatMap((p) => p.at);
  assert.equal(new Set(drawn).size, drawn.length, say("a country is shaded twice"));
  assert.ok(drawn.every((id) => MIDDLES[id] && people.nameOf(page, id)), say("a shaded country has no name or no middle"));
  const {nowhere, unsplit} = people.off(list), shaded = list.filter((p) => p.at.length).reduce((n, p) => n + p.row.share, 0);
  assert.ok(!list.length || Math.abs(shaded + nowhere + unsplit - 1) < 0.002, say(`the parts are ${shaded + nowhere + unsplit} of the total`));
  assert.ok(list.every((p, i) => !i || p.rest || list[i - 1].row.share >= p.row.share), say("the parts are out of order"));
  for (const p of list) {
    assert.ok(!/undefined|NaN|null/.test(`${p.row.label} ${people.figureOf(p.row)} ${people.figureOf(p.row, true)}`), say(`${p.id} reads ${people.figureOf(p.row)}`));
    assert.equal(people.partOf(page, p.id).m, m, say(`${p.id} opens another total`));
    if (p.at.length) assert.ok(views.middleOf(page, s, {kind: "region", id: p.id}, null), say(`${p.id} is nowhere to turn to`));
  }
  for (const id of drawn) assert.ok(people.placeOf(page, s, id).part, say(`the pointer finds no figure on ${id}`));
}

for (const [name, page] of Object.entries(pages)) {
  const offered = core.options(page);
  assert.ok(page.views.includes(page.opens), `${name} opens on a view it does not offer`);
  for (const view of page.views) {
    const base = {...core.start(page), view}, names = (s) => views.medicines(page, s).flatMap((g) => g.of.map((m) => m.key));
    assert.ok(core.VIEWS.some((v) => v.id === view), `${name}: no view is called ${view}`);
    assert.ok(page.answers[view].lead, `${name}: the ${view} view has no answer`);
    for (const s of view === "trials" ? [base, {...base, all: true}, {...base, plants: true}] : [base]) {
      check(name, page, s);
      for (const key of names(s)) check(name, page, {...s, product: key});
    }
    if (core.ofSites(view)) {
      for (const kind of ["types", "steps", "statuses"]) for (const t of offered[kind]) check(name, page, {...base, [kind]: [t.id]});
      check(name, page, {...base, sure: true});
    }
    if (view === "people") {
      for (const m of page.people.measures) {
        const one = {...base, measure: m.key};
        for (const p of people.parts(page, m)) check(name, page, {...one, at: p.row.area ? {kind: "country", code: p.row.area} : {kind: "region", id: p.id}});
        for (const x of core.ownSites(page)) check(name, page, {...one, at: {kind: "site", id: x.id}});
      }
      for (const r of people.table(page, {by: "name"})) assert.ok(r.name && r.at.kind, `${name}: ${r.id} opens nothing`);
    }
    if (view === "trials") {
      const wide = {...base, all: true}, options = trials.options(page, wide);
      for (const kind of ["phases", "states", "rests"]) for (const t of options[kind]) check(name, page, {...wide, [kind]: [t.id]});
      for (const r of page.trials.rows) check(name, page, {...wide, at: {kind: "trial", id: r.id}});
    }
  }
  // A trial's sites are the same number by country and by town, and its countries run from the most.
  for (const r of page.trials.rows) {
    const mix = Object.values(r.mix), sum = (list) => list.reduce((n, x) => n + x, 0);
    assert.deepEqual([sum(mix), sum(trials.towns(r).map((t) => t[1]))], [r.sites, r.sites], `${name}: ${r.id} does not add up`);
    assert.ok(mix.every((n, i) => !i || n <= mix[i - 1]), `${name}: ${r.id} lists its countries out of order`);
    assert.ok(!r.medicine || trials.medicineOf(page, r), `${name}: ${r.id} is for a medicine with no name`);
  }
  for (const code of Object.keys(page.trials.countries)) core.countryOf(page, code);
  assert.equal(views.chinaTrials(page).length, page.china.resting.length, `${name}: a trial that rests on China is not on the page`);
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
