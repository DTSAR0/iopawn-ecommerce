import httpx
import pytest

from app.llm import AgentPlan, OpenAICompatibleProvider, ProviderError
from app.memory import SessionContext, SessionStore
from app.policies import PolicyRetriever
from app.schemas import Intent


@pytest.mark.asyncio
async def test_session_isolation_expiry_and_bounded_history():
    store = SessionStore(ttl_seconds=1800, max_turns=2)
    context = SessionContext(max_price_cents=5000, last_product_ids=["p1"], history=[("a", "a"), ("b", "b"), ("c", "c")])
    await store.put("one", context)
    assert (await store.get("one")).history == [("b", "b"), ("c", "c")]
    assert (await store.get("two")).last_product_ids == []
    await store.clear("one")
    assert (await store.get("one")).max_price_cents is None
    expiring = SessionStore(ttl_seconds=0)
    await expiring.put("one", SessionContext(max_price_cents=100))
    assert (await expiring.get("one")).max_price_cents is None


@pytest.mark.asyncio
async def test_return_policy_uses_actual_page_text():
    html = "<html><main><h1>Returns</h1><p>Returns are accepted within 30 days of delivery.</p></main></html>"
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=html))
    sources = await PolicyRetriever("http://store.test", transport).returns("What is the return period?")
    assert sources[0].url == "/returns"
    assert "30 days" in sources[0].excerpt


@pytest.mark.asyncio
async def test_remote_plan_is_validated():
    provider = OpenAICompatibleProvider("test-model", "http://model.test", "secret")

    async def valid(_messages):
        return '{"intent":"product_search","query":"silver ring"}'

    provider._complete = valid
    assert await provider.plan("Find silver rings", []) == AgentPlan(intent=Intent.SEARCH, query="silver ring")

    async def invalid(_messages):
        return '{"intent":"run_shell","query":"anything"}'

    provider._complete = invalid
    with pytest.raises(ProviderError):
        await provider.plan("test", [])
