// The Portfolio tab: takes the payload, draws the side the reader is on, and answers their clicks.

import { RV } from "./charts.js";
import { $, bn, ends2, esc, pct } from "./core.js";
import { small, start } from "./frame.js";
import { cursor, DRAW, find, marketed, pipeline, rail, strip } from "./panels.js";
import { compSheet, prodSheet, SHEETS, tableSheet } from "./sheets.js";
import { D, fresh, S, setData, TIPS } from "./state.js";

const page = $("#page"),
  over = $("#over"),
  tip = $("#tip"),
  lit = $("#lit"),
  draws = { ...DRAW, ...SHEETS };

/* what each panel shows and where it comes from */
const SOURCES = {
  m: [
    [
      "Sales build",
      "Every product’s sales, reported then forecast, with the pipeline on top at its odds of approval. Point at a year and the ring and table show that year. The row under the years marks when a product loses protection. Where a forecast opens a year late, that year shows the product’s latest trailing-year sales",
      "Company filings and results releases for what is reported, our forecast for each asset after that. The chart stops in the last year every forecast reaches",
    ],
    [
      "Products",
      "Sales now, the reported line running into our forecast and fading once protection ends, the value a share, and flags for copies filed or selling and for Medicare price rounds",
      "Our forecast, the competitor registers, the FDA Paragraph IV list and the CMS price list",
    ],
    [
      "Loss of exclusivity",
      "Soonest first: the date, what sets it, the sales at stake, challengers and the value a share. Products with sales or a value on file; Detail lists every one",
      "Orange Book, Purple Book, company filings and the Paragraph IV list",
    ],
    [
      "Medicare demand",
      "Spending before rebates, and how its change splits into patients, use per patient and price. Access shows prescribers and how many plan lists carry each drug",
      "CMS Part B and Part D spending files, the negotiated price list, the Part D prescriber file and drug lists. Medicare only",
    ],
  ],
  p: [
    [
      "Pipeline map",
      "Each compound at the furthest phase of its trials. The ones worth most are named, the rest are counted",
      "ClinicalTrials.gov and our forecast",
    ],
    [
      "Compounds",
      "The phase, the chance of approval, the value a share now, if the next step works and if it fails, the next date and peak sales",
      "Published success rates by phase and disease area with our stated adjustments, our forecast, and the trial registry. A date chip is a study date that moved in the last month",
    ],
    [
      "Filling the gap",
      "Marketed sales against pipeline sales, at the odds or if everything works",
      "Our forecast. At its odds means sales multiplied by the chance of approval",
    ],
    [
      "Road to market",
      "The next event, first sales, the climb to peak and the end of protection for the compounds worth most. An amber marker is a date already past",
      "Trial registry, company guidance on file and our forecast",
    ],
  ],
};
const sources = () =>
  S.notes
    ? `<aside id="wn"><div class="h"><h2>Where ${S.side === "m" ? "Marketed" : "Pipeline"} comes from</h2><button class="close" data-notes>Close</button></div><ol>${SOURCES[
        S.side
      ]
        .map(
          ([t, what, from], i) =>
            `<li data-n="${i + 1}"><b>${t}</b><p>${what}.</p><p><span>From:</span> ${from}.</p></li>`,
        )
        .join(
          "",
        )}</ol>${D.fx ? `<p class="s m" style="padding-top:.6rem">${esc(D.name)} reports in ${esc(D.fx[0])}. Every figure here is in dollars, turned at $${D.fx[1]}${D.fx[2] ? `, the rate of ${esc(D.fx[2])}` : ""}.</p>` : ""}</aside>`
    : "";

function fillIn(root) {
  root.querySelectorAll("[data-draw]").forEach(el => {
    const w = el.clientWidth,
      h = el.clientHeight;
    if (w > 20 && h > 20) {
      const o = draws[el.dataset.draw](w, h, el);
      if (o !== null) el.innerHTML = o;
    }
  });
}

function draw() {
  if (!D) return;
  TIPS.length = 0;
  tip.hidden = true;
  lit.textContent = "";
  page.className = S.notes ? "noted" : "";
  page.innerHTML = strip() + (S.side === "m" ? marketed() : pipeline()) + sources();
  oneOf(page, "one");
  fillIn(page);
  sheet();
}

