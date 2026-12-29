// The Ask tab's pictures. Each is drawn from the numbers a read gave, at the size of its
// box, as a string of SVG. Pure: nothing here touches the page. `mini` is the small one on
// an opening card: fewer rows, no figures that the card does not have room to set.

export const E = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
/** 2026-12-28 as 28 Dec 2026; anything else as it came. */
export const dy = (s) =>
  /^\d{4}-\d\d-\d\d$/.test(s) ? `${+s.slice(8)} ${MONTHS[+s.slice(5, 7) - 1]} ${s.slice(0, 4)}` : String(s ?? "");
export const sg = (v, d = 2) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d);
/** A figure in words with a true minus sign. */
export const mn = (s) => String(s).replace(/^-/, "−").replace(/ -(?=[\d$€£])/g, " −");
export const cut = (s, n) => (s.length > n ? s.slice(0, Math.max(1, n - 1)).trimEnd() + "…" : s);
/** Money held in millions: $3,227m, −$40m. */
export const mm = (v, sign) => `${v < 0 ? "−" : ""}${sign}${Math.abs(Math.round(v)).toLocaleString("en-US")}m`;

const T = (x, y, s, c = "", a = "start", o = "") =>
  `<text x="${x}" y="${y}" class="${c}" text-anchor="${a}" ${o}>${E(s)}</text>`;
const B = (x, y, w, h, f, o = "") =>
  `<rect x="${x}" y="${y}" width="${Math.max(0, w)}" height="${Math.max(0, h)}" fill="${f}" ${o}/>`;
const L = (x1, y1, x2, y2, c = "var(--rule2)", o = "") =>
  `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" ${o}/>`;
const O = (x, y, r, f, o = "") => `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" ${o}/>`;
const fill = (c) => `style="fill:var(--${c})"`;
const between = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const line = (y, w) => L(0, y, w, y, "var(--faint)");

/** Round steps for an axis that starts at nought. */
export function steps(top, most = 5) {
  const raw = top / most, size = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * size).find((s) => s >= raw * 0.999);
  const out = [];
  for (let v = 0; v <= top * 1.0001; v += step) out.push(v);
  return out;
}
/** The value on a line of [x, y] points at x. */
export function at(pts, x) {
  const same = pts.find((p) => Math.abs(p[0] - x) < 0.001);
  if (same) return same[1];
  const i = pts.findIndex((p) => p[0] > x);
  if (i < 1) return pts[i < 0 ? pts.length - 1 : 0][1];
  const [a, b] = [pts[i - 1], pts[i]];
  return a[1] + ((b[1] - a[1]) * (x - a[0])) / (b[0] - a[0]);
}

