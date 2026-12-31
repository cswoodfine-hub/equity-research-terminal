// The Universe tab: the board's shell, what a hover or a click does, and the company card.
import {$, rem, still, say, start, cover, uncover, stacked} from "./frame.js";
import {G, C, O, S, use, WINDOWS, GROUP, E, pc, cl, dm, my, bn, mon, mv, idx, last, clean, first, beyond, KIND} from "./core.js";
import {P, pool, tone, evs, cells, lastRead, useTips, dayStrip, dayList, dayWords, sectorList, watchList} from "./panels.js";
import {card, strip} from "./card.js";

/* ---- what the reader chose, kept while the browser tab lives ---- */
const SAVED = "universe-board";
try {
  const was = JSON.parse(sessionStorage.getItem(SAVED) || "{}");
  for (const k of Object.keys(S)) if (k in was) S[k] = was[k];
} catch (e) { /* a first visit */ }
const keep = () => { try { sessionStorage.setItem(SAVED, JSON.stringify(S)); } catch (e) { /* private window */ } };

/* ---- the tip ---- */
const T = $("tip");
function tip(e, html) {
  T.innerHTML = html;
  T.hidden = false;
  const r = T.getBoundingClientRect();
  T.style.left = Math.min(innerWidth - r.width - 10, e.clientX + 16) + "px";
  T.style.top = Math.max(8, Math.min(innerHeight - r.height - 10, e.clientY + 14)) + "px";
}
const notip = () => { T.hidden = true; };
useTips(tip, notip);

/* ---- the shell ---- */
const sw = (k, options) => `<div class="sw" role="group" data-sw="${k}">${options.map(([v, n]) =>
  `<button data-v="${v}" aria-pressed="${v === S[k]}">${n}</button>`).join("")}</div>`;
const drawn = [];
const panel = (area, title, end, draw, beside = "", under = "", name = "") => {
  drawn.push(draw);
  return `<section class="p"${name ? ` data-p="${name}"` : ""} style="grid-area:${area}"><div class="h"><h2>${title}</h2>${beside}<span class="end">${end}</span></div>${under}<div class="f"></div></section>`;
};

/* The line under the index's name: the group against its peers over the window, where the
   open company stands in it, and the day of the closes. */
function lead(group, I, big) {
  const L = G.lead[{m1: "1m", m3: "3m", y: "1y"}[S.w]], f = (v) => `<b class="${cl(v)}">${pc(v)}</b>`;
  const rank = O.filter((t) => mv(C[t]) != null).sort((p, q) => mv(C[q]) - mv(C[p])), at = rank.indexOf(G.focus);
  return `<div class="lead"><span class="el">${G.partial ? `<span class="flag">${E(G.partial)}</span> ` : ""}${
    L && L[0] != null && L[1] != null && big ? `US median ${f(L[0])}, Europe ${f(L[1])}`
      : `${GROUP[G.engine] || "The group"} ${f(group)}, ${E(G.bench.name)} ${f(last(I.b) / 100 - 1)}`}${
    at < 0 ? "" : `, ${G.focus} ${f(mv(C[G.focus]))} <span class="m">${at + 1} of ${rank.length}</span>`
  }</span><span class="m">closes to ${dm(G.closed)}</span></div>`;
}

