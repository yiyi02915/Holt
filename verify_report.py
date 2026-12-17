"""Check the archived evidence, then render the four CSC6052 report tables in order."""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import statistics

ROOT = Path(__file__).resolve().parent
VOICE = ROOT / "voice_eval"


def check_evidence() -> None:
    if not __debug__:
        raise RuntimeError("Run without -O so that all verification assertions are enabled.")
    for suite in ("voice_eval", "experiments"):
        p = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", f"{suite}/verify.py"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf8",
            env=dict(os.environ, OPENBLAS_NUM_THREADS="1"),
        )
        if p.returncode or "skip" in p.stdout.lower() and "numpy" in p.stdout.lower():
            sys.stderr.write(p.stdout + p.stderr)
            raise SystemExit(f"Incomplete {suite} check. Install voice_eval/requirements.txt.")
        print(f"Verified {suite}", file=sys.stderr)
    for line in (ROOT/"demo/SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
        digest, name = line.split("  ", 1)
        if hashlib.sha256((ROOT/"demo"/name).read_bytes()).hexdigest() != digest:
            raise ValueError("Demo file mismatch: " + name)


def records(name: str) -> list[dict]:
    with (VOICE / name).open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def tables() -> str:
    blocks = ["# Holt · Report tables", "Rebuild from the repository root with `python -X utf8 -B verify_report.py`. The speech and replay verifiers run first. The figures below use separate units of analysis."]

    def table(title, cols, rows):
        lines = ["| " + " | ".join(map(str, row)) + " |"
                 for row in [cols, ["---"] + ["---:"] * (len(cols) - 1), *rows]]
        blocks.extend(["## " + title, "\n".join(lines)])

    speech = {row["group"]: row for row in records("strict/results/summary.csv")}
    metrics = [
        ("Two confirmed interruptions", "second_interruption"),
        ("Correct number and unit before cue", "answer_before_go"),
        ("New literal target term", "literal_verified"),
        ("New item allowing synonyms", "verified_progress"),
        ("Direct return with a new item", "direct_new"),
        ("All four first mentioned in order", "verified_ordered"),
    ]
    table("Table 1 · Matched speech sessions, 16 per condition",
          ["Outcome", "Old, during", "Revised, during", "Revised, after"],
          [[name] + [speech[g][key] for g in ("old","mid","after")] for name,key in metrics])
    blocks.append("The last column is ordinary continuation. Only the last three rows use semantic review. These are known topics with one synthetic speaker.")

    cases = json.loads((ROOT/"experiments/replays.json").read_text(encoding="utf8"))
    modes = ["A", "B", "C0", "E", "C"]
    def totals(key, scenario=None):
        return [sum(int(c["policies"][m]["logged"][key] or 0) for c in cases
                    if scenario is None or c["script"]["scenario"] == scenario) for m in modes]
    rows = [[name] + totals("task", case) for name,case in [
        ("Uninterrupted /16","uninterrupted"), ("Early pause /16","pause"),
        ("Late stop /16","stop"), ("Side question /16","aside"), ("Two cuts to the plan /16","double")]]
    rows += [[name]+totals(key) for name,key in [
        ("Task successes /80","task"), ("Correct first stops /64","stop"),
        ("Exact recaps /64","recall"), ("Exact continuations /64","resume"), ("Joint passes /80","joint")]]
    table("Table 2 · Earlier frozen replay", ["Outcome"] + modes, rows)
    blocks.append("A finishes its turn. B stops and discards. C0 uses generated text as progress. E uses a timer. C uses played samples. All cuts were preset.")

    allrows = {r["system"]:r for r in records("regular/results/summary.csv")}
    shared = {r["system"]:r for r in records("regular/results/overlap.csv") if r["subset"]=="shared_overlap"}
    keys = [("Speech through a backchannel","bc_cont","continues"),
            ("Quiet before a restart","passed_stop","stopped"),
            ("Correct side answer","answered","answered"),
            ("New item after completed aside","ask_return","ask_return"),
            ("New item after stop or aside","returned","returned"),
            ("Four items in order","ordered","ordered")]
    table("Table 3 · Earlier configurations, ordinary continuation",
          ["Outcome","Holt","MiniCPM-o","Holt shared","MiniCPM-o shared"],
          [[name,allrows["holt"][a],allrows["mini"][a],shared["holt"][b],shared["mini"][b]]
           for name,a,b in keys])
    blocks.append("Shared means actual overlap in both systems. MiniCPM-o did not run Table 1.")

    # Round once, directly from the logged turns, including values near a half millisecond.
    medians = {r["turn"]:r for r in records("latency_medians.csv") if r["group"]=="mid"}
    raw = [r for r in records("latency_turns.csv") if r["group"]=="mid"]
    def median(turn, key):
        return statistics.median(float(r[key]) for r in raw if r["turn"]==str(turn))
    def fmt(n):
        x = float(n)
        return f"{x:,.0f}" if x >= 1 else f"{x:.2f}"
    metrics = ("endpoint_ms","asr_compute_ms","llm_ms","tts_first_ms","played_ms")
    table("Table 4 · Revised mid-answer condition, median ms across 16 topics",
          ["Turn","Endpoint","ASR compute","LLM or plan","TTS startup","Total"],
          [[name]+[fmt(median(i,k)) for k in metrics]
           for i,name in enumerate(["Initial request","Side question","Continuation"],1)])
    blocks.append("Total is measured from the end of user speech to the new reply’s first voiced PCM frame. The component medians overlap. The first unit was cached in " + medians["3"]["cache_hits"] + "/16 continuations.")
    return "\n\n".join(blocks)+"\n"


if __name__ == "__main__":
    check_evidence()
    output = tables()
    if sys.argv[1:] == ["--write"]:
        (ROOT/"docs/tables.md").write_bytes(output.encode())
    elif sys.argv[1:]:
        raise SystemExit("Usage: python -X utf8 -B verify_report.py [--write]")
    if output != (ROOT/"docs/tables.md").read_text(encoding="utf8"):
        raise ValueError("The saved report tables differ from the verified results.")
    print(output, end="")
