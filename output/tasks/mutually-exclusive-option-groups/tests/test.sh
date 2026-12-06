#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
REWARD_TXT="/logs/verifier/reward.txt"
REWARD_JSON="/logs/verifier/reward.json"

write_reward() {
  local val="$1"
  printf "%s\n" "$val" > "$REWARD_TXT"
  printf '{"reward": %s}\n' "$val" > "$REWARD_JSON"
}

on_exit() {
  if [ ! -s "$REWARD_TXT" ]; then
    write_reward "0.0"
  fi
}
trap on_exit EXIT

cd /app

# Support separate-verifier mode: apply collected agent changes if /app is still clean
PATCH_FILE="/logs/artifacts/tmp/harbor_collect/agent_changes.patch"
if [ ! -f "$PATCH_FILE" ] && [ -f "/tmp/harbor_collect/agent_changes.patch" ]; then
  PATCH_FILE="/tmp/harbor_collect/agent_changes.patch"
fi
if [ -f "$PATCH_FILE" ] && [ -s "$PATCH_FILE" ] && [ -z "$(git -C /app status --porcelain)" ]; then
  git -C /app apply --binary "$PATCH_FILE" || {
    echo "Failed to apply collected agent patch" >&2
    write_reward "0.0"
    exit 0
  }
fi

# Stage hidden feature test file only at verification time
mkdir -p "$(dirname "/app/tests/test_feature_mutually_exclusive_option_groups.py")"
cp "/tests/test_feature_mutually_exclusive_option_groups.py" "/app/tests/test_feature_mutually_exclusive_option_groups.py"

export PYTHONPATH="/app/src:${PYTHONPATH:-}"

# 1. Run regression suite (pass_to_pass)
python3 - <<'PY'
import json
import re
import subprocess
import sys

with open("/tests/pass_to_pass.json", "r", encoding="utf-8") as f:
    reg_tests = json.load(f)

with open("/tests/fail_to_pass.json", "r", encoding="utf-8") as f:
    feat_tests = json.load(f)

def write_reward(val: float) -> None:
    val = round(float(val), 6)
    with open("/logs/verifier/reward.txt", "w", encoding="utf-8") as f:
        f.write(f"{val}\n")
    with open("/logs/verifier/reward.json", "w", encoding="utf-8") as f:
        json.dump({"reward": val}, f)

try:
    if reg_tests:
        reg_proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *reg_tests],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        print("=== REGRESSION OUTPUT ===")
        print(reg_proc.stdout)
        print(reg_proc.stderr, file=sys.stderr)
        if reg_proc.returncode != 0:
            write_reward(0.0)
            sys.exit(0)

    total_feat = len(feat_tests)
    if total_feat == 0:
        write_reward(0.0)
        sys.exit(0)

    # Run each feature node individually or via -v to compute exact passed count
    passed = 0
    for node_id in feat_tests:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", node_id],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        print(f"FEATURE {node_id} -> rc={proc.returncode}")
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
        else:
            passed += 1

    if passed == total_feat:
        write_reward(1.0)
    else:
        write_reward(passed / total_feat)
except Exception as exc:
    print(f"Verifier exception: {exc}", file=sys.stderr)
    write_reward(0.0)
PY
