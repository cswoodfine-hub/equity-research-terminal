/**
 * sheet.js: the fact sheet on the right. What it shows follows what the reader picked: a site,
 * a few sites close together, a country, a medicine, a trial, or nothing, which is the view's
 * own summary. Every fact carries its rating, and the rating opens the sources behind it.
 * Trials, China, reaching patients and people and sales have files of their own.
 */

import * as core from "./core.js";
import {h, add, chip} from "./dom.js";
import {disclose, folding, foldTo, part} from "./fold.js";
import {NAMES, nounOf, within} from "./people.js";
import {badge, cap, dated, fact, head, more, outside, proof, quiet, read, said, section, siteRow, tariffOn, worth} from "./pieces.js";
import {china} from "./sheet_china.js";
import {patients} from "./sheet_patients.js";
import {people, region} from "./sheet_people.js";
import {here, trial, trials} from "./sheet_trials.js";

const {dateText, money, percent, count, list} = core;
let opened = new Set();             // lists the reader has asked for in full, on this panel

/** The sheet again for a new height: what fits is worked out afresh. */
export const refit = (host) => foldTo(host, opened);

export function renderSheet(host, page, s, act) {
  const top = host.scrollTop, was = host.dataset.at;
  const now = JSON.stringify([page.ticker, s.view, s.at, s.product, s.measure]);
  if (was !== now) opened = new Set();                 // before the panel is built, which reads it
  host.textContent = "";
  read(page);
  const at = s.at || (s.product && core.ofSites(s.view) ? {kind: "product", key: s.product} : {});
  const body = {
    site: () => site(page, core.siteOf(page, at.id), at.near || [], act, s.view),
    group: () => group(page, at.ids.map((id) => core.siteOf(page, id)).filter(Boolean), s, act),
    country: () => country(page, core.countryOf(page, at.code), s, act),
    region: () => region(page, at.id, act, opened),
    product: () => product(page, core.productOf(page, at.key), act),
    trial: () => trial(page, s, act, opened),
  }[at.kind] || (() => overview(page, s, act));
  add(host, [body()]);
  host.dataset.at = now;
  host.dataset.view = s.view;
  foldTo(host, opened);
  host.scrollTop = was === now ? top : 0;
}

// ---------------------------------------------------------------------------------------------
// One site
// ---------------------------------------------------------------------------------------------

const ALONE = new Set(["only", "own_only"]);
const HOW = {owned: "own plant", leased: "leased plant"};
function what(page, x) {
  if (x.group === "own") return `${core.whose(page.name)} ${HOW[x.role]}`;
  if (x.group) return `${x.role === "contract" ? "Contract" : "Partner"} plant run by ${x.operator}`;
  return core.typeText(x);
}
const PLACED = {address: "Placed by its street address", postcode: "Placed by its postcode, so the point is close and not exact",
  city: "Placed by its town, so the point is not the building"};

function rests(page, x) {
  const r = x.revenue;
  if (r.value) {
    const of = r.share ? `Medicines made here are ${percent(r.share)} of ${core.whose(page.name)} ${r.year} revenue.`
      : `${r.year} sales of ${list(r.products)}, booked by ${r.booked_by}.`;
    return h("div", {class: "hero", "data-lead": ""}, h("div", {class: "hero-figure"}, money(r.value, r.unit)),
      h("p", null, of, r.only > 0 && h("span", {class: "hero-only"}, h("span", {class: "ring-key", "aria-hidden": "true"}),
        `${core.alone(page, x)} for ${money(r.only, r.unit)} of it, by the company's own account.`)));
  }
  if (!r.size && r.spread.length) {
    return h("p", {class: "lead"}, `${r.spread.map((m) => `One of ${m.plants} plants on file that make ${m.name}`).join(". ")}. Each serves patients nearby, so no sales are counted here.`);
  }
  if (r.others.length) {
    return h("div", {class: "hero", "data-lead": ""}, h("div", {class: "hero-figure"}, money(r.size, r.unit)), h("p", null, core.apartFrom(page, r.others)));
  }
  const planned = core.made(page, x).filter((m) => m.stages.has("planned"));
  if (planned.length) return h("p", {class: "lead"}, `No sales yet. Lined up for ${list(planned.map((m) => m.name))}.`);
  if (x.group && !x.built) return h("p", {class: "lead"}, core.unopened(x));
  return x.group ? h("p", {class: "lead"}, "No source read ties a medicine on sale to a manufacturing step here.") : null;
}

