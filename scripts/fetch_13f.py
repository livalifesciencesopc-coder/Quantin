"""Download every 13F holdings report for a list of well-known investors (via edgartools).

Run on the Mac from ~/quantin with the venv active:
    python scripts/fetch_13f.py
    python scripts/fetch_13f.py --new      (only names never downloaded before)
It is resumable: rerun it and it skips reports already saved. Safe to stop with Ctrl+C.

Output (one file per investor): data/13f/<cik>.jsonl, one line per security per report:
  investor, cik, accession, form, filed, period, value_unit, plus edgartools' holding columns
  (Issuer, Class, Cusip, Ticker, Value in dollars, SharesPrnAmount, Type, PutCall, ...).
Log: data/13f/log.txt. Investor list check: data/13f/investors.csv (the SEC name of each CIK).

13F covers US-listed long positions, filed up to 45 days after each quarter end.
"""
import csv
import html as html_text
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

# The other 50 names on dataroma.com's list of 80 (read 29 Dec 2026). The CIK is a starting guess: it is used only if the
# SEC's own name for it contains the words given; otherwise the right filer is found by name search.
DATAROMA = [
    ("Duan Yongping / H&H International", 1759760, "H&H INTERNATIONAL", "H&H International Investment"),
    ("Lee Ainslie / Maverick Capital", 934639, "MAVERICK CAPITAL", "Maverick Capital"),
    ("Bruce Berkowitz / Fairholme", 1056831, "FAIRHOLME", "Fairholme Capital Management"),
    ("Bill Nygren / Oakmark (Harris Associates)", 813917, "HARRIS ASSOCIATES", "Harris Associates"),
    ("Norbert Lou / Punch Card", 1631664, "PUNCH CARD", "Punch Card"),
    ("Henry Ellenbogen / Durable Capital", 1798849, "DURABLE CAPITAL", "Durable Capital Partners"),
    ("Christopher Bloomstran / Semper Augustus", 1115373, "SEMPER AUGUSTUS", "Semper Augustus"),
    ("Glenn Greenberg / Brave Warrior", 1553733, "BRAVE WARRIOR", "Brave Warrior"),
    ("Alex Roepers / Atlantic Investment", 1063296, "ATLANTIC INVESTMENT MANAGEMENT", "Atlantic Investment Management"),
    ("Valley Forge Capital", 1697868, "VALLEY FORGE CAPITAL", "Valley Forge Capital"),
    ("David Rolfe / Wedgewood Partners", 859804, "WEDGEWOOD PARTNERS", "Wedgewood Partners"),
    ("Glenn Welling / Engaged Capital", 1559771, "ENGAGED CAPITAL", "Engaged Capital"),
    ("Clifford Sosin / CAS Investment", 1697591, "CAS INVESTMENT", "CAS Investment Partners"),
    ("AltaRock Partners", 1631014, "ALTAROCK", "AltaRock Partners"),
    ("Francois Rochon / Giverny Capital", 1641864, "GIVERNY CAPITAL INC", "Giverny Capital"),
    ("Leon Cooperman", 898382, "COOPERMAN", "Cooperman Leon"),
    ("Leon Cooperman", 898202, "OMEGA ADVISORS", "Omega Advisors"),                     # his fund, before it closed in 2018
    ("Bryan Lawrence / Oakcliff Capital", 1657335, "OAKCLIFF", "Oakcliff Capital"),
    ("Bill Miller / Miller Value Partners", 1135778, "MILLER VALUE", "Miller Value Partners"),
    ("Pat Dorsey / Dorsey Asset Management", 1671657, "DORSEY ASSET", "Dorsey Asset Management"),
    ("Chris Hohn / TCI", 1647251, "TCI FUND", "TCI Fund Management"),
    ("Chris Hohn / TCI", 1362598, "INVESTMENT FUND MANAGEMENT (UK)", "Children's Investment Fund Management"),   # earlier filer
    ("AKO Capital", 1376879, "AKO CAPITAL", "AKO Capital"),
    ("Hillman Capital Management", 1162781, "HILLMAN CAPITAL", "Hillman Capital Management"),
    ("Triple Frond Partners", 1454502, "TRIPLE FROND", "Triple Frond"),
    ("Tom Bancroft / Makaira Partners", 1540866, "MAKAIRA", "Makaira Partners"),
    ("Greg Alexander / Conifer Management", 1773994, "CONIFER MANAGEMENT", "Conifer Management"),
    ("John Rogers / Ariel Investments", 936753, "ARIEL INVESTMENTS", "Ariel Investments"),
    ("David Abrams / Abrams Capital", 1358706, "ABRAMS CAPITAL MANAGEMENT", "Abrams Capital Management"),
    ("Dennis Hong / ShawSpring Partners", 1766908, "SHAWSPRING", "ShawSpring Partners"),
    ("Sarah Ketterer / Causeway Capital", 1165797, "CAUSEWAY CAPITAL", "Causeway Capital Management"),
    ("Dodge & Cox", 200217, "DODGE & COX", "Dodge & Cox"),
    ("Francis Chou / Chou Associates", 1389403, "CHOU ASSOCIATES", "Chou Associates"),
    ("Samantha McLemore / Patient Capital", 1854794, "PATIENT CAPITAL MANAGEMENT", "Patient Capital Management"),
    ("Polen Capital", 1034524, "POLEN CAPITAL", "Polen Capital Management"),
    ("First Pacific Advisors", 1377581, "FIRST PACIFIC ADVISORS", "First Pacific Advisors"),
    ("Mairs & Power", 1070134, "MAIRS & POWER", "Mairs & Power"),
    ("John Armitage / Egerton Capital", 1581811, "EGERTON CAPITAL", "Egerton Capital"),
    ("Vulcan Value Partners", 1556785, "VULCAN VALUE", "Vulcan Value Partners"),
    ("Robert Vinall / RV Capital", 1766596, "RV CAPITAL", "RV Capital"),
    ("Josh Tarasoff / Greenlea Lane", 1766504, "GREENLEA LANE", "Greenlea Lane"),
    ("Kahn Brothers", 1039565, "KAHN BROTHERS", "Kahn Brothers"),
    ("Harry Burn / Sound Shore", 820124, "SOUND SHORE MANAGEMENT", "Sound Shore Management"),
    ("William Von Mueffling / Cantillon", 1279936, "CANTILLON", "Cantillon Capital Management"),
    ("Jensen Investment Management", 1106129, "JENSEN INVESTMENT", "Jensen Investment Management"),
    ("Torray", 98758, "TORRAY", "Torray"),
    ("Yacktman Asset Management", 905567, "YACKTMAN", "Yacktman Asset Management"),
    ("Lindsell Train", 1484150, "LINDSELL TRAIN", "Lindsell Train"),
    ("Richard Pzena / Pzena Investment", 1027796, "PZENA INVESTMENT", "Pzena Investment Management"),
    ("David Katz / Matrix Asset Advisors", 1016287, "MATRIX ASSET ADVISORS", "Matrix Asset Advisors"),
    ("Robert Olstein / Olstein Capital", 947996, "OLSTEIN CAPITAL", "Olstein Capital Management"),
    ("Greenhaven Associates", 846222, "GREENHAVEN ASSOCIATES", "Greenhaven Associates"),
]
INVESTORS += DATAROMA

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
                if search is None or len(Company(cik).get_filings(form=["13F-HR", "13F-HR/A"])):
                    return cik, name
                log(f"  {label}: CIK {cik} ({name}) has no 13F reports; searching by name")
            else:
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
    hits = [(int(c), html_text.unescape(nm.strip())) for c, nm in rows if must in html_text.unescape(nm).upper()]
    if len(hits) > 1:      # several filers share the name: take the one with the most holdings reports
        def reports(cik):
            try:
                time.sleep(0.2)
                return len(Company(cik).get_filings(form=["13F-HR", "13F-HR/A"]))
            except Exception:
                return 0
        hits = sorted(hits[:12], key=lambda h: -reports(h[0]))
    if hits:
        return hits[0]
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


