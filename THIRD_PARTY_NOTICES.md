# Sources and scope of distribution

Holt is a CSC6052 course project on conversational interruption and playback memory. The [course starter](https://github.com/hlt-cuhksz/S2S_pipeline/tree/f652e373ad55d1a36ac510b769841eb7070cfd60) provided the initial speech-to-speech architecture. This repository distributes the Holt implementation and experiment material. The complete starter history and its provider setup are excluded.

The following upstream projects provide code, models or model formats used in the experiments. Consult their terms before downloading weights, running services or redistributing derived material.

- [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) and [Qwen3-ASR-0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) for Mandarin recognition.
- [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B) and [vLLM](https://github.com/vllm-project/vllm) for generation.
- [CosyVoice](https://github.com/FunAudioLLM/CosyVoice) and [CosyVoice-300M-SFT](https://huggingface.co/FunAudioLLM/CosyVoice-300M-SFT) for synthetic Mandarin speech.
- [Silero VAD](https://github.com/snakers4/silero-vad) and [ONNX Runtime](https://github.com/microsoft/onnxruntime) for microphone activity detection.

The release contains scripted prompts, generated responses, synthetic audio, timing records and derived scores. The video includes the rendered screen recording. The source package excludes personal microphone recordings, model checkpoints, private configuration, UE5 projects and standalone avatar assets. Use independently licensed frames for the optional local portrait.

The student selected the research question, proposed using speech progress for memory, specified interruption and continuation behavior, and tested the interactive system by microphone. OpenAI Codex assisted with implementation, synthetic testing, analysis and documentation. Deterministic checks score the timing and literal results. Codex reviewed semantic labels in a single pass. The separate regular comparison used [MiniCPM-o 4.5](https://huggingface.co/openbmb/MiniCPM-o-4_5). Independent transcription used Qwen3-ASR-1.7B and Qwen3-ForcedAligner-0.6B.
