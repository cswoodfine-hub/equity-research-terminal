/**
 * chain_view.js: the supply chain view's own parts. Along the foot, a medicine's steps in order,
 * numbered as its places are on the map. On the left, the company's medicines with how much of
 * each chain is on file, and how far its therapies reach against the others. On the right,
 * whatever is being read: the centres that can give it, one centre, one step, or every place.
 */
import * as core from "./core.js";
import * as c from "./chain.js";
import {h, chip} from "./dom.js";
import {placeOf} from "./digest.js";
import {head, mini, proof} from "./pieces.js";
import {panel, runBy, star, starKey} from "./panels.js";

const {tight, money, count, list, dateText, resultOf} = core;
const whole = (n) => n.toLocaleString("en-GB");
const SPECIAL = new Set(["cell", "gene", "radio"]);
const bad = (page, x) => {
  const live = x.places.some((q) => q.stage === "commercial");
  return x.places.some(
    (q) => (live ? q.stage === "commercial" : q.stage !== "unstated") && core.serious(page, core.siteOf(page, q.site)),
  );
};
/** What a step's colour says: blue at a treatment centre, red where FDA found serious problems at a
 * place known to do it, green where a place or a fact is on file, and grey where nothing is. */
const toneOf = (page, x, m) =>
  x.none ? "muted" : x.clinics || (m && m.programmes && c.AT_CENTRE.has(x.id)) ? "fda" : bad(page, x) ? "down" : "up";
const badge = (page, x, m, cls = "") =>
  h("i", {class: `sc-n ${x.none ? "is-none" : ""} ${cls}`.trim(), "data-tone": toneOf(page, x, m)}, String(x.n));

// ---- Along the foot: the steps in order

/** A step's places by town, because two plants in one town would read as the same chip twice. */
function towns(page, x) {
  const out = new Map();
  for (const q of x.places) {
    const site = core.siteOf(page, q.site),
      town = core.town(site),
      key = `${town} ${site.country}`;
    const had = out.get(key) || {town, code: site.country, at: [], live: false, bad: false};
    had.at.push(site.id);
    had.live = had.live || q.stage === "commercial";
    had.bad = had.bad || core.serious(page, site);
    out.set(key, had);
  }
  return [...out.values()].sort((a, b) => b.live - a.live);
}
function townChip(page, q, act) {
  const names = q.at.map((id) => core.siteOf(page, id)),
    one = names[0];
  return h(
    "button",
    {
      class: `sc-chip${q.live ? "" : " is-ahead"}`,
      type: "button",
      "data-tone": q.bad ? "down" : "up",
      title: `${names.map((x) => `${x.name}, ${x.group === "own" ? "its own" : `run by ${x.operator}`}`).join(". ")}${q.live ? "" : ". Not in use for it yet"}${q.bad ? ". Serious FDA findings" : ""}`,
      onclick: (e) => {
        e.stopPropagation();
        act.pick({kind: "site", id: one.id, near: q.at.slice(1)}, true);
      },
    },
    q.town,
    q.at.length > 1 && h("small", null, `\u00d7${q.at.length}`),
    h("b", null, q.code),
  );
}
/** The centres of a step in a chip or two: how many can give it, and how many only collect or train. */
function centreChips(page, m, x) {
  const all = c.centres(page, m),
    n = (test) => all.filter(test).length,
    on = (some, tone, text) =>
      some > 0 && h("span", {class: "sc-chip is-flat", "data-tone": tone}, h("b", null, whole(some)), text);
  if (!all.length) return [];
  if (m.programmes) return [on(all.length, "muted", "accredited US programmes")];
  return x.id === "collect"
    ? [
        on(
          n((q) => q.gives || q.kind === "collects"),
          "fda",
          "US centres",
        ),
        on(
          n((q) => q.kind === "collects"),
          "muted",
          "collect only",
        ),
      ]
    : [
        on(
          n((q) => q.gives),
          "fda",
          "US centres",
        ),
        on(
          n((q) => q.kind === "training"),
          "muted",
          "in training",
        ),
        on(
          n((q) => q.kind === "surgery"),
          "muted",
          "surgery only",
        ),
      ];
}
const sellers = (x) => (x.id === "sold" && x.named.length ? `Sold on by ${list(x.named)}.` : null);
function stepCard(page, m, x, on, act) {
  const chips = x.places.length
    ? towns(page, x).map((q) => townChip(page, q, act))
    : x.clinics
      ? centreChips(page, m, x)
      : [];
  const made = chips.filter(Boolean),
    says = x.none ? "No source read names a plant for this step." : x.text;
  return h(
    "li",
    {
      class: `sc-step${on === x.id ? " is-on" : ""}${x.none ? " is-none" : ""}`,
      "data-tone": toneOf(page, x, m),
      "data-id": x.id,
    },
    h("button", {
      class: "sc-hit",
      type: "button",
      "aria-pressed": String(on === x.id),
      "aria-label": `Step ${x.n}, ${x.title.toLowerCase()}${x.head ? `: ${x.head}` : ""}`,
      title: x.text || null,
      onclick: () => act.step(x.id),
    }),
    h("div", {class: "sc-line", "aria-hidden": "true"}, badge(page, x, m), h("u")),
    h("b", {class: "sc-title"}, x.title),
    h("span", {class: "sc-head"}, x.none ? "Not on file" : x.head),
    made.length > 0 &&
      h(
        "div",
        {class: `sc-chips${x.places.length || !says ? "" : " is-few"}`},
        made,
        h("em", {class: "sc-more", hidden: true}),
      ),
    !(made.length && x.places.length) && says && h("p", {class: "sc-says", "data-brief": sellers(x)}, says),
  );
}
export function renderSteps(host, page, s, act) {
  const m = c.medicineOf(page, s),
    on = c.picked(s),
    was = host.contains(document.activeElement) ? document.activeElement.closest("[data-id]") : null;
  host.textContent = "";
  host.style.setProperty("--steps", m.steps.length);
  for (const x of m.steps) host.append(stepCard(page, m, x, on, act));
  trim(host);
  if (was) {
    const to = host.querySelector(`[data-id="${was.dataset.id}"] .sc-hit`);
    if (to) to.focus({preventScroll: true});
  }
}
/** Drop the last chips of a card that has no room for them all, and say how many. A card's words
 * keep the whole sentences there is room for, or come down to who sells it, or leave: the step's
 * own page has them all. */
