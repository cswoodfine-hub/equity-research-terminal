// Two pages about the group rather than the company: Themes (who works in which kind of
// medicine) and Runway (how long the cash lasts against the next readout). Each fits the
// window; the one list with no upper length, a theme's programmes, moves in its own panel.
import {$, $$, rem, say, stacked} from "./frame.js";
import {MONTHS, esc} from "./core.js";

let A = null;
const el = () => $("#page");
const st = {theme: null, show: "all", asked: null, sort: "cash"};
const mon = (d) => (d ? `${d.length > 9 && d.slice(8, 10) !== "01" ? +d.slice(8, 10) + " " : ""}${MONTHS[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}` : "");
const m0 = (x) => (x == null ? "" : (Math.abs(x) / 1e6).toLocaleString("en-GB", {maximumFractionDigits: 0}));
const head = (title, note = "", right = "") => `<div class="ttl"><h2>${title}</h2><span class="m s el">${note}</span>${right}</div>`;

/* Rows share the height there is, between a readable least and a comfortable most. */
function share(list, least, most) {
  if (!list) return;
  const n = +list.dataset.rows, r = rem();
  if (stacked()) { list.style.setProperty("--rh", "1.9rem"); return; }
  list.style.setProperty("--rh", `${Math.max(least * r, Math.min(most * r, list.clientHeight / n)).toFixed(2)}px`);
}

/* ---- Themes ---- */
const STAGES = [["Marketed", "#4C9A7A"], ["Phase 3 and 4", "#8B7FC7"], ["Phase 2", "#6E66A0"], ["Phase 1", "#4C4A72"], ["No trial on file", "#33454B"]];
const stageOf = (k) => (k === "Marketed" ? 0 : /4|3/.test(k) ? 1 : /2/.test(k) ? 2 : /1/.test(k) ? 3 : 4);
function mix(t, most) {
  const n = [0, 0, 0, 0, 0];
  for (const [k, v] of Object.entries(t.stage_mix)) n[stageOf(k)] += v;
  const say = Object.entries(t.stage_mix).map(([k, v]) => `${k} ${v}`).join(", ");
  return `<span class="mix" title="${esc(say)}"><i style="width:${(100 * t.assets) / most}%">${n.map((v, i) => (v ? `<u style="flex:${v};background:${STAGES[i][1]}"></u>` : "")).join("")}</i></span>`;
}
function themes() {
  const rows = A.themes, c = A.coverage, most = Math.max(...rows.map((t) => t.assets), 1);
  if (!rows.some((t) => t.theme === st.theme)) st.theme = rows[0].theme;
  const d = A.details[st.theme] || {assets: [], platform: []}, t = rows.find((x) => x.theme === st.theme);
  const list = d.assets.filter((a) => st.show === "all" || !!a.is_marketed === (st.show === "marketed"));
  const sold = d.assets.filter((a) => a.is_marketed).length, brief = A.briefs[st.theme] || {};
  const cos = [...d.platform].sort((a, b) => b.assets - a.assets);
  el().className = "cohort themes";
  el().innerHTML = `<section class="p">
    ${head("Themes across coverage", `${rows.length}, by companies`, `<span class="keys2">${STAGES.map(([n, k]) => `<i style="background:${k}"></i>${n}`).join("")}</span>`)}
    <div class="row hd th"><span>Theme</span><span class="r" title="Companies with a programme that states this modality">Companies</span><span class="r">Programmes</span><span>By stage</span><span class="r">Marketed</span><span class="r" title="Changes recorded in the last 90 days">Changes, 90 days</span><span>Most programmes</span><span class="r" title="Companies whose own annual filing describes this platform">On platform</span><span title="Companies that describe the platform and have no classified programme">Platform only</span></div>
    <div class="fill even" data-rows="${rows.length}">${rows.map((r) => `<button class="row th" data-theme="${esc(r.theme)}" aria-pressed="${r.theme === st.theme}"><span class="name el">${esc(r.theme)}</span><span class="r">${r.companies}</span><span class="r">${r.assets}</span>${mix(r, most)}<span class="r">${r.marketed}</span><span class="r">${r.changes}</span><span class="el m" title="${esc(r.top_companies.map((x) => `${x.ticker} ${x.assets}`).join(", "))}">${r.top_companies.slice(0, 4).map((x) => `<b>${esc(x.ticker)}</b> ${x.assets}`).join("&ensp;")}</span><span class="r">${r.platform_companies.length}</span><span class="el m" title="${esc(r.platform_only.join(", "))}">${esc(r.platform_only.join(", "))}</span></button>`).join("")}</div>
    <p class="m s foot">${c.tagged} of ${c.assets.toLocaleString("en-GB")} programmes state what they are, read from the drug's name or label, so programme counts are a floor. ${c.companies_on_platform} of ${c.companies} companies describe a platform in their own annual filing: the better guide to who works in a theme.${c.companies_unreached.length ? ` Neither reaches ${c.companies_unreached.map(esc).join(", ")}.` : ""}</p></section>
  <section class="p">
    ${head(esc(st.theme) + " programmes", `${sold} marketed, ${d.assets.length - sold} in development`, `<div class="sw">${[["all", "All"], ["marketed", "Marketed"], ["pipe", "Pipeline"]].map(([k, n]) => `<button data-show="${k}" aria-pressed="${st.show === k}">${n}</button>`).join("")}</div>`)}
    <div class="row hd pr"><span>Co.</span><span>Programme</span><span>Stage</span><span class="r">Trials</span><span title="The words the theme was read from">Read from</span><span>Source</span></div>
    <div class="fill list">${list.map((a) => `<div class="row pr ${a.is_marketed ? "" : "pipe"}"><b>${esc(a.ticker)}</b><span class="name el" title="${esc(a.name)}">${esc(a.name)}</span><span class="el ${a.is_marketed ? "up" : ""}">${a.is_marketed ? "Marketed" : esc(a.phase || "none on file")}</span><span class="r">${a.trials}</span><span class="el m" title="${esc(a.evidence)}">${esc(a.evidence)}</span><span class="el m">${esc(a.source)}</span></div>`).join("") || '<p class="m s">None on file.</p>'}</div></section>
  <section class="p">
    ${head("Companies that describe this platform", `${cos.length}, in their own annual filing`)}
    <div class="fill list">${cos.map((r) => `<div class="row pf"><b title="${esc(r.company)}">${esc(r.ticker)}</b><span class="r ${r.assets ? "" : "m"}" title="Classified programmes">${r.assets}</span><span class="el m" title="${esc(r.evidence)}">${esc(r.evidence)}</span></div>`).join("") || '<p class="m s">No company in coverage describes it in its filing.</p>'}</div></section>
  <section class="p">
    ${head(`Brief on ${esc(st.theme)}`, brief.html ? esc(brief.by || "") : "", `<button class="btn sm" data-brief ${st.asked === st.theme ? "disabled" : ""}>${st.asked === st.theme ? "Reading coverage\u2026" : brief.html ? "Write it again" : "Write the brief"}</button>`)}
    ${brief.warn ? `<p class="flag s">${esc(brief.warn)}</p>` : ""}
    <div class="fill list note">${brief.html || `<p class="m">None written yet. The button reads ${esc(st.theme)} across the ${t.companies} companies working in it. With no model key it states the shape and no view, and says so.</p>`}</div></section>`;
}

