"""Export the numbers rule's view of every company to desk/rule_numbers.csv, for the council's case files.

The server doesn't hold the price and accounts data, so the Mac (or wherever the refresh runs) writes this small
file after each refresh and it travels through git. It is information for the council only; the frozen rule itself
decides holdings.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import core

OUT = "desk/rule_numbers.csv"


def export(end: str | None = None, path: str = OUT) -> pd.DataFrame:
    end = end or core.latest_price_date()
    ar = core.build(end); checks = core.run(ar)
    last = checks[-1]; D = last["date"]
    con = core._connect(end); d = core.companies(con, core._tickers(con), D)
    d = d[d.nonfin & d.mcap.notna()].sort_values("mcap", ascending=False).reset_index(drop=True)
    d["size_rank"] = np.arange(1, len(d) + 1)
    d = d[(d.size_rank <= 150) | d.ticker.isin(list(last["weights"]))].copy()   # holdings always included
    rocs = d[["roc", "r1", "r2", "r3", "r4"]]
    d["roc_min_5y"] = rocs.min(axis=1, skipna=False)
    ocf3 = d[["ocf", "o1", "o2"]].sum(axis=1, min_count=3); ni3 = d[["ni", "n1", "n2"]].sum(axis=1, min_count=3)
    d["cash_ratio_3y"] = ocf3 / ni3
    d["net_debt_x_ebit"] = (d.debt.fillna(0) - d.cashbal.fillna(0)) / d.ebit
    d["roc_ok"] = (rocs >= 0.30).all(axis=1)
    d["cash_ok"] = (ocf3 >= ni3) & (d.ni > 0)
    d["debt_ok"] = d.net_debt_x_ebit <= 2.0
    d["eligible"] = d.base & ~d.heavy & (d.size_rank <= 100)
    d["tests_failed"] = (~d.roc_ok).astype(int) + (~d.cash_ok).astype(int) + (~d.debt_ok).astype(int)
    d["near"] = d.eligible & (d.tests_failed >= 1) & (
        ((d.tests_failed == 1) & (~d.roc_ok) & (d.roc_min_5y >= 0.24)) |
        ((d.tests_failed == 1) & d.roc_ok))
    w = last["weights"]
    d["held_weight"] = d.ticker.map(w).fillna(0.0)
    d["rule_passes"] = d.ticker.map(lambda t: bool(last["passes"].get(t, False)))
    d["failed_checks_in_row"] = d.ticker.map(lambda t: int(last["failed_in_row"].get(t, 0)))
    d["check_date"] = D
    cols = ["ticker", "co_name", "check_date", "size_rank", "mcap", "industry", "held_weight", "rule_passes",
            "failed_checks_in_row", "eligible", "near", "roc", "r1", "r2", "r3", "r4", "roc_min_5y", "cash_ratio_3y",
            "net_debt_x_ebit", "sales_growth_1y"]
    out = d[cols].round(4)
    out.to_csv(path, index=False)
    return out
