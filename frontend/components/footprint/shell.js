/**
 * shell.js: the frame. It speaks Streamlit's component protocol, holds what the reader has
 * chosen, and draws everything that is not the map, the table or the fact sheet: the view's
 * answer, the views to choose from, the tools over the map, its key and the note beside a mark.
 *
 * Every choice is worked out here from the payload that came with the page, so a click never
 * waits for the server. The page hears two things only: open a company, or open a tab on a
 * medicine.
 */

import * as core from "./core.js";
import * as people from "./people.js";
import * as trials from "./trials.js";
import * as views from "./views.js";
import {h, fill, icon} from "./dom.js";
import {mountMap} from "./globe.js";
import {keyOf, tipOf} from "./key.js";
import {refit, renderSheet} from "./sheet.js";
import {renderTable} from "./table.js";

const LEAST_H = 560, GAP = 16, FALLBACK_H = 760;
const narrow = window.matchMedia("(max-width: 860px)");       // as in styles.css: the sheet goes under the map
const HINT_MS = 1800;
const el = {};
let args = {}, page = null, s = core.start(), sort = null, trail = [], map = null;
let drawn = "", tall = 0, hint = 0, under = false;
let keyOpen = null;                  // open where there is room for it, until the reader says
let keyed = null, keyRoom = 1;       // the scene the key explains, and the size of the map it was drawn for

// ---------------------------------------------------------------------------------------------
// Streamlit
// ---------------------------------------------------------------------------------------------

const post = (type, more) => window.parent.postMessage({isStreamlitMessage: true, type, ...more}, "*");
let sent = 0;
const tell = (value) => { sent += 1; post("streamlit:setComponentValue", {dataType: "json", value: {...value, nonce: `${Date.now()}-${sent}`}}); };

function installTokens(tokens) {
  for (const [name, value] of Object.entries(tokens || {})) document.documentElement.style.setProperty(`--${name}`, String(value));
  document.documentElement.setAttribute("data-tokens", "1");
}
/** The page inlines the terminal's fonts; a frame has to be given its own copy. */
function copyFonts() {
  const into = document.getElementById("fonts");
  if (into.textContent) return;
  let faces = "";
  try {
    for (const sheet of window.parent.document.styleSheets) {
      let rules = null;
      try { rules = sheet.cssRules; } catch (e) { continue; }
      for (const rule of rules || []) if (rule.type === CSSRule.FONT_FACE_RULE) faces += `${rule.cssText}\n`;
    }
  } catch (e) { return; }
  into.textContent = faces;
  if (faces && document.fonts) document.fonts.ready.then(() => { if (map) { map.repaint(); refit(el.sheet); } });
}
/** What scrolls the page this frame is in: Streamlit's own pane, or the page itself. */
const main = () => {
  try { const d = window.parent.document; return d.querySelector('[data-testid="stMain"]') || d.scrollingElement; } catch (e) { return null; }
};
/** As tall as the window leaves under the terminal's own bar, so the page never scrolls. In a
 * narrow window it is as tall as what it holds, and the page scrolls. */
function fitFrame() {
  let height = FALLBACK_H;
  try {
    // As a line of text the frame would leave a few pixels under itself for the page to scroll by.
    if (window.frameElement) window.frameElement.style.display = "block";
    const box = window.frameElement && window.frameElement.getBoundingClientRect();
    if (box && !box.width) return;
    const scroller = main();
    if (box) height = window.parent.innerHeight - box.top - (scroller ? scroller.scrollTop : 0) - GAP;
  } catch (e) { /* another origin: keep the fallback */ }
  if (narrow.matches) height = document.getElementById("app").offsetHeight + GAP;
  height = Math.max(LEAST_H, Math.round(height));
  if (Math.abs(height - tall) < 2) return;
  tall = height;
  post("streamlit:setFrameHeight", {height});
}
function watchWindow() {
  try {
    const above = window.parent;
    if (above === window) return;
    const again = () => requestAnimationFrame(fitFrame);
    above.addEventListener("resize", again);
    window.addEventListener("pagehide", () => { try { above.removeEventListener("resize", again); } catch (e) { /* gone */ } });
  } catch (e) { /* another origin */ }
  // A media query's own change event does not come to a frame that started out hidden.
  window.addEventListener("resize", () => requestAnimationFrame(() => {
    if (page && under !== narrow.matches) render();
    fitFrame();
  }));
}

