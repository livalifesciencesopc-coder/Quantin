"""Clean exam, step 5: v6 and Eight, exactly as they are, on 2000-2012. (offline)

    python research/exam/run.py             builds the company lists and shows coverage only, no returns
    python research/exam/run.py --rehearse  runs the same code on 2012-2023, where the answer is known
    python research/exam/run.py --open      the exam. Guesses are in guesses.md. One run counts.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from quantin import core, lab, paper

OUT = Path("data/exam"); FIRST, LAST = "2000-03-31", "2012-03-30"
CHECKS = [f"{y}-{m}" for y in range(1999, 2012) for m in ("03-31", "09-30")]
_con = core._connect


def point_at_exam() -> None:
    """Make the product code read the exam's accounts, company lists and prices. The rules themselves are untouched."""
    core.PANEL = str(OUT / "panel.csv"); core.SCREENS = OUT / "screens"; core.PRICES = str(OUT / "px.parquet"); core.FIX_FROM = "1990-01-01"
    core.check_dates = lambda end: [d for d in CHECKS if d < end and (core.SCREENS / d / "key.csv").exists()]
    src = inspect.getsource(_con); assert src.count("DATE '2012-03-01'") == 1; exec(src.replace("DATE '2012-03-01'", "DATE '1998-06-01'"), core.__dict__)


def lists() -> None:
    """The company list for each check: latest yearly report public on the day, market value = price x shares on the report's cover, corrected for splits since."""
    p = pd.read_csv(OUT / "panel.csv", parse_dates=["fy_end", "decided", "shares_date"]); c = duckdb.connect(); c.execute("SET memory_limit='1800MB'; SET threads=3; SET preserve_insertion_order=false")
    c.register("w", p[["ticker"]].drop_duplicates()); c.execute(f"COPY (SELECT ticker, date, closeunadj, closeadj FROM 'data/sharadar/stocks.parquet' JOIN w USING (ticker) WHERE date BETWEEN DATE '1998-06-01' AND DATE '2012-04-30') TO '{OUT}/px.parquet' (FORMAT PARQUET)")
    sp = c.execute("SELECT ticker, date, value FROM 'data/sharadar/actions.parquet' JOIN w USING (ticker) WHERE action = 'split' AND value > 0 AND value <> 1").df(); sp["date"] = pd.to_datetime(sp.date); splits = {t: g for t, g in sp.groupby("ticker")}
    names = c.execute("""SELECT ticker, name, sector FROM 'data/sharadar/tickers.parquet' JOIN w USING (ticker) WHERE "table"='SEP' QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY lastpricedate DESC)=1""").df().set_index("ticker")
    p = p.sort_values(["cik", "fy_end"]); p["prev"] = p.groupby("cik").rev.shift(1); gap = (p.fy_end - p.groupby("cik").fy_end.shift(1)).dt.days; p["sg"] = np.where(gap.between(330, 400) & (p.prev > 0), p.rev / p.prev - 1, np.nan)
    p["sh"] = p.groupby("cik").shares.ffill(limit=1); p["shd"] = p.shares_date.fillna(p.decided)
    for D in CHECKS:
        T = pd.Timestamp(D); f = p[(p.decided <= T) & (p.fy_end >= T - pd.Timedelta(days=456)) & (p.own == 1)].drop_duplicates("cik", keep="last").copy()
        px = c.execute(f"SELECT ticker, arg_max(closeunadj, date) px, max(date) d FROM '{OUT}/px.parquet' WHERE date <= DATE '{D}' AND date > DATE '{D}' - 11 GROUP BY 1").df().set_index("ticker"); f["px"] = f.ticker.map(px.px)
        def factor(t, a):
            g = splits.get(t); return 1.0 if g is None or pd.isna(a) else float(np.prod(g[(g.date > a) & (g.date <= T)].value))
        f["mcap"] = f.px * f.sh * [factor(t, a) for t, a in zip(f.ticker, f.shd)]; f = f[f.mcap >= 100e6]; f["id"] = "C-" + f.cik.astype(str); f["co_name"] = f.ticker.map(names.name); f["sector"] = f.ticker.map(names.sector)
        f["size"] = np.where(f.mcap < 1e9, "small", np.where(f.mcap < 1e10, "mid", "large")); f["sales_growth_1y"] = (f.sg.clip(-.5, 1) / .05).round() * .05; f["op_margin"] = f.ebit / f.rev
        d = core.SCREENS / D if str(core.SCREENS).startswith(str(OUT)) else OUT / "screens" / D; d.mkdir(parents=True, exist_ok=True)
        f[["id", "cik", "ticker", "co_name", "fy_end", "decided", "mcap"]].to_csv(d / "key.csv", index=False); f[["id", "sector", "size", "sales_growth_1y", "op_margin"]].to_csv(d / "screen.csv", index=False)


