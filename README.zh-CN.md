# Holt 全双工交互数字人

[English](README.md) · [实验协议](experiments/protocol.md) · [评估数据](https://github.com/yiyi02915/Holt/releases/tag/v1.0.0) · [实时服务](docs/live.md)

Holt 用浏览器已播放的采样点数记录进度。用户说“嗯”“对”一类简短附和时，系统尽量保持连续播放。用户明确要求停下时，系统保留原问题、最后完整播放的句子和未完成内容。用户可以插问，再说“继续”从未说完的那句话接着听。

## 快速核对报告

使用 Python 3.10 或更新版本。在 Windows、macOS 和 Linux 上均可运行。无需 GPU、麦克风、模型权重或 API 密钥。

```bash
git clone --branch v1.0.0 --depth 1 https://github.com/yiyi02915/Holt.git
cd Holt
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

- [100 条评估输入](replay/data/tasks.json) 中有 20 条开发样例，正式结果只统计 80 条。每个话题包含无打断、暂停、停止、插问和二次打断五种场景。
- [400 条正式输出](experiments/replays.json) 来自五种策略。完整回放还包含开发集、一种使用参考指令的对照和第二套音频，因此共有 100 × 6 × 2 = 1,200 条记录。
- [原始结果](replay/runs/main.csv) 中，播放记忆完成 51/80 项任务，停止后丢弃未完成回答的策略完成 13/80 项。两者相差 47.5 个百分点。计时器在原始音频上同样完成 51/80 项。
- 在 64 个有打断的脚本中，为计时器额外增加 1.4 秒后，它正确定位了 60 个续答位置，播放记忆正确定位了 64 个。同文重合成时二者分别为 62 和 64。
- 回放使用合成语音、预设切点和缓存的模型回复。它能检查记忆恢复逻辑。真人对话中的误打断率、实际网络延迟和主观音色质量仍需单独测量。

[实时系统](voice/) 与 [论文实验快照](replay/) 分开放置。模型、软件环境、运行参数和形象素材的接入方式见 [部署文档](docs/live.md)。公开材料不含真人麦克风录音、模型权重或第三方 UE5 形象素材。
