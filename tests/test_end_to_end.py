"""Run the real command line on SEC-shaped files laid out the way edgartools saves them."""

import json
from datetime import date

import pytest

from quantin import cli, edgar_source, store
from tests.factories import balance_sheet, companyfacts, fact, merge

M = 1_000_000


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    facts = tmp_path / "data" / "edgar" / "companyfacts"
    facts.mkdir(parents=True)
    rev = {"Revenues": {"USD": [fact(30 * M, "2023-12-31", "2024-03-01", "k", start="2023-01-01")]}}
    cheap_us, cheap_dei = balance_sheet("2024-03-31", "2024-05-10", "q1", form="10-Q",
                                        current_assets=100 * M, liabilities=20 * M,
                                        cash=60 * M, shares=10 * M)
    fair_us, fair_dei = balance_sheet("2024-03-31", "2024-05-10", "q2", form="10-Q",
                                      current_assets=50 * M, liabilities=40 * M,
                                      cash=5 * M, shares=10 * M)
    (facts / "CIK0000000001.json").write_text(
        json.dumps(companyfacts(1, merge(cheap_us, rev), cheap_dei, "Cheap Co")))
    (facts / "CIK0000000002.json").write_text(
        json.dumps(companyfacts(2, merge(fair_us, rev), fair_dei, "Fair Co")))
    (tmp_path / "prices.csv").write_text(
        "ticker,price,avg_daily_dollar_volume\nCHP,5,400000\nFAIR,20,900000\n")

    # Stand in for edgartools' ticker list with our two made-up tickers.
    def fake_tickers(con):
        return store.load_tickers_exchange(con, {
            "fields": ["cik", "name", "ticker", "exchange"],
            "data": [[1, "Cheap Co", "CHP", "Nasdaq"], [2, "Fair Co", "FAIR", "NYSE"]]})
    monkeypatch.setattr(edgar_source, "load_tickers", fake_tickers)
    return tmp_path


def test_load_and_screen_from_files(workspace):
    cli.main(["load"])
    cli.main(["screen", "--as-of", "2024-06-01", "--prices", "prices.csv", "--top", "5"])

    table = (workspace / "output" / "screen-2024-06-01.md").read_text()
    assert "Cheap Co" in table and "Fair Co" not in table
    case = (workspace / "output" / "cases" / "2024-06-01-CHP.md").read_text()
    assert "**$80.00M**" in case            # NCAV = 100 - 20
    assert "$8.0000 per share" in case
    assert "## 6. The thesis" in case

    con = store.connect(workspace / "quantin.duckdb")
    assert con.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0
    assert con.execute("SELECT tickers FROM companies WHERE cik = 1").fetchone()[0] == "CHP"


def test_candidates_only_positive_ncav_or_cash(workspace):
    cli.main(["load"])
    con = store.connect(workspace / "quantin.duckdb")
    assert cli.candidates(con, date(2024, 6, 1)) == ["CHP", "FAIR"]


def test_download_needs_identity(workspace):
    with pytest.raises(SystemExit, match="SEC contact"):
        cli.main(["download", "--refresh"])
