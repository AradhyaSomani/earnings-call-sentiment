# Backtest on FY23 to FY25

These are development results. FY26 was held out and tested once afterwards: see
[the FY26 test](holdout.md).

**In one paragraph:** buying the calls whose tone rose most and shorting the ones whose tone fell
most made no money. After 15 basis points per trade the long-short portfolio has a Sharpe ratio
between -0.59 and 0.04, depending on the model, far from the 0.5 set in the
[pre-registration](preregistration.md). That fits the [event study](results.md): prices move within
two days of a call, the portfolio buys at the end of the second day, and nothing reliable follows.

![Long-short and monthly portfolios](img/backtest.png)

## The long-short and long-only portfolios

- At the close of day +1 each call is ranked against all calls of the past 90 days by the change in
  tone. The top fifth is bought, the bottom fifth is sold short, and each position lasts 20 sessions.
- Each side is at most half of the capital and no name is more than 5% of it. Outside the reporting
  season few calls are open, so on average only 39% of the capital is in use. The rest is cash that
  earns nothing, which is why volatility is low.
- Costs are 15 basis points for each trade. The cost of borrowing shares or rolling futures is not
  included, so the short side looks better here than it would be.
- "F&O stocks" limits the shorts to shares with futures, the practical way to stay short for more
  than a day. The list is today's ([config/fno_stocks.csv](../config/fno_stocks.csv)), not the one
  of each date.

<!-- strategies -->
| Portfolio | Model | Return | Volatility | Sharpe before costs | Sharpe | Worst fall | Days up | Turnover | Alpha (t) | Beta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Long-short | Dictionary | -2.6% | 4.3% | -0.15 | -0.59 | -10.5% | 35% | 12.8x | -1.7% (-0.8) | -0.06 |
| Long-short | FinBERT | -1.7% | 4.5% | 0.06 | -0.36 | -5.5% | 32% | 12.9x | -0.8% (-0.3) | -0.06 |
| Long-short | Qwen3-4B | +0.1% | 4.0% | 0.53 | 0.04 | -6.1% | 35% | 13.1x | +0.8% (0.3) | -0.04 |
| Long-short, shorts only in F&O stocks | Dictionary | -2.4% | 4.2% | -0.11 | -0.55 | -10.0% | 35% | 12.5x | -1.6% (-0.8) | -0.05 |
| Long-short, shorts only in F&O stocks | FinBERT | -1.7% | 4.4% | 0.08 | -0.36 | -5.6% | 33% | 12.8x | -0.8% (-0.3) | -0.06 |
| Long-short, shorts only in F&O stocks | Qwen3-4B | +0.5% | 3.9% | 0.63 | 0.14 | -6.1% | 35% | 12.9x | +1.0% (0.4) | -0.03 |
| Long only | Dictionary | +5.3% | 4.6% | 1.34 | 1.15 | -3.9% | 38% | 5.7x | +2.4% (1.2) | 0.20 |
| Long only | FinBERT | +5.3% | 5.0% | 1.22 | 1.04 | -6.3% | 37% | 5.9x | +2.2% (0.8) | 0.22 |
| Long only | Qwen3-4B | +6.5% | 5.2% | 1.40 | 1.23 | -5.8% | 36% | 6.0x | +3.2% (1.2) | 0.23 |
| Long-short, after the transcript is filed | Dictionary | -2.4% | 4.3% | -0.09 | -0.54 | -9.4% | 38% | 13.0x | -1.9% (-0.8) | -0.03 |
| Long-short, after the transcript is filed | FinBERT | -1.8% | 4.0% | 0.06 | -0.43 | -6.1% | 36% | 12.9x | -1.3% (-0.6) | -0.03 |
| Long-short, after the transcript is filed | Qwen3-4B | -0.0% | 4.1% | 0.50 | 0.01 | -6.9% | 36% | 13.2x | +0.0% (0.0) | 0.00 |
| Long only, after the transcript is filed | Dictionary | +7.9% | 4.7% | 1.83 | 1.64 | -3.4% | 39% | 5.9x | +4.5% (2.1) | 0.22 |
| Long only, after the transcript is filed | FinBERT | +7.2% | 5.1% | 1.57 | 1.39 | -4.2% | 38% | 6.0x | +3.6% (1.4) | 0.24 |
| Long only, after the transcript is filed | Qwen3-4B | +8.0% | 5.5% | 1.59 | 1.43 | -5.9% | 38% | 6.1x | +4.5% (1.4) | 0.25 |
<!-- end -->

**The transcript comes later than the trade.** Only 6% of the transcripts were on the exchange by
the close of day +1; the typical one arrives two sessions after that. The first three portfolios
therefore assume that someone listened to the call and transcribed it. The last two wait for the
filing. The long-short result doesn't change.

**The long-only rows are mostly the market going up.** The top fifth beats what its market exposure
explains by 2% to 5% a year. Only one of the six figures, the dictionary after the filing, has a t
statistic above 2, and that is before any correction for looking at many portfolios. Roughly 1% a
year of it is dividends, which the share prices include and the Nifty 50 price index does not. Most
of it was earned in the year to March 2024.

### Costs

Sharpe ratio at three costs per trade:

