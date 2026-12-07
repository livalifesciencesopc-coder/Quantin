"""Download the activist filings (Schedule 13D and amendments) made by the ledger investors.

A 13D must be filed within days of crossing 5% of a company with intent to influence it.
Item 4, "Purpose of Transaction", is the investor's stated reason at the time, and letters to
the board are often attached as exhibits (EX-99). This is the reasoning written when the bet
was made, not years later.

Run on the Mac from ~/quantin with the venv active:
    python scripts/fetch_13d.py
Resumable: rerun to continue; already-saved filings are skipped. Safe to stop with Ctrl+C.
Output: data/13d/<investor cik>.jsonl, one line per filing:
  investor, investor_cik, accession, form, filed, subject_cik, subject_name,
  item4 (Purpose of Transaction), text (main document, capped), exhibits [{type, text}]
Log: data/13d/log.txt
"""
import csv
import json
import re
import sys
import time
import traceback
from pathlib import Path

from edgar import Company, set_identity

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "13d"
OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / "log.txt", "a")
FORMS = ["SC 13D", "SC 13D/A", "SCHEDULE 13D", "SCHEDULE 13D/A"]
TEXT_CAP = 150_000
EXHIBIT_CAP = 60_000
ITEM4 = re.compile(r"item\s*4\s*[\.\:\-–—]*\s*(?:\(?[a-z]\)?\s*)?purpose\s+of\s+(?:the\s+)?transactions?(.*?)"
                   r"(?=item\s*5\s*[\.\:\-–—]*\s*(?:\(?[a-z]\)?\s*)?interest)", re.I | re.S)


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")
    LOG.flush()


def item4(text):
    found = [m.group(1).strip() for m in ITEM4.finditer(text or "")]
    found = [f for f in found if len(f) > 40]          # skip table-of-contents hits
    return max(found, key=len)[:40_000] if found else None


def subject(filing):
    try:
        for sc in (filing.header.subject_companies or []):
            info = sc.company_information
            return getattr(info, "cik", None), getattr(info, "name", None)
    except Exception:
        pass
    return None, None


def exhibits(filing):
    out = []
    try:
        for a in filing.exhibits:
            dt = str(getattr(a, "document_type", "") or "")
            if not dt.upper().startswith("EX-99"):
                continue
            try:
                t = a.text() if callable(getattr(a, "text", None)) else str(getattr(a, "content", ""))
            except Exception as e:
                t = f"[could not read: {e}]"
            out.append({"type": dt, "description": str(getattr(a, "description", "") or ""),
                        "text": (t or "")[:EXHIBIT_CAP]})
    except Exception:
        pass
    return out


def main():
    set_identity((ROOT / "identity.txt").read_text().strip())
    investors = []
    with open(ROOT / "data" / "13f" / "investors.csv") as f:
        for row in csv.DictReader(f):
            if row["cik"]:
                investors.append((row["label"], int(row["cik"])))
    # Activist filings made under a different CIK from the 13F filer.
    investors += [("David Einhorn / Greenlight", 1040272),   # Greenlight Capital, L.L.C. (older 13D filer)
                  ("Jeff Ubben / ValueAct", 1351069)]        # ValueAct joint 13D filer
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}
    if only:
        investors = [(l, c) for l, c in investors if c in only]
    for label, cik in dict.fromkeys(investors):
        path = OUT / f"{cik}.jsonl"
        seen = set()
        if path.exists():
            for line in open(path):
                try:
                    seen.add(json.loads(line)["accession"])
                except Exception:
                    pass
        try:
            filings = Company(cik).get_filings(form=FORMS)
        except Exception as e:
            log(f"SKIP {label}: could not list filings ({e})")
            continue
        n = len(filings)
        log(f"{label} (CIK {cik}): {n} activist filings, {len(seen)} already saved")
        new = 0
        with open(path, "a") as out:
            for i, f in enumerate(filings):
                if f.accession_no in seen:
                    continue
                try:
                    text = f.text() or ""
                    scik, sname = subject(f)
                    rec = {"investor": label, "investor_cik": cik, "accession": f.accession_no, "form": f.form,
                           "filed": str(f.filing_date), "subject_cik": scik, "subject_name": sname,
                           "item4": item4(text), "text": text[:TEXT_CAP], "exhibits": exhibits(f)}
                    out.write(json.dumps(rec, default=str) + "\n")
                    new += 1
                except Exception as e:
                    log(f"  {label} {f.accession_no} ({f.filing_date}): {type(e).__name__}: {e}")
                if (i + 1) % 25 == 0:
                    log(f"  {label}: {i + 1}/{n}")
        log(f"DONE {label}: {new} new filings saved")
    log("ALL DONE")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("stopped by user; rerun to resume")
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
