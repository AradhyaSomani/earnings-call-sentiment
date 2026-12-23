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

```bash
make install   # Python 3.11 or newer; Tesseract reads the scanned transcripts
make test
make data      # collect index history, prices, transcripts, results and call times (hours)
make score     # score every sentence; needs pip install -e ".[models]" and hours on a GPU
make events    # the event study, its tables and charts; needs pip install -e ".[study]"
make backtest  # the portfolios, their tables and chart
make holdout   # the FY26 test; needs the holdout-frozen tag
python -m ecs.db.load postgresql:///ecs   # optional, needs pip install -e ".[db]"
```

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
