"""Blind test of the news judge, step 1: what each company told the SEC around its sudden fall. Free, no key.

The nightly refresh runs this after the fund's update until it is finished (data/news/done.txt). By hand, on the Mac:
    cd ~/quantin && .venv/bin/python research/news/releases.py
For each fall in data/news_shocks.csv it keeps the announcements (forms 8-K and 6-K with their press release) filed from the working day
before the fall to the working day after. Later the judge rules on them with names and dates taken out, and we count how often it is right.
Writes data/news/releases.jsonl, one line per announcement.
"""
from __future__ import annotations

import csv
import gzip
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "exam"), str(Path(__file__).resolve().parents[2])]
import cut  # noqa: E402
import fetch as sec  # noqa: E402    the polite downloader of the other research job

SET = "_500" if "--500" in sys.argv else ""             # which list of falls: the 200 largest companies, or the 500 largest
OUT = Path("data/news"); INDEX = OUT / f"index_8k{SET}.csv"; SAVE = OUT / "releases.jsonl"; FORMS = {"8-K", "6-K"}
MAIN, RELEASE, EACH = 3500, 14000, 4                # characters kept of the form and of the press release; announcements per fall


def near(day: str) -> tuple[str, str]:
    """The working day before and the working day after."""
    d = date.fromisoformat(day[:10]); a, b = d - timedelta(days=1), d + timedelta(days=1)
    while a.weekday() > 4: a -= timedelta(days=1)
    while b.weekday() > 4: b += timedelta(days=1)
    return a.isoformat(), b.isoformat()


def index(ciks: set[int], years: range) -> dict[int, list[dict]]:
    """Every announcement by these companies, from the SEC's quarterly lists."""
    if not INDEX.exists():
        rows = []
        for y in years:
            for q in (1, 2, 3, 4):
                raw = sec.get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/form.gz"); text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("latin-1")
                rows += [m.groups() for m in map(sec.LINE.match, text.splitlines()) if m and m[1] in FORMS and int(m[3]) in ciks]
            print(f"  lists of {y} read, {len(rows):,} announcements so far", flush=True)
        part = INDEX.with_suffix(".part")
        with open(part, "w", newline="") as fh: w = csv.writer(fh); w.writerow(["form", "company", "cik", "filed", "file"]); w.writerows(rows)
        part.replace(INDEX)
    out: dict[int, list[dict]] = {}
    for r in csv.DictReader(open(INDEX)): out.setdefault(int(r["cik"]), []).append(r)
    return out


def pages(raw: str) -> dict:
    """The form's own text, its press release and the SEC's labels for what it is about."""
    docs = [(m[1].upper() if (m := re.search(r"(?i)<TYPE>\s*([^\s<]+)", d[:2000])) else "", d) for d in re.split(r"(?i)<DOCUMENT>", raw)[1:]]
    text = lambda d: cut.plain((re.search(r"(?is)<TEXT>(.*?)(?:</TEXT>|\Z)", d) or [d, d])[1]).strip()
    main = next((text(d) for k, d in docs if k.startswith(("8-K", "6-K"))), ""); release = next((text(d) for k, d in docs if k.startswith("EX-99")), "")
    return dict(items=[x.strip() for x in re.findall(r"(?m)^ITEM INFORMATION:\s*(.+)$", raw[:20000])], main=main[:MAIN], release=release[:RELEASE])


def main() -> None:
    if "@" not in sec.UA: sys.exit("identity.txt is missing: the SEC asks for a name and an email address")
    OUT.mkdir(parents=True, exist_ok=True); sec.LOG = OUT / "fetch_log.txt"; sec.stay_awake()
    falls = [dict(id=f"{r['ticker']}-{r['day'][:10]}", day=r["day"][:10], ticker=r["ticker"], cik=int(float(r["cik"]))) for r in csv.DictReader(open(f"data/news_shocks{SET}.csv")) if r["cik"]]
    have = {(x["id"], x["accession"]) for x in map(json.loads, open(SAVE))} if SAVE.exists() else set(); print(f"{len(falls)} falls.", flush=True)
    idx = index({f["cik"] for f in falls}, range(min(int(f["day"][:4]) for f in falls), max(int(f["day"][:4]) for f in falls) + 1)); todo, none = [], 0
    for f in falls:
        a, b = near(f["day"]); hit = sorted((r for r in idx.get(f["cik"], []) if a <= r["filed"] <= b), key=lambda r: r["filed"])[:EACH]; none += not hit
        todo += [(f, r) for r in hit if (f["id"], Path(r["file"]).stem) not in have]
    print(f"{len(todo)} announcements to fetch; {none} falls without one.", flush=True); new = bad = 0

    def one(x: tuple[dict, dict]) -> bool:
        f, r = x
        if sec.stop(): return False
        try: got = pages(sec.get(f"https://www.sec.gov/Archives/{r['file']}", big=True).decode("utf-8", "replace"))
        except Exception as e: sec.note(f"{f['id']} {r['file']}: {type(e).__name__}: {e}"); return False
        with sec._lock, open(SAVE, "a") as fh: fh.write(json.dumps({**f, "form": r["form"], "filed": r["filed"], "accession": Path(r["file"]).stem, **got}) + "\n")
        return True

    with ThreadPoolExecutor(4) as pool:
        for ok in pool.map(one, todo): new += ok; bad += not ok
    why = sec.stop(); line = f"{new} announcements saved, {bad} missing"
    if why or (bad and new): print(f"Not finished{', ' + why if why else ''}: {line}. The next run tries again.")
    else: print(f"Finished: {line}."); (OUT / f"done{SET}.txt").write_text(line + "\n")


if __name__ == "__main__":
    main()
