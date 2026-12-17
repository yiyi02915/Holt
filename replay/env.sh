set -eu
export ROOT=$PWD
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=$ROOT:${PYTHONPATH:-}
mkdir -p tmp
export TMPDIR=$ROOT/tmp
