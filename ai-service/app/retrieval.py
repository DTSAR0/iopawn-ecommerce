import asyncio
import math
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.integrations import IopawnClient
from app.schemas import Product
from app.vector_index import product_text


class RetrievalMode(StrEnum):
    KEYWORD = "keyword"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"


class VectorSearch(Protocol):
    async def search(self, query: str, *, top_k: int, min_similarity: float) -> list[tuple[str, float]]: ...


class Reranker(Protocol):
    async def rank(self, query: str, products: list[Product]) -> list[Product]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"):
        self.model_name = model_name
        self._model = None

    def _score(self, query: str, products: list[Product]) -> list[float]:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        scores = self._model.predict([(query, product_text(product)) for product in products])
        return [float(score) for score in scores]

    async def rank(self, query: str, products: list[Product]) -> list[Product]:
        if not products:
            return []
        scores = await asyncio.to_thread(self._score, query, products)
        return [product for _, product in sorted(zip(scores, products, strict=True), key=lambda pair: pair[0], reverse=True)]


def tokenize(text: str) -> list[str]:
    translations = {
        "pierścionek": "ring", "pierścionki": "ring", "naszyjnik": "necklace", "kolczyki": "earring", "bransoletka": "bracelet", "srebrny": "silver", "srebrne": "silver", "złoty": "gold", "złote": "gold",
        "каблучка": "ring", "кільце": "ring", "намисто": "necklace", "сережки": "earring", "браслет": "bracelet", "срібний": "silver", "срібні": "silver", "золотий": "gold", "золоті": "gold",
    }
    return [translations.get(token, token) for token in re.findall(r"\w+", text.casefold())]


def keyword_rank(query: str, products: list[Product]) -> list[str]:
    """BM25 baseline over the current catalogue snapshot."""
    stop = {"find", "show", "me", "a", "the", "for", "under", "below", "something", "recommend", "gift", "usd"}
    terms = [term.removesuffix("s") for term in tokenize(query) if term not in stop and not term.isdigit()]
    if not terms:
        return [product.id for product in products]
    docs = [Counter(tokenize(product_text(product))) for product in products]
    lengths = [sum(doc.values()) for doc in docs]
    average_length = sum(lengths) / max(len(lengths), 1)
    ranked = []
    for product, doc, length in zip(products, docs, lengths, strict=True):
        score = 0.0
        for term in terms:
            frequency = doc[term] + doc[term + "s"]
            if not frequency:
                continue
            matching_docs = sum(bool(item[term] or item[term + "s"]) for item in docs)
            idf = math.log(1 + (len(products) - matching_docs + 0.5) / (matching_docs + 0.5))
            score += idf * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / max(average_length, 1)))
        if score > 0:
            ranked.append((score, product.id))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]))
    return [product_id for _, product_id in ranked]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, product_id in enumerate(ranking, start=1):
            scores[product_id] = scores.get(product_id, 0.0) + 1 / (k + position)
    return sorted(scores, key=lambda product_id: (-scores[product_id], product_id))


@dataclass(frozen=True)
class RetrievalResult:
    products: list[Product]
    mode: RetrievalMode


class RetrievalPipeline:
    def __init__(self, client: IopawnClient, *, vector: VectorSearch | None = None, reranker: Reranker | None = None, min_similarity: float = 0.2):
        self.client = client
        self.vector = vector
        self.reranker = reranker
        self.min_similarity = min_similarity

    async def search(
        self,
        query: str,
        *,
        mode: RetrievalMode = RetrievalMode.KEYWORD,
        top_k: int = 6,
        min_price_cents: int | None = None,
        max_price_cents: int | None = None,
        category: str | None = None,
        required_terms: list[str] | None = None,
        available_only: bool = True,
    ) -> RetrievalResult:
        if not 1 <= top_k <= 50:
            raise ValueError("top_k must be between 1 and 50")
        if max_price_cents is not None and max_price_cents < 0:
            raise ValueError("max_price_cents must be nonnegative")
        if min_price_cents is not None and min_price_cents < 0:
            raise ValueError("min_price_cents must be nonnegative")
        if min_price_cents is not None and max_price_cents is not None and min_price_cents > max_price_cents:
            raise ValueError("Minimum price exceeds maximum price")
        current = await self.client.products()
        allowed = {
            product.id: product for product in current
            if (max_price_cents is None or product.price_cents <= max_price_cents)
            and (min_price_cents is None or product.price_cents >= min_price_cents)
            and (not category or product.category.casefold().removesuffix("s") == category.casefold().removesuffix("s"))
            and (not required_terms or all(term.casefold() in product_text(product).casefold() for term in required_terms))
            and (not available_only or product.stock_quantity > 0)
        }
        lexical = keyword_rank(query, list(allowed.values())) if mode != RetrievalMode.SEMANTIC else []
        semantic: list[str] = []
        if mode != RetrievalMode.KEYWORD:
            if self.vector is None:
                raise ValueError("Semantic index is not configured")
            results = await self.vector.search(query, top_k=min(top_k * 4, 100), min_similarity=self.min_similarity)
            semantic = [product_id for product_id, _ in results if product_id in allowed]
        if mode == RetrievalMode.KEYWORD:
            ids = lexical
        elif mode == RetrievalMode.SEMANTIC:
            ids = semantic
        else:
            ids = reciprocal_rank_fusion([lexical, semantic])
        selected = [allowed[product_id] for product_id in ids[: min(top_k * 4, 50)]]
        if mode == RetrievalMode.HYBRID_RERANK:
            if self.reranker is None:
                raise ValueError("Reranker is not configured")
            selected = await self.reranker.rank(query, selected)
        return RetrievalResult(selected[:top_k], mode)