function draw() {
  if (!G || !O.length) return;
  unpop();
  pool.length = drawn.length = 0;
  const I = idx(), group = last(I.avg) / 100 - 1, big = G.engine === "pharma", fda = G.approvals.length > 0;
  const read = lastRead(), late = G.waiting.length;
  $("main").style.gridTemplateRows = stacked() ? "" :
    `minmax(0,37fr) minmax(0,37fr) minmax(0,22fr) ${fda ? "4.4rem " : ""}3.3rem`;
  $("main").innerHTML =
    panel("1/1/2/2", "The morning read", read ? `AI summary of trade press, ${dm(read)}` : "", P.read) +
    panel("1/2/2/4", '<span class="wide">Equal-weighted </span>index', sw("w", [["d", "Day"], ["w", "Week"], ["m1", "1M"], ["m3", "3M"], ["y", "1Y"]]), P.index,
      `<span class="big">${last(I.avg).toFixed(1)}</span><span class="pill ${cl(group)}" style="background:${group < 0 ? "#3A2019" : "#17332B"}">${pc(group)}</span>`, lead(group, I, big)) +
    panel("1/4/2/5", "Market map", sw("col", [["move", "Move"], ["ours", "Novatalis"], ["st", "Analysts"]]), P.map) +
    panel("2/1/3/3", "This week, ranked", (G.days.length ? "" : `${dm(G.since)} to ${dm(G.until)}`) + sw("wk", [["lead", "Headlines"], ["type", "By type"]]), P.week, "", G.days.length ? dayStrip() : "", "week") +
    panel("2/3/3/4", "What to watch", sw("ww", [[30, "30 days"], [90, "90 days"]]), P.watch, "", "", "watch") +
    (big ? panel("3/3/4/4", "Sector news", `<button class="pill2" data-drop="sector" aria-expanded="false">All ${beyond([], Infinity).length}<i></i></button>`, P.sec, "", "", "sector")
      : panel("3/3/4/4", "Cash runway", "at current burn", P.cashs)) +
    panel("2/4/4/5", "Company board", (S.sort === "w" ? `<span class="bmk">${E(G.bench.name)} ${pc(G.bench.week)}</span>` : "") +
      sw("sort", [["w", "Week"], ["y", "Year"], ["nw", "News"], ["nx", "Next date"]]), P.brd) +
    panel("3/1/4/3", "Readouts ahead", (late ? `<span class="flag">still reading ${late} of ${O.length}</span>` : "change in our value, % of share price") +
      sw("yrs", [[1, "1 year"], [2, "2 years"]]), P.sky, "", "", "ahead") +
    (fda ? `<section class="strip" style="grid-row:4"><div class="lab"><h2>FDA approvals ${G.today.slice(0, 4)}</h2><p>${G.approvals.length} this year</p><p><span style="color:#5B9BE6">●</span> drug <span style="color:#4FB3BF">◆</span> biologic</p></div><div class="f" id="fda"></div></section>` : "") +
    `<section class="strip" style="grid-row:${fda ? 5 : 4}"><div class="lab"><h2>Cheap to expensive</h2><p>${O.every((t) => C[t].call) ? "Novatalis, 12 months ahead" : "our 12 months, grey: not rated"}</p></div><div class="cells">${cells()}</div></section>`;
  // Before the frame has its height a panel has none either: it is drawn once it does.
  document.querySelectorAll("main .p .f").forEach((el, i) => {
    if (el.clientHeight > 40) drawn[i](el, el.clientWidth, el.clientHeight);
  });
  if (fda) P.fda($("fda"), $("fda").clientWidth, $("fda").clientHeight);
  if (down) openDown(down);
}

/* ---- the lists that open over the panels: a day's stories, the sector's fortnight, every
   dated event. One at a time; its button, Close, Escape or a click outside shuts it. ---- */
let down = "", kind = "";
function shutDown() {
  down = "";
  document.querySelector("main > .over")?.remove();
  document.querySelectorAll('[data-drop][aria-expanded="true"]').forEach((b) => b.setAttribute("aria-expanded", "false"));
}
function openDown(key) {
  shutDown();
  const at = (n) => document.querySelector(`main [data-p="${n}"]`), day = G.days.find((x) => x.d === key);
  if (!at(day ? "week" : key)) return;
  const n = beyond([], Infinity).length;
  const [title, sub, tools, body, cls] = day
    ? [dayWords(key), `${day.rows.length} ${day.rows.length === 1 ? "story" : "stories"}, each told once`, "", dayList(key) + `<p class="m s foot">Companies we cover, with the shares’ move that day.${at("sector") ? " Everyone else is in Sector news." : ""}</p>`, "day"]
    : key === "sector"
      ? ["Sector news", "last two weeks, AI summary of trade press", `<div class="ks">${["", ...Object.keys(KIND)].map((k) => `<button class="pill2" data-kind="${k}" aria-pressed="${k === kind}">${k || `All ${n}`}</button>`).join("")}</div>`, sectorList(kind), "sec"]
      : ["What to watch", `next ${S.ww} days, by date`, "", watchList(), "wat"];
  if (stacked()) { down = key; return drawer(`<h2>${title}</h2><p class="m">${sub}</p>${tools}<div class="${cls}">${body}</div>`); }
  const el = document.createElement("section"), host = $("main").getBoundingClientRect(), box = (e) => e.getBoundingClientRect();
  el.className = `p over ${cls}`;
  el.setAttribute("aria-label", title);
  el.innerHTML = `<div class="h"><h2>${title}</h2><span class="m s el">${sub}</span><span class="end"><button class="pill2 on" data-shut>Close<i></i></button></span></div>${tools}<div class="fl">${body}</div>`;
  const [a, b] = day ? [box(at("week")), box(at("ahead"))] : [box(at("watch")), box(document.querySelector('main [style*="3/3/4/4"]'))];
  const top = day ? box(document.querySelector(".days")).bottom + 3 : a.top, wide = day ? 0 : Math.min(10.5 * rem(), a.left - host.left);
  el.style.cssText = `left:${a.left - host.left - wide}px;top:${top - host.top}px;width:${a.width + wide}px;height:${b.bottom - top}px`;
  $("main").append(el);
  down = key;
  document.querySelectorAll(`main [data-drop="${key}"]`).forEach((x) => x.setAttribute("aria-expanded", "true"));
  return undefined;
}

