// Plays a recorded day on the same page as a live one: story.js says what to show, and what Rookie says about it.
// The recording is in recordings/first-day. Nothing in it is invented, only the waits are shorter here.
import {$, all, app, button, close, el, icon, open, quiet as noToast, shut, toast, wait} from "./core.js";
import * as calls from "./calls.js";
import * as learn from "./learn.js";
import * as repair from "./repair.js";
import {Rookie} from "./rookie.js";
import {hold, hush, left, load, play, position, setSound, setSpeed, sign, sound, spoken, stopRinging} from "./sound.js";
import {CHAPTERS} from "./story.js";

const STOP = Symbol("another chapter was chosen");
let day, state, heard;                               // the recording, what the page would get if it asked, and who hears the events
let at = 0, clock = 0, talk = 0;                     // the next moment, the recorded time, and what speaking adds to it, in seconds
let run = 0, chapter = 0, elapsed = 0, paused = false, asleep = false;
let playing = Promise.resolve(), waiting = {}, asides = {}, counts = {};

const next = () => day.moments[at] || {};
const still = (mine) => { if (mine !== run) throw STOP; };

/* ---------- time ---------- */

// Waits a while, and calls `each` with how far it is, 0 to 1. The pause button stops it, another chapter ends it.
async function during(ms, each) {
  const mine = run;
  for (let passed = 0, last = performance.now(); passed < ms;) {
    await wait(Math.min(16, (ms - passed) / sound.speed));
    still(mine);
    const now = performance.now();
    if (!paused) passed += (now - last) * sound.speed;
    last = now;
    each?.(Math.min(1, passed / ms));
  }
}
export const sleep = (ms) => during(ms);

async function quiet() {                             // nobody is speaking any more, and the pause is over
  const mine = run;
  do { await spoken(); still(mine); if (paused) await wait(40); } while (paused || sound.line);
  still(mine);
}

// Lets the recorded time run to the next moment. A real wait of minutes takes three seconds here, and never cuts off a voice.
async function pass(until) {
  const from = clock, gap = until - from, tempo = CHAPTERS[chapter].tempo || 1;
  const short = gap < 0.7 ? 0 : tempo * (900 + 350 * Math.log(1 + gap));
  if (gap > 8 && calls.onTheLine()) calls.thinking(true, `${gap < 90 ? Math.round(gap) + " seconds" : Math.round(gap / 60) + " minutes"}, shortened`);
  if (gap > 0) await during(Math.max(short, 1000 * left()), (far) => { clock = from + gap * far; });
  await quiet();
  clock = Math.max(from, until);
}

/* ---------- the recording, in place of the program ---------- */

const link = {
  jobs: {},
  jobEnded() {},
  now: () => day.began + 1000 * (clock + talk),
  state: async () => structuredClone(state),
  listen(hears) { heard = hears; },
  // The page does something. If it is what was done that day, the recording goes on.
  post(path, body) {
    const {post, body: then} = next(), same = post === path && Object.entries(then).every(([key, value]) => JSON.stringify(body?.[key]) === JSON.stringify(value));
    if (!same) {
      const error = post === path ? "That is not what happened on this day, and this is a recording." : "This is a recording. To do it yourself, start your own Rookie:  python3 -m rookie train";
      toast(error);
      return Promise.resolve({error});
    }
    at += 1;
    const answer = new Promise((resolve) => { waiting[path] = resolve; });
    playing = go();
    playing.catch(() => {});
    return answer;
  },
};

// Plays moment after moment, until it is the page's turn again.
async function go() {
  const mine = run;
  while (at < day.moments.length && !next().post) {
    const moment = next();
    await pass(moment.t);
    at += 1;
    if (moment.state) Object.assign(state, structuredClone(moment.state));
    if (moment.answer) waiting[moment.answer]?.(moment.data);
    if (!moment.event) continue;
    await heard(structuredClone(moment.event));
    while (next().event?.kind === "english") await heard(day.moments[at++].event);      // belongs under the line that is heard now
    const newest = $("talk").lastElementChild;
    if (newest && !fits(newest.closest(".phone"))) bring(newest, "end");      // so the line before it can be seen too
    still(mine);
    const name = nameOf(moment.event);
    if (name === "call_end") talk = 0;
    if (name === "caller") { app.feel("listen"); await quiet(); app.feel("think"); }
    if (name === "rookie") { await quiet(); app.feel("listen"); }
    counts[name] = (counts[name] || 0) + 1;
    await asides[counts[name] === 1 ? name : `${name} ${counts[name]}`]?.();
    still(mine);
  }
}
const nameOf = ({kind, step, event}) => (kind === "trace" ? [event.kind, event.name].filter(Boolean).join(" ") : kind === "fix" ? step : kind);
export async function recorded() { await playing; await quiet(); }

