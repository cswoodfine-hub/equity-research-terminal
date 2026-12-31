/**
 * trials.js: where the company's trials run, worked out from ``page.trials``. Every figure is a
 * count of the sites a registry lists and never of patients, because no registry says how many
 * each site enrols.
 */

import {MISSING, count, dateText, middle, ordered, tight} from "./core.js";

export const PHASES = ["Phase 3", "Phase 2/3", "Phase 2", "Phase 1/2", "Phase 1", "Phase 4"];
export const STATES = [
  {id: "Not yet recruiting", label: "Not yet recruiting"}, {id: "Recruiting", label: "Recruiting"},
  {id: "Enrolling by invitation", label: "Enrolling by invitation"},
  {id: "Active not recruiting", label: "Enrolment closed"},
  {id: "Suspended", label: "Suspended"}, {id: "Completed", label: "Completed"},
];
export const RESTS = [
  {id: "no_us", label: "No US site", of: (r) => noUS(r)},
  {id: "one", label: "Over half in one country", of: (r) => Boolean(leader(r))},
];
export const stateLabel = (id) => (STATES.find((t) => t.id === id) || {label: id}).label;

// ---------------------------------------------------------------------------------------------
// One trial
// ---------------------------------------------------------------------------------------------

export const trialOf = (page, id) => page.trials.rows.find((r) => r.id === id) || null;
export const share = (row, code) => (row.sites ? (row.mix[code] || 0) / row.sites : 0);
export const noUS = (row) => row.sites > 0 && !row.mix.US;
/** The one country with more than half of a trial's sites, or nothing. */
export function leader(row) {
  const [first] = Object.keys(row.mix);          // the payload lists the most first
  return first && share(row, first) > 0.5 ? first : "";
}
const STUDY = /\((?:[^()]*\/\s?)?([A-Z][A-Za-z-]{4,}[ -]?[A-Za-z]*[ -]?\d{1,3})\)\s*$/;
/** A trial's own name, from the registry's field for it or from the brackets that end its title,
 * or else the title, because nobody knows a trial by its number. */
export function called(row) {
  if (row.name !== row.id) return row.name;
  const own = STUDY.exec(row.title);
  return own && own[1] !== "COVID-19" ? own[1] : row.title;
}

const read_ = new WeakMap();
/** A trial's towns as [place, sites]. ``at`` holds each place as the step from the last one,
 * and ``x3`` after it for three sites there. */
export function towns(row) {
  if (!read_.has(row)) {
    let place = 0;
    read_.set(row, row.at.split(" ").filter(Boolean).map((step) => {
      const [by, n] = step.split("x");
      place += Number(by);
      return [place, Number(n || 1)];
    }));
  }
  return read_.get(row);
}

export const BASIS = {company: "The company's own date", registry: "Worked out from the registry's completion date",
  agency: "Set by the regulator"};
/** When a trial reads out, as widely as it is known: Feb 2027, H1 2027, or Mar to Jul 2027. */
export function reads(row) {
  if (!row.readout) return "";
  const {from, to} = row.readout, [y1, m1] = from.split("-").map(Number), [y2, m2] = to.split("-").map(Number);
  const month = (iso) => dateText(iso.slice(0, 7));
  if (from === to) return dateText(from);
  if (y1 !== y2) return `${month(from)} to ${month(to)}`;
  if (m1 === m2) return month(from);
  if (m1 === 1 && m2 === 12) return String(y1);
  if (m1 % 6 === 1 && m2 === m1 + 5) return `H${m1 === 1 ? 1 : 2} ${y1}`;
  if (m1 % 3 === 1 && m2 === m1 + 2) return `Q${(m1 + 2) / 3} ${y1}`;
  return `${month(from).split(" ")[0]} to ${month(to)}`;
}

// ---------------------------------------------------------------------------------------------
// Which trials
// ---------------------------------------------------------------------------------------------

