import httpx
import pytest

from app.integrations import IopawnClient
from app.retrieval import RetrievalMode, RetrievalPipeline, keyword_rank, reciprocal_rank_fusion
from app.schemas import Product
from app.vector_index import product_hash, product_text


def product(product_id: str, name: str, price: int, stock: int = 1) -> Product:
    return Product(id=product_id, slug=product_id, name=name, description=name, price_cents=price, stock_quantity=stock, category="Rings", url=f"/product/{product_id}")


class Catalogue:
    async def products(self):
        return [product("silver", "Silver ring", 4000), product("gold", "Gold ring", 9000), product("sold", "Silver ring", 2000, 0)]


class Vectors:
    async def search(self, query, *, top_k, min_similarity):
        return [("gold", 0.9), ("silver", 0.8), ("deleted", 0.99)]


class ReverseReranker:
    async def rank(self, query, products):
        return list(reversed(products))


@pytest.mark.asyncio
async def test_hard_constraints_and_hybrid_ranking():
    pipeline = RetrievalPipeline(Catalogue(), vector=Vectors(), reranker=ReverseReranker())
    result = await pipeline.search("ring", mode=RetrievalMode.HYBRID, max_price_cents=5000)
    assert [item.id for item in result.products] == ["silver"]
    reranked = await pipeline.search("ring", mode=RetrievalMode.HYBRID_RERANK)
    assert {item.id for item in reranked.products} == {"silver", "gold"}
    assert "sold" not in [item.id for item in reranked.products]
    with pytest.raises(ValueError):
        await pipeline.search("ring", max_price_cents=100, min_price_cents=200)
    material = await pipeline.search("ring", required_terms=["silver"])
    assert [item.id for item in material.products] == ["silver"]
    category = await pipeline.search("ring", category="Necklaces")
    assert category.products == []


def test_keyword_and_rrf_are_deterministic():
    items = [product("a", "Silver ring", 100), product("b", "Gold necklace", 200)]
    assert keyword_rank("silver rings", items) == ["a"]
    assert reciprocal_rank_fusion([["a", "b"], ["b", "a"]]) == ["a", "b"]
    assert product_hash(items[0]) == product_hash(items[0])
    assert "Silver ring" in product_text(items[0])


@pytest.mark.asyncio
async def test_paginated_catalogue_and_detail():
    seen = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path.endswith("/a"):
            return httpx.Response(200, json={"id": "a", "slug": "a", "name": "Ring", "priceCents": 100, "stockQuantity": 1, "category": {"name": "Rings"}})
        cursor = request.url.params.get("cursor")
        item = {"id": "a" if not cursor else "b", "slug": "a", "name": "Ring", "priceCents": 100, "stockQuantity": 1, "category": {"name": "Rings"}}
        return httpx.Response(200, json={"items": [item], "next_cursor": "a" if not cursor else None})

    client = IopawnClient("http://store.test", httpx.MockTransport(respond))
    assert [item.id for item in await client.products()] == ["a", "b"]
    assert (await client.product("a")).id == "a"
    assert len(seen) == 3


@pytest.mark.asyncio
async def test_transient_catalogue_failure_is_retried():
    attempts = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503 if attempts == 1 else 200, json={"items": [], "next_cursor": None})

    result = await IopawnClient("http://store.test", httpx.MockTransport(respond)).products()
    assert result == []
    assert attempts == 2
