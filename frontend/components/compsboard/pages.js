// The Comps board's four pages, each on one screen: a large map and why the pressed one sits
// where it does on the left, the ranked board on the right, and on Indications and Disease
// areas a row across the top with the best of every one.
import {num, esc, tip, big, bn, ord, plu, list2, sc0, shade, low, disease, shortCo, stageAt, stageCls, stageTx} from "./kit.js";
import {S, P, SC, V, D, co, cohort, coName, lb, txt, people, sel, mark, metric, ind, indId, indRow, placed, dn, area, pipeRows} from "./state.js";
import {pan, fnd, sw, chart, btn, choice, cell, scoreBar, find, hb, why, versus, compared, findings, mapKey, strips, field, words, board, whyCompany, fullTable, peersDrop} from "./panels.js";

const page = (map, two, right) => `<main><div class="col">${map}<div class="two">${two}</div></div><div class="col">${right}</div>${dropped()}</main>`;
const short = (t) => shortCo(coName(t));
const wait = (what) => `<main class="one"><section class="p waiting"><p>${what}</p></section></main>`;

/* ---- Companies */
export function companies() {
  if (!SC.companies[S.t] || !SC.cohorts[cohort(S.t)]) return wait(`The scorecard has nothing on ${esc(coName(S.t))}.`);
  if (S.table) return `<main class="one">${fullTable()}${dropped()}</main>`;
  const second = {big_pharma: "Growth and P/E", commercial: "Growth and EV/sales"}[cohort(S.t)] || "Runway and cash", q = findings(), id = metric();
  const xy = (t) => SC.companies[t].chart || {}, best = people().filter((t) => xy(t).x >= 50 && xy(t).y >= 50).sort((a, b) => xy(b).x + xy(b).y - xy(a).x - xy(a).y), c = xy(S.t);
  const there = best.length ? `${list2(best.length > 5 ? [...best.slice(0, 5), `${best.length - 5} more`] : best)} ${best.length > 1 ? "are" : "is"} there` : "Nobody is there";
  const own = num(c.x) && num(c.y) && !best.includes(S.t) ? ` ${S.t} is ${c.x >= 50 ? "strong" : "weak"} ${(c.x >= 50) === (c.y >= 50) ? "and" : "but"} ${c.y >= 50 ? "cheap" : "dear"}.` : "";
  const said = {score: `<b class="up">Top right is best: strong and cheap.</b> ${there}.${own}`, ups: `<b>Above the line, we are higher than analysts.</b> ${esc(q.view.a)}.`}[S.map] || "";
  const mid = (V.table.stats[id] || {}).median;
  return page(pan("map", "Company map", sw("map", [["score", "Strength and price"], ["second", second], ["ups", "Novatalis and analysts"]], S.map), said, chart("map") + mapKey()),
    whyCompany(sel()) + choice([["worth", "At peers' multiples"], ["price", "Against peers"], ["bars", "Ranked"], ["words", "For and against"]], {
      worth: () => fnd(find(q.worth)) + field(), price: () => fnd(find(q.price)) + strips(),
      bars: () => fnd(`<b>${lb(id)}.</b> ${num(mid) ? `Peer median ${txt(id, mid)}. ` : ""}Press a line in Against peers to rank another.`) + chart("bars"), words}),
    board());
}

