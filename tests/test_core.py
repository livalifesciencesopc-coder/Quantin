"""The frozen core rule must not change, and must still reproduce its recorded results."""
import hashlib
from pathlib import Path

import pytest

from quantin import core

# sha256 of quantin/core_v6_frozen.json as frozen on 2 Dec 2026. Changing the rule breaks this test on purpose.
FROZEN_SHA256 = "8d35345c7b3f8a3d8f45ddd70bd78bf87f689f815854997c9e292d59ad9ecf84"


def test_frozen_file_unchanged():
    assert hashlib.sha256(core.FROZEN_FILE.read_bytes()).hexdigest() == FROZEN_SHA256


def test_frozen_values():
    f = core.FROZEN
    assert (f["universe_largest"], f["roc_min"], f["roc_years"], f["roc_rule"]) == (100, 0.30, 5, "every year")
    assert (f["cash_rule"], f["net_debt_max_x_ebit"], f["exclude_capital_heavy"]) == (True, 2.0, True)
    assert (f["sell_after_failed_checks"], f["gamble_rule"]) == (4, True)


needs_data = pytest.mark.skipif(not Path("data/earnings_panel.csv").exists() or not Path("data/sandbox_v4/2026-09-30/key.csv").exists(),
                                reason="needs the local data folder")


@needs_data
def test_reproduces_training_and_exam():
    """30 Mar 2012 - 29 Dec 2023: 19.9% a year. Exam 29 Dec 2023 - 16 Nov 2026: +74.6% (21.3% a year)."""
    ar = core.build("2026-11-16")
    checks = core.run(ar)
    v = core.daily_value(checks, "2026-11-16")
    a = v.index[0]; m = v.index[v.index <= "2023-12-29"][-1]; z = v.index[-1]
    yrs = lambda x, y: (y - x).days / 365.25
    assert round((v[m] / v[a]) ** (1 / yrs(a, m)) - 1, 3) == 0.199
    assert round(v[z] / v[m] - 1, 3) == 0.746
    last = checks[-1]
    assert last["date"] == "2026-09-30" and len(last["weights"]) == 28
    assert set(last["bought"]) == {"FTNT", "MCK"} and set(last["sold"]) == {"HD", "LMT", "SBUX"}
