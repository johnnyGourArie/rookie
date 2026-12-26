// The Repair view: the mistake, every attempt to fix it with its tests, and the trainer's yes or no.
import {$, GAP, app, button, el, focus, icon, minutes, quiet, reveal} from "./core.js";
import {sign} from "./sound.js";
import {duration, origin, plainly, plural, problem, skillName, testName} from "./words.js";

let mistakeAt = null, approvedAt = null, attempt = null, squares = new Map();

/* ---------- the mistake ---------- */

export function showMistake(mistake) {
  if (!mistake) {
    if (!$("mistake").querySelector(".clock"))
      $("mistake").replaceChildren(el("h2", "", "Nothing to repair"), el("p", "", "When Rookie gets a call wrong, say so after the call. It lands here."));
    return;
  }
  mistakeAt = mistake.failed_at * 1000;
  approvedAt = null;
  $("mistake").replaceChildren(
    el("div", "", el("h2", "", "The call that went wrong"), ...mistake.problems.map((p) => el("p", "wrong", icon("cross"), problem(p) + ".")),
       mistake.note ? el("p", "note", el("b", "", "The trainer: "), `“${mistake.note}”`) : null,
       mistake.changed_mind ? el("p", "note quiet", "Before, you said: “Follow the handbook.” What you say now counts, for the test calls as well.") : null),
    el("div", "clock", el("b", ""), el("small", "", "since the mistake")));
  tick();
}
export function tick() {
  const clock = $("mistake").querySelector(".clock b");
  if (!clock || !mistakeAt) return;
  const since = (approvedAt || app.link.now()) - mistakeAt, hours = Math.floor(since / 3600000);
  clock.textContent = hours < 2 ? minutes(since) : plural(hours, "hour");
}

/* ---------- an attempt ---------- */

// A new mistake starts with an empty page. Another try at the same one keeps what was tried before.
export function clear(all = true) {
  if (all) for (const id of ["attempts", "pr-head", "pr-body"]) $(id).replaceChildren();
  $("verdict").replaceChildren();
  $("again").hidden = true;
  attempt = null;
}
export function forget() {
  mistakeAt = approvedAt = null;
  $("mistake").replaceChildren();
  showMistake(null);
  showWaiting(null);
}
function rule(line, kind) {
  const [, text, source] = line.match(/^- (.*?)(?: \[([^\]]*)\])?$/) || [null, line, ""];
  const [from, words] = origin(source || "");
  return el("p", kind, el("span", "", text), ...(source ? [GAP, el("span", "chip " + from, words)] : []));
}
function started(number) {
  attempt?.removeAttribute("aria-busy");
  attempt = el("article", "card attempt",
    el("header", "", el("b", "count", String(number)), el("h3", "", `Attempt ${number}`), el("span", "result", "Reading the failed call")),
    el("p", "why"), el("div", "diff"), el("div", "tests"), el("div", "end"));
  attempt.setAttribute("aria-busy", "true");
  $("attempts").append(attempt);
  reveal(attempt);
  squares = new Map();
}
const part = (name) => attempt.querySelector("." + name);

// A square for every test call. Hidden calls are the ones a repair is never told about.
const GROUPS = [["the failed call", "The failed call"], ["earlier mistakes", "Past mistakes"],
                ["visible test calls", "Practice calls"], ["hidden test calls", "Hidden calls"]];
function groupOf(id) {
  const [, kind, number] = id.match(/^(R|.*-)(\d+)$/) || [];
  return kind === "R" ? "the failed call" : Number(number) >= 2000 ? "hidden test calls" : "visible test calls";
}
function square(id, group = groupOf(id)) {
  if (squares.has(id)) return squares.get(id);
  let row = part("tests").querySelector(`[data-group="${group}"]`);
  if (!row) {
    row = el("div", "group", el("small", "", GROUPS.find(([g]) => g === group)[1]), el("div", ""));
    row.dataset.group = group;
    const later = GROUPS.slice(GROUPS.findIndex(([g]) => g === group) + 1).map(([g]) => part("tests").querySelector(`[data-group="${g}"]`)).find(Boolean);
    part("tests").insertBefore(row, later || null);
  }
  const node = el("i", "");
  row.lastChild.append(node);
  squares.set(id, node);
  return node;
}
function mark(id, cls, words, group) {
  const node = square(id, group);
  node.className = cls;
  node.replaceChildren(...(cls === "same" ? [] : [icon(["no", "wait"].includes(cls) ? "cross" : "check")]));
  node.title = `${testName(id)}: ${words}`;
}

