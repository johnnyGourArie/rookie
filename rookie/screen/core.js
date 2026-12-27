// The small tools every part of the page uses.
export const $ = (id) => document.getElementById(id);
export const all = (selector) => [...document.querySelectorAll(selector)];

// What the page knows. `state` is the server's, and `link` is how to reach it: see link.js and tour.js.
export const app = {state: {}, link: null, show: () => {}, refresh: async () => {}};

// Everything shown goes in as text, so nothing a model says can become markup.
export function el(tag, cls, ...inside) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...inside.filter((part) => part !== null && part !== undefined && part !== false));
  return node;
}

// Between a rule and its source: a wide space, which is gone when the source starts a new line.
export const GAP = "\u2002";

export function button(label, cls, press) {
  const node = el("button", cls, label);
  node.type = "button";
  node.onclick = press;
  return node;
}

// One set of icons, drawn on a 24 by 24 grid.
const ICONS = {
  phone: "M6.5 3.5 9 3l2 4.8-2 1.7a12 12 0 0 0 5.5 5.5l1.7-2 4.8 2-.5 2.5c-.3 1.6-1.6 2.7-3.2 2.5C10 19 5 14 4 6.7 3.8 5.1 4.9 3.8 6.5 3.5Z",
  mic: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  stop: "M7 7h10v10H7z",
  send: "M12 19V5M6 11l6-6 6 6",
  check: "m5 12.5 4.5 4.5L19 7.5",
  cross: "M6.5 6.5l11 11M17.5 6.5l-11 11",
  lock: "M7 11V8a5 5 0 0 1 10 0v3M5.5 11h13v9h-13z",
  book: "M4 5.5c3-1.3 5.5-1 8 .8 2.5-1.8 5-2.1 8-.8v13c-3-1.3-5.5-1-8 .8-2.5-1.8-5-2.1-8-.8zM12 6.3v13",
  hand: "M7 12V6.5a1.5 1.5 0 0 1 3 0V11m0-.5V4.5a1.5 1.5 0 0 1 3 0V11m0-.5v-5a1.5 1.5 0 0 1 3 0V12m0-2.5a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-1c-2.5 0-4-1-5.5-3.5L4.2 13.5a1.5 1.5 0 0 1 2.6-1.5L8 14",
  pencil: "m4 20 1-4.5L16 4.5 19.5 8 8.5 19zM14 6.5 17.5 10",
  person: "M12 11.5a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
  loud: "M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11",
  quiet: "M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4",
  moon: "M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z",
  play: "M8 5.5v13l10.5-6.5z",
  pause: "M8.5 6v12M15.5 6v12",
  again: "M5 12a7 7 0 1 1 2.2 5.1M5 18v-4.5h4.5",
  arrow: "M5 12h13M12.5 6.5 18 12l-5.5 5.5",
  clock: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17ZM12 7.5V12l3 2",
  branch: "M7 8.5v7M7 8.5a2.2 2.2 0 1 0 0-4.5 2.2 2.2 0 0 0 0 4.5ZM7 20a2.2 2.2 0 1 0 0-4.5A2.2 2.2 0 0 0 7 20ZM17 8.5A2.2 2.2 0 1 0 17 4a2.2 2.2 0 0 0 0 4.5ZM17 8.5c0 4-10 2-10 7",
  note: "M6 3.5h8.5L19 8v12.5H6zM14 3.5V8.5h5M9 13h6M9 16.5h6",
  pointer: "M4 3l15.5 8.2-6.9 1.9-3.6 6.4z",
};
export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

// Puts the keyboard where it is needed next. While the tour plays, the page presses its own buttons, so it stays where it is.
export const focus = (node) => { if (document.body.dataset.tour !== "playing") node?.focus({preventScroll: true}); };

// Scrolls to something new. On a phone, what Rookie says stands above it and changes in the same moment, which moves everything
// below. So this waits until that is done. In the tour, where Rookie's words keep their height, the tour itself scrolls next.
export function reveal(node) {
  const go = () => node.scrollIntoView({block: "nearest", behavior: "smooth"});
  if (app.touring) go(); else setTimeout(go);
}

// A question has to be read before it is answered. So the keyboard lands on its words and not on a button, which somebody
// who is still typing would press. And like a browser's own questions, it takes no answer in the first half second.
export function ask(words, ...answers) {
  for (const one of answers) one.inert = true;
  setTimeout(() => { for (const one of answers) one.inert = false; }, 500);
  if (words) focus(words);
}

// Something that lies over the page. The page behind it can't be reached until it closes, by hand or by keyboard.
export const shut = (on) => { for (const behind of all(".skip, .top, .shell")) behind.inert = on; };
let cameFrom = null;
export function open(id, first) {
  if ($(id).hidden) cameFrom = document.activeElement;
  $(id).hidden = false;
  shut(true);
  focus(first || $(id).querySelector("button"));
}
export function close(id) {
  if ($(id).hidden) return;
  $(id).hidden = true;
  if (document.querySelector(".overlay:not([hidden])")) return;
  shut(false);
  focus(cameFrom);
}

export const minutes = (ms) => {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

export const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

// A message at the top. It stays long enough to be read. With a command to type (after two spaces) it stays until it is closed.
export function toast(text) {
  const [words, command] = text.split("  "), shut = button(icon("cross"), "round", quiet);
  shut.setAttribute("aria-label", "Close");
  $("toast").replaceChildren(el("div", "", words.trim(), command && el("code", "", command)), shut);
  $("toast").hidden = false;
  clearTimeout(toast.timer);
  if (!command) toast.timer = setTimeout(quiet, Math.max(8000, 90 * text.length));
}
export function quiet() { $("toast").hidden = true; }

export function remember(name, value) { try { localStorage.setItem(name, value); } catch { /* a private window */ } }
export function remembered(name) { try { return localStorage.getItem(name); } catch { return null; } }