function medicines(page, x, act, rank) {
  const rows = core.made(page, x);
  if (!rows.length) return null;
  const year = page.revenue.total ? page.revenue.total.year : rows.map((m) => m.revenue && m.revenue.year).find(Boolean);
  const valued = page.values.loaded;
  return part("medicines", "Medicines", rank, opened, rows.map((m) => m.name).join(", "), [h("div", {class: valued ? "meds is-valued" : "meds"},
    folding("medicines", rows.map((m) => {
      const lead = m.rows.slice().sort((a, b) => (a.rating < b.rating ? -1 : 1))[0];
      const [button, box] = proof({rating: lead.rating, evidence: unique(m.rows.flatMap((r) => r.evidence))});
      const stage = [...m.stages].map((k) => core.STAGES[k]).filter(Boolean).join(", ");
      const elsewhere = m.sole ? null : !m.counted ? null
        : m.others.length > 2 ? `Also made at ${m.others.length} other plants on file`
          : m.others.length ? `Also made at ${list(m.others.map(core.called))}` : "No other plant on file, which does not mean there is none";
      return h("div", {class: "med"}, h("div", {class: "med-row"},
        h("span", {class: "med-name"}, h("button", {class: "link", type: "button", onclick: () => act.product(m.key, true)}, m.name)), h("span", {class: "num"}, m.counted && m.revenue ? money(m.revenue.value, m.revenue.unit) : core.MISSING),
        valued && h("span", {class: "num"}, worth(m.asset_id) || core.MISSING), button || h("span")),
      h("div", {class: "med-sub"}, m.steps.map(core.stepLabel).join(", "), stage && ` (${stage})`, m.counted && core.onlyFor(m) && `. Named only for ${core.onlyFor(m)}`),
      m.counted && core.apart(page, m.revenue) && h("div", {class: "med-sub"}, `Sales: ${core.apart(page, m.revenue)}`),
      m.sole && h("div", {class: ALONE.has(m.sole) ? "med-sub is-only" : "med-sub"}, ALONE.has(m.sole) && h("span", {class: "ring-key", "aria-hidden": "true"}), m.sole_text),
      elsewhere && h("div", {class: "med-sub"}, elsewhere),
      m.notes.map((n) => h("div", {class: "med-sub"}, n)), box);
    }), {weight: 2})),
  rows.some((m) => m.counted) && quiet("Sales are counted in full at each plant. Do not add plants up.")],
  h("span", {class: "cap-cols"}, h("span", null, year ? `${year} sales` : "Sales"),
    valued && h("span", {title: "The value the terminal's own model gives this medicine"}, "Our value")));
}
const lower = (words) => list([...new Set(words)].map((w) => w.toLowerCase()));
const unique = (rows) => [...new Map(rows.map((e) => [`${e.source}|${e.quote}|${e.note}`, e])).values()];

function inspections(x, rank) {
  if (!x.fda || !x.built) return null;
  const f = x.fda, state = core.FDA[f.state] || core.FDA.none;
  const brief = (text) => h("span", {class: "result"}, chip(state, 14), text);
  if (!f.history.length) {
    const text = f.state === "unknown" ? "No FDA plant number on file" : "None listed";
    return part("fda", "FDA inspections", rank, opened, brief(text), [h("p", {class: "result"}, chip(state), h("strong", null, text)),
      quiet("FDA's list leaves out inspections before approval, by states, or without a final result. This is not a clean record.")]);
  }
  const old = f.history.slice(1);
  const line = (r) => h("div", {class: "past"}, chip(core.FDA[r.result], 14), h("span", {class: "past-when"}, dateText(r.ended)), h("span", null, core.FDA[r.result].label), h("span", {class: "past-area", title: r.area}, r.area));
  const cites = f.history[0].citations;
  return part("fda", "FDA inspections", rank, opened, brief(`${state.label}, ${dateText(f.ended)}`), [
    h("p", {class: "result"}, chip(state), h("strong", null, state.label), h("span", {class: "result-when"}, dateText(f.ended)), h("span", {class: "result-area"}, f.area)),
    cites.length > 0 && more(count(cites.length, "finding"), h("ul", {class: "cites"}, cites.map((c) => h("li", null, c)))),
    folding("inspections", old.map(line), {cls: "pasts"})]);
}

