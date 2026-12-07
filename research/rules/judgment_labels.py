"""Judgment-rule labels for the library v2 cases, and how outcomes differ by label.

thesis: what the investor said they were betting on (only where a stated reason exists:
        research/reasons/stated_reasons.jsonl). Types:
  quality_fear   a strong, profitable business priced as if a passing fear were permanent
  survivor_clean a survivor bought from wreckage with a clean (or cleaned-up) balance sheet
  tech_shift     a bet on a technology shift; price explicitly not the point
  cheap_value    cheap on earnings or vs peers (with no claim the business is special)
  assets_parts   asset value or sum of the parts above the share price
  deal           a merger, buyout or sale expected to unlock value
  ceo_trust      a bet on a particular CEO or turnaround leader
fear:   what the market feared at the buy (from the stated reasons and buy-time context):
  regulatory     regulation, lawsuits, politics
  stigma         neglect, an unloved industry, post-bankruptcy obscurity, conglomerate discount
  crash          a market-wide crash or sector bear market, not company-specific
  competition    the product or business model losing to rivals or new technology
  cycle          commodity or industry cycle
  debt           debt, funding, accounting
  none           nothing priced in (IPO, bubble, peak)
Labels are written from what was known at the buy (the stated reasons and the fear at the
time), not from how things turned out. Small, selected sample: these are hypotheses for the
blind sandbox test, not proven rules.
Run from ~/quantin:  python research/rules/judgment_labels.py
"""
import csv
from collections import Counter, defaultdict
from statistics import median

