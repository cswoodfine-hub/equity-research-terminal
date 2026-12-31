// The Forecast page's panels: the call, the company over time, the assets, what a share is
// worth, what the price needs and the fair value range. Each draws into the element given it.
import {rem} from "./frame.js";
import {D, S, E, cap, named, short, fix, sign, px, signed, mm, axis, pc, spc, when, month, past, nice, figure, growthRow, marginRow, path,
  kind, salesIn, lastSales, MEASURE, measured, asMeasured, sorted, shares, steps, inputName, inputValue} from "./core.js";

const $$ = (s, e = document) => e.querySelector(s);
/** Words shown on hover, or on focus from the keyboard. */
export const tip = (html) => ` data-tip="${E(html)}"`;
/** Two columns of names and figures inside a tip. */
export const pairs = (rows) => `<div class="g2">${rows.map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join("")}</div>`;
export const dot = (colour) => `<i style="background:${colour}"></i>`;
/** A row of choices, one pressed. ``off``: {choice: why it cannot be chosen}. */
export const seg = (key, options, now, off = {}) => `<div class="sw" role="group">${options.map(([v, words]) =>
  `<button data-set="${key}" data-v="${v}" aria-pressed="${String(now) === String(v)}"${off[v] ? ` disabled title="${E(off[v])}"` : ""}>${words}</button>`).join("")}</div>`;
export const drop = (key, words) => `<button class="dd" data-dd="${key}" aria-haspopup="true">${words}</button>`;

/** What a panel says while its read is still running, or where it never came. */
export function absent(read, empty) {
  const words = D.late.includes(read) ? "Still being worked out. It fills in by itself."
    : D.lost.includes(read) ? "This did not load. Reload the page to ask again." : empty;
  return `<p class="m none">${words}</p>`;
}

/* ---------------------------------------------------------------- the call */
const TARGET = () => D.street.find((q) => q.metric === "PriceTarget")?.st;
export function call(el) {
  const s = D.strip, r = D.rating, target = TARGET(), next = s.next_catalyst, waiting = D.late.includes("fair");
  const word = r.rating || (waiting ? "Working" : "Not rated"), tone = /buy/i.test(word) ? "up" : /sell/i.test(word) ? "down" : "";
  const tier = D.tier.label ? `${D.tier.label}${D.tier.grade ? ", " + D.tier.grade : ""}` : "";
  const box = (figure, words, says, cls = "") => `<div${tip(says)}><b class="${cls}">${figure}</b><span>${words}</span></div>`;
  const ahead = r.forward_12m == null ? "" :
    `<div${tip(`<b>Novatalis, twelve months out</b><br>Today's value rolled forward a year, ${spc(r.upside_12m)} against the ${px(s.price)} close of ${when(s.close_date)}.${r.forward_low != null ? ` Range ${px(r.forward_low)} to ${px(r.forward_high)}.` : ""}${tier ? `<br>${E(tier)}.` : ""}`)}><span class="big">${px(r.forward_12m)}</span><div class="s m">Novatalis, 12 months${r.upside_12m == null ? "" : `, <span class="${r.upside_12m < 0 ? "down" : "up"}">${spc(r.upside_12m)}</span>`}</div></div>`;
  el.innerHTML = `<div class="w ${tone}"${r.not_rated ? tip(E(r.not_rated)) : tier ? tip(E(tier)) : ""}>${E(word)}</div>${ahead}
  <p class="say">${path()}</p><div class="figs">
  ${s.value == null ? "" : box(px(s.value), "worth today", `<b>Worth today</b><br>The sum of the parts at the ${when(s.close_date)} close${s.gap == null ? "" : `, ${spc(s.gap)} against the price`}.`)}
  ${s.price == null ? "" : box(px(s.price), `price, ${when(s.close_date).replace(/ \d{4}$/, "")}`, `Close of ${when(s.close_date)}.`)}
  ${target ? box(px(target.value, target.value < 1000 ? 2 : 0, target.cur), "analysts' target", `<b>Analysts' average target</b>${target.low == null ? "" : `<br>${px(target.low, 2, target.cur)} to ${px(target.high, 2, target.cur)}`}${target.note ? `, ${E(target.note)}` : ""}.${target.as_of ? ` As of ${when(target.as_of)}.` : ""}`) : ""}
  ${s.coverage ? box(pc(s.coverage), "of sales forecast", `<b>Coverage</b><br>The products and lines with a forecast made up ${pc(s.coverage, 1)} of reported sales in ${D.years.reported.at(-1)}.`) : ""}
  ${s.rests_on_assumption == null ? "" : box(pc(s.rests_on_assumption), "rests on judgement", "<b>Rests on judgement</b><br>The share of asset value whose inputs are a convention or a judgement, not a filing, a measurement or a published study.", s.rests_on_assumption > 0.4 ? "flag" : "")}
  ${D.prov?.share > 0.005 ? box(pc(D.prov.share), "on analysts' figures", `<b>Set by analysts' figures</b><br>The part of the value whose sales level comes from a broker, an aggregator or consensus. Above 25% the terminal gives no rating.${pairs(D.prov.parts.slice(0, 7).map((p) => [E(short(p.n)), px(p.ps)]))}`) : ""}
  ${next ? `<div${tip(`<b>${E(next.title)}</b><br>${E(cap(next.catalyst_type))}, ${when(next.expected_date)}`)}><b class="flag">${when(next.expected_date)}</b><span class="nx">next: ${E(coming(next))}</span></div>` : ""}</div>`;
}

/* ---------------------------------------------------------------- the company over time */
const MEASURES = [["revenue", "Sales"], ["operating_profit", "Operating profit"], ["free_cash_flow", "Free cash flow"], ["cash_uses", "Where cash went"],
  ["costs", "Costs"], ["rd", "R&amp;D"], ["capex", "Capex"]];
const SPLITS = {group: "By source", phase: "By phase", product: "By product", none: "Total"};
const LINE = "#24363c", EDGE = "#4d646d";
let hatches = 0;
function hatch(colour) {
  const id = "h" + ++hatches;
  return [`<pattern id="${id}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="${colour}" fill-opacity=".28"/><rect width="2" height="5" fill="${colour}"/></pattern>`, `url(#${id})`];
}
/** The next event in a few words: its asset, a title short enough to stand, or what kind it is. */
export function coming(next) {
  const title = next.title.replace(/^Phase [\d/]+, /, "").split(/ PDUFA| for /)[0];
  return next.who ? short(next.who) : title.length <= 26 ? title : next.catalyst_type;
}
const lateWords = () => `<b>${mm(D.later.base)} of ${D.later.year} sales whose forecast opens in ${D.later.year + 1}</b><br>Shown at the latest quarter's annual pace, on top of the products whose forecast starts this year.${pairs(D.later.rows.map((q) => [E(short(q.n)), mm(q.v)]))}`;