export function trim(host) {
  for (const p of host.querySelectorAll(".sc-says")) {
    const all = p.dataset.all || (p.dataset.all = p.textContent),
      said = core.sentences(all),
      ways = said.map((_, i) =>
        said
          .slice(0, said.length - i)
          .join("")
          .trim(),
      );
    p.hidden = false;
    const fits = [...ways, p.dataset.brief].filter(Boolean).some((text) => {
      p.textContent = text;
      return p.scrollHeight <= p.clientHeight + 1;
    });
    p.hidden = !fits;
  }
  for (const box of host.querySelectorAll(".sc-chips")) {
    const more = box.lastChild,
      kids = [...box.children].slice(0, -1);
    for (const k of kids) k.hidden = false;
    more.hidden = true;
    let n = kids.length;
    while (n > 1 && box.scrollHeight > box.clientHeight + 1) {
      n -= 1;
      kids[n].hidden = true;
      more.hidden = false;
      more.textContent = `+${kids.length - n}`;
    }
  }
}

// ---- On the left

const figureOf = (page, m) => {
  const p = core.productOf(page, m.key);
  return m.share
    ? tight(m.share)
    : m.value
      ? [money(m.value, m.unit), p && star(page, p.revenue)]
      : m.sold
        ? core.MISSING
        : "";
};
/** A chain in a few dots, one a step, with room for the longest so that each starts under the last. */
const dots = (page, m) =>
  h(
    "span",
    {
      class: "sc-dots",
      "aria-hidden": "true",
      style: `--steps:${Math.max(...page.chain.medicines.map((x) => x.steps.length))}`,
    },
    m.steps.map((x) =>
      h("i", {
        "data-tone": toneOf(page, x, m),
        class: x.none ? "is-none" : null,
        title: `${x.title}: ${x.none ? "not on file" : x.head || "on file"}`,
      }),
    ),
  );
