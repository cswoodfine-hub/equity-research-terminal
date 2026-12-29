// The Catalysts tab's frame: Streamlit's message protocol, the host's fonts, and a height
// that ends where the window does, so the page inside never needs to scroll.

const post = (type, extra) => window.parent.postMessage({ isStreamlitMessage: true, type, ...extra }, "*");

const $ = (s, e = document) => e.querySelector(s);
export { $ };
export const $$ = (s, e = document) => [...e.querySelectorAll(s)];
export const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);

/* The host inlines its fonts as @font-face rules; a frame inherits none of them. */
function copyFonts() {
  try {
    const rules = [];
    for (const sheet of window.parent.document.styleSheets) {
      let list;
      try {
        list = sheet.cssRules;
      } catch (e) {
        continue;
      }
      for (const r of list || [])
        if (r instanceof window.parent.CSSFontFaceRule && /Archivo|IBM Plex Mono/.test(r.cssText)) rules.push(r.cssText);
    }
    if (rules.length) {
      $("#font-faces").textContent = rules.join("\n");
      return true;
    }
  } catch (e) {
    /* another origin: the system face stands */
  }
  return false;
}

const GUTTER = 18,
  LEAST = 520;
let height = 0;
/* From this frame's top to the bottom of the window. The host is same-origin; where it
   cannot be measured the least height stands. A narrow window stacks the panels instead,
   and there the page is as tall as what it holds. */
function measure(stacked) {
  let want = LEAST;
  if (stacked) want = Math.ceil($("#page").scrollHeight) + 4;
  else {
    try {
      const f = window.frameElement,
        main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement;
      const top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch (e) {
      /* the least height */
    }
  }
  if (Math.abs(want - height) > 1) {
    height = want;
    post("streamlit:setFrameHeight", { height });
  }
}

export const STACK_BELOW = 1000;
export const stacked = () => window.innerWidth < STACK_BELOW;
/* Type follows the frame both ways, between 10.4 and 15 pixels: the list, the selected readout
   and the timeline over them are what has to fit. */
function scale() {
  const px = stacked() ? 12 : Math.max(10.4, Math.min(15, 0.0085 * window.innerWidth, 0.0168 * (height || LEAST)));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stacked", stacked());
}

/** Tell Python something the reader did: the component's value, read on the rerun it causes. */
export const tell = (value) => post("streamlit:setComponentValue", { value, dataType: "json" });
/** How far down this frame the window's top edge is, for a sheet over a page that scrolls. */
export function seenFrom() {
  try {
    return Math.max(0, -window.frameElement.getBoundingClientRect().top);
  } catch (e) {
    return 0;
  }
}

/** Run a page in this frame. `render(args)` draws for new data, `layout()` for a new size. */
export function start({ render, layout }) {
  let ready = false,
    queued = 0,
    size = "";
  const settle = () => {
    queued = 0;
    if (!window.innerWidth) return; // a tab not open has no width yet
    if (!stacked()) measure(false);
    scale();
    const now = [window.innerWidth, window.innerHeight, rem()].join();
    if (ready && now !== size) {
      size = now;
      layout();
    } // a rerun leaves what is open open
    if (stacked()) measure(true);
  };
  const again = () => {
    if (!queued) queued = requestAnimationFrame(settle);
  };
  window.addEventListener("message", (e) => {
    if (e.data?.type !== "streamlit:render") return;
    if (!start.fonts) start.fonts = copyFonts();
    if (window.innerWidth && !stacked()) measure(false);
    scale();
    render(e.data.args || {});
    ready = true;
    again();
  });
  new ResizeObserver(again).observe(document.documentElement);
  try {
    window.parent.addEventListener("resize", again);
    window.addEventListener("pagehide", () => window.parent.removeEventListener("resize", again));
  } catch (e) {
    /* another origin */
  }
  const refit = () => {
    size = "";
    again();
  }; // the same frame, other letter widths
  document.fonts?.ready?.then(refit);
  document.fonts?.addEventListener?.("loadingdone", refit);
  post("streamlit:componentReady", { apiVersion: 1 });
}
