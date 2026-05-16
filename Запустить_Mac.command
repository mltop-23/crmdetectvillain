#!/bin/bash
# Двойной клик — обработает самый свежий xlsx из inbox/ или этой папки.
# Можно также ПЕРЕТАЩИТЬ Excel-файл прямо на иконку этого скрипта —
# тогда обработается именно он.

cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo ""
  echo "  Python не установлен."
  echo "  Скачайте с https://www.python.org/downloads/macos/"
  echo "  После установки запустите этот файл ещё раз."
  echo ""
  read -n 1 -s -r -p "Нажмите любую клавишу чтобы закрыть..."
  exit 1
fi

"$PY" "$(dirname "$0")/run.py" "$@"

read -n 1 -s -r -p "Нажмите любую клавишу чтобы закрыть..."
