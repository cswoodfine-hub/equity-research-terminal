// The Ask tab's frame: Streamlit's message protocol, the host's fonts, type that follows the
// window and a height that ends where the window does.

const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
let seq = 0;
/** Say something to Python. `seq` and the load time make a repeat of the same words a new value. */
export function say(what) {
  seq += 1;
  post("streamlit:setComponentValue", {value: {...what, nonce: `${performance.timeOrigin}-${seq}`}, dataType: "json"});
}

export const $ = (id) => document.getElementById(id);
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
    if (rules.length) { $("font-faces").textContent = rules.join("\n"); return true; }
  } catch (e) { /* another origin: the system face stands */ }
  return false;
}

const GUTTER = 17, LEAST = 520, STACK_BELOW = 980;
let height = 0, ready = false, queued = 0, redraw = () => {};
export const stacked = () => window.innerWidth < STACK_BELOW;

/* From this frame's top to the bottom of the window; the least height where the host cannot
   be measured. A narrow window stacks the panels and is as tall as what it holds. */
function measure() {
  let want = LEAST;
  if (stacked()) want = Math.max(LEAST, Math.ceil($("board").scrollHeight) + 4);
  else {
    try {
      const f = window.frameElement, main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
      const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch (e) { /* the least height */ }
  }
  if (Math.abs(want - height) > 1) { height = want; post("streamlit:setFrameHeight", {height}); }
}

function scale() {
  let tall = 900;
  try { tall = window.parent.innerHeight; } catch (e) { /* as above */ }
  const px = stacked() ? 14 : Math.max(11.5, Math.min(16.5, 0.009 * window.innerWidth, 0.0156 * tall));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stacked", stacked());
}

function settle() {
  queued = 0;
  if (!window.innerWidth) return;               // a tab not open
  scale();
  if (ready) redraw();
  measure();
}
export const again = () => { if (!queued) queued = requestAnimationFrame(settle); };

/** Run the page. `render(args)` takes new data and says whether it changed anything,
 * `layout()` draws at the present size, `reach()` is the "/" key. */
export function start({render, layout, reach}) {
  redraw = layout;
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    ready = true;
    if (render(e.data.args || {})) again();
  });
  let wide = 0, tall = 0;
  new ResizeObserver(() => {
    if (window.innerWidth === wide && window.innerHeight === tall) return;
    [wide, tall] = [window.innerWidth, window.innerHeight];
    again();
  }).observe(document.documentElement);
  // "/" reaches the box from this frame and from the page around it, while the tab is open.
  const slash = (e) => {
    const on = e.target;
    if (e.key !== "/" || e.ctrlKey || e.metaKey || !window.innerWidth) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(on?.tagName) || on?.isContentEditable) return;
    e.preventDefault();
    window.focus();
    reach();
  };
  document.addEventListener("keydown", slash);
  try {
    const host = window.parent;
    host.addEventListener("resize", again);
    host.document.addEventListener("keydown", slash);
    window.addEventListener("pagehide", () => {
      host.removeEventListener("resize", again);
      host.document.removeEventListener("keydown", slash);
    });
  } catch (e) { /* another origin */ }
  document.fonts?.ready?.then(again);
  document.fonts?.addEventListener?.("loadingdone", again);
  post("streamlit:componentReady", {apiVersion: 1});
}
