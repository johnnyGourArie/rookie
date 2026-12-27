// Puts the page together: what the server says goes to the right view, and Rookie says what to do next.
import {$, all, app, close, el, focus, icon, open, quiet, remember, toast, wait} from "./core.js";
import * as calls from "./calls.js";
import * as learn from "./learn.js";
import * as repair from "./repair.js";
import {Live} from "./link.js";
import {showScores} from "./proof.js";
import {Rookie} from "./rookie.js";
import {browserVoice, Ears, hush, play, ring, setSound, setSpeed, sign, sound, spoken, stopRinging, toggleMic, unlock} from "./sound.js";
import {plural} from "./words.js";

const figure = new Rookie($("figure"));
new Rookie($("ring-face"), true);
new Rookie($("ask-face"), true);
new Rookie($("lacks-face"), true);
const S = () => app.state;
let mood = null;                                     // set by what is happening, else by what comes next

/* ---------- where we are ---------- */

app.show = (tab) => {
  for (const view of all(".view")) view.classList.toggle("active", view.id === tab);
  for (const b of all("nav button")) b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false");
  $("main").scrollTop = 0;
  window.scrollTo(0, 0);
};
const showing = () => document.querySelector(".view.active")?.id;

// What Rookie says to its trainer: what it is doing, or else the next useful thing, with a button for it.
function nextStep() {
  const left = S().chosen.length - S().answers.length;
  if (S().lacks) return ["calm", "I have nothing to think with yet. There are three ways to go on.", "Show me", () => open("lacks")];
  if (calls.onTheLine()) return [mood || "listen", {ask: "I may not do this alone yet. Can I?", think: "One moment. I'm looking it up."}[mood] || "I'm on a call. You play the customer: ask me about your bill."];
  if (learn.isReading()) return ["read", "I'm reading. The handbook first, then all sixty calls."];
  if (app.repairing) return ["think", "I'm changing my rules. Every change has to pass the tests."];
  if (calls.toReview()) return ["worry", "How did I do? If I got something wrong, tell me. That's how I learn."];
  if (S().waiting) return ["ask", "I wrote a repair, and it passed the tests. Read it before you say yes.", "Read the repair", () => { app.show("repair"); repair.read(); }];
  if (S().mistake && app.failed) return ["sad", "I found no safe repair, so nothing changed. Should I try again?", "Try again", runRepair];
  if (S().mistake) return ["sad", "I got one wrong. Let me repair my own rules. You decide if the change stays.", "Repair it", runRepair];
  if (app.callAgain) return ["proud", "Thank you. Now call me again with the same question.", "Call me again", () => { app.show("call"); calls.choose(); coach(); }];
  if (!S().findings.length) return ["calm", "It's my first day. Give me the handbook and the recorded calls, and I'll work out how the job is done.", "Study the calls", runStudy];
  if (left > 0) return ["ask", `I found ${plural(S().findings.length, "habit")} in the calls. I have ${plural(left, "question")} before I pick up the phone.`, "Answer my questions", ring];
  return ["happy", "I'm ready. Call me, and try to break me. If I get one wrong, tell me.", showing() === "call" ? "" : "Take a call", () => { app.show("call"); coach(); }];
}
function coach() {
  if (!S().model) return;                            // nothing is known yet
  const [face, words, label, press] = nextStep(), busy = calls.onTheLine() || Boolean(S().busy);
  $("stage").dataset.mood = figure.mood = mood || face;
  const done = {study: S().findings.length && S().answers.length >= S().chosen.length, call: app.called, repair: app.approved, proof: app.proved};
  for (const b of all("nav button")) b.classList.toggle("done", Boolean(done[b.dataset.tab]));
  if (app.touring) return;                           // there, the tour does the talking
  $("status").textContent = calls.onTheLine() ? "On the phone" : S().private ? "In training, on your own copy" : "In training";
  $("hint").textContent = words;
  $("next").hidden = busy || !label;
  $("next").textContent = label || "";
  $("next").onclick = press;
  $("watch").hidden = busy || S().findings.length > 0;
}
function feel(name) { mood = name; coach(); }
app.feel = feel;

/* ---------- what the buttons do ---------- */

