/**
 * shell.js: the frame. It speaks Streamlit's component protocol, holds what the reader has
 * chosen, and lays the page out: the views across the top as answers, what stands out and the
 * peers on the left, the map in the middle, the detail on the right, and time along the foot, or
 * a medicine's steps where the view is its supply chain.
 *
 * Every choice is worked out here from the payload that came with the page, so a click never
 * waits for the server. The page hears two things only: open a company, or open a tab on a
 * medicine.
 */

import * as chain from "./chain.js";
import {leftPanels, renderSteps, trim} from "./chain_view.js";
import * as core from "./core.js";
import {digest} from "./digest.js";
import {h, fill, icon} from "./dom.js";
import {mountMap} from "./globe.js";
import {legend} from "./legend.js";
import {notes} from "./notes.js";
import {fit, level, renderRight} from "./panels.js";
import {renderPeers} from "./peers.js";
import {read} from "./pieces.js";
import {renderReads} from "./reads.js";
import {moments, renderStrip} from "./strip.js";
import {renderTable} from "./table.js";
import {brief, renderTiles} from "./tiles.js";
import {tipOf} from "./tip.js";
import * as trials from "./trials.js";
import * as views from "./views.js";

const LEAST_H = 560,
  GAP = 16,
  FALLBACK_H = 760,
  HINT_MS = 1800;
const stacked = window.matchMedia("(max-width: 860px)"); // as in styles.css: the panels go under the map
const el = {};
let args = {},
  page = null,
  s = core.start(),
  sort = null,
  trail = [],
  map = null;
let drawn = "",
  tall = 0,
  hint = 0,
  keyed = null, // the scene the key explains, and the size of the map it was drawn for
  keyRoom = 1,
  staged = ""; // the company, day and view the map last drew

// ---------------------------------------------------------------------------------------------
// Streamlit
// ---------------------------------------------------------------------------------------------

const post = (type, more) => window.parent.postMessage({isStreamlitMessage: true, type, ...more}, "*");
let sent = 0;
const tell = (value) => {
  sent += 1;
  post("streamlit:setComponentValue", {dataType: "json", value: {...value, nonce: `${Date.now()}-${sent}`}});
};

function installTokens(tokens) {
  const root = document.documentElement;
  for (const [name, value] of Object.entries(tokens || {})) root.style.setProperty(`--${name}`, String(value));
  root.setAttribute("data-tokens", "1");
}
/** The page inlines the terminal's fonts; a frame has to be given its own copy. */
function copyFonts() {
  const into = document.getElementById("fonts");
  if (into.textContent) return;
  let faces = "";
  try {
    for (const sheet of window.parent.document.styleSheets) {
      let rules = null;
      try {
        rules = sheet.cssRules;
      } catch (e) {
        continue;
      }
      for (const rule of rules || []) if (rule.type === CSSRule.FONT_FACE_RULE) faces += `${rule.cssText}\n`;
    }
  } catch (e) {
    return;
  }
  into.textContent = faces;
  if (faces && document.fonts)
    document.fonts.ready.then(() => {
      if (!page) return;
      map.repaint();
      settle();
    });
}
/** What scrolls the page this frame is in: Streamlit's own pane, or the page itself. */
const main = () => {
  try {
    const d = window.parent.document;
    return d.querySelector('[data-testid="stMain"]') || d.scrollingElement;
  } catch (e) {
    return null;
  }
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
  } catch (e) {
    /* another origin: keep the fallback */
  }
  if (stacked.matches) height = document.getElementById("app").offsetHeight + GAP;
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
    window.addEventListener("pagehide", () => {
      try {
        above.removeEventListener("resize", again);
      } catch (e) {
        /* gone */
      }
    });
  } catch (e) {
    /* another origin */
  }
  let last = 0;
  window.addEventListener("resize", () => {
    cancelAnimationFrame(last);
    last = requestAnimationFrame(() => {
      if (page) settle();
      fitFrame();
    });
  });
}

// ---------------------------------------------------------------------------------------------
// What the reader has chosen, kept for the visit
// ---------------------------------------------------------------------------------------------

