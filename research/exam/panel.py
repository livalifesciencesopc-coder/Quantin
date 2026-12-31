"""Clean exam, step 4: turn the copied figures into yearly accounts, and test them before any return is looked at. (offline)

    python research/exam/panel.py
Writes data/exam/panel.csv (same columns the rule reads) and data/exam/checks.md: accuracy against the SEC's own computer-readable
figures for 2009-2011, agreement between one year's report and the next, agreement with the tagged tables of 1997-2000, and the
reports worth a second reading (data/exam/reread.csv).
"""
from __future__ import annotations

import csv
import glob
import json
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

OUT = Path("data/exam"); UNIT = {"millions": 1e6, "thousands": 1e3, "dollars": 1.0}
SHARED = {310158: (pd.Timestamp("2009-11-03"), 90310158, "SGP1")}      # until it bought Merck, Schering-Plough filed under what is now Merck's number
PAIRS = ("sales", "operating_income", "pretax_income", "interest_expense", "net_income", "operating_cash_flow", "cash", "short_term_investments", "short_term_debt", "long_term_debt", "equity", "total_assets")


def number(x):
    if isinstance(x, (int, float)) and not isinstance(x, bool): return float(x)
    if isinstance(x, str):
        s = x.replace(",", "").replace("$", "").strip(); neg = s.startswith("(") and s.endswith(")"); s = s.strip("()")
        try: return -float(s) if neg else float(s)
        except ValueError: return np.nan
    return np.nan


def groups() -> dict[int, tuple[int, str]]:
    """SEC number that filed -> (the company's main number, ticker). Earlier names of a company count as the company."""
    m = {int(r["cik"]): (int(r["cik"]), r["ticker"]) for r in csv.DictReader(open(OUT / "companies.csv"))}; by = {t: c for c, t in m.values()}
    if (OUT / "extra.csv").exists():
        for r in csv.DictReader(open(OUT / "extra.csv")): m[int(r["cik"])] = (by.get(r["ticker"], int(r["cik"])), r["ticker"])
    return m


def owner(g: dict, cik: int, filed: pd.Timestamp) -> tuple[int, str]:
    """Whose report is this? (company's main number, ticker)"""
    return SHARED[cik][1:] if cik in SHARED and filed <= SHARED[cik][0] else g[cik]


def figures() -> pd.DataFrame:
    """One row per report and year (this = 1 for the report's own year, 0 for the year before), in dollars."""
    g = groups(); rows = []; best = {}
    for l in open(OUT / "figures.jsonl"):
        r = json.loads(l); best[r["id"]] = r                         # a second reading replaces the first
    for r in best.values():
        f = r["figures"] or {}; k = UNIT.get(str(f.get("units", "")).lower()); end = pd.to_datetime(f.get("fiscal_year_end"), errors="coerce")
        if k is None or pd.isna(end) or r["cik"] not in g: continue
        filed = pd.Timestamp(r["filed"]); co, tk = owner(g, r["cik"], filed)
        if not 0 <= (filed - end).days <= 550: end_ok = False
        else: end_ok = True
        for j, this in ((0, 1), (1, 0)):
            v = {p: (number((f.get(p) or [None, None])[j]) * k if isinstance(f.get(p), list) and len(f[p]) > j else np.nan) for p in PAIRS}
            rows.append(dict(id=r["id"], cik=co, ticker=tk, filed=filed, fy_end=end - pd.DateOffset(years=1 - this) if not this else end, this=this, end_ok=end_ok, currency=f.get("currency"),
                             shares=number(f.get("shares_outstanding")) if this else np.nan, shares_date=pd.to_datetime(f.get("shares_date"), errors="coerce") if this else pd.NaT, units=k, form=r["form"], **v))
    return pd.DataFrame(rows)


def tagged() -> pd.DataFrame:
    """The figures companies tagged themselves in exhibit 27 (1997-2000)."""
    rows = []
    for f in glob.glob(str(OUT / "cuts/*.jsonl")):
        for l in open(f):
            r = json.loads(l); t = r.get("tagged") or ""
            if not t: continue
            grab = lambda k: next((number(x.split()[0]) for x in re.findall(rf"<{k}>\s*([^\n<]+)", t)[:1] if x.split()), np.nan); m = grab("MULTIPLIER"); m = 1.0 if np.isnan(m) or m == 0 else m
            rows.append(dict(id=f"{r['cik']}_{r['accession']}", t_sales=grab("TOTAL-REVENUES") * m, t_net_income=grab("NET-INCOME") * m, t_cash=grab("CASH") * m, t_total_assets=grab("TOTAL-ASSETS") * m))
    return pd.DataFrame(rows, columns=["id", "t_sales", "t_net_income", "t_cash", "t_total_assets"])


