/**
 * sheet_people.js: where a company earns and employs. Each total split as its company splits it,
 * the one on the map first, then the sites it runs itself. And the panel of one region, which
 * says what countries its one figure is for.
 */

import * as core from "./core.js";
import * as p from "./people.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {fact, head, proof, quiet, section, shareRow, siteRow} from "./pieces.js";
import {tally} from "./trials.js";

const {count, dateText, list, percent} = core;
const TITLES = {sales: "Where it earns", staff: "Where it employs", tax: "Staff, tax report"};
const when = (row) => (row.period ? row.period[0].toLowerCase() + row.period.slice(1) : dateText(row.as_of)).replace(/^year (?=\d)/, "");

/** A total and its parts as one body of evidence: every source once, rated as the weakest. */
function basis(rows) {
  const by = new Map(rows.flatMap((r) => r.evidence).map((e) => [`${e.source}|${e.quote}|${e.note}`, e]));
  return {rating: rows.map((r) => r.rating).sort().pop(), evidence: [...by.values()]};
}
const go = (act, x) => () => act.pick(x.row.area ? {kind: "country", code: x.row.area} : {kind: "region", id: x.id}, true);

/** One total: its parts as bars, with the rest of the world never held back, and what is left. */
function split(page, m, rank, act, opened) {
  const total = p.rowOf(page, m.total), all = p.parts(page, m), rest = all.filter((x) => x.rest), own = all.filter((x) => !x.rest);
  const most = Math.max(...all.map((x) => x.row.share)), {unsplit} = p.off(all), [grade, box] = proof(basis([total, ...all.map((x) => x.row)]));
  const line = (x) => shareRow(x.row.label, x.row.share, p.figureOf(x.row, true), most, go(act, x), "is-wide");
  const brief = all.length ? own.slice(0, 2).map((x) => `${x.row.label} ${percent(x.row.share)}`).join(", ") : p.totalOf(total);
  return part(m.key, TITLES[m.key], rank, opened, brief, [
    folding(m.key, own.map(line), {least: 2, weight: 2}), rest.map(line),
    unsplit >= 0.005 && h("div", {class: "share is-wide is-left"}, h("span", {class: "share-name"}, "Not split by country"), h("span"), h("span"), h("span", {class: "share-p num"}, percent(unsplit))),
    h("div", {class: "whole"}, h("span", null, total.label.replace(/^All countries/, "Total")), h("span", {class: "num"}, p.figureOf(total)), grade), box,
    total.note && quiet(total.note), !all.length && quiet("No filing read splits it by country."),
    p.blanks(page, m).map((text) => quiet(text))], h("span", {class: "cap-note"}, when(total)));
}

const staffed = (x) => [x.facts.staff && `Staff: ${x.facts.staff.text}`, x.place].filter(Boolean).join(" \u00b7 ");
const sitesOf = (sites, rank, act, opened, title) => sites.length > 0 && part("own", title, rank, opened, list(sites.slice(0, 2).map((x) => x.name)),
  folding("own", sites.map((x) => siteRow(x, "", act, staffed(x))), {cls: "rows"}), h("span", {class: "cap-note"}, String(sites.length)));

export function people(page, s, act, opened) {
  const m = core.measureOf(page, s), order = [m, ...page.people.measures.filter((x) => x !== m)].filter(Boolean), sites = core.ownSites(page);
  return [head("Sales and staff by country", m ? `Shares are of ${core.whose(page.name)} own totals, split as it splits them.` : `No filing read gives ${core.whose(page.name)} sales or staff.`),
    order.map((x, i) => split(page, x, i, act, opened)), sitesOf(sites, m && m.key === "sales" ? 3 : 1, act, opened, "Its own sites")];
}

/** One region: its figure, the countries that figure is for, and what stands there. */
export function region(page, id, act, opened) {
  const {m, part: x} = p.partOf(page, id), {row} = x, total = p.rowOf(page, m.total), [grade, box] = proof(row), n = x.at.length;
  const names = x.at.map((at) => p.nameOf(page, at)), codes = new Set(names.map(([code]) => code)), sites = core.ownSites(page).filter((y) => codes.has(y.country));
  const tests = tally(page, page.trials.rows), some = tests.filter((c) => codes.has(c.code)).reduce((sum, c) => sum + c.n, 0), every = tests.reduce((sum, c) => sum + c.n, 0);
  const what = x.rest ? "Every country the company gives no figure for" : n ? p.lands(n) : "Not a place on the map";
  return [head(row.label, what, act, grade), box,
    h("div", {class: "hero", "data-lead": ""}, h("div", {class: "hero-figure"}, percent(row.share)),
      h("p", null, `of ${p.nounOf(row)}: ${p.figureOf(row)} of ${p.figureOf(total)}, ${when(total)}. One figure${n > 1 ? " for all of them together" : ""}.`), row.note && h("p", {class: "soft"}, row.note)),
    n > 1 && !x.rest && part("covers", "Countries it counts", 2, opened, list(names.slice(0, 3).map(([, name]) => name)), [h("p", null, list(names.map(([, name]) => name).sort())),
      quiet(row.listed ? "The company lists them itself." : "The company does not list them. Which ones it means is our reading.")]),
    sitesOf(sites, 1, act, opened, "Its own sites there"),
    some > 0 && section(null, fact("Trial sites", `${percent(some / every)} of those in its active trials, ${count(some, "site")}`, null))];
}
