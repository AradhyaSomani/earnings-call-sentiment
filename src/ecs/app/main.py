"""The demo: streamlit run src/ecs/app/main.py"""

import pandas as pd
import streamlit as st

from ecs.app import charts, data
from ecs.app.data import MODELS
from ecs.app.text import tinted
from ecs.score import upload

NAMES = {
    "net_tone": "Net tone",
    "tone_change_qoq": "Change since the last call",
    "qa_gap": "Q&A minus prepared remarks",
    "analyst_neg_share": "Negative share of analysts' questions",
    "uncertainty_ratio": "Share of uncertain words",
}
KEY = (
    "Blue sentences sound positive and red ones negative; a stronger colour means a stronger tone. "
    "Point at a sentence to see its score."
)


def pick_model() -> str:
    return st.radio(
        "Tone measured by", list(MODELS), index=0, format_func=MODELS.get, horizontal=True
    )


def pick_company(calls: pd.DataFrame, label: str = "Company", **options) -> str | None:
    names = calls.drop_duplicates("symbol").set_index("symbol").name
    return st.selectbox(label, names.index, format_func=lambda s: f"{names[s]} ({s})", **options)


def percent(x: float) -> str:
    return "not known" if pd.isna(x) else f"{x:+.1%}"


def results_page() -> None:
    st.title("Does the tone of an earnings call move the stock?")
    st.markdown(
        "**Yes, for two days. After that it is too late to trade on it.** This project scored "
        "every sentence of 1,182 earnings calls of India's largest listed companies "
        "(Nifty 100, FY23 to FY26) and compared the tone with what the stock did next."
    )
    scorer, signal = data.main_signal()
    effects, tests = data.result("main"), data.result("backtests")
    effects = effects[(effects.signal == signal) & (effects.window == "car_0_1")]
    tests = tests[
        (tests.signal == signal) & (tests.strategy == "long_short") & (tests.cost_bps == 15)
    ]
    own = effects[effects.scorer == scorer].set_index("sample").bps
    sharpe = tests[tests.scorer == scorer].set_index("sample").sharpe
    one, two, three = st.columns(3)
    one.metric("Two-day reaction, FY23 to FY25", f"{own['FY23 to FY25'] / 100:+.1f}%")
    one.caption("Extra return when tone rises by one standard deviation, measured by the word list")
    if "FY26" in own:
        two.metric("The same in FY26", f"{own['FY26'] / 100:+.1f}%")
        two.caption("A year kept aside. Similar in size, but too short to be sure on its own")
        three.metric("Strategy's Sharpe ratio, FY26", f"{sharpe['FY26']:.2f}")
        three.caption("Return for the risk taken, after costs. It needed 0.5, so it failed")

    st.subheader("What stocks did around the call")
    model = pick_model()
    fifths = data.result("fifths")
    fifths = fifths[(fifths.signal == signal) & (fifths.scorer == model)]
    fifths = fifths[(fifths["sample"] == "FY23 to FY25") & fifths.fifth.isin([1, 5])]
    ends = {5: "Tone rose most", 1: "Tone fell most"}
    st.altair_chart(
        charts.lines(
            fifths.assign(name=fifths.fifth.map(ends)),
            *("rel_day", "mean", list(ends.values())),
            y_title="Average return against the market",
            y_format="+.1%",
        ),
        width="stretch",
    )
    st.caption("FY23 to FY25. The lines part most on the day of the call, day 0.")

    st.subheader("The three models")
    both = effects.merge(tests, on=["scorer", "sample"])
    both = both.sort_values("scorer", key=lambda s: s.map(list(MODELS).index), kind="stable")
    both = both.sort_values("sample", kind="stable")
    st.dataframe(
        pd.DataFrame(
            {
                "Calls from": both["sample"],
                "Model": both.scorer.map(MODELS),
                "Two-day reaction": [f"{b / 100:+.2f}%" for b in both.bps],
                "Survives the correction for 26 tests": both.supported.map(
                    {True: "Yes", False: "No"}
                ),
                "Strategy's yearly return": both.ann_return.map("{:+.1%}".format),
                "Sharpe ratio": both.sharpe.map("{:.2f}".format),
            }
        ),
        hide_index=True,
        width="stretch",
    )

    st.subheader("Could you have traded on it?")
    st.markdown(
        "The strategy buys the calls whose tone rose most, sells short those whose tone fell most, "
        "and holds for 20 trading days. Costs are 0.15% per trade."
    )
    periods = list(dict.fromkeys(tests["sample"]))
    period = st.radio("Period", periods, horizontal=True)
    daily = data.result("backtest_daily")
    daily = daily[(daily.signal == signal) & (daily.strategy == "long_short")]
    daily = daily[daily["sample"] == period].sort_values("trade_date")
    daily["value"] = 100 * (1 + daily.net).groupby(daily.scorer).cumprod()
    st.altair_chart(
        charts.lines(
            daily.assign(name=daily.scorer.map(MODELS)),
            *("trade_date", "value", list(MODELS.values())),
            y_title="Value of 100",
            y_format=".0f",
        ),
        width="stretch",
    )
    st.caption(
        "The word list was the main model, chosen before FY26 was opened. The other two did better "
        "in FY26 after losing money or earning nothing before, which could easily be luck. "
        "Nothing here is investment advice."
    )


