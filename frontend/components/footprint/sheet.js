/**
 * sheet.js: the fact sheet on the right. What it shows follows what the reader picked: a site,
 * a few sites close together, a country, a medicine, or nothing, which is the view's own
 * summary. Every fact carries its rating, and the rating opens the sources behind it.
 */

import * as core from "./core.js";
import {h, add, chip, shapeMark, icon} from "./dom.js";
import {disclose, folding, foldTo, part} from "./fold.js";

const {dateText, money, percent, count, list} = core;
let opened = new Set();             // lists the reader has asked for in full, on this panel

/** The sheet again for a new height: what fits is worked out afresh. */
export const refit = (host) => foldTo(host, opened);

export function renderSheet(host, page, s, act) {
  const top = host.scrollTop, was = host.dataset.at;
  const now = JSON.stringify([page.ticker, s.view, s.at, s.product]);
  if (was !== now) opened = new Set();                 // before the panel is built, which reads it
  host.textContent = "";
  const at = s.at || (s.product ? {kind: "product", key: s.product} : null);
  const body = at && at.kind === "site" ? site(page, core.siteOf(page, at.id), at.near || [], act, s.view)
    : at && at.kind === "group" ? group(page, at.ids.map((id) => core.siteOf(page, id)).filter(Boolean), s, act)
      : at && at.kind === "country" ? country(page, core.countryOf(page, at.code), act)
        : at && at.kind === "product" ? product(page, core.productOf(page, at.key), act)
          : overview(page, s, act);
  add(host, [body]);
  host.dataset.at = now;
  foldTo(host, opened);
  host.scrollTop = was === now ? top : 0;
}

// ---------------------------------------------------------------------------------------------
// Pieces
// ---------------------------------------------------------------------------------------------

const cap = (text, note) => h("h3", {class: "cap"}, text, note && h("span", {class: "cap-note"}, note));
const quiet = (...text) => h("p", {class: "quiet"}, text);
function section(title, ...kids) {
  const body = kids.flat(Infinity).filter(Boolean);
  return body.length ? h("section", {class: "part"}, typeof title === "string" ? cap(title) : title, body) : null;
}
/** The panel's heading. ``act`` gives it a way out: back to the list the reader came from,
 * or closed, which is the view's summary again. */
function head(title, line, act, extra) {
  const from = act && act.hasTrail();
  return h("header", {class: "top"},
    h("div", {class: "top-row"}, from && h("button", {class: "icon-btn", type: "button", "aria-label": "Back", title: "Back", onclick: act.back}, icon("back")),
      h("h2", {tabindex: -1}, title), extra,
      act && h("button", {class: "icon-btn", type: "button", "aria-label": "Close", title: "Close", onclick: act.close}, icon("close"))),
    line && h("p", {class: "top-line"}, line));
}

