/**
 * tiles.js: the views as tiles. Each is the button that opens its map and also carries the
 * view's answer, so that all of a company's answers are on the screen before anything is
 * clicked. A tile's colour says where to look first: red needs attention, amber is worth
 * watching, green is settled, blue only informs.
 */
import * as chain from "./chain.js";
import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {digest} from "./digest.js";

const {percent, count, money, dateText} = core;
export const NAMES = {
  plants: "Plants",
  fda: "FDA record",
  supply: "US tariffs",
  capacity: "Being built",
  china: "China",
  trials: "Trials",
  chain: "Supply chain",
  people: "Sales and staff",
};
const share = (part, tone, rest = 0) => [
  {w: Math.max(0, part - rest), tone},
  {w: rest, tone, soft: true},
  {w: Math.max(0, 1 - part), tone: ""},
];
const abroad = (page) =>
  page.sites.filter(
    (x) => x.built && x.group && x.country !== "US" && ((page.tariff.countries[x.country] || {}).rate || 0) > 0,
  );
export const usShare = (page) => {
  const r = page.by_country.find((x) => x.what === "sales" && x.area === "US" && x.share !== null);
  return r ? r.share : null;
};

/** The projects not open yet and the dollars announced for them. One sum announced for two is counted once. */
export function building(page) {
  const ahead = page.projects.filter((p) => p.ahead),
    told = new Set();
  return {
    ahead,
    usd: ahead.reduce((n, p) => {
      if (!p.amount || p.currency !== "USD" || told.has(p.shared_name)) return n;
      told.add(p.name);
      return n + p.amount;
    }, 0),
  };
}

const MAKE = {
  plants(page, d) {
    const top = d.plants[0],
      known = page.revenue.placed_share >= 0.4 && top && top.share > 0;
    if (!known) {
      const live = d.built.filter((x) => x.uses.length),
        sold = d.medicines.filter((m) => m.by.length),
        n = live.length || d.plants.length;
      return {
        figure: n ? String(n) : "None",
        says: !n
          ? "found so far"
          : live.length
            ? `plant${n === 1 ? "" : "s"} for ${sold.length === 1 ? sold[0].name : "medicines on sale"}`
            : `plant${n === 1 ? "" : "s"} lined up`,
        brief: [n === 1 ? "plant" : n ? "plants" : "found"],
        tone: "fda",
        bar: null,
      };
    }
    const only = Math.max(0, ...d.plants.map((x) => x.site.revenue.only_share || 0)),
      alone = Math.max(0, ...d.plants.map((x) => x.aloneShare));
    return {
      figure: percent(top.share),
      says: "of sales use one plant",
      brief: ["from one plant", "one plant"],
      tone: only >= 0.25 ? "down" : alone >= 0.1 ? "flag" : "up",
      bar: share(top.share, "", top.share - top.aloneShare),
    };
  },
  fda(page, d) {
    const n = {OAI: 0, VAI: 0, NAI: 0, none: 0};
    for (const x of d.built) n[core.FDA[x.site.fda.state] ? x.site.fda.state : "none"] += 1;
    const bad = d.built.filter((x) => x.serious).length,
      all = d.built.length,
      seen = all - n.none;
    if (!all)
      return {figure: core.MISSING, says: "no built plant on file", brief: ["no plant"], tone: "muted", bar: null};
    return {
      figure: String(bad),
      says: `of ${count(all, "plant")}: serious finding${bad === 1 ? "" : "s"}`,
      brief: [`serious, of ${all}`, "serious"],
      tone: bad ? "down" : seen ? "up" : "muted",
      bar: [
        ["OAI", "down"],
        ["VAI", "flag"],
        ["NAI", "up"],
        ["none", ""],
      ].map(([k, tone]) => ({w: n[k] / all, tone})),
    };
  },
  supply(page) {
    const deal = page.tariff.status === "agreement",
      far = abroad(page).length;
    const day = dateText(deal ? page.tariff.until : page.tariff.from),
      month = day.replace(/^\d+ /, "");
    if (deal) return {figure: "0%", says: `until ${day}`, brief: [`to ${month}`], tone: "up", bar: null};
    if (page.tariff.status === "before")
      return {figure: "Not yet", says: `from ${day}`, brief: [`from ${month}`], tone: "muted", bar: null};
    return {
      figure: "No deal",
      says: far ? `${count(far, "plant")} abroad` : "none needed",
      brief: far ? [`${far} abroad`, ""] : [""],
      tone: far ? "flag" : "muted",
      bar: null,
    };
  },
  capacity(page) {
    const {ahead, usd} = building(page),
      noun = ahead.length === 1 ? "project" : "projects",
      sum = usd && money(usd, "USD");
    return {
      figure: String(ahead.length),
      says: !ahead.length ? "projects on file" : sum ? `${noun}, ${sum} announced` : `${noun} ahead`,
      brief: sum ? [`${noun}, ${sum}`, noun] : [noun],
      tone: ahead.length ? "fda" : "muted",
      bar: null,
    };
  },
  china(page) {
    const by = Object.fromEntries(page.china.bars.map((b) => [b.key, b])),
      sold = by.sales && by.sales.share,
      tests = by.trials && by.trials.share,
      plants = by.plants && by.plants.share;
    const lead =
      sold !== null && sold !== undefined
        ? [sold, "of sales"]
        : tests
          ? [tests, "of trial sites"]
          : plants
            ? [plants, "of plants on file"]
            : [tests || 0, by.trials ? "of trial sites" : "on file"];
    const more =
      lead[1] === "of sales" && tests !== null && tests !== undefined ? `, ${percent(tests)} of trial sites` : "";
    return {
      figure: core.tight(lead[0]),
      says: `${lead[1]}${more}`,
      brief: more ? [lead[1]] : lead[1] === "of plants on file" ? ["of plants"] : null,
      tone: Math.max(sold || 0, tests || 0) >= 0.08 || page.china.to_us.length ? "flag" : "muted",
      bar: share(lead[0], ""),
    };
  },
  trials(page) {
    const s = core.start(page),
      rows = t.under(page, s),
      all = t.sitesIn(rows),
      us = rows.reduce((n, r) => n + (r.mix.US || 0), 0);
    if (!all)
      return {figure: String(rows.length), says: "trials, no site listed", brief: ["trials"], tone: "muted", bar: null};
    return {
      figure: percent(us / all),
      says: "of trial sites in the US",
      brief: ["of sites in the US", "US sites"],
      tone: "fda",
      bar: share(us / all, ""),
    };
  },
  chain(page) {
    const own = page.chain.medicines.filter((m) => m.list),
      m = own[0],
      n = m ? chain.centres(page, m).filter((c) => c.gives).length : 0,
      t = page.chain.traced;
    // The centres lead where the company is about such a therapy, and the traced share where it is one of many.
    if (n && (!t || (m.share || 0) >= 0.25 || page.chain.default === m.key))
      return {
        figure: n.toLocaleString("en-GB"),
        says: `US centres can give ${m.name}`,
        brief: ["US centres"],
        tone: "fda",
        bar: null,
      };
    if (t)
      return {
        figure: percent(t.both),
        says: "of sales traced end to end",
        brief: ["of sales traced", "traced"],
        tone: t.both >= 0.5 ? "up" : "flag",
        bar: share(t.both, ""),
      };
    const placed = page.chain.medicines.filter((x) => x.steps.some((q) => q.places.length)).length;
    return {
      figure: String(placed),
      says: `of ${count(page.chain.medicines.length, "medicine")} with a plant named`,
      brief: [`of ${page.chain.medicines.length} placed`],
      tone: placed ? "fda" : "muted",
      bar: null,
    };
  },
  people(page) {
    const us = usShare(page),
      staff = page.by_country.find((r) => r.what === "staff" && r.area === "*");
    if (us !== null)
      return {
        figure: percent(us),
        says: "of sales are in the US",
        brief: ["of sales in the US", "US sales"],
        tone: "fda",
        bar: share(us, ""),
      };
    return staff && staff.value
      ? {figure: staff.value.toLocaleString("en-GB"), says: "staff", tone: "fda", bar: null}
      : {figure: core.MISSING, says: "no split on file", tone: "muted", bar: null};
  },
};