/* ---------- what the story can do ---------- */

export const TRAINER = "Trainer", CALLER = "Caller";

// A line that was spoken for this recording. One that nobody needs to hear twice is only shown, for as long as it takes to read.
const line = (text, call) => {
  const voice = day.voices[text];
  return voice ? {...voice, url: `day/${voice.file}`, who: "rookie", call} : {seconds: Math.min(1.5, 0.4 + 0.02 * text.length), shape: "0", who: "rookie", call};
};
// Rookie tells the visitor something, and points at it.
export async function say(text, what = null) {
  lookAt(what);
  $("hint").textContent = text;
  app.feel("talk");
  play(line(text));
  await quiet();
  app.feel(null);
  await sleep(160);
}
export async function show(what, ms) { lookAt(what); await sleep(ms); lookAt(null); }
export function follow(what) { bring(document.querySelector(what)); }      // brings it into sight, without a light
export function offer(label, press) {
  Object.assign($("next"), {hidden: !label, textContent: label || "", onclick: press});
  if (!label) hand.classList.remove("on");           // the hand goes with its button, or it would cover the next line
}
// Rookie's first question has four parts. This waits for part n of what is being said.
export async function untilPart(n) {
  while (!sound.line?.marks) await sleep(30);
  while (sound.line && position() < sound.line.marks[n]) await sleep(30);
}

// The hand of the trainer or the caller presses something. A visitor who is quicker may press it too.
export async function press(what, who = TRAINER) {
  const before = at, node = document.querySelector(what);
  await reach(node, who);
  if (at !== before) return;
  hand.classList.toggle("down", seen(node));         // a small screen leaves some buttons out, and pressing still works
  sign("tick");
  await sleep(110);
  if (at === before) {
    const held = document.activeElement;
    lookAt(null);
    node.click();
    if (document.activeElement !== held) document.activeElement.blur();      // a box takes the keyboard when it is ticked
    held.focus({preventScroll: true});
  }
  await sleep(150);
  hand.classList.remove("down");
}
export async function type(what, text, who = TRAINER) {
  const field = document.querySelector(what);
  await reach(field, who);
  await during(Math.min(1300, 24 * text.length), (far) => { field.value = text.slice(0, Math.round(far * text.length)); });
}
// Plays a whole call: the caller says what was said that day, and the trainer answers when Rookie asks.
export async function call(notes = {}) {
  asides = notes;
  for (await recorded(); ; await recorded()) {
    const {post, body} = next();
    lookAt(null);
    if (post === "/say") { await type("#words", body.text, CALLER); await press("#type [aria-label=Send]", CALLER); }
    if (post === "/approval") await press("#allow");
    if (post === "/hangup") { await press("#hangup", CALLER); return recorded(); }
  }
}
export function notes(what) { asides = what; }

/* ---------- a light on what matters, and the hand ---------- */

const spot = el("i"), light = el("div", "light", spot), hand = el("div", "hand", icon("pointer"), el("b"));
let lit = null, box = null, hides = 0, sight = null;
light.ariaHidden = hand.ariaHidden = "true";

