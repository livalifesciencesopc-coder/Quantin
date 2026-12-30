"""v7: the two final candidates on 29 Dec 2023 - 16 Nov 2026. ALREADY SEEN period (v6's exam): reported once, not used for choosing."""
import os, sys; os.environ["V7_END"] = "2026-11-16"; sys.path.insert(0, "research/sandbox")
from v7_lib import *
from v7_B_variants import mem2
def seen(W, label):
    s, _ = value(W); x = s["2023-12-29":]; sp = SPY["2023-12-29":END]
    yr = lambda z, y: z[str(y)].iloc[-1] / z[:str(y - 1)].iloc[-1] - 1
    st = stats(x); print(f"{label:44s} total {x.iloc[-1]/x.iloc[0]-1:+6.1%}  a year {st['g']:5.1%}  Sharpe {st['sh']:.2f}  worst fall {st['dd']:.1%}  2024 {yr(s,2024):+.0%} 2025 {yr(s,2025):+.0%} 2026 {yr(s,2026):+.0%}  holdings {int((W[-1]>0).sum())} top5 {np.sort(W[-1])[-5:].sum():.0%}")
    return s
sp = SPY[DAYS[BOUND[0]]:]; x = sp["2023-12-29":]; st = stats(x); print(f"{'S&P 500':44s} total {x.iloc[-1]/x.iloc[0]-1:+6.1%}  a year {st['g']:5.1%}  Sharpe {st['sh']:.2f}  worst fall {st['dd']:.1%}")
M0 = members(); seen(weights(M0), "v6 (frozen)")
with np.errstate(invalid="ignore"): Mg = mem2(entry=A["sg3"] > .05)
seen(weights(Mg), "Candidate A: sales growth 3y > 5% to enter")
seen(weights(M0, top5cap=.5), "Candidate B: v6, five biggest capped at 50%")
out = sorted({TK[j] for j in np.flatnonzero((M0 & ~Mg)[24:].any(0))}); print("Candidate A leaves out in 2024-26:", ", ".join(out))
print("Candidate A last holdings:", ", ".join(f"{TK[j]} {w:.0%}" for j, w in sorted(enumerate(weights(Mg)[-1]), key=lambda t: -t[1])[:12]))
