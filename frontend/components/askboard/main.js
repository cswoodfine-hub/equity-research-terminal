// The Ask tab: what is on screen, what a click does, and what is said to Python.
import * as K from "./core.js";
import {E, at, mm, mn, pic, sg} from "./pics.js";
import {$, again, rem, say, start} from "./frame.js";

/** What Python last handed over, and what the reader has open. `busy` is a question out. */
let A = {ticker: "", name: "", board: null, turns: [], status: {}}, seen = "";
const S = {cur: 0, read: 0, fig: null, odds: null, busy: null, had: 0, loaded: "", late: 0, sel: -1, hint: ""};
const cards = () => A.board?.cards || [];
const card = (id) => cards().find((c) => c.id === id);
const turn = () => A.turns[S.cur];
const answered = () => Boolean(S.busy || A.turns.length);

function render(args) {
  const now = JSON.stringify(args);
  if (now === seen) return false;
  const moved = args.ticker !== A.ticker, grew = (args.turns || []).length;
  seen = now;
  A = {...args, turns: args.turns || [], status: args.status || {}};
  if (moved) { Object.assign(S, {busy: null, loaded: "", late: 0, hint: ""}); $("in").value = ""; open(grew - 1); }
  if (S.busy && grew > S.had) { S.busy = null; open(grew - 1); }
  if (S.cur >= grew) open(grew - 1);
  draw();
  return true;
}
function open(i) { Object.assign(S, {cur: Math.max(0, i), read: 0, fig: null, odds: null}); }

function draw() {
  const box = $("board"), ans = answered(), t = turn(), typed = $("in");
  box.classList.toggle("ans", ans);
  $("left").hidden = !ans;
  typed.placeholder = A.status.ready === false ? "Typed questions need a model key. Pick one below." : `Ask anything about ${A.board?.name || A.name || A.ticker}, or the whole book`;
  typed.disabled = $("go").disabled = A.status.ready === false;
  if (ans) {
    $("left").innerHTML = K.asked(A.turns, cards(), S.cur, S.busy);
    $("mid").innerHTML = S.busy ? K.reading(S.busy, card(S.busy.card)) : K.answer(t, cards(), A.turns, S.fig);
    $("right").innerHTML = S.busy ? K.asking(card(S.busy.card), A.status) : K.sources(t, A.board, S.read, S.fig);
    $("was").querySelector(".on")?.scrollIntoView({block: "nearest"});
    $("right").querySelector(".ft .on")?.scrollIntoView({block: "nearest"});
  } else {
    $("mid").innerHTML = cards().length ? K.opening(cards()) : K.waiting(A.name || A.ticker, Boolean(A.board));
    $("right").innerHTML = K.coverage(A.board, A.status, A.ticker);
  }
  slider();
}

const shown = () => (S.busy ? card(S.busy.card)?.ex : turn()?.exhibit);
function pictures() {
  const k = rem();
  document.querySelectorAll(".card .pic").forEach((e) => { e.innerHTML = pic(card(e.dataset.id)?.ex, e.clientWidth, e.clientHeight, k, true); });
  const big = $("big");
  if (big) big.innerHTML = pic(shown(), big.clientWidth, big.clientHeight, k, false, S.odds);
}
function slider() {
  const s = $("sl"), x = shown();
  if (!s || x?.kind !== "whatif") return;
  const tell = () => {
    const v = at(x.pts, S.odds), d = v / x.base[1] - 1;
    $("wv").innerHTML = `<b>${Math.round(S.odds * 100)}%</b> gives <b>${E(mm(v, x.sign))}</b> <b class="${d < 0 ? "dn" : "up"}">${sg(d * 100, 0)}%</b>`;
  };
  if (S.odds == null) S.odds = x.pick;
  s.value = Math.round(S.odds * 100);
  s.oninput = () => { S.odds = s.value / 100; tell(); pictures(); };
  tell();
}

/* Drawn again at each new size, and the board asked for once the tab can be seen. */
function layout() {
  pictures();
  if (S.busy) return;
  if (!A.board && S.loaded !== A.ticker) { S.loaded = A.ticker; say({load: A.ticker, ticker: A.ticker}); }
  else if (A.board && A.board.complete === false && S.late < 3) {
    // A read that outran the wait: the API has it soon after, so ask again.
    S.late += 1;
    const about = A.ticker;
    setTimeout(() => { if (about === A.ticker && !S.busy) say({load: about, ticker: about, again: S.late}); }, 20000);
  }
}

