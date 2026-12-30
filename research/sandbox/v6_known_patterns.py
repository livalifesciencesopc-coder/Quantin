"""F1, F2: how much of v6's (and Eight's) lead in Apr 2012 - Dec 2023 do the published patterns explain?
Monthly returns after costs, regressed on Ken French's five factors plus past-year winners. Guesses first: guesses_long_history.md."""
import os, sys; os.environ.setdefault("V7_END", "2023-12-29"); sys.path.insert(0, "research/sandbox")
from v7_lib import *
import io, contextlib
import r3_conc3 as C
def load(name):
    d = pd.read_csv(f"data/french/{name}.csv", skipinitialspace=True); d.columns = [c.strip() for c in d.columns]; k = d.columns[0]; d = d[d[k].astype(str).str.strip().str.fullmatch(r"\d{6}")]
    d.index = pd.to_datetime(d[k].astype(str).str.strip(), format="%Y%m") + pd.offsets.MonthEnd(0); return d.drop(columns=k).apply(pd.to_numeric, errors="coerce").where(lambda x: x > -99) / 100
def monthly(s): m = s.resample("ME").last(); m = pd.concat([pd.Series([s.iloc[0]], index=[m.index[0] - pd.offsets.MonthEnd(1)]), m]); return m.pct_change().dropna()
def ols(y, X, lags=3):
    Z = np.column_stack([np.ones(len(X)), X.values]); b = np.linalg.solve(Z.T @ Z, Z.T @ y.values); e = y.values - Z @ b; u = Z * e[:, None]; S = u.T @ u
    for l in range(1, lags + 1): G = u[l:].T @ u[:-l]; S += (1 - l / (lags + 1)) * (G + G.T)
    V = np.linalg.inv(Z.T @ Z); se = np.sqrt(np.diag(V @ S @ V)); return b, b / se, 1 - e.var() / y.var()
ff = load("F-F_Research_Data_5_Factors_2x3"); m = load("25_Portfolios_ME_Prior_12_2"); ff["Winners"] = (m.iloc[:, 4] + m.iloc[:, 24] - m.iloc[:, 0] - m.iloc[:, 20]) / 2
ff = ff.rename(columns={"Mkt-RF": "Market", "SMB": "Small", "HML": "Cheap", "RMW": "Profitable", "CMA": "SlowAssets"})
M = members(); g = A["sg3"].copy()
with contextlib.redirect_stdout(io.StringIO()): import r3_eight_fixed as F8
R = {"v6": monthly(value(weights(M))[0]), "Eight": monthly(value(C.eq(F8.after))[0]), "S&P 500": monthly(SPY[DAYS[BOUND[0]]:DAYS[-1]])}
rows = []
for n, r in R.items():
    r = r["2012-04":"2023-12"]; f = ff.reindex(r.index); y = r - f.RF; lead = 1200 * (r - f.Market - f.RF).mean()
    for lab, cols in (("market only", ["Market"]), ("all six", ["Market", "Small", "Cheap", "Profitable", "SlowAssets", "Winners"])):
        b, t, r2 = ols(y, f[cols]); rows.append(dict(fund=n, against=lab, months=len(y), lead_points=round(lead, 1), unexplained=round(1200 * b[0], 1), t=round(t[0], 1), fit=round(r2, 2), **{c: f"{x:.2f} ({s:.1f})" for c, x, s in zip(cols, b[1:], t[1:])}))
pd.set_option("display.width", 250); print(pd.DataFrame(rows).fillna("").to_string(index=False)); f = ff.reindex(R["v6"]["2012-04":"2023-12"].index); print("\npattern's own average, points a year:", (1200 * f.drop(columns="RF").mean()).round(1).to_dict())
for a, b in (("2012-04", "2019-12"), ("2020-01", "2023-12")):
    for n in ("v6", "Eight"): r = R[n][a:b]; f = ff.reindex(r.index); q, t, _ = ols(r - f.RF, f[["Market", "Small", "Cheap", "Profitable", "SlowAssets", "Winners"]]); print(f"{n} {a} to {b}: unexplained {1200 * q[0]:+.1f} points a year (t {t[0]:.1f})")
