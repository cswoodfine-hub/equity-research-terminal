/**
 * card.js: one plant, or one medicine, read as an investor would: what uses it, what else could
 * do the same, what FDA thinks of it and what is next. Every fact keeps its rating, and the
 * rating opens its sources.
 */
import * as core from "./core.js";
import {h, chip} from "./dom.js";
import {digest, VERDICT, MAKING, placeOf} from "./digest.js";
import {badge, head, mini, opens, proof, worth} from "./pieces.js";
import {panel, plan, runBy, spots, aside, star, starKey, told} from "./panels.js";

const {percent, tight, money, count, dateText, list, resultOf} = core;
const few = (words, most = 4) =>
  list(words.length > most ? [...words.slice(0, most - 1), `${words.length - most + 1} more`] : words);
const top = (title, line, act, grade, src, tiles) =>
  h(
    "section",
    {class: "p is-card", "data-key": "top", style: "flex:none"},
    head(title, line, act, grade),
    src,
    h("div", {class: "minis"}, tiles),
  );

const HOW_PLACED = {
  address: "Placed by its street address",
  postcode: "Placed by its postcode, so the point is close and not exact",
  city: "Placed by its town, so the point is not the building",
};
/** The sites a mark also stood for when it was picked, so none of them is lost behind it. */
function closeBy(page, x, near, act) {
  const sites = near.map((id) => core.siteOf(page, id)).filter(Boolean),
    all = sites.length > 3;
  if (!sites.length) return null;
  const link = (text, at) => h("button", {class: "link", type: "button", onclick: () => act.pick(at, true)}, text);
  return h(
    "p",
    {class: "nearby"},
    `${count(sites.length, "more site")} close by: `,
    sites.slice(0, all ? 2 : 3).map((y, i) => [i > 0 && ", ", link(y.name, {kind: "site", id: y.id})]),
    all && [" and ", link(`${sites.length - 2} more`, {kind: "group", ids: [x.id, ...near]})],
  );
}
/** Why a plant has no share of sales, in the few words a tile has for it. */
function noSales(x, made) {
  const planned = made.filter((m) => m.stages.has("planned")).map((m) => m.name);
  if (planned.length) return `lined up for ${few(planned, 1)}`;
  if (x.status === "closed") return "closed or sold";
  return x.group && !x.built ? "not open yet" : "none on sale tied to it";
}
/** Who else uses a plant, and what for. */
function users(page, x, act) {
  const shared = core.others(x);
  return x.users
    .filter((u) => u.ticker !== page.ticker)
    .map((u) => {
      const own = shared.filter((o) => o.owner === u.ticker).map((o) => o.name);
      return [
        act.opens(u.ticker)
          ? h("button", {class: "link", type: "button", onclick: () => act.open(u.ticker)}, u.name)
          : u.name,
        own.length > 0 && ` (${few(own, 3)})`,
      ];
    });
}

