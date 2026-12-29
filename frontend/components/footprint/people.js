/**
 * people.js: where a company earns and employs, worked out from ``page.people`` and the rows of
 * ``page.by_country`` behind it. Each company splits its sales and staff in its own way, so what
 * is shaded is a part: one country, or the countries of a region under the one figure given for
 * all of them. A part is never broken down further than its company breaks it down.
 */

import {MISSING, angle, list, measureOf, middle, money, ordered, ownSites, tight} from "./core.js";
import {MIDDLES} from "./middles.js";
import {tally} from "./trials.js";

/** What a row counts. A tax report's staff are not the annual report's. */
export const NAMES = {sales: "Sales", staff: "Staff", staff_tax: "Staff, tax report"};
const SALES = "sales";
export const nounOf = (row) => (row.what === SALES ? "sales" : "staff");
export const lands = (n) => (n === 1 ? "one country" : `${n} countries and territories`);

// ---------------------------------------------------------------------------------------------
// The parts of a total
// ---------------------------------------------------------------------------------------------

export const rowOf = (page, id) => page.by_country.find((r) => r.id === id) || null;

/** The parts one measure is split into, the largest first and the rest of the world last. ``at``
 * are the countries a part is drawn on, by their numbers in the outlines. It is empty for one no
 * map can draw, such as royalties. */
export function parts(page, m) {
  if (!m) return [];
  return m.rows.map((x) => ({...x, row: rowOf(page, x.id)}))
    .sort((a, b) => (a.rest - b.rest) || b.row.share - a.row.share || (a.row.label < b.row.label ? -1 : 1));
}
/** One part by its row's id, with the measure it is a part of. */
export function partOf(page, id) {
  for (const m of page.people.measures) {
    const part = parts(page, m).find((p) => p.id === id);
    if (part) return {m, part};
  }
  return null;
}
/** How much of a total no country is shaded for: parts with no place on a map, and what the
 * company does not split at all. */
export function off(list) {
  const sum = (some) => some.reduce((n, p) => n + p.row.share, 0);
  return {nowhere: sum(list.filter((p) => !p.at.length)), unsplit: list.length ? Math.max(0, 1 - sum(list)) : 0};
}

/** Where one shade gives way to the next, in percent, and how far each stands from plain land
 * towards the full colour. The five are equal steps to the eye. */
export const BREAKS = [2, 5, 15, 40];
export const SHADES = [0.24, 0.42, 0.6, 0.8, 1];
/** A share's shade, read off the percent the page prints. Nothing there leaves the land plain. */
export const shade = (share) => (share > 0 ? SHADES[BREAKS.filter((b) => Math.round(share * 100) >= b).length] : 0);

/** Whether the company gives the number itself in words, as "About 27,000". A share it states is
 * already in the next column. */
const worded = (row) => Boolean(row.stated) && /\d/.test(row.stated) && !row.stated.includes("%");
const SHORT = [[/^About /, "~"], [/^(Over|More than) /, ">"], [/^(Under|Fewer than|Less than) /, "<"]];
/** A figure as a list prints it: "$5.43bn", "17,266", or "~27,000" where the source rounds. A
 * currency with no sign of its own is left to the total where the line is short (``bare``). */
export function figureOf(row, bare = false) {
  if (row.value === null) return MISSING;
  if (worded(row)) return SHORT.reduce((text, [long, sign]) => text.replace(long, sign), row.stated);
  const text = row.what === SALES ? money(row.value, row.unit) : row.value.toLocaleString("en-GB");
  return bare ? text.replace(`${row.unit} `, "") : text;
}
/** Everything a measure counts, in words: "$46.88bn" or "about 50,000 people". */
export function totalOf(row) {
  const text = worded(row) ? row.stated[0].toLowerCase() + row.stated.slice(1) : figureOf(row);
  return row.what === SALES ? text : `${text} people`;
}

/** The two letters behind an outline's number and the country's name, where a figure counts it. */
/** What the company leaves blank, said once for all the countries it leaves blank the same way. */
export function blanks(page, m) {
  const by = new Map();
  for (const {label, note} of m.unsaid.map((id) => rowOf(page, id))) by.set(note, [...(by.get(note) || []), label]);
  return [...by].map(([note, names]) => `${list(names)}: not reported. ${note}`);
}

export const nameOf = (page, id) => page.people.names[id] || null;
const idOf = (page, code) => (Object.entries(page.people.names).find(([, [c]]) => c === code) || [null])[0];
/** The parts that count a country among others: {m, part}, one a measure at most. */
export function within(page, code) {
  const id = idOf(page, code);
  return page.people.measures.flatMap((m) => parts(page, m).filter((p) => p.row.area !== code && p.at.includes(id)).map((part) => ({m, part})));
}

