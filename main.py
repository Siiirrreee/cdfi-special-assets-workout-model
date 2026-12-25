"""Build the fictional portfolio, grade it, size the allowance, compare workout strategies
for the non-accrual loans, and write the Excel workbook, charts and results.json."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "src"))
from workout.excel import build  # noqa: E402
from workout.portfolio import GRADE_NAMES, assess, make_portfolio, summary  # noqa: E402
from workout.workout import WorkoutInputs, breakeven_redefault, evaluate, value_sensitivity  # noqa: E402

OUT, VIS, DATA = Path("output"), Path("visuals"), Path("data")
for p in (OUT, VIS, DATA):
    p.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
NAVY, ORANGE, TEAL, GREY = "#1F3864", "#E07B39", "#2A9D8F", "#9AA5B1"

# Note-sale bids are assumptions for each loan (what a buyer of distressed paper might offer)
BIDS = {"CD-1018": 0.60, "CD-1031": 0.62, "CD-1005": 0.70, "CD-1007": 0.72}


def main() -> dict:
    df = assess(make_portfolio())
    df.drop(columns=[]).to_csv(DATA / "portfolio.csv", index=False)
    summ = summary(df)

    na = df[df["non_accrual"] == "Yes"].sort_values("balance", ascending=False)
    loans, results = [], []
    for r in na.itertuples(index=False):
        w = WorkoutInputs(r.loan_id, r.balance, r.rate, r.noi, r.collateral_value, r.guarantor == "Yes",
                          note_sale_pct=BIDS.get(r.loan_id, 0.65))
        e = evaluate(w)
        e["breakeven_redefault"] = breakeven_redefault(w)
        e["sector"] = r.sector
        e["sensitivity"] = value_sensitivity(w)
        loans.append(w)
        results.append(e)

    actions = {}
    for e in results:
        rec = e["recovery_pct"][e["best"]]
        flags = df.loc[df["loan_id"] == e["loan_id"], "compliance_flags"].iloc[0]
        extra = []
        if "Insurance" in flags:
            extra.append("force-place insurance")
        if "Property tax" in flags:
            extra.append("protective advance for delinquent taxes")
        if "financials" in flags:
            extra.append("demand current financials")
        actions[e["loan_id"]] = (f"{e['best']} (expected recovery {rec:.0f}% of balance); send default/reservation of "
                                 f"rights letter via counsel" + ("; " + "; ".join(extra) if extra else ""))
    for r in df[(df["grade"] >= 6) & (df["non_accrual"] == "No")].itertuples(index=False):
        steps = []
        if "financials" in r.compliance_flags:
            steps.append("request annual financials; send reservation of rights if not received in 30 days")
        if "Matures" in r.compliance_flags:
            steps.append("start maturity extension or refinance discussion")
        if r.dscr < 1.15:
            steps.append("monthly cash flow monitoring and site visit")
        actions[r.loan_id] = "; ".join(steps).capitalize()

    # Charts
    fig, ax = plt.subplots(figsize=(8, 3.8))
    colors = [NAVY] * 5 + [ORANGE] * 4
    grades = summ["grade_name"].tolist()
    ax.barh(grades[::-1], (summ["balance"] / 1e6).tolist()[::-1],
            color=[colors[list(GRADE_NAMES.values()).index(g)] for g in grades[::-1]])
    for i, v in enumerate((summ["balance"] / 1e6).tolist()[::-1]):
        ax.text(v + 0.8, i, f"${v:.1f}M", va="center")
    sa = df[df["grade"] >= 6]["balance"].sum() / 1e6
    ax.set(xlabel="Balance ($M)", title=f"\\${sa:.1f}M of \\${df['balance'].sum() / 1e6:.0f}M is in special assets (grade 6+)")
    fig.tight_layout()
    fig.savefig(VIS / "portfolio_by_grade.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    opts = ["Loan modification", "Note sale", "Foreclosure / OREO"]
    x = np.arange(len(results))
    for k, (o, c) in enumerate(zip(opts, [TEAL, GREY, NAVY])):
        vals = [e["recovery_pct"][o] for e in results]
        ax.bar(x + (k - 1) * 0.26, vals, 0.26, color=c, label=o)
    ax.set_xticks(x, [f"{e['loan_id']}\n{e['sector']}" for e in results])
    ax.set_ylim(40, 100)
    ax.set(ylabel="Expected PV recovery (% of balance)", title="Best workout differs by loan: collateral cover decides it")
    ax.legend(frameon=False, ncol=3, loc="upper left")
    fig.tight_layout()
    fig.savefig(VIS / "workout_comparison.png", dpi=160)
    plt.close(fig)

    e0 = results[0]
    sens = e0["sensitivity"]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for o, c in zip(opts, [TEAL, GREY, NAVY]):
        ax.plot([s["collateral_shock_%"] for s in sens], [s[o] for s in sens], marker="o", color=c, label=o)
    ax.set(xlabel="Change in collateral value (%)", ylabel="Recovery (% of balance)",
           title=f"{e0['loan_id']}: modification holds up as collateral value falls")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(VIS / "collateral_sensitivity.png", dpi=160)
    plt.close(fig)

    build(str(OUT / "special_assets_workout_model.xlsx"), df, loans, actions)

    res = {
        "portfolio_total": float(df["balance"].sum()),
        "special_assets_balance": float(df[df["grade"] >= 6]["balance"].sum()),
        "special_assets_loans": int((df["grade"] >= 6).sum()),
        "non_accrual_loans": int((df["non_accrual"] == "Yes").sum()),
        "non_accrual_balance": float(na["balance"].sum()),
        "allowance_total": float(df["allowance"].sum()),
        "summary": summ.to_dict(orient="records"),
        "workouts": [{k: v for k, v in e.items()} for e in results],
        "actions": actions,
    }
    (OUT / "results.json").write_text(json.dumps(res, indent=2, default=float))
    return res


if __name__ == "__main__":
    r = main()
    print(f"Portfolio ${r['portfolio_total']/1e6:.1f}M | special assets ${r['special_assets_balance']/1e6:.1f}M "
          f"({r['special_assets_loans']} loans) | non-accrual {r['non_accrual_loans']} loans ${r['non_accrual_balance']/1e6:.1f}M "
          f"| allowance ${r['allowance_total']/1e6:.2f}M")
    for e in r["workouts"]:
        print(e["loan_id"], e["sector"], {k: round(v, 1) for k, v in e["recovery_pct"].items()}, e["best"],
              "p", round(e["redefault_prob"], 2), "BE", round(e["breakeven_redefault"], 2))
