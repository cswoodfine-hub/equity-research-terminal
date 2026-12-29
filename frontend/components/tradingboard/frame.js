// The Trading tab's frame: Streamlit's message protocol both ways, the host's fonts, and a
// height that ends where the window does, so the page never scrolls, up or sideways.

const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");

/* The host inlines its fonts as @font-face rules; a frame inherits none of them. */
function copyFonts() {
  try {
    const rules = [];
    for (const sheet of window.parent.document.styleSheets) {
      let list;
      try { list = sheet.cssRules; } catch (e) { continue; }
      for (const r of list || []) if (r instanceof window.parent.CSSFontFaceRule && /Archivo|IBM Plex Mono/.test(r.cssText)) rules.push(r.cssText);
    }
    if (rules.length) { document.querySelector("#font-faces").textContent = rules.join("\n"); return true; }
  } catch (e) { /* another origin: the system face stands */ }
  return false;
}

const GUTTER = 18, LEAST = 300, NARROW = 1000, SHORT = 430;
let height = 0;
export const stacked = () => window.innerWidth < NARROW || height < SHORT;
/* From this frame's top to the bottom of the window. The host is same-origin; where it cannot
   be measured the least height stands. A window too small for the board stacks its panels and
   scrolls them inside the board: the page stays where it is. */
function measure() {
  let want = 700;
  try {
    const f = window.frameElement, main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
    const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
    want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
  } catch (e) { /* as it stands */ }
  if (Math.abs(want - height) > 1) { height = want; post("streamlit:setFrameHeight", {height}); }
}
/* Type follows the frame both ways, between 11 and 15 pixels. */
function scale() {
  const px = stacked() ? 12 : Math.max(11, Math.min(15, 0.0085 * window.innerWidth, 0.0158 * height));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stack", stacked());
}

let sent = "";
/** Hand the page a value. The same value twice is sent once: each one reruns the tab. */
export function send(value) {
  const now = JSON.stringify(value);
  if (now === sent) return;
  sent = now;
  post("streamlit:setComponentValue", {value, dataType: "json"});
}

/** Run a page in this frame. `render(args)` draws for new data, `layout()` for a new size, and
    `seen()` is called once, when the tab is first open. */
export function start({render, layout, seen}) {
  let ready = false, queued = 0, size = "", open = false;
  const settle = () => {
    queued = 0;
    if (!window.innerWidth) return;              // a tab not open has no width yet
    measure();
    scale();
    const now = [window.innerWidth, window.innerHeight, document.documentElement.style.fontSize].join();
    if (ready && now !== size) { size = now; layout(); }
    if (ready && !open) { open = true; seen(); }
  };
  const again = () => { if (!queued) queued = requestAnimationFrame(settle); };
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    if (window.innerWidth) measure();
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
  const refit = () => { size = ""; again(); };   // the same frame, other letter widths
  document.fonts?.ready?.then(refit);
  document.fonts?.addEventListener?.("loadingdone", refit);
  post("streamlit:componentReady", {apiVersion: 1});
}
