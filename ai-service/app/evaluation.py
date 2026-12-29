import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RankingMetrics:
    precision_at_k: float
    recall_at_k: float
    reciprocal_rank: float
    ndcg_at_k: float


def ranking_metrics(retrieved: list[str], relevant: set[str], k: int) -> RankingMetrics:
    if k < 1:
        raise ValueError("k must be positive")
    if not relevant:
        raise ValueError("A judged relevant set is required")
    unique = list(dict.fromkeys(retrieved))
    ranked = unique[:k]
    hits = [1 if product_id in relevant else 0 for product_id in ranked]
    precision = sum(hits) / k
    recall = sum(hits) / len(relevant)
    reciprocal = next((1 / position for position, product_id in enumerate(unique, 1) if product_id in relevant), 0.0)
    dcg = sum(hit / math.log2(position + 1) for position, hit in enumerate(hits, 1))
    ideal = sum(1 / math.log2(position + 1) for position in range(1, min(k, len(relevant)) + 1))
    return RankingMetrics(precision, recall, reciprocal, dcg / ideal)


def budget_satisfied(prices_cents: list[int], max_price_cents: int | None) -> bool:
    return max_price_cents is None or all(price <= max_price_cents for price in prices_cents)
