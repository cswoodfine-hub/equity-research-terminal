// The Comps board's panels: the pieces every page is made of, and the Companies page's own.
// Each gives back HTML; a drawing is an empty box main.js fills once it has a size.
import {num, clamp, esc, tip, sg, cls, big, bn, med, ord, heat, list2, sc0, when, shortCo} from "./kit.js";
import {S, P, SC, K, V, A, co, cohort, engineOf, coName, colset, lb, cellOf, valOf, txt, show, upN, rated, tierOf, people, mark, metric, edited} from "./state.js";

/* ---- pieces */
export const fnd = (t) => (t ? `<p class="fnd">${t}</p>` : "");
/** A panel: its title, what sits at its right end, its finding in words, its body. */
export const pan = (id, title, end, find, body, x = "") => `<section class="p ${x}" data-p="${id}"><div class="h"><h2>${title}</h2>${end ? `<div class="end">${end}</div>` : ""}</div>${fnd(find)}${body}</section>`;
export const sw = (act, opts, cur) => `<div class="sw">${opts.map(([v, l]) => `<button data-act="${act}" data-v="${esc(v)}" aria-pressed="${v === cur}">${l}</button>`).join("")}</div>`;
export const chart = (id) => `<div class="f" data-chart="${id}"></div>`;
export const btn = (act, v, label, more = "") => `<button class="btn${more}" data-act="${act}" data-v="${esc(v)}">${label}</button>`;
/** One panel with several bodies, the reader's choice kept for each page. */
export function choice(opts, bodies) {
  const k = opts.some((o) => o[0] === S.low[S.tab]) ? S.low[S.tab] : opts[0][0];
  return `<section class="p" data-p="low"><div class="h">${sw("low", opts, k)}</div>${bodies[k]()}</section>`;
}
export const cell = (v) => `<span class="ht${num(v) ? "" : " no"}" style="${heat(v)}">${sc0(v)}</span>`;
export const scoreBar = (v) => `<span class="scb"><i><u style="width:${v || 0}%"></u></i><b>${sc0(v)}</b></span>`;
export const find = (x) => (x ? `<b class="${x.tone || ""}">${esc(x.a)}.</b> ${esc(x.s)}` : "");

/** A ranked list of bars. Rows past `n` are folded into one line that says how many, and
 *  the page's own company is always among those shown. */
export function hb(rows, o = {}) {
  const n = o.n || 18, at = rows.findIndex((r) => r.me);
  let v = rows.map((r, i) => ({...r, i: i + 1}));
  if (rows.length > n) v = at < n ? [...v.slice(0, n - 1), {gap: rows.length - n + 1}] : [...v.slice(0, n - 5), {gap: at - n + 4}, ...v.slice(at - 1, at + 2), ...(rows.length > at + 2 ? [{gap: rows.length - at - 2}] : [])];
  const sum = (r) => (r.segs || [{v: r.v}]).reduce((a, b) => a + Math.max(0, b.v || 0), 0), mx = o.max || Math.max(1e-9, ...rows.map(sum));
  const g = `${o.rank === false ? "" : "1.5rem "}${o.lw || "3.4rem"} minmax(0,1fr) ${o.vw || "4.2rem"}`;
  return `<div class="tb hbs">${v.map((r) => (r.gap ? `<div class="hb gap"><span class="m s">${r.gap} more</span></div>`
    : `<${r.act ? "button" : "div"} class="hb ${r.me ? "me" : ""}" style="grid-template-columns:${g}"${r.act ? ` data-act="${r.act}" data-v="${esc(r.val)}"` : ""}${tip(r.tip)}>${o.rank === false ? "" : `<span class="n m">${r.i}</span>`}<span class="el${o.lw ? "" : " mo"}">${esc(r.l)}</span><span class="br">${(r.segs || [{v: r.v, c: r.me ? "#62B08F" : "#4B6069"}]).map((q) => `<i style="width:${100 * Math.max(0, q.v || 0) / mx}%;background:${q.c}"></i>`).join("")}</span><span class="n ${r.tone || ""}">${r.x}</span></${r.act ? "button" : "div"}>`)).join("")}</div>`;
}

