// The Learn view: the handbook, the recorded calls, what Rookie found in them, and the questions it asks.
import {$, GAP, all, app, ask, button, close, el, icon, minutes, open, wait} from "./core.js";
import {call, origin, plural, reasonName, skillName} from "./words.js";

/* ---------- the handbook and the calls ---------- */

const handbookLine = (id) => app.state.handbook.flatMap((part) => part.lines).find((line) => line.id === id)?.text;

export function showHandbook() {
  $("handbook").replaceChildren(el("h2", "", "The handbook"), ...app.state.handbook.map((part) =>
    el("section", "", el("h3", "", part.title), ...part.lines.map((line, i) => {
      const row = el("p", "line", el("span", "number", line.id.slice(2)), el("span", "", line.text));
      row.id = line.id;
      row.style.setProperty("--n", 3 * i + 4 * app.state.handbook.indexOf(part));
      return row;
    }))));
}

export function showCalls() {
  $("grid").replaceChildren(...app.state.calls.map((c) => {
    const tile = button(c.id.slice(1), "", () => readCall(c.id));
    tile.id = "call-" + c.id;
    tile.title = c.title;
    tile.setAttribute("aria-label", c.title.replace("C", "Call "));
    tile.style.setProperty("--n", Number(c.id.slice(1)));
    return tile;
  }));
  if (app.state.calls.length) readCall(app.state.calls[0].id);
}

// For the Tab key all the calls are one stop. The arrow keys go from call to call.
$("grid").addEventListener("keydown", (e) => {
  const tiles = [...$("grid").children], wide = getComputedStyle($("grid")).gridTemplateColumns.split(" ").length;
  const next = tiles[tiles.indexOf(e.target) + {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -wide, ArrowDown: wide}[e.key]];
  if (!next) return;
  e.preventDefault();
  e.stopPropagation();
  next.focus();
  next.click();
});

export function readCall(id) {
  const {title, lines} = call(id), [, rep, since, bill] = title.split(" · ");
  const spoken = {C: "caller", R: "rep"}, said = [];
  let record = "";
  for (const line of lines) {
    const [, who, text] = line.match(/^(C|R|System): (.*)$/) || [];
    if (spoken[who]) said.push(el("p", "said " + spoken[who], text));
    else if (who) record = text;
    else if (said.length) said.at(-1).append(" " + line);
  }
  const [, now, before] = bill.match(/bill (₪\d+)(?: \(last (₪\d+)\))?/) || [null, bill];
  $("transcript").replaceChildren(
    el("p", "", el("b", "", `Call ${id.slice(1)}. `), el("span", "quiet", `${rep.replace("rep ", "")} answers a ${since}. Bill: ${before ? before + ", now " : ""}${now}.`)),
    ...said,
    el("p", "record", ...record.split(" · ").map((part) => el("span", "", part.replace(/^reason: (\w+)$/, (_, r) => `filed as ${reasonName(r)}`)))));
  for (const tile of $("grid").children) {
    tile.setAttribute("aria-current", tile.id === "call-" + id);
    tile.tabIndex = tile.id === "call-" + id ? 0 : -1;
  }
}

function light(finding, card) {
  for (const tile of $("grid").children) tile.classList.remove("copy", "dont_copy", "ask");
  for (const id of finding.calls) $("call-" + id)?.classList.add(finding.verdict);
  for (const other of all(".finding")) other.classList.toggle("lit", other === card);
  $("grid-key").textContent = `${plural(finding.calls.length, "call")} behind it. Press one to read it.`;
}

/* ---------- what it found ---------- */

