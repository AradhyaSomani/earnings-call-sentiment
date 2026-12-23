# Pre-registration

**Status: locked on 22 December 2026** as the commit tagged `prereg-v1`. Later changes go under
"Amendments" with a date and a reason; the text above that heading is never edited.

No return after any call has been looked at when this was written.

## Questions

1. Does call tone explain the abnormal return over [0, +1], after controls?
2. Does tone predict the drift over [+2, +20], after controls?
3. Do FinBERT or an LLM predict returns better than the Loughran-McDonald dictionary?

## Signals and predicted signs

| Signal | Definition | Predicted sign |
| --- | --- | --- |
| Net tone | positive minus negative sentence share, whole call | + |
| Q&A gap | Q&A net tone minus prepared net tone | + |
| Tone change | net tone minus the same company's previous call | + |
| Analyst negativity | negative share of analysts' question sentences | - |
| Uncertainty | share of Loughran-McDonald uncertainty words, whole call | - |

"Question" and "questions" are removed from the Loughran-McDonald negative list, and "good" is
ignored in greetings, because both are call boilerplate. This was decided from the text of five
transcripts, without looking at returns.

Signals are winsorised at the 1st and 99th percentiles and standardised within each quarter for
the regressions. That uses the whole quarter's calls, so the backtest does not use these values:
it ranks each call only against calls from the previous 90 days.

## Sample

- A company is in the sample for a quarter if it was in the Nifty 100 on the first day of that
  quarter. "Quarter" is the fiscal quarter being reported, not the date of the call.
- Development: calls reporting FY23 to FY25. Hold-out: calls reporting FY26.
- FY26 transcripts may be downloaded and parsed, but no FY26 score is compared with a return until
  the `holdout-frozen` tag. The hold-out is run once.
- Banks and other lenders stay in the main sample, with their own profit-growth and revenue-growth
  slopes (each control interacted with a lender dummy). Results without them are a robustness check.

## Event definition

- Day 0 is the first session in which the call could be traded: the call day if the call ended
  before 15:30 IST, otherwise the next trading day. An unknown time means the next trading day,
  and the row is flagged.
- Transcripts rarely state the time. The scheduled start comes from the notice the company files
  before the call, and the call is assumed to last 90 minutes, so a start after 14:00 IST means
  the next trading day.
- An event is dropped if a *different* quarter's results or call for the same company falls inside
  [-5, +20]. The results being discussed on the call do not count, since they are normally
  released within a day of it.
- Market model: alpha and beta on days [-250, -30] against the Nifty 50, at least 150 valid days.

## Tests

- Dependent variables: CAR[0, +1] and CAR[+2, +20]. CAR[+2, +60] is descriptive only.
- OLS with quarter fixed effects; standard errors clustered by company and by quarter.
- Controls: year-on-year profit growth, year-on-year revenue growth, log market cap, return over
  [-20, -1], volatility before the event.
- Family for the Holm correction: 26 tests. Four signals x three models x two windows is 24, and
  uncertainty adds 2, because it comes from the dictionary alone.
- An effect is claimed only if its Holm-adjusted p-value is below 0.05 with the predicted sign. A
  drift claim must also vanish at the placebo date (day 0 moved back 30 trading days).
- Q&A against prepared tone: both in one model, Wald test that the coefficients are equal.
- Question 3 is judged by out-of-sample R² and backtest Sharpe on FY26.

## Tradability

Net Sharpe above 0.5 on FY26 for the long-short portfolio at 15 bps one-way costs. The signal is
chosen on development data only.

## Known weakness

Profit growth stands in for the earnings surprise, because consensus estimates are not freely
available. Tone may pick up part of a surprise that this control misses.

## Amendments

### 23 December 2026: details the text above leaves open

Written before any return was compared with a score.

- **Which calls count.** A call is used only if it falls between one day before and ten days after
  the release of the quarter's results. This drops calls about deals and yearly investor days.
  Calls held only for journalists are dropped too.
- **Tone change** is blank when the previous quarter's call is missing, because the change since an
  older call covers a different stretch of time.
- **Controls.** Growth, market value, prior return and prior volatility are winsorised at the 1st
  and 99th percentiles of the sample and put in units of one standard deviation. Growth is the
  change over the absolute size of last year's figure. Volatility is over [-60, -1].
- **Market value** is the shares at the quarter's end times the last close before day 0.
- **Lenders** are the companies listed under `lenders` in `config/settings.yaml`.
- **Clustered errors** use a t distribution with one fewer degree of freedom than there are
  quarters, which is stricter than the normal distribution.
- **Demergers.** An event whose windows contain a demerger date is dropped, because the return on
  that day is not really known.

### 23 December 2026: settings for FY26

Written after the FY23 to FY25 results and before any FY26 score was compared with a return. The
commit tagged `holdout-frozen` holds these settings and the code that runs them.

- **Main signal:** change in tone, scored by the dictionary. It had the strongest result in the event
  study. Its backtest was the weakest of the three models, so the choice does not follow the backtest.
- **Portfolio:** long the top fifth and short the bottom fifth of the calls of the past 90 days,
  entry at the close of day +1, 20 sessions, at most 5% in a name, 15 basis points per trade.
- **It passes** if the net Sharpe ratio is above 0.5.
- **Question 3** compares FinBERT and Qwen3-4B with the dictionary on the same signal, by Sharpe ratio
  and by the share of the unexplained return in FY26 that the signal explains with coefficients from
  FY23 to FY25.
- The 26 tests are repeated on FY26 with their own Holm correction. With only four quarters, errors
  clustered by quarter are rough, so the size of an effect says more than its p-value.
