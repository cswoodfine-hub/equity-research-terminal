/**
 * sheet_people.js: the fact sheet of one region: its figure, the countries that figure is for,
 * and what stands there. Sales and staff by country are panels (evidence.js).
 */

import * as core from "./core.js";
import * as p from "./people.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {fact, head, proof, quiet, section, siteRow} from "./pieces.js";
import {tally} from "./trials.js";

const {count, dateText, list, percent} = core;
const when = (row) => (row.period ? row.period[0].toLowerCase() + row.period.slice(1) : dateText(row.as_of)).replace(/^year (?=\d)/, "");
const staffed = (x) => [x.facts.staff && `Staff: ${x.facts.staff.text}`, x.place].filter(Boolean).join(" \u00b7 ");
const sitesOf = (sites, rank, act, opened, title) => sites.length > 0 && part("own", title, rank, opened, list(sites.slice(0, 2).map((x) => x.name)),
  folding("own", sites.map((x) => siteRow(x, "", act, staffed(x))), {cls: "rows"}), h("span", {class: "cap-note"}, String(sites.length)));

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
