"""The partnership-era asset-bargain screen.

Includes a company when its market value is at or below 2/3 of net current
asset value, or below net cash. Red flags are shown, never used to hide a
company: the user makes the call (charter rule).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from . import measures, store
from .tickers import common_tickers

TWO_THIRDS = Decimal(2) / Decimal(3)


@dataclass
class Price:
    price: Decimal
    avg_daily_dollar_volume: Decimal | None = None


@dataclass
class Settings:
    min_market_cap: Decimal = Decimal(10_000_000)
    max_balance_sheet_age_days: int = 183
    exclude_sic: tuple[int, int] = (6000, 6799)      # banks, insurers, funds
    burn_flag_share_of_ncav: Decimal = Decimal("0.25")
    dilution_flag: Decimal = Decimal("0.20")


@dataclass
class Row:
    cik: int
    name: str
    ticker: str
    market_cap: Decimal
    ncav: Decimal | None
    net_cash: Decimal | None
    price_to_ncav: Decimal | None
    passes: str          # which test it passed: "2/3 NCAV", "net cash", or both
    period_end: date
    filed: date
    volume: Decimal | None
    flags: list[str]
    notes: list[str]


def load_prices_csv(path: str | Path) -> dict[str, Price]:
    """CSV with columns: ticker, price, avg_daily_dollar_volume (optional)."""
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            vol = r.get("avg_daily_dollar_volume")
            out[r["ticker"].strip().upper()] = Price(
                Decimal(r["price"]), Decimal(vol) if vol not in (None, "") else None)
    return out


def _company(con, cik):
    r = store.one(con.execute("SELECT name, sic, tickers, state_country FROM companies WHERE cik = ?",
                    [cik]))
    return r or (None, None, "", None)


def run(con, as_of: date, prices: dict[str, Price], settings: Settings | None = None,
        unvalued: list | None = None) -> list[Row]:
    """Companies passing the test. If `unvalued` is a list, companies that had a
    price but could not be valued are appended to it as (cik, name, ticker, reason)."""
    s = settings or Settings()
    rows: list[Row] = []
    for cik in store.ciks_with_balance_sheet(con, as_of):
        name, sic, tickers, country = _company(con, cik)
        if sic is not None and s.exclude_sic[0] <= sic <= s.exclude_sic[1]:
            continue
        ticker = next((t for t in common_tickers(tickers) if t.upper() in prices), None)
        if ticker is None:
            continue
        m = measures.compute(con, cik, as_of)
        if m.period_end is None:
            continue
        if m.shares is None:
            if unvalued is not None and as_of - m.filed <= timedelta(days=s.max_balance_sheet_age_days):
                reason = (f"share count last reported {m.shares_stale_since}, older than the "
                          f"{m.period_end} balance sheet" if m.shares_stale_since else "no share count")
                unvalued.append((cik, name or str(cik), ticker, reason))
            continue
        if as_of - m.filed > timedelta(days=s.max_balance_sheet_age_days):
            continue  # stale balance sheet: the company may no longer be filing

        p = prices[ticker.upper()]
        if p.avg_daily_dollar_volume is not None and p.avg_daily_dollar_volume == 0:
            if unvalued is not None:   # e.g. Sinovac: halted since 2019, the 'price' is years old
                unvalued.append((cik, name or str(cik), ticker, "no trades in the last month (halted?)"))
            continue
        cap = p.price * m.shares
        if cap < s.min_market_cap:
            continue

        ncav, net_cash = m.ncav, m.net_cash
        tests = []
        if ncav is not None and ncav > 0 and cap <= ncav * TWO_THIRDS:
            tests.append("2/3 NCAV")
        if net_cash is not None and net_cash > 0 and cap < net_cash:
            tests.append("net cash")
        if not tests:
            continue

        flags = []
        if ncav and ncav > 0 and m.cash_burn > ncav * s.burn_flag_share_of_ncav:
            flags.append(f"cash burn {m.cash_burn / ncav:.0%} of NCAV a year")
        if m.dilution_2y is not None and m.dilution_2y > s.dilution_flag:
            flags.append(f"shares up {m.dilution_2y:.0%} in ~2 years")
        if not m.revenue_fy:
            flags.append("no revenue reported for last fiscal year")
        if country and country.upper() not in store.US_STATES:
            flags.append(f"business address outside US ({country})")
        if p.avg_daily_dollar_volume is None:
            flags.append("trading volume unknown")
        elif p.avg_daily_dollar_volume < Decimal(50_000):
            flags.append("thinly traded")

        rows.append(Row(
            cik=cik, name=name or str(cik), ticker=ticker, market_cap=cap,
            ncav=ncav, net_cash=net_cash,
            price_to_ncav=(cap / ncav) if ncav and ncav > 0 else None,
            passes=" + ".join(tests), period_end=m.period_end, filed=m.filed,
            volume=p.avg_daily_dollar_volume, flags=flags, notes=m.notes))

    rows.sort(key=lambda r: (r.price_to_ncav is None, r.price_to_ncav or Decimal(0)))
    return rows


def _money(x: Decimal | None) -> str:
    if x is None:
        return "-"
    return f"${x / Decimal(1_000_000):,.1f}M"


def to_markdown(rows: list[Row], as_of: date, unvalued: list | None = None,
                missing_prices: int = 0) -> str:
    out = [f"# Asset-bargain screen as of {as_of}", "",
           f"{len(rows)} {'company' if len(rows) == 1 else 'companies'} at or below 2/3 of NCAV "
           "or below net cash. Flags are warnings, not exclusions.", "",
           "Not yet checked automatically: going-concern warnings and late filings. "
           "Check these in each case file.", "",
           "| # | Company | Ticker | Market value | NCAV | Net cash | Price/NCAV | Passes | Balance sheet | Flags |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        ratio = f"{r.price_to_ncav:.2f}" if r.price_to_ncav is not None else "-"
        out.append(f"| {i} | {r.name} | {r.ticker} | {_money(r.market_cap)} | {_money(r.ncav)} | "
                   f"{_money(r.net_cash)} | {ratio} | {r.passes} | {r.period_end} (filed {r.filed}) | "
                   f"{'; '.join(r.flags)} |")
    if missing_prices:
        out += ["", f"**{missing_prices:,} candidate tickers got no price** (delisted, or the price "
                "source refused). Run `python -m quantin screen` again: it fetches only the missing ones."]
    if unvalued:
        out += ["", "## Could not value", "",
                "These had a price and a recent balance sheet but no up-to-date share count, so their "
                "market value is unknown. Usually a company with several share classes. They are left "
                "out above, not judged cheap or dear.", "",
                "| Company | Ticker | Why |", "|---|---|---|"]
        out += [f"| {n} | {t} | {why} |" for _, n, t, why in unvalued]
    return "\n".join(out) + "\n"