let page_ = null;                   // the payload being drawn, for the sources every fact reads
let serial = 0;
/** A fact's rating as a button, and the sources it opens. */
function proof(item) {
  if (!item || !item.rating) return [null, null];
  serial += 1;
  const id = `src-${serial}`;
  const box = h("div", {class: "sources", id, hidden: true});
  const n = item.evidence.length;
  const button = h("button", {class: `grade is-${item.rating}`, type: "button", "aria-expanded": "false", "aria-controls": id,
    "aria-label": `Rated ${item.rating}. ${count(n, "source")}`, title: `${item.rating}: ${page_.ratings[item.rating]}. ${count(n, "source")}`,
    onclick: () => {
      const open = box.hidden;
      if (open && !box.childNodes.length) add(box, item.evidence.map(source));
      box.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
    }}, item.rating);
  return [button, box];
}
function source(e) {
  const from = page_.sources[e.source];
  return h("div", {class: "source"},
    h("div", {class: "source-line"}, h("span", {class: `kind is-${e.mark}`}, core.MARKS[e.mark]),
      h("a", {href: from.url, target: "_blank", rel: "noopener noreferrer"}, from.title, icon("out"))),
    h("div", {class: "source-by"}, [from.publisher, from.standing === "living" ? `kept up to date, read ${dateText(from.retrieved)}` : dateText(from.dated),
      from.standing !== "living" && `read ${dateText(from.retrieved)}`].filter(Boolean).join(" \u00b7 ")),
    e.quote && h("blockquote", null, `\u201c${e.quote}\u201d`),
    e.note && h("div", {class: "source-by"}, e.note));
}
/** A labelled fact with its rating at the end of the line. */
function fact(label, value, item) {
  const [button, box] = proof(item);
  return h("div", {class: "fact"}, h("div", {class: "fact-row"}, h("span", {class: "fact-label"}, label), h("span", {class: "fact-value"}, value), button), box);
}
/** Something that happened or is due: its day, what it was, and its rating. */
function dated(when, title, detail, item, mark, go) {
  const [button, box] = proof(item);
  const text = go ? h("button", {class: "link", type: "button", onclick: go}, title) : title;
  return h("div", {class: "dated"}, h("div", {class: "dated-row"}, h("span", {class: "dated-when"}, when), h("span", {class: "dated-what"}, mark, h("span", null, text, detail && h("span", {class: "dated-more"}, detail))), button), box);
}
const badge = (kind) => h("span", {class: "badge-tag", "data-tone": core.BADGES[kind].tone}, core.BADGES[kind].letter);
/** What a closed section says: its answer, with the date or the label it goes by before it. */
const said = (key, text) => [key && h("span", {class: "brief-key"}, key), text];
/** A site as a line to click, with the mark it has on the key plants map. */
function siteRow(x, figure, act, note) {
  const mark = core.markOf(page_, x, core.start(), core.largest(page_));
  return h("button", {class: "row", type: "button", onclick: () => act.pick({kind: "site", id: x.id}, true)},
    shapeMark(mark.shape, mark.tone, mark.fill === "solid"),
    h("span", {class: "row-main"}, h("span", {class: "row-name"}, x.name), h("span", {class: "row-sub"}, note || x.place)),
    h("span", {class: "row-figure"}, figure));
}
/** The terminal's own value for a product, where the last valuation holds one. */
function worth(id) {
  const v = page_.values.rows[String(id)];
  return v ? money(v.value, page_.values.unit) : null;
}
const more = (label, ...kids) => h("details", {class: "more"}, h("summary", null, icon("down"), label), kids);

// ---------------------------------------------------------------------------------------------
// One site
// ---------------------------------------------------------------------------------------------

const ALONE = new Set(["only", "own_only"]);
const HOW = {owned: "own plant", leased: "leased plant"};
function what(page, x) {
  if (x.group === "own") return `${page.name}'s ${HOW[x.role]}`;
  if (x.group) return `${x.role === "contract" ? "Contract" : "Partner"} plant run by ${x.operator}`;
  return core.typeText(x);
}
const PLACED = {address: "Placed by its street address", postcode: "Placed by its postcode, so the point is close and not exact",
  city: "Placed by its town, so the point is not the building"};

function rests(page, x) {
  const r = x.revenue;
  if (r.value) {
    const of = r.share ? `Medicines made here are ${percent(r.share)} of ${page.name}'s ${r.year} revenue.`
      : `${r.year} sales of ${list(r.products)}, booked by ${r.booked_by}.`;
    return h("div", {class: "hero"}, h("div", {class: "hero-figure"}, money(r.value, r.unit)),
      h("p", null, of, r.only > 0 && h("span", {class: "hero-only"}, h("span", {class: "ring-key", "aria-hidden": "true"}),
        `${core.alone(page, x)} for ${money(r.only, r.unit)} of it, by the company's own account.`)));
  }
  if (r.others.length) {
    return h("div", {class: "hero"}, h("div", {class: "hero-figure"}, money(r.size, r.others[0].unit)),
      h("p", null, `${r.others[0].year} sales of ${list(r.others.map((o) => o.name))}, which ${page.name} did not book itself that year.`));
  }
  const planned = core.made(page, x).filter((m) => m.stages.has("planned"));
  if (planned.length) return h("p", {class: "lead"}, `No sales yet. Lined up for ${list(planned.map((m) => m.name))}.`);
  if (x.group && !x.built) return h("p", {class: "lead"}, "Not open yet, so no sales rest on it.");
  return x.group ? h("p", {class: "lead"}, "No source read ties a medicine on sale to a manufacturing step here.") : null;
}

