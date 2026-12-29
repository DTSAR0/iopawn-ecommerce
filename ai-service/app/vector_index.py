import hashlib
from dataclasses import dataclass

from app.embeddings import Embedder
from app.schemas import Product


def product_text(product: Product) -> str:
    return f"{product.name}. Category: {product.category}. {product.description or ''}".strip()


def product_hash(product: Product) -> str:
    content = f"{product.id}\n{product_text(product)}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IndexReport:
    seen: int
    embedded: int
    deleted: int


class PgVectorIndex:
    """Separate, non-authoritative product embedding index."""

    def __init__(self, dsn: str, embedder: Embedder):
        if not dsn:
            raise ValueError("DATABASE_URL is required for semantic retrieval")
        if embedder.dimensions != 384:
            raise ValueError("This index schema requires 384-dimensional embeddings")
        self.dsn = dsn
        self.embedder = embedder

    async def _connect(self):
        import psycopg
        from pgvector.psycopg import register_vector_async

        conn = await psycopg.AsyncConnection.connect(self.dsn)
        await register_vector_async(conn)
        return conn

    async def ensure_schema(self) -> None:
        import psycopg
        from pgvector.psycopg import register_vector_async

        async with await psycopg.AsyncConnection.connect(self.dsn) as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            await register_vector_async(conn)
            await conn.execute(
                """CREATE TABLE IF NOT EXISTS ai_product_embeddings (
                    product_id text PRIMARY KEY,
                    model_name text NOT NULL,
                    content_hash text NOT NULL,
                    source_updated_at timestamptz,
                    content text NOT NULL,
                    category text NOT NULL,
                    embedding vector(384) NOT NULL,
                    indexed_at timestamptz NOT NULL DEFAULT now()
                )"""
            )
            await conn.execute("CREATE INDEX IF NOT EXISTS ai_product_embeddings_model_idx ON ai_product_embeddings (model_name)")
            await conn.execute("CREATE INDEX IF NOT EXISTS ai_product_embeddings_hnsw_idx ON ai_product_embeddings USING hnsw (embedding vector_cosine_ops)")

    async def sync(self, products: list[Product], *, batch_size: int = 32, force: bool = False) -> IndexReport:
        from pgvector import Vector

        if batch_size < 1 or batch_size > 256:
            raise ValueError("batch_size must be between 1 and 256")
        if not products:
            raise ValueError("Refusing to replace the index with an empty catalogue")
        await self.ensure_schema()
        async with await self._connect() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT product_id, model_name, content_hash, source_updated_at FROM ai_product_embeddings")
                existing = {row[0]: (row[1], row[2], row[3]) for row in await cursor.fetchall()}
                changed = [product for product in products if force or existing.get(product.id, (None, None, None))[:2] != (self.embedder.model_name, product_hash(product))]
                for start in range(0, len(changed), batch_size):
                    batch = changed[start:start + batch_size]
                    vectors = await self.embedder.documents([product_text(product) for product in batch])
                    for product, vector in zip(batch, vectors, strict=True):
                        await cursor.execute(
                            """INSERT INTO ai_product_embeddings
                            (product_id, model_name, content_hash, source_updated_at, content, category, embedding)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (product_id) DO UPDATE SET
                            model_name = excluded.model_name,
                            content_hash = excluded.content_hash,
                            source_updated_at = excluded.source_updated_at,
                            content = excluded.content,
                            category = excluded.category,
                            embedding = excluded.embedding,
                            indexed_at = now()""",
                            (product.id, self.embedder.model_name, product_hash(product), product.updated_at, product_text(product), product.category, Vector(vector)),
                        )
                changed_ids = {product.id for product in changed}
                for product in products:
                    if product.id not in changed_ids and existing[product.id][2] != product.updated_at:
                        await cursor.execute("UPDATE ai_product_embeddings SET source_updated_at = %s WHERE product_id = %s", (product.updated_at, product.id))
                await cursor.execute("DELETE FROM ai_product_embeddings WHERE product_id <> ALL(%s)", ([product.id for product in products],))
                deleted = cursor.rowcount
        return IndexReport(seen=len(products), embedded=len(changed), deleted=deleted)

    async def search(self, query: str, *, top_k: int = 20, min_similarity: float = 0.2) -> list[tuple[str, float]]:
        from pgvector import Vector

        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100")
        vector = Vector(await self.embedder.query(query))
        async with await self._connect() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """SELECT product_id, 1 - (embedding <=> %s) AS similarity
                    FROM ai_product_embeddings WHERE model_name = %s
                    ORDER BY embedding <=> %s LIMIT %s""",
                    (vector, self.embedder.model_name, vector, top_k),
                )
                return [(row[0], float(row[1])) for row in await cursor.fetchall() if float(row[1]) >= min_similarity]

    async def status(self) -> dict[str, int]:
        async with await self._connect() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT count(*) FROM ai_product_embeddings WHERE model_name = %s", (self.embedder.model_name,))
                return {"indexed_products": (await cursor.fetchone())[0]}

    async def hashes(self) -> dict[str, str]:
        async with await self._connect() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT product_id, content_hash FROM ai_product_embeddings WHERE model_name = %s", (self.embedder.model_name,))
                return dict(await cursor.fetchall())