export function siteCard(page, x, near, act) {
  const d = digest(page),
    p = d.plant(x.id),
    [grade, src] = proof(x),
    res = resultOf(x),
    rule = page.tariff.countries[x.country],
    deal = page.tariff.status === "agreement";
  const run = x.group === "own" ? `${page.name}'s own` : x.group ? `Run by ${x.operator}` : core.typeText(x),
    made = core.made(page, x),
    hist = x.fda ? x.fda.history : [];
  // An opening or a sale stands with the plant's projects, so only decisions are due here.
  const letters = x.events.filter((e) => !e.ahead && e.kind !== "decision"),
    due = page.due.filter((q) => q.kind === "decision" && (q.sites || []).includes(x.id)),
    also = users(page, x, act);
  const share =
    p && p.share
      ? percent(p.share)
      : x.revenue.size
        ? money(x.revenue.size, x.revenue.unit || (x.revenue.others[0] || {}).unit)
        : core.MISSING;
  const letter = p && p.letter;
  const tiles = [
    mini(
      p && p.site.revenue.only_share > 0.25 ? "down" : p && p.aloneShare >= 0.1 ? "flag" : "text",
      "Sales that use it",
      share,
      !(p && p.share) && x.revenue.others.length
        ? aside(page, x.revenue.others[0])
        : p && p.uses.length
          ? count(p.uses.length, "medicine")
          : noSales(x, made),
    ),
    x.group
      ? mini(
          p && p.serious ? "down" : res.tone,
          "FDA, last look",
          x.fda && x.fda.ended ? dateText(x.fda.ended.slice(0, 7)) : "None",
          letter
            ? `warning letter ${dateText(letter.date.slice(0, 7))}`
            : x.fda && x.fda.state === "unknown"
              ? "no FDA number on file"
              : res.label.toLowerCase(),
        )
      : mini("muted", "Type", x.kinds.includes("rnd") ? "R&D" : "Office", "makes nothing for sale"),
    x.group
      ? mini(
          x.country === "US" || deal ? "up" : rule ? core.rateTone(rule.rate) : "muted",
          "US tariff",
          x.country === "US" ? "None" : deal ? "0%" : rule ? `${rule.rate}%` : core.MISSING,
          x.country === "US"
            ? "made in the US"
            : deal
              ? `${rule ? `${rule.rate}% without the deal` : "by agreement"}`
              : page.tariff.status === "before"
                ? "not in force yet"
                : "patented medicines",
        )
      : mini("muted", "Staff", x.facts.staff ? x.facts.staff.text.split(" ")[0] : core.MISSING, ""),
  ];
  const cols = p && p.uses.length;
  const stop = cols > 0 && stopped(page, p);
  const rows = made.map((m) => {
    const one = d.medicine(m.key),
      lead = m.rows.slice().sort((a, b) => (a.rating < b.rating ? -1 : 1))[0],
      [g, s] = proof({rating: lead.rating, evidence: lead.evidence});
    const stage = [...m.stages].map((k) => core.STAGES[k]).filter(Boolean)[0],
      alone = p && p.alone.some((q) => q.key === m.key);
    return h(
      "div",
      {class: "uses"},
      h(
        "div",
        {class: "uses-row"},
        h("button", {class: "link", type: "button", onclick: () => act.product(m.key, true)}, m.name),
        h(
          "span",
          {class: "num"},
          m.counted && one && one.share
            ? tight(one.share)
            : m.counted && m.revenue
              ? [money(m.revenue.value, m.revenue.unit), star(page, m.revenue)]
              : core.MISSING,
        ),
        step(m),
        h(
          "span",
          {class: "uses-other"},
          !m.counted
            ? stage || ""
            : m.sole === "only" || m.sole === "own_only"
              ? [h("span", {class: "ring-key"}), "only plant"]
              : alone
                ? h("em", null, notClear(one, x) ? "not clear" : "none on file")
                : m.others.length
                  ? spots(
                      page,
                      m.others.map((o) => o.id),
                      act,
                      one,
                      3,
                    )
                  : core.MISSING,
        ),
        g || h("span"),
      ),
      s,
    );
  });
  const place = [x.address, x.city, x.region, x.postcode, x.country_name].filter(Boolean).join(", ");
  const facts = [
    ["hazard", "Named risk"],
    ["capacity", "Capacity"],
    ["staff", "Staff"],
    ["size", "Size"],
    ["since", "Since"],
  ]
    .filter(([k]) => x.facts[k])
    .map(([k, label]) => told(label, k === "since" ? dateText(x.facts[k].text) : x.facts[k].text, x.facts[k]))
    .concat([
      x.uses && told("Used for", x.uses),
      told("Address", [place, h("small", null, HOW_PLACED[x.precision])]),
      x.fei && told(x.fei.includes(",") ? "FDA numbers" : "FDA number", h("span", {class: "num"}, x.fei)),
      x.note && told("Note", x.note),
    ])
    .filter(Boolean);
  // What is ahead, soonest first, then the record, newest first: FDA's inspections, its letters and the rest.
  const ahead = due
    .map((q) => ({
      when: core.brief(q.when || "") || dateText(q.date),
      at: q.date,
      text: q.title,
      more: (x.events.find((e) => e.ahead && e.date === q.date && e.title === q.title) || {}).detail,
      kind: q.kind,
      item: q,
      next: true,
    }))
    .sort((a, b) => (a.at < b.at ? -1 : 1));
  const past = [
    ...letters.map((e) => ({
      when: dateText(e.date),
      at: e.date,
      text: e.title,
      more: e.detail,
      kind: e.kind,
      item: e,
    })),
    ...hist.map((r) => ({
      when: dateText(r.ended),
      at: r.ended,
      text: `Inspection: ${core.FDA[r.result].label.toLowerCase()}`,
      sub: r.area,
      result: r.result,
      cites: r.citations || [],
    })),
  ].sort((a, b) => (a.at < b.at ? 1 : -1));
  const newest = (e) => `${e.text.replace(/^Inspection: /, "")}, ${e.when}`;
  const said = (e) => {
    const [g, s] = e.item ? proof(e.item) : [null, null];
    const [found, list_] =
      e.cites && e.cites.length
        ? opens({class: "link"}, count(e.cites.length, "finding"), () => [
            h("p", {class: "source-top"}, `What FDA wrote up on ${e.when}`),
            h(
              "ul",
              {class: "cites"},
              e.cites.map((c) => h("li", null, c)),
            ),
          ])
        : [null, null];
    return h(
      "div",
      {class: e.next ? "when is-next" : "when"},
      h("span", {class: "num"}, e.when),
      e.result ? chip(core.FDA[e.result], 13) : core.BADGES[e.kind] ? badge(e.kind) : h("span", {class: "when-dot"}),
      h(
        "p",
        null,
        e.text,
        e.sub && h("small", null, e.sub),
        found && [" ", found],
        e.more && h("small", {class: "is-more"}, e.more),
      ),
      g || h("span"),
      s,
      list_,
    );
  };
  return [
    top(x.name, [run, x.place, x.status_text].filter(Boolean).join(" \u00b7 "), act, grade, src, tiles),
    closeBy(page, x, near, act),
    x.revenue.spread.map((m) =>
      h(
        "p",
        {class: "nearby"},
        `One of ${m.plants} plants on file that make ${m.name}. Each serves patients nearby, so no sales are counted here.`,
      ),
    ),
    stop,
    x.projects.length > 0 &&
      panel("projects", x.built ? "New capacity" : "The project", null, null, {
        grow: 0,
        least: 1,
        shut: [2, x.projects.map((q) => [q.name, core.brief(q.due_text)].filter(Boolean).join(": ")).join(", ")],
        rows: x.projects.map((q) => plan(q, act, true)),
      }),
    rows.length > 0 &&
      panel(
        "made",
        "Made here",
        starKey(),
        h(
          "div",
          {class: "uses-row is-head"},
          h("span", null, "Medicine"),
          h("span", {class: "is-end"}, "Sales"),
          h("span", null, "Step here"),
          h("span", null, "Other plants"),
          h("span"),
        ),
        {grow: rows.length > 5 ? 6 : 0, rows, least: Math.min(4, rows.length)},
      ),
    (x.group || ahead.length + past.length > 0) &&
      panel("record", "On the record", ahead.length ? "next first" : "newest first", null, {
        grow: 5,
        least: 3,
        shut: ahead.length + past.length > 0 && [3, newest([...ahead, ...past][0])],
        rows:
          ahead.length + past.length
            ? [...ahead, ...past].map(said)
            : [
                h(
                  "p",
                  {class: "say"},
                  "FDA lists no inspection. Its list leaves out visits before approval and by states, so this is not a clean record.",
                ),
              ],
      }),
    panel("facts", "The site", null, null, {
      grow: 0,
      least: 1,
      shut: [1, [x.address, x.city].filter(Boolean).join(", ")],
      rows: [
        also.length > 0 &&
          told(
            "Also used by",
            also.map((u, i) => h("span", {class: "one-of"}, i > 0 && ", ", u)),
          ),
        ...facts,
      ].filter(Boolean),
    }),
  ];
}
/** Whether all that keeps a medicine from having a second plant for the work done here is that no source says
 * which of its ingredients each plant makes. */
