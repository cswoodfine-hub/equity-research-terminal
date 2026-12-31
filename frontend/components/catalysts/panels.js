// The Catalysts tab's panels: what is at stake, the timeline, the list, the selected readout and
// the column of results. Each writes its own section and returns nothing.
import { $, $$, rem, stacked } from "./frame.js";
import {
  C,
  S,
  MON,
  cap,
  chip,
  cur,
  design,
  disease,
  esc,
  http,
  inSlot,
  kind,
  money,
  months,
  moveFor,
  n0,
  num,
  paged,
  pc,
  picked,
  plain,
  plainDate,
  quarter,
  said,
  saysWho,
  sg,
  signed,
  slot,
  slotName,
  weight,
  when,
  why,
} from "./core.js";

/* The odds' track record, which every page that shows a stake carries. */
export const record = () =>
  !C.scored ? "No odds scored yet" : `Odds ${C.edge ? "have beaten" : "not yet better than"} a flat guess, ${C.scored} scored`;

/** The whole page, from the payload and the reader's choices. */
export function draw() {
  $("#page").innerHTML =
    `<section class="p" id="stake"></section><section class="p" id="time"></section><div id="left"><section class="p" id="list"></section><section class="p" id="runs" hidden></section></div><section class="p" id="card"></section><aside id="rail"></aside>`;
  stake();
  time();
  rail();
  kin();
  runs();
  list();
  card();
}

/* ---- what is at stake ---- */
function stake() {
  const t = C.tot,
    next = C.rows.find((r) => !r.od && !r.later && r.day && r.est !== "earliest"),
    any = t.n_gates > 0;
  const pct = (v) => (!C.close ? "" : ", " + ((v / C.close) * 100).toFixed(v / C.close < 0.1 ? 1 : 0) + "% of the price"),
    w = Math.max(t.gain + t.risk, 0.01);
  $("#stake").innerHTML = `<div class="h"><h2>What is at stake</h2><span class="m x">next two years, ${C.cur} a share</span></div>
  ${
    any
      ? `<div class="big"><div><b class="up">${sg(t.gain)}</b><span>if all work${pct(t.gain)}</span></div><div><b class="down">${sg(-t.risk)}</b><span>if all fail${pct(t.risk)}</span></div></div>
  <div class="scale" aria-hidden="true"><i class="a" style="width:${(t.risk / w) * 100}%"></i><i class="b" style="width:${(t.gain / w) * 100}%"></i></div>`
      : `<p class="say" style="font-size:1.15rem;margin:auto 0">None of the readouts ahead moves our value of ${esc(C.name.replace(/\.$/, ""))}.</p>`
  }
  <div class="six"><div><b>${next ? when(next) : "none"}</b><span>${next ? "next, " + esc(next.drug) : "dated readouts"}</span></div><div><b>${t.n_gates} of ${t.n_rows}</b><span>carry a value</span></div><div><b class="${t.n_overdue ? "flag" : ""}">${t.n_overdue}</b><span>overdue</span></div></div>`;
}

