"""Every figure in the final report, in one shared style.

Run from the repo root:  python3 report/figures/make_figs.py

Each figure is adapted from code the team already wrote; the source is named in each
function's docstring. All data are read from files on main:
  - poster/figures/make_figs.py (branch poster-figures): flash and fade (Q2), press, weights
  - poster/build_poster_landscape.py: success grid, test folds, pipeline
  - demo/site/js/model.js: confidence bands
    (data from dashboard/backend/model_data, written by demo/script/build_more.py)
  - demo/site/js/agents.js: ERC-8004 funnel (erc8004_success/results)

Shared style, sized for the page so nothing is rescaled in LaTeX:
  - HALF figures are 3.35 in wide (two side by side), FULL figures 6.9 in
  - Georgia 8.5 pt; data labels bold; no boxed legends, series named in the plot
  - blue carries the message, light blue the second series, grey the comparison
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrow, FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
MODEL_DATA = ROOT / "dashboard/backend/model_data"

# ---- shared style -----------------------------------------------------------
BLUE = "#0066A9"        # the series that carries the message
BLUE_MID = "#8DB6DB"    # second series
BLUE_TINT = "#E6EFF7"
GREY = "#9AA4AE"        # comparison series
TEXT = "#1A1A1A"
MUTED = "#555555"
GRID = "#E3E7EB"

HALF = (3.35, 2.3)
FULL = (6.9, 2.6)
LABEL = dict(fontsize=8, fontweight="bold")

plt.rcParams.update({
    "font.family": "Georgia",
    "font.size": 8.5,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": TEXT,
    "axes.labelsize": 8.5,
    "axes.titlesize": 9,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.labelpad": 4,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "lines.linewidth": 1.8,
    "savefig.facecolor": "white",
    "pdf.fonttype": 42,
})


def new_fig(size=HALF, **kw):
    fig, ax = plt.subplots(figsize=size, **kw)
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def pct_axis(axis):
    axis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))


def end_label(ax, x, y, text, color, dx=5):
    """Name a series just right of the plot area."""
    ax.annotate(text, (x, y), xytext=(dx, 0), textcoords="offset points",
                va="center", ha="left", color=color, annotation_clip=False, **LABEL)


def no_axes(ax):
    ax.set_axis_off()


# =============================================================================
# Data and methods
# =============================================================================
def success_grid():
    """Fig: the 15 success rules. From build_poster_landscape.success_grid."""
    cols = ["250", "500", "1k", "2.5k", "5k"]
    rows = ["15%", "25%", "40%"]
    fig, ax = new_fig((3.35, 1.55))
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            main = c == "1k" and r == "25%"
            ax.add_patch(Rectangle((j + 0.04, -i - 0.96), 0.92, 0.92,
                                   color=BLUE if main else BLUE_MID, lw=0))
    ax.text(2.5, -1.5, "main", ha="center", va="center", color="white", **LABEL)
    ax.set_xlim(0, 5); ax.set_ylim(-3, 0)
    ax.set_xticks([j + 0.5 for j in range(5)], cols)
    ax.set_yticks([-i - 0.5 for i in range(3)], rows)
    ax.xaxis.tick_top(); ax.xaxis.set_label_position("top")
    ax.tick_params(length=0)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("Mean wallets a month, months 10–12")
    ax.set_ylabel("Share of\nearly peak")
    save(fig, "fig_success_grid")


def test_folds():
    """Fig: train on earlier launch years, test on the next.
    From build_poster_landscape.fair_grid; test sizes from model_data/predictions.csv."""
    pred = pd.read_csv(MODEL_DATA / "predictions.csv")
    n_test = pred["test_year"].value_counts().sort_index()
    years = [2020, 2021, 2022, 2023, 2024]
    fig, ax = new_fig((3.35, 1.55))
    for i, test in enumerate(n_test.index):
        for j, yr in enumerate(years):
            x, y = j + 0.04, -i - 0.92
            if yr < test:
                ax.add_patch(Rectangle((x, y), 0.92, 0.84, color=BLUE_MID, lw=0))
            elif yr == test:
                ax.add_patch(Rectangle((x, y), 0.92, 0.84, color=BLUE, lw=0))
            else:
                ax.add_patch(Rectangle((x, y), 0.92, 0.84, fill=False, ec=GRID, lw=0.8))
        ax.text(5.15, -i - 0.5, f"{n_test[test]} test apps", va="center", color=MUTED, fontsize=8)
    ax.set_xlim(0, 5); ax.set_ylim(-len(n_test), 0)
    ax.set_xticks([j + 0.5 for j in range(5)], [f"’{str(y)[2:]}" for y in years])
    ax.set_yticks([-i - 0.5 for i in range(len(n_test))], [f"Round {i + 1}" for i in range(len(n_test))])
    ax.xaxis.tick_top(); ax.xaxis.set_label_position("top")
    ax.tick_params(length=0)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("Launch year (light = train, dark = test)")
    save(fig, "fig_test_folds")


def pipeline():
    """Fig: the final model in four steps. From build_poster_landscape.flow."""
    steps = ["Forecasters +\nclassifiers", "Average\nlog-odds", "Calibrate", "Likely fail /\nnot sure /\nlikely success"]
    fig, ax = new_fig((6.9, 0.85))
    no_axes(ax)
    bw, gap = 1.0, 0.42
    for i, t in enumerate(steps):
        x = i * (bw + gap)
        last = i == len(steps) - 1
        ax.add_patch(FancyBboxPatch((x, 0), bw, 1, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=BLUE if last else "white", ec=BLUE, lw=1.2))
        ax.text(x + bw / 2, 0.5, t, ha="center", va="center", color="white" if last else BLUE,
                fontsize=8.5, fontweight="bold", linespacing=1.15)
        if not last:
            ax.add_patch(FancyArrow(x + bw + 0.08, 0.5, gap - 0.2, 0, width=0.04, head_width=0.22,
                                    head_length=0.1, length_includes_head=True, color=BLUE, lw=0))
    ax.set_xlim(-0.02, len(steps) * bw + (len(steps) - 1) * gap + 0.02)
    ax.set_ylim(-0.05, 1.05)
    save(fig, "fig_pipeline")


# =============================================================================
# Stage 1: the market (the other five questions are answered in the text)
# =============================================================================
def flash_fade():
    """Q2, flash and fade vs. slow build: median wallets by month since launch,
    apps that reached 1,000 wallets. From poster-figures make_figs.q2 (poster Fig. 5)."""
    traj = pd.read_csv(ROOT / "eda/tables/03_trajectories_normalized.csv")
    clus = pd.read_csv(ROOT / "eda/tables/trajectory_clusters.csv")[["slug", "cluster_name"]]
    d = traj.merge(clus, on="slug")
    d["group"] = d["cluster_name"].map(lambda c: "flash" if c == "flash_fade" else "slow")
    months = [f"m{i}" for i in range(24)]
    med = d.groupby("group")[months].median().T
    med.index = range(24)
    n = d["group"].value_counts()
    share = n["flash"] / n.sum()
    fig, ax = new_fig()
    ax.plot(med.index, med["flash"], color=GREY)
    ax.plot(med.index, med["slow"], color=BLUE)
    end_label(ax, 23, med["slow"].iloc[-1], f"Slow build\n{n['slow']} apps ({1 - share:.0%})", BLUE)
    end_label(ax, 23, med["flash"].iloc[-1] + 0.03, f"Flash and fade\n{n['flash']} apps ({share:.0%})", MUTED)
    ax.set_xlim(0, 23); ax.set_ylim(0, 0.7)
    ax.set_xticks([0, 3, 6, 12, 18, 23])
    ax.set_xlabel("Months since launch")
    ax.set_ylabel("Wallets, % of own peak")
    pct_axis(ax.yaxis)
    save(fig, "fig_flash_fade")
    return n, med


# =============================================================================
# Stage 2: predicting success
# =============================================================================
def bands(k="3"):
    """Each DApp at the model's chance of success, by what happened, with the two
    frozen lines. From demo/site/js/model.js (xBandFig); data model_data/predictions.csv
    and summary.json 'thr'."""
    S = json.loads((MODEL_DATA / "summary.json").read_text())
    lo, hi = S["thr"][k]
    p = pd.read_csv(MODEL_DATA / "predictions.csv")
    rng = np.random.default_rng(7)
    fig, ax = new_fig((3.35, 2.4))
    ax.axvspan(0, lo, color=BLUE_TINT, lw=0)
    ax.axvspan(hi, 1, color=BLUE_TINT, lw=0)
    for yv, col, a in ((0, GREY, 0.7), (1, BLUE, 0.9)):
        s = p[p.success == yv]
        ax.scatter(s[f"p{k}"], yv + rng.uniform(-0.3, 0.3, len(s)), s=5, color=col, alpha=a, lw=0)
    for t in (lo, hi):
        ax.axvline(t, color=TEXT, lw=0.9)
    pk = p[f"p{k}"]
    n_not, n_mid, n_yes = (pk < lo).sum(), ((pk >= lo) & (pk < hi)).sum(), (pk >= hi).sum()
    lab = dict(fontsize=7.5, fontweight="bold", va="bottom", clip_on=False)
    ax.text(0, 1.45, f"likely fail\n{n_not} apps", ha="left", color=MUTED, **lab)
    ax.text((lo + hi) / 2, 1.45, f"not sure\n{n_mid} apps", ha="center", color=MUTED, **lab)
    ax.text((hi + 1) / 2, 1.45, f"likely success\n{n_yes} apps", ha="center", color=BLUE, **lab)
    ax.set_title(f"Month {k}", pad=24)
    ax.set_yticks([0, 1], [f"Not\n({(p.success == 0).sum()})", f"Success\n({(p.success == 1).sum()})"])
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.45, 1.4); ax.set_xlim(0, 1)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    ax.set_xlabel(f"Model's chance of success, month {k}")
    pct_axis(ax.xaxis)
    save(fig, f"fig_bands_m{k}")
    return lo, hi, len(p)


def press():
    """Success rate with vs. without press before launch. From poster-figures make_figs.press."""
    sys.path.insert(0, str(ROOT / "model"))
    from labels import build_labels
    lab = build_labels(k=3)[["slug", "y_sustained_12"]]
    news = pd.read_csv(ROOT / "model/news_sentiment/data/dapp_news_by_k.csv")
    d = news[news.k == 3].merge(lab, on="slug").dropna(subset=["y_sustained_12"])
    has = d["dapp_log_mentions_pre6m"] > 0
    rows = [(f"No press\n{(~has).sum()} apps", d.loc[~has, "y_sustained_12"].mean(), GREY),
            (f"Press\n{has.sum()} apps", d.loc[has, "y_sustained_12"].mean(), BLUE)]
    fig, ax = new_fig()
    bars = ax.barh([r[0] for r in rows], [r[1] for r in rows], color=[r[2] for r in rows], height=0.55)
    for b, (_, v, c) in zip(bars, rows):
        ax.text(v + 0.01, b.get_y() + b.get_height() / 2, f"{v:.0%}", va="center", ha="left",
                color=BLUE if c == BLUE else MUTED, **LABEL)
    ax.set_xlim(0, 0.5)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Apps that last")
    pct_axis(ax.xaxis)
    save(fig, "fig_press")
    return len(d), int(has.sum()), rows[1][1], rows[0][1]


def weights():
    """Share of model weight by feature group across Terra and Dencun.
    From build_poster_landscape.weights_chart, values read from
    model/dapp_timesplit/results/tables/coef_groups_by_period.csv."""
    per = pd.read_csv(ROOT / "model/dapp_timesplit/results/tables/coef_groups_by_period.csv")
    periods = ["Before Terra", "Terra to Dencun", "After Dencun"]
    w = per.pivot(index="period", columns="group", values="weight").loc[periods]
    fig, ax = new_fig()
    x = np.arange(3)
    for g, col in (("Stickiness", BLUE), ("Context", BLUE_MID), ("Size", GREY)):
        ax.plot(x, w[g].values, color=col, marker="o", ms=3.5)
        end_label(ax, x[-1], w[g].values[-1], f"{g} {w[g].values[-1]:.0%}", col if col != GREY else MUTED)
        ax.annotate(f"{w[g].values[0]:.0%}", (0, w[g].values[0]), xytext=(-5, 0), textcoords="offset points",
                    ha="right", va="center", color=col if col != GREY else MUTED, fontsize=7.5)
    ax.set_xticks(x, ["Before\nTerra", "Terra to\nDencun", "After\nDencun"])
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.35, 2.15)
    ax.set_ylim(0.1, 0.38)
    ax.set_ylabel("Share of model weight")
    pct_axis(ax.yaxis)
    save(fig, "fig_weights")
    return w


# =============================================================================
# Discussion: the same idea on ERC-8004 agents
# =============================================================================
def agents_funnel():
    """From registration to real use. From demo/site/js/agents.js (agFunnelFig);
    data erc8004_success/results/funnel.csv."""
    stage = {"registered": "Registered", "has URI": "Points to a file", "valid JSON file": "File is valid JSON",
             "declares a service": "Declares a service", "MCP/A2A answers today": "MCP or A2A answers today",
             "any genuine counterparty (ever in data)": "Has a genuine user"}
    f = pd.read_csv(ROOT / "erc8004_success/results/funnel.csv")
    f = f[f.chain == "all"]
    labels = [stage[s] for s in f["stage"]][::-1]
    vals = f["agents"].values[::-1]
    fig, ax = new_fig()
    cols = [BLUE] + [GREY] * (len(vals) - 1)
    bars = ax.barh(labels, vals, color=cols, height=0.6)
    for b, v in zip(bars, vals):
        ax.text(v + vals.max() * 0.015, b.get_y() + b.get_height() / 2, f"{v:,}", va="center",
                color=TEXT, fontsize=7.5)
    ax.set_xlim(0, vals.max() * 1.22)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.tick_params(axis="y", length=0)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v / 1000:.0f}K"))
    ax.set_xlabel("ERC-8004 agents (Base and Ethereum)")
    save(fig, "fig_agents_funnel")
    return f


if __name__ == "__main__":
    success_grid()
    test_folds()
    pipeline()
    n, med = flash_fade()
    lo, hi, n_pred = bands("3")
    lo6, hi6, _ = bands("6")
    n_apps, n_press, with_press, without = press()
    w = weights()
    f = agents_funnel()
    print(f"Q2: {n['flash']} flash vs {n['slow']} slow; flash median peaks {med['flash'].max():.0%}, "
          f"month 23 {med['flash'].iloc[-1]:.0%}")
    print(f"Bands month 3: lines {lo:.1%} / {hi:.1%} on {n_pred} DApps")
    print(f"Bands month 6: lines {lo6:.1%} / {hi6:.1%}")
    print(f"Press: {n_press} of {n_apps} apps; {with_press:.1%} vs {without:.1%} last")
    print("Weights:\n" + w[["Size", "Stickiness", "Context"]].round(2).to_string())
