// The Universe tab's frame: Streamlit's message protocol, the host's fonts, a height that
// ends where the window does, and a way to cover the whole window while a card is open.

const post = (type, extra) => window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
let seq = 0;
/** Say something to Python. `seq` and the load time make a repeat of the same words a new value. */
export function say(what) {
  seq += 1;
  post("streamlit:setComponentValue", {value: {...what, nonce: `${performance.timeOrigin}-${seq}`}, dataType: "json"});
}

export const $ = (id) => document.getElementById(id);
export const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
export const still = () => matchMedia("(prefers-reduced-motion:reduce)").matches;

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

const GUTTER = 14, LEAST = 520, STACK_BELOW = 980;
let height = 0, over = null, ready = false, queued = 0, redraw = () => {};
export const stacked = () => window.innerWidth < STACK_BELOW;

/* From this frame's top to the bottom of the window. Where the host cannot be measured the
   least height stands. A narrow window stacks the panels and is as tall as what it holds. */
function measure() {
  let want = LEAST;
  if (stacked()) want = Math.ceil($("board").scrollHeight) + 4;
  else {
    try {
      const f = window.frameElement, main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
      const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch (e) { /* the least height */ }
  }
  if (Math.abs(want - height) > 1) { height = want; post("streamlit:setFrameHeight", {height}); }
}

/* Type follows the window, as the panels do, between 11 and 15 pixels. */
function scale() {
  let tall = 900;
  try { tall = window.parent.innerHeight; } catch (e) { /* as above */ }
  const px = stacked() ? 12.5 : Math.max(11, Math.min(15, 0.00815 * window.innerWidth, 0.01456 * tall));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stacked", stacked());
}

/* The page's own view switch is drawn over the start of the frame's first row: level with
   it, and the row starts where the switch ends. The gap it leaves is what it is level with:
   on a narrow window the bar wraps, and its middle is where the next line of words is. */
function leaveRoom() {
  let wide = 0;
  try {
    const f = window.frameElement, sw = f.closest('[data-baseweb="tab-panel"],[role="tabpanel"]')?.querySelector(".st-key-universe_view");
    const r = sw?.getBoundingClientRect(), at = f.getBoundingClientRect();
    if (r && r.width && getComputedStyle(sw).position === "absolute") {
      const row = $("gap").getBoundingClientRect(), off = at.top + row.top + row.height / 2 - (r.top + r.height / 2);
      if (Math.abs(off) > 0.5) sw.style.top = parseFloat(getComputedStyle(sw).top) + off + "px";
      wide = Math.max(0, r.right - at.left);
    }
  } catch (e) { /* another origin: the row starts at the left */ }
  $("gap").style.width = wide + "px";
}

function settle() {
  queued = 0;
  if (over || !window.innerWidth) return;      // covering the window, or a tab not open
  scale();
  leaveRoom();
  if (ready) redraw();
  measure();
}
export const again = () => { if (!queued) queued = requestAnimationFrame(settle); };

/** Cover the whole window with this frame, the board held where it was. */
export function cover() {
  if (over) return;
  const f = window.frameElement;
  if (!f) { over = {undo() {}}; return; }
  const at = f.getBoundingClientRect(), host = f.parentElement, b = $("board");
  const was = [f.style.cssText, host.style.minHeight, b.style.cssText];
  host.style.minHeight = at.height + "px";
  b.style.cssText = `position:fixed;left:${at.left}px;top:${at.top}px;width:${at.width}px;height:${at.height}px`;
  f.style.cssText += ";position:fixed;inset:0;width:100vw;height:100vh;z-index:1000000;max-width:none";
  over = {undo() { [f.style.cssText, host.style.minHeight, b.style.cssText] = was; }};
}
/** Put the frame back into the page. */
export function uncover() {
  if (!over) return;
  over.undo();
  over = null;
  again();
}

/** Run the page. `render(args)` takes new data, `layout()` draws it at the present size, and
 * `resized()` hears of the window changing under an open card. */
export function start({render, layout, resized}) {
  redraw = layout;
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    ready = true;
    if (render(e.data.args || {})) again();
  });
  let wide = 0, tall = 0;
  new ResizeObserver(() => {
    if (over || (window.innerWidth === wide && window.innerHeight === tall)) return;
    [wide, tall] = [window.innerWidth, window.innerHeight];
    again();
  }).observe(document.documentElement);
  const host = () => { if (over) resized(); again(); };
  try {
    window.parent.addEventListener("resize", host);
    window.addEventListener("pagehide", () => { window.parent.removeEventListener("resize", host); });
  } catch (e) { /* another origin */ }
  document.fonts?.ready?.then(again);
  document.fonts?.addEventListener?.("loadingdone", again);
  post("streamlit:componentReady", {apiVersion: 1});
}
