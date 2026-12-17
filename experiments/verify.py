"""Recompute Holt's tables from saved policy outputs and timing events.

Run with Python 3.10+ from any directory. NumPy is optional for bootstrap replay.
No network, model weights, microphone, GPU, or write access is needed.
"""
import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run Python without -O to enable the verification assertions.")


def verify_integrity():
    required = {"replays.json","sessions.csv","browser.csv","commands.csv","contrasts.csv"}
    lines = (BASE / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
    assert len(lines) == len(required)
    for line in lines:
        digest, name = line.split("  ",1)
        assert name in required, name
        required.remove(name)
        assert hashlib.sha256((BASE/name).read_bytes()).hexdigest() == digest, name
    assert not required
    print("All five source data files match their SHA-256 checksums.")


def table(name):
    with (BASE / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def norm(words):
    s = "".join(words) if isinstance(words, list) else words
    return re.sub(r"[\W_]+", "", s.lower())


def exact(a, b):
    return bool(norm(b)) and norm(a) == norm(b)


def coverage(text, terms):
    full = norm(text)
    locations = [full.find(t) for t in terms]
    return all(full.count(t) == 1 for t in terms) and locations == sorted(locations)


def score(case, mode):
    t, x, s = case["script"], case["policies"][mode], case["sentences"]
    delivered = x["played"] + x["reply"]
    again = x["second"]
    if again:
        delivered = x["played"] + x["reply"][:1] + again["reply"]
    side = not t["aside"] or bool(re.search("七|7", norm(x["aside"])))
    task = coverage(delivered, t["anchors"]) and side and not x.get("unexpected")
    stop = recall = resume = None
    joint = task
    if t["target"]:
        k = t["target"] - 1
        stop = x["stopped"] and x["pause_action"] and x["ack"] == ("别说" not in t["commands"][0])
        recall = exact(x["recall"], s[k - 1])
        resume = exact(x["reply"], s[k:])
        if t["secondary"]:
            resume = bool(resume and again and exact(again["recall"], s[k])
                          and exact(again["reply"], s[k + 1:]))
        joint = task and stop and recall and resume
    result = dict(task=task, stop=stop, recall=recall, resume=resume, joint=joint)
    assert result == x["logged"], (case["id"], mode, result, x["logged"])
    return result


def check_boundary(c, new=False, delay=0):
    t = c["script"]
    ends = c["new_ends" if new else "ends"]
    k = t["target"] - 1
    cut = ends[k - 1] + round((ends[k] - ends[k - 1]) * t["fraction"])
    truth = sum(e <= cut for e in ends)
    assert truth == k
    reported, complete, is_match = c["new_checkpoint" if new else "original_checkpoint"]
    assert reported == cut and complete == k and is_match == 1
    if not new:
        assert all(x["position"] == cut for x in c["policies"].values())
        assert exact(c["policies"]["C"]["checkpoint"], c["sentences"][k - 1])
    lengths = [len(sentence.strip()) for sentence in c["sentences"]]
    estimated = sum(220 * sum(lengths[:i + 1]) <= cut / 22.05 + delay
                    for i in range(len(ends)))
    return int(estimated == k), int(complete == k and is_match), cut


def bootstrap(scores):
    # Preserve the original random-number order across metrics and policy pairs.
    try:
        import numpy as np
    except ImportError:
        print("NumPy unavailable. Skipped only the optional topic bootstrap.")
        return
    rng = np.random.default_rng(7302)
    for baseline in ("A", "B", "C0", "E"):
        for key in ("task", "joint", "resume"):
            delta = [int(x[key]) - int(y[key]) for x, y in zip(scores["C"], scores[baseline])
                     if x[key] is not None]
            cluster = np.array(delta).reshape(16, -1).mean(axis=1)
            draws = cluster[rng.integers(0, 16, size=(5000, 16))].mean(axis=1)
            if key == "task":
                low, high = np.percentile(draws, (2.5, 97.5))
                row = next(x for x in table("contrasts.csv") if x["contrast"] == "C-" + baseline)
                result = [round(float(f * 100), 2) for f in (cluster.mean(), low, high)]
                assert result == [float(row[k]) for k in ("delta_pp", "low", "high")]
                if baseline == "B":
                    assert result == [47.5, 36.25, 58.75]
                    print("Holt minus stop only, percentage points and 95% interval:", result)


def audit_breakdowns(cases, scores):
    """Cross-check the new paired results and the prespecified scenarios."""
    specs = {
        "uninterrupted": (None, 0, [9, 9, 9, 9, 9]),
        "pause": (2, .28, [4, 2, 1, 8, 8]),
        "stop": (3, .57, [4, 0, 0, 8, 8]),
        "aside": (2, .73, [8, 1, 1, 13, 13]),
        "double": (2, .46, [5, 1, 1, 13, 13]),
    }
    assert Counter(c["script"]["split"] for c in cases) == {"main": 60, "transfer": 20}
    print("Table 2. Task successes per scenario, out of 16 (A B C0 E C)")
    for kind, (target, fraction, counts) in specs.items():
        indices = [i for i,c in enumerate(cases) if c["script"]["scenario"] == kind]
        assert len(indices) == len({cases[i]["script"]["topic"] for i in indices}) == 16
        for i in indices:
            c = cases[i]
            t, p = c["script"], c["policies"]
            assert (t["target"], t["fraction"]) == (target, fraction)
            assert t["secondary"] == (kind == "double")
            assert bool(t["aside"]) == (kind == "aside")
            assert len(c["sentences"]) == len(t["anchors"]) == 4
            assert p["A"]["played"] == c["sentences"]
            for mode in ("A","B","C0","E","C"):
                assert p[mode].get("asr") == p["C"].get("asr")
                if target and mode != "A":
                    assert p[mode]["played"] == c["sentences"][:target-1]
                if kind == "double":
                    z = p[mode]["second"]
                    if mode in ("E","C"):
                        e = c["ends"]
                        assert z and z["position"] == e[1]-e[0]+round(.5*(e[2]-e[1]))
                    else:
                        assert z is None
        totals = [sum(scores[m][i]["task"] for i in indices) for m in ("A","B","C0","E","C")]
        assert totals == counts
        print(kind, totals)
    assert [r["task"] for r in scores["C"]] == [r["task"] for r in scores["E"]]
    pairs = Counter((int(c["task"]), int(b["task"])) for c,b in zip(scores["C"],scores["B"]))
    assert pairs == {(1,1):11,(1,0):40,(0,1):2,(0,0):27}
    exceptions = [c["id"] for c,sc,sb in zip(cases,scores["C"],scores["B"]) if sb["task"] and not sc["task"]]
    assert exceptions == ["080","089"]
    print("Paired task outcome (Holt, stop only):", dict(pairs), "stop-only wins", exceptions)
    misses = Counter()
    for c, row in zip(cases, scores["C"]):
        if not row["task"]:
            text = norm(c["sentences"])
            counts = [text.count(term) for term in c["script"]["anchors"]]
            misses[(0 in counts, max(counts)>1)] += 1
    assert misses == {(True, False):19,(False, True):9,(True, True):1}
    print("Holt failures (missing term, repeated term):",dict(misses))
    assert all(s in norm(cases[0]["sentences"]) for s in ("细沙", "夕阳"))
    assert "鲜奶" in cases[60]["sentences"][0] and "牛奶" in norm(cases[60]["policies"]["B"]["reply"])
    assert "身份证" in cases[69]["sentences"][0] and "证件" in norm(cases[69]["policies"]["B"]["reply"])
    for i in (30,64):
        c = cases[i-20]
        assert c["new_ends"][0] <= c["new_checkpoint"][0] < 22050 * .22 * len(c["sentences"][0].strip())
    c64 = cases[64-20]
    difference_ms = 220 * len(c64["sentences"][0].strip()) - c64["new_checkpoint"][0]/22.05
    assert round(difference_ms,1) == 1.1
    for i in (22,25,27,28,29):
        c = cases[i-20]
        assert c["script"]["prompt"] in (BASE/"demo.md").read_text(encoding="utf8")
        assert c["policies"]["C"]["logged"]["joint"] == 1
        assert all(q in (BASE/"demo.md").read_text(encoding="utf8") for q in c["script"]["commands"])
    for mode, total in (("C",42),("B",4)):
        assert sum(row["task"] for row in scores[mode] if row["stop"] is not None) == total
    assert sum(bool(c["policies"]["C"]["ack"]) for c in cases if c["script"]["target"]) == 51
    assert sum("别说" in c["script"]["commands"][0] for c in cases if c["script"]["target"]) == 13


def audit_latency():
    events = table("browser.csv")
    assert [x["event"] for x in events] == ["first_audio","clip","backchannel","clip","backchannel",
                                             "clip","muted","frozen","stop"]
    assert [x["clip"] for x in events if x["event"]=="clip"] == ["2","3","0"]
    assert [norm(x["word"]) for x in events if x["event"]=="backchannel"] == ["嗯","对"]
    assert [int(x["samples"]) for x in events if x["samples"]] == [0,27776,49280,79744,79744,79744]
    t = [float(x["at_ms"]) for x in events]
    assert t == sorted(t)
    assert [round(t[i]-t[5],1) for i in (6,8)] == [476.4,1460.6]
    assert round((t[8]-t[0])/1000,2)==4.57
    print("Browser stop clip to local mute / server stop event (ms):",round(t[6]-t[5],1),round(t[8]-t[5],1))
    assert len(table("sessions.csv")) == 10
    for tag, expected in (("before", [2181,2241,2341,61,822]), ("after",[2023,2061,2141,61,821])):
        rows = [r for r in table("sessions.csv") if r["version"]==tag]
        assert sorted(int(r["session"]) for r in rows) == list(range(5))
        play = sorted(float(r["last_acoustic_to_play_ms"]) for r in rows)
        values = [min(play), statistics.median(play), max(play)]
        values += [statistics.median(float(r[k]) for r in rows) for k in ("local_mute_ms","backend_stop_ms")]
        assert [round(v) for v in values] == expected
        print(tag,"playback min/median/max, mute and server stop medians (ms):",values)



def replay():
    cases = json.loads((BASE / "replays.json").read_text(encoding="utf-8"))
    assert [int(x["id"]) for x in cases] == list(range(20, 100))
    assert list(Counter(x["script"]["topic"] for x in cases).values()) == [5] * 16
    assert Counter(x["script"]["scenario"] for x in cases) == dict.fromkeys(
        ("uninterrupted", "pause", "stop", "aside", "double"), 16)
    for k in range(0, 80, 5):
        assert len({x["script"]["topic"] for x in cases[k:k+5]}) == 1
    interrupted = [c for c in cases if c["script"]["target"]]
    assert len(interrupted) == 64 and sum(c["earlier_resume"] for c in interrupted) == 48
    expected = {"A": [30, 0, 0, 0, 9], "B": [13, 64, 0, 0, 9], "C0": [12, 64, 0, 0, 9],
                "E": [51, 64, 64, 64, 51], "C": [51, 64, 64, 64, 51]}
    scores = {}
    print("Table 2. Task/80 Stop/64 Recall/64 Resume/64 Joint/80")
    for name, totals in expected.items():
        rows = [score(c, name) for c in cases]
        sums = [sum(r[k] for r in rows if r[k] is not None) for k in rows[0]]
        assert sums == totals, (name, sums)
        scores[name] = rows
        print(name, sums)
    assert [r["task"] for r in scores["C"]] == [
        coverage(c["sentences"], c["script"]["anchors"]) for c in cases]
    assert [sum(r["task"] for r, c in zip(scores["C"], cases) if c["script"]["split"] == s)
            for s in ["main", "transfer"]] == [42, 9]
    assert not scores["C"][0]["task"] and scores["C"][0]["resume"]
    assert cases[2]["ends"][:2] == [141568, 288000]
    assert cases[2]["policies"]["C"]["position"] == 182569
    audit_breakdowns(cases,scores)
    b22 = cases[2]["policies"]["B"]
    assert norm(b22["recall"]) == "我还没有说完第一句话"
    assert norm(b22["played"] + b22["reply"]).count("沙滩") == 2
    bootstrap(scores)
    print("Section 5. Timer and playback out of 64")
    for new, delay, count in [(False, 0, 64), (False, 400, 62), (False, 1400, 60), (True, 0, 62)]:
        data = [check_boundary(c, new, delay) for c in interrupted]
        a, b = sum(r[0] for r in data), sum(r[1] for r in data)
        wrong = [x["id"] for x, r in zip(interrupted, data) if not r[0]]
        assert (a, b) == (count, 64)
        if new:
            assert wrong == ["030", "064"]
        print("new" if new else "original", delay, a, b, "timer errors", wrong)
    garden, zoo = cases[65-20], cases[30-20]
    cut = check_boundary(garden)[2] / 22050
    times = [cut, garden["ends"][1] / 22050, .22 * sum(len(x.strip()) for x in garden["sentences"][:2]), cut + .4]
    assert [round(x, 2) for x in times] == [6.20, 7.34, 6.38, 6.60]
    times = [zoo["new_ends"][0] / 22050, check_boundary(zoo, True)[2] / 22050,
             .22 * len(zoo["sentences"][0].strip())]
    assert [round(x, 2) for x in times] == [4.01, 5.27, 5.72]

def timing():
    fields = ["endpoint_ms", "asr_compute_ms", "llm_or_plan_ms", "tts_ms",
              "last_acoustic_to_play_ms", "stall_ms"]
    tts = []
    for tag, target, n, clip_count in [("before", [340,249,523,1289,2241,520], 3, 13),
                                       ("after", [342,246,533,1082,2061,0], 5, 15)]:
        rows = [r for r in table("sessions.csv") if r["version"] == tag]
        assert len(rows) == 5
        med = [statistics.median(float(r[f]) for r in rows) for f in fields]
        tts.append(med[3])
        passed = sum(all(r[f] == "True" for f in ("interrupt", "recall", "resume", "pause_cue")) for r in rows)
        assert [round(m) for m in med] == target and passed == n
        if tag == "after":
            assert sorted(float(r["stall_ms"]) for r in rows) == [0, 0, 0, 0, 40]
        print("Earlier loopback (supplement).", tag, med, passed, "of 5 passed")
        for subset, size, expected in (("commands",15,clip_count), ("negative",12,12)):
            subset_rows = [r for r in table("commands.csv") if r["version"] == tag and r["subset"] == subset]
            count = sum(x["expected"] == x["actual"] for x in subset_rows)
            assert len(subset_rows) == size and count == expected
            print(subset, count, "of", size)
    assert round(100 * (1 - tts[1] / tts[0])) == 16
    command_errors = [r for r in table("commands.csv") if r["expected"] != r["actual"]]
    assert [(r["version"],r["id"],r["text"]) for r in command_errors] == [
        ("before","8","积蓄。"),("before","13","你刚刚说过哪儿啊？")]
    events = table("browser.csv")
    at = lambda k: [float(x["at_ms"]) for x in events if x["event"] == k]
    start, mute, clips = at("first_audio")[0], at("muted")[0], at("clip")
    assert len(at("backchannel")) == 2 and len(at("muted")) == 1
    result = [round((x - start) / 1000, 2) for x in clips + [mute]]
    latency = round((mute - clips[-1]) / 1000, 2)
    assert result == [.35, 1.36, 3.11, 3.59] and latency == .48
    print("Earlier browser trace (supplement). Clip starts and mute in seconds:", result, "delay", latency)


if __name__ == "__main__":
    verify_integrity()
    replay()
    timing()
    audit_latency()
    print("All executed checks passed.")
