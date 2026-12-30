/**
 * legend.js: the line under the map. It explains the marks this view has drawn, in one line, and
 * uses the same words as the panels beside it.
 */
import * as chain from "./chain.js";
import * as core from "./core.js";
import * as people from "./people.js";
import {sizer} from "./trials.js";
import {h, chip} from "./dom.js";

const line = (mark, text) => h("span", {class: "k"}, mark, text);
const shape = (cls, tone = "up") => h("i", {class: `km ${cls}`, "data-tone": tone});
const land = (tone, cls = "") => h("i", {class: `km is-land ${cls}`, "data-tone": tone});
const badge = (kind) => h("span", {class: "badge-tag", "data-tone": core.BADGES[kind].tone}, core.BADGES[kind].letter);
/** What a centre does that cannot give the medicine, where all of them do the same. */
const LESS = {collects: "only collects cells", surgery: "only takes the tumour", training: "in training"};
const half = () => h("i", {class: "km is-round is-half", "data-tone": "up"});

export function legend(page, s, scene, room) {
  const lit = scene.items.filter((i) => !i.mark.dim),
    has = (test) => lit.some(({mark, site}) => test(mark, site)),
    towns = scene.dots.filter((d) => d.lit);
  const own = has((m, x) => x.group === "own"),
    hired = has((m, x) => x.group === "contract"),
    tone = s.view === "supply" ? "text" : s.view === "fda" ? "muted" : "up";
  const who = () => [
    own && line(shape("is-round is-hollow", tone), "own"),
    hired && line(shape("is-diamond is-hollow", tone), "contract or partner"),
  ];
  const only = has((m) => m.ring) && line(shape("is-ring", tone), "only plant for a medicine"),
    rough = has((m) => m.rough) && line(shape("is-rough", "muted"), "town, not address");
  return {
    plants: () => [
      !s.product &&
        !core.lone(page) &&
        has((m) => m.fill === "solid" && m.figure) &&
        h(
          "span",
          {class: "k is-lead"},
          page.sites.some((x) => x.revenue.share)
            ? "Size and figure: share of sales"
            : "Size and figure: sales of what it makes",
        ),
      own && line(shape("is-round"), "own"),
      hired && line(shape("is-diamond"), "contract or partner"),
      has((m) => m.tone === "down") && line(shape("is-round", "down"), "serious FDA findings"),
      has((m) => m.tone === "up" && m.fill === "none") && line(shape("is-round is-hollow"), "lined up or for trials"),
      only,
      !s.product &&
        page.countries.some((c) => c.kind === "operations") &&
        line(land("muted", "is-hatch"), "plant there, address not given"),
    ],
    fda: () => [
      ...["OAI", "VAI", "NAI", "none"]
        .filter((k) => has((m) => m.glyph === core.FDA[k].glyph))
        .map((k) => line(chip(core.FDA[k], 13), core.FDA[k].label.toLowerCase())),
      ...Object.entries(core.BADGES)
        .filter(([k]) => has((m) => m.badges.includes(k)))
        .map(([k, b]) => line(badge(k), b.label.toLowerCase())),
      who(),
      only,
    ],
    supply: () => {
      const rates = lit
        .map(({site}) => (page.tariff.countries[site.country] || {}).rate)
        .filter((r) => r !== undefined);
      const head = page.tariff.status === "agreement" ? "Rate without its agreement" : "US tariff by country";
      return [
        rates.length > 0 && h("span", {class: "k is-lead"}, head),
        [...new Set(rates)].sort((a, b) => a - b).map((r) => line(land(core.rateTone(r)), `${r}%`)),
        who(),
        only,
      ];
    },
    capacity: () => [
      has((m) => m.fill === "none") && line(shape("is-round is-hollow"), "announced"),
      has((m) => m.fill === "half") && line(half(), "being built"),
      has((m) => m.fill === "solid") && line(shape("is-round"), "built or open"),
      has((m) => m.fill === "cross") && line(shape("is-round is-cross", "muted"), "closing or dropped"),
      has((m, x) => x.group === "contract" && !m.theirs) && line(shape("is-diamond is-hollow"), "contract or partner"),
      has((m) => m.theirs) && line(shape("is-diamond is-hollow", "muted"), "another company's project"),
      has((m) => m.shape === "triangle") && line(shape("is-tri"), "R&D"),
      has((m) => m.shape === "square") && line(shape("is-hollow"), "offices"),
      scene.items.length > lit.length && line(shape("is-dot", "muted"), "no project"),
    ],
    china: () => [
      own && line(shape("is-round"), "own"),
      hired && line(shape("is-diamond"), "contract or partner"),
      has((m) => m.fill === "none") && line(shape("is-round is-hollow"), "announced"),
      towns.length > 0 && line(shape("is-round is-town", "text"), "trial sites, by how many"),
      rough,
    ],
    trials: () => {
      const steps = [
          ...new Set(core.scaleSteps(Math.max(0, ...towns.map((d) => d.n))).map((n) => Math.max(1, Math.round(n)))),
        ],
        size = sizer(towns, room);
      return [
        towns.length > 0 && h("span", {class: "k is-lead"}, "Trial sites in a town"),
        towns.length > 0 &&
          steps.map((n) =>
            line(
              h("i", {
                class: "km is-round is-town",
                "data-tone": "text",
                style: `width:${2 * size(n)}px;height:${2 * size(n)}px`,
              }),
              n.toLocaleString("en-GB"),
            ),
          ),
        scene.tone === "up" && scene.dots.length > towns.length && line(shape("is-dot", "muted"), "its other trials"),
        has((m) => m.fill === "solid") && line(shape("is-round"), "plant for a medicine on sale"),
        has((m) => m.fill === "none") && line(shape("is-round is-hollow"), "plant lined up"),
      ];
    },
    chain: () => {
      const all = chain.centres(page, chain.medicineOf(page, s)),
        some = (test) => all.some(test),
        num = (text, cls = "") => h("i", {class: `sc-n is-small ${cls}`.trim(), "data-tone": "up"}, text);
      return [
        has((m) => m.fill !== "none") && line(num("1"), "a plant, numbered by step"),
        has((m) => m.fill === "none") &&
          line(
            num("1", "is-hollow"),
            has((m) => m.fill !== "none") ? "not in use for it yet" : "a plant, by step, not in use for it yet",
          ),
        has((m) => m.tone === "down") &&
          line(h("i", {class: "sc-n is-small", "data-tone": "down"}, "1"), "serious FDA findings"),
        some((c) => c.gives) &&
          line(
            h("i", {class: "sc-dot", "data-tone": "fda"}),
            chain.listOf(page, chain.medicineOf(page, s)) ? "centre that can give it" : "accredited programme",
          ),
        some((c) => !c.gives) &&
          line(
            h("i", {class: "sc-dot is-none", "data-tone": "fda"}),
            LESS[[...new Set(all.filter((c) => !c.gives).map((c) => c.kind))].join()] || "does part of it",
          ),
        scene.arcs.length > 0 && line(h("i", {class: "sc-link"}), "order of the steps, not routes"),
        only && line(shape("is-ring"), "only plant for a step"),
        rough,
      ];
    },
    people: () => {
      const m = core.measureOf(page, s),
        parts = m ? people.parts(page, m) : [],
        {nowhere, unsplit} = people.off(parts),
        rest = parts.find((p) => p.rest);
      return [
        h(
          "span",
          {class: "k is-lead"},
          !parts.length
            ? "No source read splits its staff or sales by country"
            : m.key === "sales"
              ? "Share of sales"
              : "Share of staff",
        ),
        parts.length > 0 &&
          h(
            "span",
            {class: "shades"},
            people.SHADES.map((much, i) =>
              h(
                "span",
                null,
                h("i", {style: `--much:${100 * much}%`}),
                i ? `${people.BREAKS[i - 1]}%+` : `under ${people.BREAKS[0]}%`,
              ),
            ),
          ),
        rest &&
          line(
            land("muted", "is-hatch"),
            `${rest.row.label[0].toLowerCase()}${rest.row.label.slice(1)}, ${core.percent(rest.row.share)}`,
          ),
        nowhere >= 0.005 && line("", `on no country, ${core.percent(nowhere)}`),
        unsplit >= 0.005 && line("", `not split, ${core.percent(unsplit)}`),
        lit.length > 0 && line(shape("is-round is-hollow", "text"), "its own sites"),
      ];
    },
  }
    [s.view]()
    .flat()
    .concat(
      core.ofSites(s.view) && lit.length >= 12 ? line(h("span", {class: "plus"}, "+2"), "two more close by") : [],
    );
}
