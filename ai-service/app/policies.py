import re
from html.parser import HTMLParser

import httpx

from app.schemas import Source


class PolicyUnavailable(Exception):
    pass


class _MainTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_main = False
        self.capture: str | None = None
        self.parts: list[str] = []
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "main":
            self.in_main = True
        if self.in_main and tag in {"p", "li"}:
            self.capture = tag
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.capture:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == self.capture:
            paragraph = " ".join(" ".join(self.parts).split())
            if len(paragraph) >= 25:
                self.paragraphs.append(paragraph)
            self.capture = None
        if tag == "main":
            self.in_main = False


class PolicyRetriever:
    """Reads the published returns page, not a copied policy fixture."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    async def returns(self, query: str) -> list[Source]:
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=5) as client:
                response = await client.get(f"{self.base_url}/returns")
                response.raise_for_status()
            parser = _MainTextParser()
            parser.feed(response.text)
        except (httpx.HTTPError, ValueError) as exc:
            raise PolicyUnavailable("Return information is unavailable") from exc
        terms = set(re.findall(r"\w+", query.casefold())) - {"what", "when", "how", "can", "i", "my", "return", "returns", "policy", "the", "a", "is"}
        ranked = sorted(parser.paragraphs, key=lambda text: sum(term in text.casefold() for term in terms), reverse=True)
        if not ranked:
            return []
        return [Source(title="Returns policy", url="/returns", excerpt=text[:500]) for text in ranked[:2]]
