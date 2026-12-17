# Speech experiments

Use Python 3.10 or later with NumPy. From this folder run the following command. It checks the recording and log digests, recomputes the 48-session analysis, and verifies the earlier system table from its coded records. No models or audio devices are needed for rescoring.

    python -X utf8 -B verify.py

## Strict test of a second interruption

Each of 16 familiar topics requests four ordered items. The user interrupts the list with a numerical question, then asks Holt to continue. The same synthetic female input clips are reused for that topic across three separate live WebSocket runs. Four distinct resume commands are reused. The actual responses can differ. [Protocol and rerun steps in Chinese](strict/README.txt) and [versions and code hashes](strict/versions.txt) describe the isolated experiment.

| What the player emitted or logged | Old, during | Revised, during | Revised, after |
|---|---:|---:|---:|
| Two confirmed interruptions | 16/16 | 16/16 | 0/16 |
| Number and unit before the continuation | 16/16 | 16/16 | 16/16 |
| New literal target term | 1/16 | 15/16 | 15/16 |
| New item allowing synonyms | 1/16 | 16/16 | 16/16 |
| Direct return with a new item | 0/16 | 16/16 | 16/16 |
| Four items first mentioned in order | 1/16 | 13/16 | 13/16 |

- [Plan](strict/plan.json) uses the 16 ask records. Folders old and mid target an ongoing side answer after 110 voiced frames, 2.2 s in total. Each intervention must overlap output in at least one 20 ms voiced frame and produce a stop event in order. The aside must have no completion event. The after control waits for completion and about 2.6 s of output silence. This control has only one interruption.
- [Scoring](strict/audit.py) checks the synchronized microphone and playout WAVs, events and independent ASR word times. Qwen3-ASR-1.7B and Qwen3-ForcedAligner-0.6B produced the transcripts. A new literal term appears after cue end and was absent before cue onset. The field is **lex_valid_return** in [per-session records](strict/results/reviewed.csv), and **literal_verified** in [the summary](strict/results/summary.csv). Semantic outcomes use one AI review of coded transcripts. The direct-return check was added after observing a digression. There was no human listening panel.
- The [paired check](strict/results/matched.csv) finds 0/12 versus 11/12 for literal progress when both versions recognized the resume action. This is exploratory. The [patch](strict/holt.patch) changes both target selection and short-command recognition. A direct continuation drops the unfinished aside while an explicit pause preserves it.
- The revised median from cue onset to a hold was 840 ms and the maximum was 1,740 ms. Shared voiced time and the time to a physical speaker falling silent are distinct measurements.
- In case 088, both versions recognized “接着讲”. Compare [old audio](strict/old/088_ask.out.wav) at 28.62 s with [revised audio](strict/mid/088_ask.out.wav) at 29.96 s and [ordinary continuation](strict/after/088_ask.out.wav) at 39.30 s. The paired microphone track has the same basename ending in .mic.wav.

To recheck just these scores, change to strict/ and run both commands below. Run without Python optimization. The original scripts use UTF-8.

    python -X utf8 -B score.py
    python -X utf8 -B matched.py

A full rerun requires live services, new independent transcription and new review labels. Use a fresh experiment folder so saved sessions cannot cause skips. Build the control from commit 0fd95a37728f2e1bc82dd57373519e073694df4d under basevoice/ and the revised source under voice/ as described in the protocol. Do not apply the patch twice. The staging tool below reverses the patch only in a fresh copy and verifies the four hashes. Keep the reference folder intact for hash checks.

## Earlier comparison of ordinary interactions

[Regular protocol](regular/README.txt) compares an earlier Holt with MiniCPM-o 4.5 under different streaming setups. Both received 16 backchannels, 16 stop requests and 16 side questions. The [all-trial results](regular/results/summary.csv) and [shared-overlap subset](regular/results/overlap.csv) use the follow-up timing for Holt side questions. The first 16 pilot attempts remain available as early and are excluded from the formal comparison. Only the earlier comparison includes MiniCPM-o. The regular package includes test inputs, output transcripts, labels, recording hashes and scripts. Full server output WAVs for the regular study remain on the experiment host. Rescoring its labels does not regenerate those recordings.

