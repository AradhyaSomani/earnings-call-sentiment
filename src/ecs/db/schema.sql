CREATE TYPE speaker_role AS ENUM ('management', 'analyst', 'moderator', 'unknown');
CREATE TYPE call_section AS ENUM ('prepared', 'qa');
CREATE TYPE feature_section AS ENUM ('prepared', 'qa', 'all');
CREATE TYPE turn_kind AS ENUM ('remark', 'question', 'answer');
CREATE TYPE scorer_method AS ENUM ('dictionary', 'transformer', 'llm');
CREATE TYPE trade_side AS ENUM ('long', 'short');

-- Reference and market data
CREATE TABLE companies (
    company_id     SERIAL PRIMARY KEY,
    nse_symbol     TEXT UNIQUE NOT NULL,
    yf_ticker      TEXT UNIQUE NOT NULL,            -- 'INFY.NS'
    bse_code       TEXT,
    name           TEXT NOT NULL,
    sector         TEXT,
    industry       TEXT,
    is_fno         BOOLEAN NOT NULL DEFAULT FALSE   -- can be shorted via futures
);

CREATE TABLE index_membership (
    company_id     INT  NOT NULL REFERENCES companies,
    index_name     TEXT NOT NULL,                   -- 'NIFTY100'
    start_date     DATE NOT NULL,
    end_date       DATE,                            -- NULL = still a member
    PRIMARY KEY (company_id, index_name, start_date)
);

CREATE TABLE trading_days (
    trade_date     DATE PRIMARY KEY
);

CREATE TABLE prices (
    company_id     INT  NOT NULL REFERENCES companies,
    trade_date     DATE NOT NULL REFERENCES trading_days,
    close          NUMERIC(12,2),
    adj_close      NUMERIC(14,4) NOT NULL,
    volume         BIGINT,
    PRIMARY KEY (company_id, trade_date)
);

CREATE TABLE index_prices (
    index_name     TEXT NOT NULL,                   -- 'NIFTY50'
    trade_date     DATE NOT NULL REFERENCES trading_days,
    close          NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (index_name, trade_date)
);

CREATE TABLE fundamentals (
    company_id     INT  NOT NULL REFERENCES companies,
    fiscal_year    SMALLINT NOT NULL,
    fiscal_quarter SMALLINT NOT NULL CHECK (fiscal_quarter BETWEEN 1 AND 4),
    revenue_cr     NUMERIC(14,2),
    net_profit_cr  NUMERIC(14,2),
    revenue_yoy    REAL,
    profit_yoy     REAL,
    announced_at   TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (company_id, fiscal_year, fiscal_quarter)
);

-- Transcripts
CREATE TABLE calls (
    call_id        SERIAL PRIMARY KEY,
    company_id     INT  NOT NULL REFERENCES companies,
    fiscal_year    SMALLINT NOT NULL,
    fiscal_quarter SMALLINT NOT NULL CHECK (fiscal_quarter BETWEEN 1 AND 4),
    call_at        TIMESTAMPTZ NOT NULL,
    call_time_known BOOLEAN NOT NULL DEFAULT TRUE,
    filed_at       TIMESTAMPTZ,
    source         TEXT CHECK (source IN ('nse', 'bse', 'company_site')),
    source_url     TEXT,
    pdf_sha256     TEXT,
    needed_ocr     BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (company_id, fiscal_year, fiscal_quarter)
);

CREATE TABLE speakers (
    speaker_id     SERIAL PRIMARY KEY,
    call_id        INT  NOT NULL REFERENCES calls ON DELETE CASCADE,
    name           TEXT NOT NULL,
    role           speaker_role NOT NULL,
    title          TEXT,                            -- 'CFO'
    firm           TEXT                             -- analyst's brokerage
);

CREATE TABLE turns (
    turn_id        SERIAL PRIMARY KEY,
    call_id        INT  NOT NULL REFERENCES calls ON DELETE CASCADE,
    speaker_id     INT  REFERENCES speakers,
    section        call_section NOT NULL,
    kind           turn_kind NOT NULL,
    seq_no         INT  NOT NULL,
    answers_turn   INT  REFERENCES turns,           -- answer -> its question
    text           TEXT NOT NULL,
    UNIQUE (call_id, seq_no)
);

CREATE TABLE sentences (
    sentence_id    BIGSERIAL PRIMARY KEY,
    turn_id        INT  NOT NULL REFERENCES turns ON DELETE CASCADE,
    seq_no         INT  NOT NULL,
    text           TEXT NOT NULL,
    n_tokens       INT,
    UNIQUE (turn_id, seq_no)
);

-- Scoring
CREATE TABLE scorers (
    scorer_id      SERIAL PRIMARY KEY,
    name           TEXT NOT NULL,                   -- 'lm_dictionary', 'finbert', 'llm'
    method         scorer_method NOT NULL,
    version        TEXT NOT NULL,                   -- HF revision or prompt hash
    params         JSONB,
    UNIQUE (name, version)
);

