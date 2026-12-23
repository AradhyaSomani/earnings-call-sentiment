"""FinBERT scorer: three probabilities per sentence from ProsusAI/finbert.

The model's licence is CC BY-NC-SA 4.0, so it is for non-commercial use.
"""

import pandas as pd
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

SHORT = {"positive": "p_pos", "negative": "p_neg", "neutral": "p_neu"}


class FinBERT:
    name = "finbert"

    def __init__(self, model: str, revision: str, batch_size: int = 64, max_tokens: int = 128):
        self.tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)
        self.model = AutoModelForSequenceClassification.from_pretrained(model, revision=revision)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.eval().to(self.device)
        self.labels = [self.model.config.id2label[i] for i in range(3)]
        self.batch_size, self.max_tokens = batch_size, max_tokens
        self.version = f"{revision[:8]}-{max_tokens}"

    def score(self, sentences: list[str]) -> pd.DataFrame:
        lengths = [len(ids) for ids in self.tokenizer(sentences)["input_ids"]]
        cut = sum(n > self.max_tokens for n in lengths)
        if cut:
            print(f"{cut} of {len(sentences)} sentences cut at {self.max_tokens} tokens")
        order = sorted(range(len(sentences)), key=lengths.__getitem__)  # so batches pad little
        parts = []
        # Half precision only on a GPU: on some processors PyTorch's CPU version of it gave every
        # sentence nearly the same score, depending on which libraries were loaded first.
        gpu = self.device == "cuda"
        with torch.inference_mode(), torch.autocast(self.device, torch.bfloat16, enabled=gpu):
            for start in range(0, len(order), self.batch_size):
                batch = self.tokenizer(
                    [sentences[i] for i in order[start : start + self.batch_size]],
                    padding=True,
                    truncation=True,
                    max_length=self.max_tokens,
                    return_tensors="pt",
                ).to(self.device)
                parts.append(self.model(**batch).logits.float().softmax(-1).cpu())
        out = pd.DataFrame(torch.cat(parts).numpy(), columns=self.labels, index=order).sort_index()
        label = out.idxmax(axis=1)
        out = out.rename(columns=SHORT)[list(SHORT.values())]
        return out.assign(label=label, score=out.p_pos - out.p_neg)