const notClear = (m, x) =>
  m.by.filter((s) => s.at.length === 1 && s.at[0] === x.id).every((s) => core.unsaid(s.job)) &&
  m.by.some((s) => s.job !== s.step && !s.at.includes(x.id));
/** The steps a plant does for a medicine, and for whom where no US source names it. */
function step(m) {
  const steps = [...new Set(m.rows.map(core.inShort))].join(", "),
    only = m.counted && core.onlyFor(m),
    unsaid = m.rows.some((l) => l.part && !l.part.names.length),
    more = [m.sole_text, ...m.notes].filter(Boolean).join(" ");
  return h(
    "span",
    {class: "uses-step", title: [steps, only && `Named only for ${only}.`, more].filter(Boolean).join(". ")},
    steps,
    unsaid && h("small", null, "not said which"),
    only && h("small", null, `for ${only}`),
  );
}
/** What a stop would touch, by the record: sales whose medicines use the plant, and of those the
 * part with nothing else on file that does the same. It is not a forecast of sales lost. */
function stopped(page, p) {
  const only = p.site.revenue.only_share || 0,
    some = p.alone,
    all = p.share,
    rest = Math.max(0, all - p.aloneShare),
    backed = p.uses.filter((m) => !some.includes(m) && m.share),
    named = some.filter((m) => m.share),
    left = p.uses.filter((m) => !m.share).length;
  if (!all) return null; // a company with no total has no share to touch
  const year = page.revenue.total.year,
    uncounted =
      left > 0 && h("p", {class: "is-aside"}, `Not counted: ${count(left, "medicine")} with no ${year} sales on file.`);
  return h(
    "section",
    {
      class: "p is-stop",
      "data-key": "stop",
      "data-tone": p.aloneShare >= 0.1 || p.serious ? "down" : "flag",
      style: "flex:none",
    },
    h("h2", null, h("span", null, "If this plant stopped"), h("small", null, "what it would touch, not a forecast")),
    h(
      "div",
      {class: "stopbar", "aria-hidden": "true"},
      p.aloneShare > 0 && h("i", {class: "is-alone", style: `flex:${p.aloneShare}`}),
      rest > 0.001 && h("i", {class: "is-backed", style: `flex:${rest}`}),
      h("i", {style: `flex:${Math.max(0, 1 - all)}`}),
    ),
    !some.length
      ? h(
          "div",
          {class: "stoptext"},
          h(
            "p",
            null,
            h("b", {class: "is-backed"}, percent(all)),
            ` of sales use it: ${few(backed.map((m) => m.name))}. ${backed.length === 1 ? "It has" : backed.length === 2 ? "Both have" : "Each has"} another plant on file that does the same.`,
          ),
          uncounted,
        )
      : h(
          "div",
          {class: "stoptext"},
          h(
            "p",
            null,
            h("b", null, percent(p.aloneShare)),
            named.length
              ? ` of sales, ${few(named.map((m) => m.name))}: ${only >= p.aloneShare - 0.005 && only > 0 ? "no other plant, by the company's own account" : "no second plant on file that does the same"}.`
              : " of sales would have no other plant on file.",
          ),
          backed.length > 0 &&
            h(
              "p",
              null,
              h("b", {class: "is-backed"}, percent(rest)),
              ` of sales, ${few(backed.map((m) => m.name))}: another plant on file does the same.`,
            ),
          uncounted,
        ),
  );
}

