import pytest
from pydantic import BaseModel, Field
from app.agent.tools import Tool, ToolRegistry, ToolExecutor

class Args(BaseModel):
    count: int = Field(ge=1, le=3)

@pytest.mark.asyncio
async def test_registry_and_execution():
    registry=ToolRegistry(); registry.register(Tool("sample","test",Args,lambda count:{"count":count}))
    result=await ToolExecutor(registry).execute("sample",{"count":2})
    assert result["success"] is True and result["data"]["count"]==2

@pytest.mark.asyncio
async def test_invalid_arguments_are_rejected():
    registry=ToolRegistry(); registry.register(Tool("sample","test",Args,lambda count:{"count":count}))
    result=await ToolExecutor(registry).execute("sample",{"count":9})
    assert result["success"] is False and result["error"]["code"]=="INVALID_TOOL_ARGUMENTS"

@pytest.mark.asyncio
async def test_unregistered_tool_is_rejected():
    result=await ToolExecutor(ToolRegistry()).execute("drop_database",{})
    assert result["success"] is False and result["error"]["code"]=="TOOL_NOT_ALLOWED"

@pytest.mark.asyncio
async def test_side_effect_requires_confirmation():
    registry=ToolRegistry(); registry.register(Tool("write","write",Args,lambda count:{"ok":True},side_effect=True,requires_confirmation=True))
    result=await ToolExecutor(registry).execute("write",{"count":1})
    assert result["error"]["code"]=="CONFIRMATION_REQUIRED"
