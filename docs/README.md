# PillyMate 문서 안내

## 기능별 문서 위치

| 폴더 | 내용 |
|---|---|
| [ocr/](ocr/) | 처방전·약봉투 OCR |
| [chatbot/](chatbot/) | 챗봇 및 검색 |
| [medication-guide/](medication-guide/) | 복약 가이드 |
| [rag/](rag/) | 공통 RAG·검색 |
| [drug-data/](drug-data/) | 의약품·질병 참고자료 |
| [integration/](integration/) | OCR·가이드·챗봇 통합 실험 |
| [frontend/](frontend/) | 프론트엔드 |
| [privacy/](privacy/) | 개인정보 및 보안 |
| [specifications/](specifications/) | API·ERD·요구사항 명세 |
| [guides/](guides/) | 개발·배포 안내 |
| [discussions/](discussions/) | 팀 공통 협의 |
| [meetings/](meetings/) | 회의록 |
| [design/](design/) | 디자인 |
| [logo/](logo/) | 로고 |
| [screenshots/](screenshots/) | 스크린샷 |
| [superpowers/](superpowers/) | 개발 계획과 명세 |

문서 파일명: `YYYY-MM-DD_핵심내용_작성자.md`. README, 연결된 실험 자료, 로고 및 이미지 파일명은 유지합니다.

## 문서별 목록

### ocr
- [2026-12-02_OCR_항목별_신뢰도_협의_egod8514-hash](<ocr/discussions/2026-12-02_OCR_항목별_신뢰도_협의_egod8514-hash.md>)
- [2026-12-02_보험코드_불일치_처리_협의사항_egod8514-hash](<ocr/discussions/2026-12-02_보험코드_불일치_처리_협의사항_egod8514-hash.md>)
- [2026-12-16_OCR_6차_정답규칙_협의_JR1121-oss](<ocr/discussions/2026-12-16_OCR_6차_정답규칙_협의_JR1121-oss.md>)
- [2026-11-24_OCR_정확도_검증_2차_thgPwls98](<ocr/experiments/2026-11-24_OCR_정확도_검증_2차_thgPwls98.md>)
- [2026-11-24_OCR_정확도_검증_thgPwls98](<ocr/experiments/2026-11-24_OCR_정확도_검증_thgPwls98.md>)
- [2026-12-02_OCR_보정전_신뢰도_실험_egod8514-hash](<ocr/experiments/2026-12-02_OCR_보정전_신뢰도_실험_egod8514-hash.md>)
- [2026-12-09_OCR_정확도_오류분석_thgPwls98](<ocr/experiments/2026-12-09_OCR_정확도_오류분석_thgPwls98.md>)
- [2026-12-16_OCR_처방전_머리글_인식개선_thgPwls98](<ocr/experiments/2026-12-16_OCR_처방전_머리글_인식개선_thgPwls98.md>)
- [2026-12-17_OCR_약봉투_양식개선_PR195_thgPwls98](<ocr/experiments/2026-12-17_OCR_약봉투_양식개선_PR195_thgPwls98.md>)
- [2026-11-24_OCR_프론트엔드_연동안내_thgPwls98](<ocr/guides/2026-11-24_OCR_프론트엔드_연동안내_thgPwls98.md>)
- [2026-12-26_OCR_확인표시_기준_thgPwls98](<ocr/guides/2026-12-26_OCR_확인표시_기준_thgPwls98.md>)
- [2026-12-29_OCR_약봉투_사진_인식_보강_thgPwls98](<ocr/guides/2026-12-29_OCR_약봉투_사진_인식_보강_thgPwls98.md>)

### chatbot
- [2026-12-08_BM25_임베딩_RAG_비교_soooni1229-art](<chatbot/experiments/2026-12-08_BM25_임베딩_RAG_비교_soooni1229-art.md>)
- [2026-12-17_챗봇_검색_Test_질문개선_kangkiwi](<chatbot/experiments/2026-12-17_챗봇_검색_Test_질문개선_kangkiwi.md>)
- [2026-12-18_챗봇_질문다듬기_답변평가_kangkiwi](<chatbot/experiments/2026-12-18_챗봇_질문다듬기_답변평가_kangkiwi.md>)
- [2026-12-26_실제_LLM_재평가_가이드_챗봇_kangkiwi](<chatbot/experiments/2026-12-26_실제_LLM_재평가_가이드_챗봇_kangkiwi.md>)

