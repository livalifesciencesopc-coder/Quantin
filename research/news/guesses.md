# News reactions: panic or real problem? Guesses written before any run

Written 01 Jan 2027, 00:22 UTC.

Siddharth's request (1 Jan 2027): when bad news hits, Quantin should react. Buy if it is a passing scare, short if it is a long-term problem.
An AI's judgement can't be back-tested (it already knows how the past turned out), so this tests only what can be tested:
what large companies do after a sudden fall, and what a judge would have to get right to make money.

**Set-up.** The 200 largest US non-financial companies at each v6 check, 2012-2023. A shock is a one-day return 10 points or more below
the S&P 500, the first in 60 trading days for that stock. Trades start at the close of the *next* day, because Quantin runs overnight.
Result = stock minus S&P 500, main horizon 126 trading days (6 months); also 21, 63 and 252. Train 2012-2019, check 2020-2023.
No price after 29 Dec 2023 is read (2024-26 is used up). Errors are clustered by month, because shocks come in waves.

| # | Question | Guess | Why |
|---|---|---|---|
| N1 | All shocks: does the stock beat or trail the S&P over the next 6 months? | About level, between -2 and +2 points | Overreaction to scares and slow reaction to real trouble cancel out |
| N2 | Companies that pass v6's quality tests, against the rest | Quality ahead by 2 to 5 points | Strong companies survive bad news more often |
| N3 | Falls of 15+ points against 10-15 | No clear difference | |
| N4 | Stocks that were beating the market in the year before, against laggards | Winners do better by 1 to 4 points | Momentum |
| N5 | A second shock within 12 months | Worse than a first one by 2 to 5 points | Trouble comes in clusters |
| N6 | Shocks while the S&P is 10%+ below its high | Better by 3 points or more | Panic is widest then |
| N7 | In hindsight: profit lower a year or so later ("problem") against profit higher ("panic") | Problem -8 to -15 points over 12 months, panic +5 to +10 | If this gap is small, even a perfect judge can't make money |
| N8 | Shorting every shock | Loses money in plain dollars in both periods | The market rises most of the time |

Slow version (10 trading days, 15 points or more below the S&P) and a lower bar (7 points in a day) are run as checks on N1 and N2 only.
Variants counted: 8 questions, 2 extra shock definitions, 4 horizons. With about 20 looks, one t-value of 2 is expected from luck alone;
I will only build a rule on something that has the same sign in both periods and a t-value near 3.

## Second round

Written 01 Jan 2027, 00:26 UTC, after seeing N1 to N8 and before running the lines below.

First round in short: big falls are a coin flip over 6 months, shorting them all loses heavily, and even companies whose profit later fell
beat the S&P after 12 months. So the short side needs a closer look before money, even paper money, goes on it.

| # | Question | Guess | Why |
|---|---|---|---|
| N9 | N7 again with medians, and without the two largest winners | Panic still ahead of problem by 5 to 10 points at 6 months; the 12-month "problem" figure turns negative | The averages look driven by a few huge rebounds |
| N10 | Do shorts pay when the trouble is severe (profit more than halved or a loss)? | Yes, -5 to -12 points against the S&P at 6 months | |
| N11 | What does waiting one day cost (close of the shock day to the next close)? | Under 1 point either way | So reading the news at night is fast enough |
| N12 | How often must the judge be right? | About 55% for buys, over 70% for shorts | Costs, and the rebounds hurt shorts more |
| N13 | A stop on shorts: leave when the stock is 25% above our price (also tried: 50%) | Costs little on real problems, halves the damage of wrong shorts | A short can lose more than was put in |

N13 added 01 Jan 2027, 00:28 UTC, before it was run.

01 Jan 2027, 00:28 UTC: data fix after round three. Trina Solar (a Chinese share traded as a receipt) was counted as one of the 200 largest US companies; such shares are now left out and all rounds were run again. Same questions, no new ones.

## Blind test of the judge

Written 01 Jan 2027, 03:29 UTC, before any case was put to an AI.

The judge rules on 267 past falls from the company's own announcement, rewritten without names, dates or amounts. It rules twice on the same text: plain, and with the
Buffett and Munger lessons (`LESSONS` in quantin/watch/trial.py). Cases the strong model can name are left out. It has no web search here, so the live judge should do a little better.

| # | Question | Guess | Why |
|---|---|---|---|
| B1 | When it says scare, how often is it one? (53% of all cases are) | 62% to 68% | Results and forecasts show some of the trouble already |
| B2 | When it says problem, how often is it one? (23% are) | 35% to 45% | Halved profits are hard to see a year ahead; most come from slumps nobody announced |
| B3 | Result of its trades over 6 months, against the S&P 500 | Buys +1 to +3 points, shorts +2 to +5 | From B1, B2 and the table of outcomes |
| B4 | Do the lessons help? | Hardly: less than 3 points more often right | The model has read Buffett already |
| B5 | Share of cases it recognises after the rewrite | Under 10% | |

**How it will be read.** The lessons stay in only if they are right more often in scares and problems together, and not worse in either 2012-19 or 2020-23. If the judge without them is right
less than 60% of the time on scares, the desk keeps trading on paper but I won't suggest real money for it.
