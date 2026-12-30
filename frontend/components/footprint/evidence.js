/**
 * evidence.js: the right-hand panels for clinical trials, and for sales and staff. One trial,
 * one country and one region have a fact sheet of their own (sheet.js).
 */
import * as core from "./core.js";
import * as t from "./trials.js";
import * as p from "./people.js";
import {h} from "./dom.js";
import {proof} from "./pieces.js";
import {panel} from "./panels.js";

const {count, dateText, list, percent, tight} = core;
const whole = (n) => n.toLocaleString("en-GB");
/** A name, a bar, a figure and a percent. */
export function barRow(name, share, most, figure, go, cls = "") {
  return h(
    go ? "button" : "div",
    {class: `barrow ${cls}`.trim(), type: go ? "button" : null, onclick: go || null},
    h("span", {class: "barrow-name"}, name),
    h(
      "span",
      {class: "bar1", "aria-hidden": "true"},
      h("i", {style: `width:${((100 * share) / (most || 1)).toFixed(1)}%`}),
    ),
    h("span", {class: "num is-soft"}, figure),
    h("span", {class: "num"}, tight(share)),
  );
}

export function trials(page, s, act) {
  const rows = t.focus(page, s),
    own = page.trials.medicines.find((m) => m.key === s.product),
    late = t.lateOnly(page, s),
    noun = late ? "late-stage trial" : "trial";
  if (!page.trials.rows.length)
    return [
      panel(
        "where",
        "No active trial to show",
        null,
        h(
          "p",
          {class: "say"},
          page.trials.note || "ClinicalTrials.gov lists none that is still running for this company.",
        ),
        {grow: 0},
      ),
    ];
  const sites = t.sitesIn(rows),
    by = t.byCountry(page, rows),
    most = Math.max(0, ...by.map((c) => c.share)),
    few = rows.length <= 8,
    none = rows.filter(t.noUS),
    one = rows.filter(t.leader),
    due = t.ahead(page, rows);
  const lean = new Map();
  for (const r of one) lean.set(t.leader(r), (lean.get(t.leader(r)) || 0) + 1);
  const said = [...lean]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 2)
    .map(([code, n]) => `${n} in ${core.inWords(t.countryName(page, code))}`);
  const same = new Set(rows.map((r) => t.medicineOf(page, r))).size === 1,
    dated = due.length > 0;
  const line = (r, when) =>
    h(
      "button",
      {
        class: `trialrow${when === null ? "" : " is-dated"}${few ? " is-whole" : ""}`,
        type: "button",
        title: r.title,
        onclick: () => act.trial(r.id),
      },
      when !== null && h("span", {class: "num is-soft"}, when || "no date"),
      h(
        "span",
        {class: "trialrow-name"},
        h("b", null, t.called(r)),
        h("small", null, [!same && t.medicineOf(page, r), when === null && r.phase].filter(Boolean).join(" \u00b7 ")),
      ),
      h(
        "span",
        {class: "bar1", "aria-hidden": "true"},
        h("i", {style: `width:${(100 * t.share(r, "US")).toFixed(0)}%`}),
      ),
      h("span", {class: "num"}, r.sites ? tight(t.share(r, "US")) : core.MISSING),
    );
  const head = (dated) =>
    h(
      "div",
      {class: `trialrow is-head${dated ? " is-dated" : ""}`},
      dated && h("span", null, "Reads out"),
      h("span", null, "Trial"),
      h("span", {class: "trialrow-us"}, "Sites in the US"),
    );
  return [
    panel(
      "where",
      "Where the sites are",
      `${count(sites, "site")}, ${count(rows.length, noun)}${own ? ` of ${own.name}` : ""}`,
      sites ? null : h("p", {class: "say"}, "No site is listed yet."),
      {
        grow: Math.min(8, by.length) + 1.6,
        rows: by.map((c) =>
          barRow(c.name, c.share, most, whole(c.n), () => act.pick({kind: "country", code: c.code}, true)),
        ),
        foot:
          one.length > 0 &&
          rows.length > 1 &&
          h(
            "p",
            {class: "keys"},
            `${one.length === rows.length ? "Every trial has" : one.length === 1 ? "One has" : `${one.length} have`} most of its sites in one country: ${list(said)}.`.replace(
              "have most of its",
              "have most of their",
            ),
          ),
      },
    ),
    few
      ? panel("each", rows.length === 1 ? "The trial" : "Each trial", null, head(dated), {
          grow: rows.length + 2,
          rows: rows.map((r) => line(r, dated ? t.reads(r) : null)),
        })
      : due.length > 0 &&
        panel("due", "Next to read out", `${due.length} dated`, head(true), {
          grow: 6,
          rows: due.map((r) => line(r, t.reads(r))),
        }),
    !few &&
      none.length > 0 &&
      panel("none", `${none.length} with no US site`, "FDA sets extra tests for these", null, {
        grow: 4,
        rows: none.map((r) => {
          const [code] = Object.keys(r.mix);
          return h(
            "button",
            {class: "trialrow is-most", type: "button", title: r.title, onclick: () => act.trial(r.id)},
            h("span", {class: "trialrow-name"}, h("b", null, t.called(r)), h("small", null, t.medicineOf(page, r))),
            h(
              "span",
              {class: "trialrow-most"},
              code ? `${t.countryName(page, code)} ${percent(t.share(r, code))}` : "",
            ),
          );
        }),
      }),
    foot(page, rows),
  ];
}

