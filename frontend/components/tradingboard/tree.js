// What a board is, with no page behind it: a tree whose leaves are panels and whose branches
// are rows ('r') and columns ('c') with each child's share of the space. A panel is
// {p: its kind, c: the company it stays on (null follows the top bar), o: its settings, id}.

let last = 0;
export const panel = (p, c = null, o = {}) => ({p, c, o, id: ++last});
export const row = (w, ...k) => ({t: "r", w, k});
export const col = (w, ...k) => ({t: "c", w, k});

export const leaves = (n, out = []) => {
  if (!n) return out;
  if (n.p) out.push(n);
  else n.k.forEach((k) => leaves(k, out));
  return out;
};

/** The same board with fresh panels, so a saved one can be changed without changing the copy kept. */
export const fresh = (n) => (n.p ? panel(n.p, n.c || null, {...n.o}) : {t: n.t, w: [...n.w], k: n.k.map(fresh)});

/** What is kept of a board: no ids, which mean nothing the next time it is opened. */
export const bare = (n) => (n.p ? {p: n.p, c: n.c || null, o: {...n.o}} : {t: n.t, w: n.w.map((w) => +w.toFixed(2)), k: n.k.map(bare)});

/** Kinds, companies and shares: what two boards must agree on to be the same arrangement. */
export const shape = (n) => (n.p ? n.p + (n.c ? "@" + n.c : "") : `${n.t}[${n.w.map((w) => w.toFixed(1))}](${n.k.map(shape)})`);

/** No branch with fewer than two children, and no row straight inside a row. */
export function tidy(n) {
  if (!n || n.p) return n;
  const k = [], w = [];
  n.k.forEach((child, i) => {
    const c = tidy(child);
    if (!c) return;
    if (c.t !== n.t) { k.push(c); w.push(n.w[i]); return; }
    const all = c.w.reduce((a, b) => a + b, 0);
    c.k.forEach((g, j) => { k.push(g); w.push((n.w[i] * c.w[j]) / all); });
  });
  return k.length > 1 ? {t: n.t, k, w} : k[0] || null;
}

const without = (n, id) => (n.p ? (n.id === id ? null : n) : {...n, k: n.k.map((k) => without(k, id))});
export const remove = (n, id) => tidy(without(n, id));

const beside = (n, id, one, side) => {
  if (!n.p) return {...n, k: n.k.map((k) => beside(k, id, one, side))};
  if (n.id !== id) return n;
  const first = side === "l" || side === "t";
  return {t: side === "l" || side === "r" ? "r" : "c", k: first ? [one, n] : [n, one], w: [50, 50]};
};
/** `one` put on a side ('l', 'r', 't', 'b') of the panel `id`, which gives up half its space. */
export const put = (n, id, one, side) => tidy(beside(n, id, one, side));

/** `id` lifted out and put down on a side of `on`. */
export function move(n, id, on, side) {
  const one = leaves(n).find((x) => x.id === id);
  return !one || id === on ? n : put(remove(n, id), on, one, side);
}

/** Two panels trade places; the board's shape stands. */
export function swap(a, b) {
  for (const k of ["p", "c", "o", "id"]) [a[k], b[k]] = [b[k], a[k]];
}

/** The settings of the panels a new arrangement shares with the old one. */
export function carry(from, to) {
  const held = new Map(leaves(from).map((n) => [n.p + "@" + (n.c || ""), n.o]));
  leaves(to).forEach((n) => { Object.assign(n.o, held.get(n.p + "@" + (n.c || ""))); });
  return to;
}
