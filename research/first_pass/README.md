# First pass at the full record (2026-11-14)

Exploratory only. Uses SEC data alone: public float (10-K cover page, end of fiscal Q2)
as a rough stand-in for market value, matched to the same-date balance sheet.

- `data/public_float.csv`, `data/entity_names.csv`: extracted from the raw companyfacts files.
- `build.py`: builds the case table (float + first-filed balance sheet).
- `outcomes.py`, `look.py`: two-year outcomes and name samples.

Known limits: float excludes affiliates' shares (controlled companies look too cheap);
"stopped filing" has no reason attached yet; no returns. Paths inside the scripts point
at the workspace where it was run and need changing to run elsewhere.
Results and caveats: Claude Doc "Quantin: Case Library and Reason Types (Phase 0)", section 7.
