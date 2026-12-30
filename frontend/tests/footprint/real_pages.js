// Runs the frame's rules over real pages: node real_pages.js PAGES.json, a map of name to the
// payload of GET /companies/{ticker}/footprint. Every state a reader can reach by one choice of
// view with one medicine or one filter is drawn, and every plant, medicine, trial, country, step
// and treatment centre is opened. What the map draws is checked, and what the panels round it say
// is read for a value that is missing. Prints how many. Called by
// backend/tests/test_footprint_ui.py.
import assert from "node:assert/strict";
import fs from "node:fs";

import {acting, all, blank, unfold, words} from "./paper.js";
import * as chain from "../../components/footprint/chain.js";
import {leftPanels, renderSteps} from "../../components/footprint/chain_view.js";
import * as core from "../../components/footprint/core.js";
import {legend} from "../../components/footprint/legend.js";
import {MIDDLES} from "../../components/footprint/middles.js";
import {notes} from "../../components/footprint/notes.js";
import {renderRight} from "../../components/footprint/panels.js";
import {renderPeers} from "../../components/footprint/peers.js";
import * as people from "../../components/footprint/people.js";
import {read} from "../../components/footprint/pieces.js";
import {reads, renderReads} from "../../components/footprint/reads.js";
import {moments, renderStrip} from "../../components/footprint/strip.js";
import {renderTable} from "../../components/footprint/table.js";
import {renderTiles, tileOf} from "../../components/footprint/tiles.js";
import {tipOf} from "../../components/footprint/tip.js";
import * as trials from "../../components/footprint/trials.js";
import * as views from "../../components/footprint/views.js";

const pages = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const flat = (a, b) => 4 * Math.hypot(a.lat - b.lat, a.lon - b.lon);
let states = 0, opened = 0;

