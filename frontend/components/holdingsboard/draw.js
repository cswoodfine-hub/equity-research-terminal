// Every panel and card as text: the data and a size in, HTML or SVG out. main.js puts it on
// the page and node --test draws all of it (frontend/tests/holdingsboard).
import {D, A, R, TH, T, S, E, MO, CASH, GOLD, UP, DOWN, OURS, dm, my, back, last, cl, pc, gb, px, sym, hid, heat, bad, path,
  filled, nice, nth, squares, sorted, covered, against, said, callTone, results, steps} from "./core.js";

export const sw = (id, options, on) => `<div class="sw" data-sw="${id}" role="group">${options.map(([k, l]) =>
  `<button data-v="${k}" aria-pressed="${k === on}">${l}</button>`).join("")}</div>`;
const svg = (W, H, inside, more = "") => `<svg width="${W}" height="${H}" ${more}>${inside}</svg>`;
const stat = ([b, s, k = ""]) => `<div class="st"><b class="${k}">${b}</b><span>${s}</span></div>`;

export function bar() {
  const cov = covered(), z = A.small, out = [];
  if (hid()) out.push([R.length, "holdings, amounts hidden"], [pc(A.ret), `made on the money put in since ${dm(A.since)}`, cl(A.ret)]);
  else out.push([gb(A.total), "account value"], [gb(A.gain, true), `made on ${gb(A.put)} put in since ${dm(A.since)}`, cl(A.gain)]);
  for (const [k, g, r] of A.bench) out.push([hid() ? pc(r) : `${gb(g, true)} <i>${pc(r)}</i>`, `the same money in ${E(k)}`, cl(g)]);
  if (A.cash != null) out.push([pc(A.cash / A.total, 1, false), hid() ? "in cash" : `in cash, ${gb(A.cash)}`]);
  if (A.top3 != null && R.length > 3) out.push([pc(A.top3, 0, false), "of invested in the top three"]);
  if (z.n) out.push([`${z.n} <i>of ${R.length}</i>`, `${hid() ? "small holdings" : `under ${gb(z.under)}`}, ${pc(z.share, 0, false)} together`]);
  out.push([`${cov.length} <i>of ${R.length}</i>`, `covered by Novatalis${cov.length ? `, ${pc(cov.reduce((s, r) => s + r.w, 0), 0, false)}` : ""}`]);
  return out.map(stat).join("") + `<div class="ctl"><span class="m s mo">Trading 212, ${D.read}</span>${
    sw("amt", [["gbp", sym(A.cur).trim()], ["pct", `Hide ${sym(A.cur).trim()}`]], S.amt)}<button class="lk" data-lock>Lock</button></div>`;
}

/* ---- the trades from the terminal ---- */
const spread = (vals) => { const lo = Math.min(...vals), hi = Math.max(...vals); return [lo, hi === lo ? lo + 1 : hi]; };
export function tradeSvg(t, W, H, big) {
  const a = t.s;
  if (a.length < 2 || W < 20 || H < 12) return big ? '<p class="none">No daily prices could be read for this one.</p>' : "";
  const v = a.map((p) => p[1]), P = big ? 24 : 7, L = big ? 64 : 2, Rr = big ? 96 : 5, B = big ? 20 : 0;
  const [lo, hi] = spread([...v, t.entry, ...t.marks.map((m) => m[1])]);
  const x = (i) => L + (i * (W - L - Rr)) / (a.length - 1), y = (q) => P + (H - B - 2 * P) * (1 - (q - lo) / (hi - lo));
  const at = (d) => { const i = a.findIndex((p) => p[0] >= d); return i < 0 ? a.length - 1 : i; };
  const i0 = at(t.at), c = t.mv < 0 ? DOWN : UP, id = `tg${t.t}${big ? 1 : 0}`.replace(/\W/g, ""), seg = v.slice(i0), xs = (i) => x(i + i0);
  let o = `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".35"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs>` +
    `<path d="${path(seg, xs, y)}L${x(a.length - 1)} ${H - B}L${x(i0)} ${H - B}Z" fill="url(#${id})"/><path d="${path(v.slice(0, i0 + 1), x, y)}" fill="none" stroke="#50646c" stroke-width="1.3"/>` +
    `<path d="${path(seg, xs, y)}" fill="none" stroke="${c}" stroke-width="${big ? 2 : 1.6}" stroke-linejoin="round"/><line x1="${L}" x2="${W - Rr}" y1="${y(t.entry)}" y2="${y(t.entry)}" stroke="${GOLD}" stroke-dasharray="3 3"/>`;
  let near = -999;
  for (const [d, q, k] of t.marks) {
    const X = x(at(d)), Y = y(q), r = big ? 5 : 3.8;
    o += k === "b" ? `<circle cx="${X}" cy="${Y}" r="${r}" fill="${GOLD}"/>`
      : `<circle cx="${X}" cy="${Y}" r="${r}" fill="#0C1417" stroke="${k === "s" ? DOWN : GOLD}" stroke-width="1.8" ${k === "w" ? 'stroke-dasharray="2 1.5"' : ""}/>`;
    if (big && X - near > 90) {
      near = X;
      const side = X > W - Rr - 60 ? "end" : X < L + 60 ? "start" : "middle";
      o += `<text x="${X}" y="${Y + (k === "s" ? -10 : Y > H - B - 26 ? -10 : 20)}" text-anchor="${side}" class="t">${k === "s" ? "sold" : k === "w" ? "wanted" : "bought"} ${px(q, t.cur)}</text>`;
    }
  }
  if (big) {
    o += months(a.map((p) => p[0]), x, H - 4, W - Rr) + `<text x="${W - Rr + 8}" y="${y(last(v)) + 4}" class="b" style="fill:${c}">${px(last(v), t.cur)}</text>`;
    for (const q of [lo, hi]) o += `<text x="${L - 8}" y="${y(q) + 4}" text-anchor="end">${px(q, t.cur)}</text>`;
  }
  return svg(W, H, o);
}
/** A month's name where it starts, left out where it would touch the one before. */
function months(d, x, y, end) {
  let o = "", held = -99;
  for (let i = 1; i < d.length; i++) {
    if (d[i].slice(0, 7) === d[i - 1].slice(0, 7) || x(i) > end - 24 || x(i) - held < 34) continue;
    held = x(i);
    const m = +d[i].slice(5, 7);
    o += `<text x="${held}" y="${y}">${MO[m - 1]}${m === 1 ? ` ${d[i].slice(0, 4)}` : ""}</text>`;
  }
  return o;
}
export function trades(fit) {
  const n = D.tr.length, pages = Math.max(1, Math.ceil(n / fit)), at = Math.min(S.tp, pages - 1);
  const rows = D.tr.map((t, i) => ({t, i})).slice(at * fit, (at + 1) * fit);
  const turn = pages > 1 ? `<button class="lk" data-page="${(at + pages - 1) % pages}" aria-label="Earlier trades">‹</button><span>${at * fit + 1} to ${Math.min(n, (at + 1) * fit)} of ${n}</span><button class="lk" data-page="${(at + 1) % pages}" aria-label="More trades">›</button>` : "since each one's price";
  const said1 = (m) => (m && m.f12 != null ? `Novatalis ${said(m.f12, m.px)}${m.tgt ? `, analysts ${pc(against(m.tgt, m.px), 0)}` : ""}, 12 months` : "");
  return `<div class="h"><h2>Trades from the terminal</h2><span class="end">${turn}</span></div>` + (rows.length ? rows.map(({t, i}) => {
    const placed = t.k === "placed";
    return `<button class="tc" style="--c:${placed ? UP : GOLD}" data-tr="${i}"><div><div class="k">${placed ? "Placed" : "Not placed"}<b>${E(t.t)}</b> <span class="m ve">${E(t.v)}</span></div><q>${E(t.why) || "No reason written."}</q>${
      [...steps(t), said1(t.m)].filter(Boolean).map((l) => `<small>${E(l)}</small>`).join("")}</div><div class="tr"><div class="mv">${t.pph == null ? "" : `<span class="m s">PPH ${pc(t.pph)}</span>`}<b class="${cl(t.mv)}">${t.mv == null ? '<span class="m s">no price</span>' : pc(t.mv)}</b></div><div class="f" data-plot="${i}"></div></div></button>`;
  }).join("") : '<p class="none">No trade recorded yet. One placed on the terminal\'s read, or wanted and not placed, is listed here with its reason.</p>');
}

