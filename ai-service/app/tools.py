import re
from app.integrations import IopawnClient
from app.schemas import Product


async def get_product_details(client: IopawnClient, product_id: str) -> Product | None:
    """Read the current product record from the storefront catalogue."""
    if not product_id:
        raise ValueError("product_id is required")
    return await client.product(product_id)


async def check_product_availability(client: IopawnClient, product_id: str) -> int | None:
    """Return current stock quantity, or None if the product does not exist."""
    product = await get_product_details(client, product_id)
    return product.stock_quantity if product else None


async def compare_products(client: IopawnClient, product_ids: list[str]) -> list[Product]:
    """Return current records in requested order; the response composer is future work."""
    if not 2 <= len(product_ids) <= 4 or len(set(product_ids)) != len(product_ids):
        raise ValueError("Provide 2 to 4 distinct product IDs")
    products = {product.id: product for product in await client.products()}
    return [products[product_id] for product_id in product_ids if product_id in products]


async def get_cart() -> None:
    raise PermissionError("Cart access requires authenticated user context")


async def add_to_cart(product_id: str, quantity: int) -> None:
    raise PermissionError("Cart changes require authentication and explicit confirmation")


async def remove_from_cart(product_id: str) -> None:
    raise PermissionError("Cart changes require authentication and explicit confirmation")


async def search_products(
    client: IopawnClient,
    query: str,
    min_price_cents: int | None = None,
    max_price_cents: int | None = None,
    category: str | None = None,
) -> list[Product]:
    if min_price_cents is not None and min_price_cents < 0:
        raise ValueError("min_price_cents must be nonnegative")
    if max_price_cents is not None and max_price_cents < 0:
        raise ValueError("max_price_cents must be nonnegative")
    if min_price_cents is not None and max_price_cents is not None and min_price_cents > max_price_cents:
        raise ValueError("Minimum price exceeds maximum price")
    terms = re.findall(r"[a-z0-9]+", query.lower())
    stop = {"find", "show", "me", "a", "an", "the", "for", "under", "below", "within", "my", "budget", "products", "product", "something", "recommend", "gift", "please", "usd"}
    terms = [term.removesuffix("s") for term in terms if term not in stop and not term.isdigit()]
    products = await client.products()
    matches = []
    for product in products:
        if min_price_cents is not None and product.price_cents < min_price_cents:
            continue
        if max_price_cents is not None and product.price_cents > max_price_cents:
            continue
        if category and category.lower() != product.category.lower():
            continue
        haystack = f"{product.name} {product.description or ''} {product.category}".lower()
        if terms and not all(term in haystack for term in terms):
            continue
        matches.append(product)
    return matches[:6]