<!-- costs -->
| Portfolio | Model | 5 bps | 15 bps | 30 bps |
| --- | --- | --- | --- | --- |
| Long-short | Dictionary | -0.30 | -0.59 | -1.04 |
| Long-short | FinBERT | -0.08 | -0.36 | -0.79 |
| Long-short | Qwen3-4B | 0.37 | 0.04 | -0.44 |
| Long only | Dictionary | 1.28 | 1.15 | 0.97 |
| Long only | FinBERT | 1.16 | 1.04 | 0.87 |
| Long only | Qwen3-4B | 1.34 | 1.23 | 1.06 |
<!-- end -->

### Other signals

Sharpe ratio of the long-short portfolio, after costs. None reaches 0.5, so choosing another signal
would not have changed the conclusion.

<!-- signals -->
| Signal | Dictionary | FinBERT | Qwen3-4B |
| --- | --- | --- | --- |
| Net tone | -0.54 | -0.21 | -0.58 |
| Tone change | -0.59 | -0.36 | 0.04 |
| Q&A gap | -0.32 | 0.21 | -0.31 |
| Analyst negativity | -0.24 | -0.13 | 0.09 |
| Uncertainty | -1.89 |  |  |
<!-- end -->

## A monthly portfolio with a tilt towards tone

At each month end an optimiser spreads the capital over the companies then in the Nifty 100. It aims
for low risk, using the covariance of the past 60 sessions, with at most 10% in a company and 30% in an
industry, and it counts the cost of trading. With the tilt it also expects a little more from
companies whose latest published transcript had a rise in tone, sized by the drift in the event study
and weighed down by how uncertain that is (Black-Litterman).

<!-- optimiser -->
| Portfolio | Return | Volatility | Sharpe | Worst fall | Turnover | Alpha (t) | Beta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Optimiser with tone | +26.7% | 11.6% | 2.09 | -16.8% | 5.5x | +13.5% (3.1) | 0.74 |
| Optimiser | +22.6% | 10.8% | 1.94 | -17.5% | 1.1x | +10.7% (2.7) | 0.70 |
| Equal weight | +20.8% | 14.5% | 1.37 | -21.7% | 0.9x | +5.1% (1.3) | 1.01 |
| Nifty 50 | +14.9% | 12.8% | 1.16 | -15.8% |  |  |  |
<!-- end -->

The tilt added 3.3% a year after costs, but that is not reliable evidence: its t statistic is 1.3,
and the size of the tilt was estimated on these same years. FY26 was the fair test, and there the tilt lost money. The optimiser
without tone also beat the index, which says something about low-risk shares in these years and nothing
about calls.

## Year by year and by industry

For the dictionary's change in tone, after costs:

<!-- years -->
| Portfolio | To March 2023 | To March 2024 | To March 2025 | April to June 2025 |
| --- | --- | --- | --- | --- |
| Long-short | -4.2% | -1.2% | +0.2% | -1.5% |
| Long-short, shorts only in F&O stocks | -4.2% | -1.7% | +1.3% | -1.5% |
| Long only | -0.8% | +9.7% | +2.5% | +2.5% |
| Long-short, after the transcript is filed | -6.2% | +1.7% | -1.0% | -0.5% |
| Long only, after the transcript is filed | -0.1% | +13.7% | +4.3% | +2.7% |
| Optimiser with tone | +1.5% | +55.3% | +15.0% | +8.3% |
| Optimiser | +2.1% | +49.5% | +8.9% | +7.6% |
| Equal weight | -2.6% | +52.7% | +4.5% | +10.1% |
<!-- end -->

What each industry added over the whole period, in points of capital before costs:

<!-- industries -->
| Industry | Long-short | Long only |
| --- | --- | --- |
| Financial Services | +3.6 | +4.4 |
| Oil Gas & Consumable Fuels | +1.3 | +0.6 |
| Metals & Mining | +1.1 | +3.2 |
| Consumer Services | +0.8 | +0.7 |
| Consumer Durables | +0.7 | +0.4 |
| Capital Goods | +0.4 | +1.3 |
| Construction | +0.3 | +0.2 |
| Realty | +0.2 | +0.3 |
| Chemicals | +0.1 | +0.3 |
| Power | +0.0 | +0.9 |
| Textiles | -0.1 | +0.0 |
| Fast Moving Consumer Goods | -0.8 | -0.4 |
| Construction Materials | -0.8 | +0.5 |
| Healthcare | -1.0 | +0.2 |
| Automobile and Auto Components | -1.3 | +1.6 |
| Telecommunication | -1.4 | +0.1 |
| Services | -2.1 | +0.6 |
| Information Technology | -2.9 | +0.9 |
<!-- end -->

## Tone in unseen calls

Each year was predicted from the other two (`ecs.events.out_of_sample`). Change in tone explains 1.7%
(FinBERT), 2.1% (dictionary) and 2.8% (Qwen3-4B) of what the controls leave unexplained over days 0
and 1. Over days 2 to 20 it explains nothing with any model. On FY26 the same measure decides whether
a language model beats the word list.

## Settings for FY26

Fixed by the commit tagged `holdout-frozen`, after which FY26 is run once and reported whatever it
shows:

| Setting | Value | Why |
| --- | --- | --- |
| Signal | Change in tone | The only one that survived the correction |
| Model | Dictionary | The strongest result in the event study. Its backtest was the worst of the three, and it was not picked by backtest |
| Portfolio | Long-short, entry at the close of day +1, 20 sessions, 5% cap | As planned |
| Cost | 15 basis points per trade | As pre-registered |
| Passes if | Sharpe above 0.5 | As pre-registered |

FinBERT and Qwen3-4B run on the same settings, to answer whether a language model does better. On these
results the honest expectation is that the portfolio fails on FY26.
