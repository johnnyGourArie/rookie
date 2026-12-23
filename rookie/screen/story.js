// Rookie's first day in seven chapters: what the visitor sees, and what Rookie says about it.
// Every sentence was spoken once, and its sound is kept in recordings/first-day under the sentence itself.
import {app} from "./core.js";
import * as calls from "./calls.js";
import {ring} from "./sound.js";
import {call, CALLER, follow, notes, offer, press, recorded, say, show, sleep, type, untilPart} from "./tour.js";

const AVI = ".customer:has([value='050-000-0001'])", TAMAR = ".customer:has([value='050-000-0008'])";
const lastAttempt = (part) => `#attempts > :last-child ${part}`;

// `starts` is the moment in the recording: ["/call", 1] is the second call. `seconds` is how long the chapter takes,
// measured. A smaller `tempo` makes the waits in it shorter still.
export const CHAPTERS = [
  {title: "It reads", view: "study", starts: ["/study", 0], seconds: 38, async play() {
    await say("Hi, I'm Rookie. This is my first day as a phone agent, at a phone company that doesn't exist.");
    await say("This is my handbook: 13 rules.", "#handbook");
    await say("And these are 60 recorded calls. They show how people really do the job.", ".stay");
    offer("Study the calls", app.study);
    await press("#next");
    offer(null);
    follow("#grid");
    await say("I read everything, and look for habits. On a small computer, that took 23 minutes.");
    await recorded();
    await say("Some habits are harmless. I copy those.", ".found.copy");
    await say("Some are dangerous, like skipping the ID check for a familiar voice. I don't copy that.", ".found.dont_copy");
    await say("And some break the handbook, or cost money. That's not mine to decide.", ".found.ask");
  }},

  {title: "It asks", view: "study", starts: ["/ring", 0], seconds: 39, async play() {
    ring();
    await sleep(900);
    await say("So I call my trainer.");
    await press("#pick-up");
    await untilPart(1);
    await show("#q-sides .side:first-child", 2600);
    await untilPart(2);
    await show("#q-sides .side:last-child", 6200);
    await recorded();
    await press("#interview [data-choice=calls]");
    await recorded();
    await press("#interview [data-choice=handbook]");
    await recorded();
    await press("#interview [data-choice=calls]");
    await recorded();
    await sleep(1100);
    await press("#knows");
    await say("Every rule I know says where it comes from. The yellow ones are my trainer's.", "#files .rule.trainer");
    await press("#knowledge-close");
  }},

  {title: "A first call", view: "call", starts: ["/call", 0], seconds: 71, async play() {
    calls.choose();
    await say("My first call. This customer is angry, and speaks Hebrew.", AVI);
    await press(AVI, CALLER);
    await press(".dial label:has([value=he])", CALLER);
    await press("#start", CALLER);
    calls.remark("The call was in Hebrew. You hear it in English.");
    await call({
      "rookie 2": () => say("First: who is calling? Until I know, the account stays closed.", "#account"),
      "skill late-fees": () => say("Now I open the one file I need. The yellow rule is what my trainer just told me.", "#actions .rules"),
      "approval": () => say("I'm not allowed to do this alone yet. So I ask, and the caller can't hear it.", "#approval"),
      "result waive_late_fee": () => show("#account", 1500),
    });
    await press("#right");
  }},

  {title: "One goes wrong", view: "call", starts: ["/call", 1], seconds: 57, tempo: 0.7, async play() {
    calls.choose();
    await say("The same question again, from Tamar. A customer for five years.", TAMAR);
    await press(TAMAR, CALLER);
    await press(".dial label:has([value=en])", CALLER);
    await press("#start", CALLER);
    await call({"skill late-fees": () => show("#actions .rule.trainer", 1500)});
    await say("That was wrong. I had learned: six years or more. But five is enough.", "#review");
    await press("#wrong");
    await press("#choices label:has([value=waive_late_fee])");
    await Promise.all([say("So my trainer tells me."), type("#note", "Five years is enough. In the calls, a customer of five years got it too.")]);
    await press("#mistake-form .yellow");
    await recorded();
  }},

  {title: "It repairs itself", view: "repair", starts: ["/fix", 0], seconds: 64, tempo: 0.45, async play() {
    await say("That call is now a test, and I have to pass it.", "#mistake");
    notes({
      "proposal": () => say("First try: five years instead of six. It looks right.", lastAttempt(".diff")),
      "rejected": () => say("But now I would also cancel it after only four years. The tests catch that.", lastAttempt(".end")),
      "proposal 3": () => follow("#attempts > :last-child"),
    });
    await press("#run-fix");
    await say("I may change one of my own files. But not the tests, and not what I'm allowed to do.");
    await recorded();
    await say("The second try breaks nothing. But read the last line. Nobody ever told me that.", "#pr-body .plus:last-child");
    await say("A test can't see that. A person can.", "#answer-fix");
    await type("#why-not", "The last line is not from me. Leave that one out.");
    await press("#reject");
    await recorded();
    await say("So I take that line out, and prove everything again.");
    await press("#run-fix");
    await recorded();
    await press("#approve");
    await recorded();
    await say("Approved, 79 minutes after the mistake. Nearly all of that was test calls.", "#mistake .clock");
  }},

  {title: "Same call again", view: "call", starts: ["/call", 2], seconds: 50, tempo: 0.6, async play() {
    calls.choose();
    await say("Tamar calls again.", TAMAR);
    await press(TAMAR, CALLER);
    await press("#start", CALLER);
    await call({
      "skill late-fees": () => show("#actions .rule.trainer", 1800),
      "result waive_late_fee": () => show("#account", 1200),
    });
    await say("Same question. Right answer.", "#account");
    await press("#right");
  }},

  {title: "The proof", view: "proof", starts: [], seconds: 20, async play() {
    await say("Did I really get better? I took 22 calls I had never seen.");
    await say("With only the handbook, I got 14 right.", ".stage-score:nth-child(1)");
    await say("After the recorded calls, 16.", ".stage-score:nth-child(2)");
    await say("And after my trainer's answers, 18.", ".stage-score:nth-child(3)");
    await say("Four still go wrong. They are listed here too.", ".scores + .card");
    await say("That was my first day. Now it's your turn: look around, or call me yourself.");
  }},
];
