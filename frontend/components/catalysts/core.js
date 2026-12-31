// The Catalysts frame's words and arithmetic, with no page behind them, so node can test them.
// Everything shown comes from the payload (frontend/catalysts_tab_view.py): nothing here works
// out a value. `C` is the company's payload and `S` what the reader has chosen.

export let C = null,
  S = null;
export const hold = (company, state) => {
  C = company;
  S = state;
};

export const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
export const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const num = (v, d = 2) => Math.abs(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
export const sg = (v, d = 2) => (Number(num(v, d).replace(/,/g, "")) === 0 ? "" : v > 0 ? "+" : "−") + num(v, d);
/* An amount in the listing's money; a cost below nought keeps its sign. */
export const signed = (v) => (sg(v)[0] === "−" ? "−" : "") + C.cur + num(v);
export const pc = (v, d) => sg(v * 100, d ?? (Math.abs(v) < 0.1 ? 1 : 0)) + "%";
export const n0 = (v) => (v == null ? "" : Number(v).toLocaleString("en-GB"));
export const money = (v) =>
  v == null ? null : v < 0.5 ? "$0" : v >= 1000 ? "$" + (v / 1000).toFixed(1) + "bn" : "$" + Math.round(v) + "mm";
export const http = (u) => (/^https?:/.test(u || "") ? esc(u) : null);

/* Why a readout carries no value, in plain words. */
export const WHY = {
  "not the gate's phase": "Another phase decides it",
  "an earlier study decides the gate": "An earlier study decides it first",
  "read, and it decides nothing": "Checked, and it changes nothing",
  "the label already covers it": "Already on the label, so already in sales",
  "read; no free source prices it": "No free source to price it",
  "not valued": "Drug not in our valuation",
  "already at the FDA decision": "Drug already past this stage",
  "tied to no indication": "Not tied to a disease we value",
  "indication not valued": "Disease not in our valuation",
  "priced once, on another study": "Counted on another study",
  "an expansion with no pool on file": "New use with no patient count on file",
  "outside the gate model": "Outside the odds model",
  "marketed, label work": "Label work on a marketed drug",
};
export const why = (w) => WHY[w] || cap(w || "Not valued");

export const chip = (r) => `<span class="ch ${r.ph === "FDA" ? "fd" : r.mk ? "" : "pi"}">${esc(r.ph || "n/a")}</span>`;
export const kind = (r) => (r.ph === "FDA" ? "fda" : r.mk ? "up" : "pipe");
export const when = (r) => {
  const t = r.when || "no date",
    e = /^≥ (\d+ )?(.*)$/.exec(t);
  return esc(e ? "from " + e[2] : t);
};
/* The larger of the two sides of a priced readout: what the list and the timeline order by. */
export const weight = (r) => (r.g ? Math.max(Math.abs(r.g.gain), Math.abs(r.g.risk)) : 0);
export const disease = (r) => (r.ind && r.ind !== r.drug ? r.ind : "");
export const saysWho = (r) =>
  ({
    registry: "Estimate from the trial registry",
    company: "Date the company has given",
    "FDA date": "Date set by the FDA",
    earliest: "Earliest it could come, no date given",
  })[r.est] || "";

/* ---- the months of the timeline and what falls in each ---- */
export const months = () => {
  const [y, m] = C.today.split("-").map(Number);
  return Array.from({ length: S.span + 1 }, (_, i) => {
    const k = y * 12 + m - 1 + i;
    return `${Math.floor(k / 12)}-${String((k % 12) + 1).padStart(2, "0")}`;
  });
};
export const quarter = (m) => `${m.slice(0, 4)}-Q${Math.ceil(m.slice(5) / 3)}`;
export const inSlot = (r, k) => slot(r) === k || (/Q/.test(k) && /^\d/.test(slot(r)) && quarter(slot(r)) === k);
export const slot = (r) => (r.od ? "od" : r.later || !r.day || r.day[0] > months().at(-1) ? "later" : r.day[0]);
export const slotName = (s) =>
  s === "od"
    ? "Overdue"
    : s === "later"
      ? "Later"
      : /Q/.test(s)
        ? `${s.slice(5)} ${s.slice(0, 4)}`
        : `${MON[+s.slice(5) - 1]} ${s.slice(0, 4)}`;

/** What a company opens on: the biggest readouts, and all of them where few carry a value. */
export function fresh(c) {
  const priced = c.rows.filter((r) => r.g).sort((a, b) => weight(b) - weight(a));
  return {
    t: c.t,
    show: priced.length >= 16 ? "priced" : "all",
    sort: "big",
    area: "",
    month: null,
    page: 0,
    span: 24,
    view: "value",
    id: (priced[0] || c.rows[0] || {}).id,
  };
}
export function picked() {
  let l = C.rows.filter((r) => (S.show === "all" || r.g) && (!S.area || r.area === S.area) && (!S.month || inSlot(r, S.month)));
  if (S.sort === "big") l = [...l].sort((a, b) => weight(b) - weight(a));
  return l;
}
/** Rows cut into pages of `room` high, a quarter's heading costing `head` where the list is by date. */
export function paged(l, room, row, head = 0) {
  const pages = [[]];
  let y = 0,
    q = null;
  for (const r of l) {
    const need = row + (r.q === q ? 0 : head);
    if (y + need > room + 1 && pages.at(-1).length) {
      pages.push([]);
      y = 0;
    }
    y += row + (pages.at(-1).length && r.q === q ? 0 : head);
    q = r.q;
    pages.at(-1).push(r);
  }
  return pages;
}
export const cur = () => C.rows.find((r) => r.id === S.id) || C.rows[0];
export const moveFor = (r) => (r.phase && C.rng.phases?.[r.phase]) || null;
/** Met or missed can be recorded on a priced row the book will take one for. */
export const recordable = (r) => !!(r?.g && r.g.rec != null);

/* ---- the sentences ---- */
/* An accession number says nothing to a reader, and its digits must not be read as a date. */
const ACCESSION = / ?\(\d{10}-\d\d-\d{6}\)|[;,]? ?(accession )?\d{10}-\d\d-\d{6}/g;
export const plainDate = (s) =>
  String(s || "")
    .replace(ACCESSION, "")
    .replace(/\b(\d{4})-(\d\d)-(\d\d)\b/g, (_, y, m, d) => `${+d} ${MON[m - 1]} ${y}`)
    .replace("agency date", "FDA date")
    .replace(/; no timing given, checked on (.*)$/, ". The company had given no date when checked on $1");
export const said = (s) =>
  plainDate(
    String(s || "")
      .replace(/^[^"']{2,24}: (?=")/, "")
      .replace(ACCESSION, "")
      .replace(/; read(…| \d{4}-\d\d-\d\d(, readout_timing)?\)?)/, ")")
      .replace(/ Registry stud(y|ies) NCT.*$/, ""),
  );
