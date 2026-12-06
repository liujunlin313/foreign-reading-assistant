"""把注册的工具暴露给模型，并在执行前校验参数与调用所需的确认状态。"""

from dataclasses import dataclass
from typing import Any, Callable
import inspect
from pydantic import BaseModel, ValidationError

@dataclass
class Tool:
    name: str
    description: str
    parameters: type[BaseModel]
    handler: Callable[..., Any]
    side_effect: bool = False
    requires_confirmation: bool = False
    def deepseek_schema(self) -> dict:
        schema=self.parameters.model_json_schema()
        schema.setdefault('additionalProperties', False)
        return {'type':'function','function':{'name':self.name,'description':self.description,'parameters':schema}}

class ToolRegistry:
    def __init__(self): self._tools: dict[str,Tool]={}
    def register(self, tool: Tool):
        if tool.name in self._tools: raise ValueError(f'duplicate tool: {tool.name}')
        self._tools[tool.name]=tool
    def get(self,name:str)->Tool:
        if name not in self._tools: raise KeyError(f'tool not allowlisted: {name}')
        return self._tools[name]
    def schemas(self)->list[dict]: return [x.deepseek_schema() for x in self._tools.values()]
    def names(self)->list[str]: return list(self._tools)

class ToolExecutor:
    def __init__(self,registry:ToolRegistry): self.registry=registry
    async def execute(self,name:str,raw_arguments:dict,*,approved:bool=False)->dict:
        try:
            tool=self.registry.get(name)
            args=tool.parameters.model_validate(raw_arguments)
            if tool.requires_confirmation and not approved:
                return {'success':False,'tool_name':name,'data':None,'error':{'code':'CONFIRMATION_REQUIRED','message':'该操作需要用户确认'},'metadata':{'retryable':False,'requires_confirmation':True}}
            result=tool.handler(**args.model_dump())
            if inspect.isawaitable(result): result=await result
            return {'success':True,'tool_name':name,'data':result,'error':None,'metadata':{'retryable':False}}
        except KeyError as exc:
            return {'success':False,'tool_name':name,'data':None,'error':{'code':'TOOL_NOT_ALLOWED','message':str(exc)},'metadata':{'retryable':False}}
        except ValidationError as exc:
            return {'success':False,'tool_name':name,'data':None,'error':{'code':'INVALID_TOOL_ARGUMENTS','message':exc.errors(include_url=False)},'metadata':{'retryable':False}}
        except Exception as exc:
            return {'success':False,'tool_name':name,'data':None,'error':{'code':'TOOL_EXECUTION_FAILED','message':str(exc)},'metadata':{'retryable':bool(getattr(exc,'retryable',False))}}
