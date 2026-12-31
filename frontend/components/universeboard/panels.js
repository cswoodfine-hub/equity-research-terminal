// The board's panels. Each takes its box and the box's size in pixels, and fills it.
import {rem} from "./frame.js";
import {G, C, O, S, E, MO, idx, last, path, spark, mv, mix, heat, heat2, q85, pc, cl, dm, my, mon, ser, tc, clean,
  treemap, stakesAhead, ranked, beyond, boardRows, sectorDays, watching, worth, SIG, TONE} from "./core.js";

/** The stories drawn now, by the number each card carries, for the card that grows on hover. */
export const pool = [];
const wid = (i) => pool.push(i) - 1;
export const lastRead = () => Object.keys(G.reads).sort().reverse()[0];
export const tone = (f) => (/^\+.*%/.test(f || "") ? "up" : /^−/.test(f || "") ? "down" : "");
const rated = (c) => !!c.call;

/* A tip belongs to the page, not to a panel; main.js hands its two functions in. */
let tip = () => {}, notip = () => {};
export const useTips = (show, hide) => { tip = show; notip = hide; };

export const P = {};
P.map = (el, W, H) => {
  const big = G.engine === "pharma",
    it = O.map((t) => ({t, v: big ? C[t].cap : Math.sqrt(C[t].cap)})).sort((a, b) => b.v - a.v),
    tot = it.reduce((q, i) => q + i.v, 0);
  it.forEach((i) => (i.a = Math.max(i.v / tot, big ? 0.021 : 0.022)));
  const tt = it.reduce((q, i) => q + i.a, 0);
  it.forEach((i) => (i.a = (i.a / tt) * W * H));
  const out = treemap(it, W, H);
  const vs = O.map((t) =>
      Math.abs(S.col === "move" ? (mv(C[t]) ?? 0) : S.col === "ours" ? (C[t].up ?? 0) : (C[t].st ?? 0)),
    ).sort((a, b) => a - b),
    m = Math.max(0.02, Math.min(1, vs[Math.floor(vs.length * 0.95)] || 0.1)),
    fs = rem();
  el.innerHTML = `<svg width="${W}" height="${H}"><defs><linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#000" stop-opacity=".12"/></linearGradient></defs>${out
    .map((b) => {
      const c = C[b.t],
        v = S.col === "move" ? mv(c) : S.col === "ours" ? c.up : c.st,
        un = S.col === "ours" && !rated(c),
        X = b.x + 1.5,
        Y = b.y + 1.5,
        w = b.w - 3,
        h = b.h - 3,
        k = Math.max(fs * 0.95, Math.min(fs * 2.3, Math.sqrt(w * h) / 6.6)),
        a = ser(c),
        pad = Math.min(12, w * 0.09),
        nm = c.name,
        fig =
          v == null
            ? S.col === "move"
              ? "new"
              : "no value"
            : v <= -1
              ? "below 0"
              : pc(v, S.col === "move" && (w - 2 * pad) / (6 * 0.56) >= 10 ? 1 : 0),
        sm = fs * 0.86,
        showN =
          w > nm.length * sm * 0.6 + 2 * pad &&
          h > k * 1.12 + pad * 0.25 + sm * 1.25 + Math.min(k * 0.95, 30) * 1.25 + 6,
        figk = Math.min(k * 0.95, (w - 2 * pad) / (fig.length * 0.66));
      const zz = w > 120 || v == null || v <= -1 ? fig : pc(v, 0),
        one = (w - 1.7 * pad - String(zz).length * sm * 0.62 - 4) / (b.t.length * 0.74);
      return `<g class="tile" tabindex="0" data-c="${b.t}" transform="translate(${X.toFixed(1)} ${Y.toFixed(1)})"><rect width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${heat(v, m)}" ${un ? 'opacity=".62"' : ""}/><rect width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="url(#gl)"/>${(() => {
        const y0 = Math.max(
            h * 0.5,
            (showN ? k * 1.12 + pad * 0.25 + sm * 1.25 + figk * 1.25 : k * 1.12 + figk * 1.2) + 8,
          ),
          sh = h - y0 - pad * 0.6;
        return sh > 17 && w > 56
          ? `<g transform="translate(${pad} ${y0.toFixed(1)})" opacity=".6">${spark(a, w - 2 * pad, sh, "#E8EDEA")}</g>`
          : "";
      })()}<text x="${pad}" y="${(k * 1.12 + pad * 0.25).toFixed(1)}" class="t b" style="font-size:${Math.min(k, (w - 2 * pad) / (b.t.length * 0.68), ((w > 90 && h < k * 3.2) || h < k * 2.45) && one >= 7 ? one : 99).toFixed(1)}px">${b.t}</text>${showN ? `<text x="${pad}" y="${(k * 1.12 + pad * 0.25 + sm * 1.25).toFixed(1)}" class="t" style="opacity:.75">${E(nm)}</text>` : ""}${(w > 90 && h < k * 3.2) || h < k * 2.45 ? ((z) => (one >= 7 ? `<text x="${w - pad * 0.7}" y="${(k * 1.12 + pad * 0.25).toFixed(1)}" text-anchor="end" class="t">${z}</text>` : ""))(w > 120 || v == null || v <= -1 ? fig : pc(v, 0)) : `<text x="${pad}" y="${(showN ? k * 1.12 + pad * 0.25 + sm * 1.25 + figk * 1.25 : k * 1.12 + figk * 1.2).toFixed(1)}" class="t b" style="font-size:${figk.toFixed(1)}px">${fig}</text>`}<rect class="o" x="1" y="1" width="${(w - 2).toFixed(1)}" height="${(h - 2).toFixed(1)}" rx="2"/></g>`;
    })
    .join("")}</svg>`;
};
P.index = (el, W, H) => {
  const I = idx(),
    T = 8,
    B = 17,
    L = 30,
    R = 9.2 * rem(),
    n = I.d.length,
    all = I.m.flatMap((t) => I.s[t]).sort((a, b) => a - b),
    q = (f) => all[Math.floor((all.length - 1) * f)],
    lo = Math.min(q(0.003), ...I.avg, ...I.b, ...I.k),
    hi = Math.max(q(0.996), ...I.avg, ...I.b, ...I.k),
    pd = (hi - lo) * 0.05,
    x = (i) => L + ((W - L - R) * i) / (n - 1),
    y = (v) => T + (H - T - B) * (1 - (v - lo + pd) / (hi - lo + 2 * pd));
  const st = [1, 2, 5, 10, 20, 25, 50, 100].find((s) => (hi - lo) / s <= 5) || 100,
    tk = [];
  for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) tk.push(v);
  const up = last(I.avg) >= 100,
    col = up ? "#4C9A7A" : "#C4553B";
  const rk = I.m.map((t) => [t, last(I.s[t])]).sort((a, b) => b[1] - a[1]),
    mark = new Set([rk[0][0], rk[1][0], rk[rk.length - 2][0], last(rk)[0]]),
    lab = [
      ["Group", last(I.avg), "#fff", 1],
      [G.bench.name, last(I.b), "#B9C5C6"],
      ["S&P 500", last(I.k), "#7E9098"],
      ...rk.filter((r) => mark.has(r[0])).map((r) => [r[0], r[1], r[1] >= 100 ? "#62B08F" : "#E07C65"]),
    ]
      .map((l) => ({n: l[0], v: l[1], c: l[2], g: l[3], y: Math.max(T + 4, Math.min(H - B - 4, y(l[1])))}))
      .sort((a, b) => a.y - b.y);
  const gp = 1.12 * rem();
  for (let k = 0; k < 40; k++)
    for (let i = 1; i < lab.length; i++) {
      const o = gp - (lab[i].y - lab[i - 1].y);
      if (o > 0) {
        lab[i].y += o / 2;
        lab[i - 1].y -= o / 2;
      }
    }
  const over = last(lab).y - (H - B);
  if (over > 0) lab.forEach((l) => (l.y -= over));
  const mt = [];
  let pm = "";
  I.d.forEach((d, i) => {
    const k = n > 70 ? d.slice(0, 7) : n > 10 ? d.slice(0, 8) + Math.floor(+d.slice(8) / 8) : d;
    if (k !== pm) {
      pm = k;
      if (i || n <= 10) mt.push([i, n > 70 ? MO[+d.slice(5, 7) - 1] : dm(d)]);
    }
  });
  const ev = Math.ceil(mt.length / Math.max(2, Math.floor((W - L - R) / 85)));
  el.innerHTML = `<svg width="${W}" height="${H}"><defs><linearGradient id="ig" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".45"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient><clipPath id="ic"><rect x="${L}" y="0" width="${W - L - R + 4}" height="${H - B}"/></clipPath><filter id="bl"><feGaussianBlur stdDeviation="5"/></filter></defs>${tk.map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#1F2E33"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}${mt
    .filter((_, i) => i % ev === 0)
    .filter((m) => x(m[0]) < W - R - 20)
    .map((m) => `<text x="${x(m[0])}" y="${H - 6}" text-anchor="middle">${m[1]}</text>`)
    .join(
      "",
    )}<g clip-path="url(#ic)">${I.m.map((t) => `<path data-l="${t}" d="${path(I.s[t], x, y)}" fill="none" stroke="${mark.has(t) ? (last(I.s[t]) >= 100 ? "#62B08F" : "#E07C65") : "#7E9098"}" stroke-opacity="${mark.has(t) ? 0.6 : 0.2}" stroke-width="1.2"/>`).join("")}<path class="fd" d="${path(I.avg, x, y)}L${x(n - 1)} ${H - B}L${L} ${H - B}Z" fill="url(#ig)"/><path d="${path(I.b, x, y)}" fill="none" stroke="#B9C5C6" stroke-width="1.5" stroke-dasharray="5 4"/><path d="${path(I.k, x, y)}" fill="none" stroke="#7E9098" stroke-width="1.5"/><path d="${path(I.avg, x, y)}" fill="none" stroke="${col}" stroke-width="7" opacity=".6" filter="url(#bl)"/><path class="ln" pathLength="1" d="${path(I.avg, x, y)}" fill="none" stroke="#fff" stroke-width="2.6" stroke-linejoin="round"/></g><circle class="pulse" cx="${x(n - 1)}" cy="${y(last(I.avg))}" r="5" fill="${col}"/><circle cx="${x(n - 1)}" cy="${y(last(I.avg))}" r="4.5" fill="#fff"/>${lab.map((l) => `<path d="M${W - R + 6} ${y(Math.max(lo, Math.min(hi, l.v)))}L${W - R + 18} ${l.y}" stroke="${l.c}" stroke-opacity=".5" fill="none"/><text x="${W - R + 22}" y="${l.y + 4}" style="fill:${l.c}" class="${l.g ? "b" : ""}">${E(l.n)} ${pc(C[l.n] && mv(C[l.n]) != null ? mv(C[l.n]) : l.v / 100 - 1)}</text>`).join("")}<rect x="${L}" y="0" width="${W - L - R}" height="${H - B}" fill="transparent" id="ihit"/><line id="ix" y1="${T}" y2="${H - B}" stroke="#B9C5C6" stroke-opacity="0"/></svg>`;
  const hit = el.querySelector("#ihit"),
    ix = el.querySelector("#ix");
  hit.onmousemove = (e) => {
    const r = hit.getBoundingClientRect(),
      i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1)))),
      vy = e.clientY - el.getBoundingClientRect().top;
    let nr = null,
      bd = 1e9;
    I.m.forEach((t) => {
      const d = Math.abs(y(I.s[t][i]) - vy);
      if (d < bd) {
        bd = d;
        nr = t;
      }
    });
    el.querySelectorAll("[data-l]").forEach((p) => {
      p.setAttribute("stroke-width", p.dataset.l === nr && bd < 18 ? 2.4 : 1.2);
      p.style.strokeOpacity = p.dataset.l === nr && bd < 18 ? 1 : "";
    });
    ix.setAttribute("x1", x(i));
    ix.setAttribute("x2", x(i));
    ix.setAttribute("stroke-opacity", 0.4);
    tip(
      e,
      `<b>${dm(I.d[i])} ${I.d[i].slice(0, 4)}</b><br>Group ${pc(I.avg[i] / 100 - 1)}<br>${G.bench.name} ${pc(I.b[i] / 100 - 1)}<br>S&amp;P 500 ${pc(I.k[i] / 100 - 1)}${bd < 18 ? `<br>${E(C[nr].name)} ${pc(I.s[nr][i] / 100 - 1)}` : ""}`,
    );
  };
  hit.onmouseleave = () => {
    notip();
    ix.setAttribute("stroke-opacity", 0);
  };
};
P.sky = (el, W, H) => {
  const ev = stakesAhead(),
    L = 40,
    R = 8,
    T = 26,
    B = 17,
    t0 = +new Date(G.today),
    t1 = new Date(G.today).setFullYear(new Date(G.today).getFullYear() + S.yrs),
    cap = G.engine === "pharma" ? 0.13 : 1,
    hiV = Math.min(cap, Math.max(0.01, ...ev.map((e) => e.w))),
    loV = Math.min(cap, Math.max(0.01, ...ev.map((e) => -e.f))),
    x = (d) => L + 12 + ((W - L - R - 24) * (+new Date(d.length === 7 ? d + "-15" : d) - t0)) / (t1 - t0),
    ph = H - T - B,
    z = T + (ph * (hiV * 1.22)) / (hiV * 1.22 + loV * 1.06),
    k = (z - T) / (hiV * 1.22),
    yv = (v) => z - Math.max(-loV * 1.04, Math.min(hiV * 1.1, v)) * k;
  const st = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1].find((s) => (hiV + loV) / s <= Math.min(7, ph / 17)) || 0.5,
    tk = [];
  for (let v = -Math.floor(loV / st) * st; v <= hiV * 1.1 + 1e-9; v += st) tk.push(v);
  const o = ev.slice().sort((a, b) => x(a.d) - x(b.d)),
    bw = Math.max(4, Math.min(9, W / 130)),
    used = [];
  o.forEach((e) => {
    const X0 = Math.min(x(e.d), W - R - 6);
    let X = X0,
      k = 0;
    while (used.some((u) => Math.abs(u - X) < bw + 1.5) && k < 60) {
      k++;
      X = Math.max(L + 6, Math.min(W - R - 6, X0 + (k % 2 ? -1 : 1) * Math.ceil(k / 2) * 1.5));
    }
    used.push(X);
    e.X = X;
  });
  const top = ev
      .slice()
      .sort((a, b) => b.w - b.f - (a.w - a.f))
      .slice(0, Math.floor(W / 75))
      .filter((e, _, a) => e.w - e.f >= (a[0].w - a[0].f) * 0.07),
    boxes = [],
    fs = Math.max(10, rem() * 0.9),
    lb = [];
  top.forEach((e) => {
    const s = `${e.t} ${e.a.split(" ")[0]}`,
      w = s.length * fs * 0.54 + 4;
    for (const an of ["middle", "start", "end"])
      for (let l = 0; l < 5; l++) {
        const y = yv(e.w) - 7 - l * (fs + 3),
          x0 = an === "middle" ? e.X - w / 2 : an === "start" ? e.X - 3 : e.X - w + 3;
        if (y < fs || x0 < L || x0 + w > W - 2) continue;
        const bb = [x0, y - fs, x0 + w, y + 2];
        if (
          boxes.some((b) => bb[0] < b[2] && bb[2] > b[0] && bb[1] < b[3] && bb[3] > b[1]) ||
          o.some((q) => q !== e && q.X + bw / 2 > bb[0] && q.X - bw / 2 < bb[2] && yv(q.w) < bb[3])
        )
          continue;
        boxes.push(bb);
        if (l > 0) boxes.push([e.X - 2, y + 3, e.X + 2, yv(e.w)]);
        lb.push([e, s, an, y, l]);
        return;
      }
  });
  const qs = [];
  const d = new Date(G.today);
  d.setUTCDate(1);
  d.setUTCMonth(Math.floor(d.getUTCMonth() / 3) * 3 + 3);
  while (+d < t1) {
    qs.push(new Date(d));
    d.setUTCMonth(d.getUTCMonth() + 3);
  }
  el.innerHTML = `<svg width="${W}" height="${H}"><defs><linearGradient id="su" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7FD0AD"/><stop offset="1" stop-color="#3F8F6F"/></linearGradient><linearGradient id="sd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#A8462F"/><stop offset="1" stop-color="#E98A73"/></linearGradient></defs>${qs
    .map((q) => {
      const X = x(q.toISOString().slice(0, 10));
      return `<line x1="${X}" x2="${X}" y1="${T - 8}" y2="${H - B}" stroke="#1F2E33"/><text x="${X + 5}" y="${H - 4}">${MO[q.getUTCMonth()]} ${q.getUTCMonth() === 0 ? q.getUTCFullYear() : ""}</text>`;
    })
    .join(
      "",
    )}${tk.map((v) => `<line x1="${L}" x2="${W - R}" y1="${yv(v)}" y2="${yv(v)}" stroke="${Math.abs(v) < 1e-9 ? "#5B7078" : "#1F2E33"}" ${Math.abs(v) < 1e-9 ? "" : 'stroke-dasharray="2 4"'}/><text x="${L - 6}" y="${yv(v) + 4}" text-anchor="end">${Math.abs(v) < 1e-9 ? "0" : pc(v, 0)}</text>`).join("")}${o
    .map((e) => {
      const op = e.co || e.g === "FDA decision" || e.implied ? 1 : 0.62;
      return `<g class="tile" data-ev="${G.stakes.indexOf(e)}" opacity="${op}"><rect x="${e.X - bw / 2 - 2}" y="${T}" width="${bw + 4}" height="${ph}" fill="transparent"/><rect class="grow" style="transform-origin:bottom" x="${e.X - bw / 2}" y="${yv(e.w)}" width="${bw}" height="${Math.max(1.5, z - yv(e.w))}" rx="2" fill="url(#su)"/><rect class="grow" style="transform-origin:top" x="${e.X - bw / 2}" y="${z}" width="${bw}" height="${Math.max(1.5, yv(e.f) - z)}" rx="2" fill="url(#sd)"/>${/FDA/.test(e.g || "") ? `<circle cx="${e.X}" cy="${z}" r="${bw * 0.55}" fill="#5B9BE6" stroke="#131E22" stroke-width="1.5"/>` : ""}</g>`;
    })
    .join(
      "",
    )}${lb.map(([e, s, an, y, l]) => (l > 0 ? `<line x1="${e.X}" x2="${e.X}" y1="${yv(e.w) - 2}" y2="${y + 3}" stroke="#5B7078"/>` : "")).join("")}${lb.map(([e, s, an, y, l]) => `<text class="hl" x="${an === "middle" ? e.X : an === "start" ? e.X - 3 : e.X + 3}" y="${y}" text-anchor="${an}" pointer-events="none"><tspan class="t b">${e.t}</tspan> <tspan style="fill:#ABA2DE">${E(s.slice(e.t.length + 1))}</tspan></text>`).join("")}</svg>${ev.length ? "" : '<p class="m">No priced readout in this window.</p>'}`;
};
/** The share over 24 days, with the day of the story marked. */
export const evs = (i, w, h) => {
  const c = i.t && C[i.t];
  if (!c || c.cl.length < 24) return "";
  const a = c.cl.slice(-24),
    lo = Math.min(...a),
    hi = Math.max(...a),
    x = (k) => 3 + (k * (w - 6)) / 23,
    y = (v) => 4 + (h - 7) * (1 - (v - lo) / (hi - lo || 1)),
    k = G.dates.length - 1 - G.dates.findIndex((d) => d >= i.d),
    e = i.d <= G.dates[G.dates.length - 1] ? 23 - k : -1,
    col = i.c;
  return `<svg width="${w}" height="${h}"><path d="${path(a, x, y)}L${x(23)} ${h}L${x(0)} ${h}Z" fill="${col}" opacity=".10"/><path d="${path(a, x, y)}" fill="none" stroke="#93A5AB" stroke-width="1.3"/>${e >= 0 ? `<line x1="${x(e)}" x2="${x(e)}" y1="0" y2="${h}" stroke="${col}" stroke-opacity=".55"/><circle cx="${x(e)}" cy="${y(a[e])}" r="3" fill="${col}"/>` : ""}</svg>`;
};
P.week = (el, W, H) => {
  const fs = rem();
  if (S.wk === "type") {
    const L = ranked(14),
      B = [
        ["Approvals", /Approval|Regul|Reject|Policy|FDA|Labels/],
        ["Trials", /Trial/],
        ["Deals", /Deal|Financ/],
        ["Market", /./],
      ],
      g = B.map(() => []);
    L.forEach((i) => g[B.findIndex((b) => b[1].test(i.kw))].push(i));
    const av = H - 1.7 * fs;
    el.innerHTML = `<div class="wt">${B.map(
      (b, k) =>
        `<div><h3 style="--c:${["#62B08F", "#ABA2DE", "#D9B26B", "#A9B5B8"][k]}">${b[0]}<span>${g[k].length}</span></h3>${
          g[k]
            .slice(0, Math.floor(av / (2.85 * fs)))
            .map((i, _, a) => {
              const h = Math.min(4.6 * fs, av / a.length);
              return `<button class="tc" data-w="${wid(i)}" style="height:${h}px"><span class="tl"><b class="mo">${E(i.who || "Sector")}</b><span class="mo ${tone(i.fig) || (i.fig ? "" : "m")}">${E(i.fig || dm(i.d))}</span></span><span class="${h >= 4 * fs ? "l2" : "el"}" ${h >= 4 * fs ? "" : 'style="display:block"'}>${E(clean(i.b))}</span></button>`;
            })
            .join("") || '<p class="m">Nothing this week.</p>'
        }</div>`,
    ).join("")}</div>`;
    return;
  }
  const nr = Math.max(2, Math.min(5, Math.floor((H + 0.45 * fs) / (4.9 * fs)))),
    L = ranked(3 * nr),
    rows = Math.ceil(L.length / 3),
    gap = 0.45 * fs,
    h = (H - gap * (rows - 1)) / rows;
  el.innerHTML = `<div class="wk4" style="gap:${gap}px;grid-auto-rows:${h}px">${L.map((i) => `<button class="wc" data-w="${wid(i)}" style="--c:${i.c}"><span class="tl"><span class="kw">${E(i.kw)}</span>${i.who ? `<b class="mo">${i.tk[0] === "ALL" ? "All" : i.tk[0]}${i.tk.length > 1 ? ` <span class="m s">+${i.tk.length - 1}</span>` : ""}</b>` : ""}<span class="mo fgr ${tone(i.fig) || (i.fig ? "" : "m")}">${E(i.fig || dm(i.d))}</span></span><span class="l2 hl3">${E(clean(i.b))}</span></button>`).join("")}</div>`;
};
/* the last fortnight, a button a day with how many stories it holds */
const DOW = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];
const dow = (d) => new Date(`${d}T00:00:00Z`).getUTCDay();
export const dayStrip = () => `<div class="days" role="group" aria-label="Every story of one day">${G.days.map(({d, rows}) =>
  `<button data-drop="${d}" aria-expanded="false"${rows.length ? "" : " disabled"} aria-label="${dm(d)}, ${rows.length} stories"><span>${DOW[dow(d)]} ${+d.slice(8)}</span><b class="mo">${rows.length || "–"}</b></button>`).join("")}</div>`;
const link = (u, cls, inner, tip = "", css = "") => (/^https?:\/\//.test(u || "") ? `<a class="${cls}" href="${E(u)}" target="_blank" rel="noopener"` : `<div class="${cls}"`) + `${tip ? ` data-tt="${E(tip)}"` : ""} style="${css}">${inner}</${/^https?:\/\//.test(u || "") ? "a" : "div"}>`;
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
export const dayWords = (d) => `${DAYS[dow(d)]} ${dm(d)}`;
const many = (tk) => (tk.length < 3 ? tk.join(" ") : `${tk[0]} +${tk.length - 1}`);
/** One day's stories, a line each: what it is, whose, the headline, who says so, the shares. */
export const dayList = (d) => {
  const rows = G.days.find((x) => x.d === d)?.rows || [];
  return rows.map((r) => link(r.u, "dr1", `<span class="kw">${E(r.kw)}</span><b class="mo">${E(many(r.tk))}</b><span class="el">${E(r.h)}</span><span class="m s el">${E(r.from)}</span><span class="mo r ${r.m == null ? "m" : cl(r.m)}">${r.m == null ? "" : pc(r.m)}</span>`,
    r.tk.length > 2 ? `${r.full} (${r.tk.join(", ")})` : r.full, `--c:${TONE[r.tone] || TONE.plain}`)).join("");
};
/** The fortnight's sector news under its days. */
export const sectorList = (kind) => sectorDays(kind).map(({d, rows}) =>
  `<h3 class="dy">${dayWords(d)}<span class="mo m">${rows.length}</span></h3>${rows.map((x) => link(x.u, "sr1", `<span class="kw">${E(x.kw)}</span><span class="l2">${E(clean(x.full))}</span>`, x.x, `--c:${x.c}`)).join("")}`).join("")
  || '<p class="m">Nothing of this kind in the last two weeks.</p>';

/* what to watch: the dated events, whoever they belong to */
const watchRow = (r, h = "") => link(r.u, "ww1", `<span class="mo ${r.fda ? "fdat" : r.st === "ahead" ? "" : "m"}">${E(r.w)}</span><b class="mo">${E(r.t)}</b><span class="el">${r.word ? `<b class="${r.tone}">${E(r.word)}</b> ` : ""}${E(r.x)}${r.flag ? ` <span class="flag s">${E(r.flag)}</span>` : ""}</span>`,
  `${r.sig}. ${r.tip}`, `--c:${SIG[r.sig]};${h}`);
P.watch = (el, W, H) => {
  const rows = watching(S.ww), n = Math.max(3, Math.floor(H / (2.02 * rem())));
  if (!rows.length) { el.innerHTML = `<p class="m">${G.late.includes("watch") ? "Still reading the dated events." : `Nothing dated in the next ${S.ww} days.`}</p>`; return; }
  const cut = rows.length > n, L = cut ? worth(rows, n - 1) : rows, h = `height:${Math.min(2.3 * rem(), H / Math.min(n, L.length + (cut ? 1 : 0)))}px`;
  el.innerHTML = L.map((r) => watchRow(r, h)).join("") + (cut ? `<button class="ww1 more" data-drop="watch" aria-expanded="false" style="${h}">${rows.length - L.length} more in ${S.ww} days</button>` : "");
};
export const watchList = () => { const undated = G.watch.filter((r) => r.by >= "9999" && r.st === "ahead"); return [...watching(S.ww).filter((r) => r.by < "9999" || r.st !== "ahead"), ...undated].map((r) => watchRow(r)).join(""); };

/* what moved outside the group, beside the ranked week */
P.sec = (el, W, H) => {
  const n = Math.max(2, Math.floor(H / (3.5 * rem()))), L = beyond(pool, n);
  el.innerHTML = L.map((x) => `<button class="s2" data-w="${wid({...x, b: x.h, who: x.co.join(", ") || x.tk.join(" "), url: x.u, fig: "", rows: [], src: "Daily pulse (AI summary)"})}" style="height:${H / n}px;--c:${x.c}"><span class="tl"><span class="kw">${E(x.kw)}</span><span class="mo m s" style="margin-left:auto">${dm(x.d)}</span></span><span class="l2">${E(clean(x.h))}</span></button>`).join("") || '<p class="m">Nothing on file this week.</p>';
};
/* the board, cleaned: week tinted, year in colour only, one phrase for what is next */
P.brd = (el, W, H) => {
  const fs = rem(),
    hh = 1.7 * fs,
    rh = (H - hh) / O.length,
    {rows: L, ahead: k} = boardRows(),
    mw = q85(O.map((t) => C[t].w)),
    sw_ = (globalThis.innerWidth > 1280 ? 4.4 : 3) * fs; // the column style.css gives it
  el.innerHTML =
    `<div class="b4 bh" style="height:${hh}px"><span>Co.</span><span>1 year</span><span class="r">Year</span><span class="r">Week</span><span class="r">Next</span><span>Event</span><span></span><span class="r">News</span></div>` +
    L.map((t, i) => {
      const c = C[t],
        n = c.nx,
        z = n
          ? null
          : G.stakes
              .filter((s) => s.t === t && s.d >= G.today.slice(0, s.d.length))
              .sort((a, b) => (a.d < b.d ? -1 : 1))[0],
        m = n && n.w.match(/^(PDUFA|FDA|Ph \d(?:\/\d)?) (.+?)(?: study)?$/),
        tag = m ? (/^P[Dh]?DUFA|FDA/.test(m[1]) ? "FDA" : m[1]) : "",
        nm = n ? (m ? m[2] : n.w) : z ? z.a : "none dated";
      return `<button class="b4" data-c="${t}" style="height:${rh}px"><b class="mo">${t}</b><svg width="${sw_}" height="${rh * 0.66}">${spark(
        c.cl.filter((_, j) => j % 4 === 0),
        sw_,
        rh * 0.66,
        (c.y ?? 0) < 0 ? "#B9614C" : "#4F9678",
        1.5,
      )}</svg><span class="mo r ${c.y == null ? "m" : cl(c.y)}">${c.y == null ? "new" : pc(c.y, 0)}</span><span class="wk" style="background:${heat2(c.w, mw)}">${pc(c.w)}</span><span class="r ${n && n.fda ? "fda" : "m"}">${n ? E(n.d) : z ? my(z.d) : ""}</span><span class="el ${n ? "" : "m"}">${E(nm)}</span><span class="tg ${tag === "FDA" ? "fda" : "m"}">${tag}</span><span class="r mo ${c.nw ? "" : "m"}">${c.nw || ""}</span></button>${i === k - 1 ? `<i class="bx" style="top:${hh + k * rh}px"></i>` : ""}`;
    }).join("");
};
/* the note's type grows or shrinks until it fills the box */
P.read = (el, W, H) => {
  const d = lastRead(),
    t = d ? G.reads[d] : "",
    fs = rem();
  if (!t) { el.innerHTML = '<p class="m">No morning read on file yet.</p>'; return; }
  el.innerHTML = '<p class="read"></p>';
  const p = el.firstChild;
  p.textContent = t;
  const LH = 1.42,
    fit = (s, l) => {
      p.style.fontSize = s + "px";
      p.style.lineHeight = l;
      return p.getBoundingClientRect().height <= H;
    };
  let lo = Math.max(9.5, 0.88 * fs),
    hi = 2.1 * fs;
  if (!fit(lo, 1.34)) {
    const ws = t.split(/(?<=[.!?]) /);
    while (ws.length > 1 && p.offsetHeight > H - 1.5 * fs) {
      ws.pop();
      p.textContent = ws.join(" ");
    }
    let a = lo,
      z = lo * 1.3;
    for (let k = 0; k < 8; k++) {
      const c = (a + z) / 2;
      p.style.fontSize = c + "px";
      p.offsetHeight <= H - 1.5 * fs ? (a = c) : (z = c);
    }
    p.style.fontSize = a + "px";
    el.insertAdjacentHTML("beforeend", '<button class="lk" data-read="1">Read the rest</button>');
    return;
  }
  for (let k = 0; k < 12; k++) {
    const c = (lo + hi) / 2;
    fit(c, LH) ? (lo = c) : (hi = c);
  }
  const s = Math.floor(lo * 20) / 20;
  fit(s, LH);
  const n = Math.round(p.getBoundingClientRect().height / (s * (fit(s, LH) ? LH : 1.34)));
  if (!fit(s, LH)) fit(s, 1.34);
  else fit(s, Math.min(1.7, Math.floor((H / n / s) * 200) / 200)) || fit(s, LH);
};
P.cashs = (el, W, H) => {
  const a = O.filter((t) => C[t].rw)
      .map((t) => [t, C[t].rw])
      .sort((p, q) => (p[1].m ?? 999) - (q[1].m ?? 999)),
    cols = H / a.length < 1.12 * rem() ? 2 : 1,
    per = Math.ceil(a.length / cols),
    rh = Math.min(H / per, 2.1 * rem()),
    cw = (W - (cols - 1) * 14) / cols,
    x0 = 3.3 * rem(),
    w = cw - x0 - 3.6 * rem();
  el.innerHTML = `<svg width="${W}" height="${H}">${a
    .map(([t, r], i) => {
      const m = r.m ?? 48,
        X = Math.floor(i / per) * (cw + 14),
        y = (i % per) * rh;
      return `<g class="tile" data-c="${t}"><rect x="${X}" y="${y}" width="${cw}" height="${rh}" fill="transparent"/><text x="${X}" y="${y + rh / 2 + 4}" style="fill:var(--text);font-weight:600">${t}</text><rect x="${X + x0}" y="${y + rh * 0.24}" width="${(w * Math.min(48, m)) / 48}" height="${rh * 0.52}" rx="1" fill="${m < 12 ? "#C4553B" : m < 24 ? "#B58F4E" : "#3F8068"}"/><text x="${X + x0 + (w * Math.min(48, m)) / 48 + 5}" y="${y + rh / 2 + 4}">${r.m == null ? "none" : r.m >= 48 ? "48m+" : Math.round(r.m) + "m"}</text></g>`;
    })
    .join("")}</svg>`;
};
/* the year's FDA approvals on one line, names above and below, never overlapping */
let cv = null;
P.fda = (el, W, H) => {
  const yr = G.today.slice(0, 4),
    x = (d) => ((+new Date(d) - +new Date(yr + "-01-01")) / (365 * 864e5)) * (W - 8) + 4,
    fs = Math.max(9.5, rem() * 0.88),
    y = H * 0.46;
  cv ||= document.createElement("canvas").getContext("2d");
  cv.font = `400 ${fs}px Archivo`;
  const end = [-99, -99],
    seen = new Set(),
    A = G.approvals.slice().sort((a, b) => (a.d < b.d ? -1 : 1));
  let o =
    `<line x1="0" x2="${W}" y1="${y}" y2="${y}" stroke="#2E4249"/>` +
    MO.map(
      (m, i) =>
        `<line x1="${x(`${yr}-${String(i + 1).padStart(2, "0")}-01`)}" x2="${x(`${yr}-${String(i + 1).padStart(2, "0")}-01`)}" y1="${H - fs * 1.05}" y2="${H}" stroke="#2E4249"/><text x="${x(`${yr}-${String(i + 1).padStart(2, "0")}-01`) + 4}" y="${H - 2}">${m}</text>`,
    ).join("") +
    `<line x1="${x(G.today)}" x2="${x(G.today)}" y1="0" y2="${H}" stroke="#E8EDEA" stroke-dasharray="2 2"/>`;
  A.forEach((a) => {
    const X = x(a.d),
      nm = tc(a.l)
        .replace(/ \(.*/, "")
        .split(" / ")[0],
      w = cv.measureText(nm + " " + a.t).width + 2,
      b = a.k === "BLA";
    o += `<g data-c="${a.t}" data-tt="${E(a.l)}, ${a.t}, approved ${dm(a.d)}${b ? ", a biologic" : a.k === "ANDA" ? ", a generic" : ", a small molecule"}" class="tile">${b ? `<rect x="${X - 3.4}" y="${y - 3.4}" width="6.8" height="6.8" transform="rotate(45 ${X} ${y})" fill="#4FB3BF"/>` : `<circle cx="${X}" cy="${y}" r="4" fill="${a.k === "ANDA" ? "none" : "#5B9BE6"}" stroke="${a.k === "ANDA" ? "#8D9EA5" : "none"}"/>`}</g>`;
    for (const s of [0, 1]) {
      const l = Math.min(Math.max(X - w / 2, 0), W - w);
      if (l > end[s] + 6 && a.k !== "ANDA" && !seen.has(nm + a.t)) {
        seen.add(nm + a.t);
        end[s] = l + w;
        o += `<text x="${l}" y="${s ? y + fs + 5 : y - 8}" style="font:400 ${fs}px Archivo;fill:var(--text)" pointer-events="none">${E(nm)} <tspan style="fill:var(--muted)">${a.t}</tspan></text>`;
        break;
      }
    }
  });
  el.innerHTML = `<svg width="${W}" height="${H}">${o}</svg>`;
};
export const cells = () => {
  const s = O.slice().sort((a, b) => (C[b].up ?? -9) - (C[a].up ?? -9));
  let z = 0;
  return s
    .map((t, i) => {
      const c = C[t],
        u = c.up,
        g = u != null && u < 0 && !z && i;
      if (g) z = 1;
      return `${g ? '<span class="z" title="value = price"></span>' : ""}<button data-c="${t}" style="background:${u == null ? "var(--panel)" : !rated(c) ? "#18262B" : mix("#111B1F", u > 0 ? "#4C9A7A" : "#C4553B", 0.16 + 0.5 * Math.min(1, Math.abs(u) / 0.6))};${u == null ? "color:var(--muted)" : ""}">${t}<span>${u == null ? (c.state === "not_computed" ? "…" : "no value") : u <= -1 ? "below 0" : pc(u, Math.abs(u) >= 0.995 ? 0 : 1)}</span></button>`;
    })
    .join("");
};
