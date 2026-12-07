"""Download the annual-report text each big bet's investor could read on the buy date.

For every big bet in data/bet_snapshots.parquet: the company's last 10-K (or 20-F/40-F for
foreign companies) filed before the end of the buy quarter. Saves the business description,
risk factors and management's discussion (MD&A) - the text the AI reads in the blind sandbox.

Run on the Mac from ~/quantin with the venv active:
    python scripts/fetch_filing_text.py
Resumable: rerun and it skips companies already saved. Safe to stop with Ctrl+C.
Output: data/filing_text/<cik>_<accession>.json   Log: data/filing_text/log.txt
"""
import json
import sys
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

import duckdb
from edgar import Company, set_identity

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "filing_text"
OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / "log.txt", "a")
FORMS = ["10-K", "10-K405", "20-F", "40-F"]
MAX_CHARS = 400_000   # per section, to keep files sane


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")
    LOG.flush()


def text(obj, attr):
    try:
        v = getattr(obj, attr, None)
        v = v() if callable(v) else v
        if v is None:
            return None
        s = str(v)
        return s[:MAX_CHARS] if s.strip() else None
    except Exception as e:
        return f"[could not extract: {type(e).__name__}: {e}]"


def main():
    set_identity((ROOT / "identity.txt").read_text().strip())
    rows = duckdb.connect().execute("""
        SELECT DISTINCT co_cik, ticker, coalesce(name, issuer) AS company, first_q
        FROM 'data/bet_snapshots.parquet' WHERE co_cik IS NOT NULL ORDER BY first_q""").fetchall()
    log(f"{len(rows)} company / buy-quarter pairs to cover")
    done = {p.name.split("_")[0] + "@" + p.name.split("@")[-1].replace(".json", "")
            for p in OUT.glob("*@*.json")}
    filings_cache = {}
    for i, (cik, ticker, company, first_q) in enumerate(rows, 1):
        key = f"{cik}@{first_q}"
        if key in done:
            continue
        try:
            if cik not in filings_cache:
                filings_cache[cik] = Company(int(cik)).get_filings(form=FORMS, amendments=False)
            fl = filings_cache[cik]
            before = [f for f in fl if f.filing_date and f.filing_date <= first_q
                      and f.filing_date > first_q - timedelta(days=550)]
            if not before:
                log(f"  {ticker} {first_q}: no annual report in the 18 months before the buy quarter")
                (OUT / f"{cik}_none@{first_q}.json").write_text(json.dumps({"cik": cik, "ticker": ticker,
                                                                             "buy_quarter": str(first_q), "found": False}))
                continue
            f = max(before, key=lambda x: x.filing_date)
            obj = f.obj()
            rec = {"cik": cik, "ticker": ticker, "company": company, "buy_quarter": str(first_q), "found": True,
                   "form": f.form, "accession": f.accession_no, "filed": str(f.filing_date),
                   "period": str(getattr(f, "period_of_report", "")),
                   "business": text(obj, "business"), "risk_factors": text(obj, "risk_factors"),
                   "mdna": text(obj, "management_discussion")}
            (OUT / f"{cik}_{f.accession_no}@{first_q}.json").write_text(json.dumps(rec, default=str))
            sizes = {k: len(rec[k] or "") for k in ("business", "risk_factors", "mdna")}
            log(f"{i}/{len(rows)} {ticker} {first_q}: {f.form} filed {f.filing_date} {sizes}")
        except Exception as e:
            log(f"  {ticker} {first_q}: {type(e).__name__}: {e}")
    log("ALL DONE")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("stopped by user; rerun to resume")
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
