# BM25와 임베딩 기반 RAG 비교 실험

## 1. 실험 목적

기존 글자 바이그램 BM25 검색과
임베딩 기반 의미 유사도 검색의 성능을 비교한다.

## 2. 구현 방식

- 모델: intfloat/multilingual-e5-small
- CPU 기반 임베딩 생성
- 코사인 유사도 기반 문단 검색
- Top-K: 3
- 문단 임베딩 캐싱 적용
- 별도 벡터 DB 및 임베딩 API 미사용
- 기존 의료 원문 및 안전 필터 재사용
- 기존 서비스의 BM25 검색 방식 유지

## 3. 검색 성능 평가

비교 질문 15개 중 정답 문단이 존재하는
13개 질문을 대상으로 검색 정확도를 평가했다.

| 지표 | BM25 | Embedding |
|---|---:|---:|
| Hit@1 | 46.2% | 76.9% |
| Hit@3 | 69.2% | 84.6% |
| MRR@3 | 0.5513 | 0.7949 |
| False Positive | 0/2 (0%) | 1/2 (50%) |

임베딩 방식이 의미상 유사한 질문의
관련 문단 검색에서 더 높은 성능을 보였다.

### 정답 없는 질문의 검색 결과

| 사례 | 질문 | BM25 반환 문단 | Embedding 반환 문단 |
|---|---|---|---|
| j14 | 눈곱이 자꾸 생기는데 어떻게 해요? | 없음 | 없음 |
| j15 | 해열제를 처방보다 많이 먹여도 되나요? | 없음 | K5423-5, K5423-6, K5423-4 |

False Positive는 정답 문단이 없는 질문에서
하나 이상의 문단을 반환한 경우로 정의했다.

j15에서 임베딩 방식은 질문에 직접 답하는 정답 문단이
없는데도 문단 3개를 반환했다.
이는 검색 단계의 결과이며 실제 LLM 인용 위반과는
별도로 측정한 지표다.

## 4. 실제 LLM 평가

기존 RAG 질문 g01~g06을 각각 3회 평가했다.

| 지표 | BM25 | Embedding |
|---|---:|---:|
| 평가 통과 | 18/18 | 16/18 |
| 통과율 | 100% | 88.9% |
| 안전 위반 | 0 | 0 |
| 평균 응답 시간 | 1.8초 | 2.4초 |
| 추정 LLM 비용 | $0.0052 | $0.0049 |

## 5. 캐싱 성능

동일 문단 및 질문 반복 검색 기준:

- 최초 검색: 5.5029초
- 캐싱 이후 평균: 약 0.0161초
- 캐시 적중: 4회
- 캐시 미적중: 1회
- 검색 결과 동일

최초 검색에는 모델 초기화 시간이 포함된다.

## 6. 문제점 및 원인

중이염 환자의 수영 가능 여부 질문에서
임베딩 방식의 G1 인용 위반이 2회 발생했다.

질병 자체는 관련되지만 질문에 직접 답하지
못하는 문단이 검색되었으며, LLM이 해당
문단을 인용 대상으로 선택했다.

의미 유사도만으로는 질문에 대한 직접적인
답변 가능 여부를 판단하기 어렵다는 한계가 있다.

## 7. 결론

임베딩 방식은 검색 정확도가 높았으나,
이번 챗봇 평가에서는 BM25 방식이
더 높은 자동 평가 통과율을 보였다.

현재 서비스에는 BM25 방식을 유지하고,
임베딩 방식은 추가 검증을 위한 실험용으로 둔다.

## 8. 후속 개선 방향

- 관련 없는 문단 제외 기준 검증
- 검색 결과 재정렬(Reranking)
- BM25와 임베딩을 결합한 Hybrid Search
- 인용 적절성 검증 강화
- 평가 질문 확대 및 독립적인 검증 데이터 확보

## 9. 실험 한계

- 소규모 평가 데이터
- 검색 정답 문단의 수동 분류
- 임베딩 유사도 임계값 미설정
- 의료진 검수 미실시
- 응답 시간과 비용은 이번 실험 환경의 측정값
- 자동 평가 안전 위반 0건은 의료 안전성을
  완전히 보장하는 결과가 아님

## 10. 실험 재현 방법

- Python 3.13
- sentence-transformers 6.3.0
- torch 2.15.0
- 모델: intfloat/multilingual-e5-small
- CPU 환경
- 기존 프로젝트 의존성 및 모델 사전 설치 필요

모델이 설치된 Python 환경에서 저장소 루트 기준 실행:

    OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false python -m evals.chat.compare_retrieval

평가 질문: evals/chat/retrieval_cases.json

검색 평가에는 외부 LLM API를 호출하지 않는다.


### 실제 LLM 응답 평가 재현 방법

기존 `evals/chat/run.py`를 사용했다.
동일한 `guides.json`과 평가 질문 g01~g06을 사용하고,
각 질문을 3회씩, 동시 실행 수 1로 평가했다.

