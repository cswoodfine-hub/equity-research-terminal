// One company's panels. Each draws into `el` from the company's payload `d`, keeps its own
// settings in `o`, and shows everything it has when `full`.
import {
  $,
  $$,
  E,
  rem,
  num,
  cost,
  pct,
  usd,
  big,
  tn,
  day,
  mon,
  months,
  firm,
  T,
  lin,
  ticks,
  svg,
  line,
  rect,
  text,
  path,
  dot,
  tip,
  none,
  sw,
} from "./kit.js";
const K = {
  approval: ["#62B08F", "A", "Approval"],
  refused: ["#E07C65", "X", "Refused"],
  readout: ["#A89DE0", "R", "Readout"],
  deal: ["#D9B26B", "D", "Deal"],
  results: ["#8FA3AA", "Q", "Results"],
  loe: ["#C98A4B", "P", "Loss of exclusivity"],
};
const chip = (s) => `<span class="chip ${s === "FDA" ? "fda" : /^Ph/.test(s) ? "pipe" : "x"}">${E(s)}</span>`;
const SEC = { XLV: "Health sector (XLV)", XBI: "Biotech sector (XBI)" };
const fit = (h, rh, n) => Math.max(1, Math.min(n, Math.floor(h / rh)));
const roomy = (h, rh, n, m = 1.45) => (n * rh < h ? Math.min(rh * m, h / n) : rh);
const about = (e) => {
  if (e.what && e.what !== e.name) return e.what;
  const t = (e.title || "")
    .replace(/^Phase [\d/]+, /, "")
    .replace(/^(A |An )?(Phase \w+ )?(Study|Trial) (of|to|in) /i, "");
  return t === e.name ? "" : t;
};
const gb = (x) => (x >= 1e9 ? +(x / 1e9).toFixed(2) + "bn" : big(x));
const cur = (d) => (d.cur === "USD" ? "$" : d.cur + " ");

/* ---------------- price ---------------- */
const SP = { "5m": 0, "1M": 22, "3M": 64, "6M": 127, "1Y": 253, "5Y": 1300 };
function bars(d, s) {
  if (s === "5m") return d.five.map((b) => ({ d: b[0], o: b[1], h: b[2], l: b[3], c: b[4], v: b[5] }));
  const x = d.daily
    .slice(-SP[s])
    .map((b) => ({ d: b[0], o: b[1], h: b[2], l: b[3], c: b[4], v: b[5], s: b[6] }));
  if (s !== "1Y" && s !== "5Y") return x;
  const key = (b) => (s === "5Y" ? b.d.slice(0, 7) : Math.floor((T(b.d) + 3) / 7)),
    o = [];
  for (const b of x) {
    const k = key(b),
      l = o.at(-1);
    if (l && l.k === k) {
      l.h = Math.max(l.h, b.h);
      l.l = Math.min(l.l, b.l);
      l.c = b.c;
      l.v += b.v;
      l.d = b.d;
      l.s = b.s;
    } else o.push({ ...b, k, d0: b.d });
  }
  return o;
}
/** Our 12-month target is green above the price and red below it, as on every page. */
export const aimInk = (value, now) => (value < now ? "#E07C65" : "#62B08F");
const LAY = [
  ["events", "Events", "#8FA3AA"],
  ["avg", "Average", "#5B9BE6"],
  ["sector", "Sector", "#8D9EA5"],
  ["ours", "Novatalis", ""],
  ["street", "Analysts", "#B9C5C6"],
  ["cone", "Options", "#A89DE0"],
];
export function price(el, d, o, full) {
  if (!d.daily.length) {
    el.innerHTML = none("No price on file.");
    return;
  }
  o.span ??= "6M";
  if (o.span === "5m" && !d.five.length) o.span = "6M";
  o.on ??= ["events"];
  const R = rem(),
    W = el.clientWidth,
    Hall = el.clientHeight,
    small = W < 30 * R || Hall < 17 * R;
  const b = bars(d, o.span),
    last = d.daily.at(-1),
    prev = d.daily.at(-2),
    on = (k) => o.on.includes(k),
    intr = o.span === "5m";
  const w = Object.fromEntries(d.wins.map((x) => [x[0], x]));
  const dayB = d.daily.length > 1 && last[6] && prev[6] ? last[6] / prev[6] - 1 : null;
  el.innerHTML = `<div class="pt"><span class="px">${cost(last[4])}</span><span class="mo ${tn(last[4] / prev[4] - 1)}">${pct(last[4] / prev[4] - 1)}<br><span class="s ${/^Live/.test(d.status) ? "up" : "m"}">${/^Live/.test(d.status) ? E(d.status.replace(",", "")) : day(last[0])}</span></span><div class="g">${(W < 27 * R ? d.wins.filter((x) => x[0] === "3 months" || x[0] === "1 year") : d.wins).map((x) => `<div><b class="${tn(x[1])}">${pct(x[1])}</b><span data-tip="${E(SEC[d.bm] || d.bm)} moved ${pct(x[2])} over the same time, price only">${E(x[0])}</span></div>`).join("")}</div></div>
 <div class="pt"><div class="chips">${LAY.filter((q) => W > 34 * R || !["avg", "cone"].includes(q[0]))
   .map(
     ([k, l, c]) =>
       `<button data-lay="${k}" style="--c:${c || (d.ours == null ? "var(--muted)" : aimInk(d.ours, last[4]))}" aria-pressed="${on(k)}" ${(intr && k !== "avg") || (k === "cone" && !d.next.some((e) => e.optAll)) ? "disabled" : ""}><i></i>${l}</button>`,
   )
   .join(
     "",
   )}</div>${W > 40 * R ? `<span class="s m mo" data-leg style="margin-left:auto"></span>` : ""}</div><div data-chart style="position:absolute;left:0;right:0;bottom:0"></div>`;
  const pts = $$(".pt", el).reduce((a, x) => a + x.offsetHeight, 0) + 4,
    H = Hall - pts,
    box = $("[data-chart]", el);
  box.style.height = H + "px";
  if (H < 40) return;
  const fut = !intr && (on("ours") || on("street") || on("cone")),
    pad = 0.85 * R,
    rgt = 4.3 * R,
    ev = on("events") && !intr ? 1.55 * R : 0,
    ax = 1.4 * R,
    vol = small ? 0.12 * H : 0.15 * H;
  const x1 = W - rgt,
    xn = fut ? x1 - Math.min(0.24 * W, 17 * R) : x1,
    y0 = 0.5 * R,
    y1 = H - ax - ev - vol - 4,
    vy = H - ax - ev;
  const X = lin(0, b.length - 1, pad + 4, xn - 6),
    bw = Math.max(1, Math.min(11, ((xn - pad) / b.length) * 0.68));
  let lo = Math.min(...b.map((q) => q.l)),
    hi = Math.max(...b.map((q) => q.h));
  const lp = last[4],
    now = T(last[0]),
    FX = lin(0, 365, xn - 6, x1 - 4);
  let held = b[0].s;
  const sec =
    on("sector") && !intr && held
      ? b.map((q) => {
          held = q.s || held;
          return (held / b[0].s) * b[0].c;
        })
      : null;
  if (sec) {
    lo = Math.min(lo, ...sec);
    hi = Math.max(hi, ...sec);
  }
  const full50 = d.daily.map((q) => q[4]),
    ma = on("avg")
      ? b.map((q, i) => {
          if (intr) {
            const a = b.slice(Math.max(0, i - 19), i + 1);
            return a.reduce((s, z) => s + z.c, 0) / a.length;
          }
          const j = d.daily.findIndex((z) => z[0] === q.d);
          return j < 49 ? null : full50.slice(j - 49, j + 1).reduce((a, z) => a + z, 0) / 50;
        })
      : null;
  const cone = on("cone")
    ? Object.values(
        d.next.filter((e) => e.optAll && T(e.optX) - now < 370).reduce((a, e) => ((a[e.optX] = e), a), {}),
      ).sort((a, z) => (a.optX < z.optX ? -1 : 1))
    : [];
  if (on("ours") && d.ours) {
    lo = Math.min(lo, d.ours);
    hi = Math.max(hi, d.ours);
  }
  if (on("street") && d.street?.v) {
    lo = Math.min(lo, d.street.lo, d.street.v);
    hi = Math.max(hi, d.street.hi, d.street.v);
  }
  cone.forEach((e) => {
    lo = Math.min(lo, lp * (1 - e.optAll));
    hi = Math.max(hi, lp * (1 + e.optAll));
  });
  const g = (hi - lo) * 0.05;
  lo -= g;
  hi += g;
  const Y = lin(lo, hi, y1, y0),
    mv = Math.max(...b.map((q) => q.v || 0)) || 1,
    V = (v) => (v / mv) * vol;
  let s = "";
  const tk = [];
  for (const t of ticks(lo, hi, Math.max(2, y1 / (3.4 * R)))) {
    tk.push(t);
    s += line(pad, Y(t), x1, Y(t), "var(--rule)", 1, 'opacity=".75"');
  }
  if (fut)
    s +=
      line(xn + 1, y0, xn + 1, vy, "var(--rule2)", 1, 'stroke-dasharray="2 3"') +
      text(xn + 8, vy - 6, "12 months ahead", "start", "u");
  let lm = "",
    lx = -99;
  b.forEach((q, i) => {
    const k = intr ? q.d.slice(11, 13) : o.span === "5Y" ? q.d.slice(0, 4) : q.d.slice(0, 7);
    if (k !== lm) {
      const x = X(i),
        l = intr
          ? +k + ":00"
          : o.span === "5Y"
            ? k
            : o.span === "1M" && i === 0
              ? ""
              : mon(q.d) + (q.d.slice(5, 7) === "01" ? " " + q.d.slice(2, 4) : "");
      if (lm && x - lx > 3.2 * R && (!intr || q.d.slice(14) === "00")) {
        s +=
          (o.span === "1M" ? "" : text(x, H - ev - 0.35 * R, l, "middle", "u")) +
          line(x, y0, x, vy, "var(--rule)", 1, 'opacity=".45"');
        lx = x;
      }
      lm = k;
    }
  });
  if (o.span === "1M") {
    [4, 9, 14, 19].forEach(
      (i) => b[i] && (s += text(X(i), H - ev - 0.35 * R, day(b[i].d), "middle", "u hl")),
    );
  }
  b.forEach((q, i) => {
    const c = q.c >= q.o ? "#4C9A7A" : "#C4553B",
      x = X(i);
    s +=
      rect(x - bw / 2, vy - V(q.v || 0), bw, V(q.v || 0), c, 'opacity=".33"') +
      line(x, Y(q.h), x, Y(q.l), c, 1) +
      rect(x - bw / 2, Y(Math.max(q.o, q.c)), bw, Math.max(1, Math.abs(Y(q.o) - Y(q.c))), c);
  });
  const tags = [];
  if (ma) s += path(ma.map((v, i) => v && [X(i), Y(v)]).filter(Boolean), "#5B9BE6", 1.5);
  if (sec) {
    s += path(
      sec.map((v, i) => [X(i), Y(v)]),
      "#8D9EA5",
      1.4,
      'stroke-dasharray="1 0"',
    );
    tags.push([Y(sec.at(-1)), d.bm, "var(--soft)"]);
  }
  if (cone.length) {
    const u = [[xn - 6, Y(lp)], ...cone.map((e) => [FX(T(e.optX) - now), Y(lp * (1 + e.optAll))])],
      l = [[xn - 6, Y(lp)], ...cone.map((e) => [FX(T(e.optX) - now), Y(lp * (1 - e.optAll))])];
    s +=
      `<path d="M${[...u, ...l.reverse()].map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L")}Z" fill="#A89DE0" opacity=".16"/>` +
      u
        .slice(1)
        .map((p, i) => {
          const e = cone[i];
          return line(
            p[0],
            p[1],
            p[0],
            Y(lp * (1 - e.optAll)),
            "#A89DE0",
            6,
            `opacity=".32" data-tip="Options price ${pct(e.optAll, 0, false)} either way by ${day(e.optX, 1)}, everything due by then included. Quoted ${day(e.optQ)}."`,
          );
        })
        .join("");
  }
  if (on("street") && d.street?.v) {
    const x = x1 - 4;
    s +=
      path(
        [
          [xn - 6, Y(lp)],
          [x, Y(d.street.v)],
        ],
        "#B9C5C6",
        1.5,
        'stroke-dasharray="5 4"',
      ) +
      line(
        x,
        Y(d.street.lo),
        x,
        Y(d.street.hi),
        "#B9C5C6",
        5,
        `opacity=".35" data-tip="Analysts, lowest ${cost(d.street.lo)} to highest ${cost(d.street.hi)}, ${day(d.street.as, 1)}"`,
      ) +
      dot(x, Y(d.street.v), 3, "#B9C5C6") +
      text(x - 9, Y(d.street.v) - 7, "Analysts", "end", "t hl");
    tags.push([Y(d.street.v), cost(d.street.v, true), "#B9C5C6"]);
  }
  if (on("ours") && d.ours) {
    const x = x1 - 4,
      c = aimInk(d.ours, lp);
    s +=
      path(
        [
          [xn - 6, Y(lp)],
          [x, Y(d.ours)],
        ],
        c,
        1.8,
        'stroke-dasharray="5 4"',
      ) +
      dot(x, Y(d.ours), 3.4, c) +
      text(x - 9, Y(d.ours) + 1.35 * R, "Novatalis", "end", "t hl");
    tags.push([Y(d.ours), cost(d.ours, true), c]);
  }
  s += line(pad, Y(lp), x1, Y(lp), "var(--soft)", 1, 'stroke-dasharray="2 3" opacity=".7"');
  tags.push([Y(lp), cost(lp, lp >= 1000), lp >= prev[4] ? "#4C9A7A" : "#C4553B", 1]);
  tags.sort((a, z) => a[0] - z[0]);
  for (let i = 1; i < tags.length; i++)
    if (tags[i][0] - tags[i - 1][0] < 1.35 * R) tags[i][0] = tags[i - 1][0] + 1.35 * R;
  tk.forEach((t) => {
    if (tags.every((q) => Math.abs(q[0] - Y(t)) > 1.25 * R))
      s += text(x1 + 6, Y(t) + 4, num(t, t < 1 ? 2 : t < 20 ? 1 : 0));
  });
  tags.forEach(([y, t, c, f]) => {
    s += f
      ? rect(x1 + 2, y - 0.68 * R, rgt - 6, 1.36 * R, c, 'rx="2"') +
        text(x1 + 6, y + 0.32 * R, t, "start", "", `style="fill:#fff;font-weight:600"`)
      : text(x1 + 6, y + 0.32 * R, t, "start", "", `style="fill:${c};font-weight:600"`);
  });
  if (ev) {
    const y = H - ev / 2,
      sp = o.span,
      from = b[0].d0 || b[0].d,
      xs = (e) => {
        let i = b.findIndex((q) => q.d >= e.d);
        return i < 0 ? b.length - 1 : i;
      };
    s += line(pad, H - ev, x1, H - ev);
    const gr = [];
    d.events
      .filter((e) => e.d >= from && e.d <= last[0])
      .forEach((e) => {
        const x = X(xs(e)),
          l = gr.at(-1);
        if (l && x - l.x < 1.25 * R) l.e.push(e);
        else gr.push({ x, e: [e] });
      });
    gr.forEach((q) => {
      const rk = ["refused", "approval", "readout", "deal", "loe", "results"],
        m = [...q.e].sort((a, z) => rk.indexOf(a.k) - rk.indexOf(z.k))[0],
        c = K[m.k] || K.results,
        r = 0.56 * R;
      s += `<${m.u ? `a href="${E(m.u)}" target="_blank" rel="noopener"` : "g"} data-tip="${E(q.e.map((e) => day(e.d, 1) + ": " + (e.t || e.l)).join("  |  "))}">${line(q.x, vy, q.x, H - ev, c[0], 1, 'opacity=".5"')}<rect x="${q.x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}" rx="3" fill="${c[0]}"/>${text(q.x, y + 0.33 * R, q.e.length > 1 ? q.e.length : c[1], "middle", "", `style="fill:#0C1417;font-weight:600;font-size:${Math.max(9, 0.8 * R)}px"`)}</${m.u ? "a" : "g"}>`;
    });
  }
  s += `<g data-x opacity="0">${line(0, y0, 0, vy, "var(--muted)", 1)}</g>`;
  box.innerHTML = svg(W, H, s);
  const leg = $("[data-leg]", el),
    bar0 = intr
      ? "5 minute bars, " + day(b[0].d)
      : o.span === "1Y"
        ? "One candle a week"
        : o.span === "5Y"
          ? "One candle a month"
          : "One candle a day";
  if (leg) leg.textContent = bar0;
  const xg = $("[data-x]", box);
  box.onpointermove = (e) => {
    const r = box.getBoundingClientRect(),
      i = Math.max(0, Math.min(b.length - 1, Math.round(X.inv(e.clientX - r.left)))),
      q = b[i];
    if (e.target.closest("[data-tip]") || e.clientX - r.left > xn) {
      xg.setAttribute("opacity", 0);
      return;
    }
    xg.setAttribute("opacity", 0.8);
    xg.setAttribute("transform", `translate(${X(i)},0)`);
    const pv = b[i - 1]?.c;
    tip(
      `<b>${intr ? q.d.slice(11) : day(q.d, 1)}</b> <span class="${tn(pv ? q.c / pv - 1 : 0)} mo">${pv ? pct(q.c / pv - 1) : ""}</span><div class="g2"><span>Open</span><span>${cost(q.o)}</span><span>High</span><span>${cost(q.h)}</span><span>Low</span><span>${cost(q.l)}</span><span>Close</span><span>${cost(q.c)}</span><span>Volume</span><span>${big(q.v || 0)}</span></div>`,
      e.clientX,
      e.clientY,
    );
  };
  box.onpointerleave = () => {
    tip();
    xg.setAttribute("opacity", 0);
  };
  $$("[data-lay]", el).forEach(
    (q) =>
      (q.onclick = () => {
        const k = q.dataset.lay;
        o.on = on(k) ? o.on.filter((z) => z !== k) : [...o.on, k];
        price(el, d, o, full);
        el.dispatchEvent(new Event("keep", { bubbles: true }));
      }),
  );
}
export const priceEnd = (o, d) =>
  sw(
    "span",
    Object.keys(SP).filter((k) => k !== "5m" || d.five?.length),
    o.span || "6M",
  );

