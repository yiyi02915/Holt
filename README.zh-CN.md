# Holt 全双工交互数字人

[English](README.md) · [最新语音实验](voice_eval/README.md) · [语音指令及预期行为](voice_eval/instructions.csv) · [实时部署](docs/live.md)

**插问还在回答时，用户说“接着讲”，应该接回哪件事？** 在 16 个配对话题上，新版 Holt 有 15 次说出了原任务的新关键词，旧版有 1 次。两版都完成了 16 次二次截停。

[![Holt demonstration](demo/cover.jpg)](https://github.com/yiyi02915/Holt/releases/download/v2.0.1/Holt_Demo.mp4)

[下载视频 · 03:14](https://github.com/yiyi02915/Holt/releases/download/v2.0.1/Holt_Demo.mp4) · [剧本和预期行为](demo/) · [双语字幕](demo/Holt_Demo.srt) · [版本 v2.0.1](https://github.com/yiyi02915/Holt/releases/tag/v2.0.1)

Holt 用浏览器已播放的采样点数记录进度。用户说“嗯”“对”一类简短附和时，系统尽量保持连续播放。用户明确要求停下时，系统保留原问题、最后完整播放的句子和未完成内容。用户可以插问，再说“继续”从未说完的那句话接着听。

## 插问回答中途的第二次打断

新版把直接说“继续”解释为返回原任务，保留已经播完的内容和原任务断点，丢弃未说完的插问。明确说“暂停”时仍保存插问的进度。这个版本还增加了短指令同音识别复核。

在 16 个已知话题中，两版都完成了 16 次真实的二次截停。独立转写实际播放的音频后，旧版有 1/16 出现原任务新增关键词，新版为 15/16。按语义检查四项是否依次提及，新版为 13/16。等待插问播完再继续的对照组也有 15/16 出现新关键词，只有第一次打断。以上为单一合成女声的开发回归。

[语音实验目录](voice_eval/README.md) 内分开保存了[二次打断](voice_eval/strict/README.txt)与[常规交互](voice_eval/regular/README.txt)。用 Python 3.10 及以上版本运行下方命令，按报告顺序核对[全部四张表](docs/tables.md)。脚本分别核算最新语音回归、早期受控回放、常规对照和新版延迟。

```bash
git clone --depth 1 --branch v2.0.1 https://github.com/yiyi02915/Holt.git
cd Holt
python -m pip install -r voice_eval/requirements.txt
python -X utf8 -B verify_report.py
```

重算主指标无需显卡。16 个话题各有三条会话，共 48 条双向录音。每次打断必须出现至少一个 20 毫秒双向同时有声帧和有效截停，且第二次开口时插问尚未完成。新版在第二次开口到收到暂缓播放事件之间的中位时间是 840 毫秒，最长 1,740 毫秒。详见[主表](voice_eval/strict/results/summary.csv)、[配对表](voice_eval/strict/results/matched.csv)和[重新生成会话](voice_eval/README.md#run-new-sessions)。以下旧实验直接使用同一个仓库。

## 新版实测延迟

[144 个回合的明细](voice_eval/latency_turns.csv)与[逐组中位数](voice_eval/latency_medians.csv)均由主验证命令重算。新版打断组从用户语音结束到新回复首次有声，首问为 3,520 毫秒，插问为 3,060 毫秒，续答为 440 毫秒。续答首段有 15/16 命中缓存。这些数据来自软件播放。旧版缓存回放、真实扬声器和剪辑时长不能代替本组计时。

[模型校验和](docs/checkpoints.sha256)覆盖语音识别、语言模型、合成及独立评分模型的权重。新增会话的完整步骤见[实时复跑](voice_eval/README.md#run-new-sessions)。

## 单独复现原版固定切点实验

当前仓库也保留早期的固定切点实验，用于比较轮流说话、立即截停和保留断点三种策略。切点由脚本给定，双切场景在主任务已经恢复后再次打断主任务。

使用 Python 3.10 或更新版本。在 Windows、macOS 和 Linux 上均可运行。无需 GPU、麦克风、模型权重或 API 密钥。

```bash
python experiments/verify.py
```

程序先检查五个文件的 SHA-256，再根据原始文本和记录的时间重算表格。最后应看到 `All executed checks passed.`。如需复现置信区间，请使用 Python 3.10 或 3.11 的虚拟环境，先执行 `python -m pip install -r experiments/requirements.txt`，再运行同一条核对命令。

## 用合成音频重跑控制器

在 Linux 或 WSL2 中从仓库根目录运行。需要 Python 3.10、venv、Bash、curl 和 GNU coreutils。Ubuntu 缺少 venv 时需安装与 Python 版本对应的 venv 软件包。

```bash
python3.10 -m venv .venv
.venv/bin/python -m pip install -r replay/requirements.txt
.venv/bin/python scripts/full_replay.py
```

脚本会下载两个 ZIP，共约 158 MiB。它核对压缩包和内部 3,131 个文件，再在 `.replay/runs/` 下生成独立目录。结束时应看到 `Verified both audio sets, 1,200 policy records, and 10 session logs`。

离线复现时，提前安装依赖，把 [原始音频和记录](https://github.com/yiyi02915/Holt/releases/download/v1.0.0/Holt-original.zip) 与 [同文重合成音频和记录](https://github.com/yiyi02915/Holt/releases/download/v1.0.0/Holt-resynthesized.zip) 放入同一目录，无需解压。将最后一条命令改为 `.venv/bin/python scripts/full_replay.py --offline --assets /path/to/downloads`。

## 如何读结果

- [100 条评估输入](replay/data/tasks.json) 中有 20 条开发样例，正式结果只统计 80 条。每个话题包含无打断、暂停、停止、插问和主任务两次预设切点五种场景。
- [400 条正式输出](experiments/replays.json) 来自五种策略。完整回放还包含开发集、一种使用参考指令的对照和第二套音频，因此共有 100 × 6 × 2 = 1,200 条记录。
- [原始结果](replay/runs/main.csv) 中，播放记忆完成 51/80 项任务，停止后丢弃未完成回答的策略完成 13/80 项。两者相差 47.5 个百分点。计时器在原始音频上同样完成 51/80 项。
- 在 64 个有打断的脚本中，为计时器额外增加 1.4 秒后，它正确定位了 60 个续答位置，播放记忆正确定位了 64 个。同文重合成时二者分别为 62 和 64。
- 回放使用合成语音、预设切点和缓存的模型回复。它能检查记忆恢复逻辑。真人对话中的误打断率、实际网络延迟和主观音色质量仍需单独测量。

[实时系统](voice/) 与 [论文实验快照](replay/) 分开放置。模型、软件环境、运行参数和形象素材的接入方式见 [部署文档](docs/live.md)。公开材料不含真人麦克风录音、模型权重或可独立使用的 UE5 形象资产。