/* ---- the account by day ---- */
/** The lines drawn, cut to the window and set to 100 on its first day where they are an index. */
export function lines() {
  const h = D.h, inCash = S.ch === "v";
  let from = h.i.findIndex((v) => v != null);
  if (from < 0 || inCash) from = Math.max(0, h.v.findIndex((v) => v > 0));
  if (S.win !== "all") from = Math.max(from, h.d.findIndex((d) => d >= back(D.today, S.win === "m1" ? 30 : 91)));
  from = Math.min(from, h.d.length - 2);
  const cut = (a) => filled(a).slice(from), re = (a) => { const b = cut(a); return b.map((v) => (v / b[0]) * 100); };
  const all = inCash ? [["Account", cut(h.v), "#E8EDEA", 2.2], ["Put in", cut(h.c), GOLD, 1.4, 1], ["S&P 500", cut(h.s), "#8FA3AB", 1.4]]
    : [["You", re(h.i), "#E8EDEA", 2.4], ["S&P 500", re(h.si), "#8FA3AB", 1.4], ["PPH", re(h.pi), UP, 1.5]];
  return {from, d: h.d.slice(from), L: all.filter((l) => l[1].every((v) => Number.isFinite(v)))};
}
export function acctHead() {
  const g = D.h && lines(), inCash = S.ch === "v";
  if (!g || !g.L.length) return `<div class="h"><h2>Account</h2></div><p class="none">Trading 212 did not give the account's history just now.</p>`;
  const age = D.h.d.length ? (Date.parse(last(D.h.d)) - Date.parse(D.h.d[0])) / 864e5 : 0;
  const windows = [["m1", "1 month", 30], ["m3", "3 months", 91], ["all", "All", 0]].filter((w) => !w[2] || age > w[2]);
  const lead = inCash ? (hid() ? '<span class="m s">today = 100%</span>' : `<span class="mo big">${gb(A.total)}</span>`)
    : `<span class="mo big">${last(g.L[0][1]).toFixed(1)}</span><span class="m s">from 100 on ${dm(g.d[0])}</span>`;
  const out = D.h.left.length ? `<span class="m s" data-tip="No matching price series for ${E(D.h.left.join(", "))}">${D.h.left.length} not in the line</span>` : "";
  return `<div class="h"><h2>Account</h2>${lead}${out}<span class="end">${sw("ch", [["i", "Per 100"], ["v", hid() ? "Size" : A.cur === "GBP" ? "In pounds" : "In money"]], S.ch)}${windows.length > 1 ? sw("win", windows, S.win) : ""}</span></div><div class="f"></div>`;
}
/** The account's picture, with what the pointer needs to read it. */
export function acctPlot(W, H, u) {
  const {from, d, L: LN} = lines(), inCash = S.ch === "v", L = inCash ? u * 4.2 : u * 2.9, Rr = u * 9.6, B = u * 2.9, e = W - Rr;
  const all = LN.flatMap((l) => l[1]);
  let [lo, hi] = spread(all);
  const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
  const x = (i) => L + (i * (e - L)) / (d.length - 1), y = (v) => 4 + (H - B - 6) * (1 - (v - lo) / (hi - lo)), base = H - B;
  const share = inCash && hid(), step = share ? A.total * nice((hi - lo) / A.total, 4) : nice(hi - lo, 4);
  const tick = (v) => (share ? `${Math.round((v / A.total) * 100)}%` : inCash ? (hi >= 1e4 || step >= 1000 ? `${+(v / 1000).toFixed(1)}k` : v.toLocaleString("en-GB")) : +v.toFixed(1));
  let o = '<defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#E8EDEA" stop-opacity=".16"/><stop offset="1" stop-color="#E8EDEA" stop-opacity="0"/></linearGradient><filter id="bl"><feGaussianBlur stdDeviation="5"/></filter></defs>';
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) o += `<line x1="${L}" x2="${e}" y1="${y(v)}" y2="${y(v)}" stroke="${!inCash && Math.abs(v - 100) < 1e-6 ? "#3A5058" : "#1F2E33"}"/><text x="${L - 7}" y="${y(v) + 4}" text-anchor="end">${tick(v)}</text>`;
  LN.forEach(([, a, c, w, stepped], j) => {
    const p = stepped ? a.map((v, i) => (i ? `H${x(i).toFixed(1)}V${y(v).toFixed(1)}` : `M${x(0)} ${y(v)}`)).join("") : path(a, x, y);
    if (!j) o += `<path d="${p}L${e} ${base}L${L} ${base}Z" fill="url(#ag)"/><path d="${p}" fill="none" stroke="#fff" stroke-width="5" opacity=".28" filter="url(#bl)"/>`;
    o += `<path class="ln1" pathLength="1" d="${p}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round"/>`;
  });
  // The names at the ends, pushed apart, and kept above the row of money in and out.
  const ends = LN.map((l) => [y(last(l[1])), l]).sort((a, b) => a[0] - b[0]), gap = u * 1.25;
  let prev = -99;
  const tops = ends.map(([Y]) => (prev = Math.max(Y + 4, prev + gap)));
  for (let i = tops.length - 1, floor = base - 4; i >= 0; i--) { tops[i] = Math.min(tops[i], floor); floor = tops[i] - gap; }
  ends.forEach(([Y, [k, a, c]], i) => {
    o += `<path d="M${e + 3} ${Y}L${e + 12} ${tops[i] - 4}" stroke="${c}" opacity=".5"/><text x="${e + 15}" y="${tops[i]}" style="fill:${c}" class="${k === "You" || k === "Account" ? "b" : ""}">${k === "S&P 500" ? "S&amp;P" : k} ${inCash ? gb(last(a)) : pc(last(a) / 100 - 1)}</text>`;
  });
  o += `<circle cx="${e}" cy="${y(last(LN[0][1]))}" r="4" fill="#fff"/>` + months(d, x, H - 3, e) + `<line x1="${L}" x2="${e}" y1="${base + 7}" y2="${base + 7}" stroke="#1F2E33"/>`;
  D.h.d.forEach((day, i) => {
    const ch = D.h.c[i] - (i ? D.h.c[i - 1] : 0);
    if (i < from || Math.abs(ch) < A.total * 0.004) return;
    const s = Math.min(6.5, 2.6 + 26 * Math.sqrt(Math.abs(ch) / A.total) / 2), X = x(i - from), Y = base + 7;
    o += `<path data-tip="&lt;b&gt;${dm(day)}&lt;/b&gt;&lt;br&gt;${gb(Math.abs(ch))} ${ch > 0 ? "put in" : "taken out"}" d="${ch > 0 ? `M${X - s} ${Y + s}h${2 * s}l${-s} ${-2 * s}z` : `M${X - s} ${Y - s}h${2 * s}l${-s} ${2 * s}z`}" fill="${ch > 0 ? UP : DOWN}"/>`;
  });
  o += `<text x="${e + 15}" y="${base + 11}" class="u">money in, out</text><g id="xh"></g><rect id="hit" x="${L}" y="0" width="${e - L}" height="${base}" fill="transparent"/>`;
  const at = (X) => Math.max(0, Math.min(d.length - 1, Math.round(((X - L) / (e - L)) * (d.length - 1))));
  return {html: svg(W, H, o), at, mark: (i) => `<line x1="${x(i)}" x2="${x(i)}" y1="0" y2="${base}" stroke="#71858D" stroke-dasharray="2 3"/>` + LN.map((l) => `<circle cx="${x(i)}" cy="${y(l[1][i])}" r="3" fill="${l[2]}"/>`).join(""),
    tip: (i) => `<b>${dm(d[i])}</b><br>` + LN.map((l) => `<span style="color:${l[2]}">${E(l[0])}</span> <span class="mo">${inCash ? gb(l[1][i]) : l[1][i].toFixed(1)}</span>`).join("<br>")};
}

