"""接收助手提问和任务操作，向读者返回任务步骤与可显示的回复。"""

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.database import get_db
from app.core.config import settings
from app.core.identity import current_user_id
from app.models.entities import User, AgentTask, AgentStep
from app.schemas.agent import AgentTaskCreate, AgentTaskAccepted, AgentTaskRead, AgentConfirm
from app.agent.definitions import build_registry
from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.agent.orchestrator import AgentOrchestrator
from app.agent.service_stubs import build_services
from app.api.context_ai import Passage, Question, explain
from app.services.practice_recommendation import recommend_article, requested_band
from app.services import ai_meter

router=APIRouter()
CHAT_DEADLINE = 45


class AssistantQuestion(BaseModel):
    message: str = Field(min_length=1, max_length=800)
    passage: Passage | None = None


@router.post("/assistant/ask")
async def ask(payload: AssistantQuestion, db: Session = Depends(get_db)):
    ai_meter.note(question=payload.message)
    if payload.passage:
        ai_meter.note(title=payload.passage.title, kind=payload.passage.kind, material_id=payload.passage.id,
                      section=payload.passage.section, block_no=payload.passage.block_no)
    target = requested_band(payload.message)
    if target is not None:
        return ai_meter.answered(recommend_article(db, current_user_id(), target))
    if payload.passage:
        question = Question(**payload.passage.model_dump(), question=payload.message)
        try:
            return await asyncio.wait_for(explain(question, db), timeout=CHAT_DEADLINE)
        except TimeoutError as exc:
            raise HTTPException(504, "本次讲解超时，可以重新发送问题。") from exc
    task = await create_task(AgentTaskCreate(message=payload.message), db)
    return ai_meter.answered({"mode": "agent", "status": task.status, "answer": task.message})
def _ensure_user(db):
    user=db.get(User,current_user_id())
    if not user:
        user=User(id=current_user_id(),username='local'); db.add(user); db.commit()
    return user
def _get_task(db,task_id):
    task=db.scalar(select(AgentTask).where(AgentTask.id==task_id,AgentTask.user_id==current_user_id()))
    if not task: raise HTTPException(404,'任务不存在')
    return task
def _orchestrator(db,task):
    client=DeepSeekClient(); return AgentOrchestrator(client,build_registry(build_services(db,client)),db,task,settings.deepseek_max_tool_rounds)

def _single_message(db, task, answer):
    """Combine answer and execution trace into one user-facing message."""
    rows=db.scalars(select(AgentStep).where(AgentStep.task_id==task.id).order_by(AgentStep.step_index)).all()
    if rows:
        tools='\n'.join(f"{row.tool_name} — {row.status}" for row in rows)
    else:
        tools='无（未调用外部工具）'
    body=(answer or '').strip()
    footer=(f"---\n任务状态：{task.status}\n任务 ID：{task.id}\n实际执行工具：\n{tools}")
    return (body+'\n\n' if body else '')+footer

@router.post('/agent/tasks',response_model=AgentTaskAccepted,status_code=202)
async def create_task(payload:AgentTaskCreate,db:Session=Depends(get_db)):
    ai_meter.note(question=payload.message)
    _ensure_user(db)
    if not settings.deepseek_api_key: raise HTTPException(503,'DeepSeek API 未配置，请在 backend/.env 设置 DEEPSEEK_API_KEY')
    task=AgentTask(user_id=current_user_id(),user_input=payload.message,status='planning'); db.add(task); db.commit(); db.refresh(task)
    try:
        result=await asyncio.wait_for(_orchestrator(db,task).run(payload.message,payload.context), CHAT_DEADLINE)
        db.refresh(task)
        message = _single_message(db,task,result.get('answer','任务已接收'))
        ai_meter.note(mode="agent", answer=message)
        return AgentTaskAccepted(task_id=task.id,status=result['status'],message=message)
    except TimeoutError as exc:
        task.status='failed'; task.error_message='本次回答超时，可以重新发送问题。'; db.commit()
        raise HTTPException(504, task.error_message) from exc
    except Exception as exc:
        task.status='failed'; task.error_message=str(exc); db.commit()
        if isinstance(exc,DeepSeekError): raise HTTPException(503,str(exc))
        raise HTTPException(500,'Agent 执行失败：'+str(exc))

@router.get('/agent/tasks/{task_id}',response_model=AgentTaskRead)
def get_task(task_id:str,db:Session=Depends(get_db)):
    t=_get_task(db,task_id); return AgentTaskRead(task_id=t.id,status=t.status,intent=t.intent,plan=t.task_plan,result=t.final_result,error=t.error_message)

@router.get('/agent/tasks/{task_id}/steps')
def get_steps(task_id:str,db:Session=Depends(get_db)):
    t=_get_task(db,task_id); rows=db.scalars(select(AgentStep).where(AgentStep.task_id==t.id).order_by(AgentStep.step_index)).all()
    return {'task_id':t.id,'steps':[{'step_index':x.step_index,'tool_name':x.tool_name,'input':x.input_json,'output':x.output_json,'status':x.status,'duration_ms':x.duration_ms,'error':x.error_message} for x in rows]}

@router.post('/agent/tasks/{task_id}/confirm')
async def confirm_task(task_id:str,payload:AgentConfirm,db:Session=Depends(get_db)):
    t=_get_task(db,task_id)
    if t.status!='needs_input': raise HTTPException(409,'任务当前不处于等待确认状态')
    try: return await _orchestrator(db,t).resume_approved(payload.approved)
    except Exception as exc: t.status='failed'; t.error_message=str(exc); db.commit(); raise HTTPException(500,'恢复任务失败：'+str(exc))
