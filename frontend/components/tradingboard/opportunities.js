// Buying and selling opportunities: the funnel, the names that come through it, and one
// company's own steps. The rules are the API's (backend/opportunities.py); this only draws.
import { E, rem, num, pct, tn, day, months, lin, svg, line, rect, text, none } from "./kit.js";
const G = "#4C9A7A",
  RD = "#C4553B";
const LAB = [
  "Companies we cover",
  "Big move in 30 trading days",
  "News on file that day",
  "A value we trust",
  "15% or more off our value",
  "Moved more than the news",
];
const WHY = [
  "Every company in the terminal",
  "Its move against the sector was 2.5 times its normal day, and 3% or more",
  "A release, filing, trial result, approval or trade press story dated that day",
  "Tier 1 or 2 in the model audit, and not resting on brokers’ figures",
  "Below our value after a fall, or above it after a rise, on today’s value and on the value we held before the news",
  "The money lost or gained a share is more than all we carry for the drug in the news, and at least half the move is still there",
];
const verdict = (s) => (s === "buy" ? "Buying opportunity" : "Selling opportunity");
const short = (t) =>
  (t || "")
    .replace(/^(Update: )/, "")
    .replace(/^[^:]{2,60}\([A-Z]{2,5}\)( \/ [^:]*?\([A-Z]{2,5}\))?:?\s*/, "")
    .replace(/^\W+/, "")
    .replace(/^./, (c) => c.toUpperCase());
export function funnel(el, d, o, full, S, A) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    F = A.opp,
    n = F.cnt,
    C = Object.entries(F.co),
    rh = H / n.length,
    at = (k) => C.filter(([, c]) => c.mv?.st >= k),
    w = [1, 0.86, 0.74, 0.64, 0.55, 0.48].map((k) => k * W * 0.96);
  let s = "",
    h = "";
  n.forEach((c, i) => {
    const y = i * rh,
      w0 = w[i],
      w1 = w[i + 1] ?? w0 * 0.92,
      hh = rh - 3,
      op = [0.16, 0.24, 0.34, 0.46, 0.62, 0.85][i];
    s += `<path d="M${(W / 2 - w0 / 2).toFixed(1)} ${y.toFixed(1)}H${(W / 2 + w0 / 2).toFixed(1)}L${(W / 2 + (w0 + (w1 - w0) * 0.9) / 2).toFixed(1)} ${(y + hh).toFixed(1)}H${(W / 2 - (w0 + (w1 - w0) * 0.9) / 2).toFixed(1)}Z" fill="${G}" fill-opacity="${op}" stroke="${S.stage === i ? "#E8EDEA" : "none"}"/>`;
    const dots =
      i < 3
        ? ""
        : at(i)
            .sort((a, b) => b[1].mv.st - a[1].mv.st)
            .map(([t, c]) => `<span class="${c.mv.side === "buy" ? "dnn" : "upp"}">${t}</span>`)
            .join(" ");
    h += `<button class="fr" data-stage="${i}" aria-pressed="${S.stage === i}" style="top:${y}px;height:${hh}px" data-tip="${E(WHY[i])}"><b>${c}</b><span class="fl">${LAB[i]}${i < 3 ? "" : `<small>${dots}</small>`}</span></button>`;
  });
  el.innerHTML = svg(W, H, s, 'style="position:absolute;inset:0"') + h;
}
/** The moves to list, furthest first: those that stopped short, or all that reached the step
    picked on the funnel. */
export const reached = (F, stage) =>
  Object.entries(F.co)
    .filter(([, c]) => c.mv && (stage == null ? c.mv.st >= 2 && c.mv.st < 5 : c.mv.st >= Math.max(1, stage)))
    .sort((a, b) => b[1].mv.st - a[1].mv.st || b[1].trust - a[1].trust || (b[1].mv.d < a[1].mv.d ? -1 : 1));
