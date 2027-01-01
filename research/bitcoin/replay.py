"""The bot's own code, night by night over the past, at the prices of 02:43 UTC: does it do what the test said? And what if it had only run Tuesday to Saturday, as the laptop does?"""
import pandas as pd

from quantin import bot
from slow import load

c, p = load("2026-12-31")
for a, b in (("2013-01-02", "2018-12-31"), ("2018-12-31", "2023-12-31"), ("2023-12-31", "2026-12-31"), ("2024-03-31", "2026-12-31")):       # the last one: what if it had started with cash on 1 April 2024
    for name, skip in (("every night", ()), ("Tuesday to Saturday", (5, 6))):                # a run on Sunday acts on Saturday's close (5), on Monday on Sunday's (6)
        st, V, n = bot.new_account(a, float(p[a])), [], 0
        for d in c[a:b].index:
            if d.day_of_week not in skip: t, _ = bot.step(st, c[:d].tail(1000), float(p[d])); n += t is not None
            V.append(st["cash"] + st["coins"] * float(p[d]))
        v = pd.Series(V) / bot.CASH; yrs = (len(v) - 1) / 365; held = p[c[a:b].index] / p[a]; print(f"{a} to {b} {name:20s} {v.iloc[-1] - 1:+9.1%} in all, {v.iloc[-1] ** (1 / yrs) - 1:+7.1%} a year, worst fall {(v / v.cummax() - 1).min():.1%}, {n / yrs:.0f} trades a year; Bitcoin {held.iloc[-1] - 1:+.1%}, worst fall {(held / held.cummax() - 1).min():.1%}" + (f", {st['locked']}" if st["locked"] else ""))
