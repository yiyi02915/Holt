# Earlier frozen replay · Table 2

For the current paired speech study, [start here](../README.md). To reproduce all four report tables from the repository root, run `python -X utf8 -B verify_report.py` after installing `voice_eval/requirements.txt`. This folder retains the earlier five-policy comparison. Its historical timing records describe a separate build.

[Source code and test inputs](https://github.com/yiyi02915/Holt) · [Synthetic speech and cached records](https://github.com/yiyi02915/Holt/releases/tag/v1.0.0)

## Verification

Use Python 3.10+ and run the following command from this directory.

    python verify.py

For the bootstrap, run `python -m pip install -r requirements.txt` in a Python 3.10 or 3.11 environment. To check the rest without extra packages, use `python -S verify.py`. The standard library suffices for the tables, case checks and browser timeline. NumPy enables the optional paired bootstrap, using the same draw order as the original analysis (5,000 draws with seed 7302). The original experiment used NumPy 1.24.4. The script reads the files next to it, makes no model calls and writes nothing.

The script verifies the original data checksums before scoring. It prints the five matched policies, the scenario breakdown, paired outcomes, the three categories of failed initial plans, both timing experiments and the optional confidence interval. A missing NumPy dependency produces an explicit skip message.

## What is included

- protocol.md describes the split, scenarios, equations, policies, timing origins, failure analysis and model settings. It also lists the SHA-256 digests of both public data files.
- SHA256SUMS.txt fixes the five original data files. The hashes cover evidence, leaving the explanation and scoring code editable.

- replays.json holds the 80 non-development scripts (IDs 020–099), original Mandarin plans, sentence endpoints for both waveform sets and the saved responses for 400 policy–script pairs. The script entry gives the prompt, requested terms, scenario, control phrases, first target sentence (one-based), fraction within it, any side question and a second-interruption flag. Uninterrupted examples carry no commands. Each policy contains the completed text, recap, continuation, any second recovery and the original binary scores. The verifier re-scores the text and then checks agreement. A null metric means that no interruption was scheduled.
- For each waveform set, the checkpoint tuple contains the first cut in samples, the reference number of complete sentences and the logged sentence-match bit. The sample rate is 22,050 Hz. The verifier recalculates cuts and the timer from saved boundaries and sentence lengths. The resynthesis check uses the original text and the second set of durations.
- earlier_resume stores the archived full-continuation score under the earlier command recognizer. The later replay uses the revised command handling. The command clips were known during debugging, so the change measures regression coverage.
- sessions.csv contains the ten matched initial turns of the on-host WebSocket test. A pass requires all four recorded checks. Gaps count empty 20 ms playout ticks after startup and before the scripted cut. Model stages may overlap. A later browser test uses different overlap handling.
- commands.csv contains the 15 control clips and 12 ordinary utterances for both versions. The side question appears in the replay records. An intent match need not be a verbatim transcription.
- browser.csv contains the first three clips and the relevant browser events in one Chromium replay. Clip IDs 2, 3 and 0 correspond to “Mm-hmm”, “Right” and “Wait, stop talking”. Subtract the first_audio event to obtain the plotted times. The mute delay uses the start of clip 0 as its origin. The server stop event is later.
- contrasts.csv contains the paired topic-level intervals for task completion. These describe topic variation under reused synthetic command clips.
- demo.md gives instructions and expected behavior. Refer to the recorded plans for exact wording. A fresh live generation can change the sentences.

## Full replay

For the full CPU replay use Linux with Python 3.10, Git, Bash and curl. Start in a fresh directory.

    git clone --branch v2.0.1 --depth 1 https://github.com/yiyi02915/Holt.git
    cd Holt
    python3.10 -m venv .venv
    .venv/bin/python -m pip install -r replay/requirements.txt
    .venv/bin/python scripts/full_replay.py

The runner downloads the two [release assets](https://github.com/yiyi02915/Holt/releases/tag/v1.0.0), validates their checksums and runs the frozen controller against recorded PCM and cached model responses. To run without network access, install the dependencies first, place the ZIP files in a directory and append `--offline --assets /path/to/downloads` to the last command. This compact supplement checks saved outputs and events. It cannot regenerate speech or measure fresh microphone latency.

The browser trace was collected after the on-host comparison. All numeric evidence is from scripted inputs. No personal microphone recording, credentials, third-party weights or student conversation history is included.