const hasLate = (page) => page.trials.rows.some((r) => r.late);
/** Whether there are late trials and early ones, so that choosing between them says something. */
export const mixed = (page) => hasLate(page) && page.trials.rows.some((r) => !r.late);
/** The late-stage trials, where there are any and the reader has not asked for all. */
export const lateOnly = (page, s) => hasLate(page) && !s.all;
export const under = (page, s) => (lateOnly(page, s) ? page.trials.rows.filter((r) => r.late) : page.trials.rows);
/** Those of them the options leave. */
export function kept(page, s) {
  const rests = RESTS.filter((t) => s.rests && s.rests.includes(t.id));
  return under(page, s).filter((r) => (!s.phases || s.phases.includes(r.phase)) && (!s.states || s.states.includes(r.state))
    && (!rests.length || rests.some((t) => t.of(r))));
}
/** And of those, the ones being read: one trial, one medicine's, or every one of them. */
export function focus(page, s) {
  const rows = kept(page, s);
  if (s.at && s.at.kind === "trial") return rows.filter((r) => r.id === s.at.id);
  return s.product ? rows.filter((r) => r.medicine === s.product) : rows;
}

/** The options worth offering: only values some trial here has, each with how many do. */
export function options(page, s) {
  const rows = under(page, s), tally = (table, of) => table.map((t) => ({...t, n: rows.filter((r) => of(r, t)).length})).filter((t) => t.n);
  return {phases: tally(PHASES.map((id) => ({id, label: id})), (r, t) => r.phase === t.id),
    states: tally(STATES, (r, t) => r.state === t.id), rests: tally(RESTS, (r, t) => t.of(r))};
}
/** The medicines with a trial under the switch, most trials first. */
export function medicines(page, s) {
  const rows = under(page, s);
  return page.trials.medicines.map((m) => ({...m, n: rows.filter((r) => r.medicine === m.key).length})).filter((m) => m.n)
    .sort((a, b) => b.n - a.n || (a.name < b.name ? -1 : 1));
}
export const medicineOf = (page, row) => (page.trials.medicines.find((m) => m.key === row.medicine) || {name: ""}).name;

// ---------------------------------------------------------------------------------------------
// Sites by country and by town
// ---------------------------------------------------------------------------------------------

export const sitesIn = (rows) => rows.reduce((n, r) => n + r.sites, 0);
export const countryName = (page, code) => (page.trials.countries[code] || [null, code])[1];

/** Sites by country over some trials, most first: {code, name, n, share, trials}. */
export function tally(page, rows) {
  const by = new Map(), all = sitesIn(rows);
  for (const r of rows) for (const [code, n] of Object.entries(r.mix)) {
    const have = by.get(code) || {code, name: countryName(page, code), n: 0, trials: 0};
    have.n += n; have.trials += 1; by.set(code, have);
  }
  return [...by.values()].map((c) => ({...c, share: c.n / all})).sort((a, b) => b.n - a.n || (a.name < b.name ? -1 : 1));
}
/** The same with the US always first, at nought where there is none: a US filing rests on it. */
export function byCountry(page, rows) {
  const all = tally(page, rows), us = all.find((c) => c.code === "US");
  return [us || {code: "US", name: "United States", n: 0, share: 0, trials: 0}, ...all.filter((c) => c !== us)];
}

/** Each town as a dot. ``lit`` ones hold a site of a trial being read and count only those. A
 * place the registry does not put anywhere has no dot. Faint ones come first and the busiest
 * before the rest, so that drawn in this order the small lit ones lie on top. */
export function dots(page, rows, read = rows) {
  const count_ = (some) => {
    const out = new Map();
    for (const r of some) for (const [place, n] of towns(r)) {
      const have = out.get(place) || {n: 0, trials: 0};
      have.n += n; have.trials += 1; out.set(place, have);
    }
    return out;
  };
  const on = count_(read), all = rows === read ? on : count_(rows);
  return [...all].map(([place, d]) => {
    const [name, country, lat, lon] = page.trials.places[place];
    return {id: place, name, country, lat, lon, lit: on.has(place), ...(on.get(place) || d)};
  }).filter((d) => d.lat !== null).sort((a, b) => (a.lit - b.lit) || b.n - a.n || a.id - b.id);
}
/** Sites with no dot, because the registry gives their place no position. */
export function unplaced(page, rows) {
  return rows.reduce((n, r) => n + towns(r).filter(([place]) => page.trials.places[place][2] === null).reduce((m, t) => m + t[1], 0), 0);
}

