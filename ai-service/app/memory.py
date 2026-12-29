import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class SessionContext:
    max_price_cents: int | None = None
    last_product_ids: list[str] = field(default_factory=list)
    history: list[tuple[str, str]] = field(default_factory=list)


class SessionStore:
    """Bounded, process-local anonymous session context with expiry."""

    def __init__(self, ttl_seconds: int = 1800, max_turns: int = 12):
        self.ttl_seconds = ttl_seconds
        self.max_turns = max_turns
        self._sessions: dict[str, tuple[float, SessionContext]] = {}
        self._lock = asyncio.Lock()

    async def get(self, session_id: str) -> SessionContext:
        async with self._lock:
            now = time.monotonic()
            self._sessions = {key: value for key, value in self._sessions.items() if value[0] > now}
            entry = self._sessions.get(session_id)
            return SessionContext(
                max_price_cents=entry[1].max_price_cents,
                last_product_ids=list(entry[1].last_product_ids),
                history=list(entry[1].history),
            ) if entry else SessionContext()

    async def put(self, session_id: str, context: SessionContext) -> None:
        context.history = context.history[-self.max_turns:]
        context.last_product_ids = context.last_product_ids[:10]
        async with self._lock:
            self._sessions[session_id] = (time.monotonic() + self.ttl_seconds, context)

    async def clear(self, session_id: str) -> None:
        async with self._lock:
            self._sessions.pop(session_id, None)
