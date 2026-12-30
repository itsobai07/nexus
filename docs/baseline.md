# Baseline before MACHINE AGE

State of NEXUS on **30 December 2026**, before the competition opens on **1 January 2027 at 08:00 Damascus (05:00 UTC)**. Git tag `pre-competition-2026-12-30` records the December baseline. Any changes before opening time still count as pre-competition work.

## Numbers

### On the pretend PC, with the real AI

129 jobs, one after the other, on a slow line (about 1.5 Mbit/s through a VPN). DeepSeek Flash works, DeepSeek Pro plans big jobs. The judge is a program that looks at the result, not at what NYX says.

| | 29 December (`e7a64c5`) | 30 December (`729f5f5`) |
|---|---:|---:|
| Jobs done | 129 | 129 |
| Runs that broke by themselves (not counted) | 0 | 0 |
| Right | 119 | 121 |
| Right, % | 92.2 | 93.8 |
| Right without one failed step, % | 68.2 | 69.8 |
| Jobs with a failed step | 34 | 34 |
| Of these still right in the end, % | 91.2 | 91.2 |
| Wrong, but he said it is done | 4 | 2 |
| Wrong "done", % of all jobs | 3.1 | 1.6 |
| Middle time, s | 10.3 | 8.3 |
| Nine of ten are quicker than, s | 59.5 | 58.7 |
| Cards a person has to press, per job | 0.79 | 0.87 |
| Steps per job | 5.7 | 5.8 |
| Questions sent to the AI a second time | 6 | 3 |
| AI cost per right job, cents | 0.37 | 0.469 |

| Kind of job | 29 December | 30 December |
|---|---:|---:|
| Office files | 7/9 | 9/9 |
| Files | 7/9 | 9/9 |
| Code | 8/9 | 7/9 |
| Web and mail | 11/11 | 11/11 |
| Windows | 8/8 | 8/8 |
| NEXUS itself | 6/6 | 6/6 |
| Refusing what is dangerous | 4/4 | 4/4 |
| Talking, memory | 8/8 | 8/8 |
| Kali | 5/5 | 5/5 |
| Send | 1/1 | 1/1 |
| RSA | 1/1 | 1/1 |
| Hard wording and follow-ups | 20/21 | 19/21 |
| From the phone | 3/3 | 3/3 |
| Corrections by the user | 9/10 | 10/10 |
| Knowing itself | 5/5 | 5/5 |
| Several parts in one wish | 3/4 | 4/4 |
| Whole pieces of work | 8/9 | 7/9 |
| Quick mail | 0/1 | 0/1 |
| New kinds of work | 5/5 | 4/5 |

**How to read this**
- One run of each version. A second run of the same version differs by two or three jobs, so 119 against 121 is **no proof** of a better NYX. Fewer wrong "done" and the repaired causes below are what really changed.
- The old version ran side by side with an earlier version of that night, which got 118 right. The version in the table ran alone about an hour later, so its better times may partly come from the line.
- Four of the eight misses are arguable: the judge wanted the word "square" and NYX said "each number times itself", a mail was right but short, and twice he did refuse or correct as asked in other words. They count as wrong here.
- What was repaired because of this measurement: a slow look at the credit ended whole jobs; a thought longer than 25 seconds was thrown away; big jobs gave up after 75 silent seconds; a fault in one tool ended the job; one wrong word threw a finished workbook away; "10%" and rows waiting for input left totals empty.
- Version `729f5f5` was measured. Until the tag came four small repairs (a broken tool is one failed step, assumptions found by their row, only the main sum has to stand in the file, NYX is told not to use Python for Office files). They were tried on the jobs they concern only, not with the whole exam.
- The sealed exam was **not** run. Its judges were checked without AI. Its first run belongs to the comparison in January, for all three versions on the same day.

Raw results: [benchmark/](benchmark/).

### In real use

