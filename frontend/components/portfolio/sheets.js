// What opens over the whole page: one product, one compound, or a list in full.

import { D, S, TODAY, Y0 } from "./state.js";
import {
  PHX,
  own,
  acol,
  at,
  basis,
  bn,
  chips,
  cls,
  day,
  esc,
  ev,
  has,
  iraT,
  latest,
  loeOf,
  mvTxt,
  neg,
  num,
  opened,
  pc,
  pcol,
  pct,
  ps,
  salesNow,
  short,
  step,
  sum,
  threat,
  tp,
  yrs,
} from "./core.js";
import { REM, newId, shape, stack } from "./charts.js";
import { filt, find, gauge, oddsC } from "./panels.js";

/* ---- the full card ---- */
export const tile = (b, s, c = "") =>
  has(b) && b !== "" ? `<div class="tile"><b class="${c}">${b}</b><span>${s}</span></div>` : "";
export const headr = (p, c, sub, why, tiles) =>
  `<div class="top hero" style="--c:${c}"><div class="id"><h1>${esc(p.name)}</h1><span class="m">${sub}</span>${why ? `<p class="el" title="${esc(why)}">${esc(why)}</p>` : ""}</div><div class="tiles">${tiles}</div><button class="close" data-close>Close</button></div>`;
/* a drug shared with a partner: the page carries the company's part only */
const ours = p =>
  p.whole ? `, ${esc(D.name)}’s ${pct(p.peak / p.whole)}; the whole drug peaks at ${bn(p.whole)}` : "";
export const stat = (k, w, s) =>
  `<div class="st"><i class="${k}"></i><span>${w}</span><small>${s || ""}</small></div>`;
export const rankOf = (p, l) => l.filter(q => has(q.ps) && (!q.nc || q === p)).sort((a, b) => b.ps - a.ps);
export function valueStrip(p, l, c) {
  const r = rankOf(p, l).filter(q => q.ps > 0),
    t = sum(r.map(q => q.ps)),
    i = r.indexOf(p);
  return i < 0
    ? ""
    : `<div class="vs">${r.map(q => `<i style="flex:${q.ps / t};background:${q === p ? c : "var(--rule2)"}"${tp(`<b>${esc(q.name)}</b><br>${ps(q.ps)} a share`)}></i>`).join("")}</div>`;
}
export const trialsPanel = (p, sub) =>
  p.st.length
    ? `<section class="p tr"><div class="h"><h2>Trials</h2><span class="m">${sub}</span></div><div class="fill" data-draw="trials" data-id="${p.id}"></div></section>`
    : "";
