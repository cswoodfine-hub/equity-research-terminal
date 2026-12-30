/**
 * sheet_patients.js: how a cell, gene or radioligand therapy gets to a patient. Its four steps
 * in the order they happen, where it is sold, and who makes it.
 */

import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {fact, head, proof, quiet, siteRow} from "./pieces.js";
import {trialRow} from "./sheet_trials.js";
import {trialsOf} from "./views.js";

const {count, list} = core;
const brief = (names) => list(names.length > 3 ? [...names.slice(0, 2), `${names.length - 2} more`] : names);

/** One step. Its text is left out where the page's own answer, above, has just said it. */
function step(d, told) {
  const [grade, box] = proof(d);
  return h("li", {class: "way-step"}, h("div", {class: "way-row"}, h("span", {class: "way-name"}, d.step_text), h("div", null, h("strong", null, d.headline), !told.includes(d.text) && h("p", {class: "med-sub"}, d.text)), grade), box);
}

/** The hospitals in its trials: where it has been given, which is not where it can be bought. */
function hospitals(page, rows, own, act, opened) {
  if (!rows.length) return null;
  const by = t.tally(page, rows), sites = t.sitesIn(rows);
  return part("hospitals", "Trial hospitals", 4, opened, `${count(sites, "site")} in ${by.length === 1 ? "one country" : `${by.length} countries`}`,
    [folding("hospitals", rows.map((r) => trialRow(page, r, r.sites.toLocaleString("en-GB"), act)), {cls: "rows"}),
      quiet(`${count(sites, "site")} in ${by.length === 1 ? by[0].name : `${by.length} countries`} in ${count(rows.length, "trial")}. A hospital in a trial is not always one that can give the medicine once it is on sale.`)]);
}

export function patients(page, s, act, opened) {
  const own = core.therapy(page, s), rows = trialsOf(page, s);
  if (!own) return [head("Not read yet", `How ${core.whose(page.name)} therapies are collected, made and delivered has not been read yet.`), hospitals(page, rows, own, act, opened)];
  const steps = page.delivery.filter((d) => String(d.asset_id || d.product) === own.key);
  const {lead, more} = page.answers.patients, told = `${lead} ${more}`;
  const on = core.markets(page, s).filter((c) => c.kind === "sold").sort((a, b) => (b.code === "US") - (a.code === "US")), off = core.markets(page, s).filter((c) => c.kind === "cleared");
  const plants = core.marks(page, s).filter((i) => !i.mark.dim), place = (c) => h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "country", code: c.code}, true)}, c.name);
  const listed = (key, title, rank, some) => some.length > 0 && part(key, title, rank, opened, brief(some.map((c) => c.name)), folding(key, some.map((c) => fact(place(c), c.text, c))));
  return [head(`How ${own.name} reaches a patient`),
    h("section", {class: "part", "data-lead": ""}, h("ol", {class: "way"}, steps.map((d) => step(d, told)))),
    listed("sold", `On sale in ${on.length === 1 ? "one country" : `${on.length} countries`}`, 1, on),
    listed("cleared", "Not on sale yet", 2, off),
    plants.length > 0 && part("plants", "Where it is made", 3, opened, brief(plants.map((i) => i.mark.title)), folding("plants", plants.map(({site, mark}) =>
      siteRow(site, h("span", {class: "words"}, mark.fill === "none" ? "Lined up" : site.group === "own" ? "Own" : site.role === "contract" ? "Contract" : "Partner"), act, [mark.figure, site.place].filter(Boolean).join(" \u00b7 "))), {cls: "rows"})),
    hospitals(page, rows, own, act, opened)];
}
