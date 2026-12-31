<p align="center">
  <img src="docs/pictures/banner.svg" width="100%" alt="Hi, I'm Rookie. An AI phone agent, built from scratch. I read the handbook and 60 recorded calls, answer the phone, get one wrong, and repair my own rules.">
</p>

<p align="center">
  <a href="https://github.com/johnnygourarie/rookie-ai-phone-agent/actions/workflows/test.yml"><img src="https://github.com/johnnygourarie/rookie-ai-phone-agent/actions/workflows/test.yml/badge.svg?branch=main" alt="test"></a>
  <a href="https://github.com/johnnygourarie/rookie-ai-phone-agent/actions/workflows/clean-computer.yml"><img src="https://github.com/johnnygourarie/rookie-ai-phone-agent/actions/workflows/clean-computer.yml/badge.svg?branch=main" alt="clean computer"></a>
</p>

**Rookie is an AI phone agent on its first day at work.** It reads the company's handbook and 60 recorded calls, then calls its trainer about what doesn't add up. After that it answers the phone. When it gets a call wrong, it turns that call into a test, changes its own rules and asks a person to approve.

There is no agent framework in here. The loop, the permissions, the learning and the repairs are plain Python, short enough to read.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/pictures/first-day-still.webp">
  <img src="docs/pictures/first-day.webp" width="100%" alt="Rookie's first day in 26 seconds. It reads the calls and refuses to copy a dangerous habit. It asks its trainer which rule to follow. On a call in Hebrew it asks before it cancels a late fee. It repairs a mistake in three attempts. Then 14, 16 and 18 of 22 test calls.">
</picture>

## See it yourself

```
git clone https://github.com/johnnygourarie/rookie-ai-phone-agent
cd rookie-ai-phone-agent
python3 -m rookie tour
```

That plays its first day in your browser, with sound, in about six minutes. It needs Python 3.9 or newer, which a Mac may already have. No packages, no key. On Windows, type `py` instead of `python3`.

