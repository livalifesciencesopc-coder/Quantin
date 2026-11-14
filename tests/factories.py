"""Build documents shaped exactly like SEC companyfacts / submissions JSON."""

from __future__ import annotations


def fact(val, end, filed, accn, form="10-K", start=None, fy=None, fp="FY"):
    row = {"val": val, "end": end, "filed": filed, "accn": accn, "form": form, "fp": fp,
           "fy": fy or int(str(end)[:4])}
    if start:
        row["start"] = start
    return row


def companyfacts(cik, us_gaap: dict, dei: dict | None = None, name="Test Co"):
    """us_gaap / dei: {tag: {unit: [fact rows]}}"""
    facts = {"us-gaap": {t: {"label": t, "units": u} for t, u in us_gaap.items()}}
    if dei:
        facts["dei"] = {t: {"label": t, "units": u} for t, u in dei.items()}
    return {"cik": cik, "entityName": name, "facts": facts}


def submission(cik, name, sic, tickers, country="NY", exchanges=("NASDAQ",)):
    return {"cik": str(cik), "name": name, "sic": str(sic), "sicDescription": "x",
            "tickers": list(tickers), "exchanges": list(exchanges),
            "addresses": {"business": {"stateOrCountry": country}}}


def balance_sheet(end, filed, accn, *, current_assets, liabilities, cash, shares,
                  form="10-K", preferred=None, sti=None, debt=None):
    """A minimal, internally consistent balance sheet for one period."""
    us = {
        "AssetsCurrent": {"USD": [fact(current_assets, end, filed, accn, form)]},
        "Liabilities": {"USD": [fact(liabilities, end, filed, accn, form)]},
        "CashAndCashEquivalentsAtCarryingValue": {"USD": [fact(cash, end, filed, accn, form)]},
    }
    if preferred is not None:
        us["PreferredStockValue"] = {"USD": [fact(preferred, end, filed, accn, form)]}
    if sti is not None:
        us["ShortTermInvestments"] = {"USD": [fact(sti, end, filed, accn, form)]}
    if debt is not None:
        us["LongTermDebt"] = {"USD": [fact(debt, end, filed, accn, form)]}
    dei = {"EntityCommonStockSharesOutstanding": {"shares": [fact(shares, end, filed, accn, form)]}}
    return us, dei


def merge(*parts):
    """Merge several {tag: {unit: [rows]}} dicts, concatenating rows."""
    out: dict = {}
    for p in parts:
        for tag, units in p.items():
            for unit, rows in units.items():
                out.setdefault(tag, {}).setdefault(unit, []).extend(rows)
    return out
