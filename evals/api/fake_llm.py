"""Claude 대신 정해진 답을 늦게 돌려주는 모의 서버. 가이드를 만드는 동안 다른 API가 느려지는지 볼 때 쓴다.

실행: uv run --no-sync uvicorn evals.api.fake_llm:app --port 8098
서버 쪽은 ANTHROPIC_BASE_URL=http://127.0.0.1:8098 로 연결한다. 실제 LLM은 부르지 않아 비용이 없다.
"""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request

DELAY_SECONDS = float(os.getenv("FAKE_LLM_DELAY", "5.5"))  # 2026-12-26 실제 Haiku 5.5 가이드 평균 5.5초
CARD = json.loads(Path("app/resources/guide/few_shot/ex1.json").read_text(encoding="utf-8"))["answer"]

app = FastAPI()


@app.post("/v1/messages")
async def messages(request: Request) -> dict[str, Any]:
    body = await request.json()
    await asyncio.sleep(DELAY_SECONDS)
    asked = json.dumps(body["messages"][-1], ensure_ascii=False)
    ids = list(dict.fromkeys(int(i) for i in re.findall(r'medication_id\\*"?\s*[:=]\s*(\d+)', asked)))
    answer = {**CARD, "medications": [{**CARD["medications"][0], "medication_id": i} for i in ids]}
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": body["model"],
        "content": [{"type": "tool_use", "id": "toolu_fake", "name": body["tools"][0]["name"], "input": answer}],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
