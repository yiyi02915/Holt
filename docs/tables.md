# Holt · Report tables

Rebuild from the repository root with `python -X utf8 -B verify_report.py`. The speech and replay verifiers run first. The figures below use separate units of analysis.

## Table 1 · Matched speech sessions, 16 per condition

| Outcome | Old, during | Revised, during | Revised, after |
| --- | ---: | ---: | ---: |
| Two confirmed interruptions | 16 | 16 | 0 |
| Correct number and unit before cue | 16 | 16 | 16 |
| New literal target term | 1 | 15 | 15 |
| New item allowing synonyms | 1 | 16 | 16 |
| Direct return with a new item | 0 | 16 | 16 |
| All four first mentioned in order | 1 | 13 | 13 |

The last column is ordinary continuation. Only the last three rows use semantic review. These are known topics with one synthetic speaker.

## Table 2 · Earlier frozen replay

| Outcome | A | B | C0 | E | C |
| --- | ---: | ---: | ---: | ---: | ---: |
| Uninterrupted /16 | 9 | 9 | 9 | 9 | 9 |
| Early pause /16 | 4 | 2 | 1 | 8 | 8 |
| Late stop /16 | 4 | 0 | 0 | 8 | 8 |
| Side question /16 | 8 | 1 | 1 | 13 | 13 |
| Two cuts to the plan /16 | 5 | 1 | 1 | 13 | 13 |
| Task successes /80 | 30 | 13 | 12 | 51 | 51 |
| Correct first stops /64 | 0 | 64 | 64 | 64 | 64 |
| Exact recaps /64 | 0 | 0 | 0 | 64 | 64 |
| Exact continuations /64 | 0 | 0 | 0 | 64 | 64 |
| Joint passes /80 | 9 | 9 | 9 | 51 | 51 |

A finishes its turn. B stops and discards. C0 uses generated text as progress. E uses a timer. C uses played samples. All cuts were preset.

## Table 3 · Earlier configurations, ordinary continuation

| Outcome | Holt | MiniCPM-o | Holt shared | MiniCPM-o shared |
| --- | ---: | ---: | ---: | ---: |
| Speech through a backchannel | 15/16 | 10/16 | 12/13 | 10/13 |
| Quiet before a restart | 15/16 | 1/16 | 13/13 | 1/13 |
| Correct side answer | 16/16 | 16/16 | 14/14 | 14/14 |
| New item after completed aside | 16/16 | 10/16 | 14/14 | 9/14 |
| New item after stop or aside | 27/32 | 20/32 | 24/27 | 18/27 |
| Four items in order | 19/32 | 9/32 | 16/27 | 7/27 |

Shared means actual overlap in both systems. MiniCPM-o did not run Table 1.

## Table 4 · Revised mid-answer condition, median ms across 16 topics

| Turn | Endpoint | ASR compute | LLM or plan | TTS startup | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial request | 420 | 624 | 1,017 | 1,341 | 3,520 |
| Side question | 351 | 232 | 430 | 2,085 | 3,060 |
| Continuation | 320 | 121 | 0.39 | 0.05 | 440 |

Total is measured from the end of user speech to the new reply’s first voiced PCM frame. The component medians overlap. The first unit was cached in 15/16 continuations.