function lookAt(what) {
  lit = what ? document.querySelector(what) : null;
  if (lit) bring(lit);
}
function bring(node, place = "center") {
  if (node.closest("#stage")) return;                // Rookie never leaves the screen
  sight = [node, place];
  if (paused) return;                                // the page stands still, and Play goes there
  const phone = node.closest("[data-call=on] .phone"), [from, to] = free();
  if (phone && fits(phone) && !node.closest("#approval")) node = phone;                      // and a call is seen as a whole
  const {top, bottom, height} = node.getBoundingClientRect();
  if (top < from || bottom > to || node.closest("#talk, #timeline, #customers, .stay")) node.scrollIntoView({block: height > to - from ? "start" : place, behavior: "smooth"});
}
// Where the page is free, between what Rookie says and the bar. On all but the tiniest screens, a call fits in there.
function free() {
  const {scrollPaddingTop, scrollPaddingBottom} = getComputedStyle(document.documentElement);
  return [parseFloat(scrollPaddingTop) || 0, innerHeight - (parseFloat(scrollPaddingBottom) || 0)];
}
function fits(phone) { const [from, to] = free(); return phone.offsetHeight < to - from + 40; }
const seen = (node) => Boolean(node?.isConnected && node.getClientRects().length);

function draw() {
  requestAnimationFrame(draw);
  const on = seen(lit), over = on && Boolean(lit.closest(".overlay"));
  light.classList.toggle("on", on);
  if (!on) { box = null; return; }
  light.classList.toggle("over", over);
  const frame = light.getBoundingClientRect(), {left: x, top: y, width, height} = lit.getBoundingClientRect(), room = 9;
  const to = [x - frame.left - room, y - frame.top - room, width + 2 * room, height + 2 * room];
  box = box ? box.map((now, i) => now + 0.22 * (to[i] - now)) : to;
  spot.style.transform = `translate(${box[0]}px, ${box[1]}px)`;
  spot.style.width = box[2] + "px";
  spot.style.height = box[3] + "px";
}

let place = [innerWidth * 0.6, innerHeight * 0.8];
async function reach(node, who) {
  if (!lit?.contains(node)) lookAt(null);            // nobody works in the dark
  if (!seen(node)) return;
  bring(node);
  clearTimeout(hides);
  hand.dataset.who = who;
  hand.querySelector("b").textContent = who;
  hand.classList.add("on");
  const target = () => { const {left: x, top: y, width, height} = node.getBoundingClientRect(); return [x + Math.min(width * 0.55, width - 14), y + height * 0.6]; };
  const from = place, [x, y] = target(), way = Math.hypot(x - from[0], y - from[1]);
  await during(Math.min(700, 240 + 0.6 * way), (far) => {
    const eased = 1 - (1 - far) ** 3;
    place = target().map((to, i) => from[i] + (to - from[i]) * eased);
    hand.style.transform = `translate(${place[0]}px, ${place[1]}px)`;
    hand.classList.toggle("flip", place[0] > innerWidth - 110);      // the name stays on the screen
  });
  hides = setTimeout(() => hand.classList.remove("on"), 1600);
}

/* ---------- the bar ---------- */

const toggle = button("", "round blue", () => (document.body.dataset.tour === "over" ? start(0) : pause(!paused)));
const speed = button("1×", "speed", () => { setSpeed({1: 1.5, 1.5: 2, 2: 1}[sound.speed] || 1); showBar(); });
const loud = button("", "round", () => { setSound(!sound.on); showBar(); });
const parts = CHAPTERS.map(({title}, i) => {
  const part = button(el("span", "", title), "", () => start(i));
  part.prepend(el("i"));
  part.title = `${i + 1}. ${title}`;
  part.setAttribute("aria-label", part.title);       // a small screen has no room for the words
  return part;
});
const where = el("p", "where-now"), bar = el("section", "bar-of-tour", toggle, el("div", "parts", ...parts), where, speed, loud);
bar.setAttribute("aria-label", "The recorded day");

