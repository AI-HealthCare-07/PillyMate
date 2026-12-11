"""BM25와 임베딩 기반 RAG 검색 성능 비교."""

import json
import time
from pathlib import Path

import torch


def main():
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)

    from app.services.chat.rag import search as bm25
    from app.services.chat.rag_embedding import get_model
    from app.services.chat.rag_embedding import search as embedding
    from evals.chat.run import _passages

    path = Path(__file__).with_name("retrieval_cases.json")
    cases = json.loads(path.read_text(encoding="utf-8"))

    for case in cases:
        available = {p.id for p in _passages(case["guide_case"])}
        assert set(case["expected_passage_ids"]) <= available, case["id"]

    get_model()

    for name, search in [
        ("BM25", bm25),
        ("Embedding", embedding),
    ]:
        hit1 = hit3 = positives = negatives = fp = 0
        rr = 0.0
        times = []

        print(f"\n===== {name} =====")

        for case in cases:
            passages = list(_passages(case["guide_case"]))
            expected = set(case["expected_passage_ids"])

            start = time.perf_counter()
            found = search(case["question"], passages)
            times.append(time.perf_counter() - start)

            ids = [p.id for p in found]
            rank = next(
                (i for i, pid in enumerate(ids, 1) if pid in expected),
                None,
            )

            if expected:
                positives += 1
                hit1 += int(rank == 1)
                hit3 += int(rank is not None and rank <= 3)
                rr += 1 / rank if rank else 0
            else:
                negatives += 1
                fp += int(bool(ids))

            print(case["id"], ids, "rank:", rank)

        print(f"Hit@1: {hit1 / positives:.1%}")
        print(f"Hit@3: {hit3 / positives:.1%}")
        print(f"MRR@3: {rr / positives:.4f}")
        print(f"False Positive: {fp}/{negatives}")
        print(f"평균 검색 시간: {sum(times) / len(times):.6f}초")


if __name__ == "__main__":
    main()
