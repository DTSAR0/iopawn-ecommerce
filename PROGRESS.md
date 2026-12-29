# AI assistant implementation progress

Updated: 2026-11-26

## Audit

- Existing storefront: Next.js 15, React 19, Prisma/PostgreSQL, browser-local Zustand cart. No verified authentication or server-side user cart.
- Product schema: id, slug, name, description, integer `priceCents`, integer `stockQuantity`, category, featured, timestamps. No product image, variant, material, colour, or currency field. The storefront currently formats prices as USD.
- Existing assistant: FastAPI, deterministic mock provider, simple LangGraph classification and keyword filtering over the entire `/api/products` response, no memory or semantic index. The chat panel and Next.js proxy exist.
- Existing return policy is rendered on `/returns`; shipping guidance is in a client-side modal. No verified warranty or care policy source.
- Initial test attempt: VS Code discovered no test items; `/usr/bin/python3 -m pytest -q` could not start because the macOS command-line developer tools are unavailable. The configured system Python is 3.9.6, below the service's Python 3.12 minimum. Node and Docker are not on `PATH`.

## Checklist

- [x] Audit schema, routes, frontend, existing assistant, tests, and runtime availability.
- [x] Add bounded catalogue and product-detail contracts with accurate types.
- [x] Add a paginated integration client with response validation, timeouts, and transient retries; tests written, runtime validation pending.
- [x] Build an optional incremental pgvector product index and semantic retrieval; runtime validation pending.
- [x] Add BM25, semantic, hybrid rank fusion, and optional cross-encoder reranking; evaluation pending.
- [x] Add grounded return-policy retrieval from the published page. Other policy sources remain unavailable.
- [x] Extend agent routing, comparison, constraints, and bounded anonymous session memory; runtime validation pending.
- [x] Add optional OpenAI-compatible and Ollama intent planners with validated plans; live provider tests pending.
- [x] Add a cold-start content recommendation baseline. Measured evaluation pending.
- [x] Improve frontend response cards, retry/cancel controls, and signed session cookies; runtime validation pending.
- [x] Add deterministic ranking metrics, a reviewed-label benchmark runner, a catalogue-grounded development-case generator, and CI configuration; no measured scores are available.
- [x] Update root and service documentation, deployment/security notes, model/data card, and implementation report.
- [ ] Run tests, lint, frontend build, Docker, and benchmarks when compatible runtimes and a reviewed catalogue are available.
- [ ] Add real product images and validated image retrieval after a product image source exists.
- [ ] Add authenticated cart and confirmation after the storefront has server-side user identity and cart state.
- [ ] Add distributed session storage and rate limits for multiworker deployment.

## Data and infrastructure boundaries

- Authenticated cart mutations cannot be implemented securely until the storefront has authentication and a server-side cart. Cart tools must remain disabled.
- Image retrieval cannot be evaluated without real product images or an image field. Uploading customer images without an indexed catalogue would create a false product feature.
- Collaborative filtering cannot train on the current schema because there are no product interaction events. No synthetic behavior will be presented as real traffic.
- Live retrieval scores require a reachable catalogue and reviewed relevance labels. No scores will be invented.

## Important decisions

- The AI service uses a bounded Next.js catalogue contract instead of direct access to the store database. Current prices and stock are fetched for every product response.
- The pgvector database is a separate disposable search index. Indexing refuses an empty catalogue and does not run automatically during store startup.
- Default retrieval and provider settings remain `keyword` and `mock` so local development needs no model download or paid API. Semantic, hybrid, reranking, and remote providers are opt-in and still need runtime validation.
- Anonymous session cookies are signed by Next.js, but durable authenticated personalization and cart control are deferred until the store has the required user infrastructure.