const MOST_R = 9.5, FULL = 30, SPARSE = 60;
/** How large to draw a town of so many sites, as a function for one map. Area follows sites. A
 * company with few is not drawn as large as one with thousands, and where there are few towns
 * the smallest is drawn larger, because nothing crowds it. ``room`` is the map's size against
 * full size, so that dots do not run together on a small one. */
export function sizer(towns_, room = 1) {
  const most = Math.max(FULL, ...towns_.map((d) => d.n)), least = towns_.length > SPARSE ? 1.3 : 2.6;
  return (n) => room * (least + (MOST_R - least) * Math.sqrt(n / most));
}

const FEW = 20;                      // under this many sites a share says less than the count
/** Each country's sites as one point in the middle of its towns: for its name on the map, for
 * what the globe hides, and for where it opens. */
export function landmarks(page, rows, dots_) {
  const all = sitesIn(rows), by = new Map();
  for (const d of dots_) if (d.lit) by.set(d.country, [...(by.get(d.country) || []), d]);
  const list = tally(page, rows).filter((c) => by.has(c.code)), most = list.length ? list[0].n : 1;
  return list.map((c) => ({
    site: {id: `country-${c.code}`, country: c.code, country_id: page.trials.countries[c.code][0], country_name: c.name, ...middle(by.get(c.code), (d) => d.n)},
    mark: {dim: false, badges: [], r: 0, n: c.n, rank: c.n / most, title: c.name, figure: all < FEW ? count(c.n, "site") : tight(c.share)}}));
}

/** What one country holds of the trials under the switch, and the trials that rest on it. */
export function inCountry(page, s, code) {
  const rows = under(page, s), here = rows.filter((r) => r.mix[code]).sort((a, b) => share(b, code) - share(a, code) || b.mix[code] - a.mix[code]);
  const n = here.reduce((m, r) => m + r.mix[code], 0), all = sitesIn(rows);
  return {n, all, share: all ? n / all : 0, trials: here, of: rows.length, resting: here.filter((r) => leader(r) === code)};
}

/** Trials with a readout still ahead, soonest first. */
export function ahead(page, rows) {
  return rows.filter((r) => r.readout && r.readout.to >= page.as_of)
    .sort((a, b) => (a.readout.to < b.readout.to ? -1 : a.readout.to > b.readout.to ? 1 : 0) || (a.readout.from < b.readout.from ? -1 : 1));
}

// ---------------------------------------------------------------------------------------------
// The table
// ---------------------------------------------------------------------------------------------

/** ``then`` is a second line in the same column, with a heading of its own to sort by. */
export const COLUMNS = [
  {id: "name", label: "Trial", then: {id: "medicine", label: "Medicine"}}, {id: "phase", label: "Phase", then: {id: "state", label: "Status"}},
  {id: "patients", label: "Patients planned", num: true}, {id: "sites", label: "Sites", num: true},
  {id: "us", label: "In the US", num: true}, {id: "top", label: "Over half in"}, {id: "reads", label: "Reads out"},
];
const KEYS = {
  name: (r) => r.name.toLowerCase(), medicine: (r) => r.medicine || null, phase: (r) => PHASES.indexOf(r.phase), state: (r) => STATES.findIndex((t) => t.id === r.state),
  patients: (r) => r.patients, sites: (r) => r.sites, us: (r) => r.us, top: (r) => (r.top ? r.top.share : null), reads: (r) => r.due,
};
export function table(page, s, sort) {
  const rows = focus(page, s.at && s.at.kind === "trial" ? {...s, at: null} : s).map((r) => {
    const code = leader(r);
    return {id: r.id, name: called(r), title: r.title, medicine: medicineOf(page, r), partner: r.partner || "", phase: r.phase, state: r.state, patients: r.patients,
      sites: r.sites || null, us: r.sites ? share(r, "US") : null, top: code ? {name: countryName(page, code), share: share(r, code)} : null,
      reads: reads(r) || MISSING, due: r.readout ? r.readout.to : null};
  });
  return ordered(rows, KEYS, sort);
}
