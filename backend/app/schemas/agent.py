"""约定助手任务的创建、确认和步骤查询使用的请求及响应格式。"""

from pydantic import BaseModel, Field
from typing import Any, Literal

class AgentTaskCreate(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    context: dict[str, Any] = {}

class AgentTaskAccepted(BaseModel):
    task_id: str
    status: str
    message: str

class AgentRespond(BaseModel):
    message: str = Field(min_length=1)

class AgentConfirm(BaseModel):
    approved: bool
    confirmation_token: str | None = None

class AgentTaskRead(BaseModel):
    task_id: str
    status: Literal["pending", "planning", "running", "needs_input", "validating", "completed", "partial", "failed", "cancelled"]
    intent: str | None = None
    plan: dict[str, Any] = {}
    result: dict[str, Any] | None = None
    error: str | None = None

class AgentStepRead(BaseModel):
    step_index: int
    tool_name: str
    status: str
    summary: str | None = None
