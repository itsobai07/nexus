# How NEXUS is built

NEXUS is one local program (Python's own library, no framework) and one page (plain JavaScript and three.js). The page shows everything and may do nothing by itself. The program listens on 127.0.0.1 only and wants a token with each request.

```mermaid
flowchart LR
  S[Sentence<br>keyboard, voice, iPhone] --> R[Rules<br>understand.py]
  R -- clear order --> G{One gate<br>commands.py, trust.py, shell.py}
  R -- not clear --> M[Mind<br>brain.py]
  M -- one action --> G
  G -- harmless --> H[Hands<br>run.py, hands.py, browser.py, workshop.py]
  G -- risky --> C[Card<br>the owner presses a button] --> H
  H -- what really happened --> M
  M -- answer --> P[Check<br>proof.py]
  P -- something is wrong --> M
  P -- right --> A[Answer]
```

## The parts and their borders

| Part | Files | What it may | What it may not |
|---|---|---|---|
| **Understanding** | `understand.py`, `intent.py`, `phrasing.py` | Turn a sentence into a request | Open, read or write anything |
| **Thinking** | `brain.py`, `lessons.py`, `models.py`, `nyx.py` | Ask the AI, choose the next action from a fixed list of tools | Act. Every action goes through the gate |
| **Gate** | `commands.py`, `trust.py`, `shell.py`, `interaction.py` | Decide: at once, with a card, or never | Be changed by the AI, a page or a file |
| **Hands** | `run.py`, `hands.py`, `browser.py`, `office.py`, `workshop.py`, `control.py`, `store.py` | Do one step and say what came out | Say "done" without looking |
| **Check** | `proof.py` | Open every file that was made, count, calculate again, compare with the wish and the answer | Ask an AI |
| **Memory** | `learned.py`, `study.py`, `unfinished.py`, `journal.py` | Keep facts, notes, a cut-off job, the log | Keep passwords or keys |
| **Door** | `door.py`, `pin.py`, `phone.py`, `passkey.py`, `away.py`, `farline.py` | Decide who is there | Let the page open itself |
| **Page** | `web/desk`, `web/phone` | Show, and send what was pressed | Decide what is allowed |

## One wish from the beginning to the end

1. **Rules first.** "volume 30" is understood without AI. It is instant, free and works offline.
2. **The mind** gets the sentence, the open windows, fitting lessons, notes and tools. It answers with words or with actions. A quick model does the work. For big jobs, and when he is stuck, a stronger one writes a plan first. It has no tools.
3. **The gate** looks at each action. Its three answers do not depend on what the AI says about it.
4. **The result** goes back as facts. After a failure there is a hint about the cause. The same way is closed after three equal failures.
5. **The check** happens without AI, so NYX can not talk himself out of it. What is wrong goes back to him, at most twice. What stays wrong is told to the user in the words of NEXUS.

## When something breaks

| What | What happens |
|---|---|
| The internet or the AI is gone | A job that has begun waits up to eight minutes and goes on. A small question says soon that it can not be answered |
| Power cut, crash, restart | The job was written down at every step (`unfinished.json`). After the login a card offers to go on |
| It broke in the middle of a step | NYX is told that nobody knows whether this step worked, and has to look first |
| A card was pressed before the break | Exactly this card is never offered again by itself, so nothing is sent or deleted twice |
| NYX goes in circles | He is told so. At the second time a deeper thought looks for another way |
| Emergency stop (Ctrl + Alt + X) | Ends the job, open cards and the programs he started |

## Running programs that NYX wrote

They run with the rights of the user, in a folder of the project, without keys or tokens from the environment, and with a time limit. Before that the code is read for risky parts (deleting, starting programs, reading private things) and a card names what was found. **This is a guard against accidents and not a sandbox.** Only the calculator (`reckon.py`) is closed off more: no files, no network, no imports beyond a short list.

## Tests

| Kind | Where | What it shows |
|---|---|---|
| Automatic, pretended | `tests/test_*.py`, `tests/*.cjs` | Rules, borders, failures. No internet, no real files, no real AI |
| Simulated PC, real AI | `tests/exam.py`, `tests/sealed_jobs.py`, `tests/measure.py` | How good NYX is. The result is judged, not his words |
| Page | `tests/desk/check.js` | Every window at real sizes, used like a person |
| Another PC | `tests/test_clean_pc.py` | The program starts with an empty home and nothing installed |
| Real | the log, `python journal.py` | What really happened on the PC of the owner |

## Where to begin when you change something

- A new order: one line in `commands.py`, one pattern in `understand.py`, one function in `run.py`.
- A new tool for the mind: `TOOLS` in `brain.py`, and its way through the gate in `act()`.
- A new kind of file to check: `look()` in `proof.py`.
- A new page of the settings: `OPTS` in `web/desk/apps.js` or a file beside it.