function medicinesPanel(page, s, act) {
  const on = c.medicineOf(page, s),
    rows = [];
  if (page.chain.medicines.length < 2) return null;
  for (const [name, of] of c.groups(page)) {
    if (name) rows.push(h("div", {class: "sc-group"}, name));
    for (const m of of) {
      rows.push(
        h(
          "button",
          {
            class: `sc-med${m === on ? " is-on" : ""}`,
            type: "button",
            "aria-pressed": String(m === on),
            title: m.say,
            onclick: () => act.product(m.key),
          },
          h("b", null, m.name),
          dots(page, m),
          h("span", {class: "num"}, figureOf(page, m)),
        ),
      );
    }
  }
  return panel("meds", "Its medicines", "share of sales", null, {
    grow: 5,
    least: 6,
    rows,
    cls: page.chain.medicines.some((m) => !m.share && m.value) ? "has-money" : "",
    foot: h(
      "p",
      {class: "keys"},
      h("span", {class: "kv"}, h("i", {class: "sc-dot", "data-tone": "up"}), "step on file"),
      h("span", {class: "kv"}, h("i", {class: "sc-dot is-none"}), "not on file"),
      h("span", {class: "kv"}, h("i", {class: "sc-dot", "data-tone": "down"}), "serious FDA findings"),
      rows.some((r) => r.querySelector('[data-tone="fda"]')) &&
        h("span", {class: "kv"}, h("i", {class: "sc-dot", "data-tone": "fda"}), "centres"),
      starKey(),
    ),
  });
}
/** How much of its sales are medicines with a plant named for each part of the way. */
function tracedPanel(page) {
  const t = page.chain.traced,
    year = page.revenue.total && page.revenue.total.year;
  if (!t) return null;
  const bar = (name, share, tone) =>
    h(
      "div",
      {class: "sc-bar", "data-tone": tone},
      h("span", null, name),
      h("span", {class: "bar1", "aria-hidden": "true"}, h("i", {style: `width:${(100 * share).toFixed(1)}%`})),
      h("span", {class: "num"}, tight(share)),
    );
  return panel(
    "traced",
    "What we can trace",
    `of ${year} sales`,
    h(
      "div",
      {class: "sc-bars"},
      bar("Ingredient plant named", t.ingredient, "up"),
      bar("Finished dose plant named", t.dose, "up"),
      bar("Both", t.both, "fda"),
    ),
    {grow: 0},
  );
}
/** What is known of the centres of a therapy whose list could not be had, in a few words. */
function unlisted(m) {
  const give = m.steps.find((x) => x.id === "give"),
    head = (give && give.head) || "",
    none = give && (give.text || "").match(/No list of centres (was found|could be read)/);
  if (!m.sold) return "not on sale yet";
  if (none) return none[1] === "was found" ? "no list found" : "no list could be read";
  if (/^No list/.test(head)) return "no list found";
  if (m.centres_note) return `${head.replace(/ centres$/, "").toLowerCase()}, not named`;
  return head ? head[0].toLowerCase() + head.slice(1) : "no list found";
}
/** The published lists of US centres side by side. A part list is hatched, because it is a floor. */
function reachPanel(page, m) {
  const all = page.chain.compare,
    reg = page.chain.register;
  if (!all || !SPECIAL.has(m.kind)) return null;
  const most = Math.max(...all.map((q) => q.n)),
    mine = (q) => q.key === m.list;
  const row = (q) =>
    h(
      "div",
      {
        class: `sc-bar${mine(q) ? " is-mine" : ""}`,
        "data-tone": mine(q) ? "fda" : "muted",
        title: `${q.by}. ${q.whole ? "Its full US list" : "Only part of the list could be read, so there are more"}`,
      },
      h("span", null, q.name.replace(" and ", ", ")),
      h(
        "span",
        {class: "bar1", "aria-hidden": "true"},
        h("i", {class: q.whole ? null : "is-part", style: `width:${((100 * q.n) / most).toFixed(1)}%`}),
      ),
      h("span", {class: "num"}, `${whole(q.n)}${q.whole ? "" : "+"}`),
    );
  const rows = all.map(row);
  if (!m.list)
    rows.unshift(h("div", {class: "sc-bar is-mine is-said"}, h("span", null, m.name), h("span", null, unlisted(m))));
  return panel("reach", "US treatment centres", null, null, {
    grow: 5,
    least: 5,
    rows,
    foot: h(
      "p",
      {class: "keys"},
      h("span", {class: "kv"}, h("i", {class: "sc-part"}), "part of the list only"),
      reg && h("span", {class: "kv"}, `${whole(reg.places)} different places in all`),
    ),
  });
}
/** Days from taking a patient's cells to a dose that is ready, and to the day it is given. */
function daysPanel(page, m) {
  const all = page.chain.days;
  if (!all || m.kind !== "cell") return null;
  const most = 120,
    at = (d) => `${((100 * d) / most).toFixed(1)}%`,
    says = ([a, b]) => (a === b ? String(a) : `${a}\u2013${b}`);
  const seg = (range, cls) =>
    range && h("i", {class: cls, style: `left:${at(range[0])};width:max(.5rem, ${at(range[1] - range[0])})`});
  const row = (q) =>
    h(
      "div",
      {
        class: `sc-days${q.name === m.name ? " is-mine" : ""}`,
        title: `${q.name}: ${q.ready ? `dose ready after ${says(q.ready)} days` : "days to a ready dose not stated"}, ${q.given ? `given after ${says(q.given)}` : "days to treatment not stated"}. Medians in its US label`,
      },
      h("span", null, q.name),
      h("span", {class: "sc-span", "aria-hidden": "true"}, seg(q.ready, "is-ready"), seg(q.given, "is-given")),
      h("span", {class: "num"}, q.given ? says(q.given) : `${says(q.ready)}`),
    );
  return panel("days", "Days from cells to dose", null, null, {
    grow: 4,
    least: 4,
    rows: all.map(row),
    foot: h(
      "p",
      {class: "keys"},
      h("span", {class: "kv"}, h("i", {class: "sc-key is-ready"}), "dose ready"),
      h("span", {class: "kv"}, h("i", {class: "sc-key is-given"}), "given"),
      h("span", {class: "kv"}, "medians, US labels"),
    ),
  });
}
export function leftPanels(page, s, act) {
  const m = c.medicineOf(page, s),
    meds = medicinesPanel(page, s, act),
    special = SPECIAL.has(m.kind);
  return [
    meds,
    special ? reachPanel(page, m) : null,
    special ? daysPanel(page, m) : null,
    !special || !meds ? tracedPanel(page) : null,
  ].filter(Boolean);
}