export function cases(el, d, o, full, S, A) {
  const R = rem(),
    F = A.opp,
    W = el.clientWidth,
    H = el.clientHeight,
    L = Object.entries(F.co)
      .filter(([, c]) => c.c)
      .sort((a, b) => Math.abs(b[1].v / b[1].px - 1) - Math.abs(a[1].v / a[1].px - 1)),
    k = full ? L.length : Math.max(1, Math.min(L.length, Math.floor(H / (8.4 * R)))),
    rh = full ? Math.max(H / k, 12 * R) : H / k,
    cw = Math.min(W * 0.4, Math.max(Math.min(W * 0.3, 19 * R), rh * 1.35)),
    slim = rh < 10.6 * R;
  el.classList.toggle("scroll", !!full);
  el.dataset.left = k < L.length ? 1 : 0;
  if (!L.length) {
    el.innerHTML = none(
      A.opp.complete
        ? "No company passes every step today. The ones that came closest are listed below, with the step each stopped at."
        : "Some values are still being worked out. This fills in by itself.",
    );
    return;
  }
  el.innerHTML = L.slice(0, k)
    .map(([t, c]) => {
      const m = c.mv,
        k = c.c,
        b = m.side === "buy",
        g = c.v / c.px - 1;
      return `<div class="case ${b ? "cb" : "cs"}" style="height:${rh}px;grid-template-columns:${cw}px minmax(0,1fr)"><div class="cl"><div class="vt"><button data-go="${t}" class="ct">${t}</button><span class="vd">${verdict(m.side)}</span></div><div class="figs" style="grid-template-columns:repeat(3,auto);justify-content:space-between;margin-top:.15rem"><div><span>Price</span><b>${num(c.px)}</b></div><div><span>Novatalis</span><b>${num(c.v)}</b></div><div><span>Gap</span><b class="${tn(g)}">${pct(g, 0)}</b></div></div>${chart(c, cw - 2, Math.max(30, rh - 5.1 * R - 8))}</div>
  <div class="cr"><p class="el" data-tip="${E(m.why)}"><b>${E(k.h)}</b> <span class="m s">${day(m.d)}</span></p><p class="cw2"><span class="${b ? "down" : "up"}">${b ? "Lost" : "Gained"} $${num(Math.abs(k.ds))} a share (${pct(m.m)}).</span> ${E(k.wt)}</p><div class="pc"><ul class="yes">${k.pro
    .slice(0, slim ? 2 : 3)
    .map((x) => `<li>${E(x)}</li>`)
    .join("")}</ul><ul class="no">${k.con
    .slice(0, slim ? 2 : 3)
    .map((x) => `<li>${E(x)}</li>`)
    .join("")}</ul></div></div></div>`;
    })
    .join("");
}
function chart(c, w, h) {
  const R = rem(),
    B = c.bars,
    m = c.mv,
    lo = Math.min(...B.map((b) => b[3])),
    hi = Math.max(...B.map((b) => b[2])),
    y = lin(lo, hi, h - 3, 4),
    x = lin(0, B.length - 1, 4, w - 6),
    i = B.findIndex((b) => b[0] === m.d),
    bw = Math.max(1.5, ((w - 10) / B.length) * 0.6);
  let s = "";
  if (i > 0) {
    s +=
      rect(
        x(i) - w / B.length / 2,
        0,
        w - x(i) + w / B.length / 2,
        h,
        m.side === "buy" ? G : RD,
        'fill-opacity=".09"',
      ) +
      line(x(i) - w / B.length / 2, 0, x(i) - w / B.length / 2, h, "#8D9EA5", 1, 'stroke-dasharray="2 3"');
  }
  B.forEach((b, j) => {
    const u = b[4] >= b[1],
      c2 = u ? G : RD;
    s +=
      line(x(j), y(b[2]), x(j), y(b[3]), c2) +
      rect(x(j) - bw / 2, y(Math.max(b[1], b[4])), bw, Math.max(1, Math.abs(y(b[1]) - y(b[4]))), c2);
  });
  return svg(
    w,
    h,
    s,
    `role="img" aria-label="Price over ${B.length} trading days with the news marked" data-tip="${B.length} trading days to ${day(B.at(-1)[0])}, shaded from the news on ${day(m.d)}"`,
  );
}
const pips = (n) =>
  `<span class="pips">${[1, 2, 3, 4, 5].map((i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</span>`;
