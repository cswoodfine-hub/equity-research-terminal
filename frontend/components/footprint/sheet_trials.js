/**
 * sheet_trials.js: where the evidence comes from. The panels for all of the company's trials,
 * one medicine's or one trial's, and the part of a country's panel that is about trials.
 */

import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {cap, fact, head, proof, quiet, said, section, shareRow} from "./pieces.js";

const {count, dateText, percent} = core;
const FEW = 8;                       // up to this many trials are listed one by one
const whole = (n) => n.toLocaleString("en-GB");
const countries = (n) => (n === 1 ? "one country" : `${n} countries`);
const dots = (...words) => words.filter(Boolean).join(" \u00b7 ");
const worded = (word, figure) => [h("span", {class: "words"}, word), figure];

/** Sites by country as bars, the US first whatever it holds. */
function where(page, rows, act, least) {
  const by = t.byCountry(page, rows), most = Math.max(...by.map((c) => c.share));
  return folding("where", by.map((c) => shareRow(c.name, c.share, whole(c.n), most, () => act.pick({kind: "country", code: c.code}, true))), {least, weight: 2});
}
/** A trial as a line to click. */
export function trialRow(page, r, figure, act, sub) {
  return h("button", {class: "row is-plain", type: "button", title: r.title, onclick: () => act.trial(r.id)},
    h("span", {class: "row-main"}, h("span", {class: "row-name is-line"}, t.called(r)), h("span", {class: "row-sub is-line"}, sub || dots(t.medicineOf(page, r), r.phase))), h("span", {class: "row-figure"}, figure));
}
const dueRow = (r, act) => h("button", {class: "row is-dated", type: "button", title: r.title, onclick: () => act.trial(r.id)}, h("span", {class: "dated-when"}, t.reads(r)), h("span", {class: "is-line"}, t.called(r)));
const topOf = (page, r) => { const [code] = Object.keys(r.mix); return code ? worded(t.countryName(page, code), percent(t.share(r, code))) : ""; };
const inUS = (r) => (!r.sites ? worded("No site listed") : t.noUS(r) ? worded("No US site") : worded("US", percent(t.share(r, "US"))));

/** Where the trials that lean on one country lean: "17 in China, 6 in the United States". */
function leaning(page, rows) {
  const by = new Map();
  for (const r of rows) by.set(t.leader(r), (by.get(t.leader(r)) || 0) + 1);
  return [...by].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([code, n]) => `${n} in ${t.countryName(page, code)}`).join(", ");
}

/** Every trial the switch and the options leave, or one medicine's. */
export function trials(page, s, act, opened) {
  if (!page.trials.rows.length) return head("No active trial to show", page.trials.note || "ClinicalTrials.gov lists none that is still running for this company.");
  const rows = t.focus(page, s), own = page.trials.medicines.find((m) => m.key === s.product), few = rows.length <= FEW;
  const noun = t.lateOnly(page, s) ? "late-stage trial" : "trial", [grade, box] = proof(page.trials);
  const sites = t.sitesIn(rows), size = sites ? `${count(sites, "site")} in ${countries(t.tally(page, rows).length)}` : "No site listed yet";
  const none = rows.filter(t.noUS), one = rows.filter(t.leader), due = few ? [] : t.ahead(page, rows);
  const list = (key, title, rank, some, figure, brief, sub) => some.length > 0 && part(key, title, rank, opened, brief, folding(key, some.map((r) => trialRow(page, r, figure(r), act, sub && sub(r))), {cls: "rows"}));
  const each = (r) => dots(!own && t.medicineOf(page, r), r.phase, r.readout && `reads out ${t.reads(r)}`);
  return [head(own ? own.name : count(rows.length, noun), own ? dots(count(rows.length, noun), size) : size, own ? act : null, grade), box,
    sites > 0 && part("where", "Where the sites are", 0, opened, t.byCountry(page, rows).slice(0, 2).map((c) => `${c.name} ${percent(c.share)}`).join(", "), where(page, rows, act, 3), h("span", {class: "cap-note"}, "sites, not patients")),
    few ? list("each", rows.length === 1 ? "The trial" : "Each trial", 1, rows, inUS, count(rows.length, "trial"), each)
      : [due.length > 0 && part("due", "Next to read out", 1, opened, said(t.reads(due[0]), t.called(due[0])), folding("due", due.slice(0, 12).map((r) => dueRow(r, act)), {cls: "rows"})),
        list("none", `${none.length} with no US site`, 2, none, (r) => topOf(page, r), none.length && t.called(none[0])),
        list("one", `${one.length} mostly in one country`, 3, one, (r) => topOf(page, r), leaning(page, one))],
    foot(page, rows, act, few)];
}

/** What the count leaves out, and when the registry was read. */
function foot(page, rows, act, few) {
  const lost = t.unplaced(page, rows), one = lost === 1;
  return h("section", {class: "part"}, quiet(`ClinicalTrials.gov, read ${dateText(page.trials.read)}. Trials that were stopped or withdrawn are left out.`,
    lost > 0 && ` ${count(lost, "site")} ${one ? "has" : "have"} no position in the registry, so ${one ? "it is" : "they are"} counted and not on the map.`,
    page.trials.unread > 0 && ` ${count(page.trials.unread, "trial")} new or changed since, not read yet.`),
  !few && h("p", {class: "quiet"}, h("button", {class: "link", type: "button", onclick: () => act.show("table")}, `All ${whole(rows.length)} as a table`)));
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