/* ---- why: each part of the score, its bar, the other's mark on it, and the fact behind it */
export function why(title, a, b, rows, finding, foot, end) {
  const wide = rows.some((r) => String(r.v).length > 4 || String(r.w).length > 4), g = `6.4rem minmax(0,1fr) ${wide ? "4.8rem 4.8rem" : "3.3rem 3.3rem"}`;
  const line = (r) => `<div class="wr" style="grid-template-columns:${g}"${tip(r.tip || r.t)}><b>${r.l}</b><span class="br"><i style="width:${clamp(r.p || 0, 0, 100)}%;background:${r.flat ? "#8B7FC7" : r.p >= 75 ? "#4C9A7A" : r.p <= 25 ? "#B4513A" : "#6B8088"}"></i>${num(r.q) && b ? `<s style="left:${clamp(r.q, 0, 100)}%"></s>` : ""}</span><span class="n">${r.v}</span><span class="n m">${b ? r.w : ""}</span><span class="wtx">${esc(r.t)}</span></div>`;
  return pan("why", title, end || "", finding, `<div class="tb wy"><div class="wr hd" style="grid-template-columns:${g}"><span></span><span></span><span class="r a1">${esc(a)}</span><span class="r el a2">${esc(b || "")}</span></div>${rows.map(line).join("")}</div>${foot || ""}`);
}
const IN_WORDS = {Works: "effect", Safe: "safety", Cheap: "price", Drugs: "number of drugs", "Per $1 R&D": "value for its R&D", "Next year": "events next year", Balance: "balance sheet"};
export function versus(rows, b) {
  if (!b) return "";
  const said = (r) => IN_WORDS[r.l] || r.l.toLowerCase();
  const d = rows.filter((r) => num(r.p) && num(r.q) && Math.abs(r.p - r.q) >= 8).sort((x, y) => Math.abs(y.p - y.q) - Math.abs(x.p - x.q));
  const up = d.filter((r) => r.p > r.q).slice(0, 2).map(said), dw = d.filter((r) => r.p < r.q).slice(0, 2).map(said);
  if (!up.length && !dw.length) return `<b>Level with ${esc(b)}</b> on every part.`;
  return (up.length ? `<b class="up">Ahead of ${esc(b)}</b> on ${list2(up)}` : "") + (up.length && dw.length ? ", " : "") + (dw.length ? `<b class="down">${up.length ? "behind" : `Behind ${esc(b)}`}</b> on ${list2(dw)}` : "") + ".";
}
export const compared = (t) => (t !== S.t ? btn("focus", t, `Open ${t}`) + btn("clear", "", `Back to ${S.t}`) : "");

/* ---- Companies */
export const PILLAR = {growth: "Growth", profitability: "Profit", balance_sheet: "Balance", pipeline: "Pipeline", durability: "Patents", funding: "Cash", value: "Cheap"};
const business = (p) => (SC.method.pillars[p] || {}).kind === "business";
const score = (t, p) => ((SC.companies[t] || {}).pillars[p] || {}).score;