/* ---- the map of holdings ---- */
const MAP = () => ({ret: ["ret", 0.4, "since you bought"], pick: ["pick", 0.4, "less the S&P 500 over the same days"], wk: ["wk", 0.12, `since ${dm(D.wk)}`]})[S.map];
export const mapHead = () => `<div class="h"><h2>What you hold</h2><span class="m s el">by size, ${E(MAP()[2])}</span><span class="end">${
  sw("map", [["ret", "Return"], ["pick", "Against S&amp;P"], ["wk", "Week"]], S.map)}</span></div><div class="f"></div>`;
export function mapPlot(W, H, u) {
  const [key, full] = MAP();
  // A holding too small to read keeps a tile of the least size: the table has its true weight.
  const it = squares(R.map((r) => ({r, v: Math.max(r.val, A.inv * 0.014, 0.01)})).sort((a, b) => b.v - a.v), 0, 0, W, H);
  return svg(W, H, '<defs><linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#000" stop-opacity=".12"/></linearGradient></defs>' + it.map(({r, x, y, w, h}) => {
    const q = r[key], big = w > u * 7.6 && h > u * 6, box = `x="${x + 1.5}" y="${y + 1.5}" width="${Math.max(0, w - 3)}" height="${Math.max(0, h - 3)}" rx="2"`;
    const fs = big ? 1.5 : w > u * 4.6 ? 1.02 : w > u * 3.5 ? 0.86 : 0.78, tx = x + u * (big ? 0.9 : w < u * 3.5 ? 0.36 : 0.5), t1 = y + u * (big ? 1.9 : 1.35);
    const told = `<b>${E(r.n)}</b><br>${gb(r.val)}, ${pc(r.w, 1, false)} of invested<br>return ${pc(r.ret)}, S&amp;P 500 ${pc(r.mkt)}<br>week ${pc(r.wk)}`;
    let o = `<g class="tile" tabindex="0" role="button" data-h="${r.k}" aria-label="${E(r.n)} ${pc(q)}" ${S.th && r.th !== S.th ? 'opacity=".25"' : ""} data-tip="${E(told)}"><rect ${box} fill="${heat(q, full)}"/><rect ${box} fill="url(#gl)"/>`;
    const a = since(r);
    if (big && h > u * 8 && a.length > 2) {
      const [lo, hi] = spread(a), sh = h - u * 6.4, sy = y + u * 5.4;
      if (sh > u * 1.5) o += `<path d="${path(a, (j) => x + u * 0.9 + (j * (w - u * 1.8)) / (a.length - 1), (v) => sy + sh * (1 - (v - lo) / (hi - lo)))}" fill="none" stroke="#ffffff99" stroke-width="1.5"/>`;
    }
    if (w > u * (0.62 * r.t.length * fs + 0.6) && h > u * 1.5) o += `<text x="${tx}" y="${t1}" class="t b" style="font-size:${fs * u}px">${E(r.t)}</text>`;
    if (big) o += `<text x="${tx}" y="${t1 + u * 1.25}" class="t" style="font-size:${u * 0.86}px;opacity:.75">${E(r.n.length > w / u / 0.55 ? r.n.split(" ")[0] : r.n)}</text><text x="${tx}" y="${t1 + u * 2.75}" class="t b" style="font-size:${u * 1.3}px">${pc(q)}</text>`;
    else if (q != null && w > u * 2.9 && h > u * 2.7) o += `<text x="${tx}" y="${t1 + u * 1.2}" class="t" style="font-size:${u * 0.88}px">${pc(q, Math.abs(q) < 0.1 && w > u * 3.5 ? 1 : 0)}</text>`;
    return `${o}<rect class="o" ${box}/></g>`;
  }).join(""));
}
const since = (r) => r.s.filter((p) => p[0] >= r.op).map((p) => p[1]);

