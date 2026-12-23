# Earnings Call Sentiment Analyzer

Does the tone of Indian earnings calls predict stock returns after the call, beyond what the
reported numbers already explain?

**So far, on FY23 to FY25:** when a call sounds better than the company's previous one, the stock
beats the market model by about 60 to 80 basis points over the next two sessions for each standard
deviation of change in tone. A word list, FinBERT and a language model all find it. Nothing predicts
the weeks after that, and a long-short [backtest](docs/backtest.md) of the signal made no money. FY26
is held out and still untested. [Full results](docs/results.md)

![Returns around calls whose tone rose or fell most](docs/img/tone_change_paths.png)

```bash
make install   # Python 3.11 or newer; Tesseract reads the scanned transcripts
make test
make data      # collect index history, prices, transcripts, results and call times (hours)
make score     # score every sentence; needs pip install -e ".[models]" and hours on a GPU
make events    # the event study, its tables and charts; needs pip install -e ".[study]"
make backtest  # the portfolios, their tables and chart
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
