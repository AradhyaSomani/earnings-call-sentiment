# Earnings Call Sentiment Analyzer

Does the tone of Indian earnings calls predict stock returns after the call, beyond what the
reported numbers already explain?

**Short answer:** prices react to tone within two days, and after that it is too late to trade on it.

- When a call sounds better than the company's previous one, the stock beats the market model by about
  60 to 80 basis points over two sessions for each standard deviation of change in tone (FY23 to FY25).
  A word list, FinBERT and a language model all find it. Nothing predicts the weeks after that.
  [Event study](docs/results.md)
- A long-short portfolio on the signal made no money after costs. [Backtest](docs/backtest.md)
- FY26 was held out and tested once. The reaction was of similar size, and the strategy failed: a
  Sharpe ratio of -0.44 where it needed 0.5. [The FY26 test](docs/holdout.md)

![Returns around calls whose tone rose or fell most](docs/img/tone_change_paths.png)

## The result in one table

| Calls from | Model | Two-day reaction | Strategy's yearly return | Sharpe ratio |
| --- | --- | --- | --- | --- |
| FY23 to FY25 | Word list (main) | +0.80% | -2.6% | -0.59 |
| FY23 to FY25 | FinBERT | +0.59% | -1.7% | -0.36 |
| FY23 to FY25 | Qwen3-4B | +0.78% | +0.1% | 0.04 |
| FY26 | Word list (main) | +0.80% | -1.8% | -0.44 |
| FY26 | FinBERT | +0.65% | +2.4% | 0.70 |
| FY26 | Qwen3-4B | +0.45% | +3.5% | 0.95 |

The reaction is the extra return over the day of the call and the next, for a rise in tone of one
standard deviation. The strategy trades after that, with 15 basis points of costs per trade. The
word list was chosen as the main model before FY26 was opened.

## The demo

**Live:** https://earnings-call-sentiment-analyzer.streamlit.app (three pages, without transcript text).
To run the full version:

```bash
make app       # four pages: the finding, a company over time, one transcript, score a new PDF
```

It reads the saved tables, so it needs `data/processed`. `demo/` holds a small copy for hosting
online, without transcript text or the upload page (`streamlit run demo/streamlit_app.py`). The API
serves the same data from PostgreSQL, with its documentation at http://127.0.0.1:8000/docs:

```bash
createdb ecs
make api       # loads the database, then starts the server
```

## Running it yourself

```bash
make install   # exact versions from requirements.txt; Python 3.11 or newer
make test
make data      # hours: downloads are paced; Tesseract reads the scanned transcripts
make score     # hours: Qwen3-4B took 6 on an Apple laptop's GPU
make events    # under a minute
make backtest  # under a minute
make holdout   # under a minute, and only with the holdout-frozen tag
make all       # all of the above from `data` on
```

Every results file records the commit that produced it. From the downloaded files and saved scores, a
fresh clone with the pinned versions gave the same calls, signals and results. The downloads and the
Qwen3-4B scoring were not repeated.

The data covers the Nifty 100 from FY23 to FY26: 1,182 calls, 120,503 speaker turns and 551,387
sentences.

- `docs/preregistration.md`: hypotheses and tests, fixed before any return is examined
- `docs/reconnaissance.md`: where the data comes from, how much of it there is, and its limits
- `docs/scoring.md`: the scoring models and how far they agree with labelled sentences
- `config/settings.yaml`: paths, dates and model settings
- `config/nifty100_changes.csv`: every Nifty 100 change since 2022, with its press release

The Loughran-McDonald dictionary is not included. It is free for academic research; download the
CSV from https://sraf.nd.edu/loughranmcdonald-master-dictionary/ to
`data/raw/lm/master_dictionary.csv`.
