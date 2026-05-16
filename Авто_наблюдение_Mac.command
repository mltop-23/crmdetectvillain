#!/bin/bash
# Запускается один раз — висит и следит за папкой inbox/.
# Как только туда положили новый Excel — обрабатывает и шлёт алерт.
# Останавливается по Ctrl+C или закрытием окна.

cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "Python не установлен. См. README."
  read -n 1 -s -r -p "Закрыть..."
  exit 1
fi

"$PY" "$(dirname "$0")/run.py" --watch
