// The Comps tab's frame: Streamlit's message protocol, the host's fonts, and a height that
// ends where the window does, so no page inside ever needs to scroll.

const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
let seq = 0;
/** Say something to Python. The load time and a count make a repeat of the same words new. */
export function say(what) {
  seq += 1;
  post("streamlit:setComponentValue", {value: {...what, nonce: `${performance.timeOrigin}-${seq}`}, dataType: "json"});
}

export const $ = (s, e = document) => e.querySelector(s);
export const $$ = (s, e = document) => [...e.querySelectorAll(s)];
export const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);

/* The host inlines its fonts as @font-face rules; a frame inherits none of them. */
function copyFonts() {
  try {
    const rules = [];
    for (const sheet of window.parent.document.styleSheets) {
      let list;
      try { list = sheet.cssRules; } catch (e) { continue; }
      for (const r of list || []) if (r instanceof window.parent.CSSFontFaceRule && /Archivo|Plex Mono/.test(r.cssText)) rules.push(r.cssText);
    }
    if (rules.length) { $("#font-faces").textContent = rules.join("\n"); return true; }
  } catch (e) { /* another origin: the system face stands */ }
  return false;
}

const GUTTER = 14, LEAST = 540, STACK_BELOW = 1000;
let height = 0;
export const stacked = () => window.innerWidth < STACK_BELOW;

/* From this frame's top to the bottom of the window. Where the host cannot be measured the
   least height stands. A narrow window stacks the panels and is as tall as what it holds. */
function measure() {
  let want = LEAST;
  if (stacked()) want = Math.ceil($("#page").scrollHeight) + 4;
  else {
    try {
      const f = window.frameElement, main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
      const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch (e) { /* the least height */ }
  }
  if (Math.abs(want - height) > 1) { height = want; post("streamlit:setFrameHeight", {height}); }
}

/* Type follows the window, between 9.6 and 15 pixels. */
function scale() {
  let tall = 900;
  try { tall = window.parent.innerHeight; } catch (e) { /* as above */ }
  const w = window.innerWidth, least = w < 1210 ? 9.6 : w < 1350 ? 10.2 : 11;
  const px = stacked() ? 12 : Math.max(least, Math.min(15, 0.00835 * w, 0.01456 * tall)), root = document.documentElement.style;
  root.fontSize = px.toFixed(2) + "px";
  root.setProperty("--sm", Math.max(10, px * 0.86).toFixed(2) + "px");
  root.setProperty("--g", Math.round(px * 0.7) + "px");
  document.body.classList.toggle("stacked", stacked());
}

/** Run a page in this frame. `render(args)` takes new data and says whether to draw;
 * `layout()` draws at the present size. */
export function start({render, layout}) {
  let ready = false, queued = 0, size = "";
  const settle = () => {
    queued = 0;
    if (!window.innerWidth) return;              // a tab not open has no width yet
    if (!stacked()) measure();
    scale();
    const now = [window.innerWidth, stacked() ? 0 : window.innerHeight, rem()].join();
    if (ready && now !== size) { size = now; layout(); }
    if (stacked()) measure();
  };
  const again = () => { if (!queued) queued = requestAnimationFrame(settle); };
  const refit = () => { size = ""; again(); };
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    ready = true;
    if (render(e.data.args || {})) refit(); else again();
  });
  new ResizeObserver(again).observe(document.documentElement);
  try {
    window.parent.addEventListener("resize", again);
    window.addEventListener("pagehide", () => window.parent.removeEventListener("resize", again));
  } catch (e) { /* another origin */ }
  document.fonts?.ready?.then(refit);
  document.fonts?.addEventListener?.("loadingdone", refit);
  post("streamlit:componentReady", {apiVersion: 1});
  return {refit};
}
