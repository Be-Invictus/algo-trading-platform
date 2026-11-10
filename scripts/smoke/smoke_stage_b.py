"""Phase 0 Stage B smoke test (PLANNING §5): load ProsusAI/finbert on CPU and score
3 fixed sentences. Prints probabilities only. Downloads the model to the Hugging Face cache
on first run.

Run:  python scripts\\smoke\\smoke_stage_b.py
"""
from __future__ import annotations

import time

SENTENCES = [
    "Reliance Industries reports record quarterly profit, beating analyst estimates.",
    "Shares of the bank fell sharply after it disclosed a rise in bad loans.",
    "The company will hold its annual general meeting on Thursday.",
]


def main() -> int:
    import torch
    import transformers
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    print(f"torch           {torch.__version__} (cuda available: {torch.cuda.is_available()})")
    print(f"transformers    {transformers.__version__}")
    torch.manual_seed(0)

    t0 = time.perf_counter()
    name = "ProsusAI/finbert"
    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForSequenceClassification.from_pretrained(name)
    model.eval()
    print(f"model load      {time.perf_counter() - t0:.1f}s; labels={model.config.id2label}")

    t1 = time.perf_counter()
    with torch.no_grad():
        enc = tok(SENTENCES, padding=True, truncation=True, return_tensors="pt")
        probs = torch.softmax(model(**enc).logits, dim=-1)
    print(f"inference       {time.perf_counter() - t1:.2f}s for {len(SENTENCES)} sentences")

    labels = [model.config.id2label[i] for i in range(probs.shape[1])]
    for s, p in zip(SENTENCES, probs.tolist()):
        detail = "  ".join(f"{lab}={v:.4f}" for lab, v in zip(labels, p))
        print(f"- {s}\n    {detail}  -> {labels[max(range(len(p)), key=p.__getitem__)]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
