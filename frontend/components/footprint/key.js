/**
 * key.js: what the map's marks mean, and what one says when the pointer is on it. The key
 * explains the marks this view has drawn and no others.
 */

import * as core from "./core.js";
import * as people from "./people.js";
import {sizer} from "./trials.js";
import {h, chip, shapeMark, outline} from "./dom.js";

const line = (mark, text) => h("div", {class: "legend-row"}, h("span", {class: "legend-mark"}, mark), h("span", null, text));
const swatch = (tone, text, cls = "") => line(h("span", {class: `swatch ${cls}`.trim(), "data-tone": tone, "aria-hidden": "true"}), text);
const filled = (name) => h("svg", {class: "shape", width: 14, height: 14, viewBox: "-7 -7 14 14", "aria-hidden": "true"},
  h("path", {class: `mark-body is-${name}`, "data-tone": name === "cross" ? "muted" : "up", d: outline("circle", 5)}),
  name === "cross" && h("path", {class: "mark-cross", d: "M-2.5-2.5L2.5 2.5M2.5-2.5L-2.5 2.5"}));
/** Two or three circles at the size the map draws them, each with its figure. */
const circles = (title, sizes, cls) => h("div", {class: "legend-size"}, h("span", null, title), h("div", {class: "legend-circles"}, sizes.map(([r, text]) => {
  const high = 2 * Math.max(...sizes.map(([x]) => x)) + 2;
  return h("span", null, h("svg", {width: 2 * r + 2, height: high, "aria-hidden": "true"}, h("circle", {class: cls, cx: r + 1, cy: high - r - 1, r})), text);
})));
/** The five shades in a row, with the percent at which each gives way to the next. */
const ramp = (title) => h("div", {class: "legend-size"}, h("span", null, title), h("div", {class: "ramp"},
  people.SHADES.map((much, i) => h("span", null, h("i", {style: `--much:${100 * much}%`}), i > 0 && h("b", null, `${people.BREAKS[i - 1]}%`)))));
const dot = (tone) => h("span", {class: "town-key", "data-tone": tone, "aria-hidden": "true"});

/** What the people view shades, and what of the total it cannot. */
function shaded(page, s, has) {
  const m = core.measureOf(page, s), list = people.parts(page, m), {nowhere, unsplit} = people.off(list), rest = list.find((p) => p.rest);
  const rows = [], shapes = shapesOf(has), sites = core.ownSites(page).length;
  if (list.length) rows.push(ramp(m.key === "sales" ? "Share of sales" : "Share of staff"));
  if (rest) rows.push(line(h("span", {class: "swatch is-hatched", "aria-hidden": "true"}), `${rest.row.label}, ${core.percent(rest.row.share)}`));
  if (nowhere >= 0.005) rows.push(line("", `On no country, ${core.percent(nowhere)}`));
  if (unsplit >= 0.005) rows.push(line("", `Not split by country, ${core.percent(unsplit)}`));
  for (const [fill, text] of [["solid", "Its own site, staff on file"], ["none", "Its own site"]]) {
    if (has((k) => k.fill === fill)) rows.push(line(shapeMark(shapes.length === 1 ? shapes[0].shape : "circle", "text", fill === "solid"), text));
  }
  return {rows: [...rows, ...drawn(has)], shown: m ? people.totalOf(people.rowOf(page, m.total)) : `${sites} site${sites === 1 ? "" : "s"} of its own`};
}

const shapesOf = (has) => core.TYPES.filter((t) => has((m) => m.shape === t.shape));
/** What a mark's shape and its outline mean, where either says something. */
function drawn(has) {
  const shapes = shapesOf(has);
  return [shapes.length > 1 && h("div", {class: "legend-shapes"}, shapes.map((t) => line(shapeMark(t.shape, "muted", false), t.label))),
    has((m) => m.rough) && line(h("span", {class: "rough-key", "aria-hidden": "true"}), "Placed by town, not address")].filter(Boolean);
}

