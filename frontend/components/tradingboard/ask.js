// The Ask panel: plain and blank, one line to write in. The conversation opens over the board
// above the panel where the panel itself has no room for it.

import {$, E, rem} from "./kit.js";

const inline = (s) => E(s)
  .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
  .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>")
  .replace(/`([^`]+)`/g, "$1")
  .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a class="lk" href="$2" target="_blank" rel="noopener">$1</a>');

/** The few marks a model writes: headings, lists, tables, bold. Everything else is text. */
export function markdown(source) {
  const out = [];
  let list = "";
  const shut = () => { if (list) { out.push(`</${list}>`); list = ""; } };
  for (const raw of String(source || "").split("\n")) {
    const s = raw.trim(), item = s.match(/^(?:([-*•])|\d+[.)])\s+(.*)$/);
    if (item) {
      const kind = item[1] ? "ul" : "ol";
      if (list !== kind) { shut(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${inline(item[2])}</li>`);
      continue;
    }
    shut();
    if (!s || /^\|?[\s:|-]+\|?$/.test(s)) continue;
    if (/^\|.*\|$/.test(s)) out.push(`<p class="tr">${s.slice(1, -1).split("|").map((c) => `<span>${inline(c.trim())}</span>`).join("")}</p>`);
    else out.push(/^#+\s/.test(s) ? `<p><b>${inline(s.replace(/^#+\s*/, ""))}</b></p>` : `<p>${inline(s)}</p>`);
  }
  shut();
  return out.join("");
}

const turn = (t) => `<div class="q">${E(t.q)}</div><div class="a${t.ok ? "" : " bad"}">${markdown(t.a)}${t.reads.length
  ? `<details><summary>${t.reads.length} ${t.reads.length === 1 ? "read" : "reads"} behind this</summary>${t.reads.map((r) => `<div>${E(r)}</div>`).join("")}</details>` : ""}</div>`;

/** `T` is the conversation: {turns, waiting: the question out, open, draft, ready, known}. */
export function draw(el, T, name, act) {
  const off = T.known && !T.ready, talk = T.turns.length || T.waiting, held = document.activeElement?.closest?.(".askb") && el.contains(document.activeElement);
  el.innerHTML = `${talk && T.open ? `<div class="talk">${T.turns.map(turn).join("")}${T.waiting ? `<div class="q">${E(T.waiting)}</div><div class="a m">Reading the book. This can take a minute.</div>` : ""}</div>`
    : `<p class="m">${off ? "No model key is set on this machine, so nothing can be answered. The rest of the terminal works without one." : talk ? "" : "Answers come from the terminal's own data, with each source listed."}</p>`}
   <form class="askb"><input aria-label="Ask about ${E(name)}" placeholder="Ask about ${E(name)} or anything on this board" maxlength="4000" value="${E(T.draft)}" ${off ? "disabled" : ""}><button ${off || T.waiting ? "disabled" : ""}>Ask</button></form>`;
  const box = $(".talk", el), input = $("input", el);
  if (box) {
    const p = el.closest(".p"), board = el.closest("#board"), r = p.getBoundingClientRect(), b = board.getBoundingClientRect();
    const small = !p.dataset.full && el.clientHeight < 15 * rem(), over = r.top - b.top, under = b.bottom - r.bottom;
    p.classList.toggle("grown", small);
    if (small) Object.assign(box.style, over >= under
      ? {bottom: "100%", maxHeight: Math.min(over - 4, 32 * rem()) + "px"}
      : {top: "100%", maxHeight: Math.min(under - 4, 32 * rem()) + "px"});
    box.scrollTop = T.waiting ? box.scrollHeight : Math.max(0, ($(".q:last-of-type", box) || [...box.querySelectorAll(".q")].at(-1))?.offsetTop - 6 || 0);
  } else el.closest(".p").classList.remove("grown");
  if (held) { input.focus(); input.setSelectionRange(T.draft.length, T.draft.length); }
  input.oninput = () => { T.draft = input.value; };
  $("form", el).onsubmit = (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (q && !T.waiting) act(q);
  };
}

export const end = (T) => (T.turns.length || T.waiting
  ? `<button class="all" data-talk="${T.open ? "shut" : "open"}">${T.open ? "Hide" : "Show the answer"}</button>${T.waiting ? "" : '<button class="all" data-talk="clear">Clear</button>'}` : "");
