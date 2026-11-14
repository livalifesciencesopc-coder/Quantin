# Quantin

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
