#!/usr/bin/env python3
"""
Обёртка для удобного запуска:

  python3 run.py                      # обработать самый свежий xlsx в inbox/ или detector/
  python3 run.py путь/к/файлу.xlsx    # обработать конкретный файл
  python3 run.py --watch              # следить за inbox/ и обрабатывать новые файлы

На macOS / Windows можно перетащить Excel-файл прямо на иконку лаунчера —
он передастся сюда как аргумент.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
WATCH_INTERVAL_SEC = 5


def info(msg):
    print(f"  {msg}")


def err(msg):
    print(f"  ❌ {msg}")


def ok(msg):
    print(f"  ✅ {msg}")


def ensure_openpyxl():
    try:
        import openpyxl  # noqa: F401
        return
    except ImportError:
        pass
    info("Устанавливаю библиотеку openpyxl (нужна для чтения Excel)...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--user", "openpyxl"])
        ok("openpyxl установлен")
    except subprocess.CalledProcessError:
        err("Не удалось установить openpyxl. Запусти вручную:")
        err(f"    {sys.executable} -m pip install openpyxl")
        sys.exit(1)


def find_latest_xlsx():
    candidates = []
    for folder in (HERE / "inbox", HERE, HERE.parent):
        if folder.exists():
            for p in folder.glob("*.xlsx"):
                if p.name.startswith("~$"):
                    continue
                candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def load_tg_config():
    cfg_file = HERE / "config.json"
    token = os.environ.get("TG_BOT_TOKEN")
    chat_id = os.environ.get("TG_CHAT_ID")
    if cfg_file.exists():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            token = token or cfg.get("tg_bot_token")
            chat_id = chat_id or cfg.get("tg_chat_id")
        except Exception as e:
            err(f"Не смог прочитать config.json: {e}")
    return token, chat_id


def pause_on_windows():
    if sys.platform.startswith("win"):
        input("\nНажмите Enter чтобы закрыть окно...")


def process(xlsx_path: Path):
    info(f"Обрабатываю файл: {xlsx_path.name}")
    print()

    reports_dir = HERE / "reports"
    reports_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    base = xlsx_path.stem
    txt_report = reports_dir / f"отчёт_{base}_{stamp}.txt"
    json_report = reports_dir / f"отчёт_{base}_{stamp}.json"

    cmd = [sys.executable, str(HERE / "detect.py"), str(xlsx_path), "--json", str(json_report)]

    token, chat_id = load_tg_config()
    if token and chat_id:
        cmd.append("--telegram")
        os.environ["TG_BOT_TOKEN"] = token
        os.environ["TG_CHAT_ID"] = chat_id
        info("Telegram настроен — сводка уйдёт в бота.")
    else:
        info("Telegram не настроен. Отчёт только в файл.")
    print()

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)

    txt_report.write_text(result.stdout, encoding="utf-8")
    print()
    ok(f"Отчёт сохранён: {txt_report}")
    ok(f"JSON со всеми флагами: {json_report}")


def watch_mode():
    inbox = HERE / "inbox"
    inbox.mkdir(exist_ok=True)
    processed_dir = HERE / "inbox" / "_обработано"
    processed_dir.mkdir(exist_ok=True)

    print("=" * 60)
    print("  РЕЖИМ НАБЛЮДЕНИЯ ЗА ПАПКОЙ INBOX/")
    print("=" * 60)
    info(f"Слежу за: {inbox}")
    info(f"Проверка каждые {WATCH_INTERVAL_SEC} секунд.")
    info("Брось сюда .xlsx файл — он будет обработан и перемещён в _обработано/")
    info("Останови по Ctrl+C.")
    print()

    seen = set()
    for p in inbox.glob("*.xlsx"):
        seen.add(p.name)

    try:
        while True:
            for p in inbox.glob("*.xlsx"):
                if p.name.startswith("~$") or p.name in seen:
                    continue
                # ждём что запись закончилась — проверяем что размер стабилен
                size1 = p.stat().st_size
                time.sleep(1)
                if not p.exists() or p.stat().st_size != size1:
                    continue

                seen.add(p.name)
                print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Новый файл: {p.name}")
                try:
                    process(p)
                    dest = processed_dir / p.name
                    if dest.exists():
                        dest = processed_dir / f"{p.stem}_{int(time.time())}.xlsx"
                    p.rename(dest)
                    ok(f"Перемещено в {dest.relative_to(HERE)}")
                except Exception as e:
                    err(f"Ошибка при обработке {p.name}: {e}")
            time.sleep(WATCH_INTERVAL_SEC)
    except KeyboardInterrupt:
        print("\nОстановлено.")


def main():
    args = sys.argv[1:]

    if "--watch" in args:
        ensure_openpyxl()
        watch_mode()
        return

    print("=" * 60)
    print("  ДЕТЕКТОР ПОДОЗРИТЕЛЬНЫХ БОНУСНЫХ ОПЕРАЦИЙ")
    print("=" * 60)
    print()

    ensure_openpyxl()

    explicit_path = None
    for a in args:
        if a.endswith(".xlsx") and Path(a).exists():
            explicit_path = Path(a).resolve()
            break

    if explicit_path:
        info(f"Файл передан как аргумент.")
        process(explicit_path)
    else:
        xlsx = find_latest_xlsx()
        if not xlsx:
            err("Не нашёл ни одного .xlsx файла.")
            err("Варианты:")
            err("  1. Положи Excel в папку inbox/ и запусти ещё раз.")
            err("  2. Перетащи Excel-файл прямо на иконку лаунчера.")
            err("  3. Запусти из командной строки: python3 run.py путь/к/файлу.xlsx")
            pause_on_windows()
            sys.exit(1)
        info(f"Не указан конкретный файл — взял самый свежий из найденных.")
        process(xlsx)

    pause_on_windows()


if __name__ == "__main__":
    main()
