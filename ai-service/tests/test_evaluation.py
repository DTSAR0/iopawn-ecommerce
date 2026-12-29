import pytest

from app.evaluation import budget_satisfied, ranking_metrics
from app.recommendations import recommend
from app.schemas import Product


def test_ranking_metrics():
    result = ranking_metrics(["wrong", "correct"], {"correct"}, 2)
    assert result.precision_at_k == 0.5
    assert result.recall_at_k == 1
    assert result.reciprocal_rank == 0.5
    assert result.ndcg_at_k == pytest.approx(1 / 1.5849625, rel=1e-5)
    assert not budget_satisfied([101], 100)


def test_recommendation_hard_constraints():
    products = [
        Product(id="a", slug="a", name="Silver ring", price_cents=4000, stock_quantity=1, category="Rings", url="/product/a"),
        Product(id="b", slug="b", name="Gold ring", price_cents=9000, stock_quantity=1, category="Rings", url="/product/b"),
        Product(id="c", slug="c", name="Silver ring", price_cents=2000, stock_quantity=0, category="Rings", url="/product/c"),
    ]
    assert [product.id for product in recommend(products, query="ring", max_price_cents=5000)] == ["a"]
    assert [product.id for product in recommend(products, query="ring", reference=products[0])] == ["b"]
