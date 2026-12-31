// The drug card: everything on file about one drug, over the whole page. It is one screen
// with no scroll: each list shows the rows its panel has room for and turns to the next page.
import {decimalsFor, esc, niceStep, num, packed, pct, salesYears, smooth} from "./core.js";
import {$, rem, stacked} from "./frame.js";

let D = null, X = null, el = null, from = null, held = null;
const st = {page: {}, rival: 0, study: "", source: -1, use: -1, panel: ""};
const COLOUR = {mk: "var(--marketed)", pipe: "var(--pipe)"}, INK = {mk: "var(--upt)", pipe: "var(--pipet)"};
const REPORTED = "#C9D4D2";

/* ---- opening and closing ---- */
/* The part of this frame the reader can see. On a wide window that is all of it; where the
   page is longer than the window the card covers what is on screen and holds the page still. */
function seen() {
  try {
    const f = window.frameElement.getBoundingClientRect(), tall = window.parent.innerHeight;
    const top = Math.max(0, -f.top), height = Math.min(f.height - top, tall - Math.max(0, f.top));
    if (height > 240) return {top, height};
  } catch (e) { /* another origin */ }
  return {top: 0, height: window.innerHeight};
}
function hold(on) {
  try {
    const main = window.frameElement.closest('[data-testid="stMain"]');
    if (on && !held && stacked()) { held = [main, main.style.overflow]; main.style.overflow = "hidden"; }
    if (!on && held) { held[0].style.overflow = held[1]; held = null; }
  } catch (e) { /* another origin */ }
}
/** Open a drug's card. `extra` is what the page itself draws for a readout, so both agree. */
export function openDrug(card, extra) {
  D = card; X = extra; from = document.activeElement;
  Object.assign(st, {page: {}, rival: 0, study: "", source: -1, use: -1, panel: ""});
  if (!el) {
    el = document.createElement("section");
    el.id = "drug";
    el.setAttribute("role", "dialog");
    el.onclick = click;
    document.body.append(el);
  }
  el.hidden = false;
  el.setAttribute("aria-label", D.name);
  hold(true);
  drawDrug();
  $("[data-shut]", el).focus({preventScroll: true});
}
export function closeDrug() {
  if (!el || el.hidden) return;
  el.hidden = true;
  hold(false);
  from?.isConnected && from.focus({preventScroll: true});
}
export const drugOpen = () => Boolean(el && !el.hidden);
/** The same card from a later drawing of the page. */
export function refreshDrug(card, extra) { if (card) { D = card; X = extra; } }
if (typeof document !== "undefined") {
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrug(); });
  window.addEventListener("pagehide", () => hold(false));
}

