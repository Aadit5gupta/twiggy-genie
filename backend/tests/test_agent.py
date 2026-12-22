import asyncio

from backend.agent import ChatRequest, ChatTurn, Conversation, Pending, sanitize


class UnusedClient:
    async def call_tool(self, name, arguments):
        raise AssertionError(f"No MCP call expected for {name}")


def action_output(turn, action):
    async def run():
        return [event async for event in turn.explicit_action(UnusedClient(), action)]

    return "".join(asyncio.run(run()))


def preview(confirmation_id, requires_extra_approval=False):
    return Pending(confirmation_id, {"total": 2400, "requires_extra_approval": requires_extra_approval})


def test_early_confirm_cannot_authorize_preview_created_after_request():
    conversation = Conversation()
    turn = ChatTurn(conversation, ChatRequest(message="Confirm order"), "request")
    conversation.pending = preview("later-preview")
    result = action_output(turn, "confirm")
    assert "Review a fresh order preview" in result
    assert conversation.pending.confirmation_id == "later-preview"


def test_confirm_cannot_authorize_replacement_preview():
    conversation = Conversation(pending=preview("old-preview"))
    turn = ChatTurn(conversation, ChatRequest(message="Confirm order"), "request")
    conversation.pending = preview("replacement-preview")
    result = action_output(turn, "confirm")
    assert "Review a fresh order preview" in result
    assert conversation.pending.confirmation_id == "replacement-preview"


def test_stale_browser_card_cannot_authorize_current_preview():
    old = preview("old-preview")
    new = preview("new-preview")
    conversation = Conversation(pending=new)
    request = ChatRequest(message="Confirm", action="confirm", preview_ref=old.reference)
    assert "Review a fresh order preview" in action_output(ChatTurn(conversation, request, "request"), "confirm")
    assert conversation.pending is new


def test_high_value_final_confirmation_must_follow_extra_approval():
    conversation = Conversation(pending=preview("high-total-preview", requires_extra_approval=True))
    turn = ChatTurn(conversation, ChatRequest(message="Confirm order"), "request")
    conversation.pending.approval_id = "later-approval"
    result = action_output(turn, "confirm")
    assert "AWAITING_EXTRA_APPROVAL" in result
    assert conversation.pending is not None


def test_model_context_excludes_private_fields_and_catalogue_descriptions():
    context = sanitize({
        "restaurant": {"id": "R001", "name": "Example", "description": "Private catalogue copy"},
        "confirmation_id": "private-confirmation",
        "approval_id": "private-approval",
        "delivery_address": "14 Example Road",
        "delivery_city": "Mumbai",
    }, model=True)
    assert context == {
        "restaurant": {"id": "R001", "name": "Example"},
        "delivery_city": "Mumbai",
    }


def test_native_function_responses_use_real_mcp_transport(monkeypatch, tmp_path):
    from contextlib import asynccontextmanager

    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from backend import agent
    from backend.database import Database
    from backend.main import create_app
    from evals.run import event_data, parse_sse

    database = Database(f"sqlite:///{tmp_path / 'genie-test.sqlite3'}")
    app = create_app(database)
    monkeypatch.setenv("GEMINI_API_KEY", "test-provider-key")
    called = []

    @asynccontextmanager
    async def local_sdk_transport(url, token):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            headers={"Authorization": f"Bearer {token}"},
        ) as transport:
            async with streamable_http_client(url, http_client=transport) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

    async def model_fixture(self, contents, declarations):
        allowed = {tool["name"] for tool in declarations}
        assert {"add_to_cart", "preview_order"}.issubset(allowed)
        assert "place_order" not in allowed
        previous_reply = contents[-1]["parts"][0].get("functionResponse")
        if not called:
            name, arguments = "add_to_cart", {"dish_id": "D0001", "quantity": 1}
        elif len(called) == 1:
            assert contents[-2]["parts"][0]["thoughtSignature"] == "provider-signature"
            assert previous_reply["id"] == "native-call-1"
            assert previous_reply["response"]["items"][0]["dish_id"] == "D0001"
            name, arguments = "preview_order", {}
        else:
            assert previous_reply["name"] == "preview_order"
            assert "confirmation_id" not in previous_reply["response"]
            return {"role": "model", "parts": [{"text": "Dosa is ready for review."}]}, {"totalTokenCount": 10}
        called.append(name)
        return {"role": "model", "parts": [{
            "thoughtSignature": "provider-signature",
            "functionCall": {"name": name, "args": arguments, "id": f"native-call-{len(called)}"},
        }]}, {"totalTokenCount": 10}

    monkeypatch.setattr(agent, "open_mcp", local_sdk_transport)
    monkeypatch.setattr(agent.Gemini, "generate", model_fixture)

    async def scenario():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                auth = await client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"})
                auth.raise_for_status()
                client.headers["Authorization"] = "Bearer " + auth.json()["token"]
                first = await client.post(
                    "/api/chat", json={"message": "Order a Mysore Masala Dosa", "conversation_id": "first"}
                )
                first.raise_for_status()
                events = list(parse_sse(first.text.splitlines()))
                assert event_data(events, "done")[0]["usage"]["totalTokenCount"] == 30
                assert event_data(events, "preview")[0]["items"][0]["dish_id"] == "D0001"
                assert (await client.get("/api/orders")).json() == []
                approval = await client.post(
                    "/api/chat",
                    json={"message": "Confirm order", "action": "confirm", "conversation_id": "first"},
                )
                approval.raise_for_status()
                result = event_data(list(parse_sse(approval.text.splitlines())), "order")
                assert len(result) == 1
                assert (await client.get("/api/orders")).json()[0]["order_id"] == result[0]["order_id"]

    asyncio.run(scenario())


