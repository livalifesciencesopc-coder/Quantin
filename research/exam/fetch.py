"""Clean exam, step 2: fetch the yearly reports for 1996-2012 from the SEC and keep only the pages that matter.

The nightly refresh runs this after the fund's own update until it is finished (data/exam/fetch_done.txt).
By hand, on the Mac:   cd ~/quantin && .venv/bin/python research/exam/fetch.py [--minutes 240]
Free, no key. Safe to stop with Ctrl+C and start again: finished reports are skipped. Stays under the SEC's limit of ten
requests a second. Keeps about 30 KB per report in data/exam/cuts/<cik>.jsonl; the rest is thrown away as it arrives.
"""
from __future__ import annotations

import csv
import fcntl
import gzip
import json
import os
import platform
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2])]
import cut  # noqa: E402
from quantin.net import context  # noqa: E402

OUT = Path("data/exam"); CUTS = OUT / "cuts"; LOG = OUT / "fetch_log.txt"
FORMS = {"10-K", "10-K405", "10-KT", "10-KT405", "10-K405T"}
PER_SECOND, WORKERS, CAP = 8, 6, 60_000_000
LINE = re.compile(r"^(\S+(?: \S+)*)\s{2,}(\S.*?)\s{2,}(\d+)\s+(\d{4}-?\d\d-?\d\d)\s+(edgar/data/\S+)")
_index: dict[int, list[dict]] = {}
JUNK = (b"<TYPE>GRAPHIC", b"<TYPE>ZIP", b"<TYPE>EXCEL", b"<TYPE>PDF", b"<TYPE>XML", b"<TYPE>EX-101", b"<TYPE>JSON")
UA = Path("identity.txt").read_text().strip() if Path("identity.txt").exists() else ""
_lock, _next, _ctx = threading.Lock(), [0.0], [None]
stats = dict(reports=0, failed=0, bytes=0, thin=0, row=0, again=0); start, awake = time.time(), time.monotonic()
MINUTES = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 1e9


def stop() -> str:
    """Why to stop early, or nothing. Hours the laptop sleeps don't count, but it never runs into the next night's update."""
    if (time.monotonic() - awake) / 60 > MINUTES or (MINUTES < 1e9 and time.time() - start > 18 * 3600): return "out of time for tonight"
    return "the SEC can't be reached" if stats["row"] >= 25 else ""


def stay_awake() -> None:
    """Keep a Mac from falling asleep while this runs."""
    if platform.system() == "Darwin":
        try: subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])
        except OSError: pass


def turn() -> None:
    """Wait for this thread's place in the queue, so all threads together stay under the limit."""
    with _lock:
        now = time.time(); at = max(now, _next[0]); _next[0] = at + 1 / PER_SECOND
    if at > now: time.sleep(at - now)


def get(url: str, big: bool = False) -> bytes:
    if _ctx[0] is None: _ctx[0] = context()
    for n in range(1, 5):
        turn()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=120, context=_ctx[0]) as r:
                z = zlib.decompressobj(31) if r.headers.get("Content-Encoding") == "gzip" else None; parts, total, tail = [], 0, b""
                while chunk := r.read(1 << 18):
                    with _lock: stats["bytes"] += len(chunk)
                    chunk = z.decompress(chunk) if z else chunk; parts.append(chunk); total += len(chunk)
                    if big:                                         # accounts come before pictures and data files: stop there
                        near = tail + chunk; tail = chunk[-20:]; hit = min((i for i in (near.upper().find(j) for j in JUNK) if i >= 0), default=-1)
                        if total > CAP or (hit >= 0 and total > 200_000): break
                return b"".join(parts)
        except urllib.error.HTTPError as e:
            if e.code == 404: raise
            if n == 4: raise
            time.sleep(60 if e.code in (403, 429) else 5 * n)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, zlib.error):
            if n == 4: raise
            time.sleep(10 * n)


def index() -> dict[int, list[dict]]:
    """Every yearly report filed by anyone, 1996-2012, from the SEC's quarterly lists. Kept in data/exam/index_10k.csv."""
    f = OUT / "index_10k.csv"
    if not f.exists():
        rows = []; print("Reading the SEC's lists of yearly reports, 1996 to 2012 (a few minutes) ...", flush=True)
        for q in [(y, k) for y in range(1996, 2013) for k in (1, 2, 3, 4)]:
            raw = get(f"https://www.sec.gov/Archives/edgar/full-index/{q[0]}/QTR{q[1]}/form.gz"); text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("latin-1")
            got = [m.groups() for m in map(LINE.match, text.splitlines()) if m and m[1] in FORMS]; rows += got
            if len(got) < 100: note(f"index {q}: only {len(got)} yearly reports")
            if q[1] == 4: print(f"  {q[0]}: {len(rows):,} so far", flush=True)
        with open(f.with_suffix(".part"), "w", newline="") as fh: w = csv.writer(fh); w.writerow(["form", "company", "cik", "filed", "file"]); w.writerows(rows)
        f.with_suffix(".part").replace(f)
    out: dict[int, list[dict]] = {}
    for r in csv.DictReader(open(f)): out.setdefault(int(r["cik"]), []).append(r)
    return out


