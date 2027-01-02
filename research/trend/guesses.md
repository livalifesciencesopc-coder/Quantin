# The Bitcoin bot's twelve questions on 25 other markets. Guesses written before any run

Written 02 Jan 2027, 11:20 UTC. The prices were still downloading; I had looked at none of them.

**Why.** Bitcoin alone is one bet, and nearly all of its 2024-26 profit came from one position. Funds that live from trends follow dozens of markets (Moskowitz, Ooi and Pedersen, 2012: 58 markets, 1985-2009). Does the same vote work elsewhere, and does it help next to v6?
**Markets.** Fixed on 1 Jan 2027 in fetch.py: 24 US-listed funds (US, foreign and emerging stocks, property, bonds, gold, silver, oil, gas, farm goods, metals, currencies) and Ethereum. Yahoo closes with dividends. Some of these funds did better or worse than their market because of how they are built
(USO and UNG lose money every year by rolling contracts); that is what a small investor gets, so it stays in.
**Rule.** The twelve questions of quantin/bot.py, unchanged, in trading days. Decided at one day's close, traded at the next day's close. 0.05% a side, then doubled. Money not in a market earns Treasury bills (BIL).
**Periods.** First 2008-2015, second 2016-2023. 2024-2026 is opened once, at the end, for what passes both. For v6 those years are already seen.

| # | Question | Guess |
|---|---|---|
| T1 | One market at a time, holding more with more yeses, never short: in how many of the 25 is there extra return at equal market risk, in each period? | 14 to 18 of 25 in 2008-15, 11 to 14 in 2016-23. The average about +1 point a year, then zero |
| T2 | All markets together, each sized to swing the same (sizes add up to 100%, no borrowing), times its vote | 3 to 5% a year, worst fall under 12%. Better Sharpe than always holding the same mix in 2008-15, about the same in 2016-23. NO EDGE as a way to earn more |
| T3 | The same, also short: from all yes = long to all no = short | Worse than T2 after costs in 2016-23 |
| T4 | Only strong trends: equal money in every market with 10 or more yeses, at most 20% each | 5 to 7% a year with falls around 20%; behind the S&P 500 in 2016-23 |
| T5 | Next to v6: 20% or 30% of the fund in T2 instead of v6 | Costs 2 to 4 points a year, cuts the worst fall from -37% to about -30%. Sharpe slightly better |
| T6 | T2 on top of v6 with borrowed money (bills + 1%): v6 100% + 50% in T2 | +0 to 1.5 points a year, same falls |
| T7 | The same with Bitcoin as a 26th market (from 2014) | Adds 0.5 to 1 point a year to T2 |

## Results
Added 02 Jan 2027, after the run. 2024-2026 was not opened: nothing here is worth building, so those years stay unused for this idea. Script: markets.py.
| # | What came out | Guess |
|---|---|---|
| T1 | Extra return above zero in 20 of 24 markets in 2008-15 and 19 of 25 in 2016-23, but small: +1.3% and +0.9% a year on average, no single market with a t above 1.8 | More markets than guessed, size about right |
| T2 | 2.2% and 3.0% a year with worst falls of -5% and -4%. Always holding the same mix: 1.2% and 3.7%, falls of -23% and -16%. Better per unit of risk in both periods (Sharpe over bills 0.55 and 0.54 against 0.18 and 0.39), but bills alone made 0.2% and 1.4% | Return lower than guessed |
| T3 | Also short: 2.3% and 1.6% | Right, worse |
| T4 | Only strong trends: 1.8% and 7.1%, worst fall -17%. S&P 500: 6.5% and 13.2% | Right |
| T5 | 20% of the fund in T2 instead of v6: 16.0% a year against 19.7% (2012-19), 17.4% against 20.4% (2020-23), worst fall -30% against -37%. The same 20% in Treasury bills does just as well: 15.8% and 17.1%, -30% | Right |
| T6 | On credit on top of v6: 19.5% and 20.4% against 19.7% and 20.4% | Wrong, no gain |
| T7 | With Bitcoin: +0.0 and +0.5 points | About right |

**Reading.** The twelve questions do a little good almost everywhere, which speaks for the Bitcoin result not being a fluke. But in ordinary markets the gain is about 1 point a year. It makes falls small, and returns small too. Next to v6 it is no better than holding cash. Not built.
Variants: 25 markets one by one, 7 mixes, 4 combinations with v6.
