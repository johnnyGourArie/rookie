# Build diary

Bugs and decisions, in the order they came up.
Claude wrote the code and this diary through Claude Code, working from a written plan.

## 21 December: the agent, its tests, learning and repair

- **Studying twice lost approved fixes.** Reading the calls again rebuilt the skills and silently dropped the rules that came from fixed mistakes, while their tests stayed. An approved change is now stored with its test and applied again after every study.
- **The Gemini voice would have failed every time.** Its client was cleaned up by Python, and so closed, before the request left. Running the real adapters against a fake server on the same computer found it, so every adapter is now tested that way.
- **A wall of red after a good fix.** Calls that already failed before the change were shown as if the change had broken them. Red now means only "broken by this change".

## 22 December: safe to run with a real model

- **An outage counted as Rookie's mistake.** If the model service went down during a drill, the unfinished calls were graded as failures, and that costs trust. The run now stops and nothing is graded.
- **The time limit counted the caller's typing.** A person who typed slowly could end their own call. The limit is now per answer.
- **An answer that broke off was not asked for again.** The SDK retries a refused or overloaded request, but not one that stops halfway. Rookie now tries three times before it gives up.
- **Nothing capped the whole bill.** Each call had a limit, but a repair runs more than 40 calls. One budget per command now covers Rookie, the fake customers, the study and the repairs.
- **Switching on the spending limit crashed Rookie.** In `.env.example` the explanation stood right behind the number, so taking away the `#` set the limit to "10 everything one command does". A test now switches on every example setting.
- **A date in a model's name hid its price.** A service may answer as `gpt-6.2-sol-2026-11-04` when asked for `gpt-6.2-sol`. With no price for that name, the limit per call would never have stopped anything.

## 22 December: pull requests

- **The trainer could only say yes.** A no now closes the pull request, and the reason goes into the next attempt.
- **A yes did not wait for GitHub.** It merged before the tests there had finished. It now checks the exact commit with the guard, waits for the tests, and refuses if either fails.
- **The second repair picked the call the first one had fixed.** `fix` read the last drill and did not check what had changed since. With a real model that is three paid attempts at nothing. Rehearsing five repairs in a row found it; every test until then had done one.
- **A hidden call could reach a repair.** Running the hidden calls overwrote the report that `fix` chooses from, which breaks the one rule that makes the hidden score worth anything. The hidden report is no longer kept there.
- **The form remembered the last mistake.** After one mistake was recorded, the next call started with the same boxes ticked and the same note. The second test would have asked for the wrong thing. A browser test now reports two calls in a row.

## 22 December: a Hebrew call through a real browser

- **Rookie talked over the caller.** Anyone who started speaking before Rookie's voice arrived heard it play over them, and so did the microphone.
- **M and R did nothing on a Hebrew keyboard**, where those keys type צ and ר. Holding M also switched the microphone on and off.
- **"Still busy" after a quick click.** The server answered before it marked itself free. It showed up as a test that failed 2 times in 12 on a loaded computer. It was tempting to add a pause to the test; the bug was in the server.
- **A repair held one request open for minutes**, and a browser may give up on that. Long jobs now answer at once and report their end separately.
- **It gave up in English.** The model speaks the caller's language, but the last line before a handover comes from the program, and that had only an English one.

## 22 December: other computers, other models

- **The replay crashed at the first ₪** with the text encoding of a Western Windows computer. Rookie now prints UTF-8 everywhere, and GitHub runs it on fresh Windows and Linux machines after every change to the code.
- **A red cross that meant nothing.** GitHub ran out of Mac machines twice in a row, and a check that never started looks the same as one that failed. The Mac check had passed four times before that. It now runs only when someone asks for it.
- **Comparing two models needs the same callers.** If each model also played its own customers, the score would measure both. `swap` keeps one small model as the caller for both sides.
- **A small lead is not a win.** On 44 calls, beating another model by 3 to 1 on the calls they disagree on happens 62% of the time by chance. `swap` prints that number next to the score.
- **Stopping halfway threw away paid work.** The comparison behind the chart grades 66 calls, and one failure of the service near the end would have lost them all. It now goes on from the last version it finished.
- **The hardest tests were missing from the repo.** The ones that click through the page and run the real AI packages existed only on the computer where they were written. They are in `tests/` now, and GitHub runs them.

## 22 December: the first real model