function projects(rows) {
  return rows.map((p) => {
    const price = p.amount ? money(p.amount, p.currency) + (p.shared_name ? `, shared with ${p.shared_name}` : "") : p.leaving ? "" : "Amount not given";
    return h("div", {class: "project"}, fact(p.name, null, p), h("div", {class: "med-sub"}, [p.status_text, price, p.jobs && `${p.jobs.toLocaleString("en-GB")} jobs`].filter(Boolean).join(" \u00b7 ")),
      h("div", {class: "med-sub"}, p.due_text), p.purpose && h("div", {class: "med-sub"}, p.purpose));
  });
}

const FACTS = [["since", "Since"], ["size", "Size"], ["staff", "Staff"], ["capacity", "Capacity"], ["hazard", "Named hazard"]];

/** The sites a mark also stood for when it was picked, so none of them is lost behind it. */
function closeBy(page, x, near, act) {
  const sites = near.map((id) => core.siteOf(page, id)).filter(Boolean);
  if (!sites.length) return null;
  const all = sites.length > 3;
  return h("p", {class: "near"}, `${count(sites.length, "more site")} close by: `,
    sites.slice(0, all ? 2 : 3).map((y, i) => [i > 0 && (all || i < sites.length - 1 ? ", " : " and "), h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "site", id: y.id}, true)}, y.name)]),
    all && [" and ", h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "group", ids: [x.id, ...near]}, true)}, `${sites.length - 2} more`)]);
}

/** Which of a plant's sections matter most in each view. The last is the first to close. */
const RANK = {
  plants: ["medicines", "fda", "due", "events", "capacity", "site", "users"],
  fda: ["fda", "events", "due", "medicines", "capacity", "site", "users"],
  supply: ["medicines", "site", "fda", "due", "capacity", "events", "users"],
  capacity: ["capacity", "due", "medicines", "site", "events", "fda", "users"],
  china: ["medicines", "capacity", "events", "fda", "site", "due", "users"],
  trials: ["medicines", "due", "capacity", "site", "fda", "events", "users"],
  patients: ["medicines", "fda", "events", "due", "capacity", "site", "users"],
  people: ["site", "medicines", "due", "capacity", "fda", "events", "users"],
};
/** The one thing worth saying about the place itself: a hazard its company names, else the
 * first of its staff, size, capacity or start that is on file, else its address. */
function placeLine(x) {
  const k = ["hazard", "staff", "size", "capacity", "since"].find((f) => x.facts[f]);
  if (!k) return [x.address, x.city].filter(Boolean).join(", ");
  const text = x.facts[k].text;
  return k === "hazard" ? text.split(",")[0] : said(FACTS.find(([f]) => f === k)[1], k === "since" ? dateText(text) : text);
}