/** What the page says of the open company in a sentence each: strength, price, worth, views. */
export function findings() {
  const T = S.t, s = SC.companies[T], set = colset(), st = V.table.stats, r = s.rank ? s.rank / s.ranked_of : null;
  const pil = Object.entries(s.pillars).filter(([p, q]) => business(p) && num(q.score)).sort((a, b) => b[1].score - a[1].score);
  const best = pil.filter(([, q]) => q.score >= 70).slice(0, 2).map(([p]) => (PILLAR[p] || p).toLowerCase()), worst = pil.filter(([, q]) => q.score <= 35).slice(-1).map(([p]) => (PILLAR[p] || p).toLowerCase());
  const strong = best.length || worst.length ? `${best.length ? `Best on ${list2(best)}` : ""}${best.length && worst.length ? ", " : ""}${worst.length ? `${best.length ? "weakest" : "Weakest"} on ${worst[0]}` : ""}.` : "Close to average on every measure.";
  const pc = V.primary && V.primary.colId, own = pc && valOf(T, pc), mid = pc && (st[pc] || {}).median, gap = num(own) && num(mid) && mid > 0 ? own / mid - 1 : null;
  // A yield runs the other way from a multiple: higher is cheaper.
  const dear = gap === null ? 0 : pc === "fcf_yield" ? -gap : gap;
  const price = gap === null ? {a: "No shared multiple", s: "Too little on file to compare it with peers."}
    : {a: Math.abs(gap) < 0.15 ? "In line with peers" : dear > 0 ? "Expensive" : "Cheap", tone: Math.abs(gap) < 0.15 ? "" : dear > 0 ? "down" : "up", s: `${txt(pc, own)} ${K.proseLabel(pc)}. Peers trade at ${txt(pc, mid)}.`};
  const f = implied(set), vs = f.r.map((x) => x.v), lo = Math.min(...vs), hi = Math.max(...vs), d2 = (v) => big(v, Math.abs(v) < 10 ? 2 : 0);
  const worth = vs.length ? {a: vs.length > 1 ? `$${d2(lo)} to $${d2(hi)}` : `$${d2(lo)}`, tone: lo > f.px ? "up" : hi < f.px ? "down" : "",
    s: `The share is $${big(f.px)}. ${hi < f.px ? "Every peer multiple puts it lower." : lo > f.px ? "Every peer multiple puts it higher." : "Its peers' multiples fall on both sides."}`}
    : {a: "Cannot be worked out", s: "It has no sales or earnings that a peer multiple can be put on."};
  const un = upN(T), ua = valOf(T, "pt_upside"), sees = (v) => (Math.abs(v) < 0.05 ? "about the price" : v <= -1 ? "below zero" : sg(v));
  const view = {a: num(un) ? `Novatalis: ${sees(un)}` : num(ua) ? `Analysts: ${sees(ua)}` : "No view on file", tone: !num(un) || !rated(T) ? "" : un >= 0.15 ? "up" : un <= -0.15 ? "down" : "",
    s: `${num(ua) ? `Analysts say ${sg(ua)}` : "No analyst target on file"}${num(un) ? ` over 12 months${rated(T) ? "" : ". Our value is not rated"}` : ""}.`};
  return {strong: {a: s.rank ? `${ord(s.rank)} of ${s.ranked_of}` : "Not ranked", s: strong, tone: r === null ? "" : r <= 0.5 ? "up" : "down"}, price, worth, view};
}

export function mapKey() {
  if (S.map === "score") return `<div class="key"><span><i style="background:#75888E"></i>every score on file</span><span><i style="border:1.5px solid #75888E"></i>some missing</span><span>bigger: larger market value</span></div>`;
  if (S.map === "ups") return `<div class="key"><span><i style="background:#75888E"></i>rated</span><span><i style="border:1.5px dashed #75888E"></i>our value not rated</span><span>on the line, we agree with analysts</span></div>`;
  return `<div class="key"><span>dashed: median of those drawn</span><span>bigger: larger market value</span></div>`;
}

/** Where the company sits among its peers on each measure, one strip a measure. */
export function strips() {
  const st = V.table.stats, rows = V.table.rows, own = rows.find((r) => r.isFocal);
  const pts = (d) => (Math.abs(d) > 999 ? (d > 0 ? "&gt;999pt" : "&lt;−999pt") : `${d >= 0 ? "+" : "−"}${Math.abs(d).toFixed(0)}pt`);
  const line = (id) => {
    const c = K.COLUMN_BY_ID[id], s = st[id], f = own.cells[id], ok = f.status === "ok" && num(f.v), pe = rows.filter((r) => !r.isFocal && !r.excluded && r.cells[id].status === "ok" && num(r.cells[id].v));
    const vals = pe.map((r) => r.cells[id].v).concat(ok ? [f.v] : []);
    if (!vals.length) return "";
    const lo = Math.min(...vals), hi = Math.max(...vals), x = (v) => 3 + 94 * (hi > lo ? (v - lo) / (hi - lo) : 0.5), has = s && num(s.median) && s.n > 1, dv = ok && has ? f.vsMedian : null;
    const good = !num(dv) || c.dir === "n" ? "m" : (c.dir === "+") === (dv > 0) ? "up" : "down", rk = ok ? 1 + pe.filter((r) => r.cells[id].v > f.v).length : null;
    const off = !ok || !has ? "" : c.unit === "%" ? pts((f.v - s.median) * 100) : num(dv) ? sg(dv) : "";
    return `<button class="sr${S.metric === id ? " on" : ""}" data-act="metric" data-v="${id}"${tip(`${c.label}: ${show(S.t, id)}. ${s && num(s.median) ? `Peer median ${txt(id, s.median)}, middle half ${txt(id, s.p25)} to ${txt(id, s.p75)}, ${s.n} peers.` : ""} ${c.tooltip}`)}><span class="el">${lb(id)}</span><span class="st">${s && num(s.p25) ? `<em style="left:${x(s.p25)}%;width:${x(s.p75) - x(s.p25)}%"></em>` : ""}${pe.map((r) => `<i class="${r.ticker === S.cmp ? "x1" : ""}" style="left:${x(r.cells[id].v)}%"></i>`).join("")}${s && num(s.median) ? `<s style="left:${x(s.median)}%"></s>` : ""}${ok ? `<u style="left:${x(f.v)}%"></u>` : ""}</span><span class="n">${show(S.t, id)}</span><span class="n ${good}">${off}</span><span class="n m">${rk ? `${rk}/${pe.length + 1}` : ""}</span></button>`;
  };
  return `<div class="tb" data-fit="1.5"><div class="sr hd"><span>white line: median</span><span></span><span class="r">${S.t}</span><span class="r">to median</span><span class="r">rank</span></div>${colset().strips.map(line).join("")}</div>`;
}

