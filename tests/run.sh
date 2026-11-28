#!/bin/bash
# Run all tests. Works on macOS, Linux and Windows (Git Bash).
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PY="$(command -v python3 || command -v python)"
rc=0
"$PY" -c 'import sys; compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec")' bin/lavish-keeper || rc=1
"$PY" -c 'import json,sys; [json.load(open(f, encoding="utf-8")) for f in sys.argv[1:]]' hooks/hooks.json .claude-plugin/plugin.json || rc=1
"$PY" tests/test_lavish_keeper.py -v || rc=1
exit $rc
