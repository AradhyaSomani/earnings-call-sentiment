# Results on FY23 to FY25

These are development results. FY26 was held out and tested once afterwards: see
[the FY26 test](holdout.md).

**In one paragraph:** when a company's call sounds better than its previous one, its stock tends to
beat the market model over the day of the call and the day after, by about 60 to 80 basis points for
each standard deviation of change in tone. All three models find it, and it survives the correction
for running 26 tests. After those two days nothing follows: no signal from any model predicts the
return over days 2 to 20. The market reacts to tone quickly, which makes this a finding about how
prices respond to calls and not, so far, a trading strategy.

![Returns around calls whose tone rose or fell most](img/tone_change_paths.png)

Lines are average cumulative abnormal returns from five days before the call, for the top and bottom
fifth of tone change in each quarter. Bands are 95% intervals across calls. The jump is at day 0, and
the gap after it is too uncertain to call a drift.

## The three questions

**1. Does tone explain the reaction over days 0 and 1?** Yes for the change in tone, for every
model. The level of net tone points the same way but does not survive the correction. Analysts'
negativity comes close with Qwen3-4B (-73 bps, Holm p 0.105).

**2. Does tone predict the drift over days 2 to 20?** No. None of the 13 tests is significant even
before the correction, and the intervals are wide: for most signals an effect of 50 bps can't be ruled out.

**3. Is a language model better than the word list?** Not for returns so far. The dictionary's
effect is as large as the others, although it agrees least with the labelled sentences
([scoring](scoring.md)). The pre-registered test of this question is on FY26.

## All 26 pre-registered tests

The effect is in basis points per standard deviation of the signal within its quarter. Every
regression has quarter effects and controls for profit growth, revenue growth (with separate slopes
for lenders), market value, prior return and prior volatility. Errors are clustered by company and
by quarter. 856 calls have usable returns and 778 also have every control. Tone change needs the
previous quarter's call, which leaves 657.

![All 26 tests](img/effects.png)

<!-- main -->
| Signal | Model | Window | Effect, bps | 95% interval | t | p | Holm p | Calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tone change | Dictionary | Days 0 to 1 | +80 | +48 to +111 | 5.6 | <0.001 | 0.006 | 657 |
| Tone change | FinBERT | Days 0 to 1 | +59 | +34 to +84 | 5.3 | <0.001 | 0.009 | 657 |
| Tone change | Qwen3-4B | Days 0 to 1 | +78 | +39 to +117 | 4.4 | 0.001 | 0.030 | 657 |
| Analyst negativity | Qwen3-4B | Days 0 to 1 | -73 | -118 to -28 | -3.5 | 0.005 | 0.105 | 777 |
| Net tone | Dictionary | Days 0 to 1 | +60 | +4 to +116 | 2.4 | 0.038 | 0.825 | 778 |
| Analyst negativity | Dictionary | Days 0 to 1 | -40 | -77 to -2 | -2.3 | 0.041 | 0.854 | 777 |
| Net tone | Qwen3-4B | Days 0 to 1 | +55 | -9 to +119 | 1.9 | 0.084 | 1.000 | 778 |
| Net tone | FinBERT | Days 0 to 1 | +37 | -7 to +81 | 1.8 | 0.095 | 1.000 | 778 |
| Analyst negativity | FinBERT | Days 0 to 1 | -27 | -62 to +7 | -1.7 | 0.112 | 1.000 | 777 |
| Uncertainty | Dictionary | Days 0 to 1 | +9 | -12 to +29 | 0.9 | 0.374 | 1.000 | 778 |
| Q&A gap | Dictionary | Days 0 to 1 | +17 | -26 to +59 | 0.9 | 0.409 | 1.000 | 766 |
| Q&A gap | FinBERT | Days 0 to 1 | +12 | -38 to +61 | 0.5 | 0.613 | 1.000 | 766 |
| Q&A gap | Qwen3-4B | Days 0 to 1 | +9 | -37 to +54 | 0.4 | 0.683 | 1.000 | 766 |
| Analyst negativity | FinBERT | Days 2 to 20 | +78 | -13 to +169 | 1.9 | 0.086 | 1.000 | 777 |
| Q&A gap | FinBERT | Days 2 to 20 | +34 | -6 to +74 | 1.9 | 0.091 | 1.000 | 766 |
| Uncertainty | Dictionary | Days 2 to 20 | +38 | -10 to +87 | 1.7 | 0.110 | 1.000 | 778 |
| Tone change | Dictionary | Days 2 to 20 | +28 | -29 to +84 | 1.1 | 0.299 | 1.000 | 657 |
| Q&A gap | Dictionary | Days 2 to 20 | +16 | -19 to +51 | 1.0 | 0.327 | 1.000 | 766 |
| Analyst negativity | Dictionary | Days 2 to 20 | +32 | -52 to +115 | 0.8 | 0.423 | 1.000 | 777 |
| Q&A gap | Qwen3-4B | Days 2 to 20 | +13 | -28 to +54 | 0.7 | 0.512 | 1.000 | 766 |
| Tone change | Qwen3-4B | Days 2 to 20 | +26 | -65 to +117 | 0.6 | 0.536 | 1.000 | 657 |
| Net tone | FinBERT | Days 2 to 20 | -17 | -85 to +51 | -0.5 | 0.596 | 1.000 | 778 |
| Tone change | FinBERT | Days 2 to 20 | -12 | -61 to +37 | -0.5 | 0.605 | 1.000 | 657 |
| Net tone | Dictionary | Days 2 to 20 | +15 | -74 to +103 | 0.4 | 0.722 | 1.000 | 778 |
| Analyst negativity | Qwen3-4B | Days 2 to 20 | +7 | -77 to +91 | 0.2 | 0.853 | 1.000 | 777 |
| Net tone | Qwen3-4B | Days 2 to 20 | +2 | -82 to +87 | 0.1 | 0.955 | 1.000 | 778 |
<!-- end -->

