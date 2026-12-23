# Rookie

Two candidates are applying. One of them is written in Python.

**Video:** not recorded yet.

Rookie is an AI agent on its first day at Hoopoe Telecom, a made-up phone company.
It reads the handbook and 60 recorded calls, then calls its trainer about what doesn't add up.
When it gets a call wrong, it turns that call into a test, edits its own instructions and asks a person to approve.

```
python3 -m rookie replay
```

That plays a saved session: a call on day one, the reading, three questions to the trainer and the same call again.
It needs Python 3.9 or newer, which a Mac may already have, and no packages or API key. On Windows, type `py` instead of `python3`.
The answers are real. They come from the small free model in the results below, and only the waiting is left out.

## Results

Measured on 22 December 2026 with a free open model, Qwen3.5-9B, on a small computer with no graphics card. It is far smaller than the default model, which has not been measured. Every call was real: nothing here comes from the scripted stand-in.

![The same 22 test calls, graded with three amounts of knowledge. The whole table is below.](results/scores.svg)

| What Rookie knew | Hidden test calls it got right | Of the 6 that need something the handbook doesn't say |
|---|---|---|
| the handbook only | 14 of 22 | 1 |
| + the 60 recorded calls | 16 of 22 | 3 |
| + the trainer's answers | 18 of 22 | 5 |

