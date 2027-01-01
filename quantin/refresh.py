"""Keep Quantin's data current, then update the paper portfolio.

Runs on the Mac (it needs the internet). Steps:
  1. Sharadar: download the full price, ticker and corporate-action files (about 1 GB) and convert them.
     If the plan has lapsed, free Yahoo prices fill the days after Sharadar's last file (quantin/topup.py).
  2. Rebuild the derived price files the rule reads (data/_work/px_live.parquet, monthly_sep.parquet).
  3. S&P 500 with dividends (SPY) from yfinance.
  4. Paper portfolio update and report; the paper record is committed to git.
SEC accounts are brought up to date every 30 days, and always before a 31 March / 30 September check, whose
company list is then built automatically (--accounts forces it now). Each step logs to logs/refresh.log.
"""
from __future__ import annotations

import datetime as dt
import platform
import subprocess
import sys
import time
from pathlib import Path

import duckdb

LOG = Path("logs/refresh.log")


def log(msg: str) -> None:
    LOG.parent.mkdir(exist_ok=True)
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as fh: fh.write(line + "\n")


def run(cmd: list[str]) -> None:
    log("  $ " + " ".join(cmd))
    subprocess.run(cmd, check=True)


def sharadar(download: bool = True) -> None:
    from . import sharadar as sh
    if download:
        for attempt in range(1, 4):          # a just-woken Mac often has a flaky connection
            try:
                run([sys.executable, "scripts/sharadar_download.py", "tickers", "actions", "stocks"]); break
            except subprocess.CalledProcessError as e:
                if e.returncode == 3:
                    log("  Sharadar refused the download: the plan has lapsed or doesn't cover this. Not retrying."); break
                if attempt == 3:
                    log("  download failed 3 times; carrying on with the prices already on file")
                else:
                    log(f"  download failed (attempt {attempt}); trying again in 5 minutes"); time.sleep(300)
    for name, n in sh.convert(sh.directory("data")).items():
        log(f"  {name}: " + ("unchanged" if n < 0 else f"{n:,} rows"))


def free_prices() -> None:
    """Yahoo prices for the days Sharadar doesn't cover. A failure here is never fatal."""
    from . import topup
    try:
        r = topup.build()
        log(f"  {r['note']}" if r["note"] else f"  free prices for {r['stocks']} stocks, {topup.last_sharadar_day()} to {r['to']}")
        if r["problems"]:
            p = r["problems"]; log(f"  left as they were: {', '.join(f'{t} ({w})' for t, w in list(p.items())[:12])}" + (f" and {len(p) - 12} more" if len(p) > 12 else ""))
    except Exception as e:
        log(f"  free prices failed ({type(e).__name__}: {e}); using what is on file")


def derived() -> None:
    from . import topup
    con = duckdb.connect(); con.execute("SET preserve_insertion_order=false")
    w = Path("data/_work"); w.mkdir(exist_ok=True)
    con.execute(f"""COPY (SELECT ticker, date, closeunadj, closeadj FROM ({topup.union_sql('ticker, date, closeunadj, closeadj')}) WHERE date >= DATE '2011-01-01')
      TO '{w}/px_live.parquet.part' (FORMAT PARQUET)""")
    con.execute(f"""COPY (WITH r AS (SELECT ticker, date, closeadj, closeunadj, close, volume,
          closeadj / lag(closeadj) OVER (PARTITION BY ticker ORDER BY date) - 1 ret FROM ({topup.union_sql('ticker, date, closeadj, closeunadj, close, volume')}) WHERE closeadj > 0)
      SELECT ticker, date_trunc('month', date)::DATE m, max(date) last_day, arg_max(closeadj, date) adj, arg_max(closeunadj, date) px,
             max(closeadj) hi, sum(close * volume) dollar_volume, sum(ret * ret) ssq, count(*) nd FROM r GROUP BY 1, 2)
      TO '{w}/monthly_sep.parquet.part' (FORMAT PARQUET)""")
    for f in ("px_live", "monthly_sep"):
        (w / f"{f}.parquet.part").replace(w / f"{f}.parquet")
    last = con.execute(f"SELECT max(date) FROM '{w}/px_live.parquet'").fetchone()[0]
    log(f"  prices now run to {last}")


