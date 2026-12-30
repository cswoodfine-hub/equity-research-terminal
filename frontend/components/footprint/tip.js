/**
 * tip.js: what the map says of a mark, a town, a treatment centre or a shaded country when the
 * pointer is on it.
 */
import * as core from "./core.js";
import * as people from "./people.js";
import {clinicTip} from "./chain_view.js";
import {h, chip} from "./dom.js";

const name = (text) => h("div", {class: "tip-name"}, text);
const soft = (...kids) => h("div", {class: "soft"}, kids);
const figure = (text) => text && h("div", {class: "tip-figure"}, text);
const state = (mark, text) => h("div", {class: "tip-state"}, mark, text);
const badge = (kind) => {
  const {tone, letter, label} = core.BADGES[kind];
  return state(h("span", {class: "badge-tag", "data-tone": tone}, letter), label);
};

/** What the pointer says of a shaded country: its share, and the region the figure is for where
 * it is not the country's own. */
function counted(page, s, id) {
  const at = people.placeOf(page, s, id);
  if (!at) return null;
  if (!at.part) return [name(at.name), soft(`No ${at.m.key === "sales" ? "sales" : "staff"} figure on file for it`)];
  const {row} = at.part;
  return [
    name(at.name),
    !at.own && soft(`Counted in \u201c${row.label}\u201d`),
    figure(core.percent(row.share)),
    h("div", null, `of ${people.nounOf(row)}, ${people.figureOf(row)}`),
  ];
}
/** A town with trial sites. */
function tested(page, d) {
  const country = d.country === core.CHINA ? "China" : (page.trials.countries[d.country] || ["", ""])[1];
  return [
    name(d.name),
    soft(country),
    figure(core.count(d.n, "site")),
    h("div", null, d.trials === 1 ? "in one trial" : `in ${d.trials.toLocaleString("en-GB")} trials`),
  ];
}
/** What a medicine made in a country would pay to enter the US, and what this company pays now. */
function rated(page, x) {
  const rule = page.tariff.countries[x.country],
    deal = page.tariff.status === "agreement" && rule && rule.rate > 0;
  return (
    rule && [
      figure(x.country === "US" ? "No tariff" : `${rule.rate}%`),
      `on medicines made in ${core.inWords(x.country_name)}`,
      deal && `0% until ${core.dateText(page.tariff.until)} by its own agreement`,
    ]
  );
}

export function tipOf(page, s, set) {
  if (set.place) return counted(page, s, set.place);
  if (set.dot) return set.dot.clinic ? clinicTip(page, s, set.dot.clinic) : tested(page, set.dot);
  const {site: x, mark} = set.lead,
    more = set.members.length - 1,
    p = core.mainProject(x),
    r = x.revenue;
  const makes = core
      .made(page, x)
      .filter((m) => m.counted)
      .map((m) => m.name),
    named = makes.length && `${makes.slice(0, 3).join(", ")}${makes.length > 3 ? ` and ${makes.length - 3} more` : ""}`;
  const lines = {
    chain: () => [
      mark.figure &&
        `${mark.ns.length > 1 ? "Steps" : "Step"} ${mark.digits.replace("-", " to ")}: ${mark.figure.toLowerCase()}`,
      x.group === "own" ? "Run by the company itself" : x.operator && `Run by ${x.operator}`,
      mark.fill === "none" && "Not in use for it yet",
      mark.tone === "down" && "Serious FDA findings",
      mark.ring && "The only plant for a step, by a source",
    ],
    plants: () => [
      figure(mark.figure),
      named,
      r.only > 0 && `${core.alone(page, x)} for ${core.money(r.only, r.unit)} of it`,
      mark.tone === "down" && "Serious FDA findings",
    ],
    fda: () => [
      x.fda && state(chip(core.resultOf(x)), core.resultOf(x).label),
      x.fda && x.fda.ended && core.dateText(x.fda.ended),
      mark.badges.map(badge),
    ],
    supply: () => [rated(page, x)],
    capacity: () => [
      p && figure(p.amount ? core.money(p.amount, p.currency) : p.status_text),
      p && p.name,
      p && p.whose && `${core.whose(p.whose)} project`,
      p && p.due_text,
    ],
    china: () => [x.status_text, named && `Makes ${named}`],
    trials: () => [named ? `Makes ${named}` : core.typeText(x)],
    people: () => [core.typeText(x), x.facts.staff && `Staff: ${x.facts.staff.text}`],
  }[s.view]();
  return [
    name(x.name),
    soft(x.place),
    lines
      .flat()
      .filter(Boolean)
      .map((t) => (typeof t === "string" ? h("div", null, t) : t)),
    more > 0 &&
      h("div", {class: "soft tip-more"}, `${core.count(more, "more site")} under this mark. Click to separate them.`),
  ];
}