function site(page, x, near, act, view) {
  const rank = (key) => RANK[view].indexOf(key);
  const block = (key, title, brief, rows, how) => rows.length > 0 && part(key, title, rank(key), opened, brief, folding(key, rows, how));
  const due = page.due.filter((d) => d.kind === "decision" && d.sites.includes(x.id));   // an opening or a sale stands under Capacity
  const [grade, box] = proof(x);
  const users = x.users.filter((u) => u.ticker !== page.ticker);
  const shared = core.others(x);
  const events = x.events.filter((e) => !e.ahead);
  return [
    head(x.name, `${what(page, x)} \u00b7 ${x.place} \u00b7 ${x.status_text}`, act, grade), box, closeBy(page, x, near, act),
    rests(page, x), medicines(page, x, act, rank("medicines")), inspections(x, rank("fda")),
    block("events", "On the record", events.length && said(dateText(events[0].date), events[0].title),
      events.map((e) => dated(dateText(e.date), e.title, [e.company && e.company !== page.name && `${e.company}. `, e.detail], e, core.BADGES[e.kind] && badge(e.kind)))),
    block("due", "Due next", due.length && said(soon(due[0]), due[0].title),
      due.map((d) => dated(core.brief(d.when) || dateText(d.date), d.title, d.from === "calendar" && "From the terminal's calendar", d, d.kind === "decision" && badge("decision")))),
    block("capacity", "Capacity", x.projects.length > 1 ? `${x.projects.length} projects` : x.projects.map((p) => said(p.status_text, p.name)), projects(x.projects)),
    block("site", "Site", placeLine(x), [FACTS.filter(([k]) => x.facts[k]).map(([k, label]) => fact(label, k === "since" ? dateText(x.facts[k].text) : x.facts[k].text, x.facts[k])),
      x.built && tariffOn(x.country, x.country_name),
      fact("Address", [[x.address, x.city, x.region, x.postcode, x.country_name].filter(Boolean).join(", "), h("span", {class: "dated-more"}, PLACED[x.precision])], null),
      x.fei && fact(x.fei.includes(",") ? "FDA numbers" : "FDA number", h("span", {class: "num"}, x.fei), null), x.uses && fact("Used for", x.uses, null), x.note && fact("Note", x.note, null)], {least: 2, weight: 2}),
    block("users", "Also used by", list(users.map((u) => u.name)), users.map((u) => fact(
      act.opens(u.ticker) ? h("button", {class: "link", type: "button", onclick: () => act.open(u.ticker)}, u.name) : u.name,
      [{owned: "Runs it", leased: "Leases it", contract: "Has medicines made here", partner: "Works here with a partner"}[u.role],
        shared.some((o) => o.owner === u.ticker) && h("span", {class: "dated-more"}, list(shared.filter((o) => o.owner === u.ticker).map((o) => o.name)))], null)))
  ];
}

// ---------------------------------------------------------------------------------------------
// A few sites, a country, a medicine
// ---------------------------------------------------------------------------------------------

function figureFor(page, x, s) {
  const mark = core.markOf(page, x, s, core.largest(page));
  if (s.view === "fda" && x.fda) return [chip(core.FDA[x.fda.state] || core.FDA.none), h("span", null, mark.figure || "None listed")];
  if (s.view === "capacity") { const p = core.mainProject(x); return p ? mark.figure || p.status_text : ""; }
  if (s.view === "supply") { const r = page.tariff.countries[x.country]; return r && x.built ? `${r.rate}%` : ""; }
  return x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "";
}
function group(page, sites, s, act) {
  const places = new Set(sites.map((x) => x.country_name));
  return [head(`${sites.length} sites close together`, list([...places].slice(0, 4)), act),
    h("section", {class: "part"}, folding("sites", sites.map((x) => siteRow(x, figureFor(page, x, s), act)), {least: 3, cls: "rows"}))];
}

