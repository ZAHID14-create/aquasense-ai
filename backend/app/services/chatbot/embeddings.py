"""Modular embedding interface and pure-NumPy TF-IDF dense vector embedder."""

from abc import ABC, abstractmethod
import math
import re
from collections import Counter
from typing import Dict, List

import numpy as np


TOKEN_RE = re.compile(r"[a-z0-9]+")

EMBED_STOPWORDS = {
    "the", "and", "for", "are", "is", "in", "of", "to", "a", "an", "on", "at", "by", "as", "or",
    "what", "how", "why", "with", "from", "this", "that", "which", "can", "does", "not", "be",
}


def tokenize(text: str) -> List[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in EMBED_STOPWORDS]


class EmbeddingProvider(ABC):
    """Abstract interface so dense embedding backends can be swapped cleanly."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Return embedding model identifier and version."""

    @abstractmethod
    def fit(self, documents: List[str]) -> None:
        """Fit vocabulary/weights on corpus if required."""

    @abstractmethod
    def embed(self, texts: List[str]) -> np.ndarray:
        """Return L2-normalized 2D float32 embedding matrix (N, D)."""


class TfidfDenseEmbedder(EmbeddingProvider):
    """Lightweight, WDAC-safe TF-IDF dense vector embedder with sublinear TF scaling."""

    def __init__(self, version: str = "tfidf-dense-v1.0.0") -> None:
        self._version = version
        self._vocab: Dict[str, int] = {}
        self._idf: np.ndarray = np.array([], dtype=np.float32)

    @property
    def model_version(self) -> str:
        return self._version

    def fit(self, documents: List[str]) -> None:
        df: Counter = Counter()
        tokenized = [tokenize(doc) for doc in documents]
        for toks in tokenized:
            for t in set(toks):
                df[t] += 1

        vocab_terms = sorted(df.keys())
        self._vocab = {t: i for i, t in enumerate(vocab_terms)}
        n_docs = max(1, len(documents))
        self._idf = np.array(
            [math.log((1.0 + n_docs) / (1.0 + df[t])) + 1.0 for t in vocab_terms],
            dtype=np.float32,
        )

    def embed(self, texts: List[str]) -> np.ndarray:
        if not self._vocab:
            return np.zeros((len(texts), 1), dtype=np.float32)
        dim = len(self._vocab)
        mat = np.zeros((len(texts), dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            counts = Counter(tokenize(text))
            for tok, cnt in counts.items():
                col_idx = self._vocab.get(tok)
                if col_idx is not None:
                    tf = 1.0 + math.log(cnt)
                    mat[row_idx, col_idx] = tf * self._idf[col_idx]
            norm = float(np.linalg.norm(mat[row_idx]))
            if norm > 1e-9:
                mat[row_idx] /= norm
        return mat
