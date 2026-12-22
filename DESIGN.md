# Design

## No agent framework

The task was an agent from scratch. Much of an agent is the program around the model: the loop, what the model may see, what it may do and how you know it did it right. Those are the parts worth reading here, and a framework would hide them. The provider SDKs already handle retries and streaming.

## One long read, not retrieval

The handbook and all 60 calls fit in one request, so the model can compare any call with any rule, which is what finding a clash needs. A search index would add code and lose whatever it did not retrieve. With 60,000 calls this stops working: you would read in batches and merge the findings.

## Skills

Eight short files. The model sees their names and descriptions and opens one when it needs it. Each rule carries its source, so the screen can say where any behaviour came from, and a diff shows exactly what a repair changed.

## Permissions

`gate.py` looks at the action's name and the skill's level, so nothing the model writes changes the answer. The identity lock is separate, in `tools.py`: account tools refuse until the caller is verified.

A skill moves up after clean test calls in a row. *Alone* takes 35: with 35 of 35, the exact 95% confidence interval starts at 89.997%, so "about 90% reliable on calls like these". Test calls are narrower than real customers, so read that number with care. Trust is stored with the model that earned it, and a new model starts again.

## Repair

1. The failed call becomes a test.
2. The model proposes a change to one skill.
3. The failed call runs first, then every past mistake, the visible test calls and the hidden ones. A failing call runs once more, because a model can stumble.
4. If a call that passed before now fails, the change is thrown away. The model is told which visible calls broke, but only how many hidden ones.
5. What survives goes on a branch, and a person approves it.

The guard stops a fix from touching tests, grading or permissions. It is a check in CI, so it is only as strong as the repository's settings: protect `main` and require a review.

## Voice

Speech to text and text to speech are separate services around the same loop as typed words. A single speech-to-speech model would answer faster, but the skill it used, the permission check and the log would be harder to see and test.

## Fallbacks

With Claude, Rookie asks for server-side fallbacks: if the model declines a request for policy reasons, the API retries it on another model, and the log records which one answered.

## What goes as models improve

- The second run of a failing test call, and the retry of a malformed tool call.
- Splitting the rules into eight skills. With cheaper context the whole rule book could go into every call. The files would stay, for their sources and small diffs.
- Ranking questions by calls × money × risk. A better model could choose them itself.

What stays however good the model gets: the identity lock, the permission check, the guard, the tests and a person approving changes. Those are about trust, not ability.

## What is weak

- The company and its calls were written for this project, with six habits planted in them. Finding those is far easier than finding habits in real recordings.
- Test callers are scripts or a small model, not people.
- There are two calls of each kind, so the scores are coarse and one unlucky answer shows.
- Hidden test calls come from the same generator as visible ones. They catch a fix that memorizes a call, not kinds of calls nobody thought of.
- Grading looks at account changes and the logged reason. A rude or wrong sentence passes.
- The tests take the trainer's answers as the truth. The third bar of the chart shows whether Rookie applies what it was told, not whether the trainer was right.
- Changing the skills by hand, or with `reset`, can leave saved answers that no longer match; CI then fails until they are recorded again.

## Things that went wrong while building

- Studying the calls again silently dropped rules that came from fixed mistakes, while their tests stayed. An approved change is now stored with its test and reapplied.
- The Gemini voice would have failed on every request: its client was garbage-collected, and so closed, before the request left. Running the adapters against a fake server on localhost found it.
- After a good fix the repair screen could show a wall of red, because the second run of calls that were already failing replaced the first. Red now means only "broken by this change".

## Who wrote it

Claude, through Claude Code, wrote the first version of the code, tests, documents and practice company from a written plan.