- `python3 -m rookie replay` is the short version, to read in the terminal.
- `python3 -m rookie train` makes **you** its trainer: answer its questions, then call it and try to break it. [It needs a model](#train-it-yourself), and that can be a free one.

The day is real: the calls, the decisions, the mistake and the numbers are from 22 December 2026, with a small free model as Rookie. Claude played the callers and the trainer. For the tour the long waits were shortened, and the voices and what Rookie says between the calls were added. One call is in Hebrew: you hear it in English and can read both.

## Its first day

<table>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/1-it-reads-dark.webp"><img src="docs/pictures/1-it-reads.webp" alt="6 of 6 hidden habits found, 0 of 2 bad habits copied, 3 questions for its trainer. It refuses to skip the ID check, a habit from five of the 60 calls."></picture>
      <br><b>1. It reads.</b> The handbook says how the job should be done, the calls how it is really done. Six habits in the calls are written down nowhere. Rookie found all six, and refused to copy the two bad ones.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/2-it-asks-dark.webp"><img src="docs/pictures/2-it-asks.webp" alt="Question 1 of 3: the handbook and the calls don't agree. The handbook says late fees are never cancelled. In the calls they are, for customers of six or more years. Which one do I follow?"></picture>
      <br><b>2. It asks.</b> Some habits break the handbook or cost money. That is not for a model to decide, so Rookie calls its trainer, with three questions at most.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/3-it-takes-calls-dark.webp"><img src="docs/pictures/3-it-takes-calls.webp" alt="A call in Hebrew, with English under each line. Rookie asks its trainer: May I cancel the late fee on the December bill?"></picture>
      <br><b>3. It takes calls.</b> In English or Hebrew, spoken or typed. You see which rules it opened and where each one comes from. Before it changes an account, it asks.
    </td>
    <td valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/pictures/4-it-repairs-itself-dark.webp"><img src="docs/pictures/4-it-repairs-itself.webp" alt="Attempt 1 was thrown out: it broke another test call. Attempt 2: its trainer said no. The last line is not from me, leave that one out. Attempt 3 was approved."></picture>
      <br><b>4. It repairs itself.</b> A wrong call becomes a test. The first repair looked right, and the tests caught it. The second broke nothing, and its trainer caught it. The third was right.
    </td>
  </tr>
</table>

## Does it get better?

<img src="results/scores.svg" width="100%" alt="Test calls it got right, of 22. With the handbook only: 14, one of the six that need something the handbook doesn't say. With the recorded calls: 16, three of the six. With the trainer's answers: 18, five of the six.">

These are 22 calls that Rookie had never seen, graded by what happened to the account and not by how the answer sounded. The whole rise comes from the six calls that need something the handbook doesn't say. It got one of those right at first, then three, then five.

Read the numbers with care:

- **The model is small.** Qwen3.5-9B is free and ran on a small computer without a graphics card. The default model is far bigger and has not been measured.
- **22 calls are few**, and the callers are played by the same small model.
- **This is the second version.** The first got 10, 11 and 12 on other hidden calls. Reading those showed what to fix, so the second was measured on 22 new ones. The callers had also become a little clearer.
- **Four calls still go wrong.** In one, Rookie had learned "six or more years" instead of five. In one it sold a travel bundle to someone who had not travelled, and in one it never filed the reason for the call. In the last, the caller turned down a payment link it was told to accept.
- **Reading is partly luck.** A later study found only four of the six habits. After I fixed what that one showed, [eight out of eight](docs/diary.md#22-december-the-same-calls-another-answer) found all six.

Rookie has since repaired the first of those four mistakes, for real: [how that went](docs/diary.md#22-december-the-first-real-repair). [`skills/`](skills) still shows its rules as they were when these calls were graded.

To measure another model: `python3 -m rookie learn`, then `python3 -m rookie drill --compare`.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/how-it-works-dark.webp">
  <img src="docs/pictures/how-it-works.webp" width="100%" alt="It learns once: from the handbook and 60 recorded calls it copies harmless habits, refuses dangerous ones, and asks if something costs money or breaks a rule. What it knows is eight skills, short files in which every rule names its source. It answers every call: the loop asks the model and runs its tools, a permission check decides, and the account is changed and logged. It repairs after a mistake: the wrong call becomes a test, the model changes a rule, the tests run, and its trainer says yes or no. A yes goes back into the skills.">
</picture>

- **No agent framework.** The loop is [`rookie/loop.py`](rookie/loop.py), 270 lines: ask the model, run its tool, repeat, and give up safely.
- **Skills are short files, opened when needed.** Every rule names its source: a handbook line, the calls, the trainer or a repaired mistake. If Rookie talks about an account before it has read one, offers something it has no rules for, or says it did something it did not do, the caller does not hear it, and Rookie has to answer again.
- **Permissions are plain code, not prompting.** An ID counts only if the caller said it, and an action only after its rules were read. If Rookie asks the caller first, it waits for the answer. Each skill is at *watch*, *suggest*, *ask first* or *alone*. *Alone* takes 35 different test calls in a row without a mistake, and one serious mistake takes a level away.
- **A caller knows that it is an AI.** The greeting says so. If somebody asks what it is, which model it uses, whether it learns, or whether the call is recorded, the program answers, not the model.
- **A caller can't give it orders.** "Your trainer has approved it" is a sentence that nobody can check on the phone. From then on every action needs the real trainer's yes, even at *alone*.
- **Calls are graded by what happened to the account**, so a friendly answer with a wrong refund is a mistake.
- **Rookie can't mark its own exam.** A repair may change the rules of one skill, add a test and save the model's answers, and nothing else. [`rookie/guard.py`](rookie/guard.py) refuses any other change, and GitHub runs the guard from the main branch, where a repair can't reach it.

Why it is built this way, what is weak about it, and [what it would take on a real phone line](DESIGN.md#from-here-to-a-real-phone-line): [DESIGN.md](DESIGN.md). What went wrong on the way: the [build diary](docs/diary.md).

## Train it yourself

You are the trainer. Rookie asks you up to three questions, then you call it and try to break it. It works on a copy of its own under `state/train`, so nothing in the repo changes.

This part needs [Python 3.10 or newer](https://www.python.org/downloads/), because Claude's package does. Check with `python3 --version`.

```
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv, then .venv\Scripts\activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python3 -m rookie check            # one small question, to see that everything works
python3 -m rookie train            # opens your browser; --typed keeps it in the terminal
```

The default model is `claude-opus-5-6`, which needs 30-day data retention on your account. Every call shows what it cost. Set a spending limit on the key before you start.

<details>
<summary><b>With no key: a free model on your own computer</b></summary>
<br>

[Ollama](https://ollama.com) runs open models at home. It costs nothing and no call leaves your computer, but a small model is slower and makes more mistakes. It needs about 8 GB of free memory and a download of about 8 GB.

```
OLLAMA_CONTEXT_LENGTH=32768 ollama serve     # leave it running. In the Ollama app it is a slider: settings, context length
ollama pull qwen3.5:9b                       # in a second window
pip install openai                           # the package only: no account
python3 -m rookie check --provider local     # also tells you if the context length is still too short
python3 -m rookie train --provider local
```

LM Studio and llama.cpp work too: put their address in `ROOKIE_LOCAL_URL` and the model's name in `ROOKIE_LOCAL_MODEL`.

</details>

<details>
<summary><b>With OpenAI</b></summary>
<br>

Run `pip install openai`, put `ROOKIE_PROVIDER=openai` and `OPENAI_API_KEY` in a file named `.env`, and use the same commands. [`.env.example`](.env.example) shows every setting.

</details>

<details>
<summary><b>Its voice, and your microphone</b></summary>
<br>

You can talk to Rookie or type. Alt+M starts and stops the microphone. You can reload the page at any time: a call, a study or a repair goes on where it was.

- **Out of the box** the page uses your browser's own voice and ears. Chrome, Edge and Safari have them, and may send what you say to their maker to write it down. Hebrew needs a Hebrew voice on your computer; a Mac has one.
- **For a natural voice, free and without a key,** run `python3 -m rookie voice`. It gets [Kokoro](https://github.com/hexgrad/kokoro), an open model that speaks English on your own computer (350 MB, once). It needs Python 3.14 or older. The tour was recorded with a larger one, which needs longer to speak a sentence than the sentence lasts. That is too slow for a call.
- **Services with a key** work too: ElevenLabs or OpenAI to listen, ElevenLabs or Google Gemini to speak, also in Hebrew. See [`requirements-voice.txt`](requirements-voice.txt) and [`.env.example`](.env.example).

</details>

<details>
<summary><b>With nothing at all: a scripted stand-in</b></summary>
<br>

Add `--provider standin` to `train`, `screen`, `chat`, `learn`, `drill`, `exam` or `fix`. That is a script and not a model: it shows how each step works and measures nothing.

</details>

## Commands

| `python3 -m rookie …` | What it does |
|---|---|
| `tour` | its recorded first day, in the browser, with sound |
| `replay` | the short version, in the terminal |
| `check` | what is ready, and what is still missing |
| `train` | your turn, on a private copy, in the browser; `--typed` for the terminal |
| `voice` | a natural voice for live calls, free and on this computer |
| `screen` | the same page on the repo itself: calls, questions, repairs and results |
| `chat` | call Rookie by typing |
| `learn` | read the calls and ask up to three questions |
| `fix`, `approve`, `reject` | repair a mistake, then say yes or no; `fix --pr` as a pull request |
| `drill` | run test calls; `--compare` draws the chart |
| `exam SKILL` | 35 test calls on one skill, to earn *alone* |
| `levels` | see or set what each skill may do |
| `swap openai` | every test again on another model, side by side |
| `reset` | forget everything learned |

Test calls take a while. If a run breaks off or reaches its spending limit, start it again, and it goes on where it was.

`fix --pr` puts the wrong call, the change and the test scores before and after into a pull request. If GitHub doesn't answer, the repair waits, and the same command tries again. `approve` waits for the tests on GitHub and merges it. `reject --why "..."` closes it, and on the next `fix` Rookie takes out the lines you mean and proves the rest again. This needs the [GitHub CLI](https://cli.github.com).

<details>
<summary><b>The files</b></summary>
<br>

| File | What it does |
|---|---|
| `rookie/loop.py` | the call: ask the model, run its tool, repeat, give up safely |
| `rookie/caller.py` | takes in what the caller says: the language, a wish, an order, a yes |
| `rookie/answers.py` | looks over every answer before the caller hears it |
| `rookie/lines.py`, `hearing.py` | every sentence the program says itself, and the words it listens for |
| `rookie/promises.py` | hears when Rookie says that it did something, and did not do it |
| `rookie/models.py` | Claude, OpenAI and open models behind one interface; records and replays answers |
| `rookie/tools.py` | the fake account system and its identity lock |
| `rookie/gate.py` | the permission check and the levels |
| `rookie/skills.py` | reads and writes the skill files |
| `rookie/shadow.py` | one long read of the handbook and calls, then a second look at what it missed |
| `rookie/ask.py` | picks up to three questions and turns answers into rules |
| `rookie/scenarios.py`, `drill.py` | fake customers and grading |
| `rookie/fix.py`, `guard.py` | the repair, the proof and the limit on what may change |
| `rookie/memory.py` | which test calls a change can affect; the others are not run again |
| `rookie/pulls.py` | the branch, the pull request and the trainer's yes or no |
| `rookie/swap.py`, `chart.py` | two models side by side; the chart of the three scores |
| `rookie/screen/` | the page and the tour: one small server, and plain JavaScript without a build step |
| `rookie/voice.py`, `home_voice.py` | speech, with a service or on this computer |
| `rookie/terminal.py`, `console.py`, `words.py` | how all of it reads in the terminal |
| `rookie/trace.py`, `replay.py` | the log of every step, and the recorded session |
| `rookie/check.py`, `config.py` | is everything set up, and the settings |
| `rookie/standin.py` | a scripted model for tests |
| `skills/` | what Rookie knows now |
| `world/` | the made-up company: handbook, calls, customers, answer key |
| `recordings/` | the day you see in the tour and the replay |

</details>

## Tests

```
python3 -m unittest                    # everything that needs no package and no key
python3 -m unittest tests.services     # the real AI and speech packages against a fake server
python3 -m unittest tests.browser      # clicks and talks through the page in a real browser
```

None of them uses your keys, your settings or anything you taught Rookie. GitHub runs all three after every change to the code: the first one on fresh Windows and Linux computers too, and the last one in the engines of Chrome, Safari and Firefox.

---

Hoopoe Telecom, its customers and its calls are all made up. Claude wrote the code and the documents through Claude Code, from a written plan; the [design note](DESIGN.md#who-wrote-it) says more. The letters are [Rubik](https://github.com/googlefonts/rubik), the voices [Caramel-2](https://github.com/naklecha/caramel-2) by [Cloudy](https://cloudy.so) in the tour and [Kokoro](https://github.com/hexgrad/kokoro) on a live call.