def company_page() -> None:
    st.title("One company over time")
    calls = data.calls()
    left, right = st.columns([3, 2])
    with left:
        symbol = pick_company(calls)
    with right:
        model = pick_model()
    features = data.features()
    tone = features[(features.scorer == model) & (features.section == "all")]
    rows = calls[calls.symbol == symbol].merge(tone[["call_id", "net_tone"]], on="call_id")
    rows = rows.rename(columns={"net_tone": "tone", "car_0_1": "value"})
    rows["value"] = rows.value.where(rows.reason.isna())
    st.subheader("How positive each call sounded")
    st.altair_chart(charts.tone_by_call(rows[["quarter", "tone", "value"]]), width="stretch")
    st.subheader("How far the stock beat or trailed the market that day and the next")
    st.altair_chart(charts.return_by_call(rows[["quarter", "tone", "value"]]), width="stretch")
    st.caption(
        "Net tone is the share of positive sentences minus the share of negative ones. Calls whose "
        "transcript could not be read are missing."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "Call": rows.quarter,
                "First trading day": rows.day0.dt.strftime("%d %b %Y"),
                "Net tone": rows.tone.map("{:+.2f}".format),
                "First 2 days": rows.value.map(percent),
                "Days 2 to 20": rows.car_2_20.map(percent),
                "Transcript": rows.url,
            }
        ),
        hide_index=True,
        width="stretch",
        height=35 * (len(rows) + 1) + 3,
        column_config={"Transcript": st.column_config.LinkColumn(display_text="Open")},
    )


def show_sentences(rows: pd.DataFrame) -> None:
    st.subheader("The five most negative sentences")
    worst = rows[rows.score < 0].drop_duplicates("text").nsmallest(5, "score")
    if worst.empty:
        st.write("No sentence was scored as negative.")
    elif (rows.score == worst.score.min()).sum() > 5:
        st.caption("More than five sentences share the lowest score; these are the first of them.")
    for r in worst.itertuples():
        st.text(f"{r.score:+.2f}  {r.speaker}: {r.text}")
    st.subheader("Full transcript")
    st.caption(KEY)
    with st.container(height=600):
        st.markdown(tinted(rows), unsafe_allow_html=True)


def section_metrics(table: pd.DataFrame) -> None:
    by = table.set_index("section").net_tone
    for column, (section, title) in zip(
        st.columns(3),
        {
            "all": "Whole call",
            "prepared": "Prepared remarks",
            "qa": "Questions and answers",
        }.items(),
        strict=True,
    ):
        column.metric(f"Net tone, {title.lower()}", f"{by[section]:+.2f}" if section in by else "–")


