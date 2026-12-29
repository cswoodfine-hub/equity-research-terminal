// The drawings, each from its own figures and size: the sales build as waves or bars, one line's
// sales as a shape, the ring and the plain columns.

import { Y0 } from "./state.js";
import { bn, curve, esc, has, num, step, sum, tp } from "./core.js";

export const REM = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
let uid = 0;
export const newId = () => ++uid;
export const PT = p => `${p[0].toFixed(2)} ${p[1].toFixed(2)}`,
  band = (a, b) => {
    const r = b.slice().reverse();
    return `M${PT(a[0])}${curve(a)}L${PT(r[0])}${curve(r)}Z`;
  };
export const mix = (c, k, w = "white") => `color-mix(in srgb, ${c} ${k}%, ${w})`;
export const grad = (id, c, a = 1, b = 1) =>
  `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:${mix(c, 88)}" stop-opacity="${a}"/><stop offset="1" style="stop-color:${mix(c, 80, "#0C1417")}" stop-opacity="${b}"/></linearGradient>`;
/* one product's or compound's sales as a shape: reported pale, forecast in colour, faded once protection ends */
export function shape(w, h, ys, v, { c, my, inner, pad = [0, 2, 0, 0], hero }) {
  const [L, T, R, B] = pad,
    ix = ys.map((_, i) => i).filter(i => has(v[i])),
    mx = Math.max(...ix.map(i => v[i]), 1e-9);
  if (!ix.length || mx <= 0) return "";
  const W = (w - L - R) / (ys.length - 1),
    X = i => L + i * W,
    Y = q => T + (1 - Math.max(0, q) / mx) * (h - T - B),
    base = h - B,
    id = "g" + ++uid,
    runs = [];
  ix.forEach((i, k) => (k && ix[k - 1] === i - 1 ? runs[runs.length - 1].push(i) : runs.push([i])));
  const area = f =>
      runs
        .map(r =>
          r.length === 1
            ? `M${X(r[0]) - W * 0.3} ${base}V${Y(f(r[0]))}H${X(r[0]) + W * 0.3}V${base}Z`
            : band(
                r.map(i => [X(i), Y(f(i))]),
                r.map(i => [X(i), base]),
              ),
        )
        .join(""),
    line = f =>
      runs
        .filter(r => r.length > 1)
        .map(r => `M${PT([X(r[0]), Y(f(r[0]))])}${curve(r.map(i => [X(i), Y(f(i))]))}`)
        .join("");
  const x0 = ys[ys.length - 1] < Y0 ? w : Math.max(0, X(ys.indexOf(Y0) - 0.5)),
    xl = has(my) ? X(my - ys[0] - 0.5) : w + 9,
    hist = ys[0] < Y0,
    V = 'vector-effect="non-scaling-stroke"',
    cl = (k, a, b) =>
      `<clipPath id="${id}${k}"><rect x="${a}" y="0" width="${Math.max(0, b - a)}" height="${h}"/></clipPath>`;
  const f = inner || (i => v[i]);
  return `<defs>${grad(id, c, 0.95, hero ? 0.5 : 0.35)}${grad(id + "h", "#C9D4D2", 0.8, hero ? 0.35 : 0.22)}${cl("a", 0, hist ? x0 : 0)}${cl("b", hist ? x0 : 0, Math.min(xl, w + 9))}${cl("c", Math.min(xl, w + 9), w + 9)}</defs>${inner ? `<path d="${area(i => v[i])}" fill="#E8EDEA" fill-opacity=".09"/><path d="${line(i => v[i])}" fill="none" stroke="#B9C5C6" stroke-width="1.2" stroke-dasharray="3 3" ${V}/>` : ""}
  <g clip-path="url(#${id}a)"><path d="${area(f)}" fill="url(#${id}h)"/><path d="${line(f)}" fill="none" stroke="#DCE4E1" stroke-width="${hero ? 2.2 : 1.5}" ${V}/></g><g clip-path="url(#${id}b)"><path d="${area(f)}" fill="url(#${id})"/><path d="${line(f)}" fill="none" style="stroke:${mix(c, 72)}" stroke-width="${hero ? 2.2 : 1.5}" ${V}/></g><g clip-path="url(#${id}c)" opacity=".42"><path d="${area(f)}" fill="url(#${id})"/><path d="${line(f)}" fill="none" style="stroke:${mix(c, 72)}" stroke-width="1.3" ${V}/></g>`;
}

