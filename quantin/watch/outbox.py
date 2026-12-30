"""Talking to the outside: phone notifications (ntfy), heartbeat (healthchecks.io), git sync, and writing council decisions."""
from __future__ import annotations

import csv
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .. import record
from ..net import open_url

TRADE_FIELDS = ["id", "made_utc", "ticker", "desk", "category", "action", "weight", "price_at_call", "event_id", "event", "usd"]


class Notifier:
    def __init__(self, topic: str, log=print):
        self.topic, self.log = topic, log

    def __call__(self, title: str, text: str, priority: str = "default", url: str = "") -> None:
        self.log(f"NOTIFY {title}: {text}")
        if not self.topic: return
        h = {"Title": title.encode("ascii", "ignore").decode(), "Priority": priority}
        if url: h["Click"] = url
        try:
            open_url(urllib.request.Request(f"https://ntfy.sh/{self.topic}", data=text.encode(), headers=h), timeout=20)
        except Exception as e:
            self.log(f"ntfy failed: {e}")


def heartbeat(url: str, fail: bool = False) -> None:
    if not url: return
    try: open_url(url + ("/fail" if fail else ""), timeout=15)
    except Exception: pass


def write_call(repo: Path, j: dict, ev: dict, price: float | None) -> dict:
    """Write the council's call into the desk log and its paper trade into desk/council_trades.csv (append-only)."""
    import os
    cwd = os.getcwd(); os.chdir(repo)
    try:
        from quantin import desk
        evidence = f"{j['evidence']} ; trigger: {ev.get('title')} {ev.get('url') or ''}".strip()
        row = desk.add(j["desk"], j["ticker"], float(j["probability"]), j["prediction"], j["resolves_by"],
                       j["thesis"], evidence, commit=False)
    finally:
        os.chdir(cwd)
    f = repo / "desk" / "council_trades.csv"; new = not f.exists()
    t = j["paper_trade"]
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=TRADE_FIELDS)
        if new: w.writeheader()
        w.writerow(dict(id=row["id"], made_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"), ticker=row["ticker"],
                        desk=j["desk"], category=j["category"], action=t["action"], weight=float(t.get("weight", 0)),
                        price_at_call=price if price is not None else "", event_id=ev["id"], event=ev.get("title", "")[:200],
                        usd=round(j.get("_usd", 0), 4)))
    return row


def git_sync(repo: Path, message: str, push: bool = True, log=print) -> None:
    """Commit desk/ changes and push. Pulls first so edits made elsewhere (by the owner or the mechanic) are kept."""
    def g(*a):
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, timeout=120)
    try:
        g("add", "desk")
        if g("diff", "--cached", "--quiet").returncode == 0: return
        r = g(*record.identity(repo), "commit", "-q", "-m", message)
        if r.returncode != 0: log(f"git commit failed: {(r.stderr or r.stdout).strip()[:200]}"); return
        if push:
            r = g("pull", "--rebase", "-q")
            if r.returncode != 0:
                g("rebase", "--abort"); log(f"git pull failed: {r.stderr.strip()[:200]}"); return
            r = g("push", "-q")
            if r.returncode != 0: log(f"git push failed: {r.stderr.strip()[:200]}")
    except Exception as e:
        log(f"git sync failed: {e}")
