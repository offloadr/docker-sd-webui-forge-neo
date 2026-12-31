#!/bin/sh
set -eu

test -n "${OFFLOADR_VENV}"
test -x "${OFFLOADR_VENV}/bin/python"

"${OFFLOADR_VENV}/bin/python" launch.py --uv --skip-install \
    --skip-torch-cuda-test --cpu --ui-debug-mode --api \
    --model-ref /tmp/forge-build-models > /tmp/forge-warmup.log 2>&1 &
pid="$!"
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT

ready=0
for _ in $(seq 1 180); do
    # Forge registers extension API routes after Gradio starts listening.
    if grep -q "Startup time:" /tmp/forge-warmup.log; then
        ready=1
        break
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
        cat /tmp/forge-warmup.log
        wait "$pid"
        exit 1
    fi
    sleep 1
done
cat /tmp/forge-warmup.log
test "$ready" = 1

# A successful Gradio startup can mask a failed built-in extension import.
"${OFFLOADR_VENV}/bin/python" - <<'PY'
import json
from urllib.request import urlopen

base = "http://127.0.0.1:7860"
with urlopen(base + "/", timeout=30) as response:
    assert response.status == 200
with urlopen(base + "/controlnet/module_list", timeout=30) as response:
    modules = set(json.load(response)["module_list"])
unexpected = {name for name in modules if "openpose" in name.lower() or "pidi" in name.lower()}
missing = {"None", "softedge_hed", "scribble_hed"} - modules
if missing or unexpected or not any(name.startswith("densepose") for name in modules):
    raise SystemExit(f"Unexpected ControlNet modules: {sorted(modules)}")
PY
kill "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true
trap - EXIT
