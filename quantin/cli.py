"""Command line. `python -m quantin run` does everything end to end.

Steps: download SEC data with edgartools -> load it -> find companies with
positive NCAV or net cash -> fetch their prices -> fetch industry codes for
those that pass -> screen -> write the table and case-file skeletons.
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from . import casefile, decisions, edgar_source, filings, measures, prices, screen, sharadar, store, tickers

DATA = Path("data")
OUT = Path("output")


def _identity(args, required: bool = True) -> str:
    ident = getattr(args, "identity", None) or ""
    if not ident and Path("identity.txt").exists():
        ident = Path("identity.txt").read_text().strip()
    if "@" not in ident:
        if required:
            sys.exit("Set the SEC contact: --identity 'Your Name you@example.com' or put it in identity.txt")
        return ""
    return ident


def cmd_download(args):
    if args.filings:
        target = edgar_source.submissions_dir()
        if target.exists() and any(target.glob("*.json")) and not args.refresh:
            print(f"{target} already has data; use --refresh to download again")
            return
        print("Downloading the SEC filings index with edgartools "
              "(every filing by every company; about 5 GB unpacked, can take an hour)...")
        edgar_source.download(_identity(args), filings=True)
        print("Download done.")
        return
    target = edgar_source.facts_dir()
    if target.exists() and any(target.glob("*.json")) and not args.refresh:
        print(f"{target} already has data; use --refresh to download again")
        return
    print("Downloading SEC company facts with edgartools (about 2 GB unpacked; several minutes)...")
    edgar_source.download(_identity(args))
    print("Download done.")


def cmd_load(args):
    con = store.connect(args.db)
    if args.filings:
        d = edgar_source.submissions_dir()
        if not d.exists():
            raise SystemExit("No filings index yet. Run: python -m quantin download --filings")
        ciks = [r[0] for r in con.execute("SELECT DISTINCT cik FROM facts ORDER BY cik").fetchall()]
        print(f"Loading the filings index for {len(ciks):,} companies (a few minutes)...")
        found, n = filings.load(con, d, ciks)
        print(f"Loaded {n:,} filings for {found:,} companies.")
        return
    decisions.init(con)
    n = edgar_source.load_dir(con, edgar_source.facts_dir(), limit=args.limit)
    c = edgar_source.load_tickers(con)
    print(f"Loaded {n:,} facts and {c:,} companies with tickers.")


def cmd_export(args):
    """Write the filings index as compact Parquet files (for analysis elsewhere)."""
    con = store.connect(args.db)
    DATA.mkdir(exist_ok=True)
    for table in ("filings", "entities"):
        out = DATA / f"{table}.parquet"
        con.execute(f"COPY {table} TO '{out}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        n = con.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]
        print(f"Wrote {out} ({n:,} rows, {out.stat().st_size / 1e6:.0f} MB)")


def cmd_sharadar(args):
    """Convert the downloaded Sharadar zips to Parquet and register views in the database."""
    d = sharadar.directory(DATA)
    print(f"Converting Sharadar files in {d} (the price file takes a few minutes)...")
    for name, n in sharadar.convert(d).items():
        print(f"  {name}: " + ("already converted" if n < 0 else f"{n:,} rows"))
    con = store.connect(args.db)
    sharadar.register(con, d)
    n, dl, ck = con.execute("SELECT count(*), count(*) FILTER (WHERE delisted), count(cik) "
                            "FROM sharadar_tickers").fetchall()[0]
    lo, hi = con.execute("SELECT min(date), max(date) FROM sharadar_prices").fetchall()[0]
    print(f"Registered: {n:,} stocks ({dl:,} delisted, {ck:,} with a CIK); prices {lo} to {hi}.")


def candidates(con, as_of: date) -> list[str]:
    """Tickers worth pricing: positive NCAV or net cash, so they could pass."""
    out = []
    for cik in store.ciks_with_balance_sheet(con, as_of):
        r = store.one(con.execute("SELECT tickers FROM companies WHERE cik = ?", [cik]))
        if not r or not r[0]:
            continue
        m = measures.compute(con, cik, as_of)
        if (m.ncav and m.ncav > 0) or (m.net_cash and m.net_cash > 0):
            t = tickers.primary(r[0])           # the common stock only, not warrants or units
            if t:
                out.append(t)
    return sorted(set(out))


def fill_share_counts(con, unvalued) -> int:
    """For companies with no current share count (usually several share classes),
    read the cover page of their latest filing and save the total as a fact."""
    added = 0
    for i, (cik, name, ticker, _) in enumerate(unvalued, 1):
        try:
            got = edgar_source.cover_page_shares(cik)
        except Exception as e:
            print(f"  could not read cover page for {ticker}: {e}")
            continue
        if got is None:
            continue
        total, when, filed, accession, form = got
        store.insert_facts(con, [store.Fact(
            cik=cik, taxonomy="quantin", tag=measures.ALL_CLASSES_TAG, unit="shares",
            period_start=None, period_end=when, value=total, form=form, fy=None, fp="",
            accession=accession, filed=filed)])
        added += 1
        if i % 10 == 0:
            print(f"  cover pages {i}/{len(unvalued)}")
    return added


def enrich(con, ciks: list[int]) -> None:
    todo = store.missing_metadata(con, ciks)
    for i, cik in enumerate(todo, 1):
        try:
            store.load_submission_doc(con, edgar_source.company_metadata(cik))
        except Exception as e:  # one failure shouldn't stop the screen
            print(f"  could not fetch details for CIK {cik}: {e}")
        if i % 50 == 0:
            print(f"  company details {i}/{len(todo)}")


def write_outputs(con, rows, as_of, price_map, top: int, unvalued=None, missing_prices: int = 0) -> Path:
    OUT.mkdir(exist_ok=True)
    md = OUT / f"screen-{as_of}.md"
    md.write_text(screen.to_markdown(rows, as_of, unvalued, missing_prices))
    with open(OUT / f"screen-{as_of}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cik", "name", "ticker", "market_cap", "ncav", "net_cash", "price_to_ncav",
                    "passes", "period_end", "filed", "avg_daily_dollar_volume", "flags", "notes"])
        for r in rows:
            w.writerow([r.cik, r.name, r.ticker, r.market_cap, r.ncav, r.net_cash, r.price_to_ncav,
                        r.passes, r.period_end, r.filed, r.volume, "; ".join(r.flags),
                        "; ".join(r.notes)])
    cases = OUT / "cases"
    cases.mkdir(exist_ok=True)
    for r in rows[:top]:
        text = casefile.render(con, r, as_of, price_map[r.ticker.upper()].price)
        (cases / f"{as_of}-{r.ticker}.md").write_text(text)
    return md


def cmd_screen(args):
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    con = store.connect(args.db)
    if args.prices:
        price_path = Path(args.prices)
    else:
        wanted = candidates(con, as_of)
        price_path = DATA / f"prices-{as_of}.csv"
        print(f"Fetching prices for {len(wanted):,} candidate tickers...")
        got = prices.fetch_to_csv(wanted, price_path)
        print(f"  got {got:,} prices")
    price_map = screen.load_prices_csv(price_path)
    missing_prices = len(set(wanted) - set(price_map)) if not args.prices else 0

    unvalued: list = []
    rows = screen.run(con, as_of, price_map, unvalued=unvalued)
    ident = _identity(args, required=False)
    if ident:
        edgar_source.configure(ident)
        if unvalued:
            print(f"Reading share counts from the latest filing for {len(unvalued)} companies "
                  "with several share classes...")
            print(f"  got {fill_share_counts(con, unvalued)}")
            unvalued = []
            rows = screen.run(con, as_of, price_map, unvalued=unvalued)
        print(f"Fetching industry codes for {len(rows)} passing companies...")
        enrich(con, [r.cik for r in rows])
        unvalued = []
        rows = screen.run(con, as_of, price_map, unvalued=unvalued)   # re-run so banks and funds drop out
    else:
        print("No SEC identity set: banks and funds can't be excluded until industry codes are fetched.")
    md = write_outputs(con, rows, as_of, price_map, args.top, unvalued, missing_prices)
    print(f"{len(rows)} companies pass. Table: {md}; case files: {OUT / 'cases'}")


def cmd_run(args):
    cmd_download(args)
    cmd_load(args)
    cmd_screen(args)


def cmd_check(args):
    """Show what the frozen core rule holds, building any due check that has no screen yet."""
    import subprocess
    from datetime import date as _d
    from . import core
    end = args.as_of or core.latest_price_date()
    for y in range(2012, int(end[:4]) + 1):
        for md in ("03-31", "09-30"):
            d = f"{y}-{md}"
            if d <= end and not (core.SCREENS / d / "key.csv").exists():
                print(f"Building the screen for the {d} check...")
                subprocess.run([sys.executable, "research/sandbox/build_screen.py", d, "--v3", f"--out={core.SCREENS}"], check=True)
    ar = core.build(end); c = core.run(ar)[-1]
    print(f"Core rule v6 (frozen). Last check {c['date']}; prices to {end}.")
    print(f"Bought: {', '.join(c['bought']) or 'nothing'}. Sold: {', '.join(c['sold']) or 'nothing'}.")
    for t, w in sorted(c["weights"].items(), key=lambda kv: -kv[1]):
        s = "passes" if c["passes"][t] else ("gamble rule" if c["failed_in_row"][t] == 0 else f"failed {c['failed_in_row'][t]} in a row")
        print(f"  {t:6s} {w:6.1%}  {str(ar.names.get(t, ''))[:36]:36s} {s}")


def cmd_paper(args):
    """Update the paper portfolio to the latest prices and write the report."""
    from . import paper
    out = paper.update(args.as_of)
    print(out.read_text())
    print(f"Report saved to {out}")



def cmd_page(args):
    from . import dashboard
    print(f"Wrote {dashboard.write()}. Double-click it, or run: open Quantin.html")


def cmd_inbox(args):
    from .watch import digest
    r = digest.run(Path("."), _identity(args))
    print(f"{r['new']} new filings by {r['companies']} companies ({len(r['serious'])} serious). See desk/inbox.md." + (f" Could not read: {', '.join(r['failed'][:10])}" if r["failed"] else ""))


def cmd_council(args):
    from .watch import nightly
    if args.ticker: print(nightly.ask(Path("."), args.ticker, " ".join(args.question))); return
    r = nightly.run(Path("."))
    print("The council is off: there is no key in anthropic_key.txt." if not r["on"] else f"Reviewed {len(r['reviewed'])} filings, sorted out {r['sorted_out']}, read {len(r['read'])} candidates; {r['waiting']} filings wait for the next run. "
          f"Cost ${r['usd']:.2f}, ${r['month_usd']:.2f} this month." + (f" Stopped by an error: {r['error']}" if r["error"] else ""))


def cmd_news(args):
    """The news desk: show it, or write down a ruling made by hand."""
    from . import news
    if args.what == "rule":
        x = next((e for e in news.waiting() if e["ticker"] == args.ticker.upper()), {})
        r = news.record(dict(verdict=args.verdict, sure=args.sure, news=args.news, why=args.why, wrong_if=args.wrong_if, sources=args.sources), args.ticker, args.company or x.get("company", ""), x.get("triggers"), x.get("fall"), args.by)
        print(f"{r['id']} {r['ticker']}: {r['verdict']}, {float(r['sure']):.0%} sure. Trade: {r['action']}" + (f", because: {r['note']}" if r["note"] else ""))
    print(news.update().read_text())


def cmd_bot(args):
    """The Bitcoin bot: show it, run tonight's decision now, or lock and unlock its buying."""
    from . import bot
    if args.what == "run": r = bot.run(); print(f"{r['day']}: " + (f"{r['trade']['side']} ${r['trade']['dollars']:,.0f}" if r["trade"] else "no trade") + (f" ({r['note']})" if r["note"] else "") + "\n")
    if args.what in ("lock", "unlock"): print(bot.lock(args.what == "lock") + "\n")
    print(bot.report())


