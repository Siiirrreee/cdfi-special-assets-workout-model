"""Formula-driven Excel workbook: Summary, Portfolio (grades, accrual, allowance as formulas),
Watchlist and a Workout sheet whose option values are Excel formulas."""
from __future__ import annotations

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col

from .portfolio import GRADE_NAMES, POOLED_LOSS_RATE, SELLING_COSTS
from .workout import WorkoutInputs

HEAD = PatternFill("solid", fgColor="1F3864")
HFONT = Font(bold=True, color="FFFFFF")
BLUE = Font(color="0000CC")
INPUT = PatternFill("solid", fgColor="FFF2CC")
BOLD = Font(bold=True)

PORT_COLS = ["loan_id", "borrower", "sector", "collateral_type", "structure", "balance", "rate", "amort_years",
             "months_to_maturity", "annual_debt_service", "noi", "collateral_value", "days_past_due",
             "days_cash_on_hand", "guarantor", "property_tax_current", "insurance_current", "financials_received"]
FORMULA_COLS = ["DSCR", "LTV", "Risk grade", "Non-accrual", "Allowance", "Special assets"]


def _header(ws, row, names):
    for j, h in enumerate(names, start=1):
        c = ws.cell(row, j, h)
        c.font, c.fill = HFONT, HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _portfolio(ws, df: pd.DataFrame) -> dict:
    ws["A1"] = "Loan portfolio (fictional). Blue = input; grade, accrual and allowance are formulas"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "Costs to sell collateral"
    ws["B2"] = SELLING_COSTS
    ws["B2"].font, ws["B2"].fill, ws["B2"].number_format = BLUE, INPUT, "0%"
    # pooled loss rates by grade, in a small lookup table to the right
    names = PORT_COLS + FORMULA_COLS
    lk = len(names) + 2
    ws.cell(2, lk, "Grade").font = BOLD
    ws.cell(2, lk + 1, "Pooled loss rate").font = BOLD
    for i, g in enumerate(range(1, 10)):
        ws.cell(3 + i, lk, g)
        c = ws.cell(3 + i, lk + 1, POOLED_LOSS_RATE.get(g, 0))
        c.number_format, c.font, c.fill = "0.0%", BLUE, INPUT
    lkr = f"${col(lk)}$3:${col(lk + 1)}$11"
    _header(ws, 4, [n.replace("_", " ").capitalize() if n in PORT_COLS else n for n in names])
    C = {n: col(j) for j, n in enumerate(names, start=1)}
    first = 5
    for i, r in enumerate(df[PORT_COLS].itertuples(index=False), start=first):
        for j, v in enumerate(r, start=1):
            c = ws.cell(i, j, v)
            if j > 5:
                c.font = BLUE
        x = lambda n: f"{C[n]}{i}"
        ws[f"{C['DSCR']}{i}"] = f"={x('noi')}/{x('annual_debt_service')}"
        ws[f"{C['LTV']}{i}"] = f"={x('balance')}/{x('collateral_value')}"
        gap = f'OR({x("property_tax_current")}="No",{x("insurance_current")}="No",{x("financials_received")}="No")'
        d, l, dpd = x("DSCR"), x("LTV"), x("days_past_due")
        ws[f"{C['Risk grade']}{i}"] = (
            f"=IF(AND({dpd}>=90,{l}>1),8,IF(OR({dpd}>=60,{d}<1,{l}>1),7,IF(OR({d}<1.15,{dpd}>=30,{gap}),6,"
            f"IF(AND({d}>=1.6,{l}<=0.65),2,IF(AND({d}>=1.4,{l}<=0.75),3,IF({d}>=1.25,4,5))))))")
        g = x("Risk grade")
        ws[f"{C['Non-accrual']}{i}"] = f'=IF(OR({dpd}>=90,{g}>=8,AND({g}=7,{d}<0.8)),"Yes","No")'
        ws[f"{C['Allowance']}{i}"] = (f"=ROUND(IF({g}>=7,MAX({x('balance')}-{x('collateral_value')}*(1-$B$2),0),"
                                      f"{x('balance')}*VLOOKUP({g},{lkr},2,FALSE)),0)")
        ws[f"{C['Special assets']}{i}"] = f'=IF({g}>=6,"Yes","No")'
        for n, fmt in [("balance", "$#,##0"), ("annual_debt_service", "$#,##0"), ("noi", "$#,##0"),
                       ("collateral_value", "$#,##0"), ("rate", "0.00%"), ("DSCR", "0.00x"), ("LTV", "0%"),
                       ("Allowance", "$#,##0")]:
            ws[f"{C[n]}{i}"].number_format = fmt
    last = first + len(df) - 1
    for j in range(1, len(names) + 1):
        ws.column_dimensions[col(j)].width = 14
    ws.row_dimensions[4].height = 32
    ws.freeze_panes = "C5"
    return {"C": C, "first": first, "last": last}


