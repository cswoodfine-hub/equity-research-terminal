/**
 * sheet.js: the fact sheet in the right-hand column, for what has no panels of its own there: a
 * few sites close together, a country, a region or a trial, and a company whose plants have not
 * been researched yet. Every fact carries its rating, and the rating opens the sources behind
 * it. A trial and a region have files of their own.
 */

import * as core from "./core.js";
import {h, add, chip} from "./dom.js";
import {folding, foldTo, part} from "./fold.js";
import {NAMES, nounOf, within} from "./people.js";
import {fact, head, section, siteRow, tariffOn} from "./pieces.js";
import {region} from "./sheet_people.js";
import {here, trial} from "./sheet_trials.js";

const {money, percent, count, list} = core;
let opened = new Set();             // lists the reader has asked for in full, on this sheet
let on = "";                        // what the sheet is about

/** The sheet again for a new height: what fits is worked out afresh. */
export const refit = (host) => foldTo(host, opened);

export function renderSheet(host, page, s, act) {
  const now = JSON.stringify([page.ticker, s.view, s.at, s.product, s.measure]), at = s.at || {};
  if (on !== now) opened = new Set();                  // before the sheet is built, which reads it
  on = now;
  const body = {
    group: () => group(page, at.ids.map((id) => core.siteOf(page, id)).filter(Boolean), s, act),
    country: () => country(page, core.countryOf(page, at.code), s, act),
    region: () => region(page, at.id, act, opened),
    trial: () => trial(page, s, act, opened),
  }[at.kind] || (() => waiting(page, act));
  add(host, [body()]);
  host.dataset.view = s.view;
  foldTo(host, opened);
}

/** A company nobody has read the plants of: the ones that have been, to go to instead. */
function waiting(page, act) {
  const line = (c) => [h("span", {class: "row-main"}, h("span", {class: "row-name"}, c.name)), h("span", {class: "row-figure"}, c.ticker)];
  return [head(page.name, "Not researched yet"),
    page.sites.length > 0 && section("On the map", h("div", {class: "rows"}, page.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act)))),
    section("Researched so far", folding("researched", page.researched_companies.map((c) => (act.opens(c.ticker)
      ? h("button", {class: "row is-plain", type: "button", onclick: () => act.open(c.ticker)}, line(c)) : h("div", {class: "row is-plain"}, line(c)))), {least: 3, cls: "rows"}))];
}

function figureFor(page, x, s) {
  const mark = core.markOf(page, x, s, core.largest(page));
  if (s.view === "fda" && x.fda) return [chip(core.FDA[x.fda.state] || core.FDA.none), h("span", null, mark.figure || "None listed")];
  if (s.view === "capacity") { const p = core.mainProject(x); return p ? mark.figure || p.status_text : ""; }
  if (s.view === "supply") { const r = page.tariff.countries[x.country]; return r && x.built ? `${r.rate}%` : ""; }
  return x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "";
}
function group(page, sites, s, act) {
  const places = new Set(sites.map((x) => x.country_name));
  return [head(`${sites.length} sites close together`, list([...places].slice(0, 4)), act),
    h("section", {class: "part"}, folding("sites", sites.map((x) => siteRow(x, figureFor(page, x, s), act)), {least: 3, cls: "rows"}))];
}

const TIES = {origin: "Made there", operations: "Works there", tie: "Tie", sold: "On sale", cleared: "Approved"};
/** A country on its own: what the company earns, employs, makes and tests there. */
function country(page, c, s, act) {
  const small = (text) => text && text[0].toLowerCase() + text.slice(1);
  const of = (r) => [`${percent(r.share)} of all ${nounOf(r)}`, small(r.period)].filter(Boolean).join(", ");
  const share = (r) => [r.figure || "Not reported", r.share !== null && h("span", {class: "dated-more"}, of(r)), r.note && h("span", {class: "dated-more"}, r.note)];
  const rule = c.rule && c.sites.some((x) => x.built) && tariffOn(c.code, core.inWords(c.name)), first = s.view === "trials";
  // A figure for a region counts the country and does not say how much of it is the country's.
  const wide = within(page, c.code).map(({part: {id, row}}) => ({id, row}));
  const inside = ({id, row}) => fact(NAMES[row.what], ["Counted in ", h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "region", id}, true)}, row.label), h("span", {class: "dated-more"}, of(row))], row);
  const earns = (c.areas.length > 0 || wide.length > 0 || rule) && part("earns", c.areas.length || wide.length ? "Business there" : "Tariff", 1, opened,
    c.areas.map((r) => `${NAMES[r.what]} ${r.share === null ? r.figure || "not reported" : percent(r.share)}`).join(", ") || (wide.length ? `Counted in ${wide[0].row.label}` : `${c.rule.rate}%`),
    [c.areas.map((r) => fact(NAMES[r.what], share(r), r)), wide.map(inside), rule]);
  const tests = here(page, s, c, act, first ? 0 : 3, opened);
  return [head(c.name, c.sites.length ? `${count(c.sites.length, "site")} on file for ${page.name}` : `No site with an address is on file for ${page.name}`, act),
    first && tests, earns,
    c.sites.length > 0 && part("sites", "Sites", 2, opened, list(c.sites.slice(0, 2).map((x) => x.name)), folding("sites", c.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act, x.place)), {least: 2, weight: 2, cls: "rows"})),
    c.facts.length > 0 && part("facts", "Known by country only", 4, opened, c.facts[0].text, folding("facts", c.facts.map((f) => fact(f.product || TIES[f.kind], f.text, f)))),
    !first && tests];
}