def cmd_lab(args):
    """Value the forward-lab rules to the latest prices and show the scoreboard."""
    from . import lab
    print(lab.update(args.as_of).read_text())



def cmd_refresh(args):
    """Download fresh data and update the paper portfolio (run on the Mac)."""
    from . import refresh
    out = refresh.main(accounts_too=args.accounts, skip_download=args.skip_download)
    print(out.read_text())



def cmd_cleanup(args):
    """Delete files Quantin no longer needs (also runs after every refresh)."""
    from . import cleanup
    cleanup.run(dry=args.dry_run)



def cmd_desk(args):
    """Analysis desks: write a call, resolve one, or show the scoreboard."""
    from . import desk
    if args.action == "add":
        r = desk.add(args.desk, args.ticker, args.probability, args.prediction, args.resolves_by, args.thesis, args.evidence)
        print(f"Call {r['id']} written: {r['action']} {r['ticker']} ({float(r['probability']):.0%}), resolves by {r['resolves_by']}")
    elif args.action == "resolve":
        desk.resolve(args.id, args.came_true == "yes", args.note)
        print(f"{args.id} resolved")
    else:
        print(desk.scoreboard())



def cmd_numbers(args):
    """Write desk/rule_numbers.csv: the numbers rule's view of the largest companies, for the council's case files."""
    from . import rulenumbers
    out = rulenumbers.export(args.as_of)
    print(f"{len(out)} companies written to {rulenumbers.OUT} (check {out.check_date.iloc[0]}); "
          f"{int(out.near.sum())} near-misses, {int((out.held_weight > 0).sum())} held")


