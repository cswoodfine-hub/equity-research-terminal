// The strip, the two sides and what is drawn inside their panels, the map and the cards included.

import { small } from "./frame.js";
import { D, FY, HY, S, TODAY, Y0, range, yearOf } from "./state.js";
import {
  $,
  own,
  GREY,
  OTHER,
  PHX,
  acol,
  at,
  basis,
  bn,
  brief,
  bucket,
  chips,
  cls,
  cnt,
  day,
  ends2,
  esc,
  ev,
  has,
  iraT,
  latest,
  loeOf,
  mvTxt,
  opened,
  pc,
  pcol,
  pct,
  ps,
  salesNow,
  short,
  sum,
  threat,
  tight,
  tp,
  yrs,
} from "./core.js";
import { REM, RV, bars, donut, forget, river, shape } from "./charts.js";

export const sw = (k, opts) =>
  `<div class="sw" data-k="${k}">${opts.map(([v, l, c]) => `<button data-v="${v}" class="${c || ""}" aria-pressed="${S[k] === v}">${l}</button>`).join("")}</div>`;
export const all = (what, n, w = "All") => `<button class="all pl" data-all="${what}">${w} ${n}</button>`;
export let no = 0;
export const panel = (title, extra, body, c = "") =>
  `<section class="p ${c}"><div class="h"><h2><span class="no">${++no}</span>${title}</h2>${extra}</div>${body}</section>`;
export function rail(i) {
  const r = RV,
    y = r.years[i],
    t = r.tot[i],
    pv = i ? r.tot[i - 1] : 0,
    el = $("[data-draw=rail]");
  if (!el) return;
  const rem = REM(),
    h = el.clientHeight,
    w = el.clientWidth,
    last = q => (/^Not split|smaller products$/.test(q.s.n) ? 1 : 0),
    l = r.series
      .map(s => ({ s, v: Math.max(0, s.v[i] || 0), b: i ? s.v[i - 1] || 0 : 0 }))
      .filter(q => q.v > 0.0004)
      .sort((a, b) => last(a) - last(b) || b.v - a.v),
    sz = Math.min(rem * 10.5, w * 0.46),
    k = Math.max(3, Math.floor((h - sz - rem * 2.6) / (rem * 1.62))),
    hd = l.slice(0, l.length > k ? k - 1 : k),
    tl = l.slice(hd.length);
  if (tl.length) hd.push({ s: { n: `${tl.length} more`, c: OTHER }, v: sum(tl.map(q => q.v)), b: 0 });
  const row = q =>
    `<${q.s.id ? "button" : "div"} class="row" ${q.s.id ? `data-a="${q.s.id}"` : ""}><span><i class="q" style="--c:${q.s.f ? "#8B7FC7" : q.s.c}"></i><span class="el">${esc(q.s.n)}</span></span><span class="r">${bn(q.v)}</span><span class="r soft">${pct(q.v / t)}</span><span class="r ${cls(q.b > 0.02 ? q.v / q.b - 1 : null)}">${q.b > 0.02 && q.v / q.b < 10 ? pc(q.v / q.b - 1) : ""}</span></${q.s.id ? "button" : "div"}>`;
  const parts = l.map(q => ({
    v: q.v,
    c: q.s.f ? "#8B7FC7" : q.s.c,
    id: q.s.id,
    n: q.s.n,
    t: `${bn(q.v)}, ${pct(q.v / t)} of ${y}`,
  }));
  el.innerHTML = `<div class="rt"><div><b class="yr">${y}</b><span class="m">${i < r.split ? "reported" : "forecast"}</span><b class="tl">${bn(t)}</b><span class="mo ${cls(pv > 0.02 ? t / pv - 1 : null)}">${pv > 0.02 && t / pv < 10 ? pc(t / pv - 1) + '<i class="m"> on the year</i>' : ""}</span></div>${t > 0 ? donut(sz, parts) : ""}</div><div class="leg"><div class="row hd"><span>${S.by === "product" ? "Product" : "Disease area"}</span><span class="r">Sales</span><span class="r">Share</span><span class="r">Growth</span></div>${hd.map(row).join("")}</div>`;
  RV.i = i;
}
export function cursor(i) {
  const c = $("#cur"),
    r = RV;
  if (c)
    c.innerHTML =
      i === null
        ? ""
        : r.bw
          ? `<rect x="${r.X(i) - r.W / 2}" y="${r.T - 20}" width="${r.W}" height="${r.base - r.T + 20}" rx="4" fill="#E8EDEA" fill-opacity=".1"/>`
          : `<line x1="${r.X(i)}" x2="${r.X(i)}" y1="${r.T - 12}" y2="${r.base}" stroke="#E8EDEA" stroke-opacity=".8"/><circle cx="${r.X(i)}" cy="${r.Y(r.tot[i])}" r="3.5" fill="#E8EDEA"/>`;
}