### medication-guide
- [2026-12-02_가이드_사람채점_협의_JR1121-oss](<medication-guide/discussions/2026-12-02_가이드_사람채점_협의_JR1121-oss.md>)
- [2026-12-08_하루1번_약_먹는때_협의안_thgPwls98](<medication-guide/discussions/2026-12-08_하루1번_약_먹는때_협의안_thgPwls98.md>)
- [2026-12-03_RAG_가이드_전후평가_JR1121-oss](<medication-guide/experiments/2026-12-03_RAG_가이드_전후평가_JR1121-oss.md>)
- [2026-12-07_FewShot_가이드_전후평가_JR1121-oss](<medication-guide/experiments/2026-12-07_FewShot_가이드_전후평가_JR1121-oss.md>)
- [2026-12-07_블라인드_채점표_few-shot_JR1121-oss](<medication-guide/experiments/2026-12-07_블라인드_채점표_few-shot_JR1121-oss.md>)
- [2026-12-10_FewShot_PR105_파일설명_JR1121-oss](<medication-guide/experiments/2026-12-10_FewShot_PR105_파일설명_JR1121-oss.md>)
- [2026-12-10_복약가이드_안전보정_검증_egod8514-hash](<medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md>)
- [2026-12-12_ChromaDB_가이드_참고자료_비교_egod8514-hash](<medication-guide/experiments/2026-12-12_ChromaDB_가이드_참고자료_비교_egod8514-hash.md>)
- [2026-12-15_FewShot_재평가_사례비교_JR1121-oss](<medication-guide/experiments/2026-12-15_FewShot_재평가_사례비교_JR1121-oss.md>)
- [2026-12-15_박트로반_처리과정_JR1121-oss](<medication-guide/experiments/2026-12-15_박트로반_처리과정_JR1121-oss.md>)
- [2026-12-15_블라인드_채점표_few-shot_JR1121-oss](<medication-guide/experiments/2026-12-15_블라인드_채점표_few-shot_JR1121-oss.md>)
- [2026-12-16_가이드_약종류_약효딱지_개선_thgPwls98](<medication-guide/experiments/2026-12-16_가이드_약종류_약효딱지_개선_thgPwls98.md>)
- [2026-12-17_FewShot_6차_111건_재평가_JR1121-oss](<medication-guide/experiments/2026-12-17_FewShot_6차_111건_재평가_JR1121-oss.md>)
- [2026-12-17_복약가이드_신규성분_검증_egod8514-hash](<medication-guide/experiments/2026-12-17_복약가이드_신규성분_검증_egod8514-hash.md>)
- [2026-12-21_복약가이드_AI_실험종합_egod8514-hash](<medication-guide/experiments/2026-12-21_복약가이드_AI_실험종합_egod8514-hash.md>)
- [2026-12-26_병명_증상_글_해석_규칙_thgPwls98](<medication-guide/guides/2026-12-26_병명_증상_글_해석_규칙_thgPwls98.md>)
- [2026-12-26_알레르기_같은성분_경고_규칙_thgPwls98](<medication-guide/guides/2026-12-26_알레르기_같은성분_경고_규칙_thgPwls98.md>)
- [2026-12-26_필요시약_집약_기록과_같은성분_경고_thgPwls98](<medication-guide/guides/2026-12-26_필요시약_집약_기록과_같은성분_경고_thgPwls98.md>)
- [2026-11-27_가이드_LLM_응답_예시_thgPwls98](<medication-guide/references/2026-11-27_가이드_LLM_응답_예시_thgPwls98.md>)
- [2026-11-27_가이드_약정보_레퍼런스_개선_인계_thgPwls98](<medication-guide/references/2026-11-27_가이드_약정보_레퍼런스_개선_인계_thgPwls98.md>)