/* ---- Runway ---- */
const DAY = 864e5, SPAN = 60;
function runway() {
  const rows = A.rows, from = Date.parse(A.today), end = from + SPAN * 30.44 * DAY;
  const at = (d) => (100 * (Date.parse(d.length === 7 ? d + "-15" : d.slice(0, 10)) - from)) / (end - from);
  const years = [];
  for (let y = +A.today.slice(0, 4) + 1; Date.parse(`${y}-01-01`) < end; y++) years.push([y, at(`${y}-01-01`)]);
  const grid = years.map(([, x]) => `<u style="left:${x}%"></u>`).join("");
  const care = (r) => [r.burn_flattered ? "burn offset by a receipt" : "", r.includes_investments ? "" : "cash line only"].filter(Boolean).join(", ");
  const late = rows.filter((r) => r.funded_to_readout === false && !r.burn_flattered);
  const silent = rows.filter((r) => r.funded_to_readout == null && r.runway_months && r.runway_months < 24);
  const share12 = (x) => (x == null ? "" : `${Math.round(x * 100)}%`);
  el().className = "cohort runway";
  el().innerHTML = `<section class="p">
    ${head("Cash runway, clinical-stage companies", `${rows.length}, shortest first`, `<span class="keys2"><i style="background:#C99A4A"></i>under two years<i style="background:#4C9A7A"></i>two years or more<em class="di"></em>next readout<em class="di late"></em>after the cash</span>`)}
    <div class="row hd rw"><span>Co.</span><span>Company</span><span class="r" title="Cash and marketable securities, millions">Cash, m</span><span class="r" title="Raised after the balance sheet date, which no filing's figures carry yet">Raised since</span><span class="r" title="Operating cash used in the last twelve months, millions">Burn a year</span><span class="r">Months</span><span class="ax">${years.map(([y, x]) => `<em style="left:${x}%">${y}</em>`).join("")}</span><span>Next readout</span><span class="r" title="Dated events before the cash runs out">Events first</span><span class="r" title="Share of companies with this many months of cash whose financing over the next year passed 10% of their cash. 573 company-quarters, mostly 2020 on.">Peers raised</span><span class="r" title="Growth in diluted shares over the next year at companies with this much cash, less the 7.5% of companies with five years of cash (employee stock).">New shares</span><span class="r">As of</span></div>
    <div class="fill even" data-rows="${rows.length}">${rows.map((r) => {
      const mth = r.runway_months, n = r.next_catalyst, x = n ? at(n.expected_date) : null, w = r.cash_out ? Math.min(100, at(r.cash_out)) : 0, p = r.expected_raise || {}, bad = r.funded_to_readout === false, c = care(r);
      return `<div class="row rw ${r.ticker === A.ticker ? "me" : ""}"><b>${esc(r.ticker)}</b><span class="name el" title="${esc(r.name)}${c ? ": " + c : ""}">${esc(r.name.replace(/,? (Inc\.?|Ltd\.?|AG|N\.V\.|plc|Corporation|Company)$/i, ""))}${c ? ' <span class="flag" aria-label="read with care">*</span>' : ""}</span><span class="r">${m0(r.cash)}</span><span class="r m">${m0(r.raised_since)}</span><span class="r">${m0(r.burn_annual)}</span><span class="r"><b>${mth == null ? "" : Math.round(mth)}</b></span><span class="ax" title="${r.cash_out ? `Cash out ${mon(r.cash_out.slice(0, 7))}` : "No free data"}">${grid}<i style="width:${w}%;background:${mth < 24 ? "#C99A4A" : "#4C9A7A"}"></i>${x != null && x >= 0 && x <= 100 ? `<em class="di ${bad ? "late" : ""}" style="left:${x}%"></em>` : ""}</span><span class="el ${n ? (bad ? "down" : "") : "m"}" title="${esc(n?.title || "Nothing dated on the registry")}">${n ? mon(n.expected_date) : "none dated"}</span><span class="r">${r.catalyst_count || ""}</span><span class="r m">${share12(p.p_raise_12m)}</span><span class="r m">${p.extra_shares_12m == null ? "" : (p.extra_shares_12m * 100).toFixed(1) + "%"}</span><span class="r m">${mon((r.cash_as_of || "").slice(0, 7))}</span></div>`;
    }).join("")}</div></section>
  <section class="p">
    ${head("Readout lands after the cash", String(late.length))}
    ${late.length ? late.map((r) => `<div class="card2"><p><b>${esc(r.ticker)}</b> <span class="down">${Math.round(r.runway_months)} months, out ${mon(r.cash_out.slice(0, 7))}</span></p><p class="m">${m0(r.cash)}m against ${m0(r.burn_annual)}m a year${r.raised_since ? `, with ${m0(r.raised_since)}m raised since` : ""}. Next readout ${mon(r.next_catalyst.expected_date)}: ${esc(r.next_catalyst.title)}</p></div>`).join("") + '<p class="m s">These have to raise money on no new data. Registry dates tend to slip, which makes it worse.</p>' : '<p class="m">None. Every company with a dated readout reaches it on the cash it has.</p>'}
    ${head("No dated readout on file", String(silent.length))}
    <p class="chips2">${silent.map((r) => `<span><b>${esc(r.ticker)}</b> ${Math.round(r.runway_months)} months</span>`).join("")}</p>
    <p class="m s">Each has under two years of cash. Usually a gap in the registry rather than no plans, so read it as unknown.</p>
    ${head("How to read this")}
    <p class="m s">Months are cash and securities, plus anything raised since the balance sheet, over the last year's operating burn. Not a forecast: a raise, a cut or a partner moves it the same day.</p>
    <p class="m s">Peers raised and New shares: what companies with this much cash did over the next year, not a view of this one.</p>
    <p class="m s"><span class="flag">*</span> Read with care: ${rows.filter(care).map((r) => `${esc(r.ticker)} (${care(r)})`).join(", ") || "none"}.</p></section>`;
}

export function render(args) {
  A = args;
  if (args.page === "themes" && A.briefs[st.asked]?.stamp !== st.was) st.asked = null;
  draw();
}
function draw() {
  const kept = $$(".list", el()).map((x) => x.scrollTop);
  if (!(A.themes || A.rows)?.length) {
    el().className = "cohort one";
    el().innerHTML = `<section class="p empty"><h2>${A.page === "themes" ? "No themes yet" : "No clinical-stage companies on file"}</h2><p class="m">${A.page === "themes" ? "Themes are read from each drug's name and label. Refresh all brings them in." : "A company counts when it reports neither inventory nor a cost of revenue. Refresh all brings the figures in."}</p></section>`;
    return;
  }
  (A.page === "themes" ? themes : runway)();
  $$(".list", el()).forEach((x, i) => { x.scrollTop = kept[i] || 0; });
  layout();
}
export function layout() {
  if (!A) return;
  $$(".even", el()).forEach((x) => share(x, A.page === "themes" ? 1.7 : 1.28, A.page === "themes" ? 2.5 : 2));
}
document.addEventListener("click", (e) => {
  if (!A || !["themes", "runway"].includes(A.page)) return;
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.theme) { st.theme = b.dataset.theme; draw(); $$(".list", el()).forEach((x) => { x.scrollTop = 0; }); $(`[data-theme="${CSS.escape(st.theme)}"]`)?.focus({preventScroll: true}); }
  else if (b.dataset.show) { st.show = b.dataset.show; draw(); }
  else if ("brief" in b.dataset) { st.asked = st.theme; st.was = A.briefs[st.theme]?.stamp; say({brief: st.theme}); draw(); }
});