/* ---- cards ---- */
export function prodCard(p) {
  const CY = range(Y0 - 5, Y0 + 10),
    [s, w] = salesNow(p),
    l = loeOf(p),
    n = l ? yrs(l) : null,
    op = opened(p),
    k = !has(n) || op ? "var(--muted)" : n < 3 ? "var(--downt)" : n < 7 ? "var(--flag)" : "var(--upt)",
    v = CY.map(y => (y < Y0 ? own(p, y) : at(p, y))),
    c = pcol(p),
    my = p.my || +(l || "").slice(0, 4) || null,
    hy = CY.filter((y, i) => has(v[i])),
    past = hy.length && !hy.some(y => y >= Y0),
    pys = past ? CY.filter(y => y >= hy[0] && y <= Math.max(hy[hy.length - 1], hy[0] + 1)) : CY,
    sv = shape(300, 60, pys, past ? pys.map(y => own(p, y)) : v, {
      c,
      my: my || undefined,
      pad: [0, 15, 0, 0],
    }),
    pi = has(p.peak) ? CY.indexOf(p.py) : -1;
  return `<button class="card" data-a="${p.id}" style="--c:${c}"><span class="a"><span class="t"><b class="el">${esc(p.name)}</b><small class="el">${esc((p.gen || (p.area ? short(p.area) : "no area on file")).toLowerCase())}</small></span><span class="vl">${has(p.ps) ? `<b>${ps(p.ps)}</b><small>a share</small>` : "<small>not valued</small>"}</span></span>
  <span class="gr${past ? " old" : ""}">${past ? `<small class="pk" style="right:.8rem">${hy.length > 1 ? `${hy[0]} to ${hy[hy.length - 1]}` : hy[0]}, no forecast</small>` : ""}${sv ? `<svg viewBox="0 0 300 60" preserveAspectRatio="none">${sv}</svg>` : ""}${pi >= 0 && p.peak > 0.0005 ? `<small class="pk" style="${pi > 7 ? `right:${Math.min(76, ((15 - pi) / 15) * 100)}%;transform:translateX(${pi > 13 ? 0 : 30}%)` : `left:${(pi / 15) * 100}%`}">peak ${bn(p.peak)}</small>` : ""}</span>
  <span class="ft"><b>${has(s) ? bn(s) : ""}</b>${has(s) ? "" : '<span class="m">no sales on file</span>'}${latest(p) === D.y0 && has(p.g) ? `<span class="mo ${cls(p.g)}">${pc(p.g)}</span>` : `<span class="m n">${w}</span>`}<span class="pr" style="--k:${k}">${l ? `${op ? "open since" : "to"} ${day(l)}` : "no date"}</span></span>
  <span class="ch">${p.nc ? '<span class="chip">not in the total</span> ' : ""}${chips(tight(p), 2) || `<span class="m">${p.comp ? "no copy filed or selling" : p.gen && p.area ? esc(short(p.area)) : ""}</span>`}</span></button>`;
}
export const gauge = (x, sz = 3.3, c = "var(--pipe)") => {
  const r = 15.9;
  return `<svg class="ga" viewBox="0 0 40 40" style="width:${sz}rem;height:${sz}rem"><circle cx="20" cy="20" r="${r}" fill="none" stroke="#0C1417" stroke-width="5"/><circle cx="20" cy="20" r="${r}" fill="none" style="stroke:${c}" stroke-width="5" stroke-linecap="round" pathLength="100" stroke-dasharray="${Math.max(0.5, x * 100)} 100" transform="rotate(-90 20 20)"/><text x="20" y="24" text-anchor="middle">${Math.round(x * 100)}%</text></svg>`;
};
export const oddsC = x => (x >= 0.695 ? "var(--upt)" : x >= 0.395 ? "var(--flag)" : "var(--downt)");
export const chevs = ph => {
  const k = PHX[ph] || 0;
  return `<span class="cvs">${["Phase 1", "Phase 2", "Phase 3", "FDA"].map((x, i) => `<i class="${i < k - 1 ? "on" : i === k - 1 ? "now" : ""}">${x}</i>`).join("")}</span>`;
};
export const pips = x => `<span class="pips" style="--x:${x * 100}%"></span>`;
export function compCard(p) {
  const GY = range(Y0, Y0 + 18),
    m = mvTxt(p),
    legs = has(p.up) && has(p.dn);
  return `<button class="card cc" data-a="${p.id}" style="--c:var(--pipe)"><span class="a"><span class="t"><b class="el">${esc(p.name)}</b><small class="el"><i class="q" style="--c:${acol(p.area)}"></i>${esc(short(p.area))}, ${p.n ? `${p.n} trial${p.n > 1 ? "s" : ""}` : "named in filing"}${p.nc ? ', <i class="nc">not in the total</i>' : ""}</small></span><span class="vl">${has(p.ps) ? `<b>${ps(p.ps)}</b><small>a share</small>` : "<small>not valued</small>"}</span></span>
  ${chevs(p.ph)}
  ${has(p.pos) ? `<span class="od" style="--o:${oddsC(p.pos)}"><b class="pc">${pct(p.pos)}</b><span class="pw">${pips(p.pos)}<small>chance of approval</small></span>${legs ? `<span class="wf"><small>works <b class="up">${ps(p.up)}</b></small><small>fails <b class="down">${ps(p.dn)}</b></small></span>` : ""}</span>` : `<span class="od m s">${p.pts ? `No odds yet, ${p.pts.toLocaleString("en-GB")} patients in its trials` : "No odds yet"}</span>`}
  ${
    S.tall && p.fr
      ? `<span class="gr2"><svg viewBox="0 0 300 60" preserveAspectRatio="none">${shape(
          300,
          60,
          GY,
          GY.map(y => at(p, y) || 0),
          { c: "#8B7FC7", my: p.my || undefined, pad: [0, 3, 0, 0] },
        )}</svg><small>forecast sales, ${GY[0]} to ${GY[GY.length - 1]}</small></span>`
      : ""
  }
  <span class="ft"><span class="el">${ev(p, 1)}</span>${m ? `<span class="chip ${m[1].days > 0 ? "y" : "g"}">${m[0]}</span>` : ""}<span class="x m">${has(p.peak) ? `peak ${bn(p.peak)}` : ""}</span></span></button>`;
}