// ---------------------------------------------------------------------------------------------
// What the reader has chosen, kept for the visit
// ---------------------------------------------------------------------------------------------

const slot = () => `er.footprint.v1.${page.ticker}`;
function save() { try { window.sessionStorage.setItem(slot(), JSON.stringify(s)); } catch (e) { /* blocked */ } }
function load() {
  try { return views.restore(JSON.parse(window.sessionStorage.getItem(slot())), page); } catch (e) { return core.start(page); }
}
function change(next) { s = {...s, ...next}; save(); render(); }

/** What the panel is on, for Back to return to. */
const leave = () => { if (s.at || s.product || !core.ofSites(s.view)) trail.push({view: s.view, at: s.at, product: s.product, measure: s.measure}); };
/** Clear what stands in the way of a place: an option that hides it, or the other medicine. */
const cleared = () => ({...core.cleared(s), plants: s.plants, all: s.all, measure: s.measure});

const act = {
  /** Read a place. From the panel the map turns to it, and Back returns to what it was on. */
  pick(at, turn) {
    if (turn) leave(); else trail = [];
    if (at && at.kind === "site" && core.ofSites(s.view) && s.map !== "table" && !core.marks(page, s).some((i) => i.site.id === at.id && !i.mark.dim)) {
      s = {...s, types: null, steps: null, statuses: null, sure: false};
    }
    change({at});
    const x = at && at.kind === "site" ? core.siteOf(page, at.id) : null;
    const to = x || (at && (at.kind === "country" || at.kind === "region") ? views.middleOf(page, s, at, map.where()) : null);
    if (to && turn && s.map !== "table") map.see(to);
    el.said.textContent = x ? `Fact sheet: ${x.name}` : "";
  },
  /** Read a trial, on the view that draws them, with most of its sites in sight. */
  trial(id, turn = true) {
    if (turn) leave(); else trail = [];
    const row = trials.trialOf(page, id), at = {kind: "trial", id};
    if (!trials.kept(page, s).includes(row)) s = {...cleared(), all: s.all || !row.late};
    change({view: "trials", product: s.product === row.medicine ? s.product : "", at});
    if (s.map !== "table") map.frameUp();
    el.said.textContent = `Fact sheet: ${trials.called(row)}`;
  },
  back() { change(trail.pop() || {at: null}); },
  hasTrail: () => trail.length > 0,
  /** Shut what is open: a place first, and the medicine once no place is open. */
  close() { trail = []; change(s.at ? {at: null} : {product: ""}); },
  product(key, turn) {
    if (turn) leave(); else trail = [];
    change({product: key, at: null});
    if (key && s.view === "trials" && s.map !== "table") map.frameUp();
  },
  /** Shade the countries by another total. A country being read stays, with what else it has. */
  measure(key) { trail = []; change({measure: key, at: s.at && s.at.kind === "country" ? s.at : null}); },
  sort(by) { sort = by; render(); },
  show: (id) => change({map: id}),
  opens: (ticker) => ticker !== page.ticker && (args.openable || []).includes(ticker),
  open: (ticker) => tell({action: "open", ticker}),
  goto: (tab, asset) => tell({action: "goto", ticker: page.ticker, tab, asset}),
};
const reset = () => { trail = []; change(cleared()); };

// ---------------------------------------------------------------------------------------------
// Building the frame, once
// ---------------------------------------------------------------------------------------------

