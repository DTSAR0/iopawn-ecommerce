# IOPAWN AI implementation report

Date: 2026-11-26

## Implemented functionality

The storefront now exposes a bounded product list and product-detail API for the AI service. The Python client validates and normalizes current products, paginates, retries transient failures, and treats the store as the authority for price and stock. The LangGraph assistant routes discovery, recommendation, comparison, inventory, policy, and cart requests. Cart requests are refused because the store has no authenticated server-side cart.

The default retrieval mode is local BM25 over fresh catalogue records. Optional semantic, reciprocal-rank-fused hybrid, and cross-encoder-reranked hybrid modes use a separate pgvector index. Incremental indexing compares content hashes, embeds changed products in batches, updates metadata, removes deleted IDs after a complete nonempty fetch, and provides validation and rebuild commands. The index cannot override live price and stock.

The assistant has process-local anonymous memory with a 30-minute expiry and bounded history. It can preserve a USD budget across follow-ups and compare previously shown products after re-reading them. Return-policy answers extract text from the published returns page and link to it. A cold-start content recommendation baseline uses product text, category, availability, price, and the editorial featured flag as a tie-break. No popularity or collaborative model is claimed.

The browser chat panel supports language selection, message history, suggested prompts, product links, source links, loading feedback, cancellation, and retry. The Next.js proxy assigns a signed, HttpOnly anonymous session cookie. Optional OpenAI-compatible and Ollama providers provide validated intent/query plans; the mock provider remains the default. Model plans cannot grant cart access or bypass deterministic budget filtering.

## Architecture and files

```mermaid
flowchart LR
  Web[Next.js chat panel] --> Proxy[Next.js signed-cookie proxy]
  Proxy --> Agent[FastAPI + LangGraph]
  Agent --> Store[Paginated store catalogue API]
  Store --> DB[(Store PostgreSQL via Prisma)]
  Agent --> Search[BM25 / optional vector / hybrid / rerank]
  Search --> Vector[(Separate pgvector index)]
  Agent --> Policy[Published returns page]
  Agent --> Memory[Bounded anonymous memory]
```

Created or substantially updated: `app/api/ai/products/route.ts`, `app/api/ai/products/[id]/route.ts`, `app/api/ai/chat/route.ts`, `components/assistant/shopping-assistant.tsx`, `ai-service/app/agent.py`, `ai-service/app/config.py`, `ai-service/app/embeddings.py`, `ai-service/app/evaluation.py`, `ai-service/app/integrations.py`, `ai-service/app/llm.py`, `ai-service/app/main.py`, `ai-service/app/memory.py`, `ai-service/app/policies.py`, `ai-service/app/recommendations.py`, `ai-service/app/retrieval.py`, `ai-service/app/schemas.py`, `ai-service/app/tools.py`, `ai-service/app/vector_index.py`, `ai-service/scripts/`, `ai-service/tests/`, `ai-service/datasets/`, `ai-service/README.md`, `ai-service/docs/`, `ai-service/experiments/README.md`, `.github/workflows/ai-checks.yml`, `compose.ai.dev.yml`, `.env.example`, and `PROGRESS.md`. Existing `app/product/[id]/page.tsx` was updated for Next.js 15 async route params; `components/catalogue/product-grid.tsx` was updated to use the actual catalogue API product type. The root `README.md` was rewritten to describe verified functionality.

## Database migrations

No migration or destructive store database operation was run. The separate AI index creates its own `ai_product_embeddings` table and HNSW index when the index script runs against the dedicated pgvector database. The existing store schema is unchanged.

## Setup and environment

Use Python 3.12+ and `pip install -e '.[dev]'` in `ai-service/`, then run `uvicorn app.main:app --reload --port 8000`. Run the existing Next.js storefront with its existing database configuration. Set `AI_SERVICE_URL` on Next.js and `IOPAWN_API_URL` on the Python service if defaults differ. For semantic modes, install the `semantic` extra, set `DATABASE_URL` to the separate vector database, run `python -m scripts.index_products sync`, and set `RETRIEVAL_MODE`.

The service `.env.example` lists provider, model, embedding, retrieval, database, and internal-token settings. The root `.env.example` lists store and proxy settings. Keep `OPENAI_API_KEY`, `AI_INTERNAL_TOKEN`, `AI_SESSION_SECRET`, and store credentials server-side. The development Compose file can start the AI service and vector database; an optional store profile uses an existing store database. No service runs store migrations or seeds automatically.

## Tests and measured results

The initial VS Code test discovery found no runnable Python test items. The direct `/usr/bin/python3 -m pytest -q` attempt failed before test execution because macOS developer tools are unavailable; the configured Python is 3.9.6, below the project minimum. Node and Docker are absent from `PATH`, so TypeScript, frontend build, Docker, and end-to-end checks were not executed locally. The 20 starter evaluation prompts were parsed successfully with `jq` and counted as 20.

No live catalogue, reviewed relevance labels, model download, or vector database was available for benchmark execution. Therefore no retrieval accuracy, agent task-completion, recommendation quality, latency, or cost result is reported. The retrieval benchmark requires manually reviewed labels and refuses to emit ranking scores without them. The test suite and CI configuration are written but unverified by execution in this environment.

## Security controls and limitations

The proxy has signed HttpOnly anonymous cookies, an origin check, and a request-size check. The AI service can require an internal token, applies input validation and a process-local rate limit, and logs request metadata without message bodies. Remote provider output is validated as an allowlisted plan. Store text is treated as untrusted data. Cart functions deny access and payment operations have no AI route.

Remaining blockers: no store authentication or server-side cart, no real product images or variants, no interaction event history, no server-accessible shipping policy, no persistent distributed session store, no distributed rate limiter, and no executed semantic or Docker integration test. Streaming responses, image search, collaborative filtering, and secure cart confirmation are not implemented. The optional model and index paths need live validation and reviewed evaluation before deployment. The service is not claimed deployed or production-ready.

## Next work

1. Run CI and local checks in a Python 3.12/Node/Docker environment and fix surfaced errors.
2. Connect a staging catalogue and pgvector database, run index validation, and inspect current product quality.
3. Review a held-out relevance set and run the retrieval benchmark; keep configuration and measured outputs.
4. Add a server-side authenticated cart and explicit confirmation contract before enabling mutations.
5. Add real product images and a privacy-reviewed event schema before multimodal or collaborative modeling.
6. Add distributed sessions, rate limits, monitoring, and provider failure testing before public deployment.

## Portfolio summary

Built a modular AI shopping-assistant architecture for a Next.js commerce platform: typed LangGraph routing, authoritative catalogue integration, bounded session context, deterministic budget enforcement, read-only product tools, optional multilingual vector search and hybrid ranking, an incremental pgvector indexing pipeline, provider-independent model planning, and reproducible evaluation scaffolding. Runtime validation and benchmark outcomes remain pending because compatible local runtimes and a reviewed live catalogue were unavailable.
