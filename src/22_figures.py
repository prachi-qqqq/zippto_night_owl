"""Step 3.3: Generate report figures from outputs/ only (matplotlib Agg, 150 dpi)."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import OUT, ROOT

FIG_DIR = ROOT / "report" / "figures"
LEVEL_PREFIXES = ("GMV", "Gross revenue", "Net revenue", "Contribution margin")
ADD_PREFIXES = ("Delivery fees",)
SUB_PREFIXES = ("Discounts", "Rider cost", "Packaging", "Night store cost")


def plot_waterfall_night() -> None:
    df = pd.read_csv(OUT / "m2_waterfall_long.csv")
    night = df[df["segment"].astype(str).str.lower() == "night"].reset_index(drop=True)

    labels = night["step"].astype(str).tolist()
    vals = night["value_per_order"].astype(float).tolist()

    bottoms: list[float] = []
    heights: list[float] = []
    colors: list[str] = []
    running = 0.0

    for i, (step, v) in enumerate(zip(labels, vals)):
        if any(step.startswith(p) for p in LEVEL_PREFIXES):
            if i > 0 and step.startswith(("Net revenue", "Contribution margin")):
                assert abs(running - v) < 0.01, f"Waterfall mismatch at '{step}': running={running:.4f} vs bar={v:.4f}"
            running = v
            bottoms.append(0.0 if v >= 0 else v)
            heights.append(abs(v))
            if step.startswith("Contribution margin"):
                colors.append("#d62728" if v < 0 else "#2ca02c")
            else:
                colors.append("#1f77b4")
        elif any(step.startswith(p) for p in ADD_PREFIXES):
            delta = abs(v)
            bottoms.append(running)
            heights.append(delta)
            colors.append("#2ca02c")
            running += delta
        elif any(step.startswith(p) for p in SUB_PREFIXES):
            delta = abs(v)
            running_new = running - delta
            bottoms.append(min(running, running_new))
            heights.append(delta)
            colors.append("#d62728")
            running = running_new
        else:
            raise ValueError(f"Unrecognized waterfall step: {step}")

    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=150)
    x = np.arange(len(labels))
    bars = ax.bar(x, heights, bottom=bottoms, color=colors, edgecolor="#333333", linewidth=0.6, width=0.62)
    ax.axhline(0, color="#222222", linewidth=0.9)

    for i, (b, h, v, step) in enumerate(zip(bottoms, heights, vals, labels)):
        y_pos = (b + h + 8) if v >= 0 else (b - 18)
        txt = f"{v:,.1f}"
        ax.text(i, y_pos, txt, ha="center", va="bottom" if v >= 0 else "top", fontsize=8, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=22, ha="right", fontsize=8.5)
    ax.set_ylabel("INR per Night Order")
    ax.set_title("Night Order Unit Economics Waterfall (Post-Launch, 00:00–04:00 IST)", fontsize=11, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    out_path = FIG_DIR / "waterfall_night.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path}")


def plot_cm_by_hour() -> None:
    df = pd.read_csv(OUT / "m2_by_hour_band.csv")
    vals = df["cm_per_order"].fillna(0.0).to_numpy(dtype=float)
    labels = df["hour_band"].astype(str).tolist()
    colors = ["#d62728" if v < 0 else "#1f77b4" for v in vals]

    fig, ax = plt.subplots(figsize=(11, 4.8), dpi=150)
    x = np.arange(len(labels))
    ax.bar(x, vals, color=colors, edgecolor="#333333", linewidth=0.5, width=0.72)
    ax.axhline(0, color="#222222", linewidth=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Contribution Margin per Order (INR)")
    ax.set_title("Contribution Margin per Order by Hour Band (IST, Post-Launch)", fontsize=11, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    out_path = FIG_DIR / "cm_by_hour.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path}")


def plot_cm_by_city_night() -> None:
    df = pd.read_csv(OUT / "m2_by_city.csv")
    night = df[df["segment"].astype(str).str.lower() == "night"].sort_values("cm_per_order").reset_index(drop=True)
    cities = night["city"].astype(str).tolist()
    vals = night["cm_per_order"].to_numpy(dtype=float)
    colors = ["#d62728" if v < 0 else "#2ca02c" for v in vals]

    fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=150)
    x = np.arange(len(cities))
    ax.bar(x, vals, color=colors, edgecolor="#333333", linewidth=0.6, width=0.55)
    ax.axhline(0, color="#222222", linewidth=0.9)
    for i, v in enumerate(vals):
        ax.text(i, v - 2.0 if v < 0 else v + 2.0, f"INR {v:,.2f}", ha="center", va="top" if v < 0 else "bottom", fontsize=9, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(cities, fontsize=9.5)
    ax.set_ylabel("Contribution Margin per Night Order (INR)")
    ax.set_title("Night Contribution Margin per Order by City (Post-Launch)", fontsize=11, fontweight="bold")
    ax.set_ylim(min(vals.min() * 1.22, -5), max(vals.max() * 1.2, 5))
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    out_path = FIG_DIR / "cm_by_city_night.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path}")


def plot_lift_by_week() -> None:
    df = pd.read_csv(OUT / "exp_weekly.csv")
    weeks = df["week"].to_numpy(dtype=int)
    diff = df["diff"].to_numpy(dtype=float)
    yerr_lo = diff - df["ci_low"].to_numpy(dtype=float)
    yerr_hi = df["ci_high"].to_numpy(dtype=float) - diff

    fig, ax = plt.subplots(figsize=(8.8, 4.6), dpi=150)
    ax.errorbar(
        weeks, diff, yerr=[yerr_lo, yerr_hi], fmt="o-", color="#1f77b4",
        ecolor="#444444", elinewidth=1.3, capsize=4, markersize=6, linewidth=2.0,
    )
    ax.axhline(0, color="#d62728", linestyle="--", linewidth=1.1, label="No effect (0)")
    ax.set_xticks(weeks)
    ax.set_xticklabels([f"Wk {w}" for w in weeks], fontsize=9)
    ax.set_ylabel("Diff in Night Orders / Assigned User")
    ax.set_title("Free Delivery vs Control: Weekly Lift in Night Orders per User (95% CI)", fontsize=11, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.5)
    fig.tight_layout()
    out_path = FIG_DIR / "lift_by_week.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path}")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Generating figures in {FIG_DIR} ...")
    plot_waterfall_night()
    plot_cm_by_hour()
    plot_cm_by_city_night()
    plot_lift_by_week()
    print("All 4 figures generated.")


if __name__ == "__main__":
    main()
