# Shared helpers for tools/colab_setup/*.sh (sourced, not run). Colab L4, Python 3.13, uv.
# Each script writes $OUT/report_<subcommand>.txt (key=value) and $OUT/log is the bg log chosen by the caller.
set -uo pipefail
export PIP_DISABLE_PIP_VERSION_CHECK=1 UV_LINK_MODE=copy
# Colab sets UV_SYSTEM_PYTHON=true: without this, `uv pip install` ignores VIRTUAL_ENV and writes into system Python
unset UV_SYSTEM_PYTHON
# Colab exports MPLBACKEND=module://matplotlib_inline... which plain matplotlib rejects outside the kernel
export MPLBACKEND=Agg
vpip() { local v=$1; shift; uv pip install --python "$v/bin/python" "$@"; }   # vpip VENV args...
command -v uv >/dev/null || pip install -q uv
OUT=/content/out/$NAME; mkdir -p "$OUT"
REPORT=$OUT/report_${1:-install}.txt; : > "$REPORT"   # one report per subcommand
T_START=$(date +%s)
rep()  { echo "$1=$2" >> "$REPORT"; echo "[report] $1=$2"; }
step() { echo "[$(date +%T)] == $*"; }
since(){ echo $(( $(date +%s) - $1 )); }
size() { du -sh "$@" 2>/dev/null | awk '{print $1}' | paste -sd+; }
fail() { rep status "FAILED: $*"; rep total_sec "$(since $T_START)"; echo "FAILED: $*"; exit 1; }
done_ok() { rep status OK; rep total_sec "$(since $T_START)"; echo "ALL_DONE $NAME"; }
