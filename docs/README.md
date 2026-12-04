# PillyMate 문서 안내

`docs/`의 문서를 종류별 폴더로 나눴습니다. 새 문서는 아래 기준에 맞는 폴더에 두세요.

| 폴더 | 담는 문서 |
|---|---|
| [meetings/](meetings/) | 일반 회의록, 멘토링 회의록, MVP 회의록 |
| [specifications/](specifications/) | API 명세서, ERD, API 명세서 반영 예정 사항 |
| [guides/](guides/) | 개발 가이드, OCR 연동 안내 |
| [experiments/](experiments/) | OCR 정확도·신뢰도 실험, 처방전·약봉투 비교 자료 |
| [discussions/](discussions/) | 팀 협의가 필요한 내용(보험코드 불일치, OCR 협의안, 상의할 내용) |
| [references/](references/) | LLM 응답 예시, 약 정보 레퍼런스, 질병관리청 참고 자료 |

파일 이름 규칙
- 회의록: `YYYY-MM-DD_회의록.md`
- 멘토링 회의록: `YYYY-MM-DD_멘토링_회의록.md` (회의록과 같은 `meetings/` 폴더)

## meetings/ — 회의록

| 날짜 | 문서 | 내용 |
|---|---|---|
| 2026-11-16 | [2026-11-16_회의록.md](meetings/2026-11-16_회의록.md) | 회의록 |
| 2026-11-17 | [2026-11-17_회의록.md](meetings/2026-11-17_회의록.md) | 데일리 스크럼 |
| 2026-11-18 | [2026-11-18_멘토링_회의록.md](meetings/2026-11-18_멘토링_회의록.md) | 1회차 멘토링 |
| 2026-11-19 | [2026-11-19_회의록.md](meetings/2026-11-19_회의록.md) | 1차 MVP 개발 방향 및 역할 분담 |
| 2026-11-20 | [2026-11-20_회의록.md](meetings/2026-11-20_회의록.md) | MVP 개발 범위 및 향후 작업 협의 |
| 2026-11-23 | [2026-11-23_회의록.md](meetings/2026-11-23_회의록.md) | API·ERD 설계 방향, 프론트엔드 기능·디자인 |
| 2026-11-24 | [2026-11-24_멘토링_회의록.md](meetings/2026-11-24_멘토링_회의록.md) | 멘토링 |
| 2026-11-25 | [2026-11-25_회의록.md](meetings/2026-11-25_회의록.md) | 주요 기능 점검, 디자인 개선, API·DB 설계 정비 |
| 2026-11-26 | [2026-11-26_회의록.md](meetings/2026-11-26_회의록.md) | 작업 진행 상황 공유 |
| 2026-11-27 | [2026-11-27_회의록.md](meetings/2026-11-27_회의록.md) | 맞춤형 가이드 점검, 화면 개선, 의약품·챗봇 연동 |
| 2026-11-30 | [2026-11-30_회의록.md](meetings/2026-11-30_회의록.md) | 개발 작업 통합 및 진행 상황 공유 |
| 2026-12-01 | [2026-12-01_회의록.md](meetings/2026-12-01_멘토링_회의록.md) | 회의록 |
| 2026-12-02 | [2026-12-02_회의록.md](meetings/2026-12-02_회의록.md) | 회의록 |

## specifications/ — 명세

- [PillyMate_API_명세서_v1.0.md](specifications/PillyMate_API_명세서_v1.0.md) — 1차 MVP API 명세서 v1.0 (제출본)
- [PillyMate_ERD_v1.2.md](specifications/PillyMate_ERD_v1.2.md) — **최신** ERD 설계서 v1.2 (12/4 main 코드, 마이그레이션 5~8번 반영)
- [PillyMate_ERD_v1.1.md](specifications/PillyMate_ERD_v1.1.md) — 1차 MVP ERD 설계서 v1.1 (보관용)
- [API_명세서_반영_예정사항_2026-12-02.md](specifications/API_명세서_반영_예정사항_2026-12-02.md) — 개발 완료 후 API 명세서에 일괄 반영할 내용

## guides/ — 개발 안내

- [DEVELOPMENT_GUIDE.md](guides/DEVELOPMENT_GUIDE.md) — 디렉터리 구조 및 개발 시 주의사항
- [PillyMate_OCR_모듈_프론트엔드_연동_안내.md](guides/PillyMate_OCR_모듈_프론트엔드_연동_안내.md) — OCR 모듈 프론트엔드 연동 안내

## experiments/ — 실험·비교

- [OCR_정확도_검증_2026-11-24.md](experiments/OCR_정확도_검증_2026-11-24.md) — OCR 정확도 검증
- [OCR_정확도_검증_2차_2026-11-24.md](experiments/OCR_정확도_검증_2차_2026-11-24.md) — OCR 정확도 검증 2차 (새로 생성한 40장)
- [OCR_보정전_신뢰도_실험결과_및_최소수정안_2026-12-02.md](experiments/OCR_보정전_신뢰도_실험결과_및_최소수정안_2026-12-02.md) — 보정 전 신뢰도 실험 결과와 최소 수정안
- [처방전_약봉투_가이드_차이_2026-11-30/](experiments/처방전_약봉투_가이드_차이_2026-11-30/README.md) — 처방전·약봉투 가이드 품질 차이 줄이기 (폴더 안 README에서 A1~A6·M3·O4 문서로 이어짐)

## discussions/ — 협의

- [보험코드_불일치_처리_협의사항_2026-12-02.md](discussions/보험코드_불일치_처리_협의사항_2026-12-02.md) — 보험코드 불일치 처리 팀 협의사항
- [OCR_항목별_신뢰도_연동_협의안_2026-12-02.md](discussions/OCR_항목별_신뢰도_연동_협의안_2026-12-02.md) — OCR 항목별 신뢰도·보정 근거 연동 협의안
- [상의할 내용 정리_12-02.md](<discussions/상의할 내용 정리_12-02.md>) — 가이드 사람 채점(v2): 고친 것과 팀이 정할 것

## references/ — 참고 자료

- [가이드_LLM_응답_예시_2026-11-27.md](references/가이드_LLM_응답_예시_2026-11-27.md) — 가이드 LLM 응답 예시
- [가이드_약정보_레퍼런스_개선_인계_2026-11-27.md](references/가이드_약정보_레퍼런스_개선_인계_2026-11-27.md) — 가이드 약 정보(reference) 개선 작업 인계
- [질병관리청 문서 연결표 검수_12-02.md](<references/질병관리청 문서 연결표 검수_12-02.md>) — 질병관리청 문서 연결표 검수 (`app/data/kcd_kdca_map.json`의 판단 근거)
