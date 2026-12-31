// A page of plain objects, so that what the panels say can be read without a browser. It holds
// elements, words and what they listen for, and lays nothing out: everything is of no size, and
// a search of the page finds nothing. Import it before anything that draws.

class Words {
  constructor(text) { this.textContent = text; this.childNodes = []; }
}
class Paper {
  constructor(tag) {
    Object.assign(this, {tag, attrs: {}, childNodes: [], hears: {}, dataset: {}, hidden: false, scrollTop: 0, parentNode: null});
    this.style = {cssText: "", setProperty(k, v) { this[k] = v; }, removeProperty(k) { delete this[k]; }};
    for (const k of ["clientHeight", "clientWidth", "offsetHeight", "offsetWidth", "offsetTop", "scrollHeight", "scrollWidth"]) this[k] = 0;
    const has = () => new Set((this.attrs.class || "").split(" ").filter(Boolean)), put = (set) => { this.attrs.class = [...set].join(" "); };
    this.classList = {contains: (c) => has().has(c), add: (c) => put(has().add(c)), remove: (c) => { const s = has(); s.delete(c); put(s); },
      toggle(c, on = !this.contains(c)) { if (on) this.add(c); else this.remove(c); return on; }};
  }
  setAttribute(k, v) {
    this.attrs[k] = v;
    if (k.startsWith("data-")) this.dataset[k.slice(5).replace(/-(.)/g, (m, c) => c.toUpperCase())] = String(v);
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(name, f) { (this.hears[name] = this.hears[name] || []).push(f); }
  appendChild(kid) { this.childNodes.push(kid); kid.parentNode = this; return kid; }
  append(...kids) { for (const kid of kids) this.appendChild(typeof kid === "object" ? kid : new Words(String(kid))); }
  remove() { if (this.parentNode) this.parentNode.childNodes = this.parentNode.childNodes.filter((x) => x !== this); }
  get children() { return this.childNodes.filter((x) => x instanceof Paper); }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get textContent() { return this.childNodes.map((x) => x.textContent).join(""); }
  set textContent(text) { this.childNodes = text ? [new Words(String(text))] : []; }
  contains() { return false; }
  closest() { return null; }
  matches() { return false; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  getBoundingClientRect() { return {left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0}; }
  getContext() { return {measureText: (text) => ({width: 7 * text.length})}; }
  focus() {}
}

globalThis.window = {innerWidth: 1280, innerHeight: 720};
globalThis.document = {
  activeElement: null, documentElement: new Paper("html"),
  createElement: (tag) => new Paper(tag), createElementNS: (space, tag) => new Paper(tag), createTextNode: (text) => new Words(text),
  createRange: () => ({selectNodeContents() {}, getBoundingClientRect: () => ({width: 0})}),
};
globalThis.getComputedStyle = () => ({getPropertyValue: () => "", fontSize: "16", lineHeight: "16", rowGap: "0", paddingTop: "0", paddingBottom: "0", overflowY: "auto"});

export const blank = () => new Paper("div");
/** Every element in some, themselves and all they hold, in the order they stand. */
export const all = (some) => [some].flat(Infinity).filter((x) => x instanceof Paper).flatMap((x) => [x, ...all(x.childNodes)]);
export const byClass = (some, name) => all(some).filter((x) => x.classList.contains(name));
/** What a reader sees, one piece of text after another, with a space between them. */
export const words = (some) => [some].flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false)
  .map((x) => (typeof x !== "object" ? String(x) : x instanceof Words ? x.textContent : words(x.childNodes))).filter(Boolean).join(" ").replace(/ {2,}/g, " ");
/** Press it, or open the box it stands for. */
export const press = (x, name = "click", event = {}) => { for (const f of x.hears[name] || []) f({currentTarget: x, target: x, stopPropagation() {}, preventDefault() {}, ...event}); };
/** Open every box some elements hold, and the boxes inside those, so that what they say is there to read. */
export function unfold(some) {
  for (const x of all(some)) if (x.hears.beforetoggle && !x.childNodes.length) { press(x, "beforetoggle", {newState: "open"}); unfold(x.childNodes); }
  return some;
}
/** What the panels may ask the shell for, writing down what they did ask. */
export function acting(opens = () => true) {
  const asked = [], put = (name) => (...of) => { asked.push([name, ...of]); };
  return {asked, hasTrail: () => false, opens, ...Object.fromEntries(["pick", "trial", "step", "state", "back", "close", "product", "measure",
    "chain", "sort", "show", "open", "goto"].map((name) => [name, put(name)]))};
}