def spy() -> None:
    """The S&P 500 with dividends (SPY) and short Treasury bills (BIL, for the rule race's idle money)."""
    import yfinance as yf
    for t, start, least, must in (("SPY", "1993-01-01", 5000, True), ("BIL", "2007-06-01", 3000, False)):
        out = Path(f"data/reference/{t.lower()}_full.csv"); tmp = out.with_suffix(".part"); df = yf.download(t, start=start, auto_adjust=True, progress=False)
        if df is None or len(df) < least:
            if must: raise RuntimeError(f"{t} download came back empty or short; kept the old file")
            log(f"  {t} could not be fetched; kept the old file"); continue
        df.to_csv(tmp); tmp.replace(out); log(f"  {t} to {df.index.max().date()}")


ACCOUNTS_DONE = Path("data/_work/accounts_done.txt")       # date of the last successful accounts update
ACCOUNTS_EVERY = 30                                        # days between routine accounts updates


def accounts_date() -> str:
    if ACCOUNTS_DONE.exists(): return ACCOUNTS_DONE.read_text().strip()
    db = Path("quantin.duckdb"); return dt.date.fromtimestamp(db.stat().st_mtime).isoformat() if db.exists() else "2000-01-01"


def checks_due(today: str | None = None) -> list[str]:
    """Check dates that have passed (with a price on file for them) but have no screen yet."""
    from . import core
    today = today or dt.date.today().isoformat(); last = core.latest_price_date()
    return [d for y in range(2012, int(today[:4]) + 1) for md in ("03-31", "09-30")
            if (d := f"{y}-{md}") < today and d <= last and not (core.SCREENS / d / "key.csv").exists()]


def swap_facts(new: Path, db: str = "quantin.duckdb") -> int:
    """Replace the facts table with the freshly loaded one, in one transaction, only if it is at least as complete."""
    con = duckdb.connect(db)
    try:
        con.execute(f"ATTACH '{new}' AS n (READ_ONLY)")
        count = lambda t: con.execute(f"SELECT count(*), count(DISTINCT cik) FROM {t}").fetchall()[0]
        old, fresh = count("facts"), count("n.facts")
        if fresh[0] < 0.98 * old[0] or fresh[1] < 0.98 * old[1]:
            raise RuntimeError(f"the new SEC data is short ({fresh[0]:,} facts, {fresh[1]:,} companies against {old[0]:,} and {old[1]:,}); kept the old")
        con.execute("BEGIN"); con.execute("DELETE FROM facts"); con.execute("INSERT INTO facts SELECT * FROM n.facts"); con.execute("COMMIT"); con.execute("CHECKPOINT")
        return fresh[0]
    finally:
        con.close()


def same_past(new_panel: str, end: str | None = None) -> list[str]:
    """Differences the new accounts would make to v6's past holdings (should be none). One line per check that changes."""
    from . import core
    end = end or core.latest_price_date(); keep = core.PANEL
    try:
        a = core.run(core.build(end)); core.PANEL = new_panel; b = core.run(core.build(end))
    finally:
        core.PANEL = keep
    out = []
    for x, y in zip(a, b):
        if set(x["weights"]) != set(y["weights"]) or any(abs(x["weights"][t] - y["weights"][t]) > 0.002 for t in x["weights"]):
            out.append(f"{x['date']}: out {sorted(set(x['weights']) - set(y['weights']))}, in {sorted(set(y['weights']) - set(x['weights']))}")
    return out


