"""What do large companies do after a sudden fall? Guesses are in guesses.md, written first. (offline)

    python research/news/shocks.py
Shock: one day 10+ points below the S&P 500 (also: 7 points; 15 points over 10 days), first in 60 trading days. The trade starts at the
close of the next day. Result: stock minus S&P 500, dividends included. Errors clustered by month. No price after 29 Dec 2023 is read.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from quantin import core, paper

END = "2023-12-29"; TOP = 200; H = (21, 63, 126, 252)


def stat(y: np.ndarray, m: np.ndarray, g: np.ndarray | None = None) -> tuple[float, float]:
    """Mean (or difference between group g and the rest) and its t-value, clustered by month m."""
    ok = ~np.isnan(y); y, m = y[ok], m[ok]; X = np.ones((len(y), 1)) if g is None else np.c_[np.ones(len(y)), g[ok].astype(float)]
    if len(y) < 15 or (g is not None and min(g[ok].sum(), (~g[ok]).sum()) < 10): return np.nan, np.nan
    A = np.linalg.inv(X.T @ X); b = A @ X.T @ y; e = (y - X @ b)[:, None] * X; S = pd.DataFrame(e).groupby(m).sum().to_numpy(); G = len(S); V = A @ (S.T @ S) @ A * G / (G - 1)
    return float(b[-1]), float(b[-1] / V[-1, -1] ** .5)


def events(one_day: float | None = .10, slow: float | None = None) -> pd.DataFrame:
    ar = core.build(END); good, _ = core.tests_passed(ar); pos = {t: j for j, t in enumerate(ar.TK)}
    with np.errstate(invalid="ignore"): U = (ar.A["capr"] <= TOP) & ar.B["present"]
    adr = set(duckdb.connect().execute("""SELECT ticker FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' AND category ILIKE 'ADR%'""").df().ticker)      # foreign shares traded as receipts: their market value is counted wrongly (Trina Solar came out as a giant)
    names = [ar.TK[j] for j in np.flatnonzero(U.any(0)) if ar.TK[j] not in adr]; px = core.daily_prices(names, "2011-01-03", END); spy = paper._spy().reindex(px.index).ffill(); D = px.index
    r, s = px.pct_change(fill_method=None), spy.pct_change(); ab = r.sub(s, axis=0); ab10 = (px / px.shift(10) - 1).sub(spy / spy.shift(10) - 1, axis=0)
    hit = (ab <= -one_day) if one_day else (ab10 <= -slow); high = spy / spy.rolling(252, min_periods=60).max() - 1; rel12 = (px.shift(1) / px.shift(253) - 1).sub(spy.shift(1) / spy.shift(253) - 1, axis=0)
    cik = {d: pd.read_csv(core.SCREENS / d / "key.csv", usecols=["ticker", "cik"]).drop_duplicates("ticker").set_index("ticker").cik for d in ar.DATES}; bounds = [pd.Timestamp(d) for d in ar.DATES] + [pd.Timestamp(END)]
    P, S, HT, Dn = px.to_numpy(), spy.to_numpy(), hit.to_numpy(), D.to_numpy(); rows = []
    for c, t in enumerate(px.columns):
        last = -999
        for k in np.flatnonzero(HT[:, c]):
            fresh = k - last > 60; prev = last; last = k
            if not fresh: continue
            i = np.searchsorted(np.array(bounds, "datetime64[ns]"), Dn[k], side="left") - 1
            if i < 0 or i >= len(ar.DATES) or not U[i, pos[t]] or k + 1 >= len(D): continue
            x = dict(ticker=t, day=D[k], check=ar.DATES[i], cik=cik[ar.DATES[i]].get(t), drop=ab.iat[k, c] if one_day else ab10.iat[k, c], quality=bool(good[i, pos[t]]), rank=ar.A["capr"][i, pos[t]], before=rel12.iat[k, c], second=k - prev <= 252, stress=high.iat[k] <= -.10)
            for h in H:
                z = k + 1 + h; x[f"abs{h}"] = P[z, c] / P[k + 1, c] - 1 if z < len(D) else np.nan; x[f"rel{h}"] = x[f"abs{h}"] - (S[z] / S[k + 1] - 1) if z < len(D) else np.nan
            rows.append(x)
    e = pd.DataFrame(rows).sort_values("day").reset_index(drop=True); e["month"] = e.day.dt.to_period("M").astype(str); e["late"] = e.day >= "2020-01-01"; return e


