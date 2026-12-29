# Security and deployment notes

## Trust boundaries

The browser talks only to the Next.js AI proxy. The proxy assigns a signed, HttpOnly anonymous cookie and forwards a server-held `AI_INTERNAL_TOKEN` when configured. The FastAPI service must be restricted to trusted network clients in production; an empty development token does not authenticate direct API callers. Set a stable `AI_SESSION_SECRET` on all Next.js instances and a nonempty shared `AI_INTERNAL_TOKEN` on both services. Use HTTPS and a distributed session store before scaling across workers.

Product prices and stock come from the store API on each retrieval. The vector database is a search index, not an authority. Prompt plans have allowlisted intents and validated query lengths. Cart functions always deny access; the store has no authenticated server-side cart. The assistant cannot place orders, pay, or execute arbitrary SQL or shell commands. Product descriptions and returns-page text are data and are never included as high-priority provider instructions. This does not make prompt injection impossible; future LLM-generated policy summaries need additional grounding checks.

The anonymous session store expires after 30 minutes, retains at most 12 turns and 10 product IDs, and is process-local. It is not a durable user profile. Rate limiting is also process-local and must move to a shared store for production. API request bodies are bounded at the proxy and checked by FastAPI. Logs contain request IDs, paths, status codes, and latency, but no message text or credentials. Protect operational metrics with the internal token and network policy.

## Deployment

The development Compose file starts the AI service and a separate pgvector database. An optional store profile uses an existing store database supplied through environment variables. No service runs Prisma migrations, seeds products, or resets database volumes. Back up both databases before changing infrastructure. The vector database can be rebuilt from the store catalogue after a backup restore; the store database cannot be reconstructed from the vector index.

For cloud deployment, place the store and AI service behind HTTPS, keep the AI service private, use a managed PostgreSQL/pgvector instance for embeddings, inject secrets through the platform's secret manager, schedule index sync, and add durable rate limits and memory. Run integration tests against a staging catalogue before promotion. Roll back the AI service image and retrieval mode independently if new indexing or model versions fail; keep the existing storefront catalogue API contract compatible during rollout.

The current environment could not execute Docker or runtime tests. These notes are deployment guidance, not a claim of deployed or validated infrastructure.
