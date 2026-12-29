// The Ask tab's words: what each panel holds, as HTML. Pure: nothing here touches the page.
import {E, KEY, dy, mn} from "./pics.js";

/** The words a reader might type for each opening question, beside the question's own. */
const WORDS = {
  price: "worth cheap expensive value upside downside discount imply implied undervalued overvalued",
  readouts: "catalyst trial pipeline stake next biggest", loe: "patent patents exclusivity generic generics biosimilar cliff revenue",
  street: "consensus target targets eps earnings broker brokers estimates", changed: "news happened recent latest deal deals new",
  holders: "buying selling buy sell bought sold insider insiders fund funds owns holds short institutional",
  moves: "react reaction fall jump comparable history", funded: "cash runway burn raise dilution money",
  next: "fda decision approval catalyst odds pdufa", whatif: "odds probability scenario change sensitivity",
  built: "rating rated tier reliable trust buy sell assumptions", soon: "catalyst catalysts calendar dates upcoming",
  record: "track accuracy accurate score calibration trust",
};
const PLAIN = /^(the|what|how|does|for|and|its|are|has|have|who|about|which|would|from|with|will)$/;

/** The opening questions that fit what has been typed, best first. */
export function hits(cards, text, ticker) {
  const typed = String(text).toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !PLAIN.test(w) && w !== ticker.toLowerCase());
  if (!typed.length) return [];
  return cards
    .map((c) => ({c, n: typed.filter((w) => `${c.q} ${c.g} ${WORDS[c.id] || ""}`.toLowerCase().includes(w)).length}))
    .filter((x) => x.n).sort((a, b) => b.n - a.n).slice(0, 4).map((x) => x.c);
}

const LEADS = {
  price: ["readouts", "street", "whatif"], readouts: ["moves", "next", "price"], next: ["moves", "funded", "whatif"], funded: ["next", "holders", "price"],
  whatif: ["next", "price", "built"], loe: ["price", "street", "changed"], street: ["price", "built", "readouts"], changed: ["readouts", "holders", "price"],
  holders: ["changed", "street", "price"], moves: ["next", "readouts", "record"], built: ["price", "whatif", "street"], soon: ["record", "next", "readouts"], record: ["soon", "built", "moves"],
};
/** The two questions that lead on from one: those that follow it, then any other not yet asked. */
export function follows(cards, turns, id) {
  const asked = new Set(turns.map((t) => t.card)), open = cards.filter((c) => !asked.has(c.id));
  const first = (LEADS[id] || []).map((x) => open.find((c) => c.id === x)).filter(Boolean);
  return [...new Set([...first, ...open])].slice(0, 2);
}

/** The reads of an answer that came back, in the order its figures number them. */
export const good = (turn) => (turn.steps || []).filter((s) => s.ok);

const button = (f, i, on) => {
  const miss = !f.found, about = miss ? "Not found in the reads. It may be the model's own arithmetic: check it." : f.label;
  return `<button class="n${miss ? " miss" : ""}${on ? " on" : ""}" data-f="${i}" title="${E(about)}">${E(mn(f.text))}</button>`;
};
/** Runs of an answer, each figure a button that leads to its read. */
export function words(runs, figures, fig) {
  return (runs || []).map((r) => {
    if (r.f != null && figures[r.f]) return button({...figures[r.f], text: r.s}, r.f, fig === r.f);
    return r.b ? `<b>${E(r.s)}</b>` : E(r.s);
  }).join("");
}
const text = (runs) => (runs || []).map((r) => r.s).join("");

/** The body of an answer: paragraphs, one list where lines follow each other, rows as a table. */
export function body(blocks, figures, fig) {
  let out = "", open = "";
  const shut = () => { if (open) out += open === "li" ? "</ul>" : "</table>"; open = ""; };
  for (const b of blocks || []) {
    if (b.t !== open) { shut(); if (b.t === "li") { out += "<ul>"; open = "li"; } else if (b.t === "row") { out += "<table>"; open = "row"; } }
    if (b.t === "row") out += `<tr>${b.cells.map((c) => `<td>${words(c, figures, fig)}</td>`).join("")}</tr>`;
    else out += b.t === "li" ? `<li>${words(b.r, figures, fig)}</li>` : `<p>${words(b.r, figures, fig)}</p>`;
  }
  shut();
  return out;
}

