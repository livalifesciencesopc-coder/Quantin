"""Render a case-file skeleton with the numbers filled in from the database."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from . import measures

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "case_file.md"


def _m(x: Decimal | None) -> str:
    return "-" if x is None else f"${x / Decimal(1_000_000):,.2f}M"


def render(con, row, as_of: date, price: Decimal, rulebook_version: str = "v0-charter",
           model: str = "not yet assigned", price_source: str = "yfinance close") -> str:
    m = measures.compute(con, row.cik, as_of)
    per_share = (m.ncav / m.shares) if (m.ncav is not None and m.shares) else None
    dil = m.dilution_2y
    return TEMPLATE.read_text().format(
        name=row.name, ticker=row.ticker, as_of=as_of, rulebook_version=rulebook_version,
        model=model, period_end=m.period_end, filed=m.filed, price_source=price_source,
        price=f"${price:,.4f}", market_cap=_m(row.market_cap),
        current_assets=_m(m.current_assets), liabilities=_m(m.liabilities),
        preferred=_m(m.preferred), ncav=_m(m.ncav),
        ncav_per_share="-" if per_share is None else f"${per_share:,.4f}",
        net_cash=_m(m.net_cash),
        price_to_ncav="-" if row.price_to_ncav is None else f"{row.price_to_ncav:.2f}",
        ocf=_m(m.operating_cash_flow_fy),
        dilution="-" if dil is None else f"{dil:+.0%}",
        flags="; ".join(row.flags) or "none", notes="; ".join(m.notes) or "none")
