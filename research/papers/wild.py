"""P2f to P2i: "less when wild" on the US market since 1926 and its neighbours on v6. Guesses in guesses.md. (offline)"""
import re

import numpy as np
import pandas as pd

from quantin import core, paper

SW = .0005
d = pd.DataFrame([(m[1], float(m[2]), float(m[3])) for m in re.finditer(r"(?m)^\s*(\d{8})\s*,\s*(-?[\d.]+)\s*,[^,]*,[^,]*,\s*(-?[\d.]+)", open("data/french/F-F_Research_Data_Factors_daily.csv").read())], columns=["d", "x", "rf"]); d["d"] = pd.to_datetime(d.d); d = d.set_index("d") / 100
mk, rf = d.x + d.rf, d.rf; spy = paper._spy().pct_change().dropna()[:"2023-12-29"]; both = pd.concat([mk, spy], axis=1, join="inner").dropna(); print(f"{len(mk):,} days; against SPY since 1993: correlation {both.corr().iloc[0, 1]:.4f}, a year {252 * both.iloc[:, 0].mean():.1%} and {252 * both.iloc[:, 1].mean():.1%}")


def stats(r, f): v = (1 + r).cumprod(); x = r - f; return v.iloc[-1] ** (252 / len(r)) - 1, x.mean() / x.std() * 252 ** .5, (v / v.cummax().clip(lower=1) - 1).min()
def show(s): return f"{s[0]:6.1%} {s[1]:5.2f} {s[2]:7.1%}"


def weight(sig, freq="ME", months=1, middle="median"):
    """Share to invest next period, from the ups and downs up to now: 1 when they are at or below their usual level, less when above."""
    p = sig.pow(2).resample(freq).mean() if months == 1 else sig.pow(2).rolling(21 * months).mean().resample(freq).last(); n = 12 if freq == "ME" else 52; u = p.expanding(n).median() if middle == "median" else p.expanding(n).mean(); return (u / p).clip(upper=1.0)


def run(r, f, w, k, freq="ME"):
    end = r.index.to_period("M").to_timestamp("M") if freq == "ME" else r.index.to_period("W-FRI").to_timestamp("W-FRI").normalize(); ix = w.index.normalize(); x = pd.Series(w.shift(1).to_numpy(), index=ix).reindex(end.normalize()).to_numpy(); x = k * pd.Series(x, index=r.index)
    return (x * r + (1 - x) * f - (x - 1).clip(lower=0) * .01 / 252 - SW * x.diff().abs().fillna(0)).where(x.notna()), x


if __name__ == "__main__":
    w = weight(mk); E = [("1927-2023", "1927-08", "2023-01"), ("1927-1949", "1927-08", "1949"), ("1950-1979", "1950", "1979"), ("1980-1993", "1980", "1993"), ("1994-2011", "1994", "2011"), ("2012-2023", "2012", "2023-01")]; R = {k: run(mk, rf, w, k) for k in (1.0, 1.5, 2.0)}
    print("\nUS market: growth a year, Sharpe, worst fall\n" + " " * 12 + "held".rjust(22) + "".join(f"scale {k:.1f}".rjust(24) for k in R) + "   invested at 1.5")
    for n, a, b in E: print(f"{n:12s}{show(stats(mk[a:b], rf[a:b])):>22s}" + "".join(f"{show(stats(R[k][0][a:b], rf[a:b])):>24s}" for k in R) + f"   {R[1.5][1][a:b].mean():.0%}")
    dec = lambda r: (1 + r).groupby(r.index.year // 10 * 10).prod() ** (252 / r.groupby(r.index.year // 10 * 10).size()) - 1; t = pd.DataFrame({"held": dec(mk["1930":"2019"]), "scale 1.5": dec(R[1.5][0]["1930":"2019"])}); print("\nby decade, % a year:", (100 * t).round(1).T.to_string())
    print("\nworst days:"); [print(f"  {str(x)[:10]}: market {mk[x]:+.1%}, scale 1.5 {R[1.5][0][x]:+.1%}, scale 2.0 {R[2.0][0][x]:+.1%} (invested {R[2.0][1][x]:.0%})") for x in mk["1927-09":].nsmallest(8).index]; print("worst single day at scale 2.0:", str(R[2.0][0].idxmin())[:10], f"{R[2.0][0].min():.1%}", "| at 1.5:", str(R[1.5][0].idxmin())[:10], f"{R[1.5][0].min():.1%}")
    gap = (R[1.5][0] - mk).dropna(); m = gap.resample("ME").sum(); print(f"scale 1.5 minus held: {1200 * m.mean():+.1f} points a year (t {m.mean() / m.std() * len(m) ** .5:.1f})"); z = np.polyfit((mk - rf).reindex(gap.index), (R[1.5][0] - rf).reindex(gap.index), 1); a_ = (R[1.5][0] - rf).reindex(gap.index) - z[0] * (mk - rf).reindex(gap.index); am = a_.resample("ME").sum(); print(f"extra return at equal market risk: {1200 * am.mean():+.1f} points a year (t {am.mean() / am.std() * len(am) ** .5:.1f}), moves with the market {z[0]:.2f} to 1")
    v = core.daily_value(core.run(core.build("2023-12-29")), "2023-12-29").pct_change().dropna(); fm = rf.resample("ME").mean(); bill = pd.Series(fm.reindex(v.index + pd.offsets.MonthEnd(0)).ffill().to_numpy(), index=v.index)
    print("\nv6, scale 1.5: growth, Sharpe, worst fall for 2012-23 | 2012-19 | 2020-23   (bills after Jan 2023 held at the last known rate)"); P = [("2012-04", "2023"), ("2012-04", "2019"), ("2020", "2023")]
    print(f"  {'held':44s}" + " | ".join(show(stats(v[a:b], bill[a:b])) for a, b in P))
    for name, ww, fr in (("as tested: S&P, one month, median, monthly", weight(spy), "ME"), ("two months", weight(spy, months=2), "ME"), ("three months", weight(spy, months=3), "ME"), ("v6's own ups and downs", weight(pd.concat([spy[:str(v.index[0])[:10]], v]).groupby(level=0).last()), "ME"), ("average instead of median", weight(spy, middle="mean"), "ME"), ("moved weekly", weight(spy, freq="W-FRI"), "W-FRI")):
        r, x = run(v, bill, ww, 1.5, fr); print(f"  {name:44s}" + " | ".join(show(stats(r[a:b].dropna(), bill[a:b].reindex(r[a:b].dropna().index))) for a, b in P) + f" | invested {x['2012-04':].mean():.0%}, traded {252 * x.diff().abs().mean():.1f} times a year")
