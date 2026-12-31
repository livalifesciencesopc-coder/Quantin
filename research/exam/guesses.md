# The clean exam: v6 and Eight on 1999-2012. Written before a single report was downloaded

Written: 2026-12-30 19:29 UTC

**What.** Run v6 exactly as frozen (`quantin/core_v6_frozen.json`) and Eight exactly as written in `quantin/lab.py` on years neither was ever tested on.
Accounts come from the original yearly reports (first-filed figures only), read by an AI model; prices are the ones we hold.

**Period.** First check 31 March 2000 (it needs yearly accounts from 1995 on), last check 30 September 2011, measured to 31 March 2012, when the
known results begin. If 31 March 1999 and 30 September 1999 can also be built with at least 80 of the 100 largest companies having five years of
accounts, they are reported too, separately. The main result is the one from 31 March 2000. Halves: 2000-2005 and 2006-2012.

**Before the return is looked at**, the accounts must pass:
1. Accuracy: for 2009-2011, at least 95% of the figures within 1% of the SEC's own computer-readable data.
2. Coverage: five years of accounts for at least 80 of the 100 largest non-financial companies at each check. Missing ones are listed by name.
3. Share counts from the report covers, corrected for splits between the cover date and the check.

**Rules.** Nothing in v6 or Eight is changed to fit. Same costs (0.05% a side). Delisted companies included. One run counts; any bug found afterwards is
reported with the result before and after the fix.

| # | Question | Guess | Why |
|---|---|---|---|
| E1 | v6 against the S&P, 31 Mar 2000 - 31 Mar 2012 | Ahead by 2 to 4 points a year | The S&P made about 1% a year; quality held up better in both crashes (60-year check), but v6 will own Cisco, Microsoft and Intel near their peak |
| E2 | v6's return over those 12 years | 3% to 5% a year | |
| E3 | v6's worst fall | -45% to -55%, about the same as the S&P | Weighted by size, it starts full of the giants of 2000 |
| E4 | Ahead of the S&P in both halves? | Yes, narrowly in the second | |
| E5 | Eight against v6 | Behind by 0 to 3 points | Eight names in equal money at the top of a bubble; fast growers lagged slow ones for 48 years |

**How it will be read.** v6 ahead of the S&P by 2 points or more in total and not behind in either half: the rule has real support outside its own years.
Between 0 and 2: weak support, in line with the 60-year check. Behind: v6's record is a product of 2012-2023, and I will say so.

**31 Dec 2026, still before any report was downloaded.** Two corrections to the company list, no change to the guesses:

- Schering-Plough was missing. It filed under what is now Merck's SEC number until November 2009, so only Merck was picked up. It was one of the largest and most profitable companies in 2000 and fell hard later, so leaving it out would have flattered the rule. It now has its own accounts (`SHARED` in panel.py).
- Johnson Controls and Tyco share a number the same way. They are now separate: 53669 is Johnson Controls, 833444 is Tyco.
- 58 companies that changed their SEC number get their earlier reports by name (`data/exam/names.csv`), such as Google before Alphabet and America Online before Time Warner.