function ask(q, id = null) {
  if (S.busy || !q.trim()) return;
  const before = id ? A.turns.findIndex((t) => t.card === id && t.ok) : -1;
  $("sug").hidden = true;
  if (before >= 0) { open(before); draw(); return again(); }
  Object.assign(S, {busy: {q: q.trim(), card: id}, had: A.turns.length, odds: null, fig: null, sel: -1, loaded: ""});
  $("in").value = "";
  say({ask: q.trim(), card: id, ticker: A.ticker});
  draw();
  again();
}
const pick = (id) => { const c = card(id); if (c) ask(c.q, id); };

function suggest() {
  const box = $("sug"), found = K.hits(cards(), $("in").value, A.ticker);
  if (S.sel >= found.length) S.sel = -1;
  box.hidden = !(found.length || S.hint) || S.busy != null;
  box.innerHTML = S.hint ? `<p>${E(S.hint)}</p>` : found.map((c, i) => `<button type="button" class="${i === S.sel ? "on" : ""}" data-q="${E(c.id)}"><span>${E(c.q)}</span><b>${E(mn(c.fig))}</b></button>`).join("");
  return found;
}
function key(e) {
  if (e.key === "Escape") { S.hint = ""; $("in").value = ""; $("sug").hidden = true; return; }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  const n = suggest().length;
  e.preventDefault();
  if (!n) return;
  S.sel = e.key === "ArrowDown" ? (S.sel + 1) % n : (S.sel <= 0 ? n : S.sel) - 1;
  suggest();
}

/* The clipboard interface needs a secure page, which the terminal on a tablet is not. */
async function copy(b) {
  const words = K.copied(turn());
  let done = false;
  try { await navigator.clipboard.writeText(words); done = true; } catch (e) {
    const t = Object.assign(document.createElement("textarea"), {value: words});
    t.style.cssText = "position:fixed;opacity:0";
    document.body.append(t);
    t.select();
    try { done = document.execCommand("copy"); } catch (x) { /* said below */ }
    t.remove();
  }
  b.textContent = done ? "Copied" : "Copy is blocked here";
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) { if (e.target.closest("#ask")) $("in").focus(); return; }
  const d = b.dataset;
  if (d.q) return pick(d.q);
  if (d.turn) { if (!S.busy) { open(+d.turn); draw(); again(); } return; }
  if (d.f) {
    const f = K.laid(turn()).figures[+d.f];
    S.fig = S.fig === +d.f ? null : +d.f;
    if (f?.found) S.read = f.read;
    draw();
    return again();
  }
  if (d.r) { S.read = +d.r; S.fig = null; draw(); return again(); }
  if (b.id === "clr") { say({clear: A.ticker, ticker: A.ticker}); A.turns = []; open(0); S.loaded = A.board ? S.loaded : ""; draw(); return again(); }
  if (b.id === "cp") return copy(b);
  if (b.id === "th") {
    S.hint = "Finish the sentence with your claim and a date, then press Ask. It is written to the thesis log and marked on that date.";
    $("in").value = `Log a thesis on ${A.ticker}: `;
    $("in").focus();
    return suggest();
  }
  if (b.classList.contains("again")) { A.board = null; S.loaded = ""; draw(); again(); }
});
$("ask").addEventListener("submit", (e) => {
  e.preventDefault();
  const found = S.hint ? [] : K.hits(cards(), $("in").value, A.ticker);
  S.hint = "";
  if (S.sel >= 0 && found[S.sel]) return pick(found[S.sel].id);
  const same = cards().find((c) => c.q.toLowerCase() === $("in").value.trim().toLowerCase());
  return same ? pick(same.id) : ask($("in").value);
});
$("in").addEventListener("input", () => { S.sel = -1; if (!/^Log a thesis/.test($("in").value)) S.hint = ""; suggest(); });
$("in").addEventListener("focus", () => { if ($("in").value) suggest(); });
$("in").addEventListener("blur", () => setTimeout(() => { $("sug").hidden = true; }, 150));
$("in").addEventListener("keydown", key);

start({render, layout, reach: () => $("in").focus()});
