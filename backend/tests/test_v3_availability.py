"""A model that cannot answer says so, in words, before and during a chat: no credit, a refused key, a dropped
model, a daily limit. The chat moves to a model that can answer at once, without retries or trimming the chat."""
import asyncio

from app import config
from app.agent import availability, llm, runs


def models():
    a = {"key": "avail:a", "id": "a", "label": "Model A", "url": "http://a", "api_key": "k", "vision": False, "context": 128000}
    b = {"key": "avail:b", "id": "b", "label": "Model B", "url": "http://b", "api_key": "k", "vision": False, "context": 128000}
    for model in (a, b):
        availability.clear(model["key"])
        llm.COOLDOWNS.pop(model["key"], None)
        llm.HEALTH.pop(model["key"], None)
    return a, b


def answer(text="ok"):
    return {"content": text, "reasoning": "", "tool_calls": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cached_tokens": 0}, "finish": "stop"}


def test_provider_errors_are_sorted_into_reasons():
    cases = {
        'HTTP 402: {"error":{"message":"Insufficient credits. Add more using https://openrouter.ai/credits","code":402}}': "no_credit",
        'HTTP 400: {"type":"error","error":{"type":"invalid_request_error","message":"Your credit balance is too low to access the Anthropic API."}}': "no_credit",
        'HTTP 429: {"error":{"message":"You exceeded your current quota, please check your plan and billing details.","type":"insufficient_quota"}}': "no_credit",
        'HTTP 400: [{"error":{"code":400,"message":"API key not valid. Please pass a valid API key.","status":"INVALID_ARGUMENT"}}]': "bad_key",
        'HTTP 401: {"error":{"message":"User not found.","code":401}}': "bad_key",
        'HTTP 404: {"error":{"message":"No endpoints found for anthropic/claude-x.","code":404}}': "not_found",
        'HTTP 400: {"error":{"message":"The model `gpt-9` does not exist or you do not have access to it."}}': "not_found",
        'HTTP 403: {"error":{"message":"This model is not available in your region."}}': "region",
        'HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day"}}': "daily_limit",
        'HTTP 429: {"error":{"message":"Quota exceeded for metric generate_content_free_tier_requests","status":"RESOURCE_EXHAUSTED"}}': "daily_limit",
        'HTTP 429: {"error":{"message":"Rate limit reached, please slow down"}}': "rate_limited",
        "HTTP 503: upstream overloaded": "down",
        "Connection problem: ConnectError": "down",
        'HTTP 400: {"error":{"message":"messages.3: tool_use ids must be unique"}}': "",
        "HTTP 413: request too large": "",
    }
    for text, code in cases.items():
        assert availability.classify(text) == code, text
    assert availability.affordable('HTTP 402: This request requires more credits, or fewer max_tokens. You requested up to 16000 tokens, but can only afford 3046.') == 3046


def test_no_credit_moves_on_at_once_and_is_shown(monkeypatch):
    a, b = models()
    monkeypatch.setattr(config, "MODELS", [a, b])
    monkeypatch.setattr(config, "FAILOVER", True)
    calls = []

    async def fake_once(model, body, on_delta, streamed, stop_flag, first_wait=None):
        calls.append(model["key"])
        if model["key"] == "avail:a":
            raise llm.ModelError('HTTP 400: {"error":{"message":"Your credit balance is too low to access the Anthropic API."}}')
        return answer("from b")

    monkeypatch.setattr(llm, "stream_once", fake_once)
    notes = []

    async def on_delta(kind, data):
        if kind == "switch":
            notes.append(data)

    result = asyncio.run(llm.stream_chat(a, [{"role": "user", "content": "hi"}], on_delta=on_delta))
    assert result["content"] == "from b" and result["model_key"] == "avail:b"
    # One try on A: an account problem is never retried, trimmed or bisected.
    assert calls == ["avail:a", "avail:b"]
    assert notes and "no credit" in notes[0]["reason"] and notes[0]["label"] == "Model B"
    shown = {item["key"]: item for item in config.public_models()}
    assert shown["avail:a"]["available"] is False and shown["avail:a"]["unavailable"] == "no_credit"
    assert shown["avail:a"]["unavailable_label"] == "No credit"
    assert shown["avail:b"]["available"] is True
    # The next chat goes straight to the model that can answer.
    calls.clear()
    asyncio.run(llm.stream_chat(a, [{"role": "user", "content": "again"}]))
    assert calls == ["avail:b"]


def test_a_good_answer_clears_the_reason(monkeypatch):
    a, b = models()
    availability.mark("avail:a", "daily_limit", "HTTP 429: per day")
    assert availability.public("avail:a")["available"] is False
    monkeypatch.setattr(config, "MODELS", [a, b])
    monkeypatch.setattr(config, "FAILOVER", False)

    async def fake_once(model, body, on_delta, streamed, stop_flag, first_wait=None):
        return answer()

    monkeypatch.setattr(llm, "stream_once", fake_once)
    asyncio.run(llm.stream_chat(a, [{"role": "user", "content": "hi"}]))
    assert availability.public("avail:a")["available"] is True


def test_low_credit_answers_shorter_instead_of_failing(monkeypatch):
    a, b = models()
    monkeypatch.setattr(config, "MODELS", [a, b])
    monkeypatch.setattr(config, "FAILOVER", True)
    asked = []

    async def fake_once(model, body, on_delta, streamed, stop_flag, first_wait=None):
        asked.append((model["key"], body["max_tokens"]))
        if body["max_tokens"] > 3046:
            raise llm.ModelError("HTTP 402: This request requires more credits, or fewer max_tokens. You requested up to 16000 tokens, but can only afford 3046.")
        return answer("short")

    monkeypatch.setattr(llm, "stream_once", fake_once)
    result = asyncio.run(llm.stream_chat(a, [{"role": "user", "content": "hi"}], max_tokens=16000))
    assert result["content"] == "short" and result["model_key"] == "avail:a"
    assert asked[-1] == ("avail:a", 2741)
    assert availability.public("avail:a")["available"] is True


def test_error_text_names_the_reason():
    text = runs.friendly_error("HTTP 402: Insufficient credits", {"key": "x", "label": "Claude Opus"})
    assert text.startswith("Claude Opus is not available: the provider account has no credit left.")
    own = runs.friendly_error("HTTP 401: Incorrect API key provided", {"key": "own:1", "label": "My GPT", "own": True})
    assert "your own API key" in own


def test_probe_records_both_ways(monkeypatch):
    a, b = models()

    class Reply:
        def __init__(self, status, text):
            self.status_code = status
            self.text = text

    class Client:
        replies = []

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return Client.replies.pop(0)

    monkeypatch.setattr(availability.httpx, "AsyncClient", Client)
    Client.replies = [Reply(402, '{"error":{"message":"Insufficient credits"}}')]
    ok, code, detail = asyncio.run(availability.probe(a))
    assert not ok and code == "no_credit" and not availability.public("avail:a")["available"]
    Client.replies = [Reply(200, '{"choices":[]}')]
    ok, code, detail = asyncio.run(availability.probe(a))
    assert ok and availability.public("avail:a")["available"]


def test_agent_knows_its_abilities_and_which_models_answer(monkeypatch):
    from app.agent import appmap
    a, b = models()
    monkeypatch.setattr(config, "MODELS", [a, b])
    availability.mark("avail:a", "no_credit", "HTTP 402")
    text, links = appmap.answer("", "abilities")
    for word in ("research", "Design canvas", "game-godot", "SERVER_HOST", "every 3 hours", "/app/automations"):
        assert word in text, word
    assert "Model A (no credit)" in text and "Model B" not in text.split("cannot answer right now")[1]
    assert any(link["path"] == "/app/settings/secrets" for link in links)
    whole, _ = appmap.answer("", "all")
    assert "Design canvas" in whole and "Model A (no credit)" in whole
    availability.clear("avail:a")
