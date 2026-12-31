// One asset over the whole window: its forecast by year with sliders, how its cash comes to
// a value, what moves it, and everything behind it. It opens at once on what the page
// already holds and fills as the reads come back.
import {rem, say} from "./frame.js";
import {D, E, cap, short, fix, sign, px, signed, mm, axis, pc, when, past, nice, kept, cashSteps, scaleTo, inputName, inputValue, ranked, slid, linked} from "./core.js";
import {tip, pairs, dot, seg, graded} from "./panels.js";

const $$ = (s, e = document) => e.querySelector(s);
/** The open asset: id, a (its row on the page), x (its own reads), the case it is read in,
 * the chart and list showing, the sliders moved and what they came to. */
export let C = null;
const held = new Map();                         // answers already here, by asset and case
const key = (id, scenario) => `${id}|${scenario}`;
export const forget = () => { held.clear(); };

export function open(id, scenario = "base") {
  const a = D.assets.find((q) => q.id === id);
  if (!a) return false;
  C = {id, a, scenario, x: null, k: 1, plot: "rev", tab: "in", moved: {}, answer: null, asking: false, saving: null};
  const x = held.get(key(id, scenario));
  if (x) take(x, true); else say({card: id, scenario});
  draw();
  return true;
}
export function shut() { C = null; $$("#cc").hidden = true; $$("#cc").innerHTML = ""; }

/** Take what Python sent. A read of an asset since closed is kept for the next opening. */
export function take(card, quiet = false) {
  if (!card?.id) return;
  held.set(key(card.id, card.scenario), card);
  if (!C || card.id !== C.id || card.scenario !== C.scenario) return;
  C.x = card;
  // The page's value against the asset's own, held at the base case for the other two.
  if (card.scenario === "base") C.k = scaleTo(C.a, card);
  if (card.varied !== undefined && same(card.varied?.for, C.moved)) { C.answer = card.varied; C.asking = false; }
  if (!quiet) draw();
  if (waiting() && !document.hidden) say({card: card.id, scenario: card.scenario, again: true});
}
/** Whether the open card is still short of something, which it asks for itself. */
export const waiting = () => !!C && (!C.x || !!C.x.late?.length);
const same = (p, q) => { const k = Object.keys(p || {}); return k.length === Object.keys(q).length && k.every((n) => p[n] === q[n]); };

const MOVES = {"LOE year": "Exclusivity end", "probability of success": "Odds of approval", "year-one erosion": "Lost in year one"};
const worth = () => (C.x?.ps == null || C.scenario === "base" ? C.a.ps : C.x.ps * C.k);