const FILLS = [["none", "Announced"], ["half", "Being built"], ["solid", "Built, approved or open"], ["cross", "Closing, sold or dropped"]];

/** The key's lines for one scene, and beside its title how much of what there is is on show.
 * ``room`` is the map's own, so that a circle here is as large as the one it stands for. */
export function keyOf(page, s, scene, room = 1) {
  const lit = scene.items.filter((i) => !i.mark.dim), unit = page.revenue.total ? page.revenue.total.unit : "USD";
  const has = (test) => lit.some(({site, mark}) => test(mark, site));
  if (s.view === "people") return shaded(page, s, has);
  const towns = scene.dots.filter((d) => d.lit), rows = [];
  if (s.view === "plants") {
    const top = core.largest(page), steps = has((m) => m.fill === "solid") ? core.scaleSteps(top) : [];
    if (steps.length) rows.push(circles("Sales of medicines made there", steps.map((v) => [core.radius(v, top), core.money(v, unit)]), "size-ring"));
    if (has((m) => m.tone === "up" && m.fill === "none")) rows.push(line(shapeMark("circle", "up", false), "Lined up, allowed or for trials"));
  } else if (s.view === "fda") {
    for (const k of ["OAI", "VAI", "NAI", "none"]) if (has((m) => m.glyph === core.FDA[k].glyph)) rows.push(line(chip(core.FDA[k], 14), core.FDA[k].label));
    for (const [k, b] of Object.entries(core.BADGES)) if (has((m) => m.badges.includes(k))) rows.push(line(h("span", {class: "badge-tag", "data-tone": b.tone}, b.letter), b.label));
    if (has((m) => m.r > 8)) rows.push(h("div", {class: "soft"}, "Larger marks, more sales"));
  } else if (s.view === "supply") {
    const rates = [...new Set(lit.map(({site}) => (page.tariff.countries[site.country] || {}).rate).filter((r) => r !== undefined))].sort((a, b) => a - b);
    if (rates.length) rows.push(h("div", null, "US tariff by country"));
    for (const r of rates) rows.push(swatch(core.rateTone(r), `${r}%`));
  } else if (s.view === "trials") {
    const most = Math.max(0, ...towns.map((d) => d.n)), steps = core.scaleSteps(most).map((n) => Math.max(1, Math.round(n)));
    const size = sizer(towns, room);
    if (towns.length) rows.push(circles("Trial sites in a town", [...new Set(steps)].map((n) => [size(n), n.toLocaleString("en-GB")]), scene.tone === "up" ? "town-ring is-up" : "town-ring"));
    if (scene.tone === "up" && scene.dots.length > towns.length) rows.push(line(dot("muted"), "The company's other trials"));
    if (has((m) => m.fill === "solid")) rows.push(line(shapeMark("circle", "up", true), "Plant for a medicine on sale"));
    if (has((m) => m.fill === "none")) rows.push(line(shapeMark("circle", "up", false), "Plant lined up or for trials"));
  } else {
    const live = s.view === "patients" ? [["solid", "Makes it for sale"], ["none", "Lined up or for trials"]] : FILLS;
    for (const [k, text] of live) if (has((m) => m.fill === k)) rows.push(line(filled(k), text));
    if (s.view === "capacity" && scene.items.length > lit.length) rows.push(line(h("span", {class: "dot-key", "aria-hidden": "true"}), "No project on file"));
    const sold = core.markets(page, s);
    if (s.view === "patients" && sold.some((c) => c.kind === "sold")) rows.push(swatch("up", "On sale", "is-land"));
    if (s.view === "patients" && sold.some((c) => c.kind === "cleared")) rows.push(swatch("up", "Approved, not on sale yet", "is-land is-quiet"));
    if (towns.length) rows.push(line(dot("text"), s.view === "china" ? "Trial sites in China" : "Hospitals in its trials"));
  }
  if (has((m) => m.ring)) rows.push(line(h("span", {class: "ring-key", "aria-hidden": "true"}), s.view === "patients" ? "Its only plant for that step" : "Its only plant for a medicine"));
  rows.push(...drawn(has));
  if (s.view === "plants" && !s.product && page.countries.some((c) => c.kind === "operations")) rows.push(line(h("span", {class: "swatch is-hatched", "aria-hidden": "true"}), "Works here, address not given"));
  return {rows, shown: s.view === "trials" || (scene.tested && !lit.length) ? core.count(scene.tested, "trial site")
    : `${lit.length === page.sites.length ? "" : `${lit.length} of `}${core.count(page.sites.length, "site")}`};
}

