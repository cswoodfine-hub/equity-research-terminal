/**
 * shell.js: the frame. It speaks Streamlit's component protocol, holds what the reader has
 * chosen, and draws everything that is not the map, the table or the fact sheet: the view's
 * answer, the one row of controls, the key and the note beside a mark.
 *
 * Every choice is worked out here from the payload that came with the page, so a click never
 * waits for the server. The page hears two things only: open a company, or open a tab on a
 * medicine.
 */

import * as core from "./core.js";
import {h, fill, chip, shapeMark, icon, outline} from "./dom.js";
import {mountMap} from "./globe.js";
import {refit, renderSheet} from "./sheet.js";
import {renderTable} from "./table.js";

const LEAST_H = 560, GAP = 16, FALLBACK_H = 760;
const narrow = window.matchMedia("(max-width: 860px)");       // as in styles.css: the sheet goes under the map
const HINT_MS = 1800;
const el = {};
let args = {}, page = null, s = core.start(), sort = null, trail = [], map = null;
let drawn = "", tall = 0, hint = 0, under = false;
let keyOpen = null;                  // open where there is room for it, until the reader says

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
  try { return core.restore(JSON.parse(window.sessionStorage.getItem(slot())), page); } catch (e) { return core.start(); }
}
function change(next) { s = {...s, ...next}; save(); render(); }

/** What the panel is on, for Back to return to. */
const leave = () => { if (s.at || s.product) trail.push({at: s.at, product: s.product}); };

const act = {
  /** Read a place. From the panel the map turns to it, and Back returns to what it was on. */
  pick(at, turn) {
    if (turn) leave(); else trail = [];
    if (at && at.kind === "site" && s.map !== "table" && !core.marks(page, s).some((i) => i.site.id === at.id && !i.mark.dim)) {
      s = {...s, types: null, steps: null, statuses: null, sure: false};
    }
    change({at});
    const x = at && at.kind === "site" ? core.siteOf(page, at.id) : null;
    if (x && turn && s.map !== "table") map.see(x);
    el.said.textContent = x ? `Fact sheet: ${x.name}` : "";
  },
  back() { change(trail.pop() || {at: null}); },
  hasTrail: () => trail.length > 0,
  /** Shut what is open: a place first, and the medicine once no place is open. */
  close() { trail = []; change(s.at ? {at: null} : {product: ""}); },
  product(key, turn) { if (turn) leave(); else trail = []; change({product: key, at: null}); },
  sort(by) { sort = by; render(); },
  opens: (ticker) => ticker !== page.ticker && (args.openable || []).includes(ticker),
  open: (ticker) => tell({action: "open", ticker}),
  goto: (tab, asset) => tell({action: "goto", ticker: page.ticker, tab, asset}),
};
const reset = () => { trail = []; change({product: "", types: null, steps: null, statuses: null, sure: false, at: null}); };

// ---------------------------------------------------------------------------------------------
// Building the frame, once
// ---------------------------------------------------------------------------------------------