export function draw() {
  const {a, x} = C, pipe = a.k === "pipeline", price = D.strip.price, box = $$("#cc"), ps = worth();
  const keep = $$("#c4 .fill", box)?.scrollTop || 0, focus = document.activeElement?.dataset?.lever;
  const fig = (b, words, cls = "", says = "") => `<div${says ? tip(says) : ""}><b class="${cls}">${b}</b><span>${words}</span></div>`;
  const gone = a.nd && past(a.nd), next = a.nl ? E(a.nl.replace(/^(Phase|Readout|Approval|Filing|Launch)/, (w) => w.toLowerCase())) : "next event";
  const cases = x?.ranged ? `<div class="cs">${seg("scenario", [["base", "Base"], ["bear", "Bear"], ["bull", "Bull"]], C.scenario)}</div>` : "";
  box.hidden = false;
  box.innerHTML = `<div class="cc" role="document" aria-label="${E(short(a.n))}" style="--c:${pipe ? "#8B7FC7" : "#4C9A7A"}"><div class="hd1"><div><h2 class="nn">${E(short(a.n))}</h2><div class="s ${pipe ? "pi" : "up"}">${pipe ? "Pipeline" : "Marketed"}<span class="m">, ${E(a.area || "no disease area on file")}</span></div></div>
  <select class="dd" data-pick aria-label="Another asset">${D.assets.map((q) => `<option value="${q.id}" ${q.id === a.id ? "selected" : ""}>${E(short(q.n))}</option>`).join("")}</select>${cases}
  <div class="figs">${fig(px(ps) || "\u00b7", "a share at our odds", pipe ? "pi" : "up")}${price && ps != null ? fig(pc(ps / price, 1), "of the price") : ""}${pipe && a.pss != null && C.scenario === "base" ? fig(px(a.pss), "if it works") : ""}${a.pk ? fig(mm(a.pk), `peak sales, ${a.py}`) : ""}${pipe ? fig(E(a.od.short || pc(a.pos)), "odds of approval", "", a.od.display ? E(a.od.display) : "") : ""}${fig(a.loe || "\u00b7", "exclusive to")}${x?.wacc ? fig(pc(x.wacc, 2), "discount rate") : ""}${fig(a.nd ? (gone ? "was " : "") + when(a.nd) : "none dated", next, a.nd && !gone ? "flag" : "")}</div><button class="x" data-close>Close</button></div>
  <div class="grid"><section class="p" id="c1"></section><div class="stack"><section class="p" id="c2"></section><section class="p" id="c3"></section></div><section class="p" id="c4"></section></div></div>`;
  if (!x) {
    $$("#c1").innerHTML = '<p class="m none">Opening the asset.</p>';
    for (const k of ["#c2", "#c3", "#c4"]) $$(k).innerHTML = '<p class="m none">\u00a0</p>';
  } else if (x.failed) {
    $$("#c1").innerHTML = '<div class="h"><h2>This did not load</h2></div><p class="rk">Close it and open it again to ask once more.</p>';
    held.delete(key(C.id, C.scenario));
  } else if (x.missing) {
    $$("#c1").innerHTML = `<div class="h"><h2>No forecast in this case</h2></div><p class="rk">Still needed: ${E(x.missing.map((q) => String(q).replace(/_/g, " ")).join(", "))}.</p>`;
    lists();
  } else { time(); worked(); moves(); lists(); }
  const fill = $$("#c4 .fill", box);
  if (fill) fill.scrollTop = keep;
  if (focus) $$(`[data-lever="${focus}"]`, box)?.focus({preventScroll: true});
}

/* ---------------------------------------------------------------- the asset over time */
const PLOTS = [["rev", "Sales"], ["fcff", "Free cash flow"], ["cum", "Cumulative cash"], ["costs", "Costs"], ["pat", "Patients"]];
const COSTS = [["cogs", "Cost of goods", "#C98A4B"], ["sga", "Selling and admin", "#8B7FC7"], ["rd", "R&D", "#4C9A7A"], ["royalty", "Royalty", "#5B9BE6"],
  ["other", "Other", "#56656B"], ["tax", "Tax", "#D9B26B"]];