/** An answer kept without its layout (one asked on the Trading tab): its words as they came. */
export function laid(turn) {
  if (turn.view) return turn.view;
  const [first, ...rest] = String(turn.answer || "").replace(/[*#`]/g, "").split(/\n+/).filter((s) => s.trim());
  return {lead: first ? [{s: first}] : [], body: rest.map((s) => ({t: "p", r: [{s}]})), gap: null, figures: [], matched: 0, stated: 0};
}

/** What Copy puts on the clipboard: the question, the answer and the reads behind it. */
export function copied(turn) {
  const v = laid(turn), lines = v.body.map((b) => (b.t === "row" ? b.cells.map(text).join("  ") : (b.t === "li" ? "- " : "") + text(b.r)));
  const reads = good(turn).map((s) => s.title + (s.as_of ? ` (${dy(s.as_of)})` : "")).join("; ");
  return [turn.q, "", text(v.lead), ...lines, ...(v.gap ? ["Not in these reads: " + v.gap] : []), "", reads ? "Read from the book: " + reads : "No reads were made for this answer."].join("\n");
}

// ---- panels ----
const small = (c) => `<span class="fg"><b>${E(mn(c.fig))}</b><span>${E(c.sub)}</span></span>`;
export const opening = (cards) =>
  `<div class="h top"><h2>Ask the book</h2><span class="m el">Type your own question above, or pick one here. Each answer lists every read it was made from. It values nothing and changes nothing. Research, not advice.</span></div>
<div id="cards">${cards.map((c) => `<button class="card" data-q="${E(c.id)}"><span class="g">${E(c.g)}</span><h3>${E(c.q)}</h3><span class="b">${small(c)}<span class="pic" data-id="${E(c.id)}"></span></span></button>`).join("")}</div>`;
export const waiting = (name, failed) =>
  `<div class="h top"><h2>Ask the book</h2></div><div class="p hold"><p class="note">${failed
    ? `The opening questions on ${E(name)} could not be read just now. The box above still works. <button class="lk again">Try again</button>`
    : `<i class="spin"></i> Reading what the book holds on ${E(name)}. The first time each day this can take up to a minute. The box above works meanwhile.`}</p></div>`;

export function coverage(board, status, ticker) {
  const row = (r) => {
    const inner = `<span>${E(r.n)}<small>${E(r.s)}</small></span><span>${E(r.v)}</span>`;
    return r.q ? `<button class="row" data-q="${E(r.q)}">${inner}</button>` : `<div class="row${r.off ? " off" : ""}">${inner}</div>`;
  };
  const model = status.ready ? `<b>Model:</b> ${E(status.model || "")}. It answers only from these reads.`
    : "<b>No model key is set,</b> so no answer can be written. Set GEMINI_API_KEY, GROQ_API_KEY or ANTHROPIC_API_KEY in .env and restart the API. The figures here need none.";
  return `<div class="p full"><div class="h"><h2>What it can read on ${E(ticker)}</h2></div><div class="rows">${(board?.coverage || []).map(row).join("")}</div>
<p class="note foot">${status.tools ? `${status.tools} kinds of read in all, among them base rates, what-if runs, sensitivity grids and the Strategy lab. ` : ""}${model}</p></div>`;
}

export function asked(turns, cards, cur, busy) {
  const figure = (id) => { const c = cards.find((x) => x.id === id); return c ? `<b>${E(mn(c.fig))}</b>` : ""; };
  const taken = new Set([...turns.map((t) => t.card), busy?.card]), open = cards.filter((c) => !taken.has(c.id));
  const rows = turns.map((t, i) => `<button class="q${!busy && i === cur ? " on" : ""}" data-turn="${i}"><span>${E(t.q)}</span>${figure(t.card)}</button>`).join("") +
    (busy ? `<div class="q on"><span>${E(busy.q)}</span><i class="spin"></i></div>` : "");
  return `<div class="p" style="flex:0 1 auto;max-height:72%"><div class="h"><h2>Asked</h2>${busy ? "" : '<button class="end" id="clr">Clear the conversation</button>'}</div><div class="scroll" id="was">${rows}</div></div>
<div class="p" style="flex:1"><div class="h"><h2>Ask next</h2></div><div class="scroll lst">${open.map((c) => `<button class="q nx" data-q="${E(c.id)}"><span>${E(c.q)}</span><small><b>${E(mn(c.fig))}</b> ${E(c.sub)}</small></button>`).join("") ||
    `<p class="note">${cards.length ? "Every question here has been asked. Type your own above." : "Type your own question above."}</p>`}</div></div>`;
}

const picture = (ex) => (ex ? `<div id="ex"><div class="eh"><b>${E(ex.title)}</b><span>${KEY[ex.kind] || ""}</span></div><div class="pic" id="big"></div>${ex.kind === "whatif"
  ? '<div id="whr"><label for="sl">Odds of approval</label><input id="sl" type="range" min="0" max="100" step="5"><span id="wv"></span></div>' : ""}</div>` : "");

/** The middle panel while a question is out: its picture, where a card holds one already. */
export const reading = (busy, card) =>
  `<div class="p" id="a"><div class="h"><h1 class="el">${E(busy.q)}</h1></div><p id="lead" class="m"><i class="spin"></i> Reading the book…</p>${picture(card?.ex)}</div>`;

export function answer(turn, cards, turns, fig) {
  const v = laid(turn), chips = follows(cards, turns, turn.card).map((c) => `<button class="chip" data-q="${E(c.id)}">${E(c.q)}</button>`).join("");
  const head = `<div class="h"><h1 class="el" title="${E(turn.q)}">${E(turn.q)}</h1>${turn.ok ? '<span class="end two"><button class="lk" id="cp">Copy</button><button class="lk" id="th">Log as a thesis</button></span>' : ""}</div>`;
  const lead = turn.ok ? `<p id="lead">${words(v.lead, v.figures, fig)}</p>` : `<p id="lead" class="m">${turn.no_provider ? "No model key is set, so no answer was written." : "No answer came back."}</p>`;
  const rest = turn.ok ? `<div id="txt">${body(v.body, v.figures, fig)}</div>`
    : `<div id="txt"><p>${E(turn.no_provider ? "The reads and the picture for this question are here. Set a model key in .env and restart the API for the words." : turn.reason || "The model returned nothing.")}</p></div>`;
  return `<div class="p" id="a">${head}${lead}${picture(turn.exhibit)}<div class="scroll" id="say">${rest}</div>${v.gap ? `<p id="gap"><b>Not in these reads.</b> ${E(v.gap)}</p>` : ""}${chips ? `<div id="acts">${chips}</div>` : ""}</div>`;
}

/* A figure an answer states twice is listed once, as the one the reader has picked. */
const once = (rows, fig) => [...rows.reduce((m, f) => {
  const k = f.text.replace(/^[+−-]/, "") + (f.label || "");
  return m.has(k) && f.i !== fig ? m : m.set(k, f);
}, new Map()).values()];

export function sources(turn, board, read, fig) {
  const v = laid(turn), reads = good(turn), bad = (turn.steps || []).filter((s) => !s.ok), used = new Set(reads.map((s) => s.tool));
  const mine = v.figures.map((f, i) => ({...f, i})), miss = once(mine.filter((f) => !f.found), fig), here = once(mine.filter((f) => f.found && f.read === read), fig);
  const badge = v.stated ? `<span class="end"><span class="${miss.length ? "part" : "ok"}">${v.matched} of ${v.stated} figures found</span></span>` : "";
  const list = (rows) => `<div class="ft">${rows.map((f) => `<button data-f="${f.i}" class="${f.i === fig ? "on" : ""}" title="${E(f.label || "")}"><span class="el">${E(f.label || "Not found in the reads")}</span><b>${E(mn(f.text))}</b></button>`).join("")}</div>`;
  const cards = reads.map((s, i) => `<button class="rd${i === read ? " on" : ""}" data-r="${i}"><div><span class="el"><span class="ck">✓</span> <b>${E(s.title)}</b></span><span class="d mo">${E(dy(s.as_of || ""))}</span></div><small>${E(s.said || "the whole book")}${s.src ? `. From ${E(s.src)}` : ""}.</small></button>`).join("") +
    bad.map((s) => `<div class="rd bad"><div><b>${E(s.title)}</b></div><small>${E(s.error || "not read")}</small></div>`).join("");
  const at = reads[read], tab = at?.tab;
  const detail = !reads.length ? '<p class="note">No reads were made for this answer, so it rests on nothing in the book.</p>'
    : `<div class="h sub"><span class="m">Figures used from this read</span>${tab ? `<span class="end">also on the ${E(tab)} tab</span>` : ""}</div><div class="scroll" id="figs">${here.length ? list(here) : '<p class="note">None of the answer\'s figures were traced to this read.</p>'}${miss.length
      ? `<div class="h sub"><span class="flag">Not found in any read</span></div>${list(miss)}<p class="xt">The model may have worked these out itself. Check them before you use them.</p>` : ""}</div>`;
  const cover = (board?.coverage || []).filter((r) => !r.off).map((r) => `<div class="row cv${used.has(r.t) ? " us" : ""}"><span>${E(r.n)}</span><span>${E(r.v)}</span></div>`).join("");
  return `<div class="p" style="flex:1 1 0"><div class="h"><h2>Where this came from</h2>${badge}</div>${cards.length ? `<div class="scroll reads">${cards}</div>` : ""}${detail}</div>` +
    (cover ? `<div class="p" id="cov"><div class="h"><h2>What it can read on ${E(board.ticker)}</h2></div>${cover}</div>` : "");
}

/** The right-hand panel while a question is out: the reads its card is known to need. */
export const asking = (card, status) =>
  `<div class="p" style="flex:1 1 0"><div class="h"><h2>Where this came from</h2></div>${(card?.reads || []).map((t) => `<div class="rd wait"><div><span><i class="spin"></i> <b>${E(t)}</b></span></div></div>`).join("") ||
    `<p class="note">The model is choosing what to read${status.tools ? ` from ${status.tools} kinds of read` : ""}. Each one it makes will be listed here.</p>`}</div>`;