/* ---- the table ---- */
const chip = (m) => (m ? `<span class="chip" style="--k:${callTone(m.call)}">${E(m.call)}</span>` : "");
const swing = (v, w, text) => (v == null ? "" : `<u style="${v < 0 ? "right" : "left"}:50%;width:${w}%;background:${bad(v)}"></u><s class="${cl(v)}" style="${v < 0 ? "right" : "left"}:${51.5 + w}%">${text}</s>`);
export function holdHead() {
  const hb = (k, l, c = "") => `<button class="${c} ${S.sort === k ? "on" : ""}" data-sort="${k}">${l}${S.sort === k ? " ↓" : ""}</button>`;
  return `<div class="h"><h2>Holdings</h2><span class="m s">${S.th ? `${E(T[S.th].name)} only, press it again below for all` : `${hid() ? R.length : `${R.length}, ${gb(A.inv)} invested`}, press one to open it`}</span><span class="end"><span class="key"><svg width="22" height="8"><line x1="0" x2="22" y1="4" y2="4" stroke="${GOLD}" stroke-dasharray="3 2"/></svg>what you paid</span></span></div>` +
    `<div class="tb hd"><span></span>${hb("th", "Holding, by theme")}<span>Since you bought</span>${hb("val", "Weight")}<span class="r">Value</span>${hb("gain", "Gain or loss", "c")}${hb("ret", "Return", "r")}<span class="r">S&amp;P 500</span>${hb("pick", "Against it", "r")}${hb("wk", "Week", "r")}</div><div class="f"></div>`;
}
export function holdRows(H, u) {
  const rows = sorted(), rh = Math.max(u * 1.55, Math.min(u * 2.4, H / Math.max(1, rows.length))), mx = Math.max(1e-9, ...R.map((r) => Math.abs(r.gain || 0))), top = Math.max(0.25, ...R.map((r) => r.w));
  return rows.map((r) => {
    const a = since(r), w = 8 * u, h = rh - 4;
    let line = "";
    if (a.length > 1) {
      const [lo, hi] = spread([...a, r.avg ?? a[0]]), y = (v) => 1.5 + (h - 3) * (1 - (v - lo) / (hi - lo)), c = r.px >= r.avg ? UP : DOWN;
      line = `<line x1="0" x2="${w}" y1="${y(r.avg ?? a[0])}" y2="${y(r.avg ?? a[0])}" stroke="${GOLD}" stroke-dasharray="3 2" opacity=".8"/><path d="${path(a, (i) => (i * (w - 3)) / (a.length - 1), y)}" fill="none" stroke="${c}" stroke-width="1.4"/><circle cx="${w - 3}" cy="${y(last(a))}" r="2" fill="${c}"/>`;
    }
    return `<button class="tb" style="--c:${T[r.th].c};height:${rh}px" data-h="${r.k}"><b class="el">${E(r.t)}</b><span class="nm"><i class="dot" title="${E(T[r.th].name)}"></i><span class="el">${E(r.n)}</span>${chip(r.m)}</span>${svg(w, h, line)}<span class="w"><i><u style="width:${Math.min(100, (r.w / top) * 100)}%"></u></i>${pc(r.w, 1, false)}</span><span class="r">${gb(r.val)}</span><span class="dv">${swing(r.gain, (Math.abs(r.gain || 0) / mx) * 27, gb(r.gain, true))}</span><span class="r ${cl(r.ret)}">${pc(r.ret)}</span><span class="r m">${pc(r.mkt)}</span><span class="r ${cl(r.pick)}">${pc(r.pick)}</span><span class="cell" style="background:${heat(r.wk, 0.15)}">${pc(r.wk)}</span></button>`;
  }).join("");
}