function build() {
  el.answer = h("p", {class: "answer", "aria-live": "polite"});
  el.more = h("p", {class: "answer-more"});
  el.views = h("div", {class: "seg", role: "group", "aria-label": "View"});
  el.product = h("select", {"aria-label": "Medicine", onchange: (e) => act.product(e.target.value)});
  el.stages = h("div", {class: "seg", role: "group", "aria-label": "Which trials"});
  el.measures = h("div", {class: "seg", role: "group", "aria-label": "Shade countries by"});
  el.menu = h("div", {class: "menu", id: "options", hidden: true});
  el.options = h("button", {class: "btn", type: "button", "aria-expanded": "false", "aria-controls": "options", onclick: () => menu(el.menu.hidden)});
  el.reset = h("button", {class: "btn is-quiet", type: "button", onclick: reset}, "Clear");
  el.maps = h("div", {class: "seg", role: "group", "aria-label": "Show as"});
  el.map = h("div", {class: "map", tabindex: 0, role: "region", "aria-label": "Map. Arrow keys turn it, plus and minus zoom, nought goes back to the start."});
  el.key = h("div", {class: "legend"});
  el.away = h("div", {class: "away"});
  el.note = h("div", {class: "map-note"});
  el.empty = h("div", {class: "empty", hidden: true});
  el.hint = h("div", {class: "hint", role: "status"});
  el.tip = h("div", {class: "tip", hidden: true, "aria-hidden": "true"});
  el.table = h("div", {class: "table", tabindex: 0, role: "region", "aria-label": "Table"});
  el.sheet = h("aside", {class: "sheet", "aria-label": "Fact sheet"});
  el.said = h("div", {class: "said", "aria-live": "polite"});
  const zoom = (name, label, does) => h("button", {class: "icon-btn", type: "button", "aria-label": label, title: label, onclick: does}, icon(name));
  el.stage = h("div", {class: "stage"}, el.map, el.table);
  el.pick = h("span", {class: "pick"}, el.product, icon("down"));
  el.tools = h("div", {class: "tools", role: "group", "aria-label": "What to show"}, el.pick, el.stages, el.measures, h("div", {class: "options"}, el.options, el.menu), el.reset);
  el.zoom = h("div", {class: "zoom"}, zoom("plus", "Zoom in", () => map.zoom(1.8)), zoom("minus", "Zoom out", () => map.zoom(1 / 1.8)), zoom("home", "Back to the start", () => map.home()));
  el.credits = h("p", {class: "credits"});
  el.map.append(el.key, el.away, el.note, el.empty, el.hint, el.tip, el.zoom, el.credits);
  document.getElementById("app").append(
    h("header", {class: "head"}, h("div", {class: "told"}, el.answer, el.more), h("div", {class: "controls"}, el.views, el.maps)),
    h("main", {class: "body"}, el.tools, el.stage, el.sheet), el.said);
  new ResizeObserver(() => { refit(el.sheet); if (narrow.matches) fitFrame(); }).observe(el.sheet);
  map = mountMap(el.map, {
    pick: (at) => { if (at || s.at) act.pick(at); },
    rested: (hidden) => { away(hidden); if (keyed && Math.abs(map.room() - keyRoom) > 0.02) key(keyed); },
    covers,
    tip,
    still: () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    scrolls: () => { const m = main(); return Boolean(m) && m.scrollHeight > m.clientHeight + 4; },
    hint: () => { say("Hold \u2318 or Ctrl and scroll to zoom"); },
    failed: () => { say("The map outlines did not load. The table has the same facts.", true); },
  });
  document.addEventListener("pointerdown", (e) => { if (!el.menu.hidden && !e.target.closest(".options")) menu(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!el.menu.hidden) { menu(false); el.options.focus(); } else if (trail.length) act.back(); else if (s.at || s.product) act.close();
  });
}
// Whose data the map draws. Two licences ask for a notice wherever their rows are shown.
const LICENSED = {
  "tfda-licences": ["Taiwan FDA", "https://data.gov.tw/en/license", (on) => `Taiwan Food and Drug Administration, list of medicine licences, read ${on}, under the Open Government Data License, version 1.0`],
  "hsa-products": ["HSA Singapore", "https://data.gov.sg/open-data-licence", (on) => `Contains information from the listing of registered therapeutic products accessed on ${on} from the Health Sciences Authority, made available under the terms of the Singapore Open Data Licence version 1.0`]};