const slot = () => `er.footprint.v2.${page.ticker}`;
function save() {
  try {
    window.sessionStorage.setItem(slot(), JSON.stringify(s));
  } catch (e) {
    /* blocked */
  }
}
function load() {
  try {
    return views.restore(JSON.parse(window.sessionStorage.getItem(slot())), page);
  } catch (e) {
    return core.start(page);
  }
}
function change(next) {
  s = {...s, ...next};
  save();
  render();
}
/** What is open, for Back to return to. */
const leave = () => {
  if (s.at || s.product || !core.ofSites(s.view))
    trail.push({view: s.view, at: s.at, product: s.product, measure: s.measure});
};
/** Clear what stands in the way of a place: an option that hides it, or the other medicine. */
const cleared = () => ({...core.cleared(s), plants: s.plants, all: s.all, measure: s.measure});
const onMap = () => s.map !== "table";
/** In a narrow window the panels are under the map, so what has just opened is brought up. */
const bring = () => {
  if (stacked.matches && s.at) el.right.scrollIntoView({block: "start"});
};
const drawnNow = (id) => core.marks(page, s).some((i) => i.site.id === id && !i.mark.dim);

const act = {
  /** Read a place. From a panel the map turns to it, and Back returns to what was open. */
  pick(at, turn) {
    if (turn) leave();
    else trail = [];
    if (at && at.kind === "site" && core.ofSites(s.view) && onMap() && !drawnNow(at.id)) {
      s = {...s, types: null, steps: null, statuses: null, sure: false, product: ""};
      if (!drawnNow(at.id))
        s = {...s, view: core.siteOf(page, at.id).group || !page.views.includes("people") ? "plants" : "people"};
    }
    change({at});
    const x = at && at.kind === "site" ? core.siteOf(page, at.id) : null,
      wide = at && ["country", "region"].includes(at.kind);
    if (onMap() && at && ["clinic", "state"].includes(at.kind) && (turn || at.kind === "state")) {
      const near = chain.frame(page, s, map.where());
      if (near) map.fly(near);
    }
    const to = x || (wide ? views.middleOf(page, s, at, map.where()) : null);
    if (to && turn && onMap()) map.see(to);
    el.said.textContent = x ? `Opened: ${x.name}` : "";
    bring();
  },
  /** Read a trial, on the view that draws them, with most of its sites in sight. */
  trial(id, turn = true) {
    if (turn) leave();
    else trail = [];
    const row = trials.trialOf(page, id),
      at = {kind: "trial", id};
    if (!trials.kept(page, s).includes(row)) s = {...cleared(), all: s.all || !row.late};
    change({view: "trials", product: s.product === row.medicine ? s.product : "", at});
    if (onMap()) map.frameUp();
    el.said.textContent = `Opened: ${trials.called(row)}`;
    bring();
  },
  /** A step of the chain, or a state among its centres: a second click lets it go. */
  step(id) {
    trail = [];
    change({at: chain.picked(s) === id ? null : {kind: "step", id}});
    bring();
  },
  state(code) {
    if (!s.at || s.at.kind !== "state" || s.at.code !== code) return act.pick({kind: "state", code});
    trail = [];
    change({at: null});
    if (onMap()) map.home();
  },
  back() {
    change(trail.pop() || {at: null});
  },
  hasTrail: () => trail.length > 0,
  /** Shut what is open: a place first, and the medicine once no place is open. */
  close() {
    const far = s.at && ["clinic", "state"].includes(s.at.kind);
    trail = [];
    change(s.at ? {at: null} : {product: ""});
    if (far && onMap()) map.home();
  },
  product(key, turn) {
    if (turn) leave();
    else trail = [];
    const view = core.ofSites(s.view) || ["trials", "chain"].includes(s.view) ? s.view : "plants";
    change({view, product: key, at: null});
    if (!key || !onMap()) return;
    if (view === "trials") map.frameUp();
    else map.home();
  },
  /** Shade the countries by another total. A country being read stays, with what else it has. */
  measure(key) {
    trail = [];
    change({measure: key, at: s.at && s.at.kind === "country" ? s.at : null});
  },
  /** A medicine's whole way, from its card on another view. */
  chain(key) {
    leave();
    sort = null;
    change({view: "chain", product: key, at: null});
  },
  sort(by) {
    sort = by;
    render();
  },
  show: (id) => change({map: id}),
  opens: (ticker) => ticker !== page.ticker && (args.openable || []).includes(ticker),
  open: (ticker) => tell({action: "open", ticker}),
  goto: (tab, asset) => tell({action: "goto", ticker: page.ticker, tab, asset}),
};
const turn = (view) => {
  trail = [];
  sort = null;
  change(views.turnTo(page, s, view));
};
/** From the list of what stands out: the view that shows it, and the place where there is one. */
function go(to) {
  trail = [];
  sort = null;
  s = {...views.turnTo(page, s, page.views.includes(to.view) ? to.view : s.view), at: null, product: to.product || ""};
  if (to.at) {
    act.pick(to.at);
    if (onMap()) map.see(core.siteOf(page, to.at.id));
  } else {
    change({});
    if (onMap()) map.home();
  }
}
const reset = () => {
  trail = [];
  change(cleared());
};

