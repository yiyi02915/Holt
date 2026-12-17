#!/usr/bin/env bash
# Verify recorded PCM, regenerate all policies from cached requests, and re-score.
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
python3 -B - <<'PY'
from pathlib import Path as P
for prefix in ('regenerated','prior'):
 for k in ('tasks.json','protocol.json','clips','responses','continuations','traces'):
  f=P(prefix)/'data'/k
  if not f.exists():f.symlink_to(P('../../data')/k)
f=P('regenerated/runs/commands.json')
if not f.exists():f.symlink_to('../../runs/commands.json')
PY
sha256sum -c data/freeze.sha256
sha256sum -c data/native.sha256
python3 -B checks.py
dest=$(mktemp -d "$ROOT/tmp/recheck.XXXXXXXX")
for group in main regenerated; do
 src=$ROOT
 [[ "$group" == main ]] || src="$ROOT/regenerated"
 [[ ! -f "$src/runs/native/099-oracle.json" ]] && { echo "Incomplete: $group";exit 22; }
 target=$dest/$group
 mkdir -p "$target/runs"
 ln -s "$src/data" "$target/data"
 for k in native commands.json;do ln -s "$src/runs/$k" "$target/runs/$k";done
 (
 cd "$target"
 python3 -B "$ROOT/verify.py"
 python3 -B "$ROOT/score.py"
 for f in main.csv by_task.csv contrasts.csv clock.csv fidelity.csv failures.json synthesis.csv;do
  cmp "$src/runs/$f" "runs/$f"
 done
 )
done
for group in main control;do
 src=$ROOT
 [[ "$group" == main ]] || src="$ROOT/control"
 t="$dest/loop-$group"
 mkdir -p "$t/runs"
 ln -s "$src/runs/loop" "$t/runs/loop"
 ln -s "$ROOT/data" "$t/data"
 (cd "$t"; python3 -B "$ROOT/live.py" --summary
 for f in loop_summary.csv loop_checks.csv loop_detail.csv;do cmp "$src/runs/$f" "runs/$f";done)
done
python3 -B compare.py "$dest/comparison.csv" > "$dest/check.log"
cmp comparison.csv "$dest/comparison.csv"
echo "Verified both audio sets, 1,200 policy records, and 10 session logs in $dest"