### rag
- [2026-12-15_ChromaDB_비교실습_JR1121-oss](<rag/experiments/2026-12-15_ChromaDB_비교실습_JR1121-oss.md>)
- [2026-12-15_RAG_구조도_JR1121-oss](<rag/experiments/2026-12-15_RAG_구조도_JR1121-oss.md>)

### drug-data
- [2026-12-02_질병관리청_문서연결표_검수_JR1121-oss](<drug-data/references/2026-12-02_질병관리청_문서연결표_검수_JR1121-oss.md>)
- [2026-12-11_쉬운병명_상속_검수표_thgPwls98](<drug-data/references/2026-12-11_쉬운병명_상속_검수표_thgPwls98.md>)
- [2026-12-11_질병관리청_소아다빈도_판정초안_JR1121-oss](<drug-data/references/2026-12-11_질병관리청_소아다빈도_판정초안_JR1121-oss.md>)
- [2026-12-12_치과_템플릿_빈칸_표_JR1121-oss](<drug-data/references/2026-12-12_치과_템플릿_빈칸_표_JR1121-oss.md>)
- [2026-12-12_치과_템플릿_원문_대조_JR1121-oss](<drug-data/references/2026-12-12_치과_템플릿_원문_대조_JR1121-oss.md>)
- [2026-12-13_질병관리청_소아다빈도_검수_thgPwls98](<drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md>)
- [2026-12-14_쉬운병명_추가_검수표_thgPwls98](<drug-data/references/2026-12-14_쉬운병명_추가_검수표_thgPwls98.md>)
- [2026-12-14_치아외상_템플릿_원문_대조_JR1121-oss](<drug-data/references/2026-12-14_치아외상_템플릿_원문_대조_JR1121-oss.md>)
- [2026-12-21_질병관리청_소아다빈도_판정초안_JR1121-oss](<drug-data/references/2026-12-21_질병관리청_소아다빈도_판정초안_JR1121-oss.md>)
- [2026-12-22_쉬운병명_추가_검수표_2묶음_thgPwls98](<drug-data/references/2026-12-22_쉬운병명_추가_검수표_2묶음_thgPwls98.md>)
- [2026-12-22_쉬운병명_추가_검수표_염좌_지루피부염_thgPwls98](<drug-data/references/2026-12-22_쉬운병명_추가_검수표_염좌_지루피부염_thgPwls98.md>)

### integration
- [2026-12-22_가이드_단계표시_챗봇_스트리밍_kangkiwi](<integration/discussions/2026-12-22_가이드_단계표시_챗봇_스트리밍_kangkiwi.md>)
- [2026-12-16_소아6차_분할_중복검증_JR1121-oss](<integration/experiments/2026-12-16_소아6차_분할_중복검증_JR1121-oss.md>)
- [2026-12-30_API_응답시간_측정_thgPwls98](<integration/experiments/2026-12-30_API_응답시간_측정_thgPwls98.md>)

### frontend
- [2026-12-16_S04_복약단위_선택_JR1121-oss](<frontend/discussions/2026-12-16_S04_복약단위_선택_JR1121-oss.md>)
- [2026-12-26_보호자_화면_동기화_구조_thgPwls98](<frontend/guides/2026-12-26_보호자_화면_동기화_구조_thgPwls98.md>)
- [2026-12-29_복약_푸시_알림_구조_thgPwls98](<frontend/guides/2026-12-29_복약_푸시_알림_구조_thgPwls98.md>)
- [2026-12-29_새_디자인_화면_규칙_thgPwls98](<frontend/guides/2026-12-29_새_디자인_화면_규칙_thgPwls98.md>)

### privacy
- [2026-12-08_개인정보_민감정보_건강정보_구현_현황_JR1121-oss](<privacy/discussions/2026-12-08_개인정보_민감정보_건강정보_구현_현황_JR1121-oss.md>)
- [2026-12-10_개인정보_담당_이메일_설정_안내_JR1121-oss](<privacy/guides/2026-12-10_개인정보_담당_이메일_설정_안내_JR1121-oss.md>)
- [2026-12-08_개인정보_민감정보_건강정보_법적_구분_JR1121-oss](<privacy/references/2026-12-08_개인정보_민감정보_건강정보_법적_구분_JR1121-oss.md>)