// ---- On the right

function top(title, line, act, item, extra) {
  const [grade, src] = proof(item);
  return h(
    "section",
    {class: "p is-card", "data-key": "top", style: "flex:none"},
    head(title, line, act, grade),
    src,
    extra,
  );
}
/** The states as equal squares, darker where more centres can give it. */
function stateMap(page, m, s, act) {
  const all = c.centres(page, m),
    by = new Map(c.byState(all)),
    most = Math.max(1, ...by.values()),
    at = s.at && s.at.kind === "state" ? s.at.code : "";
  return h(
    "div",
    {class: `sc-states${at ? " has-on" : ""}`, role: "group", "aria-label": "Centres by state"},
    Object.entries(c.TILES).map(([code, [row, col]]) => {
      const n = by.get(code) || 0,
        says = `${c.STATES[code]}: ${n ? count(n, "centre") : "none named"}`;
      return h(
        n ? "button" : "span",
        {
          class: code === at ? "is-on" : null,
          type: n ? "button" : null,
          title: says,
          "aria-label": says,
          "aria-pressed": n ? String(code === at) : null,
          style: `grid-area:${row + 1}/${col + 1};--much:${n ? Math.round(24 + 62 * Math.sqrt(n / most)) : 0}%`,
          onclick: n ? () => act.state(code) : null,
        },
        code,
        n > 0 && h("b", null, String(n)),
      );
    }),
  );
}
/** What the count is and whose: the list's own, what the company says, and where it reaches. */
function whoPanel(page, m, s, act) {
  const all = c.centres(page, m),
    able = all.filter((q) => q.gives),
    l = c.listOf(page, m),
    give = c.stepOf(m, "give"),
    by = c.byState(all),
    [grade, src] = proof(give),
    rule = s.at && s.at.kind === "state" ? null : ruled(m);
  if (!l) {
    return panel(
      "who",
      "Who may give it in the US",
      "accredited by FACT",
      [
        h(
          "div",
          {class: "sc-who"},
          h(
            "div",
            {class: "sc-count is-soft"},
            h("b", null, whole(able.length)),
            h("span", null, "programmes accredited for this kind of therapy"),
            // The step's own card says this too, so it stands here only while that card is shut.
            !(s.at && s.at.kind === "step" && s.at.id === "give") && h("p", null, m.centres_note),
            h("p", {class: "sc-by"}, `Not all of these give ${m.name} `, grade),
          ),
          stateMap(page, m, s, act),
        ),
        src,
        rule && h("div", {class: "sc-rule"}, rule),
      ],
      {grow: 0},
    );
  }
  const others = [
    ["collects", "more only collects cells", "more only collect cells"],
    ["training", "more in training", "more in training"],
    ["surgery", "more takes the tumour only", "more take the tumour only"],
  ]
    .map(([k, one, many]) => [all.filter((q) => q.kind === k).length, one, many])
    .filter(([n]) => n)
    .map(([n, one, many]) => `${n} ${n === 1 ? one : many}`);
  const split = able.some((q) => q.kind === "trained")
    ? `${able.filter((q) => q.kind === "gives").length} have given it, ${able.filter((q) => q.kind === "trained").length} are trained`
    : "";
  return panel(
    "who",
    "Who can give it in the US",
    !l.whole ? "part of the list" : l.dated ? `list of ${dateText(l.dated)}` : "the company's own list",
    [
      h(
        "div",
        {class: "sc-who"},
        h(
          "div",
          {class: "sc-count"},
          h("b", null, whole(able.length)),
          h("span", null, `named centre${able.length === 1 ? "" : "s"} in ${c.spread(by.map(([k]) => k))}`),
          split && h("p", null, split),
          others.map((text) => h("p", null, text)),
          l.stated &&
            h(
              "p",
              null,
              `Stated: ${l.stated
                .replace(/ (activated|authorised) treatment centres in the US$/, " US centres")
                .replace(/ in the US and more than /, " US, over ")
                .replace(/more than /g, "over ")}`,
            ),
          h("p", {class: "sc-by"}, `${l.by}`, " ", grade),
        ),
        stateMap(page, m, s, act),
      ),
      src,
      rule && h("div", {class: "sc-rule"}, rule),
    ],
    {grow: 0},
  );
}
const stays = (q) => (q.stays ? Object.entries(q.stays).sort().pop() : null);
/** The other therapies it is named for, one by one: one list may serve two of them. */
const namedFor = (q) => q.others.flatMap((x) => x.split(" and "));
/** The centres as rows: who, where, how many of the other therapies it is also named for, and how
 * many Medicare patients it had in for this kind of treatment in the newest year. */
