# RAG 옵션 전에 만든 평가 폴더에 RAG 켠 답이 섞일 수 있음

[트러블슈팅 목차](../../troubleshooting.md)

**RAG 옵션 전에 만든 평가 폴더에 RAG 켠 답이 섞일 수 있음**
- 원인: `evals/chat/run.py`는 `meta.json`의 RAG 설정만 비교해서, `--rag` 옵션이 생기기 전에 만든 variant 폴더(`meta.json` 없음)에서는 그냥 통과했다.
- 해결: 폴더에 답이 이미 있는데 `meta.json`이 없으면 멈추고 새 variant 이름을 쓰라고 알려 준다 (`variant_mismatch`).
- thgPwls98 → kangkiwi · #118