def accounts(f: pd.DataFrame) -> pd.DataFrame:
    """First-filed figures per company and year: each year's own report, or the earlier column of the next one when there is none."""
    f = f[f.end_ok & (f.currency.fillna("USD") == "USD")].copy(); f["month"] = (f.fy_end + pd.offsets.MonthEnd(0) - pd.to_timedelta(15, unit="D")).dt.to_period("M")
    f = f.sort_values(["cik", "month", "this", "filed"], ascending=[True, True, False, True]).drop_duplicates(["cik", "month"])
    z = lambda c: f[c].fillna(0); f["ebit"] = f.operating_income.fillna(f.pretax_income + f.interest_expense.abs().fillna(0)); f["ebit_est"] = f.operating_income.isna()
    f["debt"] = z("short_term_debt") + z("long_term_debt"); f["cashs"] = z("cash") + z("short_term_investments"); f["decided"] = f.filed + pd.Timedelta(days=1)
    p = pd.DataFrame(dict(cik=f.cik, ticker=f.ticker, fy_end=f.fy_end, decided=f.decided, ebit=f.ebit, ni=f.net_income, ocf=f.operating_cash_flow, rev=f.sales, debt=f.debt, cash=f.cashs, equity=f.equity, shares=f.shares, shares_date=f.shares_date, ebit_est=f.ebit_est, own=f.this, id=f.id))
    return p[p.ebit.notna() | p.rev.notna()].sort_values(["cik", "fy_end"])


def compare(p: pd.DataFrame) -> pd.DataFrame:
    """The exam's figures next to the ones the SEC received in computer-readable form (fiscal years ending mid-2009 to 2011)."""
    k = duckdb.connect().execute("""SELECT cik, fy_end::DATE fy_end, ebit, ni, ocf, rev, debt, cash, equity, ebit_est FROM read_csv_auto('data/earnings_panel.csv') WHERE fy_end BETWEEN DATE '2009-06-15' AND DATE '2011-12-31'
      QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""").df()
    alias = {cik: main for cik, (main, _) in groups().items()}; k["cik"] = k.cik.map(lambda c: alias.get(int(c), int(c)))
    k["m"] = pd.to_datetime(k.fy_end).dt.to_period("M"); q = p[p.own == 1].copy(); q["m"] = q.fy_end.dt.to_period("M"); return q.merge(k, on=["cik", "m"], suffixes=("", "_sec"))


def main() -> None:
    f = figures(); p = accounts(f); p.to_csv(OUT / "panel.csv", index=False); L = [f"# Are the copied accounts right? ({pd.Timestamp.now():%d %b %Y %H:%M})", "", f"{f.id.nunique():,} reports read; {len(p):,} company-years for {p.cik.nunique():,} companies, {p.fy_end.min():%Y} to {p.fy_end.max():%Y}.", ""]
    near = lambda a, b, tol=.01: (a - b).abs() <= tol * b.abs().clip(lower=1e6)
    c = compare(p); L += ["## Against the SEC's own figures, 2009-2011", "", f"{len(c):,} company-years to compare.", "", "| Figure | Compared | Within 1% | Within 5% |", "|---|---|---|---|"]; flags = {}
    for n in ("rev", "ebit", "ni", "ocf", "cash", "debt", "equity"):
        d = c[c[n].notna() & c[f"{n}_sec"].notna()]; ok = near(d[n], d[f"{n}_sec"]); L.append(f"| {n} | {len(d):,} | {ok.mean():.1%} | {near(d[n], d[f'{n}_sec'], .05).mean():.1%} |")
        for i in d[~near(d[n], d[f"{n}_sec"], .05)].id: flags.setdefault(i, []).append(f"{n} differs from the SEC's")
    a = f[f.this == 1].assign(m=lambda x: x.fy_end.dt.to_period("M")); b = f[f.this == 0].assign(m=lambda x: x.fy_end.dt.to_period("M")); j = a.merge(b, on=["cik", "m"], suffixes=("", "_next"))
    L += ["", "## Each report against the next one's column for the same year", "", f"{len(j):,} pairs.", "", "| Figure | Compared | Within 1% |", "|---|---|---|"]
    for n in ("sales", "net_income", "operating_cash_flow", "cash", "long_term_debt", "equity", "total_assets"):
        d = j[j[n].notna() & j[f"{n}_next"].notna()]; L.append(f"| {n} | {len(d):,} | {near(d[n], d[f'{n}_next']).mean():.1%} |")
        if n in ("total_assets", "equity", "cash"):
            off = d[~near(d[n], d[f"{n}_next"], .25)]
            for i, k in zip(off.id, off.id_next): flags.setdefault(i, []).append(f"{n} differs from the next report"); flags.setdefault(k, []).append(f"{n} differs from the report before")
    t = f[f.this == 1].merge(tagged(), on="id"); L += ["", "## Against the companies' own tagged tables, 1997-2000", "", f"{len(t):,} reports.", "", "| Figure | Compared | Within 1% |", "|---|---|---|"]
    for n in ("sales", "net_income", "cash", "total_assets"):
        d = t[t[n].notna() & t[f"t_{n}"].notna() & (t[f"t_{n}"] != 0)]; L.append(f"| {n} | {len(d):,} | {near(d[n], d[f't_{n}']).mean():.1%} |" if len(d) else f"| {n} | 0 | |")
        for i in (d[~near(d[n], d[f"t_{n}"], .05)].id if len(d) and n in ("total_assets", "net_income") else []): flags.setdefault(i, []).append(f"{n} differs from the tagged table")
    own = f[f.this == 1]
    for i in own[own.net_income.isna() | own.equity.isna() | own.operating_cash_flow.isna() | (own.operating_income.isna() & own.pretax_income.isna()) | ~own.end_ok].id: flags.setdefault(i, []).append("a figure is missing")
    pd.DataFrame([dict(id=i, why="; ".join(sorted(set(w)))) for i, w in flags.items()], columns=["id", "why"]).to_csv(OUT / "reread.csv", index=False)
    L += ["", f"{len(flags):,} reports are worth a second reading (data/exam/reread.csv)."]; (OUT / "checks.md").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
