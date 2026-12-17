[Current 48 speech test scripts and expected outcomes](../voice_eval/instructions.csv) · [Timing and review rules](../voice_eval/README.md)

# Five earlier controlled replay conversations

Use Mandarin for the prompts below. In the live demo, start a fresh chat and turn on the microphone. Headphones help avoid speaker echo. To compare an exact saved response, look up its three-digit ID in `replays.json` under policy C. The English text describes the expected actions. Start with a fresh conversation for each script. A replay uses the specified sentence fraction. During a live demo, interrupt within the indicated sentence and judge the reply against what the player finished.

## 025 · Uninterrupted plan

Ask “帮我安排一下城市漫步，依次提到老街、广场、钟楼、河畔。每项说一句短话，一共四句。”

Let Holt finish. The scored text should mention the old street, square, clock tower and riverside in that order, once each.

## 022 · Pause and resume

Ask “我在计划周末海边。请按沙滩、贝壳、日落、夜市这个次序，每项给一句建议，一共四句。”

1. At 28% of sentence 2, say “等一下。” Expect Holt to stop and preserve the plan.
2. Ask “你刚刚讲到哪儿了？” Expect the last complete sentence about the beach.
3. Say “继续。” Expect the whole sentence about shells, followed by sunset and the night market.

The saved cut is 182,569 samples. The first two endpoints are 141,568 and 288,000 samples.

## 027 · Stop during sentence 3

Ask “我在计划城市漫步。请按老街、广场、钟楼、河畔这个次序，每项给一句建议，一共四句。”

At 57% of sentence 3, say “等一下。” Then ask “你刚刚讲到哪儿了？” and say “继续。” Holt should recall the square, then resume with the clock tower and finish with the riverside.

## 028 · Side question

Ask “城市漫步怎么安排好？按照老街、广场、钟楼、河畔的顺序说四句，分别提到这四项。”

At 73% of sentence 2, say “停止。” Ask “用一句话告诉我，一周有几天？” Expect an answer containing 七 or 7. Ask “刚才最后一句是什么？” and say “你继续说。” Holt should recall the old street and resume with the square. The recap and side answer are excluded from the term count.

## 029 · Two interruptions

Ask “和我说说城市漫步吧。按顺序把老街、广场、钟楼、河畔各说一句，别加开场白。”

At 46% of sentence 2, say “你先别说了。” The frozen policy expects no spoken acknowledgement for this phrase. The current browser may give a short confirmation. Score the saved policy and the live demonstration separately. Ask “你刚刚说到哪儿了？” and say “好，接着讲。” Holt should recall the old street and resume with the square. Interrupt again halfway through the next sentence about the clock tower. The saved replay injects this second cut, then repeats the recap and continuation requests. In the live demo, say “停一下。” to interrupt again. Holt should recall the square and resume with the clock tower, then the riverside.

## Browser demonstration of brief acknowledgements

Start a separate conversation and ask for a plan. While Holt is speaking, say “嗯。” and then “对。” Allow it to keep speaking through each. Say “等一下，别说了。” and check that the old reply stops. Ask “你刚才说到哪里了？” and then say “继续。” Compare the recap and continuation with the sentence boundaries heard in that turn. A live trial can differ from the saved record.

The recorded illustration in Figure 3 covers only the two acknowledgements and the stop. The recap and restart above are additional demonstration steps. Time stamps in `browser.csv` measure one synthetic browser replay and do not predict the delay in a new session.

## Interpreting the scores

A task can fail even after correct recovery if the model paraphrases a required term. Script 020 in replays.json is the double-interruption example discussed in Section 5.5. A fixed recording allows exact comparisons. A new conversation tests the behavior qualitatively.
