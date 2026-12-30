/**
 * views.js: what each view offers and draws. ``core.js`` knows sites and ``trials.js`` knows
 * trials; this puts them together into one scene, so that the map, its key, the note beside a
 * mark and the list of what is out of view can never tell different stories.
 */

import * as core from "./core.js";
import {MIDDLES} from "./middles.js";
import * as people from "./people.js";
import * as trials from "./trials.js";

/** A saved state read back: only choices this page still offers survive. */
export function restore(saved, page) {
  const s = core.start(page);
  if (!saved || typeof saved !== "object") return s;
  if (page.views.includes(saved.view)) s.view = saved.view;
  if (core.MAPS.some((m) => m.id === saved.map)) s.map = saved.map;
  s.all = saved.all === true && trials.mixed(page);
  if (offers(page, s, saved.product)) s.product = saved.product;
  if (typeof saved.plants === "boolean") s.plants = saved.plants;
  if (page.people.measures.some((m) => m.key === saved.measure)) s.measure = saved.measure;
  const offered = {...core.options(page), ...trials.options(page, s)};
  for (const key of ["types", "steps", "statuses", "phases", "states", "rests"]) {
    if (!Array.isArray(saved[key])) continue;
    const kept = saved[key].filter((id) => offered[key].some((t) => t.id === id));
    if (kept.length && kept.length < offered[key].length) s[key] = kept;
  }
  s.sure = saved.sure === true && offered.sure > 0;
  const at = saved.at || {};
  if (at.kind === "site" && page.sites.some((x) => x.id === at.id)) s.at = {kind: "site", id: at.id};
  if (at.kind === "trial" && s.view === "trials" && trials.kept(page, s).some((r) => r.id === at.id)) s.at = {kind: "trial", id: at.id};
  return s;
}

/** The medicines the view lets a reader pick out, in groups. Nothing in China is about one, and
 * no company splits its staff by medicine. */
export function medicines(page, s) {
  if (s.view === "china" || s.view === "people") return [];
  if (s.view === "trials") return [{label: "", of: trials.medicines(page, s).map((m) => ({key: m.key, text: `${m.name}, ${core.count(m.n, "trial")}`}))}];
  if (s.view === "patients") return [{label: "", of: core.therapies(page).map((t) => ({key: t.key, text: t.name}))}];
  const named = (p) => ({key: p.key, text: p.revenue ? `${p.name}, ${core.money(p.revenue.value, p.revenue.unit)}` : p.name});
  const own = page.products.filter((p) => p.owner === page.ticker), rest = page.products.filter((p) => p.owner !== page.ticker);
  return [{label: "", of: own.map(named)}, {label: own.length ? "Sold by others" : "", of: rest.map(named)}].filter((g) => g.of.length);
}
const offers = (page, s, key) => medicines(page, s).some((g) => g.of.some((m) => m.key === key));

/** What still stands on a new view: a medicine it offers too, and a place it still draws. */
export function turnTo(page, s, view) {
  const next = {...s, view}, at = s.at;
  if (!offers(page, next, s.product)) next.product = "";
  const stays = at && (at.kind === "country" || (at.kind === "site" && core.shown(page, next).some((x) => x.id === at.id)));
  return {...next, at: stays ? {kind: at.kind, id: at.id, code: at.code} : null};
}

/** What China is turned to when its view opens. */
const FACING_CHINA = {lon: 104, lat: 32, k: 1.7};

/** Everything the map draws for what is chosen.
 * ``items`` are sites with their marks. ``dots`` are towns with trial sites and ``tone`` the
 * colour of the lit ones. ``points`` are the countries those stand in, for names and for what is
 * out of view. ``countries`` are shaded or lit, ``parts`` are shaded as one whole each, however
 * many countries they are, ``outlined`` are the ones being read, ``known`` are those a click
 * opens, ``facing`` is where the view turns the globe by itself, and ``wide`` are countries to
 * keep in sight as it opens. ``tested`` is how many trial sites are being read, with those the
 * registry gives no position. */