const TIES = {origin: "Made there", operations: "Works there", tie: "Tie", sold: "On sale", cleared: "Approved"};
/** A country on its own: what the company earns, employs, makes and tests there. */
function country(page, c, s, act) {
  const small = (text) => text && text[0].toLowerCase() + text.slice(1);
  const of = (r) => [`${percent(r.share)} of all ${nounOf(r)}`, small(r.period)].filter(Boolean).join(", ");
  const share = (r) => [r.figure || "Not reported", r.share !== null && h("span", {class: "dated-more"}, of(r)), r.note && h("span", {class: "dated-more"}, r.note)];
  const rule = c.rule && c.sites.some((x) => x.built) && tariffOn(c.code, c.name), first = s.view === "trials";
  // A figure for a region counts the country and does not say how much of it is the country's.
  const wide = within(page, c.code).map(({part: {id, row}}) => ({id, row}));
  const inside = ({id, row}) => fact(NAMES[row.what], ["Counted in ", h("button", {class: "link", type: "button", onclick: () => act.pick({kind: "region", id}, true)}, row.label), h("span", {class: "dated-more"}, of(row))], row);
  const earns = (c.areas.length > 0 || wide.length > 0 || rule) && part("earns", c.areas.length || wide.length ? "Business there" : "Tariff", 1, opened,
    c.areas.map((r) => `${NAMES[r.what]} ${r.share === null ? r.figure || "not reported" : percent(r.share)}`).join(", ") || (wide.length ? `Counted in ${wide[0].row.label}` : `${c.rule.rate}%`),
    [c.areas.map((r) => fact(NAMES[r.what], share(r), r)), wide.map(inside), rule]);
  const tests = here(page, s, c, act, first ? 0 : 3, opened);
  return [head(c.name, c.sites.length ? `${count(c.sites.length, "site")} on file for ${page.name}` : `No site with an address is on file for ${page.name}`, act),
    first && tests, earns,
    c.sites.length > 0 && part("sites", "Sites", 2, opened, list(c.sites.slice(0, 2).map((x) => x.name)), folding("sites", c.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act, x.place)), {least: 2, weight: 2, cls: "rows"})),
    c.facts.length > 0 && part("facts", "Known by country only", 4, opened, c.facts[0].text, folding("facts", c.facts.map((f) => fact(f.product || TIES[f.kind], f.text, f)))),
    !first && tests];
}

function sales(page, p) {
  const r = p.revenue, odd = core.apart(page, r);
  if (!r) return "No sales on file";
  if (odd) return `Sales: ${odd}`;
  return `${r.year} sales${r.partner ? " in the US" : ""}${p.share ? `, ${percent(p.share)} of the total` : ""}${r.partner ? `. ${r.partner} sells it elsewhere` : ""}`;
}
function product(page, p, act) {
  const value = p.asset_id && worth(p.asset_id);
  const steps = core.STEPS.map((t) => ({...t, at: p.sites.filter((x) => x.step === t.id)})).filter((t) => t.at.length);
  const named = p.us_named.length, eu = p.eu_only.length, asia = p.asia_only.length;
  const more = [eu && [eu, "by the EU register"], asia && [asia, "on a licence in Taiwan or Singapore"]].filter(Boolean)
    .map(([n, by], i) => `${i ? n : count(n, named ? "more plant" : "plant")}${i ? "" : n === 1 ? " is named" : " are named"} only ${by}`);
  return [head(p.name, p.owner === page.ticker ? `Sold by ${page.name}` : `Sold by ${p.owner_name}`, act),
    h("div", {class: "pair"}, h("div", null, h("div", {class: "hero-figure"}, p.revenue ? money(p.revenue.value, p.revenue.unit) : core.MISSING),
      h("p", null, sales(page, p))),
    h("div", null, h("div", {class: "hero-figure"}, value || core.MISSING), h("p", null, value ? "Value in the terminal's model" : page.values.loaded ? "Not valued in the terminal" : "Value not worked out yet in this session"))),
    p.asset_id && p.owner === page.ticker && h("div", {class: "links"}, h("button", {class: "btn", type: "button", onclick: () => act.goto("Portfolio", p.asset_id)}, "Open in Portfolio"),
      h("button", {class: "btn", type: "button", onclick: () => act.goto("Forecast", p.asset_id)}, "Open in Forecast")),
    steps.length ? steps.map((t) => section(t.label, folding(t.id, t.at.map((x) => {
      const place = core.siteOf(page, x.site);
      return siteRow(place, h("span", {class: "words"}, place.group === "own" ? "Own" : place.role === "contract" ? "Contract" : "Partner"), act, [place.place, core.STAGES[x.stage], x.sole && x.sole !== core.SPREAD && core.made(page, place).find((m) => m.key === p.key).sole_text].filter(Boolean).join(" \u00b7 "));
    }), {cls: "rows"}))) : quiet("No source read ties this medicine to a plant."),
    p.alike > 0 && quiet(`${p.alike} plants each make it for patients nearby, so no sales are counted at any one of them.`),
    section("For the US market", quiet(named ? `A US source names ${count(named, "plant")}.` : "No US source read names a plant.",
      more.length > 0 && ` ${more.join(", and ")}${more.length > 1 ? ". Neither says" : ", which does not say"} what is shipped to the US.`),
    page.countries.filter((c) => c.kind === "origin" && c.product === p.name).map((c) => fact(c.name, c.text, c)))];
}

