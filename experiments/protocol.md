This protocol covers the earlier frozen replay. See the [current voice experiment](../voice_eval/README.md) for the two-interruption study.

# How the Holt study was scored

Can an assistant resume an interrupted plan more accurately by keeping the unfinished reply? When does counting audio samples help more than estimating speech duration?

## What the numbers describe

The frozen comparison uses 16 evaluation topics and five prompt forms per topic. IDs 020–079 cover 12 outing topics and IDs 080–099 cover four transfer topics. The 20 development scripts (000–019) do not enter the reported totals. All five policies receive the same starting plan for a given ID. There are 80 scripts, 400 policy outputs, 64 first interruptions per policy and 16 opportunities for a second interruption. The two recordings of a plan share the same text. Repeated clips and repeated policy outputs are dependent observations.

The first three rows below cover the course comparison. The remaining two probe the effect of the stored text and the clock.

| Policy | What happens at the scripted cut |
|---|---|
| A, finish turn | Finish the initial reply, then process follow-up requests. |
| B, stop only | Halt playback and discard the partial assistant turn. Retain the user's query and prior history. |
| C, playback memory | Keep the interrupted request, last complete sentence and remaining reply. Count final samples consumed by the player. |
| C0, full text | Halt and record the full reply as complete, including text the listener has yet to hear. |
| E, timer | Retain the plan as in C. Estimate each sentence duration at 220 ms per character after stripping outer whitespace, with punctuation included. |

## Replay and scoring details

The output rate is 22,050 Hz. For one-based target sentence j with cumulative end samples e and within-sentence fraction f, use e[j−1] + round(f × (e[j] − e[j−1])). The first completed sentence count equals the number of endpoints at or below that sample. The timer also receives 0, 400 or 1,400 ms of extra elapsed time without advancing the samples. The resynthesis condition uses new endpoints and no extra time. The 1.4-second test changes only the timer input. It does not estimate the incidence of real stalls.

The script distinguishes cuts in sentence 2 and sentence 3 by position. The five command sets rotate across scenarios. In the archived replay, an explicit quiet request suppresses the cue. The live demonstration can use a different cue policy. In the double scenario a correct first continuation leads to a second injected cut halfway through original sentence 3. For scoring, only the first sentence of the resumed plan counts before the second restart. This is a controller check with known cut locations. No second round of live speech detection is implied.

The text checker lowercases, removes punctuation, underscores and whitespace, then tests the four Mandarin terms as literal substrings, each exactly once in order. It excludes incomplete fragments and requested recaps. A side answer must include 七 or 7. An unsolicited response to a pause fails the task. Joint success also requires every applicable interaction check. For an exact restart, the full normalized remaining text must match the saved original. For a double cut, the second recap and restart must also match.

| Scenario | Scripts | A | B | C0 | E | C |
|---|---:|---:|---:|---:|---:|---:|
| Uninterrupted | 16 | 9 | 9 | 9 | 9 | 9 |
| Pause during sentence 2 | 16 | 4 | 2 | 1 | 8 | 8 |
| Stop during sentence 3 | 16 | 4 | 0 | 0 | 8 | 8 |
| Side question | 16 | 8 | 1 | 1 | 13 | 13 |
| Two cuts | 16 | 5 | 1 | 1 | 13 | 13 |
| Total | 80 | 30 | 13 | 12 | 51 | 51 |

In the paired result for C versus B, C alone passed 40 scripts, B alone passed two, both passed 11 and both failed 27. The net difference is 38/80. The 95% percentile interval resamples whole topics (16 clusters, 5,000 draws, seed 7302). It measures variation across topics using the same synthetic speaker.

## Failure analysis

The 29 plans that C failed already violated the literal term rule before interruption. Nineteen omitted at least one term without repetition, nine repeated at least one term without omission, and one did both. In 020, 细沙 and 夕阳 convey related meanings but miss 沙滩 and 日落. By contrast, B's new replies on 080 and 089 supplied 牛奶 and 证件 after the original had used 鲜奶 and 身份证. The literal score can therefore reward a semantic repetition. These examples inform interpretation and do not change the specified metric.

## Three timing measurements

1. The policy replay uses fixed cuts and recorded command decisions. It measures recovery at an indicated cut. It cannot measure the rate of missed live interruptions.
2. The earlier server loopback uses five sessions per version on a local WebSocket, one initial question and 20 ms software playback steps. The acoustic reference uses the first or last 20 ms input frame above an RMS threshold of 240 in signed 16-bit PCM. The player uses a local speech trigger. The measures include the stop event, cue choice, first recap and first resumed sentence. Table 4 shows medians across sessions. The brackets on the playback row are observed minima and maxima.
3. The later Chromium trace uses synthetic clip start times and waits for evidence of an interruption before muting. Two backchannels occur without an intervening mute. The stop clip starts at 5,457.7 ms on the trace clock. Mute occurs at 5,934.1 ms and the browser records the server stop event at 6,918.3 ms. Both differences use the same clip start. First audio at 2,348.3 ms is the origin of Figure 3. This one trace cannot establish a false-interruption rate or a latency distribution.

## Implementation and scope

The course starter is [S2S_pipeline, f652e37](https://github.com/hlt-cuhksz/S2S_pipeline/tree/f652e373ad55d1a36ac510b769841eb7070cfd60). The modules add playback-aware recovery and dialogue control. The replay shuffles policy order with seed 951 plus the numeric script ID. Identical follow-up model requests use cached outputs. Different policies can require different numbers of generation calls.

The measurements used an NVIDIA H100 80 GB under Ubuntu 22.04.4. Qwen3.5-27B ran with vLLM 0.25.1 in bfloat16 (temperature 0.55, top-p 0.92, top-k 20, seed 41, 210-token cap). A short initial plan could receive a follow-up request with seed 47 and a 140-token cap. Qwen3-ASR-0.6B used qwen-asr 0.0.6 and PyTorch 2.9.1 with CUDA 12.8. CosyVoice-300M-SFT used PyTorch 2.3.1 and CUDA 12.1. The synthetic Mandarin command and assistant voices used seeds 109 and 17. Model names, library versions and configuration fingerprints do not by themselves establish the identity of every weight shard.

## Public replication materials

The [Holt repository](https://github.com/yiyi02915/Holt) contains the conversational application, the evaluation scripts, the exact prompts, the report verifier and the pinned CPU environment. The [v1.0.0 release](https://github.com/yiyi02915/Holt/releases/tag/v1.0.0) distributes the original and resynthesized waveforms and their cached records. The [runner](https://github.com/yiyi02915/Holt/blob/v1.0.0/scripts/full_replay.py) verifies the following SHA-256 values and then checks each record against the file manifest.

```text
a0d34e7a9d30ef37f1e86329c02d927e3c3c2c8c88f16c3691d0ab441b33a2b5  Holt-original.zip
93ec0fe3156a0782f686c4f400135e0002238cac7acfb3e70384b2baa734253d  Holt-resynthesized.zip
```

See README.md for commands. Both paths are CPU-only. Replaying cached requests does not rerun the models. The compact supplement needs no downloads to recompute the main tables.