/** What the pointer says of a shaded country: its share, and the region the figure is for where
 * it is not the country's own. */
function counted(page, s, id) {
  const at = people.placeOf(page, s, id), name = h("div", {class: "tip-name"}, at ? at.name : "");
  if (!at) return null;
  if (!at.part) return [name, h("div", {class: "soft"}, `No ${at.m.key === "sales" ? "sales" : "staff"} figure on file`)];
  const {row} = at.part;
  return [name, !at.own && h("div", {class: "soft"}, `Counted in \u201c${row.label}\u201d`), h("div", {class: "tip-figure"}, core.percent(row.share)),
    h("div", null, `of ${people.nounOf(row)}, ${people.figureOf(row)}`)];
}

/** The lines of the note beside a mark: its figure first, then what the figure is. */
export function tipOf(page, s, set) {
  if (set.place) return counted(page, s, set.place);
  if (set.dot) {
    const d = set.dot;
    return [h("div", {class: "tip-name"}, d.name), h("div", {class: "soft"}, d.country === "CN" ? "China" : (page.trials.countries[d.country] || ["", ""])[1]),
      h("div", {class: "tip-figure"}, core.count(d.n, "site")), h("div", null, d.trials === 1 ? "in one trial" : `in ${d.trials.toLocaleString("en-GB")} trials`)];
  }
  const {site: x, mark} = set.lead, more = set.members.length - 1;
  const rule = page.tariff.countries[x.country], p = core.mainProject(x), r = x.revenue;
  const makes = core.made(page, x).filter((m) => m.counted).map((m) => m.name);
  const named = makes.length ? `${makes.slice(0, 3).join(", ")}${makes.length > 3 ? ` and ${makes.length - 3} more` : ""}` : null;
  const figure = (text) => text && h("div", {class: "tip-figure"}, text);
  const lines = {
    plants: () => [figure(mark.figure), named, r.only > 0 && `${core.alone(page, x)} for ${core.money(r.only, r.unit)} of it`],
    fda: () => [x.fda && h("div", {class: "tip-state"}, chip(core.FDA[x.fda.state] || core.FDA.none), (core.FDA[x.fda.state] || core.FDA.none).label), x.fda && x.fda.ended && core.dateText(x.fda.ended),
      mark.badges.map((b) => h("div", {class: "tip-state"}, h("span", {class: "badge-tag", "data-tone": core.BADGES[b].tone}, core.BADGES[b].letter), core.BADGES[b].label))],
    supply: () => [rule && figure(x.country === "US" ? "No tariff" : `${rule.rate}%`), rule && `on medicines made in ${x.country_name}`],
    capacity: () => [p && figure(p.amount ? core.money(p.amount, p.currency) : p.status_text), p && p.name, p && p.due_text],
    china: () => [x.status_text, named && `Makes ${named}`],
    trials: () => [named ? `Makes ${named}` : core.typeText(x)],
    patients: () => [mark.figure, mark.fill === "none" && "Lined up or for trials only", mark.ring && "The only plant for that step"],
    people: () => [core.typeText(x), x.facts.staff && `Staff: ${x.facts.staff.text}`],
  }[s.view]();
  return [h("div", {class: "tip-name"}, x.name), h("div", {class: "soft"}, x.place), lines.flat().filter(Boolean).map((t) => (typeof t === "string" ? h("div", null, t) : t)),
    more > 0 && h("div", {class: "soft tip-more"}, `${core.count(more, "more site")} under this mark. Click to separate them.`)];
}
