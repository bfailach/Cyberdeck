"""Renders the README figures in docs/figures/ (light and dark variants).

Usage:
    node scripts/benchmark.mjs 300 > docs/figures/benchmark.json
    python3 scripts/figures.py
Requires matplotlib.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
BENCH = json.loads((OUT / "benchmark.json").read_text())
RED, CYAN, GOLD = "#E0182C", "#1FA4B8", "#C9A227"
THEMES = {
    "light": {"fg": "#1F2328", "muted": "#59636E", "grid": "#D0D7DE"},
    "dark": {"fg": "#E6EDF3", "muted": "#9198A1", "grid": "#30363D"},
}


def xp_for_level(n):
    k = max(0, n - 1)
    return 600 * k + 10 * k * k


def style(ax, t):
    ax.set_facecolor("none")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(t["muted"])
    ax.tick_params(colors=t["muted"], labelsize=9)
    ax.xaxis.label.set_color(t["fg"])
    ax.yaxis.label.set_color(t["fg"])
    ax.title.set_color(t["fg"])
    ax.grid(True, color=t["grid"], linewidth=0.6)
    ax.set_axisbelow(True)


def save(fig, name, theme):
    fig.patch.set_alpha(0)
    fig.savefig(OUT / f"{name}-{theme}.svg", bbox_inches="tight", transparent=True)
    plt.close(fig)


def xp_curve(theme):
    t = THEMES[theme]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    style(ax, t)
    n = list(range(1, 51))
    xp = [xp_for_level(i) for i in n]
    ax.plot(n, xp, color=RED, linewidth=2.2, label=r"$XP(n)=600(n-1)+10(n-1)^2$")
    ax.plot(n, [600 * (i - 1) for i in n], color=t["muted"], linestyle="--", linewidth=1.2,
            label=r"linear term $600(n-1)$")
    for x, label in ((13_000, "≈13k XP · 16 points"), (42_000, "full mastery ≈42k XP · ~41 points")):
        ax.axhline(x, color=CYAN, linewidth=0.9, linestyle=":")
        ax.text(1.5, x + 700, label, color=CYAN, fontsize=8.5)
    ax.set_xlabel("Netrunner level $n$")
    ax.set_ylabel("Cumulative XP required")
    ax.set_title("Netrunner XP curve", loc="left", fontsize=11, fontweight="bold", color=t["fg"])
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1000:.0f}k"))
    leg = ax.legend(frameon=False, fontsize=9, loc="lower right")
    for txt in leg.get_texts():
        txt.set_color(t["fg"])
    save(fig, "xp-curve", theme)


def difficulty(theme):
    t = THEMES[theme]
    lv = [l["level"] for l in BENCH["levels"]]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax in (a1, a2):
        style(ax, t)
        ax.set_xlabel("Level")
        ax.set_xticks([1, 5, 10, 15, 20])
    a1.plot(lv, [l["time"] for l in BENCH["levels"]], color=RED, linewidth=2, marker="o", markersize=3.5)
    a1.set_ylabel("Breach timer (s)")
    a1.set_title("Time pressure", loc="left", fontsize=11, fontweight="bold", color=t["fg"])
    a2.step(lv, [l["size"] for l in BENCH["levels"]], where="mid", color=CYAN, linewidth=2, label="matrix size $N$")
    a2.step(lv, [l["bufferSize"] for l in BENCH["levels"]], where="mid", color=RED, linewidth=2, label="buffer slots")
    a2.step(lv, [l["daemons"] for l in BENCH["levels"]], where="mid", color=GOLD, linewidth=2, label="daemons")
    a2.set_title("Puzzle dimensions", loc="left", fontsize=11, fontweight="bold", color=t["fg"])
    a2.set_ylim(0, 9)
    leg = a2.legend(frameon=False, fontsize=9, loc="lower right")
    for txt in leg.get_texts():
        txt.set_color(t["fg"])
    fig.tight_layout()
    save(fig, "difficulty-curve", theme)


def generation(theme):
    t = THEMES[theme]
    L = BENCH["levels"]
    lv = [l["level"] for l in L]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    style(ax, t)
    ax.bar(lv, [l["p95Ms"] for l in L], color=RED, alpha=0.25, width=0.7, label="95th percentile")
    ax.bar(lv, [l["medianMs"] for l in L], color=RED, width=0.7, label="median")
    ax.set_xlabel("Level")
    ax.set_ylabel("Generation + verification (ms)")
    ax.set_xticks(lv)
    ax.set_title(f"Puzzle generation cost (n = {BENCH['samples']} seeds per level, Node {BENCH['node']})",
                 loc="left", fontsize=11, fontweight="bold", color=t["fg"])
    leg = ax.legend(frameon=False, fontsize=9, loc="upper left")
    for txt in leg.get_texts():
        txt.set_color(t["fg"])
    save(fig, "generation-time", theme)


if __name__ == "__main__":
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["mathtext.fontset"] = "dejavusans"
    for theme in THEMES:
        xp_curve(theme)
        difficulty(theme)
        generation(theme)
    print("figures written to", OUT)
