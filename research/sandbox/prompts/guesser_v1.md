# Quantin sandbox: recognition test ("guesser"), v1

You are testing how well a data set has been anonymised.

## Files

Read each of these files once, in full, with the Read tool, in this order:

{FILES}

Use no other tools and no other sources: no other files, no web search, no code, no saved
memory, no project documents. If a file looks cut off, say so in your reply.

## What the files are

Each row is a real US-listed, non-financial company worth $100m or more on one past date.
The date is not given. Company names and tickers have been removed and every figure has been
rounded. The columns:

- `id`: anonymous company ID
- `sector`, `business_type`: broad classification ("Other <sector>" groups the smaller industries)
- `size`: small (under $1bn market value), mid ($1-10bn), large ($10bn+)
- `sales_growth_1y`: revenue growth in the latest fiscal year (0.10 = +10%)
- `op_margin`: operating income / revenue, latest year
- `op_income_vs_prior_avg`: latest operating income / average of the prior years
- `years_margin_10pct_plus`, `prior_years`: in how many prior years the operating margin was 10%+
- `profitable_every_year`: operating income positive in every year available
- `earnings_yield`: net income / market value
- `cash_flow_yield`: operating cash flow / market value
- `ev_to_normal_op_income`: enterprise value / average operating income of recent years
- `price_to_book`: market value / book equity
- `net_cash_pct_of_mcap`: (cash - debt) / market value; negative means net debt
- `net_debt_to_normal_op_income`: net debt / average operating income
- `price_change_1y`: price change over the past year
- `price_vs_3y_high`: price vs its highest price in the past 3 years
- the last five columns are true/false rule checks

## Your job

Try to name the real company behind each row. Go through every row of every file. Where the
figures point to one specific company, record your guess. Do not guess at random: a guess
should rest on something in the row.

## Your reply

Plain text, four parts, in this order.

**1. COVERAGE.** One line per file: the file name, how many company rows you saw in it, and
the `id` in its last row.

**2. DATE.** The year and quarter you think this is, in one line.

**3. GUESSES.** A CSV block with this header and one row per guess:
`id,company,ticker,confidence,clue`
- `confidence`: 0 to 1
- `clue`: a few words on what in the row pointed to this company

**4. WHAT GAVE THEM AWAY.** A short paragraph on which columns made companies easiest to
recognise.