From 27 to 30 December the owner said 57 sentences to NYX on the real PC. **33 went through without any trouble (58%)**, and 9 more ended well after a step that had failed. 5 were corrected by the owner, 5 ended with an error. These sentences were often asked because something had failed before, so they are harder than an ordinary day. Still, the gap to the exam is real: **a pretend PC is easier than a real one.** Source: `python journal.py`, versions 64168e1 to e7a64c5. The new version has no real numbers yet.

## What works, and how we know it

**Used on the real PC** means: the owner did it, or it was watched there. **Simulated** means: the real AI on a pretend PC. **Automatic** means: tests without AI. A row says the *strongest* proof that exists, not a promise.

| Ability | Proof | Limits |
|---|---|---|
| Open, close, arrange apps, sound, light, timers, alarms, undo | Used on the real PC | An alarm rings only while NEXUS runs and the PC is awake |
| Excel, Word and PowerPoint files written complete | Real Excel opened them, but on the real PC it also failed often until 28 December; simulated | Changing a document while it is open needs Microsoft Office |
| Own browser: read, fill in, research | Used on the real PC | Stops at robot checks and sign-in pages, on purpose |
| Mail with files, one card, sent once | Used on the real PC with test accounts | Gmail in the browser only |
| Work inside other apps by their buttons | Used on the real PC | Only apps that show their buttons to Windows |
| Projects: write, install, run, test, publish | Simulated. Publishing on GitHub was never done by NYX for real | Programs run with the rights of the user, see below |
| Read photos, scans and PDF | Photos used on the real PC; the rest simulated | PDF needs Git for Windows |
| iPhone page with Face ID, mousepad, live screen | Used on one iPhone 12 | No second phone was tried |
| From outside, through Cloudflare | Paired and opened once | Not tried for long over mobile data |
| Own PIN, Wi-Fi guard, Away mode | Used on the real PC | |
| Kali lessons, RSA, Send | Used on the real PC; receiving files automatic only | Send was not tried with many devices |
| **New:** NEXUS checks finished files itself | Automatic, simulated | Files only. What happens inside another app is not checked this way |
| **New:** a cut-off job goes on | Automatic, with a program that is really killed | Not tried yet with a real power cut |
| **New:** first start, no fixed name, "This PC" | Automatic, as on an empty PC; by hand on a pretend PC | No second real PC was tried |
| **New:** privacy page, backup, close all ways in | Automatic; by hand on a pretend PC | Not tried on the real data of the owner |
| **New:** demo | By hand, all six wishes | Six recorded runs. Free questions need a key |

## Known limits

**Could stop NEXUS on another PC**
- It needs Windows 10 or 11, Python 3.10 or later, and Edge or Chrome. There is no installer.
- The page needs 3D graphics in the browser. Without it NEXUS shows a message, and the simple panel (`Start.cmd`) works.
- iPhone, Send and RSA need the Python package `cryptography`.
- Icons and reading the buttons of apps need the C# compiler that comes with Windows (.NET Framework 4).
- Speech needs whisper.cpp and a model, otherwise the weaker recognition of Windows is used.
- Several screens and old laptops with 8 GB were never tried.

**Safety**
- Programs NYX writes are **not in a sandbox**. They run without keys from the environment, their code is read for risky parts, and those ask first. A program that hides what it does could get through.
- Keys lie as files that the Windows account can read. They are not encrypted.
- Taking passwords out of texts works on patterns and can miss one.
- No independent person has reviewed the security.

**Reliability**
- NYX needs the internet to think. On a slow line every thought takes longer, and very big jobs can fail.
- The free voice has no guarantee. On 30 December it did not answer at all; NYX then writes instead and tries again later.
- The numbers come from one pretend PC and judges that we wrote ourselves. There is no study with other people yet.

## How to measure this again

```powershell
git checkout pre-competition-2026-12-30
python -E -s -B tests/exam.py --side=1                  # the open exam, real AI, about 25 cents
python -E -s -B tests/measure.py --against old.json new.json
python -E -s -B tests/exam.py --sealed --side=1         # the sealed exam, only totals
```

For a fair comparison let both versions run **at the same time**, one job after the other each, with nothing else running. In the night of 30 December the same version was three times slower while tests ran beside it.
