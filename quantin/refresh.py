"""Keep Quantin's data current, then update the paper portfolio.

Runs on the Mac (it needs the internet). Steps:
  1. Sharadar: download the full price, ticker and corporate-action files (about 1 GB) and convert them.
     If the plan has lapsed, free Yahoo prices fill the days after Sharadar's last file (quantin/topup.py).
  2. Rebuild the derived price files the rule reads (data/_work/px_live.parquet, monthly_sep.parquet).
  3. S&P 500 with dividends (SPY) from yfinance.
  4. Paper portfolio update and report; the paper record is committed to git.
With --accounts (needed before each 31 March / 30 September check): new SEC filings, the
yearly-accounts panel and the check screen. Each step logs to logs/refresh.log.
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
    import yfinance as yf
    out = Path("data/reference/spy_full.csv"); tmp = out.with_suffix(".part")
    df = yf.download("SPY", start="1993-01-01", auto_adjust=True, progress=False)
    if df is None or len(df) < 5000:
        raise RuntimeError("SPY download came back empty or short; kept the old file")
    df.to_csv(tmp); tmp.replace(out)
    log(f"  SPY to {df.index.max().date()}")


def accounts() -> None:
    """New SEC filings -> yearly accounts -> the screens for any due check. Before each check."""
    from . import core
    run([sys.executable, "-m", "quantin", "download", "--refresh"])
    run([sys.executable, "-m", "quantin", "load"])
    import shutil
    shutil.rmtree("data/edgar/companyfacts", ignore_errors=True)   # loaded into quantin.duckdb; re-downloaded next time
    log("  deleted the downloaded SEC company facts (now in quantin.duckdb)")
    for s in ("research/first_pass/earnings_panel.py", "research/first_pass/doors.py", "research/sandbox/build_fin.py"):
        run([sys.executable, s])
    today = dt.date.today().isoformat()
    for y in range(2012, int(today[:4]) + 1):
        for md in ("03-31", "09-30"):
            d = f"{y}-{md}"
            if d <= today and not (core.SCREENS / d / "key.csv").exists():
                run([sys.executable, "research/sandbox/build_screen.py", d, "--v3", f"--out={core.SCREENS}"])


def commit_paper(report: Path) -> None:
    try:
        subprocess.run(["git", "add", "paper"] + [f for f in ("lab", "desk/rule_numbers.csv", "desk/scoreboard.md") if Path(f).exists()], check=True, capture_output=True)
        r = subprocess.run(["git", "commit", "-q", "-m", f"Paper portfolio update {report.stem}"], capture_output=True, text=True)
        log("  paper record committed" if r.returncode == 0 else "  paper record: nothing new to commit")
    except Exception as e:
        log(f"  could not commit the paper record: {e}")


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
        if accounts_too:
            log("   SEC accounts and check screens"); accounts()
        log("4/4 Paper portfolio"); report = paper.update()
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
        commit_paper(report)
        from . import cleanup
        log("   Cleanup"); cleanup.run(log=log)
        first = report.read_text().splitlines()
        line = next((l for l in first if l.startswith("| Core rule")), "")
        log(f"Done in {time.time() - t0:.0f}s. Report: {report}")
        notify("Quantin updated", line.replace("|", " ").strip()[:120] or f"Report {report.name}")
        return report
    except Exception as e:
        log(f"FAILED: {e}"); notify("Quantin refresh failed", str(e)[:120]); raise
