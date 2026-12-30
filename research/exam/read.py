"""Clean exam, step 3: an AI model copies the figures out of each report. Needs anthropic_key.txt; paid from the monthly API credit.

    python research/exam/read.py --try 12        read 12 reports straight away and show the figures (a few cents)
    python research/exam/read.py                 send everything not read yet as one or more batches (half price, usually under an hour)
    python research/exam/read.py --collect       fetch finished batches into data/exam/figures.jsonl

The model only copies what is printed. All sums, ratios and checks happen later, in panel.py.
"""
from __future__ import annotations

import glob
import json
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from quantin.net import open_url  # noqa: E402
from quantin.watch.ai import PRICES, last_json  # noqa: E402

OUT = Path("data/exam"); FIG = OUT / "figures.jsonl"; JOBS = OUT / "batches.json"
MODEL, LIMIT_USD, PER_BATCH = "claude-haiku-5-5", 15.0, 2500
API = "https://api.anthropic.com/v1/messages"
SYSTEM = """You copy figures from a US company's yearly report (Form 10-K) into JSON. You get extracts: the cover page, sometimes a
five-year table, the income statement, the balance sheet, the cash flow statement and, in some older reports, a short table of tagged figures.

Rules
- Copy numbers exactly as printed, without thousands separators. Losses, outflows and figures in brackets are negative.
- [this year, the year before]. Check which column is which: many old reports print the latest year first, some print it last.
- Use the company's own consolidated yearly statements, never a parent-only, guarantor, pro forma or quarterly table.
- Put null for anything that isn't there. Never guess, never use what you know about the company, never calculate except where a field says "add".

Answer with one JSON object and nothing else:
{"company": "name on the cover",
 "fiscal_year_end": "YYYY-MM-DD of the latest year in the statements",
 "units": "millions" | "thousands" | "dollars" (of the statements),
 "currency": "USD" or another code,
 "sales": [n, n]                 total net sales or revenues (after excise taxes and rebates if both are shown),
 "operating_income": [n, n]      only if the statement has a line for it (operating income, operating profit, income or earnings from operations),
 "pretax_income": [n, n]         income before income taxes, from continuing operations,
 "interest_expense": [n, n]      as a positive number,
 "net_income": [n, n]            the final net income for the year, after everything, before preferred dividends,
 "operating_cash_flow": [n, n]   net cash from operating activities,
 "cash": [n, n]                  cash and cash equivalents,
 "short_term_investments": [n, n]  marketable securities or short-term investments shown among current assets,
 "short_term_debt": [n, n]       add: short-term borrowings, commercial paper, notes payable to banks, current part of long-term debt,
 "long_term_debt": [n, n]        long-term debt including capital leases, without the current part,
 "equity": [n, n]                total shareholders' equity, without minority interest,
 "total_assets": [n, n],
 "shares_outstanding": n         from the cover page, in single shares, all classes of common stock added,
 "shares_date": "YYYY-MM-DD"     the date the cover page gives for them}"""


def text(r: dict) -> str:
    parts = [("COVER PAGE", r["cover"]), ("FIVE-YEAR TABLE", r["five"]), ("INCOME STATEMENT", r["income"]), ("BALANCE SHEET", r["balance"]), ("CASH FLOW STATEMENT", r["cashflow"]), ("TAGGED FIGURES", r["tagged"])]
    return f"Report filed {r['filed']} (form {r['form']}).\n\n" + "\n\n".join(f"=== {k} ===\n{v}" for k, v in parts if v)


def request(r: dict) -> dict:
    return dict(model=MODEL, max_tokens=4000, system=SYSTEM, messages=[{"role": "user", "content": text(r)}])