/* ---- the pipeline map: left to right towards the market, bigger circle, worth more ---- */
export function mapDraw(w, h, el) {
  const P = D.compounds,
    V = P.filter(p => has(p.ps)).sort((a, b) => b.ps - a.ps),
    mx = Math.max(...V.map(p => p.ps), 0.01),
    rem = REM(),
    bk = bucket,
    few = P.length <= 14,
    ar = {};
  P.forEach(p => {
    const a = p.area || "Area not stated";
    (ar[a] = ar[a] || []).push(p);
  });
  const val = a => sum(cnt(ar[a]).map(p => p.ps || 0)),
    rk = a => (ar[a].some(p => has(p.ps)) ? val(a) : -1e6),
    by = (a, b) => (a === "*") - (b === "*") || rk(b) - rk(a) || ar[b].length - ar[a].length,
    MISC = ["Healthy volunteers", "Area not stated", "Other"];
  let A = Object.keys(ar).sort(by);
  /* six areas at most, the rest in one row */
  const keep = A.filter(a => !MISC.includes(a) || val(a) > 0.1 * sum(cnt(V).map(p => p.ps))).slice(0, 6),
    rest = A.filter(a => !keep.includes(a));
  if (rest.length > 1) {
    ar["*"] = rest.flatMap(a => ar[a]);
    A = keep.concat("*");
  } else A = keep.concat(rest);
  S.rest = rest.length > 1 ? rest : [];
  const big = Math.min(few ? 4.6 : 2.5, ((h / rem - 3) / A.length) * 0.84),
    dia = p => Math.max(0.8, Math.sqrt(Math.max(0, p.ps) / mx) * big),
    any = k => P.some(p => bk(p) === k && has(p.ps)),
    wt = [0, 1, 2].map(k => (any(k) ? (k === 2 ? 2.6 : k === 1 ? 1.68 : 0.85) : few ? 0.62 : 0.5));
  const hold = (k, j) =>
    Math.max(
      0.9,
      ...A.map(a => {
        const q = ar[a].filter(p => bk(p) === k && has(p.ps)).sort((x, y) => y.ps - x.ps)[j];
        return q ? dia(q) : 0;
      }),
    );
  const make = n => {
    const cell = (a, k) => {
      const l = ar[a].filter(p => bk(p) === k).sort((x, y) => (y.ps ?? -99) - (x.ps ?? -99)),
        nm = l.filter(p => has(p.ps) && (few || p.ps > 0.045)).slice(0, n[k]),
        r = l.length - nm.length;
      return `<div class="cell ${S.area && S.area !== a ? "off" : ""}" style="--c:${acol(a === "*" ? "Other" : a)};grid-template-columns:${any(k) ? `repeat(${n[k]},minmax(0,1fr)) 2.3rem` : "2.5rem"}">${nm.map((p, j) => `<button class="bub" data-a="${p.id}"${j === nm.length - 1 && nm.length < n[k] ? ` style="grid-column:${j + 1}/${n[k] + 1}"` : ""}${tp(`<b>${esc(p.name)}</b> <span class="m">${esc(p.ph)}, ${esc(short(p.area))}</span><br>${ps(p.ps)} a share at ${pct(p.pos)} odds, peak ${bn(p.peak)}${p.nc ? ". Not counted in the company total" : ""}<br>${ev(p)}`)}><u style="width:${hold(k, j)}rem"><i style="width:${dia(p)}rem;height:${dia(p)}rem"></i></u><span><em>${esc(p.name)}</em><b>${ps(p.ps)}</b></span></button>`).join("")}${r ? `<button class="more${nm.length ? " z" : ""}" data-cell="${esc(a)}|${k}" aria-pressed="${S.bk === k && S.cell === a}"${tp(`${r} ${nm.length ? "more " : ""}in ${a === "*" ? "the other areas" : esc(short(a))}, Phase ${k + 1}<br><span class="m">Click to list ${l.length === 1 ? "it" : "them"} on the right</span>`)}>${nm.length ? "+" : ""}${r}</button>` : ""}</div>`;
    };
    return `<div class="map3" style="grid-template-columns:9rem ${wt.map(x => `minmax(0,${x}fr)`).join(" ")} 4.4rem;grid-template-rows:3rem repeat(${A.length},minmax(0,1fr))"><span class="hd0"></span>${[
      "Phase 1",
      "Phase 2",
      "Phase 3",
    ]
      .map((x, k) => {
        const l = P.filter(p => bk(p) === k),
          v = sum(cnt(l).map(p => p.ps || 0));
        return `<span class="chev c${k}"${k || !P.some(p => !PHX[p.ph]) ? "" : tp("Includes compounds with no phase on file")}><b>${x}</b><small>${l.length}${wt[k] > 1 || few ? ` compound${l.length === 1 ? "" : "s"}` : " in all"}${v > 0.005 && wt[k] > 1 ? `, <em>${ps(v)}</em> a share` : ""}</small></span>`;
      })
      .join("")}<span class="hd0 r">$ a share</span>
    ${A.map(a => `<button class="ar" ${a === "*" ? `disabled title="${rest.map(short).join(", ")}"` : `data-area-set="${esc(a)}" aria-pressed="${S.area === a}"`}><i class="q" style="--c:${acol(a === "*" ? "Other" : a)}"></i><span class="el">${a === "*" ? "Other areas" : esc(short(a))}</span></button>${[0, 1, 2].map(k => cell(a, k)).join("")}<b class="wv ${val(a) < -0.005 ? "down" : ""}">${ar[a].some(p => has(p.ps)) ? ps(val(a)) : '<span class="m">none</span>'}</b>`).join("")}</div>`;
  };
  el.innerHTML = make([1, 2, w < 700 ? 2 : 3]);
  return null;
}
export const pipeAt = (y, un) => sum(cnt(D.compounds).map(c => (at(c, y) || 0) * (un ? 1 : c.pos || 0)));
export function buildSeries() {
  const ys = HY.concat(FY),
    val = p => ys.map(y => (y < Y0 ? own(p, y) : at(p, y)));
  let se = [];
  if (S.by === "product") {
    const head = cnt(D.products)
        .filter(p => p.fr && D.pal[p.id])
        .sort((a, b) => Math.max(...b.fr) - Math.max(...a.fr)),
      rest = cnt(D.products).filter(p => !head.includes(p) && (p.fr || Object.keys(p.hist).length));
    se = head.map(p => ({ n: p.name, c: pcol(p), v: val(p), id: p.id }));
    if (rest.length)
      se.push({
        n: `${rest.length} other products`,
        c: OTHER,
        v: ys.map((_, i) => sum(rest.map(p => val(p)[i]))),
      });
  } else {
    const g = {};
    cnt(D.products).forEach(p => {
      const a = p.area || "Area not stated",
        v = val(p);
      g[a] = (g[a] || ys.map(() => 0)).map((x, i) => x + (v[i] || 0));
    });
    se = Object.entries(g)
      .filter(q => sum(q[1]))
      .sort((a, b) => sum(b[1]) - sum(a[1]))
      .map(([a, v]) => ({ n: short(a), c: acol(a), v, area: a }));
  }
  D.lines.forEach((l, i) =>
    se.push({ n: l.line, c: GREY[i % 5], v: ys.map(y => (y < Y0 ? null : at(l, y))) }),
  );
  const hist = ys.map((y, i) => (y < Y0 && D.tot[y] ? Math.max(0, D.tot[y] - sum(se.map(s => s.v[i]))) : 0));
  if (sum(hist)) se.push({ n: "Not split out", c: "#28343A", v: hist });
  if (S.pipe !== "off" && D.compounds.some(c => c.fr))
    se.push({
      n: S.pipe === "all" ? "Pipeline, if all of it works" : "Pipeline, at its odds",
      c: "#8B7FC7",
      f: "url(#hp)",
      v: ys.map(y => (y < Y0 ? null : pipeAt(y, S.pipe === "all"))),
    });
  return { ys, se };
}
export function marketed() {
  no = 0;
  const P = D.products;
  return `<div class="grid g1">
  ${panel(
    "Sales build",
    `<span class="m n hide">$bn, every product, ${HY[0]} to ${FY[FY.length - 1]}${D.fx ? `, ${esc(D.fx[0])} at $${D.fx[1]}` : ""}</span><span class="x"></span>${sw(
      "pipe",
      [
        ["off", "No pipeline"],
        ["odds", "At its odds"],
        ["all", "If all works"],
      ],
    )}${sw("by", [
      ["product", "Product"],
      ["area", "Disease area"],
    ])}${sw("shape", [
      ["wave", "Waves"],
      ["col", "Bars"],
    ])}`,
    `<div class="fill duo"><div data-draw="build"></div><div data-draw="rail" class="rail"></div></div>`,
    "glow wide2",
  )}
  ${panel("Products", `<span class="m">by value a share</span><span class="x pg"></span>${all("products", "", "Table")}`, `${pills(P, "m")}<div class="fill" data-draw="cards"></div>`, "tall")}
  ${panel("Loss of exclusivity", `<span class="m hide">soonest first</span><span class="x"></span>${all("loe", "", "Detail")}`, `<div class="fill" data-draw="loe"></div>`)}
  ${panel(
    "Medicare demand",
    `<span class="m">${D.medY || ""}</span><span class="x"></span>${sw("med", [
      ["d", "Demand"],
      ["a", "Access"],
    ])}${all("med", "", "Detail")}`,
    `<div class="fill" data-draw="med"></div>`,
  )}</div>`;
}
export const areasOf = l => {
  const g = {};
  l.forEach(p => {
    const a = p.area || "Area not stated";
    g[a] = (g[a] || 0) + 1;
  });
  return Object.entries(g).sort((a, b) => b[1] - a[1]);
};
export const fit = (l, w) => {
  const rem = REM();
  let x = 0,
    i = 0;
  const wd = q => (q[1].length + String(q[2]).length) * rem * 0.47 + rem * (q[3] ? 3.1 : 2.1);
  for (; i < l.length; i++) {
    x += wd(l[i]);
    if (x > w - (i < l.length - 1 ? rem * 5.6 : 0)) break;
  }
  return i;
};
export const pillRow = (l, w, on, key) => {
  const k = fit(l, w),
    b = ([v, n, c, q, p]) =>
      `<button ${key}="${esc(v)}" aria-pressed="${p}">${q ? `<span class="q" style="--c:${q}"></span>` : ""}${esc(n)}<i>${c}</i></button>`,
    r = l.slice(k);
  return `<div class="pills" style="--on:${on}">${l.slice(0, k).map(b).join("")}${r.length ? `<select data-more="${key}" aria-label="More filters"><option value="">${r.find(q => q[4]) ? esc(r.find(q => q[4])[1]) : "More"}</option>${r.map(q => `<option value="${esc(q[0])}">${esc(q[1])} (${q[2]})</option>`).join("")}</select>` : ""}</div>`;
};
export function pills(l, side) {
  const w = (!small() ? innerWidth * (side === "m" ? 0.33 : 0.312) : innerWidth - 50) - 22;
  if (side === "m")
    return pillRow(
      [
        ["", "All", l.length, "", !S.area],
        ...areasOf(l)
          .sort((a, b) => (a[0] === "Area not stated") - (b[0] === "Area not stated"))
          .map(([a, n]) => [a, short(a), n, acol(a), S.area === a]),
      ],
      w,
      "#24483b",
      "data-area-set",
    );
  const g = {};
  l.forEach(p => (g[p.ph] = (g[p.ph] || 0) + 1));
  const ord = ["Phase 3", "Phase 2/3", "Phase 4", "Phase 2", "Phase 1/2", "Phase 1"];
  const o = p => (ord.indexOf(p) + 9) % 9;
  return pillRow(
    [
      [
        "",
        S.bk !== null
          ? `${S.cell === "*" ? "Other areas" : short(S.cell)}, Phase ${S.bk + 1}, show all`
          : S.area
            ? short(S.area) + " only, show all"
            : "All",
        S.area || S.bk !== null ? "×" : l.length,
        "",
        !S.ph,
      ],
      ...Object.entries(g)
        .sort((a, b) => o(a[0]) - o(b[0]))
        .map(([a, n]) => [
          a,
          a === "named in the filing" ? "In filing" : a === "unphased" ? "No phase" : a,
          n,
          "",
          S.ph === a,
        ]),
    ],
    w,
    "#4a4378",
    "data-ph-set",
  );
}
export const filt = l =>
  l.filter(
    p =>
      (!S.area || (p.area || "Area not stated") === S.area) &&
      (!S.ph || p.ph === S.ph) &&
      (S.bk === null ||
        (bucket(p) === S.bk &&
          (S.cell === "*"
            ? S.rest.includes(p.area || "Area not stated")
            : (p.area || "Area not stated") === S.cell))),
  );
