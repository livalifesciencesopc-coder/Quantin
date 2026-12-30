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
from datetime import date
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


def download(identity: str, data_dir: Path = DEFAULT_DIR, filings: bool = False) -> None:
    """Bulk SEC data through edgartools.

    Default: company facts (financial numbers) and the ticker reference files.
    filings=True: the submissions archive instead (~5 GB unpacked): every
    filing every company ever made, with form type, filing date and 8-K item
    numbers. This is the history the sandbox needs to know why a company
    stopped filing (takeover, bankruptcy, going private) and to date events.
    """
    from edgar.storage import download_edgar_data

    configure(identity, data_dir)
    if filings:
        download_edgar_data(submissions=True, facts=False, reference=False)
    else:
        download_edgar_data(submissions=False, facts=True, reference=True)


def submissions_dir(data_dir: Path = DEFAULT_DIR) -> Path:
    return data_dir / "submissions"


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
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfSharesOutstandingBasic",
        "NetCashProvidedByUsedInOperatingActivities",
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
        "OperatingIncomeLoss", "NetIncomeLoss", "ProfitLoss",
        "InventoryNet", "AccountsReceivableNetCurrent", "Assets", "Goodwill",
        # Added 21 Nov 2026 after the first sandbox screen showed 1 company in 5 with no
        # revenue and many with debt reading zero: the tags companies actually use instead.
        # Chosen by counting, among the Q1 2012 companies with a gap, which tags held the
        # missing figure (research/first_pass/earnings_panel.py explains how they combine).
        # Revenue
        "SalesRevenueGoodsNet", "SalesRevenueServicesNet", "RevenuesNetOfInterestExpense",
        "OilAndGasRevenue", "OilAndGasSalesRevenue", "HealthCareOrganizationRevenue",
        "RegulatedAndUnregulatedOperatingRevenue", "RegulatedOperatingRevenue",
        "ElectricUtilityRevenue", "ContractsRevenue", "RevenueMineralSales",
        "RealEstateRevenueNet", "HomeBuildingRevenue", "FoodAndBeverageRevenue",
        # Operating cash flow and net income under their other names
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
        # Operating income stand-in for companies that never tag it: pre-tax income + interest
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "InterestExpense", "InterestExpenseDebt", "InterestAndDebtExpense",
        # Debt
        "DebtAndCapitalLeaseObligations", "DebtLongtermAndShorttermCombinedAmount",
        "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent",
        "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "DebtCurrent",
        "CapitalLeaseObligations", "CapitalLeaseObligationsCurrent", "CapitalLeaseObligationsNoncurrent",
        "LongTermLineOfCredit", "LineOfCredit", "LinesOfCreditCurrent",
        "LineOfCreditFacilityAmountOutstanding",
        "NotesPayable", "NotesPayableCurrent", "LongTermNotesPayable",
        "ConvertibleNotesPayable", "ConvertibleNotesPayableCurrent", "ConvertibleLongTermNotesPayable",
        "ConvertibleDebt", "ConvertibleDebtNoncurrent",
        "SeniorNotes", "SeniorLongTermNotes", "CommercialPaper",
        "SecuredDebt", "UnsecuredDebt", "SecuredLongTermDebt", "UnsecuredLongTermDebt",
        "OtherLongTermDebt", "OtherLongTermDebtNoncurrent",
        "LoansPayable", "LongTermLoansPayable", "NotesAndLoansPayable",
        "SubordinatedDebt", "DebtInstrumentCarryingAmount", "OtherBorrowings",
        # Earnings per share: gives a share count (net income / EPS) for companies such as Visa whose cover page
        # lists several share classes, which the SEC's bulk file leaves out (added 30 Dec 2026)
        "EarningsPerShareDiluted", "EarningsPerShareBasic",
        # Cash and short-term investments reported as one figure
        "CashCashEquivalentsAndShortTermInvestments",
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


# --- Share counts for companies with more than one share class ------------------
#
# SEC's companyfacts file only carries facts without dimensions. A company with
# Class A and Class B shares reports its cover-page share count per class (a
# dimension), so companyfacts has no current count for it at all. For those
# companies we read the cover page of the latest 10-K/10-Q with edgartools and
# add up the classes.

def sum_cover_shares(facts: list[dict]):
    """Total shares outstanding from one filing's XBRL facts (edgartools dicts).

    Uses the latest date given. If counts are given per share class, adds the
    classes; otherwise takes the single total. Returns (total, date) or None.
    """
    from datetime import date as _date

    rows = []
    for f in facts:
        concept = str(f.get("concept", "")).replace("_", ":")
        if not concept.endswith("EntityCommonStockSharesOutstanding"):
            continue
        when = f.get("period_instant") or f.get("period_end")
        value = f.get("numeric_value", f.get("value"))
        if when is None or value in (None, ""):
            continue
        when = when if isinstance(when, _date) else _date.fromisoformat(str(when)[:10])
        dims = tuple(sorted((k, str(v)) for k, v in f.items() if k.startswith("dim_") and v))
        rows.append((when, dims, _to_decimal(value)))
    if not rows:
        return None
    latest = max(r[0] for r in rows)
    on_date = {(dims): v for when, dims, v in rows if when == latest}   # dedupe repeats
    per_class = [v for dims, v in on_date.items() if dims]
    total = sum(per_class, Decimal(0)) if per_class else on_date.get(())
    return (total, latest) if total is not None else None


def cover_page_shares(cik: int):
    """(total shares, as-of date, filing date, accession, form) from the latest
    annual or quarterly report, or None. Needs SEC access (edgar.set_identity)."""
    from edgar import Company

    filings = Company(cik).get_filings(form=["10-K", "10-Q", "20-F", "40-F"], amendments=False)
    filing = filings.latest() if filings is not None else None
    if filing is None:
        return None
    xbrl = filing.xbrl()
    if xbrl is None:
        return None
    got = sum_cover_shares(xbrl.facts.get_facts())
    if got is None:
        return None
    total, when = got
    filed = filing.filing_date
    if not isinstance(filed, date):
        filed = date.fromisoformat(str(filed)[:10])
    return total, when, filed, filing.accession_no, filing.form
