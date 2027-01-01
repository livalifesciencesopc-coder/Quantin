# Three ideas from the "200 quant papers" list. Guesses written before any run

Written 01 Jan 2027, 15:11 UTC.

Siddharth sent the list on 1 Jan 2027 (x.com/zostaff). Already tested here before: low volatility, 52-week high, Magic Formula, Piotroski, momentum tilts, equal weights,
size and profitability (60 years). Not tested: the three below. No return after 29 Dec 2023 is read.

## P1. Let a machine learn from prices (Gu, Kelly and Xiu, "Empirical Asset Pricing via Machine Learning", 2020)
Each month-end the 1,000 most traded US companies at $5 or more. 20 facts per stock from past prices and trading only (past returns over several spans, volatility, distance from the high, trading, size,
industry, age). Boosted trees learn which ranked best over the next month. Learned again every January from all earlier years, then used for that year: every result from 2005 on is out of sample.
Settings are fixed in advance and not tuned. Compared with a plain straight-line model. Also with a three-month horizon.
Portfolios: the 50 best in equal money, and the 100 best weighted by trading (close to weighting by size). Monthly, 0.1% a side. 8 variants in all (2 models, 2 horizons, 2 portfolios).
| # | Question | Guess |
|---|---|---|
| P1a | Does it sort stocks at all? Best tenth against worst tenth, before costs | Yes: 5 to 10 points a year, weaker after 2012 |
| P1b | The 50 best after costs against the S&P 500 | Ahead by 1 to 3 points in 2005-11, behind in 2012-19 and 2020-23. Verdict: NO EDGE |
| P1c | Trees against the straight line | Trees better, by less than 2 points a year |

## P2. Step aside when the trend turns (Moskowitz, Ooi and Pedersen, "Time Series Momentum", 2012) or when markets get wild (Moreira and Muir, "Volatility-Managed Portfolios", 2017)
Trend: hold the portfolio next month only if the market beat Treasury bills over the past 12 months, otherwise hold bills. Wild: hold less when last month's ups and downs were larger than usual, never more than 100%.
On 60 years of big, profitable US companies (1963-2023) and on v6 (2012-2023). 4 variants.
| # | Question | Guess |
|---|---|---|
| P2a | Trend, 1963-2011 | Worst fall cut from about -50% to -25 to -30%; return within 1 point a year |
| P2b | Trend on v6, 2012-2023 | Costs 2 to 4 points a year. NO EDGE |
| P2c | Wild markets, on v6 | Costs 1 to 3 points a year, worst fall about a quarter smaller. NO EDGE or TRADE-OFF |

## P3. More bets for the news desk (Grinold, "The Fundamental Law of Active Management", 1989: skill counts for more when it is used more often)
The same test as research/news/shocks.py, for companies ranked 201-500 and 501-1,000 by size. Main horizon 6 months. Each trade capped at 50 points either way, as before.
| # | Question | Guess |
|---|---|---|
| P3a | How many more falls of 10+ points? | 200 largest: 32 a year. 201-1,000: 200 to 300 a year |
| P3b | All of them together against the S&P 500 | A coin flip again, slightly negative |
| P3c | Scares against lasting problems | Scares 40 to 48% of cases (53% among the largest); the gap in results is as wide or wider |

## P2, second look
Written 01 Jan 2027, 15:18 UTC, after seeing P2a to P2c and before running these two.
First look: the trend rule works as published over 48 years and then costs v6 6.5 points a year after 2012. "Less when wild" gives up 3.2 points a year on v6 but halves the worst fall,
and did much the same on the S&P 500 in 1994-2011. It is invested only about 80% on average. So the fair comparison puts the same amount to work.
| # | Question | Guess |
|---|---|---|
| P2d | v6 "less when wild", scaled up so that it is 100% invested on average. The scale comes from the S&P 500 in 1994-2011, not from the years tested. Borrowing costs bills + 1% | Growth within 1 point of v6's 19.9%; worst fall -20 to -25%; Sharpe level in 2012-19, better in 2020-23. TRADE-OFF |
| P2e | The same at twice the size (up to 200% invested when calm) | 28% to 32% a year, worst fall -33 to -40%. Not a proposal: 2012-23 was an unusually good time to borrow |

## P2, the long test

Written 01 Jan 2027, 15:25 UTC, before running it.

