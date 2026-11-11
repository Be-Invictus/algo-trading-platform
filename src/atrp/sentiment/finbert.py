"""FinBERT headline scorer (ProsusAI/finbert, CPU, PyTorch). Outputs raw class probabilities only.

How the three probabilities become one sentiment number for the hybrid rule (e.g. P(positive) - P(negative)) is a
methodology decision that is NOT made here; it is recorded as pending and decided before the preregistration (S6).
Scores are deterministic for a fixed model revision: the model runs in eval mode under ``torch.no_grad`` and the
resolved revision (commit hash) is reported with every result so runs can be reproduced and compared.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

MODEL_NAME = "ProsusAI/finbert"
LABELS = ("positive", "negative", "neutral")


@dataclass(frozen=True)
class ScorerInfo:
    model_name: str
    revision: str | None
    torch_version: str
    transformers_version: str


class FinBertScorer:
    """Batch scorer. ``local_files_only=True`` (default) never touches the network: the model must already be in the
    Hugging Face cache (Phase 0 Stage B downloaded it)."""

    def __init__(self, model_name: str = MODEL_NAME, *, batch_size: int = 32, max_length: int = 64,
                 local_files_only: bool = True):
        import torch
        import transformers
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=local_files_only)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name, local_files_only=local_files_only)
        self.model.eval()
        id2label = {i: str(l).lower() for i, l in self.model.config.id2label.items()}
        if sorted(id2label.values()) != sorted(LABELS):
            raise ValueError(f"unexpected labels {id2label}")
        self._order = [id2label[i] for i in range(len(id2label))]
        self.batch_size, self.max_length = batch_size, max_length
        self.info = ScorerInfo(model_name, getattr(self.model.config, "_commit_hash", None),
                               torch.__version__, transformers.__version__)

    def score(self, texts: Sequence[str]) -> pd.DataFrame:
        """One row per text: p_positive, p_negative, p_neutral (sum to 1) and the argmax label.

        Raises:
            ValueError: a text is empty or not a string (missing headlines are never scored as neutral).
        """
        texts = list(texts)
        bad = [i for i, t in enumerate(texts) if not isinstance(t, str) or not t.strip()]
        if bad:
            raise ValueError(f"empty or non-string texts at positions {bad[:10]}")
        rows = []
        torch = self._torch
        with torch.no_grad():
            for i in range(0, len(texts), self.batch_size):
                enc = self.tokenizer(texts[i:i + self.batch_size], padding=True, truncation=True,
                                     max_length=self.max_length, return_tensors="pt")
                probs = torch.softmax(self.model(**enc).logits, dim=-1).tolist()
                for p in probs:
                    d = dict(zip(self._order, p))
                    rows.append({"p_positive": d["positive"], "p_negative": d["negative"], "p_neutral": d["neutral"],
                                 "label": max(LABELS, key=d.__getitem__)})
        return pd.DataFrame(rows, columns=["p_positive", "p_negative", "p_neutral", "label"])
