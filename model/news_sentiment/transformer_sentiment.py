"""Third-party transformer sentiment models for news headlines and article sentences.

Models (Hugging Face, downloaded once into the local HF cache, run on CPU):
  finbert     ProsusAI/finbert      BERT fine-tuned on financial news (Financial PhraseBank).
                                    Labels: positive / negative / neutral. Licence CC BY-NC-SA 4.0.
  cryptobert  ElKulako/cryptobert   RoBERTa (BERTweet) fine-tuned on 3.2M crypto social posts.
                                    Labels: Bullish / Neutral / Bearish.
  ensemble    mean of the two models' scores

Every text gets p_neg, p_neu, p_pos and score = p_pos - p_neg in [-1, 1].
Scores are cached on disk by (model, sha1(text)), so re-runs only score new text.

  python model/news_sentiment/transformer_sentiment.py --demo
  python model/news_sentiment/transformer_sentiment.py --corpus --model finbert
        -> data/articles_tf_scored.csv: every headline in articles_history.csv, scored

Requires: pip install torch --index-url https://download.pytorch.org/whl/cpu; pip install transformers
"""
from __future__ import annotations

import argparse
import hashlib
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

PKG = Path(__file__).resolve().parent
DATA = PKG / "data"
CACHE_DIR = DATA / "tf_cache"  # not in Git
CORPUS_OUT = DATA / "articles_tf_scored.csv"

MODELS = {
    "finbert": "ProsusAI/finbert",
    "cryptobert": "ElKulako/cryptobert",
}
NEG = {"negative", "bearish"}
POS = {"positive", "bullish"}