/* ---- what Novatalis covers ---- */
const gateRow = (g, mx, h) => {
  const s = 18 / mx;
  return `<div class="g" style="height:${h}"><span class="d">${my(g.d)}</span><span class="el">${g.t ? `<b class="mo">${E(g.t)}</b> ` : ""}<span style="${g.k ? "" : "color:var(--pipet)"}">${E(g.a)}</span></span><span class="m s">${E(g.p)}</span><span class="o">${g.o == null ? '<span class="m" data-tip="Our value was set for each outcome, without odds">set</span>' : `${Math.round(g.o * 100)}%`}</span><span class="dv">${swing(g.m, Math.abs(g.m || 0) * s, gb(g.m, true))}${swing(g.u, Math.abs(g.u || 0) * s, gb(g.u, true))}</span></div>`;
};
const gateHead = '<div class="g hd"><span>Due</span><span>Result</span><span></span><span class="r">Odds</span><span class="c">your holding if it fails, or works</span></div>';
const biggest = (g) => Math.max(1e-9, ...g.flatMap((z) => [Math.abs(z.u || 0), Math.abs(z.m || 0)]));
/** The price, our 12-month value and the analysts on one line over our range today. */
export function range(m, W, H, plain) {
  const pts = [["price", m.px, "#fff"], ["Novatalis", m.f12, OURS], ["analysts", m.tgt, "#B9C5C6"]].filter((p) => p[1] != null);
  const [lo, hi] = spread([...pts.map((p) => p[1]), ...(m.lo == null ? [] : [m.lo]), ...(m.hi == null ? [] : [m.hi])]), pad = plain ? 8 : 34;
  const x = (v) => pad + ((W - 2 * pad) * (v - lo)) / (hi - lo), Y = H * 0.5, show = (v) => `${v < 0 ? "−" : ""}$${Math.abs(v) < 20 ? Math.abs(v).toFixed(1) : Math.abs(v).toFixed(0)}`;
  let o = `<line x1="${pad}" x2="${W - pad}" y1="${Y}" y2="${Y}" stroke="#1F2E33"/>`;
  if (m.lo != null && m.hi != null) o += `<rect x="${x(m.lo)}" y="${Y - 3}" width="${Math.max(2, x(m.hi) - x(m.lo))}" height="6" rx="3" fill="#2E4249"/>`;
  let over = -999, under = -999;
  for (const [k, v, c] of pts.sort((a, b) => a[1] - b[1])) {
    o += k === "analysts" ? `<circle cx="${x(v)}" cy="${Y}" r="4.5" fill="none" stroke="${c}" stroke-width="1.8"/>` : `<circle cx="${x(v)}" cy="${Y}" r="4.5" fill="${c}"/>`;
    if (plain) continue;
    // Ours under the line and the other two over it, unless those two would touch.
    const words = `${k} ${show(v)}`, w = words.length * 6.6, X = Math.max(w / 2, Math.min(W - w / 2, x(v)));
    const below = k === "Novatalis" ? X - w / 2 > under + 6 : X - w / 2 <= over + 6;
    if (below) under = X + w / 2; else over = X + w / 2;
    o += `<text x="${X}" y="${below ? Y + 17 : Y - 9}" text-anchor="middle" class="${k === "price" ? "t" : k === "Novatalis" ? "b" : ""}" style="${k === "Novatalis" ? `fill:${OURS}` : ""}">${words}</text>`;
  }
  return svg(W, H, o);
}
export function covHead() {
  const c = covered(), n = c.length, moves = c.reduce((s, r) => s + (r.wk7?.count || 0), 0);
  const head = `<div class="h"><h2>Covered by Novatalis</h2><span class="m s el">${n} of ${R.length} holdings${n ? `, ${pc(c.reduce((s, r) => s + r.w, 0), 0, false)} of the money` : ""}</span><span class="end">${n ? `${moves} ${moves === 1 ? "change" : "changes"} this week` : ""}</span></div>`;
  if (!n) return `${head}<p class="none">None of your holdings is a company Novatalis covers, so there is no value of ours or result date to show. The 76 it covers are on the Universe tab.</p>`;
  const shown = c.slice(0, n > 4 ? 3 : 4);
  return head + (n === 1 ? `<button class="cv" data-h="${c[0].k}"><span class="c1"><b>${E(c[0].t)}</b>${chip(c[0].m)}<span class="m s">${E(c[0].m?.tier)}</span></span><span data-rng="${c[0].k}"></span></button>`
    : shown.map((r) => `<button class="cv few" data-h="${r.k}"><b class="mo">${E(r.t)}</b>${chip(r.m) || "<span></span>"}<span data-rng="${r.k}" data-plain></span><span class="s mo r">${r.m ? `<span style="color:${OURS}">${said(r.m.f12, r.m.px)}</span>${r.m.tgt ? ` <span class="m">${pc(against(r.m.tgt, r.m.px), 0)}</span>` : ""}` : ""}</span></button>`).join("") +
      `<div class="cvk m s"><span><i style="background:#fff"></i>price</span><span><i style="background:${OURS}"></i>Novatalis, 12 months</span><span><i class="ring"></i>analysts</span>${n > shown.length ? `<span>${n - shown.length} more in the table</span>` : ""}</div>`) + gateHead + '<div class="f"></div>';
}
export function covRows(H, u) {
  const n = Math.max(1, Math.floor(H / (u * 1.75))), g = results(covered(), n), mx = biggest(g);
  return g.length ? g.map((z) => gateRow(z, mx, `${Math.min(u * 2.6, H / g.length)}px`)).join("") : '<p class="none">No priced result in the next 24 months.</p>';
}

/* ---- where the gain came from ---- */
export const madeHead = () => `<div class="h"><h2>Where the ${A.gain < 0 ? "loss" : "gain"} came from</h2><span class="end">${hid() ? "share of the account" : `${gb(A.put)} put in, ${gb(A.total)} now`}</span></div><div class="f"></div>`;
export function madePlot(W, H, u) {
  let run = 0;
  const st = A.split.filter(([, v]) => Math.abs(v) >= Math.max(0.5, A.total * 0.0001)).map(([k, v]) => { const a = run; run += v; return [k, v, a, run]; });
  st.push(["Made", A.gain, 0, A.gain]);
  const n = st.length, ends = [0, ...st.map((s) => s[3])], lo = Math.min(...ends), hi = Math.max(...ends), top = u * 1.3, bot = u * 2.5, cw = W / n;
  const y = (v) => top + (H - top - bot) * (1 - (v - lo) / (hi - lo || 1));
  return svg(W, H, `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="#3A5058"/>` + st.map(([k, v, a, b], i) => {
    const end = i === n - 1, Y = Math.min(y(a), y(b)), h = Math.max(2.5, Math.abs(y(a) - y(b))), X = i * cw + cw * 0.17, w = cw * 0.66;
    const inside = h > u * 1.6 && !end, at = inside ? Y + h / 2 + 4 : Y > u * 1.1 ? Y - 5 : Y + h + u;
    return `${end ? "" : `<line x1="${X + w}" x2="${X + cw}" y1="${y(b)}" y2="${y(b)}" stroke="#50646c" stroke-dasharray="2 2"/>`}<rect x="${X}" y="${Y}" width="${w}" height="${h}" rx="1.5" fill="${end ? "#E8EDEA" : bad(v)}"/><text x="${X + w / 2}" y="${at}" text-anchor="middle" class="t b mono">${gb(v, true)}</text><text x="${X + w / 2}" y="${H - 4}" text-anchor="middle" class="t" style="fill:${end ? "#E8EDEA" : "#8D9EA5"};font-size:${u * 0.88}px">${k}</text>`;
  }).join(""));
}

