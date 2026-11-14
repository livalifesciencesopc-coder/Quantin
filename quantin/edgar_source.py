"""All SEC access goes through edgartools.

edgartools downloads the bulk data, parses each company's facts, supplies the
ticker list, and fetches company details (industry code, address). Quantin
keeps its own facts table and "as of date" queries on top, because that is
where look-ahead leaks happen and our tests guard it.

Exactness: edgartools keeps each figure's original value next to a float
copy. We store the original, so nothing passes through a float.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from . import store
from .dates import parse_date

DEFAULT_DIR = Path("data") / "edgar"


def configure(identity: str, data_dir: Path = DEFAULT_DIR) -> None:
    """Identify ourselves to the SEC and keep edgartools' downloads in our folder."""
    import edgar

    if not identity or "@" not in identity:
        raise ValueError("the SEC requires an identity like 'Your Name you@example.com'")
    edgar.set_identity(identity)
    data_dir.mkdir(parents=True, exist_ok=True)
    edgar.use_local_storage(str(data_dir.resolve()))


def download(identity: str, data_dir: Path = DEFAULT_DIR) -> None:
    """Bulk company facts (~2 GB unpacked) and the ticker reference files.

    Skips the ~5 GB submissions archive: company details are fetched one
    company at a time, only for the few hundred that pass the screen.
    """
    from edgar.storage import download_edgar_data

    configure(identity, data_dir)
    download_edgar_data(submissions=False, facts=True, reference=True)


def facts_dir(data_dir: Path = DEFAULT_DIR) -> Path:
    return data_dir / "companyfacts"


def _to_decimal(v) -> Decimal | None:
    if isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        return Decimal(repr(v))   # shortest exact text of the float the SEC sent
    if isinstance(v, str):
        try:
            return Decimal(v.strip())
        except Exception:
            return None
    return None


def facts_from_doc(doc: dict) -> Iterator[store.Fact]:
    """Parse one SEC companyfacts document with edgartools into Quantin facts."""
    from edgar.entity.parser import EntityFactsParser

    ef = EntityFactsParser.parse_company_facts(doc)
    if ef is None:
        return
    cik = int(doc["cik"])
    for f in ef._facts or []:
        value = _to_decimal(f.value)
        if value is None or f.period_end is None or f.filing_date is None:
            continue
        tag = f.concept.split(":", 1)[1] if ":" in f.concept else f.concept
        yield store.Fact(
            cik=cik, taxonomy=f.taxonomy, tag=tag, unit=f.unit,
            period_start=parse_date(f.period_start), period_end=parse_date(f.period_end),
            value=value, form=f.form_type or "", fy=f.fiscal_year or None,
            fp=f.fiscal_period or "", accession=f.accession or "",
            filed=parse_date(f.filing_date))


# Line items the screen and the sandbox use. Companies report thousands; loading
# only these keeps the full load to minutes. Add a tag here and re-run `load` to use it.
NEEDED_TAGS = {
    "us-gaap": {
        "AssetsCurrent", "Liabilities", "LiabilitiesAndStockholdersEquity",
        "StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "MinorityInterest", "PreferredStockValue",
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash",
        "ShortTermInvestments", "MarketableSecuritiesCurrent",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
        "LongTermDebt", "LongTermDebtCurrent", "LongTermDebtNoncurrent", "ShortTermBorrowings",
        "CommonStockSharesOutstanding",
        "NetCashProvidedByUsedInOperatingActivities",
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
        "OperatingIncomeLoss", "NetIncomeLoss", "ProfitLoss",
        "InventoryNet", "AccountsReceivableNetCurrent", "Assets", "Goodwill",
    },
    "dei": {"EntityCommonStockSharesOutstanding"},
}


def prune(doc: dict, needed: dict = NEEDED_TAGS) -> dict:
    facts = doc.get("facts") or {}
    kept = {tax: {t: body for t, body in tags.items() if t in needed.get(tax, ())}
            for tax, tags in facts.items() if tax in needed}
    return {**doc, "facts": kept}


def load_doc(con, doc: dict, all_tags: bool = False, replace: bool = True) -> int:
    if replace:
        con.execute("DELETE FROM facts WHERE cik = ?", [int(doc["cik"])])
    return store.insert_facts(con, facts_from_doc(doc if all_tags else prune(doc)))


def load_dir(con, directory: Path, limit: int | None = None, progress_every: int = 1000) -> int:
    """Full reload: clears the facts table once, then inserts every company."""
    import time

    files = sorted(directory.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"no company files in {directory}; run `python -m quantin download` first")
    if limit is not None:
        files = files[:limit]
    con.execute("DELETE FROM facts")
    total, start = 0, time.monotonic()
    for i, path in enumerate(files, 1):
        try:
            doc = json.loads(path.read_bytes(), parse_float=Decimal)
            if "cik" in doc:
                total += load_doc(con, doc, replace=False)
        except Exception as e:  # one malformed file shouldn't stop the load
            print(f"  skipped {path.name}: {e}")
        if progress_every and i % progress_every == 0:
            rate = i / (time.monotonic() - start)
            left = (len(files) - i) / rate / 60
            print(f"  loaded {i:,}/{len(files):,} companies, {total:,} facts, ~{left:.0f} min left")
    return total


def load_tickers(con) -> int:
    """Ticker list from edgartools (bundled with the library; refreshed by download)."""
    from edgar import get_company_tickers

    df = get_company_tickers(clean_name=False)
    data = [[int(r.cik), r.company, r.ticker, r.exchange if isinstance(r.exchange, str) else ""]
            for r in df.itertuples(index=False)]
    return store.load_tickers_exchange(
        con, {"fields": ["cik", "name", "ticker", "exchange"], "data": data})


def company_metadata(cik: int) -> dict:
    """Industry code and business address for one company, via edgartools."""
    from edgar import Company

    c = Company(cik)
    addr = c.business_address
    return {"cik": cik, "name": c.name, "sic": c.sic, "sicDescription": c.industry,
            "tickers": list(c.tickers or []), "exchanges": [],
            "addresses": {"business": {"stateOrCountry": getattr(addr, "state_or_country", None)}}}