def transcript_page() -> None:
    st.title("Inside one call")
    calls = data.calls()
    left, middle, right = st.columns([3, 1, 2])
    with left:
        symbol = pick_company(calls)
    own = calls[calls.symbol == symbol].set_index("call_id")
    with middle:
        call_id = st.selectbox("Call", own.index[::-1], format_func=lambda c: own.quarter[c])
    with right:
        model = pick_model()
    features = data.features()
    section_metrics(features[(features.call_id == call_id) & (features.scorer == model)])
    days = data.path_of(call_id)
    if len(days):
        st.subheader("What the stock did against the market")
        st.altair_chart(charts.path(days), width="stretch")
    if data.has_text():
        show_sentences(data.sentences(call_id, model))
    else:
        st.info("Transcripts belong to the companies, so the text is not part of this demo.")
        st.link_button("Open the transcript on the exchange's site", own.url[call_id])


@st.cache_data(show_spinner=False, max_entries=5)
def scored(file: bytes, name: str) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    transcript = upload.read(file)
    return *upload.score(transcript, name), transcript.status


def upload_page() -> None:
    st.title("Score a new transcript")
    names = [n for n, is_ready in upload.available().items() if is_ready]
    if not names:
        st.warning("No model is installed here, so new transcripts can't be scored.")
        return
    file = st.file_uploader("Transcript of an earnings call, as a PDF", type="pdf")
    name = st.radio("Tone measured by", names, format_func=MODELS.get, horizontal=True)
    calls = data.calls()
    symbol = pick_company(
        calls, "Compare with the last call of (optional)", index=None, placeholder="No company"
    )
    st.caption("The file is scored in memory and is not saved.")
    if file is None:
        return
    try:
        with st.spinner("Reading and scoring. FinBERT can take a minute."):
            rows, features, status = scored(file.getvalue(), name)
    except upload.UnreadableTranscript as error:
        st.error(str(error))
        return
    if status != "ok":
        st.warning(upload.PROBLEMS.get(status, status) + " Read the scores with care.")
    past = data.signals(name)
    last = None
    if symbol:
        own = past[past.symbol == symbol].sort_values(["fiscal_year", "fiscal_quarter"]).iloc[-1]
        last = own.net_tone
        when = data.quarter(own.to_frame().T.infer_objects()).iloc[0]
        st.caption(f"Compared with {symbol}'s call for {when}, the latest one in the data.")
    found = upload.signals(features, last)
    section_metrics(features)
    st.subheader("Against the calls in the study")
    st.dataframe(
        pd.DataFrame(
            {
                "Measure": [NAMES[k] for k in found],
                "This call": [
                    f"{v:.1%}" if "share" in k or "ratio" in k else f"{v:+.2f}"
                    for k, v in found.items()
                ],
                "Higher than": [
                    f"{upload.rank(v, past[k]):.0f}% of calls" for k, v in found.items()
                ],
            }
        ),
        hide_index=True,
        width="stretch",
    )
    show_sentences(rows)


def main() -> None:
    st.set_page_config("Earnings call tone", ":material/graphic_eq:", layout="wide")
    if not data.ready():
        st.error(
            f"No scored calls in {data.folder()}. Run `make data score events backtest` first."
        )
        return
    pages = [
        st.Page(results_page, title="The finding", icon=":material/insights:", default=True),
        st.Page(company_page, title="Company", icon=":material/apartment:"),
        st.Page(transcript_page, title="Transcript", icon=":material/article:"),
    ]
    if data.has_text():  # the public copy has no model to score with
        pages.append(st.Page(upload_page, title="Score a new call", icon=":material/upload_file:"))
    st.navigation(pages).run()


if __name__ == "__main__":
    main()
