# CDFI Special Assets Workout Model

A special assets toolkit for a **fictional $216.5M community development loan portfolio**: affordable housing, health centers, charter schools, community facilities, small business and healthy food retail. It does the core work of a special assets officer:

1. **Risk rating** on a 1–9 scale from DSCR, LTV, delinquency and compliance gaps
2. **Accrual status** (non-accrual rules) and the **CECL allowance**: individually evaluated, collateral-dependent loans plus pooled loss rates
3. A **watchlist** with compliance flags (property tax, insurance, annual financials, maturity) and next steps
4. A **workout comparison** for each non-accrual loan: loan modification vs. note sale vs. foreclosure/OREO, by expected present value of recovery

> **Question:** For each non-performing loan, which resolution recovers the most, and how sure are we?

![Workout comparison](visuals/workout_comparison.png)

## Results

| Portfolio | |
|---|---|
| Total loans | 40 loans, $216.5M |
| Special assets (grade 6+) | 6 loans, $29.3M (13.5%) |
| Classified (Substandard + Doubtful) | 4 loans, $19.2M |
| Non-accrual | 4 loans, $19.2M |
| Allowance (CECL) | $4.39M (2.03% of loans) |

![Portfolio by grade](visuals/portfolio_by_grade.png)

**Workout recommendations** (expected PV recovery as % of balance, discounted at 8%):

| Loan | Sector | Balance | DSCR / LTV | Modification | Note sale | Foreclosure / OREO | Recommendation |
|---|---|---|---|---|---|---|---|
| CD-1018 | Charter school | $6.96M | 0.61x / 108% | **74.5%** | 58.6% | 72.2% | Modify, but a close call |
| CD-1005 | Affordable housing | $5.15M | 0.97x / 100% | **82.3%** | 68.4% | 78.5% | Modify |
| CD-1031 | Health center (participation) | $3.69M | 0.71x / 106% | **78.1%** | 60.6% | 72.4% | Modify; coordinate with co-lender |
| CD-1007 | Affordable housing | $3.44M | 0.89x / 82% | 83.3% | 70.4% | **89.5%** | Foreclose and sell |

- **Collateral cover decides it.** Where the loan is underwater (LTV around 100% or more), modification wins because foreclosure costs, time and a distressed-sale haircut eat the collateral. CD-1007 has 18% equity cushion, so foreclosing and selling recovers about 90%.
- **Modification only works if the new payment is affordable.** CD-1018's modified amortizing payment is covered only 0.88x by current NOI, so the model puts re-default risk at 66%. Modification still edges out foreclosure (74.5% vs. 72.2%), but it needs enrollment recovery or a guarantor contribution to be durable.
- **Note sales are the weakest option** at the assumed bids (60–72% of balance), 10–20 points below the alternatives.
- **Collateral risk.** If CD-1018's collateral is worth 20% less, foreclosure recovery drops to 62% while modification holds at 68%, so the modification is the more resilient choice.

![Collateral sensitivity](visuals/collateral_sensitivity.png)

## How it works

| Piece | Detail |
|---|---|
| Risk grade (1–9) | Doubtful (8): 90+ days past due and LTV above 100%. Substandard (7): 60+ days, DSCR below 1.00x or LTV above 100%. Special Mention (6): DSCR below 1.15x, 30+ days, or a tax, insurance or financials gap. Pass 2–5 by DSCR and LTV |
| Non-accrual | 90+ days past due, Doubtful, or Substandard with DSCR below 0.80x |
| Allowance | Grade 7+ individually evaluated as collateral-dependent: balance minus collateral value net of 8% costs to sell. Pass and Special Mention loans: pooled loss rate by grade |
| Modification | Rate cut to 3.5%, 12 months interest-only, then 30-year amortization; 60-month term ending in a refinance. Re-default risk rises as the modified DSCR falls (10% at 1.25x or better, +15 pts per 0.10x below). Re-default leads to foreclosure starting at month 18 |
| Note sale | Bid as % of balance, 1% costs, closing in month 2 |
| Foreclosure / OREO | 12 months to title with legal costs and partial NOI collection by a receiver, 9-month OREO hold with carrying costs, 10% distressed haircut and 8% selling costs, plus 20% recovery of any deficiency from a guarantor |
| Excel (`output/special_assets_workout_model.xlsx`) | **Summary** and **Portfolio** grades, accrual and allowance are live formulas; **Workout** values every option with Excel formulas (PV, PMT, FV); **Watchlist** lists next steps. Recalculated in LibreOffice, it matches the Python results exactly |

## Run it

```bash
pip install -r requirements.txt
python main.py     # portfolio.csv, charts, Excel workbook, results.json
pytest -q
```

## Limitations

- All loans and borrowers are fictional; thresholds, loss rates and workout assumptions are illustrative, not any lender's policy.
- Real risk ratings weigh management, sponsor strength and qualitative factors that a rules engine leaves out.
- Allowance uses a simple collateral-dependent method; a full CECL model adds reasonable-and-supportable forecasts and reversion.
- Workout values ignore the mission value of keeping a school, clinic or housing project operating, which a CDFI weighs alongside recovery.
- LIHTC and New Markets Tax Credit compliance (recapture risk, investor consent) is not modeled.

## What I'd add next

- Borrower cash flow projections that drive modification terms (A/B note split, cash sweep)
- LIHTC compliance-period and investor-consent checks in the workout decision
- A monthly special assets report for investors and banking partners

_Educational project with fictional data. Not lending, legal or accounting advice._
