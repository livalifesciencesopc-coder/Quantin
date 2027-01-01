# The Bitcoin bot: every rule from the post, and slower ones. Guesses written before any run

Written 01 Jan 2027, 15:41 UTC.

Siddharth sent a post by THEO on X (x.com/TheoShipsIt/status/2138696701875474720, 7 pages, and the article behind it) and asked: "Back test everything and build a profitable trading bot".
The post's own test covers 30 Dec 2023 to 30 Dec 2026, so for his rule those years are already seen. I have also seen his month-by-month table of Bitcoin for those years, so I know it rose to about 126,000 and fell back to about 49,000.

**Prices.** Bitstamp BTC/USD, every minute since 2012 (github.com/ff137/bitstamp-btcusd-minute-data; history to 7 Jan 2025 by Zielak, Kaggle, CC BY-SA 4.0; later from Bitstamp's public API, CC BY 4.0), added up to hours and days in UTC. 2012 is only used to warm up.
**Periods.** First: 2013-2018. Second: 2019-2023. Exam: 2024-2026, opened once, for one frozen rule, only if it passes both.
**Costs.** His: 0.10% fee and 0.05% slippage a side. Then the same with costs doubled.
**Pass.** After costs: makes money, beats holding Bitcoin per unit of risk (Sharpe) and has a smaller worst fall, in both periods, and its neighbours do too. The number of rules tried is counted.

| # | Question | Guess |
|---|---|---|
| B1 | Do I get his numbers? 48-hour breakout, stop 2 ATR, target 4 ATR, 0.5% risk: $7,622 and 343 trades; without costs $9,976. Other exchange, so not exactly | Within 3% of his end values, 330 to 360 trades |
| B2 | His rule and his 180 versions in 2013-18 and 2019-23 | The baseline loses in 2019-23 and is about level in 2013-18. Fast versions with tight stops lose everywhere. Under a quarter of all versions make money in both periods, all of them slow with wide stops, and they earn under 3% a year because the bets are so small |
| B3 | His "try number 31": same entry, no target, out after 72 hours | Small plus before costs, about zero after |
| B4 | Buying dips (mean reversion), 9 versions: close 2, 2.5 or 3 standard deviations under the 20-, 48- or 96-hour average, out at the average, stop 3 ATR | Loses after costs in both periods |
| B5 | False breakouts (liquidity sweep), 6 versions: the hour dips under the low of the last 24, 48 or 168 hours and closes back above it; stop under that hour's low; target 2R or out after 72 hours | A coin flip before costs, loses after |
| B6 | Volatility jumps, 8 versions: an hour at least 2 or 3 times as large as usual that closes near its top, after a calm or any week; out after 24 or 72 hours, stop 2 ATR | Plus in 2013-18, nothing in 2019-23 |
| B7 | The day version traders know as "volatility breakout" (Larry Williams): buy when the price is above today's open plus 0.3, 0.5 or 0.7 of yesterday's range, sell at the end of the day | Good to 2018, poor after |
| B8 | Slow trend, 12 versions, decided once a day, all in or all out: above the average of 50, 100, 150 or 200 days; highest close of 20, 55, 100 or 200 days to get in and the lowest of half as many to get out; up over 28, 90, 180 or 365 days | At least 10 of 12 pass. Earn about as much as holding Bitcoin, or less, with worst falls of 50 to 70% instead of 83% |
| B9 | All 12 together: hold the share of them that says "in". And the same, with less in when Bitcoin swings more (never above 100%) | Sharpe 1.3 to 1.8 in 2013-18, 0.9 to 1.3 in 2019-23; the second version has the smaller falls |
| B10 | The same 12-rule vote on other coins (daily prices from Coin Metrics), nothing changed | Beats holding per unit of risk in at least 7 of 10 coins |
| B11 | Exam 2024-2026, once, for the rule that is frozen after B9 | Bitcoin +16% with a fall of 61%; the rule +30 to +70% with a fall under 35% |

**B10, set-up fixed 01 Jan 2027, 15:43 UTC, before the run.** All 25 other coins whose daily prices I could get from Coin Metrics' public files (github.com/coinmetrics/data), not ten: large names of 2017-18, many of which later collapsed.
Each from one year after its first price to 31 Dec 2023. Decided at one day's close, traded at the next day's close, 0.3% a side. Guess: the vote with less in wild times beats holding on Sharpe in at least 17 of 25.

## The frozen rule and the exam
Written 01 Jan 2027, 15:44 UTC, after B1 to B10 and before any price after 2023 was used for the slow rules.

**Frozen: "the vote, less when wild", on Bitcoin.** Every day at 00:00 UTC twelve yes-or-no questions are asked: is the price above its average of the last 50, 100, 150 and 200 days; was the last signal a highest close of 20, 55, 100 and 200 days
(rather than a lowest close of half as many); is it higher than 28, 90, 180 and 365 days ago. Share in Bitcoin = share of yeses x (40% / Bitcoin's yearly swing over the last 60 days), never above 100%. Trade only when more than 5 points away from that share, or when
the vote is zero. The rest in cash. Why this one: it passes in both periods, its neighbours do too (30 to 50% swing target, 30 to 90 days, any half of the twelve), and it is an average of twelve standard rules rather than the best of a search.

| # | Exam, 1 Jan 2024 to 31 Dec 2026 | Guess |
|---|---|---|
| B11 | Bitcoin: +17% with a fall of about 61%. The frozen rule | +10 to +45% in three years, worst fall -20 to -30%, Sharpe a little above holding. I expect it to trail the S&P 500 (+60%) |
| B12 | The same rule on the 25 other coins, to 23 May 2026 (their files stop there). Not a candidate, only a check | Makes money in about half, loses far less than holding in nearly all |

## Results so far, and three practical questions
Written 01 Jan 2027, 15:45 UTC, after the exam. **B11:** Bitcoin +9.0% (from the price of 2 Jan 2024, 02:43) with a fall of 65%; the frozen rule +51.6% in three years (14.9% a year), worst fall -21.2%, Sharpe 0.69 against 0.30; with costs doubled +45.4%. Better than my guess.
**B12:** 24 coins: 15 made money with the rule and 9 when held; the middle one +5% against -20%; worst falls -29% against -76%; better on Sharpe in 12 of 24. Guess right.
The rule stays as frozen. These three are about using it:
| # | Question | Guess |
|---|---|---|
| B13 | Real fees are higher than his 0.10%: Alpaca takes 0.25% at this size, Kraken Pro 0.80%. What is left at 0.30%, 0.45% and 0.85% a side? | 0.30%: a loss of 1 to 2 points a year. 0.85%: 5 to 7 points, too much |
| B14 | Trading only when 10, 15 or 20 points away instead of 5, judged on 2013-2023 at 0.30% | 10 points: half the trades, the same result within a point. Only worth changing if it is clearly better |
| B15 | Indian tax: 30% of every gain, losses not deducted | Takes more than half of the three-year profit |

## Next to the fund
Written 01 Jan 2027, 15:45 UTC, before the run. B13: 0.30% a side costs about 1.5 points a year, 0.85% about 7. B14: a 10-point band halves the trades and does slightly better in both periods, so the bot uses 10. That is a change after the exam,
made on 2013-2023; in the exam years it makes no difference (+13.4% against +13.3% a year). B15: Indian tax takes the three-year profit from +45% to +18%.
| # | Question | Guess |
|---|---|---|
| B16 | v6 with up to 10%, 20% or 30% of the fund in Bitcoin when the bot says so (that share times the bot's share), the rest always in v6. 0.30% a side on Bitcoin. 2013-18, 2019-23, and 2024-26, which is already seen for both | At 20%: +6 to +12 points a year in 2013-18, +3 to +5 in 2019-23, within 1 point in 2024-26; worst falls about the same as v6 alone; Sharpe better in all three |
| B17 | Do the two move together? | Daily correlation under 0.25 |

## The reviewer's verdict, and what was put right (1 Jan 2027)
A separate agent was told to break the result. It rebuilt the rule from the raw minutes with its own code: same numbers, no look into the future. Its verdict: **holds with conditions.**
1. **The exam is one ride.** On 1 January 2024 the rule was already 84% in Bitcoin, in a position open since 5 January 2023. That one made +66%; everything opened later lost 3%. Starting with cash on 1 April 2024 the bot makes +10% (Tuesday to Saturday) or +4% (every night).
2. **The exam was not blind.** I had seen Bitcoin's monthly path in the post, and all 2,000 of the reviewer's random settings would have passed.
3. **Luck.** In 2013-23 together the trend effect is real (about 1% by luck after 230 tries). 2019-23 alone would not survive a fair correction. 2024-26: extra return t 1.3, not proof.
4. **The vote does the work.** "Less when wild" has added next to nothing since 2019. It stays, because it is part of the frozen rule and keeps the falls near 20 to 30%.
5. **The edge is shrinking:** extra return at equal market risk +47% a year in 2013-16, +24% in 2017-20, +11% in 2021-26.
6. **Settings barely matter, delay does:** a day late costs about 7 points a year in the exam.
7. **Its estimate from here:** about +7% a year after costs, 90% range -14% to +58%, one chance in three of a loss over three years, worst fall around -31%.

Put right after the review
- **Dates.** Returns were labelled one day early, so 1 and 2 January 2024 (Bitcoin +6%) were in no test. Corrected, the exam reads: Bitcoin +15.7%, the frozen rule +59.7% at 0.15% a side; the bot as built (0.30%, 10 points) +53.3%, and +47.2% when it runs Tuesday to Saturday only. Nothing about the rule changed.
- **Indian tax** was worked out for the 5-point version. For the bot: +53% becomes +28%.
- The bot's own description no longer says it had never seen 2024-26.

**B16, B17 (next to v6).** Daily correlation 0.01, 0.13 and 0.16. v6 with up to 20% in the bot: 37.1% a year against 18.2% (2013-18), 31.8% against 24.7% (2019-23), 20.6% against 19.2% (2024-26), worst falls 0 to 1 point deeper. But since 1 April 2024 it is 14.3% against 15.6%:
the bot has been a drag since then. With the reviewer's estimate it would add about half a point a year. Guess for 2013-23 too low, for 2024-26 about right.
