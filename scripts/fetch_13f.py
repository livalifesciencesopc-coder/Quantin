"""Download every 13F holdings report for a list of well-known investors (via edgartools).

Run on the Mac from ~/quantin with the venv active:
    python scripts/fetch_13f.py
It is resumable: rerun it and it skips reports already saved. Safe to stop with Ctrl+C.

Output (one file per investor): data/13f/<cik>.jsonl, one line per security per report:
  investor, cik, accession, form, filed, period, value_unit, plus edgartools' holding columns
  (Issuer, Class, Cusip, Ticker, Value in dollars, SharesPrnAmount, Type, PutCall, ...).
Log: data/13f/log.txt. Investor list check: data/13f/investors.csv (the SEC name of each CIK).

13F covers US-listed long positions, filed up to 45 days after each quarter end.
"""
import csv
import json
import re
import ssl
import urllib.parse
import urllib.request
import sys
import time
import traceback
from pathlib import Path

from edgar import Company, ThirteenF, find_company, set_identity

# (label, CIK if known, words the SEC name must contain, name to search if the CIK is wrong)
INVESTORS = [
    ("Warren Buffett / Berkshire Hathaway", 1067983, "BERKSHIRE HATHAWAY", "Berkshire Hathaway"),
    ("Mohnish Pabrai / Dalal Street", 1549575, "DALAL STREET", "Dalal Street LLC"),
    ("Howard Marks / Oaktree", 949509, "OAKTREE", "Oaktree Capital Management"),
    ("Li Lu / Himalaya Capital", 1709323, "HIMALAYA", "Himalaya Capital Management"),
    ("Seth Klarman / Baupost", 1061768, "BAUPOST", "Baupost Group"),
    ("Guy Spier / Aquamarine", None, "AQUAMARINE", "Aquamarine Capital Management"),
    ("Tweedy Browne", 732905, "TWEEDY", "Tweedy Browne"),
    ("Chuck Akre / Akre Capital", 1112520, "AKRE", "Akre Capital Management"),
    ("David Einhorn / Greenlight", 1079114, "GREENLIGHT", "Greenlight Capital"),
    ("Bill Ackman / Pershing Square", 1336528, "PERSHING SQUARE", "Pershing Square Capital Management"),
    ("Charlie Munger / Daily Journal", 783412, "DAILY JOURNAL", "Daily Journal Corp"),
    ("Tom Gayner / Markel", 1096343, "MARKEL", "Markel"),
    ("Prem Watsa / Fairfax", 915191, "FAIRFAX", "Fairfax Financial Holdings"),
    ("Mason Hawkins / Southeastern (Longleaf)", 807985, "SOUTHEASTERN ASSET", "Southeastern Asset Management"),
    ("Chris Davis / Davis Advisors", 1036325, "DAVIS SELECTED", "Davis Selected Advisers"),
    ("Ruane Cunniff (Sequoia Fund)", None, "RUANE", "Ruane Cunniff"),
    ("Tom Russo / Gardner Russo & Quinn", None, "GARDNER RUSSO", "Gardner Russo"),
    ("Marty Whitman / Third Avenue", 1099281, "THIRD AVENUE", "Third Avenue Management"),
    ("Wally Weitz / Weitz", 883965, "WEITZ", "Weitz Investment Management"),
    ("First Eagle", 1325447, "FIRST EAGLE", "First Eagle Investment Management"),
    ("Terry Smith / Fundsmith", 1569205, "FUNDSMITH", "Fundsmith"),
    ("Baillie Gifford", 1088875, "BAILLIE GIFFORD", "Baillie Gifford"),
    ("Michael Burry / Scion", 1649339, "SCION", "Scion Asset Management"),
    ("David Tepper / Appaloosa", 1656456, "APPALOOSA", "Appaloosa"),
    ("Stanley Druckenmiller / Duquesne", 1536411, "DUQUESNE", "Duquesne Family Office"),
    ("George Soros / Soros Fund", 1029160, "SOROS", "Soros Fund Management"),
    ("Ray Dalio / Bridgewater", 1350694, "BRIDGEWATER", "Bridgewater Associates"),
    ("Carl Icahn", 921669, "ICAHN", "Icahn Carl"),
    ("Dan Loeb / Third Point", 1040273, "THIRD POINT", "Third Point"),
    ("Jeff Ubben / ValueAct", 1418814, "VALUEACT", "ValueAct"),
    ("Nelson Peltz / Trian", 1345471, "TRIAN", "Trian Fund Management"),
    ("Steve Mandel / Lone Pine", 1061165, "LONE PINE", "Lone Pine Capital"),
    ("Chase Coleman / Tiger Global", 1167483, "TIGER GLOBAL", "Tiger Global Management"),
    ("Andreas Halvorsen / Viking Global", 1103804, "VIKING GLOBAL", "Viking Global Investors"),
    ("Philippe Laffont / Coatue", 1135730, "COATUE", "Coatue Management"),
    ("Gates Foundation Trust", 1166559, "GATES FOUNDATION", "Bill & Melinda Gates Foundation Trust"),
    ("Michael Burry / Scion Capital (2000-2008)", None, "SCION CAPITAL", "Scion Capital"),
    # Successor filers: the same investor reporting under a new CIK after a restructuring.
    # The ledger uses a successor only for quarters the main CIK did not report.
    ("David Einhorn / Greenlight", 1489933, None, None),            # 13Fs from 2024 on
    ("Ruane Cunniff (Sequoia Fund)", 1720792, "RUANE", None),       # Ruane, Cunniff & Goldfarb L.P., from Q1 2018
    ("Bill Ackman / Pershing Square", 2026053, "PERSHING SQUARE", None),  # Pershing Square Inc., from Q2 2026
]

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "13f"
OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / "log.txt", "a")


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")
    LOG.flush()


