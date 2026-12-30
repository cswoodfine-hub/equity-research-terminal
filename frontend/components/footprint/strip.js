/**
 * strip.js: what changed in the last year and what is due, on one line of time. The past year
 * has more room than the years ahead, because that is where the dates are exact, and the ticks
 * show where the scale changes.
 */
import * as core from "./core.js";
import {h} from "./dom.js";
import {decided} from "./digest.js";

const DAY = 864e5,
  NOW_AT = 0.5;
const stamp = (iso, end) => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, end && !m ? 11 : (m || 7) - 1, d || (m ? 15 : 1));
};
const TONE = {
  inspection: "down",
  warning_letter: "down",
  rejection: "down",
  decision: "fda",
  project: "up",
  change: "text",
};
let pen = null;
/** How wide a line of words is, in the page's own type. */
function wide(text, font) {
  pen = pen || document.createElement("canvas").getContext("2d");
  pen.font = font;
  return pen.measureText(text).width;
}
/** The least width at which a date and the words after it take two lines. */
function folded(date, text, words, figures) {
  const each = text.split(" "),
    lead = wide(date, figures) + wide("  ", words),
    part = (a, b) => wide(each.slice(a, b).join(" "), words);
  return Math.min(...each.map((_, i) => Math.max(lead + part(0, i), part(i)))) + 8;
}
const tidy = (title) =>
  title
    .replace(/ due$/, "")
    .replace(
      /^FDA inspection of (.+?): official action indicated$/,
      (m, who) => `${who.split(", ").pop()}: serious FDA findings`,
    )
    .replace(/^FDA inspection of (.+?): (.+)$/, (m, who, what) => `${who.split(", ").pop()}: ${what}`);