// ---------------------------------------------------------------------------------------------
// Building the frame, once
// ---------------------------------------------------------------------------------------------

const titled = (cls, name, note, ...kids) =>
  h("section", {class: `p ${cls}`}, h("h2", null, h("span", null, name), note && h("small", null, note)), kids);

function build() {
  const seg = (label) => h("div", {class: "sw", role: "group", "aria-label": label});
  const zoom = (name, label, does) =>
    h("button", {class: "icon-btn", type: "button", "aria-label": label, title: label, onclick: does}, icon(name));
  el.tiles = h("nav", {class: "tiles", "aria-label": "Views"});
  el.reads = h("div", {class: "reads"});
  el.peers = h("div", {class: "peers"});
  el.gaps = h("div", {class: "gaplist"});
  el.peerHead = h("h2", null);
  el.maps = seg("Show as");
  el.stages = seg("Which trials");
  el.measures = seg("Shade countries by");
  el.product = h("select", {"aria-label": "Medicine", onchange: (e) => act.product(e.target.value)});
  el.pick = h("span", {class: "pick2"}, el.product, icon("down"));
  el.menu = h("div", {class: "menu", id: "filters", hidden: true});
  el.filter = h("button", {
    class: "sieve",
    type: "button",
    title: "Filters",
    "aria-label": "Filters",
    "aria-expanded": "false",
    "aria-controls": "filters",
    onclick: () => menu(el.menu.hidden),
  });
  el.sieve = h("div", {class: "options"}, el.filter, el.menu);
  el.title = h("h2", null);
  el.lead = h("p", {class: "lead", "aria-live": "polite"});
  el.map = h("div", {
    class: "map",
    tabindex: 0,
    role: "region",
    "aria-label": "Map. Arrow keys turn it, plus and minus zoom, nought goes back to the start.",
  });
  el.away = h("div", {class: "away"});
  el.empty = h("div", {class: "empty", hidden: true});
  el.hint = h("div", {class: "hint", role: "status"});
  el.tip = h("div", {class: "tip", hidden: true, "aria-hidden": "true"});
  el.zoom = h(
    "div",
    {class: "zoom"},
    zoom("plus", "Zoom in", () => map.zoom(1.8)),
    zoom("minus", "Zoom out", () => map.zoom(1 / 1.8)),
    zoom("home", "Back to the start", () => map.home()),
  );
  el.credits = h("p", {class: "credits"});
  el.map.append(el.away, el.hint, el.tip, el.zoom, el.credits);
  el.table = h("div", {class: "table", tabindex: 0, role: "region", "aria-label": "Table"});
  el.key = h("div", {class: "keyline"});
  el.asks = h("div", {class: "asks"});
  el.right = h("div", {class: "right", tabindex: -1, "aria-label": "Detail"});
  el.strip = h("div", {class: "tl"});
  el.side = h("div", {class: "left is-chain"});
  el.steps = h("ol", {class: "sc-steps"});
  el.said = h("div", {class: "said", "aria-live": "polite"});
  const tools = h("div", {class: "maptools"}, el.pick, el.sieve, el.stages, el.measures, el.maps);
  el.main = h(
    "main",
    {class: "grid"},
    h(
      "div",
      {class: "left"},
      titled("is-stand", "What stands out", "worst first", el.reads),
      h("section", {class: "p is-peers"}, el.peerHead, el.peers),
      titled("is-gaps", "Not known", null, el.gaps),
    ),
    h(
      "section",
      {class: "p is-map"},
      h("div", {class: "maphead"}, el.title, tools),
      el.lead,
      h("div", {class: "stage"}, el.map, el.table, el.empty, el.asks),
      el.key,
    ),
    el.right,
    titled("is-strip", "Changed and due", null, el.strip),
    el.side,
    titled("is-steps-strip", "Step by step", "click one to see it on the map", el.steps),
  );
  document.getElementById("app").append(el.tiles, el.main, el.said);
  // Under the map the panels are as tall as what they hold, and so is the frame.
  new ResizeObserver(() => {
    if (stacked.matches) fitFrame();
  }).observe(document.getElementById("app"));
  map = mountMap(el.map, {
    pick: (at) => {
      if (at || s.at) act.pick(at);
    },
    rested: (hidden) => {
      away(hidden);
      if (keyed && Math.abs(map.room() - keyRoom) > 0.02) key(keyed);
    },
    covers,
    tip,
    still: () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    scrolls: () => {
      const m = main();
      return Boolean(m) && m.scrollHeight > m.clientHeight + 4;
    },
    hint: () => say("Hold \u2318 or Ctrl and scroll to zoom"),
    failed: () => say("The map outlines did not load. The table has the same facts.", true),
  });
  document.addEventListener("pointerdown", (e) => {
    if (!el.menu.hidden && !e.target.closest(".options")) menu(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector(":popover-open")) return;
    if (!el.menu.hidden) {
      menu(false);
      el.filter.focus();
    } else if (trail.length) act.back();
    else if (s.at || s.product) act.close();
  });
}