def panel(db: str = "quantin.duckdb") -> None:
    """Rebuild the yearly accounts. The new file replaces the old only if it is complete and leaves v6's past unchanged."""
    from . import core
    part = Path(core.PANEL).with_suffix(".new.csv")
    run([sys.executable, "research/first_pass/earnings_panel.py", db, str(part)])
    n = lambda f: duckdb.connect().execute(f"SELECT count(*), max(decided) FROM read_csv_auto('{f}')").fetchone()
    old, new = n(core.PANEL), n(part); log(f"  yearly accounts: {new[0]:,} company-years to {str(new[1])[:10]} (before: {old[0]:,} to {str(old[1])[:10]})")
    if new[0] < 0.98 * old[0]: raise RuntimeError("the new accounts file is short; kept the old one")
    changed = same_past(str(part))
    if changed: raise RuntimeError("the new accounts would change v6's past holdings; kept the old file. " + "; ".join(changed[:6]))
    prev = Path(core.PANEL).with_suffix(".prev.csv"); Path(core.PANEL).replace(prev); part.replace(core.PANEL)
    log("  v6's past holdings are unchanged with the new accounts; new file in place")


def accounts(download: bool = True) -> None:
    """New SEC filings -> quantin.duckdb -> yearly accounts. Loads into a second database first, so a failure leaves the old data whole."""
    import shutil
    if download:
        new = Path("data/_work/quantin_new.duckdb"); new.unlink(missing_ok=True)
        run([sys.executable, "-m", "quantin", "download", "--refresh"])
        run([sys.executable, "-m", "quantin", "--db", str(new), "load"])
        log(f"  {swap_facts(new):,} SEC figures in quantin.duckdb"); new.unlink(missing_ok=True)
        shutil.rmtree("data/edgar/companyfacts", ignore_errors=True)   # loaded; re-downloaded next time
    panel(); ACCOUNTS_DONE.parent.mkdir(exist_ok=True); ACCOUNTS_DONE.write_text(dt.date.today().isoformat() + "\n")
    from . import growers
    try: new = growers.update(); log(f"  fast-grower list: {len(new)} new" + (f" ({', '.join(new[:12])})" if new else ""))
    except Exception as e: log(f"  fast-grower list failed ({type(e).__name__}: {e})")


LEDGER = "data/ledger80"             # what 87 well-known investors held each quarter (their 13F reports); the lab's "gurus" rule reads it


def investors_due(today: str | None = None) -> str | None:
    """The latest quarter whose 13F reports are all public (47 days after it ends) but not in the ledger yet."""
    import pandas as pd
    q = pd.Timestamp(today or dt.date.today()) - pd.Timedelta(days=47); q = q if q.is_quarter_end else q - pd.offsets.QuarterEnd(1)
    if not Path(f"{LEDGER}_quarters.parquet").exists(): return None
    have = duckdb.connect().execute(f"SELECT max(period) FROM '{LEDGER}_quarters.parquet'").fetchone()[0]
    return str(q.date()) if pd.Timestamp(have) < q.normalize() else None


def investors(quarter: str, download: bool = True) -> None:
    """New 13F reports from the SEC -> ledger. The new ledger replaces the old only if it is as complete and has the new quarter."""
    import os
    if download: run([sys.executable, "scripts/fetch_13f.py"])
    log("  $ rebuilding the investor ledger"); subprocess.run([sys.executable, "research/ledger/build_ledger.py"], check=True, env={**os.environ, "LEDGER": f"{Path(LEDGER).name}_new"}, stdout=subprocess.DEVNULL)
    n = lambda f: duckdb.connect().execute(f"SELECT count(*), count(DISTINCT investor) FILTER (WHERE period = DATE '{quarter}') FROM '{f}_quarters.parquet'").fetchone()
    old, new = n(LEDGER), n(f"{LEDGER}_new")
    if new[0] < 0.98 * old[0] or new[1] < 50: raise RuntimeError(f"the new ledger looks short ({new[0]:,} rows against {old[0]:,}; {new[1]} investors for {quarter}); kept the old")
    for k in ("quarters", "positions", "options"): Path(f"{LEDGER}_new_{k}.parquet").replace(f"{LEDGER}_{k}.parquet")
    log(f"  investor ledger: {new[1]} investors for {quarter}, {new[0]:,} rows")