/* ---------- step by step ---------- */

export function onFix(e, now = app.link.now()) {
  if (e.step === "thinking") started(e.attempt);
  if (e.step === "proposal") {
    part("result").textContent = "Testing";
    part("why").textContent = `It wants to change its rules for ${skillName(e.skill).toLowerCase()}. ${plainly(e.why)}`;
    part("diff").replaceChildren(...e.removed.map((line) => rule(line, "minus")), ...e.added.map((line) => rule(line, "plus")));
  }
  if (e.step === "testing" && e.side === "after") {
    mark(e.id, e.passed ? "ok" : "wait", e.passed ? "right with this change" : "wrong with this change");
    part("result").textContent = e.total > 1 ? `Testing, ${e.done} of ${e.total}` : "Testing";
    sign("tick");
  }
  if (e.step === "testing" && e.side === "before" && e.total > 1)          // calls no drill has run yet
    part("result").textContent = `The test calls as things are now, ${e.done} of ${e.total}`;
  if (e.step === "verified") {
    for (const row of e.rows) {
      const [cls, words] = row.after ? (row.before ? ["ok", "right, as before"] : ["fixed", "repaired by this change"])
        : row.before ? ["no", "broken by this change"] : ["same", "wrong, as before"];
      mark(row.id, cls, words, row.group);
    }
    part("tests").append(el("p", "key small", ...[["ok", "right"], ["fixed", "repaired by this change"], ["no", "broken by it"],
      ["same", "wrong before too"]].filter(([cls]) => part("tests").querySelector(".group ." + cls)).map(([cls, words]) => el("span", "", el("i", cls), words))));
  }
  if (e.step === "rejected") { finish("no", "Thrown out", ...why(e.why)); showWaiting(null, "no"); }
  if (e.step === "stopped" && attempt?.hasAttribute("aria-busy")) finish("no", "Stopped", "It did not get to the end, so nothing was changed.");
  if (e.step === "failed") verdict("no", `No safe repair after ${plural(e.attempts, "attempt")}. Nothing was changed.`);
  if (e.step === "published") {
    finish("yes", "Passed the tests", "Proved, and now it is up to its trainer.");
    showWaiting({text: e.body, url: e.url, branch: e.branch});
  }
  if (e.step === "github") {
    if (!$("on-github")) verdict("quiet", "").id = "on-github";
    $("on-github").lastChild.textContent = e.total ? `Waiting for the tests on GitHub: ${e.done} of ${e.total} done` : "Waiting for GitHub to start the tests";
  }
  if (e.step === "approved") {
    approvedAt = now;
    if ($("on-github")) $("on-github").lastChild.textContent = "The tests on GitHub passed";
    if (attempt) finish("yes", "Approved", "");
    verdict("yes", `Approved, ${duration(e.waited)} after the mistake.`);
    offerTrust(e.skill, e.level);
    showWaiting(null, "yes");
    sign("good");
  }
  if (e.step === "turned_down") {
    if (attempt) finish("no", "Its trainer said no", e.why ? `“${e.why}”` : "");
    else verdict("no", "Turned down, so nothing changed. Rookie can try again.");
    showWaiting(null, "no");
  }
}
function finish(cls, result, words, ...more) {
  attempt.classList.remove("yes", "no");              // it can pass the tests and still be turned down
  attempt.classList.add(cls);
  attempt.removeAttribute("aria-busy");
  part("result").replaceChildren(icon(cls === "yes" ? "check" : "cross"), result);
  part("end").replaceChildren(words && el("p", "", words), ...more.map((line) => el("p", "small", line)));
  if (cls === "no") sign("bad");
}
function verdict(cls, text) {
  const line = el("p", "card verdict " + cls, icon(cls === "yes" ? "check" : cls === "no" ? "cross" : "clock"), el("span", "", text));
  $("verdict").append(line);
  reveal(line);
  return line;
}
// The program says "broke late_fee_new-1 (unexpected waive_late_fee) and broke 1 hidden call(s), details withheld".
// Here that becomes a line that says it all, and one more for every broken call.
function why(text) {
  const told = (problems) => problems.split("; ").map((p) => problem(p) + ".").join(" ");
  const still = text.match(/^the failed call still fails: (.*)$/), hidden = Number(text.match(/broke (\d+) hidden/)?.[1] || 0);
  if (still) return ["The failed call still goes wrong.", told(still[1])];
  const broken = [...text.matchAll(/(\w+-\d+|R\d+) \((.*?)\)(?=,| and|$)/g)];
  if (!broken.length && !hidden) return [text[0].toUpperCase() + text.slice(1).replace(/\.?$/, ".")];
  return [`It broke ${[broken.length && plural(broken.length, "other call"), hidden && plural(hidden, "hidden call")].filter(Boolean).join(" and ")}.`,
          ...broken.map(([, id, problems]) => `${testName(id)}: ${told(problems)}`), hidden ? "Rookie is not told which hidden calls, so it can't learn them by heart." : null].filter(Boolean);
}

