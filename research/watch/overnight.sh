#!/bin/bash
# Overnight run. Each step is independent; a failure in one does not stop the rest. Everything is also written to data/watch/overnight.log
# Usage:  cd ~/quantin && SEC_UA="Your Name you@example.com" caffeinate -i bash research/watch/overnight.sh
cd "$(dirname "$0")/../.." || exit 1
if [ -z "$SEC_UA" ]; then echo "Set SEC_UA first"; exit 1; fi
mkdir -p data/watch/history; LOG=data/watch/overnight.log; : > "$LOG"
step() { echo; echo "===== $1  ($(date '+%H:%M')) =====" | tee -a "$LOG"; shift; "$@" 2>&1 | tee -a "$LOG"; }
step "1 of 4: filing events for the 343 watchlist companies" python3 research/watch/sec_watch.py 120
step "2 of 4: term counts in filings and papers" python3 research/watch/term_counts.py 8
step "3 of 4: insider-transaction data sets 2011-2018" python3 research/watch/insider_bulk.py
step "4 of 4: 55,038 officer-change filings 2011-2018 (the long one)" python3 research/watch/officer_8k_history.py
echo "===== all steps finished ($(date '+%H:%M')) =====" | tee -a "$LOG"