async function runStudy() {
  app.show("study");
  $("run-study").disabled = true;
  await app.link.post("/study");
  await app.refresh();
}
app.study = runStudy;
async function runRepair() {
  app.show("repair");
  repair.clear(false);
  app.repairing = true;
  app.failed = false;
  $("run-fix").hidden = true;
  coach();
  await app.link.post("/fix", {pr: $("open-pr").checked});
  app.repairing = false;
  await app.refresh();
}
app.hangUp = async () => {
  hush();
  calls.leave(true);
  if ((await app.link.post("/hangup")).error) calls.leave(false);
};
// The trainer is done with the last call. Otherwise a page that is opened later would ask about it again.
function reviewed() {
  if (!app.touring) app.link.post("/reviewed");
  feel(null);
}
app.newCall = () => { calls.choose(); reviewed(); };
// Something was said into the microphone, and is being written down and answered.
app.hearing = (on) => {
  if (!$("interview").hidden) { learn.between(on); return; }
  calls.hold(on);
  calls.thinking(on, "", "caller");
};

$("run-study").onclick = runStudy;
$("commit").onclick = () => app.link.post("/commit").then(app.refresh);
let picked = false;                                  // somebody was quicker than the page, which then stays where they are
for (const b of all("nav button")) b.onclick = () => { picked = true; app.show(b.dataset.tab); coach(); };

$("chooser").onsubmit = (e) => {
  e.preventDefault();
  app.link.post("/call", {phone: document.querySelector("[name=customer]:checked").value, language: calls.chosenLanguage()});
};
$("type").onsubmit = (e) => {
  e.preventDefault();
  if (calls.say($("words").value)) $("words").value = "";
};
$("mic").onclick = () => { if (sound.recorder || calls.maySpeak()) toggleMic($("mic"), false, calls.chosenLanguage()); };
$("right").onclick = () => { $("review").hidden = true; reviewed(); };
$("wrong").onclick = calls.openMistakeForm;
$("never-mind").onclick = () => { $("mistake-form").hidden = true; $("review-ask").hidden = false; };
// Enter sends what the trainer wrote. For a new line there is Shift and Enter.
for (const id of ["note", "why-not"]) $(id).addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
  e.preventDefault();
  $(id).form.requestSubmit();
});
$("mistake-form").onsubmit = async (e) => {
  e.preventDefault();
  if (!await calls.report()) return;
  repair.clear();
  app.approved = false;
  await app.refresh();
  app.show("repair");
  feel(null);
};

$("pick-up").onclick = async () => {
  stopRinging();
  sign("connect");
  learn.pickUp();
  if ((await app.link.post("/ring")).error) close("interview");
};
$("not-now").onclick = stopRinging;
async function answer(choice, text = "") {
  hush();
  learn.between(true);
  await app.link.post("/answer", {choice, text});
  learn.between(false);
}
for (const b of all("#interview [data-choice]")) b.onclick = () => answer(b.dataset.choice);
$("q-mic").onclick = () => toggleMic($("q-mic"), true, calls.chosenLanguage());
$("q-form").onsubmit = (e) => {
  e.preventDefault();
  const text = $("q-words").value.trim();
  if (text) answer("own", text);
};
$("q-close").onclick = () => { hush(); sign("hangup"); close("interview"); coach(); };

$("run-fix").onclick = runRepair;
$("approve").onclick = () => { $("approve").disabled = $("reject").disabled = true; app.link.post("/approve").then(app.refresh); };
$("answer-fix").onsubmit = async (e) => {
  e.preventDefault();
  $("approve").disabled = $("reject").disabled = true;
  await app.link.post("/reject", {why: $("why-not").value});
  $("why-not").value = "";
  await app.refresh();
};
let approvalId = null;
for (const [id, allow] of [["allow", true], ["deny", false]])
  $(id).onclick = () => { calls.trainerAnswered(); app.link.post("/approval", {id: approvalId, allow}); };

$("sound").onclick = () => setSound(!sound.on);
const showTheme = () => $("theme").replaceChildren(icon(document.documentElement.dataset.theme === "dark" ? "sun" : "moon"));
$("theme").onclick = () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  remember("theme", theme);
  showTheme();
};
// Escape closes what lies over the page. Alt and M start and stop the microphone, Alt and R make Rookie call with its questions.
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    quiet();
    document.querySelector(".overlay:not([hidden]) :is(#not-now, #q-close, #knowledge-close, #lacks-close, #look-around)")?.click();
  }
  if (app.touring || e.repeat || !e.altKey || e.ctrlKey || e.metaKey) return;
  // With Alt, or on a Hebrew keyboard, these keys type something else, so look at the key itself too.
  const pressed = (letter) => e.code === "Key" + letter || e.key.toUpperCase() === letter;
  const mic = $($("interview").hidden ? "mic" : "q-mic"), open = S().chosen?.length > S().answers?.length;
  if (pressed("M") && there(mic)) { e.preventDefault(); mic.click(); }
  if (pressed("R") && open && $("interview").hidden && !calls.onTheLine()) { e.preventDefault(); ring(); }
});

