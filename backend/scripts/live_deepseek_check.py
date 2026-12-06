"""Make one real DeepSeek request. Never prints the API key or request headers."""

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio
import time
from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.core.config import settings

async def main():
    if not settings.deepseek_api_key.strip():
        raise SystemExit("SKIP/NOT CONFIGURED: set DEEPSEEK_API_KEY in backend/.env")
    client = DeepSeekClient()
    started = time.perf_counter()
    try:
        response = await client.chat([
            {"role": "user", "content": "Reply with exactly: LINGUAFLOW_API_OK"}
        ])
    except DeepSeekError as exc:
        elapsed = round((time.perf_counter() - started) * 1000)
        print(f"live_api: failed")
        print(f"model_configured: {settings.deepseek_model}")
        print(f"elapsed_ms: {elapsed}")
        print(f"error_type: {type(exc).__name__}")
        print(f"error_message: {str(exc)}")
        print(f"http_status: {exc.status_code}")
        raise SystemExit(1)
    elapsed = round((time.perf_counter() - started) * 1000)
    message = response["choices"][0]["message"].get("content") or ""
    returned_model = response.get("model", "unknown")
    matched = "LINGUAFLOW_API_OK" in message
    print("live_api: success")
    print(f"configured_model: {settings.deepseek_model}")
    print(f"returned_model: {returned_model}")
    print(f"elapsed_ms: {elapsed}")
    print(f"expected_reply_matched: {matched}")
    print(f"reply: {message[:300]}")
    if not matched:
        raise SystemExit(2)

if __name__ == "__main__":
    asyncio.run(main())
