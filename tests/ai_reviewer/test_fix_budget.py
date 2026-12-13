from langchain_openai import ChatOpenAI

from jumper_extension.adapters.ai_reviewer.agent import nodes
from jumper_extension.config.loader import load_config


def _llm():
    return ChatOpenAI(base_url="http://localhost:1/v1", api_key="x", model="m", max_tokens=16000)


def test_fix_uses_its_own_budget_when_set(monkeypatch):
    monkeypatch.setattr(load_config().ai.llm, "fix_max_tokens", 8000)
    llm = _llm()

    capped = nodes._with_fix_budget(llm)

    assert capped.max_tokens == 8000
    assert llm.max_tokens == 16000


def test_fix_keeps_the_client_when_unset(monkeypatch):
    monkeypatch.setattr(load_config().ai.llm, "fix_max_tokens", None)
    llm = _llm()

    assert nodes._with_fix_budget(llm) is llm