/** Whose lines and towns the map draws. Whose registers its facts come from is in the notes. */
function credits() {
  const to = h("a", {href: "https://www.geonames.org", target: "_blank", rel: "noopener noreferrer"}, "GeoNames");
  to.title = "Towns and postcodes, under CC BY 4.0";
  fill(el.credits, "Natural Earth, US Census, ", to, " CC BY 4.0");
}
function menu(open) {
  el.menu.hidden = !open;
  el.filter.setAttribute("aria-expanded", String(open));
}
function say(text, stays) {
  el.hint.textContent = text;
  el.hint.classList.add("is-on");
  clearTimeout(hint);
  if (!stays) hint = setTimeout(() => el.hint.classList.remove("is-on"), HINT_MS);
}

// ---------------------------------------------------------------------------------------------
// Drawing what was chosen
// ---------------------------------------------------------------------------------------------

const HEADS = {
  plants: "Where its medicines are made",
  chain: "Supply chain",
  fda: "What FDA found at each plant",
  supply: "US tariff, plant by plant",
  capacity: "What is being built",
  china: "What sits in China",
  trials: "Where its trials run",
  people: "Where it sells and employs",
};
function heading() {
  const p = s.product && core.productOf(page, s.product),
    lone = core.lone(page);
  const whole = s.view === "chain" ? chain.medicineOf(page, s).name : "";
  // One sold under several names goes by the first where they are many.
  if (whole) return `${whole.length > 30 ? whole.split(" / ")[0] : whole}\u2019s supply chain`;
  if (p && core.ofSites(s.view)) return `How ${p.name} is made`;
  return s.view === "plants" && lone ? `Where ${lone.name} is made` : HEADS[s.view];
}
/** The view's answer in a sentence, or the picked medicine's. */
function answer() {
  if (s.view === "chain") return {lead: chain.medicineOf(page, s).say, more: ""};
  const m = s.product && core.ofSites(s.view) && digest(page).medicine(s.product);
  if (!m) return page.answers[s.view];
  const [ingredient, dose] = [m.ingredient.length, m.dose.length];
  // Plants that each make some of a medicine's several ingredients are not plants for the one.
  const what = m.by.some((x) => x.job !== x.step) ? "its ingredients" : "the ingredient";
  const said = ingredient
    ? `${core.count(ingredient, "plant")} for ${what} and ${dose || "none"} for the finished dose`
    : `${core.count(dose, "plant")} for the finished dose and none for the ingredient`;
  return {lead: ingredient + dose ? `On file: ${said}.` : "No source read names a plant for it.", more: ""};
}
const LINES = 2; // of the answer: the second sentence stands where both fit in them

function lead() {
  const {lead: first, more} = answer(),
    rest = more && h("span", {class: "soft"}, ` ${more}`);
  const day = page.past && h("span", {class: "past-day"}, `As it stood on ${core.dateText(page.as_of)}`);
  fill(el.lead, day, first, rest);
  const tooTall = () =>
    el.lead.getBoundingClientRect().height > (LINES + 0.6) * parseFloat(getComputedStyle(el.lead).lineHeight);
  if (rest && tooTall()) rest.remove();
}