def reports(cik: int, first: int, last: int) -> list[dict]:
    """The company's yearly reports filed from `first` to `last`, oldest first (corrections left out)."""
    out = {r["file"]: dict(accession=Path(r["file"]).stem, form=r["form"], filed=r["filed"], file=r["file"], filer=r["company"]) for r in _index.get(cik, []) if first <= int(r["filed"][:4]) <= last}
    return sorted(out.values(), key=lambda r: r["filed"])


def earlier_names(rows: list[dict]) -> list[dict]:
    """The same companies under the SEC numbers they had before (Google before Alphabet), found by name in the SEC's lists."""
    f = OUT / "names.csv"; main_ = {int(r["cik"]) for r in rows}; out = {}
    for n in csv.DictReader(open(f)) if f.exists() else []:
        a, b, want = int(n["from_year"]), int(n["to_year"]), re.compile(n["name"], re.I)
        for cik, filed in _index.items():
            if n["cik"] and int(n["cik"]) != cik: continue
            hit = [r for r in filed if a <= int(r["filed"][:4]) <= b and (n["cik"] or want.search(r["company"]))]
            if hit and (cik not in main_ or n["cik"]): out[(n["ticker"], cik)] = dict(ticker=n["ticker"], name=hit[-1]["company"], cik=cik, from_year=a, to_year=b)
        if not any(t == n["ticker"] for t, _ in out): note(f"no earlier name found for {n['ticker']} ({n['name']})", problem=False)
    with open(OUT / "extra.csv", "w", newline="") as fh: w = csv.DictWriter(fh, fieldnames=["ticker", "name", "cik", "from_year", "to_year"]); w.writeheader(); w.writerows(out.values())
    return list(out.values())


def company(row: dict) -> tuple[int, int]:
    """Fetch and cut one company's reports. Returns (new, failed)."""
    cik = int(row["cik"]); f = CUTS / f"{cik}.jsonl"; have = {json.loads(l)["accession"] for l in open(f)} if f.exists() else set(); new = bad = 0
    for r in [r for r in reports(cik, int(row["from_year"]), int(row["to_year"])) if r["accession"] not in have]:
        if stop(): break
        try:
            raw = get(f"https://www.sec.gov/Archives/{r['file']}", big=True).decode("utf-8", "replace"); c = cut.cut(raw)
            with open(f, "a") as fh: fh.write(json.dumps({"cik": cik, "ticker": row["ticker"], "name": row["name"], **r, **c}) + "\n")
            new += 1
            with _lock: stats["reports"] += 1; stats["row"] = 0; stats["thin"] += not (c["income"] and c["balance"] and c["cashflow"])
        except Exception as e:
            bad += 1; note(f"{row['ticker']} {r['accession']}: {type(e).__name__}: {e}")
            with _lock: stats["row"] += 1; stats["again"] += 1
    return new, bad


def note(msg: str, problem: bool = True) -> None:
    with _lock:
        stats["failed"] += problem
        with open(LOG, "a") as fh: fh.write(f"{time.strftime('%Y-%m-%d %H:%M')} {msg}\n")


def finish_up(*_) -> None:
    """Ctrl+C: end after the reports now on their way."""
    global MINUTES; MINUTES = 0; print("Stopping after the reports now on their way ...", flush=True)


def main() -> None:
    if "@" not in UA: sys.exit("identity.txt is missing: the SEC asks for a name and an email address")
    rows = list(csv.DictReader(open(OUT / "companies.csv"))); CUTS.mkdir(parents=True, exist_ok=True)
    one = open(OUT / "fetch.lock", "w")                              # two copies at once would break the SEC's limit and save reports twice
    try: fcntl.flock(one, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print("Already running in another window or in the nightly update; nothing to do."); return
    stats.update(reports=0, failed=0, thin=0, row=0, again=0); signal.signal(signal.SIGINT, finish_up)
    stay_awake(); print(f"{len(rows)} companies. Stop with Ctrl+C whenever you like; running it again carries on.", flush=True); _index.update(index()); began = time.time()
    batches = [("companies", rows), ("earlier names", earlier_names(rows))]
    for name, batch in batches:
        done = 0; print(f"{len(batch)} {name}, {sum(len(reports(int(r['cik']), int(r['from_year']), int(r['to_year']))) for r in batch):,} reports", flush=True)
        with ThreadPoolExecutor(WORKERS) as pool:
            for _ in pool.map(company, batch):
                done += 1
                if done % 10 == 0 or done == len(batch):
                    left = (time.time() - began) / done * (len(batch) - done) / 60
                    print(f"  {done}/{len(batch)}, {stats['reports']:,} reports, {stats['bytes'] / 1e9:.1f} GB, {stats['failed']} problems, about {left:.0f} minutes left", flush=True)
        began = time.time()
    why = stop(); line = f"{stats['reports']:,} new reports ({stats['thin']} without all three statements), {stats['failed']} problems (see {LOG})"
    if why: print(f"Stopped, {why}: {line}. Run it again to carry on.")
    elif stats["again"] and stats["reports"]: print(f"Nearly finished: {line}. The next run tries the {stats['again']} missing ones once more.")
    else: print(f"Finished: {line}. Tell Claude."); (OUT / "fetch_done.txt").write_text(f"{time.strftime('%Y-%m-%d %H:%M')} {line}\n")


if __name__ == "__main__":
    main()