// ---------------------------------------------------------------------------------------------
// Nothing picked: the view's own summary
// ---------------------------------------------------------------------------------------------

function overview(page, s, act) {
  const own = {trials, china, patients, people}[s.view];
  if (own) return [own(page, s, act, opened), s.view !== "trials" && page.researched && foot(page)];
  if (!page.researched) {
    return [head(page.name, "Not researched yet"),
    page.sites.length > 0 && section("On the map", h("div", {class: "rows"}, page.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act)))),
    section("Researched so far", folding("researched", page.researched_companies.map((c) => (act.opens(c.ticker)
      ? h("button", {class: "row is-plain", type: "button", onclick: () => act.open(c.ticker)}, h("span", {class: "row-main"}, h("span", {class: "row-name"}, c.name)), h("span", {class: "row-figure"}, c.ticker))
      : h("div", {class: "row is-plain"}, h("span", {class: "row-main"}, h("span", {class: "row-name"}, c.name)), h("span", {class: "row-figure"}, c.ticker)))), {least: 3, cls: "rows"}))];
  }
  return [...{plants, fda: standing, supply, capacity}[s.view](page, act, s), foot(page)];
}
/** What the company has said since its records were read, what is not known, which both open
 * themselves where there is room, and how to read the tab. */
function foot(page) {
  const n = page.newer, newer = n && disclose("newer", `${count(n.count, "newer item")} to check`, opened,
    [quiet(`Said or due since these records were read on ${dateText(n.since)}, and not in them yet.`),
      n.rows.map((r) => dated(dateText(r.date), [r.url ? outside(r.url, r.title) : r.title, r.said.map((t) => h("span", {class: "dated-more"}, t))])),
      n.more > 0 && quiet(`And ${n.more} more.`)], true);
  const gaps = page.gaps.length > 0 && disclose("gaps", `${count(page.gaps.length, "thing")} not known`, opened,
    h("ul", {class: "gaps"}, page.gaps.map((g) => h("li", null, g))), true);
  const how = disclose("how", "How to read this tab", opened, [h("ul", {class: "gaps"}, page.limits.map((l) => h("li", null, l)),
    h("li", null, "Ratings. ", Object.entries(page.ratings).map(([k, v]) => `${k}: ${v}.`).join(" ")),
    h("li", null, `Researched ${dateText(page.researched.on)}. ${page.researched.note}.`)),
  page.counts.map((c) => fact(c.what, [c.stated, h("span", {class: "dated-more"}, [c.as_of && `At ${dateText(c.as_of)}.`, c.note].filter(Boolean).join(" "))], c))]);
  const lines = [newer, gaps, how].filter(Boolean);
  return h("section", {class: "part"}, h("div", {class: "foot"}, lines.map((l) => l.button)), lines.map((l) => l.box));
}
const go = (act, id) => id && (() => act.pick({kind: "site", id}, true));
function recent(page, act) {
  const rows = page.changed.slice(0, 5);
  return rows.length > 0 && part("changed", "What changed", 2, opened, said(dateText(rows[0].date), rows[0].title),
    folding("changed", rows.map((c) => dated(dateText(c.date), c.title, null, null, core.BADGES[c.kind] && badge(c.kind), go(act, c.site)))));
}
/** When something is due, for a line it shares with what is due. A long account of it goes
 * under the title in the open section, with the date itself beside them. */