const some = (list) => (list || []).some((v) => v);
export function time() {
  const {a, x} = C, off = some(x.treated) || some(x.starts) ? {} : {pat: "Not built from patients"}, label = {"Odds of approval": "Odds"}, part = x.shares ? kept(a, x) : 1;
  $$("#c1").innerHTML = `<div class="h"><h2>Over time</h2>${seg("plot", PLOTS, C.plot, off)}<div class="end s m">${[C.plot === "rev" && a.k === "pipeline" && "if approved", C.plot !== "cum" && C.plot !== "pat" && part < 0.9995 && `the whole product, ours is ${pc(part)}`].filter(Boolean).join(", ")}</div></div><div class="fill"></div>` +
    (x.sliders.length ? `<div class="lab">${x.sliders.map((s) => {
      const v = C.moved[s.k] ?? s.at;
      return `<label>${E(a.k === "pipeline" ? s.n : label[s.n] || s.n)}<b class="${v !== s.at ? "flag" : ""}">${slid(v, s.f)}</b><input type="range" min="${s.lo}" max="${s.hi}" step="any" value="${v}" data-lever="${s.k}" aria-label="${E(s.n)}"></label>`;
    }).join("")}<div class="tried"><div class="mo r" id="tried"></div><button id="undo" class="r"></button></div></div>` : "");
  plot();
  tried();
}
/** The value the sliders come to, beside them. */
function tried() {
  const at = $$("#tried"), undo = $$("#undo");
  if (!at) return;
  const moved = Object.keys(C.moved).length > 0, v = moved && C.answer?.ps != null ? C.answer.ps * C.k : null, now = worth();
  at.innerHTML = !moved ? px(now) : C.asking ? '<span class="m">working it out</span>' : v == null ? '<span class="m">no value</span>'
    : `<span class="flag">${px(v)}</span> <span class="${v < now ? "down" : "up"}">${signed(v - now)}</span>`;
  undo.textContent = moved ? "back to our case" : "move one to try it";
  undo.disabled = !moved;
}
function plot() {
  const {a, x} = C, box = $$("#c1 .fill"), W = box.clientWidth, H = box.clientHeight, years = x.years, R = rem(), kindOf = C.plot;
  if (W < 50 || H < 50) return;
  const filed = kindOf === "rev" ? Object.entries(a.rep || {}).map(([y, v]) => [+y, v]).filter((q) => q[0] < years[0]) : [];
  let line = null, stack = null, alt = null;
  if (kindOf === "rev") { line = x.rev; alt = C.asking ? null : C.answer?.rev; }
  else if (kindOf === "fcff") { line = x.pnl.fcff; alt = C.asking ? null : C.answer?.fcff; }
  else if (kindOf === "cum") {
    // The company's own part: the read keeps the owner's, which a partner's page restates.
    let run = 0;
    const part = x.share != null && x.share < 1 ? kept(a, x) : 1, over = x.share != null && x.share < 1 ? part / x.share : 1;
    line = x.cash ? x.cash.map((v) => v && v * over) : x.pnl.fcff.map((v) => (run += (v || 0) * part));
  }
  else if (kindOf === "pat") line = some(x.treated) ? x.treated : x.starts;
  else { stack = COSTS.filter(([k]) => (x.pnl[k] || []).some((v) => v > 0)); line = years.map((_, i) => stack.reduce((s, [k]) => s + Math.max(x.pnl[k][i] || 0, 0), 0)); }
  if (C.plot === "fcff" && alt?.length !== line.length) alt = null;
  const lab = filed.map((q) => q[0]).concat(years), v = filed.map((q) => q[1]).concat(line), from = filed.length;
  if (kindOf === "rev") years.forEach((y, i) => { if (a.rep[y] != null) v[from + i] = a.rep[y]; });
  const split = kindOf === "rev" ? lab.filter((y) => y <= (D.years.reported.at(-1) ?? 0) && a.rep[y] != null).length : 0;
  const hi = Math.max(...v.map((q) => q || 0), ...(alt || [0]), 1e-6) * 1.1, lo = Math.min(0, ...v.map((q) => q || 0), ...(alt || [0])) * 1.1, step = nice((hi - lo) / 4.4);
  const left = R * 4.4, foot = R * 1.7, top = R * 1.5, y = (q) => top + ((hi - q) / (hi - lo)) * (H - foot - top), wide = (W - left) / lab.length, bar = Math.min(wide * 0.72, 44), X = (i) => left + i * wide + wide / 2;
  const people = kindOf === "pat", say = people ? (q) => (q >= 1e6 ? fix(q / 1e6, 1) + "m" : q >= 1e3 ? fix(q / 1e3, q < 1e4 ? 1 : 0) + "k" : fix(q, 0)) : (q) => mm(q);
  const unit = hi >= 1000 || lo <= -1000 ? 1000 : 1, over = (q) => (people ? say(q) : sign(q) + fix(q / unit, unit > 1 && Math.abs(q) < 9950 ? 1 : 0));
  let o = "";
  for (let q = Math.ceil(lo / step) * step; q <= hi; q += step) {
    const zero = Math.abs(q) < step / 9;
    o += `<line x1="${left}" x2="${W}" y1="${y(q)}" y2="${y(q)}" stroke="#24363c" ${zero ? "" : 'stroke-dasharray="1 4"'}/><text x="${left - 7}" y="${y(q) + 4}" text-anchor="end">${zero ? "0" : people ? say(q) : axis(q)}</text>`;
  }
  if (split) {
    const z = left + split * wide;
    o += `<line x1="${z}" x2="${z}" y1="0" y2="${H - foot}" stroke="#4d646d" stroke-dasharray="2 3"/><text class="u" x="${z - 6}" y="${R * 0.85}" text-anchor="end">reported</text><text class="u" x="${z + 6}" y="${R * 0.85}">forecast</text>`;
  }
  if (kindOf === "rev" && x.loe && lab.includes(x.loe)) {
    const z = X(lab.indexOf(x.loe));
    o += `<line x1="${z}" x2="${z}" y1="${R * 1.2}" y2="${H - foot}" stroke="#E07C65" stroke-dasharray="3 3" pointer-events="none"/><text class="u halo" x="${Math.max(left + R * 3.6, Math.min(z, W - R * 3.6))}" y="${R * 0.85}" text-anchor="middle" style="fill:#E07C65">exclusivity ends</text>`;
  }
  const colour = a.k === "pipeline" ? "#8B7FC7" : "#4C9A7A";
  lab.forEach((year, i) => {
    const z = v[i] || 0;
    let g = "", words = "";
    if (stack) {
      let run = 0;
      for (const [k, , c] of stack) {
        const q = Math.max(x.pnl[k][i] || 0, 0);
        g += `<rect x="${X(i) - bar / 2}" y="${y(run + q)}" width="${bar}" height="${Math.max(y(run) - y(run + q) - 0.5, 0)}" fill="${c}"/>`;
        run += q;
      }
      words = pairs(stack.map(([k, n, c]) => [dot(c) + E(n), mm(x.pnl[k][i] || 0)]));
    } else g = `<rect x="${X(i) - bar / 2}" y="${Math.min(y(z), y(0))}" width="${bar}" height="${Math.max(Math.abs(y(z) - y(0)), 0.8)}" fill="${i < split ? "#6D7D85" : z < 0 ? "#C4553B" : colour}" rx="1.5" ${alt && i >= from ? 'opacity=".45"' : ""}/>`;
    if (alt && i >= from) words += `<br>Your case: ${say(alt[i - from] || 0)}`;
    o += `<g${tip(`<b>${year}: ${say(z)}${people ? " patients" : ""}</b>${words}`)}><rect x="${left + i * wide}" y="0" width="${wide}" height="${H}" fill="transparent"/>${g}<text x="${X(i)}" y="${H - 3}" text-anchor="middle">${wide > R * 2.6 ? year : "'" + String(year).slice(2)}</text>${z && !(alt && i >= from) && (wide > R * 2.5 || i % 2 === 0) ? `<text class="halo" x="${X(i)}" y="${Math.min(y(z), y(0)) - 4}" text-anchor="middle">${over(z)}</text>` : ""}</g>`;
  });
  if (alt) o += `<path d="M${alt.map((q, i) => X(i + from).toFixed(1) + " " + y(q || 0).toFixed(1)).join("L")}" fill="none" stroke="#D9B26B" stroke-width="2.2" pointer-events="none"/>`;
  // Under a moved case the bars give up their figures and each case keeps its highest.
  if (alt) {
    const peak = (q, c) => { const i = q.indexOf(Math.max(...q)); return `<text class="halo" x="${X(i + from)}" y="${y(q[i]) - 6}" text-anchor="middle" style="fill:${c}">${over(q[i])}</text>`; };
    o += peak(alt.map((q) => q || 0), "#D9B26B");
    if (Math.max(...alt) > Math.max(...line) * 1.12) o += peak(line.map((q) => q || 0), "var(--text)");
  }
  if (stack) $$("#c1 .end").innerHTML = `<span class="lg">${stack.map(([, n, c]) => `<span><i style="background:${c}"></i>${E(n)}</span>`).join("")}</span>`;
  box.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${E(PLOTS.find((q) => q[0] === kindOf)[1])} by year">${o}</svg>`;
}