### specifications
- [최종 요구사항 정의서 v2.0](<specifications/2026-12-24_최종_요구사항_정의서_team.md>)
- [2026-12-28_PRD_최종_JR1121-oss](<specifications/2026-12-28_PRD_최종_JR1121-oss.docx>)
- [2026-12-28_API_명세서_7기_JR1121-oss](<specifications/2026-12-28_API_명세서_7기_JR1121-oss.xlsx>)
- [2026-11-23_API_명세서_v1.0_kangkiwi](<specifications/2026-11-23_API_명세서_v1.0_kangkiwi.md>)
- [2026-11-24_ERD_v1.1_thgPwls98](<specifications/2026-11-24_ERD_v1.1_thgPwls98.md>)
- [2026-11-24_ERD_v1.2_thgPwls98](<specifications/2026-11-24_ERD_v1.2_thgPwls98.md>)
- [2026-12-02_API_명세서_반영_예정사항_egod8514-hash](<specifications/2026-12-02_API_명세서_반영_예정사항_egod8514-hash.md>)
- [2026-12-04_API_명세서_v2.0_thgPwls98](<specifications/2026-12-04_API_명세서_v2.0_thgPwls98.md>)
- [2026-12-04_MVP_요구사항_정의서_JR1121-oss](<specifications/2026-12-04_MVP_요구사항_정의서_JR1121-oss.md>)
- [2026-12-04_PRD_v2.0_soooni1229-art](<specifications/2026-12-04_PRD_v2.0_soooni1229-art.md>)
- [2026-12-18_프론트_백엔드_연결_점검_thgPwls98](<specifications/2026-12-18_프론트_백엔드_연결_점검_thgPwls98.md>)
- [2026-12-27_ERD_v1.3_kangkiwi](<specifications/2026-12-27_ERD_v1.3_kangkiwi.md>)
- [2026-12-30_평가_항목별_근거_thgPwls98](<specifications/2026-12-30_평가_항목별_근거_thgPwls98.md>)

### guides
- [2026-11-20_개발_가이드_thgPwls98](<guides/2026-11-20_개발_가이드_thgPwls98.md>)
- [2026-12-22_사용자_설문_안내_JR1121-oss](<guides/2026-12-22_사용자_설문_안내_JR1121-oss.md>)
- [2026-12-23_배포_준비_체크리스트_JR1121-oss](<guides/2026-12-23_배포_준비_체크리스트_JR1121-oss.md>)
- [2026-12-24_DB_백업과_장애_복구_JR1121-oss](<guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md>)

### discussions
- [2026-12-04_MVP_개선사항_JR1121-oss](<discussions/2026-12-04_MVP_개선사항_JR1121-oss.md>)
- [2026-12-24_DB_백업과_삭제_안내_문구_제안_JR1121-oss](<discussions/2026-12-24_DB_백업과_삭제_안내_문구_제안_JR1121-oss.md>)

