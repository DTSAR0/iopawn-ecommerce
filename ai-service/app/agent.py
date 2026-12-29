import re
import time
from decimal import Decimal
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from app.integrations import IopawnClient
from app.llm import LLMProvider
from app.memory import SessionContext
from app.policies import PolicyRetriever
from app.recommendations import recommendations_for
from app.retrieval import RetrievalMode, RetrievalPipeline
from app.schemas import ChatRequest, ChatResponse, Intent, Product, Source


class AgentState(TypedDict, total=False):
    request: ChatRequest
    context: SessionContext
    intent: Intent
    query: str
    max_price_cents: int | None
    category: str | None
    material: str | None
    unsupported_currency: bool
    products: list[Product]
    sources: list[Source]
    answer: str
    tool_name: str
    planner_ms: int
    retrieval_ms: int
    response_ms: int


def identify_intent(message: str) -> Intent:
    text = message.casefold()
    if any(term in text for term in ("add to cart", "remove from cart", "my cart", "koszyk", "кошик")):
        return Intent.CART
    if any(term in text for term in ("compare", "porówn", "порівня")):
        return Intent.COMPARE
    if any(term in text for term in ("return", "refund", "exchange", "zwrot", "повернен", "delivery", "shipping", "dostaw", "достав")):
        return Intent.POLICY
    if any(term in text for term in ("stock", "available", "inventory", "dostęp", "наявн")):
        return Intent.INVENTORY
    if any(term in text for term in ("recommend", "suggest", "gift", "similar", "poleć", "prezent", "podobn", "рекоменд", "подар", "схож")):
        return Intent.RECOMMEND
    if any(term in text for term in ("find", "search", "show", "under", "budget", "ring", "necklace", "earring", "bracelet", "znajd", "szuk", "pierścion", "знайд", "кільц")):
        return Intent.SEARCH
    return Intent.GENERAL