/* ---------------- fundamentals ---------------- */
export function fundamentals(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    f = d.report.filed,
    col = W > 34 * R ? 4 : W > 24 * R ? 3 : 2;
  const SH = [
    [/Guidance, (FY\d+) revenue/, "$1 guidance"],
    [/Free cash flow FY20(\d\d)/, "Free cash flow, FY$1"],
    [/Revenue at LOE, 5 years/, "At LOE, 5 years"],
    [/Price over street EPS/, "Price to street EPS"],
  ];
  const tile = (x) => {
    let v = (x.d || (/LOE/.test(x.k) ? "of sales" : ""))
        .replace("net income", "profit")
        .replace(/^(profit.*) on a year/, "$1"),
      t = x.tone;
    const lab = SH.reduce((a, q) => a.replace(...q), x.k);
    if (x.k === "Net margin" && f?.net_income < 0) {
      t = "down";
      v = `net loss ${big(-f.net_income)}${f.net_income_growth == null ? "" : f.net_income_growth > 0 ? ", wider" : ", narrower"}`;
    }
    return `<div data-tip="${E([x.k, x.v, v, x.n].filter(Boolean).join(", "))}"><span>${E(lab)}</span><b class="${x.v === "no free data" ? "m" : ""}" ${x.v === "no free data" ? 'style="font:400 var(--sm)/1.35rem var(--ui)"' : ""}>${E(x.v.replace(/^-/, "−"))}</b><span class="${t || ""}">${E((v || x.n || "").replace(/(^| )-(?=\d)/g, "$1−"))}</span></div>`;
  };
  const mini = (t, s) =>
    `<div style="grid-column:span ${s}"><span>${t}</span><div data-m="${t.startsWith("EPS") ? "eps" : "rev"}"></div></div>`;
  const g = d.fund
    .map(([n, x], i) => {
      let c = x.map(tile),
        fr = col - (c.length % col);
      if (fr === col) fr = 0;
      if (col === 4 && i === 1 && fr) c.push(mini("EPS, last four", fr));
      if (col === 4 && i === d.fund.length - 1 && fr)
        c.push(mini(f?.net_income < 0 || !f?.revenue ? "Net result by quarter" : "Sales by quarter", fr));
      return `<div class="cap" ${i ? 'style="border-top:1px solid var(--rule);margin-top:.22rem;padding-top:.08rem"' : ""}>${E(n)}</div><div class="figs" style="grid-template-columns:repeat(${col},minmax(0,1fr))">${c.join("")}</div>`;
    })
    .join("");
  el.classList.toggle("scroll", false);
  el.innerHTML = `<div>${g}</div>`;
  $$("[data-m]", el).forEach((m) => {
    const w = m.clientWidth,
      h = 2.3 * R;
    if (m.dataset.m === "eps") {
      const x = (d.report.history || []).slice().reverse(),
        v = x.flatMap((q) => [q.eps, q.consensus_eps]).filter((q) => q != null);
      if (!v.length) return (m.innerHTML = none());
      const Y = lin(Math.min(...v), Math.max(...v), h - 4, 4),
        X = lin(0, Math.max(1, x.length - 1), 6, w - 6);
      m.innerHTML = svg(
        w,
        h,
        x
          .map(
            (q, i) =>
              `<g data-tip="Quarter to ${mon(q.quarter_end)} ${q.quarter_end.slice(0, 4)}: EPS ${num(q.eps)}, street ${num(q.consensus_eps)}, ${q.result}">${rect(X(i) - 6, 0, 12, h, "transparent")}${line(X(i), Y(q.eps), X(i), Y(q.consensus_eps), "var(--rule2)", 2)}${dot(X(i), Y(q.consensus_eps), 3, "none", 'stroke="var(--muted)" stroke-width="1.3"')}${dot(X(i), Y(q.eps), 3.2, q.result === "miss" ? "#E07C65" : q.result === "beat" ? "#62B08F" : "#B9C5C6")}</g>`,
          )
          .join(""),
      );
    } else {
      const k = f?.net_income < 0 || !f?.revenue ? 2 : 1,
        x = d.quarters.filter((q) => q[k] != null);
      if (!x.length) return (m.innerHTML = none());
      const mx = Math.max(...x.map((q) => Math.abs(q[k]))) || 1,
        n = x.length,
        g = w / n;
      m.innerHTML = svg(
        w,
        h,
        x
          .map(
            (q, i) =>
              `<g data-tip="${q[0]}: ${big(q[k])}">${rect(i * g, 0, g, h, "transparent")}${rect(i * g + 1, h - 2 - (Math.abs(q[k]) / mx) * (h - 6), Math.min(g - 3, 18), (Math.abs(q[k]) / mx) * (h - 6), q[k] < 0 ? "#C4553B" : "#4C9A7A", i === n - 1 ? "" : 'opacity=".6"')}</g>`,
          )
          .join(""),
      );
    }
  });
  if (el.firstChild.offsetHeight > H + 2) {
    el.classList.add("tight");
    if (el.firstChild.offsetHeight > H + 2) el.classList.add("scroll");
  }
}