/** Whose record this is, when it was read, and what the count leaves out. */
function foot(page, rows) {
  const lost = t.unplaced(page, rows),
    {read, unread} = page.trials;
  return h(
    "p",
    {class: "keys is-foot"},
    [
      `Sites, not patients. ClinicalTrials.gov, read ${dateText(read)}, without the trials that were stopped.`,
      unread > 0 && `${count(unread, "trial")} new or changed since, not read yet.`,
      lost > 0 && `${count(lost, "site")} ${lost === 1 ? "has" : "have"} no position there: counted, not on the map.`,
    ]
      .filter(Boolean)
      .join(" "),
  );
}

const TITLES = {sales: "Where it earns", staff: "Where it employs", tax: "Staff, tax report"};
const when = (row) =>
  (row.period ? row.period[0].toLowerCase() + row.period.slice(1) : dateText(row.as_of)).replace(/^year (?=\d)/, "");
/** The sources several figures rest on, each named once, rated as the weakest of them. */
function basis(rows) {
  const all = new Map(rows.flatMap((r) => r.evidence.map((e) => [`${e.source}|${e.quote}|${e.note}`, e])));
  return {
    rating: rows
      .map((r) => r.rating)
      .sort()
      .pop(),
    evidence: [...all.values()],
  };
}
export function peoplePanels(page, s, act) {
  const m = core.measureOf(page, s),
    order = [m, ...page.people.measures.filter((x) => x !== m)].filter(Boolean),
    sites = core.ownSites(page);
  const split = (x) => {
    const total = p.rowOf(page, x.total),
      all = p.parts(page, x),
      {unsplit} = p.off(all),
      most = Math.max(unsplit, ...all.map((q) => q.row.share)),
      [grade, box] = proof(basis([total, ...all.map((q) => q.row)]));
    const go = (q) => () =>
      act.pick(q.row.area ? {kind: "country", code: q.row.area} : {kind: "region", id: q.id}, true);
    const rows = [...all.filter((q) => !q.rest), ...all.filter((q) => q.rest)].map((q) =>
      barRow(q.row.label, q.row.share, most, p.figureOf(q.row, true), go(q)),
    );
    if (unsplit >= 0.005)
      rows.push(
        h(
          "div",
          {class: "barrow is-rest"},
          h("span", {class: "barrow-name"}, "Not split by country"),
          h("span"),
          h("span"),
          h("span", {class: "num"}, percent(unsplit)),
        ),
      );
    return panel(x.key, TITLES[x.key] || x.label, when(total), null, {
      grow: rows.length <= (x === m ? 8 : 3) ? 0 : x === m ? 8 : 4,
      rows: rows.length ? rows : [h("p", {class: "say"}, "No filing read splits it by country.")],
      foot: [
        h("p", {class: "totals"}, h("span", null, "Total"), h("b", null, p.figureOf(total)), grade),
        box,
        [total.note, ...p.blanks(page, x)].filter(Boolean).map((text) => h("p", {class: "note"}, text)),
      ],
    });
  };
  if (!order.length)
    return [
      panel(
        "none",
        "Sales and staff",
        null,
        h("p", {class: "say"}, `No filing read gives ${page.name}'s sales or staff.`),
        {grow: 0},
      ),
      own(),
    ];
  function own() {
    return (
      sites.length > 0 &&
      panel("own", "Its own sites", count(sites.length, "site"), null, {
        grow: 3,
        rows: sites.map((x) =>
          h(
            "button",
            {class: "ownrow", type: "button", onclick: () => act.pick({kind: "site", id: x.id}, true)},
            h("b", null, x.name),
            h(
              "small",
              null,
              [
                core.typeText(x),
                x.facts.staff && `${core.brief(x.facts.staff.text).replace(/^./, (c) => c.toLowerCase())} staff`,
              ]
                .filter(Boolean)
                .join(", "),
            ),
            h("span", {class: "rest-code"}, x.country),
          ),
        ),
      })
    );
  }
  return [...order.map(split), own()];
}
