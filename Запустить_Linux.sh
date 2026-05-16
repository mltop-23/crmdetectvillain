#!/bin/bash
# Двойной клик — обработает самый свежий xlsx из inbox/ или этой папки.
# Можно также перетащить Excel-файл прямо на этот скрипт.

cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo ""
  echo "  Python не установлен. Установите:"
  echo "    Ubuntu/Debian:  sudo apt install python3 python3-pip"
  echo "    Fedora:         sudo dnf install python3 python3-pip"
  echo "    Arch:           sudo pacman -S python python-pip"
  echo ""
  read -n 1 -s -r -p "Нажмите любую клавишу чтобы закрыть..."
  exit 1
fi

"$PY" "$(dirname "$0")/run.py" "$@"

read -n 1 -s -r -p "Нажмите любую клавишу чтобы закрыть..."
