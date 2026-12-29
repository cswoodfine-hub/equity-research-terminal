// One company's card: the whole screen, every figure from the terminal's own pages. Pure
// markup: main.js places it. Sizes are in pixels of a 1,360 wide sheet, which is then
// zoomed to the window, so one layout serves every screen.
import {G, C, E, MO, pc, cl, dm, my, bn, bm, mon, sg, p0, cap1, cut, tc, heat2} from "./core.js";

const OUR = "#F2C14E", ANA = "#B9C5C6", SEC = "#7FA6C9", MKT = "#3F8F6F", PIP = "#8B7FC7", OTH = "#4F8496";
// Our 12-month target: green above the price, red below it (Charles, 29 Dec 2026).
const aimInk = (v, now) => (v < now ? "#E07C65" : "#62B08F");
const tx = (x, y, s, o = "") => `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" ${o}>${s}</text>`;
const pan = (h, basis, body, cls = "") =>
  `<section class="kp ${cls}"><header><h3>${h}</h3><span>${basis || ""}</span></header>${body}</section>`;
const none = (s) => `<p class="k0">${s}</p>`;
const key = (c, s, cls = "") => `<i class="${cls}" style="--c:${c}">${s}</i>`;

/** A card whose own figures have not arrived: the board's are enough to open it. */
export const EMPTY = {range: null, converted: null, worth: null, bridge: [], drugs: [], counted: 0, curves: [],
  ahead: [], filed: [], latest: null, score: [], pillars: [], for: [], against: [], results: [], approvals: [],
  events: [], medicare: [], moved: null, loe5: null, deals: 0, cliffs: [], cash: null, netCash: null, lenses: [], trials: []};