The whole rise comes from the calls that need teaching. In the recordings Rookie found all six planted habits and copied neither of the two bad ones. A later study found only four. After I fixed what that one showed, [eight out of eight](docs/diary.md#22-december-the-same-calls-another-answer) found all six. It asked its trainer about the three that go against the handbook or cost money. What it knows after that is in [`skills/`](skills), each rule with its source.

Four calls still go wrong. In one, Rookie had learned the wrong number: "six or more years" instead of five. In one it sold a travel bundle to someone who had not travelled, and in one it never filed the reason for the call. In the last, the caller turned down a payment link it was told to accept: the same small model plays the callers.

Rookie has repaired the first of these, for real. The tests threw out its first try, the trainer turned down the second, and the third was approved: [how that went](docs/diary.md#22-december-the-first-real-repair). [`skills/`](skills) still shows the rules as they were when these calls were graded.

Read the numbers with care. 22 calls are few, and this is the second version. The first got 10, 11 and 12 on other hidden calls. Reading those showed what to fix, so these 22 were new and nobody had read them. The callers had also become a little clearer. More in the [build diary](docs/diary.md) and under [what is weak](DESIGN.md#what-is-weak).

To measure another model: `python3 -m rookie learn`, then `python3 -m rookie drill --compare`.

## Your turn: train it

You are the trainer. Rookie asks you up to three questions, then you call it and try to break it.
This part needs [Python 3.10 or newer](https://www.python.org/downloads/), because Claude's package does. Check with `python3 --version`.

```
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv, then .venv\Scripts\activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python3 -m rookie check            # one small question, to see that the key works
python3 -m rookie train            # opens your browser; --typed keeps it in the terminal
```

`train` works on a private copy under `state/train`, so nothing in the repo changes.
You can talk to it or type: see [the screen and voice](#the-screen-and-voice).
The default model is `claude-opus-5-6`, which needs 30-day data retention on your account.
Every call prints what it cost. Set a spending limit on the key before you start.

To use OpenAI instead, `pip install openai`, put `ROOKIE_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`, and run the same commands.

### With no key: a free model on your own computer

[Ollama](https://ollama.com) runs open models at home. It costs nothing and no call leaves your computer, but a small model is slower and makes more mistakes. It needs about 8 GB of free memory and a download of about 8 GB.

```
OLLAMA_CONTEXT_LENGTH=32768 ollama serve     # leave it running. In the Ollama app it is a slider: settings, context length
ollama pull qwen3.5:9b                       # in a second window
pip install openai                           # the package only: no account
python3 -m rookie check --provider local     # also tells you if the context length is still too short
python3 -m rookie train --provider local
```

LM Studio and llama.cpp work too: put their address in `ROOKIE_LOCAL_URL` and the model's name in `ROOKIE_LOCAL_MODEL`.

## The screen and voice

```
python3 -m rookie screen
```

The page shows each call as it happens: the skill Rookie opened, where every rule in it came from, what the permission check allowed, the repair and the chart.

![A call in Hebrew with English under each line. Beside it, the rules Rookie opened with the source of each, and what it did on the account.](docs/screen.png)

*A real call from 22 December, with the free model from the results. The clock is real too: without a graphics card it takes its time.*

When Rookie has read the calls and something doesn't add up, it calls you. R makes it call again; M starts and stops the microphone.
Lines in Hebrew get English under them, written by the small model.

With no speech keys, the page uses your browser's own voice and ears. Chrome, Edge and Safari have them, and may send what you say to their maker to write it down. Hebrew needs a Hebrew voice on your computer; a Mac has one.
For a more natural voice, free and without a key, run `python3 -m rookie voice`. It gets [Kokoro](https://github.com/hexgrad/kokoro), an open model that speaks English on your own computer (350 MB, once).
Services with a key work too: ElevenLabs or OpenAI to listen, ElevenLabs or Google Gemini to speak, also in Hebrew. See `requirements-voice.txt` and `.env.example`.

## The choices that matter

- **No agent framework.** The loop is [`rookie/loop.py`](rookie/loop.py), about 270 lines.
- **Skills are short files, opened when needed.** Every rule names its source: a handbook line, the calls, the trainer or a fixed mistake. If Rookie answers about an account before it has read one, or offers something it has no rules for, the caller does not hear it, and Rookie has to answer again.
- **Permissions are plain code, not prompting.** An ID counts only if the caller said it, and an action only after its rules were read. Each skill is at *watch*, *suggest*, *ask first* or *alone*. *Alone* takes 35 clean test calls in a row, and one serious mistake takes a level away.
- **Calls are graded by what happened to the account**, not by how the answer sounded.
- **Rookie can't mark its own exam.** A fix changes the rules of one skill, adds a test and saves the model's answers. [`rookie/guard.py`](rookie/guard.py) refuses any change outside skill rules, new tests and saved answers, and CI runs the guard from the base branch.

Why, and what is weak about it: [DESIGN.md](DESIGN.md). What went wrong on the way: the [build diary](docs/diary.md).

## Rookie's pull requests

None yet. `python3 -m rookie fix --pr` opens one for a failed call: the call, the change to one skill and the test scores before and after. `approve` waits for the tests on GitHub and merges it. `reject --why "..."` closes it: on the next `fix`, Rookie takes out the lines you mean and proves the rest again. Pull requests need the [GitHub CLI](https://cli.github.com).

## Commands

| `python3 -m rookie …` | |
|---|---|
| `tour` | its recorded first day, in the browser, with sound |
| `replay` | the short version, in the terminal |
| `check` | are the keys, GitHub and the voices ready? |
| `train` | your turn, on a private copy, in the browser; `--typed` for the terminal |
| `screen` | calls, questions, repair and chart in the browser |
| `chat` | call Rookie by typing |
| `learn` | read the calls and ask up to three questions |
| `drill` | run test calls; `--compare` draws the chart |
| `swap openai` | every test again on another model, side by side |
| `exam SKILL` | 35 test calls on one skill, to earn *alone* |
| `fix`, `approve`, `reject` | repair a mistake, then say yes or no |
| `levels` | see or set what each skill may do |
| `voice` | a natural voice for live calls, free and on this computer |
| `reset` | forget everything learned |

To try `train`, `screen`, `chat`, `learn`, `drill`, `exam` or `fix` with no key, add `--provider standin`. That is a scripted model: it shows how each step works and measures nothing.

## The files

| File | What it does |
|---|---|
| `rookie/loop.py` | the call: ask the model, run its tool, repeat, give up safely |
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
| `rookie/voice.py`, `screen/` | speech and the browser page |
| `rookie/trace.py`, `console.py`, `replay.py` | the log of every step and how it is shown |
| `rookie/check.py`, `config.py` | is everything set up, and the settings |
| `rookie/standin.py` | a scripted model for tests |
| `skills/` | what Rookie knows now |
| `world/` | the made-up company: handbook, calls, customers, answer key |

Tests: `python3 -m unittest` (no key, no packages).
Two more sets need packages, so they are separate: `python3 -m unittest tests.services` runs the real AI and speech packages against a fake server, and `python3 -m unittest tests.browser` clicks and talks through the page in a real browser. GitHub runs both after every change to the code.

Hoopoe Telecom, its customers and its calls are all made up.
