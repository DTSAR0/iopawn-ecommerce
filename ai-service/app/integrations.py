import asyncio
import logging
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from app.schemas import Product

logger = logging.getLogger(__name__)


class CatalogueUnavailable(Exception):
    pass


class IopawnClient:
    """Read-only, bounded client for the store's authoritative catalogue API."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    @staticmethod
    def _normalize(item: dict) -> Product:
        return Product(
            id=item["id"],
            name=item["name"],
            slug=item["slug"],
            description=item.get("description"),
            price_cents=item["priceCents"],
            stock_quantity=item["stockQuantity"],
            category=item["category"]["name"],
            updated_at=item.get("updatedAt"),
            featured=item.get("featured", False),
            url=f"/product/{quote(item['id'], safe='')}",
        )

    async def _get(self, client: httpx.AsyncClient, path: str, params: dict | None = None) -> httpx.Response:
        for attempt in range(3):
            try:
                response = await client.get(path, params=params)
                if response.status_code not in (502, 503, 504):
                    response.raise_for_status()
                    return response
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                if attempt == 2:
                    logger.warning("catalogue_request_failed", extra={"path": path, "attempt": attempt + 1})
                    raise CatalogueUnavailable("Product catalogue is unavailable") from exc
            except httpx.HTTPStatusError as exc:
                logger.warning("catalogue_http_error", extra={"path": path, "status": exc.response.status_code})
                raise CatalogueUnavailable("Product catalogue is unavailable") from exc
            if attempt < 2:
                await asyncio.sleep(0.1 * (attempt + 1))
        raise CatalogueUnavailable("Product catalogue is unavailable")

    async def products(self, *, max_items: int = 10000) -> list[Product]:
        if max_items < 1:
            raise ValueError("max_items must be positive")
        products: list[Product] = []
        cursor: str | None = None
        try:
            async with httpx.AsyncClient(base_url=self.base_url, transport=self.transport, timeout=5) as client:
                while True:
                    params = {"limit": min(100, max_items - len(products))}
                    if cursor:
                        params["cursor"] = cursor
                    response = await self._get(client, "/api/ai/products", params)
                    data = response.json()
                    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                        raise ValueError("Invalid catalogue page")
                    products.extend(self._normalize(item) for item in data["items"])
                    next_cursor = data.get("next_cursor")
                    if len(products) >= max_items and next_cursor:
                        raise ValueError("Catalogue exceeds configured item limit")
                    if not next_cursor:
                        return products
                    if not isinstance(next_cursor, str) or next_cursor == cursor:
                        raise ValueError("Invalid catalogue cursor")
                    cursor = next_cursor
        except (ValueError, KeyError, TypeError, ValidationError) as exc:
            logger.warning("catalogue_payload_invalid")
            raise CatalogueUnavailable("Product catalogue is unavailable") from exc

    async def product(self, product_id: str) -> Product | None:
        if not product_id or len(product_id) > 100:
            raise ValueError("Invalid product ID")
        try:
            async with httpx.AsyncClient(base_url=self.base_url, transport=self.transport, timeout=5) as client:
                for attempt in range(3):
                    try:
                        response = await client.get(f"/api/ai/products/{quote(product_id, safe='')}")
                    except (httpx.TimeoutException, httpx.NetworkError):
                        if attempt == 2:
                            raise
                        await asyncio.sleep(0.1 * (attempt + 1))
                        continue
                    if response.status_code in (502, 503, 504) and attempt < 2:
                        await asyncio.sleep(0.1 * (attempt + 1))
                        continue
                    break
                if response.status_code == 404:
                    return None
                response.raise_for_status()
                return self._normalize(response.json())
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError) as exc:
            raise CatalogueUnavailable("Product catalogue is unavailable") from exc