/* ---- the card ---- */
const panel = (key, title, sub = "") => `<section class="p d-${key}" data-p="${key}"><div class="h"><h2>${title}</h2><span class="m s sub">${sub}</span><span class="pg"></span></div><div class="fill"></div></section>`;
/* A panel with nothing to show gives its room to the others; what is missing is said once. */
const holds = (k) => ({rivals: D.rivals.length > 0, news: D.news.length > 0, studies: D.studies.ahead.length > 0 || (D.studies.results.length > 0 && !told()), value: D.valued || D.inputs.length > 0})[k] ?? true;
const missing = () => [[!holds("studies") && !told(), "a dated readout or a result"], [!D.rivals.length, "a rival at the companies covered here"], [!D.news.length, "a story naming this drug"], [!D.valued && !D.inputs.length, "a value of its own in our model"], [D.warningElsewhere, "whether its own label has a boxed warning"]].filter(([no]) => no).map(([, w]) => w);
const bare = () => !D.label && !told();
const widths = (keys) => keys.map((k) => `minmax(0,${{sales: 43, what: bare() ? 23 : 30, guard: 27, next: 27, studies: 29, rivals: 23, value: 25, news: 23}[k]}fr)`).join(" ");
const NAMES = {sales: "Sales", what: "What it is", guard: "Protection", next: "What comes next", studies: "Trials", rivals: "Rivals", value: "Our inputs", news: "News"};
export function drawDrug() {
  if (!drugOpen()) return;
  const at = seen(), small = stacked();
  el.style.top = `${at.top}px`;
  el.style.height = `${at.height}px`;
  el.className = `${D.kind}${small ? " small" : ""}`;
  el.style.setProperty("--c", COLOUR[D.kind]);
  const third = D.kind === "mk" ? "guard" : "next", chart = D.sales && salesYears(D.sales).length > 1;
  const top = [...(chart ? ["sales"] : []), "what", third], low = ["studies", "rivals", "value", "news"].filter((k) => holds(k)), all = [...top, ...low];
  if (!all.includes(st.panel)) st.panel = all[0];
  const heads = {sales: ["Sales", salesKey()], what: ["What it is and treats", ""], guard: ["Protection and use", ""], next: ["What comes next", ""],
    studies: ["Trials and results", ""], rivals: ["Rivals", ""], value: ["How we value it", ""], news: ["News", ""]};
  const draw = (keys) => keys.map((k) => panel(k, ...heads[k])).join("");
  el.innerHTML = `<header><div class="id"><h1>${esc(D.name)}<span class="chip ${D.kind === "pipe" ? "pipe" : ""}">${esc(D.stage)}</span></h1><p class="m el" title="${esc(D.line)}">${esc([D.line, D.shared.length ? `shared with ${D.shared.join(" and ")}` : ""].filter(Boolean).join(", "))}</p></div>
    <div class="tiles">${D.tiles.map(([v, k, tone, tip]) => `<div class="tile" title="${esc(tip)}"><b class="${tone}">${esc(v)}</b><span>${esc(k)}</span></div>`).join("")}</div><button class="btn" data-shut>Close</button></header>
    ${small ? `<div class="sw pick" role="group" aria-label="Part of the card">${all.map((k) => `<button data-part="${k}" aria-pressed="${k === st.panel}">${NAMES[k]}</button>`).join("")}</div><div class="rowa one">${draw([st.panel])}</div>`
    : `<div class="rowa" style="grid-template-columns:${widths(top)}">${draw(top)}</div><div class="rowb" style="grid-template-columns:${widths(low)}">${draw(low)}</div>`}`;
  for (const k of small ? [st.panel] : all) DRAW[k]($(`[data-p=${k}] .fill`, el), $(`[data-p=${k}]`, el));
}
/* A list by the page, with where it is in the panel's own heading. */
function paged(key, box, own, items, room = box.clientHeight) {
  const pages = packed(items, room), n = pages.length, i = Math.min(st.page[key] || 0, n - 1), rows = (q) => q.filter((it) => !it.head).length;
  const before = pages.slice(0, i).reduce((t, q) => t + rows(q), 0), all = rows(items);
  $(".pg", own).innerHTML = n < 2 ? "" : `<button data-turn="${key}" data-by="-1" aria-label="Earlier rows"${i ? "" : " disabled"}>\u2039</button><span class="s m n">${before + 1}\u2013${before + rows(pages[i])} of ${all}</span><button data-turn="${key}" data-by="1" aria-label="More rows"${i < n - 1 ? "" : " disabled"}>\u203a</button>`;
  return pages[i].map((it) => it.html).join("");
}
const none = (words) => `<p class="none">${esc(words)}</p>`;
const out = (url, cls, inner, tip = "") => (url ? `<a class="${cls}" href="${esc(url)}" target="_blank" rel="noopener" title="${esc(tip)}">${inner}</a>` : `<div class="${cls}" title="${esc(tip)}">${inner}</div>`);
const pair = (k, v, tip = "") => `<div class="kv" title="${esc(tip)}"><span class="m el">${esc(k)}</span><span class="r">${esc(v)}</span></div>`;
const sub = (words, more = "") => ({head: true, h: 1.75 * rem(), html: `<div class="sh s"><b>${esc(words)}</b> <span class="m">${esc(more)}</span></div>`});

