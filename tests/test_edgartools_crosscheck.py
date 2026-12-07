"""edgartools must give exactly the facts a direct read of the SEC file gives.

The direct parser (store.parse_companyfacts) is kept only as this check.
If an edgartools upgrade drops, rounds or re-dates a fact, this fails.
"""

import json
from decimal import Decimal

from quantin import edgar_source, store
from tests.factories import balance_sheet, companyfacts, fact, merge

M = 1_000_000


def tricky_doc():
    us, dei = balance_sheet("2024-03-31", "2024-05-10", "q1", form="10-Q",
                            current_assets=100 * M, liabilities=20 * M, cash=60 * M, shares=10 * M)
    us = merge(us, {
        # comparative column repeated in a later filing
        "AssetsCurrent": {"USD": [fact(90 * M, "2023-12-31", "2024-03-01", "k"),
                                  fact(90 * M, "2023-12-31", "2024-05-10", "q1", "10-Q")]},
        # restatement of the same period
        "Liabilities": {"USD": [fact(25 * M, "2024-03-31", "2024-08-01", "q1a", "10-Q/A")]},
        # flow with a start date, negative value
        "NetCashProvidedByUsedInOperatingActivities": {"USD": [
            fact(-5 * M, "2023-12-31", "2024-03-01", "k", start="2023-01-01")]},
        # unpadded dates
        "Revenues": {"USD": [fact(30 * M, "2023-12-31", "2024-3-1", "k", start="2023-1-1")]},
        # decimal values that a float would mangle
        "EarningsPerShareBasic": {"USD/shares": [fact(0.1, "2023-12-31", "2024-03-01", "k",
                                                      start="2023-01-01")]},
    })
    # round-trip through JSON text with Decimal parsing, as the loader does
    return json.loads(json.dumps(companyfacts(5, us, dei), default=str), parse_float=Decimal)


def _key(f):
    unit = {"USD/shares": "USD per share", "pure": "number"}.get(f.unit, f.unit)
    return (f.cik, f.taxonomy, f.tag, unit, f.period_start, f.period_end, f.value,
            f.form, f.accession, f.filed)


def test_edgartools_matches_direct_read():
    doc = tricky_doc()
    direct = sorted(map(_key, store.parse_companyfacts(doc)), key=str)
    via_edgar = sorted(map(_key, edgar_source.facts_from_doc(doc)), key=str)
    assert via_edgar == direct
    assert len(direct) == 10   # 4 balance-sheet + 2 comparatives + restatement + OCF + revenue + EPS


def test_values_stay_exact_through_edgartools():
    facts = list(edgar_source.facts_from_doc(tricky_doc()))
    eps = next(f for f in facts if f.tag == "EarningsPerShareBasic")
    assert eps.value == Decimal("0.1")
    assert all(isinstance(f.value, Decimal) for f in facts)


def test_loading_via_edgartools_then_screen_queries(tmp_path):
    con = store.connect(":memory:")
    edgar_source.load_doc(con, tricky_doc())
    from datetime import date
    # before the 10-Q/A restatement: original liabilities; after: restated
    assert store.latest_instant(con, 5, "Liabilities", date(2024, 6, 1))[0] == 20 * M
    assert store.latest_instant(con, 5, "Liabilities", date(2024, 8, 2))[0] == 25 * M


def test_bundled_ticker_list_loads():
    con = store.connect(":memory:")
    n = edgar_source.load_tickers(con)
    assert n > 5000
    assert "AAPL" in con.execute("SELECT tickers FROM companies WHERE cik = 320193").fetchone()[0]


def test_prune_keeps_needed_tags_only():
    doc = tricky_doc()
    kept = edgar_source.prune(doc)["facts"]
    assert "EarningsPerShareBasic" not in kept["us-gaap"]
    assert {"AssetsCurrent", "Liabilities", "Revenues"} <= set(kept["us-gaap"])
    assert "EntityCommonStockSharesOutstanding" in kept["dei"]


def test_every_tag_the_code_uses_is_loaded():
    """If someone adds a tag to measures.py but not to NEEDED_TAGS, it would silently read nothing."""
    import re
    from pathlib import Path
    import quantin
    src = "".join((Path(quantin.__file__).parent / f).read_text() for f in ("measures.py", "screen.py"))
    used = {t for t in re.findall(r'"([A-Z][A-Za-z]{12,})"', src)}
    needed = edgar_source.NEEDED_TAGS["us-gaap"] | edgar_source.NEEDED_TAGS["dei"]
    from quantin import measures
    assert used - needed == {measures.ALL_CLASSES_TAG}   # Quantin's own fact, not an SEC tag
