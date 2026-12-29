// The Key insights graph: the share price as one bright line with what happened on it and
// the two targets ahead, or the company's sales by product, reported and forecast. Both are
// read by pointer or by the arrow keys; the Price and Forecast tabs hold the full versions.
import * as C from "./core.js";
import {EVENTS, eventWords, lane} from "./events.js";
import {$, rem} from "./frame.js";

const {esc, num, pct, price, dayWords, returns, smooth} = C;
const OURS = "#F2C14E", STREET = "#B9C5C6";

function tipAt(el, x, y, html) {
  const tip = $(".tip", el), W = el.clientWidth, H = el.clientHeight;
  tip.innerHTML = html;
  tip.hidden = false;
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = `${Math.max(6, Math.min(W - w - 6, x + 16 + w > W ? x - w - 16 : x + 16))}px`;
  tip.style.top = `${Math.max(4, Math.min(H - h - 6, y))}px`;
}

const SHARED = '<filter id="gl" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="7"/></filter><linearGradient id="gf" x1="0" x2="1"><stop stop-color="#A9C4C9" stop-opacity=".075"/><stop offset="1" stop-color="#A9C4C9" stop-opacity="0"/></linearGradient>';

/** Draw the price. `rows` are [day, close, sector close]; returns {show(event), clear()}. */
export function priceChart(el, {name, rows, events, ours, street, animate}) {
  const W = el.clientWidth, H = el.clientHeight, r = rem(), n = rows.length;
  if (W < 80 || H < 90 || n < 2) { el.innerHTML = n < 2 ? '<p class="none">No price history on file.</p>' : ""; return null; }
  const small = W < 430, aims = [["ours", ours], ["street", street]].filter((a) => a[1] != null);
  const left = small ? 6 : 3.6 * r, top = 1.4 * r, said = (v) => num(v, Math.abs(v) >= 100 ? 0 : 2);
  const ahead = (small ? 7.6 : 11.9 + 0.68 * Math.max(4, ...aims.map((a) => said(a[1]).length))) * r;
  const x1 = W - ahead, x12 = x1 + (small ? 2.4 : 6.2) * r, X = (i) => left + (i / (n - 1)) * (x1 - left);
  const marks = events.filter((e) => e.date >= rows[0][0] && e.date <= rows[n - 1][0]).map((e) => { const j = rows.findIndex((p) => p[0] >= e.date); return {e, j, x: X(j)}; });
  const happened = lane(marks, 5.5), foot = (marks.length ? 3.7 : 2) * r;
  const now = rows[n - 1][1], all = [...rows.map((p) => p[1]), ...aims.map((a) => a[1])];
  let hi = Math.max(...all), lo = Math.min(...all);
  const pad = (hi - lo) * 0.07 || hi * 0.02 || 1;
  hi += pad;
  lo = lo < 0 ? lo - pad : Math.max(0, lo - pad);
  const y = (v) => top + ((hi - v) / (hi - lo)) * (H - foot - top), at = (x, v) => `${x.toFixed(1)} ${y(v).toFixed(1)}`;
  let o = `<defs>${SHARED}<linearGradient id="gr" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#5FC79B" stop-opacity=".36"/><stop offset=".55" stop-color="#4C9A7A" stop-opacity=".1"/><stop offset="1" stop-color="#4C9A7A" stop-opacity="0"/></linearGradient></defs><rect x="${x1}" y="0" width="${ahead}" height="${H}" fill="url(#gf)"/>`;
  const step = C.niceStep(hi - lo, Math.max(3, Math.floor((H - top - foot) / (2.6 * r)))), places = C.decimalsFor(step);
  for (let v = Math.ceil(lo / step) * step; v < hi; v += step) o += `<line x1="${left}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--rule2)" stroke-opacity=".5"/>${small ? "" : `<text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${num(v, places)}</text>`}`;

  /* months or years along the foot, as many as there is room for */
  const starts = [], long = Date.parse(rows[n - 1][0]) - Date.parse(rows[0][0]) > 7.5e10;
  for (let i = 1; i < n; i += 1) {
    const [a, b] = [rows[i - 1][0], rows[i][0]];
    if (a.slice(0, long ? 4 : 7) !== b.slice(0, long ? 4 : 7)) starts.push([X(i), long ? b.slice(0, 4) : `${C.MONTHS[+b.slice(5, 7) - 1]}${b.slice(5, 7) === "01" ? ` ${b.slice(0, 4)}` : ""}`]);
  }
  const skip = Math.max(1, Math.ceil((starts.length * 4.6 * r) / (x1 - left)));
  starts.reverse().forEach(([x, words], i) => { if (i % skip === 0 && x > left + 1.4 * r && x < x1 - 2 * r) o += `<text x="${x.toFixed(1)}" y="${H - 0.7 * r}" text-anchor="middle">${words}</text>`; });
  if (aims.length) o += `<text x="${small ? x1 + ahead / 2 : x12}" y="${H - 0.7 * r}" text-anchor="middle">in 12 months</text>`;

  const floor = lo < 0 ? y(0) : H - foot, path = "M" + rows.map((p, i) => at(X(i), p[1])).join("L");
  o += `<path class="fd" d="${path}L${x1} ${floor}L${left} ${floor}Z" fill="url(#gr)"/><path class="fd" d="${path}" fill="none" stroke="#7BE0B4" stroke-width="5" opacity=".42" filter="url(#gl)"/><path class="ln" pathLength="1" d="${path}" fill="none" stroke="#F1F6F3" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
  o += `<line x1="${x1}" x2="${x1}" y1="${top - 0.8 * r}" y2="${H - 2 * r}" stroke="var(--muted)" stroke-opacity=".45" stroke-dasharray="2 4"/>`;

  /* today's price in its tag, then each target's label moved clear of it and of the other */
  const words = price(now), tagW = (words.length * 0.6 + 0.6) * r, tagX = small ? W - tagW - 2 : x1 + 0.55 * r, yNow = y(now);
  const placed = [];
  for (const [k, v] of aims.sort((p, q) => Math.abs(p[1] - now) - Math.abs(q[1] - now))) {
    const c = k === "ours" ? OURS : STREET, dir = v < now ? 1 : -1;
    let ty = y(v);
    while (placed.some((q) => Math.abs(q - ty) < 1.45 * r)) ty += dir * 0.3 * r;
    ty = Math.max(1.1 * r, Math.min(H - foot - 0.4 * r, ty));
    placed.push(ty);
    o += `<path class="fd" d="M${at(x1, now)}L${at(x12, v)}" stroke="${c}" stroke-width="2.5" stroke-dasharray=".5 6" stroke-linecap="round"/><circle class="fd" cx="${x12}" cy="${y(v)}" r="5.3" fill="${k === "ours" ? c : "var(--panel)"}" stroke="${c}" stroke-width="2"/>`;
    const figure = said(v), ink = k === "ours" ? c : "var(--text)";
    o += small ? `<text class="hl" x="${x12 - 0.5 * r}" y="${ty + dir * 1.4 * r}" text-anchor="end" style="font-weight:600;fill:${ink}">${figure}</text>`
      : `<text class="hl" x="${x12 + 0.9 * r}" y="${ty + 4}"><tspan style="font-weight:600;font-size:1.12rem;fill:${ink}">${figure}</tspan><tspan dx=".4rem" style="fill:var(--soft);font-family:var(--ui)">${k === "ours" ? "Novatalis" : "analysts"}</tspan></text>`;
  }
  o += `<line x1="${left}" x2="${x1}" y1="${yNow}" y2="${yNow}" stroke="#E8EDEA" stroke-opacity=".3" stroke-dasharray="1 4"/>`;

  /* what happened, in a row of its own under the line: a tick a day, one block an event */
  const tick = Math.round(0.42 * r), base = H - 2.15 * r;
  for (const m of happened) m.all.slice(0, 3).forEach(({e}, i) => { o += `<rect class="fd" x="${(m.x - 1.9).toFixed(1)}" y="${(base - (i + 1) * tick - i).toFixed(1)}" width="3.8" height="${tick}" rx="1" fill="${EVENTS[e.kind][0]}"/>`; });
  o += `<circle class="pulse" cx="${x1}" cy="${yNow}" r="5" fill="#F1F6F3" opacity=".5"/><circle cx="${x1}" cy="${yNow}" r="5" fill="#F1F6F3" stroke="var(--panel)" stroke-width="2"/>`;
  const clash = aims.some((a) => Math.abs(y(a[1]) - yNow) < 1.5 * r) && !small, tagY = clash ? yNow - 1.6 * r : yNow;
  o += `<rect x="${tagX}" y="${tagY - 0.85 * r}" width="${tagW}" height="${1.7 * r}" rx="5" fill="#E8EDEA"/><text x="${tagX + tagW / 2}" y="${tagY + 4}" text-anchor="middle" style="fill:#0C1417;font-weight:600">${words}</text>`;
  o += `<g class="cu" visibility="hidden" pointer-events="none"><rect class="ms" y="${top - 0.6 * r}" height="${H - foot - top + 0.6 * r}" fill="#A9C4C9" opacity=".12" width="0"/><line y1="${top - 0.6 * r}" y2="${H - foot}" stroke="#E8EDEA" stroke-opacity=".5"/><circle r="4.5" fill="#F1F6F3" stroke="var(--panel)" stroke-width="2"/></g><g class="hr" visibility="hidden" pointer-events="none"><line y1="${base}" stroke="#E8EDEA" stroke-opacity=".55"/><circle r="4.5" fill="#F1F6F3" stroke="var(--panel)" stroke-width="2"/></g>`;
  el.innerHTML = `<svg class="${animate ? "an" : ""}" width="${W}" height="${H}" tabindex="0" role="img" aria-label="${esc(name)} share price, ${dayWords(rows[0][0])} to ${dayWords(rows[n - 1][0])}. Last ${words}${ours == null ? "" : `, Novatalis ${num(ours)} in 12 months`}${street == null ? "" : `, analysts ${num(street)}`}. Arrow keys read each day.">${o}</svg><div class="tip" hidden></div>`;

  const svg = $("svg", el), cursor = $(".cu", el), ring = $(".hr", el), band = $(".ms", el);
  let from = null, on = n - 1;
  const clear = () => { $(".tip", el).hidden = true; cursor.setAttribute("visibility", "hidden"); ring.setAttribute("visibility", "hidden"); };
  const read = (i) => {
    on = i;
    const p = rows[i], x = X(i);
    ring.setAttribute("visibility", "hidden");
    cursor.setAttribute("visibility", "visible");
    $("line", cursor).setAttribute("x1", x); $("line", cursor).setAttribute("x2", x);
    $("circle", cursor).setAttribute("cx", x); $("circle", cursor).setAttribute("cy", y(p[1]));
    const dragged = from != null && from !== i, [a, b] = dragged ? [Math.min(from, i), Math.max(from, i)] : [0, i];
    band.setAttribute("x", X(a)); band.setAttribute("width", dragged ? X(b) - X(a) : 0);
    const got = returns(rows.slice(a, b + 1)), change = got && `<span class="${got.own < 0 ? "down" : "up"}">${pct(got.own)}</span>`;
    tipAt(el, x, y(p[1]) - 2.4 * r, dragged
      ? `<b>${dayWords(rows[a][0])} to ${dayWords(rows[b][0])}</b><div class="g2"><span>Shares</span>${change}${got.sector == null ? "" : `<span>Sector</span><span>${pct(got.sector)}</span>`}</div>`
      : `<b>${dayWords(p[0])}</b><div class="g2"><span>Price</span><span>${price(p[1])}</span>${i ? `<span>Day</span><span class="${p[1] < rows[i - 1][1] ? "down" : "up"}">${pct(p[1] / rows[i - 1][1] - 1)}</span>` : ""}${got ? `<span>Since ${dayWords(rows[0][0])}</span>${change}` : ""}</div>${marks.filter((m) => m.j === i).slice(0, 2).map((m) => `<div><i style="background:${EVENTS[m.e.kind][0]}"></i>${esc(m.e.label)}</div>`).join("")}`);
  };
  const moveOf = (e) => { const j = rows.findIndex((p) => p[0] >= e.date); return [j > 0 ? rows[j][1] / rows[j - 1][1] - 1 : null, rows[j]?.[0] === e.date]; };
  const tell = (all) => {
    clear();
    const m = all[0], q = y(rows[m.j][1]);
    $("line", ring).setAttribute("x1", m.x); $("line", ring).setAttribute("x2", m.x); $("line", ring).setAttribute("y2", q);
    $("circle", ring).setAttribute("cx", m.x); $("circle", ring).setAttribute("cy", q);
    ring.setAttribute("visibility", "visible");
    tipAt(el, m.x, top, eventWords(all, moveOf));
  };
  const show = (e) => { const m = marks.find((q) => q.e === e); if (m) tell([m]); else clear(); };
  const place = (e) => { const b = svg.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  const near = (x) => Math.max(0, Math.min(n - 1, Math.round(((x - left) / (x1 - left)) * (n - 1))));
  const hit = ([x, q]) => (q < H - foot || q > H - 1.6 * r ? null : happened.map((m) => [Math.abs(m.x - x), m.all]).filter((m) => m[0] < 7).sort((p, q2) => p[0] - q2[0])[0]?.[1]);
  svg.onpointermove = (e) => {
    const p = place(e), m = from == null && hit(p);
    if (m) return tell(m);
    if (p[0] > x1 + 5 && from == null) return clear();
    read(near(p[0]));
  };
  svg.onpointerdown = (e) => { if (e.pointerType === "mouse" && !hit(place(e))) { from = near(place(e)[0]); svg.setPointerCapture(e.pointerId); } };
  svg.onpointerup = () => { from = null; };
  svg.onpointerleave = () => { from = null; band.setAttribute("width", 0); clear(); };
  svg.onclick = (e) => { const m = hit(place(e)); if (m?.[0].e.url) window.open(m[0].e.url, "_blank", "noopener"); };
  svg.onkeydown = (e) => { const s = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (s) { e.preventDefault(); read(Math.max(0, Math.min(n - 1, on + s * (e.shiftKey ? 20 : 1)))); } };
  svg.onblur = clear;
  return {show, clear};
}

/* ---- sales ---- */
const INK = "#F1F6F3", DARK = "#0C1417";
export const BANDS = {
  p0: ["#3C8568", INK], p1: ["#6DBB98", DARK], p2: ["#B5DDC8", DARK], rest: ["#2B5A52", INK], whole: ["#4C9A7A", INK],
  pipe: ["#8B7FC7", DARK], res: ["#BDB5E6", DARK], lines: ["#6B7C84", INK],
};

/** Draw the sales to a year. `sales` is what insights_view.sales built, in millions. */
export function salesChart(el, {name, sales, last, animate}) {
  const W = el.clientWidth, H = el.clientHeight, r = rem(), years = sales.years.filter((q) => q <= last), n = years.length;
  if (W < 80 || H < 90) { el.innerHTML = ""; return null; }
  if (n < 2) { el.innerHTML = `<p class="none">${esc(sales.why || "No sales on file.")}</p>`; return null; }
  const small = W < 430, left = small ? 6 : 4.2 * r, right = (small ? 0.7 : 1.6) * r, foot = 2 * r, top = 3.4 * r;
  const X = (i) => left + 0.4 * r + (i / (n - 1)) * (W - left - right - 0.4 * r);
  let run = Array(n).fill(0);
  const bands = sales.bands.map((b) => { const lo = run; run = run.map((v, i) => v + b.v[i]); return {...b, lo, hi: run}; });
  const peak = Math.max(...run), size = peak >= 1000 ? 1000 : 1, unit = size === 1000 ? "bn" : "mm", most = peak * 1.05 || 1;
  const y = (v) => top + (1 - v / most) * (H - foot - top), said = (v, p) => `${sales.sign}${num(v / size, p ?? (peak / size >= 100 ? 0 : 1))}${unit}`;
  const cut = years.indexOf(sales.reportedTo), split = cut < 0 ? left : cut === n - 1 ? W : (X(cut) + X(cut + 1)) / 2;
  let o = `<defs>${SHARED}${bands.map((b) => `<linearGradient id="b-${b.k}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${BANDS[b.k][0]}"/><stop offset="1" stop-color="${BANDS[b.k][0]}" stop-opacity=".72"/></linearGradient>`).join("")}</defs><rect x="${split}" y="0" width="${Math.max(0, W - split)}" height="${H}" fill="url(#gf)"/>`;
  const step = C.niceStep(most / size, Math.max(3, Math.floor((H - top - foot) / (2.6 * r)))), places = C.decimalsFor(step);
  for (let v = 0; v < most / size; v += step) o += `<line x1="${left}" x2="${W}" y1="${y(v * size)}" y2="${y(v * size)}" stroke="var(--rule2)" stroke-opacity=".5"/>${small ? "" : `<text x="${left - 8}" y="${y(v * size) + 4}" text-anchor="end">${v ? `${sales.sign.trim().length > 1 ? "" : sales.sign}${num(v, places)}${unit}` : "0"}</text>`}`;
  const skip = Math.max(1, Math.ceil((n * 3.4 * r) / (W - left)));
  years.forEach((q, i) => { if ((n - 1 - i) % skip === 0) o += `<text x="${X(i)}" y="${H - 0.7 * r}" text-anchor="${i === n - 1 && small ? "end" : i === 0 ? "start" : "middle"}">${q}</text>`; });
  const pts = (v) => v.map((q, i) => [X(i), y(q)]);
  o += `<path class="fd" d="M${smooth(pts(run))}" fill="none" stroke="#7BE0B4" stroke-width="6" opacity=".35" filter="url(#gl)"/>`;
  for (const b of bands) o += `<path class="fd" d="M${smooth(pts(b.hi))}L${smooth(pts(b.lo).reverse())}Z" fill="url(#b-${b.k})" stroke="var(--panel)" stroke-width="1.5"/>`;
  const at = run.indexOf(peak), end = X(at) > W - 6 * r ? "end" : X(at) < left + 5 * r ? "start" : "middle";
  o += `<text class="fd hl" x="${X(at)}" y="${y(peak) - 0.7 * r}" text-anchor="${end}"><tspan style="font-weight:600;font-size:1.12rem;fill:${INK}">${said(peak)}</tspan><tspan dx=".4rem" style="fill:var(--soft);font-family:var(--ui)">peak, ${years[at]}</tspan></text>`;
  /* a band is named inside itself, where it is tallest and tall enough to hold the words */
  for (const b of small ? [] : bands) {
    const w = (b.name.length * 0.3 + 0.4) * r;
    let best = 0, spot = 0;
    for (let i = 1; i < n - 1; i += 1) {
      if (X(i) - w < left || X(i) + w > W - right) continue;
      const near = [i - 1, i, i + 1], room = Math.min(...near.map((q) => y(b.lo[q]))) - Math.max(...near.map((q) => y(b.hi[q])));
      if (room > best) { best = room; spot = i; }
    }
    if (best > 1.3 * r) o += `<text class="fd" x="${X(spot)}" y="${(y(b.lo[spot]) + y(b.hi[spot])) / 2 + 4}" text-anchor="middle" style="fill:${BANDS[b.k][1]};font-weight:600;pointer-events:none">${esc(b.name)}</text>`;
  }
  if (cut >= 0 && cut < n - 1) o += `<line x1="${split}" x2="${split}" y1="${top - 2.2 * r}" y2="${H - foot}" stroke="var(--muted)" stroke-opacity=".6" stroke-dasharray="2 4"/><text x="${split - 8}" y="${top - 1.8 * r}" text-anchor="end">reported</text><text x="${split + 8}" y="${top - 1.8 * r}">forecast</text>`;
  o += `<g class="cu" visibility="hidden" pointer-events="none"><line y1="${top}" y2="${H - foot}" stroke="#fff" stroke-opacity=".6"/><circle r="4.5" fill="#fff" stroke="var(--panel)" stroke-width="2"/></g>`;
  el.innerHTML = `<svg class="${animate ? "an" : ""}" width="${W}" height="${H}" tabindex="0" role="img" aria-label="${esc(name)} sales by product, ${years[0]} to ${years[n - 1]}, peaking at ${said(peak)} in ${years[at]}. Arrow keys read each year.">${o}</svg><div class="tip" hidden></div>`;
  const svg = $("svg", el), cursor = $(".cu", el);
  let on = Math.max(0, cut);
  const clear = () => { $(".tip", el).hidden = true; cursor.setAttribute("visibility", "hidden"); };
  const read = (i) => {
    on = i;
    cursor.setAttribute("visibility", "visible");
    $("line", cursor).setAttribute("x1", X(i)); $("line", cursor).setAttribute("x2", X(i));
    $("circle", cursor).setAttribute("cx", X(i)); $("circle", cursor).setAttribute("cy", y(run[i]));
    tipAt(el, X(i), top, `<b>${years[i]}</b> <span class="m">${years[i] <= sales.reportedTo ? "reported" : "forecast"}</span><div class="g2">${[...bands].reverse().filter((b) => b.v[i] > peak * 5e-4).map((b) => `<span><i style="background:${BANDS[b.k][0]}"></i>${esc(b.name)}</span><span>${said(b.v[i], 1)}</span>`).join("")}<span><b>Total</b></span><span><b>${said(run[i], 1)}</b></span></div>`);
  };
  svg.onpointermove = (e) => read(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - svg.getBoundingClientRect().left - left) / (W - left - right)) * (n - 1)))));
  svg.onpointerleave = svg.onblur = clear;
  svg.onkeydown = (e) => { const s = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (s) { e.preventDefault(); read(Math.max(0, Math.min(n - 1, on + s))); } };
  return {show() {}, clear};
}
