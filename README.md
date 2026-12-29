# IOPAWN jewellery store and AI shopping assistant

IOPAWN is a Next.js storefront for a PostgreSQL-backed jewellery catalogue. A separate FastAPI service adds read-only shopping assistance: natural-language discovery, budget filtering, current price and stock verification, comparison of identified products, return-policy answers with a source link, and a deterministic content recommendation baseline. The assistant appears in a floating panel without changing the existing storefront layout.

The business problem is helping shoppers find relevant catalogue items while keeping factual claims tied to the store database. This repository is an engineering project, not evidence of measured sales or conversion gains.

## Current architecture

```mermaid
flowchart LR
  User[Shopper] --> Next[Next.js 15 storefront]
  Next --> Proxy[Signed-cookie AI proxy]
  Proxy --> FastAPI[FastAPI + LangGraph]
  FastAPI --> Catalogue[Paginated store catalogue API]
  Catalogue --> Prisma[Prisma + store PostgreSQL]
  FastAPI --> Retrieval[BM25 / optional semantic and hybrid retrieval]
  Retrieval --> Vectors[(Separate pgvector database)]
  FastAPI --> Returns[Published returns page]
  FastAPI --> Model[Mock / optional OpenAI-compatible / Ollama]
```

The original site uses React 19, TypeScript, Tailwind, Zustand, Stripe, Resend, and Prisma. The AI service uses Python 3.12+, FastAPI, Pydantic, LangGraph, HTTPX, and optional Sentence Transformers plus pgvector. Store products remain authoritative for IDs, description, integer-cent price, stock, category, and product links. The vector index stores search representations only.

## Demonstration

1. Open the storefront and click **Ask IOPAWN**.
2. Ask “Find rings under $100”. Results link to real product pages and display current price and stock.
3. Ask “Compare the first two” if two products were returned. The agent re-reads those products from the store.
4. Ask about returns. The answer links to the published returns page.

The store currently formats prices in USD. A PLN, EUR, or GBP budget is refused rather than converted without a verified exchange rate. The default mock provider does not need an API key. Semantic and hybrid modes require a separately populated vector index and model download.

## Local setup

1. Supply the existing store's `DATABASE_URL` and `DIRECT_URL` to Next.js. Other store features may require the existing Stripe and Resend variables. Do not run the existing seed script on live data; it deletes orders and products.
2. Install JavaScript dependencies with `pnpm install --frozen-lockfile`, then run `pnpm dev`.
3. In [ai-service/](./ai-service/), use Python 3.12+, install `pip install -e '.[dev]'`, and run `uvicorn app.main:app --reload --port 8000`.
4. Set `AI_SERVICE_URL` for the Next.js server and `IOPAWN_API_URL` for the Python service if the defaults `http://localhost:8000` and `http://localhost:3000` do not match your setup.

Detailed AI configuration, indexing, Docker commands, API examples, testing, evaluation, security, and limitations are in the [AI service guide](./ai-service/README.md). The [progress checklist](./PROGRESS.md) records the audit and unverified work.

## Database and safety boundaries

The existing Prisma schema has `Category`, `Product`, and `Order`. It does **not** contain product images or variants, user accounts, a server-side cart, or interaction events. The assistant does not claim image-based search, authenticated cart actions, or collaborative filtering on these data. It never initiates payment or modifies orders. No destructive store database migration was introduced for the assistant.

The AI proxy assigns a signed, HttpOnly anonymous session cookie. For production, configure a stable `AI_SESSION_SECRET`, a shared `AI_INTERNAL_TOKEN`, HTTPS, network restrictions, and a distributed session and rate-limit store. The current memory and rate limiter are process-local development implementations. Untrusted product and policy text is never executed as instructions.

## Tests and measured results

The Python test suite and TypeScript check are configured in [CI](./.github/workflows/ai-checks.yml). In the current local environment, they could not be executed because Node and Docker were absent and the available Python command requires missing macOS developer tools. The 20 starter evaluation prompts parse as JSON; they are not reviewed relevance judgments. No retrieval, recommendation, or performance benchmark results are claimed. Reproduce ranking results with reviewed labels using the commands in the [AI service guide](./ai-service/README.md).

## Next engineering steps

Add a verified image source, publish delivery guidance as a server-accessible policy, add user authentication and a server-side cart before enabling AI cart tools, collect consent-based interaction events before collaborative modeling, and validate the optional semantic path with a populated catalogue and reviewed held-out evaluation set.