/* ---------------- news ---------------- */
export function news(el, d, o, full) {
  o.who ??= "Company";
  const R = rem(),
    mv = {};
  d.daily.forEach((b, i) => i && (mv[b[0]] = b[4] / d.daily[i - 1][4] - 1));
  const x = d.news.filter((n) => o.who === "All" || n.from !== "FDA");
  el.classList.toggle("scroll", !!full);
  if (!x.length) {
    el.innerHTML = none("Nothing on file from the company or the press.");
    return;
  }
  const row = (n) => {
    const aft = n.date === d.report?.report?.reported_on && d.report.day,
      m = aft ? d.report.day.move : mv[n.date],
      c =
        { good: "#62B08F", bad: "#E07C65" }[n.tone] ||
        { Deal: "#D9B26B", Results: "#8FA3AA", Filing: "#8FA3AA" }[n.kind] ||
        "#A89DE0";
    return `<a class="st" ${n.url ? `href="${E(n.url)}" target="_blank" rel="noopener"` : ""}><span class="meta"><b style="--k:${c}">${E(n.kind)}</b><span>${day(n.date)}</span><span class="el">${n.from === "Pulse" ? "Daily pulse (AI summary)" : E(n.from)}</span>${m == null ? "" : `<span class="mv ${tn(m)}" data-tip="The share on ${day(aft ? d.report.day.session : n.date)}, close to close">${pct(m)}</span>`}</span><span class="l2">${E(n.title)}</span></a>`;
  };
  el.innerHTML = x.map(row).join("");
  if (!full)
    while (
      el.lastChild &&
      el.children.length > 1 &&
      el.lastChild.offsetTop + el.lastChild.offsetHeight > el.clientHeight + 2
    )
      el.lastChild.remove();
}
export const newsEnd = (o) => sw("who", ["Company", ["All", "And sector"]], o.who || "Company");

/* ---------------- next events ---------------- */
export function next(el, d, o, full) {
  const R = rem(),
    x = d.next,
    W = el.clientWidth;
  let rh = 1.85 * R;
  el.classList.toggle("scroll", !!full);
  if (!x.length) {
    el.innerHTML = none("No dated event on file.");
    return;
  }
  const wide = W > 30 * R,
    cols = `5.7rem 2.6rem minmax(0,1fr) ${wide ? "4.3rem " : ""}3.2rem`,
    n = full ? x.length : fit(el.clientHeight - 1.4 * R, rh, x.length);
  if (!full) rh = roomy(el.clientHeight - 1.45 * R, rh, n, 1.25);
  el.innerHTML =
    `<div class="row hd" style="grid-template-columns:${cols};line-height:1.4rem"><span>Expected</span><span></span><span></span>${wide ? '<span class="r">Success</span>' : ""}<span class="r" data-tip="What the options market prices either way for the event, beyond the share's ordinary days">Options</span></div>` +
    x
      .slice(0, n)
      .map(
        (e) =>
          `<div class="row" style="grid-template-columns:${cols};height:${rh}px" data-tip="${E(e.title)}${e.optQ ? `. Options quoted ${day(e.optQ)}, to the ${day(e.optX, 1)} expiry.` : ""}"><span class="m">${E(e.when)}</span>${chip(e.stage)}<span class="el"><b>${E(e.name)}</b> <span class="m">${E(about(e))}</span></span>${wide ? `<span class="r mo">${e.odds || '<span class="m">·</span>'}</span>` : ""}<span class="r mo">${e.opt == null ? '<span class="m">·</span>' : e.opt < 0.005 ? '<span class="m">nil</span>' : "±" + pct(e.opt, 0, false)}</span></div>`,
      )
      .join("");
}

/* ---------------- how it trades ---------------- */
export function trades(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    l = d.daily.at(-1),
    c = l[4],
    r = d.daily.slice(-253),
    m = r.slice(1).map((b, i) => b[4] / r[i][4] - 1),
    lo = d.range.lo,
    hi = d.range.hi,
    t = m.at(-1);
  const fg = [
    ["Volume", big(l[5]), pct(l[5] / d.av, 0, false) + " of usual"],
    ["Traded a day", usd(d.dv), "average"],
    ["Typical day", "±" + pct(d.typ, 1, false), "median"],
    ["Volatility", pct(d.vol21, 0, false), pct(d.vol1y, 0, false) + " a year"],
    ["Beta", num(d.beta, 1), "to its market"],
  ];
  el.innerHTML = `<div class="figs" style="grid-template-columns:repeat(5,minmax(0,1fr));gap:0 .6rem">${fg.map((x) => `<div data-tip="${E(x.join(", "))}"><span>${x[0]}</span><b>${x[1]}</b><span>${x[2]}</span></div>`).join("")}</div><div data-c></div>`;
  const h = H - el.firstChild.offsetHeight - 4,
    box = $("[data-c]", el);
  if (h < 30) return;
  let s = "";
  const rx = lin(lo[1], hi[1], 0, W),
    yr = 1.55 * R;
  s +=
    rect(0, yr, W, 5, "var(--rule2)", 'rx="2.5"') +
    rect(rx(l[3]), yr, Math.max(3, rx(l[2]) - rx(l[3])), 5, "#8D9EA5") +
    rect(rx(c) - 1.5, yr - 5, 3, 15, "#E8EDEA") +
    text(0, yr - 0.5 * R, `${cost(lo[1], true)} low, ${day(lo[0])}`, "start", "u") +
    text(W, yr - 0.5 * R, `high, ${day(hi[0])} ${cost(hi[1], true)}`, "end", "u");
  const top = yr + 2.5 * R,
    bh = h - top - 1.3 * R;
  if (bh > 1.4 * R) {
    const q = Math.max(0.02, [...m.map(Math.abs)].sort((a, b) => a - b)[Math.floor(m.length * 0.97)]),
      nb = 31,
      bin = (v) => Math.max(0, Math.min(nb - 1, Math.floor(((v + q) / (2 * q)) * nb))),
      ct = Array(nb).fill(0);
    m.forEach((v) => ct[bin(v)]++);
    const mx = Math.max(...ct),
      g = W / nb,
      tb = bin(t);
    ct.forEach((n, i) => {
      const mid = ((i + 0.5) / nb) * 2 * q - q,
        hh = (n / mx) * bh;
      s += `<g data-tip="${n} of the last ${m.length} days ${i === 0 ? "fell more than " + pct(q * (1 - 2 / nb), 1, false) : i === nb - 1 ? "rose more than " + pct(q * (1 - 2 / nb), 1, false) : "moved about " + pct(mid)}">${rect(i * g, top, g, bh, "transparent")}${rect(i * g + 0.7, top + bh - hh, g - 1.4, hh, i === tb ? "#E8EDEA" : mid < 0 ? "#C4553B" : "#4C9A7A", i === tb ? "" : 'opacity=".62"')}</g>`;
    });
    const tx = Math.max(4 * R, Math.min(W - 4 * R, (tb + 0.5) * g));
    s +=
      line(0, top + bh + 0.5, W, top + bh + 0.5, "var(--rule2)") +
      text(0, h - 0.15 * R, "−" + pct(q, 0, false), "start") +
      text(W, h - 0.15 * R, "+" + pct(q, 0, false), "end") +
      text(W / 2, h - 0.15 * R, "Every day of the last year", "middle", "u") +
      line((tb + 0.5) * g, top - 0.35 * R, (tb + 0.5) * g, top + bh - (ct[tb] / mx) * bh, "#E8EDEA", 1) +
      text(tx, top - 0.6 * R, `${pct(t)} on ${day(l[0])}`, "middle", "t");
  }
  box.innerHTML = svg(W, h, s);
}