export function time(el) {
  const off = {};
  for (const k of ["phase", "product", "none"]) if (!D.figs[`${S.m}|${k}|${S.ba}`]) off[k] = "Not split this way";
  const f = figure(), {bands, lab, first, late} = f;
  el.innerHTML = `<div class="h"><h2>Company over time</h2>${seg("m", MEASURES, S.m)}<div class="end">${D.street.length ? drop("street", "Guidance and analysts") : ""}</div></div>
  <div class="ctl">${seg("sp", Object.entries(SPLITS), off[S.sp] ? "group" : S.sp, off)}${seg("ba", [["weighted", "At our odds"], ["success", "If all succeed"]], S.ba)}${seg("cum", [[0, "Each year"], [1, "Running total"]], S.cum)}<div class="lg"></div></div><div class="fill"></div>`;
  const box = $$(".fill", el);
  if (!bands.length) { box.innerHTML = '<p class="m none">Nothing on file for this view.</p>'; return; }
  const sales = S.m === "revenue" && !S.cum;
  const guides = sales ? D.street.filter((q) => q.metric === "Revenue" && q.g && q.g.cur === D.cur)
    .map((q) => [lab.indexOf(+String(q.period).slice(2)), q.g.value / 1e6, q.g]).filter((q) => q[0] >= first) : [];
  const legend = $$(".lg", el);
  legend.innerHTML = bands.slice(0, 13).map((b) => `<span><i style="background:${b.c};${b.h ? "opacity:.6" : ""}"></i>${E(short(b.n))}</span>`).join("") +
    (late ? `<span${tip(lateWords())}><i style="border:1px dashed var(--text)"></i>Forecast opens in ${D.later.year + 1}</span>` : "") +
    (guides.length ? '<span><i class="di"></i>Guidance</span>' : "");
  if (legend.scrollHeight > legend.clientHeight + 3) legend.classList.add("long");
  const W = box.clientWidth, H = box.clientHeight;
  if (W < 50 || H < 50) return;

  const total = lab.map((_, i) => bands.reduce((s, b) => s + (b.v[i] || 0), 0)), any = lab.map((_, i) => bands.some((b) => b.v[i] != null));
  const ups = lab.map((_, i) => bands.reduce((s, b) => s + Math.max(b.v[i] || 0, 0), 0)), downs = lab.map((_, i) => bands.reduce((s, b) => s + Math.min(b.v[i] || 0, 0), 0));
  const full = total.map((v, i) => v + (late?.[0] === i ? late[1] : 0));
  let hi = Math.max(...ups, ...full, ...guides.map((q) => q[1]), 0), lo = Math.min(...downs, 0);
  const step = nice(((hi - lo) * 1.09) / 4) || 1;
  hi = hi * 1.1 || step * 0.4;
  if (lo < 0) lo *= 1.12;
  const R = rem(), events = !S.cum && Object.keys(D.notes).length > 0 && S.m !== "costs", row = R * 1.18;
  const foot = row + 4 + (sales ? row * 2 : 0) + (events ? row * 2.05 : 0), top = R * 0.9, left = R * 4.3;
  const y = (v) => top + ((hi - v) / (hi - lo)) * (H - foot - top), wide = (W - left - 4) / lab.length, bar = Math.min(wide * 0.74, 46), x = (i) => left + i * wide + wide / 2;
  let defs = "", o = "";
  const fills = bands.map((b) => { if (!b.h) return b.c; const [d, url] = hatch(b.c); defs += d; return url; });
  const unit = Math.max(hi, -lo) >= 2000 ? 1000 : 1;
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
    o += `<line x1="${left}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="${LINE}" ${Math.abs(v) > step / 9 ? 'stroke-dasharray="1 4"' : ""}/><text x="${left - 7}" y="${y(v) + 4}" text-anchor="end">${Math.abs(v) > step / 9 ? axis(v) : "0"}</text>`;
  }
  if (first > 0) {
    const X = left + first * wide;
    o += `<rect x="${X}" y="0" width="${W - X}" height="${H - foot}" fill="#ffffff" fill-opacity=".018"/><line x1="${X}" x2="${X}" y1="0" y2="${H - foot}" stroke="${EDGE}" stroke-dasharray="2 3"/><text class="u" x="${X - 6}" y="${top}" text-anchor="end">reported${D.apart && S.m === "revenue" ? " as filed" : ""}</text><text class="u" x="${X + 6}" y="${top}">forecast</text>`;
  }
  const after = lab.indexOf((D.years.carried_from || 0) + 1);
  if (after > 0 && !S.cum) {
    const X = left + after * wide;
    o += `<line x1="${X}" x2="${X}" y1="${top * 1.4}" y2="${H - foot}" stroke="#34474e" stroke-dasharray="1 4"/><text class="u" x="${W - 2}" y="${top}" text-anchor="end">run-off after ${D.years.carried_from}</text>`;
  }
  lab.forEach((year, i) => {
    let above = 0, below = 0, g = "";
    bands.forEach((b, j) => {
      const v = b.v[i];
      if (!v) return;
      const [a, z] = v > 0 ? [y(above + v), y(above)] : [y(below), y(below + v)];
      if (v > 0) above += v; else below += v;
      g += `<rect class="gro" x="${x(i) - bar / 2}" y="${a}" width="${bar}" height="${Math.max(z - a - 0.6, 0.7)}" fill="${fills[j]}" ${i < first ? 'opacity=".82"' : ""}/>`;
    });
    if (late?.[0] === i) {
      g += `<rect x="${x(i) - bar / 2 + 0.5}" y="${y(above + late[1])}" width="${bar - 1}" height="${Math.max(y(above) - y(above + late[1]) - 1, 1)}" fill="#E8EDEA" fill-opacity=".09" stroke="#E8EDEA" stroke-opacity=".75" stroke-dasharray="3 2"/>`;
      above += late[1];
    }
    const on = S.yr === year, v = full[i] / unit, ringed = guides.some((q) => q[0] === i);
    if (any[i]) g += `<text class="halo ${on ? "t b" : ""}" x="${x(i)}" y="${y(above) - (ringed ? 14 : 4)}" text-anchor="middle">${sign(v)}${fix(v, Math.abs(v) < 10 && Math.abs(v) >= 0.05 ? 1 : 0)}</text>`;
    o += `<g class="yr" data-yr="${year}" tabindex="0" role="button" aria-label="${year}, ${E(mm(full[i]))}"${tip(yearWords(year, i, bands, full, late, guides))}><rect class="bg" x="${left + i * wide}" y="0" width="${wide}" height="${H}"/>${on ? `<rect x="${left + i * wide + 1}" y="${H - foot + 2}" width="${wide - 2}" height="${row + 1}" rx="3" fill="#2E4249"/>` : ""}${g}<text class="${on ? "t b" : ""}" x="${x(i)}" y="${H - foot + row}" text-anchor="middle">${wide > R * 2.5 ? year : "'" + String(year).slice(2)}</text></g>`;
  });
  for (const [i, v] of guides) o += `<path d="M${x(i)} ${y(v) - 5.5}l5.5 5.5-5.5 5.5-5.5-5.5z" fill="#0C1417" stroke="#E8EDEA" stroke-width="1.6" pointer-events="none"/>`;
  let under = H - foot + row + 4;
  if (sales) {
    o += `<text class="u" x="0" y="${under + row - 3}">growth, %</text><text class="u" x="0" y="${under + row * 2 - 3}">margin, %</text>`;
    const text = (i, line, words, style = "") => `<text x="${x(i)}" y="${under + row * line - 3}" text-anchor="middle"${style}>${words}</text>`;
    growthRow(f, full).forEach((g, i) => {
      if (g != null && any[i]) o += text(i, 1, g > 9.99 ? "n/m" : sign(Math.round(g * 100)) + Math.abs(Math.round(g * 100)), ` style="fill:${g < -0.005 ? "#E07C65" : g > 0.005 ? "#62B08F" : "#8D9EA5"}"`);
    });
    marginRow(f, full).forEach((g, i) => { if (g != null) o += text(i, 2, g < -9.99 ? "n/m" : sign(Math.round(g * 100)) + Math.abs(Math.round(g * 100))); });
    under += row * 2;
  }
  if (events) o += losses(lab, x, under, row, left, W, R);
  box.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${E(MEASURES.find((q) => q[0] === S.m)[1].replace("&amp;", "&"))} by year"><defs>${defs}</defs>${o}</svg>`;
}
/** Who loses exclusivity, by name under the year, on two lines; the largest is placed first
 * and one that finds no room is still in the year's own words. */
