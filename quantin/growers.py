"""The fast-grower list: US companies worth $1-20bn that fit the profile most future giants had before they got big.

Profile: sales up 15%+ a year over three years, return on capital 20%+, operating profit and operating cash flow positive.
Not banks, property or biotech. The profile is a reading list, not a buy signal: in our tests 4% of such companies rose
five-fold in five years (2% of all companies that size) and only 36% beat the S&P 500. Judgment has to do the rest, so each
company is read once by the council (or by hand) and the verdict stays in desk/candidates.csv.

New names join after every accounts update; nobody is removed, so the record of what we passed on stays.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .watch.nightly import CAND_FIELDS

FILE = Path("desk/candidates.csv")
SMALL, LARGE, GROWTH, ROC = 1.0, 20.0, 0.15, 0.20           # market value in $bn; yearly sales growth; return on capital


def profile(end: str | None = None) -> pd.DataFrame:
    """Every company that fits today, best growth first. Uses only accounts public by the last price date."""
    from . import topup
    con = duckdb.connect(); con.execute("SET memory_limit='1500MB'; SET preserve_insertion_order=false")
    T = pd.Timestamp(end or con.execute("SELECT max(date) FROM 'data/sharadar/stocks.parquet'").fetchone()[0])
    tk = con.execute("""SELECT ticker, name, sector, industry, siccode sic, TRY_CAST(regexp_extract(secfilings,'CIK=(\\d+)',1) AS BIGINT) cik FROM 'data/sharadar/tickers.parquet'
      WHERE "table"='SEP' AND category ILIKE 'Domestic Common%' AND lastpricedate >= ? QUALIFY row_number() OVER (PARTITION BY cik ORDER BY CASE WHEN category ILIKE '%Primary%' THEN 0 WHEN category ILIKE '%Secondary%' THEN 2 ELSE 1 END, ticker)=1""", [T - pd.Timedelta(days=10)]).df()
    con.register("tk", tk)
    px = con.execute(f"""SELECT s.ticker, arg_max(closeunadj, date) px, arg_max(closeadj, date) adj, max(closeadj) hi, median(close*volume) FILTER (WHERE date > DATE '{T.date()}' - 91) adv
      FROM ({topup.union_sql('ticker, date, close, closeunadj, closeadj, volume')}) s JOIN tk USING (ticker) WHERE date > DATE '{T.date()}' - 366 AND date <= DATE '{T.date()}' AND closeadj > 0 GROUP BY 1""").df()
    pan = con.execute("""SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ocf, rev, debt, cash, equity, shares FROM read_csv_auto('data/earnings_panel.csv')
      WHERE decided::DATE <= ? QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""", [T]).df()
    pan["fy_end"] = pd.to_datetime(pan.fy_end); pan["decided"] = pd.to_datetime(pan.decided); pan = pan.sort_values(["cik", "fy_end"]); pan["k"] = pan.groupby("cik").cumcount(ascending=False)
    P = {c: pan[pan.k < 4].pivot(index="cik", columns="k", values=c) for c in ("fy_end", "decided", "ebit", "ocf", "rev", "debt", "cash", "equity", "shares")}; fy = P["fy_end"][0]; fresh = fy >= T - pd.Timedelta(days=456)
    def lag(c, k=0): s = P[c][k]; return (s.where(((fy - P["fy_end"][k]).dt.days - 365.25 * k).abs() <= 70) if k else s).where(fresh)
    x = pd.DataFrame({"fy": fy, "decided": P["decided"][0], "ebit": lag("ebit"), "ocf": lag("ocf"), "rev": lag("rev"), "rev1": lag("rev", 1), "rev3": lag("rev", 3), "debt": lag("debt").fillna(0), "cash": lag("cash").fillna(0), "equity": lag("equity"), "shares": lag("shares")}).reset_index()
    cap = x.equity + x.debt - x.cash; x["roc"] = np.where(cap > 0, x.ebit / cap, np.where(x.ebit > 0, 9.99, -9.99)); x["g3"] = (x.rev / x.rev3) ** (1 / 3) - 1; x["g1"] = x.rev / x.rev1 - 1
    d = tk.merge(px, on="ticker").merge(x, on="cik")
    sp = con.execute("SELECT ticker, date, value FROM 'data/sharadar/actions.parquet' WHERE action='split' AND value > 0 AND value <> 1 AND date >= ?", [T - pd.Timedelta(days=550)]).df(); sp["date"] = pd.to_datetime(sp.date)
    split = [float(np.prod(sp[(sp.ticker == t) & (sp.date > a) & (sp.date <= T)].value)) if t in set(sp.ticker) else 1.0 for t, a in zip(d.ticker, d.decided)]
    d["mcap"] = d.px * d.shares * split / 1e9; d["high"] = d.adj / d.hi; d["ev_ebit"] = (d.mcap * 1e9 + d.debt - d.cash) / d.ebit
    skip = d.sic.between(6000, 6799) | d.sector.isin(["Financial Services", "Real Estate"]) | d.industry.fillna("").str.contains("Biotech")
    ok = ~skip & d.mcap.between(SMALL, LARGE, inclusive="left") & (d.adv >= 1e5) & (d.px >= 1) & (d.g3 >= GROWTH) & (d.roc >= ROC) & (d.ebit > 0) & (d.ocf > 0)
    return d[ok].sort_values("g3", ascending=False).reset_index(drop=True)


def _row(r, today: str) -> dict:
    p = lambda v: "" if pd.isna(v) else f"{v:.0%}"
    return dict(ticker=r.ticker, company=str(r["name"]).title().strip(), added=today, status="unread", note="", business=r.industry or "", market_value_bn=f"{r.mcap:.1f}", sales_growth_3y=p(r.g3), sales_growth_1y=p(r.g1),
                return_on_capital=p(r.roc) if r.roc < 5 else "over 500% (almost no capital)", price_to_operating_profit=f"{r.ev_ebit:.0f}", price_against_12m_high=p(r.high), accounts_to=str(r.fy)[:10])


def update(end: str | None = None, today: str | None = None) -> list[str]:
    """Refresh the numbers, keep every verdict, add new names as unread. Returns the new names."""
    today = today or date.today().isoformat(); old = {r["ticker"]: r for r in csv.DictReader(open(FILE))} if FILE.exists() else {}; fit = profile(end)
    if len(fit) < 10: raise RuntimeError(f"only {len(fit)} companies fit the profile; something is wrong with the data, kept the old list")
    now = {r.ticker: _row(r, today) for _, r in fit.iterrows()}; new = [t for t in now if t not in old]
    rows = [{**now.get(t, {}), **{k: v for k, v in r.items() if t not in now or k in ("company", "added", "status", "note")}} for t, r in old.items()] + [now[t] for t in new]
    size = lambda r: float((r.get("sales_growth_3y") or "0%").strip("%")); rank = {"call": 0, "watch": 1, "pass": 2, "unread": 3}
    rows.sort(key=lambda r: (rank.get(r["status"], 4), -size(r)))
    with open(FILE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAND_FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    return new