def main(argv=None):
    p = argparse.ArgumentParser(prog="quantin")
    p.add_argument("--db", default="quantin.duckdb")
    p.add_argument("--identity", help="SEC contact, e.g. 'Your Name you@example.com'")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download"); d.add_argument("--refresh", action="store_true")
    d.add_argument("--filings", action="store_true",
                   help="download the filings index (submissions) for the history study")
    d.set_defaults(fn=cmd_download)
    l = sub.add_parser("load"); l.add_argument("--limit", type=int)
    l.add_argument("--filings", action="store_true",
                   help="load the downloaded filings index instead of the financial facts")
    l.set_defaults(fn=cmd_load)
    e = sub.add_parser("export"); e.set_defaults(fn=cmd_export)
    sh = sub.add_parser("sharadar", help="convert downloaded Sharadar price files and register them")
    sh.set_defaults(fn=cmd_sharadar)
    s = sub.add_parser("screen")
    s.add_argument("--as-of"); s.add_argument("--prices", help="CSV: ticker,price,avg_daily_dollar_volume")
    s.add_argument("--top", type=int, default=20)
    s.set_defaults(fn=cmd_screen)
    r = sub.add_parser("run")
    r.add_argument("--refresh", action="store_true"); r.add_argument("--limit", type=int)
    r.add_argument("--as-of"); r.add_argument("--prices"); r.add_argument("--top", type=int, default=20)
    r.set_defaults(fn=cmd_run)

    ck = sub.add_parser("check", help="what the frozen core rule holds now")
    ck.add_argument("--as-of"); ck.set_defaults(fn=cmd_check)
    pp = sub.add_parser("paper", help="update the paper portfolio and write the weekly report")
    pp.add_argument("--as-of"); pp.set_defaults(fn=cmd_paper)

    rf = sub.add_parser("refresh", help="download fresh data, then update the paper portfolio")
    rf.add_argument("--accounts", action="store_true", help="also refresh SEC accounts and build due check screens")
    rf.add_argument("--skip-download", action="store_true", help="rebuild from the files already downloaded")
    rf.set_defaults(fn=cmd_refresh)

    pg = sub.add_parser("page", help="rewrite Quantin.html, the fund on one page"); pg.set_defaults(fn=cmd_page)
    ib = sub.add_parser("inbox", help="read new SEC filings by the companies Quantin follows"); ib.add_argument("--identity"); ib.set_defaults(fn=cmd_inbox)
    cn = sub.add_parser("council", help="run the council on tonight's filings, or on one company: council NVDA 'your question'")
    cn.add_argument("ticker", nargs="?"); cn.add_argument("question", nargs="*"); cn.set_defaults(fn=cmd_council)
    nw = sub.add_parser("news", help="the news desk: buys scares and shorts lasting problems, on paper"); nw.set_defaults(fn=cmd_news, what=""); ns = nw.add_subparsers(dest="what")
    nr = ns.add_parser("rule", help="write down a ruling made by hand"); nr.add_argument("ticker"); nr.add_argument("verdict", choices=["scare", "problem", "neither"]); nr.add_argument("--sure", type=float, default=.5)
    for a in ("--news", "--why", "--wrong-if", "--sources"): nr.add_argument(a, required=True)
    nr.add_argument("--company", default=""); nr.add_argument("--by", default="by hand")
    bb = sub.add_parser("bot", help="the Bitcoin bot, on paper: show it, or bot run / bot lock / bot unlock"); bb.add_argument("what", nargs="?", choices=["run", "lock", "unlock"]); bb.set_defaults(fn=cmd_bot)
    lb = sub.add_parser("lab", help="the forward lab: rules fixed in advance, run forward next to v6")
    lb.add_argument("--as-of"); lb.set_defaults(fn=cmd_lab)

    nb = sub.add_parser("numbers", help="export the rule's numbers for the council's case files")
    nb.add_argument("--as-of"); nb.set_defaults(fn=cmd_numbers)

    dk = sub.add_parser("desk", help="analysis desks: add or resolve a call, or show the scoreboard")
    dsub = dk.add_subparsers(dest="action", required=True)
    da = dsub.add_parser("add", help="write down a new call (no back-dating)")
    da.add_argument("--desk", required=True, choices=["redflag", "undercurrent"])
    da.add_argument("--ticker", required=True)
    da.add_argument("--probability", required=True, type=float, help="chance the prediction comes true, 0.5-0.99")
    da.add_argument("--prediction", required=True, help="something checkable, e.g. 'cuts its full-year guidance'")
    da.add_argument("--resolves-by", required=True, help="date the prediction is judged, YYYY-MM-DD")
    da.add_argument("--thesis", required=True); da.add_argument("--evidence", required=True, help="links or filings")
    dr = dsub.add_parser("resolve", help="record whether a call's prediction came true")
    dr.add_argument("id"); dr.add_argument("came_true", choices=["yes", "no"]); dr.add_argument("--note", required=True)
    dsub.add_parser("score", help="show the scoreboard")
    dk.set_defaults(fn=cmd_desk)

    cl = sub.add_parser("cleanup", help="delete files Quantin no longer needs")
    cl.add_argument("--dry-run", action="store_true", help="only list what would be deleted")
    cl.set_defaults(fn=cmd_cleanup)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
