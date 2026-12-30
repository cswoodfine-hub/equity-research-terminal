/**
 * sheet_trials.js: the fact sheet of one trial, and the part of a country's that is about
 * trials. All of a company's trials, or one medicine's, are panels (evidence.js).
 */

import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {cap, fact, head, proof, quiet, section, shareRow} from "./pieces.js";

const {count, dateText, percent} = core;
const whole = (n) => n.toLocaleString("en-GB");
const countries = (n) => (n === 1 ? "one country" : `${n} countries`);
const dots = (...words) => words.filter(Boolean).join(" \u00b7 ");

/** Sites by country as bars, the US first whatever it holds. */
function where(page, rows, act, least) {
  const by = t.byCountry(page, rows), most = Math.max(...by.map((c) => c.share));
  return folding("where", by.map((c) => shareRow(c.name, c.share, whole(c.n), most, () => act.pick({kind: "country", code: c.code}, true))), {least, weight: 2});
}
/** A trial as a line to click. */
export function trialRow(page, r, figure, act, sub) {
  return h("button", {class: "row is-plain", type: "button", title: r.title, onclick: () => act.trial(r.id)},
    h("span", {class: "row-main"}, h("span", {class: "row-name is-two-lines"}, t.called(r)), h("span", {class: "row-sub is-line"}, sub || dots(t.medicineOf(page, r), r.phase))), h("span", {class: "row-figure"}, figure));
}
/** One trial: where its sites are, how far it has got and when it reads out. */
export function trial(page, s, act, opened) {
  const r = t.trialOf(page, s.at.id), [grade, box] = proof(page.trials), name = t.medicineOf(page, r);
  const rule = t.noUS(r) && page.rules.find((x) => x.id === "cn-fda-data");
  const open = r.open === null ? "" : dots(`${whole(r.open)} open`, r.waiting ? `${whole(r.waiting)} not open yet` : "");
  return [head(r.name, dots(name, r.phase, t.stateLabel(r.state)), act, grade), box,
    r.title && r.title !== r.name && h("p", {class: "lead"}, r.title),
    r.sites > 0 ? h("section", {class: "part", "data-lead": ""}, cap(`${count(r.sites, "site")} in ${countries(Object.keys(r.mix).length)}`, "sites, not patients"), where(page, [r], act, 2)) : quiet("The registry lists no site for it yet."),
    rule && part("rule", "No US site", 1, opened, "What FDA asks of data from abroad", fact("FDA's rule", rule.text, rule)),
    section(null, [open && fact("Sites", open, null), fact("Patients", r.patients ? `${whole(r.patients)} planned` : core.MISSING, null), r.start && fact("Started", dateText(r.start), null),
      fact("Reads out", r.readout ? [t.reads(r), h("span", {class: "dated-more"}, t.BASIS[r.readout.basis])] : "No date on the terminal's calendar", null),
      r.partner && fact("Run by", r.partner, null),
      fact("Registry", h("a", {href: `https://clinicaltrials.gov/study/${r.id}`, target: "_blank", rel: "noopener noreferrer"}, r.id), null)])];
}

/** What a country holds of the trials: its share, and the ones that lean on it most. */
export function here(page, s, c, act, rank, opened) {
  const got = t.inCountry(page, s, c.code), late = t.lateOnly(page, s), noun = late ? "late-stage trial" : "trial";
  if (!got.of) return null;
  const title = late ? "Late-stage trials" : "Trials", most = got.resting.length > 0;
  if (!got.n) return part("here", title, rank, opened, "No site here", quiet(`None of the ${count(got.of, noun)} lists a site here.`));
  return part("here", title, rank, opened, `${percent(got.share)} of the sites, in ${whole(got.trials.length)} of ${whole(got.of)}`, [
    h("p", null, h("strong", null, percent(got.share)), ` of the sites: ${whole(got.n)} of ${whole(got.all)}, in ${whole(got.trials.length)} of ${count(got.of, noun)}.`),
    most && h("p", {class: "med-sub"}, got.resting.length === 1 ? "One has over half of its sites here." : `${whole(got.resting.length)} have over half of their sites here.`),
    folding("here", (most ? got.resting : got.trials).map((r) => trialRow(page, r, percent(t.share(r, c.code)), act)), {least: 1, weight: 2, cls: "rows"})]);
}