/** A slider on the move: its own figure only. Let go, the terminal works the case out. */
export function slide(input, done) {
  const s = C?.x?.sliders?.find((q) => q.k === input.dataset.lever);
  if (!s) return;
  let v = Math.round((+input.value - s.at) / s.step) * s.step + s.at;       // steps from our own figure
  v = +Math.max(s.lo, Math.min(s.hi, v)).toFixed(4);
  if (v === s.at) delete C.moved[s.k]; else C.moved[s.k] = v;
  const b = input.parentElement.querySelector("b");
  b.textContent = slid(v, s.f);
  b.className = v !== s.at ? "flag" : "";
  if (!done) return;
  C.answer = null;
  C.asking = Object.keys(C.moved).length > 0;
  if (C.asking) say({vary: {id: C.id, scenario: C.scenario, moved: {...C.moved}}});
  tried();
  plot();
}
export function undo() { C.moved = {}; C.answer = null; C.asking = false; time(); say({vary: {id: C.id, scenario: C.scenario, moved: {}}}); }
export function read(scenario) {
  C.scenario = scenario;
  Object.assign(C, {moved: {}, answer: null, asking: false, x: null});
  const x = held.get(key(C.id, scenario));
  if (x) take(x, true); else say({card: C.id, scenario});
  draw();
}

