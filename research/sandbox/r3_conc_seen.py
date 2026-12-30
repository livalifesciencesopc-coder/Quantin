"""Route 2 candidate 'Eight' on 29 Dec 2023 - 16 Nov 2026. ALREADY SEEN period: reported once, proves nothing on its own. Also re-reads v6 and v7's candidate A with the industry labels restored."""
import os, sys; os.environ["V7_END"] = "2026-11-16"; sys.path.insert(0, "research/sandbox")
from v7_lib import *
from r3_conc3 import pick, eq
from v7_B_variants import mem2
def seen(W, label):
    s, _ = value(W); x = s["2023-12-29":]; yr = lambda z, y: z[str(y)].iloc[-1] / z[:str(y - 1)].iloc[-1] - 1; st = stats(x)
    print(f"{label:46s} total {x.iloc[-1]/x.iloc[0]-1:+6.1%}  a year {st['g']:5.1%}  Sharpe {st['sh']:.2f}  worst fall {st['dd']:.1%}  2024 {yr(s,2024):+.0%} 2025 {yr(s,2025):+.0%} 2026 {yr(s,2026):+.0%}  holdings {int((W[-1]>0).sum())}"); return s
sp = SPY[DAYS[BOUND[0]]:]; x = sp["2023-12-29":]; st = stats(x); yr = lambda z, y: z[str(y)].iloc[-1] / z[:str(y - 1)].iloc[-1] - 1
print(f"{'S&P 500':46s} total {x.iloc[-1]/x.iloc[0]-1:+6.1%}  a year {st['g']:5.1%}  Sharpe {st['sh']:.2f}  worst fall {st['dd']:.1%}  2024 {yr(sp,2024):+.0%} 2025 {yr(sp,2025):+.0%} 2026 {yr(sp,2026):+.0%}")
M0 = members(); seen(weights(M0), "v6 (frozen)"); K = pick(8, .05, M0); s = seen(eq(K), "Eight (route 2 candidate)")
with np.errstate(invalid="ignore"): Mg = mem2(entry=A["sg3"] > .05)
seen(weights(Mg), "v7 candidate A: sales growth over 5% to enter"); seen(weights(M0, top5cap=.5), "v7 candidate B: five biggest capped at 50%")
for i in range(23, n): print("  Eight held from", DATES[i], [TK[j] for j in np.flatnonzero(K[i])[np.argsort(-CAPW[i, np.flatnonzero(K[i])])]])
f = stats(s); print(f"Eight, whole period Apr 2012 - Nov 2026: {f['g']:.1%} a year, worst fall {f['dd']:.1%}; v6 {stats(value(weights(M0))[0])['g']:.1%}; S&P {stats(sp)['g']:.1%}")
