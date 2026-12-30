"""Core rule v6, frozen on 2 Dec 2026 (see quantin/core_v6_frozen.json and plan/core-v6-rules.md).

The rule, in words:
  1. Look at the 100 largest US-listed non-financial companies by market value
     (no biotech, no capital-heavy industries).
  2. A company qualifies when its return on capital (operating profit / (equity + debt - cash))
     has been 30% or more in each of the last five years, it is profitable now, three-year cash
     flow from operations is at least three-year net income, and debt minus cash is at most
     twice operating profit.
  3. At each check (31 March, 30 September) every qualifying company joins the basket.
  4. Holdings are weighted by market value.
  5. A holding is sold only after failing the entry test at four checks in a row. It does not
     count as failing while sales grow, cash flow from operations is at least last year's and
     debt is within the limit (the "gamble rule").

Inputs (all point-in-time: only what was public on each check date):
  data/earnings_panel.csv            yearly accounts with the date each became public
  data/sandbox_v4/<date>/key.csv     companies and market values at each check (build_screen.py)
  data/sandbox_v4/<date>/screen.csv  sector, size and sales growth at each check
  data/sharadar/tickers.parquet      industry and SIC codes
  data/_work/px_v3.parquet           daily prices for the checks
  data/_work/monthly_sep.parquet     monthly dollar volume (market-value sanity test)
  data/_work/px_live.parquet         daily prices for daily valuation (Sharadar; free Yahoo prices for days it doesn't cover)

These numbers must not be changed. tests/test_core.py fails if they are.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

FROZEN_FILE = Path(__file__).with_name("core_v6_frozen.json")
FROZEN = json.loads(FROZEN_FILE.read_text())
SCREENS = Path("data/sandbox_v4")
PRICES = "data/_work/px_live.parquet" if Path("data/_work/px_live.parquet").exists() else "data/_work/px_v3.parquet"  # rebuilt by `quantin refresh`
CAPITAL = ["Steel", "Aluminum", "Copper", "Gold", "Other Industrial Metals & Mining", "Other Precious Metals & Mining",
           "Coking Coal", "Thermal Coal", "Uranium", "Industrial Metals & Minerals", "Chemicals", "Auto Manufacturers",
           "Airlines", "Marine Shipping", "Paper & Paper Products", "Agricultural Inputs", "Farm Products",
           "Farm & Heavy Construction Machinery", "Furnishings Fixtures & Appliances", "Textile Manufacturing"]
FIRST_CHECK = "2012-03-31"
PANEL = "data/earnings_panel.csv"
FIX_FROM = "2027-01-01"      # data fixes found after the freeze apply from the next check on, so past results stay exactly as recorded


def check_dates(end: str) -> list[str]:
    """Every 31 March / 30 September check from 2012 up to `end` that has a screen built."""
    out = []
    for y in range(2012, int(end[:4]) + 1):
        for md in ("03-31", "09-30"):
            d = f"{y}-{md}"
            if FIRST_CHECK <= d < end and (SCREENS / d / "key.csv").exists():
                out.append(d)
    return out


def _connect(end: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, debt, cash cashbal,
      CASE WHEN equity IS NULL OR ebit IS NULL THEN NULL
           WHEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN ebit / (coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0))
           WHEN ebit > 0 THEN 9.99 ELSE -9.99 END rocx,
      CASE WHEN equity IS NOT NULL AND coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0
           THEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) END ic
      FROM read_csv_auto('{PANEL}') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
    con.execute(f"""CREATE TABLE px AS SELECT ticker, date, closeadj c FROM '{PRICES}'
      WHERE date >= DATE '2012-03-01' AND date <= DATE '{end}' AND closeadj > 0""")
    return con


def _tickers(con) -> pd.DataFrame:
    tk = con.execute("""SELECT ticker, industry, sector tsector, try_cast(siccode AS INTEGER) sic,
        try_cast(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) link FROM 'data/sharadar/tickers.parquet'
      WHERE "table"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1""").df()
    if len(tk) < 15_000:             # without industries the rule would silently buy excluded industries
        raise RuntimeError(f"tickers.parquet lists only {len(tk):,} stocks; industry data is missing, so the rule can't run")
    return tk


def companies(con, tk: pd.DataFrame, D: str) -> pd.DataFrame:
    """Every company in the screen on check date D, with its accounts as public on D."""
    root = SCREENS / D
    key = pd.read_csv(root / "key.csv"); scr = pd.read_csv(root / "screen.csv")
    k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "op_margin"]], on="id")
    p = con.execute(f"""SELECT * FROM (SELECT *, rocx roc, lag(rocx,1) OVER w r1, lag(rocx,2) OVER w r2, lag(rocx,3) OVER w r3, lag(rocx,4) OVER w r4,
        lag(ebit,1) OVER w e1, lag(ni,1) OVER w n1, lag(ni,2) OVER w n2, lag(ocf,1) OVER w o1, lag(ocf,2) OVER w o2,
        lag(fy_end,1) OVER w fy1, lag(fy_end,2) OVER w fy2, lag(fy_end,3) OVER w fy3, lag(fy_end,4) OVER w fy4,
        row_number() OVER (PARTITION BY cik ORDER BY fy_end DESC) rn
        FROM (SELECT * FROM pan WHERE decided <= DATE '{D}') WINDOW w AS (PARTITION BY cik ORDER BY fy_end)) WHERE rn = 1""").df()
    days = lambda a: (pd.to_datetime(p.fy_end) - pd.to_datetime(p[a])).dt.days
    # a prior year only counts if it really is one, two, three or four years earlier
    p.loc[~days("fy3").between(1000, 1190), ["r3"]] = np.nan
    p.loc[~days("fy2").between(640, 820), ["r2", "n2", "o2"]] = np.nan
    p.loc[~days("fy1").between(300, 430), ["r1", "e1", "n1", "o1"]] = np.nan
    p.loc[~days("fy4").between(1370, 1560), ["r4"]] = np.nan
    d = k.merge(p.drop(columns=["fy_end", "decided"]), on="cik", how="left").merge(tk, on="ticker", how="left")
    ind = d.industry.fillna(""); sec = d.tsector.fillna(d.sector).fillna("")
    d["heavy"] = sec.isin(["Utilities", "Energy"]) | ind.isin(CAPITAL)
    fin = (d.sic.between(6000, 6799) & (d.sic != 6770)) | (d.sic.isna() & sec.isin(["Financial Services", "Real Estate"]))
    d["nonfin"] = ~fin
    d["base"] = (d.ebit > 0) & ~fin & ~ind.str.contains("Biotech")
    cols = ["ticker", "cik", "co_name", "mcap", "base", "heavy", "nonfin", "sales_growth_1y", "roc", "r1", "r2", "r3", "r4",
            "ebit", "ni", "n1", "n2", "ocf", "o1", "o2", "debt", "cashbal", "industry"]
    if D >= FIX_FROM:                # a ticker claimed by two SEC registrants belongs to the one it is linked to
        d = d.assign(other=(d.cik != d.link)).sort_values("other", kind="stable")
    return d[d.ticker != "GOOG"][cols].drop_duplicates("ticker").drop_duplicates("cik")


def _b(x) -> np.ndarray:
    """True where the value is True; missing counts as False."""
    return x.astype(object).eq(True).to_numpy(dtype=bool)


@dataclass
class Arrays:
    TK: list
    DATES: list
    end: str
    A: dict
    B: dict
    names: dict


def build(end: str) -> Arrays:
    """One row per check date, one column per company. Prices up to `end` only."""
    con = _connect(end); tk = _tickers(con); dates = check_dates(end); bounds = dates + [end]
    at = lambda D: con.execute(f"SELECT ticker, max(date) dt, arg_max(c, date) c FROM px WHERE date <= DATE '{D}' GROUP BY 1").df().set_index("ticker")
    G = {D: companies(con, tk, D).set_index("ticker") for D in dates}; P = {D: at(D) for D in bounds}
    mm = con.execute(f"""SELECT ticker, m, sum(dollar_volume) OVER (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING) dv12
      FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '{end}'""").df(); mm["m"] = pd.to_datetime(mm.m)
    TK = sorted(set().union(*[set(g.index) for g in G.values()])); N, n = len(TK), len(dates)
    A = {k: np.full((n, N), np.nan) for k in ("ret", "cap", "capr", "mcap", "r0", "r1", "r2", "r3", "r4", "ebit", "n3", "o3", "ocf", "o1", "netdebt", "sg")}
    B = {k: np.zeros((n, N), bool) for k in ("present", "base", "heavy", "nonfin")}
    acc, pend, names = {}, {}, {}
    for i, D in enumerate(dates):
        g = G[D].reindex(TK); px = P[D].c.reindex(TK); dt = pd.to_datetime(P[D].dt.reindex(TK))
        names.update(G[D].co_name.dropna().to_dict())
        fresh = px.notna() & ((pd.Timestamp(D) - dt).dt.days <= 10) & G[D].mcap.reindex(TK).notna()
        A["ret"][i] = (P[bounds[i + 1]].c.reindex(TK) / px - 1).fillna(0.0).values
        # market value hygiene: trust a share count only if it does not jump >40% unconfirmed
        caps = {}
        for t, s in (g.mcap / px).dropna().items():
            if t not in acc: acc[t] = s
            elif .6 <= s / acc[t] <= 1.6: acc[t] = s; pend.pop(t, None)
            elif t in pend and .9 <= s / pend[t] <= 1.1: acc[t] = s; pend.pop(t)
            else: pend[t] = s
            caps[t] = acc[t] * px[t]
        cap = pd.Series(caps).reindex(TK)
        dv = mm[mm.m == pd.Timestamp(D[:8] + "01")].set_index("ticker").dv12.reindex(TK)
        cap = cap.where(dv >= .15 * cap)   # and only if a year's trading is at least 15% of it
        nonfin = pd.Series(_b(g.nonfin), index=g.index)
        A["cap"][i] = cap.values; A["capr"][i] = cap.where(nonfin).rank(ascending=False).values; A["mcap"][i] = g.mcap.values
        for k, c in (("r0", "roc"), ("r1", "r1"), ("r2", "r2"), ("r3", "r3"), ("r4", "r4"), ("ebit", "ebit"), ("ocf", "ocf"), ("o1", "o1"), ("sg", "sales_growth_1y")):
            A[k][i] = g[c].astype(float).values
        A["n3"][i] = (g.ni + g.n1 + g.n2).astype(float).values
        A["o3"][i] = (g.ocf + g.o1 + g.o2).astype(float).values
        A["netdebt"][i] = (g.debt.fillna(0) - g.cashbal.fillna(0)).astype(float).values
        B["present"][i] = fresh.values; B["base"][i] = _b(g.base)
        B["heavy"][i] = _b(g.heavy); B["nonfin"][i] = nonfin.values
    return Arrays(TK, dates, end, A, B, names)


def tests_passed(ar: Arrays, rule: dict = FROZEN):
    """(qualifies, gamble) boolean arrays, one row per check."""
    A, B = ar.A, ar.B
    Rk = np.stack([A["r0"], A["r1"], A["r2"], A["r3"], A["r4"]])[: rule["roc_years"]]
    with np.errstate(invalid="ignore"):
        roc = ~np.isnan(Rk).any(0) & (Rk >= rule["roc_min"]).all(0)
        cash = (A["n3"] > 0) & (A["o3"] >= A["n3"]) if rule["cash_rule"] else True
        debt = A["netdebt"] <= rule["net_debt_max_x_ebit"] * A["ebit"]
        heavy = ~B["heavy"] if rule["exclude_capital_heavy"] else True
        good = B["base"] & roc & cash & debt & heavy
        gamble = (A["sg"] > 0) & (A["ocf"] >= A["o1"]) & (A["ocf"] > 0) & debt & B["base"]
    return good, gamble


def run(ar: Arrays, rule: dict = FROZEN) -> list[dict]:
    """Apply the rule check by check. Returns, for each check, the weights and what was bought and sold."""
    A, B = ar.A, ar.B; n, N = A["ret"].shape
    good, gamble = tests_passed(ar, rule)
    with np.errstate(invalid="ignore"):
        inU = A["capr"] <= rule["universe_largest"]
    capw = np.nan_to_num(np.where(np.isnan(A["cap"]), A["mcap"], A["cap"]))
    member = np.zeros(N, bool); fails = np.zeros(N, np.int16); out = []
    for i in range(n):
        failed = member & ~good[i]
        if rule["gamble_rule"]: failed &= ~gamble[i]
        fails = np.where(failed, fails + 1, 0)
        keep = member & B["present"][i] & (fails < rule["sell_after_failed_checks"])
        enter = good[i] & inU[i] & B["present"][i]
        new_member = keep | enter
        w = np.where(new_member, capw[i], 0.0); s = w.sum(); w = w / s if s > 0 else w
        out.append(dict(date=ar.DATES[i],
                        weights={ar.TK[j]: float(w[j]) for j in np.flatnonzero(w > 0)},
                        bought=[ar.TK[j] for j in np.flatnonzero(enter & ~member)],
                        sold=[ar.TK[j] for j in np.flatnonzero(member & ~new_member)],
                        passes={ar.TK[j]: bool(good[i, j]) for j in np.flatnonzero(new_member)},
                        failed_in_row={ar.TK[j]: int(fails[j]) for j in np.flatnonzero(new_member)}))
        member = new_member
    return out


def plain_top(ar: Arrays, largest: int = 100) -> list[dict]:
    """Benchmark: the largest non-financial companies, by market value, no screen."""
    A, B = ar.A, ar.B; out = []
    capw = np.nan_to_num(np.where(np.isnan(A["cap"]), A["mcap"], A["cap"]))
    for i, D in enumerate(ar.DATES):
        with np.errstate(invalid="ignore"):
            m = (A["capr"][i] <= largest) & B["present"][i]
        w = np.where(m, capw[i], 0.0); w = w / w.sum()
        out.append(dict(date=D, weights={ar.TK[j]: float(w[j]) for j in np.flatnonzero(w > 0)}))
    return out


def daily_prices(tickers, start: str, end: str) -> pd.DataFrame:
    """Daily dividend-adjusted closes, one column per ticker, carried forward over gaps."""
    tl = "','".join(sorted(set(tickers)))
    px = duckdb.connect().execute(f"""SELECT ticker, date, closeadj FROM '{PRICES}'
      WHERE date >= DATE '{start}' AND date <= DATE '{end}' AND closeadj > 0 AND ticker IN ('{tl}')""").df()
    p = px.pivot(index="date", columns="ticker", values="closeadj"); p.index = pd.to_datetime(p.index)
    return p.sort_index().ffill()


def daily_value(checks: list[dict], end: str) -> pd.Series:
    """Value of $1 invested at the first check, held as the rule says, every trading day to `end`."""
    held = {t for c in checks for t in c["weights"]}
    px = daily_prices(held, "2012-03-01", end)
    days = px.index[px.index >= px.index[px.index <= checks[0]["date"]][-1]]
    v = pd.Series(index=days, dtype=float); v.iloc[0] = 1.0
    bounds = [c["date"] for c in checks] + [end]
    for i, c in enumerate(checks):
        a = px.index[px.index <= c["date"]][-1]; z = px.index[px.index <= bounds[i + 1]][-1]
        w = pd.Series(c["weights"]); w = w[[t for t in w.index if t in px.columns]]
        seg = px.loc[(px.index > a) & (px.index <= z), w.index]
        v[seg.index] = v[a] * ((seg / px.loc[a, w.index]).fillna(1.0).mul(w, axis=1).sum(axis=1) + (1 - w.sum()))
    return v


def latest_price_date() -> str:
    """The last day with prices for at least 100 stocks (a stray row or two doesn't count)."""
    d = duckdb.connect().execute(f"""SELECT max(date) FROM (SELECT date FROM '{PRICES}' WHERE date > (SELECT max(date) FROM '{PRICES}') - INTERVAL 40 DAY
        GROUP BY 1 HAVING count(*) >= 100)""").fetchone()[0]
    return str(d)[:10]


def stale(tickers, end: str, days: int = 4) -> list[str]:
    """Stocks whose last price is more than `days` days before `end`: they are carried at their last price."""
    tl = "','".join(sorted(set(tickers)))
    r = duckdb.connect().execute(f"""SELECT ticker, max(date) d FROM '{PRICES}' WHERE ticker IN ('{tl}') AND date <= DATE '{end}' AND date > DATE '{end}' - INTERVAL 400 DAY GROUP BY 1""").df()
    last = {t: pd.Timestamp(d) for t, d in zip(r.ticker, r.d)}
    return sorted(t for t in set(tickers) if t not in last or (pd.Timestamp(end) - last[t]).days > days)
