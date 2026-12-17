# Holt · Full-duplex Mandarin voice avatar

**CSC6052 · Final project C8**　[中文复现指南](README.zh-CN.md) · [Evaluation protocol](experiments/protocol.md) · [Data release](https://github.com/yiyi02915/Holt/releases/tag/v1.0.0) · [Live demo setup](docs/live.md)

Holt keeps speaking through brief listener acknowledgments such as “嗯” and “对”. When the listener takes the floor, Holt can pause, answer a side question and resume from the first unfinished sentence. The browser reports how many audio samples it played. The controller uses that position to separate the completed prefix from the remaining reply.

**Main finding.** Playback memory completed 51 of 80 scripted tasks. Stopping and discarding the interrupted reply completed 13. A duration timer also completed 51 on the original audio. Its boundary accuracy fell to 60/64 when the timer advanced an extra 1.4 seconds, while the playback counter retained 64/64.

## Reproduce the results

### 1. Check the paper from saved outputs

Use Python 3.10 or later on Linux, macOS or Windows. Git and the Python standard library suffice. No GPU, microphone, API key or model download is required.

```bash
git clone --branch v1.0.0 --depth 1 https://github.com/yiyi02915/Holt.git
cd Holt
python experiments/verify.py
```

The verifier checks five input digests, scores the saved Mandarin responses, checks the task breakdown and reconstructs the timing comparisons and browser trace. Look for `All executed checks passed.` The paired interval runs when NumPy is installed. For the exact bootstrap environment use Python 3.10 or 3.11 and run the following in a virtual environment.

```bash
python -m pip install -r experiments/requirements.txt
python experiments/verify.py
```

### 2. Replay the controller with recorded audio

Run from the repository root on **Linux or WSL2 with CPython 3.10**, venv, Bash, curl and GNU coreutils. Reserve about 1 GB for downloads, dependencies and one run. The two data files total about 158 MiB. The script checks both ZIP hashes and all 3,131 contained files before starting the CPU replay.

```bash
python3.10 -m venv .venv
.venv/bin/python -m pip install -r replay/requirements.txt
.venv/bin/python scripts/full_replay.py
```

The final line starts with `Verified both audio sets, 1,200 policy records, and 10 session logs`. Each run creates an isolated directory under `.replay/runs/`. The replay reads both sets of recorded PCM, reruns the frozen dialogue controller with cached model responses, and compares the rebuilt results with the archived tables. It does not synthesize new speech, infer new model outputs or measure fresh latency.

For an offline machine, install dependencies and copy both [original](https://github.com/yiyi02915/Holt/releases/download/v1.0.0/Holt-original.zip) and [resynthesized](https://github.com/yiyi02915/Holt/releases/download/v1.0.0/Holt-resynthesized.zip) ZIPs to one directory. Leave them compressed.

```bash
.venv/bin/python scripts/full_replay.py --offline --assets /path/to/downloads
```

[File hashes](replay/assets.sha256) · [Replay layout and scoring](replay/README.md) · [Model configuration hashes](docs/models.sha256)

## Evaluation inputs and outputs

| Question | Input | Code and expected result |
|---|---|---|
| Where are the prompts and cuts? | [All 100 scripts](replay/data/tasks.json) and [fixed protocol](replay/data/protocol.json) | [Experimental design](experiments/protocol.md) |
| Which interactions succeeded? | [80 test scripts and 400 saved responses](experiments/replays.json) | [Verifier](experiments/verify.py), [policy table](replay/runs/main.csv), [by scenario](replay/runs/by_task.csv) |
| What changes with playback timing? | [Original](replay/runs/clock.csv) and [resynthesized](replay/regenerated/runs/clock.csv) boundaries | [Controller](replay/native.py) and [scorer](replay/score.py) |
| How did the command and speech updates behave? | [Commands](experiments/commands.csv), [loopback sessions](experiments/sessions.csv), [browser events](experiments/browser.csv) | [Before and after](replay/comparison.csv) and [five interaction examples](experiments/demo.md) |

The reported test set has 60 outing plans and 20 transfer plans. IDs 000–019 are for development only. Each of 16 test topics has five scenarios, including an uninterrupted case. The 64 interrupted scripts include 16 with two cuts. The full replay also runs the development split and a reference-command control. Its record count is **100 scripts × 6 policies × 2 waveforms**. The two recordings share one text generation.

| Policy on original speech | Task /80 | Stop /64 | Recall /64 | Resume /64 | Joint /80 |
|---|---:|---:|---:|---:|---:|
| A · Finish the turn | 30 | 0 | 0 | 0 | 9 |
| B · Stop and discard | 13 | 64 | 0 | 0 | 9 |
| C0 · Treat all text as played | 12 | 64 | 0 | 0 | 9 |
| E · Timer at 220 ms per character | 51 | 64 | 64 | 64 | 51 |
| C · Playback memory | **51** | **64** | **64** | **64** | **51** |

A task requires four requested terms exactly once and in order, plus any requested side answer. Joint success also requires the applicable interaction checks. C improved task completion over B by **47.5 percentage points**. The paired 95% interval was 36.25–58.75 points across 5,000 topic-level resamples with seed 7302. All 29 unsuccessful C plans already violated the literal term rule before interruption.

| First restart boundary /64 | Original | Extra 400 ms on timer | Extra 1,400 ms on timer | Same text, new audio |
|---|---:|---:|---:|---:|
| E · Timer | 64 | 62 | 60 | 62 |
| C · Played samples | 64 | 64 | 64 | 64 |

**Scope.** These experiments use scripted cuts and synthetic speech. They measure recovery when a cut is known. The timer offsets are controlled perturbations. The earlier on-host comparison had five sessions per version and median first playback of 2,241 and 2,061 ms. One later browser trace showed two backchannels without a mute and a mute 476.4 ms after a stop clip began. These observations do not estimate real-world interruption rates, network latency or human listening quality.

## Environment and models

The CPU replay uses Python 3.10.12, NumPy 1.24.4, SciPy 1.12.0, SoundFile 0.12.1 and websockets 12.0. [Pinned dependencies](replay/requirements.txt) and [recorded runtime](replay/data/runtime.txt) are included.

The original generation and live service used Ubuntu 22.04.4 and an NVIDIA H100 80 GB. The following components run in separate environments.

| Component | Model | Runtime |
|---|---|---|
| Speech activity | [Silero VAD 6.2.1](https://github.com/snakers4/silero-vad) | ONNX Runtime 1.18.0, CPU |
| Recognition | [Qwen3-ASR-0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) | qwen-asr 0.0.6, PyTorch 2.9.1 + CUDA 12.8 |
| Conversation | [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B) | vLLM 0.25.1, PyTorch 2.11.0, bfloat16 |
| Synthesis | [CosyVoice-300M-SFT](https://huggingface.co/FunAudioLLM/CosyVoice-300M-SFT) | PyTorch 2.3.1 + CUDA 12.1, 22,050 Hz |

See [live setup and version details](docs/live.md) for sampling settings, model acquisition and service tests. [Recorded worker metadata](replay/data/models.json) and configuration hashes identify the tested setup. Individual weight shards were not hashed.

## Live application and provenance

- [voice/](voice/) contains the conversational service, browser, microphone processing, streaming workers and interaction tests. [The playback ledger](S2S_pipeline/experiment/playback.py) tracks completed sentences and pending speech.
- [replay/](replay/) freezes the version used for the reported comparison. This keeps historical results reproducible as the [live controller](voice/talk.py) changes.
- [experiments/](experiments/) contains the independent paper verifier. The downloadable data include synthetic speech and scripted records only. Model weights, personal microphone recordings and third-party avatar frames are excluded.

Holt builds on the [course S2S pipeline at f652e37](https://github.com/hlt-cuhksz/S2S_pipeline/tree/f652e373ad55d1a36ac510b769841eb7070cfd60). See [attribution and data notes](THIRD_PARTY_NOTICES.md) for component sources and the scope of the release.