/* In a small window: one panel at a time, picked by its heading. */
function oneOf(root, key) {
  const panels = small() ? [...root.querySelectorAll(".grid .p, .sheet .p")] : [];
  if (panels.length < 2) return;
  if (!panels[S[key]]) S[key] = 0;
  panels.forEach((p, i) => p.classList.toggle("off", i !== S[key]));
  const nav = document.createElement("div");
  nav.className = "one";
  nav.innerHTML = panels
    .map((p, i) => {
      const h = p.querySelector("h2").cloneNode(true);
      h.querySelector(".no")?.remove();
      return `<button data-one="${key}|${i}" aria-pressed="${i === S[key]}">${esc(h.textContent)}</button>`;
    })
    .join("");
  root.querySelector(".grid, .sheet").prepend(nav);
}

function sheet() {
  over.hidden = !S.sheet;
  if (!S.sheet) {
    over.innerHTML = "";
    return;
  }
  const [k, id] = S.sheet,
    p = k === "a" ? find(id) : null;
  if (k === "a" && !p) {
    S.sheet = null;
    return sheet();
  }
  over.innerHTML = p ? (p.next ? compSheet(p) : prodSheet(p)) : tableSheet(k);
  oneOf(over, "oneOver");
  fillIn(over);
}

function back() {
  S.sheet = S.from;
  S.from = null;
  if (!S.sheet) S.sort = null;
  sheet();
}

document.addEventListener("click", e => {
  const q = s => e.target.closest(s);
  let b;
  if (!D) return;
  if (q("#src") || q("[data-notes]")) {
    S.notes = !S.notes;
    return draw();
  }
  if (q("[data-close]")) return back();
  if ((b = q(".sw button"))) {
    const k = b.parentNode.dataset.k;
    S[k] = b.dataset.v;
    if (k === "side") {
      Object.assign(S, { one: 0, chose: true, area: null, ph: null, pg: 0, bk: null, cell: null });
      if (S.pipe === "off") S.pipe = "odds";
    }
    return draw();
  }
  if ((b = q("[data-one]"))) {
    const [key, i] = b.dataset.one.split("|");
    S[key] = +i;
    return key === "one" ? draw() : sheet();
  }
  if ((b = q("[data-cell]"))) {
    const [a, k] = b.dataset.cell.split("|"),
      on = S.bk === +k && S.cell === a;
    Object.assign(S, { bk: on ? null : +k, cell: on ? null : a, area: null, ph: null, pg: 0 });
    return draw();
  }
  if ((b = q("[data-area-set]"))) {
    const a = b.dataset.areaSet || null;
    Object.assign(S, { bk: null, cell: null, pg: 0, area: S.area === a ? null : a });
    return draw();
  }
  if ((b = q("[data-ph-set]"))) {
    const a = b.dataset.phSet || null;
    if (!a) S.area = null;
    Object.assign(S, { bk: null, cell: null, pg: 0, ph: S.ph === a ? null : a });
    return draw();
  }
  if ((b = q("[data-sort]"))) {
    const i = +b.dataset.sort;
    S.sort = S.sort && S.sort[0] === i ? [i, -S.sort[1]] : [i, i ? -1 : 1];
    return sheet();
  }
  if ((b = q("[data-all]"))) {
    Object.assign(S, { sheet: [b.dataset.all], from: null, sort: null });
    return sheet();
  }
  if ((b = q("[data-a]")) && b.dataset.a && find(b.dataset.a)) {
    if (S.sheet && S.sheet[0] === "a") return;
    S.from = S.sheet;
    S.sheet = ["a", b.dataset.a];
    S.oneOver = 0;
    return sheet();
  }
  if ((b = q("path[data-area], rect[data-area]"))) {
    S.area = S.area === b.dataset.area ? null : b.dataset.area;
    S.pg = 0;
    return draw();
  }
});

document.addEventListener("change", e => {
  const m = e.target.closest("[data-more]");
  if (!m) return;
  S[m.dataset.more === "data-area-set" ? "area" : "ph"] = m.value || null;
  S.pg = 0;
  draw();
});

