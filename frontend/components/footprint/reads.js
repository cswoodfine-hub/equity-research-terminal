/**
 * reads.js: what stands out about a company, worst first. Each line is a rule over the record
 * and says no more than the record does: a plant with nothing else on file is "none on file"
 * and never "the only one", and sales that use a plant are not sales at risk.
 */
import * as chain from "./chain.js";
import * as core from "./core.js";
import * as t from "./trials.js";
import {h} from "./dom.js";
import {digest, placeOf, decided, MAKING, SHORT} from "./digest.js";
import {building} from "./tiles.js";

const {percent, count, list, dateText, money} = core;
const few = (words, most = 3) =>
  core.list(words.length > most ? [...words.slice(0, most - 1), `${words.length - most + 1} more`] : words);
const Cap = (text) => text[0].toUpperCase() + text.slice(1);
/** When a project is due, or that no source says: a sentence about it is not a date. */
const soon = (text) => {
  const t = core.brief(text || "").replace(/\.$/, "");
  return /\d{4}/.test(t) && t.length < 40
    ? t.replace(/^./, (c) => c.toLowerCase()).replace(/^(q|h)(\d)/, (m) => m.toUpperCase())
    : "no date given";
};
const WORDS = ["none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
export const num = (n) => WORDS[n] || String(n);

/** The part of a place's name a reader knows: the site, or the town where the site goes by a code. */
const nick = (name) => {
  const [first, ...rest] = name.split(", ");
  return /\d/.test(first) && rest.length ? rest.join(", ") : first;
};
/** "Imfinzi, 22% of sales, uses it and has another plant on file": the medicines on sale made at a
 * plant, and whether any of them has nowhere else on file. */
function reliant(x) {
  const n = x.uses.length,
    lone = x.alone.length,
    share = x.share ? `, ${percent(x.share)} of sales,` : "",
    many = x.uses.filter((m) => m.verdict === "many").length;
  const who = `${few(x.uses.map((m) => m.name))}${share}`;
  if (n === 1)
    return many
      ? `${who} uses it, one of many plants alike.`
      : `${who} uses it${lone ? ", with no second plant on file" : " and has another plant on file"}.`;
  const rest = !lone
    ? `${n === 2 ? "Both have" : `All ${num(n)} have`} another plant on file.`
    : lone === n
      ? `${n === 2 ? "Neither has" : "None has"} a second plant on file.`
      : `${few(
          x.alone.map((m) => m.name),
          2,
        )} ${lone === 1 ? "has" : "have"} no second plant on file.`;
  return `${who} use it. ${rest}`;
}
/** A plant with none of the company's medicines on sale made there: what it is on the record for,
 * and FDA's decision where one waits on it. */
function standby(page, x) {
  const use = core.doing(x.site),
    due = page.due.find((q) => q.kind === "decision" && q.sites.includes(x.id)),
    told = x.site.events.find((e) => e.kind === "decision" && e.ahead && e.ticker === page.ticker);
  if (!use) {
    const theirs = [
      ...new Set(
        x.site.links
          .filter((l) => !l.mine && l.stage === "commercial" && MAKING.includes(l.step))
          .map((l) => l.product),
      ),
    ];
    return {
      weight: 52,
      line: theirs.length
        ? `It makes ${few(theirs)} for other companies, and none of ${page.name}'s own on file.`
        : "No medicine is tied to it on file.",
    };
  }
  const names = few(use.names);
  if (use.stage === "commercial")
    return {
      weight: 56,
      line: `It ${use.does.toLowerCase()} ${names}. No source says ${use.names.length === 1 ? "it is" : "they are"} made there.`,
    };
  if (use.stage === "unstated") return {weight: 54, line: `Named for ${names}, with no source that it is in use.`};
  const part = use.steps.length === 1 ? SHORT[use.steps[0]].toLowerCase() : "",
    first = use.only.length
      ? `${list(use.only)}'s only plant so far${part && ` for the ${part}`}, by the company's own account.`
      : `${use.does} ${names}${part && ` (${part})`}.`;
  if (!due) return {weight: 56, line: first};
  return {
    weight: use.only.length || told ? 88 : 70,
    tone: "down",
    line: `${first} ${(told && told.detail) || `FDA decides by ${dateText(due.date)}.`}`,
  };
}
/** A plant FDA wrote up most seriously, or warned: what it found, when, and what is made there. */
function failed(page, x) {
  const letter = x.letter,
    fda = x.site.fda,
    warned = letter && (fda.state !== "OAI" || letter.date > fda.ended),
    when = dateText((warned ? letter.date : fda.ended).slice(0, 7)),
    rest = x.uses.length
      ? {weight: x.share ? 90 + 10 * x.share : 58, tone: x.share ? "down" : "flag", line: reliant(x)}
      : standby(page, x);
  return {
    id: x.id,
    tone: "flag",
    ...rest,
    title: `${core.town(x.site)}: ${warned ? "FDA warning letter" : "serious FDA findings"}`,
    line: `${when}. ${rest.line}`,
  };
}

export function reads(page) {
  const d = digest(page),
    out = [],
    put = (tone, weight, title, line, to) => out.push({tone, weight, title, line, to});
  const at = (x, view = "plants") => ({view, at: {kind: "site", id: x.id}});

  // FDA's most serious result, or a warning letter in the last 18 months.
  for (const x of d.plants
    .filter((p) => p.serious)
    .map((p) => failed(page, p))
    .sort((a, b) => b.weight - a.weight)
    .slice(0, 2))
    put(x.tone, x.weight, x.title, x.line, at(x, "fda"));

  // One place that much rests on.
  const only = d.plants
    .filter((x) => x.site.revenue.only_share > 0)
    .sort((a, b) => b.site.revenue.only_share - a.site.revenue.only_share)[0];
  const alone = d.plants.filter((x) => x.aloneShare >= 0.05).sort((a, b) => b.aloneShare - a.aloneShare);
  if (only) {
    const r = only.site.revenue,
      hazard = only.site.facts.hazard;
    put(
      r.only_share >= 0.25 ? "down" : "flag",
      r.only_share >= 0.1 ? 85 : 25 + 100 * r.only_share,
      `${core.town(only.site)} is ${only.site.group === "own" ? `${page.name}'s` : "the"} only plant for ${percent(r.only_share)} of sales`,
      `${few(r.only_products, 4)}, by its own account.${hazard ? ` It names a risk there: ${hazard.text.split(/[,.;]/)[0].replace(/^./, (c) => c.toLowerCase())}.` : ""}`,
      at(only),
    );
  }
  for (const x of alone.filter((y) => !only || y.id !== only.id).slice(0, only ? 1 : 2)) {
    const sold = x.alone.filter((m) => m.share),
      lone = sold.flatMap((m) => m.by.filter((q) => q.at.length === 1 && q.at[0] === x.id)),
      steps = [...new Set(lone.map((q) => SHORT[q.step].toLowerCase()))],
      // Of a medicine with several active ingredients the plant makes one, or no source says which.
      a = lone.some((q) => q.job !== q.step) ? "an" : "the",
      which = lone.length > 0 && lone.every((q) => core.unsaid(q.job)) ? ", and no source says which" : "";
    put(
      "flag",
      50 + 60 * x.aloneShare,
      `${nick(placeOf(page, x.site))}: no second plant on file, ${percent(x.aloneShare)} of sales`,
      `It makes ${a} ${steps.length === 1 ? steps[0] : `${steps.slice(0, -1).join(", ")} or ${steps[steps.length - 1]}`} ${steps[steps.length - 1] === "device" ? "for" : "of"} ${few(sold.map((m) => m.name))}${which}${x.alonePress ? ", by trade press only" : ""}. A second may exist.`,
      at(x),
    );
  }

  // China: what is sold, tested or bought there.
  const bars = Object.fromEntries(page.china.bars.map((b) => [b.key, b])),
    sold = bars.sales ? bars.sales.share : null,
    tests = bars.trials ? bars.trials.share : null;
  const there = d.built.filter((x) => x.site.country === core.CHINA).length;
  if ((sold || 0) >= 0.08 || (tests || 0) >= 0.1) {
    const parts = [
      sold && `${percent(sold)} of sales`,
      tests && `${percent(tests)} of ${page.china.late ? "late-stage " : ""}trial sites`,
    ].filter(Boolean);
    put(
      "pipe",
      48 + 40 * Math.max(sold || 0, tests || 0),
      `China is ${list(parts)}`.replace("late-stage ", parts.length > 1 ? "" : "late-stage "),
      [
        there && `${count(there, "plant")} of ${d.built.length} ${there === 1 ? "is" : "are"} there`,
        page.china.only.length &&
          `${count(page.china.only.length, page.china.late ? "late-stage trial" : "trial")} run${page.china.only.length === 1 ? "s" : ""} nowhere else`,
      ]
        .filter(Boolean)
        .join(", ")
        .replace(/^./, (c) => c.toUpperCase()) + ".",
      {view: "china", at: null},
    );
  } else if (there) {
    const here = d.built.map((p) => p.site).filter((x) => x.country === core.CHINA),
      names = [...new Set(here.flatMap((x) => x.links.filter((l) => l.mine).map((l) => l.product)))],
      us = page.china.to_us;
    put(
      "pipe",
      us.length ? 62 : 34,
      `${count(there, "plant")} in China${names.length ? ` for ${few(names, 2)}` : ""}`,
      `${list(here.slice(0, 2).map(core.called))}. ${
        !us.length
          ? "None is known to supply the US."
          : us.length < names.length
            ? `Only ${few(us, 2)} ${us.length === 1 ? "is" : "are"} on a US record.`
            : "Named on a US record."
      }`,
      {view: "china", at: null},
    );
  }

  // The tariff.
  const far = d.built.filter((x) => x.site.country !== "US").length,
    pay = d.built.filter(
      (x) => x.site.country !== "US" && ((page.tariff.countries[x.site.country] || {}).rate || 0) > 0,
    );
  if (page.tariff.status === "agreement")
    put(
      "up",
      40,
      `No US tariff until ${dateText(page.tariff.until)}`,
      `By its own agreement. ${far} of its ${d.built.length} plants are abroad.`,
      {view: "supply", at: null},
    );
  else if (pay.length) {
    const by = new Map();
    for (const x of pay) {
      const r = page.tariff.countries[x.site.country].rate;
      by.set(r, (by.get(r) || 0) + 1);
    }
    put(
      "flag",
      42,
      "No US tariff agreement found",
      `${list([...by].sort((a, b) => a[0] - b[0]).map(([r, n]) => `${count(n, "plant")} where the rate is ${r}%`))}.`,
      {view: "supply", at: null},
    );
  }

  // Sales with no plant on file, which is a hole in the record and not a finding.
  const left = page.revenue.unplaced,
    hole = 1 - page.revenue.placed_share;
  if (d.sells && left.length && hole >= 0.1 && page.researched)
    put(
      "muted",
      30 + 30 * hole,
      `${percent(hole)} of sales have no plant on file`,
      `Mostly ${few(left.map((u) => u.name))}. No source read says where ${left.length === 1 ? "it is" : "they are"} made.`,
      {view: "plants", at: null},
    );

  // The next decision, of one that a plant on file waits on if there is any. Where none does, the register
  // pins a decision to an office and the calendar to nothing.
  const decisions = page.due.filter((x) => x.kind === "decision"),
    due = decisions.find((x) => x.sites.some((id) => (core.siteOf(page, id) || {}).group)) || decisions[0];
  if (due) {
    const rank = (x) =>
      core.serious(page, x) ? 0 : x.links.some((l) => l.mine && l.product === due.product && l.sole === "only") ? 1 : 2;
    const plants = due.sites
        .map((id) => core.siteOf(page, id))
        .filter((x) => x && x.group)
        .sort((a, b) => rank(a) - rank(b)),
      what = decided(due.title),
      own = (due.product || "").toLowerCase().match(/[\w-]{4,}/g) || [],
      told = !due.product || own.some((w) => what.toLowerCase().includes(w));
    put(
      "fda",
      66,
      `FDA decision due ${core.brief(due.when) || dateText(due.date)}`,
      `${what}. ${plants.length ? `${plants.length === 1 ? "Plant" : "Plants"} on file${told ? "" : ` for ${due.product}`}: ${few([...new Set(plants.map(core.town))])}.` : "No plant that makes it is on file."}`,
      page.chain && page.chain.medicines.some((m) => m.key === due.key)
        ? {view: "chain", at: null, product: due.key}
        : plants.length
          ? {view: "plants", at: {kind: "site", id: plants[0].id}}
          : {view: "fda", at: null},
    );
  }
  const {ahead, usd} = building(page);
  if (ahead.length)
    put(
      "fda",
      28 + Math.min(10, ahead.length),
      `${Cap(num(ahead.length))} project${ahead.length === 1 ? "" : "s"} ahead${usd ? `, ${money(usd, "USD")} announced` : ""}`,
      `Next: ${ahead[0].name}, ${soon(ahead[0].due_text)}.`,
      {view: "capacity", at: null},
    );

  // Where the evidence comes from.
  const s = core.start(page),
    rows = t.under(page, s),
    n = t.sitesIn(rows);
  if (n) {
    const [first] = t
        .byCountry(page, rows)
        .slice()
        .sort((a, b) => b.share - a.share),
      noUS = rows.filter(t.noUS).length,
      late = t.lateOnly(page, s) ? "late-stage trial" : "trial";
    if (first.share >= 0.5)
      put(
        "fda",
        d.sells ? 22 : 60,
        first.share > 0.995
          ? `Every trial site is in ${core.inWords(first.name)}`
          : `${percent(first.share)} of trial sites are in ${core.inWords(first.name)}`,
        `${count(n, "site")} across ${count(rows.length, late)}${noUS ? `, ${noUS} with none in the US` : ""}.`,
        {view: "trials", at: null},
      );
    else if (noUS)
      put(
        "fda",
        20,
        `${count(noUS, late)} ${noUS === 1 ? "has" : "have"} no US site`,
        `Of ${rows.length}. FDA sets extra tests before approving on foreign data alone.`,
        {view: "trials", at: null},
      );
  }
  // How far a therapy reaches: the centres that can give it.
  const lead = page.chain && page.chain.medicines.find((m) => m.list),
    n_ = lead ? chain.centres(page, lead).filter((q) => q.gives) : [];
  if (n_.length) {
    const partly = !page.chain.lists[lead.list].whole;
    put(
      "up",
      46,
      `${lead.name}: ${count(n_.length, "US centre")} named that can give it`,
      `In ${chain.spread(chain.byState(n_).map(([k]) => k))}.${partly ? " Only part of the company's list could be read." : ""}`,
      {view: "chain", at: null, product: lead.key},
    );
  }
  // A company with little else to say: what the plants on file are for.
  if (!d.sells) {
    const lined = d.plants.filter((x) => x.site.links.some((l) => l.mine));
    if (lined.length) {
      const who = [...new Set(lined.map((x) => x.site.operator).filter(Boolean))],
        what = [...new Set(lined.flatMap((x) => x.site.links.filter((l) => l.mine).map((l) => l.product)))];
      put(
        who.length === 1 && lined[0].site.group !== "own" ? "flag" : "text",
        70,
        who.length === 1 && lined[0].site.group !== "own"
          ? `One supplier for ${few(what, 2)}`
          : `${count(lined.length, "plant")} for ${few(what, 2)}`,
        `${who.length === 1 ? `${who[0]}, at ${count(lined.length, "plant")}: ` : ""}${list(lined.slice(0, 4).map((x) => core.town(x.site)))}.`,
        {view: "plants", at: null},
      );
    } else if (!d.plants.length)
      put(
        "muted",
        64,
        "No plant named in any source read",
        "Filings say who makes its medicines without saying where, or not at all.",
        {view: page.views.includes("plants") ? "plants" : page.opens, at: null},
      );
  }
  // The heaviest six, then the worst of them first: trouble that touches sales, cautions, China, what is ahead, and last what is good.
  const rank = (r) => ({down: 0, flag: 1, pipe: 2, muted: 2, fda: 3, text: 3, up: 4})[r.tone];
  return out
    .sort((a, b) => b.weight - a.weight)
    .slice(0, 6)
    .sort((a, b) => rank(a) - rank(b) || b.weight - a.weight);
}

export function renderReads(host, page, s, go) {
  host.textContent = "";
  for (const r of reads(page)) {
    const on = r.to.view === s.view && (r.to.at ? Boolean(s.at) && s.at.id === r.to.at.id : false);
    host.append(
      h(
        "button",
        {
          class: on ? "read is-on" : "read",
          type: "button",
          "data-tone": r.tone,
          "data-weight": r.weight,
          onclick: () => go(r.to),
        },
        h("b", null, r.title),
        h("span", null, r.line),
      ),
    );
  }
}