/* ---- the pipeline page ---- */
export function pipeline() {
  no = 0;
  const P = D.compounds,
    v = P.filter(p => has(p.ps));
  return `<div class="grid g2">
  ${panel("Pipeline map", `<span class="m hide">left to right, closer to market</span><span class="x lg"><i style="width:1.15rem;height:1.15rem"></i><i style="width:.7rem;height:.7rem"></i>bigger circle, worth more<span class="more" style="margin-left:.9rem">+3</span>more compounds, click to list</span>`, `<div class="fill" data-draw="map"></div>`, "glow wide2")}
  ${panel("Compounds", `<span class="okey hide"><i style="--c:var(--upt)"></i>70%+<i style="--c:var(--flag)"></i>40%+<i style="--c:var(--downt)"></i>under 40%</span><span class="x pg"></span>${all("compounds", "", "Table")}`, `${pills(P, "p")}<div class="fill" data-draw="cards"></div>`, "tall")}
  ${panel(
    D.mk[0] ? "Filling the gap" : "Sales to come",
    `<span class="m">$bn</span><span class="x"></span>${sw("pipe", [
      ["odds", "At its odds"],
      ["all", "If all works"],
    ])}`,
    `<p class="say" data-say></p><div class="fill" data-draw="gap"></div>`,
    "glow",
  )}
  ${panel("Road to market", `<span class="m hide">next event, then launch to loss of exclusivity</span><span class="x"></span>${all("compounds", v.length, "All")}`, `<div class="fill" data-draw="road"></div>`)}</div>`;
}