/* ---- sales ---- */
const salesKey = () => (D.sales ? `${D.sales.past.length ? `<span class="ky"><i style="background:${REPORTED}"></i>reported</span>` : ""}<span class="ky"><i style="background:var(--c)"></i>${D.kind === "pipe" ? "our forecast, if approved" : "our forecast"}</span>${D.sales.share ? `<span>${num(D.sales.share * 100, 0)}% of the drug, the company\u2019s share</span>` : ""}` : "");
function sales(box) {
  const s = D.sales, ys = salesYears(s), r = rem(), W = box.clientWidth, H = box.clientHeight, n = ys.length;
  if (W < 80 || H < 60) return;
  const most = Math.max(...ys.map((q) => q.v || 0)), size = most >= 1000 ? 1000 : 1, unit = size === 1000 ? "bn" : "mm";
  const left = 3 * r, right = 1.4 * r, top = 2.7 * r, foot = 1.6 * r, x = (i) => left + (i / (n - 1)) * (W - left - right), y = (v) => top + (1 - Math.max(0, v) / (most * 1.04)) * (H - top - foot), base = H - foot;
  const said = (v) => `${s.sign}${num(v / size, most / size >= 100 ? 0 : 1)}${unit}`, short = (v) => num(v / size, most / size >= 100 ? 0 : 1);
  const step = niceStep((most * 1.04) / size, Math.max(3, Math.floor((H - top - foot) / (2.6 * r)))), places = decimalsFor(step);
  let o = "";
  for (let v = step; v < (most * 1.04) / size; v += step) o += `<line x1="${left}" x2="${W - right}" y1="${y(v * size)}" y2="${y(v * size)}" stroke="var(--rule)"/><text class="mo" x="${left - 7}" y="${y(v * size) + 4}" text-anchor="end">${num(v, places)}</text>`;
  o += `<line x1="${left}" x2="${W - right}" y1="${base}" y2="${base}" stroke="var(--rule2)"/>`;
  const lastPast = ys.map((q) => q.past && q.v != null).lastIndexOf(true), split = lastPast < 0 ? left - 1 : lastPast === n - 1 ? W : (x(lastPast) + x(lastPast + 1)) / 2;
  const endAt = s.ends ? s.ends - ys[0].y : -1, ends = !s.gone && endAt > lastPast && endAt <= n - 1 ? Math.max(split, x(endAt) - (W - left - right) / (n - 1) / 2) : 0;
  /* runs of years with a figure: a gap in the record stays a gap */
  const runs = [];
  ys.forEach((q, i) => { if (q.v == null) return; if (i && ys[i - 1].v != null) runs[runs.length - 1].push([x(i), y(q.v)]); else runs.push([[x(i), y(q.v)]]); });
  const line = runs.filter((q) => q.length > 1).map((q) => `M${smooth(q)}`).join(""), area = runs.map((q) => (q.length > 1 ? `M${smooth(q)}L${q[q.length - 1][0]} ${base}L${q[0][0]} ${base}Z` : `M${q[0][0] - 3} ${base}V${q[0][1]}h6V${base}Z`)).join("");
  const part = (id, a, b, fill, ink, fade) => (b > a ? `<clipPath id="${id}"><rect x="${a}" y="0" width="${b - a}" height="${H}"/></clipPath><g clip-path="url(#${id})" opacity="${fade}"><path d="${area}" fill="url(#${fill})"/><path d="${line}" fill="none" stroke="${ink}" stroke-width="2.2"/></g>` : "");
  const grad = (id, c, a, b) => `<linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${c}" stop-opacity="${a}"/><stop offset="1" stop-color="${c}" stop-opacity="${b}"/></linearGradient>`;
  o = `<defs>${grad("d-r", REPORTED, 0.6, 0.16)}${grad("d-f", COLOUR[D.kind], 0.9, 0.3)}</defs>${o}${part("d-a", 0, Math.min(split, W), "d-r", "#DCE4E1", 1)}${part("d-b", Math.max(split, 0), ends || W, "d-f", INK[D.kind], 1)}${ends ? part("d-c", ends, W, "d-f", INK[D.kind], 0.42) : ""}`;
  const close = ends && ends - split < 5 * r;
  if (lastPast >= 0 && lastPast < n - 1) o += `<line x1="${split}" x2="${split}" y1="${r}" y2="${base}" stroke="var(--muted)" stroke-dasharray="2 4"/><text x="${split + (close ? -6 : 6)}" y="${1.1 * r}" text-anchor="${close ? "end" : "start"}">forecast</text>`;
  if (ends) o += `<line x1="${ends}" x2="${ends}" y1="${r}" y2="${base}" stroke="var(--down)" stroke-opacity=".8" stroke-dasharray="3 3"/><text class="dn" x="${ends + (ends > W - 9 * r ? -6 : 6)}" y="${1.1 * r}" text-anchor="${ends > W - 9 * r ? "end" : "start"}">protection ends</text>`;
  const peak = ys.findIndex((q) => q.v === most), wide = (W - left - right) / (n - 1), every = Math.max(1, Math.ceil((2.7 * r) / wide));
  /* on a slope a figure stands clear of the line, on the side that is empty */
  const lean = (i) => { const a = ys[i - 1]?.v, b = ys[i + 1]?.v; return i > 0 && i < n - 1 && a != null && b != null && Math.abs(y(a) - y(b)) > 1.3 * r ? 1 : 0; };
  /* and in a dip it sits under the line, not across it */
  const dip = (i) => { const a = ys[i - 1]?.v, b = ys[i + 1]?.v; return a != null && b != null && a > ys[i].v && b > ys[i].v && base - y(ys[i].v) > 1.8 * r; };
  ys.forEach((q, i) => {
    const show = (i - peak) % every === 0;
    if (show) o += `<text class="mo" x="${x(i)}" y="${H - 3}" text-anchor="middle">${q.y}</text>`;
    if (show && i !== peak && q.v != null && +short(q.v).replace(/,/g, "") > 0 && Math.abs(i - peak) * wide > 3.6 * r) o += `<text class="mo hl" x="${x(i) + (dip(i) ? 0 : (i < peak ? -0.3 : 0.3) * r * lean(i))}" y="${y(q.v) + (dip(i) ? 1.15 : -0.5) * r}" text-anchor="${dip(i) ? "middle" : lean(i) ? (i < peak ? "end" : "start") : i ? "middle" : "start"}">${short(q.v)}</text>`;
  });
  const px = x(peak), side = px > W - 4 * r ? "end" : px < left + 2 * r ? "start" : "middle";
  o += `<circle cx="${px}" cy="${y(most)}" r="4" fill="${INK[D.kind]}" stroke="#fff" stroke-width="1.5"/><text class="pk hl" x="${px}" y="${y(most) - 0.7 * r}" text-anchor="${side}">${said(most)}</text><g class="cu" visibility="hidden"><line y1="${top - r}" y2="${base}" stroke="#fff" stroke-opacity=".5"/><circle r="4" fill="#fff"/></g>`;
  box.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${esc(D.name)} sales, ${ys[0].y} to ${ys[n - 1].y}, highest ${said(most)} in ${ys[peak].y}">${o}</svg><div class="tip" hidden></div>`;
  const svg = $("svg", box), tip = $(".tip", box), cu = $(".cu", box);
  svg.onpointermove = (e) => {
    const i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - svg.getBoundingClientRect().left - left) / (W - left - right)) * (n - 1)))), q = ys[i], was = i && ys[i - 1].v;
    cu.setAttribute("visibility", q.v == null ? "hidden" : "visible");
    $("line", cu).setAttribute("x1", x(i)); $("line", cu).setAttribute("x2", x(i)); $("circle", cu).setAttribute("cx", x(i)); $("circle", cu).setAttribute("cy", y(q.v || 0));
    tip.innerHTML = `<b>${q.y}</b> <span class="m">${q.v == null ? "not on file" : q.past ? "reported" : "our forecast"}</span>${q.v == null ? "" : `<br>${said(q.v)}${was > 0 ? ` <span class="${q.v < was ? "down" : "up"}">${pct(q.v / was - 1, 0)}</span>` : ""}`}`;
    tip.hidden = false;
    tip.style.top = `${top}px`;
    tip.style.left = `${Math.max(0, Math.min(W - tip.offsetWidth, x(i) + (i > n / 2 ? -tip.offsetWidth - 10 : 10)))}px`;
  };
  svg.onpointerleave = () => { tip.hidden = true; cu.setAttribute("visibility", "hidden"); };
}