export const plain = (r) =>
  plainDate(r.whyLong || "")
    .replace(/\s*\(data\/[^)]*\)/g, "")
    .replace(/^The research has read this study and it decides nothing the book values: /, "")
    .replace(/^./, (c) => c.toUpperCase())
    .slice(0, 420)
    .replace(/phase 3/g, "Phase 3")
    .replace(/phase 2/g, "Phase 2")
    .replace("earlier catalyst", "earlier readout");
export const design = (r) => {
  const w = String(r.design || "")
    .split(", ")
    .map(
      (x) =>
        ({
          Na: "",
          Treatment: "",
          Randomized: "Randomised",
          "Non Randomized": "Not randomised",
          None: "open label",
          Double: "double blind",
          Triple: "triple blind",
          Quadruple: "quadruple blind",
          Single: "single blind",
        })[x] ?? x.toLowerCase(),
    )
    .filter(Boolean)
    .join(", ");
  return cap(w);
};

/* ---- is it likely to pass ---- */
export const LEAN = ["Much weaker", "Weaker", "About the same", "Stronger", "Much stronger"];
/* The odds decide the word. One step on the evidence scale counts as 15 points of odds, only to
   choose the word shown, and not where the odds already carry the evidence. */
export function verdict(r, e) {
  const g = r.g,
    fda = r.ph === "FDA";
  if (e?.done) return [e.done, "up"];
  if (!g) return ["Not in our value", ""];
  if (e && e.lean == null) return ["Too early to say", ""];
  const v = g.p + (e?.in_odds ? 0 : e?.lean || 0) * 0.15;
  const w =
    v >= 0.8
      ? ["Likely to pass", "up"]
      : v > 0.58
        ? ["Leans to a pass", "up"]
        : v > 0.42
          ? ["Could go either way", ""]
          : v > 0.25
            ? ["Leans to a miss", "down"]
            : ["Likely to miss", "down"];
  return fda ? [{ "Likely to pass": "Likely to be approved", "Leans to a pass": "Leans to approval" }[w[0]] || w[0], w[1]] : w;
}
export const val = (v) => (v < -0.004 ? "−" : "") + num(v);
export const RES = { met: ["Met", "up"], beat: ["Better", "up"], missed: ["Missed", "down"], flat: ["No difference", "down"] };
