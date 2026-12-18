# Holt demonstration

[Download the 1080p film](https://github.com/yiyi02915/Holt/releases/download/v2.0.1/Holt_Demo.mp4) · [MP4 in the repository](Holt_Demo.mp4) · [English and Chinese subtitles](Holt_Demo.srt) · [Full test instructions](../voice_eval/instructions.csv)

**Demo V5 · 03:14 · 1080p** · [File checksums](SHA256SUMS.txt)

Holt introduces itself, then a dinner conversation shows what it means to listen while speaking. The cooking and packing examples use edited excerpts from separate WebSocket sessions with real models and synthetic Mandarin user speech. Gaps between turns are shorter in the edit. See the [original measurements](../voice_eval/latency_medians.csv) for timing. The city walk is a continuous browser recording with synthetic microphone input.

## Rehearsal script and expected behavior

Start a fresh chat for each scene. Use the [browser setup](../docs/live.md) and headphones. Wording varies across live generations.

| Time | Spoken input or action | What to check |
|---|---|---|
| 00:00 | Meet Holt | Holt explains how to interrupt a reply and return to a topic. |
| 00:13 | 今晚想吃番茄面，教我从切番茄开始做吧。 | Holt starts the recipe. |
| 00:18 | 嗯。 | The short backchannel overlaps playback. Holt keeps talking. |
| 00:20 | 哎，等一下，番茄要去皮吗？ | Holt yields and answers the question. The interrupted sentence stays pending. |
| 00:26 | Listening while speaking | Compare the two voice tracks. The controller uses playback progress to distinguish completed and unfinished sentences. |
| 00:55 | 好，继续。 | The side answer has finished. Holt restarts the blanching step. This is ordinary continuation. |
| 01:01 | Earlier system comparison | In 14 matched cases with overlap for both systems, each answered all 14 side questions correctly. After the user asked to continue, earlier Holt added a new item in 14 cases and MiniCPM-o in 9. |
| 01:20 | 明天出差两天，穿深蓝西装去见客户，帮我过一遍行李清单。 | Begin a packing list. |
| 01:31 | 等等，深蓝色的西装配什么颜色的衬衫啊？ | Speak during the packing reply. Let Holt recommend a color and begin the next sentence. |
| 01:39 | 好，那你接着说吧。 | Interrupt the shirt advice. Here the user wants to resume packing. An explicit pause would keep the aside. |
| 01:41 | Compare the two replies | Given the same input clips, earlier Holt kept describing shirts. Revised Holt returned to packing shirts, a tie and toiletries. |
| 02:00 | Matched development experiment | A new literal term occurred in 1/16 earlier and 15/16 revised mid-answer runs. The 16 after-answer controls had zero second interruptions. |
| 02:17 | 帮我安排一下城市漫步，依次提到老街、广场、钟楼、河畔。每项说一句短话，一共四句。 | The browser recording begins. Try “嗯” and “对” while Holt speaks. |
| 02:31 | 对。停一下。 | Listen for the spoken pause acknowledgment. |
| 02:38 | 你刚才说到哪里了？ | Holt recalls the last completed sentence. |
| 02:45 | 继续往下说。 | Holt restarts the unfinished sentence, then finishes the route. |

In the packing demonstration the continuation was triggered after 3.2 seconds of accumulated side-answer speech. The scored sessions used 2.2 seconds and fixed numerical questions. Neither natural example is counted in the experiment. The MiniCPM-o comparison used a different configuration and only ordinary continuation. See [scope and scripts](../voice_eval/README.md).

The video and thumbnail show a rendered avatar. Supply your own licensed images to run a local portrait. No model weights, avatar image sequence or private user audio is included.