export const DRAW = {
  build(w, h) {
    const { ys, se: raw } = buildSeries(),
      ln = raw.filter(s => GREY.includes(s.c)),
      all = ln.length > 1 ? raw.filter(s => !ln.includes(s)) : raw;
    if (ln.length > 1)
      all.splice(
        all.findIndex(s => /^(Not split|Pipeline)/.test(s.n)) + 1
          ? all.findIndex(s => /^(Not split|Pipeline)/.test(s.n))
          : all.length,
        0,
        { n: "Other company lines", c: GREY[0], v: ys.map((_, i) => sum(ln.map(s => s.v[i]))) },
      );
    const tt = ys.map((_, i) => sum(all.map(s => s.v[i]))),
      mx = Math.max(...tt),
      wave = S.shape === "wave",
      tiny = s => s.id && Math.max(...s.v.map(x => x || 0)) < 0.016 * mx,
      small = all.filter(tiny),
      oth = all.find(s => /other products$/.test(s.n)),
      se = all.filter(s => !tiny(s) && s !== oth),
      n0 = small.length + (oth ? +oth.n.split(" ")[0] : 0);
    if (n0) {
      const l = small.concat(oth || []),
        i = se.findIndex(s => !s.id);
      se.splice(i < 0 ? se.length : i, 0, {
        n: `${n0} smaller products`,
        c: OTHER,
        v: ys.map((_, i) => sum(l.map(s => s.v[i]))),
      });
    }
    if (!mx) {
      forget();
      return `<p class="none">${esc(D.none || "No product sales on file.")}</p>`;
    }
    const rem = REM(),
      ends = [],
      used = [],
      W = (w - rem * 3.2) / (ys.length - 1);
    cnt(D.products)
      .filter(p => p.fr && p.my && p.my >= Y0 && p.my <= ys[ys.length - 1] && Math.max(...p.fr) > 0.012 * mx)
      .sort((a, b) => a.my - b.my || Math.max(...b.fr) - Math.max(...a.fr))
      .forEach(p => {
        const x = ys.indexOf(p.my) * W,
          wd = p.name.length * rem * 0.52 + rem * 1.4,
          left = ys.indexOf(p.my) > ys.length - 4,
          q = left ? [x - wd, x + rem * 0.5] : [x - rem * 0.5, x + wd];
        for (let r = 0; r < 3; r++)
          if (!used.some(u => u[0] === r && u[1] < q[1] && u[2] > q[0])) {
            used.push([r, ...q]);
            ends.push({ id: p.id, n: p.name, y: p.my, d: day(loeOf(p)), c: pcol(p), row: r });
            break;
          }
      });
    return wave
      ? river(w, h, { years: ys, series: se, split: HY.length, ends })
      : bars(w, h, { years: ys, series: se, split: HY.length, ends });
  },
  rail() {
    requestAnimationFrame(() => RV && rail(RV.split - 1));
    return "";
  },
  gap(w, h, el) {
    const ys = range(Y0 - 1, Math.min(D.end, Y0 + 14)),
      then = Math.min(ys[ys.length - 1], Y0 + 9),
      mk = ys.map(y =>
        y < Y0 ? D.tot[y] : sum(cnt(D.products).map(p => at(p, y))) + sum(D.lines.map(l => at(l, y))),
      ),
      un = S.pipe === "all",
      top = cnt(D.compounds)
        .filter(c => c.fr)
        .sort((a, b) => Math.max(...b.fr) * b.pos - Math.max(...a.fr) * a.pos),
      H = top.slice(0, 7),
      se = [{ n: "Marketed", c: "#35705A", v: mk }];
    const V = ["#8B7FC7", "#A79DDB", "#7468B3", "#BDB5E6", "#6357A0", "#988DD0", "#CFC9EE"];
    H.forEach((c, i) =>
      se.push({
        n: c.name,
        id: c.id,
        c: V[i],
        v: ys.map(y => (y < Y0 ? null : (at(c, y) || 0) * (un ? 1 : c.pos))),
      }),
    );
    const r = top.slice(7);
    if (r.length)
      se.push({
        n: `${r.length} more compounds`,
        c: "#4F4685",
        v: ys.map(y => (y < Y0 ? null : sum(r.map(c => (at(c, y) || 0) * (un ? 1 : c.pos))))),
      });
    const i = ys.indexOf(then),
      pk = mk.slice(1),
      top0 = Math.max(...pk),
      py = ys[1 + pk.indexOf(top0)],
      pi = sum(se.slice(1).map(s => s.v[i])),
      sy = $("[data-say]");
    if (sy)
      sy.innerHTML =
        sum(mk) > 0.05
          ? `By ${then} marketed products sell <b>${bn(mk[i])}</b>, ${py < then && top0 - mk[i] > 0.05 * top0 ? `${bn(top0 - mk[i])} below their ${py} peak` : "close to their peak"}. The pipeline adds <b class="mo" style="color:var(--pipet)">${bn(pi)}</b> ${un ? "if every compound works" : "at its odds"}.`
          : `Pipeline sales reach <b class="mo" style="color:var(--pipet)">${bn(Math.max(...ys.map((_, j) => sum(se.map(s => s.v[j])))))}</b> ${un ? "if every compound works" : "at its odds"}.`;
    h = el.clientHeight;
    if (!sum(se.flatMap(s => s.v))) return '<p class="none">No sales forecast on file.</p>';
    return bars(w, h, { years: ys, series: se, split: 1, ends: [], mini: 1 });
  },
  loe(w, h, el) {
    const l = D.products
      .filter(p => loeOf(p) && !opened(p) && (p.rev || has(p.ps)))
      .sort((a, b) => (loeOf(a) < loeOf(b) ? -1 : 1));
    if (!l.length) return '<p class="none">No loss of exclusivity date on file.</p>';
    el.classList.add("scr");
    requestAnimationFrame(() => ends2(el));
    return `<div class="list lo"><div class="row hd" style="grid-template-columns:${LC}"><span>Next to open</span><span>Protected to</span><span>What sets the date</span><span class="r">Sales</span><span>Challengers</span><span class="r">$ a share</span></div>${l.map(loeRow).join("")}</div>`;
  },
  med(w, h, el) {
    const P = D.products.filter(p => p.md && p.md.sp > 0.0005).sort((a, b) => b.md.sp - a.md.sp),
      b = D.typical,
      Q = D.products
        .filter(p => p.pay && (p.pay[1] || p.pay[3]))
        .sort((a, b) => (b.pay[1] || 0) - (a.pay[1] || 0));
    const acc = k =>
      `<div class="row hd" style="grid-template-columns:${AC}"><span></span><span class="r">Prescribers</span><span>On plans’ drug lists</span><span class="r"></span><span class="r">Approval first</span></div>${Q.slice(
        0,
        k,
      )
        .map(p => {
          const [y, n0, , f, t, pa] = p.pay;
          return `<button class="row" data-a="${p.id}" style="grid-template-columns:${AC}"${tp(`<b>${esc(p.name)}</b><br>${n0 ? `${n0.toLocaleString("en-GB")} Medicare prescribers in ${y}<br>` : ""}${t ? `On ${f} of ${t} Part D drug lists${f ? `, ${pa} of them asking for approval first` : ""}` : "Not matched to a Part D drug list"}`)}><span class="el name">${esc(p.name)}</span><span class="r">${n0 ? (n0 >= 1000 ? Math.round(n0 / 1000) + "k" : n0) : '<span class="m">none</span>'}</span>${t ? `<span class="rw" style="height:.5rem"><i style="width:${(f / t) * 100}%;--k:var(--up)"></i></span><span class="r">${pct(f / t)}</span>` : "<span></span><span></span>"}<span class="r ${f && pa / f > 0.5 ? "flag" : ""}">${f ? pct(pa / f) : ""}</span></button>`;
        })
        .join("")}`;
    requestAnimationFrame(() => el.querySelectorAll(".scr").forEach(ends2));
    const access = D.payer
      ? `<p class="s m el" style="padding-top:.25rem"${tp(esc(D.payer.nlm))}>${esc(D.payer.cover)}. Drug codes from the National Library of Medicine.</p>`
      : "";
    const box = (x, f = "") =>
      `<div class="medw"><div class="fill scr nm"><div class="list lo">${x}</div></div>${f}</div>`;
    if (S.med === "a")
      return Q.length
        ? box(acc(Q.length), access)
        : '<p class="none">No Medicare access figures on file for these products.</p>';
    if (!P.length)
      return Q.length
        ? box(acc(Q.length), access)
        : '<p class="none">No Medicare figures on file for these products.</p>';
    return box(
      `<div class="row hd" style="grid-template-columns:${MC}"><span></span><span class="r">Spend</span><span class="r">Change</span><span class="r">Patients</span><span class="r">Use</span><span class="r">Price</span></div>${P.map(medRow).join("")}${b ? `<div class="row m ${P.length < 6 ? "" : "typ"}" style="grid-template-columns:${MC}"><span class="el">Typical Part D brand</span><span></span><span class="r">${pc(b.g)}</span><span class="r">${pc(b.pt)}</span><span></span><span class="r">${pc(b.pr)}</span></div>` : ""}${P.length < 6 && Q.length ? `<div style="margin-top:.8rem">${acc(Q.length)}</div>` : ""}`,
      `<p class="s m el" style="padding-top:.25rem">Before rebates. Change splits into patients, use per patient and price.</p>`,
    );
  },
  road(w, h) {
    const rem = REM(),
      rh0 = rem * 1.72,
      P = D.compounds
        .filter(p => has(p.ps) && p.l0 && (!S.area || p.area === S.area) && (!S.ph || p.ph === S.ph))
        .sort((a, b) => b.ps - a.ps)
        .slice(0, Math.floor((h - rem * 1.6) / rh0)),
      rh = Math.min(rem * 4.6, (h - rem * 1.7) / Math.max(P.length, 1));
    if (!P.length) return '<p class="none">No valued compound here.</p>';
    const L = rem * 9,
      R = rem * 5.2,
      a = Math.floor(TODAY + 0.02),
      z = a + 19,
      X = y => L + ((Math.min(z, Math.max(a - 0.4, y)) - a + 0.4) / (z - a + 0.4)) * (w - L - R),
      D1 = d => {
        const [y, m] = d.split("-");
        return +y + ((+m || 6) - 0.5) / 12;
      };
    let o = `<svg width="${w}" height="${h}" role="img">`;
    for (let y = a + 1 + ((a + 1) % 2); y < z; y += w > 480 ? 2 : 4)
      o += `<line x1="${X(y)}" x2="${X(y)}" y1="${rem * 1.3}" y2="${rem * 1.5 + P.length * rh}" stroke="#1F2E33"/><text class="mo" x="${X(y)}" y="${rem * 0.95}" text-anchor="middle">${y}</text>`;
    o += `<text x="${w}" y="${rem * 0.95}" text-anchor="end">peak sales</text>`;
    P.forEach((p, i) => {
      const y = rem * 1.5 + i * rh,
        m = y + rh / 2,
        mxv = Math.max(...p.fr),
        d = p.next && p.next[1],
        end = Math.min(z, p.my || z);
      o += `<g class="mk" data-a="${p.id}"${tp(`<b>${esc(p.name)}</b><br>${ev(p)}<br>First sales ${p.l0}, peak ${bn(p.peak)} in ${p.py}, protected to ${p.my || "no date"}<br>${ps(p.ps)} a share at ${pct(p.pos)} odds`)}><rect x="0" y="${y}" width="${w}" height="${rh}" fill="transparent"/><text x="0" y="${m + 4}" style="fill:var(--text);font-weight:500">${esc(p.name.length > 17 ? p.name.slice(0, 16) + "…" : p.name)}</text>`;
      p.fy.forEach((yy, j) => {
        if (yy > z - 1 || !p.fr[j]) return;
        const hh = Math.max(1.5, (p.fr[j] / mxv) * (rh - 6));
        o += `<rect class="fade" x="${X(yy) + 0.6}" y="${y + rh - 3 - hh}" width="${Math.max(1, X(yy + 1) - X(yy) - 1.2)}" height="${hh}" fill="${acol(p.area)}" fill-opacity="${yy >= end ? 0.3 : 0.4 + 0.6 * p.pos}"/>`;
      });
      if (d) {
        const dx = X(D1(d)),
          late = p.next[2];
        o += `<line x1="${dx}" x2="${X(p.l0)}" y1="${y + rh - 3.5}" y2="${y + rh - 3.5}" stroke="#7E9098" stroke-dasharray="2 3"/><path d="M${dx} ${m - 5}l5 5l-5 5l-5 -5z" fill="${late ? "#D9B26B" : "#E8EDEA"}"/>`;
      }
      o += `<text class="mo" x="${w}" y="${m + 4}" text-anchor="end" style="fill:var(--soft)">${bn(p.peak)}</text></g>`;
    });
    return o + "</svg>";
  },
  cards(w, h, el) {
    const m = S.side === "m",
      l = filt(m ? D.products : D.compounds)
        .slice()
        .sort((a, b) => (m ? 0 : (b.ps ?? -99) - (a.ps ?? -99) || (PHX[b.ph] || 0) - (PHX[a.ph] || 0))),
      rem = REM(),
      cols = w > 340 ? 2 : 1,
      few = l.length <= 4 && !m,
      one = few || cols === 1,
      want = Math.ceil(l.length / (one ? 1 : cols)),
      fit0 = Math.max(1, Math.floor((h + 6) / (rem * 9.9))),
      scr = !few && want > fit0,
      k = Math.max(1, Math.floor(h / (rem * 9.9) - 0.5)),
      rows = few ? 4 : Math.max(want, Math.floor(h / (rem * 13)));
    S.tall = !scr && h / rows > rem * 12.5;
    el.classList.toggle("scr", scr);
    if (scr)
      requestAnimationFrame(() => {
        el.scrollTop = S.pg;
        ends2(el);
      });
    return l.length
      ? `<div class="cards ${one ? "one" : ""}" style="${scr ? `height:auto;grid-auto-rows:${(h / (k + 0.5) - rem * 0.6).toFixed(1)}px` : `grid-template-rows:repeat(${rows},minmax(0,1fr))`}">${l.map(m ? prodCard : compCard).join("")}</div>`
      : `<p class="none">${esc((m && D.none) || (!m && !D.compounds.length ? "No compound in development is mapped to this company." : "Nothing on file here."))}</p>`;
  },
  lanes(w, h, el) {
    const p = find(el.dataset.id),
      s = p.stack || {},
      l = loeOf(p),
      L = [],
      yf = yearOf;
    if (p.appr) L.push(["On the market", yf(p.appr), l && !opened(p) ? yf(l) : TODAY, "#35705A"]);
    if (l) L.push(["Protected", p.appr ? yf(p.appr) : TODAY - 6, yf(l), "var(--up)", day(l)]);
    if (s.lto) L.push([`${s.later} later patents`, l ? yf(l) : TODAY, +s.lto + 1, "#93AE77", s.lto]);
    (p.regions || []).forEach(
      q => q[2] && L.push([q[0], p.appr ? yf(p.appr) : TODAY - 6, q[2] + 0.5, "#41829A", q[2]]),
    );
    if (s.piv)
      L.push([
        "Generic filers",
        yf(s.piv[1]),
        0,
        "var(--flag)",
        `${s.piv[0]} from ${(s.piv[1] || "").slice(0, 4)}`,
      ]);
    L.splice(0, L.length, ...L.filter(q => q[0] !== "On the market").slice(0, 5));
    if (!L.length || h < 50) return "";
    const a = Math.floor(Math.min(TODAY - 2, ...L.map(q => q[1]))),
      z = Math.max(Math.floor(TODAY) + 4, ...L.map(q => q[2])) + 1,
      lw = 92,
      X = y => lw + ((y - a) / (z - a)) * (w - lw - 62),
      rh = Math.min(32, (h - 20) / L.length);
    let o = `<svg width="${w}" height="${h}">`;
    const st = z - a > 24 ? 10 : 5;
    for (let y = Math.ceil(a / st) * st; y < z; y += st)
      o += `<line x1="${X(y)}" x2="${X(y)}" y1="0" y2="${L.length * rh}" stroke="#1F2E33"/><text class="mo" x="${X(y)}" y="${L.length * rh + 13}" text-anchor="middle">${y}</text>`;
    L.forEach((q, i) => {
      const y = i * rh + rh / 2;
      o +=
        `<text x="0" y="${y + 4}">${esc(q[0].slice(0, 16))}</text>` +
        (q[2]
          ? `<rect x="${X(q[1])}" y="${y - 4}" width="${Math.max(2, X(q[2]) - X(q[1]))}" height="8" rx="2" fill="${q[3]}"/>`
          : `<path d="M${X(q[1])} ${y - 5}l5 5l-5 5l-5 -5z" fill="${q[3]}"/>`) +
        `<text class="mo" x="${(q[2] ? X(q[2]) : X(q[1]) + 4) + 5}" y="${y + 4}" style="fill:var(--soft)">${esc(q[4] ?? "")}</text>`;
    });
    return (
      o +
      `<line x1="${X(TODAY)}" x2="${X(TODAY)}" y1="0" y2="${L.length * rh}" stroke="#E8EDEA" stroke-dasharray="2 3"/></svg>`
    );
  },
  map: mapDraw,
};
export const LC = "minmax(0,1fr) 5.4rem minmax(0,1.75fr) 4rem 5.4rem 4rem",
  MC = "minmax(0,1fr) 4.2rem 3.3rem 3.5rem 2.6rem 2.6rem";
