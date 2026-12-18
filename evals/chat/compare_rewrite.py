"""챗봇 검색 비교에 test 질문과 '질문 다듬기'를 더해 돌린다 (compare_methods를 그대로 쓰고 입력만 바꾼다).

    # 다듬기 없이 (기준선): 처음 질문·새 질문 + test 1·2차 93개 + test 3차 60개
    uv run --no-sync --env-file .env python -m evals.chat.compare_rewrite --models e5,openai
    # 질문 다듬기 (Haiku가 검색 전에 질문을 바꾼다. ANTHROPIC_API_KEY 필요, 저장된 결과가 있으면 부르지 않는다)
    uv run --no-sync --env-file .env python -m evals.chat.compare_rewrite --models e5,openai --rewrite mix
    # 한 세트만 채점 (dev, holdout, test, test3)
    uv run --no-sync --env-file .env python -m evals.chat.compare_rewrite --models e5,openai --rewrite mix --only test

다듬기 방식 (--rewrite)
- query: 질문을 원문 말투의 검색 문장 하나로 바꾼다. 원래 질문 + 검색 문장을 모든 검색기에 넣는다.
- hyde: 질문에 대한 가상 답(원문 말투 2~3문장)을 쓴다. 원래 질문 + 가상 답을 모든 검색기에 넣는다.
- mix: 한 번의 호출로 관련 여부·검색 문장·가상 답을 받는다. BM25에는 원래 질문 + 검색 문장,
  벡터에는 원래 질문 + 가상 답을 넣는다. 처방·건강과 관계없는 말(인사, 진료비, 위치, 상품 추천 …)이면 문단을 붙이지 않는다.

순서 (과적합을 막으려고 지킨 것)
- 프롬프트는 dev 질문(query·hyde) 또는 test 1·2차 93개(mix)만 보고 정했다. 아래 PROMPTS가 고정본이다.
- 바꾼 글은 rewrite_cache/<방식>_<프롬프트 해시>.json에 둔다. 프롬프트를 고치면 해시가 바뀌어 새 파일이 생긴다.
- 벡터 기준값은 compare_methods처럼 처음 질문(dev)으로만 고르고, 나머지 세트는 그 값 그대로 채점한다.

질문 세트 (retrieval_test_cases.json, 처방은 test_guide_cases.json)
- test: 1·2차 93개. 소아 7차 test 처방 15건, 오타 섞인 구어체 (1차 33개는 직접, 2차 60개는 결과를 모르는 에이전트가 씀).
  12-17부터 mix 설계에 쓴 세트다.
- test3: 3차 60개. 1·2차에 안 쓴 처방 10건, 결과를 모르는 에이전트가 씀. 설계를 고정한 뒤 한 번만 채점했다.
- 결과: evals/chat/results/rewrite/<방식>/compare_methods_*.md
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from evals.chat import compare_methods as cm
from evals.chat import run as er

HERE = Path(__file__).resolve().parent
TEST_CASES = HERE / "retrieval_test_cases.json"
TEST_GUIDES = HERE / "test_guide_cases.json"
CACHE_DIR = HERE / "rewrite_cache"
SETS = ("dev", "holdout", "test", "test3")

# 고정본. query는 v2(783e47e1, v1 03782a13을 dev만 보고 고침), hyde는 fb460677, mix는 77c3db99.
PROMPTS = {
    "query": (
        "너는 소아 복약 안내 챗봇의 검색 도우미다. 보호자 질문을 질병관리청 건강정보·식약처 의약품 설명서에서 "
        "찾기 좋은 검색 문장 하나로 바꾼다.\n"
        "- 오타·줄임말·구어체를 표준어 문어체로 고친다 (예: 낳아요→나아요, 부엇어요→부었어요).\n"
        "- '이 약', '시럽' 같은 말은 처방 목록에서 맞는 약 이름이나 성분으로 바꾼다. 어느 약인지 모르면 그대로 둔다.\n"
        "- 질문의 뜻이 그럴 때만 설명서 낱말로 바꾼다 (약끼리 같이 먹기→병용, 약 부작용→이상반응). "
        "질문에 없는 개념·증상·사실은 더하지 않는다.\n"
        "- 처방 목록의 병 이름은 질문이 그 병에 관한 것일 때만 붙인다. '복약 안내', '주의사항' 같은 군더더기는 붙이지 않는다.\n"
        "- 답을 쓰지 않는다.\n"
        "- 의료와 관계없는 말(인사, 날씨, 가격, 상품 추천)은 그대로 짧게 옮긴다."
    ),
    "hyde": (
        "너는 소아 복약 안내 챗봇의 검색 도우미다. 보호자 질문에 대해 질병관리청 건강정보나 식약처 의약품 설명서에 "
        "있을 법한 문단을 2~3문장으로 쓴다. 이 글은 검색에만 쓰고 보호자에게 보여주지 않는다.\n"
        "- 설명서·안내문 말투(문어체)로 쓰고, 설명서에 쓰이는 낱말을 쓴다 (병용, 이상반응, 광과민, 투여 기간, 등원 등).\n"
        "- 약은 처방 목록의 약 이름이나 성분으로 쓴다.\n"
        "- 질문에 없는 증상은 더하지 않는다. 숫자(용량·일수)는 지어내지 않는다.\n"
        "- 의료와 관계없는 말(인사, 날씨, 가격, 상품 추천)이면 질문을 그대로 한 문장으로 옮긴다."
    ),
    "mix": (
        "너는 소아 복약 안내 챗봇의 검색 도우미다. 보호자 말 하나를 받아 세 가지를 낸다.\n"
        "1) related: 아이의 병·증상·약·생활 관리(먹이기, 등원, 목욕, 전염, 병원에 다시 가야 하는지, 응급 증상 포함)에 "
        "대한 말이면 true. "
        "인사·감사·맞장구, 진료비·보험, 병원·약국 위치나 영업시간, 상품·브랜드 추천, 날씨처럼 처방·건강 안내와 관계없는 "
        "말이면 false. "
        "애매하면 true.\n"
        "2) query: 질병관리청 건강정보·식약처 의약품 설명서에서 찾기 좋은 검색 문장 하나. "
        "오타·구어체를 표준어 문어체로 고치고, '이 약'·'시럽'은 처방 목록의 약 이름으로 바꾼다(모르면 그대로). "
        "질문의 뜻이 그럴 때만 설명서 낱말로 바꾸고(약끼리 같이 먹기→병용, 약 부작용→이상반응), "
        "질문에 없는 개념은 더하지 않는다. "
        "병 이름은 질문이 그 병에 관한 것일 때만 붙이고, 군더더기는 붙이지 않는다.\n"
        "3) hyde: 그 질문에 대해 건강정보나 의약품 설명서에 있을 법한 문단 2~3문장 "
        "(검색에만 쓰고 보호자에게 보여주지 않는다). "
        "문어체, 설명서 낱말, 약은 처방 목록의 이름. 질문에 없는 증상은 더하지 않고 숫자는 지어내지 않는다.\n"
        "related가 false면 query와 hyde는 보호자 말을 그대로 옮긴다."
    ),
}
TEXT_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
MIX_SCHEMA = {
    "type": "object",
    "properties": {"related": {"type": "boolean"}, "query": {"type": "string"}, "hyde": {"type": "string"}},
    "required": ["related", "query", "hyde"],
}


def prompt_hash(mode: str) -> str:
    return hashlib.sha256(PROMPTS[mode].encode()).hexdigest()[:8]


def rewrite_all(cases: list[cm.Case], mode: str) -> dict[str, dict[str, Any]]:
    """사례마다 바꾼 글. 저장된 것은 그대로 쓰고 없는 것만 Haiku를 부른다 (부를 때마다 파일에 저장)."""
    from app.services.guide.llm_client import LLMCallError, call_tool

    path = CACHE_DIR / f"{mode}_{prompt_hash(mode)}.json"
    cache: dict[str, dict[str, Any]] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    print(f"[다듬기] {mode}, 프롬프트 해시 {prompt_hash(mode)}, {path.name}", file=sys.stderr)
    for c in cases:
        if c.id in cache:
            continue
        # 처방 정보는 챗봇이 이미 가진 것만: 문단 제목(병 이름·약 이름)
        titles = ", ".join(sorted({p.title for p in c.passages}))
        msg = f"처방 목록(질병·약): {titles}\n보호자 질문: {c.question}"
        schema = MIX_SCHEMA if mode == "mix" else TEXT_SCHEMA
        try:
            out = call_tool(
                PROMPTS[mode],
                [{"role": "user", "content": msg}],
                "submit_search_text",
                "검색에 쓸 글을 제출한다.",
                schema,
                max_tokens=600 if mode == "mix" else 300,
            )
        except LLMCallError as e:
            cache[c.id] = {"question": c.question, "error": str(e)}
        else:
            if mode == "mix":
                cache[c.id] = {
                    "question": c.question,
                    "related": bool(out.get("related", True)),
                    "query": str(out.get("query", "")).strip(),
                    "hyde": str(out.get("hyde", "")).strip(),
                }
            else:
                cache[c.id] = {"question": c.question, "text": str(out.get("text", "")).strip()}
        path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    failed = [k for k, v in cache.items() if v.get("error")]
    if failed:
        print(f"[다듬기] 실패 {len(failed)}개는 원래 질문만 쓴다: {', '.join(failed)}", file=sys.stderr)
    return cache


def joined(question: str, extra: str) -> str:
    return f"{question}\n{extra}" if extra else question


class Mix:
    """mix: BM25와 벡터에 다른 글을 넣고, 관계없는 말이면 둘 다 빈 결과를 낸다.

    compare_methods는 두 검색기 모두 c.question을 넘기므로, (질문, 첫 문단 번호)로 사례를 찾아 글을 바꾼다."""

    def __init__(self) -> None:
        self.by_key: dict[tuple[str, str], dict[str, Any]] = {}

    @staticmethod
    def key(question: str, passages: list[Any]) -> tuple[str, str]:
        return question, passages[0].id if passages else ""

    def text(self, question: str, passages: list[Any], field: str) -> tuple[str, bool]:
        v = self.by_key.get(self.key(question, passages))
        if v is None or v.get("error"):
            return question, True
        return joined(question, v.get(field, "")), v.get("related", True)

    def install(self) -> None:
        from app.services.chat import vector_store as vs

        search = cm.search

        def bm25(question: str, passages: list[Any], *a: Any, **k: Any) -> Any:
            text, related = self.text(question, passages, "query")
            return search(text, passages, *a, **k) if related else []

        open_store = vs.open_store

        def open_wrapped(*a: Any, **k: Any) -> Any:
            store = open_store(*a, **k)
            vector = store.search

            def search_vector(question: str, passages: list[Any], *aa: Any, **kk: Any) -> Any:
                text, related = self.text(question, passages, "hyde")
                return vector(text, passages, *aa, **kk) if related else []

            store.search = search_vector
            return store

        cm.search = bm25
        vs.open_store = open_wrapped


def pop_option(name: str) -> str | None:
    if name not in sys.argv:
        return None
    i = sys.argv.index(name)
    value = sys.argv[i + 1]
    del sys.argv[i : i + 2]
    return value


def main() -> int:
    mode = pop_option("--rewrite")
    only = pop_option("--only")
    if mode not in (None, *PROMPTS):
        raise SystemExit("--rewrite는 query, hyde, mix 중 하나예요")
    if only not in (None, *SETS):
        raise SystemExit(f"--only는 {', '.join(SETS)} 중 하나예요")

    cases_file = cm.OUT_DIR / "retrieval_cases_with_test.json"
    cm.OUT_DIR.mkdir(exist_ok=True)
    base = json.loads(cm.CASES_PATH.read_text(encoding="utf-8"))
    test = json.loads(TEST_CASES.read_text(encoding="utf-8"))
    cases_file.write_text(json.dumps(base + test, ensure_ascii=False), encoding="utf-8")
    cm.CASES_PATH = cases_file

    guide_cases = er.guide_cases
    extra = {g["id"]: g for g in json.loads(TEST_GUIDES.read_text(encoding="utf-8"))}
    er.guide_cases = lambda: {**guide_cases(), **extra}

    cm.SETS = {
        "dev": cm.SETS["dev"],
        "holdout": cm.SETS["holdout"],
        "test": "test 1·2차 93개 (오타 섞인 질문, 처방 15건. mix 설계에 쓴 세트)",
        "test3": "test 3차 60개 (처음 보는 처방 10건. 설계를 고정한 뒤 한 번만 채점)",
    }

    def by_set(cases: list[cm.Case], pick: Any) -> dict[str, dict[str, Any]]:
        groups = {k: [c for c in cases if c.set == k] for k in SETS}
        return {k: cm.score(g, {c.id: pick(c) for c in g}) for k, g in groups.items() if g}

    cm.by_set = by_set

    mix = Mix()
    load_cases = cm.load_cases

    def load() -> list[cm.Case]:
        cases = [c for c in load_cases() if only is None or c.set == only]
        if mode:
            cache = rewrite_all(cases, mode)
            for c in cases:
                v = cache[c.id]
                if mode == "mix":
                    mix.by_key[Mix.key(c.question, c.passages)] = v
                elif not v.get("error"):
                    c.question = joined(c.question, v.get("text", ""))
        return cases

    cm.load_cases = load
    if mode == "mix":
        mix.install()
    cm.OUT_DIR = cm.OUT_DIR / "rewrite" / "_".join(x for x in (mode or "none", only) if x)
    cm.OUT_DIR.mkdir(parents=True, exist_ok=True)
    return cm.main()


if __name__ == "__main__":
    raise SystemExit(main())