def save_list(rows, keep_others):
    """Write investors.csv; with keep_others, rows of investors not run this time stay."""
    if keep_others and (OUT / "investors.csv").exists():
        with open(OUT / "investors.csv") as f:
            old = [(r["label"], int(r["cik"]) if r["cik"] else None, r["sec_name"]) for r in csv.DictReader(f)]
        done = {(l, c) for l, c, _ in rows}
        rows = [r for r in old if (r[0], r[1]) not in done] + rows
    with open(OUT / "investors.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["label", "cik", "sec_name"])
        w.writerows(rows)


def main():
    global IDENTITY
    ident = (ROOT / "identity.txt").read_text().strip()
    IDENTITY = ident
    set_identity(ident)
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}   # optional: only these CIKs
    have = {}
    if (OUT / "investors.csv").exists():
        with open(OUT / "investors.csv") as f:
            for r in csv.DictReader(f):
                if r["cik"]:
                    have[r["label"]] = have.get(r["label"], 0) + 1
    if "--new" in sys.argv:       # only names not downloaded before (all their CIKs)
        todo = [x for x in INVESTORS if x[0] not in have]
        only = {-1}               # keep the rows of everyone else in investors.csv
        log(f"{len(todo)} new names to download")
    else:
        todo = [x for x in INVESTORS if not only or x[1] in only]
    rows = []
    for label, cik, must, search in todo:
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
    save_list(rows, bool(only))
    missing = [r[0] for r in rows if not r[1]]
    log(f"ALL DONE: {len(rows)} names" + (f"; NOT FOUND: {', '.join(missing)}" if missing else ""))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("stopped by user; rerun to resume")
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
