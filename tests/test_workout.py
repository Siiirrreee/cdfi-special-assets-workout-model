import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from workout.portfolio import assess, make_portfolio, risk_grade  # noqa: E402
from workout.workout import WorkoutInputs, _pv, evaluate, foreclosure_cf, modification_cf, redefault_from_dscr  # noqa: E402


@pytest.fixture(scope="module")
def df():
    return assess(make_portfolio())


def test_grades_in_range_and_rules(df):
    assert df["grade"].between(1, 9).all()
    assert (df.loc[df["days_past_due"] >= 90, "grade"] >= 7).all()
    assert (df.loc[df["dscr"] < 1.0, "grade"] >= 7).all()


def test_non_accrual_for_90_days_past_due(df):
    assert (df.loc[df["days_past_due"] >= 90, "non_accrual"] == "Yes").all()


def test_individual_allowance_is_collateral_shortfall(df):
    r = df[df["grade"] >= 7].iloc[0]
    expected = max(r["balance"] - r["collateral_value"] * 0.92, 0)
    assert r["allowance"] == pytest.approx(round(expected, 0))


def test_modification_that_performs_returns_par_at_note_rate():
    # Discounting a performing modification at its own rate gives back the balance
    w = WorkoutInputs("T", 1_000_000, 0.06, 100_000, 1_200_000, mod_rate=0.06, discount_rate=0.06)
    m = (1.06) ** (1 / 12) - 1
    cf = modification_cf(w, True)
    pv = float(np.sum(cf / (1 + 0.005) ** np.arange(len(cf))))
    assert pv == pytest.approx(1_000_000, rel=1e-9)


def test_foreclosure_recovery_rises_with_collateral():
    lo = WorkoutInputs("T", 1e6, 0.06, 50_000, 800_000)
    hi = WorkoutInputs("T", 1e6, 0.06, 50_000, 1_000_000)
    assert _pv(foreclosure_cf(hi), 0.08) > _pv(foreclosure_cf(lo), 0.08)


def test_redefault_curve():
    assert redefault_from_dscr(1.5) == 0.10
    assert redefault_from_dscr(0.5) == 0.90
    assert redefault_from_dscr(1.05) == pytest.approx(0.40)


def test_best_option_is_max():
    e = evaluate(WorkoutInputs("T", 5e6, 0.06, 300_000, 4.5e6, guarantor=True))
    assert e["options"][e["best"]] == max(e["options"].values())