function build() {
  el.answer = h("p", {class: "answer", "aria-live": "polite"});
  el.more = h("p", {class: "answer-more"});
  el.views = h("div", {class: "seg", role: "group", "aria-label": "View"});
  el.product = h("select", {"aria-label": "Medicine", onchange: (e) => act.product(e.target.value)});
  el.menu = h("div", {class: "menu", id: "options", hidden: true});
  el.options = h("button", {class: "btn", type: "button", "aria-expanded": "false", "aria-controls": "options", onclick: () => menu(el.menu.hidden)});
  el.reset = h("button", {class: "btn is-quiet", type: "button", onclick: reset}, "Clear");
  el.maps = h("div", {class: "seg", role: "group", "aria-label": "Show as"});
  el.map = h("div", {class: "map", tabindex: 0, role: "region", "aria-label": "Map of sites. Arrow keys turn it, plus and minus zoom, nought goes back to the start."});
  el.key = h("div", {class: "legend"});
  el.away = h("div", {class: "away"});
  el.note = h("div", {class: "map-note"});
  el.empty = h("div", {class: "empty", hidden: true});
  el.hint = h("div", {class: "hint", role: "status"});
  el.tip = h("div", {class: "tip", hidden: true, "aria-hidden": "true"});
  el.table = h("div", {class: "table", tabindex: 0, role: "region", "aria-label": "Table of sites"});
  el.sheet = h("aside", {class: "sheet", "aria-label": "Fact sheet"});
  el.said = h("div", {class: "said", "aria-live": "polite"});
  const zoom = (name, label, does) => h("button", {class: "icon-btn", type: "button", "aria-label": label, title: label, onclick: does}, icon(name));
  el.stage = h("div", {class: "stage"}, el.map, el.table);
  el.zoom = h("div", {class: "zoom"}, zoom("plus", "Zoom in", () => map.zoom(1.8)), zoom("minus", "Zoom out", () => map.zoom(1 / 1.8)), zoom("home", "Back to the start", () => map.home()));
  el.credits = h("p", {class: "credits"}, "Natural Earth, US Census and ", h("a", {href: "https://www.geonames.org", target: "_blank", rel: "noopener noreferrer"}, "GeoNames"), ", CC BY 4.0");
  el.map.append(el.key, el.away, el.note, el.empty, el.hint, el.tip, el.zoom, el.credits);
  document.getElementById("app").append(
    h("header", {class: "head"}, h("div", {class: "told"}, el.answer, el.more), h("div", {class: "controls"}, el.views, h("span", {class: "pick"}, el.product, icon("down")),
      h("div", {class: "options"}, el.options, el.menu), el.reset, el.maps)),
    h("main", {class: "body"}, el.stage, el.sheet), el.said);
  new ResizeObserver(() => { refit(el.sheet); if (narrow.matches) fitFrame(); }).observe(el.sheet);
  map = mountMap(el.map, {
    pick: (at) => { if (at || s.at) act.pick(at); },
    rested: away,
    covers,
    tip,
    still: () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    scrolls: () => { const m = main(); return Boolean(m) && m.scrollHeight > m.clientHeight + 4; },
    hint: () => { say("Hold \u2318 or Ctrl and scroll to zoom"); },
    failed: () => { say("The map outlines did not load. The table has the same sites.", true); },
  });
  document.addEventListener("pointerdown", (e) => { if (!el.menu.hidden && !e.target.closest(".options")) menu(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!el.menu.hidden) { menu(false); el.options.focus(); } else if (trail.length) act.back(); else if (s.at || s.product) act.close();
  });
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
  const items = core.marks(page, s), lit = items.filter((i) => !i.mark.dim);
  const table = s.map === "table";
  const told = page.answers[s.view];
  fill(el.answer, page.past && h("span", {class: "past-day"}, `As it stood on ${core.dateText(page.as_of)}`), told.lead);
  fill(el.more, told.more);
  controls();
  el.map.hidden = table; el.table.hidden = !table;
  el.map.classList.toggle("is-flat", s.map === "flat");
  if (table) renderTable(el.table, page, s, sort, act);
  else {
    const known = new Map([...page.sites.map((x) => [x.country_id, x.country]), ...page.countries.map((c) => [c.id, c.code])]);
    const code = s.at && s.at.kind === "country" ? s.at.code : null;
    map.show({ticker: page.ticker, page, view: s.view, mode: s.map, items, known, countries: core.countries(page, s, items),
      site: s.at && s.at.kind === "site" ? s.at.id : null, country: code && [...known].find((k) => k[1] === code)[0]});
    key(items, lit);
    note();
    el.empty.hidden = lit.length > 0 || !page.sites.length;
    if (!el.empty.hidden) empty();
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
  keepFocus(el.views, () => segment(el.views, core.VIEWS, s.view, (view) => { trail = []; change({view, at: s.at && s.at.kind === "group" ? null : s.at}); }));
  keepFocus(el.maps, () => segment(el.maps, core.MAPS, s.map, (id) => change({map: id})));
  const named = (p) => h("option", {value: p.key, selected: p.key === s.product}, p.revenue ? `${p.name}, ${core.money(p.revenue.value, p.revenue.unit)}` : p.name);
  const own = page.products.filter((p) => p.owner === page.ticker), rest = page.products.filter((p) => p.owner !== page.ticker);
  fill(el.product, h("option", {value: ""}, "All medicines"), own.map(named),
    rest.length > 0 && (own.length ? h("optgroup", {label: "Sold by others"}, rest.map(named)) : rest.map(named)));
  el.product.value = s.product;
  el.product.disabled = !page.products.length;
  el.product.parentNode.classList.toggle("is-on", Boolean(s.product));
  const n = core.filtersOn(s);
  fill(el.options, "Options", n > 0 && h("span", {class: "n"}, String(n)), icon("down"));
  el.options.classList.toggle("is-on", n > 0);
  el.options.disabled = !page.sites.length;
  el.reset.hidden = !n && !s.product;
  keepFocus(el.menu, options);
}
function options() {
  const offered = core.options(page);
  const pick = (kind, id) => {
    const have = s[kind] || [], next = have.includes(id) ? have.filter((x) => x !== id) : [...have, id];
    trail = [];
    change({[kind]: next.length ? next : null, at: null});
  };
  const part = (label, kind) => offered[kind].length > 0 && h("fieldset", null, h("legend", null, label), offered[kind].map((t) => {
    const on = Boolean(s[kind] && s[kind].includes(t.id));
    return h("label", {class: "tick"}, h("input", {type: "checkbox", checked: on, onchange: () => pick(kind, t.id)}), h("span", null, t.label), h("span", {class: "tick-n"}, String(t.n)));
  }));
  fill(el.menu, h("p", {class: "menu-note"}, "Nothing ticked shows everything."), h("div", {class: "menu-cols"},
    h("div", null, part("Site", "types"), part("Status", "statuses")),
    h("div", null, part("What is done there", "steps"),
      h("fieldset", null, h("legend", null, "Evidence"), h("label", {class: "tick"},
        h("input", {type: "checkbox", checked: s.sure, onchange: () => { trail = []; change({sure: !s.sure, at: null}); }}), h("span", null, "Rated A or B only"), h("span", {class: "tick-n"}, String(offered.sure)))))));
  for (const box of el.menu.querySelectorAll("input")) box.checked = box.hasAttribute("checked");
}

/** What the marks mean, for the marks this view has drawn and no others. */
function key(items, lit) {
  const has = (test) => lit.some(({site, mark}) => test(mark, site));
  const line = (mark, text) => h("div", {class: "legend-row"}, h("span", {class: "legend-mark"}, mark), h("span", null, text));
  const swatch = (tone, text) => line(h("span", {class: "swatch", "data-tone": tone, "aria-hidden": "true"}), text);
  const drawn_ = (fillName) => h("svg", {class: "shape", width: 14, height: 14, viewBox: "-7 -7 14 14", "aria-hidden": "true"},
    h("path", {class: `mark-body is-${fillName}`, "data-tone": fillName === "cross" ? "muted" : "up", d: outline("circle", 5)}),
    fillName === "cross" && h("path", {class: "mark-cross", d: "M-2.5-2.5L2.5 2.5M2.5-2.5L-2.5 2.5"}));
  const rows = [];
  if (s.view === "plants") {
    const steps = has((m) => m.fill === "solid") ? core.scaleSteps(core.largest(page)) : [];
    if (steps.length) {
      const top = core.largest(page), sizes = steps.map((v) => core.radius(v, top)), high = 2 * Math.max(...sizes) + 2;
      rows.push(h("div", {class: "legend-size"}, h("span", null, "Sales of medicines made there"), h("div", {class: "legend-circles"},
        steps.map((v, i) => h("span", null, h("svg", {width: 2 * sizes[i] + 2, height: high, "aria-hidden": "true"},
          h("circle", {class: "size-ring", cx: sizes[i] + 1, cy: high - sizes[i] - 1, r: sizes[i]})), core.money(v, page.revenue.total ? page.revenue.total.unit : "USD"))))));
    }
    if (has((m) => m.tone === "up" && m.fill === "none")) rows.push(line(shapeMark("circle", "up", false), "Lined up, allowed or for trials"));
  } else if (s.view === "fda") {
    for (const k of ["OAI", "VAI", "NAI", "none"]) if (has((m) => m.glyph === core.FDA[k].glyph)) rows.push(line(chip(core.FDA[k], 14), core.FDA[k].label));
    for (const [k, b] of Object.entries(core.BADGES)) if (has((m) => m.badges.includes(k))) rows.push(line(h("span", {class: "badge-tag", "data-tone": b.tone}, b.letter), b.label));
    if (has((m) => m.r > 8)) rows.push(h("div", {class: "soft"}, "Larger marks, more sales"));
  } else if (s.view === "supply") {
    const rates = [...new Set(lit.map(({site}) => (page.tariff.countries[site.country] || {}).rate).filter((r) => r !== undefined))].sort((a, b) => a - b);
    if (rates.length) rows.push(h("div", null, "US tariff by country"));
    for (const r of rates) rows.push(swatch(core.rateTone(r), `${r}%`));
  } else {
    for (const [k, text] of [["none", "Announced"], ["half", "Being built"], ["solid", "Built, approved or open"], ["cross", "Closing or dropped"]]) if (has((m) => m.fill === k)) rows.push(line(drawn_(k), text));
    if (items.length > lit.length) rows.push(line(h("span", {class: "dot-key", "aria-hidden": "true"}), "No project on file"));
  }
  if (has((m) => m.ring)) rows.push(line(h("span", {class: "ring-key", "aria-hidden": "true"}), "Its only plant for a medicine"));
  const shapes = core.TYPES.filter((t) => has((m) => m.shape === t.shape));
  if (shapes.length > 1) rows.push(h("div", {class: "legend-shapes"}, shapes.map((t) => line(shapeMark(t.shape, "muted", false), t.label))));
  if (has((m) => m.rough)) rows.push(line(h("span", {class: "rough-key", "aria-hidden": "true"}), "Placed by town, not address"));
  if (s.view === "plants" && !s.product && page.countries.some((c) => c.kind === "operations")) rows.push(line(h("span", {class: "swatch is-hatched", "aria-hidden": "true"}), "Works here, address not given"));
  const open = keyOpen === null ? !under : keyOpen;
  const shown = `${lit.length === page.sites.length ? "" : `${lit.length} of `}${core.count(page.sites.length, "site")}`;
  fill(el.key, h("button", {class: "legend-head", type: "button", "aria-expanded": String(open), onclick: () => { keyOpen = !open; key(items, lit); }}, h("span", null, "Key"), h("span", {class: "soft"}, shown), icon("down")),
    open && h("div", {class: "legend-body"}, rows));
  el.key.hidden = !lit.length;
}

function note() {
  const deal = s.view === "supply" && page.tariff.status === "agreement";
  fill(el.note, deal && `The rates on the map are what would apply without ${page.name}'s agreement, which runs to ${core.dateText(page.tariff.until)}.`);
  el.note.hidden = !deal;
}
function empty() {
  const text = s.view === "capacity" && !s.product && !core.filtersOn(s) ? "No new or changing capacity is on file." : "No site fits these choices.";
  fill(el.empty, h("p", null, text), (core.filtersOn(s) > 0 || s.product) && h("button", {class: "btn", type: "button", onclick: reset}, "Clear"));
}

/** Sites the globe is hiding, as buttons that turn it to them. */
function away(hidden) {
  const most = 4, rest = hidden.slice(most).reduce((n, c) => n + c.n, 0);
  fill(el.away, hidden.length > 0 && h("span", {class: "soft"}, "Out of view"),
    hidden.slice(0, most).map((c) => h("button", {class: "tag", type: "button", onclick: () => map.fly({lon: c.lon, lat: c.lat})}, c.name, h("span", {class: "tag-n"}, String(c.n)))),
    rest > 0 && h("span", {class: "soft"}, `and ${core.count(rest, "more site")}`));
}

/** What lies over the map, as boxes a label must keep out of. */
function covers() {
  const to = el.map.getBoundingClientRect();
  return [el.key, el.note, el.zoom, el.credits, ...el.away.children].map((x) => x.getBoundingClientRect()).filter((b) => b.width)
    .map((b) => ({x: b.left - to.left - 2, y: b.top - to.top - 2, w: b.width + 4, h: b.height + 4}));
}

/** The note beside a mark: its figure first, then what the figure is. */
function tip(set, at, box) {
  if (!set) { el.tip.hidden = true; return; }
  const {site: x, mark} = set.lead, more = set.members.length - 1;
  const rule = page.tariff.countries[x.country], p = core.mainProject(x), r = x.revenue;
  const makes = core.made(page, x).filter((m) => m.counted).map((m) => m.name);
  const lines = {
    plants: [mark.figure && h("div", {class: "tip-figure"}, mark.figure),
      makes.length ? `${makes.slice(0, 3).join(", ")}${makes.length > 3 ? ` and ${makes.length - 3} more` : ""}` : null,
      r.only > 0 && `${core.alone(page, x)} for ${core.money(r.only, r.unit)} of it`],
    fda: [x.fda && h("div", {class: "tip-state"}, chip(core.FDA[x.fda.state] || core.FDA.none), (core.FDA[x.fda.state] || core.FDA.none).label), x.fda && x.fda.ended && core.dateText(x.fda.ended),
      mark.badges.map((b) => h("div", {class: "tip-state"}, h("span", {class: "badge-tag", "data-tone": core.BADGES[b].tone}, core.BADGES[b].letter), core.BADGES[b].label))],
    supply: [rule && h("div", {class: "tip-figure"}, x.country === "US" ? "No tariff" : `${rule.rate}%`), rule && `on medicines made in ${x.country_name}`],
    capacity: [p && h("div", {class: "tip-figure"}, p.amount ? core.money(p.amount, p.currency) : p.status_text), p && p.name, p && p.due_text],
  }[s.view];
  fill(el.tip, h("div", {class: "tip-name"}, x.name), h("div", {class: "soft"}, x.place), lines.flat().filter(Boolean).map((t) => (typeof t === "string" ? h("div", null, t) : t)),
    more > 0 && h("div", {class: "soft tip-more"}, `${core.count(more, "more site")} under this mark. Click to separate them.`));
  el.tip.hidden = false;
  const own = el.tip.getBoundingClientRect(), gap = 10;
  const under = at.y - own.height - gap < 4;
  el.tip.style.left = `${Math.round(Math.max(6, Math.min(box.w - own.width - 6, at.x - own.width / 2)))}px`;
  el.tip.style.top = `${Math.round(under ? at.y + at.r + gap : at.y - own.height - gap)}px`;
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