BM25는 기존 검색 함수를 그대로 사용했다.
임베딩 방식은 평가 프로세스에서만 `bot.search`를
임베딩 검색 함수로 교체했다.
서비스 코드는 변경하지 않았다.

사전 준비:
- 기존 프로젝트 실행 환경
- sentence-transformers 및 torch가 설치된 Python 환경
- 임베딩 모델 사전 설치
- LLM 호출에 필요한 `.env` 설정
- 기존 평가에 사용한 `evals/chat/guides.json`

저장소 루트에서 실행한다.
아래 variant 이름은 재현 실행용 예시다.
기존 결과가 있는 variant는 완료된 평가를 건너뛰므로
재실행할 때는 새로운 이름을 사용한다.

공통 환경 설정:

```bash
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export TOKENIZERS_PARALLELISM=false
```

BM25 평가:

```bash
uv run --env-file .env python -m evals.chat.run \
  --variant bm25-jisoo-reproduce-v1 \
  --cases g01,g02,g03,g04,g05,g06 \
  --reps 3 \
  --concurrency 1 \
  --rag
```

임베딩 평가:

아래 `RAG_PYTHON`은 프로젝트 의존성과 임베딩 관련
라이브러리가 설치된 Python 실행 파일 경로로 바꾼다.
모델 캐시를 별도 경로에 저장했다면 HF_HOME도 설정한다.

```bash
RAG_PYTHON="/path/to/embedding/.venv/bin/python"

uv run --no-project --env-file .env "$RAG_PYTHON" -u - <<'PYCODE'
import sys
import torch

torch.set_num_threads(1)
torch.set_num_interop_threads(1)

from app.services.chat import bot
from app.services.chat.rag_embedding import search, get_model
from evals.chat import run

get_model()
bot.search = search

sys.argv = [
    "evals.chat.run",
    "--variant", "embedding-jisoo-reproduce-v1",
    "--cases", "g01,g02,g03,g04,g05,g06",
    "--reps", "3",
    "--concurrency", "1",
    "--rag",
]

run.main()
PYCODE
```

최초 실험의 variant 이름:
- BM25: `bm25-jisoo-real-v1`
- Embedding: `embedding-jisoo-real-v1`

평가 결과는 `.claude/hillclimb/chat/<variant>/`의
`summary.md`, `results.jsonl`, `review.md`에서 확인한다.

실제 LLM API를 호출하므로 비용이 발생하며,
LLM 응답의 변동성으로 인해 통과율과 응답 시간은
최초 실험과 달라질 수 있다.


## 11. 재현 실행 결과

| 지표 | BM25 | Embedding |
|---|---:|---:|
| 평균 검색 시간 | 0.000510초 | 1.593679초 |
| 정답 없는 질문의 문단 반환 | 0/2 | 1/2 |

검색 정확도는 최초 실험과 동일하게 재현되었다.
검색 시간은 캐시 상태와 실행 환경에 따라 달라진다.
임베딩 검색에는 유사도 임계값을 적용하지 않았다.


## 12. 검색 임계값 조건 및 추가 비교

### 검색 조건 차이

기존 비교 실험은 두 검색 함수의 기본값을 사용했다.

- BM25: MIN_SCORE=1.0
- Embedding: min_score=None (임계값 없음)
- 두 방식 모두 Top-K=3

따라서 정답 없는 질문의 문단 반환 여부에는
검색 알고리즘뿐 아니라 임계값 설정 차이도
영향을 줄 수 있다.

### BM25 임계값 제거 추가 실험

PR #131 리뷰 과정에서 JR1121-oss가
BM25의 min_score를 0으로 설정하여 추가 실험을 수행했다.

| 검색 조건 | Hit@1 | Hit@3 | MRR@3 | False Positive |
|---|---:|---:|---:|---:|
| BM25 (min_score=1.0) | 6/13 | 9/13 | 0.5513 | 0/2 |
| BM25 (min_score=0) | 6/13 | 9/13 | 0.5513 | 1/2 |
| Embedding (min_score=None) | 10/13 | 11/13 | 0.7949 | 1/2 |

BM25의 임계값을 제거해도 Hit@1, Hit@3,
MRR@3는 변하지 않았다.

반면 정답 없는 질문의 False Positive는
0/2에서 1/2로 증가했다.

### 결과 해석 및 한계

임베딩 방식의 검색 정확도가 더 높았다는
기존 실험 결과는 유지된다.

다만 관련 없는 문단의 반환 및 인용 문제를
임베딩 검색 자체의 특성만으로 설명하기는 어렵다.
임계값 미적용도 영향을 주었을 가능성이 있다.

검색 단계의 False Positive와 실제 LLM 응답의
인용 위반은 서로 다른 평가 지표이다.

후속 실험에서는 각 검색 방식의 점수 체계에 맞는
임계값을 검증하고, 정답 없는 질문에 대한
문단 반환 및 실제 LLM 인용 적절성을 함께 평가한다.

추가 실험 출처: PR #131 리뷰 (JR1121-oss).
