"""How far management's answers stray from the questions, by the meaning of the words.

An exploratory feature: it is not one of the pre-registered signals.
"""

import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

from ecs.config import path, settings

MIN_WORDS = 8  # "Yes, sure" neither answers nor avoids anything


def pairs(turns: pd.DataFrame) -> pd.DataFrame:
    """Each question with everything management said in answer to it."""
    questions = turns[turns.kind == "question"][["call_id", "seq_no", "text"]]
    answers = turns[turns.kind == "answer"].dropna(subset="answers_turn")
    answers = answers.groupby(["call_id", "answers_turn"]).text.agg(" ".join).rename("answer")
    both = questions.merge(
        answers, left_on=["call_id", "seq_no"], right_on=["call_id", "answers_turn"]
    )
    long = both[["text", "answer"]].apply(lambda t: t.str.split().str.len()).min(axis=1)
    return both[long >= MIN_WORDS].reset_index(drop=True)


class Embedder:
    def __init__(self, model: str, revision: str, batch_size: int = 64, max_tokens: int = 256):
        self.tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)
        self.model = AutoModel.from_pretrained(model, revision=revision).eval()
        self.batch_size, self.max_tokens = batch_size, max_tokens

    @torch.inference_mode()
    @torch.autocast("cpu", torch.bfloat16)
    def embed(self, texts: list[str]) -> torch.Tensor:
        """One unit vector per text."""
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = [None] * len(texts)
        for start in range(0, len(order), self.batch_size):
            batch = order[start : start + self.batch_size]
            tokens = self.tokenizer(
                [texts[i] for i in batch],
                padding=True,
                truncation=True,
                max_length=self.max_tokens,
                return_tensors="pt",
            )
            hidden = self.model(**tokens).last_hidden_state
            mask = tokens["attention_mask"].unsqueeze(-1)
            mean = (hidden.float() * mask).sum(1) / mask.sum(1)
            for i, vector in zip(batch, torch.nn.functional.normalize(mean), strict=True):
                out[i] = vector
        return torch.stack(out)


def main() -> None:
    folder = path("processed")
    found = pairs(pd.read_parquet(folder / "turns.parquet"))
    embedder = Embedder(**settings()["embeddings"])
    questions, answers = embedder.embed(found.text.tolist()), embedder.embed(found.answer.tolist())
    found["evasiveness"] = 1 - (questions * answers).sum(1).numpy()
    table = found.groupby("call_id").evasiveness.mean().reset_index()
    table.to_parquet(folder / "evasiveness.parquet", index=False)
    print(f"{len(found)} questions with an answer in {len(table)} calls")
    print(table.evasiveness.describe().round(3).to_string())


if __name__ == "__main__":
    main()