/* ---------------- owners ---------------- */
export function owners(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    h = d.hold,
    cw = W > 32 * R;
  el.classList.toggle("scroll", !!full);
  if (!h) {
    el.innerHTML = none();
    return;
  }
  const c = h.ch,
    seg = [
      ["New", c.new, "#62B08F"],
      ["Added", c.added, "#4C9A7A"],
      ["Unchanged", c.unchanged, "#5C6E75"],
      ["Cut", c.cut, "#C4553B"],
      ["Sold out", c.sold_out, "#E07C65"],
    ],
    tot = seg.reduce((a, x) => a + (x[1] || 0), 0),
    buy = d.ins.tx.filter((x) => x[1] === "P"),
    sell = d.ins.tx.filter((x) => x[1] === "S"),
    sum = (a) => a.reduce((s, x) => s + (x[3] || 0), 0);
  const insT =
    buy.length || sell.length
      ? `${buy.length ? `bought ${usd(sum(buy))}` : "no purchases"}, ${sell.length ? `sold ${usd(sum(sell))}` : "no sales"}`
      : "no purchases or sales";
  const nm = (s) =>
    s
      .toLowerCase()
      .replace(/\b(inc|llc|l\.l\.c|corp|ltd|lp|gp)\b\.?|\/.*$/g, "")
      .replace(/[,.\s]+$/, "")
      .replace(/ ,/g, "")
      .replace(/\b[a-z]/g, (q) => q.toUpperCase())
      .replace(/Fmr/, "FMR")
      .replace(/Pnc/, "PNC")
      .replace(/Jpmorgan/, "JPMorgan")
      .replace(/Blackrock/, "BlackRock")
      .trim();
  const now = (t) => (t[4] != null && t[3] != null ? t[4] + t[3] : null),
    by = (t) => t[1] ?? now(t),
    mxh = Math.max(...h.top.map((t) => by(t) || 0));
  const top = h.top.map(
    (t) =>
      `<div class="row" style="grid-template-columns:minmax(0,1fr) ${cw ? "7rem " : ""}3.2rem 4rem;height:1.5rem"><span class="el">${E(nm(t[0]))}</span>${cw ? `<span>${`<i style="display:block;height:.42rem;border-radius:2px;background:#5C6E75;width:${((by(t) || 0) / mxh) * 100}%"></i>`}</span>` : ""}<span class="r mo">${t[1] != null ? pct(t[1], 1, false) : now(t) ? big(now(t)) : ""}</span><span class="r mo ${t[2] === "added" || t[2] === "new" ? "up" : t[2] === "cut" ? "down" : "m"}">${t[2] === "new" ? "new" : t[3] && t[4] ? pct(t[3] / t[4], Math.abs(t[3] / t[4]) < 0.1 ? 1 : 0) : t[2] === "unchanged" ? "same" : ""}</span></div>`,
  );
  el.innerHTML = `<div class="cap">${h.n.toLocaleString("en-GB")} fund managers held it on ${day(h.period, 1)}</div><div class="bar" style="margin:.1rem 0 .15rem">${seg.map((x) => `<i style="flex:${x[1] || 0};background:${x[2]}" data-tip="${x[0]}: ${x[1]} managers"></i>`).join("")}</div><div class="s m" style="display:flex;gap:.8rem;overflow:hidden" class="n">${seg
    .filter((x) => x[1])
    .map(
      (x) =>
        `<span class="n"><b class="mo" style="color:${x[2] === "#5C6E75" ? "var(--soft)" : x[2]}">${x[1].toLocaleString("en-GB")}</b> ${x[0].toLowerCase()}</span>`,
    )
    .join("")}</div>
 <div style="display:grid;grid-template-columns:7.2rem minmax(0,1fr);gap:0 .6rem;margin:.25rem 0;line-height:1.45rem"><span class="m">Insiders</span><span class="el" data-tip="Open market buys and sells on Form 4 since ${day(d.ins.from, 1)}. ${d.ins.other || 0} awards, exercises and tax items are left out.">${insT}, since ${day(d.ins.from, 1)}</span><span class="m">Options held</span><span class="el mo">${h.call.s ? big(h.call.s) : "no"} calls, ${h.put.s ? big(h.put.s) : "no"} puts</span><span class="m">Short interest</span><span class="m">no free data</span></div><div data-l></div>`;
  const L = $("[data-l]", el),
    left = H - L.offsetTop,
    tx =
      full && d.ins.tx.length
        ? `<div class="cap" style="margin-top:.6rem">Insiders' open market dealing</div>` +
          d.ins.tx
            .map(
              (x) =>
                `<a class="row" href="${E(x[7] || "")}" target="_blank" rel="noopener" style="grid-template-columns:6rem 3rem minmax(0,1fr) 5rem;height:1.6rem"><span class="m">${day(x[0], 1)}</span><span class="${x[1] === "P" ? "up" : "down"}">${x[1] === "P" ? "Bought" : "Sold"}</span><span class="el">${E(x[4])} <span class="m">${E(x[5])}${x[6] ? ", planned sale" : ""}</span></span><span class="r mo">${usd(x[3])}</span></a>`,
            )
            .join("")
        : "";
  L.innerHTML = top.slice(0, full ? 99 : Math.max(0, Math.floor(left / (1.5 * R)))).join("") + tx;
}

/* ---------------- what each event could do ---------------- */
export function impact(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    mv = d.moves.phases || {};
  let x = d.next.filter((e) => full || e.up != null || e.opt != null || e.stage === "FDA");
  if (x.length < 5) x = d.next;
  if (!x.length) x = d.next;
  el.classList.toggle("scroll", !!full);
  const rk = d.risk,
    head = rk
      ? `<div style="display:flex;gap:.8rem;align-items:baseline;white-space:nowrap;margin-bottom:.15rem"><span class="chip ${rk.level === "high" ? "dn" : rk.level === "medium" ? "fda" : ""}">${rk.level === "low" ? "Low" : rk.level === "high" ? "High" : "Medium"} risk</span><span class="el m s">${E([...(rk.reasons || []).filter((r) => !/^volatility/.test(r)), `volatility ${pct(rk.volatility, 0, false)} a year`, rk.cash_generating ? "makes cash" : rk.runway_months ? `${Math.round(rk.runway_months)} months of cash` : ""].filter(Boolean).join(", "))}</span></div>`
      : "";
  const phase = (e) => (/3/.test(e.phase) ? "3" : /2/.test(e.phase) ? "2" : null);
  let rh = 2.75 * R;
  const cols = `6rem minmax(9rem,1fr) 6.6rem 5.4rem minmax(11rem,1.5fr) 7.4rem`,
    hd = 2.7 * R,
    n = full ? x.length : fit(H - hd - (head ? 1.7 * R : 0), rh, x.length),
    sh = x.slice(0, n);
  if (!full) rh = roomy(H - hd - (head ? 1.7 * R : 0), rh, n, 1.6);
  const ext = Math.max(
      0.05,
      ...sh.flatMap((e) => {
        const m = mv[phase(e)];
        return [e.opt || 0, ...(m ? [...m.works, ...m.fails].map(Math.abs) : [])];
      }),
    ),
    cap = Math.min(ext, 1) * 1.04;
  el.innerHTML =
    head +
    `<div class="row hd" style="grid-template-columns:${cols};line-height:1.2rem;height:${hd}px"><span>Expected</span><span>Event</span><span data-tip="Our odds that it works">Odds it works</span><span data-tip="Either way, beyond the share's ordinary days">Options price</span><span data-ax></span><span class="r" data-tip="Change in our value a share, in ${E(d.cur)}">Our value, if it<br>works / fails</span></div>` +
    sh
      .map(
        (e, i) =>
          `<div class="row" style="grid-template-columns:${cols};height:${rh}px"><span class="m">${E(e.when)}</span><span style="line-height:1.22rem" data-tip="${E(e.title)}"><span class="el" style="display:block"><b>${E(e.name)}</b> ${chip(e.stage)}</span><span class="el m s" style="display:block">${E(about(e))}</span></span><span>${e.p == null ? '<span class="m s">not on file</span>' : `<span class="bar"><i style="flex:${e.p};background:#4C9A7A"></i><i style="flex:${1 - e.p};background:#7c3e31"></i></span><span class="mo s">${e.odds}</span>`}</span><span class="mo">${e.opt == null ? '<span class="m s" style="font-family:var(--ui)">no free data</span>' : e.opt < 0.005 ? '<span class="m s" style="font-family:var(--ui)" data-tip="The options price no more than the share moves on ordinary days">nothing extra</span>' : "±" + pct(e.opt, 0, false)}</span><span data-g="${i}"></span><span class="r mo" style="line-height:1.22rem">${e.up == null ? '<span class="m s" style="font-family:var(--ui)">not modelled</span>' : `<span class="${tn(e.up)}">${e.up > 0 ? "+" : ""}${num(e.up)}</span><br><span class="${tn(e.down)}">${e.down > 0 ? "+" : ""}${num(e.down)}</span>`}</span></div>`,
      )
      .join("");
  const gw = $("[data-g]", el)?.clientWidth || 200,
    G = lin(-cap, cap, 2, gw - 2),
    cl = (v) => Math.max(-cap, Math.min(cap, v));
  $("[data-ax]", el).innerHTML = svg(
    gw,
    hd,
    text(gw / 2, 1.05 * R, "The share, on past results like it", "middle", "u") +
      ticks(-cap, cap, 4)
        .map((k) => text(Math.max(1.4 * R, Math.min(gw - 1.4 * R, G(k))), 2.3 * R, pct(k, 0), "middle"))
        .join(""),
  );
  $$("[data-g]", el).forEach((q) => {
    const e = sh[+q.dataset.g],
      m = mv[phase(e)];
    let s = line(G(0), 0, G(0), rh, "var(--rule2)");
    if (e.opt >= 0.005)
      s += rect(
        G(cl(-e.opt)),
        3,
        G(cl(e.opt)) - G(cl(-e.opt)),
        rh - 6,
        "#A89DE0",
        `opacity=".17" data-tip="Options price ${pct(e.opt, 0, false)} either way"`,
      );
    if (m) {
      [
        ["works", m.works, "#62B08F", 0.33],
        ["fails", m.fails, "#E07C65", 0.67],
      ].forEach(([k, v, c, f]) => {
        const y = rh * f;
        s += `<g data-tip="If it ${k}: eight in ten past results at companies of this size moved the share ${E(m[k + "Text"])}, middle ${pct(v[1])}">${rect(G(cl(v[0])), y - 4, G(cl(v[2])) - G(cl(v[0])), 8, c, 'opacity=".5" rx="2"')}${rect(G(cl(v[1])) - 1.5, y - 6, 3, 12, "#E8EDEA")}</g>`;
      });
    } else
      s += text(
        gw / 2,
        rh / 2 + 4,
        e.stage === "FDA" ? "no range for FDA decisions" : "no range for this phase",
        "middle",
        "u",
      );
    q.innerHTML = svg(gw, rh, s);
  });
}

/* ---------------- past results like these ---------------- */
export function like(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    x = [...(d.moves.like || [])];
  el.classList.toggle("scroll", !!full);
  if (!x.length) {
    el.innerHTML = none("No past result at a company of this size on file.");
    return;
  }
  const won = x.filter((q) => q.won),
    fr = x.filter((q) => !q.won),
    med = (a) => {
      const s = a.map((q) => q.move).sort((m, n) => m - n);
      return s.length ? s[s.length >> 1] : null;
    },
    rh = full ? 1.62 * R : roomy(H - 1.6 * R, 1.62 * R, x.length, 1.6),
    n = full ? x.length : fit(H - 1.6 * R, rh, x.length),
    sh = x.slice(0, n),
    mx = Math.max(...sh.map((q) => Math.abs(q.move)), 0.01);
  el.innerHTML =
    `<div class="cap" style="font-weight:400"><span class="up">Worked</span> and <span class="down">failed</span>, and what the share did that day</div>` +
    sh
      .map(
        (q) =>
          `<a class="row" href="${E(q.url || "")}" target="_blank" rel="noopener" style="grid-template-columns:3.6rem 2.6rem 6.2rem minmax(0,1fr) 4.3rem;height:${rh}px"><b class="mo">${E(q.name)}</b>${chip(q.phase)}<span class="m s">${E(q.when)}</span><span style="position:relative;height:.7rem"><i style="position:absolute;left:50%;top:-.3rem;bottom:-.3rem;width:1px;background:var(--rule2)"></i><i style="position:absolute;top:0;bottom:0;border-radius:2px;background:${q.won ? "#4C9A7A" : "#C4553B"};${q.move >= 0 ? "left:50%" : "right:50%"};width:${(Math.abs(q.move) / mx) * 50}%"></i></span><span class="r mo ${tn(q.move)}">${pct(q.move)}</span></a>`,
      )
      .join("");
}