function losses(lab, x, y, row, left, W, R) {
  const all = D.years.reported.concat(D.years.forecast), taken = [[0, 0, left], [1, 0, left]];
  const share = (n) => n.reduce((s, q) => s + (q.share || 0), 0);
  let o = `<text class="u" x="0" y="${y + row - 2}">losing</text><text class="u" x="0" y="${y + row * 1.95 - 2}">exclusivity</text>`;
  const rows = Object.entries(D.notes).map(([i, n]) => [lab.indexOf(all[i]), n]).filter((q) => q[0] >= 0).sort((a, b) => share(b[1]) - share(a[1]));
  for (const [i, n] of rows) {
    const words = short(n[0].name) + (n.length > 1 ? ` +${n.length - 1}` : ""), w = words.length * R * 0.53, X = Math.min(Math.max(x(i), left + w / 2), W - w / 2);
    const line = [0, 1].find((l) => !taken.some((b) => b[0] === l && X - w / 2 < b[2] + 5 && X + w / 2 > b[1] - 5));
    if (line == null) continue;
    taken.push([line, X - w / 2, X + w / 2]);
    const big = share(n) > 0.08;
    o += `<g${tip(`<b>Exclusivity ends ${lab[i]}</b>${pairs(n.map((q) => [E(short(q.name)), `${pc(q.share, 1)} of value`]))}`)}><line x1="${x(i)}" x2="${x(i)}" y1="${y + (line ? row * 0.98 : -1)}" y2="${y + (line ? row * 1.16 : row * 0.18)}" stroke="#C4553B" stroke-width="${big ? 2 : 1}"/><text class="u" x="${X}" y="${y + row * (line ? 1.95 : 1) - 2}" text-anchor="middle" style="fill:${big ? "#E07C65" : "#8D9EA5"}">${E(words)}</text></g>`;
  }
  return o;
}
function yearWords(year, i, bands, full, late, guides) {
  const rows = bands.filter((b) => b.v[i]).slice(0, 14).reverse().map((b) => [dot(b.c) + E(short(b.n)), mm(b.v[i])]);
  if (late?.[0] === i) rows.unshift([`Forecast opens in ${D.later.year + 1}`, mm(late[1])]);
  const g = guides.find((q) => q[0] === i)?.[2];
  if (g) rows.push(["Company guidance", g.low != null && g.low !== g.high ? `${mm(g.low / 1e6)} to ${mm(g.high / 1e6)}` : mm(g.value / 1e6)]);
  return `<b>${year}: ${mm(full[i])}</b>${rows.length ? pairs(rows) : "<br>Nothing on file"}`;
}

/* ---------------------------------------------------------------- the assets */
const GRADES = [["evidence", "#4C9A7A", "Filed, measured or published"], ["partial evidence", "#D9B26B", "From a similar product"], ["assumption", "#C4553B", "Convention or judgement"]];
const COLUMNS = () => [["n", "Asset", (a) => a.n.toLowerCase()], ["ps", "Value"], ["ps", "$ a share", (a) => a.ps], [null, "Sales path"],
  ["last", `${D.years.reported.at(-1)} sales`, (a) => lastSales(a)], ["yr", `${S.yr} sales`, (a) => salesIn(a, S.yr)], ["pk", "Peak sales", (a) => a.pk],
  ["pos", "Odds", (a) => a.pos], ["loe", "Exclusive to", (a) => a.loe], ["nd", "Next event", (a) => (a.nd && !past(a.nd) ? a.nd : null)], ["as", "Evidence", (a) => a.as]];
const none = '<span class="m">\u00b7</span>';

