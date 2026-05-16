#!/usr/bin/env python3
"""
Детектор подозрительных операций по бонусным начислениям.

Запуск:
    python3 detect.py <путь_к_xlsx>
    python3 detect.py <путь_к_xlsx> --telegram   # отправить отчёт в TG
    python3 detect.py <путь_к_xlsx> --json out.json
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import openpyxl

WINDOW_HOURS = 24
DISPROPORTION_RATIO = 5
BATCH_WINDOW_SECONDS = 90
BATCH_MIN_GUESTS = 3
LARGE_BONUS_THRESHOLD = 1000


@dataclass
class Tx:
    row: int
    fio: str
    phone: str
    admin: str
    source: str
    balance: float
    bonus: float
    comment: str
    date_raw: str
    dt: Optional[datetime]


@dataclass
class Finding:
    rule: str
    severity: str
    tx: Tx
    reason: str
    extra: dict = field(default_factory=dict)


def parse_date(raw):
    if isinstance(raw, datetime):
        return raw
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%d.%m.%y %H:%M")
    except (ValueError, TypeError):
        return None


def load_xlsx(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    out = []
    for idx, row in enumerate(ws.iter_rows(min_row=3, values_only=True), start=3):
        if row[0] is None:
            continue
        fio, phone, admin, source, balance, bonus, comment, date = row
        out.append(
            Tx(
                row=idx,
                fio=str(fio or "").strip(),
                phone=str(phone or "").strip(),
                admin=str(admin or "").strip(),
                source=str(source or "").strip(),
                balance=float(balance or 0),
                bonus=float(bonus or 0),
                comment=str(comment or "").strip(),
                date_raw=str(date or "").strip(),
                dt=parse_date(date),
            )
        )
    return out


def short_name(full):
    parts = full.split()
    return " ".join(parts[:2]).lower() if parts else ""


def is_self_or_colleague(tx, staff_names):
    """Гость — это сам админ или другой сотрудник."""
    guest_short = short_name(tx.fio)
    admin_short = short_name(tx.admin)
    if not guest_short:
        return None
    if guest_short == admin_short:
        return "self"
    if guest_short in staff_names and guest_short != admin_short:
        return "colleague"
    return None


def detect(rows):
    by_phone = defaultdict(list)
    for r in rows:
        if r.phone:
            by_phone[r.phone].append(r)
    for ph in by_phone:
        by_phone[ph].sort(key=lambda x: x.dt or datetime.min)

    staff_names = {short_name(r.admin) for r in rows if r.admin and r.admin not in ("API",)}

    findings = []

    for r in rows:
        if r.source != "бонусная касса" or r.bonus == 0:
            continue

        if r.bonus > 0 and r.dt:
            has_cash = False
            cash_total = 0
            for o in by_phone[r.phone]:
                if o.source == "касса" and o.balance > 0 and o.dt:
                    if abs((o.dt - r.dt).total_seconds()) <= WINDOW_HOURS * 3600:
                        has_cash = True
                        cash_total += o.balance
            if not has_cash:
                findings.append(
                    Finding(
                        rule="NO_CASH",
                        severity="HIGH" if r.bonus >= 1000 else "MED",
                        tx=r,
                        reason=f"+{int(r.bonus)} бонусов без кассы в ±{WINDOW_HOURS}ч",
                    )
                )

        if not r.comment:
            findings.append(
                Finding(
                    rule="NO_COMMENT",
                    severity="MED",
                    tx=r,
                    reason=f"изменение бонусов на {int(r.bonus):+d} без комментария",
                )
            )

        if r.bonus > 0 and r.dt:
            nearest = None
            for o in by_phone[r.phone]:
                if o.source == "касса" and o.balance > 0 and o.dt:
                    delta = (r.dt - o.dt).total_seconds()
                    if 0 <= delta <= WINDOW_HOURS * 3600:
                        if nearest is None or delta < (r.dt - nearest.dt).total_seconds():
                            nearest = o
            if nearest and r.bonus / nearest.balance >= DISPROPORTION_RATIO:
                findings.append(
                    Finding(
                        rule="DISPROPORTION",
                        severity="HIGH",
                        tx=r,
                        reason=f"внёс {int(nearest.balance)}₽ → начислено {int(r.bonus)} бонусов (×{r.bonus/nearest.balance:.1f})",
                        extra={"cash_row": nearest.row, "cash": nearest.balance},
                    )
                )

        if r.bonus > LARGE_BONUS_THRESHOLD:
            findings.append(
                Finding(
                    rule="LARGE_BONUS",
                    severity="HIGH",
                    tx=r,
                    reason=f"крупное начисление: +{int(r.bonus)} бонусов (порог >{LARGE_BONUS_THRESHOLD})",
                )
            )

        rel = is_self_or_colleague(r, staff_names)
        if rel and r.bonus > 0:
            findings.append(
                Finding(
                    rule="SELF_OR_COLLEAGUE",
                    severity="CRITICAL",
                    tx=r,
                    reason=(
                        f"админ {r.admin} начислил +{int(r.bonus)} "
                        + ("САМОМУ СЕБЕ" if rel == "self" else f"коллеге ({r.fio})")
                    ),
                    extra={"relation": rel},
                )
            )

    # пачки начислений: один админ, N разных гостей в коротком окне
    by_admin = defaultdict(list)
    for r in rows:
        if r.source == "бонусная касса" and r.bonus > 0 and r.dt:
            by_admin[r.admin].append(r)
    for admin, lst in by_admin.items():
        lst.sort(key=lambda x: x.dt)
        i = 0
        while i < len(lst):
            j = i
            window = [lst[i]]
            while j + 1 < len(lst) and (lst[j + 1].dt - lst[i].dt).total_seconds() <= BATCH_WINDOW_SECONDS:
                j += 1
                window.append(lst[j])
            distinct_phones = {w.phone for w in window if w.phone}
            if len(distinct_phones) >= BATCH_MIN_GUESTS:
                total = sum(w.bonus for w in window)
                for w in window:
                    findings.append(
                        Finding(
                            rule="BATCH",
                            severity="HIGH",
                            tx=w,
                            reason=f"пачка: {admin} начислил {len(distinct_phones)} гостям за {BATCH_WINDOW_SECONDS}с (всего +{int(total)})",
                            extra={"batch_size": len(distinct_phones), "batch_total": total},
                        )
                    )
                i = j + 1
            else:
                i += 1

    return findings


def dedupe(findings):
    """Сворачиваем несколько правил на одну строку в один Finding с rules=[...]."""
    by_row = defaultdict(list)
    for f in findings:
        by_row[f.tx.row].append(f)
    merged = []
    sev_order = {"CRITICAL": 0, "HIGH": 1, "MED": 2}
    for row, lst in by_row.items():
        lst.sort(key=lambda x: sev_order.get(x.severity, 9))
        primary = lst[0]
        primary.extra["all_rules"] = [
            {"rule": x.rule, "severity": x.severity, "reason": x.reason} for x in lst
        ]
        merged.append(primary)
    merged.sort(key=lambda x: (sev_order.get(x.severity, 9), -x.tx.bonus))
    return merged


def format_report(findings, source_file):
    lines = []
    lines.append(f"🚨 Подозрительные операции — {Path(source_file).name}")
    lines.append(f"Всего флагов: {len(findings)}")
    lines.append("")

    by_sev = defaultdict(list)
    for f in findings:
        by_sev[f.severity].append(f)

    for sev in ("CRITICAL", "HIGH", "MED"):
        if sev not in by_sev:
            continue
        emoji = {"CRITICAL": "🔴", "HIGH": "🟠", "MED": "🟡"}[sev]
        lines.append(f"{emoji} {sev}: {len(by_sev[sev])}")

    lines.append("")
    lines.append("— По админам (только CRITICAL+HIGH):")
    by_admin = defaultdict(lambda: {"count": 0, "sum": 0})
    for f in findings:
        if f.severity in ("CRITICAL", "HIGH"):
            by_admin[f.tx.admin]["count"] += 1
            by_admin[f.tx.admin]["sum"] += f.tx.bonus
    for admin, st in sorted(by_admin.items(), key=lambda x: -x[1]["sum"]):
        lines.append(f"  • {admin}: {st['count']} операций / +{int(st['sum'])} бонусов")

    lines.append("")
    lines.append("— ТОП-20 строк:")
    for f in findings[:20]:
        t = f.tx
        rules = ", ".join(r["rule"] for r in f.extra.get("all_rules", [{"rule": f.rule}]))
        lines.append(
            f"  стр.{t.row} [{f.severity}] {t.date_raw} | {t.admin} → {t.fio} "
            f"| {int(t.bonus):+d} бон. | {rules} | {f.reason}"
        )

    return "\n".join(lines)


def format_telegram(findings, source_file):
    """Краткий markdown для TG (≤4000 символов)."""
    by_sev = defaultdict(int)
    for f in findings:
        by_sev[f.severity] += 1

    lines = [
        f"*🚨 Подозрительные бонусы* — `{Path(source_file).name}`",
        f"Всего: *{len(findings)}*  |  🔴 {by_sev['CRITICAL']}  🟠 {by_sev['HIGH']}  🟡 {by_sev['MED']}",
        "",
    ]

    by_admin = defaultdict(lambda: {"count": 0, "sum": 0})
    for f in findings:
        if f.severity in ("CRITICAL", "HIGH"):
            by_admin[f.tx.admin]["count"] += 1
            by_admin[f.tx.admin]["sum"] += f.tx.bonus
    if by_admin:
        lines.append("*По админам (CRITICAL+HIGH):*")
        for admin, st in sorted(by_admin.items(), key=lambda x: -x[1]["sum"])[:8]:
            lines.append(f"• {admin}: {st['count']} оп. / *+{int(st['sum'])}* бон.")
        lines.append("")

    crit = [f for f in findings if f.severity == "CRITICAL"][:10]
    if crit:
        lines.append("*🔴 Топ CRITICAL:*")
        for f in crit:
            t = f.tx
            lines.append(f"стр.{t.row} `{t.date_raw}` {t.admin} → {t.fio} +{int(t.bonus)} — {f.reason}")
        lines.append("")

    high = [f for f in findings if f.severity == "HIGH"][:10]
    if high:
        lines.append("*🟠 Топ HIGH:*")
        for f in high:
            t = f.tx
            lines.append(f"стр.{t.row} `{t.date_raw}` {t.admin} → {t.fio} +{int(t.bonus)} — {f.reason}")

    msg = "\n".join(lines)
    return msg[:3900]


def send_telegram(token, chat_id, text):
    import urllib.parse
    import urllib.request

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode(
        {"chat_id": chat_id, "text": text, "parse_mode": "Markdown", "disable_web_page_preview": "true"}
    ).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--telegram", action="store_true", help="отправить отчёт в TG")
    ap.add_argument("--json", help="сохранить JSON со всеми флагами")
    args = ap.parse_args()

    rows = load_xlsx(args.xlsx)
    findings = dedupe(detect(rows))

    report = format_report(findings, args.xlsx)
    print(report)

    if args.json:
        out = [
            {
                "row": f.tx.row,
                "severity": f.severity,
                "rule": f.rule,
                "admin": f.tx.admin,
                "fio": f.tx.fio,
                "phone": f.tx.phone,
                "bonus": f.tx.bonus,
                "balance": f.tx.balance,
                "date": f.tx.date_raw,
                "comment": f.tx.comment,
                "reason": f.reason,
                "all_rules": f.extra.get("all_rules", []),
            }
            for f in findings
        ]
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2))
        print(f"\nJSON: {args.json}")

    if args.telegram:
        token = os.environ.get("TG_BOT_TOKEN")
        chat_id = os.environ.get("TG_CHAT_ID")
        if not token or not chat_id:
            print("\n[ERR] нужны переменные TG_BOT_TOKEN и TG_CHAT_ID", file=sys.stderr)
            sys.exit(1)
        msg = format_telegram(findings, args.xlsx)
        print("\n[TG] отправка...")
        print(send_telegram(token, chat_id, msg))


if __name__ == "__main__":
    main()
