// The board's clicks, its moving and sizing, and what is drawn again when new data arrives.

import {$, $$, E, rem, tip, tips} from "./kit.js";
import * as P from "./panels.js";
import * as O from "./opportunities.js";
import * as Ask from "./ask.js";
import {READY} from "./boards.js";
import {panel, leaves, fresh, bare, shape, put, remove, move, swap, carry} from "./tree.js";
import {send, start, stacked} from "./frame.js";

const DRAW = {...O.PANELS, ...P.PANELS};
const END = {cases: O.casesEnd, price: P.priceEnd, news: P.newsEnd, trend: P.trendEnd, compare: P.compareEnd};
// Drawn from the reads that cover every company, so they need no payload of their own.
const SHARED = new Set(["funnel", "cases", "moves", "waiting", "record", "check", "compare", "peers", "ask"]);
const MORE = new Set(["cases", "moves", "waiting", "news", "next", "owners", "impact", "like", "days", "filings", "buyouts"]);
const TALL = {price: 380, impact: 520, peers: 520, ask: 150, next: 300, funnel: 400, cases: 520};

const board = $("#board"), bar = $("#bar");
let D = {}, A = {}, REG = {}, data = {}, busy = false, waiting = null, late = false;

/* What the reader has open, kept for the browser session: Streamlit may drop the frame when
   another tab is drawn. */
