// The Proof view: the same test calls with three amounts of knowledge.
import {$, app, el, icon} from "./core.js";
import {KINDS, plural, problem} from "./words.js";

const NAMES = {handbook: "With only the handbook", calls: "After the recorded calls", answers: "After its trainer's answers"};

const SHORT = {handbook: "Handbook", calls: "And calls", answers: "And answers"};

function mark(c) {
  const node = el("i", c.passed ? "ok" : "no", icon(c.passed ? "check" : "cross"));
  node.title = c.passed ? "Right" : c.problems.map(problem).join(". ");
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", node.title);
  return node;
}

export function showScores() {
  const scores = app.state.scores;
  if (!scores) {
    $("chart").replaceChildren(el("div", "card", el("h2", "", "No scores yet"), el("p", "", "Run this in the terminal, and come back:"),
                                  el("pre", "", "python3 -m rookie drill --compare")));
    return;
  }
  const {stages, total, taught, model, stand_in} = scores;
  const columns = stages.map((stage, i) => {
    const bar = el("div", "meter", el("i", "everyday"), el("i", "taught"));
    bar.style.setProperty("--everyday", (stage.passed - stage.taught) / total);
    bar.style.setProperty("--taught", stage.taught / total);
    return el("div", "card stage-score" + (i === stages.length - 1 ? " last" : ""), el("h2", "", NAMES[stage.name]),
              el("p", "big", el("b", "", String(stage.passed)), ` of ${total}`), bar,
              el("p", "small", `${stage.taught} of the ${taught} that need something the handbook doesn't say`));
  });
  const table = el("table", "", el("tr", "", el("th", "", "What the call was about"), ...stages.map((stage) => el("th", "", SHORT[stage.name]))));
  const kinds = Object.keys(KINDS).map((kind) => [kind, stages.map((stage) => stage.calls.filter((c) => c.kind === kind))]).filter(([, [first]]) => first.length);
  for (const [heading, teach] of [["Needs something the handbook doesn't say", true], ["Everyday calls", false]]) {
    const rows = kinds.filter(([, [first]]) => first.some((c) => c.taught) === teach);
    if (!rows.length) continue;
    const head = el("th", "", el("i", teach ? "taught" : "everyday"), heading);
    head.colSpan = 1 + stages.length;
    table.append(el("tr", "part", head), ...rows.map(([kind, each]) => el("tr", "", el("td", "", KINDS[kind]), ...each.map((some) => el("td", "", ...some.map(mark))))));
  }
  const wrong = stages.at(-1).calls.filter((c) => !c.passed);
  $("chart").replaceChildren(
    stand_in ? el("p", "card verdict no", icon("cross"), el("span", "", "A scripted stand-in took these calls, not a real model. The numbers measure nothing.")) : "",
    el("div", "three", ...columns),
    el("p", "key small", el("span", "", el("i", "everyday"), `everyday calls (${total - taught})`), el("span", "", el("i", "taught"), `calls that need something the handbook doesn't say (${taught})`)),
    el("div", "columns", el("div", "card scores", el("h2", "", "Call by call"), table),
      el("div", "card", el("h2", "", "Read these numbers with care"),
        wrong.length ? el("p", "", `${plural(wrong.length, "call")} still ${wrong.length === 1 ? "goes" : "go"} wrong with everything it knows:`) : null,
        el("ul", "", ...wrong.map((c) => el("li", "", `${KINDS[c.kind]}: ${c.problems.map((p) => problem(p)[0].toLowerCase() + problem(p).slice(1)).join(", and ")}.`))),
        el("p", "", `${total} calls are few, and one more or one less can be luck. The callers are played by a model too.`),
        el("p", "quiet small", `Measured with ${model}.`))));
}
