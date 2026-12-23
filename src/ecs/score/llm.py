"""Language model scorer: one judgement per passage, from an open model run locally.

The model answers with one digit from 1 to 5, and the probabilities of the five digits are read
directly instead of sampling an answer. That gives the same result on every run, can't produce an
invalid answer, and costs nothing per call.
"""

import hashlib

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, DynamicCache

PROMPT = """You rate the tone of passages from earnings calls of Indian companies, as an investor \
in the company would hear them.

Rate what the passage says about the company's results, operations or prospects:
1 = clearly bad news (losses, falling sales or margins, serious problems)
2 = somewhat bad (pressure, delays, worry, a doubtful or critical question)
3 = neutral (facts without direction, plain questions, procedure, greetings, thanks)
4 = somewhat good (steady progress, modest growth, reasonable confidence)
5 = clearly good news (strong growth, records, better margins, raised guidance)

Politeness is not good news. A question is neutral unless it states good or bad news itself. A \
fall in costs or bad loans is good; a rise in them is bad. Answer with one digit."""
SHORT_WORDS = 8  # "Thank you, that was helpful" and the like count as neutral without asking


def best_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


class LLM:
    name = "llm"

    def __init__(self, model: str, revision: str, batch_size: int = 16, max_tokens: int = 512):
        self.tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)
        self.device = best_device()
        self.model = AutoModelForCausalLM.from_pretrained(
            model, revision=revision, dtype=torch.bfloat16
        )
        self.model.eval().to(self.device)
        self.batch_size, self.max_tokens = batch_size, max_tokens
        self.digits = [self.tokenizer.encode(d)[0] for d in "12345"]
        chat = self.tokenizer.apply_chat_template(
            [{"role": "system", "content": PROMPT}, {"role": "user", "content": "PASSAGE"}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        self.before, self.after = chat.split("PASSAGE")
        self.version = f"{revision[:8]}-{hashlib.sha256(chat.encode()).hexdigest()[:8]}"

    @torch.inference_mode()
    def _batch(self, texts: list[list[int]]) -> torch.Tensor:
        """Probabilities of the five digits, reusing the work done on the prompt."""
        longest = max(map(len, texts))
        ids = torch.zeros((len(texts), longest), dtype=torch.long)
        mask = torch.zeros((len(texts), self.start.shape[1] + longest), dtype=torch.long)
        mask[:, : self.start.shape[1]] = 1
        for i, t in enumerate(texts):
            ids[i, : len(t)] = torch.tensor(t)
            mask[i, self.start.shape[1] : self.start.shape[1] + len(t)] = 1
        layers = [
            (k.expand(len(texts), -1, -1, -1), v.expand(len(texts), -1, -1, -1))
            for k, v in self.cache
        ]
        hidden = self.model.model(
            input_ids=ids.to(self.device),
            attention_mask=mask.to(self.device),
            past_key_values=DynamicCache(layers),
        ).last_hidden_state
        last = torch.tensor([len(t) - 1 for t in texts])
        logits = self.model.lm_head(hidden[torch.arange(len(texts)), last]).float()
        return logits[:, self.digits].softmax(-1).cpu()

    @torch.inference_mode()
    def score(self, sentences: list[str]) -> pd.DataFrame:
        self.start = self.tokenizer(self.before, return_tensors="pt")["input_ids"]
        prompt = self.model.model(input_ids=self.start.to(self.device), use_cache=True)
        self.cache = [(layer.keys, layer.values) for layer in prompt.past_key_values.layers]
        end = self.tokenizer(self.after)["input_ids"]
        long = [i for i, s in enumerate(sentences) if len(s.split()) >= SHORT_WORDS]
        tokens = {
            i: self.tokenizer(sentences[i])["input_ids"][: self.max_tokens] + end for i in long
        }
        order = sorted(long, key=lambda i: len(tokens[i]))
        digits = torch.zeros((len(sentences), 5))
        digits[:, 2] = 1
        for start in range(0, len(order), self.batch_size):
            batch = order[start : start + self.batch_size]
            digits[batch] = self._batch([tokens[i] for i in batch])
        return to_scores(pd.DataFrame(digits.numpy(), columns=[f"p{d}" for d in range(1, 6)]))


def to_scores(digits: pd.DataFrame) -> pd.DataFrame:
    """The shared format, plus the mean rating on the -2 to +2 scale."""
    out = pd.DataFrame(
        {"p_pos": digits.p4 + digits.p5, "p_neg": digits.p1 + digits.p2, "p_neu": digits.p3}
    )
    names = {"p_pos": "positive", "p_neg": "negative", "p_neu": "neutral"}
    out["label"] = out.idxmax(axis=1).map(names)
    out["score"] = out.p_pos - out.p_neg
    out["rating"] = 2 * digits.p5 + digits.p4 - digits.p2 - 2 * digits.p1
    return out