function medicines(page, x, act, rank) {
  const rows = core.made(page, x);
  if (!rows.length) return null;
  const year = rows.map((m) => m.revenue && m.revenue.year).find(Boolean);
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
      h("div", {class: "med-sub"}, m.steps.map(core.stepLabel).join(", "), stage && ` (${stage})`),
      m.sole && h("div", {class: ALONE.has(m.sole) ? "med-sub is-only" : "med-sub"}, ALONE.has(m.sole) && h("span", {class: "ring-key", "aria-hidden": "true"}), m.sole_text),
      elsewhere && h("div", {class: "med-sub"}, elsewhere),
      m.rows.map((r) => r.note).filter(Boolean).map((n) => h("div", {class: "med-sub"}, n)), box);
    }), {least: 2, weight: 2})),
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
    const price = p.amount ? money(p.amount, p.currency) + (p.shared_name ? `, shared with ${p.shared_name}` : "") : "Amount not given";
    return h("div", {class: "project"}, fact(p.name, null, p), h("div", {class: "med-sub"}, [p.status_text, price, p.jobs && `${p.jobs.toLocaleString("en-GB")} jobs`].filter(Boolean).join(" \u00b7 ")),
      h("div", {class: "med-sub"}, p.due_text), p.purpose && h("div", {class: "med-sub"}, p.purpose));
  });
}

