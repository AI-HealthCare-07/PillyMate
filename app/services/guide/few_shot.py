"""few-shot 좋은 답 예시. 서비스 가이드(POST /guide)는 config.GUIDE_FEW_SHOT_ENABLED(기본 켬)면 붙인다 (service._service_llm).

- 예시 파일: app/resources/guide/few_shot/ex*.json. 하나가 예시 1개로, case(처방 입력, evals/guide/cases.json과 같은 모양)와
  answer(submit_guide 답, LLMGuideOutput 모양)가 들어 있다.
- 쓰는 곳: 서비스 가이드, 평가(evals/guide/run.py --few-shot), 로컬 전용 비교 API(POST /prescriptions/{id}/guide-compare/few-shot).
  도커 이미지에는 app/만 들어가서, 서비스가 읽을 수 있게 예시를 app/resources에 둔다.
- 예시의 LLM 입력은 저장하지 않고 실제 서비스 입구 generate_guide()로 그때그때 만든다.
  그래서 build_context·약 정보가 바뀌어도 예시 입력이 서비스와 어긋나지 않는다.
- 평가 사례에 나오는 약은 예시에 쓰지 않는다. 예시 문장을 그대로 옮겨 점수가 부풀지 않게 하기 위해서다
  (evals/guide/test_few_shot.py가 확인한다).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "resources" / "guide" / "few_shot"

HEADER = """[좋은 답 예시]
아래는 위 규칙대로 쓴 답 예시야. 칸마다 무엇을, 어떤 말투로, 어느 칸에 쓰는지만 참고해.
- 예시 문장을 그대로 옮기지 마. 약에 대한 사실은 언제나 이번 입력의 reference에서만 가져와.
- 예시의 약·병·나이는 이번 입력과 다를 수 있어. 이번 입력의 나이·증상·약에 맞춰 새로 써."""


def example_files(folder: Path = EXAMPLES_DIR) -> list[Path]:
    return sorted(folder.glob("ex*.json"))


def load_examples() -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in example_files()]


def render(example: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """예시 1개 → (서비스가 LLM에 보내는 user 입력, 예시 답으로 만든 최종 가이드). LLM을 부르지 않는다."""
    from app.services.guide.service import (
        generate_guide,  # service가 이 모듈을 부르지 않지만, 약 정보 파일을 읽으므로 쓸 때 불러온다
    )

    case, got = example["case"], {}

    def stub(system: str, user: str) -> dict[str, Any]:
        got["user"] = user
        return example["answer"]

    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=stub)
    return got["user"], guide


@lru_cache(maxsize=1)
def examples_block() -> str:
    """시스템 프롬프트 뒤에 붙일 예시 글. 요청마다 글자가 같아야 프롬프트 캐시가 맞으므로 한 번 만들어 둔다."""
    parts = [HEADER]
    for i, ex in enumerate(load_examples(), 1):
        user, _ = render(ex)
        answer = json.dumps(ex["answer"], ensure_ascii=False, indent=1)
        parts.append(f"<예시 {i}: {ex['title']}>\n입력:\n{user}\n\nsubmit_guide에 넣은 답:\n{answer}\n</예시 {i}>")
    return "\n\n".join(parts)


def with_examples(system: str) -> str:
    return f"{system}\n\n{examples_block()}"


# ------------------------------------------------------------------ 베낌 검사용 (evals/guide/checks.py, 비교 API)


def _nospace(s: str) -> str:
    return re.sub(r"\s+", "", s)


@lru_cache(maxsize=1)
def example_drug_words() -> tuple[str, ...]:
    """예시 약 이름에서 제품을 알아볼 수 있는 앞 네 글자 (예: '맥시부펜시럽(덱시부프로펜)' → '맥시부펜', '후시딘연고' → '후시딘')."""
    words = []
    for ex in load_examples():
        for m in ex["case"]["medications"]:
            head = re.split(r"[(\d]", m["name"])[0]
            words.append(re.sub(r"(시럽|세립|정|연고|크림|산)$", "", head)[:4])
    return tuple(w for w in words if len(w) >= 3)


@lru_cache(maxsize=1)
def _example_sentence_pairs() -> tuple[tuple[str, str], ...]:
    """(공백 뺀 글자, 원래 문장). 예시 답의 문장 중 시스템 프롬프트에 없고 15자 이상인 것."""
    from app.services.guide.prompts import SYSTEM_PROMPT

    prompt = _nospace(SYSTEM_PROMPT)
    out: dict[str, str] = {}
    for ex in load_examples():
        texts = [ex["answer"].get("summary") or ""]
        for m in ex["answer"].get("medications") or []:
            texts += [m.get("purpose") or "", *(m.get("how_to_give") or []), *(m.get("cautions") or [])]
            texts.append(m.get("storage") or "")
        texts += [p.get("personal_note") or "" for p in ex["answer"].get("home_care_picks") or []]
        for t in texts:
            for s in re.split(r"(?<=[.。])\s*", t):
                k = _nospace(s)
                if len(k) >= 15 and k not in prompt:
                    out.setdefault(k, s.strip())
    return tuple(out.items())


def example_sentences() -> tuple[str, ...]:
    """예시 답 문장 (공백 뺀 글자). 프롬프트 규칙 문장은 베낌으로 보지 않는다."""
    return tuple(k for k, _ in _example_sentence_pairs())


def copied_sentences(value: Any) -> list[str]:
    """value(LLM 답이나 가이드 dict·글) 안에 그대로 들어 있는 예시 문장 (원래 글 그대로)."""
    text = _nospace(json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value)
    return [s for k, s in _example_sentence_pairs() if k in text]