def call(url: str, body: dict | None = None) -> bytes:
    key = Path("anthropic_key.txt").read_text().strip()
    for n in range(1, 6):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
            with open_url(req, timeout=600) as x: return x.read()
        except urllib.error.HTTPError as e:
            why = e.read().decode("utf-8", "replace").replace(key, "KEY")[:300]
            if e.code not in (408, 409, 429, 500, 502, 503, 504, 529) or n == 5: raise RuntimeError(f"Claude API {e.code}: {why}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if n == 5: raise RuntimeError(f"no answer from the Claude API: {e}") from None
        time.sleep(15 * n)


def cuts() -> dict[str, dict]:
    """Every downloaded report, by an id the API accepts."""
    out = {}
    for f in sorted(glob.glob(str(OUT / "cuts/*.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            if r["income"] or r["balance"] or r["tagged"]: out[f"{r['cik']}_{r['accession']}"] = r
    return out


def have() -> set[str]:
    return {json.loads(l)["id"] for l in open(FIG)} if FIG.exists() else set()


def usd(inp: int, out: int, half: bool) -> float:
    a, b = PRICES[MODEL]; return (inp * a + out * b) / 1e6 * (.5 if half else 1)


def keep(i: str, r: dict, msg: dict, half: bool) -> dict:
    t = "\n".join(b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text"); u = msg.get("usage", {})
    row = dict(id=i, cik=r["cik"], ticker=r["ticker"], filer=r.get("filer"), accession=r["accession"], form=r["form"], filed=r["filed"], stop=msg.get("stop_reason"), usd=round(usd(u.get("input_tokens", 0), u.get("output_tokens", 0), half), 6), figures=last_json(t))
    with open(FIG, "a") as fh: fh.write(json.dumps(row) + "\n")
    return row


def attempt(n: int) -> None:
    c = cuts(); ids = sorted(set(c) - have()); random.Random(7).shuffle(ids); spent = 0.0
    for i in ids[:n]:
        row = keep(i, c[i], json.loads(call(API, request(c[i]))), half=False); spent += row["usd"]; print(json.dumps({k: row[k] for k in ("ticker", "filed", "stop", "figures")}), flush=True)
    print(f"{min(n, len(ids))} reports read for ${spent:.3f}")


def submit() -> None:
    c = cuts(); jobs = json.loads(JOBS.read_text()) if JOBS.exists() else {}; waiting = {i for j in jobs.values() if not j["done"] for i in j["ids"]}
    ids = [i for i in sorted(c) if i not in have() | waiting]; cost = usd(sum(len(text(c[i])) + len(SYSTEM) for i in ids) // 3, len(ids) * 700, True)
    print(f"{len(ids):,} reports to read; about ${cost:.2f} at half price")
    if cost > LIMIT_USD: sys.exit(f"over the limit of ${LIMIT_USD:.0f}: not sent")
    for a in range(0, len(ids), PER_BATCH):
        part = ids[a:a + PER_BATCH]; b = json.loads(call(API + "/batches", {"requests": [{"custom_id": i, "params": request(c[i])} for i in part]}))
        jobs[b["id"]] = dict(ids=part, done=False, sent=time.strftime("%Y-%m-%d %H:%M")); JOBS.write_text(json.dumps(jobs)); print(f"  batch {b['id']}: {len(part):,} reports sent", flush=True)


def collect() -> bool:
    """Fetch finished batches. True when nothing is outstanding."""
    jobs = json.loads(JOBS.read_text()) if JOBS.exists() else {}; c = None
    for k, j in jobs.items():
        if j["done"]: continue
        b = json.loads(call(f"{API}/batches/{k}")); n = b.get("request_counts", {})
        if b["processing_status"] != "ended": print(f"  {k}: working, {n}"); continue
        c = c or cuts(); got = have(); bad = 0
        for l in call(f"{API}/batches/{k}/results").decode().splitlines():
            x = json.loads(l)
            if x["result"]["type"] == "succeeded":
                if x["custom_id"] not in got: keep(x["custom_id"], c[x["custom_id"]], x["result"]["message"], half=True)
            else: bad += 1
        j["done"] = True; JOBS.write_text(json.dumps(jobs)); print(f"  {k}: done, {n}, {bad} failed")
    if FIG.exists(): print(f"{len(have()):,} reports read, ${sum(json.loads(l)['usd'] for l in open(FIG)):.2f} so far")
    return all(j["done"] for j in jobs.values())


if __name__ == "__main__":
    a = sys.argv[1:]
    if not Path("anthropic_key.txt").exists(): sys.exit("There is no anthropic_key.txt in this folder.")
    if "--try" in a: attempt(int(a[a.index("--try") + 1]))
    elif "--collect" in a: collect()
    else: submit()