def test_declining_a_pending_approval_has_a_deterministic_action():
    conversation = Conversation(pending=preview("pending"))
    turn = ChatTurn(conversation, ChatRequest(message="Nahi."), "request")
    assert turn.action() == "decline"


def test_explicit_hinglish_approval_requires_pending_preview():
    message = ChatRequest(message="Haan, order confirm karo.")
    assert ChatTurn(Conversation(), message, "empty").action() is None
    assert ChatTurn(Conversation(pending=preview("pending")), message, "ready").action() == "confirm"


def test_provider_context_keeps_small_grounded_results():
    from backend.agent import model_tool_result

    result = model_tool_result("search_restaurants", {"restaurants": [{
        "name": "Example", "open_hours": "10:00-20:00", "price_band": 1,
        "matching_dishes": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
    }]})
    assert result == {"restaurants": [{"name": "Example", "matching_dishes": [{"id": "A"}, {"id": "B"}]}]}


def test_gemini_retries_a_transient_response_before_returning_tool_call(monkeypatch):
    import httpx

    from backend.agent import Gemini

    calls = []

    async def delay(_):
        pass

    def provider(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"functionCall": {"name": "view_cart", "args": {}}}]}}],
            "usageMetadata": {"totalTokenCount": 12},
        })

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
            return await Gemini(http, "test-only", "gemini-3.5-flash-lite").generate([], [])

    monkeypatch.setattr("backend.agent.asyncio.sleep", delay)
    answer, usage = asyncio.run(check())
    assert len(calls) == 2
    assert answer["parts"][0]["functionCall"]["name"] == "view_cart"
    assert usage["totalTokenCount"] == 12


def test_empty_catalogue_search_has_model_guidance():
    from backend.agent import model_tool_result

    empty = model_tool_result("search_restaurants", {"restaurants": []})
    assert empty["restaurants"] == []
    assert "No catalogue items matched" in empty["message"]


def test_quota_retry_respects_short_delay_and_never_retries_a_daily_limit():
    import httpx

    from backend.agent import gemini_retry_delay

    short = httpx.Response(429, json={"error": {"details": [{"retryDelay": "2.5s"}]}})
    daily = httpx.Response(429, json={"error": {"details": [
        {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}]}, {"retryDelay": "2s"},
    ]}})
    assert gemini_retry_delay(short, 0) == 2.5
    assert gemini_retry_delay(short, 1) is None
    assert gemini_retry_delay(daily, 0) is None


def test_model_fallback_only_before_a_successful_generation():
    import httpx
    import pytest

    from backend.agent import Gemini, ProviderError

    async def scenario(fail_first):
        requests = []

        def http_reply(request):
            requests.append(request.url.path)
            if len(requests) == 2 - int(fail_first):
                return httpx.Response(429, json={"error": {"details": []}})
            return httpx.Response(200, json={
                "candidates": [{"content": {"parts": [{"text": "OK"}]}}],
            })

        async with httpx.AsyncClient(transport=httpx.MockTransport(http_reply)) as http:
            model = Gemini(http, "test-only", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
            await model.generate([], [])
            if fail_first:
                assert model.model == "gemini-3.1-flash-lite"
                assert len(requests) == 2
            else:
                with pytest.raises(ProviderError, match="quota"):
                    await model.generate([], [])
                assert all("gemini-3.5-flash-lite" in url for url in requests)

    asyncio.run(scenario(True))
    asyncio.run(scenario(False))