## Does the tone change result hold up?

Reaction over days 0 and 1, in basis points per standard deviation:

<!-- checks reaction -->
| Check | Dictionary | FinBERT | Qwen3-4B |
| --- | --- | --- | --- |
| Industry effects | +78 (p <0.001) | +58 (p <0.001) | +77 (p 0.002) |
| Fama-MacBeth | +87 (t 5.8) | +66 (t 4.3) | +92 (t 4.0) |
| 1,000 shuffles | p <0.001 | p <0.001 | p <0.001 |
| Placebo date | +5 (p 0.486) | +8 (p 0.329) | +16 (p 0.034) |
| Market-adjusted returns | +80 (p <0.001) | +58 (p <0.001) | +72 (p 0.005) |
| Without the 10 largest | +84 (p <0.001) | +56 (p <0.001) | +71 (p 0.002) |
| Without lenders | +93 (p <0.001) | +63 (p <0.001) | +89 (p 0.002) |
| Call time known | +66 (p 0.008) | +31 (p 0.127) | +52 (p 0.093) |
| Results traded before | +63 (p 0.025) | +66 (p 0.024) | +64 (p 0.006) |
| Results out since last close | +96 (p <0.001) | +57 (p 0.027) | +97 (p 0.005) |
<!-- end -->

- **Placebo date** moves the event 30 trading days back, where tone should explain nothing. The
  effects there are 5 to 16 bps. Qwen3-4B's is small but not quite zero (p 0.034).
- **Call time known** is the weakest check: with the 71% of calls whose start time is known, only
  the dictionary stays significant.
- **The last two rows were not pre-registered.** The results usually come out hours before the call,
  so the reaction could be to the numbers. In about half of the calls the results had already been
  traded on before day 0, and the effect is still there, at 63 to 66 bps.

This does not prove that tone causes the reaction. Tone may stand in for a surprise in the numbers
that year-on-year growth misses, since analysts' forecasts are not freely available for India. When
the results traded first, managers and analysts may also be responding to the price move.

## Drift after the call

The same checks for tone change over days 2 to 20:

<!-- checks drift -->
| Check | Dictionary | FinBERT | Qwen3-4B |
| --- | --- | --- | --- |
| Industry effects | +27 (p 0.262) | -14 (p 0.559) | +20 (p 0.613) |
| Fama-MacBeth | +44 (t 2.0) | +7 (t 0.3) | +39 (t 1.0) |
| 1,000 shuffles | p 0.310 | p 0.672 | p 0.371 |
| Placebo date | +70 (p 0.060) | +74 (p 0.023) | +48 (p 0.125) |
| Market-adjusted returns | +29 (p 0.361) | -7 (p 0.783) | +31 (p 0.458) |
| Without the 10 largest | +35 (p 0.286) | -11 (p 0.673) | +26 (p 0.574) |
| Without lenders | +40 (p 0.189) | +1 (p 0.977) | +44 (p 0.389) |
| Call time known | +18 (p 0.394) | +8 (p 0.791) | +34 (p 0.391) |
| Results traded before | +41 (p 0.413) | -73 (p 0.029) | -41 (p 0.346) |
| Results out since last close | +12 (p 0.673) | +38 (p 0.182) | +88 (p 0.090) |
<!-- end -->

## Q&A against prepared remarks

Both in one regression. Over days 0 and 1 the tone of the Q&A carries the effect and the prepared
remarks add little. The test that the two are equal rejects only for the dictionary, and six such
tests were run, so this is a hint and not a finding.

<!-- sections -->
| Model | Window | Q&A, bps | Prepared, bps | p, equal | Calls |
| --- | --- | --- | --- | --- | --- |
| FinBERT | Days 0 to 1 | +56 (p 0.013) | -4 (p 0.877) | 0.100 | 766 |
| Qwen3-4B | Days 0 to 1 | +50 (p 0.047) | +20 (p 0.440) | 0.235 | 766 |
| Dictionary | Days 0 to 1 | +67 (p 0.014) | -5 (p 0.842) | 0.041 | 766 |
| FinBERT | Days 2 to 20 | -4 (p 0.881) | -34 (p 0.109) | 0.310 | 766 |
| Qwen3-4B | Days 2 to 20 | +5 (p 0.879) | -3 (p 0.928) | 0.804 | 766 |
| Dictionary | Days 2 to 20 | +20 (p 0.542) | -15 (p 0.503) | 0.247 | 766 |
<!-- end -->

## Where net tone matters

These splits are descriptive and not corrected for the number of tests. The reaction to net tone is
larger among the smaller half of the companies.

<!-- splits -->
| Calls from | Window | Dictionary | FinBERT | Qwen3-4B | Calls |
| --- | --- | --- | --- | --- | --- |
| larger companies | Days 0 to 1 | +16 (p 0.529) | +7 (p 0.717) | +25 (p 0.365) | 392 |
| larger companies | Days 2 to 20 | +33 (p 0.320) | +14 (p 0.552) | +37 (p 0.145) | 392 |
| smaller companies | Days 0 to 1 | +114 (p 0.020) | +71 (p 0.069) | +85 (p 0.068) | 386 |
| smaller companies | Days 2 to 20 | -11 (p 0.865) | -58 (p 0.349) | -28 (p 0.670) | 386 |
| profit grew | Days 0 to 1 | +53 (p 0.044) | +33 (p 0.091) | +53 (p 0.054) | 573 |
| profit grew | Days 2 to 20 | +76 (p 0.081) | +37 (p 0.271) | +47 (p 0.298) | 573 |
| profit fell | Days 0 to 1 | +60 (p 0.278) | +22 (p 0.663) | +45 (p 0.384) | 205 |
| profit fell | Days 2 to 20 | -103 (p 0.064) | -117 (p 0.031) | -89 (p 0.192) | 205 |
<!-- end -->

## What didn't work

- **Predicting drift.** None of the signals did, and this was the result a strategy would need.
- **The Q&A gap.** Q&A being more or less positive than the prepared remarks explains nothing.
- **Uncertainty words** explain nothing.
- **Net tone by itself.** Some companies always sound upbeat, so the level says less than the change.

The path of returns around the most positive and most negative calls, by the level of net tone:

![Returns around the most positive and most negative calls](img/net_tone_paths.png)
