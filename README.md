# Earnings Call Sentiment Analyzer

Does the tone of Indian earnings calls predict stock returns after the call, beyond what the
reported numbers already explain? No results yet: the project is in Phase 0.

```bash
make install   # Python 3.11 or newer
make test
make data      # rebuild the Nifty 100 history; prices for five test companies and the Nifty 50
```

- `docs/preregistration.md`: hypotheses and tests, fixed before any return is examined
- `docs/reconnaissance.md`: where the test transcripts live
- `config/settings.yaml`: paths, dates and model settings
- `config/nifty100_changes.csv`: every Nifty 100 change since 2022, with its press release

The Loughran-McDonald dictionary is not included. It is free for academic research; download the
CSV from https://sraf.nd.edu/loughranmcdonald-master-dictionary/ to
`data/raw/lm/master_dictionary.csv`.