function render() {
  const scene = views.scene(page, s),
    table = !onMap(),
    way = s.view === "chain";
  Object.assign(el.main.dataset, {map: s.map, view: s.view});
  el.main.classList.toggle("has-pick", Boolean(s.at || (s.product && !way)));
  const {past, next} = moments(page);
  el.main.classList.toggle("is-undated", past.length + next.length === 0); // the time line says so in one line
  const left = way ? leftPanels(page, s, act) : [];
  el.main.classList.toggle("is-bare", way && !left.length); // one medicine with no sales: the map takes the left column too
  keepFocus(el.tiles, () => renderTiles(el.tiles, page, s, turn));
  keepFocus(el.reads, () => renderReads(el.reads, page, s, go));
  const {n, kind = ""} = page.peers || {};
  fill(
    el.peerHead,
    h("span", null, `Against ${n} ${kind.replace(/^(cell and gene) companies$/, "in $1")}`),
    h("small", null, "each dot a company"),
  );
  el.main.classList.toggle("no-peers", !renderPeers(el.peers, page, turn));
  fill(
    el.gaps,
    page.gaps.map((text) => h("p", {class: "gap", title: text}, text)),
  );
  controls();
  lead();
  el.map.hidden = table;
  el.table.hidden = !table;
  if (table) renderTable(el.table, page, s, sort, act);
  else {
    const m = s.view === "people" ? core.measureOf(page, s) : null,
      stage = [page.ticker, page.as_of, s.view, m && m.key].join(" "),
      site = s.at && s.at.kind === "site" ? s.at.id : null;
    if (stage !== staged) away([]); // what the last view hid says nothing while the globe turns to this one
    staged = stage;
    map.show({...scene, stage, ticker: page.ticker, page, view: s.view, mode: s.map, site});
  }
  key(scene);
  empty(scene);
  const inside = el.right.contains(document.activeElement);
  renderRight(el.right, page, s, act);
  if (inside) (el.right.querySelector("h1") || el.right).focus({preventScroll: true});
  if (way) {
    fill(el.side, left);
    keepFocus(el.steps, () => renderSteps(el.steps, page, s, act));
  }
  settle();
}
/** Fit every part to its room, which a new window or new type changes. */
function settle() {
  el.map.style.setProperty("--asks", `${el.asks.offsetWidth}px`);
  brief(el.tiles);
  fit(el.right);
  if (s.view === "chain") {
    fit(el.side);
    trim(el.steps);
  } else {
    renderStrip(el.strip, page, act);
    squeeze();
  }
}
/** Drop the last of what stands out where the column has no room for all of it. */
function squeeze() {
  const side = el.reads.closest(".left"),
    stand = el.reads.parentElement;
  for (const p of side.children) {
    for (const k of ["max-height", "min-height"]) p.style.removeProperty(k);
    p.style.flex = "";
    delete p.dataset.flex;
  }
  for (const host of [el.reads, el.peers]) {
    const kids = [...host.children];
    for (const k of kids) k.hidden = false;
    if (stacked.matches) continue;
    const order = kids
      .map((k, i) => [k, k.dataset.weight ? Number(k.dataset.weight) : -i])
      .sort((a, b) => a[1] - b[1])
      .map(([k]) => k);
    for (let i = 0; i < order.length - 1 && host.scrollHeight > host.clientHeight + 1; i += 1) order[i].hidden = true;
  }
  // Room left over goes to what the record does not say, unless the right side already says it.
  const told = el.right.querySelector('[data-key="gaps"]'),
    box = el.gaps.parentElement,
    list = [...el.gaps.children];
  for (const k of list) k.hidden = false;
  el.main.classList.toggle("has-gaps", list.length > 0 && !told);
  if (stacked.matches) return;
  if (!list.length || told || s.map !== "globe") {
    el.main.classList.remove("has-gaps");
    if (s.map === "globe") {
      stand.style.flex = "0 1 auto";
      level(side);
    }
    return;
  }
  for (let i = list.length - 1; i > 0 && el.gaps.scrollHeight > el.gaps.clientHeight + 1; i -= 1) list[i].hidden = true;
  if (box.clientHeight < 58 || el.gaps.scrollHeight > el.gaps.clientHeight + 1) {
    el.main.classList.remove("has-gaps");
    stand.style.flex = "0 1 auto";
    level(side, 90);
  }
}