/* ---------------- options by day read ---------------- */
const LC = ["#A89DE0", "#5B9BE6", "#D9B26B", "#62B08F", "#EC8A72"];
export function options(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    by = {};
  (d.paths || []).forEach((p) => {
    const k = p.x;
    if (!by[k] || p.r.length > by[k].r.length) by[k] = { ...p, all: (by[k]?.all || []).concat(p.n) };
    else by[k].all.push(p.n);
  });
  const x = Object.values(by)
    .filter((p) => p.r.length > 1 && T(d.daily.at(-1)[0]) - T(p.r.at(-1)[0]) < 14)
    .sort((a, b) => (a.x < b.x ? -1 : 1))
    .slice(0, 5);
  if (!x.length) {
    el.innerHTML = none(
      `No options price on file for ${d.t}'s events yet. The daily record began on 1 December 2026.`,
    );
    return;
  }
  if (x.every((p) => p.r.every((q) => q[1] < 0.005))) {
    el.innerHTML = none(
      `Every read since 1 Dec 2026 prices nothing beyond ${d.t}'s ordinary days, for each of its dated events.`,
    );
    return;
  }
  const a = x.flatMap((p) => p.r),
    t0 = Math.min(...a.map((r) => T(r[0]))),
    t1 = Math.max(...a.map((r) => T(r[0]))),
    hi = Math.max(...a.map((r) => r[1])) * 1.06,
    lo = Math.min(...a.map((r) => r[1])) * 0.8,
    X = lin(t0, t1, 2.8 * R, W - 8.2 * R),
    Y = lin(lo, hi, H - 1.5 * R, 0.5 * R);
  let s = "";
  ticks(lo, hi, Math.max(2, H / (3.2 * R))).forEach(
    (v) =>
      (s +=
        line(2.8 * R, Y(v), W - 8.2 * R, Y(v)) +
        text(2.4 * R, Y(v) + 4, "±" + Math.round(v * 100) + "%", "end")),
  );
  const dd = [...new Set(a.map((r) => r[0]))].sort();
  [dd[0], dd[dd.length >> 1], dd.at(-1)].forEach(
    (q, i) => (s += text(X(T(q)), H - 0.35 * R, day(q), i ? (i === 2 ? "end" : "middle") : "start", "u")),
  );
  const lb = x.map((p, i) => ({ p, i, y: Y(p.r.at(-1)[1]) })).sort((m, n) => m.y - n.y);
  for (let i = 1; i < lb.length; i++) if (lb[i].y - lb[i - 1].y < 1.3 * R) lb[i].y = lb[i - 1].y + 1.3 * R;
  for (let i = lb.length - 1, m = H - 1.6 * R; i >= 0; i--, m -= 1.3 * R) lb[i].y = Math.min(lb[i].y, m);
  x.forEach((p, i) => {
    const pt = p.r.map((r) => [X(T(r[0])), Y(r[1])]);
    s +=
      path(pt, LC[i], 1.8) +
      dot(...pt.at(-1), 2.6, LC[i]) +
      path(
        pt,
        "transparent",
        12,
        `data-tip="By the ${day(p.x, 1)} expiry: ${E(p.all.slice(0, 2).join("; "))}${p.all.length > 2 ? ` and ${p.all.length - 2} more` : ""}. ${pct(p.r[0][1], 0, false)} on ${day(p.r[0][0])}, ${pct(p.r.at(-1)[1], 0, false)} on ${day(p.r.at(-1)[0])}."`,
      );
  });
  lb.forEach(
    ({ p, i, y }) =>
      (s += text(
        W - 7.9 * R,
        y + 4,
        `±${Math.round(p.r.at(-1)[1] * 100)}% by ${mon(p.x)} ${p.x.slice(2, 4)}`,
        "start",
        "",
        `style="fill:${LC[i]}"`,
      )),
  );
  el.innerHTML = svg(W, H, s);
}

/* ---------------- risk and cash ---------------- */
export function cash(el, d) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    r = d.runway;
  if (!r || !r.burn_annual || r.burn_annual >= 0 || !r.runway_months) {
    const f = Object.fromEntries(
      (d.fund.find((g) => /balance/.test(g[0])) || [0, []])[1].map((x) => [x.k, x]),
    );
    el.innerHTML = `<p>${E(firm(d.name))} makes cash, so there is no runway to count down.</p><div class="figs" style="grid-template-columns:repeat(${W > 30 * R ? 4 : 2},minmax(0,1fr));margin-top:.4rem">${Object.values(
      f,
    )
      .map(
        (x) =>
          `<div><span>${E(x.k.replace("Revenue at LOE, 5 years", "At LOE, 5 years").replace("Free cash flow FY20", "Free cash flow, FY"))}</span><b>${E(x.v.replace(/^-/, "−"))}</b><span>${E(x.d || (/LOE/.test(x.k) ? "of sales" : x.n))}</span></div>`,
      )
      .join("")}</div>`;
    return;
  }
  const m = r.runway_months,
    span = Math.max(24, Math.ceil(m / 12 + 0.4) * 12),
    t0 = d.daily.at(-1)?.[0] || r.cash_as_of,
    now = T(t0),
    axis = (i) => (i ? mon(months(t0, i)) + " " + months(t0, i).slice(0, 4) : "Now"),
    X = lin(0, span, 0, W),
    y = 4.6 * R,
    er = r.expected_raise;
  let s =
    rect(0, y, W, 0.8 * R, "var(--rule2)", 'rx="3"') +
    rect(0, y, X(Math.min(m, span)), 0.8 * R, m < 12 ? "#C4553B" : m < 24 ? "#B9893F" : "#4C9A7A", 'rx="3"');
  for (let i = 0; i <= span; i += 12)
    s += text(
      Math.max(0, Math.min(W, X(i))),
      y + 2.1 * R,
      axis(i),
      i === 0 ? "start" : i === span ? "end" : "middle",
      "u",
    );
  const ev = d.next.filter((e) => (T(e.date) - now) / 30.44 < span);
  let lx = -99;
  ev.forEach((e) => {
    const x = X((T(e.date) - now) / 30.44);
    s += `<g data-tip="${E(e.when + ": " + e.name + ", " + e.stage + " " + e.what)}">${line(x, y - 0.8 * R, x, y + 0.8 * R, "#E8EDEA", 1.2)}${dot(x, y - 1 * R, 4, e.stage === "FDA" ? "#D9B26B" : "#A89DE0")}</g>`;
    if (x - lx > 8 * R) {
      s += text(Math.max(0, Math.min(x, W - 7 * R)), y - 1.75 * R, e.name, "start", "t");
      lx = x;
    }
  });
  el.innerHTML = `<div class="figs" style="grid-template-columns:repeat(4,minmax(0,1fr))"><div><span>Cash and investments</span><b>${usd(r.available)}</b><span>at ${day(r.cash_as_of, 1)}</span></div><div><span>Spent in a year</span><b>${usd(-r.burn_annual)}</b><span>to ${day(r.cash_as_of, 1)}</span></div><div><span>Lasts</span><b>${Math.round(m)} months</b><span>to ${E(day(r.cash_out.slice(0, 7) + "-15", 1).slice(3))}</span></div><div data-tip="Share of ${er?.n} comparable companies that raised money within a year"><span>Raise within a year</span><b>${er ? pct(er.p_raise_12m, 0, false) : "·"}</b><span>${er ? `${pct(er.extra_shares_12m, 1, false)} more shares` : "no free data"}</span></div></div><div data-c></div>`;
  const h = H - el.firstChild.offsetHeight - 2,
    C = $("[data-c]", el);
  if (h > 11 * R) {
    const c0 = r.available,
      Y = lin(0, c0 * 1.05, h - 1.8 * R, 3.4 * R),
      XX = lin(0, span, 3.6 * R, W - 1.2 * R),
      e = Math.min(m, span),
      at = (q) => c0 * (1 - q / m);
    let g = "";
    ticks(0, c0, 3).forEach(
      (v) =>
        (g +=
          line(3.6 * R, Y(v), W - 1.2 * R, Y(v), v ? "var(--rule)" : "var(--rule2)") +
          text(3.2 * R, Y(v) + 4, v ? big(v) : "0", "end")),
    );
    for (let i = 0; i <= span; i += 12)
      g += text(XX(i), h - 0.4 * R, axis(i), i === span ? "end" : i ? "middle" : "start", "u");
    g +=
      `<path d="M${XX(0)} ${Y(0)}L${XX(0)} ${Y(c0)}L${XX(e)} ${Y(at(e))}L${XX(e)} ${Y(0)}Z" fill="#4C9A7A" opacity=".22"/>` +
      path(
        [
          [XX(0), Y(c0)],
          [XX(e), Y(at(e))],
        ],
        "#62B08F",
        2,
      ) +
      text(XX(e) + (e < span / 3 ? 6 : -4), Y(0) - 0.6 * R, "runs out " + day(r.cash_out.slice(0, 7)), e < span / 3 ? "start" : "end", "t");
    let row = 0;
    const sm = ev.reduce((a, q) => {
      const z = a.find((w) => w.date === q.date && w.name === q.name);
      z ? ((z.x2 = (z.x2 || 1) + 1), (z.what += " and " + q.what)) : a.push({ ...q });
      return a;
    }, []);
    sm.forEach((q) => {
      const k = (T(q.date) - now) / 30.44,
        x = XX(k),
        l = q.name + (q.stage === "FDA" ? " (FDA)" : q.x2 ? `, ${q.x2} trials` : "");
      row = (row + 1) % 2;
      const y = (row ? 1.1 : 2.5) * R;
      g += `<g data-tip="${E(q.when + ": " + q.name + ", " + q.stage + " " + q.what)}">${line(x, y + 0.3 * R, x, Y(0), q.stage === "FDA" ? "#D9B26B" : "#A89DE0", 1, 'opacity=".7"')}${dot(x, Y(Math.max(0, at(k))), 3.6, q.stage === "FDA" ? "#D9B26B" : "#A89DE0")}${text(x, y, l, x > W * 0.72 ? "end" : x < 9 * R ? "start" : "middle", "t hl")}</g>`;
    });
    C.innerHTML = svg(W, h, g);
  } else if (h > 4 * R) C.innerHTML = svg(W, Math.min(7.6 * R, h), s);
}