function centresPanel(page, m, s, act) {
  const at = s.at && s.at.kind === "state" ? s.at.code : "",
    all = c.ranked(c.centres(page, m).filter((q) => !at || q.state === at)),
    most = 8,
    fact = !m.list,
    car = m.kind === "cell" && all.some((q) => q.stays),
    latest = page.chain.register && page.chain.register.stays,
    [grade, src] = car ? proof(page.chain.register.counted) : [null, null];
  if (!all.length) return null;
  // What a list says of a centre in brackets stands on the centre's own card, unless two share a name.
  const first = (q) => q.name.split(" (")[0],
    plain = (q) => (all.filter((x) => first(x) === first(q)).length > 1 ? q.name : first(q));
  const row = (q) => {
    const [year, n] = stays(q) || [];
    return h(
      "button",
      {
        class: "sc-centre",
        type: "button",
        title: `${q.name}, ${q.city}, ${c.STATES[q.state] || q.state}. ${c.KIND[q.kind]}`,
        onclick: () => act.pick({kind: "clinic", i: q.i}, true),
      },
      h("i", {class: `sc-dot${q.gives ? "" : " is-none"}`, "data-tone": "fda"}),
      h("b", null, plain(q)),
      h("small", null, `${q.city}, ${q.state}`),
      !fact &&
        h(
          "span",
          {
            class: "sc-also",
            title: q.others.length
              ? `Also named for ${list(namedFor(q))}`
              : "Named for no other therapy we have a list for",
          },
          Array.from({length: most}, (_, i) => h("i", {class: i < q.others.length ? "is-on" : null})),
        ),
      car &&
        h(
          "span",
          {
            class: "num",
            title: n ? `${n} Medicare stays in ${year}` : "Under 11 Medicare stays, or not reported this way",
          },
          n && year === latest ? whole(n) : core.MISSING,
        ),
    );
  };
  return panel(
    "centres",
    at ? c.STATES[at] : fact ? "Accredited programmes" : "The centres",
    at
      ? h("button", {class: "link", type: "button", onclick: () => act.state(at)}, "All states")
      : fact
        ? "in alphabetical order"
        : "most other therapies first",
    h(
      "div",
      {class: `sc-centre is-head${car ? "" : " is-short"}`},
      h("span"),
      h("span", null, "Centre"),
      h("span", null, "Town"),
      !fact && h("span", null, "Also gives"),
      car && h("span", {class: "is-end"}, "Stays"),
    ),
    {
      grow: 6,
      cls: `sc-list${car ? "" : " is-short"}${fact ? " is-fact" : ""}`,
      rows: all.map(row),
      foot: car && [
        h(
          "p",
          {class: "keys"},
          `A dot for each other therapy it is named for. Stays: Medicare CAR-T inpatients, ${latest}. `,
          grade,
        ),
        src,
      ],
    },
  );
}
/** What could stop it, each line opening the step it is about. */
function weakPanel(page, m, act) {
  if (!m.weak.length) return null;
  return panel("weak", "Where it is thin", null, null, {
    grow: 0,
    rows: m.weak.map((w) => {
      const x = c.stepOf(m, w.step);
      return h(
        "button",
        {class: "sc-weak", type: "button", "data-tone": w.tone, onclick: () => act.step(w.step)},
        x && h("i", {class: "sc-n is-small", "data-tone": w.tone === "muted" ? "muted" : w.tone}, String(x.n)),
        h("span", null, w.text),
      );
    }),
  });
}
/** One place at one step, with its own rating and sources. */
function placeRow(page, x, q, act) {
  const site = core.siteOf(page, q.site),
    links = site.links.filter((l) => q.links.includes(l.id)),
    lead = links.slice().sort((a, b) => (a.rating < b.rating ? -1 : 1))[0] || {},
    [grade, src] = proof(lead),
    red = core.serious(page, site);
  const said = [
      q.sole === "only" || q.sole === "own_only" ? "only plant" : "",
      c.STAGE[q.stage] || "",
      x.id === "check" ? list(q.does.map((k) => c.DOES[k])) : "",
    ]
      .filter(Boolean)
      .join(", "),
    record = c.records(q);
  return h(
    "div",
    {class: "sc-place"},
    h(
      "button",
      {class: "sc-place-in", type: "button", onclick: () => act.pick({kind: "site", id: site.id}, true)},
      h(
        "span",
        {
          class: `at is-${site.group || "other"}${q.stage === "commercial" ? "" : " is-press"}`,
          "data-tone": red ? "down" : "up",
        },
        site.country,
      ),
      h("span", {class: "sc-place-name"}, h("b", null, placeOf(page, site)), h("small", null, runBy(site))),
      h("em", null, said || record),
      chip(resultOf(site), 13),
    ),
    grade || h("span"),
    src,
  );
}
const stepHead = (page, x, m, act) =>
  h(
    "button",
    {class: "sc-stephead", type: "button", onclick: () => act.step(x.id)},
    badge(page, x, m, "is-small"),
    h("b", null, x.title),
    h("small", null, x.none ? "Not on file" : x.head),
  );