export function prodSheet(p) {
  const s = p.stack || {},
    m = p.md,
    [sv, sw0] = salesNow(p),
    l = loeOf(p),
    r = s.rng,
    tot = D.tot[D.y0],
    c = p.comp || [],
    pr = {},
    col = pcol(p),
    op = opened(p),
    n = l ? yrs(l) : null;
  (p.prov || []).forEach(q => (pr[q[1]] = (pr[q[1]] || 0) + q[2]));
  const pv = Object.entries(pr).sort((a, b) => b[1] - a[1]),
    rk = rankOf(p, D.products),
    live = c[0] === "on the market";
  const cop = live
    ? stat(
        "bad",
        `${c[1] === "biosimilar" ? "Biosimilar" : "Generic"} on the market`,
        c[2] ? "since " + day(c[2]) : "",
      )
    : c[0]
      ? stat(c[3] ? "mid" : "ok", c[3] ? "Copy licensed, not selling" : "No copy on the market", "")
      : "";
  const fil = s.piv
    ? stat(
        s.piv[3] ? "bad" : "mid",
        `${s.piv[0]} generic filer${s.piv[0] === 1 ? "" : "s"}`,
        s.piv[3]
          ? `first sold ${day(s.piv[3])}`
          : s.piv[2]
            ? `one approved ${day(s.piv[2])}`
            : `first ${day(s.piv[1])}, none sold`,
      )
    : stat("ok", "No generic filers", "on the FDA list");
  const med =
    (m && m.sp > 0.0005) || p.pay
      ? `<section class="p"><div class="h"><h2>Medicare and doctors</h2><span class="m">${m ? `Part ${m.part}, ${m.y}` : ""}</span></div><div class="fill sp"><div>${
          m && m.sp > 0.0005
            ? `<p class="lead"><b>${bn(m.sp)}</b> spent before rebates${has(m.g) ? `, <span class="mo ${cls(m.g)}">${pc(m.g)}</span> on the year` : ""}</p>${[
                ["Patients", m.pt],
                ["Use per patient", m.use],
                ["Price", m.pr],
              ]
                .filter(q => has(q[1]))
                .map(([k, x]) => {
                  const z = Math.max(...[m.pt, m.use, m.pr].map(q => Math.abs(q || 0)), 0.01);
                  return `<div class="row bare" style="grid-template-columns:7rem minmax(0,1fr) 3.6rem"><span class="soft">${k}</span><span class="dv"><i style="${x < 0 ? "right" : "left"}:50%;width:${(Math.abs(x) / z) * 50}%;background:var(--${x < 0 ? "down" : "up"})"></i></span><span class="r ${cls(x)}">${pc(x)}</span></div>`;
                })
                .join("")}`
            : ""
        }</div>
    ${p.pay && p.pay[4] ? `<div class="two"><div>${gauge(p.pay[3] / p.pay[4], 4.6, "var(--up)")}<span>of Part D plan lists carry it<small>${p.pay[3]} of ${p.pay[4]}</small></span></div>${p.pay[3] ? `<div>${gauge(p.pay[5] / p.pay[3], 4.6, "var(--flag)")}<span>of those ask for approval first<small>${p.pay[5]} of ${p.pay[3]}</small></span></div>` : ""}</div>` : ""}
    ${kv([p.pay && p.pay[1] ? ["Prescribers", `${p.pay[1].toLocaleString("en-GB")} in ${p.pay[0]}`] : null, m && has(m.us) ? ["US sales growth, reported", pc(m.us)] : null, m && has(m.mg) ? ["Growth in our forecast", pc(m.mg)] : null])}</div></section>`
      : "";
  const valp = `<section class="p"><div class="h"><h2>What the value rests on</h2></div><div class="fill sp">${has(p.ps) ? `<div><p class="lead"><b>${ps(p.ps)}</b> a share, ${p.nc ? "not counted in the company total" : pct(p.ps / D.mk[1]) + " of the marketed value"}${rk.length > 1 ? `, number ${rk.indexOf(p) + 1} of ${rk.length}` : ""}</p>${valueStrip(p, D.products, col)}</div>${pv.length ? `<div><p class="s m" style="margin-bottom:.35rem">What sets the sales level</p><div class="pv">${pv.map(([k, v]) => `<i style="flex:${v};background:${PV[k] || "#56656B"}"></i>`).join("")}</div>${pv.map(([k, v]) => `<div class="row bare" style="grid-template-columns:minmax(0,1fr) auto"><span><i class="q" style="--c:${PV[k] || "#56656B"}"></i>${esc(PW[k] || k)}</span><span class="r">${v < 0.005 ? "<1%" : pct(v)}</span></div>`).join("")}</div>` : ""}` : '<p class="none">Not valued on its own in the model.</p>'}${kv([p.wacc ? ["Discount rate", pct(p.wacc, 1)] : null, ["First approved", p.gone ? "no approval record on file" : day(p.appr, 1), p.gone ? "t" : ""], p.supp ? ["Latest new use", day(p.supp[0], 1)] : null, p.label ? ["Label", `version ${p.label[1]}, ${esc(p.label[0])}`, "t"] : null])}</div></section>`;
  const lower = [med, trialsPanel(p, `${p.nt || "none"} open`), valp].filter(Boolean);
  return (
    headr(
      p,
      col,
      [p.gen && p.gen.toLowerCase(), p.mod, short(p.area), /unknown/.test(p.shelf || "") ? "" : p.shelf]
        .filter(Boolean)
        .map(esc)
        .join(", "),
      p.label && p.label[2] ? "For " + p.label[2][0].toLowerCase() + p.label[2].slice(1) : "",
      tile(bn(sv), `${sw0 || "FY" + D.y0} sales`) +
        tile(latest(p) === D.y0 ? pc(p.g) : "", "on the year", cls(p.g)) +
        tile(p.hist[D.y0] && tot ? pct(own(p, D.y0) / tot) : "", "of company sales") +
        tile(has(p.peak) ? bn(p.peak) : "", `peak sales, ${p.py}`) +
        tile(ps(p.ps), "a share", "up"),
    ) +
    `<div class="sheet v2">
  <div class="rowa"><section class="p glow" style="--c:${col}"><div class="h"><h2>Sales</h2><span class="m">$bn a year${ours(p)}</span><span class="x key"><i style="--c:#C9D4D2"></i>reported<i style="--c:${col}"></i>forecast${l ? `<i style="--c:${col};opacity:.4"></i>after protection ends` : ""}</span></div><div class="fill" data-draw="asset" data-id="${p.id}"></div></section>
  <section class="p"><div class="h"><h2>Protection and challengers</h2></div><div class="fill sp"><div class="big1"><b class="${op ? "" : n < 3 ? "down" : n < 7 ? "flag" : "up"}">${l ? (op ? "Open" : n.toFixed(1) + "<small>years</small>") : "No date"}</b><span>${l ? `${op ? "since" : "left, to"} <b>${day(l)}</b>` : "on file"}<small>${esc(basis(p.vbasis || p.basis))}${s.gov ? `, US ${esc(s.gov[0])}` : ""}</small></span></div><div class="fill" data-draw="lanes" data-id="${p.id}"></div><div class="sts">${cop}${fil}${p.ira ? stat("mid", `Medicare price, ${p.ira[0]} round`, has(p.ira[1]) ? `at most ${pct(p.ira[1])} off list` : "price not on file") : stat("ok", "Not picked for a Medicare price", "")}${s.ero ? stat("", `${pct(s.ero[1])} of sales lost in the first year open`, "") : ""}${r && r[4] !== r[2] ? stat("", `If the last patent holds, ${day(r[4])}`, `value ${pc(r[5] / r[3] - 1)}`) : ""}</div></div></section></div>
  <div class="rowb" style="grid-template-columns:${lower.length === 3 ? "minmax(0,30fr) minmax(0,42fr) minmax(0,28fr)" : `repeat(${lower.length},minmax(0,1fr))`}">${lower.join("")}</div></div>`
  );
}
export function fork(p, w, h) {
  /* today in the middle, what success and failure make of it */
  const rem = REM(),
    lo = p.dn,
    hi = p.up,
    T = rem * 1.6,
    B = rem * 2,
    Y = v => T + (1 - (v - lo) / (hi - lo || 1)) * (h - T - B),
    x0 = rem * 7.2,
    x1 = w - rem * 8.4,
    xm = (x0 + x1) / 2,
    y0 = Y(p.ps),
    yu = Y(p.up),
    yd = Math.max(Y(p.dn), y0 + rem * 1.5),
    P = (y, c, id) =>
      `<defs><linearGradient id="${id}"><stop offset="0" stop-color="#8B7FC7" stop-opacity=".5"/><stop offset="1" style="stop-color:${c}" stop-opacity=".95"/></linearGradient></defs><path d="M${x0} ${y0}C${xm} ${y0} ${xm} ${y} ${x1} ${y}" fill="none" stroke="url(#${id})" stroke-width="${rem * 0.62}" stroke-linecap="round"/>`,
    u = "f" + newId(),
    big = (x, y, v, c, a, s) =>
      `<text x="${x}" y="${y}" text-anchor="${a}" class="mo" style="font-size:${rem * 1.7}px;font-weight:600;fill:${c}">${ps(v)}</text><text x="${x}" y="${y + rem * 1.15}" text-anchor="${a}">${s}</text>`;
  const yu2 = Math.min(yu, y0 - rem * 1.2);
  return `<svg width="${w}" height="${h}">${P(yu2, "var(--up)", u)}${P(yd, "var(--down)", u + "d")}<circle cx="${x0}" cy="${y0}" r="${rem * 0.7}" fill="#ABA2DE" stroke="#111B1F" stroke-width="2"/>${big(x0 - rem * 1.2, y0 + rem * 0.2, p.ps, "var(--pipet)", "end", "today")}${big(x1 + rem * 0.8, yu2 + rem * 0.35, p.up, "var(--upt)", "start", `works, ${neg((p.up - p.ps >= 0 ? "+" : "") + (p.up - p.ps).toFixed(2))}`)}${big(x1 + rem * 0.8, yd + rem * 0.35, p.dn, "var(--downt)", "start", `fails, ${neg((p.dn - p.ps).toFixed(2))}`)}</svg>`;
}
export function compSheet(p) {
  const m = mvTxt(p),
    col = acol(p.area),
    k = PHX[p.ph] || 0,
    val = has(p.ps),
    stop = [
      ...["Phase 1", "Phase 2", "Phase 3"].map((x, i) => [
        x,
        i < k - 1 ? "done" : i === k - 1 ? "now" : "",
        i < k - 1 ? "on" : i === k - 1 ? "here" : "",
      ]),
      p.next && p.next[1]
        ? [
            day(p.next[1]),
            esc(p.next[0].replace(/^Phase \S+ /, "")) + (p.next[2] ? ", overdue" : ""),
            p.next[2] ? "late" : "ev",
          ]
        : null,
      p.lt && p.lt.dec ? [day(p.lt.dec), "earliest approval", ""] : null,
      p.l0 ? [p.l0, "first sales", ""] : null,
      p.py ? [p.py, `peak, ${bn(p.peak)}`, ""] : null,
      p.my ? [p.my, "protection ends", ""] : null,
    ].filter(Boolean);
  return (
    headr(
      p,
      col,
      [p.mod, short(p.area), p.ph].filter(Boolean).map(esc).join(", "),
      "",
      tile(ps(p.ps), "a share at its odds", "pt") +
        tile(has(p.pos) ? pct(p.pos) : "", "chance of approval") +
        tile(has(p.peak) ? bn(p.peak) : "", `peak sales if it works, ${p.py}`) +
        tile(p.wacc ? pct(p.wacc, 1) : "", "discount rate") +
        tile(p.pts ? p.pts.toLocaleString("en-GB") : "", "patients in trials"),
    ) +
    `<div class="sheet v2 cs ${val ? "" : "nv"}">
  ${
    val
      ? `<div class="rowa"><section class="p glow" style="--c:${col}"><div class="h"><h2>Sales if it is approved</h2><span class="m">$bn a year${ours(p)}</span><span class="x key"><i style="--c:${col}"></i>at its odds<i style="--c:#56656B"></i>if it works<i style="--c:${col};opacity:.4"></i>after protection ends</span></div><div class="fill" data-draw="asset" data-id="${p.id}"></div></section>
  <section class="p"><div class="h"><h2>What the next step does</h2><span class="m">$ a share</span></div><div class="fill sp">${has(p.up) && has(p.dn) ? `<p class="say">${ev(p)}${p.gate ? `. The step priced is the ${esc(/^FDA/.test(p.gate) ? p.gate : p.gate[0].toLowerCase() + p.gate.slice(1))}` : ""}.</p><div class="fill" data-draw="fork" data-id="${p.id}"></div>` : `<p class="none">${ev(p)}<br>No value on success or failure on file.</p>${rankOf(p, D.compounds).length > 1 ? `<div><p class="lead"><b>${pct(p.ps / sum(D.compounds.map(q => q.ps || 0)))}</b> of the pipeline’s value</p>${valueStrip(p, D.compounds, "var(--pipe)")}</div>` : ""}`}${has(p.pos) ? `<div class="ods">${gauge(p.pos, 4.4, oddsC(p.pos))}<div><b class="blk">Chance of approval</b>${p.iv ? `<div class="iv"><i style="left:${p.iv[0] * 100}%;width:${(p.iv[1] - p.iv[0]) * 100}%"></i><u style="left:${p.pos * 100}%"></u></div><small class="m">95% range ${pct(p.iv[0])} to ${pct(p.iv[1])}</small>` : '<small class="m">no published range for this figure</small>'}</div></div>` : ""}</div></section></div>`
      : ""
  }
  <section class="p jr" style="--c:${col}"><div class="h"><h2>Road to market</h2>${m ? `<span class="chip ${m[1].days > 0 ? "y" : "g"}">date moved ${day(m[1].was)} to ${day(m[1].now)}</span>` : ""}${p.lt && p.lt.msg ? `<span class="m el ${p.lt.flag ? "flag" : ""}"${tp(esc(p.lt.msg))}>${esc(p.lt.msg)}</span>` : ""}</div><div class="line">${stop.map(([a, b, c]) => `<span class="${c}"><i></i><b>${a}</b><small>${b}</small></span>`).join("")}</div></section>
  <div class="rowb">${trialsPanel(p, `${p.n || 0} open${p.enr ? `, ${p.enr} enrolling` : ""}${p.done ? `, ${p.done} completed` : ""}`) || `<section class="p"><div class="h"><h2>Trials</h2></div><p class="none">${p.ev ? esc(typeof p.ev === "string" ? p.ev : p.ev.quote || p.ev.text || "Named in the company’s filing") : "No trial on file."}</p></section>`}</div></div>`
  );
}
export function trialsDraw(w, h, el) {
  const p = find(el.dataset.id),
    D1 = d => {
      const [y, m] = d.split("-");
      return +y + ((+m || 6) - 0.5) / 12;
    },
    L = p.st.slice().sort((a, b) => (PHX[b[2]] || 0) - (PHX[a[2]] || 0) || (a[4] < b[4] ? -1 : 1)),
    ds = L.filter(x => x[4]).map(x => D1(x[4])),
    a = Math.floor(Math.min(...ds, TODAY)),
    z = Math.max(Math.floor(TODAY) + 3, Math.ceil(Math.max(...ds, TODAY) + 0.15)),
    F = y => ((y - a) / (z - a)) * 100,
    mx = Math.max(...L.map(x => x[5] || 0), 1),
    wide = w > 800,
    g = wide
      ? "4.6rem minmax(0,1fr) 9.5rem 22rem 4.8rem 4.2rem"
      : "4.6rem minmax(0,1fr) minmax(0,.62fr) 4.6rem 3.4rem",
    st = z - a > 8 ? (wide ? 2 : Math.ceil((z - a) / 4)) : 1,
    yr = [];
  for (let y = a; y < z; y += st) yr.push(y);
  return `<div class="list tl"><div class="row hd" style="grid-template-columns:${g}"><span>Phase</span><span>What it tests</span>${wide ? "<span>Status</span>" : ""}<span class="ax">${yr.map(y => `<em style="left:${F(y)}%">${z - a > 5 || !wide ? "'" + String(y).slice(2) : y}</em>`).join("")}</span><span class="r">Result due</span><span class="r">Patients</span></div>${L.map(
    x => {
      const k = PHX[x[2]] || 0,
        d = x[4] && D1(x[4]);
      return `<a class="row" href="https://clinicaltrials.gov/study/${esc(x[0])}" target="_blank" rel="noopener" style="grid-template-columns:${g}"${tp(`<b>${esc(x[0])}</b> <span class="m">${esc(x[3])}</span><br>${esc(x[1])}`)}><span class="chip ${k === 3 ? "g" : k === 2 ? "pp" : ""}">${esc(x[2] || "No phase")}</span><span class="el">${esc(x[1])}</span>${wide ? `<span class="el soft s">${esc(x[3])}</span>` : ""}<span class="ln3"><u style="left:${F(TODAY)}%"></u>${d ? `<i style="left:${F(d)}%;width:${0.55 + 0.75 * Math.sqrt((x[5] || 0) / mx)}rem;--k:${d < TODAY ? "#7E9098" : k === 3 ? "var(--up)" : k === 2 ? "var(--pipe)" : "#41829A"}"></i>` : ""}</span><span class="r">${day(x[4])}</span><span class="r soft">${x[5] ? x[5].toLocaleString("en-GB") : ""}</span></a>`;
    },
  ).join("")}</div>`;
}
export function assetDraw(w, h, el) {
  const p = find(el.dataset.id),
    hy = Object.keys(p.hist || {})
      .map(Number)
      .sort((a, b) => a - b)
      .filter(y => y >= Y0 - 8 && y < Y0),
    mk = !p.next,
    a = hy[0] || (p.l0 ? Math.min(p.l0, Y0 + 4) - 1 : Y0 - 1),
    z = Math.min(Y0 + 19, p.fy && p.fy.length ? p.fy[p.fy.length - 1] : Y0),
    ys = [];
  for (let y = a; y <= z; y++) ys.push(y);
  if (!hy.length && !(p.fr && Math.max(...p.fr) > 0))
    return `<p class="none">${p.fr ? "Our forecast carries no sales for it" : "No sales or forecast on file"}${p.n ? ". Its trials are listed below" : ""}.</p>`;
  const rem = REM(),
    pad = [rem * 2.2, rem * 2.6, rem * 1.6, rem * 1.7],
    v = ys.map(y => (y < Y0 ? own(p, y) : p.fr ? (at(p, y) ?? (y < (p.l0 || 0) ? 0 : null)) : null)),
    mx = Math.max(...v.map(x => x || 0)),
    W = (w - pad[0] - pad[2]) / (ys.length - 1),
    X = i => pad[0] + i * W,
    Y = q => pad[1] + (1 - q / mx) * (h - pad[1] - pad[3]),
    base = h - pad[3],
    my = p.my,
    st = step(mx),
    k = v.indexOf(mx),
    c = mk ? pcol(p) : acol(p.area),
    big = ys.length > 1;
  let g = "",
    o = "";
  if (!big)
    return stack(w, h, { years: ys, series: [{ n: "Sales", c, v }], split: ys.filter(y => y < Y0).length });
  for (let q = 0; q <= mx * 1.02; q += st)
    g += `<line x1="${pad[0]}" x2="${w - pad[2]}" y1="${Y(q)}" y2="${Y(q)}" stroke="${q ? "#1F2E33" : "#3a525a"}"/><text class="mo" x="${pad[0] - 6}" y="${Y(q) + 4}" text-anchor="end">${+q.toFixed(3)}</text>`;
  ys.forEach((y, i) => {
    g += `<text class="mo" x="${X(i)}" y="${h - 4}" text-anchor="middle">${W > rem * 2.9 ? y : "'" + String(y).slice(2)}</text>`;
    if (v[i] > 0 && i !== k && !(Math.abs(i - k) === 1 && W < rem * 4.2))
      o += `<text class="mo" x="${X(i)}" y="${Y(v[i]) - 8}" text-anchor="${i ? (v[i] > (v[i - 1] || 0) * 1.12 ? "end" : v[i] < (v[i - 1] || 0) * 0.88 ? "start" : "middle") : "middle"}"${y === Y0 - 1 ? ' style="fill:var(--text);font-weight:600"' : ""}>${num(v[i])}</text>`;
    o += `<rect x="${X(i) - W / 2}" y="0" width="${W}" height="${base}" fill="transparent"${tp(`<b>${y}${y < Y0 ? " reported" : " forecast"}</b><br>${has(v[i]) ? bn(v[i]) : "none on file"}${!mk && v[i] ? `, ${bn(v[i] * p.pos)} at its odds` : ""}`)}/>`;
  });
  const mi = ys.indexOf(my),
    now = ys.indexOf(Y0) - 0.5;
  let mark = "";
  if (mi > 0) {
    const x = X(mi - 0.5),
      e = mi > ys.length * 0.86;
    mark += `<line x1="${x}" x2="${x}" y1="${rem * 0.3}" y2="${base}" stroke="#C4553B" stroke-dasharray="3 3"/><text x="${e ? x - 6 : x + 6}" y="${rem}" text-anchor="${e ? "end" : "start"}" style="fill:var(--downt)">protection ends</text>`;
  }
  if (now > 0 && mk)
    mark += `<line x1="${X(now)}" x2="${X(now)}" y1="${rem * 0.3}" y2="${base}" stroke="#E8EDEA" stroke-opacity=".4" stroke-dasharray="2 4"/>${mi - 0.5 - now > 2.4 || mi < 0 ? `<text x="${X(now) + 6}" y="${rem}">forecast</text>` : ""}`;
  return `<svg width="${w}" height="${h}" role="img">${g}${mark}<g class="flow">${shape(w, h, ys, v, { c, my, pad, hero: 1, inner: mk ? null : i => v[i] * p.pos })}</g><circle cx="${X(k)}" cy="${Y(mx)}" r="4" fill="${mk && ys[k] < Y0 ? "#DCE4E1" : c}" stroke="#E8EDEA" stroke-width="1.5"/><text class="mo hi" x="${X(k)}" y="${Y(mx) - 10}" text-anchor="middle" style="font-size:${rem * 1.15}px">${bn(mx)}</text>${o}</svg>`;
}
export const kv = l =>
  `<dl class="kv">${l
    .filter(q => q && has(q[1]) && q[1] !== "")
    .map(([k, v, t]) => `<dt>${k}</dt><dd class="${t || ""}">${v}</dd>`)
    .join("")}</dl>`;
export const top0 = (h, sub, figs = "") =>
  `<div class="top"><div><h1>${h}</h1><span class="m">${sub}</span></div><div class="figs" style="max-width:70rem">${figs}</div><button class="close" data-close>Close</button></div>`;
export const ff = (b, s, c = "") =>
  has(b) && b !== "" ? `<div><b class="${c}">${b}</b><span>${s}</span></div>` : "";
export const PW = {
    proxy: "A stand-in estimate",
    extrapolation: "Grown from reported sales",
    "bottom-up": "Built from patients and price",
    "broker or consensus": "Brokers or consensus",
    guidance: "Company guidance",
  },
  PV = {
    proxy: "#C98A4B",
    extrapolation: "#7E9098",
    "bottom-up": "#4C9A7A",
    "broker or consensus": "#D9B26B",
    guidance: "#5B9BE6",
  };
export const TAB = {
  products: () => [
    "Products",
    D.products,
    [
      [
        "Product",
        p => p.name,
        p => `<i class="q" style="--c:${pcol(p)}"></i><span class="name">${esc(p.name)}</span>`,
        "1.3fr",
      ],
      ["Area", p => p.area, p => esc(p.area ? short(p.area) : ""), "1fr"],
      ["Sales", p => salesNow(p)[0], p => bn(salesNow(p)[0]), "5rem", 1],
      ["Year", p => latest(p), p => salesNow(p)[1] || (latest(p) ? `FY${latest(p)}` : ""), "6.5rem"],
      ["Growth", p => p.g, p => `<span class="${cls(p.g)}">${pc(p.g)}</span>`, "4.6rem", 1],
      ["Peak sales", p => p.peak, p => bn(p.peak), "5.6rem", 1],
      ["$ a share", p => p.ps, p => ps(p.ps), "5.4rem", 1],
      [
        "Protected to",
        loeOf,
        p =>
          opened(p) ? `<span class="m">open${loeOf(p) ? ", " + day(loeOf(p)) : ""}</span>` : day(loeOf(p)),
        "8rem",
        1,
      ],
      [
        "What sets the date",
        p => p.vbasis || p.basis,
        p => `<span class="soft">${esc(basis(p.vbasis || p.basis))}</span>`,
        "1.6fr",
      ],
      ["Flags", p => threat(p).length, p => chips(threat(p)), "1.4fr"],
    ],
  ],
  loe: () => [
    "Loss of exclusivity",
    D.products.filter(p => loeOf(p) && !opened(p)).sort((a, b) => (loeOf(a) < loeOf(b) ? -1 : 1)),
    [
      [
        "Product",
        p => p.name,
        p => `<i class="q" style="--c:${pcol(p)}"></i><span class="name">${esc(p.name)}</span>`,
        "1.1fr",
      ],
      ["Protected to", loeOf, p => day(loeOf(p), 1), "7rem", 1],
      [
        "What sets it",
        p => p.vbasis || p.basis,
        p => `<span class="soft">${esc(basis(p.vbasis || p.basis))}</span>`,
        "1.6fr",
      ],
      [
        "US patent",
        p => p.stack && p.stack.gov && p.stack.gov[0],
        p => (p.stack && p.stack.gov ? esc(p.stack.gov[0]) : '<span class="m">none</span>'),
        "6rem",
        1,
      ],
      [
        "Listed after",
        p => p.stack && p.stack.later,
        p =>
          p.stack && p.stack.later ? `${p.stack.later} to ${p.stack.lto}` : '<span class="m">none</span>',
        "7rem",
        1,
      ],
      [
        "If the last patent holds",
        p => p.stack && p.stack.rng && p.stack.rng[4],
        p => {
          const r = p.stack && p.stack.rng;
          return r && r[4] !== r[2]
            ? `${day(r[4])}, value ${pc(r[5] / r[3] - 1)}`
            : '<span class="m">same date</span>';
        },
        "1.2fr",
        1,
      ],
      [
        "Generic filers",
        p => p.stack && p.stack.piv && p.stack.piv[0],
        p =>
          p.stack && p.stack.piv
            ? `${p.stack.piv[0]} since ${(p.stack.piv[1] || "").slice(0, 4)}${p.stack.piv[2] ? ", one approved" : ""}`
            : '<span class="m">none on the list</span>',
        "1.1fr",
        1,
      ],
      [
        "First-year loss",
        p => p.stack && p.stack.ero && p.stack.ero[1],
        p => (p.stack && p.stack.ero ? pct(p.stack.ero[1]) : ""),
        "6.4rem",
        1,
      ],
      ["Sales", p => salesNow(p)[0], p => bn(salesNow(p)[0]), "5rem", 1],
      ["$ a share", p => p.ps, p => ps(p.ps), "5.4rem", 1],
    ],
  ],
  med: () => [
    "Medicare demand",
    D.products.filter(p => p.md && p.md.sp > 0.0005).sort((a, b) => b.md.sp - a.md.sp),
    [
      ["Product", p => p.name, p => `<span class="name">${esc(p.name)}</span>`, "1.3fr"],
      ["Part", p => p.md.part, p => p.md.part, "3.5rem"],
      ["Spending", p => p.md.sp, p => bn(p.md.sp), "6rem", 1],
      ...[
        ["Change", "g"],
        ["Patients", "pt"],
        ["Use per patient", "use"],
        ["Price", "pr"],
        ["Our growth", "mg"],
        ["US reported growth", "us"],
      ].map(([n, k]) => [
        n,
        p => p.md[k],
        p => `<span class="${cls(p.md[k])}">${pc(p.md[k], 1)}</span>`,
        "8rem",
        1,
      ]),
      ["Negotiated price", p => p.ira && p.ira[0], p => (p.ira ? iraT(p) : ""), "1.2fr"],
    ],
  ],
  compounds: () => [
    "Compounds",
    filt(D.compounds)
      .slice()
      .sort((a, b) => (b.ps ?? -99) - (a.ps ?? -99)),
    [
      [
        "Compound",
        p => p.name,
        p => `<i class="q" style="--c:${acol(p.area)}"></i><span class="name">${esc(p.name)}</span>`,
        "1.4fr",
      ],
      ["Area", p => p.area, p => esc(short(p.area)), "1fr"],
      ["Phase", p => (PHX[p.ph] || 0) + p.ph, p => esc(p.ph), "8rem"],
      ["Next event", p => p.next && p.next[1], p => ev(p), "1.7fr"],
      [
        "Moved",
        p => p.mv[0] && p.mv[0].days,
        p => {
          const m = mvTxt(p);
          return m ? `<span class="chip ${m[1].days > 0 ? "y" : "g"}">${m[0]}</span>` : "";
        },
        "5rem",
      ],
      ["Odds", p => p.pos, p => pct(p.pos), "4rem", 1],
      ["$ a share", p => p.ps, p => ps(p.ps), "5.4rem", 1],
      ["If it works", p => p.up, p => `<span class="up">${ps(p.up)}</span>`, "6rem", 1],
      ["If it fails", p => p.dn, p => `<span class="down">${ps(p.dn)}</span>`, "6rem", 1],
      ["Peak sales", p => p.peak, p => bn(p.peak), "6rem", 1],
      ["First sales", p => p.l0, p => p.l0 || "", "5.4rem", 1],
      ["Trials", p => p.n, p => p.n || "", "4rem", 1],
      ["Patients", p => p.pts, p => (p.pts ? p.pts.toLocaleString("en-GB") : ""), "5rem", 1],
    ],
  ],
};
export function tableSheet(k) {
  const [t, rows, cols] = TAB[k](),
    g = cols.map(c => (/fr$/.test(c[3]) ? `minmax(0,${c[3]})` : c[3])).join(" ");
  if (S.sort) {
    const [i, d] = S.sort,
      f = cols[i][1];
    rows.sort((a, b) => {
      const x = f(a),
        y = f(b);
      return !has(x) || x === "" ? 1 : !has(y) || y === "" ? -1 : (x < y ? -1 : x > y ? 1 : 0) * d;
    });
  }
  return (
    top0(t, `${rows.length} for ${esc(D.name)}. Click a heading to sort, a row to open it`) +
    `<section class="p"><div class="fill"><div class="list"><div class="row hd" style="grid-template-columns:${g}">${cols.map((c, i) => `<button class="hdb ${c[4] ? "r" : ""}" data-sort="${i}">${c[0]}${S.sort && S.sort[0] === i ? (S.sort[1] > 0 ? " ↑" : " ↓") : ""}</button>`).join("")}</div>${rows.map(p => `<button class="row" data-a="${p.id}" style="grid-template-columns:${g}">${cols.map(c => `<span class="${c[4] ? "r" : "el"}">${c[2](p) ?? ""}</span>`).join("")}</button>`).join("")}</div></div></section>`
  );
}

/** What is drawn inside an open card, by the name on its element. */
export const SHEETS = {
  asset: assetDraw,
  trials: trialsDraw,
  fork: (w, h, el) => fork(find(el.dataset.id), w, h),
};