const KEY = "trading-board";
const held = (() => { try { return JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })();
const S = {co: null, board: "Opportunities", stage: null, tree: null, big: null, peers: {}, touched: false, ...held};
if (S.tree) S.tree = fresh(S.tree);
S.big = null;
const store = () => {
  const {co, board, stage, peers, touched, tree} = S;
  try { sessionStorage.setItem(KEY, JSON.stringify({co, board, stage, peers, touched, tree: tree && bare(tree)})); } catch (e) { /* not kept */ }
};
const talk = {turns: [], waiting: "", id: 0, open: false, draft: "", ready: false, known: false};
const kept = {};                          // boards saved here and not yet confirmed by the page
const boards = () => Object.fromEntries(Object.entries({...data.boards, ...kept}).filter(([, tree]) => tree));

/* ------------------------------------------------------------------- what the page is told */
let acts = [], number = 0, open = false;
function tell() {
  if (!open) return;
  const all = new Set(), price = new Set();
  leaves(S.tree).forEach((n) => { if (n.c && n.c !== S.co && !SHARED.has(n.p)) (n.p === "price" ? price : all).add(n.c); });
  send({open, need: {all: [...all], price: [...price].filter((t) => !all.has(t))},
    showing: leaves(S.tree).map((n) => ({p: n.p, c: n.c || S.co})), acts});
}
function act(what) {
  number = Math.max(Date.now(), number + 1);
  acts = [...acts.filter((a) => a.id > (data.done || 0)), {id: number, ...what}].slice(-8);
  tell();
  return number;
}
/* What is late is asked for again, less and less often. */
const WAITS = [4, 6, 10, 20, 30, 60, 60, 120];
let tries = 0, retry;
function askAgain() {
  clearTimeout(retry);
  if (!open || !late || tries >= WAITS.length) return;
  retry = setTimeout(() => act({again: 1}), 1000 * WAITS[tries++]);
}

/* ------------------------------------------------------------------------------- drawing */
const co = (n) => n.c || S.co;
const say = (words) => {
  const e = $("#say");
  e.textContent = words;
  e.hidden = false;
  clearTimeout(say.t);
  say.t = setTimeout(() => { e.hidden = true; }, 3200);
};
const ICON = {
  big: '<svg viewBox="0 0 14 14"><path d="M8 2h4v4M6 12H2V8M12 2 8 6M2 12l4-4"/></svg>',
  small: '<svg viewBox="0 0 14 14"><path d="M12 6H8V2M2 8h4v4M8 6l4-4M6 8l-4 4"/></svg>',
  dots: '<svg viewBox="0 0 14 14"><circle cx="3" cy="7" r=".6"/><circle cx="7" cy="7" r=".6"/><circle cx="11" cy="7" r=".6"/></svg>',
};

function paint(el) {
  const n = el.node, t = co(n), f = $(".f", el), own = D[t], full = el.dataset.full === "1";
  if (!f.clientWidth) return;
  const d = own || {t, bm: A.opp.co[t]?.bm || "XBI", off: {}, next: []}, shared = SHARED.has(n.p);
  const off = d.off?.[n.p], wait = !shared && (!own || (n.p !== "price" && !own.whole));
  const top = f.scrollTop;
  f.className = "f";
  delete f.dataset.left;
  $(".e2", el).innerHTML = "";
  if (wait) f.innerHTML = '<p class="none">Loading.</p>';
  else if (off) f.innerHTML = `<p class="none">${off === "late" ? "Still being worked out. It fills in by itself." : "This did not load. It is being asked for again."}</p>`;
  else if (n.p === "ask") {
    Ask.draw(f, talk, S.co, question);
    $(".e2", el).innerHTML = Ask.end(talk);
  } else {
    try {
      DRAW[n.p](f, d, n.o, full, S, A);
      if (END[n.p]) $(".e2", el).innerHTML = END[n.p](n.o, d, A);
    } catch (e) {
      console.error(n.p, t, e);
      f.innerHTML = '<p class="none">This panel could not be drawn from what is on file.</p>';
    }
  }
  if (top) f.scrollTop = top;
  const more = $(".more", el);
  more.hidden = wait || !!off || full || !MORE.has(n.p) || f.dataset.left === "0";
}

function build(n) {
  if (n.p) return frame(n);
  const el = document.createElement("div");
  el.className = "spl " + (n.t === "c" ? "c" : "rr");
  n.k.forEach((k, i) => {
    if (i) {
      const v = document.createElement("div");
      v.className = "dv";
      v.tabIndex = 0;
      v.setAttribute("role", "separator");
      v.setAttribute("aria-orientation", n.t === "c" ? "horizontal" : "vertical");
      v.setAttribute("aria-label", "Resize panels");
      Object.assign(v, {n, i});
      el.append(v);
    }
    const child = build(k);
    child.style.flexGrow = n.w[i];
    el.append(child);
  });
  return el;
}
function frame(n, full) {
  const r = REG[n.p], el = document.createElement("section"), pin = n.c && n.c !== S.co ? n.c : "";
  el.className = "p " + n.p;
  el.node = n;
  if (full) el.dataset.full = 1;
  el.setAttribute("aria-label", `${r.n}${SHARED.has(n.p) ? "" : ", " + co(n)}`);
  el.style.setProperty("--sh", (TALL[n.p] || 330) + "px");
  el.innerHTML = `<div class="h">${pin && n.p === "price" ? `<h2 class="flag" data-tip="This panel stays on ${pin}">${pin}</h2>`
    : `<h2 data-tip="${E(r.s)}">${E(r.n)}</h2>${pin ? `<span class="pin" data-tip="This panel stays on ${pin}">${pin}</span>` : ""}`}
    <span class="end"><span class="e2"></span><button class="all more" hidden data-a="big">See all</button>
    <button class="ic" data-a="big" aria-label="${full ? "Back to the board" : "Enlarge " + E(r.n)}">${full ? ICON.small : ICON.big}</button>
    ${full ? "" : `<button class="ic" data-a="menu" aria-label="${E(r.n)} options" aria-haspopup="true">${ICON.dots}</button>`}</span></div><div class="f"></div>`;
  return el;
}
const watch = new ResizeObserver((entries) => {
  for (const {target} of entries) {
    const el = target.closest(".p");
    if (!el) continue;
    cancelAnimationFrame(el.raf);
    el.raf = requestAnimationFrame(() => el.isConnected && paint(el));
  }
});
function draw() {
  tip();
  watch.disconnect();
  board.replaceChildren(build(S.tree));
  const n = S.big && leaves(S.tree).find((x) => x.id === S.big);
  if (n) {
    const over = document.createElement("div");
    over.id = "big";
    over.append(frame(n, 1));
    board.append(over);
  } else S.big = null;
  $$(".p", board).forEach((el) => { paint(el); watch.observe($(".f", el)); });
}
const repaint = (which) => $$(".p", board).filter(which).forEach(paint);
S.redraw = () => { repaint((el) => ["compare", "peers"].includes(el.node.p)); store(); };

function head() {
  const own = Object.keys(boards()), d = D[S.co];
  bar.innerHTML = `<span class="sw" role="group" aria-label="Board">${[...Object.keys(READY), ...own].map((b) =>
    `<button data-b="${E(b)}" aria-pressed="${b === S.board}">${E(b)}</button>`).join("")}</span>
    <button class="bt" data-m="add">Add panel</button><button class="bt" data-m="save">Save board</button>
    ${own.includes(S.board) ? '<button class="bt" data-m="drop">Delete board</button>' : S.touched ? '<button class="bt" data-m="reset">Reset</button>' : ""}
    <span class="m s el note">${E([d?.status && !/^Live/.test(d.status) ? "Prices: " + d.status[0].toLowerCase() + d.status.slice(1) : "", "Research, not advice", data.line].filter(Boolean).join(". ").replace(/\.*$/, "."))}</span>`;
}

/* --------------------------------------------------------------------------- which board */
const ready = () => READY[S.board](D[S.co], {trust: !!A.opp.co[S.co]?.trust, peers: P.peersOf(A, S.co, S)});
/* The board as it comes, for the company as it stands: what was changed by hand is left. */
function settle() {
  const saved = boards()[S.board];
  if (!READY[S.board] && !saved) S.board = "Opportunities", S.touched = false, S.tree = null;
  if (S.touched && S.tree) return false;
  const next = saved ? fresh(saved) : ready();
  if (S.tree && shape(S.tree) === shape(next)) return false;
  S.tree = S.tree ? carry(S.tree, next) : next;
  return true;
}
function pick(name) {
  Object.assign(S, {board: name, touched: false, big: null, tree: null});
  settle();
  all();
}
function all() { head(); draw(); store(); tell(); }
let saving;
/* A change to a saved board is saved; a change to a ready-made one lasts until Reset. */
function keep() {
  S.touched = true;
  if (boards()[S.board]) {
    const name = S.board;
    kept[name] = bare(S.tree);
    clearTimeout(saving);
    saving = setTimeout(() => act({save: {name, tree: kept[name]}}), 1200);
  }
  head();
  store();
  tell();
}
// Where the reader is going: until the page is on that company, the board stays as it was
// rather than drawing the last company's panels for a moment.
let going = null;
function go(t) {
  Object.assign(S, {board: "Overview", touched: false, big: null, tree: null});
  if (t === S.co) { settle(); all(); return; }
  say(`Opening ${t}.`);
  S.tree = null;
  store();
  going = {t, held: null};
  setTimeout(() => { const g = going; going = null; if (g?.t === t && g.held) render(g.held); }, 8000);
  act({go: t});
}
function question(q) {
  Object.assign(talk, {waiting: q, open: true, draft: ""});
  talk.id = act({ask: q});
  repaint((el) => el.node.p === "ask");
}

/* -------------------------------------------------------------------------------- menus */
let menu;
const shut = () => { menu?.remove(); menu = null; };
function openMenu(at, html) {
  shut();
  menu = document.createElement("div");
  menu.className = "menu";
  menu.innerHTML = html;
  document.body.append(menu);
  const r = at.getBoundingClientRect();
  menu.style.left = Math.max(8, Math.min(r.left, innerWidth - menu.offsetWidth - 10)) + "px";
  menu.style.top = Math.max(4, Math.min(r.bottom + 5, innerHeight - menu.offsetHeight - 8)) + "px";
  $("button,input,select", menu)?.focus();
  return menu;
}
addEventListener("pointerdown", (e) => { if (menu && !e.target.closest(".menu")) setTimeout(shut); });
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (menu) shut();
  else if (S.big) { S.big = null; draw(); }
});

