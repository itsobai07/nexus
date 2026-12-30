# Results of the exams

The versions are commits of the private working project. Each file holds one run: every job with what was said, right or wrong and why, seconds, cost, cards and the steps. All of it is pretended: the PC, the files, the websites and the people.

| File | Version | Right |
|---|---|---:|
| `2026-12-30-december-build.json` | `e7a64c5`, the evening of 29 December | 119 of 129 |
| `2026-12-30-baseline.json` | `729f5f5`, shortly before the tag `pre-competition-2026-12-30` | 121 of 129 |
| `sealed-runs.md` | written by the sealed exam itself, one line for each run | not run yet |

Compare two files: `python -E -s -B tests/measure.py --against docs/benchmark/2026-12-30-december-build.json docs/benchmark/2026-12-30-baseline.json`