### meetings
- [2026-11-16_회의록_thgPwls98](<meetings/2026-11-16_회의록_thgPwls98.md>)
- [2026-11-17_회의록_thgPwls98](<meetings/2026-11-17_회의록_thgPwls98.md>)
- [2026-11-18_멘토링_회의록_thgPwls98](<meetings/2026-11-18_멘토링_회의록_thgPwls98.md>)
- [2026-11-19_회의록_thgPwls98](<meetings/2026-11-19_회의록_thgPwls98.md>)
- [2026-11-20_회의록_egod8514-hash](<meetings/2026-11-20_회의록_egod8514-hash.md>)
- [2026-11-23_회의록_egod8514-hash](<meetings/2026-11-23_회의록_egod8514-hash.md>)
- [2026-11-24_멘토링_회의록_egod8514-hash](<meetings/2026-11-24_멘토링_회의록_egod8514-hash.md>)
- [2026-11-25_회의록_egod8514-hash](<meetings/2026-11-25_회의록_egod8514-hash.md>)
- [2026-11-26_회의록_egod8514-hash](<meetings/2026-11-26_회의록_egod8514-hash.md>)
- [2026-11-27_회의록_JR1121-oss](<meetings/2026-11-27_회의록_JR1121-oss.md>)
- [2026-11-30_회의록_egod8514-hash](<meetings/2026-11-30_회의록_egod8514-hash.md>)
- [2026-12-01_멘토링_회의록_egod8514-hash](<meetings/2026-12-01_멘토링_회의록_egod8514-hash.md>)
- [2026-12-02_회의록_egod8514-hash](<meetings/2026-12-02_회의록_egod8514-hash.md>)
- [2026-12-03_회의록_egod8514-hash](<meetings/2026-12-03_회의록_egod8514-hash.md>)
- [2026-12-04_회의록_egod8514-hash](<meetings/2026-12-04_회의록_egod8514-hash.md>)
- [2026-12-07_회의록_egod8514-hash](<meetings/2026-12-07_회의록_egod8514-hash.md>)
- [2026-12-08_멘토링_회의록_egod8514-hash](<meetings/2026-12-08_멘토링_회의록_egod8514-hash.md>)
- [2026-12-09_회의록_egod8514-hash](<meetings/2026-12-09_회의록_egod8514-hash.md>)
- [2026-12-10_회의록_egod8514-hash](<meetings/2026-12-10_회의록_egod8514-hash.md>)
- [2026-12-14_회의록_egod8514-hash](<meetings/2026-12-14_회의록_egod8514-hash.md>)
- [2026-12-15_회의록_egod8514-hash](<meetings/2026-12-15_회의록_egod8514-hash.md>)
- [2026-12-16_회의록_egod8514-hash](<meetings/2026-12-16_회의록_egod8514-hash.md>)
- [2026-12-22_멘토링_회의록_egod8514-hash](<meetings/2026-12-22_멘토링_회의록_egod8514-hash.md>)

### superpowers
- [2026-12-09-signup-email-verification-design](<superpowers/specs/2026-12-09-signup-email-verification-design.md>)

## 기존 상세 안내

`docs/`의 문서를 기능별 폴더로 정리했습니다. 새 문서는 아래 기준에 맞는 폴더에 두세요.

| 폴더 | 담는 문서 |
|---|---|
| [meetings/](meetings/) | 일반 회의록, 멘토링 회의록, MVP 회의록 |
| [specifications/](specifications/) | API 명세서, ERD, API 명세서 반영 예정 사항 |
| [guides/](guides/) | 개발 가이드, OCR 연동 안내, 약 데이터 노선도 |
| 기존 experiments/ (기능별 이동) | OCR 정확도·신뢰도 실험, 처방전·약봉투 비교 자료 |
| [discussions/](discussions/) | 팀 협의가 필요한 내용(보험코드 불일치, OCR 협의안, 상의할 내용) |
| 기존 references/ (기능별 이동) | LLM 응답 예시, 약 정보 레퍼런스, 질병관리청 참고 자료 |

파일 이름 규칙
- 회의록: `YYYY-MM-DD_회의록.md`
- 멘토링 회의록: `YYYY-MM-DD_멘토링_회의록.md` (회의록과 같은 `meetings/` 폴더)

## meetings/ — 회의록

