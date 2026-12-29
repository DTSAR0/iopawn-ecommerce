"""Run from ai-service: python -m scripts.index_products {sync,rebuild,validate}."""

import argparse
import asyncio
import json
import logging

from app.config import Settings
from app.embeddings import SentenceTransformerEmbedder
from app.integrations import IopawnClient
from app.vector_index import PgVectorIndex, product_hash


async def run(command: str) -> None:
    settings = Settings()
    client = IopawnClient(settings.iopawn_api_url)
    embedder = SentenceTransformerEmbedder(settings.embedding_model, settings.embedding_dimensions)
    index = PgVectorIndex(settings.database_url, embedder)
    products = await client.products()
    if command == "validate":
        await index.ensure_schema()
        actual = await index.hashes()
        expected = {product.id: product_hash(product) for product in products}
        report = {
            "catalogue_count": len(expected),
            "indexed_count": len(actual),
            "missing_or_stale": sorted(product_id for product_id, value in expected.items() if actual.get(product_id) != value),
            "deleted_in_catalogue": sorted(actual.keys() - expected.keys()),
        }
    else:
        result = await index.sync(products, force=command == "rebuild")
        report = {"seen": result.seen, "embedded": result.embedded, "deleted": result.deleted}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sync", "rebuild", "validate"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    asyncio.run(run(args.command))