/* ---------------- latest results ---------------- */
export function results(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    r = d.report;
  el.classList.toggle("scroll", !!full);
  if (!r?.report) {
    el.innerHTML = none("No results on file.");
    return;
  }
  const f = r.filed || {},
    st = r.street,
    q = `quarter to ${mon(r.report.quarter_end)} ${r.report.quarter_end.slice(0, 4)}`,
    g = (r.guidance || []).find((x) => x.value != null),
    dr = (r.drivers || []).filter((x) => x.value),
    mx = Math.max(...dr.map((x) => Math.max(x.value, x.prior || 0)), 1);
  const t = [
    [
      "EPS",
      st?.eps == null ? "no free data" : num(st.eps),
      st?.consensus_eps == null ? "" : `street ${num(st.consensus_eps)}`,
      st?.result === "miss" ? "down" : st?.result === "beat" ? "up" : "",
    ],
    [
      `Sales, ${f.label || ""}`,
      f.revenue == null ? "·" : big(f.revenue),
      f.revenue_growth == null ? "" : pct(f.revenue_growth) + " on a year",
      tn(f.revenue_growth),
    ],
    [
      `Net result, ${f.label || ""}`,
      f.net_income == null ? "no free data" : big(f.net_income),
      f.net_margin == null ? "" : pct(f.net_margin, 1, false) + " margin",
      "",
    ],
    [
      "Share that day",
      pct(r.day?.move),
      pct(r.day?.benchmark_move) + " " + (r.day?.benchmark || ""),
      tn(r.day?.move),
    ],
  ];
  el.innerHTML = `<div style="display:flex;gap:.9rem;align-items:baseline;white-space:nowrap"><b style="font-size:1.55rem;line-height:1.9rem" class="${r.verdict?.tone === "up" ? "up" : r.verdict?.tone === "down" ? "down" : "flag"}">${E(r.verdict?.word || "Reported")}</b><span class="m el">${day(r.report.reported_on, 1)}, ${q}, ${E(r.day?.timing || "")}</span></div><div class="figs" style="grid-template-columns:repeat(4,minmax(0,1fr));margin:.15rem 0 .3rem">${t.map((x) => `<div><span>${E(x[0])}</span><b ${x[1] === "no free data" ? 'class="m" style="font:400 var(--sm)/1.35rem var(--ui)"' : ""}>${x[1]}</b><span class="${x[3]}">${E(x[2])}</span></div>`).join("")}</div>${g ? `<div data-g></div>` : `<p class="m">${f.revenue ? "No sales guidance on file." : "No sales to guide on yet."}</p>`}${dr.length ? `<div class="cap" style="margin-top:.2rem">What moved sales, against a year ago</div><div data-d></div>` : ""}`;
  if (g) {
    const b = $("[data-g]", el),
      w = b.clientWidth,
      h = 3.6 * R,
      v = [g.low ?? g.value, g.high ?? g.value, g.prior].filter((z) => z != null),
      mn = Math.min(...v),
      xx = Math.max(...v),
      p = (xx - mn) * 0.12 || 1,
      X = lin(mn - p, xx + p, 12 * R, w - 2);
    let s =
      text(0, 1.1 * R, g.label + " guidance", "start", "t") +
      text(
        0,
        2.4 * R,
        g.direction || "",
        "start",
        "u " +
          (g.direction === "raised"
            ? "upf"
            : g.direction === "cut" || g.direction === "lowered"
              ? "dnf"
              : ""),
      ) +
      line(12 * R, 1.2 * R, w, 1.2 * R, "var(--rule2)");
    if (g.prior)
      s +=
        dot(X(g.prior), 1.2 * R, 4, "#0C1417", 'stroke="var(--muted)" stroke-width="1.5"') +
        text(
          X(g.prior),
          2.65 * R,
          gb(g.prior) + " before",
          X(g.prior) > w / 2 + 4 * R ? "end" : "start",
          "",
        ) +
        line(
          X(g.prior) + 5,
          1.2 * R,
          X(g.value),
          1.2 * R,
          g.direction === "raised" ? "#4C9A7A" : "#C4553B",
          2,
        );
    s +=
      rect(
        X(g.low ?? g.value),
        0.85 * R,
        Math.max(5, X(g.high ?? g.value) - X(g.low ?? g.value)),
        0.7 * R,
        g.direction === "raised" ? "#62B08F" : "#B9C5C6",
        'rx="2"',
      ) +
      text(
        X(g.prior) > X(g.value) ? X(g.low ?? g.value) : w - 2,
        2.65 * R,
        gb(g.low ?? g.value) + " to " + gb(g.high ?? g.value),
        X(g.prior) > X(g.value) ? "start" : "end",
        "",
      );
    b.innerHTML = svg(w, h - 0.4 * R, s);
  }
  const D = $("[data-d]", el);
  if (D) {
    const rh = full ? 1.65 * R : roomy(H - D.offsetTop, 1.65 * R, dr.length, 1.7),
      n = full ? dr.length : Math.max(0, Math.floor((H - D.offsetTop + 1) / rh));
    D.innerHTML = dr
      .slice(0, n)
      .map(
        (x) =>
          `<div class="row" style="grid-template-columns:7.5rem minmax(0,1fr) 3.8rem 4.6rem;height:${rh}px"><span class="el">${E(x.name)}</span><span style="position:relative;height:.62rem"><i style="position:absolute;inset:0 auto 0 0;width:${(x.value / mx) * 100}%;background:#4C9A7A;border-radius:2px"></i>${x.prior ? `<i style="position:absolute;top:-.2rem;bottom:-.2rem;left:${(x.prior / mx) * 100}%;width:2px;background:#E8EDEA"></i>` : ""}</span><span class="r mo">${big(x.value)}</span><span class="r mo ${tn(x.change)}">${x.change == null ? '<span class="m">no prior</span>' : pct(x.change, 0)}</span></div>`,
      )
      .join("");
  }
}

/* ---------------- last four results ---------------- */
export function four(el, d) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    x = (d.report?.history || []).slice().reverse();
  if (!x.length) {
    el.innerHTML = none("No results on file.");
    return;
  }
  const g = W / x.length,
    v = x.flatMap((q) => [q.eps, q.consensus_eps]).filter((z) => z != null),
    mv = Math.max(...x.map((q) => Math.abs(q.move || 0)), 0.01),
    t0 = 1.6 * R,
    h1 = Math.max(2.5 * R, (H - 4 * R) * 0.52),
    Y = lin(Math.min(...v), Math.max(...v), t0 + h1 - 0.9 * R, t0 + 1.1 * R),
    up = x.some((q) => q.move > 0),
    dn = x.some((q) => q.move < 0),
    rm = H - 1.4 * R - t0 - h1 - 1.6 * R * (up + dn),
    pu = up
      ? dn
        ? Math.max(...x.map((q) => q.move)) /
          (Math.max(...x.map((q) => q.move)) - Math.min(...x.map((q) => q.move)))
        : 1
      : 0,
    z = t0 + h1 + (up ? 1.5 * R : 0) + rm * pu,
    B = rm * Math.max((pu * mv) / (Math.max(0, ...x.map((q) => q.move)) || 1), 0) || rm;
  let s = "";
  x.forEach((q, i) => {
    const c = (i + 0.5) * g,
      k = q.result === "miss" ? "#E07C65" : q.result === "beat" ? "#62B08F" : "#B9C5C6";
    if (i) s += line(i * g, 0.3 * R, i * g, H - 0.3 * R);
    s +=
      text(c, 1.05 * R, `${mon(q.quarter_end)} ${q.quarter_end.slice(2, 4)}`, "middle", "u") +
      line(c, Y(q.eps), c, Y(q.consensus_eps), k, 3, 'opacity=".5"') +
      dot(c, Y(q.consensus_eps), 4.4, "var(--panel)", 'stroke="var(--muted)" stroke-width="1.6"') +
      dot(c, Y(q.eps), 4.8, k) +
      text(c + 9, Y(q.eps) + 4, num(q.eps), "start", "", `style="fill:${k};font-weight:600"`) +
      (Math.abs(Y(q.eps) - Y(q.consensus_eps)) > R
        ? text(c - 9, Y(q.consensus_eps) + 4, num(q.consensus_eps), "end")
        : "");
    const hh = (Math.max(0, B) * Math.abs(q.move || 0)) / mv;
    s +=
      rect(
        c - 0.9 * R,
        q.move >= 0 ? z - hh : z,
        1.8 * R,
        Math.max(1.5, hh),
        q.move >= 0 ? "#4C9A7A" : "#C4553B",
      ) +
      text(
        c,
        q.move >= 0 ? z - hh - 5 : z + hh + 1.05 * R,
        pct(q.move),
        "middle",
        q.move >= 0 ? "upf" : "dnf",
      );
  });
  s += line(0, z, W, z, "var(--rule2)");
  el.innerHTML =
    svg(W, H - 1.2 * R, s) +
    `<div class="s m n" style="position:absolute;bottom:0;left:0;right:0;overflow:hidden;text-overflow:ellipsis"><b class="up">●</b> EPS, ○ what the street expected; bars, the share that day</div>`;
}

/* ---------------- largest days ---------------- */
export function days(el, d, o, full) {
  const R = rem(),
    x = d.big,
    H = el.clientHeight,
    rh = full ? 1.75 * R : roomy(H - 1.35 * R, 1.75 * R, x.length),
    n = full ? x.length : fit(H - 1.3 * R, rh, x.length),
    mx = Math.max(...x.map((q) => Math.abs(q.m)));
  el.classList.toggle("scroll", !!full);
  el.innerHTML =
    `<div class="row hd" style="grid-template-columns:3.8rem 3.6rem 5rem minmax(0,1fr);line-height:1.3rem"><span></span><span class="r">Share</span><span class="r">${d.bm}</span><span>On file that day</span></div>` +
    x
      .slice(0, n)
      .map((q) => {
        const w = q.why?.[0],
          k = w && K[w.k];
        return `<${w?.u ? `a href="${E(w.u)}" target="_blank" rel="noopener"` : "div"} class="row" style="grid-template-columns:3.8rem 3.6rem 5rem minmax(0,1fr);height:${rh}px;background:linear-gradient(90deg,${q.m > 0 ? "#4C9A7A" : "#C4553B"}${Math.round(
          (Math.abs(q.m) / mx) * 70 + 14,
        )
          .toString(16)
          .padStart(
            2,
            "0",
          )},transparent 9.5rem)"><span style="padding-left:.3rem">${day(q.d)}</span><b class="r mo ${tn(q.m)}">${pct(q.m)}</b><span class="r mo m">${pct(q.s)}</span><span class="el">${w ? `<b class="s" style="color:${k?.[0] || "var(--soft)"}">${k ? k[2] : w.k === "filing" || /^(8|6)-K/.test(w.l) ? "Filing" : "News"}</b> ${E([...new Set(q.why.map((v) => v.l))].slice(0, 2).join("; "))}` : '<span class="m">nothing on file</span>'}</span></${w?.u ? "a" : "div"}>`;
      })
      .join("");
}

