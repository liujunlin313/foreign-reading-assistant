import pytest
from fastapi.testclient import TestClient


def test_demo_homepage_is_served(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    with TestClient(main.app) as client:
        response = client.get("/")
        workspace = client.get("/assets/workspace.js")
    assert response.status_code == 200
    assert "知阅 LinguaFlow" in response.text
    assert 'src="/assets/workspace.js"' in response.text
    assert workspace.status_code == 200 and "/assistant/ask" in workspace.text
    assert "importArticle" in response.text


def test_long_article_chunking_preserves_text_and_order():
    from app.services.analysis import chunk_paragraphs
    paragraphs = [
        "First paragraph explains the research question.",
        "Second paragraph describes the method and evidence.",
        "Third paragraph presents the conclusion.",
    ]
    chunks = chunk_paragraphs(paragraphs, max_chars=65)
    joined = "\\n\\n".join(chunks)
    for paragraph in paragraphs:
        assert paragraph in joined
    assert joined.index(paragraphs[0]) < joined.index(paragraphs[1]) < joined.index(paragraphs[2])
    assert len(chunks) >= 2


def test_long_single_paragraph_is_split_without_loss():
    from app.services.analysis import chunk_paragraphs
    text = " ".join([f"Sentence number {i} contains useful evidence." for i in range(1, 15)])
    chunks = chunk_paragraphs([text], max_chars=100)
    joined = " ".join(chunks)
    for i in range(1, 15):
        assert f"Sentence number {i}" in joined


@pytest.mark.asyncio
async def test_agent_orchestrator_runs_python_tool_then_returns_answer(db):
    import json
    from pydantic import BaseModel, Field
    from app.agent.tools import Tool, ToolRegistry
    from app.agent.orchestrator import AgentOrchestrator
    from app.models.entities import User, AgentTask, AgentStep
    from sqlalchemy import select

    class Args(BaseModel):
        query: str = Field(min_length=1)

    calls = []
    registry = ToolRegistry()
    registry.register(Tool("lookup_article", "读取测试文章", Args,
                           lambda query: {"title": "Demo Article", "query": query, "source": "sqlite-test"}))

    class FakeDeepSeek:
        def __init__(self):
            self.round = 0
        async def chat(self, messages, tools=None):
            self.round += 1
            if self.round == 1:
                return {"choices": [{"message": {
                    "role": "assistant",
                    "tool_calls": [{
                        "id": "call-demo-1",
                        "type": "function",
                        "function": {"name": "lookup_article", "arguments": json.dumps({"query": "sleep"})}
                    }]
                }}]}
            return {"choices": [{"message": {"role": "assistant", "content": "已读取 Demo Article。"}}]}

    db.add(User(id="local-user", username="local"))
    db.commit()
    task = AgentTask(user_id="local-user", user_input="查找 sleep 文章")
    db.add(task)
    db.commit()
    db.refresh(task)

    result = await AgentOrchestrator(FakeDeepSeek(), registry, db, task).run(task.user_input)
    assert result["status"] == "completed"
    assert "Demo Article" in result["answer"]
    step = db.scalar(select(AgentStep).where(AgentStep.task_id == task.id))
    assert step is not None
    assert step.tool_name == "lookup_article"
    assert step.status == "completed"
    assert step.output_json["data"]["source"] == "sqlite-test"


@pytest.mark.asyncio
async def test_agent_accepts_changed_learning_requirement(db):
    from app.agent.orchestrator import AgentOrchestrator
    from app.agent.tools import ToolRegistry
    from app.models.entities import User, AgentTask

    class FakeDeepSeek:
        async def chat(self, messages, tools=None):
            user_message = messages[-1]["content"]
            assert "CET-6" in user_message
            return {"choices": [{"message": {"role": "assistant", "content": "已按 CET-6 学习者水平调整摘要，并突出重点词汇。"}}]}

    db.add(User(id="local-user", username="local"))
    db.commit()
    task = AgentTask(user_id="local-user", user_input="请将摘要调整为 CET-6 学习者版本")
    db.add(task)
    db.commit()
    result = await AgentOrchestrator(FakeDeepSeek(), ToolRegistry(), db, task).run(task.user_input)
    assert result["status"] == "completed"
    assert "CET-6" in result["answer"]


def test_missing_article_search_returns_empty_instead_of_fabricating(db):
    from app.agent.service_stubs import build_services
    services = build_services(db)
    result = services["search_articles"]("topic-that-does-not-exist")
    assert result["total"] == 0
    assert result["articles"] == []


def test_homepage_contains_markdown_reader_and_single_message_flow(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    with TestClient(main.app) as client:
        html = client.get("/").text
        workspace = client.get("/assets/workspace.js").text
        display = client.get("/assets/assistant-display.js").text
    assert "function renderMarkdown" in html
    assert "function openReader" in html
    assert html.count('id="fontSize"') == 1 and "changeFont(" not in html
    assert "setFont" in html and "setColor" in html
    assert workspace.count("await answerWithCitations(result,position);") == 1
    assert "result.citations" in workspace and "LinguaReader.open(ref)" in workspace
    assert "LinguaChat.reveal(body,result.answer" in workspace
    assert "template.innerHTML = renderMarkdown(markdown)" in display
    assert "openReader(answer)" in workspace
    assert "get_steps" not in workspace
