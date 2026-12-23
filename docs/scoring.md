# Scoring

Each sentence gets the probability of being positive, negative or neutral. A call's net tone is the
share of positive sentences minus the share of negative ones. Moderators are left out.

| Model | Reads | Notes |
| --- | --- | --- |
| Loughran-McDonald dictionary | one sentence | counts words; "not" within three words flips a positive |
| FinBERT (`ProsusAI/finbert`) | one sentence, up to 128 tokens | licence CC BY-NC-SA 4.0 |
| Qwen3-4B-Instruct-2507 | a passage of up to 150 words | 132,421 passages, about 6 hours on an M4 Pro |

The language model is run locally instead of through a paid service. It rates each passage from 1
to 5, and the probabilities of the five digits are read directly, so there is no sampling and no
invalid answer. The prompt is in `src/ecs/score/llm.py` and its hash is part of the version stored
with every score.

## Agreement with 300 labelled sentences

150 sentences from prepared remarks and 150 from Q&A, FY23 to FY25, were labelled before looking at
any model's score: 109 positive, 27 negative, 164 neutral. The labels come from one reader, so they
are a guide and not a gold standard. No prompt or setting was tuned on them.

| Model | Accuracy | F1 positive | F1 negative | F1 neutral | Macro F1 |
| --- | --- | --- | --- | --- | --- |
| Always neutral | 0.547 | 0.000 | 0.000 | 0.707 | 0.236 |
| Dictionary | 0.607 | 0.471 | 0.333 | 0.710 | 0.505 |
| Qwen3-4B | 0.643 | 0.717 | 0.575 | 0.581 | 0.624 |
| FinBERT | 0.767 | 0.745 | 0.596 | 0.805 | 0.715 |

Qwen3-1.7B was also tried and never found a negative sentence, so it is not used.

## Does tone move with the facts?

On FY23 to FY25 calls, net tone is higher where profit grew than where it fell.

| Model | Profit grew (580 calls) | Profit fell (207 calls) | t |
| --- | --- | --- | --- |
| Dictionary | 0.082 | 0.068 | 2.9 |
| FinBERT | 0.185 | 0.162 | 3.9 |
| Qwen3-4B | 0.561 | 0.494 | 4.8 |

Call-level tone has a correlation of 0.71 between the dictionary and FinBERT, 0.67 between FinBERT
and Qwen3-4B, and 0.59 between the dictionary and Qwen3-4B: related, but not the same. GAIL and
Gland Pharma are among the ten most negative for all three, in quarters when their margins fell.
Tone is much lower in Q&A than in prepared remarks for every model.
