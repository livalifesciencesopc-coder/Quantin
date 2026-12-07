"""Score a recognition test: how many anonymised companies did the guesser name correctly?

Input: a CSV of guesses (id, company, ticker, confidence, clue) from the guesser agents, and
the screen's key.csv (which the agents never see). A guess is right when the ticker matches
or the cleaned-up names match closely. The SEC's current name can differ from the name at the
time (renames, mergers), so wrong-looking confident guesses are listed for a manual check.

Output: data/sandbox/<date>/guesses_scored_<label>.csv and a summary on screen.
Run from ~/quantin:  python research/sandbox/score_guesses.py 2012-03-31 <guesses.csv> <label>
"""
import csv
import difflib
import re
import sys

D, GUESSES, LABEL = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = f"data/sandbox/{D}"
DROP = {"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp", "the", "holdings",
        "holding", "group", "sa", "nv", "ag", "de", "new", "class", "a", "b", "com", "international", "intl"}


def clean(name):
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower().replace("&", " and ")).split()
    words = [w for w in words if w not in DROP and not w.isdigit()]
    return " ".join(words)


key = {r["id"]: r for r in csv.DictReader(open(f"{OUT}/key.csv"))}
screen = {r["id"]: r for r in csv.DictReader(open(f"{OUT}/screen.csv"))}
rows = []
for g in csv.DictReader(open(GUESSES)):
    k = key.get(g["id"].strip())
    if k is None:
        continue
    gn, kn = clean(g.get("company")), clean(k["co_name"])
    ticker_ok = bool(g.get("ticker")) and g["ticker"].strip().upper().replace(".", "") == k["ticker"].upper().replace(".", "")
    ratio = difflib.SequenceMatcher(None, gn, kn).ratio() if gn and kn else 0.0
    name_ok = ratio >= 0.85 or (len(gn) >= 5 and (kn.startswith(gn + " ") or gn.startswith(kn + " ") or gn == kn))
    try:
        conf = float(g.get("confidence") or 0)
    except ValueError:
        conf = 0.0
    rows.append({"id": g["id"].strip(), "guess": g.get("company"), "guess_ticker": g.get("ticker"),
                 "confidence": conf, "actual": k["co_name"], "actual_ticker": k["ticker"],
                 "right": int(ticker_ok or name_ok), "size": screen[g["id"].strip()]["size"],
                 "business_type": screen[g["id"].strip()]["business_type"], "clue": g.get("clue")})

with open(f"{OUT}/guesses_scored_{LABEL}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

n = len(screen)
right = [r for r in rows if r["right"]]
print(f"companies in screen: {n}; guesses made: {len(rows)}; right: {len(right)} = {100 * len(right) / n:.1f}% of all companies")
for size in ("large", "mid", "small"):
    tot = sum(1 for s in screen.values() if s["size"] == size)
    r = sum(1 for x in right if x["size"] == size)
    print(f"  {size}: {r} of {tot} named = {100 * r / tot:.1f}%")
for lo in (0.8, 0.5, 0.0):
    sub = [r for r in rows if r["confidence"] >= lo]
    if sub:
        print(f"  guesses with confidence >= {lo}: {len(sub)}, right {sum(r['right'] for r in sub)}")
print("\nconfident guesses marked wrong (check by hand for renamed companies):")
for r in sorted(rows, key=lambda r: -r["confidence"]):
    if not r["right"] and r["confidence"] >= 0.5:
        print(f"  {r['id']} guess={r['guess']} ({r['guess_ticker']}) actual={r['actual']} ({r['actual_ticker']}) conf={r['confidence']}")
print("\nright guesses:")
for r in sorted(right, key=lambda r: -r["confidence"]):
    print(f"  {r['id']} {r['actual']} [{r['size']}, {r['business_type']}] conf={r['confidence']} clue={r['clue']}")