function addMenu(at) {
  if (leaves(S.tree).length >= data.most) return say(`A board holds ${data.most} panels. Remove one first.`);
  const groups = [...new Set(Object.values(REG).map((r) => r.g))];
  const m = openMenu(at, `<div class="cols">${groups.map((g) => `<div><h3>${E(g)}</h3>${Object.entries(REG).filter(([, r]) => r.g === g)
    .map(([k, r]) => `<button class="it" data-add="${k}">${E(r.n)}</button>`).join("")}</div>`).join("")}</div>`);
  m.onclick = (e) => {
    const k = e.target.closest("[data-add]")?.dataset.add;
    if (!k) return;
    shut();
    const into = $$(".spl .p,#board>.p", board).sort((a, b) => b.offsetWidth * b.offsetHeight - a.offsetWidth * a.offsetHeight)[0], n = panel(k);
    S.tree = into ? put(S.tree, into.node.id, n, into.offsetWidth > into.offsetHeight * 1.3 ? "r" : "b") : n;
    keep();
    draw();
    say(`${REG[k].n} added. Drag its heading to move it.`);
  };
}
function saveMenu(at) {
  const own = boards()[S.board];
  const m = openMenu(at, `<h3>${data.boardsProblem ? E(data.boardsProblem) : "Name this board"}</h3><form class="rw"><input maxlength="40" aria-label="Board name" value="${own ? E(S.board) : ""}"><button class="bt">Save</button></form>`);
  $("form", m).onsubmit = (e) => {
    e.preventDefault();
    const name = $("input", m).value.trim();
    if (!name || READY[name]) return say(name ? "That name belongs to a ready-made board." : "Give the board a name.");
    kept[name] = bare(S.tree);
    act({save: {name, tree: kept[name]}});
    Object.assign(S, {board: name, touched: false});
    shut();
    head();
    store();
    return say(`Saved as ${name}.`);
  };
}
bar.onclick = (e) => {
  const b = e.target.closest("[data-b]"), what = e.target.closest("[data-m]")?.dataset.m;
  if (b) pick(b.dataset.b);
  if (what === "add") addMenu(e.target);
  if (what === "save") saveMenu(e.target);
  if (what === "reset") pick(S.board);
  if (what === "drop") {
    const name = S.board, m = openMenu(e.target, `<h3>Delete ${E(name)}?</h3><button class="it" data-yes>Delete it</button><button class="it">Keep it</button>`);
    m.onclick = (q) => {
      if (!q.target.closest("button")) return;
      shut();
      if (!q.target.closest("[data-yes]")) return;
      clearTimeout(saving);
      kept[name] = null;
      act({remove: name});
      pick("Opportunities");
    };
  }
};