| 날짜 | 문서 | 내용 |
|---|---|---|
| 2026-11-16 | [2026-11-16_회의록.md](meetings/2026-11-16_회의록_thgPwls98.md) | 회의록 |
| 2026-11-17 | [2026-11-17_회의록.md](meetings/2026-11-17_회의록_thgPwls98.md) | 데일리 스크럼 |
| 2026-11-18 | [2026-11-18_멘토링_회의록.md](meetings/2026-11-18_멘토링_회의록_thgPwls98.md) | 1회차 멘토링 |
| 2026-11-19 | [2026-11-19_회의록.md](meetings/2026-11-19_회의록_thgPwls98.md) | 1차 MVP 개발 방향 및 역할 분담 |
| 2026-11-20 | [2026-11-20_회의록.md](meetings/2026-11-20_회의록_egod8514-hash.md) | MVP 개발 범위 및 향후 작업 협의 |
| 2026-11-23 | [2026-11-23_회의록.md](meetings/2026-11-23_회의록_egod8514-hash.md) | API·ERD 설계 방향, 프론트엔드 기능·디자인 |
| 2026-11-24 | [2026-11-24_멘토링_회의록.md](meetings/2026-11-24_멘토링_회의록_egod8514-hash.md) | 멘토링 |
| 2026-11-25 | [2026-11-25_회의록.md](meetings/2026-11-25_회의록_egod8514-hash.md) | 주요 기능 점검, 디자인 개선, API·DB 설계 정비 |
| 2026-11-26 | [2026-11-26_회의록.md](meetings/2026-11-26_회의록_egod8514-hash.md) | 작업 진행 상황 공유 |
| 2026-11-27 | [2026-11-27_회의록.md](meetings/2026-11-27_회의록_JR1121-oss.md) | 맞춤형 가이드 점검, 화면 개선, 의약품·챗봇 연동 |
| 2026-11-30 | [2026-11-30_회의록.md](meetings/2026-11-30_회의록_egod8514-hash.md) | 개발 작업 통합 및 진행 상황 공유 |
| 2026-12-01 | [2026-12-01_회의록.md](meetings/2026-12-01_멘토링_회의록_egod8514-hash.md) | 회의록 |
| 2026-12-02 | [2026-12-02_회의록.md](meetings/2026-12-02_회의록_egod8514-hash.md) | 회의록 |

## specifications/ — 명세

- [PillyMate_API_명세서_v1.0.md](specifications/2026-11-23_API_명세서_v1.0_kangkiwi.md) — 1차 MVP API 명세서 v1.0 (제출본)
- [PillyMate_ERD_v1.3.md](specifications/2026-12-27_ERD_v1.3_kangkiwi.md) — **최신** ERD 설계서 v1.3 (12/29 main 코드, 마이그레이션 0~28번 반영)
- [PillyMate_ERD_v1.2.md](specifications/2026-11-24_ERD_v1.2_thgPwls98.md) — ERD 설계서 v1.2 (보관용)
- [PillyMate_ERD_v1.1.md](specifications/2026-11-24_ERD_v1.1_thgPwls98.md) — 1차 MVP ERD 설계서 v1.1 (보관용)
- [API_명세서_반영_예정사항_2026-12-02.md](specifications/2026-12-02_API_명세서_반영_예정사항_egod8514-hash.md) — 개발 완료 후 API 명세서에 일괄 반영할 내용
- [최종 요구사항 정의서 v2.0](<specifications/2026-12-24_최종_요구사항_정의서_team.md>) — 최종 요구사항 정의서
- [2026-12-28_PRD_최종_JR1121-oss](<specifications/2026-12-28_PRD_최종_JR1121-oss.docx>) — PRD 최종본
- [2026-12-28_API_명세서_7기_JR1121-oss](<specifications/2026-12-28_API_명세서_7기_JR1121-oss.xlsx>) — 제출 양식 API 명세서 (API 96개)
- [PillyMate_요구사항_정의서_1차_MVP_구현기준_2026-12-04.md](specifications/2026-12-04_MVP_요구사항_정의서_JR1121-oss.md) — 요구사항 정의서 v1.4를 1차 MVP 실제 구현 기준으로 다시 쓴 정의서
- [프론트_백엔드_연결_점검_2026-12-18.md](specifications/2026-12-18_프론트_백엔드_연결_점검_thgPwls98.md) — 화면이 부르는 API와 서버·DB가 어디까지 연결됐는지, 빠진 것과 안 쓰는 것

## guides/ — 개발 안내

- [복약 알림 설정 사용 안내](<guides/2026-12-24_복약알림_설정_사용안내_soooni1229-art.md>) — 기기별 복약 알림 설정 및 수신 문제 확인