const soon = (d) => { const when = core.brief(d.when) || dateText(d.date); return when.length > 24 ? null : when; };
function next(page, act, kind) {
  const rows = page.due.filter((d) => !kind || d.kind === kind).slice(0, 5);
  return rows.length > 0 && part("due", "Due next", 1, opened, said(soon(rows[0]), rows[0].title),
    folding("due", rows.map((d) => dated(soon(d) || dateText(d.date), d.title, soon(d) ? null : core.brief(d.when), d, d.kind === "decision" && badge("decision"), go(act, d.sites[0])))));
}

function plants(page, act, s) {
  const total = page.revenue.total, top = core.matters(page, s), left = page.revenue.unplaced;
  const some = core.filtersOn(s) > 0;
  return [head(some ? "Most rests on these" : "Plants that matter most", some ? `Of the ${count(core.shown(page, s).length, "site")} your options leave` : null),
    top.length > 0 && h("section", {class: "part", "data-lead": ""}, folding("top", top.map((x) => {
      const r = core.stakeOf(x, s.sure), share = r.share || 0;
      const use = r.size ? null : core.doing(x, s.sure);
      return h("div", {class: "bar-row"}, siteRow(x, r.size ? money(r.size, r.unit) : "", act,
        r.share ? `${percent(r.share)} of ${r.year} revenue` : r.booked_by ? `Sales booked by ${r.booked_by}`
          : use ? `${use.does} ${list(use.names)}: ${lower(use.steps.map(core.stepLabel))}` : x.place),
      share > 0 && h("div", {class: "bar", "aria-hidden": "true"}, h("i", {class: "bar-all", style: `width:${(share * 100).toFixed(1)}%`}),
        r.only_share > 0 && h("i", {class: "bar-only", style: `width:${(r.only_share * 100).toFixed(1)}%`})),
      r.only_products.length > 0 && h("div", {class: "med-sub is-only"}, h("span", {class: "ring-key", "aria-hidden": "true"}), `${core.alone(page, x)} for ${r.only_for}`));
    }), {least: 2, weight: 3, cls: "rows"})),
    left.length > 0 && h("section", {class: "part"}, h("p", null, h("strong", null, "No plant on file"), ` for ${
      list(left.slice(0, 5).map((u) => `${u.name} ${money(u.value, u.unit)}`).concat(left.length > 5 ? [count(left.length - 5, "smaller medicine")] : []))}`)),
    recent(page, act), next(page, act)];
}

function standing(page, act) {
  const n = core.fdaCounts(page), all = Object.values(n).reduce((a, b) => a + b, 0);
  const trouble = page.sites.filter((x) => x.built && (x.fda.state === "OAI" || x.events.some((e) => e.kind === "warning_letter" || e.kind === "rejection")));
  return [head("Latest FDA result", `${count(all, "plant")} on file`),
    all > 0 && h("section", {class: "part", "data-lead": ""}, h("div", {class: "split", "aria-hidden": "true"}, ["OAI", "VAI", "NAI", "none"].filter((k) => n[k]).map((k) => h("i", {"data-tone": core.FDA[k].tone, style: `flex:${n[k]}`}))),
      ["OAI", "VAI", "NAI", "none"].map((k) => h("div", {class: "tally"}, chip(core.FDA[k]), h("span", null, core.FDA[k].label), h("span", {class: "num"}, String(n[k]))))),
    trouble.length > 0 && part("trouble", "Needs attention", 0, opened, list(trouble.slice(0, 2).map((x) => x.name)), folding("trouble", trouble.map((x) => h("div", {class: "trouble"}, h("button", {class: "link", type: "button", onclick: go(act, x.id)}, x.name),
      x.fda.state === "OAI" && dated(dateText(x.fda.ended), "Official action indicated", x.fda.area, null, chip(core.FDA.OAI, 14)),
      x.events.filter((e) => e.kind === "warning_letter" || e.kind === "rejection").map((e) => dated(dateText(e.date), e.title, null, e, badge(e.kind))))), {weight: 2})),
    next(page, act, "decision"),
    quiet("FDA's list leaves out inspections before approval, by states, or without a final result. None listed does not mean none happened.")];
}