/* ---------------------------------------------------------------- from cash to value */
function worked() {
  const {a, x} = C, list = cashSteps({...a, ps: worth()}, C.scenario === "base" ? x : {...x, ps: null});
  let run = 0;
  const rows = list.map((q) => { const at = run; run += q[1]; return [...q, Math.min(at, run), Math.max(at, run)]; });
  const hi = Math.max(...rows.map((q) => q[5]), 0.01), lo = Math.min(0, ...rows.map((q) => q[4])), X = (v) => ((v - lo) / (hi - lo)) * 100;
  $$("#c2").innerHTML = '<div class="h"><h2>From cash to value</h2><span class="m s">$ a share</span></div>' + (rows.map((q, i) =>
    `<div class="lv"${tip(`<b>${E(q[0])}</b><br>${E(q[3])}`)}><span class="el">${E(q[0])}</span><span class="run"><i style="left:${X(q[4])}%;width:max(2px,${X(q[5]) - X(q[4])}%);background:${q[2]}"></i></span><span class="mo r fig">${i ? signed(q[1]) : px(q[1])}</span></div>`).join("") ||
    `<p class="m none">${x.late.includes("verdict") ? "Still being worked out." : "No share count on file, so nothing is stated a share."}</p>`) +
    `<div class="lv sum"><span>${a.k === "pipeline" ? "Worth at our odds" : "Worth a share"}</span><span></span><span class="mo r fig">${px(worth())}</span></div>`;
}

