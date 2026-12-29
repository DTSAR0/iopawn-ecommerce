import logging
import secrets
import time
from collections import defaultdict, deque
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from app.agent import ShoppingAgent
from app.config import Settings
from app.integrations import CatalogueUnavailable, IopawnClient
from app.llm import ProviderError, create_provider
from app.embeddings import SentenceTransformerEmbedder
from app.retrieval import CrossEncoderReranker, RetrievalMode, RetrievalPipeline
from app.vector_index import PgVectorIndex
from app.memory import SessionStore
from app.policies import PolicyUnavailable
from app.recommendations import recommendations_for
from app.schemas import ChatRequest, ChatResponse, Product, RecommendationRequest, SearchRequest

app = FastAPI(title="IOPAWN AI Assistant", version="0.1.0")
logger = logging.getLogger(__name__)
sessions = SessionStore()
request_times: dict[str, deque[float]] = defaultdict(deque)
response_latencies: deque[float] = deque(maxlen=1000)
response_codes: dict[int, int] = defaultdict(int)


@app.middleware("http")
async def limit_body_and_log(request: Request, call_next):
    try:
        if int(request.headers.get("content-length", "0")) > 16384:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    except ValueError:
        return JSONResponse({"detail": "Invalid content length"}, status_code=400)
    started = time.monotonic()
    request_id = str(uuid4())
    response = await call_next(request)
    latency_ms = round((time.monotonic() - started) * 1000)
    response.headers["x-request-id"] = request_id
    response_codes[response.status_code] += 1
    response_latencies.append(latency_ms)
    logger.info("ai_request", extra={"request_id": request_id, "path": request.url.path, "status": response.status_code, "latency_ms": latency_ms})
    return response


def get_settings() -> Settings:
    return Settings()


def get_client(settings: Settings = Depends(get_settings)) -> IopawnClient:
    return IopawnClient(settings.iopawn_api_url)


def require_internal(request: Request, settings: Settings = Depends(get_settings)) -> None:
    if settings.ai_internal_token and not secrets.compare_digest(request.headers.get("x-iopawn-ai-token", ""), settings.ai_internal_token):
        raise HTTPException(status_code=401, detail="Unauthorized")


def rate_limit(session_id: str) -> None:
    now = time.monotonic()
    if len(request_times) > 10000:
        for key in list(request_times):
            if not request_times[key] or request_times[key][-1] < now - 60:
                del request_times[key]
    history = request_times[session_id]
    while history and history[0] < now - 60:
        history.popleft()
    if len(history) >= 30:
        raise HTTPException(status_code=429, detail="Too many requests")
    history.append(now)


@app.get("/api/v1/metrics")
def metrics(_access: None = Depends(require_internal)) -> dict:
    latencies = sorted(response_latencies)
    return {
        "request_counts_by_status": dict(response_codes),
        "latency_samples": len(latencies),
        "median_latency_ms": latencies[len(latencies) // 2] if latencies else None,
        "p95_latency_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None,
    }


def build_pipeline(client: IopawnClient, settings: Settings, mode: RetrievalMode) -> RetrievalPipeline:
    vector = None
    reranker = None
    if mode != RetrievalMode.KEYWORD:
        embedder = SentenceTransformerEmbedder(settings.embedding_model, settings.embedding_dimensions)
        vector = PgVectorIndex(settings.database_url, embedder)
    if mode == RetrievalMode.HYBRID_RERANK:
        reranker = CrossEncoderReranker()
    return RetrievalPipeline(client, vector=vector, reranker=reranker, min_similarity=settings.min_similarity)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/ready")
async def ready(client: IopawnClient = Depends(get_client)) -> dict[str, str]:
    try:
        await client.products()
    except CatalogueUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ready"}


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, client: IopawnClient = Depends(get_client), settings: Settings = Depends(get_settings), _access: None = Depends(require_internal)) -> ChatResponse:
    rate_limit(request.session_id)
    try:
        mode = RetrievalMode(settings.retrieval_mode)
        pipeline = build_pipeline(client, settings, mode)
        context = await sessions.get(request.session_id)
        provider = create_provider(settings.llm_provider, model=settings.llm_model, base_url=settings.llm_base_url, api_key=settings.openai_api_key)
        answer = await ShoppingAgent(client, provider, pipeline, mode).run(request, context)
        await sessions.put(request.session_id, context)
        return answer
    except CatalogueUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except PolicyUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/search", response_model=list[Product])
async def search(request: SearchRequest, client: IopawnClient = Depends(get_client), settings: Settings = Depends(get_settings), _access: None = Depends(require_internal)) -> list[Product]:
    try:
        mode = RetrievalMode(request.mode)
        result = await build_pipeline(client, settings, mode).search(request.query, mode=mode, top_k=request.top_k, min_price_cents=request.min_price_cents, max_price_cents=request.max_price_cents, category=request.category, available_only=False)
        return result.products
    except CatalogueUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/recommendations", response_model=list[Product])
async def recommendations(request: RecommendationRequest, client: IopawnClient = Depends(get_client), _access: None = Depends(require_internal)) -> list[Product]:
    try:
        return await recommendations_for(client, query=request.query, max_price_cents=request.max_price_cents, reference_product_id=request.reference_product_id, top_k=request.top_k)
    except CatalogueUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