/** Every place, a step at a time. */
function placesPanel(page, m, act) {
  const rows = m.steps.flatMap((x) => [
    stepHead(page, x, m, act),
    ...x.places.map((q) => placeRow(page, x, q, act)),
    ...(x.named.length
      ? [h("p", {class: "sc-named"}, `${x.id === "sold" ? "Sold on by" : "Named without a plant:"} ${list(x.named)}`)]
      : []),
  ]);
  return panel("places", "Every place it goes through", null, null, {
    grow: 6,
    cls: "sc-places",
    rows,
    foot: h(
      "p",
      {class: "keys"},
      h("span", {class: "kv"}, h("span", {class: "at is-own is-key", "data-tone": "up"}, "US"), "its own"),
      h(
        "span",
        {class: "kv"},
        h("span", {class: "at is-contract is-key", "data-tone": "up"}, "US"),
        "contract or partner",
      ),
      m.steps.some((x) => x.places.some((q) => q.stage !== "commercial")) &&
        h(
          "span",
          {class: "kv"},
          h("span", {class: "at is-press is-key", "data-tone": "up"}, "US"),
          "not in use for it yet",
        ),
    ),
  });
}

function stepPanels(page, m, x, s, act) {
  const card = top(
    `${x.n}. ${x.title}`,
    m.name,
    act,
    x.evidence.length ? x : null,
    h(
      "div",
      {class: "sc-about", "data-tone": toneOf(page, x, m)},
      h("b", null, x.none ? "Not on file" : x.head),
      h(
        "p",
        null,
        x.none ? "No filing, label, register or company page we read names the plant for this step." : x.text,
      ),
    ),
  );
  const at =
    c.AT_CENTRE.has(x.id) && c.centres(page, m).length
      ? [whoPanel(page, m, s, act), centresPanel(page, m, s, act)]
      : [
          x.places.length > 0 &&
            panel(
              "places",
              x.id === "check" ? "Where it is checked" : "Where it happens",
              count(x.places.length, "place"),
              null,
              {
                grow: Math.min(9, x.places.length) + 1.4,
                cls: "sc-places",
                rows: x.places.map((q) => placeRow(page, x, q, act)),
              },
            ),
          x.named.length > 0 &&
            panel(
              "named",
              x.id === "sold" ? "Who sells it on" : "Named without a plant",
              null,
              h(
                "div",
                {class: "places"},
                x.named.map((name) => h("span", {class: "sc-chip is-flat", "data-tone": "muted"}, name)),
              ),
              {grow: 0},
            ),
        ];
  const thin = m.weak.filter((w) => w.step === x.id);
  return [
    card,
    thin.length > 0 &&
      panel("weak", "Where it is thin", null, null, {
        grow: 0,
        rows: thin.map((w) => h("div", {class: "sc-weak", "data-tone": w.tone}, h("span", null, w.text))),
      }),
    ...at.flat(),
  ];
}

