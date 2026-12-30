"""Download every insider purchase and sale reported to the SEC since 2006 (free, public domain).

Run on the Mac from ~/quantin with the venv active:
    python scripts/fetch_insiders.py
Resumable: finished quarters are skipped. Safe to stop with Ctrl+C.

Source: SEC "Insider Transactions Data Sets", one zip a quarter (about 10 MB each, 80+ quarters).
Each zip is read in memory and only open-market purchases (code P) and sales (code S) are kept, so nothing large stays on disk.
Output: data/insiders/<year>q<quarter>.csv.gz with one row per trade:
  accession, filed, form, issuer_cik, symbol, plan, owner_cik, relationship, title, code, date, shares, price, owned_after, ownership
"""
import csv
import datetime
import gzip
import io
import ssl
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "insiders"
URL = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{q}_form345.zip"
FIELDS = ["accession", "filed", "form", "issuer_cik", "symbol", "plan", "owner_cik", "relationship", "title", "code", "date", "shares", "price", "owned_after", "ownership"]
csv.field_size_limit(10_000_000)


def get(url, agent):
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    return urllib.request.urlopen(req, timeout=120, context=ctx).read()


def table(z, name):
    """Rows of one tab-separated table, with upper-case column names."""
    hit = [x for x in z.namelist() if x.upper().split("/")[-1] == name + ".TSV"]
    if not hit:
        raise KeyError(f"{name}.tsv not in the archive: {z.namelist()}")
    with z.open(hit[0]) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE)
        head = [h.strip().upper() for h in next(r)]
        for row in r:
            yield dict(zip(head, row))


def convert(blob, target):
    z = zipfile.ZipFile(io.BytesIO(blob))
    trades = [t for t in table(z, "NONDERIV_TRANS") if t.get("TRANS_CODE", "").strip().upper() in ("P", "S")]
    need = {t["ACCESSION_NUMBER"] for t in trades}
    sub = {s["ACCESSION_NUMBER"]: s for s in table(z, "SUBMISSION") if s["ACCESSION_NUMBER"] in need}
    own = {}
    for o in table(z, "REPORTINGOWNER"):
        if o["ACCESSION_NUMBER"] in need:
            own.setdefault(o["ACCESSION_NUMBER"], o)          # a joint filing: the first owner named
    tmp = target.with_suffix(".tmp")
    with gzip.open(tmp, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader()
        for t in trades:
            s, o = sub.get(t["ACCESSION_NUMBER"], {}), own.get(t["ACCESSION_NUMBER"], {})
            w.writerow(dict(accession=t["ACCESSION_NUMBER"], filed=s.get("FILING_DATE", ""), form=s.get("DOCUMENT_TYPE", ""), issuer_cik=s.get("ISSUERCIK", ""),
                            symbol=s.get("ISSUERTRADINGSYMBOL", ""), plan=s.get("AFF10B5ONE", ""), owner_cik=o.get("RPTOWNERCIK", ""), relationship=o.get("RPTOWNER_RELATIONSHIP", ""),
                            title=o.get("RPTOWNER_TITLE", ""), code=t.get("TRANS_CODE", ""), date=t.get("TRANS_DATE", ""), shares=t.get("TRANS_SHARES", ""), price=t.get("TRANS_PRICEPERSHARE", ""),
                            owned_after=t.get("SHRS_OWND_FOLWNG_TRANS", ""), ownership=t.get("DIRECT_INDIRECT_OWNERSHIP", "")))
    tmp.replace(target)
    return len(trades), sum(t["TRANS_CODE"].strip().upper() == "P" for t in trades)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    agent = (ROOT / "identity.txt").read_text().strip()
    today = datetime.date.today(); done = failed = 0
    for y in range(2006, today.year + 1):
        for k in range(1, 5):
            if datetime.date(y, 3 * k - 2, 1) > today:
                continue
            q = f"{y}q{k}"; target = OUT / f"{q}.csv.gz"
            if target.exists():
                done += 1; continue
            for attempt in range(3):
                try:
                    n, p = convert(get(URL.format(q=q), agent), target)
                    print(f"{q}: {n:,} trades, {p:,} of them purchases", flush=True); done += 1; break
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        print(f"{q}: not published", flush=True); break
                    print(f"{q}: {e}; trying again", flush=True); time.sleep(10)
                except Exception as e:
                    print(f"{q}: {type(e).__name__}: {e}; trying again", flush=True); time.sleep(5)
            else:
                failed += 1
            time.sleep(0.5)
    print(f"INSIDERS DONE: {done} quarters saved" + (f", {failed} failed (run the same line again)" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("stopped; run the same line again to carry on"); sys.exit(1)