/* ---- a story lifts into a larger card on hover; a click keeps it open ---- */
let from = null, pinned = false, wait = 0;
function popup(b, pin) {
  const i = pool[+b.dataset.w], el = $("pop"), fs = rem(), r = b.getBoundingClientRect(),
    w = Math.min(innerWidth - 16, 39 * fs), ours = i.tk.filter((k) => C[k]).slice(0, 2);
  el.className = pin ? "pin" : "";
  el.style.cssText = `--c:${i.c};width:${w}px`;
  el.innerHTML = `<div class="tl"><span class="kw">${E(i.kw)}</span><b class="mo">${E(i.who || "Sector")}</b><span class="m mo" style="margin-left:auto">${dm(i.d)}</span>${pin ? '<button class="px" data-px>Close</button>' : ""}</div>` +
    `<div class="${i.fig ? "pb" : ""}"><div><h4>${E(clean(i.si != null ? i.full : i.b))}</h4>${i.x ? `<p>${E(first(i.x, 3))}</p>` : ""}</div>` +
    `${i.fig ? `<div class="pf"><b class="mo ${tone(i.fig)}">${E(i.fig)}</b><small>${E(i.sub)}</small>${evs(i, 10 * fs, 4.6 * fs)}</div>` : ""}</div>` +
    ours.map(strip).join("") +
    (pin ? `<div class="pbt"><button class="go" data-story="${b.dataset.w}">Details and source</button>${ours.map((k) => `<button class="go" data-co="${k}">Open ${k} card</button>`).join("")}</div>` : "");
  el.hidden = false;
  const h = el.offsetHeight, x = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)),
    y = Math.max(8, Math.min(innerHeight - h - 8, r.top + r.height / 2 - h / 2));
  el.style.left = x + "px";
  el.style.top = y + "px";
  document.querySelectorAll(".on2").forEach((z) => z.classList.remove("on2"));
  b.classList.add("on2");
  if (from !== b && !still()) {
    el.style.transformOrigin = `${r.left + r.width / 2 - x}px ${r.top + r.height / 2 - y}px`;
    el.animate([{transform: `scale(${(r.width / w).toFixed(3)},${Math.min(1, r.height / h).toFixed(3)})`, opacity: 0.3}, {transform: "none", opacity: 1}],
      {duration: 170, easing: "cubic-bezier(.2,.8,.3,1)"});
  }
  from = b;
  pinned = pin;
}
function unpop() {
  clearTimeout(wait);
  $("pop").hidden = true;
  from = null;
  pinned = false;
  document.querySelectorAll(".on2").forEach((z) => z.classList.remove("on2"));
}

