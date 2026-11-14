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

from . import casefile, decisions, edgar_source, measures, prices, screen, store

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
    target = edgar_source.facts_dir()
    if target.exists() and any(target.glob("*.json")) and not args.refresh:
        print(f"{target} already has data; use --refresh to download again")
        return
    print("Downloading SEC company facts with edgartools (about 2 GB unpacked; several minutes)...")
    edgar_source.download(_identity(args))
    print("Download done.")


def cmd_load(args):
    con = store.connect(args.db)
    decisions.init(con)
    n = edgar_source.load_dir(con, edgar_source.facts_dir(), limit=args.limit)
    c = edgar_source.load_tickers(con)
    print(f"Loaded {n:,} facts and {c:,} companies with tickers.")


def candidates(con, as_of: date) -> list[str]:
    """Tickers worth pricing: positive NCAV or net cash, so they could pass."""
    out = []
    for cik in store.ciks_with_balance_sheet(con, as_of):
        r = con.execute("SELECT tickers FROM companies WHERE cik = ?", [cik]).fetchone()
        if not r or not r[0]:
            continue
        m = measures.compute(con, cik, as_of)
        if (m.ncav and m.ncav > 0) or (m.net_cash and m.net_cash > 0):
            out.extend(t for t in r[0].split(",") if t)
    return sorted(set(out))


def enrich(con, ciks: list[int]) -> None:
    todo = store.missing_metadata(con, ciks)
    for i, cik in enumerate(todo, 1):
        try:
            store.load_submission_doc(con, edgar_source.company_metadata(cik))
        except Exception as e:  # one failure shouldn't stop the screen
            print(f"  could not fetch details for CIK {cik}: {e}")
        if i % 50 == 0:
            print(f"  company details {i}/{len(todo)}")


def write_outputs(con, rows, as_of, price_map, top: int) -> Path:
    OUT.mkdir(exist_ok=True)
    md = OUT / f"screen-{as_of}.md"
    md.write_text(screen.to_markdown(rows, as_of))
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
        tickers = candidates(con, as_of)
        price_path = DATA / f"prices-{as_of}.csv"
        print(f"Fetching prices for {len(tickers):,} candidate tickers...")
        got = prices.fetch_to_csv(tickers, price_path)
        print(f"  got {got:,} prices")
    price_map = screen.load_prices_csv(price_path)

    rows = screen.run(con, as_of, price_map)
    ident = _identity(args, required=False)
    if ident:
        edgar_source.configure(ident)
        print(f"Fetching industry codes for {len(rows)} passing companies...")
        enrich(con, [r.cik for r in rows])
        rows = screen.run(con, as_of, price_map)   # re-run so banks and funds drop out
    else:
        print("No SEC identity set: banks and funds can't be excluded until industry codes are fetched.")
    md = write_outputs(con, rows, as_of, price_map, args.top)
    print(f"{len(rows)} companies pass. Table: {md}; case files: {OUT / 'cases'}")


def cmd_run(args):
    cmd_download(args)
    cmd_load(args)
    cmd_screen(args)


def main(argv=None):
    p = argparse.ArgumentParser(prog="quantin")
    p.add_argument("--db", default="quantin.duckdb")
    p.add_argument("--identity", help="SEC contact, e.g. 'Your Name you@example.com'")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download"); d.add_argument("--refresh", action="store_true")
    d.set_defaults(fn=cmd_download)
    l = sub.add_parser("load"); l.add_argument("--limit", type=int)
    l.set_defaults(fn=cmd_load)
    s = sub.add_parser("screen")
    s.add_argument("--as-of"); s.add_argument("--prices", help="CSV: ticker,price,avg_daily_dollar_volume")
    s.add_argument("--top", type=int, default=20)
    s.set_defaults(fn=cmd_screen)
    r = sub.add_parser("run")
    r.add_argument("--refresh", action="store_true"); r.add_argument("--limit", type=int)
    r.add_argument("--as-of"); r.add_argument("--prices"); r.add_argument("--top", type=int, default=20)
    r.set_defaults(fn=cmd_run)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