/** What the share would be at its peers' multiples, beside our range and the analysts'. */
export function implied(set) {
  const f = co(S.t), px = f.market.price, m = f.model || {}, pt = (f.street || {}).price_target, r = [], short = [];
  for (const id of set.field) {
    const b = K.bridge(f, A.setRows, {colId: id}, A.ctx);
    if (b.enabled && num(b.V) && b.range && b.peerN >= 3) r.push({l: K.COLUMN_BY_ID[id].label, s: `${txt(id, b.M)} · ${b.peerN} peers`, lo: b.range[0], hi: b.range[1], v: b.V, d: b.description});
    else short.push(K.COLUMN_BY_ID[id].label);
    if (r.length === 4) break;
  }
  const own = [], [lo, hi] = m.range_today || [];
  if (m.state === "modelled") own.push({l: "Novatalis", s: rated(S.t) ? tierOf(S.t) : "not rated", lo, hi, v: m.fair_value_per_share, dot: m.forward_12m, c: "nv", d: `Our value today ${big(m.fair_value_per_share)}, range ${big(lo)} to ${big(hi)}. The ring is our 12-month value, ${big(m.forward_12m)}, the figure at the right.`});
  if (pt && num(pt.value)) own.push({l: "Analysts", s: `${Object.values(pt.ratings || {}).reduce((a, b) => a + (b || 0), 0)} analysts`, lo: pt.low, hi: pt.high, v: pt.value, c: "an", d: `Consensus 12-month target ${big(pt.value)}, low ${big(pt.low)}, high ${big(pt.high)}, ${pt.as_of}.`});
  const yr = f.market.range_52w;
  if (yr) own.push({l: "Past year", s: "trading range", lo: yr.low, hi: yr.high, v: null, c: "yr", d: `Lowest and highest close of the last 52 weeks: ${big(yr.low)} to ${big(yr.high)}.`});
  return {r, own, px, short};
}
export function field() {
  const {r, own, px, short} = implied(colset()), all = [...r, ...own];
  if (!num(px)) return `<p class="empty">No price on file for ${S.t}.</p>`;
  const xs = all.flatMap((o) => [o.lo, o.hi, o.v, o.dot]).filter((v) => num(v) && v > 0).concat(px);
  const hi = Math.min(Math.max(...xs), Math.max(px * 3.2, ...own.flatMap((o) => [o.v, o.dot]).filter(num))) * 1.001, lo = Math.max(0, Math.min(...xs) * 0.85), x = (v) => clamp(100 * (v - lo) / (hi - lo), 0, 100);
  const row = (o) => {
    const v = o.dot ?? o.v;
    return `<div class="ff ${o.c || ""}"${tip(o.d)}><span>${o.l}<small>${o.s}</small></span><span class="z">${num(o.lo) && num(o.hi) ? `<i style="left:${x(o.lo)}%;width:${Math.max(0.8, x(o.hi) - x(o.lo))}%"></i>` : ""}${num(o.v) ? `<s style="left:${x(o.v)}%"></s>` : ""}${num(o.dot) ? `<u style="left:${x(o.dot)}%"></u>` : ""}</span><span class="n">${o.c === "yr" ? "" : big(v)}</span><span class="n ${o.c === "nv" && !rated(S.t) ? "m" : cls(num(v) ? v / px - 1 : null)}">${num(v) ? sg(v / px - 1) : ""}</span></div>`;
  };
  return `<div class="ffb"><div class="pxs"><div class="pxl" style="left:${x(px)}%"></div><div class="pxt" style="left:${clamp(x(px), 14, 86)}%">price ${big(px)}</div></div>${r.map(row).join("") || `<div class="empty">No peer multiple gives ${S.t} a value: ${short.join(", ")} need earnings, sales or a debt figure it does not have.</div>`}${r.length && own.length ? '<div class="sep"></div>' : ""}${own.map(row).join("")}</div>`;
}

