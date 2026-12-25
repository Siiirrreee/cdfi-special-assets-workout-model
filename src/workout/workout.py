"""Compare workout strategies for a non-performing loan by expected present value of recovery.

Options:
  1. Loan modification: rate cut, 12 months interest-only, then amortizing; 60-month term
     ending in a refinance (balloon). A re-default probability sends part of the outcome
     to the foreclosure path after month 18.
  2. Note sale / discounted payoff now.
  3. Foreclosure and OREO sale, with legal costs, time to title, carrying costs,
     property cash flow while held, a distressed-sale haircut and guarantor recourse.
All cash flows are monthly and discounted at the lender's required return.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class WorkoutInputs:
    loan_id: str
    balance: float
    note_rate: float
    noi: float                       # current annual net operating income
    collateral_value: float          # as-is appraised value
    guarantor: bool = False
    discount_rate: float = 0.08      # lender's required annual return on recovery
    # Modification
    mod_rate: float = 0.035
    mod_io_months: int = 12
    mod_amort_years: int = 30
    mod_term_months: int = 60
    redefault_prob: float | None = None   # None = set from the modified DSCR (see redefault_from_dscr)
    redefault_month: int = 18
    # Note sale
    note_sale_pct: float = 0.65      # bid as % of balance
    note_sale_cost_pct: float = 0.01
    note_sale_month: int = 2
    # Foreclosure / OREO
    months_to_title: int = 12
    oreo_hold_months: int = 9
    legal_costs: float = 150_000
    carry_pct_value: float = 0.035   # annual taxes, insurance, maintenance while held
    distressed_haircut: float = 0.10
    selling_costs: float = 0.08
    noi_collected_share: float = 0.5  # share of NOI captured (receiver) before title
    guarantor_recovery_pct: float = 0.20
    extra: dict = field(default_factory=dict)


def _pv(cf: np.ndarray, annual: float) -> float:
    m = (1 + annual) ** (1 / 12) - 1
    return float(np.sum(cf / (1 + m) ** np.arange(len(cf))))


def foreclosure_cf(w: WorkoutInputs, start: int = 0) -> np.ndarray:
    """Monthly lender cash flows for the foreclosure path, beginning at month `start`."""
    sale_m = start + w.months_to_title + w.oreo_hold_months
    cf = np.zeros(sale_m + 7)
    for t in range(start + 1, start + w.months_to_title + 1):          # legal process
        cf[t] += -w.legal_costs / w.months_to_title + w.noi_collected_share * w.noi / 12
    for t in range(start + w.months_to_title + 1, sale_m + 1):          # OREO hold
        cf[t] += w.noi / 12 - w.carry_pct_value * w.collateral_value / 12
    net_sale = w.collateral_value * (1 - w.distressed_haircut) * (1 - w.selling_costs)
    cf[sale_m] += net_sale
    if w.guarantor:
        cf[sale_m + 6] += max(w.balance - net_sale, 0) * w.guarantor_recovery_pct
    return cf


def modification_cf(w: WorkoutInputs, performs: bool) -> np.ndarray:
    r = w.mod_rate / 12
    n_am = w.mod_amort_years * 12
    pmt = w.balance * r / (1 - (1 + r) ** -n_am)
    cf = np.zeros(w.mod_term_months + 1)
    bal = w.balance
    end = w.mod_term_months if performs else w.redefault_month
    for t in range(1, end + 1):
        if t <= w.mod_io_months:
            cf[t] = bal * r
        else:
            interest = bal * r
            cf[t] = pmt
            bal -= pmt - interest
    if performs:
        cf[w.mod_term_months] += bal                                     # balloon refinance
        return cf
    fc = foreclosure_cf(w, start=w.redefault_month)
    out = np.zeros(max(len(cf), len(fc)))
    out[: len(cf)] += cf
    out[: len(fc)] += fc
    return out


def mod_payment_dscr(w: WorkoutInputs) -> dict:
    r = w.mod_rate / 12
    io = w.balance * w.mod_rate
    pmt = 12 * w.balance * r / (1 - (1 + r) ** -(w.mod_amort_years * 12))
    return {"io_dscr": w.noi / io, "amortizing_dscr": w.noi / pmt}


def redefault_from_dscr(amortizing_dscr: float) -> float:
    """Re-default risk rises as the modified payment gets harder to cover:
    10% at a 1.25x DSCR or better, +15 pts for every 0.10x below that, capped at 90%."""
    return float(min(0.90, max(0.10, 0.10 + 1.5 * (1.25 - amortizing_dscr))))


def evaluate(w: WorkoutInputs) -> dict:
    if w.redefault_prob is None:
        w = WorkoutInputs(**{**w.__dict__, "redefault_prob": redefault_from_dscr(mod_payment_dscr(w)["amortizing_dscr"])})
    mod_perf = _pv(modification_cf(w, True), w.discount_rate)
    mod_fail = _pv(modification_cf(w, False), w.discount_rate)
    mod = (1 - w.redefault_prob) * mod_perf + w.redefault_prob * mod_fail
    sale = np.zeros(w.note_sale_month + 1)
    sale[w.note_sale_month] = w.balance * w.note_sale_pct * (1 - w.note_sale_cost_pct)
    note = _pv(sale, w.discount_rate)
    fc = _pv(foreclosure_cf(w), w.discount_rate)
    opts = {"Loan modification": mod, "Note sale": note, "Foreclosure / OREO": fc}
    best = max(opts, key=opts.get)
    return {
        "loan_id": w.loan_id,
        "options": opts,
        "recovery_pct": {k: 100 * v / w.balance for k, v in opts.items()},
        "best": best,
        "mod_if_performs": mod_perf,
        "mod_if_redefaults": mod_fail,
        "redefault_prob": w.redefault_prob,
        **mod_payment_dscr(w),
    }


def breakeven_redefault(w: WorkoutInputs) -> float:
    """Re-default probability at which modification and the best alternative are worth the same."""
    e = evaluate(w)
    if w.redefault_prob is None:
        w = WorkoutInputs(**{**w.__dict__, "redefault_prob": e["redefault_prob"]})
    alt = max(e["options"]["Note sale"], e["options"]["Foreclosure / OREO"])
    p, f = e["mod_if_performs"], e["mod_if_redefaults"]
    if p == f:
        return float("nan")
    return float(np.clip((p - alt) / (p - f), 0, 1))


def value_sensitivity(w: WorkoutInputs, shocks=(-0.30, -0.20, -0.10, 0.0, 0.10)) -> list[dict]:
    rows = []
    for s in shocks:
        ww = WorkoutInputs(**{**w.__dict__, "collateral_value": w.collateral_value * (1 + s)})
        e = evaluate(ww)
        rows.append({"collateral_shock_%": 100 * s, **{k: 100 * v / w.balance for k, v in e["options"].items()},
                     "best": e["best"]})
    return rows
