# IOPAWN AI service

This service adds catalogue-grounded shopping assistance to the existing Next.js store. It runs with a deterministic mock provider by default. Optional OpenAI-compatible or Ollama providers classify intent and formulate a concise search query; product facts, budgets, and tool permissions remain under application control.

## Implemented architecture

```mermaid
flowchart LR
  Browser[Chat panel] --> Gateway[Next.js proxy + signed cookie]
  Gateway --> API[FastAPI]
  API --> Agent[LangGraph agent]
  Agent --> Memory[Bounded anonymous memory]
  Agent --> Retrieval[BM25 / vector / hybrid / rerank]
  Retrieval --> Index[(Separate pgvector index)]
  Retrieval --> Catalogue[Store catalogue API]
  Catalogue --> Prisma[(Authoritative Prisma database)]
  Agent --> Policies[Published returns page]
  Agent --> Provider[Mock / OpenAI compatible / Ollama]
```

The store has `Product.id`, name, slug, description, `priceCents`, `stockQuantity`, category, featured, and timestamps. It has no product image, variant, material, or colour field. The storefront displays USD. The assistant never reads the store database directly. It uses the paginated `/api/ai/products` contract and checks current records before showing them. Embeddings are stored in a separate database and are never treated as the price or stock source.

## Local setup

1. Start the existing storefront with its existing PostgreSQL configuration. Do **not** run the root seed script against real data: it deletes orders and products.
2. Create a Python 3.12+ environment in this directory and install `pip install -e '.[dev]'` for keyword mode. Run `python -m app` (uses `AI_SERVICE_PORT`, default 8000). For reload during development, use `uvicorn app.main:app --reload --port 8000`.
3. Set `AI_SERVICE_URL=http://localhost:8000` in the Next.js server if the default is unsuitable. The Python service uses `IOPAWN_API_URL=http://localhost:3000` by default.
4. Open the store and ask “Find rings under $100”, then “Compare the first two”. The comparison requires at least two returned products.

For semantic retrieval, install `pip install -e '.[dev,semantic]'`, set `DATABASE_URL` to the separate pgvector database, run `python -m scripts.index_products sync`, and set `RETRIEVAL_MODE=semantic`, `hybrid`, or `hybrid_rerank`. Model download and indexing need network access and CPU or GPU resources. The selected [multilingual E5 small model](https://huggingface.co/intfloat/multilingual-e5-small) uses query/passage prefixes and 384-dimensional vectors; its model card warns that low-resource languages may perform worse. The optional [cross-encoder reranker](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) adds substantial model weight and latency, so benchmark it before enabling it.

Index commands:

```bash
python -m scripts.index_products sync
python -m scripts.index_products validate
python -m scripts.index_products rebuild
```

`sync` re-embeds changed content, updates metadata, and removes products deleted from a complete catalogue fetch. `rebuild` forces re-embedding without dropping the table. Schedule `sync` after catalogue changes or periodically; the current store has no product change event. A zero-product response is rejected to avoid wiping the index. `validate` reports stale or missing IDs. Keep the separate database backed up; restore its volume or rerun `rebuild` after an index failure. No store database migration is required.

## Docker development

From the repository root, set a local `AI_DB_PASSWORD`, then run `docker compose -f compose.ai.dev.yml up --build` for the AI service and a dedicated pgvector database. The store can run on the host at port 3000. To run the store in Compose, provide `STORE_DATABASE_URL`, `STORE_DIRECT_URL`, and `IOPAWN_API_URL=http://store:3000`, then run `docker compose -f compose.ai.dev.yml --profile store up --build`. The Compose store profile uses an existing store database; it never runs migrations or seeds. The AI image includes the index scripts. Docker configuration has not been executed in the current development environment.

## API

- `GET /api/v1/health`: process health.
- `GET /api/v1/ready`: verifies the authoritative catalogue responds.
- `GET /api/v1/metrics`: bounded local request counters and latency samples.
- `POST /api/v1/chat`: `{ "message": "Find rings under $100", "session_id": "anonymous-id", "language": "en" }` returns message, intent, current products, source links, and trace metadata.
- `POST /api/v1/search`: `{ "query": "ring", "mode": "keyword", "top_k": 6, "max_price_cents": 10000 }` returns current products.
- `POST /api/v1/recommendations`: `{ "query": "ring", "reference_product_id": "optional-id" }` uses a deterministic cold-start content baseline.

OpenAPI docs are at `/docs`. See `.env.example` for settings. `LLM_PROVIDER=mock` is free and deterministic. `LLM_PROVIDER=openai` requires `LLM_MODEL`, `OPENAI_API_KEY`, and optionally `LLM_BASE_URL`. `LLM_PROVIDER=ollama` requires a local model name in `LLM_MODEL`; set `LLM_BASE_URL` if Ollama is not on localhost. Provider plans must parse as a validated intent and query. Failed providers return a clear service error. There is no paid-provider fallback.

## Evaluation and tests

Run `pytest -q` and `ruff check .`. Tests cover validation, catalogue failures, pagination, ranking, budget constraints, session isolation, policy attribution, refusal of cart operations, and provider-plan validation. They do not download models or need paid credentials. CI runs these checks with Python 3.12.

The 20 starter prompts have intent labels only. `python -m scripts.generate_eval_cases datasets/generated_development.json` derives weak development examples from the live catalogue. Reviewed relevance labels are required before `python -m scripts.benchmark_retrieval datasets/held_out.json results.json` will report Precision@K, Recall@K, MRR, NDCG@K, budget compliance, empty-result rate, and latency. The benchmark compares keyword, semantic, hybrid, and reranked hybrid modes when a vector index is configured. Install `pip install -e '.[evaluation]'` and run `python -m scripts.plot_benchmark results.json comparison.png` to chart measured quality and latency. No measured scores or speed claims are available yet. See [datasets/README.md](./datasets/README.md).

## Security and operational limits

The Next.js proxy issues a signed, HttpOnly anonymous session cookie and can authenticate to this service with `AI_INTERNAL_TOKEN`. Set a stable `AI_SESSION_SECRET` and `AI_INTERNAL_TOKEN` in production, restrict direct AI service access at the network layer, and use HTTPS. FastAPI has a small process-local rate limit and request-size check. Logs contain paths, status codes, request IDs, and latency, not user messages. Session history is bounded and expires after 30 minutes, but process-local memory is lost on restart and is not suitable for multiworker deployment.

Cart modifications are denied because the store has no authenticated server-side cart. Product images and image search cannot work until actual product images exist. Collaborative filtering needs real interaction data. Shipping details exist in a client modal, but no published shipping policy source is available to the service; only the published returns page is retrieved. Policy text is treated as untrusted data. This system is not claimed immune to prompt injection. For production, add distributed session storage and rate limits, monitoring, a reviewed policy source, and an authenticated cart contract.

See the repository [progress checklist](../PROGRESS.md) for the remaining work and test blockers.