function spark(a) {
  const R = rem(), W = R * (innerWidth < 1300 ? 7.2 : 9.3), H = R * 1.25, filed = D.years.reported;
  const from = filed.at(-4) ?? filed[0] ?? D.years.forecast[0], to = Math.min(D.years.forecast.at(-1), D.years.forecast[0] + 20), points = [];
  for (let y = from; y <= to; y++) { const v = salesIn(a, y); if (v != null) points.push([y, v]); }
  if (!points.length) return "";
  const top = Math.max(...points.map((p) => p[1]), 1), X = (y) => ((y - from) / (to - from)) * (W - 2) + 1, Y = (v) => H - 1.5 - (v / top) * (H - 4);
  const colour = a.k === "pipeline" ? "#9D92D6" : "#5FAE8D", line = points.map((p) => `${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join("L");
  return `<svg width="${W}" height="${H}" aria-hidden="true"><path d="M${X(points[0][0])} ${H - 1.5}L${line}L${X(points.at(-1)[0])} ${H - 1.5}z" fill="${colour}" fill-opacity=".17"/><path d="M${line}" fill="none" stroke="${colour}" stroke-width="1.5" stroke-linejoin="round"/>` +
    `${a.loe && a.loe >= from && a.loe <= to ? `<line x1="${X(a.loe)}" x2="${X(a.loe)}" y1="1" y2="${H - 1}" stroke="#E07C65" stroke-dasharray="2 2"/>` : ""}${filed.length ? `<line x1="${X(filed.at(-1) + 0.5)}" x2="${X(filed.at(-1) + 0.5)}" y1="3" y2="${H - 1}" stroke="${EDGE}"/>` : ""}</svg>`;
}
function grades(e) {
  const has = GRADES.filter(([k]) => e?.[k]);
  return has.length ? `<span class="ev"${tip(`<b>What the inputs rest on</b>${pairs(GRADES.map(([k, c, words]) => [dot(c) + words, e[k] || 0]))}`)}>${has.map(([k, c]) => `<i style="flex:${e[k]};background:${c}"></i>`).join("")}</span>` : "<span></span>";
}
function event(a) {
  if (!a.nd) return '<span class="m">none dated</span>';
  const words = E(cap(a.nl || "Event"));
  return past(a.nd) ? `<span class="m"${tip(`<b>${words}</b> was due ${when(a.nd)}. The calendar still shows it as pending.`)}>was ${month(a.nd)}</span>`
    : `<span${tip(`<b>${words}</b>, ${when(a.nd)}`)}>${month(a.nd)}</span>`;
}
/** A figure in a narrow column: a currency whose sign is a word is named once, by the title. */
const cell = (v) => (D.cur.length > 1 ? mm(v, "") : mm(v)) || none;
function row(a, top) {
  const w = (v) => (Math.max(0, v || 0) / top) * 100, pipe = a.k === "pipeline";
  return `<button class="row ${pipe ? "pp" : ""} ${a.c ? "" : "off"}" data-as="${a.id}"><span class="nm el">${E(short(a.n))}</span><span class="bar"${a.c ? "" : tip("Drawn on a placeholder, so it is not counted in the value.")}>${a.pss > a.ps ? `<i style="width:${w(a.pss)}%;opacity:.28"></i>` : ""}<i style="width:${w(a.ps)}%"></i></span><span class="r">${px(a.ps, a.ps >= 1000 ? 0 : 2) || none}</span><span>${spark(a)}</span><span class="r">${cell(lastSales(a))}</span><span class="r">${cell(salesIn(a, S.yr))}</span>` +
    `<span class="r"${a.py ? tip(`${pipe ? "If approved. " : ""}Peak year ${a.py}`) : ""}>${cell(a.pk)}</span><span class="r"${a.od.display ? tip(`<b>Odds of approval</b><br>${E(a.od.display)}`) : ""}>${pipe ? pc(a.pos) : '<span class="m s ui">approved</span>'}</span><span class="r">${a.loe || none}</span><span class="el">${event(a)}</span>${grades(a.ev)}</button>`;
}
const header = () => `<div class="row hd">${COLUMNS().map(([k, words, f], i) => {
  const on = f && S.so === k, right = i > 1 && i < 9 && i !== 3 ? "r" : "";
  return !k ? `<span>${words}</span>` : `<button data-so="${k}" class="${right} ${k === "yr" ? "hot" : ""}" ${on ? `aria-sort="${S.dir < 0 ? "descending" : "ascending"}"` : ""}>${words}${on ? (S.dir < 0 ? " \u2193" : " \u2191") : ""}</button>`;
}).join("")}</div>`;
function rows(room) {
  const list = D.assets.filter((a) => S.f === "all" || kind(a) === S.f), value = COLUMNS().find((c) => c[0] === S.so && c[2])[2];
  const groups = ["marketed", "pipeline"].map((k) => sorted(list.filter((a) => kind(a) === k), value, S.dir)).filter((g) => g.length);
  const top = Math.max(...D.assets.map((a) => Math.max(a.ps || 0, a.pss || 0)), 0.01), fit = shares(groups.map((g) => g.length), room - groups.length);
  return groups.map((g, i) => {
    const pipe = g[0].k === "pipeline", sum = g.filter((a) => a.c).reduce((s, a) => s + (a.ps || 0), 0);
    return `<div class="row g"><b class="${pipe ? "pi" : "up"}">${pipe ? "Pipeline" : "Marketed"}</b><span>${g.length} ${g.length > 1 ? "assets" : "asset"}, ${px(sum)} a share${fit[i] < g.length ? `, top ${fit[i]} shown` : ""}</span>${pipe ? '<span class="m">faint bar: worth if it works</span>' : ""}</div>` + g.slice(0, fit[i]).map((a) => row(a, top)).join("");
  }).join("");
}

const TIMES = [["rev", "Sales"], ["fcf", "Free cash flow"], ["cum", "Cumulative cash"]];
export function assets(el, inputs) {
  const n = D.assets.length, few = n < 3, big = sorted(D.assets, (a) => a.ps, -1)[0], choose = (key, words) =>
    `<select class="dd" data-sel="${key}" aria-label="${words}">${Object.entries(MEASURE).map(([v, name]) => `<option value="${v}" ${S[key] === v ? "selected" : ""}>${words}: ${name}</option>`).join("")}</select>`;
  el.innerHTML = `<div class="h"><h2>Assets</h2>${D.cur.length > 1 ? `<span class="m s">sales in ${E(D.cur.trim())}</span>` : ""}${seg("av", [["table", "Table"], ["time", "Over time"], ["two", "Two measures"]], S.av)}${few ? "" : seg("f", [["all", "All"], ["marketed", "Marketed"], ["pipeline", "Pipeline"]], S.f)}` +
    `<div class="end">${S.av === "time" ? seg("tm", TIMES, S.tm) : S.av === "two" ? choose("x", "Across") + choose("y", "Up") : ""}${D.dev.rows.length ? drop("dev", "Trial costs") : ""}${D.others.length ? drop("others", "No forecast yet") : ""}${few ? "" : drop("all", `All ${n}`)}</div></div><div class="fill t"></div>`;
  const box = $$(".fill", el), W = box.clientWidth, H = box.clientHeight;
  if (S.av === "time") { overTime(box, W, H); return; }
  if (S.av === "two") { compared(box, W, H); return; }
  const R = rem();
  box.innerHTML = header() + rows(Math.max(6, Math.floor((H - 1.45 * R - 1) / (1.62 * R))));
  if (!few || !big) return;
  // One or two assets leave room: what the larger one's forecast rests on goes under them.
  box.insertAdjacentHTML("beforeend", `<div class="row g" style="margin-top:.6rem"><b>${E(short(big.n))}: what its forecast rests on</b><button class="m lk" data-as="${big.id}">open the asset</button></div><div id="few"></div>`);
  const under = $$("#few", box);
  if (!inputs) { under.innerHTML = '<p class="m none">Reading its inputs.</p>'; return; }
  under.innerHTML = inputs.slice(0, Math.max(2, Math.floor((H - under.offsetTop - 2) / (R * 1.65))))
    .map((q) => `<div class="row few"><span class="el">${E(inputName(q))}</span><span class="mo">${E(inputValue(q))}</span>${graded(q.e)}<span class="el m"${tip(E(q.s || "No source on file"))}>${E(q.s || "no source on file")}</span></div>`).join("");
}
const GRADE_CLASS = {filed: "e", measured: "e", published: "e", analogue: "p2", convention: "a", judgement: "a"};
export const graded = (e) => `<span><span class="tag ${GRADE_CLASS[e] || "z"}">${E(e || "ungraded")}</span></span>`;

const LINES = ["#5FAE8D", "#9D92D6", "#C98A4B", "#5B9BE6", "#D9B26B", "#E07C65", "#B9C5C6", "#4d8f9a"];
function overTime(box, W, H) {
  const F = D.years.forecast, now = F[0], years = [...new Set(D.years.reported.slice(-4).concat(F.filter((y) => y <= now + 20)))];
  const path = (a) => {
    let run = 0;
    const odds = S.ba === "weighted" ? a.pos ?? 1 : 1;
    return years.map((y) => {
      if (S.tm === "rev") { const v = salesIn(a, y); return v == null ? null : a.rep[y] != null ? v : v * odds; }
      const v = a.fcf[y - a.ys];
      if (v == null || y < a.ys) return null;
      run += v * odds;
      return S.tm === "cum" ? run : v * odds;
    });
  };
  const list = D.assets.filter((a) => a.c && (S.f === "all" || kind(a) === S.f)).map((a) => [a, path(a)]).sort((p, q) => Math.max(...q[1]) - Math.max(...p[1])).slice(0, 8);
  if (!list.length) { box.innerHTML = '<p class="m none">No counted asset of this kind has a forecast.</p>'; return; }
  const all = list.flatMap((q) => q[1]).filter((v) => v != null), hi = Math.max(...all, 0) * 1.05 || 1, lo = Math.min(0, ...all), step = nice((hi - lo) / 4.2);
  const R = rem(), left = R * 4.3, right = R * 9.5, y = (v) => 8 + ((hi - v) / (hi - lo)) * (H - 30), x = (i) => left + (i / (years.length - 1)) * (W - left - right);
  let o = "";
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) o += `<line x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}" stroke="${LINE}" stroke-dasharray="1 4"/><text x="${left - 7}" y="${y(v) + 4}" text-anchor="end">${Math.abs(v) > step / 9 ? axis(v) : "0"}</text>`;
  years.forEach((year, i) => { if (i % 2 === 0) o += `<text x="${x(i)}" y="${H - 5}" text-anchor="middle">${year}</text>`; });
  const edge = x(years.indexOf(now) - 0.5);
  o += `<line x1="${edge}" x2="${edge}" y1="4" y2="${H - 22}" stroke="${EDGE}" stroke-dasharray="2 3"/>`;
  list.forEach(([a, v], k) => {
    let d = "", on = false;
    v.forEach((q, i) => { if (q == null) on = false; else { d += `${on ? "L" : "M"}${x(i).toFixed(1)} ${y(q).toFixed(1)}`; on = true; } });
    const at = R * 1.1 + k * Math.min(R * 1.6, (H - 20) / list.length);
    o += `<path d="${d}" fill="none" stroke="${LINES[k]}" stroke-width="2" stroke-linejoin="round" ${a.k === "pipeline" ? 'stroke-dasharray="5 3"' : ""}/><g data-as="${a.id}" class="pick"><rect x="${W - right + 10}" y="${at - R * 0.55}" width="9" height="3" fill="${LINES[k]}"/><text class="u" x="${W - right + 24}" y="${at}" style="fill:#E8EDEA">${E(short(a.n).slice(0, 14))}</text></g>`;
  });
  box.innerHTML = `<svg width="${W}" height="${H}">${o}</svg>`;
}