/** What the scorecard holds for and against the company, then the analysts' own moves. */
export function words() {
  const s = SC.companies[S.t], M = SC.method, label = (p) => esc((M.pillars[p] || {}).label || "");
  const row = (x, up) => `<div class="pn"${tip(x.source)}><span class="${up ? "up" : "down"} mo">${up ? "+" : "−"}</span><span>${esc(x.text)}</span><span class="tg">${label(x.pillar)}</span></div>`;
  const placeOf = (m) => (m.place ? `, ${/^\d+$/.test(m.place) ? `${ord(+m.place)} of ${m.n}` : esc(m.place)}` : "");
  const more = s.positives.length + s.negatives.length < 3 ? Object.entries(s.pillars).flatMap(([p, q]) => (q.metrics || []).filter((m) => m.text).map((m) => `<div class="pn"${tip(m.source || "")}><span class="m mo">·</span><span>${esc((M.metrics[m.id] || {}).label || m.id)} <b class="mo">${esc(m.text)}</b>${placeOf(m)}</span><span class="tg">${label(p)}</span></div>`)).join("") : "";
  const loe = (s.exclusivity_losses || []).slice(0, 1).map((x) => `<div class="pn"><span class="flag mo">!</span><span>${esc(x.asset)} loses exclusivity ${esc(when(x.date))}, ${esc(x.share_text || "")} of sales</span><span class="tg">Durability</span></div>`).join("");
  const rev = ((co(S.t).detail || {}).revisions || []).filter((x) => num(x.first_value) && x.first_value !== 0 && num(x.value)).slice(0, 3);
  const one = (x) => {
    const d = x.value / x.first_value - 1, loss = x.first_value < 0, turn = x.value > x.first_value ? "better" : x.value < x.first_value ? "worse" : "same", target = x.metric === "PriceTarget";
    return `<div${tip(`${target ? "Price target" : x.metric + " " + x.period}: ${big(x.first_value, 2)} on ${x.first_as_of}, ${big(x.value, 2)} on ${x.as_of}.`)}><b class="mo">${big(x.value, 2)}</b> <span class="mo ${cls(loss ? x.value - x.first_value : d)}">${loss ? turn : sg(d)}</span><div class="s m">${target ? "12-month target" : "EPS " + esc(x.period)}</div></div>`;
  };
  return `<div class="tb" data-words><p class="lede">${esc(s.sentence)}</p>${s.positives.map((x) => row(x, 1)).join("")}${s.negatives.map((x) => row(x, 0)).join("")}${!s.positives.length && !s.negatives.length ? '<p class="m">Nothing it does sits in the best or worst quarter of its group.</p>' : ""}${more}${loe}</div>`
    + (rev.length ? `<div class="rev"><p class="s m">Analysts' estimates since ${when(rev[0].first_as_of).replace(/ \d+$/, "")}</p><div>${rev.map(one).join("")}</div></div>` : "");
}

