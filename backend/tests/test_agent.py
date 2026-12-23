import asyncio

import pytest

from backend.agent import ChatRequest, ChatTurn, Conversation, Pending, sanitize
from backend.discovery import dietary_search


class UnusedClient:
    async def call_tool(self, name, arguments):
        raise AssertionError(f"No MCP call expected for {name}")


def test_gemini_records_one_transport_retry_with_bounded_read_time(monkeypatch):
    import httpx
    from backend.agent import Gemini

    calls = []

    def provider(request):
        calls.append(request.extensions["timeout"]["read"])
        if len(calls) == 1:
            raise httpx.ReadTimeout("fixture", request=request)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Done"}]}}]})

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as http:
            model = Gemini(http, "test-only", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
            await model.generate([], [])
            assert model.model == "gemini-3.5-flash-lite"
            assert model.requests == 2
            assert model.retries == model.transport_retries == 1

    async def no_delay(_):
        pass

    monkeypatch.setattr("backend.agent.asyncio.sleep", no_delay)
    asyncio.run(check())
    assert calls == [13, 16]


@pytest.mark.parametrize(("message", "expected"), [
    ("Suggest a vegetarian meal in Chennai without dairy under ₹300",
     {"diet": "veg", "city": "Chennai", "allergens": ["dairy"], "budget": 300}),
    ("Mujhe Pune mein Jain khana chahiye bina soya aur peanut",
     {"diet": "jain", "city": "Pune", "allergens": ["peanut", "soy"]}),
    ("Are there eggetarian lunch options in Delhi under Rs. 550, dairy-free?",
     {"diet": "eggetarian", "city": "Delhi", "allergens": ["dairy"], "meal_period": "lunch", "budget": 550}),
    ("Find meals around Bombay without shellfish and peanuts, up to 600",
     {"city": "Mumbai", "allergens": ["peanut", "shellfish"], "budget": 600}),
    ("Recommend non-veg options in New Delhi, without nuts or soy",
     {"diet": "nonveg", "city": "Delhi", "allergens": ["peanut", "soy", "tree_nut"]}),
    ("Show South Indian vegetarian breakfast in Delhi under 500 rupees without dairy",
     {"diet": "veg", "city": "Delhi", "allergens": ["dairy"], "meal_period": "breakfast",
      "cuisine": "South Indian", "budget": 500}),
    ("Mujhe Mumbai mein street food chahiye bina shellfish aur soya",
     {"city": "Mumbai", "allergens": ["shellfish", "soy"], "cuisine": "Street Food"}),
])
def test_complete_dietary_discovery_preserves_filters(message, expected):
    search = dietary_search(message)
    assert search is not None
    assert search.model_dump(exclude_defaults=True, exclude={"limit"}) == expected


@pytest.mark.parametrize("message", [
    "Something nice", "Make it two", "Replace it with vegetarian food",
    "Add a vegetarian lunch without dairy", "Is this dish gluten-free?",
    "Jain or non-veg options", "Not vegetarian", "A gluten-free paneer dosa",
    "Vegetarian, allergic to peanuts and sesame", "Option for two without peanuts",
    "Find gluten-free food between 250 and 400",
    "Find vegetarian North Indian or Chinese meals", "Order Chinese food without soy",
    "Show vegetarian food but not North Indian", "Get me a gluten-free vegetable biryani",
])
def test_partial_or_non_discovery_text_stays_with_the_model(message):
    assert dietary_search(message) is None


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
            raise AssertionError("A successful preview needs no additional Gemini request")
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
                assert event_data(events, "done")[0]["usage"]["totalTokenCount"] == 20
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


def test_mid_turn_quota_error_routes_the_next_turn_away_from_that_model():
    import httpx
    import pytest

    from backend.agent import Gemini, ProviderError

    async def scenario():
        models = []
        cooling = {}

        def respond(request):
            model = request.url.path.split("/")[-1].split(":")[0]
            models.append(model)
            if len(models) == 2:
                return httpx.Response(429)
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Done"}]}}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            primary, fallback = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"
            active = Gemini(http, "test-only", primary, fallback, cooling)
            await active.generate([], [])
            with pytest.raises(ProviderError, match="quota"):
                await active.generate([], [])
            new_turn = Gemini(http, "test-only", primary, fallback, cooling)
            await new_turn.generate([], [])
            assert models == [primary, primary, fallback]
            assert (active.requests, active.quota_responses) == (2, 1)

    asyncio.run(scenario())


def test_compact_schema_preserves_required_fields_defs_bounds_and_a_property_named_title():
    from backend.agent import compact_schema

    original = {
        "type": "object", "title": "fixture", "required": ["title"], "additionalProperties": False,
        "properties": {"title": {"type": "string", "title": "Label", "minLength": 1},
                       "count": {"anyOf": [{"$ref": "#/$defs/Count"}, {"type": "null"}], "default": 1}},
        "$defs": {"Count": {"type": "integer", "minimum": 1, "title": "Count"}},
    }
    compact = compact_schema(original)
    assert "title" not in compact and compact["properties"]["title"]["minLength"] == 1
    assert compact["required"] == ["title"] and compact["additionalProperties"] is False
    assert compact["properties"]["count"]["anyOf"][0]["$ref"] == "#/$defs/Count"
    assert compact["$defs"]["Count"]["minimum"] == 1


def test_search_constraints_survive_a_repeated_search_and_missing_cart_arguments():
    import json
    from types import SimpleNamespace

    mcp_calls = []
    model_calls = iter([
        ("search_restaurants", {"diet": "jain", "allergens": ["soya"], "budget": 390, "max_eta_minutes": 26}),
        ("search_restaurants", {"diet": "jain", "allergens": ["soya"], "budget": 390, "max_eta_minutes": 26}),
        ("search_restaurants", {"budget": 500}),
        ("add_to_cart", {"dish_id": "example-1", "quantity": 2, "constraints": {"budget": 450}}),
        ("preview_order", {}),
    ])

    class Client:
        async def list_tools(self):
            return SimpleNamespace(tools=[
                SimpleNamespace(name=name, description="", inputSchema={})
                for name in ("search_restaurants", "add_to_cart", "preview_order")
            ])

        async def call_tool(self, name, arguments):
            mcp_calls.append((name, arguments))
            payloads = {
                "search_restaurants": {"restaurants": [{"matching_dishes": [{"id": "EXAMPLE-1"}]}]},
                "add_to_cart": {"items": [{"dish_id": "EXAMPLE-1", "quantity": 2}], "total": 380},
                "preview_order": {"confirmation_id": "opaque", "total": 380},
            }
            return SimpleNamespace(isError=False, structuredContent=payloads[name])

    class Model:
        model = "fixture"

        async def generate(self, contents, declarations):
            name, args = next(model_calls)
            return {"parts": [{"functionCall": {"name": name, "args": args}}]}, {}

    async def scenario():
        turn = ChatTurn(
            Conversation(), ChatRequest(message="Mujhe do Jain snacks chahiye, bina soya; ₹390 aur 26 min"), "example",
        )
        return [event async for event in turn.model_turn(Client(), Model())]

    events = asyncio.run(scenario())
    assert [name for name, _ in mcp_calls] == ["search_restaurants", "search_restaurants", "add_to_cart", "preview_order"]
    [constraints] = [args["constraints"] for name, args in mcp_calls if name == "add_to_cart"]
    assert constraints["diet"] == "jain" and constraints["allergens"] == ["soy"]
    assert constraints["budget"] == 390 and constraints["max_eta_minutes"] == 26
    reply = next(event for event in events if event.startswith("event: message"))
    assert "Review karke" in json.loads(reply.split("data: ", 1)[1])["text"]
