#!/usr/bin/env bash
# Foreground demo. Only stop processes launched by this invocation.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then set -a; source ./.env; set +a; fi
: "${HOLT_MODELS:?Set HOLT_MODELS in .env}"
: "${HOLT_COSYVOICE:?Set HOLT_COSYVOICE in .env}"
: "${HOLT_LLM_PYTHON:?Set HOLT_LLM_PYTHON in .env}"
: "${HOLT_ASR_PYTHON:?Set HOLT_ASR_PYTHON in .env}"
: "${HOLT_TTS_PYTHON:?Set HOLT_TTS_PYTHON in .env}"
export MODELS="$HOLT_MODELS" REPO="$HOLT_COSYVOICE" HOLT_FAST_TTS="${HOLT_FAST_TTS:-1}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 PYTHONNOUSERSITE=1
export CUDA_VISIBLE_DEVICES="${HOLT_GPU:-0}" CUDA_DEVICE_ORDER=PCI_BUS_ID
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export VLLM_NO_USAGE_STATS=1 VLLM_ENABLE_V1_MULTIPROCESSING=0 VLLM_WORKER_MULTIPROC_METHOD=spawn
export VLLM_HOST_IP=127.0.0.1 VLLM_LOOPBACK_IP=127.0.0.1 VLLM_LOGGING_LEVEL=WARNING
export XDG_CACHE_HOME="$PWD/cache" TMPDIR="$PWD/cache/tmp"
export VLLM_RPC_BASE_PATH="$TMPDIR" TORCH_EXTENSIONS_DIR="$PWD/cache/torch_ext"
export PYTHONPATH="$PWD"
mkdir -p "$TMPDIR" logs
[[ "$CUDA_VISIBLE_DEVICES" =~ ^[0-9]+$ && "$HOLT_FAST_TTS" =~ ^[01]$ ]] || exit 2
for py in "$HOLT_LLM_PYTHON" "$HOLT_ASR_PYTHON" "$HOLT_TTS_PYTHON"; do
  [[ -x "$py" ]] || { echo "Missing Python interpreter $py" >&2; exit 2; }
done
for f in Qwen3.5-27B/config.json Qwen3-ASR-0.6B/config.json CosyVoice-300M-SFT/cosyvoice.yaml; do
  [[ -r "$MODELS/$f" ]] || { echo "Missing $MODELS/$f" >&2; exit 2; }
done
[[ -f "$REPO/cosyvoice/cli/cosyvoice.py" && -d "$REPO/third_party/Matcha-TTS" ]] || {
  echo "Check HOLT_COSYVOICE and its submodules" >&2; exit 2;
}
python3 -B - <<'PY'
import socket
from voice.serve import PORT
from voice.hearing import model
model()
with socket.socket() as s:
    s.bind(("127.0.0.1", PORT))
PY
check_vram() {
  local free
  free=$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-gpu=memory.free --format=csv,noheader,nounits)
  if [[ ! "$free" =~ ^[0-9]+$ ]] || (( free < $1 )); then
    echo "Stopped before model load. GPU $CUDA_VISIBLE_DEVICES has $free MiB free, need $1 MiB." >&2
    exit 47
  fi
}
pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
run=$(mktemp -d "$PWD/logs/launch.XXXXXXXX")
echo "Worker logs in $run"
worker() {
  local name=$1 required=$2 log="$run/$1.log" pid
  shift 2
  check_vram "$required"
  "$@" >"$log" 2>&1 &
  pid=$!
  pids+=("$pid")
  for ((t=0;t<600;t++)); do
    if ! kill -0 "$pid" 2>/dev/null; then tail -n 15 "$log" >&2; exit 1; fi
    if grep -q '^READY ' "$log"; then echo "$name ready"; return; fi
    sleep 1
  done
  echo "$name timed out" >&2
  exit 1
}
check_vram 79000
worker llm 67000 env PYTHONPATH="" "$HOLT_LLM_PYTHON" -B -u voice/large.py
worker asr 4200 env PYTHONPATH="${HOLT_ASR_SOURCE:-}" "$HOLT_ASR_PYTHON" -B -u voice/worker.py asr
worker tts 6500 env HOLT_FAST_TTS=0 "$HOLT_TTS_PYTHON" -B -u voice/worker.py tts
if [[ "$HOLT_FAST_TTS" == 1 ]]; then
  worker fast 7100 env HOLT_FAST_TTS=1 "$HOLT_TTS_PYTHON" -B -u voice/worker.py tts
fi
python3 -B -m voice.transport
python3 -B -u -m voice.serve &
pids+=("$!")
wait -n