function showBar() {
  const over = document.body.dataset.tour === "over";
  toggle.replaceChildren(icon(over ? "again" : paused ? "play" : "pause"));
  toggle.classList.toggle("solid", !over);
  toggle.setAttribute("aria-label", over ? "Watch again" : paused ? "Play" : "Pause");
  loud.replaceChildren(icon(sound.on ? "loud" : "quiet"));
  loud.setAttribute("aria-label", "Sound");
  loud.setAttribute("aria-pressed", sound.on);
  speed.textContent = `${sound.speed}×`;
  speed.setAttribute("aria-label", `Speed ${sound.speed}×`);
  parts.forEach((part, i) => part.setAttribute("aria-current", i === chapter && !over ? "step" : "false"));
  where.textContent = over ? "The end" : `${chapter + 1} of ${CHAPTERS.length}. ${CHAPTERS[chapter].title}`;
}
function progress() {
  const over = document.body.dataset.tour === "over";
  parts.forEach((part, i) => part.style.setProperty("--done", over || i < chapter ? 1 : i > chapter ? 0 : Math.min(0.97, elapsed / CHAPTERS[i].seconds)));
}
let ticked = performance.now();
setInterval(() => {
  const now = performance.now(), passed = (now - ticked) / 1000 * sound.speed;
  ticked = now;
  if (document.body.dataset.tour !== "playing") return;
  elapsed += passed;
  if (sound.line?.call && calls.onTheLine()) talk += passed;      // the call was typed: speaking comes on top
  progress();
}, 100);

export function pause(on) {
  if (!["playing", "paused"].includes(document.body.dataset.tour)) return;
  paused = on;
  hold(on);
  document.body.dataset.tour = on ? "paused" : "playing";
  if (!on && document.querySelector(".view.active")?.id !== CHAPTERS[chapter].view) app.show(CHAPTERS[chapter].view);
  if (on) {                                          // stops a scroll that is on its way
    const at = scrollY;
    scrollTo(0, at ? at - 1 : 1);                    // Firefox only stops for a real move, so it is one pixel and back
    scrollTo(0, at);
  } else if (sight) bring(...sight);                 // whoever has looked around is back where they were
  showBar();
}

/* ---------- from chapter to chapter ---------- */

// Where a chapter starts in the recording: ["/call", 1] is the second time somebody called.
const startOf = ({starts: [path, n]}) => (path ? day.moments.map((m, i) => [m, i]).filter(([m]) => m.post === path)[n][1] : day.moments.length);

// Puts the page where it was when chapter n began: everything before it happens at once, without a sound.
async function jump(n) {
  const end = startOf(CHAPTERS[n]), quietly = {
    findings: ({findings, score, chosen}) => learn.showFindings(findings, score, chosen, false),
    answered: ({answer}) => learn.showAnswers([answer]),
    trace: ({event}) => calls.onTrace(event),
    english: ({line, text}) => calls.subtitle(line, text),
    fix: (event) => repair.onFix(event),
  };
  hush();
  noToast();
  stopRinging();
  for (const over of all(".overlay")) close(over.id);
  asides = {}; counts = {}; waiting = {}; talk = clock = at = 0;
  lookAt(null);
  sight = null;
  offer(null);
  Object.assign(app, {called: false, approved: false, proved: false, callAgain: false, failed: false, repairing: false, state: {}});
  state = structuredClone(day.start);
  learn.reading(false);
  learn.between(false);
  repair.clear();
  repair.forget();
  sound.skipping = true;
  await app.refresh();
  while (at < end) {
    const {t, state: news, event} = day.moments[at++];
    clock = t;
    if (event) quietly[event.kind]?.(structuredClone(event));
    if (event?.event?.kind === "call_end") app.called = true;
    if (event?.step === "approved") app.approved = true;
    if (!news) continue;
    Object.assign(state, structuredClone(news));
    app.state = structuredClone(state);
    repair.showMistake(state.mistake);
    repair.showWaiting(state.waiting);
  }
  await app.refresh();
  $("review").hidden = true;
  sound.skipping = false;
}

async function start(n) {
  const mine = ++run;
  Object.assign(document.body.dataset, {tour: "playing"});
  paused = sound.held = false;
  chapter = n;
  elapsed = 0;
  try {
    await jump(n);
    still(mine);
    for (; chapter < CHAPTERS.length; chapter++) {
      elapsed = 0;
      showBar();
      history.replaceState(null, "", `#${chapter + 1}`);
      app.show(CHAPTERS[chapter].view);
      asides = {};
      counts = {};
      await CHAPTERS[chapter].play();
      window.rookie.took = {...window.rookie.took, [chapter + 1]: Math.round(elapsed)};      // to set the length of a chapter
      lookAt(null);
    }
    chapter -= 1;
    finish();
  } catch (error) { if (error !== STOP) throw error; }
}

