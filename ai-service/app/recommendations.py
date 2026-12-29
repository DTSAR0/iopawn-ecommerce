from app.integrations import IopawnClient
from app.retrieval import keyword_rank, tokenize
from app.schemas import Product


def recommend(
    products: list[Product],
    *,
    query: str,
    max_price_cents: int | None = None,
    category: str | None = None,
    required_terms: list[str] | None = None,
    reference: Product | None = None,
    top_k: int = 6,
) -> list[Product]:
    """Cold-start content baseline; featured is an editorial tie-break, not popularity data."""
    allowed = [
        product for product in products
        if product.stock_quantity > 0
        and (max_price_cents is None or product.price_cents <= max_price_cents)
        and (not category or product.category.casefold().removesuffix("s") == category.casefold().removesuffix("s"))
        and (not required_terms or all(term.casefold() in f"{product.name} {product.description or ''}".casefold() for term in required_terms))
        and (reference is None or product.id != reference.id)
    ]
    lexical = keyword_rank(query, allowed)
    ranks = {product_id: len(lexical) - rank for rank, product_id in enumerate(lexical)}
    reference_terms = set(tokenize(f"{reference.name} {reference.description or ''}")) if reference else set()

    def score(product: Product) -> tuple[float, str]:
        common = len(reference_terms & set(tokenize(f"{product.name} {product.description or ''}")))
        category = 3 if reference and product.category == reference.category else 0
        editorial = 0.1 if product.featured else 0
        return (-(ranks.get(product.id, 0) + common + category + editorial), product.id)

    return sorted(allowed, key=score)[:top_k]


async def recommendations_for(
    client: IopawnClient,
    *,
    query: str,
    max_price_cents: int | None = None,
    category: str | None = None,
    required_terms: list[str] | None = None,
    reference_product_id: str | None = None,
    top_k: int = 6,
) -> list[Product]:
    reference = await client.product(reference_product_id) if reference_product_id else None
    if reference_product_id and reference is None:
        raise ValueError("Reference product was not found")
    return recommend(await client.products(), query=query, max_price_cents=max_price_cents, category=category, required_terms=required_terms, reference=reference, top_k=top_k)
