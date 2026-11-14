"""Run the real command line on SEC-shaped files: load the zip, screen, write outputs."""

import json
import zipfile
from datetime import date

from quantin import cli, store
from tests.factories import balance_sheet, companyfacts, fact, merge

M = 1_000_000


def _write_inputs(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    rev = {"Revenues": {"USD": [fact(30 * M, "2023-12-31", "2024-03-01", "k", start="2023-01-01")]}}
    cheap_us, cheap_dei = balance_sheet("2024-03-31", "2024-05-10", "q1", form="10-Q",
                                        current_assets=100 * M, liabilities=20 * M,
                                        cash=60 * M, shares=10 * M)
    fair_us, fair_dei = balance_sheet("2024-03-31", "2024-05-10", "q2", form="10-Q",
                                      current_assets=50 * M, liabilities=40 * M,
                                      cash=5 * M, shares=10 * M)
    with zipfile.ZipFile(data / "companyfacts.zip", "w") as z:
        z.writestr("CIK0000000001.json", json.dumps(companyfacts(1, merge(cheap_us, rev), cheap_dei, "Cheap Co")))
        z.writestr("CIK0000000002.json", json.dumps(companyfacts(2, merge(fair_us, rev), fair_dei, "Fair Co")))
    (data / "company_tickers_exchange.json").write_text(json.dumps({
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [[1, "Cheap Co", "CHP", "NASDAQ"], [2, "Fair Co", "FAIR", "NYSE"]]}))
    (tmp_path / "prices.csv").write_text(
        "ticker,price,avg_daily_dollar_volume\nCHP,5,400000\nFAIR,20,900000\n")


def test_load_and_screen_from_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_inputs(tmp_path)
    cli.main(["load"])
    cli.main(["screen", "--as-of", "2024-06-01", "--prices", "prices.csv", "--top", "5"])

    table = (tmp_path / "output" / "screen-2024-06-01.md").read_text()
    assert "Cheap Co" in table and "Fair Co" not in table
    case = (tmp_path / "output" / "cases" / "2024-06-01-CHP.md").read_text()
    assert "**$80.00M**" in case            # NCAV = 100 - 20
    assert "$8.0000 per share" in case
    assert "five sentences" in case

    con = store.connect(tmp_path / "quantin.duckdb")
    assert con.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0
    assert con.execute("SELECT tickers FROM companies WHERE cik = 1").fetchone()[0] == "CHP"


def test_candidates_only_positive_ncav_or_cash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_inputs(tmp_path)
    cli.main(["load"])
    con = store.connect(tmp_path / "quantin.duckdb")
    # Fair Co: NCAV 10M, net cash 5M -> still a candidate for pricing; both qualify
    assert cli.candidates(con, date(2024, 6, 1)) == ["CHP", "FAIR"]