/** The ranked board: the group's companies on every score, the price beside them. */
export function board() {
  const id = cohort(S.t), sc = SC.cohorts[id], all = people(), pil = sc.pillars.map((p) => p.id).filter(business);
  const g = `1.7rem 3.5rem minmax(4.4rem,1fr) repeat(${pil.length},minmax(0,${{big_pharma: "4.7rem", commercial: "5rem", clinical: "6rem"}[id]})) .3rem minmax(0,4.4rem) minmax(4.6rem,5.4rem) minmax(4.3rem,5.1rem)`;
  const by = {rank: (t) => -(SC.companies[t].rank || 99), value: (t) => SC.companies[t].value, nov: upN, ana: (t) => valOf(t, "pt_upside"), ...Object.fromEntries(pil.map((p) => [p, (t) => score(t, p)]))};
  const key = by[S.sort] ? S.sort : "rank", at = (t) => (num(by[key](t)) ? by[key](t) : -1e9), rows = [...all].sort((a, b) => at(b) - at(a));
  const head = (k, l, t, c = "tc") => `<button class="${c}${key === k ? " so" : ""}" data-act="sort" data-v="${k}"${tip(t)}>${l}</button>`;
  const heads = `<div class="tr hd sup" style="grid-template-columns:${g}"><span style="grid-column:3/span ${1 + pil.length}">The business, scored 0 to 100</span><span></span><span style="grid-column:span 3">The share</span></div><div class="tr hd bg" style="grid-template-columns:${g}">${head("rank", "#", "Rank on business strength", "r")}<span></span>${head("rank", "Strength", "The average of the scores to its right", "tl")}${pil.map((p) => head(p, PILLAR[p] || p, `${SC.method.pillars[p].label}, 0 to 100 within the group`)).join("")}<span></span>${head("value", "Cheap", "Lower multiples score higher. Not part of strength.")}${head("nov", "Novatalis", "Our 12-month value against the price. Grey: our value is not rated.", "r")}${head("ana", "Analysts", "The consensus 12-month target against the price", "r")}</div>`;
  const row = (t) => {
    const s = SC.companies[t], un = upN(t), ua = by.ana(t);
    return `<button class="tr ${mark(t)}" data-act="cmp" data-v="${t}" style="grid-template-columns:${g}"${tip(`${coName(t)}. ${s.sentence}`)}><span class="n m">${s.rank || "–"}</span><b class="mo">${t}</b>${scoreBar(s.score)}${pil.map((p) => cell(score(t, p))).join("")}<span></span>${cell(s.value)}<span class="n ${rated(t) ? cls(un) : "m"}">${num(un) && un <= -1 ? "below 0" : sg(un)}</span><span class="n ${cls(ua)}">${sg(ua)}</span></button>`;
  };
  const s = SC.companies[S.t], said = findings().strong.s, l = sc.ranked[0];
  const lead = !l ? "" : l === S.t ? `<b class="up">${esc(shortCo(coName(l)))} is the strongest of ${sc.ranked.length} ${esc(sc.noun)}.</b> ${esc(said)}` : `<b class="up">${esc(shortCo(coName(l)))} is the strongest.</b> ${S.t} is ${s.rank ? `${ord(s.rank)} of ${s.ranked_of}. ${esc(said)}` : "not ranked."}`;
  return pan("board", "The ranked board", `<span class="hint">press any company to see why</span>${btn("drop", "how", "How it is scored", " ddn")}`, lead, `<div class="tb">${heads}${rows.map(row).join("")}</div>`, "wide");
}

export function whyCompany(t) {
  const sc = SC.cohorts[cohort(S.t)], s = SC.companies[t], b = t !== S.t ? S.t : sc.ranked[0] === t ? sc.ranked[1] : sc.ranked[0], o = SC.companies[b] || {pillars: {}};
  const facts = (p) => ((s.pillars[p] || {}).metrics || []).filter((m) => m.text).slice(0, 3).map((m) => `${(SC.method.metrics[m.id] || {}).label || m.id} ${m.text}${m.place ? `, ${/^\d+$/.test(m.place) ? ord(+m.place) : m.place} of ${m.n}` : ""}`);
  const rows = Object.keys(s.pillars).filter(business).map((p) => {
    const f = facts(p), q = (o.pillars[p] || {}).score;
    return {l: PILLAR[p] || p, p: s.pillars[p].score, q, v: sc0(s.pillars[p].score), w: sc0(q), t: f.slice(0, 2).join(" · ") || "Not enough on file to score", tip: f.join(". ")};
  });
  const vs = versus(rows, b), mu = colset().strips.filter((id) => K.COLUMN_BY_ID[id].unit === "×" && num(valOf(t, id))).slice(0, 3).map((id) => `${lb(id)} ${show(t, id)}`);
  if (num(s.value)) rows.push({l: "Cheap", p: s.value, q: o.value, v: sc0(s.value), w: sc0(o.value), t: (mu.join(" · ") || "Multiples not on file") + ". Not part of strength"});
  return why(s.rank ? `Why ${t} is ${ord(s.rank)}` : `${t}, not ranked`, t, b, rows, vs, b ? `<div class="key"><span>white mark: ${b}</span><span>hover a line for more</span></div>` : "", compared(t));
}