The original frozen replay is separate. Its five policies use the same prerecorded cuts and cached answers. In its double scenario both cuts concern the main plan, the second only after a correct restart. That experiment measures a different outcome from the live test above.

## Run new sessions

For exact scoring, run `python -X utf8 -B voice_eval/verify.py` at the repository root. The packaged WAV files, events, transcripts, and labels are fixed. The scorer checks the 20 ms activity masks and stop order, plus agreement with all released per-case scores. The strict and regular archives use a configurable model root. The regular input generator reads the archived clip map. These portability edits and their manifest entries leave every scored recording and result unchanged.

For a **new generation** use Linux, Git, a fresh directory outside the checkout and [the four service environments](../docs/live.md). Run the GPU workers via `bash scripts/start.sh` in a separate shell. In the Python 3.10 web environment, from the project root run the following. The experiment binds two temporary loopback servers and uses local Unix sockets under the same account. Keep the two clients and the same worker settings for both versions. The base and revised controllers are taken from this release, so no older checkout is needed.

```bash
export PYTHONPATH="$PWD:$PYTHONPATH"
export HOLT_FAST_TTS=1
python -B voice_eval/prepare.py ../holt-run
cd ../holt-run
python -uB run_checked.py 2
```

Only advance after all 48 sessions finish. In an independent Qwen ASR environment with qwen-asr, PyTorch, NumPy, SciPy and SoundFile, set `HOLT_EVAL_MODELS` to a directory containing [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) and [Qwen3-ForcedAligner-0.6B](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B). The annotator uses the first visible CUDA device. Stop the service first if that GPU is needed. In the new run directory, execute these commands.

```bash
python -uB annotate.py
python -X utf8 -B literal.py
```

This computes the main endpoint with no semantic annotations. Model sampling, buffering, hardware scheduling, and ASR can change a new run. Use the provider model names and [recorded environment](strict/versions.txt) when reporting a replication.

For the additional review, run `python -X utf8 -B audit.py`. Read the four target items in order in the plan. Enter one whitespace-separated row per alias in a **new** `codes.tsv` with four fields, alias, items first mentioned before the cue, items mentioned after it, and 1 if the first substantive response returns directly to the plan (0 otherwise). Use unique digits 1–4 in order of first mention in each interval, a dash for none, and allow clear homophones and synonyms. Review the two WAVs if unsure. Disclose the reviewer and any changed criteria. Run `python -X utf8 -B score.py --write` and `python -X utf8 -B matched.py --write`. Never reuse the published labels on new generations.

## Timing audit

`python -X utf8 -B voice_eval/latency.py` checks [each turn](latency_turns.csv) and the [median table](latency_medians.csv) from the repository root. Each of 48 sessions has an initial reply, a side answer and a response to the continuation cue. All times are in milliseconds. Conditions are old during the aside (`old`), revised during it (`mid`) and revised after completion (`after`).

- `endpoint_ms` spans the voice detector's last active instant to the final recognition step. `asr_compute_ms` is reported recognition compute. `asr_ms` is the remaining wait for the final decode, which may reuse work from before the endpoint.
- `llm_ms` times the controller and planning path until a plan is available for playback. An existing plan may require no new model call. `tts_first_ms` covers synthesis startup or cache retrieval until the first PCM. `cached` records a hit on the first unit.
- `last_voice_to_pcm_ms` ends when the server has its first PCM block. `played_ms` instead starts at the end of the user clip’s last active 20 ms frame and ends at the first voiced output frame in the **new** reply after its start event. Both PCM tracks use an RMS threshold of 240. These are independent clocks. Components can overlap and their medians need not sum to end-to-end delay.
- The earlier `post_gap_ms` diagnostic in `strict/results` waits for at least 400 ms of uninterrupted silence before searching for speech. If a resumed reply starts sooner, that rule can pick a later pause inside the reply. It gives 2,090 ms for the revised mid-answer group. The turn-specific measure gives 440 ms, with 15/16 first units cached. Neither is a physical loudspeaker measurement. The 840 ms median time to hold starts at **cue onset** and describes a different action.

The [48-row input sheet](instructions.csv) maps the 16 scored topics to the three conditions. Reuse of the same topics for development means this study has no independent held-out set. The [earlier split](../replay/data/tasks.json) remains frozen. The [demo](../demo/) uses natural prompts outside the scored set.
