// "Everything on this readout": is it likely to pass, and what says so; then the earlier trials,
// what to look for, and what the result does to our value.
import { $, seenFrom, stacked } from "./frame.js";
import {
  C,
  LEAN,
  RES,
  cap,
  chip,
  cur,
  design,
  disease,
  esc,
  http,
  moveFor,
  money,
  n0,
  num,
  plain,
  plainDate,
  recordable,
  said,
  sg,
  val,
  verdict,
  when,
  why,
} from "./core.js";
import { record, recorder } from "./panels.js";

/* A source by its key: its name, linked. */
const src = (k) => {
  const s = C.src[k];
  return s ? ` <a class="src" href="${esc(s[1])}" target="_blank" rel="noopener">${esc(s[0])}</a>` : "";
};
function trials(r, e, b) {
  const hp = e?.trials?.some((t) => t.p);
  if (e?.trials?.length)
    return `<table class="tt"><thead><tr><th>Trial</th><th>Stage</th><th>Ended</th><th class="r">Patients</th><th class="r">Weeks</th><th>Measured</th><th class="r">Drug</th><th class="r">Against</th>${hp ? '<th class="r">p</th>' : ""}<th class="r">Result</th></tr></thead><tbody>${e.trials.map((t) => `<tr><td>${esc(t.name)}${src(t.s)}</td><td>Ph ${esc(t.ph)}</td><td class="n">${esc(t.d)}</td><td class="mo r">${n0(t.n)}</td><td class="mo r">${t.wk ?? ""}</td><td>${esc(t.m)}</td><td class="mo r">${esc(t.v)}</td><td class="mo r m">${esc(t.c)}</td>${hp ? `<td class="mo r m n">${esc(t.p)}</td>` : ""}<td class="r n">${t.res ? `<b class="${RES[t.res][1]}">${RES[t.res][0]}</b>` : '<span class="m">No test</span>'}</td></tr>`).join("")}</tbody></table>`;
  const l = b?.t || [],
    a = b?.a || [],
    out = [];
  if (a.length)
    out.push(
      `<p class="sub2">Announced by the company</p>` +
        a
          .map(
            (x) =>
              `<a class="ann" ${http(x.url) ? `href="${http(x.url)}" target="_blank" rel="noopener"` : ""}><span class="mo m n">${esc(x.d)}</span><span class="m n">Ph ${esc(x.ph)}</span><span class="q2">${esc(x.q)}</span><b class="${x.ok ? "up" : "down"}">${x.ok ? "Met" : "Missed"}</b></a>`,
          )
          .join(""),
    );
  if (l.length)
    out.push(
      `${a.length ? '<p class="sub2">On the trial registry</p>' : ""}<table class="tt"><thead><tr><th>Trial</th><th>Stage</th><th>Ended</th><th class="r">Patients</th><th>In</th><th>Main measure</th><th class="r">Gap</th><th class="r">p</th></tr></thead><tbody>${l
        .map((t) => {
          const eff = t.v == null ? "" : /ratio/i.test(t.pt || "") ? Number(t.v).toFixed(2) : sg(t.v, Math.abs(t.v) < 10 ? 2 : 1),
            P = String(t.p || "")
              .replace(/^(<?)\s*\./, "$10.")
              .replace(/^<?\s*0\.0+$/, "<0.0001");
          return `<tr><td><a href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.name)}</a></td><td>Ph ${esc(t.ph)}</td><td class="n">${esc(t.d)}</td><td class="mo r">${n0(t.n)}</td><td class="lim" title="${esc(t.cond)}">${esc(cap((t.cond || "").split(", ")[0]))}</td><td class="lim" title="${esc(t.m)}">${t.m ? esc(t.m) : '<span class="m">no results posted</span>'}</td><td class="mo r n" data-tip="${esc(esc(t.pt || ""))}${t.lo != null && t.hi != null ? `, 95% range ${esc(t.lo)} to ${esc(t.hi)}` : ""}">${eff}</td><td class="mo r n">${P ? `<b class="${t.win ? "up" : "down"}">${esc(P)}</b>` : ""}</td></tr>`;
        })
        .join(
          "",
        )}</tbody></table><p class="s m" style="margin-top:.4rem">${l.some((t) => t.p) ? "First main measure only, at its best dose. Green is under 0.05. " : ""}${b.n > l.length ? `Latest ${l.length} of ${b.n} on file. ` : ""}Some may be in other diseases or against other drugs.</p>`,
    );
  return (
    out.join("") ||
    `<p class="say">${C.failed ? "The earlier trials did not load." : `No earlier Phase 2 or 3 result for ${esc(r.drug)} is on file${e?.trials ? ", and we found none published" : ""}. There is no track record to judge it by.`}</p>`
  );
}
function doses(c) {
  const mx =
      Math.max(
        ...c.arms.map((a) => Math.max(Math.abs(a[1]), Math.abs(a[2] ?? 0), Math.abs(a[3] ?? 0))),
        Math.abs(c.ref?.[1] ?? 0),
      ) * 1.04,
    X = (v) => (Math.abs(v) / mx) * 100,
    f = (v) => (v < 0 ? "−" : "") + (Math.abs(v) >= 200 ? Math.abs(v) : Math.abs(v).toFixed(1)) + (c.u === "%" ? "%" : "");
  return `<div class="ds"><h4>${esc(c.t)}${src(c.s)}</h4>${c.arms
    .map((a) => {
      const lo = a[2] == null ? null : Math.min(Math.abs(a[2]), Math.abs(a[3])) * (a[2] * a[3] < 0 ? 0 : 1),
        hi =
          a[2] == null
            ? null
            : Math.max(Math.abs(a[2]), a[2] * a[3] < 0 && Math.abs(a[3]) > Math.abs(a[2]) ? Math.abs(a[2]) : Math.abs(a[3]));
      return `<div class="dr"><span class="el${a[4] ? " m" : ""}">${esc(a[0])}</span><div class="dt2" ${a[2] == null ? "" : `data-tip="95% range ${f(a[2])} to ${f(a[3])}"`}><i class="${a[4] ? "pb" : ""}" style="width:${X(a[1])}%"></i>${hi == null ? "" : `<u style="left:${X(lo)}%;width:${X(hi) - X(lo)}%"></u>`}${c.ref ? `<s style="left:${X(c.ref[1])}%"></s>` : ""}</div><span class="mo r">${f(a[1])}</span></div>`;
    })
    .join("")}
  ${c.ref ? `<p class="s m">Dashed line: ${esc(c.ref[0])}, <span class="mo">${f(c.ref[1])}</span>.${src(c.ref[2])} A different trial, so a guide only.</p>` : ""}</div>`;
}
export function full() {
  const r = cur(),
    g = r.g,
    e = r.ev,
    b = C.book[r.aid],
    fda = r.ph === "FDA",
    vd = verdict(r, e),
    m = moveFor(r);
  const li = (k, v) => (v == null || v === "" ? "" : `<div class="kv"><span class="m">${k}</span><span>${v}</span></div>`);
  const pts = (l, c, t, no) =>
    `<div><h3 class="${c}">${t}</h3>${l?.length ? `<ul class="pts ${c}">${l.map((p) => `<li>${esc(p[0])}${src(p[1])}</li>`).join("")}</ul>` : `<p class="m">${no}</p>`}</div>`;
  const rg = /\((\d+)-(\d+)%\)/.exec(g?.range || ""),
    P = g ? Math.round(g.p * 100) : 0;
  const from = !g
      ? ""
      : g.stated
        ? "set by hand"
        : /^(phase|nda)/i.test(g.basis)
          ? "the usual rate for its stage and disease"
          : "worked back from our odds of approval",
    ann = (b?.a || [])[0];
  const seen = (b?.t || []).filter((t) => t.p),
    won = seen.filter((t) => t.win).length;
  const say = e
    ? e.say
    : g
      ? `We have not read this drug's papers yet, so this rests on ${g.stated ? "odds set by hand" : from.replace("worked", "odds worked")}.${ann ? ` The company reported a ${ann.ok ? "win" : "miss"} for it in ${ann.d}.` : ""}${seen.length ? ` On file, ${won} of ${seen.length} earlier trials beat their comparison on the main measure.` : ""}`
      : plain(r);
  const odds = g
    ? `<div class="od2"><div class="odh"><b class="mo">${esc(g.odds)}</b><span>odds in our value<br><span class="m">${from}</span></span>${e?.analysts ? `<b class="mo sec">${e.analysts.odds}%</b><span>analysts' odds<br><span class="m">${esc(e.analysts.by)}</span></span>` : ""}</div>
    <div class="sc" role="img" aria-label="${P}% on a scale of 0 to 100">${rg ? `<i style="left:${rg[1]}%;width:${rg[2] - rg[1]}%" data-tip="The usual rate is measured on past drugs. Its range is ${rg[1]}% to ${rg[2]}%."></i>` : ""}<b style="left:${P}%"></b>${e?.analysts ? `<em style="left:${e.analysts.odds}%" data-tip="Analysts' average. Source: ${esc(C.src[e.analysts.s]?.[0] || "not on file")}"></em>` : ""}</div><div class="scx mo"><span>0%</span><span>50%</span><span>100%</span></div>
    <p class="lk">This drug's evidence against a typical one at this stage</p><div class="ln" role="img" aria-label="${e && e.lean != null ? LEAN[e.lean + 2] : "Not judged"}">${LEAN.map((x, i) => `<span class="${e && e.lean === i - 2 ? "on " + (i > 2 ? "up" : i < 2 ? "down" : "") : ""}"><i></i>${x}</span>`).join("")}</div>${e?.lean == null ? `<p class="s m">${e ? "Nothing published to judge it on." : "Not judged yet."}</p>` : ""}</div>`
    : "";
  const strip = g
    ? `<div class="st"><span>Our value if it ${fda ? "is approved" : "works"} <b class="mo up">${sg(g.gain)}</b></span><span>if it ${fda ? "is refused" : "fails"} <b class="mo down">${sg(-g.risk)}</b></span>${m ? `<span class="hide">Likely share move <b class="mo up">${esc(m.worksText)}</b> or <b class="mo down">${esc(m.failsText)}</b></span>` : ""}</div>`
    : "";
  const det = `${r.title ? `<p class="m">${esc(r.title)}</p>` : ""}<div class="g2">${li("Name", esc(r.study))}${li("Registry", r.nct && http(r.url) ? `<a href="${http(r.url)}" target="_blank" rel="noopener">${esc(r.nct)}</a>` : esc(r.nct))}${e?.then_now ? "" : li("Patients", n0(r.n))}${li("Design", esc(design(r)))}${li("Status", esc(r.status))}${li("Started", esc(r.start))}${li("Expected", esc(plainDate(r.window || r.reg)))}${r.slip ? li("Moved", `<span class="flag">${esc(r.slip.old)} to ${esc(r.slip.new)}</span>`) : ""}</div>
    ${r.said?.note ? `<p class="quote" style="margin-top:.5rem">${esc(said(r.said.note))} ${http(r.said.url) ? `<a href="${http(r.said.url)}" target="_blank" rel="noopener">Read it</a>` : ""}</p>` : ""}`;
  const peers = `${e?.peers?.length ? `<h3>Others that have tried</h3><div class="pes">${e.peers.map((x) => `<div class="pe"><b class="el" title="${esc(x[0])}">${esc(x[0])}</b><b class="${RES[x[2]][1]}">${RES[x[2]][0]}</b><span>${esc(x[1])}${src(x[3])}</span></div>`).join("")}</div>` : ""}`;
  const studs = `${g?.studies?.length > 1 ? `<p class="sub2">All studies behind this result</p>${g.studies.map((s) => `<div class="leg" style="grid-template-columns:minmax(0,1fr) 6.6rem"><a class="el m" href="https://clinicaltrials.gov/study/${esc(s.nct)}" target="_blank" rel="noopener" title="${esc(s.title)}">${esc(s.title)}</a><span class="mo s r n">${esc(s.done)}</span></div>`).join("")}` : ""}`,
    left = e && !e.doses && (e.then_now || e.peers?.length || (e.trials && !e.trials.length)),
    study = `<h3>${fda ? "The filing" : "The trial"}</h3>${(r.title || r.nct || r.said?.note || r.window || r.reg ? det : "") || `<p class="m">${fda ? "No filing date or FDA date is on file yet." : "No trial is on the calendar for this readout yet."}</p>`}`;
  sheet(
    `<b>${esc(r.drug)}</b>${chip(r)}<span class="mo ${r.od ? "flag" : ""}">${when(r)}</span><span class="m el">${esc(disease(r))}</span>${strip}`,
    `
  <section class="bx vd ${e ? "" : g ? "half" : "one"}"><div class="vw"><p class="m">${!g ? "Not in our value" : fda ? "Is it likely to be approved?" : "Is it likely to pass?"}</p><h2 class="${vd[1]}">${esc(g ? vd[0] : why(r.why))}</h2><p class="say">${esc(say)}</p>${e ? odds : ""}</div>${e ? "" : odds}
    ${e ? `<div class="pc">${pts(e.pro, "up", fda ? "Points to approval" : "Points to a pass", "Nothing on file yet.")}${pts(e.con, "down", fda ? "Points against" : "Points to a miss", "Nothing on file.")}</div>` : ""}</section>
  <div class="two2"><section class="bx"><h3>What the earlier trials showed</h3>${trials(r, e, b)}${e?.doses ? doses(e.doses) : ""}${e?.then_now ? peers : ""}${left ? study : ""}${e?.then_now && !left ? "" : studs}</section>
  <section class="bx side">${e?.look_for?.length ? `<h3>What to look for</h3>${e.look_for.map((x) => `<div class="kv wd"><span class="m">${esc(x[0])}</span><span>${esc(x[1])}${src(x[2])}</span></div>`).join("")}` : r.end ? `<h3>What to look for</h3><p>${esc(r.end)}</p>` : ""}
    ${e?.then_now ? `<h3>Last trial and this one</h3><div class="tn"><span></span><span class="m">Then</span><span class="m">Now</span>${e.then_now.map((x) => `<span class="m">${esc(x[0])}</span><span>${esc(x[1])}</span><span class="${x[1] === x[2] || x[2] === "The same" ? "m" : ""}">${esc(x[2])}</span>`).join("")}</div>` : ""}
    ${e?.size ? `<h3>Is the trial big enough?</h3><p>Yes. With about ${n0(e.size.per)} people in a group it would catch a true gap of <b class="mo">${e.size.gap}</b> points nine times in ten, against ${esc(e.size.seen)}. <span class="m">Our estimate, taking equal groups and the spread seen in its Phase 2 (${e.size.sd} points).</span></p>` : ""}${e?.then_now ? "" : peers}${e?.then_now || left ? "" : study}</section></div>
  <div class="cols low" style="--n:${(g ? 2 : 1) + (e?.then_now && !left ? 1 : 0)}">${g ? `<section class="bx"><h3>What it does to our value, ${C.cur} a share</h3>${li("Today", `<span class="mo">${val(g.now)}</span>`)}${li(fda ? "If approved" : "If it works", `<span class="mo up">${val(g.pass)}</span>`)}${li(fda ? "If refused" : "If it fails", `<span class="mo down">${val(g.fail)}</span>`)}${g.held > 0.005 ? `<p class="s m">${esc(g.heldNote)}</p>` : ""}${g.steps?.length ? `<p class="sub2">Odds of each step, and our value once passed</p>${g.steps.map((s) => `<div class="leg"><span>${esc(s.k)}</span><span class="mo r">${(s.p * 100).toFixed(0)}%</span><span class="mo r">${num(s.v)}</span></div>`).join("")}` : ""}${li("Approval, now", g.appr)}${li("After a win", g.apprPass)}${li("After a miss", g.apprFail)}<p class="s m" style="margin-top:.4rem">${esc(cap(g.basis.replace(/; a failure is taken at nil.*$/, "").replace(/PoS/g, "odds")))}.</p></section>` : ""}
  ${e?.then_now && !left ? `<section class="bx">${study}${studs}</section>` : ""}
  <section class="bx">${g ? `<h3>Market and cost</h3>${li("Peak sales", g.peak ? `<span class="mo">${money(g.peak)}</span>${g.peakYear ? " in " + g.peakYear : ""}` : null)}${li("Launch in the model", g.launchYear)}${li("Exclusivity ends", g.loe)}${li("Earliest approval", esc(g.launch))}${li("Cost to reach it", g.cost == null ? null : money(g.cost))}${g.facts.map((x) => `<div class="kv" data-tip="${esc(esc(x[3] || x[2]))}"><span class="m">${esc(x[0])}</span><span class="mo">${esc(x[1])}</span></div>`).join("")}${g.costNote ? `<p class="s m">${esc(cap(g.costNote))}.</p>` : ""}` : ""}
  <h3>Same or a related disease elsewhere</h3>${r.same?.length ? r.same.map((w) => `<div class="leg" style="grid-template-columns:3.2rem minmax(0,1fr) 3.4rem 8.2rem"><b class="mo">${w.t}</b><span class="el">${esc(w.drug)} <span class="m">${esc(w.dis)}</span></span><span class="m s">${esc(w.ph)}</span><span class="mo s r el">${when(w)}</span></div>`).join("") : '<p class="m">None on file at another covered company.</p>'}
  ${g ? `<h3>Record the outcome</h3>${recordable(r) ? `${recorder("resolve", g.rec)}<p class="m s" style="margin-top:.4rem">Recording moves the odds and our value of ${esc(C.name)}. It asks once more before it does.</p>` : `<p class="m">${esc(plainDate(g.recNo))}</p>`}` : ""}</section></div>
  <p class="s m fn">${e ? `The verdict and the evidence scale are Claude's reading of the sources linked here${e.read_on ? `, on ${esc(plainDate(e.read_on))}` : ""}, for you to accept or change. They have not moved the odds in our value. ` : ""}${g ? `${record()}. ` : ""}${e ? "Papers found through PubMed." : ""}</p>`,
  );
}
function sheet(h, b) {
  const o = $("#over");
  o.hidden = false;
  o.style.paddingTop = stacked() ? seenFrom() + 12 + "px" : "";
  o.innerHTML = `<div class="sheet ev" role="dialog" aria-modal="true"><div class="hh">${h}<button class="btn x" data-shut>Close</button></div><div class="in">${b}</div></div>`;
  $("[data-shut]", o).focus();
}
