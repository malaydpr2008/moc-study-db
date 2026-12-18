"""Pluggable 384-dim multilingual embedding providers with Redis query-embedding cache."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from abc import ABC, abstractmethod
from functools import lru_cache

from django.conf import settings
from django.core.cache import caches

EMBEDDING_DIM = 384
QUERY_EMBEDDING_TTL_SECONDS = 86400  # 24 hours

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def normalize_query_text(text: str) -> str:
    """Normalize query text for deterministic cache keys and embeddings."""
    normalized = unicodedata.normalize("NFKC", text or "").strip().lower()
    return re.sub(r"\s+", " ", normalized)


class EmbeddingProvider(ABC):
    """Abstract 384-dim multilingual embedding provider."""

    name: str = "base"
    dimensions: int = EMBEDDING_DIM

    @abstractmethod
    def embed_document(self, text: str) -> list[float]:
        """Compute a 384-dim L2-normalized embedding for a document/passage."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Compute a 384-dim L2-normalized embedding for a search query."""


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """Zero-download, deterministic 384-dim L2-normalized feature-hashing provider.

    Uses Unicode word unigrams + character 3-grams (supporting English, Devanagari,
    and Romanized Hinglish) so cosine similarity reflects lexical & subword overlap
    in <0.5ms with zero external model downloads.
    """

    name = "deterministic"
    dimensions = EMBEDDING_DIM

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        norm_text = normalize_query_text(text)
        if not norm_text:
            return vec

        tokens = _TOKEN_RE.findall(norm_text)
        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 3:
                padded = f"<{tok}>"
                for i in range(len(padded) - 2):
                    features.append((f"g:{padded[i : i + 3]}", 0.7))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            inv = 1.0 / norm
            vec = [round(v * inv, 6) for v in vec]
        return vec

    def embed_document(self, text: str) -> list[float]:
        return self._embed(text)

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FastEmbedProvider(EmbeddingProvider):
    """CPU-native ONNX multilingual-e5-small provider (384-dim, zero PyTorch)."""

    name = "onnx"
    dimensions = EMBEDDING_DIM

    def __init__(self, model_name: str = "intfloat/multilingual-e5-small") -> None:
        self.model_name = model_name
        self._model = None

    def _get_model(self):
        if self._model is None:
            from fastembed import TextEmbedding  # type: ignore[import-not-found]

            self._model = TextEmbedding(model_name=self.model_name)
        return self._model

    def _encode_one(self, prefixed_text: str) -> list[float]:
        model = self._get_model()
        vec = next(iter(model.embed([prefixed_text])))
        raw = [float(x) for x in vec]
        norm = math.sqrt(sum(v * v for v in raw))
        if norm > 0.0:
            inv = 1.0 / norm
            raw = [v * inv for v in raw]
        return raw

    def embed_document(self, text: str) -> list[float]:
        return self._encode_one(f"passage: {normalize_query_text(text)}")

    def embed_query(self, text: str) -> list[float]:
        return self._encode_one(f"query: {normalize_query_text(text)}")


@lru_cache(maxsize=4)
def _build_provider(provider_name: str, model_name: str) -> EmbeddingProvider:
    if provider_name == "onnx":
        try:
            import fastembed  # noqa: F401

            return FastEmbedProvider(model_name=model_name)
        except ImportError:
            # Graceful fallback when optional [embeddings] extra is not installed
            return DeterministicEmbeddingProvider()
    return DeterministicEmbeddingProvider()


def get_embedding_provider() -> EmbeddingProvider:
    """Return the configured EmbeddingProvider instance."""
    provider_name = getattr(settings, "EMBEDDING_PROVIDER", "deterministic").strip().lower()
    model_name = getattr(settings, "EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-small")
    return _build_provider(provider_name, model_name)


def get_cached_query_embedding(query: str) -> tuple[list[float], bool]:
    """Compute or retrieve a 384-dim query embedding from Redis (TTL 24h).

    Returns ``(vector, cache_hit)``.
    """
    provider = get_embedding_provider()
    normalized = normalize_query_text(query)
    if not normalized:
        return [0.0] * provider.dimensions, False

    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    cache_key = f"qemb:v1:{provider.name}:{digest}"

    try:
        cache = caches["default"]
        cached = cache.get(cache_key)
        if isinstance(cached, list) and len(cached) == provider.dimensions:
            return cached, True
    except Exception:
        cache = None

    vector = provider.embed_query(normalized)
    if cache is not None:
        try:
            cache.set(cache_key, vector, timeout=QUERY_EMBEDDING_TTL_SECONDS)
        except Exception:
            pass
    return vector, False
