// The company page's frame: Streamlit's message protocol, the host's fonts, and a height
// that ends where the window does, so the page inside never needs to scroll.

const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
let seq = 0;
/** Say something to Python. `seq` and the load time make a repeat of the same words a new value. */
export function say(what) {
  seq += 1;
  post("streamlit:setComponentValue", {value: {...what, nonce: `${performance.timeOrigin}-${seq}`}, dataType: "json"});
}

const $ = (s, e = document) => e.querySelector(s);
export {$};
export const $$ = (s, e = document) => [...e.querySelectorAll(s)];
export const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);

/* The host inlines its fonts as @font-face rules; a frame inherits none of them. */
function copyFonts() {
  try {
    const rules = [];
    for (const sheet of window.parent.document.styleSheets) {
      let list;
      try { list = sheet.cssRules; } catch (e) { continue; }
      for (const r of list || []) if (r instanceof window.parent.CSSFontFaceRule && /Archivo|IBM Plex Mono/.test(r.cssText)) rules.push(r.cssText);
    }
    if (rules.length) { $("#font-faces").textContent = rules.join("\n"); return true; }
  } catch (e) { /* another origin: the system face stands */ }
  return false;
}

const GUTTER = 18, LEAST = 430;
let height = 0;
/* From this frame's top to the bottom of the window. The host is same-origin; where it
   cannot be measured the least height stands. A narrow window stacks the panels instead,
   and there the page is as tall as what it holds. */
function measure(stacked) {
  let want = LEAST;
  if (stacked) want = Math.ceil($("#page").scrollHeight) + 4;
  else {
    try {
      const f = window.frameElement, main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
      const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch (e) { /* the least height */ }
  }
  if (Math.abs(want - height) > 1) { height = want; post("streamlit:setFrameHeight", {height}); }
}

export const STACK_BELOW = 1000;
export const stacked = () => window.innerWidth < STACK_BELOW;
/* Type follows the window, as the panels do, between 11 and 15 pixels: the size the rest of
   the terminal is set in, so a page holds as much as it did before it had panels. */
function scale() {
  let tall = 900;
  try { tall = window.parent.innerHeight; } catch (e) { /* as above */ }
  const px = stacked() ? 13 : Math.max(11, Math.min(15, 0.0083 * window.innerWidth, 0.0149 * tall));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stacked", stacked());
}

/** Run a page in this frame. `render(args)` draws for new data, `layout()` for a new size. */
export function start({render, layout, stackedHeight = false}) {
  let ready = false, queued = 0;
  const settle = () => {
    queued = 0;
    if (!window.innerWidth) return;              // a tab not open has no width yet
    scale();
    if (ready) layout();
    measure(stackedHeight && stacked());
  };
  const again = () => { if (!queued) queued = requestAnimationFrame(settle); };
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    scale();
    render(e.data.args || {});
    ready = true;
    again();
  });
  new ResizeObserver(again).observe(document.documentElement);
  try {
    window.parent.addEventListener("resize", again);
    window.addEventListener("pagehide", () => window.parent.removeEventListener("resize", again));
  } catch (e) { /* another origin */ }
  document.fonts?.ready?.then(again);
  document.fonts?.addEventListener?.("loadingdone", again);
  post("streamlit:componentReady", {apiVersion: 1});
}

/* ---- pieces both pages use ---- */
export const seg = (group, options, on, label) => `<div class="sw" role="group" aria-label="${label}">${options.map(([v, n, off]) =>
  `<button data-set="${group}" data-v="${v}" aria-pressed="${v === on}"${off ? ` disabled title="${off}"` : ""}>${n}</button>`).join("")}</div>`;

/** The side panel: one at a time, closed by its button, Escape or a click outside it. */
export function drawer(html) {
  const el = $("#drawer");
  el.innerHTML = `<div class="crumb"><button class="cl" data-close>Close</button></div>${html}`;
  el.hidden = false;
  el.scrollTop = 0;
  $("[data-close]", el).focus({preventScroll: true});
}
export const closeDrawer = () => { $("#drawer").hidden = true; };
document.addEventListener("pointerdown", (e) => { if (!$("#drawer").hidden && !e.target.closest("#drawer")) closeDrawer(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
document.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeDrawer(); });
