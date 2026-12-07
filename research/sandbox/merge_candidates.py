"""Join the four sector shortlists into the portfolio manager's candidates file.

Runs in the cloud workspace, between the analysts and the manager, on files that hold nothing
dated after the quarter: the screen pages the analysts read and the shortlists they wrote.

  python merge_candidates.py <agent_dir with part_*_page_*.csv> <out_dir with shortlist_*.csv and reply_*.md>
Writes <out_dir>/candidates.csv and prints checks: every part present, every page read in
full (from each reply's COVERAGE lines), every ID real.
"""
import csv
import glob
import os
import re
import sys

AG, OUT = sys.argv[1], sys.argv[2]
rows, per_file = {}, {}
for p in sorted(glob.glob(f"{AG}/part_*_page_*.csv")):
    rs = list(csv.DictReader(open(p, newline="")))
    per_file[os.path.basename(p)] = (len(rs), rs[-1]["id"])
    for r in rs:
        rows[r["id"]] = r
cols = [c for c in next(iter(rows.values())).keys() if c != "id"]
problems, out, recognised = [], [], 0
for part in "ABCD":
    sp, rp = f"{OUT}/shortlist_{part}.csv", f"{OUT}/reply_{part}.md"
    if not os.path.exists(sp):
        problems.append(f"part {part}: no shortlist file")
        continue
    reply = open(rp).read() if os.path.exists(rp) else ""
    for fn, (n, last) in per_file.items():
        if fn.startswith(f"part_{part}_"):
            line = next((ln for ln in reply.splitlines() if fn in ln), "")
            if not (re.search(rf"\b{n}\b", line) and last in line):
                problems.append(f"part {part}: coverage line for {fn} does not show {n} rows ending {last}")
    picks = list(csv.DictReader(open(sp, newline="")))
    if len(picks) > 15:
        problems.append(f"part {part}: {len(picks)} picks, only the first 15 kept")
        picks = picks[:15]
    for r in picks:
        i = (r.get("id") or "").strip()
        if i not in rows:
            problems.append(f"part {part}: unknown id {i!r}")
            continue
        if (r.get("recognised") or "").strip():
            recognised += 1
        out.append({"id": i, "part": part, **{k: (r.get(k) or "").strip() for k in
                    ("thesis_family", "p_big_win", "p_lose_half", "why", "what_to_check", "recognised")},
                    **{c: rows[i][c] for c in cols}})
with open(f"{OUT}/candidates.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["id", "part", "thesis_family", "p_big_win", "p_lose_half", "why",
                                      "what_to_check"] + cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(out)
print(f"candidates: {len(out)}; marked recognised: {recognised}; problems: {len(problems)}")
for p in problems:
    print("  PROBLEM", p)