function segment(host, table, chosen, pick) {
  const button = (t) =>
    h(
      "button",
      {type: "button", "aria-pressed": String(t.id === chosen), title: t.asks, onclick: () => pick(t.id)},
      t.label,
    );
  keepFocus(host, () => fill(host, table.map(button)));
}
function keepFocus(host, draw) {
  const at = [...host.querySelectorAll("button, input")].indexOf(document.activeElement);
  draw();
  if (at < 0) return;
  const to = host.querySelectorAll("button, input")[at];
  if (to) to.focus({preventScroll: true});
}
function controls() {
  const way = s.view === "chain";
  fill(el.title, h("span", null, heading()));
  segment(el.maps, core.MAPS, s.map, (id) => change({map: id}));
  const of = views.medicines(page, s),
    some = of.reduce((n, g) => n + g.of.length, 0);
  const named = (m) => h("option", {value: m.key}, m.text);
  fill(
    el.product,
    !way && h("option", {value: ""}, "All medicines"),
    of.map((g) => (g.label ? h("optgroup", {label: g.label}, g.of.map(named)) : g.of.map(named))),
  );
  el.product.value = way ? chain.medicineOf(page, s).key : s.product;
  el.pick.hidden = s.view === "china" || s.view === "people" || some < (way ? 2 : 1);
  el.pick.classList.toggle("is-on", Boolean(s.product) && !way);
  el.stages.hidden = !(s.view === "trials" && trials.mixed(page));
  const stages = [
    {id: "late", label: "Late stage", asks: "Phase 3 and Phase 2/3"},
    {id: "all", label: "All", asks: "Every active trial"},
  ];
  if (!el.stages.hidden)
    segment(el.stages, stages, s.all ? "all" : "late", (id) => {
      trail = [];
      change({all: id === "all", phases: null, states: null, rests: null, at: null});
    });
  const by = s.view === "people" ? page.people.measures : [];
  el.measures.hidden = by.length < 2;
  if (!el.measures.hidden)
    segment(
      el.measures,
      by.map((m) => ({id: m.key, label: m.label})),
      core.measureOf(page, s).key,
      act.measure,
    );
  const n = core.filtersOn(s),
    none = !(s.view === "trials" ? page.trials.rows : page.sites).length;
  el.sieve.hidden = none || way || s.view === "china" || s.view === "people";
  if (el.sieve.hidden) menu(false);
  fill(el.filter, icon("filter"), n > 0 && h("span", {class: "n"}, String(n)));
  el.filter.classList.toggle("is-on", n > 0);
  if (!el.sieve.hidden) keepFocus(el.menu, () => (s.view === "trials" ? trialOptions : options)(n));
}
/** Tick one value of an option, or untick it. */
function tick(kind, id) {
  const have = s[kind] || [],
    next = have.includes(id) ? have.filter((x) => x !== id) : [...have, id];
  trail = [];
  change({[kind]: next.length ? next : null, at: null});
}
const box = (label, on, does, n) =>
  h(
    "label",
    {class: "tick"},
    h("input", {type: "checkbox", checked: on, onchange: does}),
    h("span", null, label),
    n !== undefined && h("span", {class: "tick-n"}, String(n)),
  );
const group = (label, ...kids) => h("fieldset", null, h("legend", null, label), kids);
const ticks = (label, kind, offered) =>
  offered.length > 0 &&
  group(
    label,
    offered.map((x) => box(x.label, Boolean(s[kind] && s[kind].includes(x.id)), () => tick(kind, x.id), x.n)),
  );
const NOTHING = {
  types: null,
  steps: null,
  statuses: null,
  sure: false,
  phases: null,
  states: null,
  rests: null,
  at: null,
};
/** The filters in two columns, with a way to clear them once one is on. */
function offer(n, left, right) {
  const clear = () => {
    trail = [];
    change(NOTHING);
  };
  fill(
    el.menu,
    h(
      "p",
      {class: "menu-note"},
      "Nothing ticked shows everything.",
      n > 0 && h("button", {class: "link", type: "button", onclick: clear}, "Clear"),
    ),
    h("div", {class: "menu-cols"}, h("div", null, left), h("div", null, right)),
  );
  // A box is ticked by its property and not its attribute, which only says how it started.
  for (const x of el.menu.querySelectorAll("input")) x.checked = x.hasAttribute("checked");
}
function trialOptions(n) {
  const offered = trials.options(page, s),
    plants = page.sites.some((x) => x.group);
  offer(
    n,
    [ticks("Phase", "phases", offered.phases), ticks("Status", "states", offered.states)],
    [
      ticks("Where its sites are", "rests", offered.rests),
      plants &&
        group(
          "On the map",
          box("Plants as well", core.plantsOn(page, s), () => change({plants: !core.plantsOn(page, s)})),
        ),
    ],
  );
}
function options(n) {
  const offered = core.options(page, s.view),
    sure = () => {
      trail = [];
      change({sure: !s.sure, at: null});
    };
  offer(
    n,
    [ticks("Site", "types", offered.types), ticks("Status", "statuses", offered.statuses)],
    [
      ticks("What is done there", "steps", offered.steps),
      group("Evidence", box("Rated A or B only", s.sure, sure, offered.sure)),
    ],
  );
}

