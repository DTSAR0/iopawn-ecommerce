# Reproducible experiment plan

No experiment results are recorded because the current environment has no runnable Python 3.12, Node, Docker, reachable catalogue, or reviewed relevance labels. This file states the experiments to execute, not conclusions.

For retrieval experiments, use a dated catalogue snapshot and a held-out set with `review_status: manually_reviewed`. Run `python -m scripts.benchmark_retrieval datasets/held_out.json results.json` and retain the JSON result, model IDs, hardware, dataset version, and index status. The script measures keyword, semantic, hybrid, and hybrid plus reranking when the index is configured. Compare quality against median and P95 latency. A reranker is justified only if its measured quality gain is worth its latency.

Additional experiments require data or features that the store does not yet have:

| Experiment | Hypothesis to test | Missing requirement |
| --- | --- | --- |
| Baseline LLM vs product RAG | Catalogue grounding reduces invented product claims | Reviewed factual question set and complete RAG path |
| RAG vs tool-using agent | Fresh product verification improves price and stock accuracy | Same held-out tasks across both paths |
| Recommendation algorithms | Content ranking improves relevance over editorial ordering | Reviewed relevance or consent-based interaction data |
| Provider comparison | Local provider may trade latency for cost | Configured providers, identical prompts, measured token/cost data |
| Image retrieval | Visual embeddings find style matches | Actual catalogue images and reviewed image queries |

For each run, record the research question, dataset split, configuration, metric definitions, observed results, failure cases, and limitations. Do not tune prompts or ranking weights on the held-out set. Never label generated development prompts as manual judgments or synthetic events as customer behavior.