/* ---------------------------------------------------------------- what moves it */
const SETS = {A: ["built from patients and price", "e"], B: ["the company's guidance", "e"], C: ["an analyst's figure", "p2"], D: ["reported sales, grown", "z"], E: ["a proxy", "a"]};
function moves() {
  const {a, x} = C, ps = (v) => (x.shares ? ((v * 1e6) / x.shares) * C.k : 0), list = x.shares ? x.moves.slice(0, 6) : [];
  const m = Math.max(...list.map((q) => Math.max(Math.abs(ps(q.lo)), Math.abs(ps(q.hi)))), 0.001), g = x.gate;
  const name = (l) => (l === "probability of success" && a.k !== "pipeline" ? "Odds" : cap(MOVES[l] || l));
  const drug = D.ira.filter((q) => q.drug === short(a.n).toUpperCase());
  $$("#c3").innerHTML = `<div class="h"><h2>What moves it</h2><span class="m s el">$ a share, each input a step either way</span></div>` + (list.map((q) => {
    const lo = Math.min(ps(q.lo), ps(q.hi), 0), hi = Math.max(ps(q.lo), ps(q.hi), 0), step = String(q.step || "").replace(" either way", "");
    return `<div class="lv mv"${tip(`<b>${E(name(q.l))}</b>, ${E(q.step)}`)}><span class="el">${E(name(q.l))} <span class="m s">${E(step)}</span></span><span class="mo r down">${signed(lo)}</span><span class="run"><i style="right:50%;width:${(-lo / m) * 50}%;background:#C4553B"></i><i style="left:50%;width:${(hi / m) * 50}%;background:#4C9A7A"></i></span><span class="mo up">${signed(hi)}</span></div>`;
  }).join("") || `<p class="m none">${x.late.includes("verdict") ? "Still being worked out." : "Nothing to show."}</p>`) +
  (g?.win != null ? `<div class="h sub"><h2>Next gate</h2><span class="el">${E(g.label)}${g.date ? `, <span class="${past(g.date) ? "m" : "flag"}">${past(g.date) ? "was due " : ""}${when(g.date)}</span>` : ""}</span></div><div class="figs"><div><b class="up">${px(g.win * C.k)}</b><span>if it works</span></div><div><b>${px(worth())}</b><span>today</span></div><div><b class="down">${px(g.lose * C.k)}</b><span>if it fails</span></div>${g.odds ? `<div><b>${E(String(g.odds).replace(" (stated, no sampling interval)", ""))}</b><span>odds it works</span></div>` : ""}</div>` : "") +
  drug.map((q) => `<p class="cap note">Medicare's negotiated price applies from ${q.ipay}${q.mfp_30des ? `, ${px(q.mfp_30des)} for 30 days` : ", not set yet"}.</p>`).join("") +
  (x.prov.length ? `<div class="h sub"><h2>What sets its sales</h2></div><div class="sets">${x.prov.slice(0, 8).map((q) => {
    const [words, tone] = SETS[q.class] || ["ungraded", "z"], part = q.part === "base" ? "" : q.part;
    return `<div${tip(`${E(cap(q.why || words))}.${q.weight == null ? "" : `<br>${pc(q.weight)} of its value rests on this part.`}`)}><span class="tag ${tone}">${words}</span><span class="s el">${E(part)}${/^built from/.test(q.why || "") ? "" : (part ? ": " : "") + E(q.why)}</span></div>`;
  }).join("")}</div>` : "");
}

/* ---------------------------------------------------------------- everything behind it */
const LINES = [["revenue", "Sales"], ["cogs", "Cost of goods"], ["sga", "Selling and admin"], ["rd", "R&D"], ["royalty", "Royalty"], ["other", "Other costs"],
  ["ebit", "Operating profit"], ["tax", "Tax"], ["fcff", "Free cash flow"]];
const AXIS = {wacc: "Discount rate", loe_year: "Exclusivity ends", erosion_year1_pct: "Sales lost in year one", franchise_growth_pct: "Franchise growth",
  net_price_per_patient: "Net price a patient", revenue_growth_pct: "Near-term growth", penetration_peak_pct: "Peak share of patients", sales_scale: "Yearly sales"};