/** What a centre does for the medicine, and by whose word. */
const ROLE = {
  gives: ["Can give", "on the company's list"],
  named: ["Can give", "named in public, list not full"],
  network: ["Can give", "in a US insurer's network"],
  trained: ["Trained", "not listed as having given it"],
  collects: ["Collects", "takes cells, does not give it"],
  surgery: ["Surgery", "takes the tumour, does not give it"],
  training: ["Training", "not ready to give it yet"],
  fact: ["Not said", "the company's list was not found"],
};
const MILES = 3959;
/** The centres nearest to one that can also give the medicine, in a straight line. */
function nearPanel(page, m, q, act) {
  const all = c
      .centres(page, m)
      .filter((x) => x.gives && x.i !== q.i)
      .map((x) => ({x, far: core.angle(q, x) * MILES}))
      .sort((a, b) => a.far - b.far),
    most = all.length ? all[Math.min(all.length, 9) - 1].far : 0;
  if (!all.length) return null;
  const row = ({x, far}) =>
    h(
      "button",
      {
        class: "sc-near",
        type: "button",
        title: `${x.name}, ${x.city}, ${c.STATES[x.state] || x.state}`,
        onclick: () => act.pick({kind: "clinic", i: x.i}, true),
      },
      h("b", null, x.name),
      h("small", null, `${x.city}, ${x.state}`),
      h(
        "span",
        {class: "bar1", "aria-hidden": "true"},
        h("i", {style: `width:${most ? Math.max(1, (100 * far) / most).toFixed(1) : 1}%`}),
      ),
      h("span", {class: "num"}, far < 1 ? "<1" : whole(Math.round(far))),
    );
  return panel(
    "near",
    m.programmes ? "Nearest other programmes" : "Nearest others that can give it",
    "miles, straight line",
    null,
    {grow: 5, least: 4, rows: all.slice(0, 9).map(row)},
  );
}
/** One treatment centre: what it can give, and what else shows how much of this work it does. */
function clinicPanels(page, m, q, act) {
  const l = c.listOf(page, m),
    also = q.others,
    years = q.stays ? Object.entries(q.stays).sort() : [],
    most = Math.max(1, ...years.map(([, n]) => n)),
    register = page.chain.register || {},
    [seen, seenBy] = q.fact ? proof(register.accredited) : [null, null],
    [counted, countedBy] = years.length ? proof(register.counted) : [null, null];
  const last = years.length ? years[years.length - 1] : null;
  return [
    top(
      q.name,
      [q.address, q.city, c.STATES[q.state]].filter(Boolean).join(", "),
      act,
      l,
      h(
        "div",
        {class: "minis"},
        mini(q.kind === "fact" ? "muted" : "fda", m.name, ...ROLE[q.kind]),
        mini(also.length >= 4 ? "up" : "muted", "Other therapies", String(also.length), "of the lists we could read"),
        mini(
          last ? "up" : "muted",
          last ? `Stays in ${last[0]}` : "Medicare stays",
          last ? whole(last[1]) : core.MISSING,
          last ? "Medicare, CAR-T, any make" : "under 11, or not reported",
        ),
      ),
    ),
    also.length > 0 &&
      panel(
        "also",
        "Also named for",
        null,
        h(
          "div",
          {class: "places"},
          also.map((name) => h("span", {class: "sc-chip is-flat", "data-tone": "fda"}, name)),
        ),
        {grow: 0},
      ),
    years.length > 1 &&
      panel(
        "stays",
        "Medicare CAR-T stays a year",
        "any make, and other cell therapies in the same code",
        [
          h(
            "div",
            {class: "sc-years"},
            years.map(([year, n]) =>
              h(
                "div",
                null,
                h("b", {class: "num"}, whole(n)),
                h("i", {style: `height:${((100 * n) / most).toFixed(0)}%`}),
                h("span", {class: "num"}, year),
              ),
            ),
          ),
          h("p", {class: "keys"}, "Hospitals paid by Medicare, a year at a time. ", counted),
          countedBy,
        ],
        {grow: 0},
      ),
    nearPanel(page, m, q, act),
    panel(
      "read",
      "How to read this",
      null,
      h(
        "div",
        {class: "sc-notes"},
        h(
          "p",
          null,
          q.fact
            ? "Accredited by FACT, the US body for cell therapy programmes. Accreditation is voluntary. "
            : "We did not find it among FACT's accredited programmes. Accreditation is voluntary, so that is no mark against it.",
          seen,
        ),
        seenBy,
        h(
          "p",
          null,
          "Medicare counts leave out years under 11 stays and private Medicare plans. Some large cancer hospitals are paid another way and show none.",
        ),
        q.rough && h("p", null, "Placed on the map by its town."),
        ruled(m),
      ),
      {grow: 0},
    ),
  ];
}
/** Who decides which centres can give it, where a rule or its end says so. */
function ruled(m) {
  if (!m.rule) return null;
  const [grade, src] = proof(m.rule);
  return [h("p", null, `${m.rule.text} `, grade), src];
}

export function rightPanels(page, s, act) {
  const m = c.medicineOf(page, s),
    at = s.at || {},
    all = c.centres(page, m);
  if (at.kind === "clinic" && all[at.i]) return clinicPanels(page, m, all[at.i], act);
  if (at.kind === "step" && c.stepOf(m, at.id)) return stepPanels(page, m, c.stepOf(m, at.id), s, act);
  if (!all.length) return [weakPanel(page, m, act), placesPanel(page, m, act)];
  return [whoPanel(page, m, s, act), centresPanel(page, m, s, act), !at.kind && weakPanel(page, m, act)];
}

// ---- As a table, and the note beside a centre

/** How a table's width is shared, in percent. The steps: step, place, who runs it, country, whose
 * record, use, FDA, rating. The centres: name, town, state, how it is listed, what else it is
 * named for, stays. */