/** Any two measures against each other, a log scale where the figures span a wide range. */
function compared(box, W, H) {
  const list = D.assets.filter((a) => S.f === "all" || kind(a) === S.f).map((a) => [a, measured(a, S.x), measured(a, S.y)]).filter((q) => q[1] != null && q[2] != null);
  if (!list.length) { box.innerHTML = '<p class="m none">Nothing to compare.</p>'; return; }
  const scale = (k, i) => {
    const v = list.map((q) => q[i]);
    let hi = Math.max(...v), lo = Math.min(...v);
    const log = ["value", "peak", "year", "fcfy"].includes(k) && lo > 0 && hi / lo > 40;
    if (log) lo = Math.max(lo, hi / 3000);
    else if (k === "chance") [lo, hi] = [0, 1];
    else if (k !== "loe") lo = Math.min(0, lo);
    if (hi === lo) hi = lo + 1;
    const f = log ? Math.log10 : (q) => q;
    return {log, at: (q) => (f(log ? Math.max(q, lo) : q) - f(lo)) / (f(hi) - f(lo)), value: (q) => (log ? 10 ** (f(lo) + q * (f(hi) - f(lo))) : lo + q * (hi - lo))};
  };
  const X = scale(S.x, 1), Y = scale(S.y, 2), R = rem(), left = R * 4.6, foot = R * 2.6, sx = (v) => left + R + X.at(v) * (W - left - R * 7), sy = (v) => H - foot - R - Y.at(v) * (H - foot - R * 3);
  let o = "";
  for (const q of [0, 0.5, 1]) {
    const at = H - foot - R - q * (H - foot - R * 3);
    o += `<text x="${left + R + q * (W - left - R * 7)}" y="${H - foot + R * 0.9}" text-anchor="middle">${asMeasured(X.value(q), S.x)}</text><text x="${left - 6}" y="${at + 4}" text-anchor="end">${asMeasured(Y.value(q), S.y)}</text><line x1="${left}" x2="${W}" y1="${at}" y2="${at}" stroke="${LINE}" stroke-dasharray="1 4"/>`;
  }
  o += `<text class="u" x="${W - 2}" y="${H - 4}" text-anchor="end">${MEASURE[S.x]}${X.log ? ", log scale" : ""}, dot size is $ a share</text>`;
  const top = Math.max(...list.map((q) => q[0].ps || 0), 1), size = (a) => 4 + Math.sqrt(Math.max(a.ps || 0, 0) / top) * R * 1.1;
  const taken = list.map(([a, u, v]) => [sx(u) - size(a) + 1, sy(v) - size(a) + 1, sx(u) + size(a) - 1, sy(v) + size(a) - 1, a.id]);
  for (const [a, u, v] of list.slice().sort((p, q) => (q[0].ps || 0) - (p[0].ps || 0))) {
    const cx = sx(u), cy = sy(v), r = size(a), colour = a.k === "pipeline" ? "#8B7FC7" : "#4C9A7A", words = short(a.n), at = [cx + r + 3, cy - 6, cx + r + 3 + words.length * R * 0.55, cy + 6];
    o += `<g data-as="${a.id}" class="pick"${tip(`<b>${E(words)}</b><br>${MEASURE[S.x]}: ${asMeasured(u, S.x)}<br>${MEASURE[S.y]}: ${asMeasured(v, S.y)}`)}><circle cx="${cx}" cy="${cy}" r="${r}" fill="${colour}" fill-opacity=".45" stroke="${colour}"/>`;
    if (at[2] < W + 4 && !taken.some((q) => q[4] !== a.id && q[0] < at[2] && q[2] > at[0] && q[1] < at[3] && q[3] > at[1])) {
      taken.push(at);
      o += `<text class="u" x="${cx + r + 3}" y="${cy + 4}" style="fill:#B9C5C6">${E(words)}</text>`;
    }
    o += "</g>";
  }
  box.innerHTML = `<svg width="${W}" height="${H}">${o}</svg>`;
}