CREATE TABLE sentence_scores (
    sentence_id    BIGINT NOT NULL REFERENCES sentences ON DELETE CASCADE,
    scorer_id      INT    NOT NULL REFERENCES scorers,
    p_pos          REAL,
    p_neg          REAL,
    p_neu          REAL,
    score          REAL NOT NULL CHECK (score BETWEEN -1 AND 1),
    lm_counts      JSONB,                           -- uncertainty, litigious, ...
    code_commit    TEXT NOT NULL,
    PRIMARY KEY (sentence_id, scorer_id)
);

CREATE TABLE call_features (
    call_id            INT NOT NULL REFERENCES calls ON DELETE CASCADE,
    scorer_id          INT NOT NULL REFERENCES scorers,
    section            feature_section NOT NULL,
    n_sentences        INT,
    net_tone           REAL,
    pos_share          REAL,
    neg_share          REAL,
    uncertainty_ratio  REAL,
    tone_change_qoq    REAL,
    analyst_neg_share  REAL,                        -- qa only
    mgmt_neg_share     REAL,                        -- qa only
    evasiveness        REAL,                        -- qa only
    code_commit        TEXT NOT NULL,
    PRIMARY KEY (call_id, scorer_id, section)
);

-- Event study
CREATE TABLE events (
    call_id        INT PRIMARY KEY REFERENCES calls ON DELETE CASCADE,
    day0           DATE NOT NULL REFERENCES trading_days,
    alpha          REAL,
    beta           REAL,
    resid_sd       REAL,
    est_days       SMALLINT,
    car_0_1        REAL,
    car_2_20       REAL,
    car_2_60       REAL,
    excluded       BOOLEAN NOT NULL DEFAULT FALSE,
    exclude_reason TEXT,
    code_commit    TEXT NOT NULL
);

CREATE TABLE abnormal_returns (
    call_id        INT      NOT NULL REFERENCES events ON DELETE CASCADE,
    rel_day        SMALLINT NOT NULL CHECK (rel_day BETWEEN -5 AND 60),
    trade_date     DATE     NOT NULL,
    ret            REAL     NOT NULL,
    mkt_ret        REAL     NOT NULL,
    ar             REAL     NOT NULL,
    PRIMARY KEY (call_id, rel_day)
);

CREATE TABLE regression_results (
    result_id      SERIAL PRIMARY KEY,
    spec_name      TEXT NOT NULL,                   -- 'drift_qa_tone_finbert'
    scorer_id      INT  REFERENCES scorers,
    dep_var        TEXT NOT NULL,                   -- 'car_2_20'
    term           TEXT NOT NULL,
    coef           REAL,
    std_err        REAL,
    p_raw          REAL,
    p_holm         REAL,
    n_obs          INT,
    sample         TEXT NOT NULL CHECK (sample IN ('dev', 'holdout')),
    code_commit    TEXT NOT NULL
);

-- Backtests
CREATE TABLE backtests (
    backtest_id    SERIAL PRIMARY KEY,
    strategy       TEXT NOT NULL CHECK (strategy IN ('long_short', 'long_only', 'optimiser')),
    scorer_id      INT  REFERENCES scorers,
    signal         TEXT NOT NULL,
    holding_days   SMALLINT,
    cost_bps       REAL NOT NULL,
    sample         TEXT NOT NULL CHECK (sample IN ('dev', 'holdout')),
    start_date     DATE NOT NULL,
    end_date       DATE NOT NULL,
    sharpe         REAL,
    ann_return     REAL,
    ann_vol        REAL,
    max_drawdown   REAL,
    turnover       REAL,
    params         JSONB,
    code_commit    TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE backtest_positions (
    backtest_id    INT  NOT NULL REFERENCES backtests ON DELETE CASCADE,
    trade_date     DATE NOT NULL,
    company_id     INT  NOT NULL REFERENCES companies,
    side           trade_side NOT NULL,
    weight         REAL NOT NULL,
    call_id        INT  REFERENCES calls,
    PRIMARY KEY (backtest_id, trade_date, company_id)
);

CREATE TABLE backtest_daily (
    backtest_id    INT  NOT NULL REFERENCES backtests ON DELETE CASCADE,
    trade_date     DATE NOT NULL,
    gross_ret      REAL NOT NULL,
    net_ret        REAL NOT NULL,
    turnover       REAL,
    PRIMARY KEY (backtest_id, trade_date)
);

CREATE INDEX ON calls (company_id, call_at);
CREATE INDEX ON turns (call_id, section);
CREATE INDEX ON sentence_scores (scorer_id);
CREATE INDEX ON prices (trade_date);