/* ---- the side panel, for a story, a readout or the whole read ---- */
const kv = (a, b) => `<div class="kv"><span class="m">${a}</span><span>${b}</span></div>`;
const link = (url, words) => (/^https?:\/\//.test(url || "") ? `<p><a href="${E(url)}" target="_blank" rel="noopener">${words}</a></p>` : "");
function drawer(html) {
  $("dr").innerHTML = `<button class="x" data-x>Close</button>${html}`;
  $("dr").hidden = false;
  $("dr").scrollTop = 0;
  notip();
}
const story = (i) => `<h2>${E(i.si != null ? i.full : i.b)}</h2>${i.si != null ? "" : `<p>${E(i.full)}</p>`}${i.x ? `<p>${E(i.x)}</p>` : ""}${kv("Date", dm(i.d))}${i.fig ? kv(E(cap(i.sub) || "Figure"), E(i.fig)) : ""}${i.rows
  .filter((r) => r[0] !== "In brief").slice(0, 7).map((r) => kv(E(r[0]), E(r[1]))).join("")}<p class="m">${E(i.src)}${i.si != null ? ". Not a source: nothing in it moves a value." : ""}</p>${link(i.url, i.si != null ? "Read the article" : "Source")}`;
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");
const readout = (x) => `<h2>${E(x.a)}</h2><p class="m">${E(C[x.t].name)}</p><p>${E(x.ttl)}</p>${kv("Due", `${my(x.d)}, ${x.co ? "the company’s own date" : "registry or model date"}`)}${kv("Odds", (x.p * 100).toFixed(0) + "%" + (x.implied ? ", implied by the values we set" : ""))}${kv("If it works", `<span class="up">${pc(x.w)}</span>, ${mon(x.wu)} a share`)}${kv("If it fails", `<span class="down">${pc(x.f)}</span>, ${mon(Math.abs(x.fu))} a share`)}<p class="m">This is our model’s change in value as a share of today’s price. It is not a forecast of the share move, and our odds have not yet beaten a simple average.</p>${link(x.src, "Source")}<button class="go" data-co="${x.t}">Open ${x.t} card</button>`;
const reads = () => `<h2>The morning read</h2>${Object.keys(G.reads).sort().reverse().slice(0, 5).map((d) =>
  `<h3>${dm(d)}</h3><p>${E(G.reads[d])}</p>`).join("")}<p class="m">AI summary of the trade press. Nothing in it moves a value.</p>`;

/* ---- the company card, over the whole window ---- */
const details = new Map();
let open = null;
function openCard(t) {
  if (!C[t]) return;
  unpop();
  notip();
  $("dr").hidden = true;
  open = t;
  cover();
  if (!details.has(t) || details.get(t).failed) { details.delete(t); say({card: t}); }
  drawCard(true);
}
function closeCard() {
  if (!open) return;
  open = null;
  $("cc").hidden = true;
  $("cc").innerHTML = "";
  notip();
  uncover();
}
function drawCard(opening) {
  const el = $("cc");
  el.innerHTML = card(open, details.get(open) || null);
  el.hidden = false;
  const k = el.firstElementChild, points = k.querySelector(".k4 .kp:nth-child(3)");
  // The box holds what fits: the longer of the two lists gives way a line at a time.
  for (let g = 0; g < 4 && points.scrollHeight > points.clientHeight + 1; g++) {
    const up = points.querySelectorAll(".kn.up"), down = points.querySelectorAll(".kn.down");
    const list = up.length >= down.length ? up : down;
    if (!list.length) break;
    list[list.length - 1].remove();
  }
  // Covering the window takes the browser a frame, so the size is read from the host's.
  let w = innerWidth, h = innerHeight;
  try { [w, h] = [window.parent.innerWidth, window.parent.innerHeight]; } catch (e) { /* this frame's own */ }
  k.style.zoom = 1;
  k.style.zoom = Math.min((w * 0.965) / k.offsetWidth, (h * 0.955) / k.offsetHeight, 1.7);
  if (opening) {
    k.querySelector("[data-cx]").focus({preventScroll: true});
    if (!still()) k.animate([{transform: "scale(.965)", opacity: 0.15}, {transform: "none", opacity: 1}], {duration: 170, easing: "cubic-bezier(.2,.8,.3,1)"});
  }
}

/* ---- pointer and keys ---- */
document.addEventListener("mousemove", (e) => {
  const q = (s) => e.target.closest?.(s);
  let b;
  if ((b = q("main [data-ev],#cc [data-ev]"))) {
    const s = G.stakes[+b.dataset.ev];
    tip(e, `<b>${s.t} ${E(s.a)}</b><br>${E(s.g || "Readout")}, ${my(s.d)}${s.co ? ", company’s date" : ", registry or model date"}<br>works <span class="up">${pc(s.w)}</span>, fails <span class="down">${pc(s.f)}</span> of the share price<br>odds ${(s.p * 100).toFixed(0)}%`);
  } else if ((b = q("[data-tt]"))) tip(e, E(b.dataset.tt));
  else if ((b = q("main [data-c]"))) {
    const c = C[b.dataset.c];
    tip(e, `<b>${E(c.full)}</b><br>${WINDOWS[S.w][0]} ${pc(mv(c))}, price ${mon(c.px)}<br>Novatalis in 12 months ${c.fwd == null ? "no value" : c.fwd < 0 ? "below zero" : mon(c.fwd) + " (" + pc(c.up, 0) + ")"}<br>Analysts ${c.sv == null ? "no free data" : mon(c.sv) + " (" + pc(c.st, 0) + ")"}<br>${c.cap ? bn(c.cap) : "no market value"}${c.nx ? `<br>Next: ${E(c.nx.w)}, ${E(c.nx.d)}` : ""}`);
  } else if (!q("#ihit")) notip();
});
document.addEventListener("mouseover", (e) => {
  if (pinned || !$("dr").hidden || !e.target.closest) return;
  const b = e.target.closest("main [data-w]");
  clearTimeout(wait);
  if (!b) { if (from) wait = setTimeout(unpop, 60); return; }
  if (b !== from) wait = setTimeout(() => popup(b, false), from ? 40 : 110);
});
document.documentElement.addEventListener("mouseleave", () => { notip(); if (!pinned) unpop(); });
document.addEventListener("click", (e) => {
  const q = (s) => e.target.closest(s);
  let b;
  if (open) { if (q("[data-cx]") || e.target.id === "cc") closeCard(); return; }
  if (q("[data-px]")) return unpop();
  if ((b = q("[data-story]"))) { const i = pool[+b.dataset.story]; unpop(); return drawer(story(i)); }
  if ((b = q("[data-co]"))) return openCard(b.dataset.co);
  if ((b = q("main [data-w]"))) { clearTimeout(wait); return pinned && from === b ? unpop() : popup(b, true); }
  if (pinned && !q("#pop")) unpop();
  if (q("[data-x]")) { $("dr").hidden = true; down = ""; return undefined; }
  if (q("[data-shut]")) return shutDown();
  if ((b = q("[data-kind]"))) { kind = b.dataset.kind; return openDown("sector"); }
  if ((b = q("[data-drop]"))) { unpop(); return down === b.dataset.drop && !stacked() ? shutDown() : openDown(b.dataset.drop); }
  if (down && !q(".over,#dr")) shutDown();
  if ((b = q("[data-sw] [data-v]"))) {
    const k = b.closest("[data-sw]").dataset.sw;
    S[k] = k === "yrs" || k === "ww" ? +b.dataset.v : b.dataset.v;
    keep();
    return draw();
  }
  if ((b = q("main [data-ev]"))) return drawer(readout(G.stakes[+b.dataset.ev]));
  if ((b = q("main [data-c]"))) return openCard(b.dataset.c);
  if (q("[data-read]")) return drawer(reads());
  if (!q("#dr,#pop")) $("dr").hidden = true;
  return undefined;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { if (open) closeCard(); else shutDown(); $("dr").hidden = true; unpop(); }
  if (e.key === "Enter" && e.target.matches?.("g[data-c]")) openCard(e.target.dataset.c);
});

let stamp = null;
start({
  /** Take what Python sent. True when the board itself has to be drawn again. */
  render(args) {
    const fresh = args.stamp !== stamp;
    if (fresh) { stamp = args.stamp; use({watch: [], days: [], late: [], ...args.board}); details.clear(); if (open) closeCard(); }
    if (args.card?.t) {
      details.set(args.card.t, args.card);
      if (open === args.card.t) drawCard(false);
    }
    return fresh;
  },
  layout: draw,
  resized: closeCard,
});