function panelMenu(at, n) {
  const list = leaves(S.tree), i = list.indexOf(n), known = Object.entries(A.opp.co).sort(([a], [b]) => (a < b ? -1 : 1));
  const m = openMenu(at, `${SHARED.has(n.p) ? "" : `<h3>Company</h3><select aria-label="Company"><option value="">Follow the top bar</option>${known.map(([t, c]) =>
    `<option value="${t}" ${n.c === t ? "selected" : ""}>${t}, ${E(c.n)}</option>`).join("")}</select>`}<h3>Place</h3>${i > 0 ? '<button class="it" data-w="-1">Move earlier</button>' : ""}${i < list.length - 1 ? '<button class="it" data-w="1">Move later</button>' : ""}${list.length > 1 ? '<button class="it" data-w="0">Remove</button>' : ""}`);
  const done = () => { shut(); keep(); draw(); };
  const pickCo = $("select", m);
  if (pickCo) pickCo.onchange = () => { n.c = pickCo.value || null; done(); };
  m.onclick = (e) => {
    const w = e.target.closest("[data-w]")?.dataset.w;
    if (w == null) return;
    if (w === "0") S.tree = remove(S.tree, n.id);
    else swap(n, list[i + +w]);
    done();
  };
}

board.addEventListener("keep", (e) => { if (e.target.closest("#big")) return; store(); });
board.addEventListener("click", (e) => {
  const el = e.target.closest(".p"), hit = (name) => e.target.closest(`[data-${name}]`)?.dataset[name];
  if (!el) return;
  const to = hit("go"), stage = hit("stage"), said = hit("talk"), option = e.target.closest("[data-o]"), a = hit("a");
  if (to) return go(to);
  if (stage != null) {
    S.stage = S.stage === +stage ? null : +stage;
    repaint((q) => ["funnel", "moves"].includes(q.node.p));
    return store();
  }
  if (said) {
    if (said === "clear") { Object.assign(talk, {turns: [], open: false}); act({clear: 1}); } else talk.open = said === "open";
    return repaint((q) => q.node.p === "ask");
  }
  if (option) {
    el.node.o[option.dataset.o] = option.dataset.v;
    paint(el);
    if (boards()[S.board]) keep();
    return store();
  }
  if (a === "big") { S.big = S.big ? null : el.node.id; draw(); }
  if (a === "menu") panelMenu(e.target.closest("button"), el.node);
});