class ShoppingAgent:
    def __init__(
        self,
        client: IopawnClient,
        provider: LLMProvider,
        pipeline: RetrievalPipeline | None = None,
        mode: RetrievalMode = RetrievalMode.KEYWORD,
        policies: PolicyRetriever | None = None,
    ):
        self.client = client
        self.provider = provider
        self.pipeline = pipeline or RetrievalPipeline(client)
        self.mode = mode
        self.policies = policies or PolicyRetriever(client.base_url)
        graph = StateGraph(AgentState)
        graph.add_node("classify", self.classify)
        graph.add_node("retrieve", self.retrieve)
        graph.add_node("compare", self.compare)
        graph.add_node("inventory", self.inventory)
        graph.add_node("policy", self.policy)
        graph.add_node("respond", self.respond)
        graph.add_edge(START, "classify")
        graph.add_conditional_edges("classify", self.route)
        for node in ("retrieve", "compare", "inventory", "policy"):
            graph.add_edge(node, "respond")
        graph.add_edge("respond", END)
        self.graph = graph.compile()

    @staticmethod
    def route(state: AgentState) -> str:
        return {
            Intent.SEARCH: "retrieve",
            Intent.RECOMMEND: "retrieve",
            Intent.COMPARE: "compare",
            Intent.INVENTORY: "inventory",
            Intent.POLICY: "policy",
        }.get(state["intent"], "respond")

    async def classify(self, state: AgentState) -> AgentState:
        message = state["request"].message
        started = time.perf_counter()
        plan = await self.provider.plan(message, state["context"].history)
        deterministic_intent = identify_intent(message)
        intent = Intent.CART if deterministic_intent == Intent.CART else plan.intent if plan else deterministic_intent
        budget = re.search(r"(?:under|below|within|up to|do|poniżej|до|менше)\s*\$?\s*(\d+(?:\.\d{1,2})?)", message.casefold())
        currency_error = bool(re.search(r"\b(?:pln|eur|gbp)\b|[€£]", message.casefold()))
        amount = int(Decimal(budget.group(1)) * 100) if budget and not currency_error else state["context"].max_price_cents
        lowered = message.casefold()
        categories = {"earring": "Earrings", "kolczy": "Earrings", "сереж": "Earrings", "ring": "Rings", "pierścion": "Rings", "кільц": "Rings", "каблуч": "Rings", "necklace": "Necklaces", "naszyjn": "Necklaces", "намист": "Necklaces", "bracelet": "Bracelets", "bransolet": "Bracelets", "браслет": "Bracelets"}
        category = next((name for term, name in categories.items() if term in lowered), None)
        materials = {"silver": "silver", "srebr": "silver", "сріб": "silver", "gold": "gold", "złot": "gold", "золот": "gold", "platinum": "platinum", "platyn": "platinum", "платин": "platinum"}
        material = next((name for term, name in materials.items() if term in lowered), None)
        return {"intent": intent, "query": plan.query if plan else message, "max_price_cents": amount, "category": category, "material": material, "unsupported_currency": currency_error, "planner_ms": round((time.perf_counter() - started) * 1000)}

    async def retrieve(self, state: AgentState) -> AgentState:
        if state["unsupported_currency"]:
            return {"products": []}
        started = time.perf_counter()
        if state["intent"] == Intent.RECOMMEND:
            reference_id = state["context"].last_product_ids[0] if "similar" in state["query"].casefold() and state["context"].last_product_ids else None
            products = await recommendations_for(self.client, query=state["query"], max_price_cents=state.get("max_price_cents"), category=state.get("category"), required_terms=[state["material"]] if state.get("material") else None, reference_product_id=reference_id)
            return {"products": products, "tool_name": "recommend_products", "retrieval_ms": round((time.perf_counter() - started) * 1000)}
        result = await self.pipeline.search(state["query"], mode=self.mode, max_price_cents=state.get("max_price_cents"), category=state.get("category"), required_terms=[state["material"]] if state.get("material") else None)
        return {"products": result.products, "tool_name": "search_products", "retrieval_ms": round((time.perf_counter() - started) * 1000)}

    async def compare(self, state: AgentState) -> AgentState:
        if state["unsupported_currency"]:
            return {"products": []}
        context_ids = state["context"].last_product_ids
        ids = context_ids[:2] if re.search(r"\b(first two|first 2|pierwsze dwa|перші два)\b", state["query"].casefold()) else []
        if not ids:
            current = await self.client.products()
            ids = [product.id for product in current if product.name.casefold() in state["query"].casefold()][:4]
        products = [await self.client.product(product_id) for product_id in ids]
        return {"products": [product for product in products if product], "tool_name": "compare_products"}

    async def inventory(self, state: AgentState) -> AgentState:
        query = state["query"].casefold()
        ids = state["context"].last_product_ids
        if ids and any(term in query for term in ("first", "this", "that", "pierwsz", "цей")):
            product = await self.client.product(ids[0])
            return {"products": [product] if product else [], "tool_name": "check_product_availability"}
        cleaned = re.sub(r"\b(stock|available|inventory|is|it|in|check)\b", "", query)
        result = await self.pipeline.search(cleaned, mode=self.mode, top_k=1, available_only=False)
        return {"products": result.products, "tool_name": "check_product_availability"}

    async def policy(self, state: AgentState) -> AgentState:
        query = state["query"].casefold()
        if any(term in query for term in ("return", "refund", "exchange", "zwrot", "повернен")):
            return {"sources": await self.policies.returns(state["query"]), "tool_name": "get_return_policy"}
        return {"sources": [], "tool_name": "get_delivery_information"}

    async def respond(self, state: AgentState) -> AgentState:
        started = time.perf_counter()
        intent = state["intent"]
        products = state.get("products", [])
        language = state["request"].language
        if state.get("unsupported_currency"):
            answer = {"en": "The catalogue is priced in USD. Please enter a budget in USD; I cannot convert currencies yet.", "pl": "Ceny w katalogu są w USD. Podaj budżet w USD; nie przeliczam jeszcze walut.", "uk": "Ціни в каталозі в USD. Вкажіть бюджет у USD; конвертація валют поки недоступна."}[language]
        elif intent == Intent.COMPARE:
            if len(products) < 2:
                answer = {"en": "Comparison requires two identifiable products. Search first, then ask to compare the first two.", "pl": "Do porównania potrzebne są dwa produkty. Najpierw wyszukaj produkty, a potem poproś o porównanie dwóch pierwszych.", "uk": "Для порівняння потрібні два товари. Спочатку знайдіть товари, а потім попросіть порівняти перші два."}[language]
            else:
                prefix = {"en": "Current comparison", "pl": "Aktualne porównanie", "uk": "Поточне порівняння"}[language]
                stock = {"en": "in stock", "pl": "w magazynie", "uk": "у наявності"}[language]
                answer = prefix + ": " + "; ".join(f"{product.name}: ${Decimal(product.price_cents) / 100:.2f}, {max(product.stock_quantity, 0)} {stock}" for product in products)
        elif intent == Intent.INVENTORY:
            if not products:
                answer = {"en": "I couldn't identify a current product to check.", "pl": "Nie udało mi się ustalić, który produkt sprawdzić.", "uk": "Не вдалося визначити товар для перевірки."}[language]
            else:
                stock = {"en": "currently in stock", "pl": "obecnie w magazynie", "uk": "зараз у наявності"}[language]
                unavailable = {"en": "out of stock", "pl": "niedostępny", "uk": "немає в наявності"}[language]
                answer = f"{products[0].name}: {products[0].stock_quantity} {stock}." if products[0].stock_quantity > 0 else f"{products[0].name}: {unavailable}."
        elif intent == Intent.POLICY:
            sources = state.get("sources", [])
            if sources:
                prefix = {"en": "From our published returns page", "pl": "Z opublikowanej strony zwrotów", "uk": "З опублікованої сторінки повернень"}[language]
                answer = f"{prefix}: {sources[0].excerpt}"
            else:
                answer = {"en": "I couldn't verify that policy from the current website. Please use the site's shipping information or contact support.", "pl": "Nie mogę potwierdzić tej zasady na aktualnej stronie. Sprawdź informacje o dostawie lub skontaktuj się z obsługą.", "uk": "Я не можу підтвердити це правило на поточному сайті. Перегляньте інформацію про доставку або зверніться до підтримки."}[language]
        else:
            answer = await self.provider.respond(intent, products, state["request"].message, language)
        return {"answer": answer, "response_ms": round((time.perf_counter() - started) * 1000)}

    async def run(self, request: ChatRequest, context: SessionContext | None = None) -> ChatResponse:
        context = context or SessionContext()
        state = await self.graph.ainvoke({"request": request, "context": context}, config={"recursion_limit": 12})
        products = state.get("products", [])
        if not state.get("unsupported_currency"):
            context.max_price_cents = state.get("max_price_cents")
        if products:
            context.last_product_ids = [product.id for product in products]
        context.history.append((request.message, state["answer"]))
        return ChatResponse(
            message=state["answer"],
            session_id=request.session_id,
            intent=state["intent"],
            products=products,
            sources=state.get("sources", []),
            suggested_actions=["View product details"] if products else [],
            metadata={"trace_id": str(uuid4()), "retrieval_mode": self.mode.value, "tool": state.get("tool_name", "none"), "model": self.provider.model, "prompt_tokens": str(self.provider.prompt_tokens), "completion_tokens": str(self.provider.completion_tokens), "planner_ms": str(state.get("planner_ms", 0)), "retrieval_ms": str(state.get("retrieval_ms", 0)), "response_ms": str(state.get("response_ms", 0))},
        )
