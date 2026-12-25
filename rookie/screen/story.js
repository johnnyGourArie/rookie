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
  {title: "It reads", view: "study", starts: ["/study", 0], seconds: 43, async play() {
    await say("Hi, I'm Rookie. This is my first day as a phone agent, at a phone company that doesn't exist.");
    await say("This is my handbook. It has 13 rules.", "#handbook");
    await say("And these are 60 recorded calls. They show how people really do the job.", ".stay");
    offer("Study the calls", app.study);
    await press("#next");
    offer(null);
    follow("#grid");
    await say("Now I read everything and look for habits. In the real run, on a small computer, that took 23 minutes.");
    await recorded();
    await say("Some habits are harmless. I copy those.", ".found.copy");
    await say("Some are dangerous, like skipping the ID check for a familiar voice. I don't copy those.", ".found.dont_copy");
    await say("And some break the handbook or cost money. That is not for me to decide.", ".found.ask");
  }},

  {title: "It asks", view: "study", starts: ["/ring", 0], seconds: 41, async play() {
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
    await say("Every rule I know says where it comes from. The yellow ones come from my trainer.", "#files .rule.trainer");
    await press("#knowledge-close");
  }},

  {title: "A first call", view: "call", starts: ["/call", 0], seconds: 75, async play() {
    calls.choose();
    await say("This is my first call. The customer is angry and speaks Hebrew.", AVI);
    await press(AVI, CALLER);
    await press(".dial label:has([value=he])", CALLER);
    await press("#start", CALLER);
    calls.remark("The call was in Hebrew. You hear it in English.");
    await call({
      "rookie 2": () => say("First, I ask who is calling. Until I know, the account stays closed.", "#account"),
      "skill late-fees": () => say("Now I open the one file I need. The yellow rule is what my trainer just told me.", "#actions .rules"),
      "approval": () => say("I'm not allowed to do this alone yet, so I ask my trainer first. The caller can't hear that.", "#approval"),
      "result waive_late_fee": () => show("#account", 1500),
    });
    await press("#right");
  }},

  {title: "One goes wrong", view: "call", starts: ["/call", 1], seconds: 60, tempo: 0.7, async play() {
    calls.choose();
    await say("The next caller is Tamar, who has been a customer for five years. The question is the same.", TAMAR);
    await press(TAMAR, CALLER);
    await press(".dial label:has([value=en])", CALLER);
    await press("#start", CALLER);
    await call({"skill late-fees": () => show("#actions .rule.trainer", 1500)});
    await say("That was wrong. I had learned that it takes six years or more. But five years is enough.", "#review");
    await press("#wrong");
    await press("#choices label:has([value=waive_late_fee])");
    await Promise.all([say("So my trainer corrects me."), type("#note", "Five years is enough. In the calls, a customer of five years got it too.")]);
    await press("#mistake-form .yellow");
    await recorded();
  }},

  {title: "It repairs itself", view: "repair", starts: ["/fix", 0], seconds: 67, tempo: 0.45, async play() {
    await say("That call is now a test, and I have to pass it.", "#mistake");
    notes({
      "proposal": () => say("On my first try, I change six years to five. It looks right.", lastAttempt(".diff")),
      "rejected": () => say("But now I would also cancel the fee after only four years. The tests catch that.", lastAttempt(".end")),
      "proposal 3": () => follow("#attempts > :last-child"),
    });
    await press("#run-fix");
    await say("I may change one of my own files, but not the tests, and not what I'm allowed to do.");
    await recorded();
    await say("The second try breaks nothing. But read the last line. Nobody ever told me that.", "#pr-body .plus:last-child");
    await say("A test can't see that. A person can.", "#answer-fix");
    await type("#why-not", "The last line is not from me. Leave that one out.");
    await press("#reject");
    await recorded();
    await say("So I take that line out and prove everything again.");
    await press("#run-fix");
    await recorded();
    await press("#approve");
    await recorded();
    await say("My fix was approved 79 minutes after the mistake. Nearly all of that time went into test calls.", "#mistake .clock");
  }},

  {title: "Same call again", view: "call", starts: ["/call", 2], seconds: 51, tempo: 0.6, async play() {
    calls.choose();
    await say("Tamar calls again.", TAMAR);
    await press(TAMAR, CALLER);
    await press("#start", CALLER);
    await call({
      "skill late-fees": () => show("#actions .rule.trainer", 1800),
      "result waive_late_fee": () => show("#account", 1200),
    });
    await say("The question is the same, but now my answer is right.", "#account");
    await press("#right");
  }},

  {title: "The proof", view: "proof", starts: [], seconds: 21, async play() {
    await say("Did I really get better? I took 22 test calls that I had never seen.");
    await say("With only the handbook, I got 14 right.", ".stage-score:nth-child(1)");
    await say("After the recorded calls, I got 16.", ".stage-score:nth-child(2)");
    await say("And after my trainer's answers, I got 18.", ".stage-score:nth-child(3)");
    await say("Four still go wrong. They are listed here, too.", ".scores + .card");
    await say("That was my first day. Now it's your turn: look around, or call me yourself.");
  }},
];