function credits() {
  const to = (text, href, title) => h("a", {href, title, target: "_blank", rel: "noopener noreferrer"}, text);
  const more = Object.entries(LICENSED).filter(([id]) => page.sources[id])
    .map(([id, [name, href, says]]) => [", ", to(name, href, says(core.dateText(page.sources[id].retrieved)))]);
  fill(el.credits, "Natural Earth, US Census, ", to("GeoNames", "https://www.geonames.org", "Towns and postcodes, under CC BY 4.0"), " CC BY 4.0", more);
}
function menu(open) { el.menu.hidden = !open; el.options.setAttribute("aria-expanded", String(open)); }
function say(text, stays) {
  el.hint.textContent = text;
  el.hint.classList.add("is-on");
  clearTimeout(hint);
  if (!stays) hint = setTimeout(() => el.hint.classList.remove("is-on"), HINT_MS);
}

// ---------------------------------------------------------------------------------------------
// Drawing what was chosen
// ---------------------------------------------------------------------------------------------

function render() {
  under = narrow.matches;
  const scene = views.scene(page, s), table = s.map === "table";
  const told = page.answers[s.view];
  fill(el.answer, page.past && h("span", {class: "past-day"}, `As it stood on ${core.dateText(page.as_of)}`), told.lead);
  fill(el.more, told.more);
  controls();
  credits();
  el.map.hidden = table; el.table.hidden = !table;
  el.map.classList.toggle("is-flat", s.map === "flat");
  if (table) renderTable(el.table, page, s, sort, act);
  else {
    const m = s.view === "people" ? core.measureOf(page, s) : null, stage = [page.ticker, page.as_of, s.view, m && m.key].join(" ");
    map.show({...scene, stage, ticker: page.ticker, page, view: s.view, mode: s.map, site: s.at && s.at.kind === "site" ? s.at.id : null});
    key(scene);
    note();
    empty(scene);
  }
  const inside = el.sheet.contains(document.activeElement);
  renderSheet(el.sheet, page, s, act);
  if (inside) { const to = el.sheet.querySelector("h2"); if (to) to.focus({preventScroll: true}); }
}

