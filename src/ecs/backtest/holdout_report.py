"""FY26 next to FY23 to FY25, as a chart and tables inside docs/holdout.md:
python -m ecs.backtest.holdout_report"""

import pandas as pd

from ecs.backtest.report import books_markdown, pct, signals_markdown
from ecs.backtest.run import MAIN_COST
from ecs.config import ROOT, path, settings
from ecs.events.report import (
    BLUE,
    GREY,
    GRID,
    SCORERS,
    SOFT,
    WINDOWS,
    checks_markdown,
    fill,
    main_markdown,
    markdown,
    plt,
)

PASS = 0.5
SAMPLES = {"dev": "FY23 to FY25", "holdout": "FY26"}


def chart(main: dict[str, pd.DataFrame], tests: dict[str, pd.DataFrame], signal: str):
    """The reaction and the Sharpe ratio of each model, before and in FY26."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, (sample, label) in enumerate(SAMPLES.items()):
        color = (GREY, BLUE)[i]
        effects = main[sample].query("signal == @signal and window == 'car_0_1'")
        effects = effects.set_index("scorer")
        rows = tests[sample].query(
            "signal == @signal and strategy == 'long_short' and cost_bps == @MAIN_COST"
        )
        sharpe = rows.set_index("scorer").sharpe
        for at, scorer in enumerate(SCORERS):
            x, r = at + 0.3 * i - 0.15, effects.loc[scorer]
            left.plot([x, x], [r.low_bps, r.high_bps], color=color, lw=2)
            left.plot(x, r.bps, "o", color=color, ms=8, mec="white", mew=1.5)
            right.bar(x, sharpe[scorer], 0.27, color=color, label=label if at == 0 else None)
    right.axhline(PASS, color=SOFT, lw=1, ls="--")
    right.text(-0.45, PASS + 0.03, "needed to pass", color=SOFT, fontsize=9)
    left.set_title("Reaction over days 0 and 1, bps per SD of tone change")
    right.set_title(f"Sharpe ratio, long-short, after {MAIN_COST} bps")
    for ax in (left, right):
        ax.axhline(0, color=SOFT, lw=1)
        ax.set_xticks(range(3), SCORERS.values())
        ax.set_xlim(-0.5, 2.5)
        ax.grid(axis="y", color=GRID, lw=0.7)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
    handles = right.get_legend_handles_labels()
    fig.legend(*handles, frameon=False, loc="upper right", ncols=2, labelcolor=SOFT)
    title = "FY26 against the years before"
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def models_markdown(main: dict, tests: dict, unseen: dict, signal: str) -> str:
    """The pre-registered comparison of the models."""
    out = []
    for sample, label in SAMPLES.items():
        for scorer, model in SCORERS.items():
            r = tests[sample].query("strategy == 'long_short' and cost_bps == @MAIN_COST")
            r, react, seen = (
                t[(t.signal == signal) & (t.scorer == scorer)].iloc[0]
                for t in (
                    r,
                    main[sample].query("window == 'car_0_1'"),
                    unseen[sample].query("window == 'car_0_1'"),
                )
            )
            out.append(
                {
                    "Calls from": label,
                    "Model": model,
                    "Reaction, bps": f"{react.bps:+.0f}",
                    "Explained in unseen calls": pct(seen.r2_signal),
                    "Return": pct(r.ann_return),
                    "Sharpe": f"{r.sharpe:.2f}",
                    "Worst fall": pct(r.max_drawdown),
                    "Alpha (t)": f"{pct(r.alpha)} ({r.alpha_t:.1f})",
                }
            )
    return markdown(pd.DataFrame(out))


def main() -> None:
    folder = path("processed") / "results"

    def both(name: str) -> dict[str, pd.DataFrame]:
        return {s: pd.read_parquet(folder / f"{name}_{s}.parquet") for s in SAMPLES}

    signal = settings()["strategy"]["signal"]
    effects, tests = both("main"), both("backtests")
    chart(effects, tests, signal).savefig(ROOT / "docs" / "img" / "holdout.png", dpi=160)
    late = pd.read_parquet(folder / "robustness_holdout.parquet")
    blocks = {
        "models": models_markdown(effects, tests, both("out_of_sample"), signal),
        "optimiser": books_markdown(both("optimiser")["holdout"]),
        "signals": signals_markdown(tests["holdout"]),
        "checks": checks_markdown(late, signal, next(iter(WINDOWS))),
        "main": main_markdown(effects["holdout"]),
    }
    doc = ROOT / "docs" / "holdout.md"
    doc.write_text(fill(doc.read_text(), blocks))


if __name__ == "__main__":
    main()