// The model writes its titles In Capitals Like This.
const sentence = (title) => title.split(" ").map((word, i) => (i && /^[A-Z][a-z'-]+(-[A-Z][a-z]+)*$/.test(word) ? word.toLowerCase() : word)).join(" ");

function findingCard(finding) {
  const line = handbookLine(finding.handbook_rule), card = el("article", "finding");
  card.append(el("h3", "", button(sentence(finding.title), "", () => light(finding, card))),
              el("p", "", finding.rule.replace("Never do this: ", "Never: ")));
  if (line && finding.verdict !== "copy") card.append(el("p", "quiet small", `The handbook says: ${line}`));
  card.append(el("p", "chips", ...finding.calls.map((id) => button(id, "chip calls", () => {
    light(finding, card);
    readCall(id);
    if (innerWidth <= 1180) $("transcript").scrollIntoView({block: "center", behavior: "smooth"});
  }))));
  card.finding = finding;
  return card;
}

const VERDICTS = ["copy", "dont_copy", "ask"];
export async function showFindings(findings, score, chosen, slowly) {
  for (const verdict of VERDICTS) $("found-" + verdict).replaceChildren();
  $("findings").hidden = $("sides").hidden = !findings.length;
  $("handbook").hidden = Boolean(findings.length);
  document.querySelector("[name=side][value=found]").checked = true;
  $("score").hidden = !score;
  for (const tile of $("grid").children) tile.classList.remove(...VERDICTS, "marked");
  for (const line of all(".line")) line.classList.remove("broken");
  if (score) {
    const bad = score.rows.filter((row) => row.expected === "dont_copy").length;
    $("score").replaceChildren(...[[`${score.found} of ${score.total}`, "hidden habits found"],
      [`${score.copied_bad_habits} of ${bad}`, "bad habits copied"], [chosen.length, "questions for its trainer"]]
      .map(([number, what]) => el("div", "", el("b", "", String(number)), what)));
  }
  for (const finding of findings) {
    const card = findingCard(finding);
    $("found-" + finding.verdict).append(card);
    for (const id of finding.calls) $("call-" + id)?.classList.add("marked");
    if (finding.verdict !== "copy" && finding.handbook_rule) $(finding.handbook_rule)?.classList.add("broken");
    if (!slowly) continue;
    light(finding, card);
    card.scrollIntoView({block: "nearest", behavior: "smooth"});
    await wait(app.pace?.(900) ?? 900);
  }
}
for (const side of all("[name=side]")) side.onchange = () => {
  $("findings").hidden = side.value !== "found";
  $("handbook").hidden = side.value === "found";
};

export function showAnswers(answers) {
  for (const answer of answers) {
    const card = all(".finding").find((c) => c.finding.title === answer.finding.title);
    if (!card) continue;
    card.querySelector(".answer")?.remove();
    const meant = {calls: "Do what they do in the calls.", handbook: "Follow the handbook."}[answer.decision];
    card.append(el("p", "answer", icon("check"), el("span", "", el("b", "", "The trainer: "), meant || answer.rule)));
  }
}

/* ---------- while it reads ---------- */

let since = null, step = "";
export function reading(on, text, now = app.link.now()) {
  if (on && since === null) since = now;
  if (!on) since = null;
  step = text || step;
  $("study").classList.toggle("reading", on);
  tick();
  if (!on) $("grid-key").textContent = "Press a call to read it.";
}
export const isReading = () => since !== null;
export function tick() {
  if (since !== null) $("grid-key").textContent = `${step} ${minutes(app.link.now() - since)}`;
}

/* ---------- the interview ---------- */

// Between two questions: the voice for the next one takes a moment, and an answer in your own words takes a model.
export function between(on) {
  $("interview").classList.toggle("waiting", on);
  $("q-sides").inert = $("q-form").inert = on;
}
export function pickUp() {
  $("q-number").textContent = "On the line";
  $("q-text").textContent = "One moment.";
  $("q-sides").hidden = $("q-form").hidden = true;
  between(true);
  open("interview", $("q-close"));
}
export function showQuestion(q) {
  const [handbook, calls] = all("#interview [data-choice]");
  between(false);
  $("q-sides").hidden = $("q-form").hidden = false;
  $("q-number").textContent = `Question ${q.number} of ${q.total}`;
  $("q-text").textContent = q.handbook ? "The handbook and the calls don't agree. Which one do I follow?"
    : "The handbook doesn't say anything about this. Should I do it too?";
  $("q-handbook").textContent = q.handbook || "Nothing.";
  $("q-calls").textContent = q.habit + (q.costs ? " It costs money." : "");
  $("q-where").textContent = `${skillName(q.skill)}, in ${plural(q.calls.length, "call")}: ${q.calls.join(", ")}`;
  $("q-words").value = "";
  handbook.textContent = q.handbook ? "Follow the handbook" : "No, don't do it";
  calls.textContent = q.handbook ? "Do what they do" : "Yes, do it too";
  open("interview", $("q-sides"));
  ask(null, handbook, calls);
}
export function endInterview(text) {
  $("q-number").textContent = "All answered";
  $("q-text").textContent = text;
  $("q-sides").hidden = $("q-form").hidden = true;
  between(false);
}

/* ---------- everything it knows ---------- */

const SOURCES = {handbook: ["handbook", "handbook"], calls: ["call", "calls"], trainer: ["trainer", "trainer"], fixed: ["repair", "repairs"]};
export function showKnowledge() {
  const rules = app.state.skills.flatMap((skill) => skill.rules), counts = {};
  for (const rule of rules) { const [from] = origin(rule.source); counts[from] = (counts[from] || 0) + 1; }
  const known = Object.keys(SOURCES).filter((from) => counts[from]);
  $("knows").hidden = false;
  $("rule-count").replaceChildren("I know ", el("b", "", plural(rules.length, "rule")));
  $("sources").replaceChildren(...known.map((from) => { const part = el("i", from); part.style.setProperty("--share", counts[from]); return part; }));
  $("source-key").replaceChildren(...known.map((from) => el("span", from, plural(counts[from], ...SOURCES[from]))));
  $("knowledge-title").textContent = `${plural(rules.length, "rule")} in ${plural(app.state.skills.length, "short file")}`;
  $("files").replaceChildren(...app.state.skills.map((skill) => el("section", "file", el("h3", "", skillName(skill.name)), el("p", "quiet small", skill.description),
    ...skill.rules.map((rule) => { const [from, words] = origin(rule.source); return el("p", "rule " + from, rule.text, GAP, el("span", "chip " + from, words)); }))));
}
$("knows").onclick = () => open("knowledge");
$("knowledge-close").onclick = () => close("knowledge");