function segment(host, table, chosen, pick) {
  fill(host, table.map((t) => h("button", {type: "button", "aria-pressed": String(t.id === chosen), title: t.asks, onclick: () => pick(t.id)}, t.label)));
}
function keepFocus(host, draw) {
  const at = [...host.querySelectorAll("button, input")].indexOf(document.activeElement);
  draw();
  if (at >= 0) { const to = host.querySelectorAll("button, input")[at]; if (to) to.focus({preventScroll: true}); }
}
function controls() {
  keepFocus(el.views, () => segment(el.views, core.VIEWS.filter((v) => page.views.includes(v.id)), s.view, (view) => { trail = []; sort = null; change(views.turnTo(page, s, view)); }));
  keepFocus(el.maps, () => segment(el.maps, core.MAPS, s.map, (id) => change({map: id})));
  const of = views.medicines(page, s), one = s.view === "patients", some = of.reduce((n, g) => n + g.of.length, 0);
  const named = (m) => h("option", {value: m.key, selected: m.key === s.product}, m.text);
  fill(el.product, !one && h("option", {value: ""}, "All medicines"), of.map((g) => (g.label ? h("optgroup", {label: g.label}, g.of.map(named)) : g.of.map(named))));
  el.product.value = one ? (core.therapy(page, s) || {key: ""}).key : s.product;
  el.product.disabled = !some;
  el.pick.classList.toggle("is-on", Boolean(s.product) && !one);
  el.pick.hidden = s.view === "china" || s.view === "people" || (one && some < 2);
  const both = s.view === "trials" && trials.mixed(page), n = core.filtersOn(s);
  if (both) keepFocus(el.stages, () => segment(el.stages, [{id: "late", label: "Late stage", asks: "Phase 3 and Phase 2/3"}, {id: "all", label: "All trials"}], s.all ? "all" : "late",
    (id) => { trail = []; change({all: id === "all", phases: null, states: null, rests: null, at: null}); }));
  el.stages.hidden = !both;
  const by = s.view === "people" ? page.people.measures : [];
  if (by.length > 1) keepFocus(el.measures, () => segment(el.measures, by.map((m) => ({id: m.key, label: m.label})), core.measureOf(page, s).key, act.measure));
  el.measures.hidden = by.length < 2;
  fill(el.options, "Options", n > 0 && h("span", {class: "n"}, String(n)), icon("down"));
  el.options.classList.toggle("is-on", n > 0);
  el.options.disabled = !(s.view === "trials" ? page.trials.rows : page.sites).length;
  el.options.parentNode.hidden = s.view === "china" || s.view === "people" || one;
  el.reset.hidden = one || (!n && !s.product);
  el.tools.hidden = [...el.tools.children].every((x) => x.hidden);
  el.tools.parentNode.classList.toggle("has-tools", !el.tools.hidden);
  keepFocus(el.menu, s.view === "trials" ? trialOptions : options);
}
/** Tick one value of an option, or untick it. */
function tick(kind, id) {
  const have = s[kind] || [], next = have.includes(id) ? have.filter((x) => x !== id) : [...have, id];
  trail = [];
  change({[kind]: next.length ? next : null, at: null});
}
const ticks = (label, kind, offered) => offered.length > 0 && h("fieldset", null, h("legend", null, label), offered.map((t) =>
  h("label", {class: "tick"}, h("input", {type: "checkbox", checked: Boolean(s[kind] && s[kind].includes(t.id)), onchange: () => tick(kind, t.id)}), h("span", null, t.label), h("span", {class: "tick-n"}, String(t.n)))));
/** A box is ticked by its property and not its attribute, which only says how it started. */
const settle = () => { for (const box of el.menu.querySelectorAll("input")) box.checked = box.hasAttribute("checked"); };
const NOTE = "Nothing ticked shows everything.";

function trialOptions() {
  const offered = trials.options(page, s);
  fill(el.menu, h("p", {class: "menu-note"}, NOTE), h("div", {class: "menu-cols"},
    h("div", null, ticks("Phase", "phases", offered.phases), ticks("Status", "states", offered.states)),
    h("div", null, ticks("Where its sites are", "rests", offered.rests),
      page.sites.some((x) => x.group) && h("fieldset", null, h("legend", null, "On the map"), h("label", {class: "tick"},
        h("input", {type: "checkbox", checked: core.plantsOn(page, s), onchange: () => change({plants: !core.plantsOn(page, s)})}), h("span", null, "Plants as well"))))));
  settle();
}
function options() {
  const offered = core.options(page);
  fill(el.menu, h("p", {class: "menu-note"}, NOTE), h("div", {class: "menu-cols"},
    h("div", null, ticks("Site", "types", offered.types), ticks("Status", "statuses", offered.statuses)),
    h("div", null, ticks("What is done there", "steps", offered.steps),
      h("fieldset", null, h("legend", null, "Evidence"), h("label", {class: "tick"},
        h("input", {type: "checkbox", checked: s.sure, onchange: () => { trail = []; change({sure: !s.sure, at: null}); }}), h("span", null, "Rated A or B only"), h("span", {class: "tick-n"}, String(offered.sure)))))));
  settle();
}

function key(scene) {
  keyed = scene; keyRoom = map.room();
  const {rows, shown} = keyOf(page, s, scene, keyRoom), open = keyOpen === null ? !under : keyOpen;
  fill(el.key, h("button", {class: "legend-head", type: "button", "aria-expanded": String(open), onclick: () => { keyOpen = !open; key(scene); }}, h("span", null, "Key"), h("span", {class: "soft"}, shown), icon("down")),
    open && h("div", {class: "legend-body"}, rows));
  el.key.hidden = !rows.length;
}