/* ---- what it is ---- */
/* A drug in trials has no label, so its results stand beside what it is. */
const told = () => D.kind === "pipe" && !D.label && D.studies.results.length > 0;
/* Rows of one line or two, each with the height it takes at this width. */
function sized(box, rows) {
  const at = document.createElement("div");
  at.className = "gauge";
  at.innerHTML = rows.join("");
  box.append(at);
  const items = [...at.children].map((n, i) => ({h: n.offsetHeight, html: rows[i]}));
  at.remove();
  return items;
}
/* Whole lines only: the text ends in dots, never through the middle of a line. */
function clamp(q) { const lines = Math.max(1, Math.floor(q.clientHeight / parseFloat(getComputedStyle(q).lineHeight))); q.style.webkitLineClamp = lines; q.style.maxHeight = `${lines * parseFloat(getComputedStyle(q).lineHeight)}px`; }
const tall = (q) => { const at = document.createRange(); at.selectNodeContents(q); return at.getBoundingClientRect().height; };
function what(box, own) {
  const L = D.label, all = L?.uses || [], open = all.length === 1 ? all[0] : all[st.use], listed = all.length > 1 && !open;
  const wording = (u) => `<div class="says" title="${esc([u.lead, ...u.w].filter(Boolean).join("\n"))}">${u.lead ? `<p>${esc(u.lead)}</p>` : ""}${u.lead || u.w.length > 1 ? u.w.map((w) => `<p class="b">${esc(w)}</p>`).join("") : esc(u.w[0] || "The label gives no more than the name of this use.")}</div>`;
  const phases = [...new Set(D.trials.map((t) => t[1]))];
  const others = phases.map((p) => `${D.trials.filter((t) => t[1] === p).map((t) => esc(t[0])).join(", ")}${p ? ` <span class="m">(${esc(p)})</span>` : ""}`);
  const facts = [...D.dates.map(([k, v]) => [k, esc(v)]), ...(L ? [["US label", out(L.url, L.url ? "ln" : "", esc(L.as_of || "Read it"), "Read the full label")]] : [])];
  box.innerHTML = `${D.mech ? `<p class="mech">${out(D.mechUrl, "", esc(D.mech), "How it works, from ChEMBL or the label")}</p>` : `<p class="m">No mechanism on file.</p>`}
    ${all.length ? `<div class="us"><div class="sh s">${!listed && all.length > 1 ? `<button class="lk m" data-use="-1">\u2039 All ${all.length} uses</button>` : `<b>${all.length > 1 ? `${all.length} approved uses in the US` : "Approved use in the US"}</b>`}${listed ? ' <span class="m opt">press one for its wording</span>' : ""}</div>${listed ? '<div class="ul"></div>' : `${open.t ? `<p class="ut">${esc(open.t)}</p>` : ""}${wording(open)}`}</div>` : D.kind === "mk" ? `<p class="m">${L ? "The US label on file gives no uses." : "No US label on file."}</p>` : ""}
    ${others.length ? `<p class="trl" title="${esc(D.trials.map((t) => t.filter(Boolean).join(", ")).join("\n"))}"><span class="m s">${D.kind === "mk" ? "Also in trials for" : "In trials for"}</span> ${others.join("; ")}</p>` : ""}
    ${D.warning ? `<div class="warn" title="${esc(D.warning.filter(Boolean).join(". "))}"><p><b>Boxed warning${D.warning[0] ? `: ${esc(D.warning[0])}` : ""}.</b> ${esc(D.warning[1])}</p></div>` : ""}
    ${missing().length ? `<p class="m s">Not on file: ${missing().join(", ")}.</p>` : ""}${told() ? '<div class="told"></div>' : ""}${facts.length ? `<dl class="dts">${facts.map(([k, v]) => `<div><dt class="m s">${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>` : ""}`;
  const late = $(".told", box), list = $(".ul", box), says = $(".says", box), warn = $(".warn", box);
  if (late) late.innerHTML = paged("what", late, own, [sub("Results so far", `${D.studies.resultsAll}, with ${D.studies.open} trial${D.studies.open === 1 ? "" : "s"} open`), ...D.studies.results.map(result)]);
  /* a short panel gives up the warning's tail first; it is whole in the tip */
  if (warn && all.length && $(".us", box).clientHeight < 8 * rem()) warn.classList.add("tight");
  if (list) list.innerHTML = paged("what", list, own, sized(list, all.map((u, i) => `<button class="u" data-use="${i}" title="${esc(u.t || u.lead || u.w[0])}"><span>${esc(u.t || u.lead || u.w[0])}</span></button>`)));
  else if (!late) $(".pg", own).innerHTML = "";
  /* a use of a few words leaves the warning room to say more */
  const spare = list ? list.clientHeight - [...list.children].reduce((n, c) => n + c.offsetHeight, 0) : says ? says.clientHeight - tall(says) : 0;
  if (warn && spare > 3 * rem()) warn.classList.add("more");
  if (says) clamp(says);
}

/* ---- protection and use ---- */
function guard(box) {
  const g = D.guard, tone = g.gone ? "down" : g.years == null ? "" : g.years < 3 ? "down" : g.years < 7 ? "flag" : "up";
  const lead = g.gone ? `<b class="down">None left</b><span>${esc(g.basis || "Lapsed")}</span>` : g.until ? `<b class="${tone}">${g.years == null ? esc(g.until) : `${num(g.years, 1)}<small> years</small>`}</b><span>${g.years == null ? "" : `left, to <b>${esc(g.until)}</b>`}<small class="m">${esc(g.basis)}</small></span>` : '<b class="m">No date</b><span>of loss of exclusivity on file</span>';
  const rows = [...g.lines.map(([k, w, more]) => `<div class="st"><i class="${k}"></i><span class="el">${esc(w)}</span><small class="m">${esc(more)}</small></div>`), ...(g.last && !g.gone ? [`<div class="st"><i></i><span class="el">Last listed patent</span><small class="m">${esc(g.last)}</small></div>`] : []),
    ...g.use.map(([k, v, tip]) => pair(k, v, tip))];
  box.innerHTML = `<div class="lead">${lead}</div>${paged("guard", box, box.parentElement, rows.map((html) => ({h: 1.95 * rem(), html})), box.clientHeight - $h(box, lead)) || none("No copy, filer or Medicare record on file.")}`;
}
const $h = (box, lead) => { box.innerHTML = `<div class="lead">${lead}</div>`; return box.firstChild.offsetHeight + 6; };

/* ---- what comes next, for a drug in trials ---- */
function next(box, own) {
  const g = D.gate, r = rem(), items = [];
  let head = "";
  if (g) {
    const [lo, mid, hi] = g.values, at = (v) => 6 + 88 * ((v - lo) / (hi - lo || 1));
    head = `<div class="gate" title="${esc(g.why)}"><p><b>${esc(g.label)}</b>${g.odds ? ` <span class="m" title="${esc(g.oddsTip)}">${esc(g.odds)} ${g.first ? "approved first time" : "that it works"}, in our model</span>` : ""}</p><div class="track"><i class="l" style="left:6%;width:${(at(mid) - 6).toFixed(1)}%"></i><i class="g" style="left:${at(mid).toFixed(1)}%;width:${(94 - at(mid)).toFixed(1)}%"></i><u style="left:${at(mid).toFixed(1)}%"></u></div><div class="legs"><span><b class="down">${esc(g.fails)}</b><small class="m">if it fails</small></span><span><b>${esc(g.now)}</b><small class="m">our value now</small></span><span><b class="up">${esc(g.works)}</b><small class="m">if it works</small></span></div></div>`;
  }
  for (const q of X.next) items.push({h: 3.5 * r, html: `<button class="ev2" data-ahead="${q.i}"><span class="n mo s">${esc(q.when)}</span><span class="el"><b>${esc(q.stage)}</b> <span class="m">${esc(q.what)}</span></span>${q.size}<span class="mvs">${q.shares}</span></button>`});
  if (X.next.length) items.unshift(sub("Dated ahead", "how big, and what the shares usually do"));
  box.innerHTML = head;
  const room = box.clientHeight - (box.firstChild?.offsetHeight || 0) - 4;
  box.insertAdjacentHTML("beforeend", items.length ? paged("next", box, own, items, room) : none(g ? "No dated readout or decision on file." : "Our forecast prices no next step for this drug, and no readout is dated."));
}

/* ---- trials ---- */
const OUT = {met: ["up", "Met"], missed: ["down", "Missed"]};
const result = (q) => {
  const r = rem();
  const [tone, word] = OUT[q.outcome] || ["m", q.decision ? "Decision" : ""], said = q.quote || q.effect; return {h: (said ? 4.55 : 3.15) * r, html: out(q.url, "tr", `<span class="l1"><b class="el">${esc(q.name)}</b><span class="n s ${tone}"><b>${word}</b></span><span class="n mo s m">${esc(q.when)}</span></span><span class="l2 s m"><span class="chip ${D.kind === "pipe" ? "pipe" : ""}">${esc(q.phase || "Data")}</span><span class="el">${esc([q.what, q.n ? `${num(q.n, 0)} people` : ""].filter(Boolean).join(", "))}</span></span>${said ? `<span class="s el said">${esc(said)}</span>` : ""}`, [q.title, q.quote, q.effect].filter(Boolean).join("\n"))};
};
function studies(box, own) {
  const s = D.studies, r = rem();
  const when = (q) => (q.due ? '<span class="flag">date has passed</span>' : q.basis === "registry" ? "registry date" : q.basis === "company" ? "company\u2019s date" : "");
  const ahead = s.ahead.map((q) => ({h: 3.15 * r, html: out(q.url, "tr", `<span class="l1"><b class="el">${esc(q.name)}</b><span class="n mo s">${esc(q.when)}</span></span><span class="l2 s m"><span class="chip ${q.decision ? "fda" : D.kind === "pipe" ? "pipe" : ""}">${esc(q.decision ? "FDA" : q.phase || "Data")}</span><span class="el">${esc([q.what, q.n ? `${num(q.n, 0)} people` : ""].filter(Boolean).join(", "))}</span><span class="n">${when(q)}</span></span>`, q.title)}));
  const past = told() ? [] : s.results.map(result);
  const both = [...(ahead.length ? [sub("Ahead", `${s.aheadAll}`), ...ahead] : []), ...(past.length ? [sub("Results", `${s.resultsAll}`), ...past] : [])];
  /* few ahead leave room for the results under them; many get a page of their own */
  const fits = both.reduce((n, q) => n + q.h, 0) <= box.clientHeight || ahead.length * 3.15 * r < box.clientHeight * 0.6;
  $(".sub", own).innerHTML = `<i class="z"></i><span class="opt">${s.open} open, ${s.done} done</span>`;
  if (fits || !ahead.length || !past.length) { box.innerHTML = paged("studies", box, own, both); return; }
  if (!st.study) st.study = "ahead";
  $(".sub", own).innerHTML = `<span class="sw" role="group" aria-label="Which trials">${[["ahead", `Ahead ${s.aheadAll}`], ["past", `Results ${s.resultsAll}`]].map(([k, w]) => `<button data-study="${k}" aria-pressed="${st.study === k}">${w}</button>`).join("")}</span>`;
  box.innerHTML = paged("studies", box, own, st.study === "past" ? past : ahead);
}

/* ---- rivals ---- */
function rivals(box, own) {
  const all = D.rivals, r = rem();
  if (!all.length) { box.innerHTML = none("No rival on file at the companies covered here."); return; }
  const g = all[Math.min(st.rival, all.length - 1)], pick = all.length > 1 ? `<div class="sw dis" role="group" aria-label="Disease">${all.map((q, i) => `<button class="el" data-rival="${i}" aria-pressed="${q === g}" title="${esc(q.disease)}">${esc(q.disease)}</button>`).join("")}</div>` : `<p class="m">${esc(g.disease)}</p>`;
  const row = (q) => ({h: 1.8 * r, html: `<div class="rv" title="${esc(`${q.name}, ${q.company}${q.same ? ", acts on the same target" : ""}`)}"><span class="el"><b>${esc(q.name)}</b>${q.same ? '<i class="same"></i>' : ""}</span><span class="m s el">${esc(q.by)}</span><span class="r s">${q.status === "Marketed" ? (q.usd ? `$${q.usd >= 1000 ? `${num(q.usd / 1000, 1)}bn` : `${num(q.usd, 0)}mm`}` : '<span class="m">not split out</span>') : esc(q.status)}</span></div>`});
  const part = (words, list, n, more) => (list.length ? [sub(words, `${n}${n > list.length ? `, ${more} ${list.length}` : ""}`), ...list.map(row)] : []);
  const year = g.sold.find((q) => q.year)?.year;
  box.innerHTML = `${pick}`;
  const note = `<p class="s m foot"><i class="same"></i>same target. Only the 76 companies covered here${year ? `; sales ${year}` : ""}.</p>`;
  box.insertAdjacentHTML("beforeend", paged("rivals", box, own, [...part("Marketed for it", g.sold, g.soldAll, "largest"), ...part("In trials", g.ahead, g.aheadAll, "furthest along")], box.clientHeight - box.firstChild.offsetHeight - 2.2 * r) + note);
}

/* ---- how we value it ---- */
function value(box, own) {
  const r = rem();
  if (st.source >= 0 && D.inputs[st.source]) {
    const q = D.inputs[st.source];
    box.innerHTML = `<button class="lk m s" data-source="-1">\u2039 All inputs</button><p class="one1"><b>${esc(q.name)}</b> <span class="mo">${esc(q.value)}</span></p><p class="m s">${esc([q.of, q.kind && `${q.kind}, ${q.fact ? "a figure on file" : "an estimate"}`].filter(Boolean).join(". "))}</p><p class="why2">${esc(q.source || "No source written down.")}</p>${q.link ? `<p>${out(q.link, "ln", "Open the source")}</p>` : ""}`;
    return;
  }
  if (!D.valued && !D.inputs.length) { box.innerHTML = none("We do not value this drug on its own."); return; }
  const items = [];
  if (D.setBy.length) items.push({head: true, h: 3.1 * r, html: `<div class="setb s"><span class="m">What sets the sales</span><span class="el" title="${esc(D.setBy.map(([w, v]) => `${w} ${num(v * 100, 0)}%`).join(", "))}">${esc(D.setBy.length > 1 ? `${D.setBy[0][0]}, ${num(D.setBy[0][1] * 100, 0)}%` : D.setBy[0][0])}</span></div>`});
  if (D.rate) items.push({h: 1.8 * r, html: `<div class="in"><span class="el">Discount rate</span><span class="r mo">${esc(D.rate)}</span><span></span></div>`});
  let of = "";
  D.inputs.forEach((q, i) => {
    if (q.of !== of) { of = q.of; items.push(sub(q.of[0].toUpperCase() + q.of.slice(1))); }
    items.push({h: 1.8 * r, html: `<button class="in" data-source="${i}" title="${esc(q.source)}"><span class="el">${esc(q.name)}</span><span class="r mo">${esc(q.value)}</span><span class="s kd ${q.fact ? "" : "est"}">${esc(q.kind)}</span></button>`});
  });
  $(".sub", own).innerHTML = D.inputs.length ? '<i class="z"></i><span class="opt">press for the source</span>' : "";
  box.innerHTML = (D.valued ? "" : '<p class="m s">Not valued on its own; these are on file.</p>') + paged("value", box, own, items, box.clientHeight - (D.valued ? 0 : 1.4 * r));
}

/* ---- news ---- */
function news(box, own) {
  const r = rem(), items = D.news.map((q) => ({h: 4.7 * r, html: out(q.url, "story", `<span class="meta s"><span class="m">${esc(q.when)}</span><span class="m el">${esc(q.kind)}</span></span><span class="hl2">${esc(q.title)}</span>`, q.title)}));
  box.innerHTML = items.length ? paged("news", box, own, items) : none("No story on file names this drug.");
}
const DRAW = {sales, what, guard, next, studies, rivals, value, news};

/* ---- clicks ---- */
function click(e) {
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if ("shut" in d) { closeDrug(); return; }
  if (d.ahead) { X.open(+d.ahead); return; }
  if (d.part) { st.panel = d.part; drawDrug(); $(`[data-part=${d.part}]`, el).focus({preventScroll: true}); return; }
  const own = b.closest(".p"), key = own.dataset.p;
  if (d.turn) st.page[d.turn] = (st.page[d.turn] || 0) + +d.by;
  else if (d.study) { st.study = d.study; st.page.studies = 0; }
  else if (d.rival) { st.rival = +d.rival; st.page.rivals = 0; }
  else if (d.source) st.source = +d.source;
  else if (d.use) st.use = +d.use;
  else return;
  const again = Object.keys(d).map((k) => `[data-${k}="${d[k]}"]`).join("");
  DRAW[key]($(".fill", own), own);
  ($(again, own) || $("button", own))?.focus({preventScroll: true});
}
