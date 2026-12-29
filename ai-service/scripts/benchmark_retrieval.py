"""Run with reviewed labels: python -m scripts.benchmark_retrieval dataset.json output.json."""

import argparse
import asyncio
import hashlib
import json
import math
import platform
import statistics
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings
from app.embeddings import SentenceTransformerEmbedder
from app.evaluation import budget_satisfied, ranking_metrics
from app.integrations import IopawnClient
from app.retrieval import CrossEncoderReranker, RetrievalMode, RetrievalPipeline
from app.vector_index import PgVectorIndex


async def benchmark(dataset_path: Path, output_path: Path) -> dict:
    cases = json.loads(dataset_path.read_text())
    judged = [case for case in cases if case.get("review_status") == "manually_reviewed" and case.get("relevant_product_ids")]
    if not judged:
        raise ValueError("No manually reviewed cases with relevant_product_ids; refusing to report invented metrics")
    settings = Settings()
    client = IopawnClient(settings.iopawn_api_url)
    modes = [RetrievalMode.KEYWORD]
    vector = None
    reranker = None
    if settings.database_url:
        embedder = SentenceTransformerEmbedder(settings.embedding_model, settings.embedding_dimensions)
        vector = PgVectorIndex(settings.database_url, embedder)
        reranker = CrossEncoderReranker()
        modes += [RetrievalMode.SEMANTIC, RetrievalMode.HYBRID, RetrievalMode.HYBRID_RERANK]
    results: dict[str, dict] = {}
    for mode in modes:
        pipeline = RetrievalPipeline(client, vector=vector, reranker=reranker, min_similarity=settings.min_similarity)
        rows = []
        for case in judged:
            started = time.perf_counter()
            response = await pipeline.search(case["query"], mode=mode, top_k=case.get("top_k", 5), max_price_cents=case.get("max_price_cents"), available_only=False)
            latency_ms = (time.perf_counter() - started) * 1000
            ids = [product.id for product in response.products]
            metrics = ranking_metrics(ids, set(case["relevant_product_ids"]), case.get("top_k", 5))
            rows.append({"case_id": case["case_id"], "metrics": asdict(metrics), "latency_ms": latency_ms, "empty": not ids, "budget_satisfied": budget_satisfied([product.price_cents for product in response.products], case.get("max_price_cents"))})
        results[mode.value] = {
            "cases": len(rows),
            "precision_at_k": statistics.mean(row["metrics"]["precision_at_k"] for row in rows),
            "recall_at_k": statistics.mean(row["metrics"]["recall_at_k"] for row in rows),
            "mrr": statistics.mean(row["metrics"]["reciprocal_rank"] for row in rows),
            "ndcg_at_k": statistics.mean(row["metrics"]["ndcg_at_k"] for row in rows),
            "constraint_satisfaction": statistics.mean(row["budget_satisfied"] for row in rows),
            "empty_result_rate": statistics.mean(row["empty"] for row in rows),
            "median_latency_ms": statistics.median(row["latency_ms"] for row in rows),
            "p95_latency_ms": sorted(row["latency_ms"] for row in rows)[max(0, math.ceil(0.95 * len(rows)) - 1)],
            "details": rows,
        }
    report = {
        "dataset": str(dataset_path),
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "embedding_model": settings.embedding_model if vector else None,
        "min_similarity": settings.min_similarity,
        "results": results,
    }
    output_path.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(benchmark(args.dataset, args.output)), indent=2))