T = {  # (investor fragment, ticker): (thesis or None, fear)
    ("Baillie", "TSLA"): ("tech_shift", "competition"), ("Baillie", "AMZN"): ("tech_shift", "crash"),
    ("Akre", "ORLY"): ("quality_fear", "crash"), ("Coatue", "NFLX"): (None, "competition"),
    ("Coatue", "AMZN"): (None, None), ("Russo", "MA"): ("quality_fear", "regulatory"),
    ("Sequoia", "TJX"): (None, None), ("Akre", "MA"): ("quality_fear", "regulatory"),
    ("Sequoia", "GOOGL"): (None, "crash"), ("Tweedy", "GOOGL"): ("quality_fear", "competition"),
    ("Coatue", "META"): (None, "competition"), ("Gates", "CAT"): (None, None),
    ("Berkshire", "AAPL"): ("quality_fear", "competition"), ("Akre", "MCO"): ("quality_fear", "regulatory"),
    ("Akre", "V"): ("quality_fear", "regulatory"), ("Akre", "BRK.B"): (None, None),
    ("Tiger", "AMZN"): ("tech_shift", None), ("Oaktree", "TRMD"): ("survivor_clean", "cycle"),
    ("Tweedy", "BRK.A"): (None, None), ("Appaloosa", "MU"): (None, "cycle"),
    ("Viking", "AMZN"): (None, None), ("Davis", "BRK.A"): (None, None), ("Coatue", "NVDA"): (None, None),
    ("Tiger", "MSFT"): ("tech_shift", "competition"), ("Tweedy", "KOF"): (None, None),
    ("Coatue", "TSLA"): (None, "crash"), ("Fundsmith", "IDXX"): ("quality_fear", None),
    ("Third Point", "DADE"): (None, "stigma"), ("Greenlight", "GRBK"): ("survivor_clean", "stigma"),
    ("Duquesne", "NVDA"): ("tech_shift", "crash"), ("Tweedy", "CSCO"): (None, "competition"),
    ("Tiger", "SINA"): ("tech_shift", "crash"), ("Tiger", "NVDA"): (None, None),
    ("Third Avenue", "HCC"): ("survivor_clean", "stigma"), ("Tiger", "NTES"): ("tech_shift", "crash"),
    ("Akre", "DLTR"): (None, None), ("Icahn", "CVI"): ("deal", "cycle"),
    ("Greenlight", "AAPL"): ("quality_fear", "competition"), ("Tweedy", "AXP"): (None, "crash"),
    ("Duquesne", "NTRA"): (None, "crash"),
    ("Scion", "LULU"): ("quality_fear", "competition"), ("Baupost", "HPQ"): (None, "competition"),
    ("Scion Capital", "NXH"): (None, None), ("Pershing", "BKS"): ("assets_parts", "competition"),
    ("Fairfax", "LVLT"): (None, "debt"), ("Baupost", "SLM"): (None, "regulatory"),
    ("Baupost", "Q1"): (None, "debt"), ("Coatue", "BB"): (None, "none"),
    ("ValueAct", "BFH"): (None, "debt"), ("Daily Journal", "BABA"): ("quality_fear", "regulatory"),
    ("Scion Capital", "WCIMQ"): (None, "cycle"), ("Greenlight", "HOS"): (None, None),
    ("Southeastern", "DELL1"): ("assets_parts", "competition"), ("Third Point", "S"): (None, "none"),
    ("Tweedy", "AIG"): (None, "debt"), ("Lone Pine", "SDOCQ"): (None, "none"),
    ("Oaktree", "GNKOQ"): (None, "none"), ("Duquesne", "CPNG"): (None, "none"),
    ("Pershing", "SHLDQ"): ("assets_parts", "competition"), ("Appaloosa", "PCG"): (None, "regulatory"),
    ("Soros", "RIVN"): (None, "none"), ("Fairfax", "BB"): ("ceo_trust", "competition"),
    ("Southeastern", "CHKAQ"): ("assets_parts", "cycle"), ("Coatue", "RIVN"): (None, "none"),
    ("Pershing", "BHC"): ("ceo_trust", "debt"), ("Scion", "TLRDQ"): ("cheap_value", "competition"),
    ("Icahn", "BLIBQ"): ("deal", "competition"), ("Pershing", "BGPIQ"): ("assets_parts", "competition"),
    ("Viking", "DNA"): (None, "none"), ("Fairfax", "SDOCQ"): ("ceo_trust", "cycle"),
    ("ValueAct", "WTW"): (None, None), ("Appaloosa", "MSFT"): (None, "crash"),
    ("Greenlight", "NEWCQ"): (None, None), ("Scion", "MAXR"): (None, "debt"), ("Baupost", "TFCFA"): (None, None),
    ("Third Point", "PCG"): ("cheap_value", "regulatory"), ("Dalal", "MU"): ("cheap_value", "cycle"),
    ("Baupost", "MSFT"): (None, "competition"), ("ValueAct", "RBLX"): (None, "competition"),
    ("Baupost", "SYF"): (None, "debt"), ("Tiger", "FMCN"): (None, None), ("Pershing", "BDK"): (None, None),
    ("Scion", "GD"): (None, None), ("Trian", "PNR"): (None, None), ("Scion", "CXW"): (None, "regulatory"),
    ("Oaktree", "SBLK"): (None, "cycle"), ("Fairfax", "GE"): (None, "debt"),
    ("Third Point", "CL"): ("quality_fear", "stigma"), ("Pershing", "BRK.B"): ("quality_fear", "stigma"),
    ("Fairfax", "IBM"): (None, "competition"), ("Dalal", "EAF"): ("cheap_value", "cycle"),
    ("Viking", "PRDO"): (None, None), ("Tiger", "APOL"): (None, "regulatory"), ("Baupost", "ELV"): (None, None),
}
ALIAS = {"Gardner Russo": "Russo", "Ruane Cunniff": "Sequoia", "Berkshire Hathaway": "Berkshire",
         "Scion Capital (2000-2008)": "Scion Capital"}


def key(inv, tk):
    name = inv.split("/")[-1].strip()
    for a, b in ALIAS.items():
        if a in inv:
            name = b
    for (frag, t), v in T.items():
        if t == tk and (frag == name or (frag in inv and not (frag == "Scion" and "2000-2008" in inv))):
            return v
    return None


rows = list(csv.DictReader(open("data/story_cases_v2.csv")))
out, missing = [], []
for r in rows:
    tk = r["ticker_old"] or r["ticker"]
    v = key(r["investor"], tk)
    if v is None:
        missing.append((r["investor"], tk))
        v = (None, None)
    out.append({**r, "thesis": v[0] or "unknown", "fear": v[1] or "unknown"})
print("unlabelled:", missing)
with open("data/judgment_labels_v1.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

for field in ("thesis", "fear"):
    print(f"\nOUTCOME BY {field.upper()} (library v2; win/middle/disaster counts, median return)")
    g = defaultdict(list)
    for r in out:
        g[r[field]].append(r)
    for k, rs in sorted(g.items(), key=lambda kv: -len(kv[1])):
        c = Counter(r["grp"] for r in rs)
        print(f"  {k:15s} n={len(rs):3d}  win={c['big win']:2d}  middle={c['middle']:2d}  disaster={c['disaster']:2d}"
              f"  median return={median(float(r['ret']) for r in rs):+.2f}")