def _summary(ws, P: dict) -> None:
    C, f, l = P["C"], P["first"], P["last"]
    rng = lambda n: f"Portfolio!${C[n]}${f}:${C[n]}${l}"
    ws["A1"] = "Special assets summary (live formulas)"
    ws["A1"].font = Font(bold=True, size=13)
    _header(ws, 3, ["Risk grade", "Name", "Loans", "Balance", "% of balance", "Allowance"])
    for i, g in enumerate(range(1, 10), start=4):
        ws.cell(i, 1, g)
        ws.cell(i, 2, GRADE_NAMES[g])
        ws.cell(i, 3, f"=COUNTIF({rng('Risk grade')},A{i})")
        ws.cell(i, 4, f"=SUMIF({rng('Risk grade')},A{i},{rng('balance')})").number_format = "$#,##0"
        ws.cell(i, 5, f"=D{i}/SUM({rng('balance')})").number_format = "0.0%"
        ws.cell(i, 6, f"=SUMIF({rng('Risk grade')},A{i},{rng('Allowance')})").number_format = "$#,##0"
    rows = [
        ("Total portfolio", f"=SUM({rng('balance')})", "$#,##0"),
        ("Special assets (grade 6+) balance", f"=SUMIF({rng('Special assets')},\"Yes\",{rng('balance')})", "$#,##0"),
        ("Classified (grade 7+) balance", f"=SUMIF({rng('Risk grade')},\">=7\",{rng('balance')})", "$#,##0"),
        ("Non-accrual loans", f"=COUNTIF({rng('Non-accrual')},\"Yes\")", "0"),
        ("Non-accrual balance", f"=SUMIF({rng('Non-accrual')},\"Yes\",{rng('balance')})", "$#,##0"),
        ("Total allowance", f"=SUM({rng('Allowance')})", "$#,##0"),
        ("Allowance / total loans", "=B19/B14", "0.00%"),
    ]
    for i, (label, fml, fmt) in enumerate(rows, start=14):
        ws.cell(i, 1, label).font = BOLD
        c = ws.cell(i, 2, fml)
        c.number_format = fmt
    ws.column_dimensions["A"].width = 34
    for j in "BCDEF":
        ws.column_dimensions[j].width = 16


def _watchlist(ws, df: pd.DataFrame, actions: dict) -> None:
    ws["A1"] = "Watchlist: grade 6 and worse, with compliance flags and next step"
    ws["A1"].font = Font(bold=True, size=13)
    cols = ["loan_id", "sector", "structure", "balance", "dscr", "ltv", "days_past_due", "grade_name",
            "non_accrual", "allowance", "compliance_flags"]
    _header(ws, 3, [c.replace("_", " ").capitalize() for c in cols] + ["Next step"])
    w = df[df["grade"] >= 6].sort_values("grade", ascending=False)
    for i, r in enumerate(w.itertuples(index=False), start=4):
        for j, c in enumerate(cols, start=1):
            v = getattr(r, c)
            cell = ws.cell(i, j, v)
            if c in ("balance", "allowance"):
                cell.number_format = "$#,##0"
            if c == "dscr":
                cell.number_format = "0.00x"
            if c == "ltv":
                cell.number_format = "0%"
        ws.cell(i, len(cols) + 1, actions.get(r.loan_id, ""))
    for j, wd in enumerate([10, 18, 12, 13, 8, 8, 8, 16, 10, 12, 40, 60], start=1):
        ws.column_dimensions[col(j)].width = wd


WORKOUT_ROWS = [
    # (label, key or None, format) ; key = WorkoutInputs field (input) ; None = formula row
    ("Loan", "loan_id", None),
    ("Balance", "balance", "$#,##0"),
    ("Current NOI (annual)", "noi", "$#,##0"),
    ("As-is collateral value", "collateral_value", "$#,##0"),
    ("Guarantor (1 = yes)", "guarantor", "0"),
    ("Required return (discount rate)", "discount_rate", "0.0%"),
    ("Modified rate", "mod_rate", "0.00%"),
    ("Interest-only months", "mod_io_months", "0"),
    ("Amortization (years)", "mod_amort_years", "0"),
    ("Modified term (months)", "mod_term_months", "0"),
    ("Re-default month", "redefault_month", "0"),
    ("Note sale bid (% of balance)", "note_sale_pct", "0%"),
    ("Note sale costs", "note_sale_cost_pct", "0.0%"),
    ("Note sale month", "note_sale_month", "0"),
    ("Months to title", "months_to_title", "0"),
    ("OREO hold months", "oreo_hold_months", "0"),
    ("Legal costs", "legal_costs", "$#,##0"),
    ("Carrying costs (% value / yr)", "carry_pct_value", "0.0%"),
    ("Distressed sale haircut", "distressed_haircut", "0%"),
    ("Selling costs", "selling_costs", "0%"),
    ("NOI collected before title", "noi_collected_share", "0%"),
    ("Guarantor recovery (% of deficiency)", "guarantor_recovery_pct", "0%"),
]


