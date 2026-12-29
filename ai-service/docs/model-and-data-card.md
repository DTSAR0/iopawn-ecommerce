# Model and data card

## Retrieval models

Default production behavior is keyword BM25 with no pretrained model. Optional semantic retrieval uses [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), a 384-dimensional multilingual model. It was chosen for a relatively small embedding size and the model card's multilingual coverage. Text is prefixed with `query:` or `passage:` as instructed by the model card. The store corpus is English; Polish and Ukrainian query quality has not been measured. The model card cautions that low-resource language quality may degrade.

Optional hybrid reranking uses [cross-encoder/mmarco-mMiniLMv2-L12-H384-v1](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1). It is disabled by default because it adds model download, memory use, and latency. It should be enabled only after a held-out benchmark shows a useful quality gain. No model accuracy or latency is claimed here.

The optional OpenAI-compatible and Ollama providers are intent planners. They return a validated JSON plan; application code applies budget and inventory constraints. The mock provider is deterministic for tests and local development. No LLM is trained by this project.

## Product data

Source: the current store catalogue exposed through `/api/ai/products`. The Prisma schema contains product ID, slug, name, optional description, integer-cent price, stock quantity, category, featured flag, and timestamps. No image, variant, material, colour, style, interaction event, or authenticated user preference is available. The product index stores ID, normalized text, category, content hash, model name, source update time, and an embedding. Price and stock are deliberately excluded from index authority and are re-read from the store at response time.

The exact catalogue size, product language distribution, missing-description rate, and update frequency are not known in this environment. The existing seed script is destructive and was not run. No synthetic customer behavior is included. For evaluation, snapshot and review the catalogue before annotating relevance. Automatically generated prompts are explicitly labeled as such and are not held-out judgments.

## Risks

Descriptions may be sparse or stale, limiting semantic retrieval. English-only catalogue text can reduce Polish and Ukrainian query quality. The editorial `featured` flag is a tie-break in the recommendation baseline; it is not a popularity signal. Out-of-stock products are filtered from recommendations. Stock can change after a response. No claim is made about fairness, conversion lift, or performance without measurement.
