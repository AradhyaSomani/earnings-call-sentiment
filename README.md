# Earnings Call Sentiment Analyzer

Does the tone of Indian earnings calls predict stock returns after the call, beyond what the
reported numbers already explain? No results yet: the calls are collected and scored by two of the
three models, and the event study has not been run.

```bash
make install   # Python 3.11 or newer; Tesseract reads the scanned transcripts
make test
make data      # collect index history, prices, transcripts, results and call times (hours)
make score     # score every sentence; needs pip install -e ".[models]"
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