const STEP_WIDTHS = [18, 16, 11, 13, 12, 8, 15, 7],
  CENTRE_WIDTHS = [25, 14, 6, 14, 28, 13];
const cols = (widths) =>
  h(
    "colgroup",
    null,
    widths.map((w) => h("col", {style: `width:${w}%`})),
  );
export function chainTable(page, s, act) {
  const m = c.medicineOf(page, s),
    on = s.at || {},
    all = c.ranked(c.centres(page, m)),
    latest = (page.chain.register || {}).stays,
    none = () => h("span", {class: "none"}, core.MISSING),
    cell = (...kids) => h("td", null, kids);
  const rows = m.steps.flatMap((x) =>
    x.places.length
      ? x.places.map((q, i) => {
          const site = core.siteOf(page, q.site),
            res = resultOf(site),
            lead = site.links
              .filter((l) => q.links.includes(l.id))
              .map((l) => l.rating)
              .sort()[0];
          return h(
            "tr",
            {
              class: on.kind === "site" && on.id === site.id ? "is-on" : null,
              onclick: () => act.pick({kind: "site", id: site.id}),
            },
            h("th", {scope: "row"}, i === 0 && h("div", {class: "one-line"}, badge(page, x, m, "is-small"), x.title)),
            cell(h("button", {class: "link", type: "button"}, placeOf(page, site))),
            cell(runBy(site)),
            cell(site.country_name),
            cell(c.records(q) || none()),
            cell(c.STAGE[q.stage] || "in use"),
            cell(
              h(
                "div",
                {class: "one-line"},
                chip(res, 13),
                site.fda && site.fda.ended ? dateText(site.fda.ended) : res.label,
              ),
            ),
            cell(lead && h("span", {class: `grade is-${lead} is-still`}, lead)),
          );
        })
      : [
          h(
            "tr",
            {onclick: () => act.step(x.id)},
            h("th", {scope: "row"}, h("div", {class: "one-line"}, badge(page, x, m, "is-small"), x.title)),
            h(
              "td",
              {colspan: 6},
              x.none
                ? "No source read names a plant for this step."
                : [x.head, x.named.length > 0 && `. ${list(x.named)}`],
            ),
            cell(x.rating && h("span", {class: `grade is-${x.rating} is-still`}, x.rating)),
          ),
        ],
  );
  const head = (names) =>
    h(
      "thead",
      null,
      h(
        "tr",
        null,
        names.map((n) => h("th", {scope: "col"}, n)),
      ),
    );
  return [
    h(
      "table",
      {class: "sites is-dense sc-table"},
      h("caption", null, `${m.name}: ${count(m.steps.length, "step")}`),
      cols(STEP_WIDTHS),
      head(["Step", "Place", "Run by", "Country", "Named in", "Use", "FDA, last look", "Rating"]),
      h("tbody", null, rows),
    ),
    all.length > 0 &&
      h(
        "table",
        {class: "sites is-dense sc-table is-centres"},
        h(
          "caption",
          null,
          m.list
            ? `${count(all.length, "US centre")} on the list for ${c.listOf(page, m).name}`
            : `${count(all.length, "accredited US programme")}, not the company's list`,
        ),
        cols(CENTRE_WIDTHS),
        head(["Centre", "Town", "State", "On this list as", "Also named for", `Medicare CAR-T stays, ${latest}`]),
        h(
          "tbody",
          null,
          all.map((q) =>
            h(
              "tr",
              {
                class: on.kind === "clinic" && on.i === q.i ? "is-on" : null,
                onclick: () => act.pick({kind: "clinic", i: q.i}),
              },
              h("th", {scope: "row"}, h("button", {class: "link", type: "button"}, q.name)),
              cell(q.city),
              cell(q.state),
              cell(c.KIND[q.kind]),
              cell(q.others.length ? list(namedFor(q)) : none()),
              h("td", {class: "is-num"}, q.stays && q.stays[latest] ? whole(q.stays[latest]) : none()),
            ),
          ),
        ),
      ),
  ];
}
export function clinicTip(page, s, q) {
  const last = stays(q),
    more = namedFor(q);
  return [
    h("div", {class: "tip-name"}, q.name),
    h("div", {class: "soft"}, `${q.city}, ${c.STATES[q.state] || q.state}`),
    h(
      "div",
      null,
      q.kind === "fact"
        ? "Accredited for CAR-T by FACT"
        : `${c.kindOf(q, c.medicineOf(page, s).name).replace(/^./, (x) => x.toUpperCase())}`,
    ),
    more.length > 0 &&
      h(
        "div",
        null,
        `Also ${more.length > 3 ? `${more.slice(0, 3).join(", ")} and ${more.length - 3} more` : list(more)}`,
      ),
    last && h("div", {class: "soft"}, `${whole(last[1])} Medicare CAR-T stays in ${last[0]}`),
  ];
}