export function tileOf(page, view) {
  return {view, name: NAMES[view], ...MAKE[view](page, digest(page))};
}

/** Shorter words where a tile is too narrow for the full ones. Run again when the window or the type changes. */
export function brief(host) {
  const words = document.createRange();
  for (const q of host.querySelectorAll("[data-brief]"))
    for (const said of [q.dataset.says, ...q.dataset.brief.split("|")]) {
      q.textContent = said;
      words.selectNodeContents(q);
      if (words.getBoundingClientRect().width <= q.getBoundingClientRect().width + 0.01) break;
    }
}

export function renderTiles(host, page, s, pick) {
  const at = [...host.children].indexOf(document.activeElement);
  host.textContent = "";
  for (const view of page.views) {
    const x = tileOf(page, view);
    host.append(
      h(
        "button",
        {
          class: "tile",
          type: "button",
          "data-tone": x.tone,
          "data-view": view,
          "aria-pressed": String(view === s.view),
          title: core.VIEWS.find((v) => v.id === view).asks,
          onclick: () => pick(view),
        },
        h("span", {class: "tile-name"}, x.name),
        h(
          "span",
          {class: "tile-line"},
          h("b", {class: x.figure.length > 5 ? "is-long" : null}, x.figure),
          h(
            "span",
            {
              class: "tile-says",
              "data-says": x.brief ? x.says : null,
              "data-brief": x.brief ? x.brief.join("|") : null,
            },
            x.says,
          ),
        ),
        x.bar &&
          h(
            "span",
            {class: "tile-bar", "aria-hidden": "true"},
            x.bar
              .filter((b) => b.w > 0)
              .map((b) =>
                h("i", {
                  class: b.soft ? "is-soft" : null,
                  "data-tone": b.tone || null,
                  style: `flex:${b.w.toFixed(4)}`,
                }),
              ),
          ),
      ),
    );
  }
  host.style.setProperty("--n", page.views.length);
  brief(host);
  if (at >= 0 && host.children[at]) host.children[at].focus({preventScroll: true});
}