/** Every peer on every measure of a preset, sorted by any heading. */
export function fullTable() {
  const pre = S.preset || colset().preset, cols = K.PRESET_BY_ID[pre].columns, st = V.table.stats, rows = V.table.rows.slice();
  if (S.tsort) { const v = (r) => (r.cells[S.tsort] && num(r.cells[S.tsort].v) ? r.cells[S.tsort].v : -1e15); rows.sort((a, b) => v(b) - v(a)); }
  const g = `minmax(7rem,15rem) 3.6rem repeat(${cols.length},minmax(0,1fr))`;
  const ce = (r, id) => {
    const c = r.cells[id], d = K.COLUMN_BY_ID[id], p = c.pct, ok = c.status === "ok" && num(c.v);
    const col = !ok || !num(p) ? "" : d.dir === "n" || id === "pipeline_rnpv" ? `background:color-mix(in oklab,#5A7F8C ${Math.round(Math.abs(p - 50) * 0.9)}%,transparent)` : heat(d.dir === "+" ? p : 100 - p);
    return `<span class="ht v" style="${col}"${tip(c.reason || (c.flags && c.flags.length ? "Read with care: " + c.flags.join(", ").replace(/_/g, " ") : ""))}>${c.status === "ok" ? (ok ? txt(id, c.v) : esc(c.text)) : c.status === "nm" ? "n.m." : c.status === "nb" ? "no burn" : "—"}</span>`;
  };
  const foot = (l, f) => `<div class="tr med" style="grid-template-columns:${g}"><span>${l}</span><span></span>${cols.map((id) => `<span class="n v">${st[id] ? f(id, st[id]) : ""}</span>`).join("")}</div>`;
  return pan("table", "Every peer, every measure", `${V.header ? `<span class="hint">${esc(V.header.peerSet.full)} · press a heading to sort</span>` : ""}${sw("preset", K.PRESETS.filter((p) => p.id !== "custom").map((p) => [p.id, p.label]), pre)}`, "",
    `<div class="tb"><div class="tr hd" style="grid-template-columns:${g}"><span>Company</span><span></span>${cols.map((id) => `<button class="r v${S.tsort === id ? " so" : ""}" data-act="tsort" data-v="${id}"${tip(K.COLUMN_BY_ID[id].tooltip)}>${K.COLUMN_BY_ID[id].label}</button>`).join("")}</div>${rows.map((r) => `<button class="tr ${mark(r.ticker)}" data-act="cmp" data-v="${r.ticker}" style="grid-template-columns:${g}"><span class="el">${esc(r.name)}</span><b class="mo">${r.ticker}</b>${cols.map((id) => ce(r, id)).join("")}</button>`).join("")}${foot("Median", (id, s) => (num(s.median) ? txt(id, s.median) : ""))}${foot("Peers with a value", (id, s) => (num(s.n) ? s.n : ""))}</div><div class="key"><span>green better, red worse than the other peers</span><span>blue-grey: far from the middle on a measure with no better end, such as a multiple</span></div>`, "big1 wide");
}

export function peersDrop() {
  const inSet = new Set(A.setRows.map((r) => r.ticker)), groups = [["pharma", "Big pharma"], ["biotech", "Biotech"], ["cellgene", "Cell and gene"]];
  return [`Peers of ${S.t}, ${inSet.size}`, `<p class="m s">Press a company to add it or take it out. The medians and the values at peers' multiples follow, here and on the Forecast tab. The ranked board keeps its fixed group.${edited() ? ` ${btn("reset", "", "Back to the usual set")}` : ""}</p><div class="scr">${groups.map(([e, l]) => `<h3 class="m">${l}</h3><div class="chips">${P.companies.filter((c) => c.engine === e && c.ticker !== S.t).map((c) => `<button class="btn${inSet.has(c.ticker) ? " on" : ""}" data-act="peer" data-v="${c.ticker}" aria-pressed="${inSet.has(c.ticker)}"${tip(c.name)}><span class="mo">${c.ticker}</span></button>`).join("")}</div>`).join("")}</div>`];
}
