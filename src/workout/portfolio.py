"""Synthetic community development loan portfolio, risk ratings, accrual status,
compliance flags and allowance (CECL individually evaluated + pooled).

All loans and borrowers are fictional. Thresholds are illustrative policy choices,
written as constants so they can be read and changed in one place.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SECTORS = {
    # sector: (balance range $M, collateral type, share of portfolio)
    "Affordable housing": ((2.0, 12.0), "Multifamily", 0.35),
    "Health center": ((1.5, 8.0), "Medical office", 0.15),
    "Charter school": ((2.0, 10.0), "School facility", 0.15),
    "Community facility": ((0.8, 5.0), "Special purpose", 0.10),
    "Small business": ((0.25, 2.5), "Business assets / RE", 0.15),
    "Healthy food retail": ((1.0, 6.0), "Retail", 0.10),
}

GRADE_NAMES = {1: "Pass 1", 2: "Pass 2", 3: "Pass 3", 4: "Pass 4", 5: "Pass/Watch 5",
               6: "Special Mention", 7: "Substandard", 8: "Doubtful", 9: "Loss"}

# Policy thresholds (illustrative)
SELLING_COSTS = 0.08            # costs to sell collateral, % of value
POOLED_LOSS_RATE = {1: 0.003, 2: 0.005, 3: 0.008, 4: 0.012, 5: 0.02, 6: 0.04}


def make_portfolio(n: int = 40, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sectors = rng.choice(list(SECTORS), size=n, p=[v[2] for v in SECTORS.values()])
    rows = []
    for i, s in enumerate(sectors, start=1):
        lo, hi = SECTORS[s][0]
        bal = round(rng.uniform(lo, hi) * 1e6, -3)
        rate = round(rng.uniform(0.045, 0.075), 4)
        amort = int(rng.choice([25, 30])) if s != "Small business" else 10
        ann_ds = bal * rate / (1 - (1 + rate) ** -amort)
        # Most loans are healthy; a stressed tail drives the special assets book
        stress = rng.random()
        if stress < 0.70:
            dscr = rng.uniform(1.20, 1.90)
            dpd = 0
        elif stress < 0.85:
            dscr = rng.uniform(1.00, 1.20)
            dpd = int(rng.choice([0, 0, 30]))
        else:
            dscr = rng.uniform(0.55, 1.00)
            dpd = int(rng.choice([30, 60, 90, 120, 180]))
        noi = dscr * ann_ds
        ltv = rng.uniform(0.55, 0.85) if stress < 0.85 else rng.uniform(0.80, 1.25)
        rows.append({
            "loan_id": f"CD-{1000 + i}",
            "borrower": f"Borrower {i:02d}",
            "sector": s,
            "collateral_type": SECTORS[s][1],
            "structure": "Participation" if rng.random() < 0.2 else "Direct",
            "balance": bal,
            "rate": rate,
            "amort_years": amort,
            "months_to_maturity": int(rng.integers(3, 96)),
            "annual_debt_service": round(ann_ds, 0),
            "noi": round(noi, 0),
            "collateral_value": round(bal / ltv, -3),
            "days_past_due": dpd,
            "days_cash_on_hand": int(rng.uniform(15, 60) if stress >= 0.85 else rng.uniform(45, 240)),
            "guarantor": "Yes" if rng.random() < 0.45 else "No",
            "property_tax_current": "No" if (stress >= 0.85 and rng.random() < 0.5) else "Yes",
            "insurance_current": "No" if (stress >= 0.80 and rng.random() < 0.3) else "Yes",
            "financials_received": "No" if (stress >= 0.70 and rng.random() < 0.35) else "Yes",
        })
    return pd.DataFrame(rows)


def risk_grade(r: pd.Series) -> int:
    """Rules-based 1-9 grade. Same logic is written as an Excel formula in excel.py."""
    dscr = r["noi"] / r["annual_debt_service"]
    ltv = r["balance"] / r["collateral_value"]
    dpd = r["days_past_due"]
    if dpd >= 90 and ltv > 1.0:
        return 8
    if dpd >= 60 or dscr < 1.0 or ltv > 1.0:
        return 7
    compliance_gap = (r["property_tax_current"] == "No" or r["insurance_current"] == "No"
                      or r["financials_received"] == "No")
    if dscr < 1.15 or dpd >= 30 or compliance_gap:
        return 6
    if dscr >= 1.60 and ltv <= 0.65:
        return 2
    if dscr >= 1.40 and ltv <= 0.75:
        return 3
    if dscr >= 1.25:
        return 4
    return 5


def assess(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["dscr"] = df["noi"] / df["annual_debt_service"]
    df["ltv"] = df["balance"] / df["collateral_value"]
    df["grade"] = df.apply(risk_grade, axis=1)
    df["grade_name"] = df["grade"].map(GRADE_NAMES)
    # Non-accrual: 90+ days past due, Doubtful, or Substandard with DSCR under 0.80
    df["non_accrual"] = np.where((df["days_past_due"] >= 90) | (df["grade"] >= 8)
                                 | ((df["grade"] == 7) & (df["dscr"] < 0.80)), "Yes", "No")
    # CECL: Substandard and worse are individually evaluated as collateral-dependent
    df["individually_evaluated"] = np.where(df["grade"] >= 7, "Yes", "No")
    net_coll = df["collateral_value"] * (1 - SELLING_COSTS)
    ind = np.maximum(df["balance"] - net_coll, 0)
    pooled = df["balance"] * df["grade"].map(POOLED_LOSS_RATE).fillna(0)
    df["allowance"] = np.where(df["individually_evaluated"] == "Yes", ind, pooled).round(0)
    df["compliance_flags"] = df.apply(_flags, axis=1)
    df["special_assets"] = np.where(df["grade"] >= 6, "Yes", "No")
    return df


def _flags(r) -> str:
    f = []
    if r["property_tax_current"] == "No":
        f.append("Property tax delinquent")
    if r["insurance_current"] == "No":
        f.append("Insurance lapsed")
    if r["financials_received"] == "No":
        f.append("Annual financials missing")
    if r["months_to_maturity"] <= 6:
        f.append("Matures within 6 months")
    return "; ".join(f)


def summary(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("grade_name", sort=False).agg(loans=("loan_id", "count"), balance=("balance", "sum"),
                                                 allowance=("allowance", "sum"))
    order = [GRADE_NAMES[k] for k in sorted(GRADE_NAMES) if GRADE_NAMES[k] in g.index]
    g = g.loc[order]
    g["share_of_balance_%"] = 100 * g["balance"] / df["balance"].sum()
    return g.reset_index()