/* ---------------------------------------------------------------- what a share is worth */
const STEP = {"Cash flow the balance sheet holds": "Already in net cash", "Dividends since the balance sheet": "Dividends since then",
  "Cost of raising the shortfall": "Cost of raising cash", "Tax on the whole profit": "Tax, whole company", "General and administrative": "Head office costs"};
const GRADED = {"Filed or measured": "Inputs filed, measured or published", "Analogue or range": "Inputs from a similar product", "Judgement or convention": "Inputs that are a convention or judgement"};
function why(step) {
  const {bs, anchor, price} = D.dates, r = D.research, on = (d) => (d ? ` of ${when(d)}` : "");
  return {
    Marketed: "Each medicine on the market at its own value: its cash flows discounted at its own rate.",
    Pipeline: "Each candidate at its odds of approval, less the trials it still has to pay for.",
    "Other sales": "Sales the company reports that no single product carries.",
    "Future research": r.launches_per_share == null ? "Launches the research budget should buy, less the budget itself."
      : `Launches the research budget should buy${r.first_launch_year ? ` from ${r.first_launch_year} on` : ""}, ${px(r.launches_per_share)}, less the budget itself, ${px(Math.abs(r.spend_per_share || 0))}.${r.said ? ` ${E(r.said)}.` : ""}`,
    "Rolled forward to today": `The sum is struck at ${when(anchor) || "the last year end"}. Each part grows at its own discount rate to the close${on(price)}.`,
    "Cash flow the balance sheet holds": `Cash the model earns up to the balance sheet${on(bs)} is already in net cash, so it is not counted twice.`,
    "Net cash or debt": `From the balance sheet${on(bs)}.`, "Other claims": "Claims other than debt, such as minority stakes and investments.",
    "Owed on deals": "Milestones and later payments still due on closed deals, at their odds.",
    "Dividends since the balance sheet": `Paid out between the balance sheet${on(bs)} and the close.`,
    "Cost of raising the shortfall": "What new shares would cost if cash runs short before the products pay for themselves.",
    "General and administrative": D.why["General and administrative"], "Plant and working capital": D.why["Plant and working capital"],
    "Tax on the whole profit": D.why["Tax on the whole profit"]}[step] || "";
}
export function value(el) {
  const list = D.value[S.vv].filter((q) => q.strong || Math.abs(q.v) >= 0.005), price = D.strip.price, total = D.strip.value, near = price != null && total > 0 && price < 1.7 * total;
  const run = steps(list, S.vv === "source"), hi = Math.max(...run.map((q) => q.hi), near ? price * 1.01 : 0, 0.01), lo = Math.min(0, ...run.map((q) => q.lo)), X = (v) => ((v - lo) / (hi - lo)) * 100;
  el.innerHTML = `<div class="h"><h2>What a share is worth</h2><div class="end">${seg("vv", [["source", "By source"], ["area", "By disease"], ["evidence", "By evidence"]], S.vv)}${D.remarks.length ? drop("remarks", "Notes") : ""}</div></div>` + run.map((q) => {
    const words = named(q.l), says = q.strong ? `<b>${px(q.v)} a share</b>${price == null ? "" : ` against a price of ${px(price)}`}`
      : `<b>${E(words)}, ${signed(q.v)}</b><br>${E(S.vv === "evidence" ? GRADED[words] || why(words) : why(words) || "The assets in this disease area.")}`;
    return `<div class="lv ${q.strong ? "sum" : ""}"${tip(says)}><span class="el">${E(STEP[words] || words)}</span><span class="run"><i style="left:${X(q.lo)}%;width:max(2px,${X(q.hi) - X(q.lo)}%);background:${q.strong ? "var(--text)" : q.h ? `repeating-linear-gradient(135deg,${q.c} 0 2px,${q.c}55 2px 5px)` : q.c}"></i>${q.strong && near ? `<i class="price" style="left:${X(price)}%"></i>` : ""}</span><span class="mo r fig">${q.strong || (S.vv === "source" && q.v > 0 && !q.s) ? px(q.v) : signed(q.v)}</span></div>`;
  }).join("") + (S.vv === "source" ? "" : '<p class="cap">Before company costs, cash and debt, which are under By source.</p>');
}

