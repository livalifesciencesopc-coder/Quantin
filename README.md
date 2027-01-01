# Quantin

## What it does now (December 2026)

1. **Core rule (frozen v6).** Holds the largest US non-financial companies that have earned
   30%+ on their capital in each of the last five years, with low debt and profits that turn
   into cash, weighted by market value. Checked every 31 March and 30 September; a holding is
   sold only after failing four checks in a row. Rule: `quantin/core.py`, numbers locked in
   `quantin/core_v6_frozen.json`. Tested 2012-2023 (19.9% a year vs the S&P's 13.0%) and once on
   unseen 2024-26 (21.3% vs 17.9%). See plan/core-v6-rules.md in the project.
2. **Paper portfolio.** The rule run forward with weekly deposits, next to the S&P 500 and the
   100 largest companies with no screen. No real money. Record in `paper/` (kept in git).

```bash
python -m quantin check     # what the rule holds now
python -m quantin paper     # update the paper portfolio and write paper/reports/<date>.md
python -m quantin bot       # the Bitcoin bot (paper): what it holds and why; `bot lock` stops it buying, `bot unlock` lets it again
python -m quantin page      # rewrite Quantin.html, the fund on one page (every refresh does this too; double-click it)
python -m quantin refresh   # download fresh prices (about 1 GB), then update the paper portfolio
python -m quantin refresh --accounts   # before each 31 March / 30 September check: new SEC accounts too
bash scripts/install_schedule.sh       # run the refresh automatically, Tuesday to Saturday at 08:13
python -m pytest -q tests/test_core.py   # the rule is unchanged and reproduces its results
```

Research behind every decision is in `research/` (kept as it was run).

## Earlier: asset-bargain screen (November 2026)

Finds US-listed companies trading at or below 2/3 of net current asset value
(NCAV), or below net cash. Partnership-era Buffett and Graham style: buy
assets at a discount, hold for years, decide each case by hand.

Every number comes from SEC filings, read with edgartools, and carries the
date it was filed. A
screen "as of" a date only sees filings made before that date.

## Set up (once, on your Mac)

```bash
cd ~/quantin
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[prices,dev]"
echo "Your Name you@example.com" > identity.txt     # the SEC requires a contact
python -m pytest -q                                  # should say 29 passed
```

## Run

```bash
python -m quantin run
```

This uses edgartools to download the SEC's bulk company facts (about 2 GB
unpacked, a few minutes), loads them,
prices the companies that could qualify, and writes:

- `output/screen-<date>.md` and `.csv`: the ranked list, with red flags shown
- `output/cases/<date>-<ticker>.md`: a case-file skeleton for the top 20, numbers filled in

Later runs: `python -m quantin screen` reuses the loaded data.

## What the screen does

Includes a company when:
- market value is at or below 2/3 of NCAV (current assets minus all liabilities and preferred stock), or below net cash
- its latest balance sheet was filed within about 6 months
- it isn't a bank, insurer or fund (industry codes 6000 to 6799)
- market value is at least $10M

Flags are warnings, never exclusions: cash burn above 25% of NCAV a year,
share count up more than 20% in two years, no revenue, a business address
outside the US, thin trading.

Not yet automated: going-concern warnings and late filings. Check those by hand.

## Known limits

- Prices come from Yahoo through `yfinance`, which is unofficial. Check a few against a quote site on the first run.
- The price source drops delisted companies, so these prices must never be used to backtest.
- Operating cash flow is the last full fiscal year, not trailing 12 months.
- Not yet run on real SEC data: the build machine couldn't reach the SEC. The first real run should be checked by hand against 10 companies' filings (see the build plan, step 1.1).

## Layout

| Path | What it is |
|---|---|
| `quantin/edgar_source.py` | All SEC access, through edgartools: download, parse, tickers, company details |
| `quantin/store.py` | Facts table and "as of date" queries |
| `quantin/dates.py` | Date parsing and the one-day delay before a filing is usable |
| `quantin/measures.py` | NCAV, net cash, cash burn, dilution |
| `quantin/screen.py` | The screen and its table |
| `quantin/decisions.py` | Append-only decision log and scoring |
| `quantin/casefile.py`, `quantin/templates/case_file.md` | Case-file skeletons |
| `tests/test_leaks.py` | Tests that a future filing can never leak into a past date |
| `tests/test_edgartools_crosscheck.py` | Checks edgartools' facts match a direct read of the same SEC file, value for value |

## Always-on watcher (server)

`python -m quantin.watch` runs Quantin's council on its own server, around the clock:
- **Feeds**: SEC EDGAR new filings every minute (8-K items such as 4.02 non-reliance, 4.01 auditor change, 5.02 officer changes; NT 10-Q/10-K; 13D), the Alpaca news stream, and price moves against the S&P during the 23/5 session.
- **Filters**: free rules first, then a cheap model (Haiku 5.5), then the council (Opus 5.5 with web search) only for real events.
- **Output**: dated calls in `desk/calls.csv` and paper trades in `desk/council_trades.csv` (price at the moment of the call), pushed to GitHub; phone notifications through ntfy; a heartbeat to healthchecks.io.
- **Limits**: monthly AI budget (warn at 70%, pause at 90%), 12 reviews and 2 calls a day, one open call per company. Stage 0: no real money, the frozen rule is untouched.
- **Setup**: `deploy/setup.sh` on a fresh Ubuntu 24.04 server. Keys are typed on the server and stored in `/etc/quantin/quantin.env`.
- **Logs**: `journalctl -u quantin-watch -f`; events and AI spend in `data/watch.db`.