/** A basis that says only that the figure was stated says nothing. */
const said = (s) => (/^stated\.?$/i.test(s || "") ? null : s);
const source = (html) => `<div class="more" data-more>${html}</div>`;
const LISTS = {
  in: (x) => `<table><thead><tr><th>Input</th><th class="r">Value</th><th>Rests on</th><th>Source</th><th>Note</th><th>Updated</th></tr></thead><tbody>${ranked(x.inputs).map((q) =>
    `<tr><td>${E(inputName(q))}</td><td class="r">${E(inputValue(q))}</td><td>${graded(q.e)}</td><td class="src wd">${source(linked(q.s, x.cik) || '<span class="m">no source on file</span>')}</td><td class="src m wn">${source(linked(q.n, x.cik))}</td><td class="n m">${when(q.at)}</td></tr>`).join("")}</tbody></table>`,
  pl: (x) => `<table><thead><tr><th>${E(D.cur.trim())}mm</th>${x.years.map((y) => `<th class="r">${y}</th>`).join("")}</tr></thead><tbody>${LINES.filter(([k]) => some(x.pnl[k])).map(([k, words]) =>
    `<tr class="${/revenue|ebit|fcff/.test(k) ? "hv" : ""}"><td>${E(words)}</td>${x.pnl[k].map((v) => `<td class="r">${v == null ? "" : sign(v) + fix(v, 0)}</td>`).join("")}</tr>`).join("")}</tbody></table>`,
  gr: (x) => {
    const say = (v, k) => (/price/.test(k) ? D.cur + Math.round(v * 1e6).toLocaleString("en-GB") : k === "loe_year" ? v : k === "sales_scale" ? "\u00d7" + fix(v, 2) : pc(v, k === "erosion_year1_pct" ? 0 : 1)), name = (k) => AXIS[k] || cap(String(k).replace(/_pct$/, "").replace(/_/g, " "));
    const share = kept(C.a, C.scenario === "base" ? x : {...x, share: null}), late = x.late.some((k) => k === "price" || k === "loe");
    return !x.grids.length || !x.shares ? `<p class="m none">${late ? "Still being worked out." : "No sensitivity table for this asset."}</p>` : `<div class="gs">${x.grids.map((g) => {
      const all = g.g.flat().filter((v) => v != null), lo = Math.min(...all), hi = Math.max(...all), i0 = near(g.y, own(x, g.yk)), j0 = near(g.x, own(x, g.xk));
      return `<div><p class="s">${E(name(g.yk))} <span class="m">down,</span> ${E(name(g.xk).toLowerCase())} <span class="m">across, $ a share at our odds.${i0 >= 0 && j0 >= 0 ? " Outlined: our case." : ""}</span></p><table class="hm"><tr><th></th>${g.x.map((v) => `<th>${say(v, g.xk)}</th>`).join("")}</tr>${g.g.map((r, i) => `<tr><th>${say(g.y[i], g.yk)}</th>${r.map((v, j) => {
        if (v == null) return "<td></td>";
        const z = (v - (lo + hi) / 2) / ((hi - lo) / 2 || 1);
        return `<td class="${i === i0 && j === j0 ? "me" : ""}" style="background:${z < 0 ? `rgba(196,85,59,${(-z * 0.42 + 0.04).toFixed(2)})` : `rgba(76,154,122,${(z * 0.48 + 0.04).toFixed(2)})`}">${px(((v * 1e6) / x.shares) * share)}</td>`;
      }).join("")}</tr>`).join("")}</table></div>`;
    }).join("")}</div>`;
  },
  gate: (x) => `<div class="host">${x.gate_html}</div>`,
  mc: (x) => `<div class="host">${x.medicare_html}</div>`,
  ch: (x) => (!x.changes?.length ? `<p class="m none">${x.changes ? "Nothing has changed since its first inputs." : x.late.includes("changes") ? "Still reading." : "The change log did not load."}</p>`
    : `<table><thead><tr><th>Date</th><th>Input</th><th class="r">Was</th><th class="r">Now</th><th class="r">Value moved</th><th>Reason</th><th>By</th></tr></thead><tbody>${x.changes.map((q) => {
      const v = (n) => E(n == null ? "" : inputValue({k: q.k, v: n, u: q.u}));
      return `<tr><td class="n m">${when(q.at)}</td><td>${E(inputName(q))}</td><td class="r m">${v(q.a)}</td><td class="r">${q.op === "delete" ? "removed" : v(q.b)}</td><td class="r ${q.d < 0 ? "down" : q.d > 0 ? "up" : "m"}">${q.d == null ? "" : (q.d > 0 ? "+" : "") + mm(q.d)}</td><td class="src wd">${source(linked(q.say || cap(q.why), x.cik))}</td><td class="n m">${E(q.by || "")}</td></tr>`;
    }).join("")}</tbody></table>`),
  wk: (x) => {
    const c = x.chain, chain = c?.steps.length ? c.steps.map((q) => `${cap(q.gate)} ${pc(q.pos)}${q.n ? ` (${q.n} programmes)` : ""}`).join(", ") + "." : "";
    const cuts = c?.cuts.length ? ` Read other ways: ${c.cuts.map((q) => `${q.group} ${pc(q.pos)}`).join(", ")}.` : "";
    const study = c?.design?.nct_id ? `Its largest study is ${c.design.nct_id}${c.design.enrollment ? `, ${c.design.enrollment.toLocaleString("en-GB")} patients` : ""}${c.design.allocation ? `, ${String(c.design.allocation).toLowerCase().replace(/_/g, " ")}` : ""}${c.design.masking && !/none/i.test(c.design.masking) ? `, ${String(c.design.masking).toLowerCase()} masked` : ""}.` : "";
    return `<div class="src wk">${[["Odds", [x.odds && x.odds + ".", said(x.pos_basis) && cap(x.pos_basis) + ".", chain + cuts, study, c?.filing?.why && cap(c.filing.why) + "."].filter(Boolean).join(" ").replace(/\.\./g, ".")], ["Discount rate", x.wacc_basis], ["Exclusivity", x.loe_basis], ["Sales lost after it", x.erosion_basis],
      ["How sales build", said(x.curve)], ["Held at a ceiling", x.ceiling], ["No source on file", x.unsourced.map((q) => inputName(typeof q === "string" ? {k: q} : {k: q.key, i: q.indication})).join(", ")]].filter((q) => q[1]).map(([n, words]) => `<p><b>${n}.</b> ${linked(words, x.cik)}</p>`).join("")}${x.notes.map((n) => `<p>${linked(cap(n), x.cik)}</p>`).join("")}</div>`;
  },
};
/** Our own figure for one side of a sensitivity table, and the row it stands on. */
const own = (x, k) => (k === "wacc" ? x.wacc : k === "loe_year" ? x.loe : k === "sales_scale" ? 1 : x.inputs.find((q) => q.k === k && !q.i)?.v ?? (k === "net_price_per_patient" ? "middle" : null));
const near = (list, v) => (v === "middle" ? (list.length - 1) / 2 : v == null ? -1 : list.findIndex((q) => Math.abs(q - v) <= Math.abs(v) * 1e-3 + 1e-9));

