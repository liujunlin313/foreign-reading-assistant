"""DeepSeek OpenAI-compatible chat-completions adapter."""
import httpx
from app.core.config import settings
from app.services.ai_meter import model_call

class DeepSeekError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False, status_code: int | None = None):
        super().__init__(message); self.retryable=retryable; self.status_code=status_code

class DeepSeekClient:
    def __init__(self, api_key=None, base_url=None, model=None, timeout=None):
        self.api_key = settings.deepseek_api_key if api_key is None else api_key
        self.base_url = (base_url or settings.deepseek_base_url).rstrip('/')
        self.model = model or settings.deepseek_model
        self.timeout = timeout or settings.deepseek_timeout

    async def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        if not self.api_key: raise DeepSeekError('DEEPSEEK_API_KEY 未配置')
        with model_call(self.model) as report:
            data = await self._complete(messages, tools)
            report["usage"] = data.get("usage")
            return data

    async def _complete(self, messages, tools):
        payload = {'model': self.model, 'messages': messages, 'stream': False}
        if tools:
            payload.update({'tools': tools, 'tool_choice': 'auto'})
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.base_url + '/chat/completions',
                    headers={'Authorization': 'Bearer ' + self.api_key}, json=payload)
                if response.status_code >= 400:
                    retryable = response.status_code in (408, 409, 429, 500, 502, 503, 504)
                    # Do not leak provider response bodies, which may contain sensitive data.
                    raise DeepSeekError(f'DeepSeek API 返回 HTTP {response.status_code}', retryable=retryable, status_code=response.status_code)
                data=response.json()
                if not data.get('choices'): raise DeepSeekError('DeepSeek 返回内容缺少 choices')
                return data
        except httpx.TimeoutException as exc:
            raise DeepSeekError('DeepSeek 请求超时', retryable=True) from exc
        except httpx.NetworkError as exc:
            raise DeepSeekError('DeepSeek 网络连接失败', retryable=True) from exc