/* ---- Indications */
const clean = (l) => l.replace(/percentage points/g, "points").replace(/, (in one trial|in \d+ of|averaged across|allowing for|non-inferiority|in trials of|among those).*$/, "").replace(/; \d+ of \d+ tested here.*$/, "").replace(/^Size of effect: /, "Effect ").replace(/ \(\d.*$/, "").replace(/\.$/, "");
/** One side effect line of the scorecard, in a few words. */
export function sideLine(l) {
  const m = l.match(/^(Serious|Stopped).*?: ([\d.]+) points? (more|fewer) than (.*?) \(/);
  return m ? `${m[1] === "Serious" ? "Serious side effects" : "Stopped for side effects"} ${m[2]} points ${m[3]} than ${m[4].replace("active comparators", "other drugs")}` : clean(l);
}
function whyDrug(x, L) {
  const a = L.find((q) => q.id === S.drug) || L[0];
  if (!a) return pan("why", "Why", "", "", '<p class="empty">No drug here has posted enough results to be scored.</p>');
  const b = a === L[0] ? L[1] : L[0], li = a.li || [], safety = (l) => /^(Serious|Stopped)/.test(l);
  const won = li.find((l) => /^Won/.test(l)), size = li.find((l) => /^Size of effect/.test(l)), gain = li.find((l) => / (better|worse) than |^Hazard ratio/.test(l) && !/^Size|^Won/.test(l) && !safety(l));
  const row = (l, k, t, tp) => ({l, p: a[k], q: b && b[k], v: sc0(a[k]), w: b ? sc0(b[k]) : "", t, tip: tp});
  const rows = [row("Works", "e", [won && clean(won), size ? clean(size) : gain && clean(gain)].filter(Boolean).join(" · ") || "No effect posted", li.filter((l) => !safety(l)).join(" ")),
    row("Safe", "s", (a.bx ? "FDA boxed warning · " : "") + (li.filter(safety).map(sideLine).join(" · ") || "No controlled safety figures posted"), [...li.filter(safety), a.care || ""].join(" ")),
    row("Proof", "v", `${num(a.reg.participants) ? a.reg.participants.toLocaleString("en-US") + " people treated" : "People not on file"}, ${plu(a.tr || 0, "trial")} with results`)];
  const rr = a.rr, how = !rr ? "" : L.length === 1 ? "The only drug here with enough results to score." : rr[0] === rr[1] ? `Its place holds at ${ord(a.rk)} when the trials' margin of error is counted.` : `Not certain: anywhere from ${ord(rr[0])} to ${ord(rr[1])} once the trials' margin of error is counted.`;
  return why(`Why ${esc(dn(x, a))} is ${ord(a.rk)}`, ord(a.rk), b && ord(b.rk), rows, versus(rows, b && dn(x, b)), `<p class="hw">${how} The score is the average of the three. Separate trials, not head to head.</p>`,
    (a !== L[0] ? btn("drug", L[0].id, "Back to the best") : "") + btn("card", a.id, "Everything on it"));
}
function drugBoard(x, L) {
  const g = "1.7rem minmax(8.5rem,1.3fr) 3.2rem 5rem minmax(5rem,.8fr) 4rem 4rem 4rem minmax(6rem,.9fr)", cur = (L.find((q) => q.id === S.drug) || L[0] || {}).id, mine = L.find((a) => a.t === S.t);
  const row = (a) => `<button class="tr${a.id === cur ? " c1" : ""}${a.t === S.t ? " me" : ""}" data-act="drug" data-v="${a.id}" style="grid-template-columns:${g}"${tip(a.n + ". " + (a.li || []).join(" "))}><span class="n m">${a.rk}</span><span class="el${a.rk === 1 ? " fw" : ""}">${esc(dn(x, a))}</span><span class="mo s m">${a.t}</span><span class="ph ${stageCls(a.st)}">${stageTx(a.st)}</span>${scoreBar(a.o)}${cell(a.e)}${cell(a.s)}${cell(a.v)}<span class="el s m">${esc([a.reg.form, a.reg.frequency].filter(Boolean).join(", ") || "—")}</span></button>`;
  const lead = L.length ? `<b class="up">${esc(dn(x, L[0]))} is the best on trial results.</b> ${L[1] ? `Then ${esc(list2(L.slice(1, 3).map((a) => dn(x, a))))}. ` : ""}${mine && mine !== L[0] ? `${S.t}'s best is ${esc(dn(x, mine))}, ${ord(mine.rk)}.` : ""}` : "";
  const heads = `<div class="tr hd bg" style="grid-template-columns:${g}"><span class="r">#</span><span>Drug</span><span></span><span>Stage</span><span>Score</span><span class="tc"${tip("How often and how far it beat its comparator")}>Works</span><span class="tc"${tip("Side effects against its comparator. 75 is level.")}>Safe</span><span class="tc"${tip("How many people it was tested in, and at what phase")}>Proof</span><span>How taken</span></div>`;
  return pan("board", `${esc(disease(x.name))}, best drug first`, btn("drop", "cands", `All ${x.cands.length} drugs`, " ddn") + btn("drop", "ihow", "How it is scored", " ddn"), lead,
    L.length ? `<div class="tb" data-fit="1.4" data-more="cands">${heads}${L.map(row).join("")}</div>` : '<p class="empty">No drug here has posted enough results to be scored.</p>', "wide");
}

/* Each drug's gain over its own control on one shared measure. */
export const endOf = (x) => (S.end && S.end !== (x.ends[0] || {}).key ? D.ends.get(`${x.id}|${S.end}`) : x.ends[0]);
/** A win in words: how far ahead of its control, on a measure where more may be worse. */
const better = (v, u) => { const t = Math.abs(v).toFixed(1); return / (per|a) year/.test(u) ? `${t} fewer ${u}` : /months/.test(u) ? `${t} months longer` : /points/.test(u) ? `${t} points better` : `Better by ${t} ${u || ""}`; };
const readable = (e) => e && e.rows.length > 0 && e.units !== "participants";
function effectSaid(x) {
  const e = endOf(x);
  if (!readable(e)) return {a: "No clean measure", s: "The trials here share no measure of benefit on file."};
  const top = e.rows.find((q) => q.proven);      // served in order: wins on 100 people or more first
  if (!top) return {a: "No clear winner", s: "No drug here has beaten its control on this measure in 50 people or more."};
  return {a: better(top.benefit, e.units), tone: "up", s: `${top.name}, the biggest win over its control${top.n < 100 ? `, in only ${top.n} people` : " in 100 people or more"}.`};
}
function effect(x) {
  const e = endOf(x), g = "8.2rem 3rem minmax(0,1fr) 3.8rem 3.8rem 3.4rem", M = x.measures || [];
  const pick = M.length > 1 ? `<label class="mpick"><select data-pick="end" aria-label="Measure">${M.map((m) => `<option value="${esc(m.key)}"${m.key === (S.end || (x.ends[0] || {}).key) ? " selected" : ""}>${esc(m.measure)} · ${plu(e && m.key === e.key ? new Set(e.rows.map((r) => r.asset_id ?? r.name)).size : m.drugs, "drug")}</option>`).join("")}</select></label>` : e ? `<p class="el s m">${esc(e.title)}</p>` : "";
  if (S.end && !e) return `${pick}<p class="empty">Reading this measure.</p>`;
  if (!e || !e.rows.length) return `${pick}<p class="empty">No drug posted a shared measure.</p>`;
  const rows = e.rows, mx = Math.max(1e-9, ...rows.map((r) => Math.abs(r.benefit))), fig = (v) => (num(v) ? +v.toFixed(1) : "—");
  const row = (r) => `<div class="tr${r.ticker === S.t ? " me" : ""}" style="grid-template-columns:${g}"${tip(`${r.name}: ${r.arm} against ${r.reference_arm || r.reference_kind}, ${r.phase}, ${num(r.weeks) ? `${Math.round(r.weeks)} weeks, ` : ""}${r.nct_id}.${num(r.estimate) ? ` Ratio ${r.estimate}${r.ci ? ` (${r.ci.join(" to ")})` : ""}.` : ""}${(r.flags || []).length ? " Read with care: " + r.flags.join(", ") + "." : ""}`)}><span class="el">${esc(r.name)}</span><span class="mo s m">${r.ticker}</span><span class="gain"><i style="width:${74 * Math.abs(r.benefit) / mx}%;background:${r.benefit >= 0 ? "linear-gradient(90deg,#24584A,#4C9A7A)" : "#8E4431"};opacity:${r.n < 100 ? 0.45 : 1}"></i><b class="mo ${r.benefit >= 0 ? "up" : "down"}">${r.benefit >= 0 ? "+" : "−"}${Math.abs(r.benefit).toFixed(1)}</b></span><span class="n">${fig(r.value)}</span><span class="n m">${fig(r.placebo)}</span><span class="n ${r.n < 100 ? "flag" : "m"}">${r.n ?? "—"}</span></div>`;
  return `${pick}<div class="tb" data-fit="1.45"><div class="tr hd" style="grid-template-columns:${g}"><span></span><span></span><span class="el">gain, ${esc((e.units || "").replace("percentage points", "% points"))}</span><span class="r">drug</span><span class="r">control</span><span class="r">people</span></div>${rows.map(row).join("")}</div><div class="key"><span>separate trials, not head to head</span><span class="flag">pale: under 100 people</span></div>`;
}

/* How many more people stopped for side effects than on control, every drug at once. */
const stopped = (x) => x.safety.filter((s) => num(s.withdrawn_rate) && num(s.placebo_withdrawn_rate) && s.participants >= 100)
  .map((s) => ({...s, d: s.withdrawn_rate - s.placebo_withdrawn_rate, e: num(s.serious_rate) && num(s.placebo_serious_rate) ? s.serious_rate - s.placebo_serious_rate : null})).sort((a, b) => a.d - b.d);
function sideSaid(x) {
  const r = stopped(x), z = r[r.length - 1];
  return r.length ? {a: `${r[0].name} is the easiest to stay on`, s: r.length > 1 ? `Hardest is ${z.name}: ${Math.abs(z.d * 100).toFixed(0)} in 100 ${z.d >= 0 ? "more" : "fewer"} stop than on control.` : ""} : {a: "Not on file", s: ""};
}
function side(x) {
  const r = stopped(x), mx = Math.max(0.01, ...r.map((s) => Math.abs(s.d))), g = "8.2rem 3rem minmax(0,1fr) 4rem 4.2rem", pt = (v) => (num(v) ? (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(1) : "—");
  if (!r.length) return '<p class="empty">No drug with 100 people or more posted a rate against a control.</p>';
  const row = (s) => `<div class="tr${s.ticker === S.t ? " me" : ""}" style="grid-template-columns:${g}"${tip(`${s.name}: ${(s.withdrawn_rate * 100).toFixed(1)}% stopped against ${(s.placebo_withdrawn_rate * 100).toFixed(1)}% on control. ${s.participants.toLocaleString("en-US")} treated, ${(s.placebo_participants || 0).toLocaleString("en-US")} on control (${s.control_kind}), ${plu(s.trials, "trial")}. The control is not always the same treatment.`)}><span class="el">${esc(s.name)}</span><span class="mo s m">${s.ticker}</span><span class="dvg"><i style="${s.d >= 0 ? `left:50%;width:${48 * s.d / mx}%;background:#B4513A` : `right:50%;width:${48 * -s.d / mx}%;background:#4C9A7A`}"></i></span><span class="n ${s.d > 0 ? "down" : "up"}">${pt(s.d)}</span><span class="n m">${pt(s.e)}</span></div>`;
  return `<div class="tb" data-fit="1.45"><div class="tr hd" style="grid-template-columns:${g}"><span></span><span></span><span class="tc el">fewer · more</span><span class="r">points</span><span class="r">serious</span></div>${r.map(row).join("")}</div>`;
}
function mineHere(x) {
  const g = "minmax(0,1fr) 4.4rem 3rem 4rem 3.4rem", l = x.cands.filter((c) => c.t === S.t).sort((a, b) => ((b.m || {}).per_share || 0) - ((a.m || {}).per_share || 0));
  if (!l.length) return `<p class="empty">${S.t} has nothing marketed or past Phase 2 in this disease.</p>`;
  const row = (c) => { const a = x.assets.find((q) => q.id === c.id) || {}, m = c.m || {}; return `<button class="tr" data-act="card" data-v="${c.id}" style="grid-template-columns:${g}"${tip(`${c.n}: ${c.me || "mechanism not on file"}. ${c.m ? "The value and the odds are for the whole drug, every disease it is modelled in." : "Not valued."}`)}><span class="el">${esc(c.br || c.n)}</span><span class="ph ${stageCls(c.st)}">${stageTx(c.st)}</span><span class="n">${num(m.pos) && !c.mk ? Math.round(m.pos * 100) + "%" : ""}</span><span class="n">${big(m.per_share, 2)}</span><span class="n">${sc0(a.o)}</span></button>`; };
  return `<div class="tb" data-fit="1.4"><div class="tr hd" style="grid-template-columns:${g}"><span></span><span>stage</span><span class="r">odds</span><span class="r">$ a share</span><span class="r">score</span></div>${l.map(row).join("")}</div>`;
}
function mineSaid(x, L) {
  const l = x.cands.filter((c) => c.t === S.t), b = L.find((a) => a.t === S.t);
  if (!l.length) return {a: `${S.t} is not in this disease`, s: ""};
  return b ? {a: `${S.t}'s best drug is ${ord(b.rk)} of ${L.length}`, s: `${dn(x, b)}, of its ${plu(l.length, "drug")} here.`, tone: b.rk / L.length <= 0.34 ? "up" : ""} : {a: `${plu(l.length, "drug")}, none scored yet`, s: "Nothing with results to score."};
}
function classSaid(x) {
  const s = x.cls.series, k = s.reduce((a, b) => (b.risked > a.risked ? b : a)), z = ((x.cls.pool || {}).by_year || []).find((y) => y.year === k.year);
  return {a: `$${Math.round(k.risked / 1000)}bn by ${k.year}`, tone: "up", s: `US sales at our odds${z ? `, with ${Math.round(z.share * 100)}% of adults with obesity on a drug` : ""}.`};
}
function crowdSaid(x) {
  return {a: `${plu(new Set(x.cands.map((c) => c.t)).size, "company")}, ${plu(x.cands.length, "drug")}`, s: `${x.cands.filter((c) => c.st === "Marketed").length} marketed and ${x.cands.filter((c) => c.st === "Phase 3").length} in Phase 3.`};
}

const tiles = (n, said, body) => `<div class="tlab">${said}</div><div class="tiles" style="grid-template-columns:repeat(${n},minmax(0,1fr))">${body}</div>`;
const tile = (act, v, on, top, name, own, line, tp) => `<button class="tile${on ? " on" : ""}" data-act="${act}" data-v="${esc(v)}" aria-pressed="${on}"${tip(tp)}><span class="tq">${top}</span><span class="ta${own ? " up" : ""}">${name}</span><span class="tz">${line}</span></button>`;
function indTiles() {
  const l = [...D.leading].sort((a, b) => indRow(b).tickers.includes(S.t) - indRow(a).tickers.includes(S.t));
  return tiles(l.length || 1, "Best drug in each disease, then the next best. Press one to open it", l.map((id) => {
    const full = D.inds.get(id), L = placed((full || {}).assets || D.scored.get(id)), [a, b] = L, own = L.find((q) => q.t === S.t), name = indRow(id).name;
    const known = full || D.scored.has(id), t = !a ? "" : `${low(name)}: ${a.n} (${coName(a.t)}) scores ${Math.round(a.o)} of 100${b ? `, then ${b.n} (${coName(b.t)}) at ${Math.round(b.o)}` : ""}.${own ? ` ${S.t}'s best is ${own.n}, ${ord(own.rk)} of ${L.length}.` : ` ${S.t} has no scored drug here.`}`;
    return tile("ind", id, id === indId(), esc(disease(name)), a ? esc(dn(full || {cands: D.scored.get(id)}, a)) : known ? "none scored" : "…", a && a.t === S.t, a ? `<b>${a.t} ${Math.round(a.o)}</b>${b ? ` · ${b.t} ${Math.round(b.o)}` : ""}` : "", t);
  }).join(""));
}
export function indications() {
  if (!D.index) return wait("Reading the diseases.");
  const x = ind();
  if (!x) return indTiles() + wait(`Reading every drug in ${esc(disease(indRow(indId()).name).toLowerCase())}, its trials and its safety record.`);
  const L = placed(x.assets), top = L.filter((a) => a.e >= 50 && a.s >= 50), said = (f) => fnd(find(f));
  const opts = [["effect", "Effect"], ["side", "Side effects"], ...(x.cls ? [["class", "Class"]] : []), ["who", "Companies"], ["mine", `${S.t}'s drugs`]];
  return indTiles() + page(pan("map", "How well it works, how safe it is", "", top.length ? `<b class="up">Top right is best: works and well tolerated.</b> ${esc(list2(top.slice(0, 3).map((a) => dn(x, a))))} ${top.length > 1 ? "lead" : "leads"} there.` : "<b>No drug here is above 50 on both.</b>",
    chart("imap") + '<div class="key"><span><i style="background:#75888E"></i>marketed</span><span><i style="border:1.5px solid #75888E"></i>in trials</span><span><i style="border:1.5px dashed #D9B26B"></i>boxed warning</span><span>number: rank</span><span>bigger: more proof</span></div>'),
  whyDrug(x, L) + choice(opts, {effect: () => said(effectSaid(x)) + effect(x), side: () => said(sideSaid(x)) + side(x), class: () => said(classSaid(x)) + chart("cls") + '<div class="key"><span><i style="background:#4C9A7A"></i>marketed</span><span><i style="background:#8B7FC7"></i>pipeline at its odds</span><span><i style="background:#8B7FC755"></i>if all succeed</span></div>',
    who: () => said(crowdSaid(x)) + chart("iwho"), mine: () => said(mineSaid(x, L)) + mineHere(x)}), drugBoard(x, L));
}

/* ---- Disease areas */
const PART = [["value", "Products", "35%"], ["pipeline", "Pipeline", "25%"], ["clinical", "Trial data", "25%"], ["durability", "Patents", "15%"]];
const SAY = {"Immunology and inflammation": "Immunology", "Renal and hepatic": "Kidney and liver"};
const held = (c) => (c.value.usd_bn || 0) + (c.pipeline.usd_bn || 0);
function whyArea(a) {
  const rk = a.companies.filter((c) => c.ranked), me = a.companies.find((c) => c.ticker === S.t), c = a.companies.find((q) => q.ticker === S.cmp) || rk[0] || a.companies[0];
  if (!c) return pan("why", "Why", "", "", '<p class="empty">No company holds anything here.</p>');
  const b = me && me !== c ? me : rk.find((q) => q !== c), names = (l, n = 3) => (l || []).slice(0, n).map((t) => `${t.name} ${bn(t.usd_bn)}`).join(" · "), lost = c.durability.products || [];
  const fact = {value: names(c.value.top) || "Nothing marketed is valued here", pipeline: [names(c.pipeline.top, 2), `${c.pipeline.depth || 0} in Phase 3 or filed`].filter(Boolean).join(" · "),
    clinical: ((c.clinical || {}).drugs || []).slice(0, 3).map((d) => `${d.name} ${Math.round(d.mean)}`).join(" · ") || "No drug scored on trial results",
    durability: !num(c.durability.share) ? "No sales on file here" : lost.length ? `${Math.round(c.durability.share * 100)}% of sales lose patents by ${a.horizon_end}: ${lost.slice(0, 2).map((p) => `${p.name} ${String(p.loe).slice(0, 4)}`).join(", ")}` : `No sales lose patents by ${a.horizon_end}`};
  const rows = PART.map(([k, l, w]) => ({l, p: c.scores[k], q: b && b.scores[k], v: sc0(c.scores[k]), w: b ? sc0(b.scores[k]) : "", t: fact[k], tip: `${l} counts for ${w} of the score. ${fact[k]}`}));
  return why(c.ranked ? `Why ${esc(short(c.ticker))} is ${ord(c.rank)}` : `${esc(short(c.ticker))}, not ranked`, c.ticker, b && b.ticker, rows, versus(rows, b && b.ticker), '<div class="key"><span>counts for: products 35%, pipeline 25%, trial data 25%, patents 15%</span></div>',
    (c !== rk[0] ? btn("clear", "", "Back to the best") : "") + (c.ticker !== S.t ? btn("focus", c.ticker, `Open ${c.ticker}`) : ""));
}
function areaBoard(a) {
  const rk = a.companies.filter((c) => c.ranked), g = "1.7rem minmax(6rem,1.2fr) minmax(4.6rem,.8fr) minmax(0,4.8rem) minmax(0,4.6rem) minmax(0,5rem) minmax(0,4.4rem) 5.3rem 5.1rem minmax(4.4rem,5.1rem)", me = a.companies.find((c) => c.ticker === S.t), cur = S.cmp || (rk[0] || {}).ticker;
  const lead = rk[0] ? `<b class="up">${esc(short(rk[0].ticker))} is the best placed.</b> ${rk[1] ? `Then ${esc(list2(rk.slice(1, 3).map((c) => short(c.ticker))))}. ` : ""}${me && me !== rk[0] ? (me.ranked ? `${S.t} is ${ord(me.rank)}.` : `${S.t} has too little on file to rank.`) : ""}` : "";
  const heads = `<div class="tr hd sup" style="grid-template-columns:${g}"><span style="grid-column:3/span 5">Scored 0 to 100</span><span style="grid-column:span 3">In figures</span></div><div class="tr hd bg" style="grid-template-columns:${g}"><span class="r">#</span><span>Company</span><span>Score</span>${PART.map(([k, l, w]) => `<span class="tc"${tip(`${(a.method || {})[k] || ""} Counts for ${w}.`)}>${l}</span>`).join("")}<span class="r">Marketed</span><span class="r">Pipeline</span><span class="r"${tip("Readouts due within 24 months")}>Readouts</span></div>`;
  const row = (c) => `<button class="tr${c.ticker === cur ? " c1" : ""}${c.ticker === S.t ? " me" : ""}" data-act="cmp" data-v="${c.ticker}" style="grid-template-columns:${g}"><span class="n m">${c.rank || "–"}</span><span class="el"><b class="mo">${c.ticker}</b> <span class="m">${esc(short(c.ticker))}</span></span>${scoreBar(c.ranked ? c.overall : null)}${PART.map(([k]) => cell(c.scores[k])).join("")}<span class="n">${bn(c.value.usd_bn)}</span><span class="n pipet">${bn(c.pipeline.usd_bn)}</span><span class="n">${(c.readouts || {}).count || "—"}</span></button>`;
  return pan("board", `${esc(a.area)}, best company first`, btn("drop", "ahow", "How it is scored", " ddn"), lead, `<div class="tb">${heads}${a.companies.map(row).join("")}</div>`, "wide");
}
/* Every area against every company, in dollars: the best placed in each is ringed. */
function grid(open) {
  const T = [...new Set(D.areas.flatMap((q) => q.companies.map((c) => c.ticker)))].sort((x, y) => (((co(y) || {}).market || {}).market_cap_usd_m || 0) - (((co(x) || {}).market || {}).market_cap_usd_m || 0));
  const R = [...D.areas].sort((x, y) => y.totals.risked_usd_bn - x.totals.risked_usd_bn), g = `11.6rem repeat(${T.length},minmax(0,1fr)) 4rem`, most = Math.max(1, ...R.flatMap((q) => q.companies.map(held)));
  const fig = (v) => (v >= 10 ? Math.round(v) : Math.abs(v) < 0.05 ? "0" : v.toFixed(1).replace("-", "−"));
  const box = (q, t) => {
    const c = q.companies.find((z) => z.ticker === t), lead = q.companies.find((z) => z.ranked);
    if (!c) return '<span class="ce off"></span>';
    const has = num(c.value.usd_bn) || num(c.pipeline.usd_bn), v = held(c);
    return `<button class="ce${lead === c ? " fst" : ""}" data-act="area" data-v="${q.slug}" style="${has ? shade(Math.sqrt(Math.max(0, v) / (most * 0.75))) : "background:#141F23;color:#53656C"}"${tip(`${coName(t)} in ${q.area.toLowerCase()}: ${bn(c.value.usd_bn)} marketed, ${bn(c.pipeline.usd_bn)} pipeline at its odds. ${c.ranked ? `Ranks ${ord(c.rank)} of ${q.totals.ranked}.` : "Too little on file to rank."}`)}><span>${has ? fig(v) : "·"}</span></button>`;
  };
  return `<div class="mx" style="grid-template-rows:1.7rem repeat(${R.length},minmax(0,1fr))"><div class="r1" style="grid-template-columns:${g}"><span class="m s">press an area to open it</span>${T.map((t) => `<button class="hd${t === S.t ? " f" : ""}" data-act="focus" data-v="${t}">${t}</button>`).join("")}<span class="hd">total</span></div>${R.map((q) => `<div class="r1${q === open ? " on" : ""}" style="grid-template-columns:${g}"><button class="lab" data-act="area" data-v="${q.slug}">${esc(q.area)}</button>${T.map((t) => box(q, t)).join("")}<span class="ce tot">${Math.round(q.totals.risked_usd_bn).toLocaleString("en-US")}</span></div>`).join("")}</div>`;
}
function areaCards(a) {
  const me = a.companies.find((c) => c.ticker === S.t), col = {leader: "#62B08F", pipeline: "#8B7FC7", risk: "#C4553B", readouts: "#D9B26B"};
  const pos = me ? (me.ranked ? `${ord(me.rank)} of ${a.totals.ranked} at ${Math.round(me.overall)}: ${bn(me.value.usd_bn)} marketed, ${bn(me.pipeline.usd_bn)} pipeline` : "Too little on file to rank") : "Not in this area";
  const one = (c, k, t, d) => `<div class="cd" style="--c:${c}"${tip(d)}><span class="kw">${esc(k)}</span><p>${esc(t)}</p></div>`;
  return `<div class="cds">${(a.cards || []).map((c) => one(col[c.kind] || "#B9C5C6", c.title, c.headline, c.detail)).join("")}${one("#E8EDEA", `${S.t}'s position`, pos)}</div>`;
}
export function areas() {
  const a = area();
  if (!a) return wait("Reading the disease areas.");
  const mv = S.mv[S.tab] === "all" ? "all" : "map", most = (f) => [...a.companies].sort((p, q) => (f(q) || 0) - (f(p) || 0))[0], m1 = most((c) => c.value.usd_bn), p1 = most((c) => c.pipeline.usd_bn);
  const mine = D.areas.map((q) => [q, q.companies.find((c) => c.ticker === S.t)]).filter(([, c]) => c && held(c) > 0).sort((p, q) => held(q[1]) - held(p[1])), sum = mine.reduce((s, [, c]) => s + held(c), 0), share = ([, c]) => `${Math.round(100 * held(c) / sum)}%`;
  const spread = mine.length ? `<b>${share(mine[0])} of ${S.t} is in ${esc(mine[0][0].area.toLowerCase())}.</b> ${mine.length > 1 ? `Then ${esc(list2(mine.slice(1, 3).map((m) => `${m[0].area.toLowerCase()} (${share(m)})`)))}. ` : ""}` : `<b>Nothing of ${S.t}'s is valued here.</b> `;
  const map = pan("map", mv === "all" ? "Every area, $bn" : `${esc(a.area)} map`, sw("mv", [["map", "This area"], ["all", "Every area"]], mv),
    mv === "all" ? `${spread}<span class="flag">Gold ring: best placed.</span>` : m1 ? `<b class="up">Further right and higher is bigger.</b> ${esc(short(m1.ticker))} has the most on the market${p1 === m1 ? " and the biggest pipeline" : `, ${esc(short(p1.ticker))} the biggest pipeline`}.` : "",
    mv === "all" ? grid(a) : chart("amap") + '<div class="key"><span>number: rank</span><span>bigger: sales protected for longer</span></div>', "wide");
  const l = [...D.areas].sort((p, q) => q.totals.risked_usd_bn - p.totals.risked_usd_bn);
  return tiles(l.length, "Best company in each disease area, then the next. Press one to open it", l.map((q) => {
    const r = q.companies.filter((c) => c.ranked), [b, n] = r, me = r.find((c) => c.ticker === S.t);
    return tile("area", q.slug, q === a, esc(SAY[q.area] || q.area), b ? esc(short(b.ticker)) : "–", b && b.ticker === S.t, b ? `<b>${b.ticker} ${Math.round(b.overall)}</b>${n ? ` · ${n.ticker} ${Math.round(n.overall)}` : ""}` : "",
      b ? `${q.area}: ${coName(b.ticker)} scores ${Math.round(b.overall)}${n ? `, then ${coName(n.ticker)} at ${Math.round(n.overall)}` : ""}.${me ? ` ${S.t} is ${ord(me.rank)} of ${r.length}.` : ` ${S.t} is not ranked here.`}` : "");
  }).join("")) + page(map, whyArea(a) + pan("cards", "The short version", "", "", areaCards(a)), areaBoard(a));
}

/* ---- Pipelines */
const ranked = (R, k) => R.filter((r) => num(r[k])).sort((a, b) => b[k] - a[k]);
function whyPipe(R) {
  const t = sel(), me = R.find((r) => r.t === t), worth = ranked(R, "val"), b = R.find((r) => r.t === (t !== S.t ? S.t : (worth.find((r) => r.t !== t) || {}).t)), pos = worth.findIndex((r) => r.t === t) + 1;
  if (!me) return pan("why", "Why", "", "", `<p class="empty">Nothing on file for ${esc(t)}.</p>`);
  const top = (D.areas || []).flatMap((a) => a.companies.filter((c) => c.ticker === t).flatMap((c) => c.pipeline.top || [])).sort((x, y) => y.usd_bn - x.usd_bn).filter((x, i, l) => l.findIndex((y) => y.name === x.name) === i).slice(0, 3).map((x) => `${x.name} ${bn(x.usd_bn)}`).join(" · ");
  const part = (l, k, f, more) => {
    const all = ranked(R, k), i = all.findIndex((r) => r.t === t), mx = Math.max(1e-9, ...all.map((r) => r[k]));
    return {l, flat: 1, p: num(me[k]) ? 100 * me[k] / mx : 0, q: b && num(b[k]) ? 100 * b[k] / mx : null, v: f(me[k]), w: b ? f(b[k]) : "", t: (i < 0 ? "not on file" : `${ord(i + 1)} of ${all.length}`) + (more ? " · " + more : "")};
  };
  const whole = (v) => (num(v) ? String(v) : "—");
  const rows = [part("Worth", "val", bn, top || (num(me.share) ? `${Math.round(me.share * 100)}% of its market value` : "")), part("Drugs", "n", whole, `${me.p3} in Phase 3, ${me.p2} in Phase 2, ${me.p1} in Phase 1`),
    part("Per $1 R&D", "eff", (v) => (num(v) ? "$" + v.toFixed(1) : "—"), num(me.rd) ? `$${me.rd.toFixed(1)}bn spent last year` : ""), part("Next year", "cat", whole, "readouts and decisions in 12 months")];
  return why(pos ? `Why ${t}'s pipeline is ${ord(pos)}` : `${t}'s pipeline`, t, b && b.t, rows, versus(rows, b && b.t), b ? `<div class="key"><span>white mark: ${b.t}</span></div>` : "", compared(t));
}
/* The one table that sorts by any heading: phases, worth, and what the research cost. */
function pipeBoard(R, said) {
  const g = "3.8rem repeat(3,4.2rem) minmax(5rem,1fr) 4.4rem 4.6rem 4.6rem 4.8rem 4.8rem", k = S.psort, at = (r) => (num(r[k]) ? r[k] : -1e9), rows = [...R].sort((a, b) => at(b) - at(a));
  const peak = Math.max(1, ...R.flatMap((r) => [r.p1, r.p2, r.p3])), mv = Math.max(1e-9, ...R.map((r) => r.val || 0)), pct = (v) => (num(v) ? Math.round(v * 100) + "%" : "—");
  const head = (id, l, t, c = "r") => `<button class="${c}${k === id ? " so" : ""}" data-act="psort" data-v="${id}"${tip(t)}>${l}</button>`, ph = (n) => `<span class="ht" style="${n ? shade(Math.sqrt(n / peak)) : "background:#141F23;color:#53656C"}">${n}</span>`;
  const heads = `<div class="tr hd bg" style="grid-template-columns:${g}"><span></span>${head("p1", "Phase 1", "", "tc")}${head("p2", "Phase 2", "Phase 1/2 counted here", "tc")}${head("p3", "Phase 3", "Phase 2/3 counted here", "tc")}${head("val", "Worth", "Risk-adjusted value of the modelled pipeline, $bn", "tl")}${head("share", "Of value", "Pipeline value as a share of the company's market value")}${head("rd", "R&amp;D $bn", "Research spend in the last fiscal year")}${head("eff", "Per $1", "Pipeline value over one year's research spend")}${head("cat", "Events", "Readouts and decisions due within twelve months")}${head("conc", "Top drug", "The drug with the most active trials, as a share of all of them")}</div>`;
  const row = (r) => `<button class="tr ${mark(r.t)}" data-act="cmp" data-v="${r.t}" style="grid-template-columns:${g}"${tip(`${coName(r.t)}: ${r.n} compounds in trials, ${r.late ?? "no"} late-stage trials.`)}><b class="mo">${r.t}</b>${ph(r.p1)}${ph(r.p2)}${ph(r.p3)}<span class="wth"><i style="width:calc((100% - 4.8rem) * ${(Math.max(0, r.val || 0) / mv).toFixed(3)})"></i><span class="n">${bn(r.val)}</span></span><span class="n">${pct(r.share)}</span><span class="n">${num(r.rd) ? r.rd.toFixed(1) : "—"}</span><span class="n">${num(r.eff) ? "$" + r.eff.toFixed(1) : "—"}</span><span class="n">${r.cat ?? "—"}</span><span class="n m">${pct(r.conc)}</span></button>`;
  return pan("board", "Pipelines, ranked", '<span class="hint">press a heading to sort, a company to see why</span>', said, `<div class="tb">${heads}${rows.map(row).join("")}</div>`, "wide");
}
const AREA = {"Immunology and inflammation": "immune", Oncology: "cancer", Neuroscience: "neuro", Metabolic: "metab.", Cardiovascular: "cardio", "Infectious disease": "infect.", Other: "other", Respiratory: "resp.", Haematology: "blood", Ophthalmology: "eye", "Renal and hepatic": "kidney", Urology: "urol."};
const FIT = () => (globalThis.document?.body.classList.contains("tall") ? 17 : 24);      // rows the map's panel holds
function whereWork(all) {
  const top = new Set(ranked(all, "val").slice(0, FIT() - 2).map((r) => r.t)), R = all.length > FIT() ? all.filter((r) => top.has(r.t) || r.t === S.t || r.t === sel()) : all;
  const tot = (a) => R.reduce((s, r) => s + (r.ar[a] || 0), 0), cols = [...new Set(R.flatMap((r) => Object.keys(r.ar)))].sort((a, b) => tot(b) - tot(a)).slice(0, 7), g = `3.6rem repeat(${cols.length},minmax(0,1fr))`;
  const row = (r) => { const most = Math.max(1, ...Object.values(r.ar)); return `<button class="tr ${mark(r.t)}" data-act="cmp" data-v="${r.t}" style="grid-template-columns:${g}"><b class="mo">${r.t}</b>${cols.map((a) => `<span class="ht" style="${r.ar[a] ? shade(r.ar[a] / most) : "background:#10191D"}"${tip(r.ar[a] ? `${coName(r.t)}: ${plu(r.ar[a], "drug")} in ${a.toLowerCase()}` : `${a} is not one of ${coName(r.t)}'s five largest areas`)}>${r.ar[a] || ""}</span>`).join("")}</button>`; };
  return `<div class="tb tight"><div class="tr hd" style="grid-template-columns:${g}"><span></span>${cols.map((a) => `<span class="tc"${tip(a)}>${AREA[a] || esc(a)}</span>`).join("")}</div>${R.map(row).join("")}</div><div class="key"><span>drugs in trials, each company's five largest areas${R.length < all.length ? `, the ${R.length} biggest pipelines of ${all.length}` : ""}</span><span>greener: more of its own</span><span>a drug can count in two</span></div>`;
}
export function pipelines() {
  if (!D.pipe) return wait("Reading every pipeline.");
  const R = pipeRows(), t = sel(), me = R.find((r) => r.t === S.t), her = R.find((r) => r.t === t), best = ranked(R, "val")[0], mv = S.mv[S.tab] || "worth";
  const place = (k) => { const l = ranked(R, k), p = l.findIndex((r) => r.t === S.t) + 1; return !p ? "" : p === 1 ? `The most of all ${l.length}.` : p === l.length ? `The least of all ${l.length}.` : `${ord(p)} of ${l.length}.`; };
  const ar = her ? Object.entries(her.ar).sort((a, b) => b[1] - a[1]) : [], own = me ? Object.entries(me.ar).sort((a, b) => b[1] - a[1]) : [];
  const pays = me && num(me.eff) ? `${S.t} has $${me.eff.toFixed(1)} of pipeline for each $1 of yearly R&amp;D. ${place("eff")}` : "";
  const said = {worth: `<b class="up">Higher is worth more, left costs less.</b> ${pays}`, score: "", areas: own[0] ? `<b>${S.t} has the most drugs in ${esc(own[0][0].toLowerCase())}, ${own[0][1]}.</b>${own[1] ? ` Then ${esc(own[1][0].toLowerCase())}, ${own[1][1]}.` : ""} ${me.cat ? `${plu(me.cat, "event")} in 12 months.` : ""}` : ""};
  const lead = best ? `<b class="up">${esc(short(best.t))}'s is worth the most, ${bn(best.val)} at its odds.</b> ${best.t !== S.t && me && num(me.val) ? `${S.t}'s is worth ${bn(me.val)}${num(me.share) ? `, ${Math.round(me.share * 100)}% of its market value` : ""}. ${place("val")}` : ""}` : "";
  return page(pan("map", "Pipeline map", sw("mv", [["worth", "Worth and cost"], ["score", "R&amp;D and sales"], ["areas", "By disease area"]], mv), said[mv], mv === "areas" ? whereWork(R) : chart(mv === "score" ? "prd" : "pbuy"), "wide"),
    whyPipe(R) + pan("spread", `${t}'s drugs by disease area`, "", ar[0] ? `<b>${esc(ar[0][0])} first</b>, with ${plu(ar[0][1], "drug")} in trials.${ar.length === 5 ? " Its five largest areas." : ""}` : "", ar.length ? hb(ar.map(([l, n]) => ({l, segs: [{v: n, c: "#8B7FC7"}], x: n})), {rank: false, lw: "14.5rem", vw: "2rem", n: 9}) : '<p class="empty">No disease area on file.</p>'),
    pipeBoard(R, lead));
}

/* ---- the drop-downs over a page */
function candidates(x) {
  const r = [...x.cands].sort((a, b) => stageAt(a.st) - stageAt(b.st) || ((b.m || {}).peak_revenue || 0) - ((a.m || {}).peak_revenue || 0)), col = ["Drug", "Company", "Stage", "Mechanism"];
  const row = (c) => { const a = x.assets.find((q) => q.id === c.id) || {}, m = c.m || {}, cur = m.currency && m.currency !== "USD" ? m.currency + " " : "$"; return `<tr class="${c.t === S.t ? "mi" : ""}" data-act="card" data-v="${c.id}" tabindex="0"><td class="tx">${esc(c.n)}${c.br && c.br !== c.n ? ` <span class="m">${esc(c.br)}</span>` : ""}${c.bx ? '<span class="bx1">!</span>' : ""}</td><td class="tx">${c.t}</td><td class="tx ph ${stageCls(c.st)}">${esc(c.st)}</td><td class="tx m me2">${esc(c.me || "not on file")}</td><td>${c.tr}</td><td>${c.wr ?? 0}</td><td${tip(num(a.o) ? "" : a.why ? `Not ranked: ${a.why}` : "Not ranked")}>${num(a.o) && a.pl ? Math.round(a.o) : "—"}</td><td>${num(m.pos) ? (c.mk ? "" : Math.round(m.pos * 100) + "%") : "—"}</td><td>${num(m.peak_revenue) ? `${cur}${(m.peak_revenue / 1000).toFixed(1)}bn` : "—"}</td><td>${m.peak_year || "—"}</td><td>${big(m.per_share, 2)}</td></tr>`; };
  return `<div class="scr"><table><tr>${col.map((c) => `<th class="tx">${c}</th>`).join("")}<th>Trials</th><th>Posted</th><th>Score</th><th>Odds</th><th>Peak sales</th><th>Peak year</th><th>$ a share</th></tr>${r.map(row).join("")}</table></div><div class="key"><span>press a drug for everything on it</span><span>hover a dash under Score for why it is not ranked</span><span><span class="bx1">!</span> FDA boxed warning</span><span>odds, peak sales and value are for the whole drug, every disease it is modelled in</span></div>`;
}
function dropped() {
  const box = (at, title, body) => `<div class="drop ${at}" role="dialog" aria-label="${esc(title)}"><div class="h"><h2>${esc(title)}</h2><div class="end">${btn("drop", "", "Close")}</div></div>${body}</div>`;
  const text = (l) => `<div class="scr lg">${l.filter(Boolean).map((x) => `<p>${esc(x)}</p>`).join("")}</div>`, x = S.tab === "Indications" ? ind() : null;
  if (S.drop === "how") return box("mid", "How it is scored", text([].concat(SC.cohorts[cohort(S.t)].method_text || [])));
  if (S.drop === "ihow" && x) { const m = x.method; return box("mid", "How it is scored", text([`Works. ${m.efficacy}`, `Safe. ${m.safety}`, `Proof. ${m.evidence}`, `Score. ${m.overall}`, m.uncertainty, m.caveat])); }
  if (S.drop === "ahow") return box("mid", "How it is scored", text(Object.values(area().method || {})));
  if (S.drop === "peers") return box("side", ...peersDrop());
  if (S.drop === "cands" && x) return box("full", `All ${x.cands.length} drugs in ${low(x.name).toLowerCase()}`, candidates(x));
  return "";
}

/* ---- the row over a page: the four pages, then what the page lets the reader change */
export const pagesFor = (engine) => ["Companies", ...(engine === "pharma" ? ["Indications", "Disease areas"] : []), "Pipelines"];
const BASIS = {NTM: "Next 12m", FY1: "This year", FY2: "Next year", FY0: "Last year", LTM: "Past 12m"};
export function bar(tabs, bases, peers) {
  let end = "";
  if (S.tab === "Companies") end = `${sw("basis", bases.map((b) => [b, BASIS[b] || b]), S.basis)}${btn("drop", "peers", `Peers ${peers}`, " ddn")}${btn("table", "", S.table ? "Back to the board" : "Full table", S.table ? " on" : "")}`;
  if (S.tab === "Indications" && D.index) {
    const on = indId(), here = D.index.filter((i) => i.tickers.includes(S.t)), rest = D.index.filter((i) => !i.tickers.includes(S.t)), opt = (i) => `<option value="${i.id}"${i.id === on ? " selected" : ""}>${esc(disease(i.name))} · ${plu(i.companies, "company")}</option>`;
    end = `<label class="btn ddn ipick"><span class="el">${esc(disease(indRow(on).name))}</span><select data-pick="ind" aria-label="Disease"><optgroup label="${S.t} is in these">${here.map(opt).join("")}</optgroup><optgroup label="Others">${rest.map(opt).join("")}</optgroup></select></label>`;
  }
  const lead = S.live ? "" : "Today's figures: this tab does not follow the date set above";
  return `<div class="bar">${sw("tab", tabs.map((t) => [t, t]), S.tab)}<span class="lead flag">${lead}</span><div class="end">${end}</div></div>`;
}
export const draw = () => ({Companies: companies, Indications: indications, "Disease areas": areas, Pipelines: pipelines}[S.tab] || companies)();