def _workout(ws, loans: list[WorkoutInputs]) -> None:
    ws["A1"] = "Workout options: expected PV of recovery (every result is a formula; change any blue input)"
    ws["A1"].font = Font(bold=True, size=13)
    _header(ws, 3, ["Input / result"] + [w.loan_id for w in loans])
    R = {}
    for i, (label, key, fmt) in enumerate(WORKOUT_ROWS, start=4):
        ws.cell(i, 1, label)
        R[key] = i
        for j, w in enumerate(loans, start=2):
            v = getattr(w, key)
            v = int(v) if key == "guarantor" else v
            c = ws.cell(i, j, v)
            if key != "loan_id":
                c.font, c.fill = BLUE, INPUT
            if fmt:
                c.number_format = fmt
    r0 = 4 + len(WORKOUT_ROWS) + 1
    calc = [
        ("Monthly discount rate", "=(1+{discount_rate})^(1/12)-1", "0.000%"),
        ("Monthly modified rate", "={mod_rate}/12", "0.000%"),
        ("Amortizing payment (monthly)", "=PMT({m_r},{mod_amort_years}*12,-{balance})", "$#,##0"),
        ("Modified DSCR, interest-only", "={noi}/({balance}*{mod_rate})", "0.00x"),
        ("Modified DSCR, amortizing", "={noi}/(12*{pmt})", "0.00x"),
        ("Re-default probability", "=MIN(0.9,MAX(0.1,0.1+1.5*(1.25-{am_dscr})))", "0%"),
        ("Net sale proceeds", "={collateral_value}*(1-{distressed_haircut})*(1-{selling_costs})", "$#,##0"),
        ("PV foreclosure path (from month 0)",
         "=PV({m_d},{months_to_title},-(-{legal_costs}/{months_to_title}+{noi_collected_share}*{noi}/12))"
         "+PV({m_d},{oreo_hold_months},-({noi}/12-{carry_pct_value}*{collateral_value}/12))/(1+{m_d})^{months_to_title}"
         "+{net_sale}/(1+{m_d})^({months_to_title}+{oreo_hold_months})"
         "+{guarantor}*MAX({balance}-{net_sale},0)*{guarantor_recovery_pct}/(1+{m_d})^({months_to_title}+{oreo_hold_months}+6)",
         "$#,##0"),
        ("PV modification if it performs",
         "=PV({m_d},{mod_io_months},-{balance}*{m_r})"
         "+PV({m_d},{mod_term_months}-{mod_io_months},-{pmt})/(1+{m_d})^{mod_io_months}"
         "+FV({m_r},{mod_term_months}-{mod_io_months},{pmt},-{balance})/(1+{m_d})^{mod_term_months}", "$#,##0"),
        ("PV modification if it re-defaults",
         "=PV({m_d},{mod_io_months},-{balance}*{m_r})"
         "+PV({m_d},{redefault_month}-{mod_io_months},-{pmt})/(1+{m_d})^{mod_io_months}"
         "+{fc}/(1+{m_d})^{redefault_month}", "$#,##0"),
        ("Option 1: Loan modification (expected PV)", "=(1-{p})*{mod_perf}+{p}*{mod_fail}", "$#,##0"),
        ("Option 2: Note sale (PV)", "={balance}*{note_sale_pct}*(1-{note_sale_cost_pct})/(1+{m_d})^{note_sale_month}", "$#,##0"),
        ("Option 3: Foreclosure / OREO (PV)", "={fc}", "$#,##0"),
        ("Recovery: modification", "={opt1}/{balance}", "0.0%"),
        ("Recovery: note sale", "={opt2}/{balance}", "0.0%"),
        ("Recovery: foreclosure / OREO", "={opt3}/{balance}", "0.0%"),
        ("Recommended strategy",
         '=IF(AND({opt1}>={opt2},{opt1}>={opt3}),"Loan modification",IF({opt2}>={opt3},"Note sale","Foreclosure / OREO"))', None),
    ]
    keys = ["m_d", "m_r", "pmt", "io_dscr", "am_dscr", "p", "net_sale", "fc", "mod_perf", "mod_fail",
            "opt1", "opt2", "opt3", "rec1", "rec2", "rec3", "best"]
    for k, (label, _, _) in zip(keys, calc):
        R[k] = r0 + keys.index(k)
    ws.cell(r0 - 1, 1, "Calculations").font = BOLD
    for (label, fml, fmt), k in zip(calc, keys):
        i = R[k]
        ws.cell(i, 1, label).font = BOLD if label.startswith(("Option", "Recommended")) else Font()
        for j in range(2, 2 + len(loans)):
            cl = col(j)
            refs = {kk: f"{cl}{rr}" for kk, rr in R.items()}
            c = ws.cell(i, j, fml.format(**refs))
            if fmt:
                c.number_format = fmt
    ws.column_dimensions["A"].width = 40
    for j in range(2, 2 + len(loans)):
        ws.column_dimensions[col(j)].width = 18
    ws.freeze_panes = "B4"


def build(path: str, df: pd.DataFrame, loans: list[WorkoutInputs], actions: dict) -> None:
    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    P = _portfolio(wb.create_sheet("Portfolio"), df)
    _summary(s, P)
    _watchlist(wb.create_sheet("Watchlist"), df, actions)
    _workout(wb.create_sheet("Workout"), loans)
    wb.save(path)