export function moves(el, d, o, full, S, A) {
  const R = rem(),
    W = el.clientWidth,
    F = A.opp,
    H = el.clientHeight,
    x = reached(F, S.stage);
  const rr = 1.62 * R,
    k = full ? x.length : Math.max(1, Math.floor((H - 1.3 * R) / rr)),
    wide = W > 46 * R,
    gc = wide
      ? "3.4rem 3.2rem 3.6rem minmax(0,1.25fr) 3.6rem 3.4rem minmax(0,1fr)"
      : "3.2rem 3.2rem 3.6rem minmax(0,1fr) 3.4rem";
  el.classList.toggle("scroll", !!full);
  el.innerHTML =
    `<div class="row hd" style="grid-template-columns:${gc}"><span>Date</span><span></span><span class="r">Share</span><span>News that day</span>${wide ? '<span class="r" data-tip="Our value today against the price">Gap</span>' : ""}<span>Steps</span>${wide ? "<span>Where it stops</span>" : ""}</div>` +
    x
      .slice(0, k)
      .map(([t, c]) => {
        const m = c.mv,
          g = c.v != null && c.v > 0 ? c.v / c.px - 1 : null;
        return `<div class="row" style="grid-template-columns:${gc};height:${rr}px"><span class="m s">${day(m.d)}</span><button data-go="${t}" class="mo" style="font-weight:600" data-tip="${E(c.n)}">${t}</button><span class="r mo ${tn(m.m)}">${pct(m.m)}</span>${m.url ? `<a class="el" href="${E(m.url)}" target="_blank" rel="noopener" data-tip="${E(m.why)}">${E(short(m.why))}</a>` : '<span class="m el">nothing on file</span>'}${wide ? `<span class="r mo ${c.trust ? tn(g) : "m"}">${g == null ? "·" : pct(g, 0)}</span>` : ""}${pips(m.st)}${wide ? `<span class="el s m">${E(m.st >= 5 ? verdict(m.side) : m.stop || "")}</span>` : ""}</div>`;
      })
      .join("");
}
export const casesEnd = (o, d, A) =>
  Object.values(A.opp.co).some((c) => c.c && c.tier === 2)
    ? '<span class="m s" data-tip="Tier 2 in the model audit: good enough to rate, not precise">Tier 2 values are indicative</span>'
    : "";
