"""Watch the BasketNews injury report and send a Telegram message on every change.

python -m src.injury_watch              # check every 5 minutes until you stop it (Ctrl+C)
python -m src.injury_watch --every 2    # every 2 minutes
python -m src.injury_watch --once       # one check (for Task Scheduler / GitHub Actions)
python -m src.injury_watch --test       # send a test message and exit

Needs TELEGRAM_TOKEN and TELEGRAM_CHAT_ID in .env (or in the environment).
The first run only saves the current report; messages start from the next change.
"""
import argparse
import os
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

from src.injuries import fetch_html, norm, parse

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "injuries_state.csv"
ALERT = {"Out", "Doubtful"}          # changes INTO these statuses are urgent


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() and v.strip() and not k.startswith("#"):
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def send(text: str) -> None:
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("(no TELEGRAM_TOKEN / TELEGRAM_CHAT_ID, printing only)\n" + text)
        return
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": text, "parse_mode": "HTML",
                            "disable_web_page_preview": True}, timeout=20)
    if not r.ok:
        print(f"Telegram error {r.status_code}: {r.text[:200]}")


def my_players() -> set[str]:
    """Normalized last names from my_team.txt, to mark your own players."""
    f = ROOT / "my_team.txt"
    if not f.exists():
        return set()
    names = [l.split("#")[0].split("(")[0].strip() for l in f.read_text(encoding="utf-8").splitlines()]
    return {norm(n.partition(". ")[2] or n) for n in names if n}


def current_report() -> pd.DataFrame:
    rep = parse(fetch_html(ROOT, live=True))
    if rep.empty:
        raise RuntimeError("no players found on the page (layout changed or blocked)")
    rep["key"] = rep["team"] + "|" + rep["player"].map(norm)
    return rep.drop_duplicates("key")


def diff(old: pd.DataFrame, new: pd.DataFrame) -> list[dict]:
    o = old.set_index("key")
    changes = []
    for r in new.itertuples():
        before = o["status"].get(r.key)
        if before != r.status:
            changes.append({"row": r, "before": before})
    for key in set(o.index) - set(new["key"]):
        r = o.loc[key]
        changes.append({"row": r, "before": r["status"], "removed": True})
    return changes


def message(changes: list[dict], mine: set[str]) -> str | None:
    lines, urgent = [], False
    for c in changes:
        r = c["row"]
        name = r.player if not isinstance(r, pd.Series) else r["player"]
        team = r.team if not isinstance(r, pd.Series) else r["team"]
        last = norm(name).split(" ")[-1] if name else ""
        star = "⭐ " if last in mine else ""
        if c.get("removed"):
            lines.append(f"✅ {star}<b>{name}</b> ({team}) removed from the report (was {c['before']})")
            continue
        comment = (r.comment or "")[:120]
        if r.status in ALERT:
            urgent = True
            icon = "🚑"
        elif r.status == "Ready":
            icon = "✅"
        else:
            icon = "⚠️"
        was = f"{c['before']} → " if c["before"] else "NEW: "
        lines.append(f"{icon} {star}<b>{name}</b> ({team}) {was}<b>{r.status}</b>\n   {comment}")
    if not lines:
        return None
    head = "🚨 Injury report" if urgent else "Injury report update"
    return f"{head} · {datetime.now():%d.%m. %H:%M}\n\n" + "\n".join(lines)


def check(mine: set[str]) -> None:
    new = current_report()
    if STATE.exists():
        msg = message(diff(pd.read_csv(STATE).fillna(""), new.fillna("")), mine)
        if msg:
            send(msg)
            print(f"{datetime.now():%H:%M} sent: {len(msg.splitlines()) - 2} lines")
        else:
            print(f"{datetime.now():%H:%M} no changes ({len(new)} players on the report)")
    else:
        print(f"First run: saved {len(new)} players. You'll get a message on the next change.")
    new.to_csv(STATE, index=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=float, default=5, help="minutes between checks")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    load_env()
    if args.test:
        send("el-lineup injury watch: test message ✅")
        return
    mine = my_players()
    fails_file = ROOT / "watch_fails.txt"       # failures in a row, kept between --once runs
    fails = int(fails_file.read_text()) if fails_file.exists() else 0
    while True:
        try:
            check(mine)
            if fails >= 3:
                send("✅ Injury watch can read BasketNews again.")
            fails = 0
        except Exception as e:
            fails += 1
            print(f"{datetime.now():%H:%M} check failed: {e}")
            if fails == 3:                     # tell you once that the watcher is blind
                send(f"⚠️ Injury watch can't read BasketNews (3 tries in a row): {e}")
        if args.once:
            if fails:
                fails_file.write_text(str(fails))
            else:
                fails_file.unlink(missing_ok=True)
            break
        time.sleep(args.every * 60)


if __name__ == "__main__":
    main()
