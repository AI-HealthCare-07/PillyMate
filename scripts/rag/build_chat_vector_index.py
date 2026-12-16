"""챗봇 벡터 DB 미리 채우기: 챗봇이 쓸 수 있는 모든 문단을 임베딩해 Chroma(CHROMA_DIR)에 넣는다.

    uv sync --group app --group rag
    uv run --no-sync --env-file .env python scripts/rag/build_chat_vector_index.py
    ... --dry-run        # 문단 수만 세기 (임베딩하지 않음)
    ... --source kdca    # 질병관리청 문단만 (kdca / mfds / all, 기본 all)
    ... --limit 500      # 앞에서 500개만 (처음 돌려 볼 때)

- 문단은 rag.all_passages: 미리 받은 질병관리청·식약처 원문 전부를 챗봇과 같은 기준으로 거른 것.
  처방마다 챗봇이 만드는 문단(collect_passages)은 모두 이 안에 있다.
- 이미 들어 있는 문단은 건너뛴다 (vector_store.ensure). 여러 번 돌려도 되고, 중간에 멈춰도 다음에 이어서 넣는다.
- 모델은 CHAT_EMBEDDING_MODEL. 모델마다 컬렉션이 따로라, 모델을 바꾸면 그 모델로 다시 돌린다.
  - 로컬 모델(기본 e5-small): 처음에 모델을 받고, 내 컴퓨터 CPU로 계산한다 (문단 수가 많아 몇십 분 걸릴 수 있다).
  - OpenAI(text-embedding-3-small 등): OPENAI_API_KEY가 필요하고 문단(공공 원문)이 OpenAI로 나간다. 보호자 질문은 나가지 않는다.
- 안 채워도 챗봇은 돈다: 처음 보는 문단은 질문할 때 계산해서 넣는다(첫 질문이 느릴 뿐).

키는 로그·오류 문장에 남기지 않는다.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.core import config  # noqa: E402
from app.services.chat.rag import Passage, all_passages  # noqa: E402
from app.services.chat.vector_store import open_store, passage_key  # noqa: E402

CHUNK = 512  # 한 번에 ensure에 넘길 문단 수 (진행 상황을 이 단위로 보여 준다)


def unique_passages(source: str) -> list[Passage]:
    """같은 열쇠(passage_key)의 문단은 하나만. source: kdca / mfds / all."""
    out: dict[str, Passage] = {}
    for p in all_passages():
        if source in ("all", p.source):
            out.setdefault(passage_key(p), p)
    return list(out.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["all", "kdca", "mfds"], default="all")
    parser.add_argument("--limit", type=int, default=0, help="앞에서 이만큼만 (0이면 전부)")
    parser.add_argument("--dry-run", action="store_true", help="문단 수만 세고 임베딩하지 않는다")
    args = parser.parse_args()

    passages = unique_passages(args.source)
    if args.limit:
        passages = passages[: args.limit]
    by_source = Counter(p.source for p in passages)
    print(f"문단 {len(passages):,}개 (질병관리청 {by_source['kdca']:,}, 식약처 {by_source['mfds']:,})")
    print(f"모델 {config.CHAT_EMBEDDING_MODEL} → {config.CHROMA_DIR}")
    if args.dry_run:
        return 0

    store = open_store()
    before = store.count()
    started = time.monotonic()
    added = 0
    for i in range(0, len(passages), CHUNK):
        added += store.ensure(passages[i : i + CHUNK])
        done = min(i + CHUNK, len(passages))
        print(f"  {done:,}/{len(passages):,} (새로 넣음 {added:,}, {time.monotonic() - started:.0f}초)", flush=True)
    print(f"끝: 새로 {added:,}개, 컬렉션 {before:,} → {store.count():,}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