/* every product stacked, one smooth band each */
/* room for the scale's longest label */
const axis = (series, years, rem) => {
  const mx = Math.max(...years.map((_, i) => sum(series.map(s => Math.max(0, s.v[i] || 0)))), 1e-6) * 1.02,
    st = step(mx),
    wide = Math.max(
      ...[1, 2, 3, 4].filter(k => k * st <= mx).map(k => String(+(k * st).toFixed(2)).length),
      1,
    );
  return rem * Math.max(2.1, 0.62 * wide + 0.5);
};
/** The build on screen, for the pointer to read a year off. */
export let RV = null;
export const forget = () => {
  RV = null;
};
export function river(w, h, { years, series, split, ends }) {
  const rem = REM(),
    n = years.length,
    rows = ends.length ? 1 + Math.max(...ends.map(e => e.row)) : 0,
    L = axis(series, years, rem),
    R = rem * 2.5,
    T = rem * 2.1,
    B = rem * 1.5 + rows * rem * 1.25,
    W = (w - L - R) / (n - 1),
    X = i => L + i * W,
    tot = years.map((_, i) => sum(series.map(s => Math.max(0, s.v[i] || 0)))),
    mx = Math.max(...tot, 1e-6) * 1.02,
    H = h - T - B,
    Y = v => T + (1 - v / mx) * H,
    st = step(mx),
    cum = years.map(() => 0),
    pk = tot.indexOf(Math.max(...tot)),
    xs = X(split - 0.5);
  let d = "",
    g = "",
    o = "",
    lab = "";
  for (let v = 0; v <= mx; v += st)
    g += `<line x1="${L}" x2="${w - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="${v ? "#1F2E33" : "#3a525a"}"/><text class="mo" x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${+v.toFixed(2)}</text>`;
  series.forEach((s, k) => {
    const lo = cum.slice(),
      hi = cum.map((c, i) => c + Math.max(0, s.v[i] || 0));
    hi.forEach((q, i) => (cum[i] = q));
    const id = `r${++uid}`;
    if (!s.f) d += grad(id, s.c);
    o += `<path class="mk bd" data-k="${k}"${s.id ? ` data-a="${s.id}"` : ""}${s.area ? ` data-area="${esc(s.area)}"` : ""} d="${band(
      hi.map((q, i) => [X(i), Y(q)]),
      lo.map((q, i) => [X(i), Y(q)]),
    )}" fill="${s.f || `url(#${id})`}" stroke="#111B1F" stroke-width=".9"/>`;
    const fs = rem,
      ln = /^Pipeline/.test(s.n) ? "Pipeline" : s.n,
      half = Math.ceil((ln.length * fs * 0.33) / W);
    let best = -1,
      bi = 0;
    for (let i = Math.min(half, 7); i < n - Math.min(half, 7); i++) {
      const ks = [];
      for (let j = Math.max(0, i - half); j <= Math.min(n - 1, i + half); j++) ks.push(j);
      const top = Math.min(...ks.map(j => hi[j])),
        bot = Math.max(...ks.map(j => lo[j])),
        th = ((top - bot) / mx) * H;
      if (th > best + 0.5) {
        best = th;
        bi = [i, (top + bot) / 2];
      }
    }
    if (best > fs * 1.05) {
      const z = Math.min(rem * 1.45, Math.max(fs, best * 0.3));
      lab += `<text x="${X(bi[0])}" y="${Y(bi[1]) + z * 0.35}" text-anchor="middle" class="bl" style="font-size:${z}px">${esc(ln)}</text>`;
    }
  });
  ends.forEach(e => {
    const i = years.indexOf(e.y),
      y = h - B + rem * 1.5 + e.row * rem * 1.25,
      x = X(i),
      left = i > n - 4;
    o += `<g class="mk" data-a="${e.id}"${tp(`<b>${esc(e.n)}</b><br>Protection ends ${esc(e.d)}`)}><line x1="${x}" x2="${x}" y1="${h - B + rem * 1.35}" y2="${y + 2}" stroke="#C4553B" stroke-opacity=".4"/><circle cx="${x}" cy="${y + rem * 0.45}" r="${rem * 0.28}" fill="${e.c}"/><text x="${left ? x - rem * 0.6 : x + rem * 0.6}" y="${y + rem * 0.78}" text-anchor="${left ? "end" : "start"}" class="en">${esc(e.n)}</text></g>`;
  });
  years.forEach((y, i) => {
    g += `<text class="mo" x="${X(i)}" y="${h - B + rem * 1.15}" text-anchor="middle">${W > rem * 2.9 ? y : "'" + String(y).slice(2)}</text>`;
    if (tot[i] >= 0.05 || mx < 0.6)
      lab += `<text class="mo tt ${i === split - 1 || i === pk ? "hi" : ""}" x="${X(i) + (i === n - 1 ? 5 : 0)}" y="${Y(tot[i]) + (i === n - 1 ? 4 : -7)}" text-anchor="${i && i < n - 1 ? "middle" : "start"}">${num(tot[i])}</text>`;
  });
  RV = { years, series, tot, split, L, W, n, X, Y, T, base: h - B };
  return `<svg class="river" width="${w}" height="${h}" role="img"><defs>${d}<pattern id="hp" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#6d62ad" opacity=".55"/><rect width="2.4" height="6" fill="#ABA2DE" opacity=".8"/></pattern></defs><rect x="${xs}" y="${rem * 0.2}" width="${w - R - xs}" height="${h - B - rem * 0.2}" fill="#E8EDEA" opacity=".025"/>${g}<g class="flow">${o}</g><line x1="${xs}" x2="${xs}" y1="${rem * 0.3}" y2="${h - B}" stroke="#E8EDEA" stroke-opacity=".45" stroke-dasharray="2 4"/><text x="${xs - 7}" y="${rem}" text-anchor="end">reported</text><text x="${xs + 7}" y="${rem}">forecast</text>${lab}${ends.length ? `<text x="0" y="${h - B + rem * 2.25}">Protection ends</text>` : ""}<g id="cur" pointer-events="none"></g></svg>`;
}
export const endsRow = (ends, years, X, h, B, rem) =>
  ends
    .map(e => {
      const i = years.indexOf(e.y),
        y = h - B + rem * 1.5 + e.row * rem * 1.25,
        x = X(i),
        left = i > years.length - 4;
      return `<g class="mk" data-a="${e.id}"${tp(`<b>${esc(e.n)}</b><br>Protection ends ${esc(e.d)}`)}><line x1="${x}" x2="${x}" y1="${h - B + rem * 1.35}" y2="${y + 2}" stroke="#C4553B" stroke-opacity=".4"/><circle cx="${x}" cy="${y + rem * 0.45}" r="${rem * 0.28}" fill="${e.c}"/><text x="${left ? x - rem * 0.6 : x + rem * 0.6}" y="${y + rem * 0.78}" text-anchor="${left ? "end" : "start"}" class="en">${esc(e.n)}</text></g>`;
    })
    .join("");
/* the same figures as columns: rounded, softly shaded, the big names written beside the last one */
export function bars(w, h, { years, series, split, ends, mini }) {
  const rem = REM(),
    n = years.length,
    rows = ends.length ? 1 + Math.max(...ends.map(e => e.row)) : 0,
    L = mini ? 2 : axis(series, years, rem),
    R = mini ? 2 : rem * 6.4,
    T = rem * 2.1,
    B = rem * 1.5 + rows * rem * 1.25,
    W = (w - L - R) / n,
    bw = W * 0.74,
    X = i => L + (i + 0.5) * W,
    tot = years.map((_, i) => sum(series.map(s => Math.max(0, s.v[i] || 0)))),
    mx = Math.max(...tot, 1e-6) * 1.02,
    H = h - T - B,
    Y = v => T + (1 - v / mx) * H,
    st = step(mx),
    pk = tot.indexOf(Math.max(...tot)),
    xs = L + split * W,
    id = "b" + ++uid,
    base = h - B;
  let d = "",
    g = "",
    o = "",
    lab = "";
  if (!mini)
    for (let v = 0; v <= mx; v += st)
      g += `<line x1="${L}" x2="${w - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="${v ? "#1F2E33" : "#3a525a"}"/><text class="mo" x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${+v.toFixed(2)}</text>`;
  series.forEach((s, k) => {
    if (!s.f)
      d += `<linearGradient id="${id}s${k}"><stop offset="0" style="stop-color:${mix(s.c, 86)}"/><stop offset=".5" style="stop-color:${s.c}"/><stop offset="1" style="stop-color:${mix(s.c, 82, "#0C1417")}"/></linearGradient>`;
  });
  const mid = [];
  years.forEach((y, i) => {
    let c = 0;
    const x = X(i) - bw / 2,
      yt = Y(tot[i]),
      rr = Math.min(4, bw / 5, Math.max(0, (base - yt) / 2));
    d += `<clipPath id="${id}c${i}"><path d="M${x} ${base}V${yt + rr}Q${x} ${yt} ${x + rr} ${yt}H${x + bw - rr}Q${x + bw} ${yt} ${x + bw} ${yt + rr}V${base}Z"/></clipPath>`;
    o += `<g class="rise" style="animation-delay:${i * 16}ms"><g clip-path="url(#${id}c${i})">`;
    series.forEach((s, k) => {
      const v = Math.max(0, s.v[i] || 0),
        hh = (v / mx) * H;
      if (hh < 0.25) return;
      const y1 = Y(c + v);
      c += v;
      if (i === n - 1) mid.push({ s, y: y1 + hh / 2, hh });
      o += `<rect class="mk bd" data-k="${k}"${s.id ? ` data-a="${s.id}"` : ""}${s.area ? ` data-area="${esc(s.area)}"` : ""} x="${x}" y="${y1}" width="${bw}" height="${Math.max(0.4, hh - (hh > 4 ? 1.4 : hh > 2 ? 0.7 : 0))}" fill="${s.f || `url(#${id}s${k})`}"/>`;
    });
    o += "</g></g>";
    g += `<text class="mo" x="${X(i)}" y="${base + rem * 1.15}" text-anchor="middle"${i === split - 1 ? ' style="fill:var(--text);font-weight:600"' : ""}>${W > rem * 2.7 ? y : "'" + String(y).slice(2)}</text>`;
    if (tot[i] >= 0.05 || mx < 0.6)
      lab += `<text class="mo tt ${i === split - 1 || i === pk ? "hi" : ""}" x="${X(i)}" y="${yt - 6}" text-anchor="middle">${num(tot[i])}</text>`;
  });
  let ly = base + rem * 0.3;
  mid
    .filter(q => !mini && (q.s.id || q.s.area || q.s.f) && q.hh > 4)
    .sort((a, b) => b.hh - a.hh)
    .slice(0, 7)
    .sort((a, b) => b.y - a.y)
    .forEach(q => {
      const y = Math.min(q.y, ly - rem * 1.2);
      if (y < rem) return;
      ly = y;
      const nm = /^Pipeline/.test(q.s.n) ? "Pipeline" : q.s.n;
      lab += `<path d="M${X(n - 1) + bw / 2 + 2} ${q.y}L${w - R + rem * 0.5} ${y}" stroke="#56656B" fill="none" stroke-width=".8"/><text class="mk" ${q.s.id ? `data-a="${q.s.id}"` : ""} x="${w - R + rem * 0.75}" y="${y + rem * 0.32}" style="fill:${q.s.f ? "#ABA2DE" : mix(q.s.c, 62)}">${esc(nm.length > 13 ? nm.slice(0, 12) + "…" : nm)}</text>`;
    });
  RV = { years, series, tot, split, L: L + W / 2, W, n, X, Y, T, base, bw };
  return `<svg class="river cols" width="${w}" height="${h}" role="img"><defs>${d}<pattern id="hp" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#5b5196"/><rect width="2.2" height="6" fill="#9d93d6"/></pattern></defs><g id="cur" pointer-events="none"></g><rect x="${xs}" y="${rem * 0.2}" width="${w - R - xs}" height="${base - rem * 0.2}" fill="#E8EDEA" opacity=".022"/>${g}${o}<line x1="${xs}" x2="${xs}" y1="${rem * 0.3}" y2="${base}" stroke="#E8EDEA" stroke-opacity=".35" stroke-dasharray="2 4"/>${mini ? "" : `<text x="${xs - 7}" y="${rem}" text-anchor="end">reported</text><text x="${xs + 7}" y="${rem}">forecast</text>`}${lab}${endsRow(ends, years, X, h, B, rem)}${ends.length ? `<text x="0" y="${base + rem * 2.25}">Protection ends</text>` : ""}</svg>`;
}
export function donut(sz, parts) {
  const r = sz / 2 - 1,
    ir = r * 0.6,
    t = sum(parts.map(p => p.v));
  let a = -Math.PI / 2,
    o = `<svg width="${sz}" height="${sz}" role="img">`;
  for (const p of parts) {
    const e = a + (p.v / t) * Math.PI * 2 * 0.99999,
      g = parts.length > 1 ? Math.min(0.016, (e - a) / 4) : 0,
      P = (q, k) => `${(sz / 2 + Math.cos(q) * k).toFixed(2)} ${(sz / 2 + Math.sin(q) * k).toFixed(2)}`,
      big = e - a > Math.PI ? 1 : 0;
    o += `<path class="mk" d="M${P(a + g, r)}A${r} ${r} 0 ${big} 1 ${P(e - g, r)}L${P(e - g, ir)}A${ir} ${ir} 0 ${big} 0 ${P(a + g, ir)}Z" fill="${p.c}"${p.id ? ` data-a="${p.id}"` : ""}${tp(`<b>${esc(p.n)}</b><br>${p.t}`)}/>`;
    a = e;
  }
  return o + "</svg>";
}
export function stack(w, h, { years, series, split, marks }) {
  const L = 4,
    R = 4,
    T = marks && marks.length ? 47 : 16,
    B = 17,
    W = (w - L - R) / years.length,
    bw = Math.min(W * 0.78, 60);
  const tot = years.map((_, i) => sum(series.map(s => Math.max(0, s.v[i] || 0)))),
    mx = Math.max(...tot, 1e-6),
    H = h - T - B;
  let o = `<svg width="${w}" height="${h}" role="img">`;
  if (split > 0) {
    o += `<defs><pattern id="hp" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#8B7FC7" opacity=".38"/><rect width="2" height="5" fill="#ABA2DE"/></pattern></defs>`;
    const x = L + split * W;
    o += `<rect x="${x}" y="0" width="${w - R - x}" height="${h - B}" fill="#E8EDEA" opacity=".022"/>${split > 1 ? `<text x="${x + 5}" y="10">forecast</text>` : ""}${split > 1 ? `<text x="${x - 5}" y="10" text-anchor="end">reported</text>` : ""}`;
  }
  years.forEach((y, i) => {
    let yy = T + H;
    const x = L + i * W + (W - bw) / 2;
    const top = series
      .map(s => [s, s.v[i] || 0])
      .filter(q => q[1] > 0)
      .sort((a, b) => b[1] - a[1]);
    const t = tp(
      `<b>${y}${i >= split ? " forecast" : " reported"}: ${bn(tot[i])}</b><div class="g">${top
        .slice(0, 9)
        .map(([s, v]) => `<span><i class="q" style="--c:${s.c}"></i>${esc(s.n)}</span><span>${bn(v)}</span>`)
        .join(
          "",
        )}${top.length > 9 ? `<span class="m">${top.length - 9} more</span><span>${bn(sum(top.slice(9).map(q => q[1])))}</span>` : ""}</div>`,
    );
    o += `<g class="rise" style="animation-delay:${i * 18}ms"${t}>`;
    for (const s of series) {
      const v = Math.max(0, s.v[i] || 0),
        hh = (v / mx) * H;
      if (hh < 0.3) continue;
      yy -= hh;
      o += `<rect class="mk" x="${x}" y="${yy}" width="${bw}" height="${Math.max(0.4, hh - (hh > 3 ? 0.8 : 0))}" fill="${s.f || s.c}"${s.o ? ` fill-opacity="${s.o}"` : ""}${s.id ? ` data-a="${s.id}"` : ""}${s.area ? ` data-area="${esc(s.area)}"` : ""}/>`;
    }
    o += `<rect x="${L + i * W}" y="${T}" width="${W}" height="${H}" fill="transparent" pointer-events="${tot[i] ? "none" : "all"}"/></g>`;
    if (tot[i] >= 0.05 || (tot[i] && mx < 0.6))
      o += `<text class="mo ${i === split - 1 ? "hi" : ""}" x="${x + bw / 2}" y="${yy - 4}" text-anchor="middle">${tot[i] >= 9.95 ? tot[i].toFixed(0) : mx < 0.6 ? tot[i].toFixed(2) : tot[i].toFixed(1)}</text>`;
    o += `<text class="mo" x="${x + bw / 2}" y="${h - 3}" text-anchor="middle">${W > 34 ? y : "'" + String(y).slice(2)}</text>`;
  });
  (marks || []).forEach(m => {
    const i = years.indexOf(m.y);
    if (i < 0) return;
    const x = L + i * W + W / 2,
      end = i > years.length - 4;
    o += `<text class="mk" data-a="${m.id}" x="${end ? x + W / 2 - 2 : x}" y="${22 + m.row * 12}" text-anchor="${end ? "end" : "middle"}" style="fill:var(--downt)">${esc(m.n)}</text>`;
  });
  return o + "</svg>";
}
