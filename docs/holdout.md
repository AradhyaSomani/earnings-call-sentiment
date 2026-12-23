# The FY26 test

FY26 was kept closed until the signal, the portfolio and the code were fixed in the commit tagged
`holdout-frozen`. It was then run once, on 23 December 2026. This page reports what came out.

**In one paragraph:** the strategy failed. The long-short portfolio on the dictionary's change in tone
had a Sharpe ratio of -0.44 after costs, and it needed 0.5. The finding from the event study held up
better: prices again moved with the change in tone over the two days of the call, by about the same
amount with every model, although one year is too short for that to be statistically significant on
its own. Tone again predicted nothing after those two days.

![FY26 against the years before](img/holdout.png)

Lines on the left are 95% intervals. They are much wider for FY26, which has four quarters instead of
twelve.

## The models

<!-- models -->
| Calls from | Model | Reaction, bps | Explained in unseen calls | Return | Sharpe | Worst fall | Alpha (t) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FY23 to FY25 | Dictionary | +80 | +2.1% | -2.6% | -0.59 | -10.5% | -1.7% (-0.8) |
| FY23 to FY25 | FinBERT | +59 | +1.7% | -1.7% | -0.36 | -5.5% | -0.8% (-0.3) |
| FY23 to FY25 | Qwen3-4B | +78 | +2.8% | +0.1% | 0.04 | -6.1% | +0.8% (0.3) |
| FY26 | Dictionary | +80 | +4.5% | -1.8% | -0.44 | -4.0% | -2.0% (-0.6) |
| FY26 | FinBERT | +65 | +2.8% | +2.4% | 0.70 | -2.5% | +2.2% (0.7) |
| FY26 | Qwen3-4B | +45 | +0.5% | +3.5% | 0.95 | -3.0% | +3.4% (1.4) |
<!-- end -->

"Explained in unseen calls" is the share of the return over days 0 and 1 left after the controls that
the signal explains, with coefficients taken from other years.

**FinBERT and Qwen3-4B did pass 0.5, but that does not make them a strategy.** They were not the main
signal, and on FY23 to FY25 the same portfolios earned about nothing (0.04) or lost money (-0.36). The
Sharpe ratio of a single year has a standard error of about 1, so 0.95 is not distinguishable from
zero, and neither model's lead over the dictionary is significant (t 1.3 for both). Switching to the
better one now would be choosing with hindsight.

**Is a language model better than the word list?** The two measures fixed beforehand disagree. By
Sharpe ratio Qwen3-4B leads. By the return explained in unseen calls the dictionary leads. The answer is
that these data show no clear difference.

## Does the reaction hold up?

In size, yes: +80, +65 and +45 basis points for each standard deviation, against +80, +59 and +78
before. None is significant with errors clustered on four quarters, and none of the 26 tests survives
the correction. Two things support it all the same: coefficients from the earlier years explain part of
the FY26 reaction with every model, and shuffling the scores within quarters rarely gives an effect as
large for the dictionary and FinBERT.

One check is weaker than before. Where the results had already been traded on before the call, the
effect is smaller (+37, +40 and -2 basis points). In FY23 to FY25 it was more than 60 for every model.
So part of the reaction may be to the results themselves and not to how the call sounded.

<!-- checks -->
| Check | Dictionary | FinBERT | Qwen3-4B |
| --- | --- | --- | --- |
| Industry effects | +85 (p 0.140) | +69 (p 0.071) | +50 (p 0.128) |
| Fama-MacBeth | +90 (t 2.1) | +73 (t 2.3) | +50 (t 2.2) |
| 1,000 shuffles | p <0.001 | p 0.005 | p 0.064 |
| Placebo date | +8 (p 0.265) | +21 (p 0.024) | +15 |
| Market-adjusted returns | +79 (p 0.152) | +63 (p 0.125) | +45 (p 0.126) |
| Without the 10 largest | +104 (p 0.085) | +77 (p 0.075) | +58 (p 0.071) |
| Without lenders | +84 (p 0.092) | +70 (p 0.083) | +51 (p 0.123) |
| Call time known | +85 (p 0.151) | +50 (p 0.286) | +32 (p 0.451) |
| Results traded before | +37 (p 0.387) | +40 (p 0.026) | -2 (p 0.944) |
| Results out since last close | +103 (p 0.157) | +70 (p 0.232) | +87 (p 0.069) |
<!-- end -->

A missing p-value means that the clustered error could not be computed with four quarters.

## The monthly portfolio

The tilt towards tone cost 8.8% a year (t -1.0), after adding 3.3% a year before. The earlier gain
did not hold.

<!-- optimiser -->
| Portfolio | Return | Volatility | Sharpe | Worst fall | Turnover | Alpha (t) | Beta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Optimiser with tone | -14.8% | 12.1% | -1.27 | -16.6% | 7.7x | -13.4% (-1.8) | 0.72 |
| Optimiser | -6.9% | 11.7% | -0.55 | -10.6% | 1.8x | -4.6% (-0.6) | 0.72 |
| Equal weight | +7.5% | 15.3% | 0.55 | -13.3% | 0.9x | +11.2% (1.8) | 1.07 |
| Nifty 50 | -3.5% | 13.4% | -0.20 | -15.2% |  |  |  |
<!-- end -->

