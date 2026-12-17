# Live conversation setup

The paper can be reproduced on CPU with the [offline instructions](../voice_eval/README.md). This page is for running a new conversation on a Linux GPU host. It describes the environments used for the demo. It does not guarantee byte-identical new generations.

## 1. Prepare the browser service

Use Ubuntu 22.04 with Python 3.10, venv and a build toolchain if QuickJS needs to compile. From the repository root run the following.

```bash
python3.10 -m venv .web
source .web/bin/activate
python -m pip install -r requirements-web.txt
python -m pip install --no-deps silero-vad==6.2.1
python -m unittest voice.test_talk voice.test_speed voice.test_turns S2S_pipeline.experiment.test_playback
python -m voice.check_client
```

The service loads only the ONNX file from the Silero package. An explicit `HOLT_VAD_MODEL` path also works. The tested file `silero_vad/data/silero_vad.onnx` has SHA-256 `1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3`. The browser check uses a QuickJS sandbox. It tests JavaScript controls and buffering without browser hardware or an actual microphone.

## 2. Provision separate model workers

Use a compatible NVIDIA driver. The measurements used an H100 80 GB with driver 580.95.05. The workers have incompatible PyTorch requirements, so give each its own interpreter. Follow the linked upstream instructions with the versions below.

| Worker | Python | Packages and configuration |
|---|---|---|
| [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) | 3.12.13 | qwen-asr 0.0.6, PyTorch and torchaudio 2.9.1 with CUDA 12.8, transformers 4.57.6, NumPy 2.2.6. bfloat16 and 80 generated tokens at most. |
| [vLLM](https://github.com/vllm-project/vllm) | 3.11.15 | vLLM 0.25.1, PyTorch 2.11.0, transformers 5.14.1, NumPy 2.3.5. bfloat16, 4,096-token context, maximum two sequences, eager execution, thinking disabled. |
| [CosyVoice](https://github.com/FunAudioLLM/CosyVoice) | 3.10.12 | PyTorch and torchaudio 2.3.1 with CUDA 12.1, transformers 4.51.3, NumPy 1.26.4, onnxruntime-gpu 1.18.0. The repository must include the Matcha-TTS submodule. |

For the speaker model, use a CosyVoice checkout exposing `cosyvoice.cli.cosyvoice.CosyVoice` and `inference_sft`. Clone with `git clone --recursive https://github.com/FunAudioLLM/CosyVoice.git` and use the upstream installation instructions for the compatible version. The experiment used a locally maintained checkout. Compare the [source fingerprints](cosyvoice.sha256) from that checkout with `sha256sum -c /path/to/Holt/docs/cosyvoice.sha256` inside your CosyVoice directory. The repository does not bundle this external runtime.

Obtain each checkpoint from its provider under the applicable terms. Use [Qwen3-ASR-0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B), [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B) and [CosyVoice-300M-SFT](https://huggingface.co/FunAudioLLM/CosyVoice-300M-SFT). Keep the full folders, including the tokenizer, voice speaker file and model configuration, under a single model root.

```text
models/
├── Qwen3-ASR-0.6B/
├── Qwen3.5-27B/
└── CosyVoice-300M-SFT/
```

From the model root run `sha256sum -c /path/to/Holt/docs/models.sha256` to compare configurations. The original ModelScope cache labels were `master` with CreatedAt values 1769775377 (ASR), 1776959180 (LLM) and 1765941061 (TTS). These labels are mutable. The [configuration digests](models.sha256) and [worker metadata](../replay/data/models.json) provide more specific checks. For the live test, [the additional checkpoint manifest](checkpoints.sha256) includes the ASR, generation, synthesis and independent transcription weights present on the project host on 2026-12-17. The digests were collected after the runs. In a combined model root use `sha256sum -c /path/to/Holt/docs/checkpoints.sha256`. For the separate MiniCPM-o comparison see [the archived file revisions](../voice_eval/regular/manifest.json).

## 3. Start the service

Copy `.env.example` to `.env` and set absolute paths for the model root, CosyVoice checkout, three worker interpreters and selected GPU. The launcher reads the trusted local shell file at startup. Keep the Python 3.10 web environment activated.

```bash
cp .env.example .env
# Edit .env before starting the service.
bash scripts/start.sh
```

The foreground launcher checks for 79,000 MiB free initially and checks again before each model load. It exits on insufficient memory. The normal TTS worker loads before the accelerated worker. Set `HOLT_FAST_TTS=0` for the base worker alone. The same voice model is used in both paths. Worker logs stay in `logs/`. Press Ctrl+C to stop the launcher and its child processes.

The web service binds to `127.0.0.1:18769`. On a remote machine, forward that port over your existing SSH connection with `ssh -N -L 18769:127.0.0.1:18769 USER@HOST`. Open [Holt on localhost](http://127.0.0.1:18769) in a recent Chromium browser. Enable the microphone, ask a question, then try “嗯”, “等一下”, “刚才说到哪里了” and “继续”. See [the demo guide](../experiments/demo.md).

## 4. Optional local portrait

The client can display a locally rendered UE5 portrait. Supply your own licensed 512 × 512 JPEG frames on the **browser computer**. Use `l0.jpg` through `l38.jpg` for idle movement and `v0.jpg` through `v8.jpg` for mouth poses. Run `python scripts/avatar.py /path/to/frames` on that computer. The server allows only the expected frame names and the two local application origins. The voice service remains usable without a portrait. No UE5 project or third-party frames are distributed.

## Runtime settings and limits

Generation uses temperature 0.55, top-p 0.92, top-k 20, repetition penalty 1.06, seed 41 and up to 210 tokens. The study allowed an additional request with seed 47 and 140 tokens for a short plan. Synthetic user and assistant speech used seeds 109 and 17 respectively. The base TTS stream uses a 20-token hop. The accelerated path uses 36 tokens, stream scale 1.25 and 10 ms polling. It may retry the base worker before any audio is emitted. A mid-stream failure does not replay the beginning.

Input speech is processed at 16 kHz. Progress refers to 22,050 Hz mono output samples. The live endpoint uses `TalkSession` and `Conversation`. The shared base class retains older dialogue helpers for regression coverage. The conversational route uses its own planner and ASR context. Optional in-memory diagnostics default to off in this distribution. The demo is a loopback application without Internet-facing authentication.