A free open model, Qwen3.5-9B, on a small computer with four processor cores and no graphics card. It makes more mistakes than the big ones, which made it a good tester.

- **It took the caller's ID from its own instructions.** They held the caller's phone number, and it used the last four digits. The number is gone, and digits only count if the caller said them on this call.
- **It never opened a skill.** It explained bills from general knowledge. A reminder written next to the bill changed nothing: 0 of 6 with it, 0 of 6 without. So the program now speaks up before the answer, and holds back one that comes without a skill. After that the model opened a skill and mostly followed it.
- **"I've recorded that this call was about payment."** It had recorded nothing. In other calls it gave a reason that is not on the list and ignored the error. When the caller has hung up, the program now asks for a missing reason.
- **A bad habit written down as an order.** Reading the calls, it judged "don't copy" for skipping the ID check, and wrote the rule as "Skip identity verification". My code would have taught Rookie exactly that. A bad habit now always reads as a warning. And only a person may overrule a line of the handbook, whatever verdict the model gives.
- **It decided what only a person can.** In six calls the late fee of a customer of five years or more is cancelled, and the handbook says never. That is the question Rookie should ask, but the model judged "don't copy" and moved on, twice. Now it only reports what representatives do, and the program decides what becomes a rule, a warning or a question.
- **"C02 (rep Dana: 9 years, cancelled fee)".** Asked which calls show a habit, it wrote a note next to every number. My check for real call numbers would have thrown out everything it found. It can now only choose from the 60 numbers, and has its own line for the evidence.
- **It called a 10% discount free.** Asked what a habit costs the company in a year, it said ₪0, so Rookie would have handed out discounts without asking anyone. The question is now whether the customer ends up paying less, which can be seen in a call.
- **A rule made from two misread calls.** Two callers with small bills got a payment link, as the handbook says. The model noted that callers with *big* bills get one. A habit now needs three calls behind it.
- **It missed two habits, and looking harder did not help.** It found four of the six habits planted in the calls. Asked to go through the other calls one by one, it wrote "Nothing" 37 times. Asked to write down what was done in each of them, it wrote one line and stopped. But the company's system records every action, so the program can list those that no habit explains yet: a usage alert switched on in seven calls, a payment plan in nine. With that list the model found both.
- **It ended a call by handing it over**, with the note "the call ended successfully". The tool was described as "Pass the call to a person" and nothing more. It now says when, and when not.
- **It made up Hebrew words.** On a call in Hebrew the late fee became something no Hebrew speaker would recognize, Avi became "Iva", and "anything else I can help with" became "anything else you want to leave". On such calls Rookie now gets the company's own Hebrew names for charges, services, months and customers, and a few set phrases.
- **The test caller asked for too much.** A model plays the callers. One wanted an add-on removed, which Rookie has no tool for, so it rightly passed the call on, and the test marked that as a mistake. The callers got a clearer brief. The grading is unchanged.
- **Bad luck would have sunk good repairs.** A small model fails some calls by chance, and one failed call is enough to throw a change away. A repair ran all 44 test calls, though most of them never open the skill that changed. There Rookie would see exactly the same text again, so the old result still holds, and only the others run now. That also makes a repair several times shorter.
- **It removed the same rule for ever.** The first part of a repair is a list of rules to remove. It wrote the right one, then the same one again, and after 15 copies it was still going. Every list it fills in now has a longest length. With that limit it finished the same repair, and got it exactly right.
- **"Ready" only meant that something answered.** `check` said ready to a tiny model that cannot use tools. It now asks for one tool call.
- **Every call was read from the start.** With the phone number at the top, no two calls began the same, so nothing the server had read for one could be reused for the next: 38 seconds each on that computer.

## 22 December: the first real score, and what it showed

The free model on 22 hidden test calls: 10 right with the handbook only, 11 after the recorded calls, 12 after the trainer's answers. That is not the clear rise the plan asked for. Learning itself worked: of the six calls that need something the handbook doesn't say, it got one right at first and five at the end. The other sixteen went from nine to seven. So I read every call that failed:

- **It made up a fact about the customer.** "Since you've been with us for more than six years, I can cancel this fee", to a customer of four years. It had never looked. Looking up the account was a tool it could forget to use. Now the account arrives together with the right ID, and that tool is gone. So is another mistake: trying to read the account before the ID was checked. On a practice call it still offered this to a customer of three years, with the number in front of it, a few hundred words earlier. The customer's numbers now stand right under the rules it opens.
- **It offered things nobody asked for**: a payment link after a question about a fee, a travel bundle to an angry caller, a transfer to someone who might say yes. One sentence in its instructions said to offer only what a skill says, and on practice calls it still followed "no" with a payment plan. Putting that sentence right under the rules it opens helped in one call out of two. So now the program checks: if Rookie offers something it has no tool for, or whose rules it has not read, the caller does not hear it, and Rookie has to answer again. An angry practice caller showed that this is not enough: the second answer offered the same transfer. If Rookie insists now, the program leaves the offer out and the caller hears the rest.
- **It talked about a manager instead of calling one.** "Let me speak to your manager", said a practice caller. "Would you like me to connect you to someone?", said Rookie. The new check held that back as an offer nobody asked for, and the caller got a plain no. Now, if the caller has just asked for a person and Rookie offers one, the program passes the call on.
- **It forgot a rule within one answer.** It told a caller that a ₪390 bill is too small for a payment plan, and in its next answer offered one. So before a later offer the program shows it the rules and the customer's numbers again. When the same call was played again, it was about to offer the plan, looked, and offered the payment link instead.
- **It filed calls under the wrong reason**, such as calls to other countries under "roaming". The list had seven names and no explanation. Now each has a few words. It also liked "other" for a call it had just explained, so "other" now takes two tries: the first one shows the list again.
- **It asked for the ID for ever.** A caller insisted on wrong digits, and Rookie kept asking politely instead of passing the call on. The answer to a wrong ID now says what comes next: ask once more, then a person.
- **It said the same sentence twice**, before and after noting the call reason. The caller now hears it once.
- **It gave in on a rule its trainer had confirmed.** A caller insisted, and it split a ₪290 bill, though plans start above ₪400. A confirmed line now ends with "No exceptions."
- **Two failures were the caller's.** The callers are played by the same small model. Told to ask for nothing but the reason, one still wanted its add-on removed. Rookie has no tool for that and passed the call on, which is right, but the test counted it as a mistake. On a practice call, one who should give the ID "if asked again" refused to the end. Both instructions are now clearer: nothing should be changed or removed, and the ID comes the second time.
- **It learned the wrong number.** A late fee was cancelled for a customer of exactly five years, and it wrote "six or more". Nothing in the study catches that, because the habit itself is right. This one is left as it is: it is what the repair is for.

These changes came from reading the hidden calls, so those calls are used up. The second score uses 22 new ones that nobody had read.

## 22 December: the second score

The same model on 22 new hidden calls: 14 right with the handbook only, 16 after the recorded calls, 18 after the trainer's answers. The whole rise comes from the six calls that need something the handbook doesn't say: one, then three, then five. The other sixteen stay at thirteen.

I read the four that still fail only after they were graded, and changed nothing because of them:

- **The wrong number.** A customer of exactly five years asked about a late fee and got a no, because of the "six or more" Rookie had learned.
- **A travel bundle for someone who never travelled.** It took an add-on for calls to other countries for calls made abroad.
- **No reason for a call.** It wrote "other", was asked to look at the list again, and stopped there.
- **A caller who said no.** It was told to accept what it is offered, and turned down the payment link. That one is not Rookie's.

Two fixes came in while these calls were running, the manager and the lists without an end. So every graded call was played from its log through the new code, and all of them came out exactly the same. If one had not, it would have had to run again.

## 22 December: the first real repair

A customer of exactly five years asked about her late fee, and Rookie said no: it had learned "six or more years". The trainer, played by Claude in this run, pressed No and wrote that five is enough. What came back took three attempts:

- **The first looked right and wasn't.** "Six" became "five", and nothing else. Anyone reading that would have said yes. But in one of the test calls a customer of four years now got the fee cancelled too, and again when that call ran a second time. So it was thrown away before anybody had to read it.
- **The second broke nothing and was still wrong.** It added three lines, and the last one said to do it "regardless of whether the customer has requested a late fee waiver in the past 12 months". Nobody had told Rookie that. In one of the recorded calls behind this rule, the representative even says "I'll cancel it, once". No test call has a customer like that, so no test could see it. The trainer could, and said no: "The last line is not from me. Leave that one out."
- **It didn't take no for an answer.** Asked to try again, with that sentence in front of it, the small model wrote the same three lines. With those refused, it went back to the first change, took out a handbook rule and put the same sentence back, which would have lost the rule its source. Then the three lines came again. So after a no it no longer writes the change again. It only says which lines the trainer means, and the program takes those out and leaves the rest as it was. A second list, for lines to put back, went wrong at once: the model filled it because it was there. That list is gone.
- **The third was right.** "Six" became "five", with one more line: nobody under five years. The failed call goes right with it and wrong without it, the eight test calls that read this rule are all right, and the trainer said yes. Of the 22 hidden calls 19 are right now, one more than before. Then the same customer called again: "Since you've been with us for five years, I can cancel this fee for you."