/* ---------------- growth and margin ---------------- */
export function trend(el, d, o, full) {
  o.per ??= d.trendQ?.length > 4 ? "Quarters" : "Years";
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    x = (o.per === "Years" ? d.trendA : d.trendQ) || [];
  if (x.length < 2) {
    const q = d.quarters.filter((z) => z[2] != null);
    el.innerHTML =
      q.length && !(d.trendA?.length > 1)
        ? `<p class="m">No product sales, so no growth or margin to draw. Net result by quarter:</p><div data-c></div>`
        : none((o.per === "Years" ? d.trendQ : d.trendA)?.length > 1 ? `Nothing filed by ${o.per === "Years" ? "year" : "quarter"}. Try the other.` : "Too little filed to draw growth or margin.");
    const c = $("[data-c]", el);
    if (c && q.length) {
      const h = Math.min(17 * R, H - c.offsetTop),
        mx = Math.max(...q.map((z) => Math.abs(z[2]))),
        g = W / q.length;
      c.innerHTML = svg(
        W,
        h,
        q
          .map((z, i) => {
            const hh = (Math.abs(z[2]) / mx) * (h - 3.4 * R);
            return (
              rect(i * g + g * 0.2, 1.5 * R, g * 0.6, hh, z[2] < 0 ? "#C4553B" : "#4C9A7A", 'opacity=".8"') +
              text(i * g + g / 2, 1.1 * R, z[0], "middle", "u") +
              text(i * g + g / 2, hh + 2.7 * R, big(z[2]), "middle")
            );
          })
          .join("") + line(0, 1.5 * R, W, 1.5 * R, "var(--rule2)"),
      );
    }
    return;
  }
  const clampv = (v) => (v == null ? null : Math.max(-1, Math.min(1.2, v))),
    a = x.flatMap((q) => [clampv(q.revenue_growth), clampv(q.net_margin)]).filter((v) => v != null),
    lo = Math.min(0, ...a),
    hi = Math.max(...a, 0.05),
    X = lin(0, x.length - 1, 2.8 * R, W - 5.4 * R),
    Y = lin(lo, hi * 1.06, H - 1.5 * R, 0.4 * R);
  let s = "";
  ticks(lo, hi, Math.max(2, H / (3.6 * R))).forEach(
    (v) =>
      (s +=
        line(2.8 * R, Y(v), W - 5.4 * R, Y(v), v === 0 ? "var(--rule2)" : "var(--rule)") +
        text(2.4 * R, Y(v) + 4, pct(v, 0, false), "end")),
  );
  let lx = -99;
  x.forEach((q, i) => {
    const l = q.period_end.slice(0, 4);
    if ((o.per === "Years" || q.period_end.slice(5, 7) === "12") && X(i) - lx > 3.2 * R) {
      s += text(X(i), H - 0.35 * R, l, "middle", "u");
      lx = X(i);
    }
  });
  const g = x
      .map((q, i) => (q.revenue_growth == null ? null : [X(i), Y(clampv(q.revenue_growth))]))
      .filter(Boolean),
    m = x.map((q, i) => (q.net_margin == null ? null : [X(i), Y(clampv(q.net_margin))])).filter(Boolean),
    bw = Math.max(2, (X(1) - X(0)) * 0.55);
  x.forEach((q, i) => {
    const v = clampv(q.revenue_growth);
    if (v != null)
      s += rect(
        X(i) - bw / 2,
        Math.min(Y(0), Y(v)),
        bw,
        Math.abs(Y(v) - Y(0)),
        v >= 0 ? "#4C9A7A" : "#C4553B",
        `opacity="${i === x.length - 1 ? 1 : 0.55}"`,
      );
  });
  s += path(m, "#D9B26B", 1.8);
  if (m.length) s += dot(...m.at(-1), 3, "#D9B26B");
  let ya = g.length ? g.at(-1)[1] : 0,
    yb = m.length ? m.at(-1)[1] : 0;
  if (Math.abs(ya - yb) < 2.3 * R) {
    if (ya < yb) {
      ya -= 1.1 * R;
      yb += 1.1 * R;
    } else {
      ya += 1.1 * R;
      yb -= 1.1 * R;
    }
  }
  const L = x.at(-1);
  s +=
    text(W - 4.9 * R, ya, pct(L.revenue_growth, 0), "start", "upf") +
    text(W - 4.9 * R, ya + 1.05 * R, "sales", "start", "u") +
    (L.net_margin == null
      ? ""
      : text(W - 4.9 * R, yb, pct(L.net_margin, 0, false), "start", "", `style="fill:#D9B26B"`) +
        text(W - 4.9 * R, yb + 1.05 * R, "margin", "start", "u"));
  s += x
    .map((q, i) =>
      rect(
        X(i) - (X(1) - X(0)) / 2,
        0,
        X(1) - X(0),
        H,
        "transparent",
        `data-tip="${q.label}: sales ${q.revenue_growth == null ? "no free data" : pct(q.revenue_growth) + " on a year"}, net margin ${q.net_margin == null ? "no free data" : pct(q.net_margin, 1, false)}"`,
      ),
    )
    .join("");
  el.innerHTML = svg(W, H, s);
}
export const trendEnd = (o, d) =>
  sw("per", ["Quarters", "Years"], o.per || (d.trendQ?.length > 4 ? "Quarters" : "Years"));

/* ---------------- growth read ---------------- */
export function growth(el, d) {
  const R = rem(),
    g = d.grow;
  if (!g) {
    el.innerHTML = none(
      `No growth read for ${d.t}: sales under $100m or none, or no dated event inside twelve weeks with sales growing 10% or more.`,
    );
    return;
  }
  const t = [
    ["Sales, full year", usd(g.revenue), pct(g.revenue_growth) + " on a year", tn(g.revenue_growth)],
    ["Net margin", pct(g.net_margin, 0, false), "full year", ""],
    ["At LOE, 5 years", pct(g.loe_share_5y, 0, false), "of sales", "flag"],
    ["Share, one year", pct(g.ttm_price_change), "price only", tn(g.ttm_price_change)],
  ];
  el.innerHTML = `<div class="figs" style="grid-template-columns:repeat(${el.clientWidth > 28 * R ? 4 : 2},minmax(0,1fr))">${t.map((x) => `<div><span>${x[0]}</span><b>${x[1]}</b><span class="${x[3]}">${x[2]}</span></div>`).join("")}</div>${
    d.loe?.length
      ? `<div class="cap" style="margin-top:.35rem">Next to lose exclusivity</div>${d.loe
          .slice(
            0,
            Math.max(
              0,
              Math.floor((el.clientHeight - (el.clientWidth > 28 * R ? 5.6 : 9.4) * R) / (1.6 * R)),
            ),
          )
          .map(
            (l) =>
              `<div class="row" style="grid-template-columns:3.4rem minmax(0,1fr) 7rem;height:1.6rem"><span class="m" data-tip="${E(l.when)}">${E(String(l.when).slice(-4))}</span><span class="el">${E(l.name)}</span><span class="r mo">${/\d/.test(l.share || "") ? `${E(l.share)} <span class="m s" style="font-family:var(--ui)">of sales</span>` : `<span class="m s" style="font-family:var(--ui)">share not on file</span>`}</span></div>`,
          )
          .join("")}`
      : ""
  }`;
}

/* ---------------- filings ---------------- */
const FC = (f) =>
  /10-K|20-F/.test(f) ? "#62B08F" : /10-Q/.test(f) ? "#5B9BE6" : /8-K|6-K/.test(f) ? "#A89DE0" : "#8D9EA5";
export function filings(el, d, o, full) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    x = d.filings;
  el.classList.toggle("scroll", !!full);
  if (!x.length) {
    el.innerHTML = none("No filings on file.");
    return;
  }
  const to = [d.daily.at(-1)?.[0] || "", x[0][1]].sort().at(-1),
    ms = [];
  for (let i = 11; i >= 0; i--) ms.push(months(to, -i).slice(0, 7));
  const by = ms.map((m) => x.filter((f) => f[1].startsWith(m)).reverse()),
    mx = Math.max(1, ...by.map((b) => b.length)),
    g = W / 12,
    sz = Math.min(0.75 * R, (3.6 * R) / mx),
    h = 4.9 * R;
  let s = line(0, 3.75 * R, W, 3.75 * R, "var(--rule2)");
  by.forEach((b, i) => {
    s += text(i * g + g / 2, 4.75 * R, mon(ms[i] + "-01"), "middle", "u");
    b.forEach(
      (f, j) =>
        (s += rect(
          i * g + g / 2 - g * 0.32,
          3.7 * R - (j + 1) * sz,
          g * 0.64,
          sz - 1.5,
          FC(f[0]),
          `rx="1.5" data-tip="${E(day(f[1], 1) + ", " + f[0] + ": " + f[2])}"`,
        )),
    );
  });
  const n = full ? x.length : fit(H - h - 2, 1.55 * R, x.length);
  el.innerHTML =
    svg(W, h, s) +
    x
      .slice(0, n)
      .map(
        (f) =>
          `<a class="row" href="${E(f[3])}" target="_blank" rel="noopener" style="grid-template-columns:3.6rem 3.4rem minmax(0,1fr);height:1.55rem"><span class="m">${day(f[1])}</span><b class="s" style="color:${FC(f[0])}">${E(f[0])}</b><span class="el">${E(f[2])}</span></a>`,
      )
      .join("");
}

