// The Comps board's drawings. Each takes its panel's width and height and the letter height in
// pixels and gives back SVG, so a drawing always fills the room it has.
import {num, clamp, esc, tip, sg, bn, med, nice, shortCo, stageAt} from "./kit.js";
import {S, SC, D, K, V, co, cellOf, txt, upN, rated, tierOf, cohort, coName, people, ink, metric, placed, dn, ind, area, pipeRows} from "./state.js";

const said = (t, x, y, a, extra = "") => `<text class="hl" x="${x}" y="${y}" text-anchor="${a}"${extra}>${t}</text>`;
const pad = (pts, k) => { const v = pts.map((q) => q[k]); return v.length ? [Math.max(-15, Math.min(...v) - 12), Math.min(106, Math.max(...v) + 9)] : [0, 100]; };
const pct5 = [0, 25, 50, 75, 100];

/** A map of points. A label goes where it hides nothing, and is left off where it cannot. */
export function scatter(w, h, F, pts, o) {
  if (!pts.length) return said("Too little on file to draw", 8, F * 1.6, "start");
  const L = o.l ?? 34, R = o.r ?? 12, T = 8, B = F * 2 + 10;
  const ext = (k, d) => { if (d) return d; const v = pts.map((p) => p[k]), a = Math.min(...v), b = Math.max(...v), q = (b - a || 1) * 0.07; return [a - q, b + q]; };
  const [x0, x1] = ext("x", o.xd), [y0, y1] = ext("y", o.yd);
  const X = (v) => L + (w - L - R) * (v - x0) / (x1 - x0), Y = (v) => T + (h - T - B) * (1 - (v - y0) / (y1 - y0));
  let g = "";
  for (const t of (o.xt || nice(x0, x1, 5)).filter((v) => v >= x0 && v <= x1)) g += `<line class="gl" x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${h - B}"/><text x="${X(t)}" y="${h - B + F + 3}" text-anchor="${X(t) > w - 24 ? "end" : "middle"}">${o.xf ? o.xf(t) : t}</text>`;
  for (const t of (o.yt || nice(y0, y1, 4)).filter((v) => v >= y0 && v <= y1)) g += `<line class="gl" x1="${L}" x2="${w - R}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L - 5}" y="${Y(t) + F * 0.35}" text-anchor="end">${o.yf ? o.yf(t) : t}</text>`;
  if (o.diag) { const a = Math.max(x0, y0), b = Math.min(x1, y1); g += `<line class="md" x1="${X(a)}" y1="${Y(a)}" x2="${X(b)}" y2="${Y(b)}"/>`; }
  if (o.mid) {
    const [mx, my] = [X(o.mid[0]), Y(o.mid[1])];
    if ((o.corners || []).some((c) => c[1] && c[2])) g += `<rect x="${mx}" y="${T}" width="${Math.max(0, w - R - mx)}" height="${Math.max(0, my - T)}" fill="#4C9A7A" fill-opacity=".09"/>`;
    g += `<line class="md" x1="${mx}" x2="${mx}" y1="${T}" y2="${h - B}"/><line class="md" x1="${L}" x2="${w - R}" y1="${my}" y2="${my}"/>`;
  }
  for (const [t, ax, ay] of o.corners || []) g += said(t, ax ? w - R - 3 : L + 4, ay ? T + F : h - B - 5, ax ? "end" : "start", ` style="fill:${ax && ay ? "#7CC5A4" : "#5E7178"}"`);
  g += said(o.xl, w - R, h - 3, "end") + said(o.yl, L, h - 3, "start");

  const box = pts.map((p) => ({x: X(p.x), y: Y(p.y), r: p.r}));
  const put = (o.corners || []).map(([t, ax, ay]) => ({x: ax ? w - R - t.length * F * 0.5 : L, y: ay ? T : h - B - F - 5, w: t.length * F * 0.5, h: F + 5}));
  const hits = (a, i) => box.reduce((s, b, j) => s + (j !== i && a.x < b.x + b.r && a.x + a.w > b.x - b.r && a.y < b.y + b.r && a.y + a.h > b.y - b.r ? 1 : 0), 0)
    + put.reduce((s, b) => s + (a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y ? 2.5 : 0), 0);
  const order = pts.map((_, i) => i).sort((a, b) => (pts[b].front || 0) - (pts[a].front || 0) || pts[b].r - pts[a].r);
  let dots = "", names = "";
  for (const i of order) {
    const p = pts[i], b = box[i], tw = p.l.length * F * (p.wide ? 0.54 : 0.62), th = F * 1.05, d = b.r * 0.8;
    let best = null;
    for (const [dx, dy, a] of [[b.r + 3, 0, 0], [-b.r - 3, 0, 1], [0, -b.r - th * 0.62, 0.5], [0, b.r + th * 0.62, 0.5], [d + 2, -d - 2, 0], [d + 2, d + 3, 0], [-d - 2, -d - 2, 1], [-d - 2, d + 3, 1]]) {
      const q = {x: b.x + dx - a * tw, y: b.y + dy - th / 2, w: tw, h: th};
      const s = hits(q, i) + (q.x < L || q.x + tw > w - 2 || q.y < 0 || q.y + th > h - B + 2 ? 6 : 0);
      if (!best || s < best.s - 0.01) best = {s, q, a, x: b.x + dx, y: b.y + dy};
      if (s === 0) break;
    }
    if (best.s < 2 || p.front) {
      put.push(best.q);
      names += `<text class="hl${p.front ? " b" : ""}" x="${best.x}" y="${best.y + F * 0.35}" text-anchor="${best.a === 0 ? "start" : best.a === 1 ? "end" : "middle"}" style="fill:${p.front ? "#E8EDEA" : "#A8B7BB"};pointer-events:none">${esc(p.l)}</text>`;
    }
  }
  for (const i of [...order].reverse()) {
    const p = pts[i], b = box[i];
    dots += `<g class="hit" tabindex="0" role="button" aria-label="${esc(p.l)}" data-act="${p.act}" data-v="${esc(p.v)}"${tip(p.tip)}><circle class="bb" cx="${b.x}" cy="${b.y}" r="${b.r}" fill="${p.hollow ? p.c + "22" : p.c}" fill-opacity="${p.hollow ? 1 : p.front ? 0.95 : 0.62}" stroke="${p.sc || p.c}" stroke-width="1.4"${p.dash ? ' stroke-dasharray="2.5 2.5"' : ""}/>${p.in ? `<text x="${b.x}" y="${b.y + F * 0.34}" text-anchor="middle" style="fill:${p.hollow ? "#E8EDEA" : "#0C1417"};font-weight:600;pointer-events:none">${p.in}</text>` : ""}</g>`;
  }
  return g + dots + names;
}