/* ---- when they land ---- */
export function time() {
  const el = $("#time"),
    sw = [
      ["12", "1 year"],
      ["24", "2 years"],
      ["area", "By area"],
    ],
    on = S.view === "area" ? "area" : String(S.span);
  el.innerHTML = `<div class="h"><h2>When they land</h2><span class="m x el">${S.view === "area" ? "readouts a month, green where one is valued" : "change in our value, " + C.cur + " a share"}</span><div class="sw">${sw.map(([k, t]) => `<button data-view="${k}" aria-pressed="${on === k}">${t}</button>`).join("")}</div></div><div class="fill" id="tl"></div>`;
  (S.view === "area" ? heat : bars)($("#tl"));
}
function bars(el) {
  const W = el.clientWidth,
    H = el.clientHeight,
    fs = rem(),
    ms = months(),
    by = {};
  C.rows.forEach((r) => (by[slot(r)] ??= []).push(r));
  const gO = by.od ? 6 * fs : 0,
    gL = by.later ? 6 * fs : 0,
    mw = (W - gO - gL) / ms.length,
    X = Object.fromEntries(ms.map((m, i) => [m, gO + i * mw]));
  const g = C.rows.filter((r) => r.g && slot(r) !== "later"),
    foot = 3.1 * fs,
    top = 3.6 * fs,
    bot = H - foot - 1.7 * fs;
  const up = Math.max(0.01, ...g.map((r) => r.g.gain)),
    dn = Math.max(0.01, ...g.map((r) => r.g.risk)),
    k = (bot - top) / (up + dn),
    z = top + up * k,
    mx = Math.max(up, dn);
  // one soft column a quarter, with its name and how many readouts it holds
  const qs = [];
  ms.forEach((m) => {
    const q = quarter(m),
      l = qs.at(-1);
    if (l?.k === q) l.w += mw;
    else qs.push({ k: q, x: X[m], w: mw });
  });
  if (by.od) qs.unshift({ k: "od", x: 0, w: gO });
  if (by.later) qs.push({ k: "later", x: W - gL, w: gL });
  let o = "",
    i = 0;
  const place = [];
  qs.forEach((q, j) => {
    const l = C.rows.filter((r) => inSlot(r, q.k)),
      wide = q.w > 4.6 * fs,
      c = q.x + q.w / 2;
    o += `<rect class="qb${j % 2 ? " odd" : ""}${S.month === q.k ? " on" : ""}" x="${q.x + 1}" y="0" width="${q.w - 2}" height="${H}" rx="4" ${l.length ? `data-month="${q.k}" data-tip="${esc(`<b>${slotName(q.k)}</b><br>${l.length} readout${l.length > 1 ? "s" : ""} or decisions, ${l.filter((r) => r.g).length} valued. Press to list them.`)}"` : 'style="pointer-events:none"'}/>`;
    if (!wide && q.w > 1.7 * fs)
      o += `<text class="ui so" x="${c}" y="${H - 1.65 * fs}" text-anchor="middle" pointer-events="none">${MON[q.k.slice(-1) * 3 - 1]}</text><text class="ui" x="${c}" y="${H - 0.5 * fs}" text-anchor="middle" pointer-events="none">${l.length || 0}</text>`;
    if (wide)
      o += `<text class="ui ${q.k === "od" ? "fl" : "so"}" x="${c}" y="${H - 1.65 * fs}" text-anchor="middle" pointer-events="none">${slotName(q.k)}</text><text class="ui" x="${c}" y="${H - 0.5 * fs}" text-anchor="middle" pointer-events="none">${l.length}</text>`;
  });
  o += `<line x1="0" x2="${W}" y1="${z}" y2="${z}" stroke="var(--rule2)"/>`;
  Object.entries(by).forEach(([m, l]) => {
    if (m === "later") return;
    const x = m === "od" ? 0 : X[m],
      w = m === "od" ? gO : mw,
      gs = l.filter((r) => r.g).sort((a, b) => a.day[1] - b.day[1]),
      bw = Math.min(1.05 * fs, (w - 2) / Math.max(1, gs.length) - 4);
    if (!g.length)
      l.slice(0, 4).forEach((r, q, a) => {
        const cx = x + w / 2 + (q - (a.length - 1) / 2) * 0.8 * fs;
        o += `<g class="gate" data-id="${r.id}" data-tip="${esc(tipOf(r))}"><circle class="dot" cx="${cx}" cy="${z}" r="${0.3 * fs}"/></g>${q ? "" : `<text class="ui nm2" x="${Math.min(W - 3 * fs, Math.max(3 * fs, cx))}" y="${z - fs}" text-anchor="middle" pointer-events="none">${esc(r.drug)}</text>`}`;
      });
    gs.forEach((r, q) => {
      const cx = x + w / 2 + (q - (gs.length - 1) / 2) * (Math.max(bw, 4) + 4),
        u0 = Math.max(0, r.g.gain * k),
        d0 = Math.max(0, r.g.risk * k),
        dot = Math.max(u0, d0) < 4,
        f = r.ph === "FDA",
        rx = Math.min(3, bw / 2);
      o += `<g class="gate${r.id === S.id ? " on" : ""}" data-id="${r.id}" data-tip="${esc(tipOf(r))}"><rect x="${cx - bw / 2 - 1}" y="${z - u0 - 6}" width="${bw + 2}" height="${u0 + d0 + 12}" fill="transparent"/>${dot ? `<circle class="dot" cx="${cx}" cy="${z}" r="${Math.min(0.24 * fs, bw / 2 + 0.6)}"/>` : `<rect class="grow u" style="--i:${i}" x="${cx - bw / 2}" y="${z - u0}" width="${bw}" height="${u0}" rx="${rx}" fill="url(#gu)"/><rect class="grow w" style="--i:${i++}" x="${cx - bw / 2}" y="${z}" width="${bw}" height="${d0}" rx="${rx}" fill="url(#gd)"/>`}<rect class="ring" x="${cx - bw / 2 - 2.5}" y="${z - Math.max(3, u0) - 2.5}" width="${bw + 5}" height="${Math.max(3, u0) + Math.max(3, d0) + 5}" rx="4"/>${f ? `<circle cx="${cx}" cy="${z}" r="${0.3 * fs}" fill="var(--fda)" stroke="var(--panel)" stroke-width="1.5"/>` : ""}</g>`;
      place.push([r, cx, z - u0, z + d0, bw]);
    });
  });
  // the largest few are named, with what each does to our value at the two ends of its bar
  const used = [],
    hit = (b, r) =>
      used.some((u) => b[0] < u[2] && b[2] > u[0] && b[1] < u[3] && b[3] > u[1]) ||
      place.some(([q, cx, a, c, w]) => q !== r && cx + w / 2 > b[0] && cx - w / 2 < b[2] && a - 2 < b[3] && c + 2 > b[1]);
  let names = "";
  place.sort((a, b) => weight(b[0]) - weight(a[0]));
  place
    .filter((p, j) => j < 7 && weight(p[0]) > mx * 0.1)
    .forEach(([r, cx, ty, by_, bw]) => {
      const w = Math.max(r.drug.length * 0.56, 4) * fs,
        x = Math.min(W - w / 2 - 2, Math.max(w / 2 + 2, cx));
      let set = false;
      for (let y = ty - 1.6 * fs; y > 0.7 * fs; y -= 0.6 * fs) {
        const b = [x - w / 2, y - 0.9 * fs, x + w / 2, y + 1.35 * fs];
        if (hit(b, r)) continue;
        used.push(b);
        set = true;
        names +=
          (ty - y > 2 * fs ? `<line x1="${cx}" x2="${cx}" y1="${y + 1.45 * fs}" y2="${ty - 3}" stroke="var(--rule2)"/>` : "") +
          `<g pointer-events="none"><text class="ui nm2${r.ph === "FDA" ? " ff" : ""}" x="${x}" y="${y}" text-anchor="middle">${esc(r.drug)}</text><text class="g" x="${Math.max(1.4 * fs, cx)}" y="${y + 1.08 * fs}" text-anchor="middle">${sg(r.g.gain, mx < 10 ? 1 : 0)}</text></g>`;
        const d = [cx - 1.6 * fs, by_ + 0.2 * fs, cx + 1.6 * fs, by_ + 1.35 * fs];
        if (!hit(d, r)) {
          used.push(d);
          names += `<text class="d" x="${Math.max(1.6 * fs, cx)}" y="${by_ + 1.1 * fs}" text-anchor="middle" pointer-events="none">${sg(-r.g.risk, mx < 10 ? 1 : 0)}</text>`;
        }
        break;
      }
      if (!set) {
        const y = by_ + 1.1 * fs,
          b = [x - w / 2, y - 0.9 * fs, x + w / 2, y + 1.35 * fs];
        if (b[3] < H - foot && !hit(b, r)) {
          used.push(b);
          set = true;
          names += `<g pointer-events="none"><text class="ui nm2${r.ph === "FDA" ? " ff" : ""}" x="${x}" y="${y}" text-anchor="middle">${esc(r.drug)}</text><text x="${x}" y="${y + 1.08 * fs}" text-anchor="middle"><tspan class="g">${sg(r.g.gain, mx < 10 ? 1 : 0)}</tspan> <tspan class="d">${sg(-r.g.risk, mx < 10 ? 1 : 0)}</tspan></text></g>`;
        }
      }
      if (!set)
        for (const y of [ty + 1 * fs, z - 0.4 * fs, z + 1.2 * fs]) {
          const x0 = cx + bw / 2 + 0.5 * fs,
            b = [x0, y - 0.9 * fs, x0 + w, y + 1.35 * fs];
          if (b[2] > W || hit(b, r)) continue;
          used.push(b);
          names += `<g pointer-events="none"><text class="ui nm2${r.ph === "FDA" ? " ff" : ""}" x="${x0}" y="${y}">${esc(r.drug)}</text><text x="${x0}" y="${y + 1.08 * fs}"><tspan class="g">${sg(r.g.gain, mx < 10 ? 1 : 0)}</tspan> <tspan class="d">${sg(-r.g.risk, mx < 10 ? 1 : 0)}</tspan></text></g>`;
          break;
        }
    });
  el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="Valued readouts by quarter with what each does to our value"><defs><linearGradient id="gu" x2="0" y2="1"><stop stop-color="#6FC09C"/><stop offset="1" stop-color="#4C9A7A" stop-opacity=".55"/></linearGradient><linearGradient id="gd" x2="0" y2="1"><stop stop-color="#C4553B" stop-opacity=".55"/><stop offset="1" stop-color="#E07C65"/></linearGradient></defs>${o}${names}${g.length ? "" : `<text class="ui so" x="${W / 2}" y="${1.4 * fs}" text-anchor="middle">No readout ahead carries a value</text>`}</svg>`;
}
const tipOf = (r) =>
  `<b>${esc(r.drug)}</b> ${esc(disease(r))}<br>${esc(r.ph)}, ${when(r)}${r.g ? `<br><span class="up">${sg(r.g.gain)}</span> if it works, <span class="down">${sg(-r.g.risk)}</span> if it fails, odds ${esc(r.g.odds)}` : ""}`;
function heat(el) {
  const ms = months(),
    ks = [
      ...(C.rows.some((r) => slot(r) === "od") ? ["od"] : []),
      ...ms,
      ...(C.rows.some((r) => slot(r) === "later") ? ["later"] : []),
    ],
    as = C.areas.map((a) => a[0]),
    cell = {};
  C.rows.forEach((r) => (cell[r.area + "|" + slot(r)] ??= []).push(r));
  const mx = Math.max(...Object.values(cell).map((v) => v.length));
  el.innerHTML = `<div class="heat" style="grid-template-columns:11rem repeat(${ks.length},minmax(0,1fr)) 4.4rem;grid-template-rows:repeat(${as.length},minmax(0,2.6rem)) 1.3rem;align-content:space-between">${as
    .map(
      (a) =>
        `<span class="lab el">${esc(a)}</span>` +
        ks
          .map((k) => {
            const l = cell[a + "|" + k] || [],
              v = l.filter((r) => r.g).length;
            return `<button ${
              l.length
                ? `data-cell="${esc(a)}|${k}" data-tip="${esc(
                    `<b>${esc(a)}, ${slotName(k)}</b><br>${l.length} ahead, ${v} valued<br>${l
                      .slice(0, 5)
                      .map((r) => esc(r.drug))
                      .join(", ")}${l.length > 5 ? " and others" : ""}`,
                  )}"`
                : 'disabled aria-hidden="true" tabindex="-1"'
            } class="${S.month === k && S.area === a ? "on" : ""}" style="${l.length ? `background:color-mix(in oklab, var(--${v ? "up" : "rule2"}) ${35 + (65 * l.length) / mx}%, var(--panel))` : ""}">${l.length || ""}</button>`;
          })
          .join("") +
        `<span class="mo s r" style="align-self:center">${sg(C.areas.find((x) => x[0] === a)[3], 1)}</span>`,
    )
    .join(
      "",
    )}<span></span>${ks.map((k) => `<span class="mon">${k === "od" ? "late" : k === "later" ? "later" : +k.slice(5) % 3 === 1 ? MON[+k.slice(5) - 1] : ""}</span>`).join("")}<span class="s m r">if all work</span></div>`;
}

/* ---- the list ---- */
const COLS = "grid-template-columns:7.2rem 3.1rem minmax(0,1fr) 3.4rem 6.6rem 15rem";
export function list() {
  const el = $("#list"),
    l = picked(),
    few = C.rows.length <= 12,
    mg = Math.max(0.01, ...C.rows.filter((r) => r.g).map((r) => r.g.gain)),
    mr = Math.max(0.01, ...C.rows.filter((r) => r.g).map((r) => r.g.risk)),
    zz = (mr / (mg + mr)) * 100;
  el.classList.toggle("tall", few);
  const f = S.month;
  el.innerHTML = `<div class="h"><h2>Readouts and decisions</h2>${f ? `<button class="pick" data-clear>${esc(slotName(S.month))} ✕</button>` : ""}<span class="x"></span>${few ? "" : `<select class="pick hide" id="area" aria-label="Disease area"><option value="">All areas ⌄</option>${C.areas.map((a) => `<option${S.area === a[0] ? " selected" : ""} value="${esc(a[0])}">${esc(a[0])} (${a[1]})</option>`).join("")}</select>`}<div class="sw"><button data-show="priced" aria-pressed="${S.show === "priced"}">Valued ${C.rows.filter((r) => r.g).length}</button><button data-show="all" aria-pressed="${S.show === "all"}">All ${C.rows.length}</button></div><div class="sw hide"><button data-sort="big" aria-pressed="${S.sort === "big"}">Biggest</button><button data-sort="soon" aria-pressed="${S.sort === "soon"}">Soonest</button></div></div>
  <div class="row hd" style="${COLS}"><span>Due</span><span>Stage</span><span>Drug and disease</span><span class="r">Patients</span><span>Odds it works</span><span class="dv" style="font-family:var(--ui);letter-spacing:0"><span class="r">fails</span><span style="text-align:center">Our value</span><span>works</span></span></div><div class="fill" id="rows"></div>
  <div class="ft"><span id="cnt"></span><span class="el" data-tip="${esc(esc(C.line))}">${record()}</span><span class="x"><button class="pick" data-pg="-1">Earlier</button><button class="pick" data-pg="1">Later</button></span></div>`;
  const box = $("#rows"),
    fs = rem(),
    H = box.clientHeight,
    qh = 1.35 * fs,
    dated = S.sort === "soon",
    qn = S.sort === "soon" ? new Set(l.map((r) => r.q)).size : 0,
    wide = C.rows.length <= 6 && l.length * 4.4 * fs + qn * qh <= H + 1,
    base = (wide ? 4.4 : few ? 2.85 : 1.62) * fs,
    rh = few ? Math.max(base, Math.min(base * 1.4, (H - 2 - qn * qh) / Math.max(1, l.length))) : base,
    pages = stacked() ? [l] : paged(l, H, rh, dated ? qh : 0);
  box.style.setProperty("--rh", few ? rh + "px" : "1.62rem");
  let q = null;
  S.page = Math.max(0, Math.min(S.page, pages.length - 1));
  const all = S.show === "all" && !S.area && !S.month ? C.rows : l;
  box.innerHTML =
    pages[S.page]
      .map((r) => {
        let h = "";
        if (S.sort === "soon" && r.q !== q) {
          q = r.q;
          const a = all.filter((x) => x.q === q),
            v = a.filter((x) => x.g),
            up = v.reduce((s, x) => s + x.g.gain, 0),
            dn = v.reduce((s, x) => s + x.g.risk, 0);
          h = `<div class="qt"><b class="${q === "Overdue" ? "flag" : ""}">${esc(q)}</b><span>${a.length}${S.show === "all" && v.length ? `, ${v.length} valued` : ""}</span>${v.length ? `<span class="x"><span class="${dn < 0 ? "up" : "down"}">${sg(-dn)}</span> &nbsp;<span class="${up < 0 ? "down" : "up"}">${sg(up)}</span></span>` : ""}</div>`;
        }
        const g = r.g,
          late =
            r.slip && r.slip.days >= 14
              ? `<span class="flag s" data-tip="${esc(`Date moved ${r.slip.days} day${r.slip.days > 1 ? "s" : ""} later, from ${r.slip.old} to ${r.slip.new}`)}">+${r.slip.days >= 60 ? Math.round(r.slip.days / 30.4) + "mo" : r.slip.days + "d"}</span> `
              : "";
        return (
          h +
          `<div class="row rw${r.id === S.id ? " on" : ""}" role="button" tabindex="0" data-id="${r.id}" style="${COLS}"><span class="d ${r.od ? "flag" : r.est === "FDA date" ? "fdat" : r.est === "registry" ? "m" : ""}" data-tip="${esc(saysWho(r) + (r.window ? "<br>" + esc(r.window) : ""))}">${when(r)}</span><span>${chip(r)}</span><span class="dm"><b class="el">${esc(r.drug)}</b><span class="m el">${late}${esc(few ? [disease(r), r.study].filter(Boolean).join(", ") : disease(r) || r.study || "")}</span>${wide && r.end ? `<span class="s m el">${esc(r.end)}</span>` : ""}</span><span class="fx r m">${n0(r.n)}</span>${g ? `<span class="odds"><span class="fx">${esc(g.odds)}</span><span class="split"><i style="width:${g.p * 100}%"></i></span></span><span class="dv" style="--z:${zz}%"><span class="r ${g.risk < 0 ? "up" : "down"}">${sg(-g.risk)}</span><span class="bar"><i class="l${g.held > g.risk * 0.5 ? " wt" : ""}" style="width:${(Math.max(0, g.risk) / (mg + mr)) * 100}%"></i><i class="g" style="width:${(Math.max(0, g.gain) / (mg + mr)) * 100}%"></i></span><span class="${g.gain < 0 ? "down" : "up"}">${sg(g.gain)}</span></span>` : `<span class="m s el" style="grid-column:5/7">${esc(why(r.why))}</span>`}</div>`
        );
      })
      .join("") || '<p class="m" style="padding:1rem 0">Nothing on file matches that choice.</p>';
  const a = pages.slice(0, S.page).reduce((s, x) => s + x.length, 0);
  $("#cnt").innerHTML = pages.length > 1 ? `${a + 1} to ${a + pages[S.page].length} of ${l.length}` : `${l.length} shown`;
  const [b1, b2] = $$(".ft button", el);
  b1.disabled = !S.page;
  b2.disabled = S.page >= pages.length - 1;
  b1.parentNode.hidden = pages.length < 2;
  if (S.sort === "big") {
    b1.textContent = "Bigger";
    b2.textContent = "Smaller";
  }
}
function kin() {
  const el = $("#kin"),
    few = C.rows.length <= 6;
  el.hidden = !few || !C.wide.length;
  if (el.hidden) return;
  el.innerHTML = `<div class="h"><h2>Same or a related disease</h2><span class="m x">at other companies</span></div><div class="fill" style="flex:0 1 auto">${C.wide
    .slice(0, 7)
    .map(
      (w) =>
        `<div class="row" style="grid-template-columns:3.2rem minmax(0,1fr) 3.4rem 7rem"><b class="mo">${w.t}</b><span class="el">${esc(cap(w.drug))} <span class="m s">${esc(cap(w.dis))}</span></span><span>${chip({ ph: w.ph.replace("Ph", "Ph "), mk: false })}</span><span class="mo s r m el">${when(w)}</span></div>`,
    )
    .join("")}</div>`;
  fit($(".fill", el));
}

/* ---- how long each study has run and what is left, for companies with few ---- */
function runs() {
  const el = $("#runs"),
    l = C.rows.length <= 6 ? C.rows.filter((r) => r.t0 && r.t1) : [];
  el.hidden = !l.length;
  if (el.hidden) return;
  const at = (t) => +new Date(t + "T00:00:00"),
    end = (r) => (r.at ? Math.max(at(r.at), at(r.t1)) : 0),
    now = at(C.today),
    a = Math.min(...l.map((r) => at(r.t0))),
    z = Math.max(...l.flatMap((r) => [at(r.t1), end(r)]), now),
    X = (d) => ((d - a) / (z - a)) * 100,
    ys = [];
  for (let y = new Date(a).getFullYear() + 1; y <= new Date(z).getFullYear(); y++) ys.push(y);
  el.innerHTML = `<div class="h"><h2>How long each study has run</h2><span class="m x">start to last patient measured, then the result</span></div><div class="gn"><span></span><div class="ax">${ys.map((y) => `<span style="left:${X(new Date(y, 0, 1))}%">${y}</span>`).join("")}</div></div>${l
    .map((r) => {
      const s = at(r.t0),
        e = at(r.t1),
        w = end(r),
        n = Math.min(now, e);
      return `<button class="gn" data-id="${r.id}" data-tip="${esc(`<b>${esc(r.drug)}${r.study ? ", " + esc(r.study) : ""}</b><br>Started ${esc(r.start)}, last patient measured ${esc(r.reg)}, result ${when(r)}`)}"><span class="el">${esc(r.drug)} <span class="m">${esc(r.study || disease(r))}</span></span><div class="tr">${ys.map((y) => `<u style="left:${X(new Date(y, 0, 1))}%"></u>`).join("")}<i style="left:${X(s)}%;width:${X(e) - X(s)}%;background:var(--${kind(r)});opacity:.3"></i><i style="left:${X(s)}%;width:${Math.max(0, X(n) - X(s))}%;background:var(--${kind(r)})"></i>${w ? `<b style="left:${X(w)}%"></b>` : ""}<s style="left:${X(now)}%"></s></div></button>`;
    })
    .join("")}`;
}

/* ---- the selected readout ---- */
export function card() {
  const r = cur(),
    el = $("#card");
  if (!r) {
    el.innerHTML = '<p class="m">Nothing ahead on file.</p>';
    return;
  }
  const g = r.g,
    f = [],
    add = (k, v, w) => {
      if (v != null && v !== "") f.push(`<div${w ? ' class="w"' : ""}><dt>${k}</dt><dd title="${esc(v)}">${esc(v)}</dd></div>`);
    };
  if (g) {
    add("Our value today", signed(g.now));
    add("Odds to approval", g.appr);
    add("If it works", signed(g.pass));
    add("Peak sales", g.peak ? money(g.peak) + (g.peakYear ? " in " + g.peakYear : "") : null);
    add("If it fails", signed(g.fail));
    add("Exclusivity ends", g.loe);
    add("Cost to reach it", g.cost == null ? null : money(g.cost));
    add("Launch in model", g.launchYear);
  }
  const t = [];
  const addT = (k, v, w) => {
    if (v != null && v !== "") t.push(`<div${w ? ' class="w"' : ""}><dt>${k}</dt><dd title="${esc(v)}">${esc(v)}</dd></div>`);
  };
  addT("Measures", r.end, 1);
  addT("Study", r.study || r.nct);
  addT("Patients", n0(r.n));
  addT("Status", r.status);
  addT("Started", r.start);
  addT("Design", design(r), 1);
  addT("Registry date", r.reg);
  if (r.nct) addT("Date from", { registry: "registry", company: "company", "FDA date": "FDA" }[r.est]);
  const m = moveFor(r),
    O = r.opt;
  el.innerHTML = `<div class="h" style="margin:0"><h2>Selected</h2><span class="m x">${g ? (g.rank ? `${g.rank === 1 ? "" : g.rank + (["th", "st", "nd", "rd"][g.rank % 100 > 10 && g.rank % 100 < 14 ? 0 : g.rank % 10] || "th") + " "}largest of ${g.of}${r.size ? ", " + r.size.toLowerCase() + " for the share" : ""}` : r.day ? "more than two years out" : "no date on file") : "not in our value"}</span></div>
  <div class="nm el">${esc(r.drug)}</div><div class="wh">${chip(r)}<b class="mo ${r.od ? "flag" : ""}">${when(r)}</b><span class="m el">${r.od ? "overdue, " : ""}${esc(disease(r))}</span></div>
  ${g ? '<div id="odd"></div>' : `<p class="say" style="margin:.2rem 0 .3rem"><b>${esc(why(r.why))}.</b> ${esc(plain(r))}</p>`}
  <div id="cbody">${m ? `<p class="sub">Likely share move on the day, eight times in ten</p><div class="facts"><div><dt>Works</dt><dd class="mo up">${esc(m.worksText)}</dd></div><div><dt>Fails</dt><dd class="mo down">${esc(m.failsText)}</dd></div>${r.opt ? `<div class="w"><dt>Options, events to ${esc(r.opt.exp)}</dt><dd${r.opt.m < 0.005 ? ">ordinary moves only" : ` class="mo">±${(r.opt.m * 100).toFixed(0)}%`}</dd></div>` : ""}</div>` : r.opt ? `<p class="sub">Likely share move</p><div class="facts"><div class="w"><dt>Options, events to ${esc(r.opt.exp)}</dt><dd${r.opt.m < 0.005 ? ">ordinary moves only" : ` class="mo">±${(r.opt.m * 100).toFixed(0)}%`}</dd></div></div>` : ""}
  ${f.length ? `<p class="sub">In our model${g ? `, ${C.cur} a share` : ""}</p><dl class="facts">${f.join("")}</dl>` : ""}
  ${t.length ? `<p class="sub">The study</p><p class="ti two" title="${esc(r.title)}">${esc(r.title)}</p><dl class="facts">${t.join("")}</dl>` : r.title ? `<p class="sub">The decision</p><p class="ti">${esc(r.title)}</p>` : ""}
  ${r.said?.note ? `<p class="sub">What the company said</p><p class="quote ${t.length ? "two" : "three"}">${esc(said(r.said.note))}</p>` : ""}
  ${
    r.same?.length
      ? `<p class="sub">Same or a related disease elsewhere, ${r.sameN}</p>${r.same
          .slice(0, 4)
          .map(
            (w) =>
              `<div class="row" style="--rh:1.45rem;grid-template-columns:3.2rem minmax(0,1fr) 3.4rem 7.2rem"><b class="mo">${w.t}</b><span class="el">${esc(w.drug)}</span><span class="m s">${esc(w.ph.replace("Ph", "Ph "))}</span><span class="mo s r m el">${when(w)}</span></div>`,
          )
          .join("")}`
      : ""
  }</div>
  <div class="acts"><button class="btn go" data-full>Everything on this readout</button>${http(r.url) ? `<a class="btn" style="line-height:1.9rem;text-decoration:none" href="${http(r.url)}" target="_blank" rel="noopener">${r.nct ? "Registry" : "Source"}</a>` : ""}</div>`;
  if (g) odd($("#odd"), r);
  fit($("#cbody"));
}
/* Width is the odds, height is what our value does: the two blocks have the same area when nothing is held back. */
function odd(el, r) {
  const g = r.g,
    W = el.clientWidth,
    H = el.clientHeight,
    fs = rem(),
    a = Math.max(0, g.gain),
    b = Math.max(0, g.risk),
    h = Math.min(b, Math.max(0, g.held || 0));
  if (g.gain < 0 || g.risk < 0) {
    el.innerHTML = `<p class="say">The model has a win at <b class="${g.gain < 0 ? "down" : "up"}">${sg(g.gain)}</b> and a miss at <b>${sg(-g.risk)}</b>, which is the wrong way round. Treat this one as an error in the model until it is fixed.</p>`;
    return;
  }
  const k = (H - 4) / Math.max(0.0001, a + b),
    z = 2 + a * k,
    x = g.p * W,
    lowL = x > 8.5 * fs,
    lowR = W - x > 8.5 * fs;
  const lab = (x, y, an, big, sm, c) =>
    `<text x="${x}" y="${y}" text-anchor="${an}" class="${c}" style="font-size:1.5rem;font-weight:600">${big}</text><text x="${x}" y="${y + 1.1 * fs}" text-anchor="${an}" class="ui so">${sm}</text>`;
  const works = `works, ${g.odds} odds`,
    fails = `fails, ${Math.max(0, Math.round(100 - g.p * 100))}%`,
    room = 2.5 * fs;
  // each label sits in the empty corner beside its block, or in the other corner when that one is too small
  const under = H - z > room + 4,
    over = z > room + 4;
  const wY = lowL && under ? z + 1.45 * fs : Math.max(1.4 * fs, Math.min(z - 1.5 * fs, 1.6 * fs)),
    fY = lowR && over ? z - 1.6 * fs : H - 1.5 * fs;
  const wX = lowL && under ? [4, "start"] : [x + 8, "start"],
    side = !(lowR && over) && x > 15.5 * fs && under,
    fX = side ? [x - 8, "end"] : [W - 4, "end"],
    ff = side ? z + 1.45 * fs : fY;
  el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${esc(`${r.drug}: ${sg(g.gain)} at ${g.odds} odds if it works, ${sg(-g.risk)} if it fails`)}"><defs><pattern id="hx" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line y2="6" stroke="#C4553B" stroke-width="2" opacity=".55"/></pattern><linearGradient id="ou" x2="0" y2="1"><stop stop-color="#62B08F"/><stop offset="1" stop-color="#4C9A7A" stop-opacity=".55"/></linearGradient><linearGradient id="od" x2="0" y2="1"><stop stop-color="#C4553B" stop-opacity=".55"/><stop offset="1" stop-color="#C4553B"/></linearGradient></defs>
  <rect x="0" y="${z - a * k}" width="${x}" height="${a * k}" fill="url(#ou)" rx="2"/><rect x="${x}" y="${z}" width="${W - x}" height="${(b - h) * k}" fill="url(#od)" rx="2"/>${h ? `<rect x="${x}" y="${z + (b - h) * k}" width="${W - x}" height="${h * k}" fill="url(#hx)" stroke="var(--down)" stroke-opacity=".6"/>` : ""}<line x2="${W}" y1="${z}" y2="${z}" stroke="var(--text)" stroke-opacity=".7"/>
  <g class="hl2">${lab(wX[0], wY, wX[1], sg(g.gain), works, "g hl")}${lab(fX[0], ff, fX[1], sg(-g.risk), fails, "d hl")}${h * k > 1.3 * fs ? `<text x="${x + (W - x) / 2}" y="${z + (b - h / 2) * k + 0.35 * fs}" text-anchor="middle" class="ui so hl">${h > b * 0.98 ? "" : num(h) + " "}waits for ${/other Phase 3s/.test(g.heldNote) ? g.heldNote.match(/leaves (\d+)/)[1] + " more studies" : "1 more study"}</text>` : ""}</g></svg>`;
  if (h) el.dataset.tip = esc(g.heldNote || "");
  else delete el.dataset.tip;
}

/* ---- the right-hand column ---- */
export function rail() {
  const el = $("#rail"),
    res = C.res,
    few = res.length <= 5 && C.slips.length <= 2 && !C.reported.length,
    cls = few ? " few" : "";
  const none = C.failed
    ? `The studies, earlier trials and results did not load: ${C.failed}.`
    : `No Phase 2, Phase 3 or FDA result on file for ${C.name}.`;
  el.innerHTML = `<section class="p${cls}" id="move" style="flex:${few ? "1 0 auto" : "none"}">${move()}</section>
  <section class="p${cls}" id="results" style="flex:${!res.length ? "none" : few ? "1 0 auto" : "1 1 0"}${C.watch?.length && !few && res.length ? ";min-height:10.5rem" : ""}"><div class="h"><h2>Results</h2><span class="m x">share move over two sessions</span>${res.length ? `<button class="pick" data-drop="res">All ${res.length} <i class="dd"></i></button>` : ""}</div><div class="fill">${res.length ? res.map(resRow).join("") : `<p class="m">${esc(none)}</p>`}</div></section>
  ${C.reported.length ? `<section class="p" id="held" style="flex:none"><div class="h"><h2>Reported, not yet recorded</h2><span class="m x">for you to settle</span>${C.reported.length > 3 ? `<button class="pick" data-drop="held">All ${C.reported.length} <i class="dd"></i></button>` : ""}</div>${C.reported.slice(0, 3).map(heldRow).join("")}</section>` : ""}
  ${
    C.watch?.length
      ? `<section class="p" id="else"><div class="h"><h2>What else to watch</h2><span class="m x">next 12 months</span><button class="pick" data-drop="watch">All ${C.watch.length} <i class="dd"></i></button></div><div class="fill" style="flex:0 1 auto">${watchFew(C.watch, innerHeight < 695 ? 5 : 12).map(watchRow).join("")}</div></section>`
      : ""
  }
  ${
    C.slips.length && !C.watch?.length
      ? `<section class="p" style="flex:0 1 auto"><div class="h"><h2>Date changes</h2><span class="m x">last 30 days</span><button class="pick" data-drop="slip">All ${C.slips.length} <i class="dd"></i></button></div><div class="fill" style="flex:0 1 auto">${C.slips
          .slice(0, innerHeight < 695 ? 3 : 5)
          .map(slipRow)
          .join("")}</div></section>`
      : ""
  }
  <section class="p" id="kin" style="flex:0 1 auto" hidden></section>
  <section class="p also" style="padding-top:.2rem;padding-bottom:.25rem">${more()
    .map((d) => `<button data-drop="${d[0]}"><b>${d[1]}</b><span class="m el">${d[2]}</span><i class="dd"></i></button>`)
    .join("")}</section>`;
  $$(".fill", el).forEach(fit);
}
/* A report the rules would not record: what it said, why it is held, and the outcome where its study is certain. */
const heldRow = (x) => {
  const u = http(x.url);
  return `<div class="res"><span class="mo s m n">${esc(x.when)}</span><span class="el"><b>${esc(x.drug)}</b> <span class="m">${esc(x.study || "")}</span></span><span class="flag s">not in our odds yet</span><span class="q two">${u ? `<a href="${u}" target="_blank" rel="noopener">${esc(x.say)}</a>` : esc(x.say)}</span><span class="q" data-tip="${esc(esc(x.state))}">Held because ${esc(x.why.replace(/no study the book holds, by registry number or by name/, "no study we hold"))}.</span>${x.rec ? `<span class="q">${recorder("report", x.id)}</span>` : ""}</div>`;
};
/** Met and missed, two presses each: the first asks, the second records. */
export const recorder = (what, id) =>
  `<span class="form">${["met", "missed"]
    .map((o) => {
      const k = `${what}|${id}|${o}`,
        sent = S.sent?.key === k;
      return `<button class="btn${S.arm === k ? " sure" : ""}" data-rec="${k}"${S.sent ? " disabled" : ""}>${sent ? "Recording" : S.arm === k ? `Confirm ${o}` : cap(o)}</button>`;
    })
    .join("")}</span>`;
const resRow = (r) => {
  const u = http(r.url),
    q = plainDate(r.quote) || [r.study, r.ind].filter(Boolean).join(", ");
  return `<${u ? `a href="${u}" target="_blank" rel="noopener"` : "div"} class="res"><span class="mo s m n">${esc(r.when)}</span><span class="el"><b>${esc(r.drug)}</b> ${r.ph ? `<span class="m">${esc(r.ph)}${r.study && r.quote ? ", " + esc(r.study) : ""}</span>` : ""}</span><span class="n"><span class="tag ${r.won ? "up" : "down"}">${r.ph === "FDA" ? (r.won ? "Approved" : "Refused") : r.won ? "Met" : "Missed"}</span> <span class="mo">${r.move == null ? "" : pc(r.move)}</span></span>${q ? `<span class="q two">${esc(q)}</span>` : ""}${r.did ? `<span class="q s">${esc(cap(r.did))}</span>` : ""}</${u ? "a" : "div"}>`;
};
/* A dated event that is not a readout of this company's own. */
const watchRow = (r) => {
  const u = http(r.u);
  return `<${u ? `a href="${u}" target="_blank" rel="noopener"` : "div"} class="row wr" data-tip="${esc(esc(r.tip))}"><span class="mo s n ${r.st === "ahead" ? "" : "m"}">${esc(r.w)}</span><span class="el">${r.word ? `<b class="${r.tone}">${esc(r.word)}</b> ` : ""}${esc(r.x)}${r.n ? ` <span class="m">${esc(r.n)}</span>` : ""}${r.flag ? ` <span class="flag s">${esc(r.flag)}</span>` : ""}</span><span class="sg ${r.sig.toLowerCase()}">${esc(r.sig)}</span></${u ? "a" : "div"}>`;
};
/** The first ``n``, the company's own before what is dated for every company, in date order. */
export const watchFew = (L, n) => { const some = new Set([...L.filter((r) => !r.all), ...L.filter((r) => r.all)].slice(0, n)); return L.filter((r) => some.has(r)); };
const slipRow = (s) =>
  `<div class="row" style="grid-template-columns:3rem minmax(0,1fr) auto 3.9rem"${s.gate ? ' data-tip="This one decides a value"' : ""}><span class="ch pi" style="justify-self:start">${esc(s.ph)}</span><span class="el">${s.gate ? "<b>" : ""}${esc(s.drug)}${s.gate ? "</b>" : ""}</span><span class="mo s m n">${esc(s.old.replace(/^\d+ /, ""))} to ${esc(s.new.replace(/^\d+ /, ""))}</span><span class="mo r flag">+${s.days >= 60 ? Math.round(s.days / 30.4) + " mo" : s.days + " d"}</span></div>`;
function more() {
  const nx = C.cliffs.find((c) => !c.past),
    c = C.crowd;
  return [
    [
      "loe",
      "Exclusivity",
      nx ? `${C.cliffs.filter((x) => !x.past).length} ahead, next ${esc(nx.a)} ${esc(nx.when)}` : "no date on file",
    ],
    [
      "crowd",
      "Crowding",
      c ? `${esc(c.ind)}, ${c.pool.claimants} drugs from ${c.of_companies} companies` : "no crowded disease here",
    ],
    ["reg", "Undated events", C.reg.length ? `${C.reg.length} at a regulator, no date` : "every event has a date"],
    // The dated events take this list's place in the rail, so it is a line with the others.
    ...(C.slips.length && C.watch?.length ? [["slip", "Date changes", `${C.slips.length} in 30 days, largest ${esc([...C.slips].sort((a, b) => b.days - a.days)[0].drug)}`]] : []),
  ];
}
function move() {
  const far = !C.rng.groups.length && C.rng.phases?.["3"] && C.rows.some((r) => r.phase === "3"),
    F = C.rng.phases?.["3"],
    G = far ? [["Phase 3", { pass: [...F.works, F.worksText], miss: [...F.fails, F.failsText] }]] : C.rng.groups;
  if (!G?.length)
    return `<div class="h"><h2>Likely share move</h2></div><p class="say">${esc(cap((C.rng.why || "No Phase 2 or 3 result ahead on the calendar").replace(/^No share price range: /, "").replace(/\.$/, "")))}, so there is no range to show.</p>`;
  const v = G.flatMap((g) => ["pass", "miss"].flatMap((k) => (g[1][k] ? [g[1][k][0], g[1][k][2]] : []))),
    sp = Math.max(...v) - Math.min(...v),
    lo = Math.min(...v) - sp * 0.06,
    hi = Math.max(...v) + sp * 0.06,
    X = (q) => Math.max(0, Math.min(100, ((q - lo) / (hi - lo)) * 100));
  const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5].find((s) => (hi - lo) / s <= 5) || 1,
    ax = [];
  for (let q = Math.ceil(lo / step) * step; q <= hi; q += step) ax.push(q);
  const phs = (g) => g[0].match(/\d/g) || [];
  const one = G.length === 1,
    name = one && C.past.length <= 4 && !C.slips.length;
  return `<div class="h"><h2>Likely share move on a result</h2><span class="m x">${one ? esc(G[0][0]) : ""}</span></div>${G.map(
    (g) =>
      ["pass", "miss"]
        .map((k) => {
          const b = g[1][k];
          if (!b) return "";
          const won = k === "pass";
          return `<div class="mv${one ? " tl2" : ""}"><b class="${won ? "up" : "down"}">${won ? "Works" : "Fails"}${one ? "" : ` <span class="m s">Ph ${phs(g).join("/")}</span>`}</b><div class="trk" data-tip="${esc(`Eight in ten past results landed in the band. The line is the middle one, ${pc(b[1])}.${b[4] ? ` Built from ${b[4]} results at ${b[5]} companies of this size.` : ""}`)}"><i class="z" style="left:${X(0)}%"></i><i class="bd" style="left:${X(b[0])}%;width:${X(b[2]) - X(b[0])}%;background:var(--${won ? "up" : "down"})"></i><i class="md" style="left:${X(b[1])}%"></i>${C.past
            .filter((p) => p.won === won && phs(g).includes(p.ph))
            .map((p) => {
              const off = p.m > hi || p.m < lo,
                x = X(p.m);
              return `<a class="past" ${http(p.url) ? `href="${http(p.url)}" target="_blank" rel="noopener"` : ""} aria-label="${esc(p.d)}, ${pc(p.m)}" style="left:${x}%${off ? ";background:var(--flag)" : ""}" data-tip="${esc(`<b>${C.t}, ${p.d}</b><br>Phase ${p.ph} ${won ? "met" : "missed"}, share ${pc(p.m)} over two sessions${off ? ", off this scale" : ""}`)}"></a>${name ? `<span class="pl" style="${x > 60 ? `right:${100 - x}%;text-align:right` : `left:${x}%`}">${esc(p.d.replace(/^\d+ /, ""))} ${pc(p.m)}</span>` : ""}`;
            })
            .join(
              "",
            )}</div><span class="mo r n">${esc(b[3])}${one ? `<small>${C.close ? `${C.cur}${n0(Math.round(C.close * (1 + b[0])))} to ${C.cur}${n0(Math.round(C.close * (1 + b[2])))}` : ""}</small>` : ""}</span></div>`;
        })
        .join(""),
  ).join("")}
  <div class="mv"><span></span><div class="axis">${ax.map((q) => `<span style="left:${X(q)}%">${Math.abs(q) < 1e-9 ? "0" : pc(q, 0)}</span>`).join("")}</div><span class="s m r">8 in 10</span></div>
  <p class="say s" style="margin-top:.35rem">${dots(
    C.past.filter((p) => G.some((g) => phs(g).includes(p.ph))),
    (p) => p.m > hi || p.m < lo,
  )}${esc((C.rng.tested || "").replace("inside when tested, against a target of 80%", "inside, against a target of 80%"))}${C.rng.like.length ? ' <button class="src" data-drop="like">See the closest</button>' : ""}</p>
  ${C.rng.opt ? `<p class="say s" data-tip="${esc(esc(C.rng.opt.title || ""))}">${C.rng.opt.m < 0.005 ? `Options price nothing beyond ordinary daily moves by ${esc(C.rng.opt.exp)}.` : `Options price <b class="mo">±${(C.rng.opt.m * 100).toFixed(0)}%</b> for events by ${esc(C.rng.opt.exp)}, on top of ordinary daily moves.`}</p>` : ""}`;
}
const dots = (l, off) => {
  const o = l.filter(off).length,
    n = l.length,
    T = esc(C.t);
  if (!C.past.length) return "No past Phase 2 or 3 result on file for this company. ";
  if (!n) return `${T}'s own past results were in another phase and are listed below. `;
  return n === 1
    ? `The dot is ${T}'s own past result${o ? ", gold because it ran off this scale" : ""}. `
    : `Dots are ${T}'s own ${n} past results${o ? "; gold ran off this scale" : ""}. `;
};
/* Keep whole lines only. */
function fit(el) {
  if (stacked()) return;
  const b = el.getBoundingClientRect().bottom + 1;
  let cut = false;
  const L = [...el.children].flatMap((c) => (c.classList.contains("facts") ? [...c.children] : [c]));
  L.forEach((c) => {
    if (cut || c.getBoundingClientRect().bottom > b) {
      cut = true;
      c.style.visibility = "hidden";
    }
  });
  const l = L.filter((c) => c.style.visibility !== "hidden").at(-1);
  if (l?.classList.contains("sub")) l.style.visibility = "hidden";
}

/* ---- the lists that open over the column ---- */
export function drop(k) {
  $(".drop")?.remove();
  const T = {
    res: ["Results", C.res.map(resRow).join("")],
    slip: [
      "Date changes",
      `<p class="m s" style="margin-bottom:.4rem">Primary completion dates moved later on the trial registry in the last 30 days. Bold ones decide a value.</p>` +
        C.slips.map(slipRow).join(""),
    ],
    watch: ["What else to watch", (C.watch || []).map(watchRow).join("")],
    held: ["Reported, not yet recorded", C.reported.map(heldRow).join("")],
    like: [
      "Similar past results",
      `<p class="m s" style="margin-bottom:.4rem">The past results nearest to this company in size and phase, with the share's move over two sessions less its sector.</p>` +
        C.rng.like.map((x) => resRow({ when: x.when, drug: x.name, ph: x.phase, won: x.won, move: x.move, url: x.url })).join(""),
    ],
    loe: [
      "Exclusivity",
      `<div class="row hd" style="grid-template-columns:7.4rem minmax(0,1fr) 5rem 5rem"><span>Ends</span><span>Drug</span><span class="r">of sales</span><span class="r">a share</span></div>` +
        (C.cliffs
          .map(
            (c) =>
              `<div class="row" title="${esc(c.b)}" style="grid-template-columns:7.4rem minmax(0,1fr) 5rem 5rem"><span class="mo s ${c.past ? "m" : ""}">${esc(c.when)}</span><span class="el"><b>${esc(c.a)}</b> <span class="m s">${esc(c.b)}</span></span><span class="mo r">${c.s == null ? "" : (c.s * 100).toFixed(1) + "%"}</span><span class="mo r">${c.v == null ? "" : num(c.v)}</span></div>`,
          )
          .join("") || '<p class="m">No loss of exclusivity on file.</p>'),
    ],
    crowd: [
      "Crowding",
      C.crowd
        ? `<p>${esc(C.name)} is one of ${C.crowd.of_companies} covered companies with drugs in ${esc(C.crowd.ind.toLowerCase())}, ${C.crowd.pool.claimants} drugs for ${n0(Math.round(C.crowd.pool.patients / 1e6))} million US patients.</p><p style="margin-top:.6rem">It holds ${(C.crowd.share_of_claims * 100).toFixed(0)}% of the claims on those patients, ranked ${C.crowd.rank} of ${C.crowd.of_companies}. After crowding, its pipeline there keeps ${(C.crowd.keeps * 100).toFixed(0)}% of the patients it would have alone.</p>`
        : '<p class="m">No disease here is shared by enough covered drugs to be crowded.</p>',
    ],
    reg: [
      "Undated events",
      C.reg
        .map(
          (r) =>
            `<div class="res"><span class="mo s m">${esc(r.when)}</span><span><b>${esc(r.drug || "")}</b> <span class="m">${esc(r.k)}</span></span><span></span><span class="q">${esc(r.h)}</span></div>`,
        )
        .join("") || '<p class="m">Every regulatory event on file carries a date.</p>',
    ],
  }[k];
  $("#rail").insertAdjacentHTML(
    "beforeend",
    `<section class="p drop" data-key="${k}" role="dialog" aria-label="${T[0]}"><div class="h"><h2>${T[0]}</h2><button class="pick x" data-shut>Close</button></div><div class="fill">${T[1]}</div></section>`,
  );
  $(".drop [data-shut]").focus();
}