// Many people double-click everything, and some hold a key a little too long. The second press must not hit what has only
// just come up: another button in the same place, or the one where the keyboard goes on. After a click on nothing, the next counts.
let first = {};
addEventListener("click", (e) => {
  const at = e.target.closest("label, button, a, summary"), key = !e.detail;
  if (!e.isTrusted || !at) return;                   // the page pressed it, or it hit nothing
  const near = key === first.key && (key || Math.hypot(e.clientX - first.x, e.clientY - first.y) < 12);
  if (near && at !== first.at && e.timeStamp - first.time < 500) {
    first.time = e.timeStamp;
    e.preventDefault();
    e.stopImmediatePropagation();
  } else first = {at, key, time: e.timeStamp, x: e.clientX, y: e.clientY};
}, true);
addEventListener("keydown", (e) => {
  if (e.key !== "Enter" && e.key !== " ") first = {};                                       // somebody went on by hand
  if (e.key === "Enter" && e.repeat && e.target.closest("button, a, summary")) e.preventDefault();
  if (e.key === " " && e.target.matches(".decide p, #q-sides")) e.preventDefault();         // it would scroll the question away
}, true);

// What someone pressed or typed into is often gone a moment later. Then the keyboard goes on here, at the first one there is.
const NEXT = ["#review-ask p", "#choices input", "#mic", "#next", "#customers input:checked"];
let keys = false, held = null, lost = false;
addEventListener("keydown", () => { keys = true; }, true);
addEventListener("pointerdown", () => { keys = lost = false; }, true);
addEventListener("focusin", (e) => { held = e.target; lost = false; });
const there = (node) => node?.getClientRects().length > 0;
function carryOn() {
  if (app.touring) return;
  lost ||= keys && held !== null && !there(held);
  if (lost) focus(NEXT.map((one) => document.querySelector(one)).find(there));
}

/* ---------- what the server says ---------- */

const when = ({at}) => (at ? 1000 * at : app.link.now());      // a page that was opened later still knows how long ago it was

const HANDLE = {
  trace({event, language, at}) {
    calls.onTrace(event, when({at}), language);
    if (event.kind === "call_start") { app.callAgain = false; hush(); sign("connect"); feel("listen"); }
    if (event.kind === "caller") { feel("think"); app.speak?.(event.text, "caller"); }
    if (event.kind === "rookie") {
      feel("talk");
      app.speak?.(event.text, "rookie");
    }
    if (event.kind === "tool") feel("think");
    if (event.kind === "call_end") { app.called = true; sign(event.handed_over ? "connect" : "hangup"); feel(calls.toReview() ? "worry" : null); }
  },
  english: ({line, text}) => calls.subtitle(line, text),
  async sound({url, text}) {
    play({url, text, who: "rookie"});
    await spoken();
    if (calls.onTheLine() && mood === "talk") feel($("talk").querySelector(".thinking") ? "think" : "listen");
  },
  problem: ({text}) => toast(text),
  approval({id, text, skill}) { approvalId = id; calls.askTrainer(text, skill); sign("ask"); feel("ask"); },
  approval_done() { calls.trainerAnswered(); feel("think"); },
  studying(e) { learn.showFindings([], null, [], false); learn.reading(true, `Reading the handbook and ${S().calls.length} calls.`, when(e)); feel(null); },
  looking_again({text}) { learn.reading(true, text + "."); },
  async findings({findings, score, chosen}) {
    learn.reading(false);
    Object.assign(S(), {findings, score, chosen, answers: []});
    feel(null);
    await learn.showFindings(findings, score, chosen, true);
    if (chosen.length && $("interview").hidden && !app.touring) ring();
  },
  question(q) {
    stopRinging();
    learn.showQuestion(q);
    app.speak?.(q.text, "rookie");
  },
  answered({answer}) { S().answers.push(answer); learn.showAnswers([answer]); },
  async interview_done({text}) {
    learn.endInterview(text);
    app.speak?.(text, "rookie");
    await wait(app.pace?.(2500) ?? 2500);
    await spoken();
    close("interview");
    app.refresh();
  },
  mistake: ({mistake}) => repair.showMistake(mistake),
  fix(e) {
    repair.onFix(e, when(e));
    if (e.step === "thinking") app.repairing = true;
    if (e.step === "approved") app.approved = app.callAgain = true;
    if (e.step === "failed") app.failed = true;
    feel({thinking: "think", proposal: "read", rejected: "sad", published: "ask", approved: "proud", turned_down: "sad", failed: "sad"}[e.step] || mood);
  },
  done: ({path, answer}) => app.link.jobEnded(path, answer),
  // Rookie has finished something short. Only a page that was opened in the middle of it has to be told.
  free() { if (S().busy) app.refresh().then(() => calls.hold(false)); },
};

