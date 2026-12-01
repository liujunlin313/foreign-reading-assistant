import pytest
from pydantic import BaseModel, Field
from app.agent.tools import Tool, ToolRegistry, ToolExecutor

class Args(BaseModel): value:int=Field(ge=1)

def test_schema_is_deepseek_function_schema():
    r=ToolRegistry(); r.register(Tool('x','desc',Args,lambda value:value))
    schema=r.schemas()[0]
    assert schema['type']=='function' and schema['function']['name']=='x'
    assert 'value' in schema['function']['parameters']['properties']

@pytest.mark.asyncio
async def test_executor_supports_async_handler():
    async def handler(value): return {'value':value}
    r=ToolRegistry(); r.register(Tool('async_tool','async',Args,handler))
    result=await ToolExecutor(r).execute('async_tool',{'value':7})
    assert result['success'] and result['data']['value']==7

@pytest.mark.asyncio
async def test_confirmation_gate_prevents_side_effect():
    called=[]
    r=ToolRegistry(); r.register(Tool('write','write',Args,lambda value:called.append(value),side_effect=True,requires_confirmation=True))
    blocked=await ToolExecutor(r).execute('write',{'value':1})
    assert blocked['error']['code']=='CONFIRMATION_REQUIRED' and called==[]
    allowed=await ToolExecutor(r).execute('write',{'value':2},approved=True)
    assert allowed['success'] and called==[2]


def test_single_message_contains_answer_and_execution_footer(db):
    from app.api.agent_routes import _single_message
    from app.models.entities import User, AgentTask, AgentStep
    db.add(User(id="local-user", username="local"))
    db.commit()
    task = AgentTask(user_id="local-user", user_input="总结文章", status="completed")
    db.add(task)
    db.commit()
    db.refresh(task)
    db.add(AgentStep(task_id=task.id, step_index=0, tool_name="get_article_content",
                     input_json={}, output_json={}, status="completed", duration_ms=10))
    db.commit()
    message = _single_message(db, task, "**文章总结**")
    assert message.startswith("**文章总结**")
    assert message.count("任务状态：") == 1
    assert f"任务 ID：{task.id}" in message
    assert "get_article_content — completed" in message