/* ---------------------------------------------------------------------- moving and sizing */
function follow(moved, done) {
  busy = true;
  const up = () => {
    ["pointerup", "pointercancel"].forEach((k) => removeEventListener(k, up));
    removeEventListener("pointermove", moved);
    done();
    busy = false;
    if (waiting) { const args = waiting; waiting = null; render(args); }
  };
  addEventListener("pointermove", moved);
  ["pointerup", "pointercancel"].forEach((k) => addEventListener(k, up));
}
board.addEventListener("pointerdown", (e) => {
  if (e.button || stacked()) return;
  const dv = e.target.closest(".dv");
  if (dv) return drag(e, dv);
  const h = e.target.closest(".h");
  if (!h || S.big || e.target.closest("button,select,a")) return;
  const el = h.closest(".p"), x0 = e.clientX, y0 = e.clientY;
  let ghost, mark, at;
  follow((q) => {
    if (!ghost) {
      if (Math.hypot(q.clientX - x0, q.clientY - y0) < 6) return;
      ghost = document.createElement("div");
      ghost.id = "ghost";
      ghost.textContent = REG[el.node.p].n;
      mark = document.createElement("div");
      mark.id = "drop";
      document.body.append(ghost);
      board.append(mark);
      el.classList.add("lift");
      document.body.style.cursor = "grabbing";
    }
    tip();
    ghost.style.left = q.clientX + 12 + "px";
    ghost.style.top = q.clientY + 10 + "px";
    const t = document.elementFromPoint(q.clientX, q.clientY)?.closest(".p");
    at = null;
    mark.hidden = true;
    if (!t || t === el || !board.contains(t)) return;
    const r = t.getBoundingClientRect(), b = board.getBoundingClientRect();
    const u = (q.clientX - r.left) / r.width, v = (q.clientY - r.top) / r.height, m = Math.min(u, 1 - u, v, 1 - v);
    const s = m > 0.27 ? "x" : m === u ? "l" : m === 1 - u ? "r" : m === v ? "t" : "b";   // the middle trades places
    at = {t, s};
    mark.hidden = false;
    Object.assign(mark.style, {
      left: r.left - b.left + (s === "r" ? r.width / 2 : 0) + "px", top: r.top - b.top + (s === "b" ? r.height / 2 : 0) + "px",
      width: (s === "l" || s === "r" ? r.width / 2 : r.width) + "px", height: (s === "t" || s === "b" ? r.height / 2 : r.height) + "px",
    });
  }, () => {
    if (!ghost) return;
    ghost.remove();
    mark.remove();
    document.body.style.cursor = "";
    el.classList.remove("lift");
    if (!at) return;
    const a = el.node, b = at.t.node;
    if (at.s === "x") swap(a, b);
    else S.tree = move(S.tree, a.id, b.id, at.s);
    keep();
    draw();
  });
});
function nudge(dv, px) {
  const {n, i} = dv, down = n.t === "c", a = dv.previousSibling, b = dv.nextSibling, side = down ? "offsetHeight" : "offsetWidth";
  const least = (down ? 5.5 : 14) * rem(), both = a[side] + b[side];
  if (both < 2 * least) return;
  const now = Math.max(least, Math.min(both - least, a[side] + px)), w = n.w[i - 1] + n.w[i];
  n.w[i - 1] = (w * now) / both;
  n.w[i] = w - n.w[i - 1];
  a.style.flexGrow = n.w[i - 1];
  b.style.flexGrow = n.w[i];
}
function drag(e, dv) {
  e.preventDefault();
  dv.classList.add("on");
  const down = dv.n.t === "c", side = down ? "offsetHeight" : "offsetWidth", at = (q) => (down ? q.clientY : q.clientX);
  let from = at(e);
  follow((q) => {
    const was = dv.previousSibling[side];
    nudge(dv, at(q) - from);
    from += dv.previousSibling[side] - was;
  }, () => { dv.classList.remove("on"); keep(); });
}
board.addEventListener("keydown", (e) => {
  const dv = e.target.closest(".dv"), px = {ArrowLeft: -20, ArrowUp: -20, ArrowRight: 20, ArrowDown: 20}[e.key];
  if (dv && px) { e.preventDefault(); nudge(dv, px); keep(); }
});