def _h(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class SentimentModel:
    """Batch scorer with a persistent on-disk cache."""

    def __init__(self, name: str = "finbert", batch_size: int = 64, max_length: int = 128,
                 threads: int | None = None):
        if name not in MODELS:
            raise ValueError(f"unknown model {name}; choose from {list(MODELS)}")
        self.name, self.batch_size, self.max_length = name, batch_size, max_length
        self.threads = threads or max(1, (os.cpu_count() or 4) - 2)
        self._tok = self._model = None
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.cache_path = CACHE_DIR / f"{name}.csv"
        if self.cache_path.exists():
            c = pd.read_csv(self.cache_path, dtype={"h": str})
            self.cache = {r.h: (r.p_neg, r.p_neu, r.p_pos) for r in c.itertuples(index=False)}
        else:
            self.cache = {}

    def _load(self):
        if self._model is not None:
            return
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as e:
            raise SystemExit("transformers/torch missing: pip install torch --index-url "
                             "https://download.pytorch.org/whl/cpu && pip install transformers") from e
        torch.set_num_threads(self.threads)
        self._torch = torch
        self._tok = AutoTokenizer.from_pretrained(MODELS[self.name])
        self._model = AutoModelForSequenceClassification.from_pretrained(MODELS[self.name]).eval()
        labels = {i: l.lower() for i, l in self._model.config.id2label.items()}
        self._ineg = next(i for i, l in labels.items() if l in NEG)
        self._ipos = next(i for i, l in labels.items() if l in POS)
        self._ineu = next(i for i in labels if i not in (self._ineg, self._ipos))

    def _infer(self, texts: list[str]) -> np.ndarray:
        self._load()
        torch = self._torch
        out = []
        # sort by length so batches pad less
        order = np.argsort([len(t) for t in texts])
        for i in range(0, len(texts), self.batch_size):
            batch = [texts[j] for j in order[i:i + self.batch_size]]
            enc = self._tok(batch, padding=True, truncation=True, max_length=self.max_length,
                            return_tensors="pt")
            with torch.inference_mode():
                p = torch.softmax(self._model(**enc).logits, dim=-1).numpy()
            out.append(p[:, [self._ineg, self._ineu, self._ipos]])
        probs = np.vstack(out) if out else np.zeros((0, 3))
        res = np.empty_like(probs)
        res[order] = probs
        return res

    def score(self, texts, progress: bool = False, flush_every: int = 5000) -> pd.DataFrame:
        texts = ["" if (t is None or (isinstance(t, float) and np.isnan(t))) else str(t).strip()
                 for t in texts]
        hashes = [_h(t) for t in texts]
        todo = list({h: t for h, t in zip(hashes, texts) if t and h not in self.cache}.items())
        t0 = time.time()
        for i in range(0, len(todo), flush_every):
            chunk = todo[i:i + flush_every]
            probs = self._infer([t for _, t in chunk])
            new = pd.DataFrame({"h": [h for h, _ in chunk], "p_neg": probs[:, 0],
                                "p_neu": probs[:, 1], "p_pos": probs[:, 2]})
            for r in new.itertuples(index=False):
                self.cache[r.h] = (r.p_neg, r.p_neu, r.p_pos)
            new.to_csv(self.cache_path, mode="a", header=not self.cache_path.exists(), index=False)
            if progress:
                done = i + len(chunk)
                rate = done / max(time.time() - t0, 1e-6)
                print(f"  [{self.name}] {done:,}/{len(todo):,} new texts ({rate:.0f}/s)", flush=True)
        rows = [self.cache.get(h, (np.nan, np.nan, np.nan)) if t else (np.nan, np.nan, np.nan)
                for h, t in zip(hashes, texts)]
        df = pd.DataFrame(rows, columns=["p_neg", "p_neu", "p_pos"])
        df["score"] = df["p_pos"] - df["p_neg"]
        df["label"] = np.select([df["score"] > 0.2, df["score"] < -0.2], ["positive", "negative"],
                                "neutral")
        df.loc[df["p_pos"].isna(), "label"] = np.nan
        return df


def score_texts(texts, model: str = "finbert", **kw) -> pd.DataFrame:
    """Score with one model or the two-model ensemble."""
    if model != "ensemble":
        return SentimentModel(model, **kw).score(texts, progress=kw.get("progress", False))
    a = SentimentModel("finbert").score(texts)
    b = SentimentModel("cryptobert").score(texts)
    df = (a[["p_neg", "p_neu", "p_pos"]] + b[["p_neg", "p_neu", "p_pos"]]) / 2
    df["score"] = df["p_pos"] - df["p_neg"]
    df["score_finbert"], df["score_cryptobert"] = a["score"], b["score"]
    df["label"] = np.select([df["score"] > 0.2, df["score"] < -0.2], ["positive", "negative"], "neutral")
    return df


def score_corpus(model: str) -> pd.DataFrame:
    """Score every headline (+ summary when present) of the historical corpus."""
    arts = pd.read_csv(DATA / "articles_history.csv")
    text = (arts["title"].fillna("") + ". " + arts["summary"].fillna("").str.slice(0, 300)).str.strip(". ")
    names = ["finbert", "cryptobert"] if model == "ensemble" else [model]
    out = arts[["url", "source", "month", "title_source"]].copy()
    for n in names:
        print(f"scoring {len(arts):,} headlines with {n} ({MODELS[n]})")
        s = SentimentModel(n).score(text.tolist(), progress=True)
        out[f"tf_{n}"] = s["score"].values
    out["tf_score"] = out[[f"tf_{n}" for n in names]].mean(axis=1)
    out.to_csv(CORPUS_OUT, index=False)
    print(f"saved {CORPUS_OUT.name} ({len(out):,})")
    return out


DEMO = [
    "Uniswap volume hits record high as DeFi activity surges",
    "Hackers drain $80 million from lending protocol in flash loan exploit",
    "SEC sues crypto exchange over unregistered securities",
    "Ethereum developers schedule next network upgrade for March",
    "10% gains levy proposed on crypto profits",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="finbert", choices=[*MODELS, "ensemble"])
    ap.add_argument("--corpus", action="store_true", help="score data/articles_history.csv")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()
    if args.corpus:
        score_corpus(args.model)
    else:
        df = score_texts(DEMO, "ensemble")
        df.insert(0, "text", DEMO)
        pd.set_option("display.width", 200)
        print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