// Without a model there is one thing to do first. A recorded day needs none, so that is the first way on.
function showLacks() {
  const {why, ways} = S().lacks, watch = el("a", "press yellow", "Watch my first day");
  watch.href = "tour";
  $("lacks-why").textContent = why.split("  ")[0].replace(/ Get it with:$/, "");
  $("ways").replaceChildren(...ways.map(({title, about, commands, after, link}, i) => {
    const [words, href] = link || [], where = link && el("a", "", words);
    if (link) where.href = href;
    return el("div", "side", el("h3", "", title), about ? el("p", "small", about) : null, i ? el("pre", "", commands.join("\n")) : watch,
      after ? el("p", "small quiet", after) : null, link ? el("p", "small", where) : null);
  }));
  open("lacks", watch);
}

app.refresh = async () => {
  const first = !S().model, news = await app.link.state();
  if (news.error && !first) toast(news.error);
  if (news.error && first) {                         // there is nothing to show yet, so Rookie says what is wrong
    $("status").textContent = "Something is wrong";
    $("hint").textContent = news.error;
    Object.assign($("next"), {hidden: false, textContent: "Try again", onclick: () => location.reload()});
  }
  if (news.error) return;
  app.state = news;
  const {private: mine, busy, findings, answers, waiting, mistake} = S();
  if (first) {
    calls.showCustomers();
    calls.fillMistakeForm();
    calls.choose();
    learn.showHandbook();
    learn.showCalls();
    learn.showFindings(findings, S().score, S().chosen, false);
    if (!picked) app.show(findings.length ? "call" : "study");
    if (S().lacks) showLacks();
  }
  if (!busy) {
    app.repairing = false;
    if (!first && learn.isReading()) {               // the study failed
      learn.reading(false);
      learn.showFindings(findings, S().score, S().chosen, false);
    }
    for (const path of Object.keys(app.link.jobs || {})) app.link.jobEnded(path, {});     // an ending was missed
  }
  learn.showAnswers(answers);
  $("pr-choice").hidden = mine;
  $("commit").hidden = !S().uncommitted;
  $("run-study").hidden = !findings.length;
  $("run-study").disabled = busy;
  $("run-fix").hidden = busy || !mistake || Boolean(waiting);
  for (const id of ["mic", "q-mic"]) {
    $(id).disabled = !S().ears.length && !Ears;
    $(id).title = $(id).disabled ? "To talk, use Chrome, Edge or Safari, or add ELEVENLABS_API_KEY to .env" : "";
  }
  learn.showKnowledge();
  $("model").textContent = S().stand_in ? "A scripted stand-in, not a real model" : S().model;
  calls.showLevels(S().levels);
  repair.showMistake(mistake);
  repair.showWaiting(waiting);
  showScores();
  feel(calls.onTheLine() ? mood : null);
};

$("start").replaceChildren(icon("phone"), "Call Rookie");
$("pick-up").replaceChildren(icon("phone"), "Answer");
$("not-now").replaceChildren(icon("phone"), "Not now");
for (const id of ["q-close", "knowledge-close", "lacks-close"]) $(id).replaceChildren(icon("cross"));
$("lacks-close").onclick = () => close("lacks");
for (const send of all("[aria-label=Send]")) send.replaceChildren(icon("send"));
for (const kind of ["click", "keydown"]) addEventListener(kind, unlock, {once: true, capture: true});
setSound(sound.on);
showTheme();
setInterval(() => { calls.tick(); learn.tick(); repair.tick(); carryOn(); }, 200);
window.rookie = {app, sound, play, setSpeed, toggleMic, browserVoice};      // for the browser's console, and for the tests

if (document.documentElement.dataset.mode === "tour") {
  const {openTour} = await import("./tour.js");
  app.link = await openTour();
} else app.link = new Live();
// Something may be going on already: a call, a study, a repair. Then it goes on here, without the sounds of before.
function catchUp(missed) {
  sound.skipping = true;
  for (const event of missed) handle(event);
  sound.skipping = false;
  app.repairing &&= S().busy;
  const at = calls.onTheLine() || calls.toReview() ? "call" : learn.isReading() ? "study" : app.repairing && "repair";
  if (at && !picked) app.show(at);
  calls.hold(calls.onTheLine() && S().busy);
  feel(calls.onTheLine() && mood !== "talk" ? mood : null);
}
const handle = (event) => HANDLE[event.kind]?.(event), missed = [];
let hear = (event) => missed.push(event);
await app.link.listen((event) => hear(event));
await app.refresh();
hear = handle;
if (missed.length && S().model) catchUp(missed);
app.ready?.();