## Other signals

Sharpe ratio of the long-short portfolio after costs. None comes near 0.5 except the change in tone:

<!-- signals -->
| Signal | Dictionary | FinBERT | Qwen3-4B |
| --- | --- | --- | --- |
| Net tone | -0.81 | -0.88 | -1.56 |
| Tone change | -0.44 | 0.70 | 0.95 |
| Q&A gap | -3.04 | -2.77 | -0.91 |
| Analyst negativity | -2.09 | 0.10 | -1.98 |
| Uncertainty | -1.64 |  |  |
<!-- end -->

## All 26 tests on FY26

<!-- main -->
| Signal | Model | Window | Effect, bps | 95% interval | t | p | Holm p | Calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Analyst negativity | FinBERT | Days 0 to 1 | -55 | -103 to -8 | -3.7 | 0.035 | 0.899 | 294 |
| Analyst negativity | Dictionary | Days 0 to 1 | -82 | -191 to +28 | -2.4 | 0.099 | 1.000 | 294 |
| Tone change | FinBERT | Days 0 to 1 | +65 | -39 to +168 | 2.0 | 0.141 | 1.000 | 273 |
| Tone change | Qwen3-4B | Days 0 to 1 | +45 | -28 to +117 | 2.0 | 0.145 | 1.000 | 273 |
| Tone change | Dictionary | Days 0 to 1 | +80 | -59 to +220 | 1.8 | 0.165 | 1.000 | 273 |
| Net tone | Qwen3-4B | Days 0 to 1 | +56 | -44 to +155 | 1.8 | 0.174 | 1.000 | 294 |
| Analyst negativity | Qwen3-4B | Days 0 to 1 | -68 | -191 to +55 | -1.8 | 0.176 | 1.000 | 294 |
| Net tone | FinBERT | Days 0 to 1 | +47 | -69 to +162 | 1.3 | 0.288 | 1.000 | 294 |
| Net tone | Dictionary | Days 0 to 1 | +45 | -87 to +177 | 1.1 | 0.354 | 1.000 | 294 |
| Uncertainty | Dictionary | Days 0 to 1 | -16 | -84 to +51 | -0.8 | 0.501 | 1.000 | 294 |
| Q&A gap | FinBERT | Days 0 to 1 | +11 | -54 to +77 | 0.5 | 0.623 | 1.000 | 290 |
| Q&A gap | Qwen3-4B | Days 0 to 1 | +11 | -86 to +107 | 0.3 | 0.751 | 1.000 | 290 |
| Q&A gap | Dictionary | Days 0 to 1 | +8 | -80 to +96 | 0.3 | 0.783 | 1.000 | 290 |
| Q&A gap | Dictionary | Days 2 to 20 | -49 | -146 to +48 | -1.6 | 0.208 | 1.000 | 290 |
| Tone change | Qwen3-4B | Days 2 to 20 | +68 | -79 to +214 | 1.5 | 0.239 | 1.000 | 273 |
| Analyst negativity | Dictionary | Days 2 to 20 | +64 | -81 to +209 | 1.4 | 0.255 | 1.000 | 294 |
| Q&A gap | FinBERT | Days 2 to 20 | -32 | -130 to +66 | -1.0 | 0.375 | 1.000 | 290 |
| Analyst negativity | Qwen3-4B | Days 2 to 20 | +48 | -149 to +245 | 0.8 | 0.492 | 1.000 | 294 |
| Tone change | FinBERT | Days 2 to 20 | +44 | -141 to +229 | 0.8 | 0.506 | 1.000 | 273 |
| Net tone | FinBERT | Days 2 to 20 | -27 | -217 to +162 | -0.5 | 0.677 | 1.000 | 294 |
| Net tone | Dictionary | Days 2 to 20 | -34 | -323 to +256 | -0.4 | 0.737 | 1.000 | 294 |
| Q&A gap | Qwen3-4B | Days 2 to 20 | -11 | -140 to +118 | -0.3 | 0.804 | 1.000 | 290 |
| Tone change | Dictionary | Days 2 to 20 | +6 | -78 to +89 | 0.2 | 0.839 | 1.000 | 273 |
| Net tone | Qwen3-4B | Days 2 to 20 | -8 | -198 to +181 | -0.1 | 0.900 | 1.000 | 294 |
| Uncertainty | Dictionary | Days 2 to 20 | +7 | -167 to +181 | 0.1 | 0.903 | 1.000 | 294 |
| Analyst negativity | FinBERT | Days 2 to 20 | +1 | -102 to +104 | 0.0 | 0.973 | 1.000 | 294 |
<!-- end -->