/** Which of a medicine's several active ingredients a plant makes. */
const which = (q) =>
  !q.jobs ? "" : !q.part ? "all of them" : q.part.names.length ? list(q.part.names) : "not said which";

/** A medicine's steps in order, each with the plants on file for it. */
export function stepsPanel(page, p, act, title) {
  const d = digest(page),
    steps = [...MAKING, "pack", "test", "release"]
      .map((id) => ({id, at: p.sites.filter((q) => q.step === id)}))
      .filter((q) => q.at.length);
  const row = (q, step) => {
    const x = core.siteOf(page, q.site),
      res = resultOf(x),
      bad = d.serious.has(x.id),
      [g, s] = proof(x.links.find((l) => l.mine && l.step === step && String(l.asset_id || l.product) === p.key) || {});
    return h(
      "div",
      {class: "chainrow"},
      h(
        "button",
        {class: "chainrow-in", type: "button", onclick: () => act.pick({kind: "site", id: x.id}, true)},
        h("span", {class: `at is-${x.group || "other"}`, "data-tone": bad ? "down" : "up"}, x.country),
        h("span", {class: "chainrow-name"}, h("b", null, placeOf(page, x)), h("small", null, runBy(x))),
        h(
          "em",
          q.jobs ? {class: "is-part"} : null,
          core.STAGES[q.stage] || (q.sole === "only" || q.sole === "own_only" ? "only plant" : which(q)),
        ),
        chip(res, 13),
      ),
      g || h("span"),
      s,
    );
  };
  if (!steps.length)
    return panel("steps", title, null, h("p", {class: "say"}, "No source read ties this medicine to a plant."), {
      grow: 0,
    });
  const made = steps.filter((q) => MAKING.includes(q.id)),
    later = steps.filter((q) => !MAKING.includes(q.id));
  const spot = (q) => {
    const x = core.siteOf(page, q.site);
    return h(
      "button",
      {
        class: "rate2",
        type: "button",
        "data-tone": d.serious.has(x.id) ? "down" : "muted",
        title: `${x.name}. ${x.group === "own" ? "Its own" : `Run by ${x.operator}`}. FDA: ${resultOf(x).label.toLowerCase()}`,
        onclick: () => act.pick({kind: "site", id: x.id}, true),
      },
      placeOf(page, x).split(", ").pop(),
      h("b", null, x.country),
    );
  };
  const rows = made.flatMap((q, i) => {
    const n = q.at.filter((y) => y.counted).length,
      end = i === made.length - 1;
    return [
      h(
        "div",
        {class: "chainstep-name"},
        h("i", null, String(i + 1)),
        h("b", null, core.stepLabel(q.id)),
        h("small", null, n === 1 ? "one plant on file" : n ? `${n} plants` : ""),
      ),
      ...q.at
        .slice()
        .sort((a, b) => b.counted - a.counted)
        .map((y) => {
          const line = row(y, q.id);
          if (end) line.classList.add("is-end");
          return line;
        }),
    ];
  });
  for (const q of later)
    rows.push(
      h(
        "div",
        {class: "later-row"},
        h("span", null, core.stepLabel(q.id)),
        h("div", {class: "places"}, [...new Map(q.at.map((y) => [y.site, y])).values()].map(spot)),
      ),
    );
  return panel("steps", title, "from ingredient to pack", null, {
    grow: 6,
    rows,
    least: Math.min(5, rows.length),
    cls: "is-made",
  });
}
/** Which sales a medicine's figure is, in the few words a tile has for it. */
function whichSales(page, p, m) {
  if (!p.revenue) return p.owner === page.ticker ? "none on file" : `booked by ${p.owner_name}`;
  return core.apart(page, p.revenue) || (m.share ? `${percent(m.share)} of the total` : "");
}
/** Where the US supply is made, by whose word, and the rate a medicine made there would meet. */
function forUS(page, p) {
  const row = core.supplyOf(page, p),
    [some, who] = row.named.length
      ? [row.named, "A US source names"]
      : row.eu.length
        ? [row.eu, "No US source names a plant. The EU record names"]
        : [row.asia, "No US source names a plant. A licence in Asia or New Zealand names"];
  const at = some.length ? some : row.origin,
    away = [...new Set(at.map((q) => q.rate).filter((r) => r > 0))].sort((a, b) => a - b).map((r) => `${r}%`),
    deal = page.tariff.status === "agreement" && `By agreement it is 0% until ${dateText(page.tariff.until)}.`;
  const origin = page.countries.filter((c) => c.kind === "origin" && c.product === p.name);
  return panel(
    "forus",
    "For the US",
    null,
    [
      h(
        "p",
        {class: "say"},
        [
          some.length
            ? `${who} ${few(some.map((q) => q.town))}.`
            : !origin.length && "No source read names the plant behind the US supply.",
          !some.length &&
            row.allowed.length > 0 &&
            `Its US licence allows ${few(row.allowed.map((q) => q.town))}, which nothing shows is used.`,
          away.length > 0 && `From abroad the rate ${deal ? "would be" : "is"} ${list(away)}.`,
          away.length > 0 && deal,
        ]
          .filter(Boolean)
          .join(" "),
      ),
      origin.map((c) => told(c.name, c.text, c)),
    ],
    {grow: 0},
  );
}
export function medicineCard(page, p, act) {
  const d = digest(page),
    m = d.medicine(p.key),
    v = VERDICT[m.verdict],
    value = p.asset_id && worth(p.asset_id),
    tone = v.tone;
  // The plants in use for it, or for one not on sale the plants lined up.
  const at = [...new Set(m.by.length ? m.by.flatMap((q) => q.at) : [...m.ingredient, ...m.dose])],
    bad = at.filter((id) => d.serious.has(id));
  const tiles = [
    mini(
      "text",
      p.revenue ? `${p.revenue.year} sales${p.revenue.partner ? " in the US" : ""}` : "Sales",
      p.revenue ? money(p.revenue.value, p.revenue.unit) : core.MISSING,
      whichSales(page, p, m),
    ),
    value
      ? mini("up", "Our value", value, "in the terminal's model")
      : mini(
          bad.length ? "down" : at.length ? "up" : "muted",
          "FDA record",
          at.length ? `${bad.length} of ${at.length}` : core.MISSING,
          at.length ? `plant${at.length === 1 ? "" : "s"}, serious findings` : "no plant on file",
        ),
    mini(
      tone,
      "Plants a step",
      v.label,
      m.verdict === "none" ? "no source names one" : `${count(at.length, "plant")} on file`,
    ),
  ];
  return [
    top(
      p.name,
      `Sold by ${p.owner === page.ticker ? page.name : p.owner_name}${p.revenue && p.revenue.partner ? ` in the US, by ${p.revenue.partner} elsewhere` : ""}`,
      act,
      null,
      null,
      tiles,
    ),
    stepsPanel(page, p, act, "How it is made"),
    forUS(page, p),
    h(
      "div",
      {class: "gos"},
      page.chain &&
        page.chain.medicines.some((m) => m.key === p.key) &&
        h("button", {class: "btn", type: "button", onclick: () => act.chain(p.key)}, "See its supply chain"),
      p.asset_id &&
        p.owner === page.ticker && [
          h(
            "button",
            {class: "btn", type: "button", onclick: () => act.goto("Portfolio", p.asset_id)},
            "Open in Portfolio",
          ),
          h(
            "button",
            {class: "btn", type: "button", onclick: () => act.goto("Forecast", p.asset_id)},
            "Open in Forecast",
          ),
        ],
    ),
  ];
}
