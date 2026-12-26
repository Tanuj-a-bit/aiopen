import asyncio

import httpx
from openai import RateLimitError

import agent


def fake_llm(fail_keys):
    class Stream:
        def __aiter__(self):
            async def chunks():
                delta = type("D", (), {"content": "hi", "tool_calls": None})()
                yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": delta})()]})()
            return chunks()

    class Client:
        def __init__(self, api_key, **_):
            async def create(**_):
                if api_key in fail_keys:
                    res = httpx.Response(429, request=httpx.Request("POST", "http://x"))
                    raise RateLimitError("limit", response=res, body=None)
                return Stream()
            completions = type("Co", (), {"create": staticmethod(create)})
            self.chat = type("Ct", (), {"completions": completions})
    return Client


def run(monkeypatch, fail_keys):
    for env in ("LLM_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEYS"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "o")
    monkeypatch.setenv("GROQ_API_KEY", "q")
    monkeypatch.setattr(agent, "AsyncOpenAI", fake_llm(fail_keys))

    async def collect():
        return [e async for e in agent.stream_chat(1, [{"role": "user", "content": "hello"}])]
    events = asyncio.run(collect())
    assert events[-1]["type"] == "done"
    return "".join(e["text"] for e in events if e["type"] == "token")


def test_falls_back_to_next_key(monkeypatch):
    assert run(monkeypatch, {"q"}) == "hi"


def test_all_providers_limited_gives_message(monkeypatch):
    assert "usage limit" in run(monkeypatch, {"q", "o"})


def test_groq_stays_primary_when_other_keys_exist(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("GROQ_API_KEYS", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("GROQ_API_KEY", "q")
    assert agent.resolve_llm_config()[::2] == ("q", "openai/gpt-oss-120b")


def test_rotates_across_multiple_groq_keys(monkeypatch):
    for env in ("LLM_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv("GROQ_API_KEYS", "q1,q2")
    monkeypatch.setenv("GROQ_API_KEY", "q1")
    monkeypatch.setattr(agent, "AsyncOpenAI", fake_llm({"q1"}))

    async def collect():
        return [e async for e in agent.stream_chat(1, [{"role": "user", "content": "hello"}])]
    events = asyncio.run(collect())
    assert "".join(e["text"] for e in events if e["type"] == "token") == "hi"