/* the year behind and the year ahead */
function hero(t, c, x, W, H) {
  if (c.cl.length < 2) return none("No prices on file yet.");
  const a = c.cl,
    n = a.length,
    xT = W * 0.625,
    x0 = 38,
    xE = W - 104,
    yb = H - 20,
    yt = 16,
    ds = G.dates.slice(-n),
    px = c.px,
    [L1, H1] = x.range || [];
  const bi = (() => {
    const m = new Map(G.bench.closes),
      f = ds.map((d) => m.get(d));
    let l = null;
    const g = f.map((v) => (l = v ?? l));
    const s = g.find((v) => v != null);
    return g.map((v) => (v == null ? null : (v / s) * a[0]));
  })();
  const f = c.fwd,
    sv = c.sv,
    vals = [...a, ...bi.filter((v) => v != null), px];
  if (f != null && f > 0) vals.push(f);
  if (sv != null) vals.push(sv);
  if (H1 != null && H1 > 0) vals.push(Math.min(H1, Math.max(...a) * 2.2));
  if (L1 != null) vals.push(Math.max(0, L1));
  let lo = Math.min(...vals),
    hi = Math.max(...vals);
  const pad = (hi - lo) * 0.07;
  lo = Math.max(0, lo - pad);
  if (f != null && f <= 0) lo = 0;
  hi += pad;
  const Y = (v) => yb - ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (yb - yt),
    Xi = (i) => x0 + (i / (n - 1)) * (xT - x0),
    pts = a.map((v, i) => `${Xi(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" L"),
    up = px >= a[0],
    col = up ? "#62B08F" : "#D8705A",
    aim = aimInk(f, px);
  let s = `<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".42"/><stop offset=".75" stop-color="${col}" stop-opacity=".04"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient><linearGradient id="gf" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${aim}" stop-opacity=".02"/><stop offset="1" stop-color="${aim}" stop-opacity=".3"/></linearGradient><linearGradient id="gz" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#20313A" stop-opacity=".75"/><stop offset="1" stop-color="#20313A" stop-opacity=".1"/></linearGradient><filter id="gl" x="-10%" y="-20%" width="120%" height="140%"><feGaussianBlur stdDeviation="3.2"/></filter></defs><rect x="${xT}" y="${yt - 10}" width="${xE - xT}" height="${yb - yt + 10}" fill="url(#gz)"/>`;
  const st = (() => {
    const r = (hi - lo) / 4,
      p = 10 ** Math.floor(Math.log10(r));
    return [1, 2, 2.5, 5, 10].map((k) => k * p).find((k) => k >= r);
  })();
  for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) {
    const y = Y(v);
    if (y > yb - 6 || y < yt) continue;
    s +=
      `<path d="M${x0} ${y}H${xE}" stroke="#1C2A30"/>` +
      tx(x0 - 6, y + 3.5, v >= 1000 ? v.toLocaleString("en-US") : +v.toFixed(2), 'class="ax" text-anchor="end"');
  }
  let lm = "",
    lx = -99;
  ds.forEach((d, i) => {
    const m = d.slice(0, 7);
    if (m !== lm && i > 0) {
      const X0 = Xi(i);
      if (+m.slice(5) % 2 === 1 && X0 - lx > 44 && X0 < xT - 46) {
        s += tx(X0, H - 5, m.slice(5) === "01" ? m.slice(0, 4) : MO[+m.slice(5) - 1], 'class="ax"');
        lx = X0;
      }
    }
    lm = m;
  });
  s +=
    tx(xT, H - 5, "Today", 'class="ax" text-anchor="middle" style="fill:var(--text)"') +
    tx(xE, H - 5, "12 months ahead", 'class="ax" text-anchor="end"');
  s += `<path d="M${bi
    .map((v, i) => (v == null ? null : `${Xi(i).toFixed(1)},${Y(v).toFixed(1)}`))
    .filter(Boolean)
    .join(" L")}" fill="none" stroke="${SEC}" stroke-width="1.1" stroke-dasharray="3 3" opacity=".75"/>`;
  s += `<path d="M${pts} L${xT},${yb} L${x0},${yb}Z" fill="url(#ga)"/><path d="M${pts}" fill="none" stroke="${col}" stroke-width="3" opacity=".55" filter="url(#gl)"/><path d="M${pts}" fill="none" stroke="${col}" stroke-width="1.7" stroke-linejoin="round"/>`;
  /* results and approvals on the line */
  const ev = [
      ...x.results.map((r) => ({n: cap1(r[0]), d: r[3], k: r[2]})),
      ...x.approvals.map((r) => ({n: r[0], d: r[1], k: "ap"})),
    ]
      .filter((e) => e.d >= ds[0] && e.d <= ds[n - 1])
      .sort((p, q) => (p.d < q.d ? 1 : -1)),
    bx = [];
  ev.forEach((e) => {
    const i = ds.findIndex((d) => d >= e.d),
      X0 = Xi(i),
      y = Y(a[i]),
      c1 = e.k === "positive" ? "#86CDAF" : e.k === "negative" ? "#F08A73" : e.k === "ap" ? "#5B9BE6" : "#D9B26B",
      m =
        e.k === "positive"
          ? `M${X0 - 4.5} ${y - 6}h9l-4.5-8z`
          : e.k === "negative"
            ? `M${X0 - 4.5} ${y - 14}h9l-4.5 8z`
            : `M${X0 - 4} ${y - 10}l4-4 4 4-4 4z`;
    if (bx.some((b) => b.m && Math.abs(b.X - X0) < 8 && Math.abs(b.y - y) < 12)) return;
    s += `<path d="${m}" fill="${c1}" stroke="#0C1417" data-tt="${E(e.n)}, ${dm(e.d)}: ${e.k === "ap" ? "FDA approval" : e.k === "positive" ? "study met" : e.k === "negative" ? "study failed" : "mixed result"}"/>`;
    const nm = cut(e.n, 14),
      w = nm.length * 5.6 + 4,
      l = Math.max(x0 + 30, Math.min(xT - w - 2, X0 - w / 2)),
      b = {X: X0, y, m: 1, l, r: l + w, t: y - 27, b: y - 15};
    if (
      bx.length < 7 &&
      b.t > yt - 8 &&
      !bx.some((o) => o.l < b.r && b.l < o.r && o.t < b.b && b.t < o.b) &&
      !a.some((v, j) => {
        const xx = Xi(j);
        return xx > b.l && xx < b.r && Y(v) > b.t - 1 && Y(v) < b.b + 2;
      })
    ) {
      s += tx(l + w / 2, y - 17.5, E(nm), `text-anchor="middle" class="hl" style="fill:${c1};font-size:10px"`);
      bx.push(b);
    } else bx.push({X: X0, y, m: 1, l: X0 - 5, r: X0 + 5, t: y - 15, b: y - 5});
  });
  const yp = Y(px),
    L = [];
  s += `<path d="M${xT} ${yt - 10}V${yb}" stroke="#3A5058" stroke-dasharray="2 3"/>`;
  if (f != null) {
    const yo = Y(f),
      yh = Y(H1 ?? f),
      yl = Y(L1 ?? f);
    s += `<path d="M${xT} ${yp}L${xE} ${yh}V${yl}Z" fill="url(#gf)"/><path d="M${xT} ${yp}L${xE} ${yo}" stroke="${aim}" stroke-width="2.2" stroke-dasharray="6 4"/><circle cx="${xE}" cy="${yo}" r="4" fill="${aim}"/>`;
    L.push({y: yo, c: aim, a: f <= 0 ? "below zero" : mon(f), b: "Novatalis " + (f <= 0 ? "" : pc(c.up, 0))});
  }
  if (sv != null) {
    const y = Y(sv);
    s += `<path d="M${xT} ${yp}L${xE} ${y}" stroke="${ANA}" stroke-width="1.3" stroke-dasharray="2 4"/><circle cx="${xE}" cy="${y}" r="3" fill="${ANA}"/>`;
    L.push({y, c: ANA, a: mon(sv), b: "Analysts " + pc(c.st, 0)});
  }
  L.sort((p, q) => p.y - q.y);
  if (L.length === 2 && L[1].y - L[0].y < 32) {
    const m = (L[0].y + L[1].y) / 2;
    L[0].y = m - 16;
    L[1].y = m + 16;
  }
  if (L.length) {
    const o = Math.max(0, yt + 2 - L[0].y),
      u = Math.max(0, L[L.length - 1].y + 12 - yb);
    L.forEach((l) => (l.y += o - u));
  }
  L.forEach(
    (l) =>
      (s +=
        tx(xE + 11, l.y + 2, l.a, `style="fill:${l.c};font-size:16px;font-weight:600"`) +
        tx(xE + 11, l.y + 15, l.b, 'class="hl" style="fill:#B9C5C6;font-size:10.5px"')),
  );
  if (!L.length)
    s +=
      tx((xT + xE) / 2, yt + 40, "No 12-month value", 'class="hl" text-anchor="middle"') +
      tx((xT + xE) / 2, yt + 54, "or analyst target on file", 'class="hl" text-anchor="middle"');
  s += `<circle cx="${xT}" cy="${yp}" r="7" fill="${col}" opacity=".25"/><circle cx="${xT}" cy="${yp}" r="3.6" fill="#fff"/>`;
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
const kpi = (k, v, sub, o = {}) =>
  `<div class="kt" style="--c:${o.c || "#2E4249"}"><span>${k}</span><b class="${o.k || ""}">${v}</b><small>${sub || ""}</small></div>`;
function tiles(t, c, x, here = true) {
  const o = [],
    rv = x.filed.filter((r) => r[1] > 0),
    l = rv[rv.length - 1],
    p = rv.find((r) => l && r[0] === l[0] - 1),
    big = l && l[1] >= 50,
    [hb, hh, hs] = c.sb || [],
    ns = hb + hh + hs;
  o.push(
    c.fwd == null
      ? kpi(
          "Novatalis, 12 months",
          "no value",
          c.state === "failed" ? "Lead drug at 0% odds" : "Nothing modelled yet",
          {c: OUR, k: "z"},
        )
      : kpi(
          "Novatalis, 12 months",
          c.fwd <= 0 ? "below zero" : mon(c.fwd),
          `<i class="${cl(c.up)}">${c.fwd <= 0 ? "" : pc(c.up, 0)}</i> ${x.range && x.range[1] > 0 ? `range ${x.range[0] < 0 ? "below 0" : sg(x.range[0])} to ${sg(x.range[1])}` : ""}`,
          {c: aimInk(c.fwd, c.px), k: c.fwd <= 0 ? "z" : ""},
        ),
  );
  o.push(
    c.sv == null
      ? kpi("Analysts, 12 months", "no free data", "", {c: ANA, k: "z"})
      : kpi(
          "Analysts, 12 months",
          mon(c.sv),
          ns
            ? `<i class="${cl(c.st)}">${pc(c.st, 0)}</i> <em class="rb" data-tt="${hb} buy, ${hh} hold, ${hs} sell"><u style="flex:${hb};background:#4C9A7A"></u><u style="flex:${hh};background:#5A6D74"></u><u style="flex:${hs};background:#C4553B"></u></em> ${hb} buy`
            : `<i class="${cl(c.st)}">${pc(c.st, 0)}</i>`,
          {c: ANA},
        ),
  );
  o.push(
    kpi(
      "Market cap",
      c.cap ? bn(c.cap) : "no data",
      big && c.cap
        ? `${((c.cap * 1000) / l[1]).toFixed(1)} times ${l[0]} sales`
        : x.cash && c.cap
          ? x.cash.v > c.cap * 1000
            ? `cash is ${(x.cash.v / c.cap / 1000).toFixed(1)} times this`
            : `${Math.round(x.cash.v / c.cap / 10)}% of it held in cash`
          : "",
      {c: "#5B9BE6"},
    ),
  );
  if (big)
    o.push(
      kpi(
        x.latest ? `Sales, year to ${x.latest.to}` : `Sales, ${l[0]}`,
        bm(x.latest ? x.latest.v : l[1]),
        x.latest
          ? `<i class="${cl(x.latest.v - l[1])}">${pc(x.latest.v / l[1] - 1, 0)}</i> on ${l[0]}`
          : p
            ? `<i class="${cl(l[1] - p[1])}">${pc(l[1] / p[1] - 1, 0)}</i> on ${p[0]}`
            : "",
        {c: MKT},
      ),
    );
  else if (x.cash)
    o.push(
      kpi(
        "Cash",
        bm(x.cash.v),
        x.cash.months != null ? `lasts about ${Math.round(x.cash.months)} months` : x.cash.asOf ? `at ${dm(x.cash.asOf)}` : "",
        {c: MKT},
      ),
    );
  else o.push(kpi(here ? "Cash" : "Sales", here ? "no data" : "…", "", {c: MKT, k: "z"}));
  o.push(
    x.score[0] == null
      ? kpi("Our scorecard", here ? "no score" : "…", "", {c: PIP, k: "z"})
      : kpi(
          "Our scorecard",
          `${x.score[0]}<s>/100</s>`,
          `${x.score[1]}${["th", "st", "nd", "rd"][x.score[1] % 100 > 10 && x.score[1] % 100 < 14 ? 0 : x.score[1] % 10] || "th"} of ${x.score[2]} <em class="rb"><u style="flex:${x.score[0]};background:${PIP}"></u><u style="flex:${100 - x.score[0]};background:#26363D"></u></em>`,
          {c: PIP},
        ),
  );
  const s = G.stakes
      .filter((z) => z.t === t && z.d >= G.today.slice(0, z.d.length))
      .sort((m, n) => (m.d < n.d ? -1 : 1))[0],
    nx = c.nx;
  o.push(
    nx
      ? kpi(
          "Next up",
          `<q>${E(cut(nx.w.replace(/^(PDUFA|FDA|Ph \d(\/\d)?) /, ""), 21))}</q>`,
          `${E(nx.d)}${nx.fda ? ", FDA decision" : /^Ph \d/.test(nx.w) ? `, ${nx.w.match(/^Ph [\d/]+/)[0]} readout` : ""}`,
          {c: "#D9B26B"},
        )
      : s
        ? kpi(
            "Next up",
            `<q>${E(cut(tc(s.a), 20))}</q>`,
            my(s.d) + (/PDUFA|decision/i.test(s.ty) ? ", FDA decision" : ", readout"),
            {c: "#D9B26B"},
          )
        : kpi("Next up", "none dated", "", {c: "#D9B26B", k: "z"}),
  );
  return `<div class="kts">${o.join("")}</div>`;
}
/* each way of valuing it against the price */
const ORDER = ["sotp_wacc", "pe_ntm", "ev_sales", "precedents", "targets", "range", "net_cash_only", "liquidation"];
function lens(c, x, W, H) {
  let r = x.lenses.filter((l) => l[4] > 0);
  const add = (key, name, low, mid, high) => {
    if (!r.some((l) => l[0] === key)) r = [...r, [key, name, low, mid, high]];
  };
  if (c.sl != null && c.sh != null) add("targets", "Analyst targets", c.sl, c.sv, c.sh);
  if (x.netCash > 0) add("net_cash_only", "Net cash a share", x.netCash, null, x.netCash);
  if (c.rng) add("range", "52-week share price", c.rng.low, c.px, c.rng.high);
  r.sort((a, b) => ORDER.indexOf(a[0]) - ORDER.indexOf(b[0]));
  r = r.slice(0, 6);
  if (!r.length) return none("No comparison on file.");
  const hi0 = Math.max(c.px * 2.4, ...r.filter((l) => l[0] === "range" || l[0] === "sotp_wacc").map((l) => l[4])),
    hi = Math.min(hi0, Math.max(c.px, ...r.map((l) => l[4])) * 1.02),
    L = 136,
    R = W - 86,
    Xx = (v) => L + Math.max(0, Math.min(1, v / hi)) * (R - L),
    rh = Math.min(27, (H - 14) / r.length),
    y0 = 14;
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${tx(Math.max(L + 24, Math.min(R - 24, Xx(c.px))), 8, `price ${mon(c.px)}`, 'class="hl" text-anchor="middle" style="fill:#E8EDEA;font-size:10px"')}${r
    .map((l, i) => {
      const y = y0 + i * rh,
        m = y + rh / 2,
        cc = l[0] === "sotp_wacc" ? OUR : l[0] === "targets" ? ANA : l[0] === "range" ? "#4B6670" : "#5B9BE6",
        a = Xx(Math.max(0, l[2])),
        b = Xx(l[4]);
      return (
        tx(0, m + 3.5, l[1], `class="hl" style="fill:${i ? "#B9C5C6" : "#E8EDEA"};font-size:11px"`) +
        `<path d="M${L} ${m}H${R}" stroke="#1A272C"/><rect x="${a}" y="${m - 4.5}" width="${Math.max(3, b - a)}" height="9" rx="4.5" fill="${cc}" opacity=".78"/>${l[3] != null && l[3] > 0 && l[3] <= hi && l[0] !== "range" ? `<path d="M${Xx(l[3])} ${m - 6}v12" stroke="#fff" stroke-width="1.6"/>` : ""}${l[4] > hi ? `<path d="M${R - 1} ${m - 5}l6 5-6 5z" fill="${cc}"/>` : ""}` +
        tx(
          W,
          m + 3.5,
          `${l[2] === l[4] ? sg(l[4]) : `${l[2] < 0 ? "<0" : sg(l[2])} to ${sg(l[4])}`}`,
          'text-anchor="end" style="font-size:10px"',
        )
      );
    })
    .join(
      "",
    )}<path d="M${Xx(c.px)} 12V${y0 + rh * r.length}" stroke="#fff" stroke-dasharray="2 2" opacity=".85"/></svg>`;
}
/* what a share is made of */
function bridge(c, x, W, H) {
  if (!x.bridge.length) {
    if (x.netCash == null) return none("No drug of this company is modelled yet, so it has no value here.");
    const q = [
        ["Share price", c.px, "#E8EDEA"],
        ["Net cash", x.netCash, "#5B9BE6"],
        ["Paid for its drugs", c.px - x.netCash, PIP],
      ],
      m = Math.max(...q.map((a) => Math.abs(a[1])));
    return (
      none(
        c.state === "failed"
          ? "We give its lead drug no chance, so only the cash counts."
          : "Its drugs are not modelled yet. This is what the market pays beyond the cash.",
      ) +
      `<svg width="${W}" height="110">${q
        .map(([k, v, o], i) => {
          const y = 14 + i * 31;
          return (
            tx(0, y + 13, k, 'class="hl" style="fill:#B9C5C6;font-size:11.5px"') +
            `<rect x="${i === 2 && v > 0 ? 108 + (x.netCash / m) * (W - 162) : 108}" y="${y}" width="${Math.max(2, (Math.abs(v) / m) * (W - 162))}" height="18" rx="2" fill="${v < 0 ? "#A8503B" : o}"/>` +
            tx(W, y + 13, sg(v), 'text-anchor="end" style="fill:#E8EDEA;font-size:12px"')
          );
        })
        .join("")}</svg>`
    );
  }
  const r = x.bridge,
    n = r.length + 1,
    rh = Math.min(36, H / n);
  let run = 0,
    lo = 0,
    hi = Math.max(c.px, x.worth, 0);
  const st = r.map(([k, v]) => {
      const a = run;
      run += v;
      lo = Math.min(lo, a, run);
      hi = Math.max(hi, a, run);
      return [k, v, a, run];
    }),
    L = 108,
    R = W - 50,
    Xx = (v) => L + ((v - lo) / (hi - lo || 1)) * (R - L),
    K = {Marketed: MKT, Pipeline: PIP, "Other sales": OTH, "Future research": "#7F8F5A", "Net cash": "#5B9BE6"};
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><path d="M${Xx(0)} 0V${rh * n}" stroke="#2E4249"/>${st
    .map(([k, v, a, b], i) => {
      const y = i * rh,
        m = y + rh / 2;
      return (
        tx(0, m + 4, k, 'class="hl" style="fill:#B9C5C6;font-size:11.5px"') +
        `<rect x="${Xx(Math.min(a, b))}" y="${y + rh * 0.18}" width="${Math.max(1.5, Math.abs(Xx(b) - Xx(a)))}" height="${rh * 0.64}" rx="2" fill="${v < 0 ? "#A8503B" : K[k] || "#4F7F8C"}"/><path d="M${Xx(b)} ${y + rh * 0.18}V${y + rh * 1.18}" stroke="#48606A" stroke-dasharray="1 2"/>` +
        tx(
          W,
          m + 4,
          (v > 0 && i ? "+" : "") + sg(v),
          `text-anchor="end" style="fill:${v < 0 ? "#E07C65" : "#E8EDEA"};font-size:11.5px"`,
        )
      );
    })
    .join("")}${(() => {
    const y = (n - 1) * rh,
      m = y + rh / 2;
    return (
      `<path d="M0 ${y + 0.5}H${W}" stroke="#2E4249"/>` +
      tx(0, m + 4, "Worth today", 'class="hl" style="fill:#E8EDEA;font-weight:600;font-size:12px"') +
      `<rect x="${Xx(Math.min(0, x.worth))}" y="${y + rh * 0.16}" width="${Math.max(2, Math.abs(Xx(x.worth) - Xx(0)))}" height="${rh * 0.68}" rx="2" fill="${OUR}"/>` +
      tx(W, m + 4, sg(x.worth), `text-anchor="end" style="fill:${OUR};font-weight:600;font-size:12.5px"`)
    );
  })()}<path d="M${Xx(c.px)} 0V${rh * n}" stroke="#fff" stroke-dasharray="2 2" opacity=".8" data-tt="Share price ${mon(c.px)}"/></svg>`;
}
/* the drugs that carry it */
function drugs(c, x, H) {
  if (!x.drugs.length)
    return x.trials.length
      ? `<div class="kd kt3 kh"><span>In trials</span><span>For</span><span class="r">due</span></div>${x.trials
          .slice(0, 6)
          .map(
            (a) =>
              `<div class="kd kt3" style="height:30px"><span class="el">${E(a[0])} <i>${E(a[1])}</i></span><span class="el m">${E(a[2])}</span><span class="r">${/^Comp/.test(a[4]) ? "done" : my(a[3])}</span></div>`,
          )
          .join("")}`
      : none("No drug modelled and no active study on file.");
  const D = x.drugs, n = D.length, mx = Math.max(...D.map((a) => a.v), 0.01), rh = Math.min(33, (H - 17) / n),
    sold = D.filter((a) => a.sold).length,
    row = (a) => `<div class="kd" style="height:${rh}px" data-tt="${E(cap1(a.n))}: ${a.sold ? "marketed" : `pipeline, ${a.phase || "phase not on file"}, odds ${(a.odds * 100).toFixed(0)}%`}${a.peakYear ? `, peak in ${a.peakYear}` : ""}">` +
      `<span class="el">${E(cap1(a.n))}</span>` +
      `<span class="kb"><u style="width:${Math.max(1.5, (Math.max(0, a.v) / mx) * 100)}%;background:linear-gradient(90deg,${a.sold ? "#2C6B53,#58B08B" : "#5F549B,#A296DE"})"></u><b>${sg(a.v)}</b></span>` +
      `<span class="r">${a.sales ? bm(a.sales[1]) : a.sold ? "<i>no data</i>" : `<i class="pp">${(a.odds * 100).toFixed(0)}%</i>`}</span>` +
      `<span class="r">${bm(a.peak)}</span><span class="r">${a.loe || ""}</span></div>`;
  return `<div class="kd kh"><span></span><span>a share</span><span class="r">${!sold ? "odds" : sold < n ? "sales, odds" : "sales"}</span><span class="r">peak</span><span class="r">patent</span></div>${D.map(row).join("")}${curves(x, 300, H - 20 - rh * n)}`;
}
/* with few drugs, room for each one's sales by year */
function curves(x, W, H) {
  const cs = x.curves.filter((c) => c.p.length > 2);
  if (!cs.length || H < 60) return "";
  const y0 = Math.min(...cs.map((c) => c.p[0][0])),
    y1 = Math.max(...cs.map((c) => c.p[c.p.length - 1][0])),
    mx = Math.max(...cs.flatMap((c) => c.p.map((p) => p[1])), 1),
    X0 = (y) => ((y - y0) / (y1 - y0)) * W,
    b = H - 15,
    Y = (v) => b - (v / mx) * (b - 32);
  let s = tx(
    0,
    12,
    x.drugs.some((a) => !a.sold) ? "Sales by year if approved" : "Sales by year",
    'class="hl" style="font-size:10.5px;fill:#8D9EA5"',
  );
  const bx = [];
  cs.forEach((c, i) => {
    const m = c.sold,
      k = [m ? "#58B08B" : "#A296DE", m ? "#D9B26B" : "#5B9BE6", "#D9B26B"][i],
      p = c.p.map((q) => `${X0(q[0]).toFixed(1)},${Y(q[1]).toFixed(1)}`).join(" L"),
      t = c.p.reduce((a, q) => (q[1] > a[1] ? q : a)),
      f = X0(c.p[0][0]),
      l = X0(c.p[c.p.length - 1][0]);
    s += `<path d="M${p} L${l},${b} L${f},${b}Z" fill="${k}" opacity=".16"/><path d="M${p}" fill="none" stroke="${k}" stroke-width="1.8"/>`;
    const lb = `${cs.length > 1 ? cut(cap1(c.n), 13) + " " : ""}${bm(t[1])}`,
      w = lb.length * 5.6,
      L0 = Math.max(0, Math.min(W - w, X0(t[0]) - w / 2)),
      T = Y(t[1]) - 6;
    if (!bx.some((o) => o[0] < L0 + w && L0 < o[1] && Math.abs(o[2] - T) < 12)) {
      bx.push([L0, L0 + w, T]);
      s += tx(L0 + w / 2, T, E(lb), `text-anchor="middle" class="hl" style="fill:${k};font-size:10.5px"`);
    }
  });
  for (let y = Math.ceil(y0 / 4) * 4; y <= y1; y += 4)
    s += tx(
      Math.max(11, Math.min(W - 11, X0(y))),
      H - 3,
      "’" + String(y).slice(2),
      'text-anchor="middle" class="ax"',
    );
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><path d="M0 ${b + 0.5}H${W}" stroke="#2E4249"/>${s}</svg>`;
}
/* sales filed and forecast */
function sales(x, W, H) {
  const rv = x.filed.filter((r) => r[1] > 0),
    fc = x.ahead,
    mx = Math.max(1, ...rv.map((r) => r[1]), ...fc.map((r) => r[1] + r[2] + r[3]), x.latest ? x.latest.v : 0);
  if (!fc.length && mx < 1) return none("No sales filed and none forecast.");
  const now = +G.today.slice(0, 4),
    y0 = Math.min(now - 7, ...rv.map((r) => r[0])),
    y1 = fc.length ? fc[fc.length - 1][0] : now,
    from = fc.length ? fc[0][0] : now + 1,
    n = y1 - y0 + 1,
    bw = W / n,
    b = H - 15,
    Y = (v) => (v / mx) * (b - 16);
  let s = "",
    pk = fc.length ? fc.reduce((p, q) => (q[1] + q[2] + q[3] > p[1] + p[2] + p[3] ? q : p)) : null,
    lr = rv[rv.length - 1];
  const bar = (y, p, l) => {
    const X0 = (y - y0) * bw + bw * 0.13,
      w = bw * 0.74;
    let h = b;
    p.forEach(([v, c]) => {
      const z = Y(v);
      if (v > 0) s += `<rect x="${X0}" y="${h - z}" width="${w}" height="${Math.max(0.8, z)}" rx="1" fill="${c}"/>`;
      h -= z;
    });
    if (l)
      s += tx(
        y >= from && y < from + 2 && x.latest ? X0 : Math.max(18, Math.min(W - 20, X0 + w / 2)),
        h - 4,
        l,
        (y >= from && y < from + 2 && x.latest ? "" : 'text-anchor="middle"') +
          ' class="hl" style="fill:#E8EDEA;font-size:10.5px"',
      );
  };
  if (fc.length)
    s += `<rect x="${(from - y0) * bw}" y="0" width="${W - (from - y0) * bw}" height="${b}" fill="#1A272D" opacity=".55"/>`;
  // With a forecast beside it the last filed year's figure ends at its own bar, clear of the next.
  rv.forEach((r) => bar(r[0], [[r[1], "#6E858D"]], r === lr && !x.latest && !fc.length ? bm(r[1]) : ""));
  if (lr && !x.latest && fc.length)
    s += tx((lr[0] - y0) * bw + bw * 0.87, b - Y(lr[1]) - 4, bm(lr[1]), 'text-anchor="end" class="hl" style="fill:#E8EDEA;font-size:10.5px"');
  if (x.latest) {
    bar(x.latest.year, [[x.latest.v, "#93A9B0"]], "");
    const X1 = (x.latest.year - y0) * bw + bw * 0.87;
    s += tx(
      X1,
      b - Y(Math.max(x.latest.v, lr && lr[1] > x.latest.v * 0.85 ? lr[1] : 0)) - 4,
      bm(x.latest.v),
      'text-anchor="end" class="hl" style="fill:#E8EDEA;font-size:10.5px"',
    );
  }
  fc.forEach((r) =>
    bar(
      r[0],
      [
        [r[1], MKT],
        [r[2], PIP],
        [r[3], OTH],
      ],
      r === pk ? bm(r[1] + r[2] + r[3]) : "",
    ),
  );
  for (let y = y0; y <= y1; y++)
    if ((y - y0) % (n > 10 ? 3 : 2) === 0)
      s += tx((y - y0) * bw + bw / 2, H - 3, "’" + String(y).slice(2), 'text-anchor="middle" class="ax"');
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><path d="M0 ${b + 0.5}H${W}" stroke="#2E4249"/>${s}</svg>`;
}
/* scorecard */
const PN = {
  growth: "Growth",
  profitability: "Profit",
  balance_sheet: "Balance sheet",
  pipeline: "Pipeline",
  durability: "Patent life",
  value: "Cheapness",
  momentum: "Momentum",
  funding: "Funding",
};
function score(x, W, H) {
  const r = x.pillars;
  if (!r.length) return none("Not scored.");
  const rh = Math.min(42, H / r.length),
    L = 84,
    R = W - 28,
    Xx = (v) => L + (v / 100) * (R - L);
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${r
    .map(([k, v, m], i) => {
      const y = i * rh + rh / 2,
        c = v >= 65 ? "#58B08B" : v >= 35 ? "#D9B26B" : "#D8705A";
      return (
        tx(0, y + 4, PN[k] || cap1(k), 'class="hl" style="fill:#B9C5C6;font-size:11.5px"') +
        `<rect x="${L}" y="${y - 3.5}" width="${R - L}" height="7" rx="3.5" fill="#1D2B31"/><rect x="${L}" y="${y - 3.5}" width="${Math.max(4, Xx(v) - L)}" height="7" rx="3.5" fill="${c}"/>${m != null ? `<path d="M${Xx(m)} ${y - 7}v14" stroke="#fff" stroke-width="1.6"/>` : ""}` +
        tx(W, y + 4, v, 'text-anchor="end" style="fill:#E8EDEA;font-size:12px"')
      );
    })
    .join("")}</svg>`;
}
/* what is ahead: the biggest of the next twelve months, in date order */
function ahead(t, x, H) {
  const lim = `${+G.today.slice(0, 4) + 1}${G.today.slice(4, 7)}`,
    A0 = G.stakes.filter((s) => s.t === t && s.d >= G.today.slice(0, s.d.length)),
    A12 = A0.filter((s) => s.d.slice(0, 7) <= lim),
    far = A12.length < 6,
    A = far ? A0.sort((a, b) => (a.d < b.d ? -1 : 1)).slice(0, 6) : A12,
    n = 6,
    ne = x.events.find((e) => e[0] && !A.some((s) => s.a.toLowerCase().slice(0, 6) === e[1].toLowerCase().slice(0, 6))),
    L = A.slice()
      .sort((a, b) => Math.abs(b.w) + Math.abs(b.f) - Math.abs(a.w) - Math.abs(a.f))
      .slice(0, ne ? 5 : 6)
      .sort((a, b) => (a.d < b.d ? -1 : 1)),
    mx = Math.max(0.02, ...L.flatMap((s) => [Math.abs(s.w), Math.abs(s.f)]));
  const extra = x.events
    .filter((e) => e[0] && !A.some((s) => s.a.toLowerCase().slice(0, 6) === e[1].toLowerCase().slice(0, 6)))
    .slice(0, n - L.length);
  if (!L.length && !extra.length) return [[0, 0], none("No dated readout or decision on file.")];
  const rowS = (s) =>
      `<div class="ka" data-ev="${G.stakes.indexOf(s)}"><span class="mo m">${s.d.length > 7 && s.d.slice(0, 7) <= lim ? dm(s.d) : my(s.d).slice(0, 3) + " " + s.d.slice(2, 4)}</span><span class="el"><b>${E(tc(cap1(s.a)))}</b> <i>${/PDUFA|decision/i.test(s.ty) || /FDA/.test(s.g || "") ? "FDA" : /Phase (\S+)/.test(s.g || "") ? "Ph " + s.g.match(/Phase (\S+)/)[1] : ""}</i></span><span class="r mo down">${p0(s.f)}</span><span class="kx"><u style="width:${(Math.abs(s.f) / mx) * 50}%;right:50%;background:#C4553B"></u><u style="width:${(Math.abs(s.w) / mx) * 50}%;left:50%;background:#4C9A7A"></u></span><span class="mo up">${p0(s.w)}</span></div>`,
    rowE = (e) =>
      `<div class="ka"><span class="mo m">${e[0].length > 7 ? dm(e[0]) : my(e[0]).slice(0, 3) + " " + e[0].slice(2, 4)}</span><span class="el"><b>${E(cap1(e[1]))}</b> <i>${E(e[2])}</i></span><span class="m kz">effect not modelled</span></div>`;
  return [
    [A.length, L.length],
    `<div class="ka kh"><span>Due</span><span>Event</span><span class="r">if it fails</span><span></span><span>if it works</span></div>${[
      ...L.map((z) => [z.d, rowS(z)]),
      ...extra.map((e) => [e[0], rowE(e)]),
    ]
      .sort((a, b) => (a[0] < b[0] ? -1 : 1))
      .map((z) => z[1])
      .join("")}`,
  ];
}
/* patents, or cash where nothing is losing protection */
function cliff(c, x, W, H) {
  const y0 = +G.today.slice(0, 4) + (G.today.slice(5, 7) > "06" ? 1 : 0),
    q = x.cliffs.filter((z) => z[0] >= y0).map(([y, p]) => ({y, p, v: p.reduce((s, r) => s + r[1], 0)}));
  if (!q.length) return null;
  const y1 = Math.max(y0 + 9, ...q.map((z) => z.y)),
    n = Math.min(12, y1 - y0 + 1),
    bw = W / n,
    b = H - 15,
    mx = Math.max(...q.map((z) => z.v));
  let s = "";
  const V = q.filter((z) => z.y < y0 + n).sort((a, b) => b.v - a.v),
    bxs = V.map((z) => {
      const h = Math.max(2, (z.v / mx) * (b - 40));
      return [(z.y - y0) * bw + bw * 0.14, b - h, (z.y - y0) * bw + bw * 0.86, b];
    });
  V.forEach((z, i) => {
    const [l0, y, r0] = bxs[i],
      m = (l0 + r0) / 2;
    s += `<rect x="${l0}" y="${y}" width="${r0 - l0}" height="${b - y}" rx="2" fill="url(#${z.y < y0 + 5 ? "gn" : "gm"})" data-tt="${z.y}: ${E(
      z.p
        .slice(0, 5)
        .map((r) => tc(r[0]))
        .join(", "),
    )}"/>`;
  });
  V.forEach((z, i) => {
    const [l0, y, r0] = bxs[i],
      m = (l0 + r0) / 2,
      nm = cut(tc(z.p[0][0].replace(/ \/.*/, "")), 12) + (z.p.length > 1 ? ` +${z.p.length - 1}` : ""),
      va = bm(z.v),
      tr = (w, t, h) => {
        const L0 = Math.max(0, Math.min(W - w, m - w / 2)),
          B = [L0, t, L0 + w, t + h];
        return bxs.some((o, k) => k !== i && o[0] < B[2] + 1 && B[0] < o[2] + 1 && o[1] < B[3] && B[1] < o[3])
          ? null
          : B;
      },
      A = tr(Math.max(nm.length * 5.4, va.length * 6), y - 25, 24);
    if (A) {
      bxs.push(A);
      const c0 = (A[0] + A[2]) / 2;
      s +=
        tx(c0, y - 15, E(nm), 'text-anchor="middle" class="hl" style="font-size:10px;fill:#B9C5C6"') +
        tx(c0, y - 4, va, 'text-anchor="middle" class="hl" style="fill:#E8EDEA;font-size:10px"');
      return;
    }
    const Q = tr(va.length * 6, y - 13, 12);
    if (Q) {
      bxs.push(Q);
      s += tx((Q[0] + Q[2]) / 2, y - 4, va, 'text-anchor="middle" class="hl" style="fill:#E8EDEA;font-size:10px"');
    }
  });
  for (let k = 0; k < n; k++)
    s += tx(k * bw + bw / 2, H - 3, "’" + String(y0 + k).slice(2), 'text-anchor="middle" class="ax"');
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs><linearGradient id="gn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E07C65"/><stop offset="1" stop-color="#8C3C2A"/></linearGradient><linearGradient id="gm" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8A7450"/><stop offset="1" stop-color="#4E4433"/></linearGradient></defs><path d="M0 ${b + 0.5}H${W}" stroke="#2E4249"/>${s}</svg>`;
}
function runway(t, c, x, W, H) {
  const r = x.cash;
  if (!r) return none("No cash figure on file.");
  const m = r.months;
  if (m == null)
    return none(`${bm(r.v)} in cash at ${dm(r.asOf)}. It is not burning cash, so there is no runway to count.`);
  const cap = 60,
    y0 = +G.today.slice(0, 4),
    m0 = +G.today.slice(5, 7),
    col = m < 12 ? "#C4553B" : m < 24 ? "#D9B26B" : "#58B08B",
    Xx = (k) => (k / cap) * W,
    y = 40,
    S = G.stakes.filter((s) => s.t === t),
    mo = (d) => (+d.slice(0, 4) - y0) * 12 + +d.slice(5, 7) - m0;
  let s =
    `<defs><linearGradient id="gr" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${col}" stop-opacity=".45"/><stop offset="1" stop-color="${col}"/></linearGradient></defs>` +
    tx(0, 17, `${Math.round(m)} months`, `style="fill:${col};font-size:18px;font-weight:600"`) +
    tx(
      W,
      17,
      `${bm(r.burn || 0)} spent a year`,
      'class="hl" text-anchor="end" style="font-size:11.5px;fill:#B9C5C6"',
    ) +
    `<rect x="0" y="${y - 9}" width="${W}" height="18" rx="4" fill="#1A272D"/><rect x="0" y="${y - 9}" width="${Math.min(W, Xx(m))}" height="18" rx="4" fill="url(#gr)"/>`;
  for (let k = 0; k <= 5; k++)
    s +=
      `<path d="M${Math.min(W - 0.5, Xx(k * 12))} ${y + 11}v5" stroke="#3A5058"/>` +
      tx(
        Math.max(0, Math.min(W, Xx(k * 12))),
        y + 28,
        k < 5 ? `${MO[m0 - 1]} ${(y0 + k) % 100}` : "",
        `class="ax" text-anchor="${k ? "middle" : "start"}"`,
      );
  let lx = -99;
  S.filter((z) => mo(z.d) >= 0 && mo(z.d) <= cap)
    .sort((a, b) => (a.d < b.d ? -1 : 1))
    .slice(0, 3)
    .forEach((z, i) => {
      const X0 = Xx(mo(z.d));
      s += `<path d="M${X0} ${y - 9}v18" stroke="#fff" stroke-width="1.6"/><circle cx="${X0}" cy="${y}" r="3.4" fill="#ABA2DE" stroke="#0C1417"/>`;
      s +=
        `<circle cx="4" cy="${y + 44 + i * 17}" r="3.4" fill="#ABA2DE"/>` +
        tx(
          13,
          y + 48 + i * 17,
          `${E(cut(cap1(z.a), 24))}, ${my(z.d)}`,
          'class="hl" style="font-size:11.5px;fill:#E8EDEA"',
        ) +
        tx(
          W,
          y + 48 + i * 17,
          mo(z.d) < m ? "funded" : "after cash runs out",
          `class="hl" text-anchor="end" style="font-size:11px;fill:${mo(z.d) < m ? "#62B08F" : "#E07C65"}"`,
        );
    });
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
const pn = (k, v) => `<div class="kn ${k}"><i>${k === "up" ? "▲" : "▼"}</i><span>${E(v[0])}</span></div>`;
function news(t, c, x, cf) {
  const p = x.results.filter((r) => r[2] === "positive").length,
    q = x.results.filter((r) => r[2] === "negative").length,
    z = x.results.length - p - q,
    r = [],
    nw = c.news.slice(0, 2);
  nw.forEach((n) => r.push([dm(n.d), E(cut(cap1(n.x), 110)), "t"]));
  if (x.results.length)
    r.push([
      "Results",
      `${p ? `<b class="up">${p} met</b>` : ""}${q ? `${p ? ", " : ""}<b class="down">${q} failed</b>` : ""}${z ? `${p || q ? ", " : ""}${z} mixed` : ""}. Last: ${x.results[0][0] ? E(cap1(x.results[0][0])) + ", " : ""}${dm(x.results[0][3])}`,
    ]);
  if (x.approvals.length)
    r.push([
      "Approved",
      E(
        cut(
          x.approvals
            .slice()
            .sort((a, b) => (a[1] < b[1] ? 1 : -1))
            .slice(0, 4)
            .map((a) => `${a[0]} (${MO[+a[1].slice(5, 7) - 1]})`)
            .join(", "),
          62,
        ),
      ),
    ]);
  if (x.medicare.length)
    r.push([
      "Medicare",
      `Price cuts on ${E(
        cut(
          x.medicare
            .slice(0, 3)
            .map((a) => `${a[0]} (${a[1]})`)
            .join(", "),
          60,
        ),
      )}`,
    ]);
  if (x.loe5 > 0)
    r.push(["Patents", `${(x.loe5 * 100).toFixed(0)}% of sales lose protection within 5 years`]);
  if (x.deals) r.push(["Deals", `${x.deals} on file`]);
  if (!cf && x.netCash && r.length < 5 && c.px)
    r.push([
      "Balance",
      `${x.netCash < 0 ? "Net debt" : "Net cash"} of ${sg(Math.abs(x.netCash))} a share, ${((Math.abs(x.netCash) / c.px) * 100).toFixed(0)}% of the price`,
    ]);
  if (x.moved && r.length < 5)
    r.push(["Dates", `${x.moved[0]} readout${x.moved[0] === 1 ? "" : "s"} slipped, ${x.moved[1]} moved earlier`]);
  if (c.rng && r.length < 5 && c.px)
    r.push([
      "52 weeks",
      `${pc(c.px / c.rng.low - 1, 0)} from the low, ${pc(c.px / c.rng.high - 1, 0)} from the high`,
    ]);
  if (c.sb && c.sl != null && r.length < 5)
    r.push(["Analysts", `${c.sb[0] + c.sb[1] + c.sb[2]} cover it, targets ${sg(c.sl)} to ${sg(c.sh)}`]);
  if (!nw.length) r.unshift(["This week", "No news of its own on file"]);
  return r
    .slice(0, 5)
    .map((a) => `<div class="kv2"><span>${a[0]}</span><span class="${a[2] ? "l2" : "el"}">${a[1]}</span></div>`)
    .join("");
}
/** A company in one line, inside a story: its year, week, value and target. */
export const strip = (t) => {
  const c = C[t];
  if (!c) return "";
  const a = c.cl,
    up = (c.y ?? 0) >= 0,
    col = up ? "#62B08F" : "#D8705A",
    W = 88,
    H = 40,
    lo = Math.min(...a),
    hi = Math.max(...a),
    X0 = (i) => (i / (a.length - 1)) * W,
    Y = (v) => 3 + (H - 6) * (1 - (v - lo) / (hi - lo || 1)),
    p = a
      .map((v, i) => (i % 3 && i < a.length - 1 ? null : `${X0(i).toFixed(1)},${Y(v).toFixed(1)}`))
      .filter(Boolean)
      .join(" L");
  const f = (k, v, s, q) => `<span><small>${k}</small><b class="${q || ""}">${v}</b><i>${s || ""}</i></span>`;
  const drawn = a.length < 2 ? "" : `<defs><linearGradient id="pg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".4"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs><path d="M${p} L${W},${H} L0,${H}Z" fill="url(#pg)"/><path d="M${p}" fill="none" stroke="${col}" stroke-width="1.5"/><circle cx="${W - 2}" cy="${Y(a[a.length - 1])}" r="2.4" fill="#fff"/>`;
  return `<div class="pstr"><svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${drawn}</svg>${f(E(cut(c.name, 14)), mon(c.px), c.y == null ? "" : "year " + pc(c.y, 0))}${f("This week", pc(c.w), "day " + pc(c.d1), cl(c.w))}${f('<em style="color:#EC8A72">Novatalis</em>', c.fwd == null ? "no value" : c.fwd <= 0 ? "below zero" : mon(c.fwd), c.fwd > 0 ? pc(c.up, 0) + ", 12 months" : "")}${f("Analysts", c.sv == null ? "no data" : mon(c.sv), c.sv == null ? "" : pc(c.st, 0))}</div>`;
};

const MOVES = [["d1", "day", 0.03], ["w", "week", 0.08], ["m1", "month", 0.15], ["m3", "3 months", 0.25], ["y", "year", 0.5]];
const CALL = {"Strong buy": "#2F8F6B", Buy: "#2F8F6B", Hold: "#6B7B52", Sell: "#A8462F", "Strong sell": "#A8462F"};

/** The card for `t`. `detail` is its own read, null while that is on its way and
 * `{failed: true}` where it did not come. */
export function card(t, detail) {
  const c = C[t], here = detail && !detail.failed, x = {...EMPTY, ...(here ? detail : {})};
  // A panel that needs the company's own read holds its place until that arrives.
  const own = (h, basis, body) => here ? pan(h, basis(), body())
    : pan(h, "", detail ? none("This part did not load. Close the card and open it again.") : '<div class="kw8"></div>');
  const ah = ahead(t, x, 140), cf = here && cliff(c, x, 300, 143);
  const legend = () => [x.converted && "in dollars", x.filed.length && key("#6E858D", "filed"),
    x.ahead.some((r) => r[1] > 0) && key(MKT, "marketed"), x.ahead.some((r) => r[2] > 0) && key(PIP, "pipeline"),
    x.ahead.some((r) => r[3] > 0) && key(OTH, "other")].filter(Boolean).join(" ");
  return `<div class="cc k9" style="--a:${(c.y ?? 0) >= 0 ? "#2F8F6B" : "#B0523D"}">
<div class="k1"><span class="ktk">${t}</span><div><h2>${E(c.name)}</h2><small>${E(c.region || "")}${c.region ? ", " : ""}close of ${dm(G.closed)}</small></div><b class="kpx">${mon(c.px)}</b><div class="kmv">${MOVES.map(([k, l, m]) =>
    `<span style="background:${heat2(c[k], m)}">${c[k] == null ? "new" : pc(c[k], 1)}<small>${l}</small></span>`).join("")}</div><span class="kcl" style="background:${CALL[c.call] || "#2A3B42"}">${c.call || "Not rated"}<small>${c.tier ? `reliability tier ${c.tier}` : ""}</small></span><button class="cx" data-cx>Close</button></div>
<div class="k2">${pan("Last year, and the 12 months ahead", key(SEC, "sector") + (c.fwd == null ? "" : key(aimInk(c.fwd, c.px), "Novatalis")) + key(ANA, "analysts") +
    key("#86CDAF", "▲ study met", "t") + key("#F08A73", "▼ failed", "t") + key("#5B9BE6", "◆ approved", "t"), hero(t, c, x, 793, 282), "khero")}<div class="kr">${tiles(t, c, x, here)}${own("Value range against the price", () => "a share", () => lens(c, x, 472, 126))}</div></div>
<div class="k3">${own("What a share is worth", () => (x.bridge.length ? "white line: the price" : "a share"), () => bridge(c, x, 300, 184))}${own(x.drugs.length || !here ? "Drugs that carry the value" : "Drugs in trials", () => (x.counted ? `top ${x.drugs.length} of ${x.counted}` : ""), () => drugs(c, x, 184))}${own("Sales", legend, () => sales(x, 300, 184))}${own("Scorecard", () => "out of 100, white mark is the group median", () => score(x, 300, 184))}</div>
<div class="k4">${pan("Readouts ahead", ah[0][0] > ah[0][1] ? `${ah[0][1]} biggest of ${ah[0][0]} in 12 months` : "change in value", ah[1])}${own(cf || !here ? "Patent cliffs" : "Cash runway", () => (cf ? "yearly sales losing US protection" : "at last year’s spending"), () => cf || runway(t, c, x, 300, 143))}${own("For and against", () => "against its group", () =>
    [...x.for.slice(0, 3).map((v) => pn("up", v)), ...x.against.slice(0, x.for.length > 2 ? 2 : 3).map((v) => pn("down", v))].join("") || none("Nothing stands out against its group."))}${own("Latest", () => "", () => news(t, c, x, cf))}</div></div>`;
}