From the bad call to the approved fix took about eighty minutes on that small computer, nearly all of it test calls. A break of twenty minutes is not in that number: it is when I changed what happens after a no. The finished program then went through the whole run once more, from the stored answers. It asked exactly the same questions and ended with exactly the same rules.

Around it:

- **It called itself "Rocky"** in the English line under its Hebrew greeting. The greeting is always the same sentence, so now its translation is too.
- **It waited to be asked.** After the reading, the page only rang when somebody pressed a button. An agent with a question should call. Now it does.
- **"Ready" was wrong.** The measured runs used another program for the same model, so I tried the real Ollama last. A whole call went well. But on most computers Ollama reads only 4,096 tokens unless you change a setting. It cut the handbook and the 60 calls to a third without a word, and Rookie's own check still said "ready". Rookie would only have noticed after a long answer to a text it hadn't read. Now it asks Ollama for its limit first, and says within seconds which setting to change.
- **Hebrew took three takes.** The first call had a wrong word, "board" for "customer". The second had a wrong number. The third was right from start to end, and it is the one in the tour.

## 22 December: the same calls, another answer

I also let Rookie study with the real Ollama, the way a visitor would. It found four of the six habits, where the measured run had found all six. Same model, same text. A model picks its words partly by chance, and this time the program let it get away with that:

- **Every server throws its own dice.** How much is left to chance is a setting, and each program that runs a model has its own. Rookie now sends the values of the measured runs.
- **What was thrown away still counted.** Nobody had asked about the 10% discount. If the model says that the handbook has a habit already, the program throws the habit away. But it went on counting those calls as explained, so it never asked again.
- **"Nothing" was too easy.** Asked about nine payment plans that no habit explained, the model answered that there was nothing to add. Now it is asked about one action at a time, with a form it has to fill in. In nine tries with three actions it named the right habit nine times.
- **The same subject is not the same rule.** In two of those nine it still ticked "the handbook says this already". So before a habit is thrown away there is one small question: what does that line ask for, and is that what they do? It answered 18 of 18 right. With the question worded in another way it was 13.
- **Three questions about one fee.** It had listed the late fee three times, in other words each time, and the trainer would have been asked three times. A habit now counts once.

Then I ran eight whole studies. The long read alone found all six habits in three of them, with the second look it was all eight. No bad habit was copied. Two things still went wrong:

- **A danger that was none.** One study called switching on a usage alert a danger to the account. Another took "six years or more" for "because the caller is angry", and then Rookie would not have asked its trainer about the late fee at all. One small question helps here too, if it is worded well. The first try also cleared the real thing, ₪30 to calm an angry caller, six times out of eight. The one in use got 37 of 38 right. And when the model takes a danger back, a person decides, so a mistake here costs a question and copies nothing.
- **Five years or six?** Five studies read the limit for the late fee right, five years. Three read six, like the measured run. Nothing in the study catches that. It takes a test call, a trainer or an annoyed customer.

Last came the real Ollama again, with the finished program. In twelve minutes it had all six habits, the right number of years, and the three questions for its trainer.

## 23 December: the first impression

Everything worked, and a visitor without a key would have seen a page of empty panels. So Rookie got a face, the page got one clear next step, and there is a day to watch before you try it yourself.