/* ---------- the beginning and the end ---------- */

function begin(on) {
  setSound(on);
  const reveal = () => { document.body.dataset.tour = "playing"; $("cover").hidden = true; shut(false); };
  const first = Math.min(CHAPTERS.length, Math.max(1, parseInt(location.hash.slice(1), 10) || 1)) - 1;
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) { reveal(); start(first); return; }
  document.startViewTransition(reveal).finished.then(() => start(first), () => start(first));
}
function finish() {
  document.body.dataset.tour = "over";
  app.proved = true;
  app.feel(null);
  $("hint").textContent = "Look around. Everything is as it was at the end of that day.";
  showBar();
  progress();
  history.replaceState(null, "", location.pathname);
  open("ending", $("look-around"));
}

function ending() {
  const [user, github] = location.hostname.split("."), home = document.documentElement.dataset.live;
  const code = github === "github" ? `https://github.com/${user}/${location.pathname.split("/")[1]}` : "";
  const around = button("Look around", "blue", () => close("ending")), again = button("Watch it again", "", () => start(0));
  const link = (href, words) => { const a = el("a", "press yellow", words); a.href = href; return a; };
  around.id = "look-around";
  const face = el("div", "face"), card = el("div", "dialog goodbye", face, el("h2", "", "That was my first day"),
    el("p", "", "The words, the mistake, the three attempts to repair it and the numbers are all from that one day. Now look around, or call me yourself."),
    el("div", "row", home ? link("./", "Call Rookie yourself") : code ? link(code, "See how it is built") : null, around, again),
    home ? null : el("div", "how", el("p", "small quiet", "Your own Rookie, on your own computer:"), el("pre", "", `${code ? `git clone ${code}\ncd ${code.split("/").pop()}\n` : ""}python3 -m rookie train`)));
  const over = el("div", "overlay", card);
  Object.assign(over, {id: "ending", hidden: true});
  over.setAttribute("role", "dialog");
  over.setAttribute("aria-label", "The end of the first day");
  new Rookie(face, true);
  return over;
}

// Without its recording there is nothing to play. Then the first screen says so, and waits.
function missing() {
  document.querySelector("#cover .lead").textContent = "The recording of my first day did not load. Are you still connected?";
  $("begin").textContent = "Try again";
  $("begin").onclick = () => location.reload();
  $("begin").disabled = false;
  $("begin-quietly").hidden = true;
  return new Promise(() => {});
}
export async function openTour() {
  document.body.dataset.tour = "cover";
  shut(true);
  new Rookie($("cover-figure"));
  document.body.append(ending(), light, hand, bar);
  try { day = await (await fetch("day/day.json")).json(); } catch { return missing(); }
  state = structuredClone(day.start);
  app.touring = true;
  app.pace = (ms) => (sound.skipping ? 0 : 0.35 * ms / sound.speed);
  app.speak = (text) => play(line(text, true));
  $("status").textContent = "A recorded day, 22 December 2026";
  for (const tab of all("nav button")) tab.addEventListener("click", () => pause(true));
  $("knows").addEventListener("click", (e) => { if (e.isTrusted) pause(true); }, true);      // before it opens
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.matches("input, select, textarea, button, summary, a")) return;
    if (e.key === " ") { e.preventDefault(); toggle.click(); }
    if (e.key === "ArrowRight" && chapter < CHAPTERS.length - 1) start(chapter + 1);
    if (e.key === "ArrowLeft") start(Math.max(0, chapter - (elapsed < 4 ? 1 : 0)));
  });
  bar.addEventListener("click", (e) => { if (e.detail) e.target.closest("button")?.blur(); });      // so the space bar pauses again
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { asleep = document.body.dataset.tour === "playing"; if (asleep) pause(true); } else if (asleep) pause(false);
  });
  $("begin").prepend(icon("play"));
  $("begin").onclick = () => begin(true);
  $("begin-quietly").onclick = () => begin(false);
  app.ready = () => { $("begin").disabled = $("begin-quietly").disabled = false; };
  showBar();
  draw();
  (async () => { for (const {file} of Object.values(day.voices)) await load(`day/${file}`).catch(() => {}); })();
  return link;
}