/* ---- the themes ---- */
export function themes() {
  const few = TH.length > 9 ? TH.slice(0, 8) : TH, rest = TH.slice(few.length), val = rest.reduce((s, t) => s + t.val, 0);
  const cell = (t, more) => `<${more ? "button" : "div"} class="ce ${S.th === t.k && more ? "on" : ""}" style="--c:${t.c};--n:${Math.max(0.1, (t.val / A.total) * 100)}" ${more}><b class="el">${E(t.name)}${t.n > 1 ? ` <span class="m">${t.n}</span>` : ""}</b><span>${pc(t.val / A.total, t.val / A.total < 0.1 ? 1 : 0, false)} <span class="${cl(t.ret)}">${t.ret == null ? gb(t.val) : pc(t.ret, Math.abs(t.ret) < 0.1 ? 1 : 0)}</span></span></${more ? "button" : "div"}>`;
  return `<div><h2>By theme</h2><p>share of the account, return</p><p>press one to pick it out</p></div><div class="cells">${few.map((t) => cell(t, `data-th="${E(t.k)}" aria-pressed="${S.th === t.k}"`)).join("")}${
    rest.length ? cell({name: `${rest.length} more`, val, ret: null, c: "#38474d", n: 0}, "") : ""}${A.cash > 0 ? cell({name: "Cash", val: A.cash, ret: null, c: CASH, n: 0}, "") : ""}</div>`;
}

/* ---- a holding's card ---- */
function priceChart(r, W, H) {
  const a = r.s, m = r.m, at = a.findIndex((p) => p[0] >= r.op);
  if (a.length < 2 || at < 0) return '<p class="none">No daily prices match this holding\'s currency and price, so there is no line to draw. The figures beside it are Trading 212\'s.</p>';
  const ahead = m ? [["Novatalis", m.f12, OURS], ["analysts", m.tgt, "#E8EDEA"]].filter((q) => q[1] > 0 && m.px).map(([k, v, c]) => [k, (r.px * v) / m.px, c]) : [];
  const L = 56, Rr = ahead.length ? 214 : 96, B = 20, e = W - Rr, p0 = a[at][1], v = a.map((p) => p[1]), sp = a[at][2] ? filled(a.map((p) => p[2])).slice(at).map((q) => (q / a[at][2]) * p0) : [];
  // A target far off the prices is drawn at the edge as an arrow: at its own height it would flatten the line.
  const [near, far] = spread([...v, ...sp, r.avg ?? p0]), room = (far - near) * 1.2;
  let [lo, hi] = spread([near, far, ...ahead.map((q) => Math.max(near - room, Math.min(far + room, q[1])))]);
  const off = (q) => (q > far + room ? 1 : q < near - room ? -1 : 0), held = (q) => Math.max(near - room, Math.min(far + room, q));
  const pad = (hi - lo) * 0.05; lo -= pad; hi += pad;
  const x = (i) => L + (i * (e - L)) / (a.length - 1), xs = (i) => x(i + at), y = (q) => 8 + (H - B - 10) * (1 - (q - lo) / (hi - lo)), c = r.px >= r.avg ? UP : DOWN, st = nice(hi - lo, 4);
  let o = `<defs><linearGradient id="kg" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".3"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs>`;
  for (let q = Math.ceil(lo / st) * st; q < hi; q += st) o += `<line x1="${L}" x2="${e}" y1="${y(q)}" y2="${y(q)}" stroke="#1F2E33"/><text x="${L - 8}" y="${y(q) + 4}" text-anchor="end">${st < 1 ? q.toFixed(2) : Math.round(q).toLocaleString("en-GB")}</text>`;
  o += months(a.map((p) => p[0]), x, H - 4, e);
  if (ahead.length) o += `<rect x="${e}" y="0" width="${Rr}" height="${H - B}" fill="#A9C4C9" opacity=".04"/><text x="${e + 60}" y="${H - 4}" text-anchor="middle">in 12 months</text>`;
  const X0 = x(at), side = X0 > e - 70 ? "end" : X0 < L + 60 ? "start" : "middle";
  o += `<rect x="${L}" y="0" width="${X0 - L}" height="${H - B}" fill="#0C1417" opacity=".4"/><path d="${path(v.slice(at), xs, y)}L${e} ${H - B}L${X0} ${H - B}Z" fill="url(#kg)"/><path d="${path(v.slice(0, at + 1), x, y)}" fill="none" stroke="#50646c" stroke-width="1.5"/>` +
    (sp.length ? `<path d="${path(sp, xs, y)}" fill="none" stroke="#8FA3AB" stroke-width="1.3" stroke-dasharray="4 3"/>` : "") +
    `<path d="${path(v.slice(at), xs, y)}" fill="none" stroke="${c}" stroke-width="2.2" stroke-linejoin="round"/>${r.avg == null ? "" : `<line x1="${X0}" x2="${e}" y1="${y(r.avg)}" y2="${y(r.avg)}" stroke="${GOLD}" stroke-dasharray="3 3"/>`}<circle cx="${X0}" cy="${y(p0)}" r="5" fill="${GOLD}"/><text x="${X0}" y="${H - B - 8}" text-anchor="${side}" class="t">first bought ${dm(r.op)}</text>`;
  ahead.forEach(([, q, k]) => { o += `<line x1="${e}" y1="${y(r.px)}" x2="${e + 100}" y2="${y(held(q))}" stroke="${k}" stroke-dasharray="1 4" stroke-linecap="round" stroke-width="2.2"/>` +
    (off(q) ? `<path d="M${e + 95} ${y(held(q)) + 5 * off(q)}h10l-5 ${-9 * off(q)}z" fill="${k}"/>` : `<circle cx="${e + 100}" cy="${y(q)}" r="4.5" fill="${k}"/>`); });
  const put = (labs, X) => {
    let prev = -99;
    const tops = labs.sort((p, q) => p[0] - q[0]).map(([Y]) => (prev = Math.max(Y + 4, prev + 14)));
    for (let i = tops.length - 1, floor = H - B - 4; i >= 0; i--) { tops[i] = Math.min(tops[i], floor); floor = tops[i] - 14; }
    labs.forEach(([, t, k, b], i) => { o += `<text x="${X}" y="${tops[i]}" style="fill:${k}" class="${b ? "b" : ""}">${t}</text>`; });
  };
  put([[y(r.px), px(r.px, r.cur), c, 1], ...(r.avg == null ? [] : [[y(r.avg), ahead.length ? "paid" : `paid ${px(r.avg, r.cur)}`, GOLD]]), ...(sp.length ? [[y(last(sp)), "S&amp;P 500", "#8FA3AB"]] : [])], e + 7);
  put(ahead.map(([k, q, col]) => [y(held(q)), `<tspan class="b">${pc(q / r.px - 1, 0)}</tspan> ${k}`, col]), e + 108);
  return svg(W, H, o);
}
const chips = (l) => `<div class="kmv">${l.filter((q) => q[1] != null).map(([k, v]) => `<span style="background:${heat(v, 0.25)}">${pc(v)}<small>${k}</small></span>`).join("")}</div>`;
const tile = (s, b, m, c = "#8D9EA5", k = "") => `<div class="kt" style="--c:${c}"><span>${s}</span><b class="${k}">${b}</b><small>${m}</small></div>`;
const box = (title, beside, inside, more = "") => `<section class="kp" ${more}><header><h3>${title}</h3>${beside ? `<span>${beside}</span>` : ""}</header>${inside}</section>`;
const line = (a, b, k = "") => `<div class="ln"><span>${a}</span><span class="mo ${k}">${b}</span></div>`;
const CURRENCY = {USD: "US dollar", CAD: "Canadian dollar", EUR: "Euro", AUD: "Australian dollar", CHF: "Swiss franc", JPY: "Yen", DKK: "Danish krone", SEK: "Swedish krona"};