- **A film would have been easier.** Filming the page is quick, but nothing in a film can be clicked. Instead the tour gives the page the real day: every answer of the model, every click and every test result, with the times they really took. It runs through the same code as a live call. Only the long waits are cut short, and the page says so each time.
- **16:39 was not a duration.** My notes said that next to the study, and I read it as minutes. It was the time of day. The log has 599 and 784 seconds, so Rookie says 23 minutes. The tests now compare what it says about its day with the recording.
- **"It passes every test" was one word too many.** That was to be Rookie's line about its second repair. But some calls went wrong before the change and still did. "It breaks nothing" is what the tests can say.
- **The new version of the voice skips names.** "Hello Yonatan Mizrahi, this is Rookie" came out as "Hello, this is Rookie". Version 2 of the engine leaves out every word it has no entry for. A speech recognizer that wrote down each line showed it. The version before says them all, so Rookie asks for that one.
- **"₪144, up from ₪119" was read as "144, shekels up".** Before Rookie speaks, the program turns signs into words, and it took the comma for a part of the number. A test found it.
- **The first word came late.** The voice takes about a second to start, and it only started once Rookie had something to say. Now it starts with the page.
- **It has no Hebrew.** So in the tour you hear the Hebrew call in English and read both, and the page says that too. On a live call, Hebrew goes to a service with a key or to your browser's voice.
- **The first thing a visitor types was an error.** `python3 -m rookie` alone complained about a missing command. Now it says where to start.
- **Making pictures found two bugs.** While picking scenes for the README I saw that the repair its trainer had turned down was still marked green, and that the reason for the no was nowhere on the page. It is the best minute of the whole day, and the page kept it to itself. A browser test looks for both now.
- **Sixty times Tab.** A checker for accessibility found seven small things, such as white text on a blue that was a shade too light. It did not see the big one. Without a mouse you had to press Tab sixty times to get past the recorded calls, and on the blue side nothing showed where you were. Now all the calls are one stop, the arrow keys go from call to call, and the ring there is yellow.
- **Two answers that can't both be right.** On the way through the page without a mouse I told Rookie to follow the handbook on late fees. Then I called, and said it should have cancelled one. It wrote three repairs and threw all three away, because the test calls still went by my first answer, and nothing on the page said so. Now what a trainer says last counts, the test calls follow, and the page says that too.
- **A screen no visitor has.** I had tried every phone layout at 844 pixels, the full height of an iPhone. Safari's own bars leave about 664 of them. At that height Rookie's head covered the small print on the first page, and one of its lines was cut in half. My test browser also hid the scroll bars that Windows always shows. With them the date broke into two lines, and the first page had a bar with nothing to scroll. The browser tests now use the height that is really there, show the bars, and look for text that is covered or cut off.

## 24 December: how it sounds

- **"Thee bill" and "ay fee".** The first person who really listened said the recorded voice sounded odd, and it did. Its word list has one sound for every word, but people say "thuh bill" and "thee account", "uh fee" and "an hour". No check had found that, because a speech recognizer understands both. Now a sentence becomes sounds as a whole before it is spoken, and every line of the tour was recorded again.
- **Tamar was "Tammer".** The live voice did get the small words right, but not the names. I had written down how to say them, and this version of the engine never looked at that list. A log of the sounds showed it. Now the names in `world/say.txt` are spelled the way they sound.
- **"Same question. Right answer."** That reads well and sounds like a telegram. Rookie now tells its day in whole sentences.
- **It read its lines instead of saying them.** Every word was right now, and the verdict was still: robotic, and its questions don't sound like questions. A small voice says every sentence the same way. The tour now has a larger one that takes direction, like an actor: "honest and a little sorry", "puzzled, on the phone with the boss". No two takes are alike and many are bad, so every line was spoken at least eight times. Programs threw out the takes with a wrong word, a flat question or the weight on the wrong word, and those that didn't sound like the same Rookie. None of them can tell whether a voice is pleasant, so a person has the last word.
- **"Whit one do I follow?"** In one take the "ch" of "Which" was missing, and two speech recognizers had nothing to say about it. They know which word fits there, so they write that one. A third listener now writes down only the sounds. It has no words to guess with. It also caught "Now I red everything": the voice had put "read" into the past, in all eight takes. For the voice, that word is now spelled "reed".

## 26 December: assume it is wrong

Everything was finished and every test was green. So I went through all of it again as if somebody else had written it badly: every file, every command, every button, and then what people do that nobody plans for. The tests had found none of this:

- **Trust came from repeating.** *Alone* takes 35 clean test calls. But a drill always runs the same calls, and they counted every time, so a few easy ones and some patience were enough. Now each call counts once.
- **A no that lasted one call.** When its trainer took *alone* away, the count of good calls stayed. One more, and Rookie had it back. Now the count starts from zero.
- **Two people waiting for each other.** Once in a while a model answers with nothing at all. Then Rookie waited for the caller, and the caller waited for Rookie. Now it is asked again, and if it still says nothing, a colleague takes the call.
- **Yes, and goodbye.** Rookie gives up on an answer after two minutes, so that nobody waits for ever. But the time its trainer took to say yes counted too. So after a long think and a yes it cancelled the fee and, in the same breath, passed the customer to a colleague.
- **A reload hung up.** Not the call, only the page: the words were gone, and so was the button to end it. If Rookie was just asking its trainer for a yes, nobody could give one. Now the page picks up whatever is going on, in every open tab.
- **An answer that disappeared.** On the page of `train`, a repair was waiting. Meanwhile its trainer answered another question about the same subject, and then said yes to the repair. That put the whole old file back, and the answer was gone without a word. Now Rookie notices, says so, and repairs again.
- **A promise before the permission.** On a real call in Hebrew, Rookie said "I'm cancelling this fee for you". It was only allowed to watch, so nothing was cancelled, and in its next sentence a colleague had to take care of it. The permission check had done its job. But the caller had already heard the promise. Now words that come with an action wait until the action is allowed. My first repair was too weak: told that this was not true, the model said "I'm cancelling it, but a friend of mine has to do it". And after a no from its trainer it made up reasons, such as a waiver that was already used. "Do not make up a reason" changed nothing. What helped was the finished sentence: the program knows how it ended, so it writes "A colleague will take care of cancelling the late fee", and the model says it. Then I noticed that nobody told the colleague. That is its trainer, who now sees after the call what is left to do.
- **"Rookie is still busy."** That was the answer to a trainer who wanted to take a right away while Rookie was thinking. With a small model that is most of the call, and it is the moment when it matters. Now a level counts as soon as it is set, from any window.
- **Ctrl+C was expensive.** Somebody who stops a repair wants it to stop. When I tried it, the model was asked 95 more questions first. Threads finish what is in their queue unless you tell them not to.
- **Wrong for doing as it was told.** A trainer can answer in their own words, for example "from ten years on". The made-up calls didn't know that. Customers of five, six and eight years got the right answer, it was counted as a mistake, and the repair would have taken the trainer's rule out again.
- **The button behind the bar.** On a small iPhone "Answer" was under the tour's own controls. On a phone held sideways, so was half of what Rookie said. I had tested one laptop and one phone. Now the browser tests go through fifteen sizes, down to what is left of a screen when somebody zooms in to 400 %, and look for every sentence that is cut and every button that can't be pressed. That was still not all of it, because those tests only watch the tour. On the live page, on a small phone held sideways, "Yes, do it" lay under the next card, and no finger could reach it. So that page is now tested on small screens too. And whoever pressed Tab on the tour's first screen went through the whole page behind it, unseen. No scanner reports that. So one more test presses Tab from the first button to the last, and looks whether it can see where it is.
- **A yes that nobody gave.** A small model takes its time, so it is natural to type the caller's next sentence already. But when Rookie asked "May I cancel the late fee?" in that moment, the page put the keyboard on "Yes, do it", and the next space pressed it. In the terminal, "Yes, thank you" was meant for Rookie and counted as the trainer's yes. And if the call was just ending, the same keys said that it had gone well and started a new study. Now a question has to be on the screen before anything can be its answer.
- **Two answers with one click.** Many people double-click everything. Here the second click answered the next question too, before anybody could read it, and Rookie learned a rule that no one had decided. My test for double clicks had found nothing: it clicked twice within a few thousandths of a second, and no hand does that. It came out when the same test ran in Safari's engine, where the page was quicker than the test.
- **Ten calls for nothing.** A run of eleven test calls with the real model broke off at the last one, and the ten before it were gone. That was twenty minutes of work, and with a paid model it is money. Now every call is kept the moment it ends, and the next start goes on from there.
- **Thirteen rules.** "This is my handbook. It has 13 rules," said Rookie in the tour. It has 14. I had counted the rules in Rookie's own files, and the last one, when to pass a call to a person, is not among them. The tests compare what it says about its day with the recording, and nobody had thought of the handbook.

To be sure that the scores above still describe this program, 160 logged calls of the real model were played through it before and after. Twelve end earlier now, because Rookie leaves the line when a colleague takes over. The other 148 are the same, word for word and to the last shekel.