def coverage() -> None:
    """How much of the 100 largest do we really have? By the most-traded companies, since the missing ones have no market value."""
    ar = core.build(LAST); u = pd.read_csv(OUT / "companies.csv"); print("check | companies | of the 100 largest, with five years of accounts | pass the rule"); good, _ = core.tests_passed(ar)
    for i, D in enumerate(ar.DATES):
        with np.errstate(invalid="ignore"): top = ar.A["capr"][i] <= 100
        five = ~np.isnan(np.stack([ar.A[f"r{k}"][i] for k in range(5)])).any(0); miss = [ar.TK[j] for j in np.flatnonzero(top & ~five)]
        print(f"{D} | {int(ar.B['present'][i].sum()):4d} | {int((top & five).sum()):3d} | {int((good[i] & top).sum()):3d} | largest missing: {', '.join(sorted(miss, key=lambda t: -np.nan_to_num(ar.A['cap'][i][ar.TK.index(t)]))[:14])}")


def results(first: str, last: str, halves: list[tuple[str, str, str]]) -> None:
    ar = core.build(last); checks = core.run(ar); idx = range(len(ar.DATES)); px_names = set(); T = {}
    for r in ("v6", "eight", "mega8", "sp500"): T[r] = {ar.DATES[i]: lab.choose(r, ar, checks, i) for i in idx if ar.DATES[i] >= first}
    top = core.plain_top(ar); T["top100"] = {t["date"]: t["weights"] for t in top if t["date"] >= first}
    px = paper._prices({t for g in T.values() for w in g.values() for t in w}, str(pd.Timestamp(first) - pd.Timedelta(days=15))[:10], last); V = {k: lab.path(g, px, px.index[px.index <= first][-1].strftime("%Y-%m-%d"))[0] for k, g in T.items()}
    def line(s: pd.Series) -> str:
        r = s.pct_change().dropna(); y = (s.index[-1] - s.index[0]).days / 365.25; return f"{(s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1:7.1%} | {r.mean() / r.std() * 252 ** .5:5.2f} | {(s / s.cummax() - 1).min():6.1%}"
    for n, a, b in [("whole", first, last)] + halves:
        print(f"\n{n}: {a} to {b}\n  rule     a year | Sharpe | worst fall"); [print(f"  {k:7s} {line(s[(s.index >= pd.Timestamp(a) - pd.Timedelta(days=4)) & (s.index <= b)])}") for k, s in V.items()]
    print("\nby year:"); yr = pd.DataFrame({k: s.resample("YE").last().pct_change().fillna(s.resample("YE").last().iloc[0] / s.iloc[0] - 1) for k, s in V.items()}); print((100 * yr).round(1).to_string())
    for c in checks:
        if c["date"] >= first: w = sorted(c["weights"].items(), key=lambda kv: -kv[1]); print(f"{c['date']}: {len(w)} held; " + ", ".join(f"{t} {x:.0%}" for t, x in w[:8]) + f" | eight: {', '.join(T['eight'][c['date']])}")


if __name__ == "__main__":
    if "--rehearse" in sys.argv: results("2012-03-31", "2023-12-29", [("2012-19", "2012-03-30", "2019-12-31"), ("2020-23", "2019-12-31", "2023-12-29")]); sys.exit()
    point_at_exam(); lists(); coverage()
    if "--open" in sys.argv: results(FIRST, LAST, [("first half", FIRST, "2006-03-31"), ("second half", "2006-03-31", LAST)])