function supply(page, act) {
  const t = page.tariff, [grade, box] = proof(t);
  const spot = (p) => (x) => h("button", {class: "spot", type: "button", onclick: () => x.wide ? act.product(p.key) : act.pick(x.ids.length > 1 ? {kind: "group", ids: x.ids} : {kind: "site", id: x.ids[0]}, true)},
    x.ids.length > 1 ? `${x.town} (${x.ids.length} plants) ` : `${x.town} `, h("span", {class: "rate", "data-tone": core.rateTone(x.rate)}, x.country === "US" ? "US" : `${x.rate}%`));
  const rows = core.supply(page);
  const rate = (c) => h("span", {class: "spot is-flat"}, `${c.name} `, c.rate !== undefined && h("span", {class: "rate", "data-tone": core.rateTone(c.rate)}, `${c.rate}%`));
  return [head({agreement: "Has a tariff agreement", none: "No tariff agreement found", listed: "Agreement not checked", unread: "Agreement not checked"}[t.status], null, null, grade), box,
    h("p", {class: "lead"}, t.summary),
    section(cap("Where each medicine is made", "by sales"), folding("supply", rows.map((p) => h("div", {class: "med"},
      h("div", {class: "supply-row"}, h("button", {class: "link", type: "button", onclick: () => act.product(p.key)}, p.name), h("span", {class: "num"}, money(p.revenue.value, p.revenue.unit))),
      p.named.length > 0 && h("div", {class: "med-sub"}, "Named by a US source: ", p.named.map(spot(p))),
      p.eu.length > 0 && h("div", {class: "med-sub"}, "Named only for the EU: ", p.eu.map(spot(p))),
      p.asia.length > 0 && h("div", {class: "med-sub"}, "Named only for Taiwan or Singapore: ", p.asia.map(spot(p))),
      p.origin.length > 0 && h("div", {class: "med-sub"}, "US label says it comes from: ", p.origin.map(rate)),
      p.allowed.length > 0 && h("div", {class: "med-sub"}, "Allowed in the US, not shown to happen: ", p.allowed.map(spot(p))))), {least: 2, weight: 3})),
    t.rules.length > 0 && more("Rules for whole classes of medicine", t.rules.map((r) => fact(r.label, [`${r.rate}%`, h("span", {class: "dated-more"}, [r.basis, r.note].filter(Boolean).join(". "))], r))),
    quiet("The rate is the one for the country. Which rate a given medicine pays is not worked out here, and no cost is taken from any value.")];
}

function capacity(page, act) {
  const ahead = page.projects.filter((p) => p.ahead), leaving = page.projects.filter((p) => p.leaving);
  const done = page.projects.filter((p) => !p.ahead && !p.leaving);
  const line = (p) => {
    const [button, box] = proof(p), due = core.brief(p.due_text), short = due.length < 20;
    return h("div", {class: "med"}, h("div", {class: "supply-row"}, h("button", {class: "link", type: "button", onclick: go(act, p.site)}, p.name), h("span", {class: "num"}, p.amount ? money(p.amount, p.currency) : ""), button),
      h("div", {class: "med-sub"}, [p.status_text, short && due, p.place].filter(Boolean).join(" \u00b7 ")), !short && h("div", {class: "med-sub"}, due), p.shared_name && h("div", {class: "med-sub"}, `One amount, shared with ${p.shared_name}`), box);
  };
  const tally = (rows) => [...new Set(rows.map((p) => p.status_text))].map((t) => `${rows.filter((p) => p.status_text === t).length} ${t.toLowerCase()}`).join(", ");
  const group = (key, title, rank, rows) => rows.length > 0 && part(key, title, rank, opened, rows.length > 1 ? tally(rows) : rows[0].name, folding(key, rows.map(line)));
  return [head(ahead.length ? "Not open yet" : "Nothing new on file", ahead.length ? "Soonest first, then those with no date" : null),
    ahead.length > 0 && h("section", {class: "part", "data-lead": ""}, folding("ahead", ahead.map(line), {least: 3, weight: 3})),
    group("leaving", "On the way out", 1, leaving), group("done", "Opened or ended", 2, done)];
}