def screens(dates: list[str]) -> None:
    """Build the company list for each due check."""
    from . import core
    run([sys.executable, "research/first_pass/doors.py", "--rebuild"]); run([sys.executable, "research/sandbox/build_fin.py"])
    for d in dates:
        run([sys.executable, "research/sandbox/build_screen.py", d, "--v3", f"--out={core.SCREENS}"])


JOBS = [  # what, script, needs, finished when this exists, log, minutes a night
    ("Prices of 25 other markets, to test the Bitcoin bot's rule on them", "research/trend/fetch.py", "research/trend/fetch.py", "data/trend/done.txt", "logs/trend_fetch.log", 10),
    ("Company announcements around past falls of the 200 largest, for the news judge's blind test", "research/news/releases.py", "data/news_shocks.csv", "data/news/done.txt", "logs/news_fetch.log", 60),
    ("The same for the 500 largest", "research/news/releases.py --500", "data/news_shocks_500.csv", "data/news/done_500.txt", "logs/news_fetch.log", 90),
    ("Old yearly reports for the 2000-2012 test", "research/exam/fetch.py", "data/exam/companies.csv", "data/exam/fetch_done.txt", "logs/exam_fetch.log", 240),
]


def research_jobs() -> None:
    """One-off research downloads that Siddharth asked for. They run last, so they can never hold up the fund, and stop for good when finished."""
    for what, script, needs, done, out, minutes in JOBS:
        if not (Path(needs).exists() and Path(script.split()[0]).exists()) or Path(done).exists(): continue
        log(f"   {what} (progress in {out}, at most {minutes} minutes a night)")
        try:
            with open(out, "a") as fh: subprocess.run([sys.executable, *script.split(), "--minutes", str(minutes)], stdout=fh, stderr=subprocess.STDOUT, timeout=(minutes + 30) * 60)
            last = Path(out).read_text(errors="replace").strip().splitlines()[-1]; log(f"  {last[:200]}"); notify("Quantin research", last[:140])
        except Exception as e:
            log(f"  {script} failed ({type(e).__name__}: {e})")


def commit_paper(report: Path) -> None:
    from . import record
    try: log("  paper record: " + record.commit(["paper", "lab", "desk", "news", "bot"], f"Paper portfolio update {report.stem}"))
    except Exception as e: log(f"  paper record: failed to commit ({type(e).__name__}: {e})")


def notify(title: str, text: str) -> None:
    if platform.system() == "Darwin":
        subprocess.run(["osascript", "-e", f'display notification "{text}" with title "{title}"'], capture_output=True)