export function lists() {
  const {x} = C, words = [["in", "Inputs and sources"]];
  if (!x.missing) words.push(["pl", "Profit by year"], ["gr", "Sensitivity"]);
  if (x.gate_html) words.push(["gate", "Next gate"]);
  if (x.medicare_html) words.push(["mc", "Medicare"]);
  words.push(["ch", x.changes?.length ? `Changes ${x.changes.length}` : "Changes"]);
  if (!x.missing) words.push(["wk", "Workings"]);
  if (!words.some((q) => q[0] === C.tab)) C.tab = "in";
  $$("#c4").innerHTML = `<div class="h">${seg("tab", words, C.tab)}${C.tab === "in" ? `<span class="s m el">${x.inputs.length} inputs. Click a source to read it in full.</span>` : ""}<div class="end"><button class="dd nd" data-edit>Edit an input</button><button class="dd nd" data-excel ${C.saving ? "disabled" : ""}>${C.saving || "Excel"}</button></div></div><div class="fill in" tabindex="0">${LISTS[C.tab](x)}</div>`;
}
export function excel() { C.saving = "Building it"; lists(); say({excel: C.id, scenario: C.scenario}); }
/** A workbook handed over by Python, saved as any download is. */
let saved = null;
export function save(file) {
  if (!file || file.nonce === saved) return;
  saved = file.nonce;
  if (C) { C.saving = file.b64 ? null : "Could not build it"; if (C.x) lists(); }
  if (!file.b64) return;
  const bytes = Uint8Array.from(atob(file.b64), (c) => c.charCodeAt(0)), a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], {type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}));
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