/** What the marks mean, under the map. */
function key(scene) {
  keyed = scene;
  keyRoom = onMap() ? map.room() : 1;
  fill(el.key, onMap() && legend(page, s, scene, keyRoom));
}
/** Why the map or the table has nothing to show, where that is so. */
function empty(scene) {
  const chosen = core.filtersOn(s) > 0 || Boolean(s.product),
    without = (n) => (onMap() ? !n : !el.table.querySelector("tbody tr")),
    none = without(scene.items.filter((i) => !i.mark.dim).length);
  const text =
    {
      chain: () => without(scene.items.length + scene.dots.length) && "No place is on file for this medicine.",
      trials: () =>
        without(scene.points.length) &&
        (chosen
          ? "No trial fits these choices."
          : page.trials.rows.length
            ? "No trial here lists a site yet."
            : page.trials.note || "No active trial is on file."),
      capacity: () => none && (chosen ? "No site fits these choices." : "No new or changing capacity is on file."),
      china: () => none && !onMap() && "No site in mainland China is on file.",
      people: () => false,
    }[s.view] || (() => none && (chosen ? "No site fits these choices." : "No plant is on file."));
  const says = text(),
    clear = says && chosen && s.view !== "chain";
  fill(
    el.empty,
    says && h("p", null, says),
    clear && h("button", {class: "btn", type: "button", onclick: reset}, "Clear"),
  );
  el.empty.hidden = !says;
}

/** What the globe is hiding, as buttons that turn it to them: three at most, and no more than one line holds. */
function away(hidden) {
  const tag = (c) =>
    h(
      "button",
      {class: "tag", type: "button", onclick: () => map.fly({lon: c.lon, lat: c.lat})},
      c.name,
      h("span", {class: "tag-n"}, c.figure || c.n.toLocaleString("en-GB")),
    );
  const draw = (most) => {
    const left = hidden.length - most;
    fill(
      el.away,
      hidden.length > 0 && h("span", {class: "soft"}, "Out of view"),
      hidden.slice(0, most).map(tag),
      left > 0 && h("span", {class: "soft"}, `+${left}`),
    );
  };
  const wraps = () => {
    const {firstElementChild: first, lastElementChild: last} = el.away;
    return first && last.offsetTop >= first.offsetTop + first.offsetHeight;
  };
  let most = Math.min(3, hidden.length);
  draw(most);
  while (most > 1 && wraps()) draw(--most);
}

/** What lies over the map, as boxes a label must keep out of. */
function covers() {
  const to = el.map.getBoundingClientRect();
  return [el.zoom, el.credits, ...el.asks.querySelectorAll(".ask"), ...el.away.children]
    .map((x) => x.getBoundingClientRect())
    .filter((b) => b.width)
    .map((b) => ({x: b.left - to.left - 2, y: b.top - to.top - 2, w: b.width + 4, h: b.height + 4}));
}

/** The note beside a mark, above it where there is room. */
function tip(set, at, room) {
  const says = set && tipOf(page, s, set);
  if (!says) {
    el.tip.hidden = true;
    return;
  }
  fill(el.tip, says);
  el.tip.hidden = false;
  const own = el.tip.getBoundingClientRect(),
    gap = 10,
    below = at.y - own.height - gap < 4;
  el.tip.style.left = `${Math.round(Math.max(6, Math.min(room.w - own.width - 6, at.x - own.width / 2)))}px`;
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
  if (!page || page.ticker !== args.page.ticker) {
    trail = [];
    sort = null;
  }
  drawn = args.digest;
  page = args.page;
  read(page);
  fill(el.asks, notes(page));
  credits();
  s = load();
  render();
});
watchWindow();
post("streamlit:componentReady", {apiVersion: 1});