function check(name, page, s) {
  states += 1;
  const say = (what) => `${name}: ${what} (${JSON.stringify(s)})`;
  const scene = views.scene(page, s), {items} = scene, lit = items.filter((i) => !i.mark.dim), most = core.largest(page);
  for (const {site, mark} of items) {
    assert.ok(Number.isFinite(site.lat) && Number.isFinite(site.lon), say(`${site.id} has no place`));
    // A mark is sized by sales, but on a chain by the step numbers it holds.
    assert.ok(mark.r >= core.SMALL_R && mark.r <= (s.view === "chain" ? 18 : core.LARGE_R), say(`${site.id} is drawn at ${mark.r}`));
    assert.ok(mark.title && !/undefined|NaN|null/.test(`${mark.title} ${mark.figure}`), say(`${site.id} reads ${mark.title} ${mark.figure}`));
    assert.ok(mark.r < core.LARGE_R || s.view !== "plants" || core.sizeOf(site, s.product && core.productOf(page, s.product), s.sure) >= most, say(`${site.id} is too large`));
  }
  const sets = core.groups(items, flat, s.view, page);
  assert.equal(sets.reduce((n, g) => n + g.members.length, 0), lit.length, say("a site is lost or drawn twice"));
  const seen = new Set();
  for (const g of sets) assert.ok(!/undefined|NaN|null/.test(core.spoken(g, s.view) + JSON.stringify(core.labelFor(g, s.view, page, seen))), say(core.spoken(g, s.view)));
  if (s.view === "trials") towns(page, s, scene, say);
  else if (s.view === "people") shares(page, s, scene, say);
  else if (s.view === "chain") steps(page, s, scene, say);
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

/** A medicine's steps are numbered in order, every place on them is on the map and in the table,
 * a line runs between two of them, and a step with nothing on file has nothing on it. */
function steps(page, s, scene, say) {
  const m = chain.medicineOf(page, s), ids = new Set(m.steps.map((x) => x.id)), at = new Set(m.steps.flatMap((x) => x.places.map((q) => q.site)));
  assert.deepEqual(m.steps.map((x) => x.n), m.steps.map((x, i) => i + 1), say("the steps are numbered out of order"));
  assert.deepEqual(scene.items.map((i) => i.site.id).sort(), [...at].sort(), say("the map and the steps differ"));
  assert.equal(chain.rows(page, m).length, m.steps.reduce((n, x) => n + x.places.length, 0), say("the table and the steps differ"));
  for (const x of m.steps) assert.ok(x.title && x.short && (x.none ? !x.places.length && !x.head : x.head), say(`the step ${x.id} reads ${x.head}`));
  for (const [a, b, to] of m.lines) assert.ok(at.has(a) && at.has(b) && ids.has(to), say(`a line runs from ${a} to ${b}`));
  assert.ok(!m.hub || at.has(m.hub), say(`the doses leave from ${m.hub}`));
  for (const c of chain.centres(page, m)) assert.ok(chain.STATES[c.state] && chain.TILES[c.state] || c.state === "PR", say(`${c.name} is in ${c.state}`));
}

// ---- What is drawn round the map

const ODD = /undefined|NaN|\[object|Infinity|(?<![-\w])null\b|\$-/;      // "MTAP-null" is a kind of tumour
/** Every word some elements hold, their popups open, and what a title, a label or a style says. */
function sound(of, say) {
  unfold(of);
  const said = words(of);
  assert.ok(!ODD.test(said), say(`it says ...${said.slice(Math.max(0, said.search(ODD) - 60), said.search(ODD) + 40)}...`));
  for (const x of all(of)) for (const t of [x.attrs.title, x.attrs["aria-label"], x.attrs.class, x.style.cssText]) assert.ok(!ODD.test(t || ""), say(`it carries "${t}"`));
  return said;
}
/** One thing open: its panels, and what the reader would find there after a reload. */
function open(name, page, s) {
  opened += 1;
  const say = (what) => `${name}: ${what} (${JSON.stringify({view: s.view, product: s.product, at: s.at})})`, right = blank(), way = blank(), act = acting();
  assert.deepEqual(views.restore(JSON.parse(JSON.stringify(s)), page).at, s.at, say("a reload closes it"));
  renderRight(right, page, s, act);
  assert.ok(right.children.length, say("nothing opens"));
  if (s.view === "chain") renderSteps(way, page, s, act);
  return sound([right, way], say);
}
/** One view as it opens: its key, its table, the pointer over every mark, and its panels. */
function round(name, page, s) {
  const say = (what) => `${name}: ${what} (${JSON.stringify({view: s.view, product: s.product})})`, table = blank(), scene = views.scene(page, s);
  renderTable(table, page, s, null, acting());
  sound([table, legend(page, s, scene, 1), s.view === "chain" ? leftPanels(page, s, acting()) : []], say);
  for (const set of core.groups(scene.items, flat, s.view, page)) sound(tipOf(page, s, set), say);
  for (const dot of scene.dots) sound(tipOf(page, s, {dot}), say);
  if (scene.parts.length) for (const place of scene.known.keys()) sound(tipOf(page, s, {place}) || [], say);
  open(name, page, s);
}
/** The parts that stay put: the views as answers, what stands out, the peers, time and the notes. */
function frame(name, page) {
  const say = (what) => `${name}: ${what}`, host = [0, 0, 0, 0].map(blank), s = core.start(page);
  read(page);
  renderTiles(host[0], page, s, () => {});
  renderReads(host[1], page, s, () => {});
  renderPeers(host[2], page, () => {});
  renderStrip(host[3], page, acting());
  sound([host, notes(page)], say);
  for (const v of page.views) assert.ok(tileOf(page, v).figure && tileOf(page, v).says, say(`the ${v} view's tile is empty`));
  for (const r of reads(page)) {
    assert.ok(r.title && r.line && page.views.includes(r.to.view), say(`"${r.title}" leads nowhere`));
    const to = {...views.turnTo(page, s, r.to.view), product: r.to.product || "", at: r.to.at || null};
    assert.deepEqual([views.restore(to, page).at, views.restore(to, page).product], [to.at, to.product], say(`"${r.title}" opens nothing`));
  }
  const {past, next} = moments(page);
  for (const x of [...past, ...next]) assert.ok(Number.isFinite(x.when) && x.text && x.date && (!x.at || core.siteOf(page, x.at)), say(`${x.date} ${x.text} is not a date or a place`));
}

for (const [name, page] of Object.entries(pages)) {
  const offered = core.options(page);
  frame(name, page);
  assert.ok(page.views.includes(page.opens), `${name} opens on a view it does not offer`);
  for (const view of page.views) {
    const base = {...core.start(page), view}, names = (s) => views.medicines(page, s).flatMap((g) => g.of.map((m) => m.key));
    assert.ok(core.VIEWS.some((v) => v.id === view), `${name}: no view is called ${view}`);
    assert.ok(page.answers[view].lead, `${name}: the ${view} view has no answer`);
    for (const s of view === "trials" ? [base, {...base, all: true}, {...base, plants: true}] : [base]) {
      check(name, page, s);
      round(name, page, s);
      for (const key of names(s)) { check(name, page, {...s, product: key}); round(name, page, {...s, product: key}); }
    }
    if (view === "chain") for (const m of page.chain.medicines) {
      const one = {...base, product: m.key}, list = chain.centres(page, m);
      for (const x of m.steps) { check(name, page, {...one, at: {kind: "step", id: x.id}}); open(name, page, {...one, at: {kind: "step", id: x.id}}); }
      for (const [code] of chain.byState(list)) { check(name, page, {...one, at: {kind: "state", code}}); open(name, page, {...one, at: {kind: "state", code}}); }
      for (const c of list) open(name, page, {...one, at: {kind: "clinic", i: c.i}});
    }
    else for (const x of views.scene(page, base).items) open(name, page, {...base, at: {kind: "site", id: x.site.id}});
    if (core.ofSites(view)) {
      for (const kind of ["types", "steps", "statuses"]) for (const t of offered[kind]) check(name, page, {...base, [kind]: [t.id]});
      check(name, page, {...base, sure: true});
    }
    if (view === "people") {
      for (const m of page.people.measures) {
        const one = {...base, measure: m.key};
        for (const p of people.parts(page, m)) {
          const at = p.row.area ? {kind: "country", code: p.row.area} : {kind: "region", id: p.id};
          check(name, page, {...one, at});
          open(name, page, {...one, at});
        }
        for (const x of core.ownSites(page)) check(name, page, {...one, at: {kind: "site", id: x.id}});
      }
      for (const r of people.table(page, {by: "name"})) assert.ok(r.name && r.at.kind, `${name}: ${r.id} opens nothing`);
    }
    if (view === "trials") {
      const wide = {...base, all: true}, options = trials.options(page, wide);
      for (const kind of ["phases", "states", "rests"]) for (const t of options[kind]) check(name, page, {...wide, [kind]: [t.id]});
      for (const r of page.trials.rows) { check(name, page, {...wide, at: {kind: "trial", id: r.id}}); open(name, page, {...wide, at: {kind: "trial", id: r.id}}); }
      for (const code of Object.keys(page.trials.countries)) open(name, page, {...wide, at: {kind: "country", code}});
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
console.log(JSON.stringify({pages: Object.keys(pages).length, states, opened}));