- [DEVELOPMENT_GUIDE.md](guides/2026-11-20_개발_가이드_thgPwls98.md) — 디렉터리 구조 및 개발 시 주의사항
- [PillyMate_OCR_모듈_프론트엔드_연동_안내.md](ocr/guides/2026-11-24_OCR_프론트엔드_연동안내_thgPwls98.md) — OCR 모듈 프론트엔드 연동 안내
- [약_데이터_노선도/](drug-data/guides/약_데이터_노선도/) — 약 데이터가 어디서 읽혀 어디로 가는지 그린 노선도 (HTML, 내려받아 브라우저로 열기)
  - [drug_permit_노선도.html](drug-data/guides/약_데이터_노선도/drug_permit_노선도.html) — `app/data/drug_permit.csv`를 읽는 코드, 약효 분류 찾기 세 갈래(처방전·약봉투·둘 다), 이름 조각내기(`parse_name`), OCR 정확도 숫자(#135)
  - [drug_refs_노선도.html](drug-data/guides/약_데이터_노선도/drug_refs_노선도.html) — `drug_refs.json`을 만드는 스크립트 순서(todo → review → done), 가이드 참고자료로 쓰이는 길, 5차 세트 참고자료 숫자
- [개인정보_담당_이메일_설정_안내.md](privacy/guides/2026-12-10_개인정보_담당_이메일_설정_안내_JR1121-oss.md) — 동의 화면에 담당 이메일을 띄우는 `VITE_PRIVACY_CONTACT_EMAIL` 설정
- [배포_준비_체크리스트_2026-12-23.md](guides/2026-12-23_배포_준비_체크리스트_JR1121-oss.md) — EC2 생성 뒤 첫 배포까지: AWS 설정·서버 준비·`.prod.env`·머지 순서·스크립트가 안 하는 DB 기동과 마이그레이션·동작 확인
- [DB 백업과 장애 복구](<guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md>) — 매일 백업 설치, 장애 7가지의 증상·명령·확인·잃는 데이터, 복원 시험 기록
- [사용자_설문_안내.md](guides/2026-12-22_사용자_설문_안내_JR1121-oss.md) — 구글폼 설문 문항·안내 문구, 앱 링크를 띄우는 `VITE_SURVEY_URL` 설정, 결과 정리 방법

## experiments/ — 실험·비교

- [OCR_정확도_검증_2026-11-24.md](ocr/experiments/2026-11-24_OCR_정확도_검증_thgPwls98.md) — OCR 정확도 검증
- [OCR_정확도_검증_2차_2026-11-24.md](ocr/experiments/2026-11-24_OCR_정확도_검증_2차_thgPwls98.md) — OCR 정확도 검증 2차 (새로 생성한 40장)
- [OCR_보정전_신뢰도_실험결과_및_최소수정안_2026-12-02.md](ocr/experiments/2026-12-02_OCR_보정전_신뢰도_실험_egod8514-hash.md) — 보정 전 신뢰도 실험 결과와 최소 수정안
- [처방전_약봉투_가이드_차이_2026-11-30/](medication-guide/experiments/처방전_약봉투_가이드_차이_2026-11-30/README.md) — 처방전·약봉투 가이드 품질 차이 줄이기 (폴더 안 README에서 A1~A6·M3·O4 문서로 이어짐)
- [PR105_파일별_설명.md](medication-guide/experiments/2026-12-10_FewShot_PR105_파일설명_JR1121-oss.md) — #105 few-shot 가이드 평가 PR의 파일별 설명 (팀원 공유용, 나올 만한 질문 포함)
- [few-shot_지금코드_재평가_및_사례비교_2026-12-15.md](medication-guide/experiments/2026-12-15_FewShot_재평가_사례비교_JR1121-oss.md) — 지금 코드로 다시 잰 few-shot 전후 결과(78% → 95%(최종 예시)), 처방 1건 칸별 비교, 예시 문장 공식 원문 대조
- [few-shot_6차·111건_재평가_및_약사확인이유_양식_2026-12-17.md](medication-guide/experiments/2026-12-17_FewShot_6차_111건_재평가_JR1121-oss.md) — 소아 6차·111건으로 다시 잰 few-shot 전후 결과(111건 86% → 95%, 6차 안전 변형 62% → 82%), 약사 확인 이유 양식 50자 맞춤, P4 원인(예시 1 수정) 되돌리기, 서비스 가이드에 few-shot 켜기
- [가이드_약종류_식약처_미리조회_및_홈_약효딱지_개선_2026-12-16.md](medication-guide/experiments/2026-12-16_가이드_약종류_약효딱지_개선_thgPwls98.md) — 식약처 조회 실패 시 가이드 약 설명·약 종류 보완, 처방 등록 직후 미리 조회, 확정 직후 홈 약효 딱지 개선의 원인·해결·정량 전후 결과
- [OCR_다른양식_처방전_약표_머리글_인식_개선_2026-12-16.md](ocr/experiments/2026-12-16_OCR_처방전_머리글_인식개선_thgPwls98.md) — 약 표 머리글이 다른 처방전이 '다시 찍기'로 나오던 원인과 고친 방법, 전후 결과, 새 양식이 나왔을 때 확인하는 순서
- [OCR_다른양식_약봉투_읽기_및_195후속_개선_2026-12-17.md](ocr/experiments/2026-12-17_OCR_약봉투_양식개선_PR195_thgPwls98.md) — 배치가 다른 약봉투(b·c 양식) 읽기와 #195 후속 안전장치, 코드 리뷰에서 막은 위험 4가지, 6차 test 블라인드 5장 결과(약 5/11 → 11/11, 칸 52/99 → 99/99, 조용한 오류 0건)
- [복약가이드_신규성분_일반화_검증_2026-12-17.md](medication-guide/experiments/2026-12-17_복약가이드_신규성분_검증_egod8514-hash.md) — 기존 코드의 기존·신규 성분 일반화 비교(실험 1), 신규 성분으로 고친 #197(실험 2), 처음 보는 성분 58품목 독립 평가(실험 3), 그 뒤 고친 후처리(후속 개발)

## discussions/ — 협의

- [보험코드_불일치_처리_협의사항_2026-12-02.md](ocr/discussions/2026-12-02_보험코드_불일치_처리_협의사항_egod8514-hash.md) — 보험코드 불일치 처리 팀 협의사항
- [OCR_항목별_신뢰도_연동_협의안_2026-12-02.md](ocr/discussions/2026-12-02_OCR_항목별_신뢰도_협의_egod8514-hash.md) — OCR 항목별 신뢰도·보정 근거 연동 협의안
- [상의할 내용 정리_12-02.md](<medication-guide/discussions/2026-12-02_가이드_사람채점_협의_JR1121-oss.md>) — 가이드 사람 채점(v2): 고친 것과 팀이 정할 것
- [개인정보_민감정보_건강정보_구현_현황_2026-12-08.md](privacy/discussions/2026-12-08_개인정보_민감정보_건강정보_구현_현황_JR1121-oss.md) — 개인정보·건강정보 동의·저장·외부 전송·철회 구현 현황과 남은 과제
- [1차_MVP_개선사항_2026-12-04.md](discussions/2026-12-04_MVP_개선사항_JR1121-oss.md) — 1차 MVP 미구현·개선 항목, 2차 후보, 팀이 정할 것(질환군 분류·템플릿 개방·나이 기준일·가이드 다시 만들기)
- [가이드_단계표시_챗봇_스트리밍_검토_2026-12-22.md](integration/discussions/2026-12-22_가이드_단계표시_챗봇_스트리밍_kangkiwi.md) — 가이드와 챗봇의 시간·후처리 비교, 가이드 단계 표시 방법 3가지, 챗봇 스트리밍을 하지 않는 이유

## references/ — 참고 자료

- [가이드_LLM_응답_예시_2026-11-27.md](medication-guide/references/2026-11-27_가이드_LLM_응답_예시_thgPwls98.md) — 가이드 LLM 응답 예시
- [가이드_약정보_레퍼런스_개선_인계_2026-11-27.md](medication-guide/references/2026-11-27_가이드_약정보_레퍼런스_개선_인계_thgPwls98.md) — 가이드 약 정보(reference) 개선 작업 인계
- [질병관리청 문서 연결표 검수_12-02.md](<drug-data/references/2026-12-02_질병관리청_문서연결표_검수_JR1121-oss.md>) — 질병관리청 문서 연결표 검수 (`app/data/kcd_kdca_map.json`의 판단 근거)
- [개인정보_민감정보_건강정보_법적_구분_2026-12-08.md](privacy/references/2026-12-08_개인정보_민감정보_건강정보_법적_구분_JR1121-oss.md) — 개인정보·민감정보·건강정보의 법적 구분과 예시 (개인정보보호위원회 안내서·법령 원문 기준)