def resolve(label, cik, must, search):
    """Return (cik, sec_name) after checking the SEC name; fall back to a name search."""
    if cik:
        try:
            name = Company(cik).name or ""
            if must is None or must in name.upper():
                return cik, name
            log(f"  {label}: CIK {cik} is '{name}', not '{must}'; searching by name")
        except Exception as e:
            log(f"  {label}: CIK {cik} lookup failed ({e}); searching by name")
    hit = edgar_name_search(search, must)
    if hit:
        return hit
    try:
        results = find_company(search, top_n=10)
        for r in results.results.itertuples():
            name = str(r.company)
            if must in name.upper():
                return int(r.cik), name
    except Exception as e:
        log(f"  {label}: name search failed ({e})")
    return None, None


IDENTITY = ""


def edgar_name_search(name, must):
    """EDGAR's company-name search (covers fund managers, which have no ticker)."""
    url = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&match=contains&count=100&company="
           + urllib.parse.quote(name))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": IDENTITY or "Quantin research"})
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ctx = ssl.create_default_context()
        html = urllib.request.urlopen(req, timeout=30, context=ctx).read().decode("latin-1")
        time.sleep(0.3)
    except Exception as e:
        log(f"  EDGAR name search for '{name}' failed ({e})")
        return None
    rows = re.findall(r"CIK=(\d{10})[^>]*>\d{10}</a>\s*</td>\s*<td[^>]*>\s*([^<]+)", html)
    if not rows:  # a single match goes straight to the company page
        m = re.search(r"CIK=(\d{10})", html)
        n = re.search(r'<span class="companyName">\s*([^<]+)', html)
        rows = [(m.group(1), n.group(1))] if m and n else []
    for cik, nm in rows:
        if must in nm.upper():
            return int(cik), nm.strip()
    log(f"  EDGAR name search for '{name}': {len(rows)} results, none containing '{must}'")
    return None


def done_accessions(path):
    seen = set()
    if path.exists():
        with open(path) as f:
            for line in f:
                try:
                    seen.add(json.loads(line)["accession"])
                except Exception:
                    pass
    return seen


def main():
    global IDENTITY
    ident = (ROOT / "identity.txt").read_text().strip()
    IDENTITY = ident
    set_identity(ident)
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}   # optional: only these CIKs
    rows = []
    for label, cik, must, search in INVESTORS:
        if only and cik not in only:
            continue
        cik, name = resolve(label, cik, must, search)
        rows.append((label, cik, name))
        if not cik:
            log(f"SKIP {label}: no CIK found")
            continue
        path = OUT / f"{cik}.jsonl"
        seen = done_accessions(path)
        try:
            filings = Company(cik).get_filings(form=["13F-HR", "13F-HR/A"])
        except Exception as e:
            log(f"SKIP {label}: could not list filings ({e})")
            continue
        n = len(filings)
        log(f"{label} ({name}, CIK {cik}): {n} reports, {len(seen)} already saved")
        new = 0
        with open(path, "a") as out:
            for i, filing in enumerate(filings):
                if filing.accession_no in seen:
                    continue
                try:
                    tf = ThirteenF(filing)
                    h = tf.holdings
                    unit = getattr(getattr(tf, "value_unit_resolution", None), "multiplier", None)
                    base = {"investor": label, "cik": cik, "accession": filing.accession_no,
                            "form": filing.form, "filed": str(filing.filing_date),
                            "period": str(tf.report_period), "value_unit": unit}
                    if h is None or len(h) == 0:
                        out.write(json.dumps({**base, "empty": True}) + "\n")
                    else:
                        for rec in h.to_dict(orient="records"):
                            out.write(json.dumps({**base, **{k: (None if v != v else v) for k, v in rec.items()}},
                                                 default=str) + "\n")
                    new += 1
                except Exception as e:
                    log(f"  {label} {filing.accession_no} ({filing.filing_date}): {type(e).__name__}: {e}")
                if (i + 1) % 20 == 0:
                    log(f"  {label}: {i + 1}/{n}")
        log(f"DONE {label}: {new} new reports saved")
    if only and (OUT / "investors.csv").exists():   # keep the rows of investors not run this time
        with open(OUT / "investors.csv") as f:
            old = [(r["label"], int(r["cik"]) if r["cik"] else None, r["sec_name"]) for r in csv.DictReader(f)]
        done = {(l, c) for l, c, _ in rows}
        rows = [r for r in old if (r[0], r[1]) not in done] + rows
    with open(OUT / "investors.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["label", "cik", "sec_name"])
        w.writerows(rows)
    log("ALL DONE")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("stopped by user; rerun to resume")
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