export function card(k) {
  const r = R[k], m = r.m, t = T[r.th], low = 'style="height:186px"';
  const others = R.filter((q) => q.ret != null).sort((p, q) => q.ret - p.ret), rank = others.indexOf(r);
  const parts = r.gain == null ? [] : r.fx == null ? [["Share price", r.gain]] : [["Share price", r.gain - r.fx], [CURRENCY[r.cur] || r.cur || "Currency", r.fx]], pm = Math.max(1e-9, ...parts.map((p) => Math.abs(p[1])));
  const made = box("What made it", "", `<div class="ln two"><span>You put in</span><span class="mo">${gb(r.cost)}</span></div>${parts.map(([n, v]) => `<div class="ln two"><span>${E(n)}</span><span class="dv">${swing(v, (Math.abs(v) / pm) * 22, gb(v, true))}</span></div>`).join("")}<div class="ln two"><span>Worth now</span><span class="mo">${gb(r.val)}</span></div><p class="none">${
    r.fx == null ? "Priced in the account's own currency, so no exchange rate in it." : r.fx >= 0 ? "The exchange rate has added to it since you bought." : "The exchange rate has taken from it since you bought."}</p>`, low);
  // One scale for gains and losses, the line between them where the two share the height.
  const bw = 784 / Math.max(1, others.length), wide = Math.min(60, bw - 4), every = Math.ceil(others.length / 22);
  const most = Math.max(0, others[0]?.ret ?? 0), least = Math.max(0, -(last(others)?.ret ?? 0)), scale = 108 / (most + least || 1), zero = 19 + most * scale;
  const beside = box("Beside your others", rank < 0 ? "" : `${nth(rank + 1)} of ${others.length} by return`, svg(784, 146, others.map((q, i) => {
    const h = Math.abs(q.ret) * scale, on = q === r, X = i * bw + 2 + wide / 2, gain = q.ret >= 0;
    return `<rect x="${i * bw + 2}" y="${gain ? zero - h : zero}" width="${Math.max(1, wide)}" height="${Math.max(2, h)}" rx="1.5" fill="${bad(q.ret)}" opacity="${on ? 1 : 0.35}"/>` +
      (on ? `<text x="${Math.max(34, Math.min(746, X))}" y="${gain ? zero - h - 5 : zero + h + 13}" text-anchor="middle" class="t b">${E(q.t)} ${pc(q.ret, 0)}</text>`
        : i % every ? "" : `<text x="${X}" y="${gain ? zero + 13 : zero - 5}" text-anchor="middle">${E(q.t)}</text>`);
  }).join("") + `<line x1="0" x2="784" y1="${zero}" y2="${zero}" stroke="#3A5058"/>`), low);
  let under;
  if (r.model_ticker) {
    const g = results([r], 6).map((z) => ({...z, t: ""})), mx = biggest(g), w = r.wk7 || {count: 0, items: []}, at = (v) => (m && v != null && m.px ? [gb(Math.max(0, (r.val * v) / m.px)), cl(v - m.px)] : null);
    const rows = m ? [["Worth today", [gb(r.val), ""]], ["At Novatalis in 12 months", at(m.f12)], ["At the analysts' target", at(m.tgt)], ["At the low end of our range", at(m.lo)], ["At the high end", at(m.hi)]].filter((q) => q[1]) : [];
    under = `<div class="k3">${box("Results that matter to your holding", g.length ? `${g.length} largest of ${r.g.length}, next 24 months` : "", g.length ? gateHead + g.map((z) => gateRow(z, mx, "22px")).join("") : '<p class="none">No priced result in the next 24 months.</p>', low)}${
      box("This week", w.count ? `${w.count} ${w.count === 1 ? "change" : "changes"}${w.items.length ? `, ${w.items.length} worth a look` : ""}` : "", w.items.length ? w.items.map((i) => `<div class="ln wk"><span class="l2 ${i.k === "down" ? "down" : ""}">${E(i.x)}</span><span class="mo m">${dm(i.d)}${i.k === "ai" ? "<small>Daily pulse (AI summary)</small>" : ""}</span></div>`).join("") : '<p class="none">Nothing that says something about the company. Label edits and registry updates are counted, not listed.</p>', low)}${
      box(hid() ? "Share of the account" : `In ${A.cur === "GBP" ? "pounds" : "money"}, for you`, "your holding at each price", rows.length ? rows.map(([n, [v, c]]) => line(n, v, c)).join("") : '<p class="none">Novatalis has no recorded value for it yet.</p>', low)}</div>`;
  } else {
    const kin = R.filter((q) => q.th === r.th), tight = kin.length > 5;
    under = `<div class="k2">${beside}${box(E(t.name), `${t.n > 1 ? `${t.n} holdings` : "your only one"}, ${pc(A.inv ? t.val / A.inv : null, 0, false)} of invested`, kin.slice(0, 6).map((q) => `<div class="ln ${tight ? "tight" : ""}"><span class="el" style="${q === r ? "font-weight:600" : "color:var(--soft)"}">${E(q.n)}</span><span class="mo"><span class="m">${gb(q.val)}</span> <span class="${cl(q.ret)} fix">${pc(q.ret)}</span></span></div>`).join("") + (kin.length < 4 ? `<p class="none">Novatalis does not cover ${E(r.n)}, so there is no value of ours, result date or news here.</p>` : ""), low)}</div>`;
  }
  const call = m ? `<div class="kcl" style="background:${callTone(m.call)}">${E(m.call)}<small>${E(m.tier)}</small></div>` : `<span class="m">${r.model_ticker ? "no recorded call" : "not covered by Novatalis"}</span>`;
  return [`<div class="k1"><span class="ktk">${E(r.t)}</span><h2>${E(r.n)}<small>${E(t.name)}${r.old ? ` · Trading 212 still lists it as ${E(r.old)}` : ""}</small></h2><span class="kpx">${px(r.px, r.cur)}</span>${chips([["week", r.wk], ["month", r.mo], ["your return", r.ret]])}${call}<button class="cx" data-close>Close</button></div>
  <div class="k2">${box("Price since you bought", "your average price in gold, the S&amp;P 500 from the same day in grey", priceChart(r, 784, 282), 'style="height:322px"')}
  <div class="kcol"><div class="kts">${tile("Worth now", gb(r.val), `${pc(r.w, 1, false)} of invested`, t.c)}${tile("Gain or loss", gb(r.gain, true), `${pc(r.ret)} on ${gb(r.cost)}`, bad(r.gain || 0), cl(r.gain))}${tile("Against the S&amp;P 500", pc(r.pick), `it made ${pc(r.mkt)} over the same days`, bad(r.pick || 0), cl(r.pick))}${
    tile("You paid", px(r.avg, r.cur), hid() || r.q == null ? "on average" : `${r.q.toLocaleString("en-GB", {maximumFractionDigits: 2})} shares, on average`, GOLD)}</div>${made}</div></div>${under}`, t.c];
}

