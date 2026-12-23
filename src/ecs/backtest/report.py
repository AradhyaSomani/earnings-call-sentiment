"""Chart and tables of the backtests inside docs/backtest.md: python -m ecs.backtest.report"""

import matplotlib.dates as mdates
import pandas as pd

from ecs.backtest.run import MAIN_COST
from ecs.config import ROOT, path, settings
from ecs.events.report import (
    BLUE,
    GREY,
    GRID,
    RED,
    SCORERS,
    SIGNALS,
    SOFT,
    fill,
    markdown,
    plt,
)

GREEN = "#3a9465"
STRATEGIES = {
    "long_short": "Long-short",
    "long_short_fno": "Long-short, shorts only in F&O stocks",
    "long_only": "Long only",
    "long_short_filed": "Long-short, after the transcript is filed",
    "long_only_filed": "Long only, after the transcript is filed",
}
BOOKS = {
    "optimiser_with_tone": "Optimiser with tone",
    "optimiser": "Optimiser",
    "equal_weight": "Equal weight",
    "nifty50": "Nifty 50",
}


def pct(x: float) -> str:
    return "" if pd.isna(x) else f"{100 * x:+.1f}%"


def curves_chart(daily: pd.DataFrame, books: pd.DataFrame):
    """Growth of 100 in the long-short portfolios and in the monthly ones."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    held = daily[daily.strategy == "long_short"]
    left = [(held[held.scorer == s], n) for s, n in SCORERS.items()]
    right = [(books[books.strategy == s], n) for s, n in list(BOOKS.items())[:3]]
    titles = ("Long-short on tone change", "Monthly Nifty 100 portfolios")
    for ax, lines, title in zip(axes, (left, right), titles, strict=True):
        for (rows, name), color in zip(lines, (BLUE, RED, GREEN), strict=True):
            ax.plot(rows.trade_date, 100 * (1 + rows.net).cumprod(), color=color, lw=2, label=name)
        ax.axhline(100, color=GREY, lw=1)
        ax.set_title(title)
        ax.grid(axis="y", color=GRID, lw=0.7)
        ax.tick_params(length=0)
        ax.xaxis.set_major_locator(mdates.MonthLocator((1, 7)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        ax.legend(frameon=False, labelcolor=SOFT, loc="upper left")
    axes[0].set_ylim(80, 120)
    axes[0].set_ylabel("Value of 100, after costs")
    title = f"Net of {MAIN_COST} bps per trade, FY23 to FY25"
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    return fig


def strategies_markdown(table: pd.DataFrame, signal: str) -> str:
    rows = table[(table.signal == signal) & (table.cost_bps == MAIN_COST)]
    out = []
    for strategy, name in STRATEGIES.items():
        for scorer, model in SCORERS.items():
            r = rows[(rows.strategy == strategy) & (rows.scorer == scorer)].iloc[0]
            out.append(
                {
                    "Portfolio": name,
                    "Model": model,
                    "Return": pct(r.ann_return),
                    "Volatility": f"{100 * r.ann_vol:.1f}%",
                    "Sharpe before costs": f"{r.gross_sharpe:.2f}",
                    "Sharpe": f"{r.sharpe:.2f}",
                    "Worst fall": pct(r.max_drawdown),
                    "Days up": f"{100 * r.hit_rate:.0f}%",
                    "Turnover": f"{r.ann_turnover:.1f}x",
                    "Alpha (t)": f"{pct(r.alpha)} ({r.alpha_t:.1f})",
                    "Beta": f"{r.beta:.2f}",
                }
            )
    return markdown(pd.DataFrame(out))


def costs_markdown(table: pd.DataFrame, signal: str) -> str:
    rows = table[(table.signal == signal) & table.strategy.isin(["long_short", "long_only"])]
    wide = rows.pivot(index=["strategy", "scorer"], columns="cost_bps", values="sharpe")
    out = [
        {
            "Portfolio": STRATEGIES[s],
            "Model": SCORERS[m],
            **{f"{c} bps": f"{wide.loc[(s, m), c]:.2f}" for c in wide},
        }
        for s in ("long_short", "long_only")
        for m in SCORERS
    ]
    return markdown(pd.DataFrame(out))


def signals_markdown(table: pd.DataFrame) -> str:
    """Net Sharpe of the long-short portfolio for every signal."""
    rows = table[(table.strategy == "long_short") & (table.cost_bps == MAIN_COST)]
    wide = rows.pivot(index="signal", columns="scorer", values="sharpe")
    out = [
        {"Signal": n}
        | {
            m: "" if pd.isna(wide.loc[s, k]) else f"{wide.loc[s, k]:.2f}"
            for k, m in SCORERS.items()
        }
        for s, n in SIGNALS.items()
    ]
    return markdown(pd.DataFrame(out))


def years_markdown(daily: pd.DataFrame, books: pd.DataFrame, scorer: str) -> str:
    """Net return in each year from April to March."""
    own = daily[daily.scorer == scorer].assign(name=lambda d: d.strategy.map(STRATEGIES))
    both = pd.concat([own, books.assign(name=books.strategy.map(BOOKS))])
    year = both.trade_date.dt.to_period("Q-MAR").dt.qyear
    wide = both.groupby(["name", year]).net.apply(lambda r: (1 + r).prod() - 1).unstack()
    heads = {y: f"To March {y}" for y in wide}
    heads[max(heads)] = f"April to {both.trade_date.max():%B %Y}"
    names = [n for n in [*STRATEGIES.values(), *BOOKS.values()] if n in wide.index]
    out = [{"Portfolio": n} | {h: pct(wide.loc[n, y]) for y, h in heads.items()} for n in names]
    return markdown(pd.DataFrame(out))


def industries_markdown(parts: pd.DataFrame, scorer: str, signal: str) -> str:
    own = parts[(parts.scorer == scorer) & (parts.signal == signal)]
    wide = own.pivot(index="industry", columns="strategy", values="points").fillna(0)
    wide = wide.sort_values("long_short", ascending=False)
    out = [
        {
            "Industry": i,
            "Long-short": f"{r.long_short:+.1f}",
            "Long only": f"{r.long_only:+.1f}",
        }
        for i, r in wide.iterrows()
    ]
    return markdown(pd.DataFrame(out))


def books_markdown(books: pd.DataFrame) -> str:
    rows = books[books.cost_bps.isin([0, MAIN_COST])].set_index("strategy")
    out = []
    for key, name in BOOKS.items():
        r = rows.loc[key]
        index = key == "nifty50"
        out.append(
            {
                "Portfolio": name,
                "Return": pct(r.ann_return),
                "Volatility": f"{100 * r.ann_vol:.1f}%",
                "Sharpe": f"{r.sharpe:.2f}",
                "Worst fall": pct(r.max_drawdown),
                "Turnover": "" if index else f"{r.ann_turnover:.1f}x",
                "Alpha (t)": "" if index else f"{pct(r.alpha)} ({r.alpha_t:.1f})",
                "Beta": "" if index else f"{r.beta:.2f}",
            }
        )
    return markdown(pd.DataFrame(out))


def main() -> None:
    folder = path("processed") / "results"
    names = ("backtests", "backtest_daily", "backtest_industry", "optimiser", "optimiser_daily")
    t = {name: pd.read_parquet(folder / f"{name}_dev.parquet") for name in names}
    choice = settings()["strategy"]
    scorer, signal = choice["scorer"], choice["signal"]
    daily = t["backtest_daily"]
    daily = daily[daily.signal == signal]
    curves_chart(daily, t["optimiser_daily"]).savefig(
        ROOT / "docs" / "img" / "backtest.png", dpi=160
    )
    doc = ROOT / "docs" / "backtest.md"
    blocks = {
        "strategies": strategies_markdown(t["backtests"], signal),
        "costs": costs_markdown(t["backtests"], signal),
        "signals": signals_markdown(t["backtests"]),
        "optimiser": books_markdown(t["optimiser"]),
        "years": years_markdown(daily, t["optimiser_daily"], scorer),
        "industries": industries_markdown(t["backtest_industry"], scorer, signal),
    }
    doc.write_text(fill(doc.read_text(), blocks))


if __name__ == "__main__":
    main()