const P = {
  levers(x, w, h, k, mini) {
    const rows = x.rows.slice(0, mini ? 4 : 7), rh = h / (rows.length + (mini ? 0 : 1));
    if (mini)
      return rows.map((r, i) => {
        const y = rh * (i + 0.5) + k * 0.3, name = (r.n === "Every product" ? "" : r.n + " ") + r.l;
        return T(0, y, cut(name, Math.floor((w - k * 8) / (k * 0.43))), "sm") + T(w - k * 4.1, y, r.a, "mo sm m", "end") + T(w, y, r.b, "mo sm t w6", "end");
      }).join("");
    const most = Math.max(...rows.map((r) => r.d)), c = [0, 0.17 * w, 0.42 * w, 0.545 * w, 0.57 * w, w - k * 7.2];
    return T(c[2], rh * 0.62, "ours", "sm m", "end") + T(c[3], rh * 0.62, "needed", "sm m", "end") +
      T(c[4], rh * 0.62, "size of the change", "sm m") + T(w, rh * 0.62, "ours rests on", "sm m", "end") +
      rows.map((r, i) => {
        const y = rh * (i + 1.5), t = y + k * 0.32;
        return line(y - rh / 2, w) + T(0, t, cut(r.n, Math.floor(c[1] / (k * 0.55))), "t w6") + T(c[1], t, r.l) + T(c[2], t, r.a, "mo", "end") +
          T(c[3], t, r.b, "mo t w6", "end") + B(c[4], y - k * 0.3, ((c[5] - c[4]) * r.d) / most, k * 0.6, "var(--pipe)", 'rx="2"') +
          T(w, t, r.e, "m", "end");
      }).join("");
  },

  gates(x, w, h, k, mini) {
    const rows = x.rows.slice(0, mini ? 4 : 6), most = Math.max(...rows.map((r) => Math.max(r.up, -r.dn, 0.01)));
    const left = w * 0.36, right = mini ? w : w * 0.86, top = mini ? 0 : 1, rh = h / (rows.length + top);
    const zero = left + (right - left) * 0.55, room = mini ? 2 : k * 3;
    const sc = Math.max(0, Math.min(zero - left - room, right - zero - room)) / most;
    const head = mini ? "" : T(zero - k * 0.5, rh * 0.6, "if it fails", "sm dn", "end") + T(zero + k * 0.5, rh * 0.6, "if it works", "sm up") +
      T(w, rh * 0.6, "our odds", "sm m", "end");
    return head + rows.map((r, i) => {
      const y = rh * (i + top + 0.5), t = y + k * 0.32, b = mini ? k * 0.5 : k * 0.85;
      return (mini ? "" : line(y - rh / 2, w)) +
        T(0, t, cut(r.n, Math.floor((mini ? left : w * 0.165) / (k * (mini ? 0.46 : 0.55)))), mini ? "sm" : "t w6") +
        (mini ? "" : T(w * 0.17, t, r.w, "mo sm m")) +
        B(zero + r.dn * sc, y - b / 2, -r.dn * sc, b, "var(--down)", 'rx="1.5"') + B(zero, y - b / 2, r.up * sc, b, "var(--up)", 'rx="1.5"') +
        (mini ? "" : T(zero + r.dn * sc - k * 0.35, t, sg(r.dn), "mo dn", "end") + T(zero + r.up * sc + k * 0.35, t, sg(r.up), "mo up") + T(w, t, r.o, "mo t", "end"));
    }).join("") + L(zero, top * rh, zero, h, "var(--soft)");
  },

  loe(x, w, h, k, mini) {
    const rows = x.rows, n = rows.length, cw = w / n, sum = (r) => r.p.reduce((a, b) => a + b[1], 0);
    const most = Math.max(...rows.map(sum), 0.01), foot = h - k * (mini ? 1.1 : 2.9), top = mini ? 2 : k * 3;
    return rows.map((r, i) => {
      const cx = cw * i, total = sum(r);
      let y = foot;
      const bars = r.p.map((q, j) => {
        const tall = ((foot - top) * q[1]) / most;
        y -= tall;
        return B(cx + cw * (mini ? 0.15 : 0.19), y, cw * (mini ? 0.7 : 0.62), Math.max(1, tall - 1), r.y <= x.now ? "#5A6B70" : j % 2 ? "#A24A37" : "var(--down)", 'rx="1.5"');
      }).join("");
      if (mini) return bars + (i % 3 ? "" : T(i === n - 1 ? w : i ? cx + cw / 2 : 0, h - 1, r.y, "mo sm m", i === n - 1 ? "end" : i ? "middle" : "start"));
      const name = r.p.length ? r.p[0][0] + (r.p.length > 1 ? " +" + (r.p.length - 1) : "") : "";
      return bars + (total ? T(cx + cw / 2, y - k * 0.45, total.toFixed(1), "mo t", "middle") : "") +
        (total > most * 0.08 ? T(cx + cw / 2, y - k * 1.65, cut(name, Math.floor(cw / (k * 0.5))), "sm", "middle") : "") +
        T(cx + cw / 2, foot + k * 1.1, r.y, "mo", "middle") + (r.c == null ? "" : T(cx + cw / 2, foot + k * 2.35, r.c + "%", "mo sm m", "middle"));
    }).join("") + L(0, foot, w, foot);
  },

  ranges(x, w, h, k, mini) {
    const rows = x.rows, hi = Math.max(x.close, ...rows.map((r) => r[3])), lo = Math.min(x.close, ...rows.map((r) => r[1]));
    const pad = (hi - lo || 1) * (mini ? 0.06 : 0.09), left = mini ? 0 : k * 9.5;
    const X = (v) => left + k + ((w - left - 2 * k) * (v - lo + pad)) / (hi - lo + 2 * pad), rh = (h - k * (mini ? 1.4 : 2)) / rows.length, px = X(x.close);
    return L(px, 0, px, h - k * (mini ? 1.2 : 1.6), "var(--flag)", 'stroke-dasharray="3 4" opacity=".8"') +
      T(between(px, k * 3, w - k * 3), h - k * 0.3, "price " + x.close.toFixed(2), "mo sm", "middle", fill("flag")) +
      rows.map((r, i) => {
        const y = rh * (i + 0.5) + (mini ? 0 : k * 0.5), c = {n: "var(--our)", a: "var(--ana)"}[r[4]] || "#7FA6C9";
        return (mini ? "" : T(0, y + k * 0.35, r[0], "t w6")) + B(X(r[1]), y - k * 0.16, X(r[3]) - X(r[1]), k * 0.32, c, 'opacity=".45" rx="2"') +
          O(X(r[2]), y, k * (mini ? 0.36 : 0.5), c) +
          (mini ? "" : T(X(r[1]), y + k * 1.35, mn(r[1].toFixed(2)), "mo sm m", "middle") + T(X(r[3]), y + k * 1.35, mn(r[3].toFixed(2)), "mo sm m", "middle")) +
          T(X(r[2]), y - k * (mini ? 0.55 : 0.9), mn(r[2].toFixed(mini ? 0 : 2)), "mo t" + (mini ? " sm" : " w6"), "middle");
      }).join("");
  },

  log(x, w, h, k, mini) {
    const tone = {u: "var(--upt)", d: "var(--downt)", f: "var(--flag)", b: "var(--fda)", m: "var(--muted)"};
    const rows = x.rows.slice(0, mini ? 4 : 7), rh = h / (mini ? rows.length : Math.max(rows.length, 5));
    return rows.map((r, i) => {
      const y = rh * (i + 0.5), t = y + k * 0.32;
      if (mini) return O(k * 0.3, y, k * 0.24, tone[r[3]]) + T(k, t, cut(r[2], Math.floor((w - k) / (k * 0.5))), "sm");
      return (i ? line(y - rh / 2, w) : "") + T(0, t, r[0], "mo m") + O(k * 4.9, y, k * 0.28, tone[r[3]]) + T(k * 5.8, t, r[1], "m") +
        `<g><title>${E(r[2])}</title>${T(k * 9.8, t, cut(r[2], Math.floor((w - k * 9.8) / (k * 0.455))), "t")}</g>`;
    }).join("");
  },

  holders(x, w, h, k, mini) {
    const rows = x.rows.slice(0, mini ? 5 : 8), top = mini ? 0 : 1, rh = h / (rows.length + top), most = Math.max(...rows.map((r) => Math.max(r.s, r.p || 0)));
    const left = mini ? w * 0.5 : k * 11, right = mini ? w : w - k * 10;
    const tone = (d) => (d == null || d > 0.05 ? "up" : d < -0.05 ? "dn" : "m"), hue = {up: "var(--up)", dn: "var(--down)", m: "#4F6A73"};
    return (mini ? "" : T(left, rh * 0.6, x.at + (x.was ? ", with " + x.was + " behind it" : ""), "sm m") +
      T(w - k * 6, rh * 0.6, "million", "sm m", "end") + T(w, rh * 0.6, "change", "sm m", "end")) +
      rows.map((r, i) => {
        const y = rh * (i + top + 0.5), t = y + k * 0.32, b = mini ? k * 0.5 : k * 0.7;
        return (mini ? "" : line(y - rh / 2, w)) + T(0, t, cut(r.n, mini ? Math.floor(left / (k * 0.48)) : 20), mini ? "sm" : "t w6") +
          (r.p ? B(left, y - b / 2, ((right - left) * r.p) / most, b, "none", 'stroke="#4F6A73" rx="2"') : "") +
          B(left, y - b / 2, ((right - left) * r.s) / most, b, hue[tone(r.d)], 'rx="2" opacity=".85"') +
          (mini ? "" : T(w - k * 6, t, r.s.toFixed(1), "mo t", "end") +
            T(w, t, r.d == null ? "new here" : Math.abs(r.d) < 0.05 ? "none" : sg(r.d, 1), "mo " + tone(r.d), "end"));
      }).join("");
  },

  comps(x, w, h, k, mini) {
    const lim = x.dots.some((d) => d.v < -20) ? 50 : 20, left = mini ? 0 : k * 8;
    const X = (v) => left + k + ((w - left - k * 2) * (between(v, -lim, lim) + lim)) / (2 * lim), foot = h - k * (mini ? 1.2 : 1.8), tall = foot / 2;
    let o = (mini ? [-lim, 0, lim] : [-lim, -lim / 2, 0, lim / 2, lim]).map((v) =>
      L(X(v), 0, X(v), foot, v ? "var(--faint)" : "var(--rule2)") + T(X(v), h - k * 0.2, sg(v, 0) + "%", "mo sm m", mini && v ? (v < 0 ? "start" : "end") : "middle")).join("");
    [["positive", "Success", "var(--up)"], ["negative", "Failure", "var(--down)"]].forEach(([key, name, c], i) => {
      const y = tall * (i + 0.5), s = x.rows.find((r) => r.o === key), used = {};
      if (!mini) o += T(0, y - k * 0.2, name, "t w6") + T(0, y + k * 1.1, `${s.n} at ${s.c} ${s.c === 1 ? "company" : "cos"}`, "sm m");
      x.dots.filter((d) => d.o === key).forEach((d) => {
        const r = mini ? 1.8 : k * 0.27, slot = Math.round(X(d.v) / (r * 2.1)), j = (used[slot] = (used[slot] || 0) + 1);
        const yy = y + (j % 2 ? -1 : 1) * Math.floor(j / 2) * r * 2.1;
        if (Math.abs(yy - y) < tall / 2)
          o += `<circle cx="${X(d.v)}" cy="${yy}" r="${r}" fill="${c}" opacity=".75"><title>${E(`${d.n}, ${dy(d.d)}: ${sg(d.v, 1)}%`)}</title></circle>`;
      });
      o += L(X(s.median), y - tall * 0.34, X(s.median), y + tall * 0.34, "#fff", 'stroke-width="2"');
      if (!mini) o += T(X(s.median) + k * 0.4, y - tall * 0.3, "median " + sg(s.median, 1) + "%", "mo t");
      if (!mini && s.best > lim) o += T(X(lim) - k * 0.2, y + tall * 0.42, "best " + sg(s.best, 0) + "%", "mo sm up", "end");
    });
    return o;
  },

  runway(x, w, h, k, mini) {
    const t = (s) => Date.parse(s), first = t(x.start), out = first + x.months * 30.4375 * 864e5, last = Math.max(out, ...x.ev.map((e) => t(e[0])));
    const left = mini ? 2 : k * 2, X = (v) => left + ((w - left - (mini ? 2 : k * 5)) * (v - first)) / (last - first);
    const y = mini ? h * 0.68 : h - k * (2.9 + 1.45 * Math.max(x.ev.length, 1)), tall = mini ? h * 0.42 : y - k * 2.6;
    const level = (px) => y - tall * Math.max(0, 1 - (px - X(first)) / (X(out) - X(first))), hue = {f: "var(--fda)", p: "var(--pipet)"};
    const now = X(t(x.today));
    let o = mini ? "" : [0.25, 0.5, 0.75, 1].map((f) => line(y - tall * f, X(last)) + T(X(last) + k * 0.5, y - tall * f + k * 0.3, mm(x.cash * f, x.sign), "mo sm m")).join("");
    o += `<path d="M${X(first)} ${y - tall}L${X(out)} ${y}L${X(first)} ${y}Z" fill="var(--up)" opacity=".35"/><path d="M${X(first)} ${y - tall}L${X(out)} ${y}" stroke="var(--upt)" stroke-width="2"/>` +
      L(X(first), y, X(last), y) + L(X(out), y - k * (mini ? 0.7 : 1.6), X(out), y + k * 0.4, "var(--downt)", 'stroke-width="2"') +
      L(now, y - tall - (mini ? 0 : k * 0.6), now, y + (mini ? 3 : k * 0.4), "var(--flag)", 'stroke-dasharray="3 3"');
    if (mini)
      return o + x.ev.map((e) => O(X(t(e[0])), level(X(t(e[0]))), k * 0.32, hue[e[2]], 'stroke="var(--panel)"')).join("") +
        T(X(first), y + k * 1.3, x.start.slice(0, 4), "mo sm m") + T(Math.max(X(out), k * 9), y + k * 1.3, x.months.toFixed(0) + " months", "mo sm dn", "end") +
        T(now + 3, y - tall - k * 0.3, "today", "sm", "start", fill("flag"));
    const ends = X(out) + k * 4 > w ? w : X(out) + k * 4;
    o += T(X(first), y + k * 1.5, x.from, "mo sm m") + T(Math.max(ends, k * 21), y + k * 1.5, `cash gone, ${x.months.toFixed(1)} months`, "sm dn", "end") +
      T(now + k * 0.4, y - tall - k * 0.2, "today, about " + mm(x.cash * Math.max(0, 1 - (now - X(first)) / (X(out) - X(first))), x.sign), "sm", "start", fill("flag"));
    return o + x.ev.map((e, i) => {
      const ex = X(t(e[0])), low = y + k * (3.1 + i * 1.45), far = ex > w * 0.7;
      return L(ex, level(ex), ex, low - k * 0.9, hue[e[2]], 'opacity=".7"') + O(ex, level(ex), k * 0.42, hue[e[2]], 'stroke="#0E171B" stroke-width="2"') +
        T(ex - (far ? 0 : k * 0.1), low, e[1], "t", far ? "end" : "start");
    }).join("");
  },

  odds(x, w, h, k, mini) {
    const rows = x.rows, left = mini ? 0 : k * 8.5, right = mini ? w : w * 0.7, X = (v) => left + k * 0.6 + ((right - left - k * 1.2) * v) / 100;
    const foot = h - k * (mini ? 1.2 : 2), top = mini ? 0 : k * 1.2, rh = (foot - top) / rows.length;
    let o = [0, 50, 100].map((v) => L(X(v), top, X(v), foot, "var(--rule)") + T(X(v), h - k * 0.3, v + "%", "mo sm m", mini ? ["start", "middle", "end"][v / 50] : "middle")).join("");
    if (!mini) o += T(w * 0.76, k * 0.8, "works", "sm up") + T(w * 0.88, k * 0.8, "a share", "sm m", "middle") + T(w, k * 0.8, "fails", "sm dn", "end");
    return o + rows.map((r, i) => {
      const y = top + rh * (i + 0.5), yy = mini ? y + k * 0.35 : y, off = r.m > 100 || r.m < 0, m = between(r.m, 0, 100), edge = X(m) + (r.m > 100 ? k * 0.3 : r.m < 0 ? -k * 0.3 : 0);
      const lbl = (v) => (v < 6 ? "start" : "middle");
      return (mini ? T(0, y - k * 0.55, r.n, "sm") : T(0, y - k * 0.1, cut(r.n, 15), "t w6") + T(0, y + k * 1.15, r.w, "mo sm m") +
          T(w * 0.76, y + k * 0.35, sg(r.up), "mo up") + T(w, y + k * 0.35, sg(r.dn), "mo dn", "end")) +
        L(X(Math.min(m, r.b)), yy, X(Math.max(m, r.b)), yy, "#4F6A73", `stroke-width="${mini ? 3 : 5}"`) +
        (off ? `<path d="M${edge} ${yy - k * 0.4}l${(r.m > 100 ? 1 : -1) * k * 0.6} ${k * 0.4}l${(r.m > 100 ? -1 : 1) * k * 0.6} ${k * 0.4}z" fill="var(--flag)"/>` : O(X(m), yy, k * (mini ? 0.34 : 0.5), "var(--flag)")) +
        O(X(r.b), yy, k * (mini ? 0.34 : 0.5), "var(--our)") +
        (mini ? "" : T(X(m), y - k * 0.95, r.ms, "mo", lbl(m), fill("flag")) + T(X(r.b), y + k * 1.55, r.bs, "mo", lbl(r.b), fill("our")));
    }).join("");
  },

  whatif(x, w, h, k, mini, pick) {
    const pts = x.pts, most = Math.max(...pts.map((p) => p[1]), 1), least = Math.min(0, ...pts.map((p) => p[1]));
    const left = mini ? 2 : k * 4.5, foot = h - k * (mini ? 1.2 : 1.9), top = mini ? 3 : k * 1.4;
    const X = (v) => left + (w - left - (mini ? 4 : k * 2)) * v, Y = (v) => foot - ((foot - top) * (v - least)) / (most - least), p = pick ?? x.pick;
    const scale = (v) => (v ? x.sign + (most >= 1000 ? +(v / 1000).toFixed(2) + "bn" : Math.round(v) + "m") : "0");
    const near = Math.abs(p - x.base[0]) < 0.001;
    return (mini ? "" : steps(most).map((v) => L(left, Y(v), w - k * 2, Y(v), "var(--faint)") + T(left - k * 0.5, Y(v) + k * 0.3, scale(v), "mo sm m", "end")).join("")) +
      (x.band ? B(X(x.band[0]), mini ? 0 : top, X(x.band[1]) - X(x.band[0]), foot - (mini ? 0 : top), "var(--pipe)", 'opacity=".22"') : "") +
      `<polyline points="${pts.map((q) => X(q[0]) + "," + Y(q[1])).join(" ")}" fill="none" stroke="var(--soft)" stroke-width="2"/>` +
      O(X(x.base[0]), Y(x.base[1]), k * (mini ? 0.34 : 0.45), "var(--soft)") +
      (near ? "" : L(X(p), Y(at(pts, p)), X(p), foot, "var(--our)", 'stroke-dasharray="3 3"') + O(X(p), Y(at(pts, p)), k * (mini ? 0.4 : 0.6), "var(--our)")) +
      (mini ? "" : T(X(x.base[0]) - k * 0.7, Y(x.base[1]) - k * 0.5, `ours, ${Math.round(x.base[0] * 100)}%`, "sm", x.base[0] < 0.15 ? "start" : "end") +
        (x.band ? T(X((x.band[0] + x.band[1]) / 2), k, "published range", "sm", "middle", fill("pipet")) : "")) +
      (mini ? [0, 1] : [0, 0.2, 0.4, 0.6, 0.8, 1]).map((v) => T(X(v), h - k * 0.3, Math.round(v * 100) + "%", "mo sm m", mini ? (v ? "end" : "start") : "middle")).join("");
  },

  prov(x, w, h, k, mini) {
    const lo = Math.min(x.low, x.close, ...(mini ? [] : [0])), hi = Math.max(x.high, x.close), side = mini ? k * 3.4 : k * 2;
    const X = (v) => side + ((w - 2 * side) * (v - lo)) / (hi - lo || 1), hue = {A: "var(--up)", B: "var(--fda)", C: "var(--flag)", D: "#7FA6C9", E: "#5A6B70"};
    const rows = mini ? [] : x.rows.filter((r) => r.v), none = x.rows.filter((r) => !r.v).map((r) => r.n.toLowerCase());
    const most = Math.max(...rows.map((r) => Math.abs(r.v)), 0.01), rh = Math.min(k * 2.4, (h * 0.62) / (rows.length + 1)), y = mini ? h * 0.45 : h - k * 3.4;
    let o = rows.map((r, i) => {
      const yy = k * 0.9 + i * rh;
      return T(0, yy + k * 0.32, r.n === "Proxy" ? "Research beyond named drugs" : r.n, "t w6") +
        B(w * 0.36, yy - k * 0.5, (w * 0.5 * Math.abs(r.v)) / most, k, r.v < 0 ? "var(--down)" : hue[r.k], 'rx="2"') +
        T(w, yy + k * 0.32, mn(r.v.toFixed(2)), "mo " + (r.v < 0 ? "dn" : "t"), "end");
    }).join("");
    if (!mini && none.length) o += T(0, k * 1.1 + rows.length * rh, "Nothing from: " + none.join(", "), "sm m");
    const near = Math.abs(X(x.close) - X(x.mid)) < k * 5;
    return o + B(X(x.low), y - k * 0.2, X(x.high) - X(x.low), k * 0.4, "var(--our)", 'opacity=".45" rx="2"') + O(X(x.mid), y, k * (mini ? 0.4 : 0.5), "var(--our)") +
      L(X(x.close), y - k * 1.1, X(x.close), y + k * 1.1, "var(--flag)", 'stroke-dasharray="3 3"') +
      T(X(x.mid), y - k * 0.9, (mini ? "" : "our value ") + mn(x.mid.toFixed(2)), "mo" + (mini ? " sm" : ""), near ? (x.close < x.mid ? "start" : "end") : "middle", fill("our")) +
      T(between(X(x.close), k * 3.2, w - k * 3.2), y + k * (mini ? 2 : 2.4), "price " + x.close.toFixed(2), "mo sm", "middle", fill("flag")) +
      (mini ? "" : T(X(x.low), y + k * 1.3, mn(x.low.toFixed(2)), "mo sm m", "middle") + T(X(x.high), y + k * 1.3, mn(x.high.toFixed(2)), "mo sm m", "middle"));
  },

  soon(x, w, h, k, mini) {
    const rows = x.rows, top = mini ? 0 : 1, rh = h / (rows.length + top), most = Math.max(...rows.map((r) => r.s), 1), left = mini ? k * 3.7 : w * 0.42, right = mini ? w : w * 0.82;
    return (mini ? "" : T(0, rh * 0.6, "date", "sm m") + T(left, rh * 0.6, "success to failure, as a share of our value", "sm m") + T(w, rh * 0.6, "our odds", "sm m", "end")) +
      rows.map((r, i) => {
        const y = rh * (i + top + 0.5), t = y + k * 0.32, b = mini ? k * 0.48 : k * 0.85, bar = B(left, y - b / 2, ((right - left) * r.s) / most, b, "var(--pipe)", 'rx="2"');
        if (mini) return T(0, t, r.t, "mo sm") + bar;
        return line(y - rh / 2, w) + T(0, t, r.w, "mo m") + T(k * 7.4, t, r.t, "mo t w6") + T(k * 10.8, t, cut(r.n, Math.floor((left - k * 11) / (k * 0.52)))) +
          T(left + ((right - left) * r.s) / most + k * 0.4, t, r.s + "%", "mo t") + T(w, t, r.o, "mo t", "end") + bar;
      }).join("");
  },

  brier(x, w, h, k, mini) {
    const rows = x.rows, rh = h / rows.length, most = Math.max(0.25, ...rows.map((r) => r[1])), left = mini ? w * 0.46 : k * 9, right = mini ? w : w - k * 4;
    return rows.map((r, i) => {
      const y = rh * (i + 0.5), b = mini ? k * 0.6 : k * 1.5;
      return T(0, y + k * 0.32, r[0], mini ? "sm" : "t w6") + B(left, y - b / 2, ((right - left) * r[1]) / most, b, r[0] === "Our odds" ? "var(--our)" : "#4F6A73", 'rx="2"') +
        (mini ? "" : T(w, y + k * 0.32, r[1].toFixed(3), "mo t", "end"));
    }).join("");
  },
};

export const KINDS = Object.keys(P);
const dot = (c) => `<i class="key" style="background:var(--${c})"></i>`;
/** What the marks mean, for the line above a full-size picture. */
export const KEY = {
  odds: dot("flag") + "in the price" + dot("our") + "ours", comps: "one dot a result, white line the median",
  loe: "under each year, the running share of sales", ranges: "dot the middle, bar the range", whatif: "drag to try other odds",
  levers: "smallest change first", runway: dot("fda") + "FDA decision" + dot("pipet") + "readout",
};

/** One picture as an <svg>, or nothing where the payload is not one it knows. */
export function pic(x, w, h, k, mini = false, pick = null) {
  if (!x || !P[x.kind] || w < 20 || h < 20) return "";
  return `<svg width="${w}" height="${h}" role="img" aria-label="${E(x.title)}">${P[x.kind](x, w, h, k, mini, pick)}</svg>`;
}