// ---------------------------------------------------------------------------------------------
// On the map
// ---------------------------------------------------------------------------------------------

const WIDE = 55 * Math.PI / 180;
const spot = (id) => ({id, lat: MIDDLES[id][0], lon: MIDDLES[id][1], w: Math.sqrt(MIDDLES[id][2])});
/** Where a part's name goes: on the country nearest the middle of it. A part spread about the
 * globe (``loose``) has no middle, so its name goes on whichever of its countries is largest and
 * nearest the middle of the view, ``from``. */
export function anchor(at, from = null) {
  const spots = at.filter((id) => MIDDLES[id]).map(spot);
  if (!spots.length) return null;
  const mid = middle(spots, (p) => p.w), sum = (some) => some.reduce((n, p) => n + p.w, 0);
  const loose = sum(spots.filter((p) => angle(mid, p) < WIDE)) < 0.9 * sum(spots);
  const weigh = loose ? (p) => p.w * (from ? Math.max(0.01, Math.cos(angle(from, p))) : 1) : (p) => -angle(mid, p);
  const to = spots.reduce((a, b) => (weigh(b) > weigh(a) ? b : a));
  return {id: to.id, lat: to.lat, lon: to.lon, loose};
}

/** Each part as a point: for its name, for what the globe hides, and for where it opens. The rest
 * of the world has none, because its name could stand anywhere. The key gives its figure. */
export function landmarks(list) {
  const own = list.filter((p) => !p.rest && p.at.length && p.row.share > 0), most = own.length ? own[0].row.share : 1;
  return own.map((p) => {
    const to = anchor(p.at), name = p.row.label;
    return {at: p.at, loose: to.loose, site: {id: `part-${p.id}`, country: p.id, country_id: to.id, country_name: name, lat: to.lat, lon: to.lon},
      mark: {dim: false, badges: [], r: 0, n: p.row.share, share: true, rank: p.row.share / most, title: name, figure: tight(p.row.share)}};
  });
}

/** What a country on the map stands for under the measure in hand: the part that counts it, and
 * whether the figure is its ``own``. */
export function placeOf(page, s, id) {
  const known = nameOf(page, id), m = measureOf(page, s);
  if (!known || !m) return null;
  const part = parts(page, m).find((p) => p.at.includes(id)) || null;
  return {code: known[0], name: known[1], m, part, own: Boolean(part) && part.row.area === known[0]};
}

// ---------------------------------------------------------------------------------------------
// The table
// ---------------------------------------------------------------------------------------------

const UNITS = {USD: "$m", EUR: "\u20acm", GBP: "\u00a3m"};
/** The measures with a figure for some place. One the company gives in a single number is in the
 * panel, and would only be a column of blanks here. */
export const split = (page) => page.people.measures.filter((m) => m.rows.length);
export function columns(page) {
  const of = (m) => { const {what, unit} = rowOf(page, m.total); return NAMES[what] + (what === SALES ? `, ${UNITS[unit] || `${unit} m`}` : ""); };
  return [{id: "name", label: "Country or region"}, ...split(page).map((m) => ({id: m.key, label: of(m), num: true})),
    {id: "sites", label: "Own sites", num: true}, {id: "trials", label: "Trial sites", num: true}];
}
/** One row for each country or region with a figure, and for each other country the company has
 * a site of its own in. Two measures share a row where they give a figure for the same place. */
export function table(page, sort) {
  const rows = new Map(), tests = new Map(tally(page, page.trials.rows).map((c) => [c.code, c.n])), own = ownSites(page);
  for (const m of split(page)) for (const p of parts(page, m)) {
    const {area, label} = p.row, key = area || `${label} ${p.at.join(" ")}`;
    if (!rows.has(key)) rows.set(key, {id: key, at: area ? {kind: "country", code: area} : {kind: "region", id: p.id}, name: label, more: area || p.rest ? "" : p.at.length ? lands(p.at.length) : "Not a place", ids: p.at, figures: {}});
    rows.get(key).figures[m.key] = p.row;
  }
  for (const x of own) if (!rows.has(x.country)) rows.set(x.country, {id: x.country, at: {kind: "country", code: x.country}, name: x.country_name, more: "", ids: [x.country_id], figures: {}});
  const out = [...rows.values()].map((r) => {
    const codes = new Set(r.ids.map((id) => (nameOf(page, id) || [r.at.code])[0]));
    return {...r, sites: own.filter((x) => codes.has(x.country)).length || null, trials: [...codes].reduce((n, code) => n + (tests.get(code) || 0), 0) || null};
  });
  const keys = {name: (r) => r.name, sites: (r) => r.sites, trials: (r) => r.trials};
  for (const m of split(page)) keys[m.key] = (r) => (r.figures[m.key] ? r.figures[m.key].share : null);
  return ordered(out, keys, sort);
}