document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (S.sheet) back();
  else if (S.notes) {
    S.notes = false;
    draw();
  }
});

document.addEventListener("mouseover", e => {
  const a = e.target.closest("[data-a]"),
    id = a && a.dataset.a;
  lit.textContent =
    id && !S.sheet
      ? `#page svg [data-a]:not([data-a="${id}"]),#page .cell button:not([data-a="${id}"]){opacity:.3} #page .card[data-a="${id}"]{background:#25393f;outline:1px solid #7E9098} #page .row[data-a="${id}"]{background:var(--lift)}`
      : "";
  const t = e.target.closest("[data-tp]");
  if (t) tip.innerHTML = TIPS[+t.dataset.tp];
  tip.hidden = !t;
});

document.addEventListener("mousemove", e => {
  const rv = e.target.closest && e.target.closest(".river");
  if (RV && rv) {
    const b = rv.getBoundingClientRect(),
      i = Math.max(0, Math.min(RV.n - 1, Math.round((e.clientX - b.left - RV.L) / RV.W)));
    if (i !== RV.at) {
      RV.at = i;
      cursor(i);
      rail(i);
    }
    const q = e.target.closest(".bd");
    if (q) {
      const s = RV.series[+q.dataset.k],
        v = Math.max(0, s.v[i] || 0);
      tip.innerHTML = `<b>${esc(s.n)}</b> <span class="m">${RV.years[i]}</span><br>${bn(v) || "$0"}, ${pct(v / RV.tot[i])} of sales`;
      tip.hidden = false;
    }
  } else if (
    RV &&
    RV.at !== undefined &&
    RV.at !== null &&
    !(e.target.closest && e.target.closest(".rail"))
  ) {
    RV.at = null;
    cursor(null);
    rail(RV.split - 1);
  }
  if (tip.hidden) return;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.max(4, Math.min(innerWidth - r.width - 8, e.clientX + 14)) + "px";
  tip.style.top =
    (e.clientY + 16 + r.height > innerHeight ? Math.max(4, e.clientY - r.height - 12) : e.clientY + 16) +
    "px";
});

document.addEventListener("mouseleave", () => {
  tip.hidden = true;
});

document.addEventListener(
  "scroll",
  e => {
    const el = e.target;
    if (!el.classList || !el.classList.contains("scr")) return;
    ends2(el);
    if (el.dataset.draw === "cards") S.pg = el.scrollTop;
    tip.hidden = true;
  },
  true,
);

/* While slow figures are still coming the page is drawn once without them and then again, in a frame of
   its own. What the reader opened or picked meanwhile is handed to the second, so a card stays open. */
const KEPT = "portfolio-kept",
  KEPT_MS = 120000;
function keep() {
  if (!D || !D.waiting.length) return;
  try {
    sessionStorage.setItem(KEPT, JSON.stringify({ t: D.t, at: Date.now(), nonce, S }));
  } catch {
    // no storage here: the second page opens as new
  }
}
function kept() {
  if (D.waiting.length) return;
  try {
    const k = JSON.parse(sessionStorage.getItem(KEPT));
    sessionStorage.removeItem(KEPT);
    if (!k || k.t !== D.t || Date.now() - k.at > KEPT_MS) return;
    Object.assign(S, k.S);
    nonce = k.nonce;
  } catch {
    // as above
  }
}
for (const type of ["click", "change", "keydown"]) document.addEventListener(type, keep);

/** New arguments from Python: true where the page has to be drawn again. */
let last = "",
  nonce = null;
function render({ data, open }) {
  let anew = false;
  const first = !D,
    now = data ? JSON.stringify(data) : last;
  if (data && now !== last) {
    const same = D && D.t === data.t;
    setData(data);
    if (!same) fresh();
    if (first) kept();
    last = now;
    anew = true;
  }
  if (open && open.nonce !== nonce) {
    nonce = open.nonce;
    const p = find(open.id);
    if (p) {
      Object.assign(S, { side: p.next ? "p" : "m", sheet: ["a", String(p.id)], from: null });
      anew = true;
    }
  }
  return anew;
}

start({ render, layout: draw });