def hindsight(e: pd.DataFrame) -> pd.Series:
    """Profit of the first financial year that ends 9 months or more after the shock, against the last one known before it."""
    p = pd.read_csv(core.PANEL, usecols=["cik", "fy_end", "decided", "ebit"], parse_dates=["fy_end", "decided"]).dropna(subset=["ebit"]).sort_values("decided").drop_duplicates(["cik", "fy_end"]); g = {c: x for c, x in p.groupby("cik")}; out = []
    for d, c in zip(e.day, e.cik):
        x = g.get(c)
        if x is None: out.append(None); continue
        a = x[x.decided <= d].sort_values("fy_end").tail(1).ebit; b = x[(x.fy_end >= d + pd.Timedelta(days=270)) & (x.fy_end < d + pd.Timedelta(days=640)) & (x.decided <= END)].sort_values("fy_end").head(1).ebit
        if a.empty or b.empty: out.append(None); continue
        a, b = a.iloc[0], b.iloc[0]; out.append("problem" if b < a - .1 * abs(a) else ("panic" if b >= a else "between"))
    return pd.Series(out, index=e.index)


def table(e: pd.DataFrame, title: str) -> None:
    print(f"\n{title}"); print("period   |    n | " + " | ".join(f"{h:>3d} days: vs S&P  (t)  beat" for h in H))
    for n, x in (("2012-19", e[~e.late]), ("2020-23", e[e.late]), ("all", e)):
        L = []
        for h in H: y = x[f"rel{h}"].to_numpy(); m, t = stat(y, x.month.to_numpy()); L.append(f"{100 * m:+8.1f} ({t:+4.1f}) {np.nanmean(np.where(np.isnan(y), np.nan, y > 0)):6.0%}  ")
        print(f"{n:8s} | {len(x):4d} | " + " | ".join(L))


def split(e: pd.DataFrame, g: pd.Series, yes: str, no: str) -> None:
    print(f"\n{yes} against {no}"); g = g.astype(bool)
    for n, k in (("2012-19", ~e.late), ("2020-23", e.late), ("all", e.late | True)):
        x, q = e[k], g[k].to_numpy(); L = []
        for h in (63, 126, 252): y = x[f"rel{h}"].to_numpy(); d, t = stat(y, x.month.to_numpy(), q); L.append(f"{h}d: {100 * np.nanmean(y[q]) if q.any() else np.nan:+6.1f} against {100 * np.nanmean(y[~q]):+6.1f}, gap {100 * d:+6.1f} (t {t:+4.1f})")
        print(f"  {n:8s} n {q.sum():4d}/{(~q).sum():4d} | " + " | ".join(L))


if __name__ == "__main__":
    e = events(); e["fate"] = hindsight(e); e.to_csv("data/news_shocks.csv", index=False)
    print(f"{len(e)} shocks in {e.ticker.nunique()} companies, {e.day.min():%b %Y} to {e.day.max():%b %Y}"); table(e, "N1 All shocks (10+ points in a day)")
    split(e, e.quality, "N2 passes v6's quality tests", "the rest"); split(e, e["drop"] <= -.15, "N3 falls of 15+ points", "10 to 15"); split(e, e.before > 0, "N4 beating the market in the year before", "trailing it")
    split(e, e.second, "N5 second shock within a year", "first"); split(e, e.stress, "N6 S&P 10%+ below its high", "calmer markets")
    print("\nN7 In hindsight (12 months, stock minus S&P)"); k = e[e.fate.notna()]
    for n, x in (("2012-19", k[~k.late]), ("2020-23", k[k.late]), ("all", k)):
        print(f"  {n:8s} " + " | ".join(f"{f}: n {int((x.fate == f).sum()):3d}, 6m {100 * x[x.fate == f].rel126.mean():+6.1f}, 12m {100 * x[x.fate == f].rel252.mean():+6.1f}" for f in ("panic", "between", "problem")))
    print("\nN8 Shorting every shock: plain result of the short in dollars, after 0.1% costs and 0.5% a year to borrow")
    for n, x in (("2012-19", e[~e.late]), ("2020-23", e[e.late]), ("all", e)): print(f"  {n:8s} " + " | ".join(f"{h}d {100 * (-x[f'abs{h}'].mean() - .001 - .005 * h / 252):+6.1f}" for h in H))
    table(events(.07), "Check: 7+ points in a day"); table(events(None, .15), "Check: 15+ points in 10 days")
