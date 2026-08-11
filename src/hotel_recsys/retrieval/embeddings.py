"""Semantic profile — Layer 2 of the property model.

An encoder model, not a decoder. This is the Unit 1 distinction doing real
work: encoders turn text into a dense representation, decoders generate. Using
a local encoder for retrieval and a hosted decoder for generation is the entire
cost strategy — embedding a few hundred properties through an API would exhaust
a daily free-tier quota in one batch.

Two backends. sentence-transformers is the real one; an IDF-weighted
bag-of-words takes over if the package or the model download is unavailable.
The fallback is worse at synonyms but it is never the reason a demo fails in
front of an audience.
"""

from __future__ import annotations

import re
from functools import lru_cache

import numpy as np

from .. import config


def _normalise(vec: np.ndarray) -> np.ndarray:
    return vec / max(float(np.linalg.norm(vec)), 1e-9)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def _bag_of_words(texts: list[str]):
    """IDF-weighted bag of words. The fallback backend."""
    docs = [_tokenize(t) for t in texts]
    vocab = {w: i for i, w in enumerate(sorted({w for d in docs for w in d}))}

    matrix = np.zeros((len(docs), len(vocab)), dtype=np.float32)
    for row, doc in enumerate(docs):
        for word in doc:
            matrix[row, vocab[word]] += 1.0

    doc_freq = (matrix > 0).sum(axis=0)
    idf = np.log((len(docs) + 1) / (doc_freq + 1)) + 1.0
    matrix *= idf
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)

    def encode(text: str) -> np.ndarray:
        vec = np.zeros(len(vocab), dtype=np.float32)
        for word in _tokenize(text):
            if word in vocab:
                vec[vocab[word]] += 1.0
        return _normalise(vec)

    return matrix, encode


@lru_cache(maxsize=1)
def index():
    """Build or load the embedding index. Returns (matrix, encode_fn, backend)."""
    from ..data.loader import blurbs
    texts = blurbs()

    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(config.EMBEDDING_MODEL)

        cache = config.EMBEDDING_CACHE_PATH
        if cache.exists():
            matrix = np.load(cache)
            if matrix.shape[0] == len(texts):
                return matrix, lambda t: _normalise(model.encode([t])[0]), "sentence-transformers"

        matrix = model.encode(texts, normalize_embeddings=True)
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, matrix)
        return matrix, lambda t: _normalise(model.encode([t])[0]), "sentence-transformers"

    except Exception as exc:                     # noqa: BLE001 — any failure falls back
        print(f"[embeddings] sentence-transformers unavailable "
              f"({type(exc).__name__}); using bag-of-words fallback")
        matrix, encode = _bag_of_words(texts)
        return matrix, encode, "bag-of-words"


def backend_name() -> str:
    return index()[2]
