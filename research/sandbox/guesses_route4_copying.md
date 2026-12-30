# Route 4: copying famous investors (13F filings). Guesses written 29 Dec 2026, 22:55 London, before any run.
Data: data/ledger_quarters.parquet, 36 investors, 2000 to Q3 2026. Bought at the close of the first trading day after the filing was public
(real filing date where we have it, otherwise 46 days after quarter-end). Rebalanced each quarter. Train to 2011, validate 2012-2023. 2024-26 not read.
Known bias: the list was made recently from investors who are famous today, so their early record is flattered. Validation (2012 on) is less affected, because nearly all were famous by then.
D1 each investor's single largest holding, equal money              guess: 1-2 points over the S&P in training, level in validation. TRADE-OFF at most
D2 each investor's five largest, equal money                        guess: about the S&P
D3 most widely held (top 20 by number of these investors)           guess: about the S&P, slightly higher Sharpe
D4 new buys of 3%+ of the book, held 4 quarters                     guess: about the S&P
D5 new buys by two or more investors in the same quarter            guess: about the S&P, more volatile
D6 patient, concentrated investors only (Buffett, Munger, Akre, Ruane, Li Lu, Pabrai, Spier, Smith, Russo, Weitz, Hawkins, Klarman, Ackman, ValueAct, Gayner): five largest each   guess: slightly behind the S&P 2012-23 (value lagged)
D7 v6 holdings that at least two of these investors own at 3%+      guess: same growth as v6, fewer names
D8 companies of $1-20bn newly bought at 2%+ by a growth investor (Viking, Tiger Global, Coatue, Lone Pine, Baillie Gifford, Druckenmiller), held until sold   guess: strong to 2020, poor 2021-23; NO EDGE

## First look, 36 investors (run 29 Dec 2026, 22:50). D7 and D8 not run yet.
D1-D6: none validated against the S&P. Copying five largest, 2012-2023: 11 of 33 investors beat the S&P, 22 did not.

# All 80 on dataroma.com (his request, 29 Dec 2026, 22:51). Guesses written 29 Dec 2026, 22:55 London, before the filings of the 50 missing names were downloaded.
Same rules D1-D8, unchanged, on the full list (dataroma's 80 plus the 7 of ours that are not on it). Plus two new tests:
D9  does a good record last? Rank the investors by the copied five-largest result over the past 5 years, copy the best quarter of them for the next year, repeat yearly.
    Guess: no better than copying all of them; rank correlation between 2012-2017 and 2018-2023 near zero (between -0.2 and +0.2).
D10 how many of the 80 beat the S&P when copied, 2012-2023, and how many would by luck?
    Guess: 25-35% beat it. By luck alone (random five-stock portfolios from the 500 largest companies, same turnover) about the same share.
D1-D8 guesses for the 80: same as above. The bigger list adds many large-company quality and value managers, so results should move closer to the S&P, not further away.
Known bias: dataroma picked its names because they are famous now. That flatters every number here, so a "no" is a strong no and a "yes" is weak.
Verdict against the S&P and, for D7, against v6. Same costs. 2024-26 read once only for a rule that passes both periods.

D11 (written 30 Dec 2026, 00:18 UTC, before running): copy the whole filing at the investor's own weights (every position of 0.5%+), not five in equal money. Fairer to concentrated holders such as Berkshire (Apple was up to 48% of its book).
    Guess: 30-40% beat the S&P, results closer to the S&P than with five names, Berkshire a few points better than 8.7%.
