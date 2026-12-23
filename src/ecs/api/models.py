"""What each endpoint returns."""

from datetime import date, datetime

from pydantic import BaseModel


class Health(BaseModel):
    database: bool
    calls: int
    scorers: dict[str, bool]


class Company(BaseModel):
    symbol: str
    name: str
    industry: str | None
    is_fno: bool
    calls: int


class Car(BaseModel):
    """Abnormal returns against the market model; 0.01 is one percent."""

    day0: date | None
    car_0_1: float | None
    car_2_20: float | None
    car_2_60: float | None
    excluded: bool | None
    exclude_reason: str | None


class CompanyCall(Car):
    call_id: int
    fiscal_year: int
    fiscal_quarter: int
    call_at: datetime
    call_time_known: bool
    net_tone: dict[str, float | None]
    tone_change_qoq: dict[str, float | None]


class Features(BaseModel):
    scorer: str
    section: str
    n_sentences: int
    net_tone: float | None
    pos_share: float | None
    neg_share: float | None
    uncertainty_ratio: float | None
    tone_change_qoq: float | None
    analyst_neg_share: float | None
    mgmt_neg_share: float | None
    evasiveness: float | None


class Call(Car):
    call_id: int
    symbol: str
    name: str
    fiscal_year: int
    fiscal_quarter: int
    call_at: datetime
    call_time_known: bool
    filed_at: datetime | None
    source_url: str | None
    features: list[Features]


class Sentence(BaseModel):
    sentence_id: int
    turn: int
    speaker: str | None
    role: str | None
    section: str
    kind: str
    text: str
    score: float
    p_pos: float | None
    p_neg: float | None


class AbnormalReturn(BaseModel):
    rel_day: int
    trade_date: date
    ret: float
    mkt_ret: float
    ar: float
    car: float


class Signal(BaseModel):
    symbol: str
    call_id: int
    scorer: str
    value: float


class Regression(BaseModel):
    """`coef` is the change in the return for one standard deviation of the signal."""

    check: str
    scorer: str
    signal: str
    window: str
    coef: float | None
    std_err: float | None
    p_raw: float | None
    p_holm: float | None
    n_obs: int | None
    sample: str
    code_commit: str


class Backtest(BaseModel):
    backtest_id: int
    strategy: str
    scorer: str | None
    signal: str | None
    sample: str
    cost_bps: float
    holding_days: int | None
    start_date: date
    end_date: date
    ann_return: float | None
    ann_vol: float | None
    sharpe: float | None
    max_drawdown: float | None
    turnover: float | None
    params: dict[str, float]
    code_commit: str


class Equity(BaseModel):
    trade_date: date
    gross_ret: float
    net_ret: float
    equity: float


class Scored(BaseModel):
    version: str
    features: list[dict[str, float | str | None]]
    signals: dict[str, float]
    percentile: dict[str, float]


class ScoredTranscript(BaseModel):
    """`status` is "ok" when the transcript reads like the ones in the study; `percentile` ranks
    each signal among their calls."""

    status: str
    note: str | None
    n_pages: int
    n_sentences: int
    scorers: dict[str, Scored]
