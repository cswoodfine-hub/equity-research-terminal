/**
 * digest.js: the figures the panels, the tiles and the lines on the left have in common: how much
 * of a company's sales use each plant, how much of that has no other plant on file that does the
 * same, and how each medicine is made. Shares are of the company's own reported sales.
 */
import * as core from "./core.js";

export const MAKING = ["api", "biologic", "vector", "cells", "fill", "device"];
const INGREDIENT = new Set(["api", "biologic", "vector"]),
  DOSE = new Set(["cells", "fill", "device"]);
const held = new WeakMap();

/** Everything below, once a page. */
export function digest(page) {
  if (held.has(page)) return held.get(page);
  const serious = new Set(page.sites.filter((x) => core.serious(page, x)).map((x) => x.id));
  const site = new Map(page.sites.map((x) => [x.id, x]));

  // A tie between a medicine and a plant that only the trade press makes is shown as such.
  const best = new Map();
  for (const x of page.sites)
    for (const l of x.links)
      if (l.mine && l.stage === "commercial" && MAKING.includes(l.step)) {
        const k = `${l.asset_id || l.product} ${x.id}`;
        if (!best.has(k) || l.rating < best.get(k)) best.set(k, l.rating);
      }
  const press = (m, id) => best.get(`${m.key} ${id}`) === "D";
  const medicines = page.products
    .map((p) => {
      const at = (steps, live) => [
        ...new Set(
          p.sites
            .filter(
              (x) => steps.has(x.step) && (live ? x.counted : ["planned", "clinical", "authorised"].includes(x.stage)),
            )
            .map((x) => x.site),
        ),
      ];
      const spread = p.sites.some((x) => x.counted && x.sole === core.SPREAD);
      // One entry a job: a step, or one active ingredient of a medicine that has several.
      const by = MAKING.flatMap((step) => {
        const here = p.sites.filter((x) => x.step === step && x.counted);
        return [...new Set(here.flatMap(core.jobsOf))].map((job) => ({
          step,
          job,
          at: [...new Set(here.filter((x) => core.jobsOf(x).includes(job)).map((x) => x.site))],
        }));
      });
      const lone = by.filter((s) => s.at.length === 1);
      const alone = (step) => lone.some((s) => s.step === step);
      const stated = p.sites.find((x) => x.counted && (x.sole === "only" || x.sole === "own_only") && alone(x.step));
      const live = by.length > 0,
        ahead =
          !live &&
          p.sites.some((x) => MAKING.includes(x.step) && ["planned", "clinical", "authorised"].includes(x.stage));
      const verdict = !live
        ? ahead
          ? "ahead"
          : "none"
        : stated
          ? "only"
          : spread
            ? "many"
            : !lone.length
              ? "more"
              : lone.every((s) => core.unsaid(s.job))
                ? "unsure"
                : "one";
      const weigh = (id) => site.get(id).revenue.share || 0;
      const order = (ids) => ids.sort((a, b) => weigh(b) - weigh(a) || (site.get(a).name < site.get(b).name ? -1 : 1));
      return {
        ...p,
        value: p.revenue ? p.revenue.value : 0,
        share: p.inside ? p.share || 0 : 0,
        by,
        verdict,
        stated,
        ingredient: order(at(INGREDIENT, live)),
        dose: order(at(DOSE, live)),
        pack: order([
          ...new Set(
            p.sites
              .filter((x) => x.step === "pack" && x.counted === false && x.stage === "commercial")
              .map((x) => x.site),
          ),
        ]),
        trouble: p.sites.some((x) => x.counted && serious.has(x.site)),
      };
    })
    .sort((a, b) => b.value - a.value || (b.verdict !== "none") - (a.verdict !== "none") || (a.name < b.name ? -1 : 1));

  /** One plant: the medicines on sale that use it, and of those the ones with no other plant on
   * file that is known to do a job done here. */
  const plants = page.sites
    .filter((x) => x.group)
    .map((x) => {
      const uses = medicines.filter((m) => m.by.some((s) => s.at.includes(x.id)));
      const alone = uses.filter((m) => m.verdict !== "many" && m.by.some((s) => s.at.length === 1 && s.at[0] === x.id));
      const sum = (some) => some.reduce((n, m) => n + m.share, 0),
        told = (some) => sum(some) > 0 && sum(some.filter((m) => press(m, x.id))) > sum(some) / 2;
      return {
        site: x,
        id: x.id,
        uses,
        alone,
        press: told(uses),
        alonePress: told(alone),
        share: x.revenue.share || 0,
        aloneShare: Math.min(sum(alone), x.revenue.share || 0),
        size: x.revenue.size,
        serious: serious.has(x.id),
        letter: core.letterOf(page, x),
      };
    })
    .sort(
      (a, b) =>
        b.share - a.share || b.size - a.size || b.uses.length - a.uses.length || (a.site.name < b.site.name ? -1 : 1),
    );

  const of = new Map(plants.map((x) => [x.id, x]));
  const out = {
    press,
    medicines,
    plants,
    plant: (id) => of.get(id) || null,
    medicine: (key) => medicines.find((m) => m.key === key) || null,
    serious,
    touched: medicines.filter((m) => m.trouble).reduce((n, m) => n + m.share, 0),
    sells: Boolean(page.revenue.total && page.revenue.total.value > 0),
    built: plants.filter((x) => x.site.built),
  };
  held.set(page, out);
  return out;
}