export function scene(page, s) {
  const items = core.marks(page, s), at = s.at || {};
  const out = {items, dots: [], points: [], parts: [], tone: "text", tested: 0, facing: null, wide: new Set(), countries: core.countries(page, s, items)};
  const light = (id, code, name) => { if (!out.countries.has(id)) out.countries.set(id, {code, name, sites: true}); };
  if (s.view === "trials") {
    const read = trials.focus(page, s), rows = at.kind === "trial" ? read : trials.kept(page, s);
    out.dots = trials.dots(page, rows, read);
    out.points = trials.landmarks(page, read, out.dots);
    out.tested = trials.sitesIn(read);
    if (s.product || at.kind === "trial") out.tone = "up";
    for (const {site} of out.points) light(site.country_id, site.country, site.country_name);
  } else if (s.view === "china") {
    out.dots = inChina(page);
    out.tested = forChina(page).reduce((n, r) => n + (r.mix[core.CHINA] || 0), 0);
    out.facing = FACING_CHINA;
    const [id, name] = page.trials.countries[core.CHINA] || ["156", "China"];
    light(id, core.CHINA, name);
  } else if (s.view === "patients") {
    out.dots = trials.dots(page, trialsOf(page, s));
    out.tested = trials.sitesIn(trialsOf(page, s));
    out.wide = new Set(core.markets(page, s).filter((c) => c.kind === "sold").map((c) => c.id));
  } else if (s.view === "people") {
    const list = people.parts(page, core.measureOf(page, s));
    out.parts = list.filter((p) => p.at.length).map((p) => ({at: p.at, rest: p.rest, much: p.rest ? 0 : people.shade(p.row.share)}));
    out.points = people.landmarks(list);
  }
  out.known = known(page, s);
  const code = at.kind === "country" ? at.code : s.view === "china" ? core.CHINA : "";
  out.outlined = at.kind === "region" ? people.partOf(page, at.id).part.at : [...out.known].filter(([, c]) => c === code).slice(0, 1).map(([id]) => id);
  return out;
}

/** Where a country or a region is, seen from the middle of the view: among its trial sites, at
 * the company's first site there, or in the middle of it. */
export function middleOf(page, s, at, from) {
  if (at.kind === "region") return people.anchor(people.partOf(page, at.id).part.at, from);
  const point = scene(page, s).points.find((p) => p.site.country === at.code), site = page.sites.find((x) => x.country === at.code);
  if (point || site) return point ? point.site : site;
  const [id] = [...known(page, s)].find(([, code]) => code === at.code) || [];
  return MIDDLES[id] ? {lat: MIDDLES[id][0], lon: MIDDLES[id][1]} : null;
}

/** The trials whose hospitals the patients view draws: the medicine's own, or every one. */
export function trialsOf(page, s) {
  const own = core.therapy(page, s);
  return own ? page.trials.rows.filter((r) => r.medicine === own.key) : page.trials.rows;
}
/** The trials the China view counts, which are the ones its bar does. */
const forChina = (page) => (page.china.late ? page.trials.rows.filter((r) => r.late) : page.trials.rows);
function inChina(page) {
  return trials.dots(page, forChina(page)).map((d) => ({...d, lit: d.country === core.CHINA}))
    .sort((a, b) => (a.lit - b.lit) || b.n - a.n || a.id - b.id);
}

/** Every country with something on file, by the number the map outlines know it by. Where the
 * countries are shaded that is each one some figure counts. */
function known(page, s) {
  const counted = s.view === "people" ? Object.entries(page.people.names).map(([id, [code]]) => [id, code]) : [];
  const out = new Map([...counted, ...Object.entries(page.trials.countries).map(([code, [id]]) => [id, code]), ...page.countries.map((c) => [c.id, c.code]),
    ...page.sites.map((x) => [x.country_id, x.country]), ["156", core.CHINA]]);
  if (out.has("840")) out.set("630", "US");          // Puerto Rico, which every count here takes as the US
  return out;
}

// ---------------------------------------------------------------------------------------------
// What the China panel says
// ---------------------------------------------------------------------------------------------

/** Sites in China, plants first, and among them the ones that make something on sale. */
export function chinaSites(page) {
  const makes = (x) => x.links.filter((l) => l.mine && l.counted).length;
  return page.sites.filter((x) => x.country === core.CHINA)
    .sort((a, b) => (makes(b) - makes(a)) || (Boolean(b.group) - Boolean(a.group)) || (b.built - a.built) || (a.name < b.name ? -1 : 1));
}
/** The trials with over half their sites there, the ones that run nowhere else first. */
export function chinaTrials(page) {
  const only = new Set(page.china.only);
  return page.china.resting.map((id) => trials.trialOf(page, id)).filter(Boolean)
    .sort((a, b) => (only.has(b.id) - only.has(a.id)) || trials.share(b, core.CHINA) - trials.share(a, core.CHINA) || b.sites - a.sites);
}