export function waiting(el, d, o, full, S, A) {
  const R = rem(),
    H = el.clientHeight,
    x = A.opp.wait,
    rr = 1.62 * R,
    k = full ? x.length : Math.max(1, Math.floor((H - 2.5 * R) / rr)),
    gc = "3.2rem 3rem 4.6rem 4.6rem 3.2rem minmax(0,1fr)";
  el.innerHTML =
    `<p class="s m el">15% or more off our value already. A fall or rise on news would complete them.</p><div class="row hd" style="grid-template-columns:${gc}"><span></span><span>Side</span><span class="r">Price</span><span class="r">Novatalis</span><span class="r">Gap</span><span>Next event</span></div>` +
    x
      .slice(0, k)
      .map((w) => {
        const n = w.next[0],
          g = w.v / w.px - 1;
        return `<div class="row" style="grid-template-columns:${gc};height:${rr}px"><button data-go="${w.t}" class="mo" style="font-weight:600" data-tip="${E(w.n)}">${w.t}</button><span class="${w.side === "buy" ? "up" : "down"}">${w.side === "buy" ? "Buy" : "Sell"}</span><span class="r mo">${num(w.px)}</span><span class="r mo">${num(w.v)}</span><span class="r mo ${tn(g)}">${pct(g, 0)}</span><span class="el">${n ? `${E(n.a)} <span class="m s">${n.d.slice(0, 10) > months(A.opp.as_of, 12) ? n.d.slice(0, 4) : day(n.d.slice(0, 7))}</span>` : '<span class="m">none dated</span>'}</span></div>`;
      })
      .join("");
}
export function record(el, d, o, full, S, A) {
  const t = (k) => A.record?.rules?.[k],
    fall = t("news_fall"),
    rise = t("news_rise"),
    a = t("priced_news_fall"),
    b = t("priced_news_rise");
  if (!fall?.n || !rise?.n) {
    el.innerHTML = none(A.record ? "Too few past cases to test." : "The record is still being worked out.");
    return;
  }
  const n = (a?.n || 0) + (b?.n || 0);
  const r = (l, q, u) =>
    `<div class="rc"><span class="el">${l}</span><span class="bx" data-tip="${q.n} moves measured from the next close, against the biotech fund (XBI). The line marks other shares bought or sold the same day: ${pct(q.pl, 0, false)}"><i style="width:${q.on * 100}%"></i><em style="left:${q.pl * 100}%"></em></span><b class="mo">${pct(q.on, 0, false)}</b></div>`;
  el.innerHTML = `<p class="s m">How often the trade was right a month later, since ${A.record.since.slice(0, 4)}. The mark is any other share on the same day.</p>${r(`Bought the fall, ${fall.n} times`, fall)}${r(`Sold the rise, ${rise.n} times`, rise)}<p style="margin-top:.35rem;line-height:1.35">${fall.passes || rise.passes ? "A move on news has paid by itself on this test." : "A move on news has not paid by itself."} The value check is what these names rest on, and that has ${n < 30 ? `only ${n} past cases to go on, too few to judge` : `${n} past cases to go on`}.</p>`;
}
/* one company's own steps */
export function check(el, d, o, full, S, A) {
  const R = rem(),
    W = el.clientWidth,
    H = el.clientHeight,
    c = A.opp.co[d.t];
  if (!c) {
    el.innerHTML = none("This company is not in the funnel.");
    return;
  }
  const m = c.mv,
    st = m ? m.st : 0,
    win = st >= 5,
    g = c.v / c.px - 1,
    t = c.trust && c.v > 0,
    below = c.v * 0.85,
    above = c.v * 1.15;
  const side = m ? m.side : g > 0 ? "buy" : "sell",
    off = t && (side === "buy" ? c.px <= below : c.px >= above);
  const head = win
    ? verdict(m.side)
    : !c.trust
      ? "No call: value not rated"
      : off
        ? side === "buy"
          ? "Cheap, waiting for news"
          : "Expensive, waiting for news"
        : "No opening now";
  const steps = [
    [
      !!m,
      m ? `Moved ${pct(m.m)} on ${day(m.d)}` : "No big move in 30 trading days",
      m ? `${m.x}× a normal day` : c.big ? `largest ${pct(c.big[1])}, needs ${pct(c.big[2], 1, false)}` : "",
    ],
    [st >= 2, m && m.why ? short(m.why) : m ? "Nothing on file that day" : "No news to weigh", ""],
    [c.trust, c.trust ? "Our value can be rated" : "Our value is not rated", "Tier " + (c.tier || "none")],
    [
      off && (!m || st >= 4 || m.stop !== "our value before the news did not agree"),
      t
        ? `Our value is ${pct(Math.abs(g), 0, false)} ${g > 0 ? "above" : "below"} the price`
        : "No reading on price against value",
      t ? num(c.v) : "",
    ],
    [
      win,
      win
        ? c.c.worth
          ? `$${num(Math.abs(c.c.ds))} moved, all we carry is $${num(c.c.worth)}`
          : `$${num(Math.abs(c.c.ds))} moved, we carry nothing for it`
        : "Move against what the news is worth",
      win ? `${pct(Math.min(1, m.kept), 0, false)} still there` : "not reached",
    ],
  ];
  const rh = Math.min(2.15 * R, (H - (t ? 5.9 : 1.9) * R) / 5);
  let s = "";
  if (t) {
    const lo = Math.min(c.px, below) * 0.9,
      hi = Math.max(c.px, above) * 1.07,
      w = W,
      x = lin(lo, hi, 0, w),
      y = 2.05 * R,
      bh = 0.5 * R;
    s = svg(
      w,
      3.9 * R,
      rect(0, y, x(below), bh, G, 'fill-opacity=".75"') +
        rect(x(below), y, x(above) - x(below), bh, "#2E4249") +
        rect(x(above), y, w - x(above), bh, RD, 'fill-opacity=".75"') +
        rect(x(c.px) - 1.5, y - 5, 3, bh + 10, "#E8EDEA") +
        text(
          Math.max(3.2 * R, Math.min(w - 3.2 * R, x(c.px))),
          y - 0.65 * R,
          "Price " + num(c.px),
          "middle",
          "t",
        ) +
        text(
          Math.max(0, x(below)),
          y + bh + 1.05 * R,
          "Buy under " + num(below),
          x(below) < 9 * R ? "start" : "end",
          "u",
        ) +
        text(
          Math.min(w, x(above)),
          y + bh + 1.05 * R,
          "Sell over " + num(above),
          w - x(above) < 9 * R && x(above) - x(below) > 18 * R
            ? "end"
            : w - x(above) < 9 * R
              ? "end"
              : "start",
          "u",
        ),
    );
  }
  el.innerHTML = `<div class="big ${win ? (m.side === "buy" ? "up" : "down") : ""}">${head}</div>${s}${steps.map((q, i) => `<div class="ck ${q[0] ? "y" : ""}" style="height:${rh}px"><i>${q[0] ? "✓" : ""}</i><span class="el" ${i === 1 && m && m.why ? `data-tip="${E(m.why)}"` : ""}>${E(q[1])}</span><span class="m s mo">${E(q[2])}</span></div>`).join("")}`;
}

export const PANELS = { funnel, cases, moves, waiting, record, check };
