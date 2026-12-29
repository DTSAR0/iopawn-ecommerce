import asyncio
from typing import Protocol


class Embedder(Protocol):
    model_name: str
    dimensions: int

    async def documents(self, texts: list[str]) -> list[list[float]]: ...

    async def query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Multilingual E5 encoder. Installed only with the semantic extra."""

    def __init__(self, model_name: str, dimensions: int):
        self.model_name = model_name
        self.dimensions = dimensions
        self._model = None

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vectors = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        result = vectors.tolist()
        if any(len(vector) != self.dimensions for vector in result):
            raise ValueError("Embedding dimension does not match configuration")
        return result

    async def documents(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self._encode, [f"passage: {text}" for text in texts])

    async def query(self, text: str) -> list[float]:
        return (await asyncio.to_thread(self._encode, [f"query: {text}"]))[0]