P2d and P2e came out better than guessed (24.0% and 31.1% a year on v6, worst falls -26.9% and -34.8%), which is a reason to distrust them. Two harder looks:
(a) the same rule, same scale (1.5, and 2.0), on the whole US market day by day since 1926: the crash of 1929-32, 1937, 1973-74, and 19 October 1987, when the market fell 17% in one day.
    Data: Ken French's daily market returns, two public copies compared, 1 July 1926 to 31 January 2023.
(b) neighbours on v6, 2012-2023: two and three months of ups and downs instead of one, v6's own instead of the S&P's, the average instead of the median, and weekly instead of monthly moves.
| # | Question | Guess |
|---|---|---|
| P2f | Market since 1927, never borrowing | 1 to 2 points a year less than holding; worst fall -84% becomes about -60%; Sharpe a little better |
| P2g | Scale 1.5 since 1927 | 0 to 1.5 points a year more than holding, worst fall about the same or a little smaller; ahead in most eras, not all |
| P2h | 19 October 1987 at scale 1.5 and 2.0 | Loses 20% to 30% in one day |
| P2i | Neighbours on v6 | Growth within 2 points of 24%, worst fall between -23% and -33% |

## Results
Added 01 Jan 2027, after all runs. Nothing after 29 Dec 2023 was read. Scripts: learn.py (P1), overlays.py (P2a to P2e), wild.py (P2f to P2i), breadth.py (P3).
| # | What came out | Guess |
|---|---|---|
| P1a | No sorting worth the name: the best 100 minus the worst 100 made -5.1 to +6.6 points a year before costs over 8 variants, none with a t above 1.2 | Wrong, I expected some |
| P1b | After costs all 8 trail the S&P 500 in 2012-19 (9.8% to 13.3% a year against 14.8%) and 2020-23 (0.9% to 7.8% against 12.0%). v6: 19.7% and 20.3%. NO EDGE | Right |
| P1c | Trees no better than a straight line | Wrong |
| P2a | Trend, 1964-2011: 10.4% a year against 10.1% held, worst fall -25% against -49% | Right |
| P2b | Trend on v6, 2012-23: 13.4% against 19.9%. NO EDGE | Worse than guessed |
| P2c | Less when wild, never borrowing, on v6: 16.7% against 19.9%, worst fall -18.4% against -36.7%, Sharpe 1.08 against 0.92. NO EDGE as a way to earn more | Fall cut by half, not a quarter |
| P2d | Scaled to 1.5: 24.0%, worst fall -26.9%. TRADE-OFF by 0.02 of Sharpe in 2012-19 | Better than guessed |
| P2e | Scaled to 2.0: 31.1%, worst fall -34.8% | Right |
| P2f | Market since 1927: 8.3% against 9.4%, worst fall -48% against -84%, Sharpe 0.53 against 0.43. A second calculation with no shared code: 8.2%, -48% | Fall cut by more |
| P2g | Scale 1.5: 10.2% against 9.4%, but -65% at worst, behind in 1980-93 and in 2012-23 (11.2% against 13.2%); the gap over the century is +0.4 points a year with a t of 0.4 | Right |
| P2h | 19 October 1987: market -17.4%, scale 1.5 -13.3%, scale 2.0 -17.7% | Milder: September had been wild already |
| P2i | Neighbours on v6: 18.7% to 25.9% a year, worst falls -21.5% to -44.9%; in 2020-23 four of five made 14.7% to 16.4% against v6's 20.4% | Wrong: much wider |
| P3a | Falls a year: 32 in ranks 1-200, 89 in 201-500, 227 in 501-1,000 | Right, a little more |
| P3b | All together a coin flip in ranks 1-500, -2.3 points over six months in 501-1,000 | Right |
| P3c | Ranks 201-500: scares 45% of cases, +6.4 points (t 4.1); problems -8.4 (t -2.8). Ranks 501-1,000: scares 43%, +2.8; problems -9.9 | Right |

Variants run: 8 for P1, 7 for P2 on v6 plus 5 neighbours, 3 size groups for P3.

What was done with it, same day
- P1: dropped. Trend: dropped. Borrowing (P2d, P2e): not proposed, because the gain over v6 depends on details that should not matter.
- "Less when wild", never borrowing, entered the rule race as "v6 with a brake" from the close of 4 January 2027 (quantin/lab.py). It is there to be watched, not as a better rule.
- The news desk covers the 500 largest instead of 200, at half the size a trade (quantin/news.py), from before its first trade.
