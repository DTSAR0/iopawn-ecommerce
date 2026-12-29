"""Generate development-only, catalogue-grounded prompts with weak automatic labels."""

import asyncio
import json
from decimal import Decimal
from pathlib import Path

from app.config import Settings
from app.integrations import IopawnClient


async def generate(output: Path) -> int:
    products = await IopawnClient(Settings().iopawn_api_url).products()
    cases = []
    for product in products:
        templates = [
            f"Find {product.name}",
            f"Show me {product.name}",
            f"Is {product.name} available?",
            f"Find {product.name} under ${Decimal(product.price_cents + 100) / 100:.2f}",
            f"Search for {product.name} in {product.category}",
            f"Recommend something like {product.name}",
            f"What is the price of {product.name}?",
            f"Show {product.category} similar to {product.name}",
        ]
        for index, query in enumerate(templates, 1):
            cases.append({
                "case_id": f"generated-{product.id}-{index}",
                "query": query,
                "expected_intent": "inventory_check" if index == 3 else "product_recommendation" if index == 6 else "product_search",
                "relevant_product_ids": [product.id],
                "review_status": "automatically_generated",
                "split": "development",
                "catalogue_updated_at": product.updated_at.isoformat() if product.updated_at else None,
            })
    output.write_text(json.dumps(cases, indent=2, ensure_ascii=False))
    return len(cases)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(f"Generated {asyncio.run(generate(args.output))} development cases")
