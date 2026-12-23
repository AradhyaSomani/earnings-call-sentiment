"""Against a real PostgreSQL, whose `ecs` schema is replaced: set ECS_TEST_DATABASE_URL to run."""

import os
from pathlib import Path

import pytest

URL = os.environ.get("ECS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="ECS_TEST_DATABASE_URL is not set")

ROWS = """
INSERT INTO companies (company_id, nse_symbol, yf_ticker, name, industry, is_fno)
    VALUES (1, 'AAA', 'AAA.NS', 'A Ltd.', 'Power', true),
           (2, 'BBB', 'BBB.NS', 'B Ltd.', NULL, false);
INSERT INTO trading_days VALUES ('2024-08-01'), ('2024-08-02');
INSERT INTO calls (call_id, company_id, fiscal_year, fiscal_quarter, call_at)
    VALUES (7, 1, 2025, 1, '2024-08-01 10:00+05:30'), (8, 1, 2025, 2, '2024-11-01 10:00+05:30');
INSERT INTO speakers (speaker_id, call_id, name, role) VALUES (1, 7, 'Asha', 'management');
INSERT INTO turns (turn_id, call_id, speaker_id, section, kind, seq_no, text)
    VALUES (1, 7, 1, 'prepared', 'remark', 1, 'Good. Bad.');
INSERT INTO sentences (sentence_id, turn_id, seq_no, text) 
    VALUES (1, 1, 1, 'Good.'), (2, 1, 2, 'Bad.');
INSERT INTO scorers (scorer_id, name, method, version) VALUES (1, 'finbert', 'transformer', 'v');
INSERT INTO sentence_scores (sentence_id, scorer_id, score) VALUES (1, 1, 0.9), (2, 1, -0.9);
INSERT INTO call_features (call_id, scorer_id, section, n_sentences, net_tone, tone_change_qoq,
    analyst_neg_share, code_commit) VALUES
    (7, 1, 'all', 2, 0.1, NULL, NULL, 'c'), (7, 1, 'prepared', 1, 0.3, NULL, NULL, 'c'),
    (7, 1, 'qa', 1, 0.05, NULL, 0.2, 'c'), (8, 1, 'all', 2, 0.4, 0.3, NULL, 'c'),
    (8, 1, 'prepared', 1, 0.4, 0.1, NULL, 'c'), (8, 1, 'qa', 1, 0.4, 0.35, 0.1, 'c');
INSERT INTO events (call_id, day0, car_0_1, code_commit) VALUES (7, '2024-08-01', 0.02, 'c');
INSERT INTO abnormal_returns VALUES (7, 0, '2024-08-01', 0.02, 0.01, 0.01),
    (7, 1, '2024-08-02', 0.02, 0.01, 0.02);
INSERT INTO regression_results (spec_name, scorer_id, dep_var, term, coef, sample, code_commit)
    VALUES ('main', 1, 'car_0_1', 'net_tone', 0.004, 'dev', 'c');
INSERT INTO backtests (backtest_id, strategy, cost_bps, sample, start_date, end_date, params,
    code_commit) VALUES (1, 'optimiser', 15, 'dev', '2024-08-01', '2024-08-02', '{"beta": 1}', 'c');
INSERT INTO backtest_daily VALUES (1, '2024-08-01', 0.1, 0.1, 0), (1, '2024-08-02', 0.1, 0.1, 0);
"""


@pytest.fixture(scope="module")
def client():
    import psycopg
    from fastapi.testclient import TestClient

    from ecs.api.main import app

    schema = Path(__file__).parents[1] / "src" / "ecs" / "db" / "schema.sql"
    with psycopg.connect(URL) as db:
        db.execute("DROP SCHEMA IF EXISTS ecs CASCADE; CREATE SCHEMA ecs; SET search_path TO ecs")
        db.execute(schema.read_text())
        db.execute(ROWS)
    before = os.environ.get("ECS_DATABASE_URL")
    os.environ["ECS_DATABASE_URL"] = URL
    yield TestClient(app)
    if before is None:
        del os.environ["ECS_DATABASE_URL"]
    else:
        os.environ["ECS_DATABASE_URL"] = before


def test_health_and_companies(client):
    assert client.get("/health").json()["calls"] == 2
    assert [c["calls"] for c in client.get("/companies").json()] == [2, 0]


def test_calls_of_a_company(client):
    first, second = client.get("/companies/aaa/calls").json()
    assert first["car_0_1"] == pytest.approx(0.02)
    assert second["car_0_1"] is None and second["tone_change_qoq"]["finbert"] == pytest.approx(0.3)
    assert client.get("/companies/bbb/calls").json() == []
    assert client.get("/companies/nope/calls").status_code == 404


def test_one_call(client):
    found = client.get("/calls/7").json()
    assert found["symbol"] == "AAA" and len(found["features"]) == 3
    assert [s["score"] > 0 for s in client.get("/calls/7/sentences").json()] == [True, False]
    paths = client.get("/calls/7/abnormal-returns").json()
    assert paths[-1]["car"] == pytest.approx(0.03)
    for missing in ("", "/sentences", "/abnormal-returns"):
        assert client.get(f"/calls/99{missing}").status_code == 404


@pytest.mark.parametrize(
    ("feature", "value"),
    [("net_tone", 0.4), ("tone_change_qoq", 0.3), ("qa_gap", 0.0), ("analyst_neg_share", 0.1)],
)
def test_signals_take_each_section_once(client, feature, value):
    rows = client.get(f"/signals?quarter=FY25Q2&feature={feature}").json()
    assert [r["value"] for r in rows] == [pytest.approx(value)]


def test_signals_refuse_other_input(client):
    assert client.get("/signals?quarter=2025Q1").status_code == 422
    assert client.get("/signals?quarter=FY25Q2&feature=call_id").status_code == 422


def test_results(client):
    assert client.get("/results/regressions").json()[0]["signal"] == "net_tone"
    assert client.get("/results/regressions?check=other").status_code == 404
    assert client.get("/backtests?sample=holdout").json() == []
    assert client.get("/backtests").json()[0]["params"] == {"beta": 1}
    assert client.get("/backtests/1/equity").json()[-1]["equity"] == pytest.approx(1.21)


def test_a_file_that_is_not_a_pdf_is_refused(client, monkeypatch):
    from ecs.score import upload

    monkeypatch.setattr(upload, "available", lambda: {"lm_dictionary": True})
    answer = client.post("/score", files={"file": b"hello"})
    assert answer.status_code == 422 and "not a PDF" in answer.json()["detail"]