/* ---------------- compare ---------------- */
const PC = ["#E8EDEA", "#5B9BE6", "#D9B26B", "#A89DE0", "#62B08F", "#EC8A72"];
export function peersOf(A, t, S) {
  if (S.peers?.[t]) return S.peers[t];
  const me = A.co[t];
  return Object.entries(A.co)
    .filter(([k, v]) => k !== t && v.e === me.e && v.cap && v.c.filter(Boolean).length > 240)
    .sort((a, b) => Math.abs(Math.log(a[1].cap / me.cap)) - Math.abs(Math.log(b[1].cap / me.cap)))
    .slice(0, 4)
    .map((q) => q[0]);
}
export function compare(el, d, o, full, S, A) {
  o.win ??= "1Y";
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    n = { "1M": 22, "3M": 64, "6M": 127, "1Y": 251 }[o.win],
    bm = A[d.bm.toLowerCase()].slice(-n),
    dd = A.days.slice(-n),
    L = [d.t, ...peersOf(A, d.t, S)].map((t, i) => {
      const c = A.co[t].c.slice(-n),
        b = c.find(Boolean);
      return { t, c: c.map((v) => (v ? v / b - 1 : null)), k: PC[i % 6] };
    }),
    bb = bm.find(Boolean);
  L.push({ t: d.bm, c: bm.map((v) => (v ? v / bb - 1 : null)), k: "#8D9EA5", dash: 1 });
  const a = L.flatMap((q) => q.c).filter((v) => v != null),
    lo = Math.min(...a),
    hi = Math.max(...a),
    X = lin(0, n - 1, 0.2 * R, W - 9.4 * R),
    Y = lin(lo - 0.03 * (hi - lo), hi + 0.03 * (hi - lo), H - 1.5 * R, 0.4 * R);
  let s = "";
  ticks(lo, hi, Math.max(2, H / (3.6 * R))).forEach(
    (v) =>
      (s +=
        line(0, Y(v), W - 9.4 * R, Y(v), Math.abs(v) < 1e-9 ? "var(--rule2)" : "var(--rule)") +
        text(0, Y(v) - 4, pct(v, 0), "start", "hl")),
  );
  let lm = "",
    lx = -99;
  dd.forEach((q, i) => {
    const m = q.slice(0, 7);
    if (m !== lm) {
      if (lm && X(i) - lx > 3.6 * R && X(i) < W - 10 * R) {
        s += text(
          Math.max(1.8 * R, X(i)),
          H - 0.35 * R,
          mon(q) + (q.slice(5, 7) === "01" ? " " + q.slice(2, 4) : ""),
          "middle",
          "u",
        );
        lx = X(i);
      }
      lm = m;
    }
  });
  L.slice()
    .reverse()
    .forEach(
      (q) =>
        (s += path(
          q.c.map((v, i) => (v == null ? null : [X(i), Y(v)])).filter(Boolean),
          q.k,
          q.t === d.t ? 2.4 : 1.4,
          q.dash ? 'stroke-dasharray="4 3"' : "",
        )),
    );
  const lb = L.map((q) => ({ q, v: q.c.filter((v) => v != null).at(-1) }))
    .map((z) => ({ ...z, y: Y(z.v) }))
    .sort((m, p) => m.y - p.y);
  for (let i = 1; i < lb.length; i++) if (lb[i].y - lb[i - 1].y < 1.35 * R) lb[i].y = lb[i - 1].y + 1.35 * R;
  const ov = lb.at(-1).y - (H - 1.6 * R);
  if (ov > 0)
    for (let i = lb.length - 1; i >= 0; i--) {
      const lim = i === lb.length - 1 ? H - 1.6 * R : lb[i + 1].y - 1.35 * R;
      if (lb[i].y > lim) lb[i].y = lim;
    }
  lb.forEach(
    ({ q, v, y }) =>
      (s +=
        text(W - 9 * R, y + 4, q.t, "start", "", `style="fill:${q.k};font-weight:600"`) +
        text(W - 0.2 * R, y + 4, pct(v), "end", "", `style="fill:${q.k}"`)),
  );
  s += `<g data-x opacity="0">${line(0, 0.4 * R, 0, H - 1.5 * R, "var(--muted)")}</g>`;
  el.innerHTML = `<div data-chart>${svg(W, H, s)}</div>`;
  const box = el.firstChild,
    xg = $("[data-x]", box);
  box.onpointermove = (e) => {
    const r = box.getBoundingClientRect(),
      i = Math.round(X.inv(e.clientX - r.left));
    if (i < 0 || i >= n) {
      tip();
      xg.setAttribute("opacity", 0);
      return;
    }
    xg.setAttribute("opacity", 0.8);
    xg.setAttribute("transform", `translate(${X(i)},0)`);
    tip(
      `<b>${day(dd[i], 1)}</b><div class="g2">${L.slice()
        .sort((p, q) => (q.c[i] ?? -9) - (p.c[i] ?? -9))
        .map(
          (q) => `<span style="color:${q.k}">${q.t}</span><span>${q.c[i] == null ? "·" : pct(q.c[i])}</span>`,
        )
        .join("")}</div>`,
      e.clientX,
      e.clientY,
    );
  };
  box.onpointerleave = () => {
    tip();
    xg.setAttribute("opacity", 0);
  };
}
export const compareEnd = (o) => sw("win", ["1M", "3M", "6M", "1Y"], o.win || "1Y");
const COLS = [
  ["d1", "1 day", (v) => pct(v), 1, 0.03],
  ["d5", "1 week", (v) => pct(v), 1, 0.08],
  ["y1", "1 year", (v) => pct(v, 0), 1, 0.6],
  ["cap", "Value", (v) => "$" + big(v * 1e6)],
  ["g", "Sales growth", (v) => pct(v, 0), 1, 0.5],
  ["m", "Net margin", (v) => pct(v, 0, false), 1, 0.4],
  ["loe", "LOE, 5 years", (v) => pct(v, 0, false), -1, 0.5],
  ["vol", "Volatility", (v) => pct(v, 0, false)],
  ["beta", "Beta", (v) => num(v, 1)],
  ["ot", "Analysts", (v) => pct(v, 0), 1, 1],
  ["up", "Novatalis", (v) => (v < -1 ? "below nil" : pct(v, 0)), 1, 1],
];
export function peers(el, d, o, full, S, A) {
  o.sort ??= "cap";
  o.dir ??= -1;
  const R = rem(),
    me = A.co[d.t],
    pk = peersOf(A, d.t, S),
    W = el.clientWidth;
  let c = COLS;
  const x = Object.entries(A.co)
    .filter((q) => q[1].e === me.e)
    .map(([t, v]) => ({
      t,
      ...v,
      m: v.m != null && v.m < -1 ? null : v.m,
      y1: v.c[2] ? v.c.at(-1) / v.c[2] - 1 : null,
      ot: v.tg && v.px ? v.tg / v.px - 1 : null,
    }));
  x.sort((a, b) =>
    o.sort === "t"
      ? a.t.localeCompare(b.t) * -o.dir
      : (b[o.sort] ?? -1e99 * -o.dir * -1) === a[o.sort]
        ? 0
        : a[o.sort] == null
          ? 1
          : b[o.sort] == null
            ? -1
            : (a[o.sort] - b[o.sort]) * o.dir,
  );
  const heat = (v, q) => {
    if (v == null || !q[3]) return "";
    const a = Math.min(1, Math.abs(v) / q[4]) * 0.55,
      g = v * q[3] > 0;
    return `background:rgba(${g ? "76,154,122" : "196,85,59"},${a.toFixed(2)})`;
  };
  el.classList.add("scroll");
  const th = roomy(el.clientHeight - 1.75 * R, 1.68 * R, x.length, 1.35);
  const draw = () => {
    el.innerHTML = `<table><thead><tr><th><button data-s="t">Company</button></th>${c.map((q) => `<th class="${o.sort === q[0] ? "on" : ""}" ${q[0] === "up" ? 'data-tip="Our value in 12 months against the price. Tier 3 companies are not rated."' : q[0] === "ot" ? 'data-tip="Analysts\' average target against the price"' : q[0] === "loe" ? 'data-tip="Share of sales losing exclusivity within five years"' : ""}><button data-s="${q[0]}">${q[1]}${o.sort === q[0] ? (o.dir < 0 ? " ↓" : " ↑") : ""}</button></th>`).join("")}</tr></thead><tbody>${x.map((v) => `<tr class="${v.t === d.t ? "me" : ""}" data-t="${v.t}" style="cursor:pointer"><td style="height:${th}px"><i style="display:inline-block;width:.6rem;height:.6rem;border-radius:3px;margin-right:.5rem;box-shadow:inset 0 0 0 1px var(--rule2);background:${v.t === d.t ? PC[0] : pk.includes(v.t) ? PC[(pk.indexOf(v.t) + 1) % 6] : "none"}"></i><b>${v.t}</b>${W > 60 * R ? ` <span class="m s el" style="font-family:var(--ui);letter-spacing:0;display:inline-block;max-width:9.6rem;vertical-align:middle">${E(firm(v.n))}</span>` : ""}</td>${c.map((q) => `<td>${v[q[0]] == null ? '<span class="m">·</span>' : `<span class="ht" style="${heat(v[q[0]], q)}">${q[2](v[q[0]])}</span>`}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  };
  draw();
  // As many columns as the panel is wide enough for, the least asked of dropped first.
  for (const k of ["beta", "vol", "d5", "m", "loe", "g"]) {
    if (el.scrollWidth <= el.clientWidth) break;
    if (!c.some((q) => q[0] === k)) continue;
    c = c.filter((q) => q[0] !== k);
    draw();
  }
  $$("[data-s]", el).forEach(
    (b) =>
      (b.onclick = (e) => {
        const k = b.dataset.s;
        if (o.sort === k) o.dir = -o.dir;
        else {
          o.sort = k;
          o.dir = -1;
        }
        peers(el, d, o, full, S, A);
      }),
  );
  $$("tr[data-t]", el).forEach(
    (r) =>
      (r.onclick = () => {
        const t = r.dataset.t;
        if (t === d.t) return;
        let p = pk.slice();
        p = p.includes(t) ? p.filter((z) => z !== t) : p.length > 4 ? [...p.slice(1), t] : [...p, t];
        (S.peers ??= {})[d.t] = p;
        const k = el.scrollTop;
        S.redraw();
        requestAnimationFrame(() => (el.scrollTop = k));
      }),
  );
}

/* ---------------- buyouts ---------------- */
const CR = [
  ["area", "Same disease area"],
  ["platform", "Same type of drug"],
  ["bought_there", "Has bought there before"],
  ["needs", "Has sales to replace"],
  ["affordable", "Can afford it"],
  ["late", "Late-stage or marketed"],
];
export function buyouts(el, d, o, full) {
  const R = rem(),
    x = d.lab,
    H = el.clientHeight;
  el.classList.toggle("scroll", !!full);
  if (!x.length) {
    el.innerHTML = none("No fit on file.");
    return;
  }
  const buyer = d.side === "acquirer",
    rh = full ? 1.72 * R : roomy(H - 6.2 * R, 1.72 * R, x.length),
    n = full ? x.length : fit(H - 6.2 * R, rh, x.length),
    cols = `minmax(0,1fr) ${CR.map(() => "1.5rem").join(" ")} ${buyer ? "4rem" : "2.2rem"}`;
  el.innerHTML =
    `<p class="m s">${buyer ? "Smaller companies that fit " + d.t + " best" : "Buyers " + d.t + " would fit best"}, by six yes or no tests. A screen, not a forecast.</p><div class="row hd" style="grid-template-columns:${cols};line-height:1.5rem;gap:.35rem"><span></span>${CR.map((c, i) => `<span class="mo" style="text-align:center" data-tip="${c[1]}">${"ATBNCL"[i]}</span>`).join("")}<span class="r">${buyer ? "Value" : ""}</span></div>` +
    x
      .slice(0, n)
      .map(
        (v) =>
          `<div class="row" style="grid-template-columns:${cols};height:${rh}px;gap:.35rem"><span class="el"><b>${E(firm(v.name))}</b> <span class="m">${E(v.lead || "")}</span></span>${CR.map(
            (c) => {
              const k = v.met[c[0]];
              return `<span style="display:grid;place-items:center" data-tip="${c[1]}: ${k == null ? "no free data" : k ? "yes" : "no"}"><i style="width:.68rem;height:.68rem;border-radius:3px;${k ? "background:#4C9A7A" : k === false ? "background:var(--rule2)" : "box-shadow:inset 0 0 0 1px var(--rule2)"}"></i></span>`;
            },
          ).join("")}<span class="r mo">${buyer ? usd(v.cap) : v.count + "/6"}</span></div>`,
      )
      .join("") +
    `<p class="m s" style="border-top:1px solid var(--rule);padding-top:.3rem;line-height:1.35">${CR.map((c, i) => `<b class="mo">${"ATBNCL"[i]}</b>&nbsp;${c[1].toLowerCase().replace(/ /g, "&nbsp;")}`).join(", ")}. Outline: no free data.</p>`;
}

export const PANELS = {
  price,
  fundamentals,
  news,
  next,
  trades,
  owners,
  impact,
  like,
  options,
  cash,
  results,
  four,
  days,
  trend,
  growth,
  filings,
  compare,
  peers,
  buyouts,
};
