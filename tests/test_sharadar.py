"""Sharadar prices: conversion, CIK mapping, point-in-time quotes, outcomes with delistings."""
import shutil
import zipfile
from datetime import date

import duckdb
import pytest

from quantin import sharadar

TICKERS = """table,permaticker,ticker,name,exchange,isdelisted,category,cusips,siccode,sicsector,sicindustry,figi,famaindustry,sector,industry,scalemarketcap,scalerevenue,relatedtickers,currency,location,lastupdated,firstadded,firstpricedate,lastpricedate,firstquarter,lastquarter,secfilings,companysite
SEP,1,OLDCO,OLD CO,NYSE,Y,Domestic Common Stock,1,3571,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,2012-06-29,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000042,
SEP,2,OLDCO-P,OLD CO PFD,NYSE,Y,Domestic Preferred Stock,2,3571,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,2012-06-29,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000042,
SEP,3,TWO-B,TWO CLASS B,NYSE,N,Domestic Common Stock Secondary Class,3,2711,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000077,
SEP,4,TWO-A,TWO CLASS A,NYSE,N,Domestic Common Stock Primary Class,4,2711,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000077,
SFP,5,FUND,SOME FUND,NYSE,N,ETF,5,,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000099,
SEP,6,BUST,BUST INC,NASDAQ,Y,Domestic Common Stock,6,3571,,,,,,,,,,USD,,2026-01-01,2000-01-01,2000-01-03,2011-03-15,,,https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000055,
"""

ACTIONS = """date,action,ticker,name,value,contraticker,contraname
2012-07-02,acquisitioncash,OLDCO,OLD CO,12.5,BIGCO,BIG CO
2012-07-02,delisted,OLDCO,OLD CO,,N/A,N/A
2011-03-20,delisted,BUST,BUST INC,,N/A,N/A
2011-03-20,bankruptcyliquidation,BUST,BUST INC,,N/A,N/A
"""


def _stocks():
    rows = ["ticker,date,open,high,low,close,volume,closeadj,closeunadj,lastupdated"]
    # OLDCO trades 2010-01-04..2012-06-29; a 2-for-1 split in 2011 means close != closeunadj before it.
    rows += [
        "OLDCO,2010-01-04,10,10,10,5,1000,4,10,2026-01-01",
        "OLDCO,2010-01-05,11,11,11,5.5,2000,4.4,11,2026-01-01",
        "OLDCO,2011-06-30,6,6,6,6,3000,5.6,6,2026-01-01",
        "OLDCO,2012-06-29,12.4,12.4,12.4,12.4,500,12.4,12.4,2026-01-01",
        "BUST,2010-01-04,3,3,3,3,100,3,3,2026-01-01",
        "BUST,2011-03-15,0.2,0.2,0.2,0.2,100,0.2,0.2,2026-01-01",
        "TWO-A,2010-01-04,20,20,20,20,100,20,20,2026-01-01",
        "TWO-B,2010-01-04,19,19,19,19,100,19,19,2026-01-01",
    ]
    return "\n".join(rows) + "\n"


@pytest.fixture
def sdir(tmp_path, monkeypatch):
    monkeypatch.setattr(sharadar, "MIN_STOCKS", 1)          # the made-up list is tiny; the real one has 21,000
    if not shutil.which("unzip"):
        pytest.skip("unzip not installed")
    d = tmp_path / "sharadar"
    d.mkdir()
    for name, text in (("tickers", TICKERS), ("actions", ACTIONS), ("stocks", _stocks())):
        with zipfile.ZipFile(d / f"{name}_full.zip", "w") as z:
            z.writestr(f"{name}.csv", text)
    counts = sharadar.convert(d)
    assert counts == {"tickers": 6, "actions": 4, "stocks": 8}
    assert sharadar.convert(d) == {"tickers": -1, "actions": -1, "stocks": -1}   # up to date: skipped
    return d


@pytest.fixture
def con(sdir):
    c = duckdb.connect()
    sharadar.register(c, sdir)
    return c


def test_tickers_view_is_stocks_only_with_cik(con):
    rows = con.execute("SELECT ticker, cik, delisted FROM sharadar_tickers ORDER BY ticker").fetchall()
    assert rows == [("BUST", 55, True), ("OLDCO", 42, True), ("OLDCO-P", 42, True),
                    ("TWO-A", 77, False), ("TWO-B", 77, False)]


def test_security_for_picks_common_primary_and_respects_dates(con):
    assert sharadar.security_for(con, 42, date(2011, 1, 1)) == "OLDCO"       # not the preferred
    assert sharadar.security_for(con, 77, date(2011, 1, 1)) == "TWO-A"       # primary class
    assert sharadar.security_for(con, 42, date(2015, 1, 1)) is None          # long gone
    assert sharadar.security_for(con, 42, date(1999, 1, 1)) is None          # not yet listed


def test_quote_is_point_in_time_and_unadjusted(con):
    q = sharadar.quote(con, "OLDCO", date(2010, 1, 6))
    assert q.date == date(2010, 1, 5) and q.price == 11        # traded price, not split-adjusted
    assert q.avg_dollar_volume == pytest.approx((10 * 1000 + 11 * 2000) / 2)
    assert sharadar.quote(con, "OLDCO", date(2010, 1, 4)).price == 10   # same day: that close
    assert sharadar.quote(con, "OLDCO", date(2010, 1, 3)) is None       # nothing on or before
    assert sharadar.quote(con, "OLDCO", date(2010, 3, 1)) is None       # stale: >10 days old


def test_outcome_acquired(con):
    o = sharadar.outcome(con, "OLDCO", date(2010, 1, 4), date(2013, 1, 1))
    assert o.total_return == pytest.approx(12.4 / 4 - 1)
    assert o.stopped_trading and o.end == date(2012, 6, 29)
    assert (o.exit_action, o.exit_reason, o.exit_value) == ("acquisitioncash", "acquired", 12.5)


def test_outcome_bankrupt_prefers_specific_reason(con):
    o = sharadar.outcome(con, "BUST", date(2010, 1, 4), date(2012, 1, 4))
    assert o.total_return == pytest.approx(0.2 / 3 - 1)
    assert o.exit_reason == "bankruptcy or liquidation"


def test_outcome_still_trading_has_no_exit(con):
    o = sharadar.outcome(con, "OLDCO", date(2010, 1, 4), date(2011, 7, 1))
    assert not o.stopped_trading and o.exit_reason is None
    assert o.total_return == pytest.approx(5.6 / 4 - 1)
    assert sharadar.outcome(con, "OLDCO", date(1999, 1, 1), date(2011, 1, 1)) is None


def test_register_needs_converted_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        sharadar.register(duckdb.connect(), tmp_path)