function rule(page, code, place) {
  const r = page.tariff.countries[code];
  if (!r) return null;
  const deal = page.tariff.status === "agreement";
  const text = code === "US" ? "Made in the US, so none" : `${r.rate}% on a patented medicine made in ${place}`;
  return fact("US tariff", [text, deal && code !== "US" && h("span", {class: "dated-more"}, `${page.name}'s own agreement sets it to nothing until ${dateText(page.tariff.until)}`)], r);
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
  page_ = page;
  const rank = (key) => RANK[view].indexOf(key);
  const block = (key, title, brief, rows, how) => rows.length > 0 && part(key, title, rank(key), opened, brief, folding(key, rows, how));
  const due = page.due.filter((d) => d.sites.includes(x.id));
  const [grade, box] = proof(x);
  const users = x.users.filter((u) => u.ticker !== page.ticker);
  const shared = core.others(x);
  const events = x.events.filter((e) => !e.ahead);
  return [
    head(x.name, `${what(page, x)} \u00b7 ${x.place} \u00b7 ${x.status_text}`, act, grade), box, closeBy(page, x, near, act),
    rests(page, x), medicines(page, x, act, rank("medicines")), inspections(x, rank("fda")),
    block("events", "On the record", events.length && said(dateText(events[0].date), events[0].title),
      events.map((e) => dated(dateText(e.date), e.title, [e.company !== page.name && `${e.company}. `, e.detail], e, core.BADGES[e.kind] && badge(e.kind)))),
    block("due", "Due next", due.length && said(core.brief(due[0].when) || dateText(due[0].date), due[0].title),
      due.map((d) => dated(core.brief(d.when) || dateText(d.date), d.title, d.from === "calendar" && "From the terminal's calendar", d, d.kind === "decision" && badge("decision")))),
    block("capacity", "Capacity", x.projects.length > 1 ? `${x.projects.length} projects` : x.projects.map((p) => said(p.status_text, p.name)), projects(x.projects)),
    block("site", "Site", placeLine(x), [FACTS.filter(([k]) => x.facts[k]).map(([k, label]) => fact(label, k === "since" ? dateText(x.facts[k].text) : x.facts[k].text, x.facts[k])),
      x.built && rule(page, x.country, x.country_name),
      fact("Address", [[x.address, x.city, x.region, x.postcode, x.country_name].filter(Boolean).join(", "), h("span", {class: "dated-more"}, PLACED[x.precision])], null),
      x.fei && fact("FDA number", h("span", {class: "num"}, x.fei), null), x.uses && fact("Used for", x.uses, null), x.note && fact("Note", x.note, null)], {least: 2, weight: 2}),
    block("users", "Also used by", list(users.map((u) => u.name)), users.map((u) => fact(
      act.opens(u.ticker) ? h("button", {class: "link", type: "button", onclick: () => act.open(u.ticker)}, u.name) : u.name,
      [{owned: "Owns it", leased: "Leases it", contract: "Has medicines made here", partner: "Works here with a partner"}[u.role],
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
  return x.revenue.size ? money(x.revenue.size, x.revenue.unit || (x.revenue.others[0] || {}).unit) : "";
}
function group(page, sites, s, act) {
  page_ = page;
  const places = new Set(sites.map((x) => x.country_name));
  return [head(`${sites.length} sites close together`, list([...places].slice(0, 4)), act),
    h("section", {class: "part"}, folding("sites", sites.map((x) => siteRow(x, figureFor(page, x, s), act)), {least: 3, cls: "rows"}))];
}

function country(page, c, act) {
  page_ = page;
  return [head(c.name, c.sites.length ? `${count(c.sites.length, "site")} on file for ${page.name}` : `No site with an address is on file for ${page.name}`, act),
    section(null, c.rule && c.sites.some((x) => x.built) && [rule(page, c.code, c.name)]),
    section("Sites", folding("sites", c.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act, x.place)), {least: 3, weight: 3, cls: "rows"})),
    section("Known only to the country", folding("facts", c.facts.map((f) => fact(f.product || "Site", f.text, f))))];
}

function product(page, p, act) {
  page_ = page;
  const value = p.asset_id && worth(p.asset_id);
  const steps = core.STEPS.map((t) => ({...t, at: p.sites.filter((x) => x.step === t.id)})).filter((t) => t.at.length);
  const named = p.us_named.length, eu = p.eu_only.length;
  return [head(p.name, p.owner === page.ticker ? `Sold by ${page.name}` : `Sold by ${p.owner_name}`, act),
    h("div", {class: "pair"}, h("div", null, h("div", {class: "hero-figure"}, p.revenue ? money(p.revenue.value, p.revenue.unit) : core.MISSING),
      h("p", null, p.revenue ? `${p.revenue.year} sales${p.share ? `, ${percent(p.share)} of the total` : ""}` : "No sales on file")),
    h("div", null, h("div", {class: "hero-figure"}, value || core.MISSING), h("p", null, value ? "Value in the terminal's model" : page.values.loaded ? "Not valued in the terminal" : "Value not worked out yet in this session"))),
    p.asset_id && p.owner === page.ticker && h("div", {class: "links"}, h("button", {class: "btn", type: "button", onclick: () => act.goto("Portfolio", p.asset_id)}, "Open in Portfolio"),
      h("button", {class: "btn", type: "button", onclick: () => act.goto("Forecast", p.asset_id)}, "Open in Forecast")),
    steps.length ? steps.map((t) => section(t.label, folding(t.id, t.at.map((x) => {
      const place = core.siteOf(page, x.site);
      return siteRow(place, h("span", {class: "words"}, place.group === "own" ? "Own" : place.role === "contract" ? "Contract" : "Partner"), act, [place.place, core.STAGES[x.stage], x.sole && core.made(page, place).find((m) => m.key === p.key).sole_text].filter(Boolean).join(" \u00b7 "));
    }), {cls: "rows"}))) : quiet("No source read ties this medicine to a plant."),
    section("For the US market", quiet(named ? `A US source names ${count(named, "plant")}.` : "No US source read names a plant.",
      eu ? ` ${count(eu, "more plant")} ${eu === 1 ? "is" : "are"} named only by the EU register, which does not say what is shipped to the US.` : ""),
    page.countries.filter((c) => c.kind === "origin" && c.product === p.name).map((c) => fact(c.name, c.text, c)))];
}

// ---------------------------------------------------------------------------------------------
// Nothing picked: the view's own summary
// ---------------------------------------------------------------------------------------------

function overview(page, s, act) {
  page_ = page;
  if (!page.researched) {
    return [head(page.name, "Not researched yet"),
    page.sites.length > 0 && section("On the map", h("div", {class: "rows"}, page.sites.map((x) => siteRow(x, x.revenue.size ? money(x.revenue.size, x.revenue.unit) : "", act)))),
    section("Researched so far", folding("researched", page.researched_companies.map((c) => (act.opens(c.ticker)
      ? h("button", {class: "row is-plain", type: "button", onclick: () => act.open(c.ticker)}, h("span", {class: "row-main"}, h("span", {class: "row-name"}, c.name)), h("span", {class: "row-figure"}, c.ticker))
      : h("div", {class: "row is-plain"}, h("span", {class: "row-main"}, h("span", {class: "row-name"}, c.name)), h("span", {class: "row-figure"}, c.ticker)))), {least: 3, cls: "rows"}))];
  }
  return [...{plants, fda: standing, supply, capacity}[s.view](page, act, s), foot(page)];
}
/** What is not known, which opens itself where there is room, and how to read the tab. */
function foot(page) {
  const gaps = page.gaps.length > 0 && disclose("gaps", `${count(page.gaps.length, "thing")} not known`, opened,
    h("ul", {class: "gaps"}, page.gaps.map((g) => h("li", null, g))), true);
  const how = disclose("how", "How to read this tab", opened, [h("ul", {class: "gaps"}, page.limits.map((l) => h("li", null, l)),
    h("li", null, "Ratings. ", Object.entries(page.ratings).map(([k, v]) => `${k}: ${v}.`).join(" ")),
    h("li", null, `Researched ${dateText(page.researched.on)}. ${page.researched.note}.`)),
  page.counts.map((c) => fact(c.what, [c.stated, h("span", {class: "dated-more"}, [c.as_of && `At ${dateText(c.as_of)}.`, c.note].filter(Boolean).join(" "))], c))]);
  return h("section", {class: "part"}, h("div", {class: "foot"}, gaps && gaps.button, how.button), gaps && gaps.box, how.box);
}
const go = (act, id) => id && (() => act.pick({kind: "site", id}, true));
const recent = (page, act) => section("What changed", folding("changed", page.changed.slice(0, 5).map((c) => dated(dateText(c.date), c.title, null, null, core.BADGES[c.kind] && badge(c.kind), go(act, c.site)))));
const next = (page, act, kind) => section("Due next", folding("due", page.due.filter((d) => !kind || d.kind === kind).slice(0, 5)
  .map((d) => dated(core.brief(d.when) || dateText(d.date), d.title, null, d, d.kind === "decision" && badge("decision"), go(act, d.sites[0])))));

function plants(page, act, s) {
  const total = page.revenue.total, top = core.matters(page, s), left = page.revenue.unplaced;
  const some = core.filtersOn(s) > 0;
  return [head(some ? "Most rests on these" : "Plants that matter most", some ? `Of the ${count(core.shown(page, s).length, "site")} your options leave` : null),
    top.length > 0 && h("section", {class: "part"}, folding("top", top.map((x) => {
      const r = x.revenue, share = r.share || 0;
      const planned = r.size ? [] : core.made(page, x);
      return h("div", {class: "bar-row"}, siteRow(x, r.size ? money(r.size, r.unit || r.others[0].unit) : "", act,
        r.share ? `${percent(r.share)} of ${r.year} revenue` : r.booked_by ? `Sales booked by ${r.booked_by}`
          : planned.length ? `Lined up for ${list(planned.map((m) => m.name))}: ${lower(planned.flatMap((m) => m.steps).map(core.stepLabel))}` : x.place),
      share > 0 && h("div", {class: "bar", "aria-hidden": "true"}, h("i", {class: "bar-all", style: `width:${(share * 100).toFixed(1)}%`}),
        r.only_share > 0 && h("i", {class: "bar-only", style: `width:${(r.only_share * 100).toFixed(1)}%`})),
      r.only_products.length > 0 && h("div", {class: "med-sub is-only"}, h("span", {class: "ring-key", "aria-hidden": "true"}), `${core.alone(page, x)} for ${list(r.only_products)}`));
    }), {least: 2, weight: 3, cls: "rows"})),
    left.length > 0 && h("section", {class: "part"}, h("p", null, h("strong", null, "No plant on file"), ` for ${
      list(left.slice(0, 5).map((u) => `${u.name} ${money(u.value, u.unit)}`).concat(left.length > 5 ? [count(left.length - 5, "smaller medicine")] : []))}`)),
    recent(page, act), next(page, act)];
}

function standing(page, act) {
  const n = core.fdaCounts(page), all = Object.values(n).reduce((a, b) => a + b, 0);
  const trouble = page.sites.filter((x) => x.built && (x.fda.state === "OAI" || x.events.some((e) => e.kind === "warning_letter" || e.kind === "rejection")));
  return [head("Latest FDA result", `${count(all, "plant")} on file`),
    all > 0 && h("section", {class: "part"}, h("div", {class: "split", "aria-hidden": "true"}, ["OAI", "VAI", "NAI", "none"].filter((k) => n[k]).map((k) => h("i", {"data-tone": core.FDA[k].tone, style: `flex:${n[k]}`}))),
      ["OAI", "VAI", "NAI", "none"].map((k) => h("div", {class: "tally"}, chip(core.FDA[k]), h("span", null, core.FDA[k].label), h("span", {class: "num"}, String(n[k]))))),
    section("Needs attention", folding("trouble", trouble.map((x) => h("div", {class: "trouble"}, h("button", {class: "link", type: "button", onclick: go(act, x.id)}, x.name),
      x.fda.state === "OAI" && dated(dateText(x.fda.ended), "Official action indicated", x.fda.area, null, chip(core.FDA.OAI, 14)),
      x.events.filter((e) => e.kind === "warning_letter" || e.kind === "rejection").map((e) => dated(dateText(e.date), e.title, null, e, badge(e.kind))))), {least: 2, weight: 2})),
    next(page, act, "decision"),
    quiet("FDA's list leaves out inspections before approval, by states, or without a final result. None listed does not mean none happened.")];
}

function supply(page, act) {
  const t = page.tariff, [grade, box] = proof(t);
  const spot = (x) => h("button", {class: "spot", type: "button", onclick: () => act.pick(x.ids.length > 1 ? {kind: "group", ids: x.ids} : {kind: "site", id: x.ids[0]}, true)},
    x.ids.length > 1 ? `${x.town} (${x.ids.length} plants) ` : `${x.town} `, h("span", {class: "rate", "data-tone": core.rateTone(x.rate)}, x.country === "US" ? "US" : `${x.rate}%`));
  const rows = core.supply(page);
  const rate = (c) => h("span", {class: "spot is-flat"}, `${c.name} `, c.rate !== undefined && h("span", {class: "rate", "data-tone": core.rateTone(c.rate)}, `${c.rate}%`));
  return [head({agreement: "Has a tariff agreement", none: "No tariff agreement found", listed: "Agreement not checked", unread: "Agreement not checked"}[t.status], null, null, grade), box,
    h("p", {class: "lead"}, t.summary),
    section(cap("Where each medicine is made", "by sales"), folding("supply", rows.map((p) => h("div", {class: "med"},
      h("div", {class: "supply-row"}, h("button", {class: "link", type: "button", onclick: () => act.product(p.key)}, p.name), h("span", {class: "num"}, money(p.revenue.value, p.revenue.unit))),
      p.named.length > 0 && h("div", {class: "med-sub"}, "Named by a US source: ", p.named.map(spot)),
      p.eu.length > 0 && h("div", {class: "med-sub"}, "Named only for the EU: ", p.eu.map(spot)),
      p.origin.length > 0 && h("div", {class: "med-sub"}, "US label says it comes from: ", p.origin.map(rate)),
      p.allowed.length > 0 && h("div", {class: "med-sub"}, "Allowed in the US, not shown to happen: ", p.allowed.map(spot)))), {least: 3, weight: 3})),
    t.rules.length > 0 && more("Rules for whole classes of medicine", t.rules.map((r) => fact(r.label, [`${r.rate}%`, h("span", {class: "dated-more"}, [r.basis, r.note].filter(Boolean).join(". "))], r))),
    quiet("The rate is the one for the country. Which rate a given medicine pays is not worked out here, and no cost is taken from any value.")];
}

function capacity(page, act) {
  const ahead = page.projects.filter((p) => p.ahead), done = page.projects.filter((p) => !p.ahead);
  const line = (p) => {
    const [button, box] = proof(p), due = core.brief(p.due_text), short = due.length < 20;
    return h("div", {class: "med"}, h("div", {class: "supply-row"}, h("button", {class: "link", type: "button", onclick: go(act, p.site)}, p.name), h("span", {class: "num"}, p.amount ? money(p.amount, p.currency) : ""), button),
      h("div", {class: "med-sub"}, [p.status_text, short && due, p.place].filter(Boolean).join(" \u00b7 ")), !short && h("div", {class: "med-sub"}, due), p.shared_name && h("div", {class: "med-sub"}, `One amount, shared with ${p.shared_name}`), box);
  };
  return [head(ahead.length ? "Not open yet" : "Nothing new on file", ahead.length ? "Soonest first, then those with no date" : null),
    ahead.length > 0 && h("section", {class: "part"}, folding("ahead", ahead.map(line), {least: 3, weight: 3})),
    section("Opened, closed or dropped", folding("done", done.map(line)))];
}