/* ---- a trade's card ---- */
export function tradeCard(i) {
  const t = D.tr[i], placed = t.k === "placed", c = placed ? UP : GOLD, m = t.m, own = t.row == null ? null : R[t.row], num = (v) => v.toLocaleString("en-GB", {maximumFractionDigits: 2}), money = (v, k) => `${sym(k)}${v % 1 ? v.toFixed(2) : num(v)}`;
  const said1 = placed ? t.fills.slice(0, 6).map((f) => [`${f.side === "sell" ? "Sold" : "Bought"} ${f.when}`, `${hid() || !f.q ? "" : `${num(f.q)} at `}${px(f.p, t.cur)}${hid() || !f.v ? "" : `, ${money(f.v, f.vc)}`}${hid() || !f.r ? "" : `, ${f.r < 0 ? "lost" : "made"} ${money(Math.abs(f.r), f.vc)}`}`])
    : [[`Wanted to ${t.side === "sell" ? "sell" : "buy"}`, `${t.when}, ${px(t.entry, t.cur)}`], ["Why it was not placed", E(t.non) || "not written"]];
  said1.push(["Last", t.px == null ? "no live price" : `${px(t.px, t.cur)}, ${E(t.asof)}`]);
  if (!placed) said1.push(["Cost of not trading", t.mv == null ? "no live price" : `${pc(t.mv)} before dealing costs`]);
  if (own) said1.push([`${E(own.n)} in the account now`, hid() || own.q == null ? `${pc(own.w, 0, false)} of invested` : `${num(own.q)} shares, ${gb(own.val)}`]);
  const ours = m ? [["Call", `${E(m.call)}${m.tier ? `, ${E(m.tier)}` : ""}`], ["Novatalis in 12 months", m.f12 == null ? "no value" : `${px(m.f12, "USD")}, ${said(m.f12, m.px, 1)}`], ["Analysts", m.tgt == null ? "no target on file" : `${px(m.tgt, "USD")}, ${pc(against(m.tgt, m.px))}`], ["US price they are set against", px(m.px, "USD")]] : [];
  const list = (l, cls = "") => l.map(([a, b]) => `<div class="ln ${cls}"><span class="m">${a}</span><span class="mo">${b}</span></div>`).join("");
  return [`<div class="k1"><span class="ktk">${E(t.t)}</span><h2>${E(t.n)}<small>${placed ? "Trade placed" : "Trade wanted and not placed"} · ${E(t.v)}</small></h2><span class="kpx ${cl(t.mv)}">${t.mv == null ? "" : pc(t.mv)}</span>${chips([["PPH, same days", t.pph], ["against it", t.pph == null || t.mv == null ? null : t.mv - t.pph]])}<button class="cx" data-close>Close</button></div>
  <div class="k2">${box("The price since", placed ? (t.marks.some((q) => q[2] === "s") ? "your buys and your sales" : "your buys") : "the price you wanted", tradeSvg(t, 784, 330, true))}<div class="kcol tall">${box("Why", "", `<p class="why">${E(t.why) || "No reason written."}</p>`)}${box("The record", "", list(said1))}${box("Novatalis today", "", ours.length ? list(ours, "tight") : '<p class="none">Not a company Novatalis covers.</p>')}</div></div>`, c];
}