def main(accounts_too: bool = False, skip_download: bool = False) -> Path:
    from . import paper
    t0 = time.time(); log("Refresh started")
    try:
        log("1/4 Sharadar prices" + (" (no download; converting any zip already here)" if skip_download else ""))
        sharadar(download=not skip_download)
        log("   Free prices for days Sharadar doesn't cover"); free_prices()
        log("2/4 Derived price files"); derived()
        log("3/4 S&P 500"); 
        try: spy()
        except Exception as e: log(f"  SPY failed, using the old file: {e}")
        due = checks_due()
        if due or accounts_too:
            log("   SEC accounts" + (f" (check due: {', '.join(due)})" if due else ""))
            try:
                if accounts_too or accounts_date() <= max(due): accounts()
                if due: screens(due)
            except Exception as e: log(f"  FAILED, carrying on with what is on file ({type(e).__name__}: {e})"); notify("Quantin: accounts update failed", str(e)[:120])
        quarter = investors_due()
        if quarter:
            log(f"   Investors' holdings for {quarter}")
            try: investors(quarter)
            except Exception as e: log(f"  investor holdings failed, old ledger kept ({type(e).__name__}: {e})")
        log("4/4 Paper portfolio"); report = paper.update()
        try:
            from . import bot
            r = bot.run(); t = r["trade"]; log(f"  Bitcoin bot: ${r['value']:,.0f}, {r['share']:.0%} in Bitcoin at ${r['price']:,.0f}" + (f"; {'bought' if t['side'] == 'buy' else 'sold'} ${t['dollars']:,.0f}" if t else "; no trade") + (f" ({r['note']})" if r["note"] else "") + (f"; no answer from {', '.join(r['failed'])}" if r["failed"] else ""))
            if t: notify("Quantin Bitcoin bot", f"{'Bought' if t['side'] == 'buy' else 'Sold'} ${t['dollars']:,.0f} of Bitcoin at ${t['price']:,.0f} (paper)")
        except Exception as e:
            log(f"  Bitcoin bot failed ({type(e).__name__}: {e})")
        try:
            from . import lab
            lab.update(); log("  forward lab updated")
        except Exception as e:
            log(f"  forward lab failed ({type(e).__name__}: {e})")
        try:
            from . import rulenumbers
            rulenumbers.export(); log("  rule numbers exported for the council")
        except Exception as e:
            log(f"  rule numbers export failed: {e}")
        try:
            from . import news
            found = news.scan(); log("  sudden falls: " + (", ".join(f"{x['ticker']} {100 * x['fall']:.0f} points on {x['day']}" for x in found) or "no new ones"))
        except Exception as e:
            log(f"  looking for sudden falls failed ({type(e).__name__}: {e})")
        try:
            from .watch import digest
            r = digest.run(Path("."), Path("identity.txt").read_text().strip())
            log(f"  filing inbox: {r['new']} new filings by {r['companies']} companies" + (f", serious: {', '.join(x['ticker'] + ' ' + x['what'] for x in r['serious'][:6])}" if r["serious"] else "") + (f"; could not read {len(r['failed'])}" if r["failed"] else ""))
        except Exception as e:
            log(f"  filing inbox failed ({type(e).__name__}: {e})")
        try:
            from .watch import nightly
            r = nightly.run(Path("."), log=log, notify=lambda title, text, **k: notify(title, text[:140]))
            log("  council: off (no key in anthropic_key.txt)" if not r["on"] else f"  council: {len(r['trials'])} rulings on bad news, {len(r['reviewed'])} filings reviewed, {r['sorted_out']} sorted out, {len(r['read'])} candidates read, {r['waiting']} waiting; ${r['usd']:.2f} tonight, ${r['month_usd']:.2f} this month" + (f"; stopped, failed with {r['error']}" if r["error"] else ""))
        except Exception as e:
            log(f"  council failed ({type(e).__name__}: {e})")
        try:
            from . import news
            news.update(); log("  news desk updated")
        except Exception as e:
            log(f"  news desk failed ({type(e).__name__}: {e})")
        commit_paper(report)
        if not (due or accounts_too) and (dt.date.today() - dt.date.fromisoformat(accounts_date())).days >= ACCOUNTS_EVERY:
            log("   Routine accounts update (about 1.3 GB from the SEC)")
            try: accounts()
            except Exception as e: log(f"  accounts update failed, old data kept ({type(e).__name__}: {e})")
        from . import cleanup
        log("   Cleanup"); cleanup.run(log=log)
        try:
            from . import dashboard
            log(f"  page written: {dashboard.write()}")
        except Exception as e:
            log(f"  page failed ({type(e).__name__}: {e})")
        first = report.read_text().splitlines()
        line = next((l for l in first if l.startswith("| Core rule")), "")
        log(f"Done in {time.time() - t0:.0f}s. Report: {report}")
        notify("Quantin updated", line.replace("|", " ").strip()[:120] or f"Report {report.name}")
        if not skip_download: research_jobs()
        return report
    except Exception as e:
        log(f"FAILED: {e}"); notify("Quantin refresh failed", str(e)[:120]); raise