// A serious mistake lowers a skill's level. After the repair, only the trainer can raise it again.
const LOW = ["watch", "suggest"];
function offerTrust(skill, level) {
  if (!LOW.includes(level) || !LOW.includes(app.state.levels[skill])) return;
  const yes = button("Let it ask me first again", "yellow", () =>
    app.link.post("/level", {skill, level: "ask_first"}).then(() => { $("again").hidden = true; app.refresh(); }));
  $("again").replaceChildren(el("span", "", `That mistake cost it a permission: “${skillName(skill)}” is at “${level}”, so it may not act on it.`), yes);
  $("again").hidden = false;
}

/* ---------- the change, as its trainer reads it ---------- */

// It is written for GitHub, in markdown. This shows the few kinds of line it uses.
function markdown(text) {
  const out = [];
  let block = null, table = null, list = null, last = "";
  const plain = (line) => plainly(line.replaceAll("`", ""));
  for (const line of text.trim().split("\n")) {
    const heading = line.match(/^\*\*(.+?)\*\*(.*)$/), item = line.match(/^(?:- |\d+\. )(.*)$/);
    if (line.startsWith("```")) {
      if (block) { block = null; continue; }
      block = el("div", line.includes("diff") ? "diff" : "transcript");
      if (last === "The call") {
        const heading = out.pop();
        out.push(el("details", "", el("summary", "", ...heading.childNodes), block));
      } else out.push(block);
    } else if (block) {
      const [, who, words] = line.match(/^(Caller|Rookie): (.*)$/) || [];
      block.append(/^[+-] /.test(line) ? rule("- " + line.slice(2), line[0] === "+" ? "plus" : "minus")
        : who ? el("p", "said " + (who === "Caller" ? "caller" : "rep"), words) : el("p", "", line));
    } else if (line.startsWith("|")) {
      const cells = line.split("|").slice(1, -1).map((cell) => cell.trim());
      if (!table) { table = el("table"); out.push(table); }
      if (!cells.every((cell) => /^-+$/.test(cell)))
        table.append(el("tr", "", ...cells.map((cell) => el(table.rows.length || !cell ? "td" : "th", "", cell))));
    } else if (item && list) list.append(el("li", "", problem(item[1])));
    else if (item) out.push(list = el("ul", "", el("li", "", problem(item[1]))));
    else if (line.trim()) {
      table = list = null;
      last = heading ? heading[1] : "";
      out.push(heading ? el("h3", "", heading[1], heading[2] ? el("small", "", plain(heading[2])) : null) : el("p", "", plain(line)));
    }
  }
  for (const node of out) node.dir = "auto";
  return out;
}

// On a small screen, the change stands below everything that led to it.
export function read() {
  if (innerWidth <= 1180) $("pull").scrollIntoView({block: "start"});
  focus($("pull"));
}
export function showWaiting(record, ending) {
  $("answer-fix").hidden = !record;
  if (ending) quiet();                                 // what a message said about it is over
  $("approve").disabled = $("reject").disabled = !record || Boolean(app.state.busy);
  if (!record) {
    const state = $("pr-head").querySelector(".state");
    if (ending && state) { state.className = "state " + ending; state.textContent = ending === "yes" ? "Approved" : "Turned down"; }
    else if (!$("pr-body").childElementCount)
      $("pr-body").replaceChildren(el("h2", "", "The change"), el("p", "quiet", "When a repair passes its tests, it waits here: what went wrong, which rules change, and the tests before and after. Nothing gets in without a yes."));
    return;
  }
  const where = el("span", "where", record.branch ? `Branch ${record.branch}` : "In your private copy");
  if (/^https:\/\/github\.com\//.test(record.url || "")) {
    const link = el("a", "", "Open it on GitHub");
    Object.assign(link, {id: "pr-link", href: record.url, target: "_blank", rel: "noopener"});
    where.replaceChildren(link);
  }
  $("pr-head").replaceChildren(icon("branch"), el("div", "", el("h2", "", "The change"), where), el("span", "state", "Waiting for a yes"));
  $("pr-body").replaceChildren(...markdown(record.text));
}
