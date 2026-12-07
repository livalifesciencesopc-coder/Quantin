"""Balance-sheet measures for one company as of one date.

All arithmetic is Decimal. Every number keeps a note of where it came from,
so a case file can show its working and a human can check it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from . import store

ZERO = Decimal(0)
# Quantin's own fact: cover-page shares summed over every share class.
ALL_CLASSES_TAG = "SharesOutstandingAllClasses"
# A share count may be at most this much older than the balance sheet.
SHARES_MAX_LAG_DAYS = 31

CASH_TAGS = ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
             "Cash"]
STI_TAGS = ["ShortTermInvestments", "MarketableSecuritiesCurrent",
            "AvailableForSaleSecuritiesDebtSecuritiesCurrent"]
EQUITY_INCL_MINORITY = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"]


@dataclass
class Measures:
    cik: int
    as_of: date
    period_end: date | None = None        # balance-sheet date used
    filed: date | None = None             # when that balance sheet was filed
    current_assets: Decimal | None = None
    liabilities: Decimal | None = None
    preferred: Decimal = ZERO
    cash: Decimal | None = None
    short_term_investments: Decimal = ZERO
    debt: Decimal = ZERO
    shares: Decimal | None = None
    shares_2y_ago: Decimal | None = None
    shares_stale_since: date | None = None
    operating_cash_flow_fy: Decimal | None = None
    revenue_fy: Decimal | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ncav(self) -> Decimal | None:
        """Net current asset value: current assets - all liabilities - preferred."""
        if self.current_assets is None or self.liabilities is None:
            return None
        return self.current_assets - self.liabilities - self.preferred

    @property
    def net_cash(self) -> Decimal | None:
        if self.cash is None:
            return None
        return self.cash + self.short_term_investments - self.debt

    @property
    def cash_burn(self) -> Decimal:
        """Annual cash burn as a positive number; zero if cash flow is positive or unknown."""
        if self.operating_cash_flow_fy is None or self.operating_cash_flow_fy >= 0:
            return ZERO
        return -self.operating_cash_flow_fy

    @property
    def dilution_2y(self) -> Decimal | None:
        if not self.shares or not self.shares_2y_ago:
            return None
        return self.shares / self.shares_2y_ago - 1


def _first(con, cik, tags, as_of, period_end, unit="USD"):
    for t in tags:
        r = store.latest_instant(con, cik, t, as_of, unit=unit, period_end=period_end)
        if r is not None:
            return t, r[0]
    return None, None


def compute(con, cik: int, as_of: date) -> Measures:
    m = Measures(cik=cik, as_of=as_of)

    anchor = store.latest_instant(con, cik, "AssetsCurrent", as_of)
    if anchor is None:
        m.notes.append("no current assets reported; skipped")
        return m
    m.current_assets, m.period_end, m.filed = anchor[0], anchor[1], anchor[2]
    pe = m.period_end  # every balance-sheet item must come from this same date

    # Liabilities, with a fallback for filers that don't report the total.
    tag, v = _first(con, cik, ["Liabilities"], as_of, pe)
    if v is not None:
        m.liabilities = v
    else:
        _, total = _first(con, cik, ["LiabilitiesAndStockholdersEquity"], as_of, pe)
        _, eq = _first(con, cik, [EQUITY_INCL_MINORITY], as_of, pe)
        if eq is None:
            _, eq_parent = _first(con, cik, ["StockholdersEquity"], as_of, pe)
            _, minority = _first(con, cik, ["MinorityInterest"], as_of, pe)
            if eq_parent is not None:
                eq = eq_parent + (minority or ZERO)
                if minority is None:
                    m.notes.append("liabilities derived assuming no minority interest")
        if total is not None and eq is not None:
            m.liabilities = total - eq
            m.notes.append("liabilities derived as total liabilities+equity minus equity")
        else:
            m.notes.append("total liabilities not reported")

    _, pref = _first(con, cik, ["PreferredStockValue"], as_of, pe)
    m.preferred = pref or ZERO

    tag, m.cash = _first(con, cik, CASH_TAGS, as_of, pe)
    if tag and tag != CASH_TAGS[0]:
        m.notes.append(f"cash from {tag}")
    _, sti = _first(con, cik, STI_TAGS, as_of, pe)
    m.short_term_investments = sti or ZERO

    # Debt: prefer the reported total; otherwise add the pieces.
    _, total_debt = _first(con, cik, ["LongTermDebt"], as_of, pe)
    if total_debt is not None:
        m.debt = total_debt
    else:
        parts = [_first(con, cik, [t], as_of, pe)[1] for t in
                 ("LongTermDebtCurrent", "LongTermDebtNoncurrent")]
        m.debt = sum((p for p in parts if p is not None), ZERO)
    _, short_borrow = _first(con, cik, ["ShortTermBorrowings"], as_of, pe)
    m.debt += short_borrow or ZERO

    # Shares: take the freshest of the cover-page count (dei), Quantin's own
    # all-classes count (summed from the filing's XBRL for companies with more
    # than one share class), and the balance-sheet count. SEC's companyfacts
    # leaves out per-class cover-page counts, so a dual-class company can have
    # only a years-old single number there. A count older than the balance
    # sheet is not used: a wrong share count makes the market value wrong.
    options = []
    for tag, tax, note in (("EntityCommonStockSharesOutstanding", "dei", None),
                           (ALL_CLASSES_TAG, "quantin", "shares summed across share classes"),
                           ("CommonStockSharesOutstanding", None, "shares from balance sheet, not cover page")):
        r = store.latest_instant(con, cik, tag, as_of, unit="shares", taxonomy=tax)
        if r is not None:
            options.append((r[1], tag != ALL_CLASSES_TAG, r, note))
    if options:
        # Freshest date wins; on a tie the all-classes sum wins.
        _, _, r, note = max(options, key=lambda o: (o[0], not o[1]))
        if r[1] < pe - timedelta(days=SHARES_MAX_LAG_DAYS):
            m.shares_stale_since = r[1]
            m.notes.append(f"share count is from {r[1]}, older than the balance sheet; "
                           "often means several share classes")
        else:
            m.shares = r[0]
            if note:
                m.notes.append(note)
            past = store.instant_on_or_before(con, cik, "EntityCommonStockSharesOutstanding", as_of,
                                              r[1] - timedelta(days=700), "shares")
            if past is not None and r[1] - past[1] <= timedelta(days=800):
                m.shares_2y_ago = past[0]
    else:
        m.notes.append("no share count reported")

    ocf = store.latest_annual_duration(con, cik, "NetCashProvidedByUsedInOperatingActivities", as_of)
    if ocf is not None:
        m.operating_cash_flow_fy = ocf[0]
    for t in REVENUE_TAGS:
        rev = store.latest_annual_duration(con, cik, t, as_of)
        if rev is not None:
            m.revenue_fy = rev[0]
            break
    return m
