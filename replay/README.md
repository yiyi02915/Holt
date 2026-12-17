# Frozen controller replay

Start at the [repository root](../README.md#reproduce-the-results). Run `python scripts/full_replay.py` in a Linux Python 3.10 environment with [these packages](requirements.txt). The launcher combines this snapshot with the two downloadable archives under a new working directory. The internal `reproduce.sh` expects a populated directory and creates relative symlinks. Use the launcher for a fresh checkout.

## Inputs

- [tasks.json](data/tasks.json) lists questions, requested terms, command texts, scenarios, cut positions and follow-ups. See the [protocol](../experiments/protocol.md) for definitions.
- [assets.sha256](assets.sha256) covers the ZIPs. [records.sha256](records.sha256) covers their members. The original package has 156 WAV files, a synthetic pause cue and 2,156 JSON records. The second has 100 WAV files and 718 JSON records. All audio is synthetic.
- The two directories `data/traces` and `regenerated/data/traces` pair each plan with mono 22,050 Hz audio and sentence boundaries. Original clips, model responses and continuations are shared across conditions. The speaker, text and model calls are consequently dependent.

## Execution

1. [reproduce.sh](reproduce.sh) checks the task and code digests and runs [controller tests](checks.py). [verify.py](verify.py) checks PCM digests, applies the recorded command results and asks [native.py](native.py) to reconstruct each policy. Missing model responses fail the replay.
2. The script compares each reconstructed record to its archived counterpart and runs [score.py](score.py). It compares the regenerated tables byte for byte, including [main.csv](runs/main.csv), [clock.csv](runs/clock.csv) and [failure cases](runs/failures.json).
3. [live.py](live.py) runs in summary mode only. It recomputes both sets of five loopback session summaries. [compare.py](compare.py) checks the [before/after comparison](comparison.csv). The separate [report verifier](../experiments/verify.py) computes the paired topic bootstrap and browser timeline.

## Version boundaries

The `voice` directory here is the recorded evaluation implementation. `control` and `prior` retain portions of the earlier baseline. The public [conversation service](../voice/) has later changes to browser overlap handling and worker startup. For a live demonstration use [these instructions](../docs/live.md). Directly running the historical collection scripts requires model workers and can change the frozen inputs.

The 20 development scripts count only in integrity checks. For the main results select `split=test` and modes A, B, C0, E and C. The oracle supplies reference command text. The first-boundary metric, full-suffix match and success on the four requested terms have different denominators.