export const AC = "minmax(0,1.1fr) 4.7rem minmax(0,1fr) 2.6rem 5.6rem";
export const loeRow = p => {
  const [s] = salesNow(p),
    n = yrs(loeOf(p)),
    t = threat(p)[0];
  return `<button class="row" data-a="${p.id}" style="grid-template-columns:${LC}"><span class="el"><i class="q" style="--c:${pcol(p)}"></i><span class="name">${esc(p.name)}</span></span><span class="mo n ${n < 3 ? "down" : n < 7 ? "flag" : ""}">${day(loeOf(p))}</span><span class="el soft s" title="${esc(basis(p.vbasis || p.basis))}">${esc(brief(p.vbasis || p.basis))}</span><span class="r">${bn(s)}</span><span class="el">${t && !/Medicare|Withdrawn/.test(t[0]) ? chips([[t[0].replace(" generic filer", " filer").replace(" selling", " sold"), t[1]]]) : '<span class="m s">none yet</span>'}</span><span class="r">${ps(p.ps)}</span></button>`;
};
export const medRow = p => {
  const m = p.md;
  return `<button class="row" data-a="${p.id}" style="grid-template-columns:${MC}"${tp(`<b>${esc(p.name)}, Medicare Part ${m.part} ${m.y}</b><div class="g"><span>Spending before rebates</span><span>${bn(m.sp)}</span><span>Company's US sales growth</span><span>${pc(m.us) || "none on file"}</span><span>Our growth for the product</span><span>${pc(m.mg) || "none on file"}</span></div>${p.ira ? `Negotiated price, ${iraT(p)}` : ""}`)}><span class="el"><span class="name">${esc(p.name)}</span> ${p.ira ? `<span class="chip y">${p.ira[0]} price</span>` : ""}${m.part === "B" ? ' <span class="chip">Part B</span>' : ""}</span><span class="r">${bn(m.sp)}</span><span class="r ${cls(m.g)}">${pc(m.g)}</span><span class="r ${cls(m.pt)}">${pc(m.pt)}</span><span class="r ${cls(m.use)}">${pc(m.use)}</span><span class="r ${cls(m.pr)}">${pc(m.pr)}</span></button>`;
};
export const find = id => D.products.concat(D.compounds).find(p => String(p.id) === String(id));

