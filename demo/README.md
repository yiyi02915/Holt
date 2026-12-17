# Holt demonstration

[Download the 1080p film](https://github.com/yiyi02915/Holt/releases/download/v2.0.0/Holt_Demo.mp4) · [MP4 in the repository](Holt_Demo.mp4) · [English and Chinese subtitles](Holt_Demo.srt) · [Full test instructions](../voice_eval/instructions.csv)

The first two scenes are edited extracts from separate real-model WebSocket sessions with synthetic Mandarin user speech. Time between turns is shortened, so use the [original measurements](../voice_eval/latency_medians.csv) for timing. The city walk is a continuous recording of the browser with synthetic microphone input. The demo illustrates behavior. The two result screens summarize separate fixed-input studies.

## Rehearsal script and expected behavior

Start a fresh chat for each scene. Use the [browser setup](../docs/live.md) and headphones. Wording varies across live generations.

| Time | Spoken input or action | What to check |
|---|---|---|
| 00:00 | 今晚想吃番茄面，教我从切番茄开始做吧。 | Holt starts the recipe. |
| 00:04 | 嗯。 | The short backchannel overlaps playback. The reply continues. |
| 00:07 | 哎，等一下，番茄要去皮吗？ | Holt yields, then answers the question. The interrupted sentence stays pending. |
| 00:12 | System explanation | The player reports consumed samples. The controller distinguishes completed and unfinished sentences. |
| 00:37 | 好，继续。 | The original side answer has finished. Holt restarts the blanching step. This is ordinary continuation. |
| 00:42 | Earlier system comparison | On the 14 matched side questions with overlap for both systems, both answered 14 correctly. New items after continuation occurred in 14 earlier Holt sessions and 9 MiniCPM-o sessions. |
| 00:53 | 明天出差两天，穿深蓝西装去见客户，帮我过一遍行李清单。 | Begin a packing list. |
| 01:07 | 等等，深蓝色的西装配什么颜色的衬衫啊？ | Speak during the packing reply. Let Holt recommend a color and begin the next sentence. |
| 01:15 | 好，那你接着说吧。 | Speak over the shirt advice. The intended target here is the packing list. An explicit pause should retain the aside. |
| 01:17 | Listen to both replies | With the same input clips, the earlier system described white shirts. Revised Holt returned to packing spare shirts, a tie and toiletries. |
| 01:29 | Matched development experiment | A new literal term occurred in 1/16 earlier and 15/16 revised mid-answer runs. The 16 after-answer controls had 0 second interruptions. |
| 01:44 | 帮我安排一下城市漫步，依次提到老街、广场、钟楼、河畔。每项说一句短话，一共四句。 | Browser recording begins. Try “嗯” and “对” while Holt speaks. |
| Later in the walk | 停一下。你刚才说到哪里了？继续往下说。 | Give these as three separate turns. Listen for a spoken pause acknowledgment, a recap of the last complete sentence and a restart of the unfinished sentence. |

In the packing demonstration the continuation was triggered after 3.2 seconds of accumulated side-answer speech. The scored sessions used 2.2 seconds and fixed numerical questions. Neither natural example is counted in the experiment. The MiniCPM-o comparison used a different configuration and only ordinary continuation. See [scope and scripts](../voice_eval/README.md).

The video and thumbnail show a rendered avatar. Supply your own licensed images to run a local portrait. No model weights, avatar image sequence or private user audio is included.