/* ---------------------------------------------------------------- what the price needs */
const EVIDENCE = {evidence: ["#4C9A7A", "evidence"], "partial evidence": ["#D9B26B", "part evidence"], assumption: ["#C4553B", "assumption"]};
const minus = (s) => String(s).replace(/-(?=[$\d])/g, "\u2212");
const needed = (q) => `<div class="lv nd"${tip(`<b>${E(short(q.l))}</b>: ${E(q.a)} in the model, ${E(q.b)} to reach the price.<br>Today's figure is ${EVIDENCE[q.g]?.[1] || "ungraded"}${q.ev ? ` (${E(q.ev)})` : ""}. ${E(q.basis || "")}`)}><span class="el"><i class="spot" style="background:${EVIDENCE[q.g]?.[0] || "#56656B"}"></i>${E(short(q.l))}</span><span class="tr"><i style="width:${Math.min(q.room, 1) * 100}%;background:${q.room > 1 ? "repeating-linear-gradient(135deg,#56656B 0 3px,#2E4249 3px 6px)" : "linear-gradient(90deg,#3d5862,#8fb0bb)"}"></i></span><span class="mo r s">${E(minus(q.a))} to ${E(minus(q.b.replace(" per R&D $", "")))}</span><span class="${q.room > 1 ? "m s" : "mo"} r">${q.room > 1 ? "over 100%" : pc(q.room)}</span></div>`;
export function need(el) {
  const n = D.need, title = "<h2>What the price needs</h2>";
  if (!n) { el.innerHTML = `<div class="h">${title}</div>${absent("breaks", "No single input reaches the price.")}`; return; }
  const list = n.rows.slice(0, 5), fails = [], one = /^If (.+) fails outright, .+ is worth (\$[\d,.]+) a share/.exec(n.say.at(-1) || "");
  if (one) fails.push(`${E(short(one[1]))} fails: <b class="mo">${one[2]}</b>`);
  for (const g of n.groups.filter((q) => q.x != null && q.m.length > 1).slice(0, 2)) {
    fails.push(`<span${tip(`<b>${E(g.g)}</b><br>${g.m.map((q) => E(short(q))).join(", ")}`)}>all of ${E(String(g.g).toLowerCase().replace("lp(a)", "Lp(a)"))} fail: <b class="mo">${px(g.x)}</b></span>`);
  }
  el.innerHTML = `<div class="h">${title}${list.length ? `<span class="m s el">one of these alone ${n.dir === "down" ? "brings us down" : "gets us"} to ${px(D.strip.price)}</span>` : ""}<div class="end">${n.rows.length > list.length ? drop("need", `All ${n.rows.length}`) : ""}</div></div>` +
    (list.map(needed).join("") || '<p class="m none">No single input reaches the price.</p>') + (fails.length ? `<p class="cap fails">If ${fails.join(". If ")}</p>` : "");
}

/* ---------------------------------------------------------------- fair value range */
const LENS = {sotp_wacc: "Discount rate, a point either way", sotp_fade: "Growth fades faster or slower", sotp_guidance: "Matched to company guidance",
  sotp_borrowed: "Analyst-set sales, 40% either way", sourced_corrections: "Recalibrated odds and peaks (test)", sotp_launch_record: "Research at its own record",
  sotp_research_variants: "Research read harder", pe_ntm: "Peers, price to earnings", ev_sales: "Peers, value to sales", precedents: "Takeover prices paid",
  targets: "Analysts' targets", range: "Share price, 52 weeks", takeover_bid: "Agreed cash bid"};
// The first to give way where the window is too short for every row. "More" holds them all.
const SPARE = ["sotp_launch_record", "sotp_research_variants", "sourced_corrections", "sotp_fade", "precedents", "ev_sales", "sotp_guidance", "sotp_borrowed"];
/** As many of the ways of reading the value as `room` rows hold, in their own order. */
export function fitting(list, room) {
  const over = list.length - Math.max(3, room), out = SPARE.filter((k) => list.some((q) => q.k === k)).slice(0, Math.max(0, over));
  return list.filter((q) => !out.includes(q.k));
}
export function range(el) {
  const s = D.strip;
  let list = D.lens;
  el.innerHTML = `<div class="h"><h2>Fair value range</h2><span class="s n ky"><i class="k1"></i>price <i class="k2"></i>Novatalis today</span><span class="m s n"></span><div class="end">${drop("more", "More")}</div></div><div class="fill"></div>`;
  const box = $$(".fill", el), W = box.clientWidth, H = box.clientHeight;
  if (!list.length) { box.innerHTML = absent("fair", "No range could be built."); return; }
  if (W < 50 || H < 30) return;
  list = fitting(D.lens, Math.floor(H / (rem() * 0.98)));
  if (list.length < D.lens.length) el.querySelector(".h .m").textContent = `${list.length} of ${D.lens.length}`;
  const marks = [s.price, s.value].filter((v) => v != null), hi = Math.max(...list.map((q) => q.hi), ...marks) * 1.02, least = Math.min(...list.map((q) => q.lo), ...marks), lo = least * (least > 0 ? 0.9 : 1.05);
  const R = rem(), left = R * 16.2, right = R * 7.6, X = (v) => left + ((v - lo) / (hi - lo)) * (W - left - right), h = Math.min((H - 2) / list.length, R * 3.2), places = hi < 100 ? 2 : 0, ends = hi < 20 ? 1 : 0;
  let o = "";
  list.forEach((q, i) => {
    const y = i * h + h / 2, ours = String(q.k).startsWith("sotp"), colour = ours ? "#4C9A7A" : q.k === "sourced_corrections" ? "#C98A4B" : q.k === "targets" ? "#5B9BE6" : "#6D7D85";
    o += `<g${tip(`<b>${E(LENS[q.k] || cap(q.l))}</b>: ${px(q.lo, places)} to ${px(q.hi, places)}${q.m == null ? "" : `, middle ${px(q.m, places)}`}${q.cmp === false ? "<br>Shown, not compared: our sales rest on the same analysts." : ""}<br>${E(q.b)}`)}><rect x="0" y="${i * h}" width="${W}" height="${h}" fill="transparent"/>${i ? `<line x1="0" x2="${W}" y1="${i * h}" y2="${i * h}" stroke="#17242A"/>` : ""}<text class="u" x="0" y="${y + 4}" style="fill:#B9C5C6">${E(LENS[q.k] || cap(q.l))}</text><rect x="${X(q.lo)}" y="${y - R * 0.33}" width="${Math.max(X(q.hi) - X(q.lo), 2)}" height="${R * 0.66}" rx="2" fill="${colour}" fill-opacity="${ours ? 0.85 : 0.6}"/>` +
      `${q.m != null ? `<line x1="${X(q.m)}" x2="${X(q.m)}" y1="${y - R * 0.45}" y2="${y + R * 0.45}" stroke="#E8EDEA" stroke-opacity=".8"/>` : ""}<text x="${W - 3}" y="${y + 4}" text-anchor="end">${px(q.lo, ends).replace("$", "")} to ${px(q.hi, ends).replace("$", "")}</text></g>`;
  });
  const line = (v, style) => (v == null ? "" : `<line x1="${X(v)}" x2="${X(v)}" y1="0" y2="${list.length * h}" stroke-width="1.6" pointer-events="none" ${style}/>`);
  box.innerHTML = `<svg width="${W}" height="${H}">${o}${line(s.price, 'stroke="#D9B26B" stroke-dasharray="4 3"')}${line(s.value, 'stroke="#E8EDEA"')}</svg>`;
}

