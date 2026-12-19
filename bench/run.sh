#!/bin/bash
# usage: run.sh LABEL PROMPT_FILE|- TEMP [run_eval.py args...]
# Restarts the shim (SHIM: ha_shim.py by default, or the Go binary shim/ha-shim; any shim env such as RETRY
# or THINK is passed through),
# sets the agent's prompt and temperature in Home Assistant, then runs the cases.
# PYTHON: interpreter with aiohttp (default python3).
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-python3}
RES=${BENCH_RESULTS:-$HERE/results}
mkdir -p "$RES"
label=$1; pf=$2; temp=$3; shift 3
[ -f "$RES/shim.pid" ] && kill "$(cat "$RES/shim.pid")" 2>/dev/null; sleep 1
SHIM=${SHIM:-$HERE/../ha_shim.py}
case "$SHIM" in *.py) RUN_SHIM="$PY $SHIM" ;; *) RUN_SHIM=$SHIM ;; esac
(LOG=${SHIM_LOG:-$RES/llm_log.jsonl} nohup $RUN_SHIM > "$RES/shim.log" 2>&1 & echo $! > "$RES/shim.pid")
$PY "$HERE/set_agent.py" "$pf" "$temp" > /dev/null
sleep 1
$PY "$HERE/run_eval.py" --label "$label" "$@" > "$RES/$label.out" 2>&1
tail -1 "$RES/$label.out"