/* ---- strip, notes, sheets ---- */
/* a read that failed or has not come back costs its own figures, and is named */
const missing = () =>
  D.failed.length || D.waiting.length
    ? `<span class="chip y"${tp(esc([D.failed.length ? `Did not load: ${D.failed.join(", ")}. Reload in a minute.` : "", D.waiting.length ? `Still being worked out: ${D.waiting.join(", ")}. It fills in by itself.` : ""].filter(Boolean).join(" ")))}>${D.failed.length ? "Some figures did not load" : "Still filling in"}</span>`
    : "";
export function strip() {
  const m = S.side === "m",
    P = D.products,
    y = D.y0,
    fig = (b, s, c = "") => `<div><b class="${c}">${b}</b><span>${s}</span></div>`;
  let f;
  if (m) {
    const tot = D.tot[y],
      g = D.tot[y - 1] ? tot / D.tot[y - 1] - 1 : null,
      soon = Y0 + 5,
      lost = sum(D.risk.filter(b => b[0] <= soon).map(b => b[1])),
      top = P.filter(p => p.hist[y]).sort((a, b) => own(b, y) - own(a, y))[0],
      nx = P.filter(p => loeOf(p) && !opened(p) && p.rev).sort((a, b) => (loeOf(a) < loeOf(b) ? -1 : 1))[0],
      pk = FY.map(q => sum(cnt(P).map(p => at(p, q)))),
      mx = Math.max(...pk);
    f = [
      fig(P.length, `product${P.length === 1 ? "" : "s"}, ${D.mk[0]} valued`),
      tot ? fig(`${bn(tot)}${has(g) ? `<small>${pc(g)}</small>` : ""}`, `FY${y} revenue`) : "",
      fig(ps(D.mk[1]), "a share, marketed", "up"),
      mx > 0.05 ? fig(`${bn(mx)}<small>${FY[pk.indexOf(mx)]}</small>`, "marketed sales peak") : "",
      D.riskTot
        ? fig(
            lost ? `${bn(lost)}<small>${pct(lost / D.riskTot)}</small>` : "None",
            `of sales lose${lost ? "" : "s"} protection by ${soon}`,
            lost ? "down" : "",
          )
        : "",
      top && tot ? fig(`${pct(own(top, y) / tot)}`, `of sales from ${esc(top.name)}`) : "",
      nx ? fig(day(loeOf(nx)), `${esc(nx.name)} opens next`) : "",
      D.tier ? fig(esc(D.tier), "reliability") : "",
    ];
  } else {
    const moved = D.compounds.filter(p => p.mv.length).length;
    f = [
      fig(D.compounds.length, "compounds in development"),
      fig(D.late, "late stage"),
      fig(`${ps(D.pp[1])}`, `a share at the odds, ${D.pp[0]} valued`, "pt"),
      fig(ps(D.pp[2]), "a share if all of it works"),
      D.due ? fig(day(D.due[0]), `next study due, ${esc(D.due[1])}`) : "",
      fig(moved, `with a study date moved, ${D.slipDays} days`),
      D.tier ? fig(esc(D.tier), "reliability") : "",
    ];
  }
  return `<div class="strip">${sw("side", [
    ["m", "Marketed", "mk"],
    ["p", "Pipeline", "pi"],
  ])}<div class="figs">${f.join("")}</div>${missing()}<button id="src" aria-pressed="${S.notes}">Sources</button></div>`;
}
