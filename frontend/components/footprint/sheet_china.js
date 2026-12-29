/**
 * sheet_china.js: how much rests on China. Four shares side by side, each of a whole the
 * company or a registry states, then what stands behind them. A share nobody reports is said
 * to be missing, because it is not nought.
 */

import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {folding, part} from "./fold.js";
import {fact, head, proof, quiet, siteRow, tariffOn} from "./pieces.js";
import {trialRow} from "./sheet_trials.js";
import {chinaSites, chinaTrials} from "./views.js";

const {count, dateText, list, money, percent} = core;

/** One share: its bar and percent, and under it the figures it is worked out from. */
function bar(b) {
  const [grade, box] = proof(b), told = b.share !== null;
  return h("div", {class: "stake"}, h("div", {class: "stake-row"}, h("span", {class: "stake-name"}, b.label),
    told ? h("span", {class: "share-bar", "aria-hidden": "true"}, b.share > 0 && h("i", {style: `width:${Math.max(1, 100 * b.share).toFixed(1)}%`})) : h("span", {class: "soft"}, b.text),
    h("span", {class: "row-figure"}, told ? [b.about && h("span", {class: "words"}, "about"), percent(b.share)] : core.MISSING), grade || h("span")),
  (told || b.note) && h("div", {class: "med-sub"}, [told && b.share > 0 && b.text, b.note].filter(Boolean).join(". ").replace(/\.\./g, ".")), box);
}

function siteLine(page, x, act) {
  const makes = [...new Set(x.links.filter((l) => l.mine && l.counted).map((l) => l.product))];
  const to = [...new Set(x.links.filter((l) => l.mine && l.counted).flatMap((l) => l.market))];
  const where = to.length && !to.includes("US") && !to.includes("World") ? ", not for the US on any record read" : "";
  return siteRow(x, x.status === "operating" ? "" : h("span", {class: "words"}, x.status_text), act, makes.length ? `Makes ${list(makes)}${where}` : [core.typeText(x), x.place].join(" \u00b7 "));
}

export function china(page, s, act, opened) {
  const c = page.china, sites = chinaSites(page), rows = chinaTrials(page), only = new Set(c.only);
  const here = (p) => sites.some((x) => x.id === p.site), ahead = page.projects.filter((p) => p.ahead && here(p));
  const ties = page.countries.filter((x) => x.code === core.CHINA), tariff = tariffOn(core.CHINA, "China"), built = Boolean(tariff) && sites.some((x) => x.built);
  const project = (p) => h("div", {class: "med"}, h("div", {class: "supply-row"}, h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "site", id: p.site}, true)}, p.name), h("span", {class: "num"}, p.amount ? money(p.amount, p.currency) : "")),
    h("div", {class: "med-sub"}, [p.status_text, core.brief(p.due_text)].filter(Boolean).join(" \u00b7 ")));
  return [head("What rests on China", "The mainland. Hong Kong, Macau and Taiwan are counted apart."),
    h("section", {class: "part", "data-lead": ""}, c.bars.map(bar)),
    sites.length > 0 && part("sites", count(sites.length, "site"), 1, opened, list(sites.slice(0, 2).map((x) => x.name)), folding("sites", sites.map((x) => siteLine(page, x, act)), {cls: "rows"})),
    rows.length > 0 && part("resting", `${count(rows.length, "trial")} mostly there`, 2, opened, only.size ? `${only.size} run nowhere else` : t.called(rows[0]),
      [folding("resting", rows.map((r) => trialRow(page, r, only.has(r.id) ? h("span", {class: "words"}, "China only") : percent(t.share(r, core.CHINA)), act)), {cls: "rows"}),
        quiet(`${c.late ? "Late-stage trials" : "Trials"} with over half their sites in China.`)]),
    ahead.length > 0 && part("ahead", "Being built", 3, opened, ahead[0].name, folding("ahead", ahead.map(project))),
    ties.length > 0 && part("ties", "Ties and approvals", 4, opened, ties[0].text, folding("ties", ties.map((x) => fact(x.product || "Company", x.text, x)))),
    part("rules", "US rules", 5, opened, list(page.rules.map((r, i) => (i ? r.title[0].toLowerCase() + r.title.slice(1) : r.title)).concat(built ? "tariff" : [])),
      h("div", {class: "rules"}, page.rules.map((r) => fact(r.title, r.text, r)), built && tariff))];
}
