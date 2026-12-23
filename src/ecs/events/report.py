"""Charts of the event study and its tables inside docs/results.md: python -m ecs.events.report"""

import re

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ecs.config import ROOT, path  # noqa: E402

BLUE, RED, GREY = "#257de0", "#ec4647", "#c2c2c2"
INK, SOFT, GRID = "#191919", "#666666", "#e7e7e7"
SCORERS = {"lm_dictionary": "Dictionary", "finbert": "FinBERT", "llm": "Qwen3-4B"}
SIGNALS = {
    "net_tone": "Net tone",
    "tone_change_qoq": "Tone change",
    "qa_gap": "Q&A gap",
    "analyst_neg_share": "Analyst negativity",
    "uncertainty_ratio": "Uncertainty",
}
WINDOWS = {"car_0_1": "Days 0 to 1", "car_2_20": "Days 2 to 20"}

plt.rcParams.update(
    {
        "font.size": 10,
        "text.color": INK,
        "axes.edgecolor": GREY,
        "axes.labelcolor": SOFT,
        "xtick.color": SOFT,
        "ytick.color": SOFT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlesize": 11,
        "axes.titlelocation": "left",
    }
)


def paths_chart(fifths: pd.DataFrame, signal: str, title: str):
    """Top and bottom fifth around the call, one panel per model."""
    rows = fifths[fifths.signal == signal]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharey=True)
    for ax, (scorer, name) in zip(axes, SCORERS.items(), strict=True):
        ends = []
        for fifth, color, label in ((5, BLUE, "Top fifth"), (1, RED, "Bottom fifth")):
            line = rows[(rows.scorer == scorer) & (rows.fifth == fifth)]
            low, high = line["mean"] - 1.96 * line["sem"], line["mean"] + 1.96 * line["sem"]
            ax.fill_between(line.rel_day, 1e4 * low, 1e4 * high, color=color, alpha=0.12, lw=0)
            ax.plot(line.rel_day, 1e4 * line["mean"], color=color, lw=2, label=label)
            ends.append(line["size"].iloc[0])
        ax.axhline(0, color=GREY, lw=1)
        ax.axvline(0, color=GREY, lw=1, ls=":")
        ax.set_title(f"{name} ({ends[0]} and {ends[1]} calls)")
        ax.set_xlabel("Trading days from the call")
        ax.grid(axis="y", color=GRID, lw=0.7)
        ax.tick_params(length=0)
    axes[0].set_ylabel("Cumulative abnormal return, bps")
    lines = axes[0].get_legend_handles_labels()
    fig.legend(*lines, frameon=False, loc="upper right", ncols=2, labelcolor=SOFT)
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def effects_chart(main: pd.DataFrame, title: str):
    """Every pre-registered test as an estimate with its 95% interval."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.6), sharey=True)
    order = [(s, m) for s in SIGNALS for m in SCORERS if s != "uncertainty_ratio" or m[0:2] == "lm"]
    place = {key: -i - 0.6 * list(SIGNALS).index(key[0]) for i, key in enumerate(order)}
    for ax, (window, name) in zip(axes, WINDOWS.items(), strict=True):
        for r in main[main.window == window].itertuples():
            y, color = place[(r.signal, r.scorer)], BLUE if r.supported else SOFT
            ax.plot([r.low_bps, r.high_bps], [y, y], color=color, lw=2, solid_capstyle="round")
            ax.plot(r.bps, y, "o", color=color, ms=8, mec="white", mew=1.5)
        ax.axvline(0, color=GREY, lw=1)
        ax.set_title(name)
        ax.set_xlabel("Basis points per standard deviation of the signal")
        ax.grid(axis="x", color=GRID, lw=0.7)
        ax.tick_params(length=0)
        ax.spines["left"].set_visible(False)
    labels = [f"{SIGNALS[s]}, {SCORERS[m]}" for s, m in order]
    axes[0].set_yticks([place[k] for k in order], labels)
    for color, label in ((BLUE, "Significant after Holm"), (SOFT, "Not significant after Holm")):
        axes[1].plot([], [], "o-", color=color, lw=2, label=label)
    lines = axes[1].get_legend_handles_labels()
    fig.legend(*lines, frameon=False, loc="upper right", ncols=2, labelcolor=SOFT)
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def markdown(table: pd.DataFrame) -> str:
    lines = ["| " + " | ".join(table.columns) + " |", "|" + " --- |" * len(table.columns)]
    lines += ["| " + " | ".join(map(str, r)) + " |" for r in table.itertuples(index=False)]
    return "\n".join(lines)


def _p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def main_markdown(main: pd.DataFrame) -> str:
    rows = [
        {
            "Signal": SIGNALS[r.signal],
            "Model": SCORERS[r.scorer],
            "Window": WINDOWS[r.window],
            "Effect, bps": f"{r.bps:+.0f}",
            "95% interval": f"{r.low_bps:+.0f} to {r.high_bps:+.0f}",
            "t": f"{r.t:.1f}",
            "p": _p(r.p),
            "Holm p": _p(r.p_holm),
            "Calls": r.n,
        }
        for r in main.sort_values(["window", "p"]).itertuples()
    ]
    return markdown(pd.DataFrame(rows))


def checks_markdown(checks: pd.DataFrame, signal: str, window: str) -> str:
    """One signal and window across all checks: effect in bps with its p-value."""
    rows = checks[(checks.signal == signal) & (checks.window == window)]
    out = []
    for check, group in rows.groupby("check", sort=False):
        row = {"Check": check[0].upper() + check[1:]}
        for scorer, name in SCORERS.items():
            r = group[group.scorer == scorer].iloc[0]
            if pd.isna(r.bps):
                row[name] = f"p {_p(r.p)}"
            elif pd.isna(r.p) and pd.isna(r.t):
                row[name] = f"{r.bps:+.0f}"
            else:
                row[name] = f"{r.bps:+.0f} ({f't {r.t:.1f}' if pd.isna(r.p) else f'p {_p(r.p)}'})"
        out.append(row)
    return markdown(pd.DataFrame(out))


def sections_markdown(both: pd.DataFrame) -> str:
    rows = [
        {
            "Model": SCORERS[r.scorer],
            "Window": WINDOWS[r.window],
            "Q&A, bps": f"{r.qa_bps:+.0f} (p {_p(r.qa_p)})",
            "Prepared, bps": f"{r.prepared_bps:+.0f} (p {_p(r.prepared_p)})",
            "p, equal": _p(r.p_equal),
            "Calls": r.n,
        }
        for r in both.sort_values("window").itertuples()
    ]
    return markdown(pd.DataFrame(rows))


def splits_markdown(splits: pd.DataFrame) -> str:
    rows = []
    for (part, window), group in splits.groupby(["part", "window"], sort=False):
        row = {"Calls from": part, "Window": WINDOWS[window]}
        for scorer, name in SCORERS.items():
            r = group[group.scorer == scorer].iloc[0]
            row[name] = f"{r.bps:+.0f} (p {_p(r.p)})"
        rows.append({**row, "Calls": group.n.max()})
    return markdown(pd.DataFrame(rows))


def fill(text: str, blocks: dict[str, str]) -> str:
    """Replace what stands between <!-- name --> and <!-- end --> for each block."""
    for name, body in blocks.items():
        pattern = rf"(<!-- {name} -->\n).*?(<!-- end -->)"
        text, count = re.subn(pattern, lambda m, b=body: f"{m[1]}{b}\n{m[2]}", text, flags=re.S)
        if count != 1:
            raise ValueError(f"docs/results.md needs one block named {name}")
    return text


def main() -> None:
    folder = path("processed") / "results"
    names = ("main", "robustness", "splits", "qa_against_prepared", "fifths")
    t = {name: pd.read_parquet(folder / f"{name}_dev.parquet") for name in names}
    images = ROOT / "docs" / "img"
    images.mkdir(exist_ok=True)
    charts = {
        "tone_change_paths": paths_chart(
            t["fifths"], "tone_change_qoq", "Returns around calls whose tone rose or fell most"
        ),
        "net_tone_paths": paths_chart(
            t["fifths"], "net_tone", "Returns around the most positive and most negative calls"
        ),
        "effects": effects_chart(t["main"], "All 26 pre-registered tests, FY23 to FY25"),
    }
    for name, fig in charts.items():
        fig.savefig(images / f"{name}.png", dpi=160)
    doc = ROOT / "docs" / "results.md"
    blocks = {
        "main": main_markdown(t["main"]),
        "checks reaction": checks_markdown(t["robustness"], "tone_change_qoq", "car_0_1"),
        "checks drift": checks_markdown(t["robustness"], "tone_change_qoq", "car_2_20"),
        "sections": sections_markdown(t["qa_against_prepared"]),
        "splits": splits_markdown(t["splits"]),
    }
    doc.write_text(fill(doc.read_text(), blocks))


if __name__ == "__main__":
    main()