/* What the second company map sets side by side, by the kind of company. */
const SECOND = {big_pharma: ["eps_cagr", "pe", false, [-0.2, 0.6]], commercial: ["revenue_growth", "ev_revenue", true, [-0.3, 1.5]], clinical: ["runway_months", "mcap_to_cash", true, [0, 72]]};

export const CHARTS = {
  map(w, h, F) {
    const all = people(), cap = (t) => (co(t).market || {}).market_cap_usd_m || 0, most = Math.max(1, ...all.map(cap));
    const R = (t) => 5 + 11 * Math.sqrt(cap(t) / most);
    const base = (t, x, y, e) => ({x, y, l: t, v: t, act: "cmp", r: R(t), c: ink(t), front: t === S.t ? 2 : t === S.cmp ? 1 : 0, ...e});
    if (S.map === "score") {
      const pts = all.map((t) => [t, SC.companies[t]]).filter(([, s]) => s && s.chart && num(s.chart.x) && num(s.chart.y))
        .map(([t, s]) => base(t, s.chart.x, s.chart.y, {r: Math.max(R(t), F * 0.82), in: s.rank || "", hollow: !s.chart.complete,
          tip: `${coName(t)}: strength ${s.score}, ${s.rank ? `ranked ${s.rank} of ${s.ranked_of}` : "not ranked"}. Multiples ${s.value} (higher is cheaper). ${s.sentence}`}));
      return scatter(w, h, F, pts, {l: 30, mid: [50, 50], xt: pct5, yt: pct5, xd: pad(pts, "x"), yd: pad(pts, "y"), xl: "strength score →", yl: "↑ cheaper on multiples",
        corners: [["strong and cheap", 1, 1], ["strong and dear", 1, 0], ["weak and cheap", 0, 1], ["weak and dear", 0, 0]]});
    }
    if (S.map === "ups") {
      const cut = (v) => clamp(v, -0.9, 2), target = (t) => cellOf(t, "pt_upside");
      const pts = all.filter((t) => num(upN(t)) && target(t).status === "ok").map((t) => base(t, cut(target(t).v), cut(upN(t)), {hollow: !rated(t), dash: !rated(t),
        tip: `${coName(t)}: Novatalis ${sg(upN(t))}, analysts ${sg(target(t).v)} over 12 months. ${rated(t) ? tierOf(t) : "Our value is not rated: " + tierOf(t)}.`}));
      return scatter(w, h, F, pts, {l: 44, r: 34, diag: 1, xf: (v) => sg(v), yf: (v) => sg(v), xl: "analysts' 12-month upside →", yl: "↑ Novatalis 12-month upside", corners: [["we are higher", 0, 1], ["we are lower", 1, 0]]});
    }
    const [a, b, log, lim] = SECOND[cohort(S.t)] || SECOND.clinical, yv = (v) => (log ? Math.log10(v) : v);
    const pts = all.map((t) => [t, cellOf(t, a), cellOf(t, b)]).filter(([, p, q]) => p.status === "ok" && q.status === "ok" && num(p.v) && q.v > 0)
      .map(([t, p, q]) => base(t, clamp(p.v, ...lim), yv(q.v), {tip: `${coName(t)}: ${K.COLUMN_BY_ID[a].label} ${txt(a, p.v)}, ${K.COLUMN_BY_ID[b].label} ${txt(b, q.v)}.`}));
    const lo = Math.min(...pts.map((p) => p.y)), hi = Math.max(...pts.map((p) => p.y));
    return scatter(w, h, F, pts, {l: 40, mid: pts.length ? [med(pts.map((p) => p.x)), med(pts.map((p) => p.y))] : null,
      yt: log ? [0.3, 1, 3, 10, 30, 100].map(Math.log10).filter((v) => v >= lo - 0.1 && v <= hi + 0.1) : null,
      xf: (v) => (a === "runway_months" ? v + "mo" : sg(v)), yf: (v) => (log ? (10 ** v < 1 ? (10 ** v).toFixed(1) : Math.round(10 ** v)) : v) + "×",
      xl: {eps_cagr: "EPS growth a year, next two years →", revenue_growth: "revenue growth, latest year →", runway_months: "months of cash →"}[a],
      yl: "↑ " + {pe: `P/E, ${S.basis}`, ev_revenue: `EV/sales, ${S.basis}`, mcap_to_cash: "market value ÷ cash"}[b]});
  },

  /* One measure, every peer, highest first. A bar far past the rest is cut and marked. */
  bars(w, h, F) {
    const id = metric(), s = V.table.stats[id], r = V.table.rows.map((q) => [q.ticker, q.cells[id]]).filter(([, c]) => c.status === "ok" && num(c.v)).sort((a, b) => b[1].v - a[1].v);
    if (!r.length) return said("No company in the set has this on file", 8, F * 1.6, "start");
    const vs = r.map((q) => q[1].v), at = vs[Math.ceil(vs.length * 0.15)], cap = vs.length > 4 && at > 0 && vs[0] > 2.5 * at ? at * 1.25 : vs[0], lo = Math.min(0, ...vs);
    const bw = w / r.length, slim = bw < F * 2.6, T = F * 1.5, B = slim ? F * 3.1 : F * 1.35, shown = bw > F * 1.55;
    const Y = (v) => T + (h - T - B) * (1 - (clamp(v, lo, cap) - lo) / ((cap - lo) || 1));
    const label = (v) => {
      if (bw > F * 3.6) return txt(id, v).replace(/^\$/, "").replace(/bn$/, "").replace(/ mo$/, "");
      const m = txt(id, v).replace(/,/g, "").match(/-?−?\d+(\.\d+)?/);
      return m ? String(Math.round(+m[0].replace("−", "-"))).replace("-", "−") + (slim ? "" : /[×%]$/.test(txt(id, v)) ? txt(id, v).slice(-1) : "") : "";
    };
    let g = "";
    r.forEach(([t, c], i) => {
      const x = i * bw, y = Y(c.v), z = Y(0), f = t === S.t || t === S.cmp, mid = x + bw / 2;
      g += `<g class="hit" tabindex="0" role="button" aria-label="${t}" data-act="cmp" data-v="${t}"${tip(`${coName(t)}: ${txt(id, c.v)}`)}><rect x="${x}" y="0" width="${bw}" height="${h}" fill="transparent"/><rect class="bb" x="${x + bw * 0.14}" y="${Math.min(y, z)}" width="${bw * 0.72}" height="${Math.max(1.5, Math.abs(z - y))}" rx="1.5" fill="${f ? ink(t) : "#33474F"}"/>`
        + (c.v > cap ? `<path d="M${x + bw * 0.1} ${T + 7}l${bw * 0.8} -4" stroke="#111B1F" stroke-width="2.5"/>` : "")
        + (shown || f ? `<text x="${mid}" y="${Math.min(y, z) - 3}" text-anchor="middle" style="fill:${f ? "#E8EDEA" : "#8D9EA5"}">${label(c.v)}</text>` : "")
        + (shown && slim ? `<text class="hl" transform="translate(${mid + F * 0.34} ${h - 2}) rotate(-90)" style="fill:${f ? ink(t) : "#8D9EA5"};font-weight:${f ? 600 : 400}">${t}</text>`
          : shown ? `<text class="hl" x="${mid}" y="${h - 3}" text-anchor="middle" style="fill:${f ? ink(t) : "#8D9EA5"};font-weight:${f ? 600 : 400};font-size:${Math.min(F, bw * 0.3)}px">${t}</text>`
            : f ? `<text class="hl b" x="${clamp(mid, 12, w - 12)}" y="${h - 3}" text-anchor="middle" style="fill:${ink(t)}">${t}</text>` : "") + "</g>";
    });
    if (s && num(s.median)) g += `<line x1="0" x2="${w}" y1="${Y(s.median)}" y2="${Y(s.median)}" stroke="#E8EDEA" stroke-dasharray="4 4" stroke-opacity=".7" pointer-events="none"/>`;
    return g;
  },

  imap(w, h, F) {
    const x = ind(), L = placed(x.assets), cur = (L.find((q) => q.id === S.drug) || L[0] || {}).id, one = (v) => (num(v) ? Math.round(v) : "–");
    const pts = x.assets.filter((q) => num(q.e) && num(q.s)).map((q) => {
      const n = dn(x, q), on = q.id === cur;
      return {x: q.s, y: q.e, l: n.length > 17 ? n.slice(0, 16) + "…" : n, wide: 1, v: q.id, act: "drug", r: F * 0.8 + 4 * (q.v || 0) / 100, in: q.pl ? q.rk : "", c: on ? "#4FB3BF" : q.t === S.t ? "#62B08F" : "#75888E",
        sc: q.bx ? "#D9B26B" : null, dash: q.bx, hollow: q.st !== "Marketed", front: on ? 2 : q.t === S.t || (q.pl && q.rk <= 3) ? 1 : 0,
        tip: `${q.n}, ${coName(q.t)}, ${q.st}. Works ${one(q.e)}, safe ${one(q.s)}, proof ${one(q.v)}.${q.bx ? " Boxed warning." : ""} Press to see why.`};
    });
    const top = pts.length ? Math.max(...pts.map((p) => p.y)) : 0;
    return scatter(w, h, F, pts, {l: 30, xd: pad(pts, "x"), yd: pad(pts, "y").map((v, i) => (i ? Math.max(v, top + 17) : v)), mid: [50, 50], xt: pct5, yt: pct5, xl: "safer →", yl: "↑ works better", corners: [["works and well tolerated", 1, 1]]});
  },

  amap(w, h, F) {
    const a = area(), sq = (v) => Math.sqrt(Math.max(0, v)), lead = a.companies.find((c) => c.ranked), cur = S.cmp || (lead || {}).ticker;
    const pts = a.companies.filter((c) => num(c.value.usd_bn) || num(c.pipeline.usd_bn)).map((c) => ({x: sq(c.value.usd_bn || 0), y: sq(c.pipeline.usd_bn || 0), l: c.ticker, v: c.ticker, act: "cmp", in: c.rank || "",
      r: F * 0.85 + (num(c.scores.durability) ? 8 * c.scores.durability / 100 : 0), c: c.ticker === cur ? "#4FB3BF" : c.ticker === S.t ? "#62B08F" : "#75888E", hollow: !c.ranked, front: c.ticker === cur ? 2 : c.ticker === S.t ? 1 : 0,
      tip: `${c.name}: ${bn(c.value.usd_bn)} marketed, ${bn(c.pipeline.usd_bn)} pipeline at its odds. ${num(c.durability.share) ? `${Math.round(c.durability.share * 100)}% of its sales here lose exclusivity by ${a.horizon_end}.` : ""} Press to see why.`}));
    const mx = Math.max(1, ...pts.map((p) => p.x)), my = Math.max(1, ...pts.map((p) => p.y)), marks = (l, m) => l.filter((v) => sq(v) <= m * 1.06).map(sq);
    return scatter(w, h, F, pts, {l: 36, xd: [-mx * 0.05, mx * 1.08], yd: [-my * 0.09, my * 1.14], xt: marks([0, 5, 20, 50, 100, 200, 400, 700], mx), yt: marks([0, 0.5, 2, 5, 10, 20, 50, 100, 200], my),
      xf: (v) => Math.round(v * v), yf: (v) => +(v * v).toFixed(1), xl: "marketed products, $bn →", yl: "↑ pipeline at its odds, $bn"});
  },

  /* The class by year: marketed, the pipeline at its odds, and what every success would add. */
  cls(w, h, F) {
    const c = ind().cls, s = c.series, L = 34, B = F * 1.4, T = F * 1.8, bw = (w - L) / s.length, most = Math.max(...s.map((q) => q.unrisked)), Y = (v) => T + (h - T - B) * (1 - v / most);
    let g = "";
    for (const t of nice(0, most / 1000, 3)) g += `<line class="gl" x1="${L}" x2="${w}" y1="${Y(t * 1000)}" y2="${Y(t * 1000)}"/><text x="${L - 5}" y="${Y(t * 1000) + 4}" text-anchor="end">${t}</text>`;
    s.forEach((q, i) => {
      const x = L + (i + 0.12) * bw, k = bw * 0.76, p = ((c.pool || {}).by_year || []).find((z) => z.year === q.year);
      g += `<g${tip(`${q.year}: $${(q.marketed / 1000).toFixed(0)}bn marketed, $${(q.pipeline_risked / 1000).toFixed(0)}bn pipeline at its odds, $${(q.unrisked / 1000).toFixed(0)}bn if every drug succeeds.${p ? ` ${(p.share * 100).toFixed(0)}% of US adults with obesity on a drug.` : ""}`)}><rect x="${L + i * bw}" y="0" width="${bw}" height="${h}" fill="transparent"/>`
        + `<rect x="${x}" y="${Y(q.unrisked)}" width="${k}" height="${Math.max(0, Y(q.risked) - Y(q.unrisked))}" fill="#8B7FC7" fill-opacity=".26"/><rect x="${x}" y="${Y(q.risked)}" width="${k}" height="${Math.max(0, Y(q.marketed) - Y(q.risked))}" fill="#8B7FC7"/><rect x="${x}" y="${Y(q.marketed)}" width="${k}" height="${h - B - Y(q.marketed)}" fill="#4C9A7A"/>`
        + (p && bw > F * 2 ? `<text x="${x + k / 2}" y="${Y(q.unrisked) - 4}" text-anchor="middle" style="fill:#D9B26B;font-size:${F * 0.9}px">${Math.round(p.share * 100)}%</text>` : "") + (i % 2 === 0 ? `<text x="${x + k / 2}" y="${h - 3}" text-anchor="middle">${String(q.year).slice(2)}</text>` : "") + "</g>";
    });
    return g + said("% of US adults with obesity on a drug", L + 2, F, "start", ' style="fill:#D9B26B"');
  },

  /* Who is in the disease, by how far their drugs have got. */
  iwho(w, h, F) {
    const by = {}, col = ["#4C9A7A", "#8B7FC7", "#40555E"], sum = (b) => b.reduce((p, q) => p + q, 0);
    for (const c of ind().cands) (by[c.t] = by[c.t] || [0, 0, 0])[c.st === "Marketed" ? 0 : stageAt(c.st) <= 3 ? 1 : 2]++;
    const all = Object.entries(by).sort((a, b) => sum(b[1]) - sum(a[1])), room = Math.max(1, Math.floor((h - F * 1.7) / (F * 1.55)));
    let top = all.slice(0, room);
    if (by[S.t] && !top.some((q) => q[0] === S.t)) top = [...top.slice(0, room - 1), [S.t, by[S.t]]];
    const most = Math.max(1, ...top.map((q) => sum(q[1]))), rh = Math.min(F * 2.3, (h - F * 1.7) / top.length), L = 46, W = w - L - 26;
    let g = [["marketed", 0], ["Phase 3, filed", 7.2], ["Phase 2", 16.4]].map(([t, x], i) => `<rect x="${F * x}" y="2" width="8" height="8" fill="${col[i]}"/>` + said(t, F * x + 12, F, "start")).join("") + (all.length > top.length ? said(`${top.length} of ${all.length}`, w, F, "end") : "");
    top.forEach(([t, b], i) => {
      const y = F * 1.7 + i * rh;
      let q = L;
      g += `<g${tip(`${coName(t)}: ${b[0]} marketed, ${b[1]} in Phase 3 or filed, ${b[2]} in Phase 2`)}><text class="b" x="0" y="${y + rh * 0.5 + F * 0.35}" style="fill:${t === S.t ? "#62B08F" : "#B9C5C6"}">${t}</text>`
        + b.map((v, j) => { const k = W * v / most, at = q; q += k; return v ? `<rect x="${at}" y="${y + rh * 0.16}" width="${Math.max(1, k - 1.5)}" height="${rh * 0.68}" rx="1.5" fill="${col[j]}"/>${k > F ? `<text x="${at + k / 2}" y="${y + rh * 0.5 + F * 0.35}" text-anchor="middle" style="fill:#E8EDEA">${v}</text>` : ""}` : ""; }).join("") + "</g>";
    });
    return g;
  },

  prd(w, h, F) {
    const on = new Set(pipeRows().map((r) => r.t)), some = (v, t) => (num(v) ? `${Math.round(v * 100)}% ${t}, ` : "");
    const pts = ((D.rd || {}).placed || []).filter((q) => on.has(q.ticker)).map((q) => ({x: q.commercial_score, y: q.rd_score, l: q.ticker, v: q.ticker, act: "cmp", r: 6.5, c: ink(q.ticker), front: q.ticker === S.t ? 2 : q.ticker === S.cmp ? 1 : 0,
      tip: `${q.name}: ${q.approvals_window} approvals in the window, ${some(q.fresh_share, "of sales from recent products")}${some(q.late_share, "of trials late-stage")}revenue ${sg(q.revenue_growth)}, net margin ${sg(q.net_margin)}.`}));
    if (!pts.length) return said("No company here has the revenue and margins these scores need", 8, F * 1.6, "start");
    return scatter(w, h, F, pts, {l: 30, mid: [0, 0], xl: "commercial score →", yl: "↑ R&amp;D score", corners: [["strong at both", 1, 1], ["selling well", 1, 0], ["research led", 0, 1], ["behind on both", 0, 0]]});
  },

  pbuy(w, h, F) {
    const lg = Math.log10, pts = pipeRows().filter((q) => q.rd > 0 && q.val > 0).map((q) => ({x: lg(q.rd), y: lg(q.val), l: q.t, v: q.t, act: "cmp", r: 4 + Math.min(9, 1.6 * Math.sqrt(q.p3)), c: ink(q.t), front: q.t === S.t ? 2 : q.t === S.cmp ? 1 : 0,
      tip: `${shortCo(coName(q.t))}: $${q.rd.toFixed(1)}bn of R&D last year, a pipeline worth ${bn(q.val)} at its odds, $${q.eff.toFixed(1)} for each $1. ${q.p3} compounds in Phase 3.`}));
    const tk = [0.03, 0.1, 0.3, 1, 3, 5, 10, 20, 50, 100].map(lg), all = (k) => pts.map((p) => p[k]), near = (k) => tk.filter((t) => t >= Math.min(...all(k)) - 0.15 && t <= Math.max(...all(k)) + 0.15), f = (v) => "$" + +(10 ** v).toPrecision(2) + "bn";
    return scatter(w, h, F, pts, {l: 52, xt: near("x"), yt: near("y"), xf: f, yf: f, mid: pts.length ? [med(all("x")), med(all("y"))] : null, xl: "R&amp;D last year →", yl: "↑ pipeline value · bigger: more in Phase 3"});
  }};
