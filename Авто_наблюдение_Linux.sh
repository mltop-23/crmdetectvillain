#!/bin/bash
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then PY=python3
elif command -v python >/dev/null 2>&1; then PY=python
else
  echo "Python не установлен. См. README."
  exit 1
fi
"$PY" "$(dirname "$0")/run.py" --watch