/** A date in a few characters: the source's own words where they are short, and the day or year on file where not. */
const dated = (x) => {
  const own = core.brief((x.when || "").split(/[,.;(]/)[0]).trim();
  return own && own.length <= 14
    ? own
    : /^\d{4}-\d{2}-\d{2}$/.test(x.date) && !own
      ? core.dateText(x.date)
      : x.date.slice(0, 4);
};
export function moments(page) {
  const from = stamp(page.as_of) - 372 * DAY;
  const past = page.changed
    .map((c) => ({
      when: stamp(c.date),
      text: tidy(c.title),
      date: core.dateText(c.date),
      kind: c.kind,
      at: c.site,
      tone: TONE[c.kind] || "text",
    }))
    .filter((x) => x.when >= from);
  const next = page.due
    .map((x) => ({
      when: stamp(x.date),
      text: x.kind === "decision" ? decided(x.title) : tidy(x.title),
      date: `${dated(x)}${x.kind === "decision" ? ", FDA decision" : ""}`,
      kind: x.kind,
      at: (x.sites || [])[0],
      tone: TONE[x.kind] || "up",
      ahead: true,
    }))
    .filter((x) => x.when >= stamp(page.as_of));
  return {past, next};
}

/** The same dates as a list, for a screen too narrow for a line of them: what is due first, then what changed. */
function list(host, past, next, act) {
  const row = (x) =>
    h(
      x.at ? "button" : "div",
      {
        class: "tl-row",
        type: x.at ? "button" : null,
        "data-tone": x.tone,
        onclick: x.at ? () => act.pick({kind: "site", id: x.at}, true) : null,
      },
      h("b", null, x.date.replace(", FDA decision", "")),
      h("i", {class: x.ahead ? "is-ahead" : null}),
      h("span", null, x.text),
    );
  const group = (name, rows, most, rest) =>
    rows.length > 0 && [
      h("p", {class: "tl-group"}, name),
      rows.slice(0, most).map(row),
      rows.length > most && h("p", {class: "tl-rest"}, `${rows.length - most} more ${rest}`),
    ];
  const ahead = [...next].sort((a, b) => a.when - b.when),
    back = [...past].sort((a, b) => b.when - a.when);
  host.append(
    ...[group("Due", ahead, 5, "later"), group("Changed in the last year", back, 5, "earlier")].flat(2).filter(Boolean),
  );
}

export function renderStrip(host, page, act) {
  const {past, next} = moments(page),
    now = stamp(page.as_of),
    start = now - 372 * DAY;
  const last = Math.max(now + 400 * DAY, ...next.map((x) => x.when)) + 120 * DAY,
    W = host.clientWidth || 1200,
    H = host.clientHeight || 60;
  const x = (t) =>
    (t <= now ? (NOW_AT * (t - start)) / (now - start) : NOW_AT + ((1 - NOW_AT) * (t - now)) / (last - now)) * W;
  host.textContent = "";
  host.classList.toggle("is-rows", W < 620);
  if (!past.length && !next.length) {
    host.append(h("p", {class: "tl-rest"}, "Nothing dated is on file for the last year or ahead."));
    return {left: 0, n: 0};
  }
  if (W < 620) {
    list(host, past, next, act);
    return {left: 0, n: past.length + next.length};
  }
  const mid = H / 2,
    line = h("div", {class: "tl-line", style: `top:${mid}px`});
  host.append(line, h("div", {class: "tl-now", style: `left:${x(now)}px`}, h("span", null, "Today")));
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize),
    words = `400 ${0.94 * rem}px Archivo, sans-serif`,
    figures = `500 ${0.86 * rem}px "IBM Plex Mono", monospace`;
  const every = [...past, ...next].map((e) => x(e.when)),
    nearDot = (a, b) => every.some((at) => at > a - 8 && at < b + 8) || (a < x(now) + 6 && b > x(now) - 6);
  const [y0] = page.as_of.split("-").map(Number),
    ticks = [];
  for (let m = 0; m < 12; m += 3) {
    const t = Date.UTC(y0, m, 1);
    if (t > start && t < now - 20 * DAY) ticks.push([t, `${["Jan", "Apr", "Jul", "Oct"][m / 3]}${m ? "" : ` ${y0}`}`]);
  }
  for (let y = y0 + 1; Date.UTC(y, 0, 1) < last; y += 1) ticks.push([Date.UTC(y, 0, 1), String(y)]);
  for (const [t, text] of ticks) {
    const at = x(t),
      room = wide(text, figures) + 10;
    host.append(
      h(
        "span",
        {class: "tl-tick", style: `left:${at}px;top:${mid}px`},
        !nearDot(at + 2, at + 2 + room) && h("em", null, text),
      ),
    );
  }
  if (!nearDot(x(now) + 8, x(now) + 46))
    host.append(h("span", {class: "tl-today", style: `left:${x(now) + 6}px;top:${mid}px`}, "Today"));

  // Labels take turns above and below the line, and one that finds no room says so at the end.
  const taken = {up: [], down: []},
    free = (side, a, b) => taken[side].every(([c, e]) => b < c - 8 || a > e + 8);
  const nowBox = [x(now) - 4, x(now) + 4];
  taken.up.push(nowBox);
  taken.down.push(nowBox);
  let left = 0;
  const all = [...past, ...next].sort(
    (a, b) =>
      (b.tone === "down") - (a.tone === "down") || (b.kind === "decision") - (a.kind === "decision") || a.when - b.when,
  );
  let turn = 0;
  for (const e of all) {
    const at = x(e.when),
      dot = h("i", {
        class: e.ahead ? "tl-dot is-ahead" : "tl-dot",
        "data-tone": e.tone,
        style: `left:${at}px;top:${mid}px`,
      });
    // The date over the words, or the words run on from the date where that is too wide for its place.
    const over = Math.max(wide(e.text, words), wide(e.date, figures)) + 6,
      ways = [
        [over, ""],
        [folded(e.date, e.text, words, figures), " is-run"],
      ],
      sides = turn % 2 ? ["down", "up"] : ["up", "down"],
      // Days from today the dot is all but on today's line, so the words stand just clear of it.
      first = e.ahead ? Math.max(at - 4, nowBox[1] + 9) : at - 4,
      last = e.ahead ? at + 4 : Math.min(at + 4, nowBox[0] - 9);
    let put = null;
    for (const [w, run] of ways)
      for (const side of sides)
        for (const to of ["start", "end"]) {
          const a = to === "start" ? first : last - w,
            b = a + w;
          if (!put && w <= 420 && a >= 0 && b <= W && free(side, a, b)) put = {side, to, a, b, run};
        }
    const go = e.at ? () => act.pick({kind: "site", id: e.at}, true) : null,
      title = `${e.date}: ${e.text}`;
    if (put) {
      taken[put.side].push([put.a, put.b]);
      turn += 1;
      host.append(
        h(
          go ? "button" : "div",
          {
            class: `tl-label is-${put.side} is-${put.to}${put.run}`,
            type: go ? "button" : null,
            title,
            onclick: go,
            "data-tone": e.tone,
            style: `left:${put.a}px;width:${put.b - put.a}px;${put.side === "up" ? `bottom:${H - mid + 9}px` : `top:${mid + 9}px`}`,
          },
          h("b", null, e.date),
          h("span", null, e.text),
        ),
      );
    } else {
      left += 1;
      dot.title = title;
    }
    if (go) {
      dot.classList.add("is-live");
      dot.addEventListener("click", go);
    }
    host.append(dot);
  }
  if (!next.length)
    host.append(h("p", {class: "tl-none is-over", style: `left:${x(now) + 10}px`}, "Nothing dated ahead is on file."));
  if (!past.length)
    host.append(h("p", {class: "tl-none is-over", style: "left:0"}, "No change on file in the last year."));
  return {left, n: all.length};
}