export const VERDICT = {
  only: {label: "Only plant", tone: "text", says: "A source says it is the only plant for a step"},
  one: {
    label: "One on file",
    tone: "flag",
    says: "At least one step or ingredient has a single plant on file. That does not mean there is no other",
  },
  unsure: {
    label: "Not clear",
    tone: "flag",
    says: "Several plants are on file, but no source says which of its ingredients each one makes",
  },
  more: {
    label: "Two or more",
    tone: "up",
    says: "Every step and ingredient we know of has at least two plants on file",
  },
  many: {label: "Many alike", tone: "up", says: "Made near patients at many plants alike"},
  ahead: {label: "Lined up", tone: "muted", says: "Not on sale. These plants are named for it"},
  none: {label: "Not found", tone: "muted", says: "No source read ties it to a plant"},
};
/** What a step is called where there is little room. */
export const SHORT = {
  api: "Ingredient",
  biologic: "Ingredient",
  vector: "Vector",
  cells: "Cells",
  fill: "Finished dose",
  device: "Device",
  pack: "Packing",
  test: "Testing",
  release: "Release",
};
/** What to call a plant in a line of words: its town, or its own name too where the company has
 * two plants in that town, as AstraZeneca has Gärtuna and Snäckviken in Södertälje. */
export function placeOf(page, x) {
  const town = core.town(x),
    own = x.name
      .split(", ")
      .find(
        (part) =>
          part !== town &&
          part !== x.operator &&
          !(x.operator || "").includes(part.split(" (")[0]) &&
          !page.name.includes(part),
      );
  const twin = digest(page).plants.some(
    (p) =>
      p.id !== x.id &&
      p.uses.length &&
      p.site.group === x.group &&
      core.town(p.site) === town &&
      p.site.operator === x.operator,
  );
  return twin && own ? (own.includes(town) ? own : `${own}, ${town}`) : town;
}
/** What FDA is to decide, without the words that say it is a decision: "Voxzogo in hypochondroplasia", or
 * "Libtayo: a dose every six weeks" where it is a new dose or form and not a disease. */
export const decided = (title) =>
  title
    .replace(/^FDA decision due on /, "")
    .replace(
      / (?:PDUFA|decision), (?:treatment of )?(.+)$/,
      (all, what) => `${/^(an? |once-|twice-)/.test(what) ? ":" : " in"} ${what}`,
    )
    .replace(/ (PDUFA|decision)$/, "")
    .replace(/^[a-z](?=[a-z])/, (c) => c.toUpperCase());