/* ---------------------------------------------------------------- what drops down over a column */
const table = (heads, body) => `<table><thead><tr>${heads.map(([words, right]) => `<th class="${right ? "r" : ""}">${words}</th>`).join("")}</tr></thead><tbody>${body.join("")}</tbody></table>`;
const td = (v, right) => `<td class="${right ? "r" : ""}">${v ?? ""}</td>`;
const METRIC = {PriceTarget: "Analysts' target", EPS: "Earnings a share", Revenue: "Sales", ProductSales: "Product sales", RevenueGrowth: "Sales growth"};
/** {title, html, side, whole}: ``whole`` fills its column, any other opens under its button. */
export const DROPS = {
  all: () => ({title: `All ${D.assets.length} assets`, side: "left", whole: true, html: `<div class="t">${header()}${rows(999)}</div>`}),
  others: () => ({title: "Assets with no forecast yet", side: "left", html: `<div class="opts">${D.others.map((a) => `<button data-old="${a.id}">${E(a.n)}</button>`).join("")}</div>`}),
  need: () => ({title: "Every input that could reach the price alone", side: "right", html: D.need.rows.map(needed).join("")}),
  remarks: () => ({title: "Notes on the value", side: "right", whole: true, html: D.remarks.map((q) => `<p class="rk">${E(q)}</p>`).join("")}),
  more: () => ({title: "More ways of reading the value", side: "right", html: `<div class="opts">${[D.lens.length ? ["lens", "How each range is built"] : null, D.ira.length ? ["ira", "Medicare prices"] : null].filter(Boolean).map(([k, words]) => `<button data-dd="${k}">${words}</button>`).join("")}<button data-peers>Peer multiples</button></div>`}),
  lens: () => ({title: "How each range is built", side: "right", whole: true, html: table([["Range"], ["Low", 1], ["Middle", 1], ["High", 1], ["Built from"]],
    D.lens.map((q) => `<tr>${td(E(LENS[q.k] || cap(q.l)))}${td(px(q.lo), 1)}${td(px(q.m), 1)}${td(px(q.hi), 1)}${td(`<span class="m">${E(q.b)}</span>`)}</tr>`))}),
  ira: () => ({title: "Medicare negotiated prices", side: "right", html: table([["Drug"], ["Applies from"], ["Price, 30 days", 1], ["Cut to the ceiling", 1], ["In force"]],
    D.ira.map((q) => `<tr>${td(E(cap(String(q.drug).toLowerCase())))}${td(q.ipay)}${td(q.mfp_30des ? px(q.mfp_30des) : "not set", 1)}${td(q.ceiling_cut ? pc(q.ceiling_cut) : "\u00b7", 1)}${td(q.in_force ? "yes" : "not yet")}</tr>`))}),
  dev: () => ({title: "Cost to reach each gate", side: "left", html: table([["Asset"], ["Next gate"], ["Date"], ["Odds", 1], ["Cost", 1], ["If it works, a share", 1], ["Expected, a share", 1], ["Cost, a share", 1], ["Net, a share", 1]],
    sorted(D.dev.rows, (q) => q.net, -1).map((q) => `<tr${q.basis ? tip(E(q.basis)) : ""}>${td(E(short(q.n)))}${td(E(q.gate))}${td(when(q.date) || '<span class="m">none dated</span>')}${td(pc(q.p), 1)}${td(q.cost == null ? '<span class="m">no free data</span>' : mm(q.cost), 1)}${td(px(q.win), 1)}${td(px(q.ev), 1)}${td(px(q.cps), 1)}${td(px(q.net), 1)}</tr>`)) +
    `<p class="cap note">${E(D.dev.say || "")}${D.dev.refused.length ? ` Not costed: ${E(D.dev.refused.map((q) => short(q.n)).join(", "))}.` : ""}</p>`}),
  street: () => ({title: "Guidance and analysts", side: "left", html: guidance()}),
};
function guidance() {
  const g = D.split?.ok ? D.split : null, blank = '<span class="m">\u00b7</span>';
  const say = (q, v, cur) => (q.metric === "Revenue" || q.metric === "ProductSales" ? mm(v / 1e6, cur) : q.metric === "RevenueGrowth" ? `${sign(v)}${fix(v, 1)}%` : px(v, 2, cur));
  const side = (q, s) => (s ? `${say(q, s.value, s.cur)}${s.low != null && s.high != null && s.low !== s.high ? ` <span class="m">${say(q, s.low, s.cur)} to ${say(q, s.high, s.cur)}</span>` : ""}` : blank);
  const body = D.street.map((q) => {
    let ours = q.mine != null ? say(q, q.mine, "$") : null;
    if (q.metric === "PriceTarget") ours = px(D.rating.forward_12m) || null;
    if (q.metric === "Revenue" && g && q.period === "FY" + g.year) ours = mm(g.expected);
    const words = (q.g || {}).note || (q.st || {}).note || "", cut = words.length > 100 ? words.slice(0, 95).replace(/\s\S*$/, "") + " \u2026" : words;
    return `<tr${words ? tip(E(words)) : ""}>${td(`<span class="n">${E(METRIC[q.metric] || q.metric)}</span>`)}${td(q.period === "12M" ? '<span class="n">12 months</span>' : E(String(q.period).replace("FY", "")))}${td(q.rep ? say(q, q.rep.value, q.rep.cur) : "", 1)}${td(ours ?? blank, 1)}${td(side(q, q.g), 1)}${td(side(q, q.st), 1)}${td(`<span class="m">${E(cut)}</span>`)}</tr>`;
  });
  const m = g?.modelled, sum = m ? (m.products || 0) + (m.run_rate || 0) + (m.lines || 0) + (m.pipeline_risked || 0) : null;
  return table([["Measure"], ["Period"], ["Reported", 1], ["Novatalis", 1], ["Company guidance", 1], ["Analysts", 1], ["Source note"]], body) +
    (g && g.expected != null ? `<p class="cap note">Our ${g.year} figure is the forecast (${mm(sum)})${g.unmodelled_prior_year ? ` plus ${mm(g.unmodelled_prior_year)} of ${g.year - 1} sales no product or line carries` : ""}${g.gap_pct == null ? "" : `, ${spc(g.gap_pct, 1)} against guidance`}.${g.matched_equity == null ? "" : ` Matched to guidance exactly, a share is worth ${px(g.matched_equity)}.`}</p>` : "");
}