function note() {
  const deal = s.view === "supply" && page.tariff.status === "agreement", m = s.view === "people" ? core.measureOf(page, s) : null, whole = m && !m.rows.length;
  fill(el.note, deal && `The rates on the map are what would apply without ${core.whose(page.name)} agreement, which runs to ${core.dateText(page.tariff.until)}.`,
    whole && `No filing read splits its ${people.nounOf(people.rowOf(page, m.total))} by country, so none is shaded.`);
  el.note.hidden = !deal && !whole;
}
/** Why the map has nothing to show, where that is so. */
function empty(scene) {
  const chosen = core.filtersOn(s) > 0 || Boolean(s.product), none = !scene.items.some((i) => !i.mark.dim);
  const text = s.view === "trials" ? !scene.points.length && (chosen ? "No trial fits these choices." : page.trials.rows.length ? "No trial here lists a site yet." : page.trials.note || "No active trial is on file.")
    : core.ofSites(s.view) && none && page.sites.length > 0 && (s.view === "capacity" && !chosen ? "No new or changing capacity is on file." : "No site fits these choices.");
  fill(el.empty, text && h("p", null, text), text && chosen && h("button", {class: "btn", type: "button", onclick: reset}, "Clear"));
  el.empty.hidden = !text;
}

/** What the globe is hiding, as buttons that turn it to them. */
function away(hidden) {
  const most = 3, left = hidden.slice(most), rest = left.reduce((n, c) => n + c.n, 0), shares = hidden.some((c) => c.figure);
  fill(el.away, hidden.length > 0 && h("span", {class: "soft"}, "Out of view"),
    hidden.slice(0, most).map((c) => h("button", {class: "tag", type: "button", onclick: () => map.fly({lon: c.lon, lat: c.lat})}, c.name, h("span", {class: "tag-n"}, c.figure || c.n.toLocaleString("en-GB")))),
    rest > 0 && h("span", {class: "soft"}, shares ? `and ${left.length} more` : `and ${core.count(rest, "more site")}`));
}

/** What lies over the map, as boxes a label must keep out of. */
function covers() {
  const to = el.map.getBoundingClientRect();
  return [el.key, el.note, el.zoom, el.credits, ...el.away.children, ...el.tools.children].map((x) => x.getBoundingClientRect()).filter((b) => b.width)
    .map((b) => ({x: b.left - to.left - 2, y: b.top - to.top - 2, w: b.width + 4, h: b.height + 4}));
}

/** The note beside a mark, above it where there is room. */
function tip(set, at, box) {
  const says = set && tipOf(page, s, set);
  if (!says) { el.tip.hidden = true; return; }
  fill(el.tip, says);
  el.tip.hidden = false;
  const own = el.tip.getBoundingClientRect(), gap = 10;
  const below = at.y - own.height - gap < 4;
  el.tip.style.left = `${Math.round(Math.max(6, Math.min(box.w - own.width - 6, at.x - own.width / 2)))}px`;
  el.tip.style.top = `${Math.round(below ? at.y + at.r + gap : at.y - own.height - gap)}px`;
}

// ---------------------------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------------------------

window.addEventListener("message", (e) => {
  if (!e.data || e.data.type !== "streamlit:render") return;
  args = e.data.args || {};
  installTokens(args.tokens);
  copyFonts();
  if (!map) build();
  requestAnimationFrame(fitFrame);
  // A render also comes when only the frame's size moved. The page is rebuilt for new facts.
  if (!args.page || args.digest === drawn) return;
  const same = page && page.ticker === args.page.ticker;
  drawn = args.digest;
  page = args.page;
  if (!same) { trail = []; sort = null; }
  s = load();
  render();
});
watchWindow();
post("streamlit:componentReady", {apiVersion: 1});