/* ------------------------------------------------------------------------------ new data */
const seen = {};
const changed = (name, value) => { const now = JSON.stringify(value ?? null), was = seen[name]; seen[name] = now; return was !== now; };
function render(args) {
  if (busy) { waiting = args; return; }     // a panel in hand is put down first
  if (going && args.data?.ticker !== going.t) { going.held = args; return; }
  going = null;
  const was = S.co, first = !data.panels;
  data = args.data || {};
  REG = data.panels || {};
  A = {opp: data.opp, record: data.record, ...(data.universe || {})};
  if (!A.opp?.co || !A.co) return;
  acts = acts.filter((a) => a.id > (data.done || 0));
  for (const [name, tree] of Object.entries(data.boards || {})) if (kept[name] && shape(kept[name]) === shape(tree)) delete kept[name];
  if (data.said) say(data.said);
  S.co = data.ticker;
  if (was !== S.co) { tries = 0; Object.assign(talk, {open: false, waiting: "", draft: ""}); }
  const fresher = new Set(Object.keys(data.co || {}).filter((t) => changed(t, data.co[t])));
  D = data.co || {};
  const shared = [changed("opp", A.opp), changed("record", A.record), changed("universe", data.universe)].some(Boolean);
  if (talk.waiting && (data.done || 0) >= talk.id) { talk.waiting = ""; talk.open = true; }
  const asked = changed("ask", [data.ask, talk.waiting]);
  Object.assign(talk, {turns: data.ask?.turns || [], ready: !!data.ask?.ready, known: !!data.ask?.known});
  const needs = [S.co, ...leaves(S.tree).filter((n) => !SHARED.has(n.p)).map((n) => n.c).filter(Boolean)];
  late = !!data.part || !data.record || needs.some((t) => !D[t] || Object.keys(D[t].off || {}).length);
  if (!late) tries = 0;
  const moved = settle();
  if (first || moved || was !== S.co) all();
  else {
    if (changed("bar", [data.line, D[S.co]?.status, Object.keys(boards())])) head();
    repaint((el) => (el.node.p === "ask" ? asked : SHARED.has(el.node.p) ? shared : fresher.has(co(el.node))));
    tell();
  }
  askAgain();
}

tips();
start({
  render,
  layout: () => { if (S.tree) $$(".p", board).forEach(paint); },
  seen: () => { open = true; tell(); askAgain(); },
});
