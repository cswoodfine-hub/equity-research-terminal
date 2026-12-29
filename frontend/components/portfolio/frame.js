// The Portfolio tab's frame: Streamlit's message protocol, the host's fonts, and a height that
// ends where the window does, so the page inside never needs to scroll. The Financials tab's
// frame.js works the same way.

const post = (type, extra) => window.parent.postMessage({ isStreamlitMessage: true, type, ...extra }, "*");

/* The host inlines its fonts as @font-face rules; a frame inherits none of them. */
function copyFonts() {
  try {
    const rules = [];
    for (const sheet of window.parent.document.styleSheets) {
      let list;
      try {
        list = sheet.cssRules;
      } catch {
        continue;
      }
      for (const r of list || [])
        if (r instanceof window.parent.CSSFontFaceRule && /Archivo|IBM Plex Mono/.test(r.cssText))
          rules.push(r.cssText);
    }
    if (rules.length) {
      document.getElementById("font-faces").textContent = rules.join("\n");
      return true;
    }
  } catch {
    /* another origin: the system face stands */
  }
  return false;
}

const GUTTER = 18,
  LEAST = 520,
  STACK_BELOW = 1000;
let height = 0;

export const stacked = () => window.innerWidth < STACK_BELOW;

/* From this frame's top to the bottom of the window. The host is same-origin; where it cannot be
   measured the least height stands. A narrow window stacks the panels, and there the page is as
   tall as what it holds. */
function measure() {
  let want = LEAST;
  if (stacked()) want = Math.ceil(document.getElementById("page").scrollHeight) + 4;
  else
    try {
      const f = window.frameElement,
        main = f.closest('[data-testid="stMain"]') || f.ownerDocument.scrollingElement,
        top = f.getBoundingClientRect().top + (main ? main.scrollTop : 0);
      want = Math.max(LEAST, Math.floor(window.parent.innerHeight - top - GUTTER));
    } catch {
      /* the least height */
    }
  if (Math.abs(want - height) > 1) {
    height = want;
    post("streamlit:setFrameHeight", { height });
  }
}

/* Type follows the frame both ways, between 10.6 and 15 pixels. */
function scale() {
  const px = stacked()
    ? 12
    : Math.max(10.6, Math.min(15, 0.0087 * window.innerWidth, 0.0163 * (height || LEAST)));
  document.documentElement.style.fontSize = px.toFixed(2) + "px";
  document.body.classList.toggle("stacked", stacked());
}

/** Run a page in this frame. `render(args)` takes new data, `layout()` draws for a new size. */
export function start({ render, layout }) {
  let ready = false,
    queued = 0,
    size = "",
    fonts = false;
  const settle = () => {
    queued = 0;
    if (!window.innerWidth) return; // a tab not open has no width yet
    if (!stacked()) measure();
    scale();
    const now = [window.innerWidth, stacked() ? 0 : window.innerHeight].join();
    if (ready && now !== size) {
      size = now;
      layout();
    }
    if (stacked()) measure();
  };
  const again = () => {
    if (!queued) queued = requestAnimationFrame(settle);
  };
  const refit = () => {
    size = "";
    again();
  };
  window.addEventListener("message", e => {
    if (e.data?.type !== "streamlit:render") return;
    if (!fonts) fonts = copyFonts();
    if (render(e.data.args || {})) size = ""; // the same data again leaves what is open open
    ready = true;
    again();
  });
  new ResizeObserver(again).observe(document.documentElement);
  try {
    window.parent.addEventListener("resize", again);
    window.addEventListener("pagehide", () => window.parent.removeEventListener("resize", again));
  } catch {
    /* another origin */
  }
  document.fonts?.ready?.then(refit);
  document.fonts?.addEventListener?.("loadingdone", refit);
  post("streamlit:componentReady", { apiVersion: 1 });
}
