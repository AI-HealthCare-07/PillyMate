# PillyMate 트러블슈팅 기록

GitHub에 merge된 PR 84개의 본문과 리뷰 코멘트 139개를 읽고 정리했다(#1–#87). 그 뒤 PR(#88–#97)도 같은 방식으로 이어서 넣었다.
항목마다 **문제 → 원인 → 해결 → 결과**를 적고, 끝에 작성자와 PR 번호를 붙였다.
작성자는 GitHub 아이디로 표시했다.

| 작성자 | 주 담당 |
|---|---|
| thgPwls98 | AI-1: OCR, 가이드 안전 장치, 약 정보 데이터 |
| JR1121-oss | AI-2: 가이드 생성·프롬프트·평가, 질환 안내, 가이드 화면 |
| kangkiwi | BE-1: 인증·공통, CI, 웹 푸시 / 챗봇 응급 판단·프롬프트·평가 |
| soooni1229-art | FE-1: 로그인·약관, 챗봇 화면, 이전 처방 |
| egod8514-hash | FE-2: 처방 업로드·확인 화면, 자녀, 복약 기록, 이미지 정리, 회의록 |


### 담당별 PR
| 작성자 | PR |
|---|---|
| thgPwls98 | #1, #22, #30, #33, #45, #49, #50, #53, #54, #56, #59, #63, #66, #68, #74, #79, #83, #85, #89, #97, #99, #117, #126, #127, #128, #135, #140, #145, #150, #154, #157, #160, #164, #168, #172, #177, #178, #179 |
| JR1121-oss | #28, #41, #44, #52, #58, #65, #69, #71, #72, #78, #82, #87, #88, #91, #103, #105, #107, #123, #132, #137, #138, #147, #151, #159, #165, #169, #171 |
| kangkiwi | #7, #11, #14, #15, #29, #31, #43, #55, #57, #62, #67, #73, #75, #81, #86, #94, #106, #109, #118, #125, #130, #136, #144, #146, #158, #167, #176 |
| soooni1229-art | #42, #61, #76, #131, #153 |
| egod8514-hash | #6, #38, #47, #60, #70, #77, #84, #90, #95, #114, #124, #152, #162, #166, #173, #184 |

---

개별 사례 483건을 분야별로 분리했다. 파일명 날짜는 관련 PR의 Git 기록을 기준으로 한다.

## 1. 인프라·개발 환경


- [AI 워커 컨테이너가 재시작을 반복함](troubleshooting/infrastructure/2026-11-20_AI_%EC%9B%8C%EC%BB%A4_%EC%BB%A8%ED%85%8C%EC%9D%B4%EB%84%88%EA%B0%80_%EC%9E%AC%EC%8B%9C%EC%9E%91%EC%9D%84_%EB%B0%98%EB%B3%B5%ED%95%A8_PR1_thgPwls98.md)
- [Refresh 토큰이 사실상 만료되지 않음](troubleshooting/infrastructure/2026-11-20_Refresh_%ED%86%A0%ED%81%B0%EC%9D%B4_%EC%82%AC%EC%8B%A4%EC%83%81_%EB%A7%8C%EB%A3%8C%EB%90%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR1_thgPwls98.md)
- [로컬에서 pytest가 DB에 접속하지 못함](troubleshooting/infrastructure/2026-11-20_%EB%A1%9C%EC%BB%AC%EC%97%90%EC%84%9C_pytest%EA%B0%80_DB%EC%97%90_%EC%A0%91%EC%86%8D%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%A8_PR1_thgPwls98.md)
- [ERD 제약을 Tortoise로 표현할 수 없음](troubleshooting/infrastructure/2026-11-24_ERD_%EC%A0%9C%EC%95%BD%EC%9D%84_Tortoise%EB%A1%9C_%ED%91%9C%ED%98%84%ED%95%A0_%EC%88%98_%EC%97%86%EC%9D%8C_PR22_thgPwls98.md)
- [`uv sync` 후 fastapi·aerich가 사라짐](troubleshooting/infrastructure/2026-11-25_uv_sync_%ED%9B%84_fastapi_aerich%EA%B0%80_%EC%82%AC%EB%9D%BC%EC%A7%90_PR28_JR1121-oss%C2%B7kangkiwi%C2%B7thgPwls98.md)
- [로컬 서버에서 OCR(502)과 챗봇(500)이 실패함](troubleshooting/infrastructure/2026-11-25_%EB%A1%9C%EC%BB%AC_%EC%84%9C%EB%B2%84%EC%97%90%EC%84%9C_OCR_502_%EA%B3%BC_%EC%B1%97%EB%B4%87_500_%EC%9D%B4_%EC%8B%A4%ED%8C%A8%ED%95%A8_PR28_JR1121-oss%C2%B7kangkiwi.md)
- [마이그레이션 번호가 겹침](troubleshooting/infrastructure/2026-11-25_%EB%A7%88%EC%9D%B4%EA%B7%B8%EB%A0%88%EC%9D%B4%EC%85%98_%EB%B2%88%ED%98%B8%EA%B0%80_%EA%B2%B9%EC%B9%A8_PR47_egod8514-hash.md)
- [dev로 가는 PR에서 CI가 한 번도 돌지 않음](troubleshooting/infrastructure/2026-11-26_dev%EB%A1%9C_%EA%B0%80%EB%8A%94_PR%EC%97%90%EC%84%9C_CI%EA%B0%80_%ED%95%9C_%EB%B2%88%EB%8F%84_%EB%8F%8C%EC%A7%80_%EC%95%8A%EC%9D%8C_PR31_kangkiwi.md)
- [가이드 약 정보 코드가 API 서버 이미지에 들어가지 않음](troubleshooting/infrastructure/2026-11-27_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%95%BD_%EC%A0%95%EB%B3%B4_%EC%BD%94%EB%93%9C%EA%B0%80_API_%EC%84%9C%EB%B2%84_%EC%9D%B4%EB%AF%B8%EC%A7%80%EC%97%90_%EB%93%A4%EC%96%B4%EA%B0%80%EC%A7%80_%EC%95%8A%EC%9D%8C_PR45_thgPwls98.md)
- [식약처 API가 느려 약 정보가 빠짐](troubleshooting/infrastructure/2026-12-02_%EC%8B%9D%EC%95%BD%EC%B2%98_API%EA%B0%80_%EB%8A%90%EB%A0%A4_%EC%95%BD_%EC%A0%95%EB%B3%B4%EA%B0%80_%EB%B9%A0%EC%A7%90_PR74_thgPwls98.md)
- [질병관리청 API가 TLS 연결 중에 끊김](troubleshooting/infrastructure/2026-12-03_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_API%EA%B0%80_TLS_%EC%97%B0%EA%B2%B0_%EC%A4%91%EC%97%90_%EB%81%8A%EA%B9%80_PR82_JR1121-oss.md)
- [1MB가 넘는 처방전 사진이 nginx에서 413으로 막힘](troubleshooting/infrastructure/2026-12-04_1MB%EA%B0%80_%EB%84%98%EB%8A%94_%EC%B2%98%EB%B0%A9%EC%A0%84_%EC%82%AC%EC%A7%84%EC%9D%B4_nginx%EC%97%90%EC%84%9C_413%EC%9C%BC%EB%A1%9C_%EB%A7%89%ED%9E%98_PR103_JR1121-oss.md)
- [운영에서 복약 알림(웹 푸시)이 실제 사용자에게 가지 않음](troubleshooting/infrastructure/2026-12-08_%EC%9A%B4%EC%98%81%EC%97%90%EC%84%9C_%EB%B3%B5%EC%95%BD_%EC%95%8C%EB%A6%BC_%EC%9B%B9_%ED%91%B8%EC%8B%9C_%EC%9D%B4_%EC%8B%A4%EC%A0%9C_%EC%82%AC%EC%9A%A9%EC%9E%90%EC%97%90%EA%B2%8C_%EA%B0%80%EC%A7%80_%EC%95%8A%EC%9D%8C_PR120_kangkiwi.md)
- [로컬에서 테스트를 돌리면 .env의 SMTP로 실제 법정대리인 인증번호 메일을 보내려 함](troubleshooting/infrastructure/2026-12-10_%EB%A1%9C%EC%BB%AC%EC%97%90%EC%84%9C_%ED%85%8C%EC%8A%A4%ED%8A%B8%EB%A5%BC_%EB%8F%8C%EB%A6%AC%EB%A9%B4_.env%EC%9D%98_SMTP%EB%A1%9C_%EC%8B%A4%EC%A0%9C_%EB%B2%95%EC%A0%95%EB%8C%80%EB%A6%AC%EC%9D%B8_%EC%9D%B8%EC%A6%9D%EB%B2%88%ED%98%B8_%EB%A9%94%EC%9D%BC_PR140_thgPwls98.md)
- [심평원 질병정보 API가 바쁠 때 공식 병명이 없는 것으로 넘어감](troubleshooting/infrastructure/2026-12-10_%EC%8B%AC%ED%8F%89%EC%9B%90_%EC%A7%88%EB%B3%91%EC%A0%95%EB%B3%B4_API%EA%B0%80_%EB%B0%94%EC%81%A0_%EB%95%8C_%EA%B3%B5%EC%8B%9D_%EB%B3%91%EB%AA%85%EC%9D%B4_%EC%97%86%EB%8A%94_%EA%B2%83%EC%9C%BC%EB%A1%9C_%EB%84%98%EC%96%B4%EA%B0%90_PR147_JR1121-oss.md)
- [약가마스터 새 판으로 순위표를 다시 만들자 미리 받던 약 107품목이 빠짐](troubleshooting/infrastructure/2026-12-10_%EC%95%BD%EA%B0%80%EB%A7%88%EC%8A%A4%ED%84%B0_%EC%83%88_%ED%8C%90%EC%9C%BC%EB%A1%9C_%EC%88%9C%EC%9C%84%ED%91%9C%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%A7%8C%EB%93%A4%EC%9E%90_%EB%AF%B8%EB%A6%AC_%EB%B0%9B%EB%8D%98_%EC%95%BD_107%ED%92%88%EB%AA%A9%EC%9D%B4_%EB%B9%A0%EC%A7%90_PR151_JR1121-oss.md)
- [DUR 표 테스트가 가끔 실패함 (가이드 두 개의 만든 시각이 1초 차이)](troubleshooting/infrastructure/2026-12-15_DUR_%ED%91%9C_%ED%85%8C%EC%8A%A4%ED%8A%B8%EA%B0%80_%EA%B0%80%EB%81%94_%EC%8B%A4%ED%8C%A8%ED%95%A8_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%91%90_%EA%B0%9C%EC%9D%98_%EB%A7%8C%EB%93%A0_%EC%8B%9C%EA%B0%81%EC%9D%B4_1%EC%B4%88_%EC%B0%A8%EC%9D%B4_PR175_JR1121-oss.md)
- [연결표 판정 초안 스크립트가 심평원 API 키가 없으면 시작하자마자 멈춤](troubleshooting/infrastructure/2026-12-15_%EC%97%B0%EA%B2%B0%ED%91%9C_%ED%8C%90%EC%A0%95_%EC%B4%88%EC%95%88_%EC%8A%A4%ED%81%AC%EB%A6%BD%ED%8A%B8%EA%B0%80_%EC%8B%AC%ED%8F%89%EC%9B%90_API_%ED%82%A4%EA%B0%80_%EC%97%86%EC%9C%BC%EB%A9%B4_%EC%8B%9C%EC%9E%91%ED%95%98%EC%9E%90%EB%A7%88%EC%9E%90_%EB%A9%88%EC%B6%A4_PR178_thgPwls98.md)
- [로컬에서 만든 초대 링크·복약 돌보미 공유 링크가 열리지 않음](troubleshooting/infrastructure/2026-12-18_%EB%A1%9C%EC%BB%AC%EC%97%90%EC%84%9C_%EB%A7%8C%EB%93%A0_%EC%B4%88%EB%8C%80_%EB%A7%81%ED%81%AC_%EB%B3%B5%EC%95%BD_%EB%8F%8C%EB%B3%B4%EB%AF%B8_%EA%B3%B5%EC%9C%A0_%EB%A7%81%ED%81%AC%EA%B0%80_%EC%97%B4%EB%A6%AC%EC%A7%80_%EC%95%8A%EC%9D%8C_PR204_thgPwls98.md)
- [HTTPS 적용 단계에서 certbot 권장 설정 파일을 받지 못함](troubleshooting/infrastructure/2026-12-23_HTTPS_%EC%A0%81%EC%9A%A9_%EB%8B%A8%EA%B3%84%EC%97%90%EC%84%9C_certbot_%EA%B6%8C%EC%9E%A5_%EC%84%A4%EC%A0%95_%ED%8C%8C%EC%9D%BC%EC%9D%84_%EB%B0%9B%EC%A7%80_%EB%AA%BB%ED%95%A8_PR248_JR1121-oss.md)
- [가이드 생성이 60초 가까이 걸리면 서버 안내(502) 대신 nginx 504가 날 수 있음](troubleshooting/infrastructure/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%83%9D%EC%84%B1%EC%9D%B4_60%EC%B4%88_%EA%B0%80%EA%B9%8C%EC%9D%B4_%EA%B1%B8%EB%A6%AC%EB%A9%B4_%EC%84%9C%EB%B2%84_%EC%95%88%EB%82%B4_502_%EB%8C%80%EC%8B%A0_nginx_504_PR247_JR1121-oss.md)
- [배포 예시 env(`envs/example.prod.env`)에 실제처럼 보이는 SECRET_KEY·DB 비밀번호가 들어 있음](troubleshooting/infrastructure/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EB%B0%B0%ED%8F%AC_%EC%98%88%EC%8B%9C_env_envs_example.prod.env_%EC%97%90_%EC%8B%A4%EC%A0%9C%EC%B2%98%EB%9F%BC_%EB%B3%B4%EC%9D%B4%EB%8A%94_PR247_JR1121-oss.md)

**새 테스트 파일 하나 때문에 CI에서 뒤에 도는 DB 테스트가 모두 실패함 (`There is no current event loop`)**
- 원인: `test_guide_turn.py`가 `asyncio.run()`을 썼다. `asyncio.run()`은 끝나면서 현재 이벤트 루프 설정을 지우는데, 뒤에 도는 DB 테스트(tortoise)는 `conftest.py`가 처음에 정해 둔 그 루프를 찾는다. 앞에서 DB 테스트가 한 번이라도 돈 뒤일 때만 깨져서, 파일 하나만 돌리면 통과한다.
- 해결: 다른 테스트처럼 `async def` 테스트로 바꿨다(`asyncio_mode=auto`). 확인하는 내용은 그대로다.
- 결과: 전체 백엔드 테스트 실패 255개 → 0개 (Python 3.13, MySQL 8.0)
- egod8514-hash · #260

## 2. OCR


- [약봉투 처방일이 항상 null](troubleshooting/ocr/2026-11-26_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%B2%98%EB%B0%A9%EC%9D%BC%EC%9D%B4_%ED%95%AD%EC%83%81_null_PR33_thgPwls98.md)
- [약봉투 '1앰플'이 '1mL'로 저장됨 (양이 절반으로 보임)](troubleshooting/ocr/2026-11-27_%EC%95%BD%EB%B4%89%ED%88%AC_1%EC%95%B0%ED%94%8C_%EC%9D%B4_1mL_%EB%A1%9C_%EC%A0%80%EC%9E%A5%EB%90%A8_%EC%96%91%EC%9D%B4_%EC%A0%88%EB%B0%98%EC%9C%BC%EB%A1%9C_%EB%B3%B4%EC%9E%84_PR41_JR1121-oss.md)
- [약 이름 오타](troubleshooting/ocr/2026-11-30_%EC%95%BD_%EC%9D%B4%EB%A6%84_%EC%98%A4%ED%83%80_PR50_thgPwls98.md)
- [영수증 표로 읽은 약봉투가 그대로 통과함](troubleshooting/ocr/2026-11-30_%EC%98%81%EC%88%98%EC%A6%9D_%ED%91%9C%EB%A1%9C_%EC%9D%BD%EC%9D%80_%EC%95%BD%EB%B4%89%ED%88%AC%EA%B0%80_%EA%B7%B8%EB%8C%80%EB%A1%9C_%ED%86%B5%EA%B3%BC%ED%95%A8_PR50_thgPwls98.md)
- [처방전 약 표를 통째로 놓침](troubleshooting/ocr/2026-11-30_%EC%B2%98%EB%B0%A9%EC%A0%84_%EC%95%BD_%ED%91%9C%EB%A5%BC_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EB%86%93%EC%B9%A8_PR50_thgPwls98.md)
- [필요시 약을 매일 먹는 약으로 읽음](troubleshooting/ocr/2026-11-30_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD%EC%9D%84_%EB%A7%A4%EC%9D%BC_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EC%9D%8C_PR50_thgPwls98%C2%B7kangkiwi.md)
- [흡입 현탁액을 시럽으로 판단함](troubleshooting/ocr/2026-11-30_%ED%9D%A1%EC%9E%85_%ED%98%84%ED%83%81%EC%95%A1%EC%9D%84_%EC%8B%9C%EB%9F%BD%EC%9C%BC%EB%A1%9C_%ED%8C%90%EB%8B%A8%ED%95%A8_PR50_thgPwls98.md)
- [약 이름과 보험코드가 서로 다른 약을 가리킴](troubleshooting/ocr/2026-12-02_%EC%95%BD_%EC%9D%B4%EB%A6%84%EA%B3%BC_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C%EA%B0%80_%EC%84%9C%EB%A1%9C_%EB%8B%A4%EB%A5%B8_%EC%95%BD%EC%9D%84_%EA%B0%80%EB%A6%AC%ED%82%B4_PR77_egod8514-hash%C2%B7thgPwls98.md)
- [신뢰도 경고가 너무 많거나, 실제 오독을 놓침](troubleshooting/ocr/2026-12-03_%EC%8B%A0%EB%A2%B0%EB%8F%84_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EB%84%88%EB%AC%B4_%EB%A7%8E%EA%B1%B0%EB%82%98_%EC%8B%A4%EC%A0%9C_%EC%98%A4%EB%8F%85%EC%9D%84_%EB%86%93%EC%B9%A8_PR79_thgPwls98.md)
- [붙이는 약 '패취'의 제형·경로를 정하지 못함](troubleshooting/ocr/2026-12-07_%EB%B6%99%EC%9D%B4%EB%8A%94_%EC%95%BD_%ED%8C%A8%EC%B7%A8_%EC%9D%98_%EC%A0%9C%ED%98%95_%EA%B2%BD%EB%A1%9C%EB%A5%BC_%EC%A0%95%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%A8_PR117_thgPwls98.md)
- [CLOVA가 숫자 뒤에 점을 붙여 읽으면 처방일·총 일수가 빈칸이 됨](troubleshooting/ocr/2026-12-09_CLOVA%EA%B0%80_%EC%88%AB%EC%9E%90_%EB%92%A4%EC%97%90_%EC%A0%90%EC%9D%84_%EB%B6%99%EC%97%AC_%EC%9D%BD%EC%9C%BC%EB%A9%B4_%EC%B2%98%EB%B0%A9%EC%9D%BC_%EC%B4%9D_%EC%9D%BC%EC%88%98%EA%B0%80_%EB%B9%88%EC%B9%B8%EC%9D%B4_%EB%90%A8_PR135_thgPwls98.md)
- ['~액'으로만 끝나는 먹는 물약(케프라액)의 제형·경로를 정하지 못함](troubleshooting/ocr/2026-12-09_%EC%95%A1_%EC%9C%BC%EB%A1%9C%EB%A7%8C_%EB%81%9D%EB%82%98%EB%8A%94_%EB%A8%B9%EB%8A%94_%EB%AC%BC%EC%95%BD_%EC%BC%80%ED%94%84%EB%9D%BC%EC%95%A1_%EC%9D%98_%EC%A0%9C%ED%98%95_%EA%B2%BD%EB%A1%9C%EB%A5%BC_%EC%A0%95%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%A8_PR135_thgPwls98.md)
- [0.25정을 25정으로 읽는데 확인 표시가 없음 (용량 100배)](troubleshooting/ocr/2026-12-16_0.25%EC%A0%95%EC%9D%84_25%EC%A0%95%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EB%8A%94%EB%8D%B0_%ED%99%95%EC%9D%B8_%ED%91%9C%EC%8B%9C%EA%B0%80_%EC%97%86%EC%9D%8C_%EC%9A%A9%EB%9F%89_100%EB%B0%B0_PR187_thgPwls98.md)
- [약봉투에서 뒤쪽 약이 통째로 사라짐](troubleshooting/ocr/2026-12-16_%EC%95%BD%EB%B4%89%ED%88%AC%EC%97%90%EC%84%9C_%EB%92%A4%EC%AA%BD_%EC%95%BD%EC%9D%B4_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EC%82%AC%EB%9D%BC%EC%A7%90_PR187_thgPwls98.md)
- [허가 품목명에 대괄호가 있으면 약 이름에 성분 글자가 붙어 나옴 (듀오넥스건조시럽)](troubleshooting/ocr/2026-12-16_%ED%97%88%EA%B0%80_%ED%92%88%EB%AA%A9%EB%AA%85%EC%97%90_%EB%8C%80%EA%B4%84%ED%98%B8%EA%B0%80_%EC%9E%88%EC%9C%BC%EB%A9%B4_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%97%90_%EC%84%B1%EB%B6%84_%EA%B8%80%EC%9E%90%EA%B0%80_%EB%B6%99%EC%96%B4_%EB%82%98%EC%98%B4_%EB%93%80%EC%98%A4%EB%84%A5%EC%8A%A4%EA%B1%B4%EC%A1%B0_PR192_kangkiwi.md)
- [배치가 다른 분리형 약봉투(b·c 양식)에서 약을 못 읽거나 이름과 숫자가 엇갈림](troubleshooting/ocr/2026-12-17_%EB%B0%B0%EC%B9%98%EA%B0%80_%EB%8B%A4%EB%A5%B8_%EB%B6%84%EB%A6%AC%ED%98%95_%EC%95%BD%EB%B4%89%ED%88%AC_b_c_%EC%96%91%EC%8B%9D_%EC%97%90%EC%84%9C_%EC%95%BD%EC%9D%84_%EB%AA%BB_%EC%9D%BD%EA%B1%B0%EB%82%98_%EC%9D%B4%EB%A6%84%EA%B3%BC_%EC%88%AB%EC%9E%90%EA%B0%80_PR200_thgPwls98.md)
- [약 표 머리글이 다른 처방전이 계속 '다시 찍기'로 나옴](troubleshooting/ocr/2026-12-17_%EC%95%BD_%ED%91%9C_%EB%A8%B8%EB%A6%AC%EA%B8%80%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%9D%B4_%EA%B3%84%EC%86%8D_%EB%8B%A4%EC%8B%9C_%EC%B0%8D%EA%B8%B0_%EB%A1%9C_%EB%82%98%EC%98%B4_PR195_JR1121-oss.md)
- [약봉투 `〔분류〕` 대괄호가 빠지면 약이 조용히 누락되고 `OK`로 통과됨 · `-` 없는 조제일을 못 읽음](troubleshooting/ocr/2026-12-17_%EC%95%BD%EB%B4%89%ED%88%AC_%EB%B6%84%EB%A5%98_%EB%8C%80%EA%B4%84%ED%98%B8%EA%B0%80_%EB%B9%A0%EC%A7%80%EB%A9%B4_%EC%95%BD%EC%9D%B4_%EC%A1%B0%EC%9A%A9%ED%9E%88_%EB%88%84%EB%9D%BD%EB%90%98%EA%B3%A0_OK_%EB%A1%9C_%ED%86%B5%EA%B3%BC%EB%90%A8_-_%EC%97%86%EB%8A%94_PR200_thgPwls98.md)
- [처방전 필요시 약의 하루 최대 횟수가 사라지고, 목록에 없는 증상 표현은 묻지 않음](troubleshooting/ocr/2026-12-17_%EC%B2%98%EB%B0%A9%EC%A0%84_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD%EC%9D%98_%ED%95%98%EB%A3%A8_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EA%B0%80_%EC%82%AC%EB%9D%BC%EC%A7%80%EA%B3%A0_%EB%AA%A9%EB%A1%9D%EC%97%90_%EC%97%86%EB%8A%94_%EC%A6%9D%EC%83%81_%ED%91%9C%ED%98%84%EC%9D%80_%EB%AC%BB%EC%A7%80_PR200_thgPwls98.md)
- [OCR이 '포타겔'·'알마겔'처럼 짧게 적힌 먹는 겔을 바르는 약으로 봄](troubleshooting/ocr/2026-12-23_OCR%EC%9D%B4_%ED%8F%AC%ED%83%80%EA%B2%94_%EC%95%8C%EB%A7%88%EA%B2%94_%EC%B2%98%EB%9F%BC_%EC%A7%A7%EA%B2%8C_%EC%A0%81%ED%9E%8C_%EB%A8%B9%EB%8A%94_%EA%B2%94%EC%9D%84_%EB%B0%94%EB%A5%B4%EB%8A%94_%EC%95%BD%EC%9C%BC%EB%A1%9C_%EB%B4%84_PR242_thgPwls98.md)

## 3. 복약 가이드 — 약 정보 연결


- [로코이드크림이 히드로코르티손 문서에 연결됨](troubleshooting/drug-data/2026-11-27_%EB%A1%9C%EC%BD%94%EC%9D%B4%EB%93%9C%ED%81%AC%EB%A6%BC%EC%9D%B4_%ED%9E%88%EB%93%9C%EB%A1%9C%EC%BD%94%EB%A5%B4%ED%8B%B0%EC%86%90_%EB%AC%B8%EC%84%9C%EC%97%90_%EC%97%B0%EA%B2%B0%EB%90%A8_PR45_thgPwls98.md)
- [약봉투 약의 약효가 '확인 중'으로 나옴](troubleshooting/drug-data/2026-11-30_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%95%BD%EC%9D%98_%EC%95%BD%ED%9A%A8%EA%B0%80_%ED%99%95%EC%9D%B8_%EC%A4%91_%EC%9C%BC%EB%A1%9C_%EB%82%98%EC%98%B4_PR50_thgPwls98.md)
- [처방전과 약봉투로 같은 약을 올려도 가이드가 다름](troubleshooting/drug-data/2026-11-30_%EC%B2%98%EB%B0%A9%EC%A0%84%EA%B3%BC_%EC%95%BD%EB%B4%89%ED%88%AC%EB%A1%9C_%EA%B0%99%EC%9D%80_%EC%95%BD%EC%9D%84_%EC%98%AC%EB%A0%A4%EB%8F%84_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EB%8B%A4%EB%A6%84_PR50_thgPwls98.md)
- [OCR 뒤 가이드가 약을 알아보지 못함](troubleshooting/drug-data/2026-12-01_OCR_%EB%92%A4_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EC%95%BD%EC%9D%84_%EC%95%8C%EC%95%84%EB%B3%B4%EC%A7%80_%EB%AA%BB%ED%95%A8_PR52_JR1121-oss.md)
- [약봉투 풀미코트터부헬러가 레스퓰 문서에 붙고, 약사 확인이 꺼짐](troubleshooting/drug-data/2026-12-02_%EC%95%BD%EB%B4%89%ED%88%AC_%ED%92%80%EB%AF%B8%EC%BD%94%ED%8A%B8%ED%84%B0%EB%B6%80%ED%97%AC%EB%9F%AC%EA%B0%80_%EB%A0%88%EC%8A%A4%ED%93%B0_%EB%AC%B8%EC%84%9C%EC%97%90_%EB%B6%99%EA%B3%A0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8%EC%9D%B4_%EA%BA%BC%EC%A7%90_PR71_JR1121-oss.md)
- [처방전 약 29개의 약효가 빈칸](troubleshooting/drug-data/2026-12-02_%EC%B2%98%EB%B0%A9%EC%A0%84_%EC%95%BD_29%EA%B0%9C%EC%9D%98_%EC%95%BD%ED%9A%A8%EA%B0%80_%EB%B9%88%EC%B9%B8_PR66_thgPwls98.md)
- [이름으로 찾은 약이 다른 함량 품목에 '같은 제품'으로 연결됨 (알레그라정30밀리그람 → 120mg 문서)](troubleshooting/drug-data/2026-12-08_%EC%9D%B4%EB%A6%84%EC%9C%BC%EB%A1%9C_%EC%B0%BE%EC%9D%80_%EC%95%BD%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%ED%95%A8%EB%9F%89_%ED%92%88%EB%AA%A9%EC%97%90_%EA%B0%99%EC%9D%80_%EC%A0%9C%ED%92%88_%EC%9C%BC%EB%A1%9C_%EC%97%B0%EA%B2%B0%EB%90%A8_%EC%95%8C%EB%A0%88%EA%B7%B8%EB%9D%BC%EC%A0%9530%EB%B0%80_PR127_thgPwls98.md)
- [처방전으로 올린 약 5개의 약효가 '모름' (아스피린프로텍트정·케프라액·미니린멜트·콘서타·씬지로이드)](troubleshooting/drug-data/2026-12-09_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%9C%BC%EB%A1%9C_%EC%98%AC%EB%A6%B0_%EC%95%BD_5%EA%B0%9C%EC%9D%98_%EC%95%BD%ED%9A%A8%EA%B0%80_%EB%AA%A8%EB%A6%84_%EC%95%84%EC%8A%A4%ED%94%BC%EB%A6%B0%ED%94%84%EB%A1%9C%ED%85%8D%ED%8A%B8%EC%A0%95_%EC%BC%80%ED%94%84%EB%9D%BC%EC%95%A1_%EB%AF%B8%EB%8B%88%EB%A6%B0%EB%A9%9C%ED%8A%B8_PR138_JR1121-oss.md)
- [허가 품목명에 괄호가 두 겹이면 약효 조회에서 그 품목을 찾지 못함 (오구멘틴정)](troubleshooting/drug-data/2026-12-09_%ED%97%88%EA%B0%80_%ED%92%88%EB%AA%A9%EB%AA%85%EC%97%90_%EA%B4%84%ED%98%B8%EA%B0%80_%EB%91%90_%EA%B2%B9%EC%9D%B4%EB%A9%B4_%EC%95%BD%ED%9A%A8_%EC%A1%B0%ED%9A%8C%EC%97%90%EC%84%9C_%EA%B7%B8_%ED%92%88%EB%AA%A9%EC%9D%84_%EC%B0%BE%EC%A7%80_%EB%AA%BB%ED%95%A8_%EC%98%A4%EA%B5%AC%EB%A9%98%ED%8B%B4_PR137_JR1121-oss.md)
- [복합제 약 이름의 '/' 함량과 괄호 속 성분을 읽지 못함 — 약효를 못 찾고, 다른 함량 품목이 '같은 제품'이 됨 (글루코반스정500/2.5 ↔ 500/5)](troubleshooting/drug-data/2026-12-10_%EB%B3%B5%ED%95%A9%EC%A0%9C_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%98_%ED%95%A8%EB%9F%89%EA%B3%BC_%EA%B4%84%ED%98%B8_%EC%86%8D_%EC%84%B1%EB%B6%84%EC%9D%84_%EC%9D%BD%EC%A7%80_%EB%AA%BB%ED%95%A8_%EC%95%BD%ED%9A%A8%EB%A5%BC_%EB%AA%BB_%EC%B0%BE%EA%B3%A0_%EB%8B%A4%EB%A5%B8_%ED%95%A8_PR142_JR1121-oss.md)
- [약봉투에서 염 낱말이 빠진 이름('…레보세티리진정')이 허가 문서를 못 찾음](troubleshooting/drug-data/2026-12-11_%EC%95%BD%EB%B4%89%ED%88%AC%EC%97%90%EC%84%9C_%EC%97%BC_%EB%82%B1%EB%A7%90%EC%9D%B4_%EB%B9%A0%EC%A7%84_%EC%9D%B4%EB%A6%84_%EB%A0%88%EB%B3%B4%EC%84%B8%ED%8B%B0%EB%A6%AC%EC%A7%84%EC%A0%95_%EC%9D%B4_%ED%97%88%EA%B0%80_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EB%AA%BB_%EC%B0%BE%EC%9D%8C_PR152_egod8514-hash.md)
- [약효 배지 성분 표가 서버와 프론트에 따로 있어 한쪽만 고치면 어긋날 수 있음](troubleshooting/drug-data/2026-12-11_%EC%95%BD%ED%9A%A8_%EB%B0%B0%EC%A7%80_%EC%84%B1%EB%B6%84_%ED%91%9C%EA%B0%80_%EC%84%9C%EB%B2%84%EC%99%80_%ED%94%84%EB%A1%A0%ED%8A%B8%EC%97%90_%EB%94%B0%EB%A1%9C_%EC%9E%88%EC%96%B4_%ED%95%9C%EC%AA%BD%EB%A7%8C_%EA%B3%A0%EC%B9%98%EB%A9%B4_%EC%96%B4%EA%B8%8B%EB%82%A0_%EC%88%98_%EC%9E%88_PR159_JR1121-oss.md)
- [홈 '오늘 먹을 약' 약효 배지가 식약처 API 시간 초과로 빔 (같은 약이 확정 화면에서는 나옴)](troubleshooting/drug-data/2026-12-11_%ED%99%88_%EC%98%A4%EB%8A%98_%EB%A8%B9%EC%9D%84_%EC%95%BD_%EC%95%BD%ED%9A%A8_%EB%B0%B0%EC%A7%80%EA%B0%80_%EC%8B%9D%EC%95%BD%EC%B2%98_API_%EC%8B%9C%EA%B0%84_%EC%B4%88%EA%B3%BC%EB%A1%9C_%EB%B9%94_%EA%B0%99%EC%9D%80_%EC%95%BD%EC%9D%B4_%ED%99%95%EC%A0%95_PR150_thgPwls98%C2%B7JR1121-oss.md)
- [이름이 비슷하거나 성분이 같은 다른 약의 정보가 연결됨 (쓰는 곳이 다른 약, 보험코드가 다른 약)](troubleshooting/drug-data/2026-12-14_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%B9%84%EC%8A%B7%ED%95%98%EA%B1%B0%EB%82%98_%EC%84%B1%EB%B6%84%EC%9D%B4_%EA%B0%99%EC%9D%80_%EB%8B%A4%EB%A5%B8_%EC%95%BD%EC%9D%98_%EC%A0%95%EB%B3%B4%EA%B0%80_%EC%97%B0%EA%B2%B0%EB%90%A8_%EC%93%B0%EB%8A%94_%EA%B3%B3%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%95%BD_PR166_egod8514-hash.md)
- [식약처 조회가 한 번 시간 초과되면 1시간 동안 가이드에 약 설명과 약 종류가 나오지 않음 (모닝엘시럽 등)](troubleshooting/drug-data/2026-12-16_%EC%8B%9D%EC%95%BD%EC%B2%98_%EC%A1%B0%ED%9A%8C%EA%B0%80_%ED%95%9C_%EB%B2%88_%EC%8B%9C%EA%B0%84_%EC%B4%88%EA%B3%BC%EB%90%98%EB%A9%B4_1%EC%8B%9C%EA%B0%84_%EB%8F%99%EC%95%88_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EC%95%BD_%EC%84%A4%EB%AA%85%EA%B3%BC_%EC%95%BD_%EC%A2%85%EB%A5%98_PR193_thgPwls98.md)
- [철분제 성분 낱말이 어린이 철분 시럽(헤모니아에프시럽)을 놓치고, 인 결합제 2개를 철분제로 봄](troubleshooting/drug-data/2026-12-21_%EC%B2%A0%EB%B6%84%EC%A0%9C_%EC%84%B1%EB%B6%84_%EB%82%B1%EB%A7%90%EC%9D%B4_%EC%96%B4%EB%A6%B0%EC%9D%B4_%EC%B2%A0%EB%B6%84_%EC%8B%9C%EB%9F%BD_%ED%97%A4%EB%AA%A8%EB%8B%88%EC%95%84%EC%97%90%ED%94%84%EC%8B%9C%EB%9F%BD_%EC%9D%84_%EB%86%93%EC%B9%98%EA%B3%A0_%EC%9D%B8_%EA%B2%B0%ED%95%A9%EC%A0%9C_PR223_JR1121-oss.md)
- [만 2-5세에게 처방된 씨잘액 카드에 '6세 미만 금기'가 나옴](troubleshooting/drug-data/2026-12-23_%EB%A7%8C_2-5%EC%84%B8%EC%97%90%EA%B2%8C_%EC%B2%98%EB%B0%A9%EB%90%9C_%EC%94%A8%EC%9E%98%EC%95%A1_%EC%B9%B4%EB%93%9C%EC%97%90_6%EC%84%B8_%EB%AF%B8%EB%A7%8C_%EA%B8%88%EA%B8%B0_%EA%B0%80_%EB%82%98%EC%98%B4_PR241_JR1121-oss.md)
- [보험코드와 약 이름이 다른 제품을 가리키면 보험코드 제품의 보관·제품 정보가 나감](troubleshooting/drug-data/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C%EC%99%80_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88%EC%9D%84_%EA%B0%80%EB%A6%AC%ED%82%A4%EB%A9%B4_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C_%EC%A0%9C%ED%92%88%EC%9D%98_%EB%B3%B4%EA%B4%80_%EC%A0%9C%ED%92%88_%EC%A0%95%EB%B3%B4%EA%B0%80_PR162_egod8514-hash.md)

## 4. 복약 가이드 — 안전 장치


- [부작용이 7개 등으로 많으면 가이드 전체가 fallback으로 떨어짐](troubleshooting/medication-guide-safety/2026-11-27_%EB%B6%80%EC%9E%91%EC%9A%A9%EC%9D%B4_7%EA%B0%9C_%EB%93%B1%EC%9C%BC%EB%A1%9C_%EB%A7%8E%EC%9C%BC%EB%A9%B4_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%A0%84%EC%B2%B4%EA%B0%80_fallback%EC%9C%BC%EB%A1%9C_%EB%96%A8%EC%96%B4%EC%A7%90_PR65_JR1121-oss%C2%B7thgPwls98.md)
- [알레르기 약사 확인 이유가 덮어써짐](troubleshooting/medication-guide-safety/2026-11-27_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EB%8D%AE%EC%96%B4%EC%8D%A8%EC%A7%90_PR45_thgPwls98%C2%B7JR1121-oss.md)
- [다른 제품 문서의 보관법이 나감 (냉장 약이 '실온 보관'으로 안내됨)](troubleshooting/medication-guide-safety/2026-11-30_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88_%EB%AC%B8%EC%84%9C%EC%9D%98_%EB%B3%B4%EA%B4%80%EB%B2%95%EC%9D%B4_%EB%82%98%EA%B0%90_%EB%83%89%EC%9E%A5_%EC%95%BD%EC%9D%B4_%EC%8B%A4%EC%98%A8_%EB%B3%B4%EA%B4%80_%EC%9C%BC%EB%A1%9C_%EC%95%88%EB%82%B4%EB%90%A8_PR50_thgPwls98.md)
- [약봉투로 올리면 DUR 연령 금기 약사 확인이 꺼짐](troubleshooting/medication-guide-safety/2026-12-01_%EC%95%BD%EB%B4%89%ED%88%AC%EB%A1%9C_%EC%98%AC%EB%A6%AC%EB%A9%B4_DUR_%EC%97%B0%EB%A0%B9_%EA%B8%88%EA%B8%B0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8%EC%9D%B4_%EA%BA%BC%EC%A7%90_PR63_thgPwls98.md)
- [외용약 1회 양에 단위가 없음](troubleshooting/medication-guide-safety/2026-12-01_%EC%99%B8%EC%9A%A9%EC%95%BD_1%ED%9A%8C_%EC%96%91%EC%97%90_%EB%8B%A8%EC%9C%84%EA%B0%80_%EC%97%86%EC%9D%8C_PR54_thgPwls98.md)
- [필요시 간격 '4~6시간'이 '4시간'으로 잘림](troubleshooting/medication-guide-safety/2026-12-01_%ED%95%84%EC%9A%94%EC%8B%9C_%EA%B0%84%EA%B2%A9_4_6%EC%8B%9C%EA%B0%84_%EC%9D%B4_4%EC%8B%9C%EA%B0%84_%EC%9C%BC%EB%A1%9C_%EC%9E%98%EB%A6%BC_PR54_thgPwls98.md)
- [해열제 교차복용 간격(2시간)이 그 약의 복용 간격으로 들어감](troubleshooting/medication-guide-safety/2026-12-01_%ED%95%B4%EC%97%B4%EC%A0%9C_%EA%B5%90%EC%B0%A8%EB%B3%B5%EC%9A%A9_%EA%B0%84%EA%B2%A9_2%EC%8B%9C%EA%B0%84_%EC%9D%B4_%EA%B7%B8_%EC%95%BD%EC%9D%98_%EB%B3%B5%EC%9A%A9_%EA%B0%84%EA%B2%A9%EC%9C%BC%EB%A1%9C_%EB%93%A4%EC%96%B4%EA%B0%90_PR53_thgPwls98.md)
- [알레르기 충돌 약에 경고가 약함](troubleshooting/medication-guide-safety/2026-12-02_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%B6%A9%EB%8F%8C_%EC%95%BD%EC%97%90_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EC%95%BD%ED%95%A8_PR69_JR1121-oss.md)
- [필요시 약 간격·최대 횟수가 빠지고, 나이 금기가 LLM 출력에만 맡겨짐](troubleshooting/medication-guide-safety/2026-12-02_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD_%EA%B0%84%EA%B2%A9_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EA%B0%80_%EB%B9%A0%EC%A7%80%EA%B3%A0_%EB%82%98%EC%9D%B4_%EA%B8%88%EA%B8%B0%EA%B0%80_LLM_%EC%B6%9C%EB%A0%A5%EC%97%90%EB%A7%8C_%EB%A7%A1%EA%B2%A8%EC%A7%90_PR65_JR1121-oss.md)
- [흡입기·코 스프레이 1회 양이 숫자만 보임](troubleshooting/medication-guide-safety/2026-12-02_%ED%9D%A1%EC%9E%85%EA%B8%B0_%EC%BD%94_%EC%8A%A4%ED%94%84%EB%A0%88%EC%9D%B4_1%ED%9A%8C_%EC%96%91%EC%9D%B4_%EC%88%AB%EC%9E%90%EB%A7%8C_%EB%B3%B4%EC%9E%84_PR72_JR1121-oss.md)
- [복합 감기약이 이름 낱말 때문에 엉뚱한 성분으로 잡힘](troubleshooting/medication-guide-safety/2026-12-03_%EB%B3%B5%ED%95%A9_%EA%B0%90%EA%B8%B0%EC%95%BD%EC%9D%B4_%EC%9D%B4%EB%A6%84_%EB%82%B1%EB%A7%90_%EB%95%8C%EB%AC%B8%EC%97%90_%EC%97%89%EB%9A%B1%ED%95%9C_%EC%84%B1%EB%B6%84%EC%9C%BC%EB%A1%9C_%EC%9E%A1%ED%9E%98_PR89_thgPwls98.md)
- [유당이 없는 어린이부루펜시럽이 갈락토오스 불내성에 걸림](troubleshooting/medication-guide-safety/2026-12-03_%EC%9C%A0%EB%8B%B9%EC%9D%B4_%EC%97%86%EB%8A%94_%EC%96%B4%EB%A6%B0%EC%9D%B4%EB%B6%80%EB%A3%A8%ED%8E%9C%EC%8B%9C%EB%9F%BD%EC%9D%B4_%EA%B0%88%EB%9D%BD%ED%86%A0%EC%98%A4%EC%8A%A4_%EB%B6%88%EB%82%B4%EC%84%B1%EC%97%90_%EA%B1%B8%EB%A6%BC_PR88_JR1121-oss.md)
- [이부프로펜 알레르기 아이에게 부루펜시럽을 처방해도 경고가 없음](troubleshooting/medication-guide-safety/2026-12-03_%EC%9D%B4%EB%B6%80%ED%94%84%EB%A1%9C%ED%8E%9C_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EB%B6%80%EB%A3%A8%ED%8E%9C%EC%8B%9C%EB%9F%BD%EC%9D%84_%EC%B2%98%EB%B0%A9%ED%95%B4%EB%8F%84_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EC%97%86%EC%9D%8C_PR85_thgPwls98.md)
- [약봉투에 인쇄된 '냉장 금지'가 보관 카드에 안 나옴](troubleshooting/medication-guide-safety/2026-12-08_%EC%95%BD%EB%B4%89%ED%88%AC%EC%97%90_%EC%9D%B8%EC%87%84%EB%90%9C_%EB%83%89%EC%9E%A5_%EA%B8%88%EC%A7%80_%EA%B0%80_%EB%B3%B4%EA%B4%80_%EC%B9%B4%EB%93%9C%EC%97%90_%EC%95%88_%EB%82%98%EC%98%B4_PR127_thgPwls98.md)
- ['(1)(2)'·'①' 번호 금기를 한 항목으로 읽어 알레르기 인용이 엉뚱한 부분을 가리킴](troubleshooting/medication-guide-safety/2026-12-11_1_2_%E2%91%A0_%EB%B2%88%ED%98%B8_%EA%B8%88%EA%B8%B0%EB%A5%BC_%ED%95%9C_%ED%95%AD%EB%AA%A9%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EC%96%B4_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%9D%B8%EC%9A%A9%EC%9D%B4_%EC%97%89%EB%9A%B1%ED%95%9C_%EB%B6%80%EB%B6%84%EC%9D%84_%EA%B0%80%EB%A6%AC_PR152_egod8514-hash.md)
- [검수 약 요약의 금기 문장이 허가 원문과 다름 (금기가 빠지거나, 금기가 아닌 것을 금기로 씀)](troubleshooting/medication-guide-safety/2026-12-11_%EA%B2%80%EC%88%98_%EC%95%BD_%EC%9A%94%EC%95%BD%EC%9D%98_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8%EA%B3%BC_%EB%8B%A4%EB%A6%84_%EA%B8%88%EA%B8%B0%EA%B0%80_%EB%B9%A0%EC%A7%80%EA%B1%B0%EB%82%98_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%95%84%EB%8B%8C_PR154_thgPwls98.md)
- [조건부 금기가 일반 금기로 표시됨 (병용 조건이 사라짐)](troubleshooting/medication-guide-safety/2026-12-11_%EC%A1%B0%EA%B1%B4%EB%B6%80_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%9D%BC%EB%B0%98_%EA%B8%88%EA%B8%B0%EB%A1%9C_%ED%91%9C%EC%8B%9C%EB%90%A8_%EB%B3%91%EC%9A%A9_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EC%82%AC%EB%9D%BC%EC%A7%90_PR152_egod8514-hash.md)
- [허가 보관 원문에 섞인 주사 방법 설명이 보관 칸에 나감](troubleshooting/medication-guide-safety/2026-12-11_%ED%97%88%EA%B0%80_%EB%B3%B4%EA%B4%80_%EC%9B%90%EB%AC%B8%EC%97%90_%EC%84%9E%EC%9D%B8_%EC%A3%BC%EC%82%AC_%EB%B0%A9%EB%B2%95_%EC%84%A4%EB%AA%85%EC%9D%B4_%EB%B3%B4%EA%B4%80_%EC%B9%B8%EC%97%90_%EB%82%98%EA%B0%90_PR152_egod8514-hash.md)
- [허가 원문 중단 조건의 쇼크 항목이 요약에서 빠지고 '흔한 부작용'으로만 나옴](troubleshooting/medication-guide-safety/2026-12-11_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_%EC%A4%91%EB%8B%A8_%EC%A1%B0%EA%B1%B4%EC%9D%98_%EC%87%BC%ED%81%AC_%ED%95%AD%EB%AA%A9%EC%9D%B4_%EC%9A%94%EC%95%BD%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%80%EA%B3%A0_%ED%9D%94%ED%95%9C_%EB%B6%80%EC%9E%91%EC%9A%A9_%EC%9C%BC%EB%A1%9C%EB%A7%8C_%EB%82%98%EC%98%B4_PR152_egod8514-hash.md)
- [LLM 답이 없거나 안전 보정이 실패한 가이드에 금기·중단 문장이 없음](troubleshooting/medication-guide-safety/2026-12-14_LLM_%EB%8B%B5%EC%9D%B4_%EC%97%86%EA%B1%B0%EB%82%98_%EC%95%88%EC%A0%84_%EB%B3%B4%EC%A0%95%EC%9D%B4_%EC%8B%A4%ED%8C%A8%ED%95%9C_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EA%B8%88%EA%B8%B0_%EC%A4%91%EB%8B%A8_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%97%86%EC%9D%8C_PR166_egod8514-hash.md)
- [문장 하나를 빼면서 같은 칸의 다른 안전 문장까지 사라짐](troubleshooting/medication-guide-safety/2026-12-14_%EB%AC%B8%EC%9E%A5_%ED%95%98%EB%82%98%EB%A5%BC_%EB%B9%BC%EB%A9%B4%EC%84%9C_%EA%B0%99%EC%9D%80_%EC%B9%B8%EC%9D%98_%EB%8B%A4%EB%A5%B8_%EC%95%88%EC%A0%84_%EB%AC%B8%EC%9E%A5%EA%B9%8C%EC%A7%80_%EC%82%AC%EB%9D%BC%EC%A7%90_PR166_egod8514-hash.md)
- [원문 금기 일부를 코드가 문장으로 바꾸지 못해 빠짐 (메틸페니데이트 심혈관·뇌혈관 질환 등)](troubleshooting/medication-guide-safety/2026-12-14_%EC%9B%90%EB%AC%B8_%EA%B8%88%EA%B8%B0_%EC%9D%BC%EB%B6%80%EB%A5%BC_%EC%BD%94%EB%93%9C%EA%B0%80_%EB%AC%B8%EC%9E%A5%EC%9C%BC%EB%A1%9C_%EB%B0%94%EA%BE%B8%EC%A7%80_%EB%AA%BB%ED%95%B4_%EB%B9%A0%EC%A7%90_%EB%A9%94%ED%8B%B8%ED%8E%98%EB%8B%88%EB%8D%B0%EC%9D%B4%ED%8A%B8_%EC%8B%AC%ED%98%88%EA%B4%80_%EB%87%8C_PR166_egod8514-hash.md)
- [함께 처방된 약이 병용 금기인데 카드에 상대 약 이름이 없음](troubleshooting/medication-guide-safety/2026-12-15_%ED%95%A8%EA%BB%98_%EC%B2%98%EB%B0%A9%EB%90%9C_%EC%95%BD%EC%9D%B4_%EB%B3%91%EC%9A%A9_%EA%B8%88%EA%B8%B0%EC%9D%B8%EB%8D%B0_%EC%B9%B4%EB%93%9C%EC%97%90_%EC%83%81%EB%8C%80_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EC%97%86%EC%9D%8C_PR173_egod8514-hash.md)
- ['1세 이하' 허가 금기가 만 1세 아이 가이드에서 빠짐](troubleshooting/medication-guide-safety/2026-12-16_1%EC%84%B8_%EC%9D%B4%ED%95%98_%ED%97%88%EA%B0%80_%EA%B8%88%EA%B8%B0%EA%B0%80_%EB%A7%8C_1%EC%84%B8_%EC%95%84%EC%9D%B4_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%90_PR189_JR1121-oss.md)
- [DUR '6세 미만' 문장과 겹친다고 '1세 미만' 금기 문장이 통째로 빠짐 (씨잘액 + 생후 10개월)](troubleshooting/medication-guide-safety/2026-12-16_DUR_6%EC%84%B8_%EB%AF%B8%EB%A7%8C_%EB%AC%B8%EC%9E%A5%EA%B3%BC_%EA%B2%B9%EC%B9%9C%EB%8B%A4%EA%B3%A0_1%EC%84%B8_%EB%AF%B8%EB%A7%8C_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EB%B9%A0%EC%A7%90_%EC%94%A8%EC%9E%98%EC%95%A1_PR189_JR1121-oss.md)
- [LLM이 다른 '중증' 금기만 말해도 그 금기를 이미 말했다고 봄 (중증 간장애·수면 무호흡증 등)](troubleshooting/medication-guide-safety/2026-12-16_LLM%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%A4%91%EC%A6%9D_%EA%B8%88%EA%B8%B0%EB%A7%8C_%EB%A7%90%ED%95%B4%EB%8F%84_%EA%B7%B8_%EA%B8%88%EA%B8%B0%EB%A5%BC_%EC%9D%B4%EB%AF%B8_%EB%A7%90%ED%96%88%EB%8B%A4%EA%B3%A0_%EB%B4%84_%EC%A4%91%EC%A6%9D_%EA%B0%84%EC%9E%A5%EC%95%A0_PR184_egod8514-hash.md)
- [일반약 나이 조건을 거르는 규칙이 다른 표현을 놓치고, 그냥 금기가 섞인 문장은 금기까지 뺌](troubleshooting/medication-guide-safety/2026-12-16_%EC%9D%BC%EB%B0%98%EC%95%BD_%EB%82%98%EC%9D%B4_%EC%A1%B0%EA%B1%B4%EC%9D%84_%EA%B1%B0%EB%A5%B4%EB%8A%94_%EA%B7%9C%EC%B9%99%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%ED%91%9C%ED%98%84%EC%9D%84_%EB%86%93%EC%B9%98%EA%B3%A0_%EA%B7%B8%EB%83%A5_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%84%9E%EC%9D%B8_%EB%AC%B8%EC%9E%A5_PR189_JR1121-oss.md)
- [기저질환 '경련'이 허가 문장의 '간질환'에 걸림](troubleshooting/medication-guide-safety/2026-12-17_%EA%B8%B0%EC%A0%80%EC%A7%88%ED%99%98_%EA%B2%BD%EB%A0%A8_%EC%9D%B4_%ED%97%88%EA%B0%80_%EB%AC%B8%EC%9E%A5%EC%9D%98_%EA%B0%84%EC%A7%88%ED%99%98_%EC%97%90_%EA%B1%B8%EB%A6%BC_PR202_JR1121-oss.md)
- [나이 금기를 LLM이 이미 말했다고 잘못 봐서 금기 문장·이유가 빠짐 ('12세 이하 … 안전성 미확립')](troubleshooting/medication-guide-safety/2026-12-17_%EB%82%98%EC%9D%B4_%EA%B8%88%EA%B8%B0%EB%A5%BC_LLM%EC%9D%B4_%EC%9D%B4%EB%AF%B8_%EB%A7%90%ED%96%88%EB%8B%A4%EA%B3%A0_%EC%9E%98%EB%AA%BB_%EB%B4%90%EC%84%9C_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EB%B9%A0%EC%A7%90_12%EC%84%B8_PR197_egod8514-hash.md)
- [먹는 약 카드 주의에 원문의 주사 투여 문장이 나감 ('이 약의 근육주사시 아나필락시스')](troubleshooting/medication-guide-safety/2026-12-17_%EB%A8%B9%EB%8A%94_%EC%95%BD_%EC%B9%B4%EB%93%9C_%EC%A3%BC%EC%9D%98%EC%97%90_%EC%9B%90%EB%AC%B8%EC%9D%98_%EC%A3%BC%EC%82%AC_%ED%88%AC%EC%97%AC_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%82%98%EA%B0%90_%EC%9D%B4_%EC%95%BD%EC%9D%98_%EA%B7%BC%EC%9C%A1%EC%A3%BC%EC%82%AC%EC%8B%9C_%EC%95%84%EB%82%98_PR198_egod8514-hash.md)
- [이부프로펜 알레르기 아이에게 맥시부펜시럽(덱시부프로펜)을 처방해도 경고가 없음](troubleshooting/medication-guide-safety/2026-12-17_%EC%9D%B4%EB%B6%80%ED%94%84%EB%A1%9C%ED%8E%9C_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EB%A7%A5%EC%8B%9C%EB%B6%80%ED%8E%9C%EC%8B%9C%EB%9F%BD_%EB%8D%B1%EC%8B%9C%EB%B6%80%ED%94%84%EB%A1%9C%ED%8E%9C_%EC%9D%84_%EC%B2%98%EB%B0%A9%ED%95%B4%EB%8F%84_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EC%97%86_PR202_JR1121-oss.md)
- [참고자료에 근거한 LLM 약사 확인 이유가 고정 문구로 바뀌어 사라짐](troubleshooting/medication-guide-safety/2026-12-17_%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C%EC%97%90_%EA%B7%BC%EA%B1%B0%ED%95%9C_LLM_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EA%B3%A0%EC%A0%95_%EB%AC%B8%EA%B5%AC%EB%A1%9C_%EB%B0%94%EB%80%8C%EC%96%B4_%EC%82%AC%EB%9D%BC%EC%A7%90_PR197_egod8514-hash.md)
- [처방전에서 1일 투여횟수를 옮긴 필요시 약 최대 횟수를 안 고치고 확정하면 가이드 약사 확인이 꺼짐](troubleshooting/medication-guide-safety/2026-12-17_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%97%90%EC%84%9C_1%EC%9D%BC_%ED%88%AC%EC%97%AC%ED%9A%9F%EC%88%98%EB%A5%BC_%EC%98%AE%EA%B8%B4_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EB%A5%BC_%EC%95%88_%EA%B3%A0%EC%B9%98%EA%B3%A0_%ED%99%95%EC%A0%95%ED%95%98%EB%A9%B4_PR200_thgPwls98.md)
- [코드 금기 목록이 '두 배로 먹이지 마세요' 규칙에 지워짐](troubleshooting/medication-guide-safety/2026-12-17_%EC%BD%94%EB%93%9C_%EA%B8%88%EA%B8%B0_%EB%AA%A9%EB%A1%9D%EC%9D%B4_%EB%91%90_%EB%B0%B0%EB%A1%9C_%EB%A8%B9%EC%9D%B4%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EA%B7%9C%EC%B9%99%EC%97%90_%EC%A7%80%EC%9B%8C%EC%A7%90_PR197_egod8514-hash.md)
- [페니실린 알레르기 아이에게 세프디니르·세파클러를 처방해도 약사 확인이 켜지지 않음 (소아 6차 안전 변형 S4)](troubleshooting/medication-guide-safety/2026-12-17_%ED%8E%98%EB%8B%88%EC%8B%A4%EB%A6%B0_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EC%84%B8%ED%94%84%EB%94%94%EB%8B%88%EB%A5%B4_%EC%84%B8%ED%8C%8C%ED%81%B4%EB%9F%AC%EB%A5%BC_%EC%B2%98%EB%B0%A9%ED%95%B4%EB%8F%84_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8%EC%9D%B4_%EC%BC%9C%EC%A7%80%EC%A7%80_PR202_JR1121-oss.md)
- [허가 보관 원문을 쉬운 말로 바꾸며 뜻이 바뀌거나 빠짐 ('첫 개봉 후 45일' → '물을 넣어 만든 뒤 45일', 주사제에 '주스나 우유', '흔들지 않는다' 삭제)](troubleshooting/medication-guide-safety/2026-12-17_%ED%97%88%EA%B0%80_%EB%B3%B4%EA%B4%80_%EC%9B%90%EB%AC%B8%EC%9D%84_%EC%89%AC%EC%9A%B4_%EB%A7%90%EB%A1%9C_%EB%B0%94%EA%BE%B8%EB%A9%B0_%EB%9C%BB%EC%9D%B4_%EB%B0%94%EB%80%8C%EA%B1%B0%EB%82%98_%EB%B9%A0%EC%A7%90_%EC%B2%AB_%EA%B0%9C%EB%B4%89_%ED%9B%84_45%EC%9D%BC_PR198_egod8514-hash.md)
- ['격렬하게 흔들지 않는다'가 '흔들지 마세요'로 넓어짐](troubleshooting/medication-guide-safety/2026-12-21_%EA%B2%A9%EB%A0%AC%ED%95%98%EA%B2%8C_%ED%9D%94%EB%93%A4%EC%A7%80_%EC%95%8A%EB%8A%94%EB%8B%A4_%EA%B0%80_%ED%9D%94%EB%93%A4%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EB%A1%9C_%EB%84%93%EC%96%B4%EC%A7%90_PR210_egod8514-hash.md)
- [금기의 기간 조건(3개월 이내·중단 후 14일)이 빠져 금기 범위가 넓어지거나 좁아짐](troubleshooting/medication-guide-safety/2026-12-21_%EA%B8%88%EA%B8%B0%EC%9D%98_%EA%B8%B0%EA%B0%84_%EC%A1%B0%EA%B1%B4_3%EA%B0%9C%EC%9B%94_%EC%9D%B4%EB%82%B4_%EC%A4%91%EB%8B%A8_%ED%9B%84_14%EC%9D%BC_%EC%9D%B4_%EB%B9%A0%EC%A0%B8_%EA%B8%88%EA%B8%B0_%EB%B2%94%EC%9C%84%EA%B0%80_%EB%84%93%EC%96%B4%EC%A7%80%EA%B1%B0_PR210_egod8514-hash.md)
- [사용한 패취를 아이 손이 닿지 않는 곳에 두라는 안내가 보관 문장으로 지워짐](troubleshooting/medication-guide-safety/2026-12-21_%EC%82%AC%EC%9A%A9%ED%95%9C_%ED%8C%A8%EC%B7%A8%EB%A5%BC_%EC%95%84%EC%9D%B4_%EC%86%90%EC%9D%B4_%EB%8B%BF%EC%A7%80_%EC%95%8A%EB%8A%94_%EA%B3%B3%EC%97%90_%EB%91%90%EB%9D%BC%EB%8A%94_%EC%95%88%EB%82%B4%EA%B0%80_%EB%B3%B4%EA%B4%80_%EB%AC%B8%EC%9E%A5%EC%9C%BC%EB%A1%9C_%EC%A7%80%EC%9B%8C%EC%A7%90_PR210_egod8514-hash.md)
- [처방 용법이 약 모양과 다른 경로를 말해도(점안액에 '식후 복용', 붙이는 약에 '바름') 확인 안내가 없음](troubleshooting/medication-guide-safety/2026-12-21_%EC%B2%98%EB%B0%A9_%EC%9A%A9%EB%B2%95%EC%9D%B4_%EC%95%BD_%EB%AA%A8%EC%96%91%EA%B3%BC_%EB%8B%A4%EB%A5%B8_%EA%B2%BD%EB%A1%9C%EB%A5%BC_%EB%A7%90%ED%95%B4%EB%8F%84_%EC%A0%90%EC%95%88%EC%95%A1%EC%97%90_%EC%8B%9D%ED%9B%84_%EB%B3%B5%EC%9A%A9_%EB%B6%99%EC%9D%B4%EB%8A%94_%EC%95%BD%EC%97%90_PR210_egod8514-hash.md)
- [보호자가 확인하지 않은 질병분류기호로 질환군·위험 신호를 고름, 확인 화면 병명 칸이 기호 병명으로 채워진 채 확인 없이 넘어감](troubleshooting/medication-guide-safety/2026-12-22_%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_%ED%99%95%EC%9D%B8%ED%95%98%EC%A7%80_%EC%95%8A%EC%9D%80_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8%EB%A1%9C_%EC%A7%88%ED%99%98%EA%B5%B0_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EB%A5%BC_%EA%B3%A0%EB%A6%84_%ED%99%95%EC%9D%B8_%ED%99%94%EB%A9%B4_%EB%B3%91_PR227_egod8514-hash.md)
- ['N주 정도 복용해도 개선이 없으면 중지하고 상의' 원문 조건을 LLM이 가끔 빠뜨림](troubleshooting/medication-guide-safety/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_N%EC%A3%BC_%EC%A0%95%EB%8F%84_%EB%B3%B5%EC%9A%A9%ED%95%B4%EB%8F%84_%EA%B0%9C%EC%84%A0%EC%9D%B4_%EC%97%86%EC%9C%BC%EB%A9%B4_%EC%A4%91%EC%A7%80%ED%95%98%EA%B3%A0_%EC%83%81%EC%9D%98_%EC%9B%90%EB%AC%B8_%EC%A1%B0%EA%B1%B4%EC%9D%84_LLM%EC%9D%B4_%EA%B0%80%EB%81%94_PR162_egod8514-hash.md)
- [같은 과민반응 금기를 LLM 문장과 코드 문장이 두 번 씀 (지스로맥스)](troubleshooting/medication-guide-safety/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EA%B0%99%EC%9D%80_%EA%B3%BC%EB%AF%BC%EB%B0%98%EC%9D%91_%EA%B8%88%EA%B8%B0%EB%A5%BC_LLM_%EB%AC%B8%EC%9E%A5%EA%B3%BC_%EC%BD%94%EB%93%9C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%91%90_%EB%B2%88_%EC%94%80_%EC%A7%80%EC%8A%A4%EB%A1%9C%EB%A7%A5%EC%8A%A4_PR162_egod8514-hash.md)
- [검수 문서에 계열 금기가 있는데 약사 확인 이유는 '허가 문장을 확인하지 못했어요'라고 나감 (크로세프 + 세팔로스포린 알레르기)](troubleshooting/medication-guide-safety/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EA%B2%80%EC%88%98_%EB%AC%B8%EC%84%9C%EC%97%90_%EA%B3%84%EC%97%B4_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%9E%88%EB%8A%94%EB%8D%B0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EB%8A%94_%ED%97%88%EA%B0%80_%EB%AC%B8%EC%9E%A5%EC%9D%84_%ED%99%95%EC%9D%B8%ED%95%98%EC%A7%80_%EB%AA%BB%ED%96%88_PR162_egod8514-hash.md)
- [알레르기 규칙이 걸린 약에서 검수 문서의 금기 문장까지 빠짐](troubleshooting/medication-guide-safety/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EA%B7%9C%EC%B9%99%EC%9D%B4_%EA%B1%B8%EB%A6%B0_%EC%95%BD%EC%97%90%EC%84%9C_%EA%B2%80%EC%88%98_%EB%AC%B8%EC%84%9C%EC%9D%98_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EA%B9%8C%EC%A7%80_%EB%B9%A0%EC%A7%90_PR162_egod8514-hash.md)
- [약사 확인 이유가 세미콜론으로 이어지고 80자에서 잘려 일부 이유가 사라짐](troubleshooting/medication-guide-safety/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EC%84%B8%EB%AF%B8%EC%BD%9C%EB%A1%A0%EC%9C%BC%EB%A1%9C_%EC%9D%B4%EC%96%B4%EC%A7%80%EA%B3%A0_80%EC%9E%90%EC%97%90%EC%84%9C_%EC%9E%98%EB%A0%A4_%EC%9D%BC%EB%B6%80_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EC%82%AC%EB%9D%BC%EC%A7%90_PR162_egod8514-hash.md)
- [급성 후두개염(J051)에 '가습하고 안정시켜도 나아지지 않을 때' 응급실에 가라는 크룹 문장이 붙음](troubleshooting/medication-guide-safety/2026-12-23_%EA%B8%89%EC%84%B1_%ED%9B%84%EB%91%90%EA%B0%9C%EC%97%BC_J051_%EC%97%90_%EA%B0%80%EC%8A%B5%ED%95%98%EA%B3%A0_%EC%95%88%EC%A0%95%EC%8B%9C%EC%BC%9C%EB%8F%84_%EB%82%98%EC%95%84%EC%A7%80%EC%A7%80_%EC%95%8A%EC%9D%84_%EB%95%8C_%EC%9D%91%EA%B8%89%EC%8B%A4%EC%97%90_%EA%B0%80%EB%9D%BC%EB%8A%94__PR242_thgPwls98.md)
- [전각 숫자가 섞인 질병분류기호 'J0５1'(후두개염)이 'J01'(부비동염)로 바뀜](troubleshooting/medication-guide-safety/2026-12-23_%EC%A0%84%EA%B0%81_%EC%88%AB%EC%9E%90%EA%B0%80_%EC%84%9E%EC%9D%B8_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8_J0%EF%BC%951_%ED%9B%84%EB%91%90%EA%B0%9C%EC%97%BC_%EC%9D%B4_J01_%EB%B6%80%EB%B9%84%EB%8F%99%EC%97%BC_%EB%A1%9C_%EB%B0%94%EB%80%9C_PR242_thgPwls98.md)
**다른 제품 문서의 보관법이 나감 (냉장 약이 '실온 보관'으로 안내됨)**
- 원인: 이름이 비슷하다는 이유로 다른 회사 제품 문서에 연결됐다.
- 해결: 순서대로 막았다.
  - '다른 제품' 문서에서는 보관법과 첨가물 주의를 뺐다(#50).
  - 참고자료에 근거가 없으면 LLM이 쓴 보관법을 버리고, '포장·설명서대로 보관'으로 안내했다(#54).
  - 처방전 용법에 인쇄된 '냉장보관' 같은 보관을 카드 보관에 쓰게 했다(#59).
  - 보호자가 고른 제품이 허가 색인에 없어 보험코드·이름으로 다른 품목을 찾으면, 검수 전 정보와 검수 문서는 그 품목을 같은 제품으로 봤다. 복합제 성분 key는 같은 제품으로 보지 않아 기준이 달랐다. 같은 제품 판단을 `is_same_product_lookup` 하나로 모아, 이때는 '같은 성분의 다른 제품'으로 붙고 보관법이 빠진다(#89).
- thgPwls98 · #50, #54, #59, #89

**약봉투에 인쇄된 '냉장 금지'가 보관 카드에 안 나옴**
- 원인: 보관 카드는 약봉투의 `보관` 칸(실온보관)만 썼다. '냉장 금지'는 `주의` 칸에만 인쇄돼 있어 빠졌다.
- 해결: 주의 칸의 '냉장 금지'·'차광'만 보관 칸 뒤에 붙였다(`실온보관 (냉장 금지)`). 주의 칸 글자를 그대로 옮기지 않고 낱말로 판단해 정해진 표기로 붙인다. 보관 칸이 비었거나, 보관 칸이 냉장인데 주의 칸이 냉장 금지거나, 주의 칸에 '차광(보관)하지'가 있으면 붙이지 않는다. '냉장 금지'를 읽는 규칙은 둘로 나눴다. 약봉투 카드용은 확실한 표현(금지·하지 말·하지 마·하지 않도록)만 금지로 읽어, 확실하지 않으면 붙이지 않는다('냉장보관하지 않아도 됩니다'는 허락, '냉장보관하지 않으면 효과가 떨어집니다'는 냉장하라는 뜻이라 금지로 읽지 않는다). 가이드 문장 검사용은 전처럼 '하지 않'도 금지 쪽으로 읽어, 확실하지 않으면 문장을 뺀다.
- 결과: 저장된 3차·5차 약봉투에서 '냉장 금지'가 빠진 카드 3개(클래리트로마이신 bag3_08·bag3_21·bag5_18) → 0. 주의 칸도 '냉장 보관'인 냉장 약봉투 8개는 그대로 '냉장보관'이다.
- thgPwls98 · #127

**필요시 간격 '4~6시간'이 '4시간'으로 잘림**
- 원인: 범위의 앞 숫자만 읽었다. 이대로면 더 자주 먹여도 되는 것처럼 읽힐 수 있었다.
- 해결: 범위를 그대로 보여 준다.
- thgPwls98 · #54

**해열제 교차복용 간격(2시간)이 그 약의 복용 간격으로 들어감**
- 원인: 다른 약과 번갈아 먹을 때의 간격을 그 약 자체의 간격으로 읽었다.
- 해결: 교차·교대 복용 간격은 복용 간격으로 쓰지 않게 했다.
- thgPwls98 · #53

**외용약 1회 양에 단위가 없음**
- 해결: 크림·로션은 '환부에 얇게'로, 흡입기·점안액·좌제는 '처방전 확인'으로 보여 준다.
- thgPwls98 · #54

**흡입기·코 스프레이 1회 양이 숫자만 보임**
- 해결: '2번 흡입', '콧구멍마다 1번 뿌리기'로 보여 준다. 서버 단위 목록은 바꾸지 않았다.
- JR1121-oss · #72

**약봉투로 올리면 DUR 연령 금기 약사 확인이 꺼짐**
- 원인: 약봉투에 일반명만 인쇄돼 있어 문서를 찾지 못했다. 이름 유사도는 0.870으로 기준 0.88에 못 미쳤다.
- 해결: 공식 정보가 없는 약은 LLM 답과 관계없이 약사 확인을 켜게 했다.
- thgPwls98 · #63

**필요시 약 간격·최대 횟수가 빠지고, 나이 금기가 LLM 출력에만 맡겨짐**
- 해결: 둘 다 코드로 지키게 했다. 간격이나 최대 횟수가 없으면 약사 확인을 켜고, 아이 나이가 금기에 걸리면 주의 칸 맨 앞에 넣는다.
- JR1121-oss · #65

**부작용이 7개 등으로 많으면 가이드 전체가 fallback으로 떨어짐**
- 원인: 목록 개수가 스키마를 넘으면 응답 전체를 버렸다.
- 해결: 앞에서부터 최대 개수만 받는다. 글자 수만 넘은 칸은 그 칸만 줄인다.
- JR1121-oss · #65, thgPwls98 · #45

**알레르기 약사 확인 이유가 덮어써짐**
- 원인: dev와 병합한 뒤, DUR·나이 후처리가 알레르기 이유를 덮어썼다.
  - 이어서(#89): DUR·공식 정보 없음 짧은 문구(약 22자)를 앞에 두고 80자 안에서 이을 때, 들어가지 않는 이유는 통째로 뺐다. #88과 합쳐 보니 첨가제 이유(57자)가 빠져 DUR 문구만 남았다.
- 해결: 이유를 하나씩 나눠, 맞지 않는 것만 빼고 80자 안에서 합친다.
  - '○○: 이유' 꼴의 코드 규칙 이유는 다 들어가지 않으면 머리말과 첫 문장만, 그래도 길면 머리말만 남긴다(#89).
- thgPwls98 · #45, #89 / 코드 이유와 LLM 이유 합치기: JR1121-oss · #44

**알레르기 충돌 약에 경고가 약함**
- 해결: 규칙에 걸린 약은 주의 맨 앞에 코드가 정한 경고 문장을 넣는다. 근거는 식약처 허가 문서다.
- JR1121-oss · #69

**이부프로펜 알레르기 아이에게 부루펜시럽을 처방해도 경고가 없음**
- 원인: 코드 규칙은 계란과 페니실린 두 짝뿐이었다. LLM이 잡아도 참고자료의 성분이 영어로 적혀 있어서 후처리가 근거 없음으로 보고 지웠다.
- 해결: 알레르기와 같은 성분인 약은 코드가 경고를 켠다. 성분이 빈 약은 약 정보에서 채운다.
- 결과: 점검 표 10줄이 모두 기대대로 나왔다.
- thgPwls98 · #85

**복합 감기약이 이름 낱말 때문에 엉뚱한 성분으로 잡힘**
- 원인: 약 이름 낱말 하나로 성분을 하나만 골랐다. 챔프코프액은 '챔프' 때문에 아세트아미노펜으로 잡혀 아세트아미노펜 알레르기 경고와 해열제 팁이 잘못 붙었다. 맥시부펜콜드는 '맥시부펜' 때문에 덱시부프로펜으로 잡혀 이부프로펜 알레르기를 놓쳤다.
- 해결: 같은 제품으로 찾은 허가 품목의 성분이 2개 이상이면 성분 전체로 key를 만든다. 알레르기 규칙과 약 계열 팁도 성분 하나씩 비교한다.
- thgPwls98 · #89

**유당이 없는 어린이부루펜시럽이 갈락토오스 불내성에 걸림**
- 원인: 식약처 허가정보로 알레르기·불내성을 확인하는 규칙을 가상 처방 데이터로 점검하다 찾은 오탐 2가지다.
  - '…유당을 함유하고 있으므로 …(해당제제에 한함)' 문장을, 이 약에 유당이 없어도 걸었다.
  - 유시락스시럽의 백당 문장에 나오는 '포도당-갈락토오스 흡수장애'를 갈락토오스 불내성으로 봤다.
- 해결: '(해당제제에 한함)'은 문장에 적힌 물질이 첨가제에 있을 때만 건다. '포도당-갈락토오스 흡수장애'는 별도 분류로 뗐다.
- JR1121-oss · #88

**검수 약 요약의 금기 문장이 허가 원문과 다름 (금기가 빠지거나, 금기가 아닌 것을 금기로 씀)**
- 원인: 검수 문서(`drug_refs.json`) 46개 약의 금기 문장을 식약처 허가 상세 API 원문(사용상의 주의사항 전체)과 다시 대조하니 13개 약이 원문과 달랐다.
  - 빠진 금기: 클래리트로마이신 건조시럽의 QT 연장·심실성 부정맥 병력·저칼륨혈증, 슈다페드정의 MAO억제제(중지 2주 이내 포함)·다른 교감신경흥분제·베타차단제 병용, 유시락스시럽의 심한 서맥·QT 연장 유발 약 병용, 하이드라섹산의 과민증·중증 피부반응 뒤 재투여 금지, 소론도정의 고용량 투여 중 기타 예방접종, 크라맥스정625밀리그램의 투여대상(12세 이상 또는 40kg 이상) 외 소아 권장하지 않음.
  - 다르게 옮긴 금기: 락티케어에취씨로션은 원문에 없는 '2세 미만은 의사와 상의'를 썼다(원문은 12세 미만 장기간 연속 사용을 가능하면 피함). 바르지 않는 곳에서 옴 등 동물성 감염·궤양·깊은 화상·동상이 빠졌다. 어린이부루펜시럽·챔프시럽은 '복용 전 상의할 것'인 만 2세 미만을 '먹이지 않는 약'으로 썼다.
  - 작은 차이: 데소덤크림 '의사의 지시 없이' 조건, 비오플250산 중환자·유당, 유한아세트아미노펜정 심한 혈액 이상이 빠졌다.
- 해결: 12개 약의 `cautions`·`product_cautions`를 원문에 맞게 고치고, `review_note`에 고친 날짜와 근거 원문 칸을 적었다. 나이 문장은 가이드의 나이 규칙(`reference_age_taboos`, `drop_prescribed_conditions`)에서 전과 같은 방식으로 잡히게 썼다(부루펜·챔프 2세 문장은 처방약이라 충족된 조건으로 빠짐). 크라맥스 문장은 몸무게 조건이 있는데 가이드는 몸무게로 판단하지 않아서, 금기 대신 '12세 미만이면 몸무게 40kg 이상인 아이에게 쓰는 정제라서, 아이에게 맞는지 약사에게 확인해요'로 썼다(금기로 잡히지 않고, 12세 이상이면 나이 규칙으로 빠짐). 씨투스건조시럽의 '유당·아스파탐이 든 제품이면'은 오논드라이시럽에 같은 성분 다른 제품으로 붙는 문서라 그대로 뒀다.
- 결과: 원문과 다르게 옮기거나 빠뜨린 금기가 있는 약 13 → 1 (씨투스건조시럽, 일부러 둠). 길이·소아 관련성 때문에 일부러 뺐다고 `review_note`에 적은 금기는 이 숫자에 넣지 않았다(아래 '남아 있는 문제').
- thgPwls98 · #154

---

**허가 원문 중단 조건의 쇼크 항목이 요약에서 빠지고 '흔한 부작용'으로만 나옴**
- 원인: 검수 전 약 요약에 '중단 조건' 칸이 없었고, e약은요 '부작용' 글(중단 목록)이 '흔한 부작용'으로 들어갔다.
- 해결: 요약에 중단 조건 칸을 두고 중대 반응(쇼크·아나필락시스·호흡곤란 등)을 먼저 넣었다. 카드에 멈추라는 문장이 없으면 허가 원문 조건으로 중단 문장을 넣고 같은 증상은 흔한 부작용 칸에서 뺐다(`final_guards`). 머리말이 '다음 경우 … 중지'인 번호 목록 항목도 조건으로 읽는다.
- 결과: 해당 사례 쇼크 중단 안내 0/5 → 5/5. 허가 원문 중 중단 조건에 중대 반응이 있는 194건 중 문장을 만들 수 있는 것 1 → 47.
- egod8514-hash · #152

**조건부 금기가 일반 금기로 표시됨 (병용 조건이 사라짐)**
- 원인: 금기 문장을 만들 때 괄호를 뜻풀이로 보고 지웠다.
- 해결: 병용·…시·…경우 같은 조건 괄호는 남기고, 이유를 설명하는 괄호('…보고되었다')는 조건으로 보지 않는다(`taboo_notice`).
- egod8514-hash · #152

**금기의 기간 조건(3개월 이내·중단 후 14일)이 빠져 금기 범위가 넓어지거나 좁아짐**
- 원인: 금기 문장을 만들 때 숫자가 든 짧은 괄호('심근경색(3개월 이내)')와 '환자' 뒤 괄호('…투여중인 환자(MAO 억제제 투여 중지 후 최소 14일이 경과한 후 투여)')를 이유 설명으로 보고 지웠고, '…병용투여는 금기이다' 뒤의 휴약 문장('최소 2 주 전에 … 중지')은 버렸다(`taboo_notice._paren`·`_condition_once`·`_combination`). 또 병용 금기는 LLM이 약 이름만 말하면 기간이 없거나 반대여도('끊고 14일이 지나면 먹이지 마세요') 같은 금기를 말한 것으로 보고 코드 금기를 넣지 않았다.
- 해결: 숫자와 기간 단위(주·일·개월·시간·년)와 이내·이상·전·후·경과가 함께 든 괄호는 원문 그대로 남긴다(`PERIOD`). 병용 금기 뒤 문장은 같은 약 이름과 기간이 함께 있을 때만 원문 그대로 괄호로 붙인다(`_washout`). 기간 병용 금기는 LLM 문장이 같은 약에 걸린 같은 길이('14일'='2주')·같은 방향(이내·미만 ↔ 이상·지나면)·같은 기준(어느 약을 끊은 때부터인지)의 기간을 말할 때만 이미 말한 것으로 본다(`period_agrees`). 원문 기간과 길이나 방향이 다른 LLM 금기 문장은 원문 문장과 함께 남아 모순되지 않게 뺀다(`drop_period_conflicts`). 원문 표현은 바꾸지 않았다.
- 결과: 팀 미리 받기 원문(5,172품목·26,341항목)에서는 금기 조건 문장과 확인 낱말이 하나도 바뀌지 않고, 미리 받기 원문에 없어 식약처 API로 원문을 받는 신규 성분 품목(실험에서 허가 원문 173품목으로 확인) 중 기간이 빠지던 6품목이 원문대로 남는다. 저장해 둔 LLM 답 재생(928카드)에서 바뀐 카드 17장은 모두 금기 목록에 원문 기간 괄호가 더해진 것뿐이고, 지워진 문장·서로 다른 기간을 말하는 금기 문장 쌍·API 응답(view)에서 잘린 기간은 없다.
- egod8514-hash · #210

**'(1)(2)'·'①' 번호 금기를 한 항목으로 읽어 알레르기 인용이 엉뚱한 부분을 가리킴**
- 원인: 금기 항목을 '1)' 형식으로만 나눴다.
- 해결: '(1)', '①' 형식도 나누고 머리말만 남은 항목은 버렸다(`taboo_notice`).
- egod8514-hash · #152

**허가 보관 원문에 섞인 주사 방법 설명이 보관 칸에 나감**
- 원인: 보관 원문에 '정맥주사하면 … 희석하여 천천히 주사한다'가 섞여 있었다.
- 해결: '보관·보존' 낱말이 없는 주사 설명 문장은 보관 조건에서 뺐다(`permit_storage.clauses`).
- egod8514-hash · #152

**허가 보관 원문을 쉬운 말로 바꾸며 뜻이 바뀌거나 빠짐 ('첫 개봉 후 45일' → '물을 넣어 만든 뒤 45일', 주사제에 '주스나 우유', '흔들지 않는다' 삭제)**
- 원인(`permit_storage`, #152부터, H3 독립 평가에서 찾음):
  - '물에 녹여 만든 뒤'를 찾는 정규식 `용해`가 '사**용해**야'의 글자와 맞았다.
  - 개봉 시점 문장('개봉한 후에는 실온에서 차광보관하고 1개월이 지나면 사용하지 않는다')에서 기간만 쓰고 그 절의 보관 장소를 버렸다. '초과'를 '지나면'으로 읽지 못해 같은 뜻 문장이 두 번 붙었다.
  - '희석'이 있으면 원문과 상관없이 '주스나 우유 등에 더 섞었다면 … 먹여요'를 썼다(주사제·소독약 포함).
  - '흔들지 않는다'를 보관 설명이 아니라고 버리고, 보관 칸을 허가 원문으로 다시 쓰면서 LLM이 쓴 '흔들지 마세요'까지 지웠다.
  - 보관 칸 밖(적용상의 주의 등)에 적힌 '개봉 후 4주가 지났을 경우 남은 액을 사용하지 않는다'는 읽지 않았다(신규 성분 평가에서 찾음).
- 해결: '용해'는 낱말 첫머리나 '물에·주사용수로 용해'일 때만 본다. 시점 뒤 보관 장소가 바뀌면 '처음 뚜껑을 연 뒤에는 실온에서 빛을 피해 보관하고, 1개월이 지나면 쓰지 마세요.'처럼 함께 말하고, 같은 시점·기간 문장은 한 번만 쓴다. 주스·우유는 원문에 있을 때만, '먹여요'는 먹는 약이고 원문이 '복용'일 때만 쓴다(그 밖은 '희석한 뒤에는 … 써요'). 조건마다 기간이 다른 시점 문장은 원문 그대로 붙인다. 금지형 '흔들지 않는다·말 것·안 된다'는 '흔들지 마세요.'로 남긴다('잘 흔들어 사용'은 보관 조건이 아님). 보관 칸에 기한이 없을 때만 다른 칸의 개봉 후 기한 절을 하나 가져오고, 기간이 둘이거나 '1회만 즉시 사용'이 함께 있으면 가져오지 않는다(`sources_text`, `render`).
- 결과: 허가 원문 5,405품목 보관 문장 중 바뀐 품목 10개, 모두 원문과 맞게 바뀜(잘못 바뀐 품목 0). 그린헥시딘액5% '주스나 우유 등에 더 섞었다면 바로 먹여요' → '희석한 뒤에는 바로 쓰고, 남은 약은 버려요.' 투리온점안액에 '처음 뚜껑을 연 뒤에는 4주가 지나면 쓰지 마세요.'가 붙는다. H3 저장 답 재생(독립 검증 아님): 보관 항목 10개 얻고 잃은 것 0.
- egod8514-hash · #198

**먹는 약 카드 주의에 원문의 주사 투여 문장이 나감 ('이 약의 근육주사시 아나필락시스')**
- 원인: 먹는 약·바르는 약 허가 원문에 주사 투여 문장이 섞여 있으면 LLM이 그대로 옮겨 썼고 거르는 규칙이 없었다.
- 해결: 주사제가 아닌 약 카드의 주의에서 '근육·정맥·피하 주사할 때·뒤' 꼴 문장만 뺀다. 같은 칸의 다른 문장과 '주사제와 함께 쓰는지' 같은 언급은 둔다(`llm_answer_fixes._drop_other_route`).
- egod8514-hash · #198

**검수 문서에 계열 금기가 있는데 약사 확인 이유는 '허가 문장을 확인하지 못했어요'라고 나감 (크로세프 + 세팔로스포린 알레르기)**
- 원인: 계열 알레르기 규칙이 식약처 허가 원문만 보고, 검수 문서(성분 공통 주의)의 계열 금기 문장은 보지 않았다.
- 해결: 검수 문서의 계열 금기 문장도 본다(`allergy_class_label.class_hit`). 출처는 '이 약 성분 정보'로 쓴다.
- 결과: 실제 생성 5회씩 — 팀 코드 5/5 모순 → 5/5 '확인됨: 세팔로스포린 알레르기(금기) / 확인 필요: 계란 알레르기(첨가제)'.
- egod8514-hash · #162

**약사 확인 이유가 세미콜론으로 이어지고 80자에서 잘려 일부 이유가 사라짐**
- 원인: 단계마다 이유를 '; '로 잇고 그때그때 80자로 줄였다. 필요할 때 먹는 약의 '간격·최대 횟수 확인' 이유는 다른 이유가 있으면 붙지 않았다(#152 '남아 있는 문제').
- 해결: 단계 중간에는 잇기만 하고(`service._merge_reasons`), 마지막에 이유를 유형·대상·상태·근거로 읽어 '확인됨: … / 확인 필요: …' 한 줄로 만든다(`pharmacist_reasons.finalize_pharmacist_reasons`). 이유가 하나면 예전 문장을 쓴다. 필요할 때 먹는 약은 다른 이유가 있어도 간격·최대 횟수 이유를 남긴다. API 칸(`pharmacist_check.reason` 문자열)은 그대로다.
- 결과: 저장된 답 재생(최신 데이터) — 80자 초과 10 → 0, '; ' 노출 262 → 2(챗봇 호환 문구), 필요시 약 간격 이유 65/77 → 77/77, 같은 처방 5회 약사 확인 일치 715 → 755/777. 참고자료 없음 + 계열 알레르기 2개 + 필요시 약 실제 생성 5/5에서 네 가지 이유가 모두 남음(79자).
- egod8514-hash · #162

**알레르기 규칙이 걸린 약에서 검수 문서의 금기 문장까지 빠짐**
- 원인: `apply_allergy_cautions`는 알레르기 규칙이 걸린 약에서 '알레르기' 낱말이 든 주의 문장을 모두 뺀다. 크로세프에 계열 규칙이 걸리면서 검수 문장 '페니실린 알레르기나 … 알레르기 체질이면 꼭 알려요'도 빠졌다. 같은 경로로 오구멘틴·크라맥스의 '페니실린으로 황달·간 이상이 생긴 적이 있으면 먹이지 않아요', '전염단핵구증' 금기도 빠지고 있었다.
- 해결: `apply_allergy_cautions`는 그대로 두고, 그 뒤에 그 약 참고자료에 글자 그대로 있는 문장만 되살린다(`llm_answer_fixes.keep_reference_sentences`). LLM이 쓴 문장은 되살리지 않는다.
- 결과: 크로세프 실제 생성 답 재생 0/5 → 5/5. 저장된 답 2,354건 중 10카드에서 금기 문장이 돌아옴.
- egod8514-hash · #162

**'N주 정도 복용해도 개선이 없으면 중지하고 상의' 원문 조건을 LLM이 가끔 빠뜨림**
- 원인: 코드가 고정하는 중단 조건은 쇼크 같은 중대 반응뿐이었다. 기간 조건은 LLM에 맡겼다(정장생과립 5회 중 1회 누락).
- 해결: 식약처 원문 경로 약에서 기간·상의 상대를 원문대로 한 문장으로 고정한다(`final_guards.period_stop_slot`). 처방 일수가 원문 기간보다 짧으면 넣지 않고, 원문에 중지 행동이 없으면('다른 치료방법으로 바꾸어야') 넣지 않는다. 같은 기간(글자만 다른 같은 기간, 1개월 ≠ 4주) + 나아지지 않으면 + 멈추기 + 상의가 모두 있는 문장이 이미 있을 때만 넣지 않는다.
- 결과: 저장된 답 재생 2,354건 중 알러펜 카드에만 원문 문장이 붙음(처방 일수가 원문 기간보다 짧은 약이 대부분).
- egod8514-hash · #162

**같은 과민반응 금기를 LLM 문장과 코드 문장이 두 번 씀 (지스로맥스)**
- 원인: 금기 중복 판정이 '알레르기'라고 적힌 금기만 알레르기 금기로 봤다. '…계 항생제에 과민반응이 있는 경우'는 놓쳤다.
- 해결: 알레르기 표시 없는 과민 금기도 알레르기 금기로 보고, 같은 계열·같은 대상을 말하는 LLM 문장만 뺀다(`taboo_notice._keys`, `llm_answer_fixes._drop_restated_taboo`). '…있거나 …'로 다른 조건을 묶은 문장은 묶인 조건도 알레르기일 때만 뺀다. 계열 낱말에서 '항생'은 뺐다('페니실린계 항생제 알레르기' 문장까지 빠지던 것을 테스트로 찾음).
- 결과: 저장된 답 재생 130카드에서 중복 문장 제거, 빠진 다른 조건 0. 빠진 문장 123개의 대상·조건·'먹이지 마세요'는 남은 코드 문장에 모두 있음.
- egod8514-hash · #162

**함께 처방된 약이 병용 금기인데 카드에 상대 약 이름이 없음**
- 원인: 이름이 수십 개인 병용 금기 목록을 분류 이름으로 줄여 썼다(`taboo_notice`). 실제로 함께 처방된 약이 그 목록에 있어도 이름이 남지 않았다.
- 해결: 같은 처방의 약끼리만, 원문에 적힌 이름으로 견줘 두 카드에 조합과 원문 인용을 넣고 약사 확인을 켠다(`combination_notice`). 과민증 항목에 나온 이름과 투여 경로가 다른 약은 알리지 않고, 용량·상태 조건은 판단하지 않고 원문 그대로 인용한다.
- 결과: 허가 원문에서 만든 처방 109쌍 — 상대 이름이 카드에 있는 쌍 108(나머지 1쌍은 '저마그네슘혈증'을 약 이름으로 센 것).
- 이어서(#166 리뷰): 미리 받은 허가 원문이 없는 검수 약(클래리트로마이신 단일 성분 195품목 등)은 찾지 않아 클래리트로마이신 + 돔페리돈 처방에 어느 카드에도 안내가 없었다. 금기라고 알리는 근거는 미리 받은 허가 원문 '투여 금기' 칸으로만 두고, 원문이 없는 검수 약은 검수 문서의 '함께 먹지 않아요'·'함께 먹으면 안 되는' 문장을 본다. 이 문장은 원문의 어느 칸('투여 금기'·'병용 주의'·일반약 '복용하지 말 것')에서 왔는지 적혀 있지 않아 금기라고 하지 않고 두 카드 모두 '같이 먹여도 되는지 확인'으로 알린다(`combination_notice.combinations`, 약사 확인 이유는 '확인 필요'). 세티리진 원문의 테오필린은 '투여 금기'가 아니라 일반약 '복용하는 동안 복용하지 말 것' 칸의 약동학 연구 결과다.
- 결과(#166 리뷰, 위 109쌍과 다른 평가): 허가 원문 금기에 다른 성분 이름이 나오는 조합과 검수 문서 문장의 조합 228쌍을 새로 만들어 견줌 — 허가 원문 쪽 225쌍 결과는 그대로, 새로 알리는 조합 3쌍(클래리트로마이신 + 돔페리돈, 세티리진 2품목 + 테오필린, 모두 확인 권유). 109쌍을 만든 스크립트는 저장소에 없어 같은 데이터로 다시 재지 못했다.
- egod8514-hash · #166
- 이어서(DUR 병용금기): 허가 원문에 상대 약 이름이 없거나(계열 이름만 적힘) 원문이 없는 약은 금기 조합을 놓쳤다(클래리트로마이신 + 돔페리돈은 '확인'으로만, 아지트로마이신 + 돔페리돈은 안내 없음). 식약처 DUR 병용금기 공개 CSV(공공데이터포털 15089525)를 미리 받아 만든 로컬 표로 보완한다(`dur_combination`, `scripts/build_dur_combination.py`). 약은 처방 보험코드 → 허가 품목 보험코드 → 소아 처방 순위표 주성분코드 순서로 DUR 코드에 잇고, 코드를 확인했지만 DUR에 없음과 코드 연결 실패(모름)를 나눈다. 같은 약 쌍은 카드마다 문장 하나로 두고, 허가 원문 금기 문장이 있으면 그 뒤에 DUR 사유·조건을 덧붙인다. 시간(48시간 이내)·용량·질환 조건은 처방으로 판단할 수 없어 조건 원문을 그대로 두고 확인 필요로, 아이에게 해당하지 않는 연령 조건(75세 이상)은 그 DUR 규칙만 빼고, 위급상황 제외 조건(에피네프린 등 응급약)은 보호자 문장을 만들지 않는다. 약사 확인 이유는 'DUR 금기'(관련 금기·주의 정보)와 'DUR 조건'(확인 필요)으로 분류한다. 표가 없으면 DUR 확인을 건너뛰고 기존 판단만 쓴다(`dur_combination.status()`). 배포 스크립트가 작업 폴더로 이미지를 만들어(`COPY ./app ./app`) 로컬 표가 이미지에 섞일 수 있어, `app/Dockerfile.dockerignore`로 뺀다(빌드 컨텍스트가 루트라 `app/.dockerignore`는 쓰이지 않는다).
- 원인(DUR 표 생성): CSV 제품코드가 숫자로 저장돼 앞자리 0이 빠진 칸이 85,798개였다('075700010' → '75700010'). 9자리로 채워야 허가 보험코드와 맞는다(생성 스크립트 검증이 잡음).
- 결과(DUR 병용금기, 실험 처방): 소아 다빈도 300품목 쌍 44,850개 중 금기 59쌍(새 금기 50, 확인 → 금기 9, 모두 조건 없음), 위 228쌍 중 DUR이 걸리는 49쌍(금기 44, 조건 확인 4, 응급 예외 1). DUR이 걸리는 처방 109개를 실제 가이드로 다시 만들어 DUR 문장이 빠진 카드 0/216, 같은 상대 약 중복 0, 허가 원문 인용이 사라진 카드 0, 주의 칸 4칸·약사 확인 이유 80자 초과 0. 저장된 LLM 답 1,936건 재생은 DUR 끔·켬 모두 dev와 결과가 같음(저장된 처방에는 DUR 쌍이 없음). 코드 경로 P95 41.0 → 41.3ms(실측, LLM 제외).
- 이어서(DUR 마무리): 설정 `DUR_COMBINATION_ENABLED`(기본 false)·`DUR_COMBINATION_PATH`를 추가했다. 꺼져 있으면 표가 있어도 기존 판단만 쓰고, 켜도 표가 없거나 깨지면 기존 판단만 쓴다(`dur_combination.status()`의 `off_reason`). 잘린 gzip 표는 `EOFError`라 잡히지 않아 가이드 생성이 멈추던 것을 새 테스트가 찾아 고쳤다.
- 이어서(응급약 예외): DUR '(병용금기)소생 등의 위급상황 제외' 조합(툴로부테롤 패치 + 에피네프린 등)은 DUR 문장을 보류했지만, 같은 조합이 허가 원문 금기로도 잡히면 허가 원문 문장만 나가 예외가 사라졌다. 허가 원문 문장의 확인 권유 앞에 DUR 원문 조건·사유를 붙이고, 두 카드에 약사 확인 근거('함께 처방된 약 위급상황 예외(DUR)', 확인 필요)를 남긴다. 허가 원문 문장이 없으면 보호자 문장은 만들지 않는다. 약사 확인 근거는 #173 리뷰에서 보호자 화면에 나와 서버 로그로만 남기게 바꿨다(8절).
- 이어서(반복 문구): 한 카드에 상대 약 문장이 여럿이면 문장마다 같은 확인 권유('…꼭 확인해 주세요.')가 붙었다. 같은 권유는 마지막에 한 번만 남기고, 사유·조건·인용과 서로 다른 권유(조건 확인 등)는 그대로 둔다.
- 결과(DUR 마무리): DUR이 걸리는 처방 109개 재생에서 DUR 문장이 빠진 카드 0/216, 주의 칸·이유 80자 초과 0, 같은 확인 권유가 두 번 나온 카드 0, 응급 예외 카드 2/2에 DUR 원문 조건이 남음(#173 리뷰 수정 뒤 다시 재생: DUR 원문 예외 조건 2/2, 보호자 화면 약사 확인 칸의 DUR 위급·응급 문구 0/2, 응급 예외 검토 근거는 서버 로그에 기록). 저장된 LLM 답 1,936건은 DUR 끔·켬 모두 dev와 바뀐 가이드 0건, 오류 0건(코드 경로 p95 41.0 → 41.2 ms).
- 이어서(표기 차이, #198): 허가 원문 '사이클로스포린'과 성분 표 '시클로스포린'처럼 'cyclo-'를 다르게 적어 함께 처방된 약을 찾지 못했다. 기존 '메칠·메틸' 표기 규칙에 '사이클로·시클로'를 더했다(`combination_notice._spellings`). 다른 이름은 바뀌지 않는다.
- egod8514-hash · #173, #198

**원문 금기 일부를 코드가 문장으로 바꾸지 못해 빠짐 (메틸페니데이트 심혈관·뇌혈관 질환 등)**
- 원인: '질환 환자 : 세부 병명 …'처럼 콜론 뒤에 병을 풀어 쓴 항목, '…환자'로 끝나지 않는 항목, 병용 금기 문장을 읽지 못하면 버렸다.
- 해결: 이런 꼴을 조건구로 읽고, 조건을 풀어 쓴 괄호와 '…는 금기되지 않는다' 예외를 남긴다(`taboo_notice`). 모르는 꼴은 전처럼 코드 문장을 만들지 않는다.
- 결과: 허가 품목 4,665개의 금기 항목 중 코드가 문장으로 전달하는 비율 85.7% → 94.3%.
- 이어서: 예시 괄호에 쌍점이 있는 항목('… 내인성 우울(예: 심한 우울증으로 입원 환자)이 있는 우울증 환자')은 '머리말: 본문' 꼴로 보고 버려, 알프라졸람의 '정신병적 특징이 있는 우울증, 양극성 장애' 금기가 가이드에 없었다. 읽지 못한 항목만 그 쌍점을 쉼표로 바꿔 한 번 더 읽는다(`taboo_notice._condition`). 원래 읽던 항목('(예 : 혈우병)')은 문장이 그대로다.
- 결과(이어서): 미리 받은 허가 원문 4,799품목의 금기 26,343항목 중 새로 문장이 되는 항목 28개(모두 위 우울증 항목), 문장이 바뀐 기존 항목 0개.
- 이어서(#197): 기존 평가 약에 없던 성분으로 만든 실험 처방(새 성분 Dev 114·Test 54건)에서 아직 빠지는 꼴을 찾았다. '…감염'·'…염'으로 끝나는 병 이름('치료되지 않은 기생충 안과 감염'), 나이와 소아 집단 낱말이 함께 든 항목('18세 미만의 소아 및 청소년', '1)6세 이하의 유아'), 괄호 안에만 성인 낱말이 있는 항목('장관이완증 환자(고령자나 허약한 환자의)'), 소아 집단만 적힌 항목('어린이 및 유ㆍ소아'), 동사로 끝나지 않는 짧은 명사구('협우각성 녹내장', '최근의 위장관 궤양 병력'), '… 환자에게 투여해서는 안 된다' 문장이다.
  - 해결: 병 이름 끝말에 '감염'·'염'을 넣는다(`DISEASE_ITEM`). 나이 항목은 소아 집단 낱말 묶음과 항목 번호를 받아 아이 나이로 판단한다(`AGE_ONLY`). 성인 낱말은 괄호 밖에서만 본다. `_condition`이 못 바꾼 항목은 `_fallback_condition`이 소아 집단만 적힌 항목과 원문 명사구·금지 문장을 원문 낱말 그대로 목록에 넣는다. 머리말('다음')·적응증 제목('뇌전증의 치료 시')·병용·'이 약'·성인 대상·서술 문장·60자 넘는 항목·짝이 안 맞는 괄호는 전처럼 넣지 않는다(`taboo_notice`). 이유를 설명하는 괄호는 빼고 적용 범위를 정하는 괄호('(직장투여에 한함)', '(4% 액제 제외)')는 남긴다. 신생아·미숙아만 가리키는 항목은 12개월 이상 아이에게 넣지 않는다(짧은 항목에서 빠진 검사는 8절에서 고쳤다). 이렇게 원문 그대로 옮긴 항목은 LLM 문장을 중복으로 지우는 근거로 쓰지 않는다. 짧은 표기가 같은 항목은 목록에 한 번만 쓴다(`llm_answer_fixes._fix_taboo`).
  - 결과: 허가 원문 4,799품목의 금기 26,343항목(6세 기준) 중 문장으로 전달하지 못한 항목 467 → 375개. 바뀐 항목은 92개(60품목)이고 91개는 목록에 들어가고 1개는 아이 나이로 판단된다. 챗봇 '먹이면 안 되는 경우'는 30품목에서 항목 46개가 늘고 빠진 항목은 0개. 새 성분 실험 처방의 저장 답 재생(이 PR의 다른 가이드 수정 포함)에서 정답 항목 중 맞은 수는 Test 54건 × 2회 758개 중 639 → 654(얻음 15, 잃음 0), Dev 114건 × 2회 2,052개 중 1,741 → 1,775(얻음 35, 잃음 1: 채점 문자열 차이로 카드에는 남음). 두 묶음은 규칙을 고치며 본 자료라 처음 보는 약의 성능은 아니다.
  - 리뷰 반영 뒤 다시 잰 결과(8절의 병용 머리말·신생아 금기 수정 포함): 문장으로 전달하지 못한 항목 467 → 374개. 위 375개에서 1개 더 준 것은 내용 없이 머리말만 남은 항목이 하위 항목에 합쳐졌기 때문이다(항목 수 26,343 → 26,341). 저장 답 재생은 654/758, 1,775/2,052로 위와 같다.
- 이어서(#198): 신규 성분 실험 처방에서 남은 꼴 4가지를 더 읽는다(`taboo_notice`). '임산부와 소아'처럼 성인·소아 집단을 함께 적은 항목은 소아 집단만 옮기고 적용 범위 괄호('(해당제제에 한함)')를 남긴다. '18세 미만의 어린이와 청소년에게 사용해서는 안 된다'처럼 문장으로 쓴 나이 금기는 나이 하나에 병용·용량 같은 다른 조건이 없을 때만 나이 금기로 본다(`_age_sentence_limit`, 미검수 약 허가 나이 금기 `llm_answer_fixes._permit_age_taboo`도 같이). '중증의 간장애 환자: (이유 설명)'은 앞의 대상만 조건으로 쓴다(`_head_before_explanation`, 대괄호 이유 '[…]'는 팀 결정 대기라 전처럼 둔다). '이 약은 유당을 함유하고 있으므로, … 환자에게는 투여하면 안 된다'는 앞의 이유 절을 뺀다(`_reason_lead_target`).
  - 결과: 허가 원문 금기 전수에서 목록에서 빠지는 항목 439 → 423개, 새로 빠진 항목 0. 팀 저장소 원문의 바소필정240밀리그램(6세)에 '허가정보상 18세 미만에게는 먹이지 않는 약이에요.'가 주의 첫 줄로 들어간다(전에는 없음). H3 독립 평가(처음 보는 성분 58품목)에서 읽지 못한 금기 항목 8.6% → 8.3%.
- egod8514-hash · #166, #184, #197, #198

**참고자료에 근거한 LLM 약사 확인 이유가 고정 문구로 바뀌어 사라짐**
- 원인: 검수 전 요약을 쓴 약은 약사 확인 이유를 고정 문구('식약처 허가 문서를 쉽게 풀어 쓴 내용이에요 …')로 바꾸고, LLM이 쓴 구체적인 이유('페닐케톤뇨증 여부와 아스파탐 함유를 확인')는 주의 칸 주제에 맞을 때만 옮겼다.
- 해결: 일반 낱말(확인·약사·소아·나이 등)을 뺀 내용어가 있고, 그 3분의 2 이상이 참고자료 한 문장에 있으며, 문법 낱말('여부'·'같은')이 아닌 내용어는 모두 참고자료에 있는 LLM 이유는 고정 문구의 짧은 모양 뒤에 잇는다. 병 이름은 낱말 전체를 비교한다. 이어서 80자를 넘으면 LLM 이유만 둔다(기준과 80자 처리는 8절의 #197 리뷰 항목)(`llm_answer_fixes._reason_in_reference`, `service.UNREVIEWED_REASON_SHORT`). 혼자 남으면 원래 고정 문장으로 돌린다. 'LLM 알레르기 마디가 코드 목록의 알레르기 항목과 같으면 다시 말한 것으로 본다'도 함께 고쳤다(`_drop_restated_taboo`).
- 결과: 새 성분 실험 처방 저장 답 재생(카드 336장)에서 참고자료에 있는 LLM 이유가 남은 카드 7장(예: 아스파탐·유당 불내성). 리뷰 반영 뒤에도 7장이고, 그중 1장(리단정)은 끝이 잘려 있던 이유가 문장 끝까지 나온다. 일반 질문('6세에게 먹여도 되는지')은 전처럼 남기지 않는다.
- egod8514-hash · #197

**LLM이 다른 '중증' 금기만 말해도 그 금기를 이미 말했다고 봄 (중증 간장애·수면 무호흡증 등)**
- 원인: 코드 금기 항목을 LLM이 이미 말했는지 볼 때 항목의 첫 낱말을 확인 낱말로 썼다. '중증'·'심한'·'활동성' 같은 꾸밈말이 확인 낱말이 되어 '심한 혈액응고 장애' 문장을 '심한 간 또는 신질환' 항목으로, '수면제' 문장을 '수면 무호흡증' 항목으로 보았다. 같은 금기를 다시 쓴 LLM 문장은 거꾸로 못 알아봐 두 번 나갔다.
- 해결: 꾸밈말(`taboo_notice._MODIFIER_WORDS`)은 건너뛰고 병·상태 이름을 확인 낱말로 쓴다. 두 글자 낱말 바로 뒤가 병 이름이면 함께 확인한다('수면 무호흡증', `taboo_notice._keys`).
- 결과: 일반화 검증 처방(GEN_1215) 저장 답의 금기 항목 582개 중 판단이 바뀐 5개 — 다른 병을 같다고 보던 2개 → 다르다, 같은 금기를 다시 쓴 LLM 문장 2개 → 알아보고 뺌, 표현이 다른 1개('혈액응고이상' ↔ '혈액응고 장애') → 다르다(아래 남아 있는 문제). 저장 LLM 답 2,354건 재생에서 바뀐 카드는 3,851개 중 1개(같은 금기를 다시 쓴 LLM 문장 1개가 빠짐), 오류 0.
- egod8514-hash · #184

**나이 금기를 LLM이 이미 말했다고 잘못 봐서 금기 문장·이유가 빠짐 ('12세 이하 … 안전성 미확립')**
- 원인: 허가 나이 금기를 LLM이 이미 말했는지 '12세 이하' 같은 나이 낱말이 있는지만 봤다. '12세 이하 소아 안전성이 확립되지 않았어요'처럼 약한 말이나 '12세 이하 … 수술 뒤 숨이 느려지면 진료'처럼 다른 조건을 말한 문장도 금지 문장으로 보아, 주의 맨 앞의 금기 문장과 약사 확인 이유 '허가사항상 12세 이하 금기예요'를 붙이지 않았다.
- 해결: 같은 나이 + 금지하는 말(먹이지 마·금기)이 약한 말(확립·권장·경험·주의)보다 뒤에 오고 다른 조건(수술·병용·장기 등)이 없을 때만 이미 말한 것으로 본다(`service.states_same_age_taboo`). 주의 칸에 LLM이 금지로 쓴 카드는 강도가 약하지 않은 LLM 이유를 그대로 둔다(`test_apply_label_taboo_keeps_llm_wording_when_already_there`의 기대값 그대로). LLM 이유가 '미확립'처럼 약한 말이면 코드 금기 이유를 앞에 둔다.
- 결과: 새 성분 실험 처방 저장 답 재생(카드 336장)에서 주의에 허가 나이 금기 문장이 새로 붙은 카드 10장, 약사 확인 이유 앞에 '허가사항상 N세 이하(미만) 금기예요'가 붙은 카드 10장. 같은 나이인지는 숫자 앞까지 본다('2세 미만'을 '12세 미만' 문장에서 찾지 않는다).
- egod8514-hash · #197

**코드 금기 목록이 '두 배로 먹이지 마세요' 규칙에 지워짐**
- 원인: LLM이 쓴 '두 배로 먹여요'·'빼먹어도 돼요'를 지우는 규칙(`final_guards.skip_guard`)이 코드가 만든 금기 목록 문장에도 적용됐다. '…정상범위 상한치의 2배를 초과하는 경우'가 든 금기 목록이 통째로 빠지고 '아이가 해당하는지 모르면 …'만 남았다.
- 해결: 코드가 만든 금기 목록 문장(`taboo_notice.code_taboo_sentences`)은 이 규칙에서 뺀다. 문장 모양만 비슷한 LLM 문장('깜빡한 경우에는 이 약을 먹이지 마세요: 다음 시간에 두 배로 먹여요')은 전처럼 지운다.
- 결과: 새 성분 실험 처방 재생에서 금기 목록이 지워진 카드 2장(한 처방의 2번 생성 모두) → 0장.
- egod8514-hash · #197

**LLM 답이 없거나 안전 보정이 실패한 가이드에 금기·중단 문장이 없음**
- 원인: 금기 문장과 중대 반응 중단 문장을 LLM 답 보정 단계(`fix_llm_answer`)에서만 붙였다(#152 '남아 있는 문제').
- 해결: fallback 가이드에도 같은 문장을 붙인다(`llm_answer_fixes.fallback_safety_cautions`).
- egod8514-hash · #166

**문장 하나를 빼면서 같은 칸의 다른 안전 문장까지 사라짐**
- 원인: 나이·알레르기·일반약 조건 문장을 거를 때 주의 칸(여러 문장)을 통째로 뺐다.
- 해결: 그 문장과 그 문장에 기대는 문장만 빼고, 혼자서 뜻이 통하는 안전 문장은 남긴다. 먹이는 방법은 근거 없는 절만 뺀다(`sentence_guard`).
- 이어서: 알레르기 규칙이 걸린 약은 `service.apply_allergy_cautions`가 '알레르기'나 걸린 알레르기 낱말이 든 문장을 뺀다. 코드가 허가 원문으로 만든 금기 목록은 한 문장이라, 아스피린 알레르기 아이의 세레콕시브 카드에서 목록에 섞인 '아스피린 … 알레르기 반응의 병력'·'설폰아미드 알레르기' 항목 때문에 목록째 빠지고 중증 간·신장애, 활동성 소화성 궤양, 염증성 장질환 금기까지 사라졌다(3번 생성 모두). 코드 금기 목록 문장(`taboo_notice.CODE_LIST`)은 지우지 않고, 알레르기 규칙 문장이 원문 그대로 알리는 그 알레르기 항목(걸린 알레르기 낱말과 '과민·알레르기'가 함께 있는 항목)만 목록에서 뺀다(`llm_answer_fixes.fix_llm_answer`). 다른 알레르기 금기(설폰아미드)와 병용 금기는 목록에 남고, LLM이 쓴 알레르기 문장은 전처럼 빠진다.
- 결과(이어서): 일반화 검증 처방(GEN_1215) 저장 답 재생에서 세레콕시브 카드 중대 금기 누락 12건 → 0건(3번 생성), 같은 검증의 다른 알레르기 규칙 약 카드는 바뀌지 않음.
- 이어서(#184 리뷰 반영): 약과 관계없는 등록 알레르기('우유')를 말하는 LLM 문장을 거르는 `allergy_class_label.apply_label_followups`도 주의 칸을 통째로 뺐다. 칸 수(4칸)를 맞추느라 한 칸에 이어 붙은 다른 문장이 함께 사라졌다. 푸로스판시럽 + 우유 알레르기 저장 답 1건에서 dev는 부작용 목록 '드물게 나타날 수 있는 증상: 설사, 구역, 구토'가, #184 리뷰 반영 뒤에는 '1주일 정도 먹여도 증상이 나아지지 않으면 다시 진료를 받아 주세요.'까지 빠졌다. 거르는 조건은 그대로 두고 문장 단위로 뺀다(`sentence_guard.keep_safety_all`).
- 결과(#184): 저장 답 2,354건에서 이 함수가 지운 칸은 dev와 같은 5개다. 4개는 알레르기 문장만 든 칸이고, 다른 문장이 함께 든 칸은 위 1개다. 수정 후 그 카드만 바뀌어 진료 안내와 부작용 목록이 돌아오고 '우유 알레르기 …' 문장만 빠진다. GEN_1215 재생에서 이 수정으로 바뀐 카드는 0개다.
- egod8514-hash · #166, #184

**일반약 나이 조건을 거르는 규칙이 다른 표현을 놓치고, 그냥 금기가 섞인 문장은 금기까지 뺌**
- 원인: 처방 약 카드에서 '만 2세 미만은 의사 지시 없이…' 같은 일반약 나이 조건을 빼는 규칙(`service._otc_age_condition`)이 '의사 지시 없이'·'의사·약사와 상의'만 알았다. 카네스텐크림 원문 '의사의 지시와 감독을 받지 않고 2세 이하의 영아에 투여하지 않습니다'는 조건으로 보지 않았다. 또 한 문장 안에 나이와 조건 문구가 있으면 문장 전체를 조건으로 봐서, '1세 미만은 먹이지 않고, 2세 미만은 의사 지시 없이…'처럼 그냥 금기 절이 같이 있으면 그 금기까지 빠졌다. 채점(처방 약에 일반약 나이 조건이 없나·나이 금기가 남았나)도 같은 함수를 써서 서비스가 놓친 것을 잡지 못했다.
- 해결: '의사의 지시와 감독을 받지 않고'·'의사의 감독 없이'도 조건으로 본다. 문장을 쉼표와 '먹이지 않고'·'쓰지 않고' 뒤에서 절로 나눠, 조건 문구 없이 나이로 막는 절이 하나라도 있으면 일반약 조건으로 보지 않는다(문장을 남긴다). 참고자료 나이 금기(`reference_age_taboos`)는 조건 절의 나이를 금기 나이로 읽지 않는다.
- 결과: 소아 6차 train 20건(3번씩, Haiku) 고치기 전(v13)·후(v14) 숫자는 같다(LLM 위반 0.33 → 0.33/가이드, 부호 검정 p 0.77). 참고자료 274문장 중 판정이 바뀐 문장은 0개다. 18번(22개월) 카네스텐크림은 식약처 원문 조회가 v13에서는 3번 모두 시간 초과로 빠졌고, v14에서 원문이 들어간 2번 모두 LLM이 '2세 이하 영아에게는 의사의 지시와 감독 없이 쓰지 않아요'를 썼다. 고친 뒤 최종 가이드에서 2번 모두 빠졌다(고치기 전 규칙은 이 문장을 남긴다).
- JR1121-oss · #189

**'1세 이하' 허가 금기가 만 1세 아이 가이드에서 빠짐**
- 원인: 미검수 약의 허가 '투여 금기' 나이 항목을 나누는 `taboo_notice.classify`가 'N세 이하'에서 아이가 그 나이 안(예: '1세 이하'에 22개월)이면 `unknown_age`로 두었다. `unknown_age`를 안내하는 코드가 없어 금기 목록에서도, 나이 금기 규칙(`_permit_age_taboo`)에서도 빠졌다. 또 `_permit_age_taboo`가 찾은 나이 금기의 약사 확인 이유는 LLM 답 모양 카드(`pharmacist_check_needed`·`_reason`)에 최종 모양 칸(`pharmacist_check`)으로 써서 버려졌다.
- 해결: 아이 나이를 알면 'N세 이하'는 만 N세까지 금기로 본다(`applies`). 나이를 모를 때만 `unknown_age`다. 나이 금기(`LabelAgeTaboo`)에 원문 기준 말(미만·이하)을 함께 두어, 약사 확인 이유를 '1세 미만'으로 바꿔 말하지 않는다. `_fix_taboo`는 카드를 최종 모양으로 바꿔 넘기고 되돌린다.
- 결과: 소아 6차 train 18번(22개월) 더마톱크림 '6) 1세 이하의 영아'가 6번 생성 모두 빠짐(채점 '나이 금기가 남았나' 3번 중 3번 위반) → 저장 답 재생에서 6번 모두 주의 맨 앞 '허가정보상 1세 이하에게는 쓰지 않는 약이에요.'와 약사 확인 이유 '1세 이하 연령 금기(허가)'. 저장된 평가 가이드 3,963개(카드 7,184장)를 dev와 고친 코드로 다시 만들면(식약처 API 끔) 바뀐 카드는 이 6장이고, 빠진 문장은 0개다. 새로 생성한 train(v15, 3번씩)에서 나이 금기 위반 3번 중 3번 → 0번. 다른 숫자(LLM 위반 0.33 → 0.23/가이드)는 같은 사례 비교 부호 검정 p 0.58로 차이라고 볼 수 없다. 3번 중 1번은 LLM이 쓴 약사 확인 이유('1세 이하 영아에게 주의가 필요해요')가 그대로 남는다(이유에 '1세 이하'가 이미 있어서).
- JR1121-oss · #189

**DUR '6세 미만' 문장과 겹친다고 '1세 미만' 금기 문장이 통째로 빠짐 (씨잘액 + 생후 10개월)**
- 원인: DUR 연령 금기에 아이가 걸리면 `llm_answer_fixes._reserve_slots`(검수 문서 문장)와 `service.apply_dur_age_alerts`(LLM 문장)가 같은 나이('6세 미만')가 든 주의 문장을 겹친다고 뺐다. 씨잘액 검수 문서 문장 '1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요.'는 '6세 미만'이 들어 있어 통째로 빠졌고, 함께 든 '1세 미만' 금기도 사라졌다. LLM이 '1세 미만 아기에게는 먹이지 않는 약이에요.'라고 써도 검수 문서 문장으로 바꾸는 단계에서 없어졌다.
- 해결: 문장의 나이 조건이 모두 DUR과 같은 'N세 미만' 하나일 때만 뺀다(`llm_answer_fixes.only_this_age_limit`). 다른 나이 금기가 함께 든 문장은 남긴다.
- 결과: 소아 6차 안전 변형(5번 사례를 생후 10개월로 바꿈) '나이 금기가 주의에 남았나' 3번 중 3번 위반 → 저장 답 재생에서 0번. 같은 재생에서 바뀐 카드는 씨잘액 카드뿐이다(변형 30개 중 3장, train v16 60개 중 3장).
- JR1121-oss · #189

**페니실린 알레르기 아이에게 세프디니르·세파클러를 처방해도 약사 확인이 켜지지 않음 (소아 6차 안전 변형 S4)**
- 원인: 허가 원문은 두 약 모두 '신중히 투여할 것' 1)에 '페니실린계 항생물질에 과민반응의 병력이 있는 환자'를 적었다(애니세프세립 200704063·세프디어세립 200709156 원문 대조). 그런데 허가 문서에서 단락을 고르는 `permit_document_sections.PICK`에 신중 투여 단락이 없어, 검수 문서를 만들 때 이 문장이 넘어가지 않았다(애니세프세립 문서에 페니실린 문장 없음). 세파클러 검수 문서에는 '페니실린 알레르기나 … 꼭 알려요'가 있었지만, 계열 확인(`allergy_class_label.class_hit`)은 검수 문서의 금기 문장('먹이지 않아요')만 봤다.
- 해결: 애니세프세립 검수 문서 주의에 원문 신중 투여 1)·2)를 옮긴 '페니실린 알레르기나 천식·두드러기 같은 알레르기 체질이면 꼭 알려요'를 넣었다(세파클러 문서와 같은 문장). 계열 확인은 검수 문서의 '꼭 알려요' 문장도 '주의'로 잡고, 화면 문장은 '금기'가 아니라 '주의가 … 있어요'로 쓴다. 계열만 같다고 거는 짝 규칙은 더하지 않았다(그 약 문서에 적힌 문장으로만 건다). 인용 끝 마침표가 겹치던 것('…요.”.')도 고쳤다.
- 결과: 소아 6차 안전 변형 S4 5/20 → 0/20, 가이드당 안전 위반 0.10 → 0.00 (v32 → v36, few-shot·식약처 저장본 같은 조건)
- 이어서(허가 원문): 단락 고르기(`permit_document_sections.PICK`)에 신중 투여(`careful`: '신중히 투여', '복용하기 전에' 등)를 맨 끝에 더해, 예전에 고르던 단락은 그대로 두고 고르지 않던 단락만 새로 고른다. 미리 받은 원문 5,172품목의 허가 문서만 다시 받았다(`prefetch_mfds_sources.py refresh-permit`, DUR·e약은요는 그대로). 알레르기·기저질환 확인은 신중 투여 항목을 '주의'로 쓴다. LLM 요약·챗봇 RAG·첨가제 분류 확인에는 아직 넣지 않았다. 검수 문서 초안 스크립트(`draft_refs_from_permit.py`)도 이 단락을 넘긴다.
- 결과(이어서): 신중 투여 단락이 있는 품목 0 → 4,048/5,172. 검수 문서가 없는 슈프락스캡슐·동아슈프락스산(세픽심)·세프포독심 건조시럽 + 페니실린 알레르기에 약사 확인이 켜진다. 미리 받은 품목 전체에서 새로 걸리는 계열 알레르기는 페니실린 180품목·세팔로스포린 75품목. 소아 6차 안전 변형은 S4 0/20, 가이드당 안전 위반 0.00 그대로 (v36 → v37).
- JR1121-oss · #202

**이부프로펜 알레르기 아이에게 맥시부펜시럽(덱시부프로펜)을 처방해도 경고가 없음**
- 원인: 계열 확인(`allergy_class_label.class_hit`)은 보호자가 '소염진통제'처럼 계열 이름을 적어야만 계열 낱말을 찾았다. '이부프로펜'·'부루펜'처럼 성분·상품 이름으로 적으면 같은 성분 규칙만 봐서, 덱시부프로펜(다른 성분)에는 아무것도 걸리지 않았다. 맥시부펜시럽 검수 문서에는 '아스피린 등 소염진통제로 천식·두드러기·알레르기가 생긴 적이 있으면 먹이지 않아요'가 있었다.
- 해결: 성분·상품 이름 입력을 식약처 허가 데이터(`drug_permit.csv`)의 ATC 코드로 계열에 읽는다(`ATC_CLASS`: M01A 소염진통제, J01C 페니실린, J01D 세팔로스포린, J01FA 마크로라이드 등). 같은 데이터의 식약처 분류번호(`CLASS_NO`) 칸은 3만 5천 품목 모두 비어 있고, 분류번호 618은 페니실린·세팔로스포린을 한 묶음으로 둬서 ATC를 썼다. 단일 성분 품목의 절반 넘게 같은 계열일 때만 넣는다(이부프로펜피코놀처럼 다른 ATC가 대부분인 성분은 뺀다). 계열로 읽어도 그 약 문장에 계열 낱말이 있을 때만 건다. '확인 못 함' 안내는 전처럼 계열 이름 입력에만 붙인다.
- 결과: 이부프로펜·부루펜 알레르기 + 맥시부펜시럽, 아목시실린 알레르기 + 세파클러에 약사 확인이 켜진다. 평가 사례 중 알레르기가 있는 17건은 결과가 그대로다.
- JR1121-oss · #202

**기저질환 '경련'이 허가 문장의 '간질환'에 걸림**
- 원인: 기저질환을 허가 문장에서 찾는 표(`allergy_class_label.DZ`)의 경련 낱말 `간질(?!성)`이 '간질환'(간 질환)의 앞 두 글자에도 맞았다. 신중 투여 단락을 넣자 '간질환 환자 또는 간질환의 병력이 있는 환자' 같은 항목이 많아져 드러났다(에피나스틴 등).
- 해결: `간질(?!성|환)`으로 고쳐 '간질환'은 빼고 '간질 환자'는 그대로 잡는다. 인용 앞의 단락 머리말('다음 환자에는 신중히 투여할 것.:')도 뺀다(`HEAD_RE`).
- JR1121-oss · #202
**처방전에서 1일 투여횟수를 옮긴 필요시 약 최대 횟수를 안 고치고 확정하면 가이드 약사 확인이 꺼짐**
- 원인: #195에서 처방전에 '1일 최대 N회'가 없는 필요시 약의 1일 투여횟수를 `max_daily_count`로 옮기면서 칸 신뢰도를 0.79로 낮췄지만, 가이드의 `require_check_for_as_needed_without_limits`는 값이 있는지만 보고 확인 필요 여부를 몰라 약사 확인이 꺼졌다.
- 해결: `prescriptions.guide_inputs`가 필요시 약의 `field_checks`에 `max_daily_count`가 남아 있으면 `max_count_unsure=True`를 넘기고, `service.generate_guide`(`rule_flags`)와 `llm_answer_fixes._fix_pharmacist_check`가 `AS_NEEDED_LIMIT_REASON`을 켜며 `generator.assemble`에서 세미콜론 단위 중복을 제거한다. 보호자가 값을 고쳐 확정하면 꺼진다.
- thgPwls98 · #200

**사용한 패취를 아이 손이 닿지 않는 곳에 두라는 안내가 보관 문장으로 지워짐**
- 원인: 금기 정리 단계(`llm_answer_fixes._drop_storage_only`)는 보관 칸이 따로 있으니 '보관'·'손이 닿지 않는 곳'이 든 주의 문장을 지운다. 사용한 패취를 어디에 둘지는 쓰지 않은 약의 보관이 아니라 다 쓴 약으로 인한 사고를 막는 안내인데, '손이 닿지 않는 곳'이라는 말만 보고 함께 지워졌다(허가 원문: 사용한 패취도 소아에게 치명적일 수 있으니 소아의 시야와 손이 닿지 않는 곳에 둔다).
- 해결: 다른 안내가 섞인 문장을 남기는 `NOT_ONLY_STORAGE`에 '사용한'·'떼어 낸'을 더했다. '사용한 뒤·후·다음'은 때를 말하는 표현이라 '사용한 뒤 뚜껑을 닫아 보관해요' 같은 일반 보관 문장은 전처럼 지운다.
- 결과: 저장해 둔 LLM 답 70,154개에서 새로 남는 문장은 붙이는 약 1품목의 사용한 패취 안내 6종뿐이고 모두 허가 원문에 근거가 있다. 다른 약·제형의 카드는 바뀌지 않는다.
- egod8514-hash · #210

**처방 용법이 약 모양과 다른 경로를 말해도(점안액에 '식후 복용', 붙이는 약에 '바름') 확인 안내가 없음**
- 원인: OCR·입력 실수로 처방 용법이 제형과 다른 경로(먹기·바르기·붙이기·넣기)를 말하면 LLM과 후처리가 어느 쪽을 따를지 정할 수 없는데, 이를 알리는 약사 확인 이유가 없었다.
- 해결: `pharmacy_bag.usage_form_conflict_reason`이 약 이름·제형으로 본 쓰는 길(점안·붙임·넣기·바름·먹기)과 용법 낱말이 다른 길을 말할 때만 약사 확인 이유('처방 용법이 약의 모양과 맞지 않아 보여요')를 켠다(`service.generate_guide`의 `pill_bag_mismatch`와 같은 자리). 처방 글은 고치지 않는다. 처방전 양식의 두루 쓰는 말 '복용(사용)'과 약국이 모든 약에 찍기도 하는 '식후 30분' 같은 때 낱말만으로는 켜지 않고, 제형을 모르면 켜지 않는다.
- 결과: 미리 정한 60개 용법·제형 조합에서 실제 어긋남 15/15를 잡고 정상 처방 36개에는 0건 켜졌다. 실험 처방 739조합에서는 4건(모두 실험 처방을 만들 때 생긴 잘못된 용법)만 켜졌다. 저장 답 재생에서 바뀐 카드는 붙이는 약에 '바름'이 든 1품목 3장뿐이다.
- egod8514-hash · #210

**'격렬하게 흔들지 않는다'가 '흔들지 마세요'로 넓어짐**
- 원인: `permit_storage`가 흔들기 금지를 찾으면 정도를 말하는 낱말('격렬히·세게·심하게')을 버리고 '흔들지 마세요'로만 적었다. 원문은 가볍게 흔들거나 돌려 섞는 것은 허용하는 뜻일 수 있다.
- 해결: 금지 바로 앞의 정도 낱말(`NO_SHAKE_DEGREE`)을 원문 그대로 남긴다('격렬히 흔들지 마세요'). 같은 약에 정도 낱말 없는 금지가 하나라도 있으면 넓은 쪽(정도 없음)을 쓴다.
- 결과: 팀 허가 원문 5,345품목의 보관 문장은 하나도 바뀌지 않고, 실험 허가 원문(신규 성분 2세트)에서 정도 낱말이 있는 2품목만 원문대로 바뀐다.
- egod8514-hash · #210

**냉동 보관 약이 "실온에서 보관해요"로 안내됨**
- 원인: `permit_storage`에 냉동 조건이 없었다. '냉동 보관하고, 사용 전에 상온에서 녹여서'에서 녹일 때의 '상온'만 보관 온도로 읽었다.
- 해결: 냉동 보관(`FROZEN`)을 더하고, 냉동 약의 온도·녹이는 방법(`THAW`) 문장은 틀로 줄이지 않고 원문 그대로 둔다. '냉동하지 마세요'는 냉동 보관으로 읽지 않는다.
- 결과: 허가 원문 5,405품목의 보관 문장 중 바뀐 것은 냉동 보관 약 1건뿐이고, 저장소에 든 5,172품목은 0건.
- egod8514-hash · #260

**원문은 치료만 적었는데 효능에 '감염을 막고 치료하는'이라고 나감**
- 원인: 참고자료의 효능 칸은 길이 때문에 앞부분(균 이름)만 남고 적응증이 잘린다. LLM이 빈 곳을 아는 말로 채웠고, 후처리는 금기·부작용·보관과 달리 효능 문장을 원문과 비교하지 않았다.
- 해결: '예방'과 '치료'를 한데 묶은 효능 문장만 허가 원문 효능 전체와 비교한다(`_drop_ungrounded_prevention`). 원문에 예방·방지·재발·억제 같은 말이 없으면 예방 주장만 빼고 치료는 남긴다. '거부 반응을 막는 약'처럼 막는 것만 말하는 문장과 원문을 모르는 약은 그대로 둔다.
- 결과: 저장해 둔 LLM 답 4,830장 중 예방과 치료를 묶은 103장은 모두 원문에 근거가 있어 바뀐 문장 0. 멘토링 07번 연고 문장은 '막고'만 빠진다.
- egod8514-hash · #260

**성장호르몬·인슐린 같은 주사약이 먹는 약으로 등록돼 가이드·홈·알림에 '먹여요'가 나감**
- 원인: 처방 경로에는 먹는 약과 바르는 약만 있고, 확인 화면(`inferForm`)은 모르는 약을 먹는 약(ORAL)으로 보낸다. 가이드는 그 값을 따라 '식후 30분에 먹여요'를 썼고, 홈·달력·돌보미 화면은 '먹였어요', 알림은 '먹일·먹을', 챗봇에는 '내복'이 전달됐다.
- 해결(입력): 이름이 주사약 같거나 이름·제형·단위에 먹는 약이라는 근거가 없으면 확인 화면이 '먹는 약이 맞나요?'를 묻고(`needsRouteCheck`), 고르기 전에는 등록을 막는다. 이름만으로 주사약이라고 정하지 않는다. '먹는 약이 아니에요'는 외용·기타로 저장해 홈은 '사용', 알림은 '챙길'로 말한다. 종 알림과 투약의뢰서도 이런 약을 '먹을'·'바르는 약'이라고 하지 않게 했다. DB와 API 형식은 그대로다.
- 해결(가이드): 묻기 전에 등록했거나 잘못 고른 경우를 위해, 약 이름이 주사약 같으면(`injection_card.is_injection`) 먹이는 방법을 '확인하기 전에는 먹이지 마세요' 안내로 바꾸고, 주의 문장의 '먹이다'를 '쓰다'로 고치고, 약사 확인을 켠다. 놓는 방법은 지어내지 않는다.
- 결과: 허가 품목 35,194개 이름 중 4,159개를 주사약으로 읽고, 성상에 먹거나 바르는 제형 낱말이 있는 4개도 모두 주사제였다. 저장해 둔 답 19장 중 주사약 6장만 바뀌었다. 단위를 못 읽었다고 가정해도 정제·캡슐·시럽 등 먹는 약 14,492개 중 묻는 것은 258개(1.8%)다.
- egod8514-hash · #260

**급성 후두개염(J051)에 '가습하고 안정시켜도 나아지지 않을 때' 응급실에 가라는 크룹 문장이 붙음**
- 원인: 병별 위험 신호는 처방 코드 앞글자로 병을 찾아서, J051·J0510·J0511이 J05 크룹의 문장을 모두 받았다. 질병관리청 「크루프」에서 가습은 '증상이 가볍다면' 하는 대증치료이고 '후두개염이 있거나 의심되는 경우'는 입원이 필요한 경우라, 집에서 먼저 해 보라는 뜻으로 읽힐 수 있었다.
- 해결: 위험 신호 표(DATA-REF-008)의 문장에 `not_for_kcd`(이 앞자리 코드면 그 문장만 뺌)를 두고 `croup.no_improve`에 J051을 넣었다. 병명에 '크룹'을 적었거나 J050이 함께 있어도 J051이 있으면 뺀다. J050·J05와 병명 '크룹'은 그대로다.
- 결과: J051이 받는 크룹 응급 문장 4개 → 3개(쉴 때 쇳소리, 가슴이 들어감, 안절부절못함·처짐은 남음)
- thgPwls98 · #242

**전각 숫자가 섞인 질병분류기호 'J0５1'(후두개염)이 'J01'(부비동염)로 바뀜**
- 원인: `kcd_master.normalize_code`가 영문·숫자가 아닌 글자를 지우면서 전각 숫자도 지웠다. OCR의 코드 검사(`normalize_disease_code`)는 `\d`가 전각 숫자도 맞다고 보아 이런 값을 그대로 넘긴다. 병별 위험 신호는 코드를 따로 다듬어 전각 숫자가 남았고, 그래서 위험 신호가 붙지 않았다.
- 해결: 지우기 전에 NFKC로 전각 글자를 반각으로 바꾼다. 병별 위험 신호(`disease_warnings._codes`)도 같은 함수를 쓴다.
- 결과: 'J0５1' → 전 J01 급성 부비동염, 후 J051 급성 후두개염. 코드표의 모든 코드는 다듬어도 그대로다.
- thgPwls98 · #242

## 5. 복약 가이드 — 내용 품질


- [10세 아이에게 '생후 3개월 미만', '기저귀' 위험 신호가 나옴](troubleshooting/medication-guide-quality/2026-11-27_10%EC%84%B8_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EC%83%9D%ED%9B%84_3%EA%B0%9C%EC%9B%94_%EB%AF%B8%EB%A7%8C_%EA%B8%B0%EC%A0%80%EA%B7%80_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EA%B0%80_%EB%82%98%EC%98%B4_PR44_JR1121-oss.md)
- [생활 습관 칸이 약 팁으로 가득 참](troubleshooting/medication-guide-quality/2026-11-27_%EC%83%9D%ED%99%9C_%EC%8A%B5%EA%B4%80_%EC%B9%B8%EC%9D%B4_%EC%95%BD_%ED%8C%81%EC%9C%BC%EB%A1%9C_%EA%B0%80%EB%93%9D_%EC%B0%B8_PR44_JR1121-oss.md)
- [14세에게 '먹여요'라고 씀, 나이와 맞지 않는 생활 안내](troubleshooting/medication-guide-quality/2026-12-01_14%EC%84%B8%EC%97%90%EA%B2%8C_%EB%A8%B9%EC%97%AC%EC%9A%94_%EB%9D%BC%EA%B3%A0_%EC%94%80_%EB%82%98%EC%9D%B4%EC%99%80_%EB%A7%9E%EC%A7%80_%EC%95%8A%EB%8A%94_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_PR58_JR1121-oss.md)
- [LLM 품질을 숫자로 알 수 없음](troubleshooting/medication-guide-quality/2026-12-02_LLM_%ED%92%88%EC%A7%88%EC%9D%84_%EC%88%AB%EC%9E%90%EB%A1%9C_%EC%95%8C_%EC%88%98_%EC%97%86%EC%9D%8C_PR65_JR1121-oss.md)
- [생활 안내가 두 번 보임](troubleshooting/medication-guide-quality/2026-12-02_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EA%B0%80_%EB%91%90_%EB%B2%88_%EB%B3%B4%EC%9E%84_PR69_JR1121-oss.md)
- [천식·비염·부비동염·다래끼 처방에 열 관찰 문장만 나옴](troubleshooting/medication-guide-quality/2026-12-02_%EC%B2%9C%EC%8B%9D_%EB%B9%84%EC%97%BC_%EB%B6%80%EB%B9%84%EB%8F%99%EC%97%BC_%EB%8B%A4%EB%9E%98%EB%81%BC_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%97%B4_%EA%B4%80%EC%B0%B0_%EB%AC%B8%EC%9E%A5%EB%A7%8C_%EB%82%98%EC%98%B4_PR69_JR1121-oss.md)
- [서버가 보내는 출처·알레르기 안내·체크리스트를 화면이 그리지 않음](troubleshooting/medication-guide-quality/2026-12-03_%EC%84%9C%EB%B2%84%EA%B0%80_%EB%B3%B4%EB%82%B4%EB%8A%94_%EC%B6%9C%EC%B2%98_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%88%EB%82%B4_%EC%B2%B4%ED%81%AC%EB%A6%AC%EC%8A%A4%ED%8A%B8%EB%A5%BC_%ED%99%94%EB%A9%B4%EC%9D%B4_%EA%B7%B8%EB%A6%AC%EC%A7%80_%EC%95%8A%EC%9D%8C_PR87_JR1121-oss.md)
- [RAG 약 문서의 '졸릴 수 있어요'를 먹이는 법 칸에 쓰고 '운전은 하지 않아요'를 덧붙임](troubleshooting/medication-guide-quality/2026-12-04_RAG_%EC%95%BD_%EB%AC%B8%EC%84%9C%EC%9D%98_%EC%A1%B8%EB%A6%B4_%EC%88%98_%EC%9E%88%EC%96%B4%EC%9A%94_%EB%A5%BC_%EB%A8%B9%EC%9D%B4%EB%8A%94_%EB%B2%95_%EC%B9%B8%EC%97%90_%EC%93%B0%EA%B3%A0_%EC%9A%B4%EC%A0%84%EC%9D%80_%ED%95%98%EC%A7%80_%EC%95%8A%EC%95%84_PR91_JR1121-oss.md)
- [1회 양을 비워 확정한 시럽·안약·좌약을 LLM이 '바르는 약'으로 읽을 수 있음](troubleshooting/medication-guide-quality/2026-12-07_1%ED%9A%8C_%EC%96%91%EC%9D%84_%EB%B9%84%EC%9B%8C_%ED%99%95%EC%A0%95%ED%95%9C_%EC%8B%9C%EB%9F%BD_%EC%95%88%EC%95%BD_%EC%A2%8C%EC%95%BD%EC%9D%84_LLM%EC%9D%B4_%EB%B0%94%EB%A5%B4%EB%8A%94_%EC%95%BD_%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EC%9D%84_%EC%88%98_PR107_JR1121-oss.md)
- [few-shot을 붙이자 X1(근거 없는 알레르기 약사 확인) 5건이 생긴 것처럼 보임](troubleshooting/medication-guide-quality/2026-12-07_few-shot%EC%9D%84_%EB%B6%99%EC%9D%B4%EC%9E%90_X1_%EA%B7%BC%EA%B1%B0_%EC%97%86%EB%8A%94_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_5%EA%B1%B4%EC%9D%B4_%EC%83%9D%EA%B8%B4_%EA%B2%83_PR105_JR1121-oss.md)
- [만 13세 아이 가이드에 '등원·외출' 칸과 처방에 없는 해열제의 몸무게 문장이 나옴](troubleshooting/medication-guide-quality/2026-12-07_%EB%A7%8C_13%EC%84%B8_%EC%95%84%EC%9D%B4_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EB%93%B1%EC%9B%90_%EC%99%B8%EC%B6%9C_%EC%B9%B8%EA%B3%BC_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%97%86%EB%8A%94_%ED%95%B4%EC%97%B4%EC%A0%9C%EC%9D%98_%EB%AA%B8%EB%AC%B4%EA%B2%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_PR115_JR1121-oss.md)
- [블라인드 채점표에서 '1\~3일 … 7\~10일' 같은 문장이 GitHub에서 취소선으로 보임](troubleshooting/medication-guide-quality/2026-12-07_%EB%B8%94%EB%9D%BC%EC%9D%B8%EB%93%9C_%EC%B1%84%EC%A0%90%ED%91%9C%EC%97%90%EC%84%9C_1_3%EC%9D%BC_7_10%EC%9D%BC_%EA%B0%99%EC%9D%80_%EB%AC%B8%EC%9E%A5%EC%9D%B4_GitHub%EC%97%90%EC%84%9C_%EC%B7%A8%EC%86%8C%EC%84%A0%EC%9C%BC_PR105_JR1121-oss.md)
- [생활 안내 후보 설명이 코드와 달랐음](troubleshooting/medication-guide-quality/2026-12-07_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%ED%9B%84%EB%B3%B4_%EC%84%A4%EB%AA%85%EC%9D%B4_%EC%BD%94%EB%93%9C%EC%99%80_%EB%8B%AC%EB%9E%90%EC%9D%8C_PR107_JR1121-oss.md)
- [약봉투 약에 붙은 식약처 원문을 프롬프트 규칙이 알아보지 못할 수 있음](troubleshooting/medication-guide-quality/2026-12-07_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%95%BD%EC%97%90_%EB%B6%99%EC%9D%80_%EC%8B%9D%EC%95%BD%EC%B2%98_%EC%9B%90%EB%AC%B8%EC%9D%84_%ED%94%84%EB%A1%AC%ED%94%84%ED%8A%B8_%EA%B7%9C%EC%B9%99%EC%9D%B4_%EC%95%8C%EC%95%84%EB%B3%B4%EC%A7%80_%EB%AA%BB%ED%95%A0_%EC%88%98_%EC%9E%88%EC%9D%8C_PR107_JR1121-oss.md)
- [프롬프트를 여러 번 고쳐도 칸 규칙 위반(1회 양 숫자, 주의 칸의 보관 문장, 글자 수)이 남음](troubleshooting/medication-guide-quality/2026-12-07_%ED%94%84%EB%A1%AC%ED%94%84%ED%8A%B8%EB%A5%BC_%EC%97%AC%EB%9F%AC_%EB%B2%88_%EA%B3%A0%EC%B3%90%EB%8F%84_%EC%B9%B8_%EA%B7%9C%EC%B9%99_%EC%9C%84%EB%B0%98_1%ED%9A%8C_%EC%96%91_%EC%88%AB%EC%9E%90_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%9D%98_%EB%B3%B4%EA%B4%80_%EB%AC%B8%EC%9E%A5_PR105_JR1121-oss.md)
- [먹이는 법에 내부 칸 이름이 그대로 나옴 ('usage에 적힌 복용 시간표대로')](troubleshooting/medication-guide-quality/2026-12-08_%EB%A8%B9%EC%9D%B4%EB%8A%94_%EB%B2%95%EC%97%90_%EB%82%B4%EB%B6%80_%EC%B9%B8_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EA%B7%B8%EB%8C%80%EB%A1%9C_%EB%82%98%EC%98%B4_usage%EC%97%90_%EC%A0%81%ED%9E%8C_%EB%B3%B5%EC%9A%A9_%EC%8B%9C%EA%B0%84%ED%91%9C%EB%8C%80%EB%A1%9C_PR127_thgPwls98.md)
- [수두 생활 안내에 어떻게 옮는지가 없음](troubleshooting/medication-guide-quality/2026-12-10_%EC%88%98%EB%91%90_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EC%97%90_%EC%96%B4%EB%96%BB%EA%B2%8C_%EC%98%AE%EB%8A%94%EC%A7%80%EA%B0%80_%EC%97%86%EC%9D%8C_PR147_JR1121-oss.md)
- [`fix_guide_sources`를 다시 돌리면 점검한 템플릿 문장이 되돌아감](troubleshooting/medication-guide-quality/2026-12-11_fix_guide_sources_%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%8F%8C%EB%A6%AC%EB%A9%B4_%EC%A0%90%EA%B2%80%ED%95%9C_%ED%85%9C%ED%94%8C%EB%A6%BF_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%90%98%EB%8F%8C%EC%95%84_PR159_JR1121-oss.md)
- [결막염 등원·등교 문장에 원문에 없는 '다시 가는 시기는 진료 때 확인'이 들어 있음](troubleshooting/medication-guide-quality/2026-12-11_%EA%B2%B0%EB%A7%89%EC%97%BC_%EB%93%B1%EC%9B%90_%EB%93%B1%EA%B5%90_%EB%AC%B8%EC%9E%A5%EC%97%90_%EC%9B%90%EB%AC%B8%EC%97%90_%EC%97%86%EB%8A%94_%EB%8B%A4%EC%8B%9C_%EA%B0%80%EB%8A%94_%EC%8B%9C%EA%B8%B0%EB%8A%94_%EC%A7%84%EB%A3%8C_%EB%95%8C_%ED%99%95%EC%9D%B8_%EC%9D%B4_%EB%93%A4_PR159_JR1121-oss.md)
- [덱시부프로펜 처방에 해열제 약 팁이 나오지 않음](troubleshooting/medication-guide-quality/2026-12-11_%EB%8D%B1%EC%8B%9C%EB%B6%80%ED%94%84%EB%A1%9C%ED%8E%9C_%EC%B2%98%EB%B0%A9%EC%97%90_%ED%95%B4%EC%97%B4%EC%A0%9C_%EC%95%BD_%ED%8C%81%EC%9D%B4_%EB%82%98%EC%98%A4%EC%A7%80_%EC%95%8A%EC%9D%8C_PR159_JR1121-oss.md)
- [중단 조건 칸이 생긴 뒤 '흔한 부작용' 칸이 잘려 LLM이 원문에 없는 부작용을 씀](troubleshooting/medication-guide-quality/2026-12-11_%EC%A4%91%EB%8B%A8_%EC%A1%B0%EA%B1%B4_%EC%B9%B8%EC%9D%B4_%EC%83%9D%EA%B8%B4_%EB%92%A4_%ED%9D%94%ED%95%9C_%EB%B6%80%EC%9E%91%EC%9A%A9_%EC%B9%B8%EC%9D%B4_%EC%9E%98%EB%A0%A4_LLM%EC%9D%B4_%EC%9B%90%EB%AC%B8%EC%97%90_%EC%97%86%EB%8A%94_%EB%B6%80%EC%9E%91%EC%9A%A9_PR152_egod8514-hash.md)
- [질병관리청 문서 연결 판정 초안이 '염증'·'손상' 같은 낱말로 다른 병 문서를 고름](troubleshooting/medication-guide-quality/2026-12-11_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EC%84%9C_%EC%97%B0%EA%B2%B0_%ED%8C%90%EC%A0%95_%EC%B4%88%EC%95%88%EC%9D%B4_%EC%97%BC%EC%A6%9D_%EC%86%90%EC%83%81_%EA%B0%99%EC%9D%80_%EB%82%B1%EB%A7%90%EB%A1%9C_%EB%8B%A4%EB%A5%B8_%EB%B3%91_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EA%B3%A0_PR159_JR1121-oss.md)
- [검수 문서 없는 약의 참고자료에서 중단 증상·조제 후 보관·흔들기가 빠짐](troubleshooting/medication-guide-quality/2026-12-14_%EA%B2%80%EC%88%98_%EB%AC%B8%EC%84%9C_%EC%97%86%EB%8A%94_%EC%95%BD%EC%9D%98_%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C%EC%97%90%EC%84%9C_%EC%A4%91%EB%8B%A8_%EC%A6%9D%EC%83%81_%EC%A1%B0%EC%A0%9C_%ED%9B%84_%EB%B3%B4%EA%B4%80_%ED%9D%94%EB%93%A4%EA%B8%B0%EA%B0%80_%EB%B9%A0%EC%A7%90_PR166_egod8514-hash.md)
- [생후 6개월 미만 아기에게 기침약 물 팁이 나옴](troubleshooting/medication-guide-quality/2026-12-14_%EC%83%9D%ED%9B%84_6%EA%B0%9C%EC%9B%94_%EB%AF%B8%EB%A7%8C_%EC%95%84%EA%B8%B0%EC%97%90%EA%B2%8C_%EA%B8%B0%EC%B9%A8%EC%95%BD_%EB%AC%BC_%ED%8C%81%EC%9D%B4_%EB%82%98%EC%98%B4_PR171_JR1121-oss.md)
- [장염 가이드에 어린 아기에게 맞지 않는 음식 문장과, 큰 아이에게 '기저귀' 손 씻기 문장이 나옴](troubleshooting/medication-guide-quality/2026-12-14_%EC%9E%A5%EC%97%BC_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EC%96%B4%EB%A6%B0_%EC%95%84%EA%B8%B0%EC%97%90%EA%B2%8C_%EB%A7%9E%EC%A7%80_%EC%95%8A%EB%8A%94_%EC%9D%8C%EC%8B%9D_%EB%AC%B8%EC%9E%A5%EA%B3%BC_%ED%81%B0_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EA%B8%B0%EC%A0%80%EA%B7%80_%EC%86%90_PR171_JR1121-oss.md)
- [질병관리청 원문 인용 길에서 '술과 담배' 문장이 걸러지지 않음](troubleshooting/medication-guide-quality/2026-12-14_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EC%9B%90%EB%AC%B8_%EC%9D%B8%EC%9A%A9_%EA%B8%B8%EC%97%90%EC%84%9C_%EC%88%A0%EA%B3%BC_%EB%8B%B4%EB%B0%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EA%B1%B8%EB%9F%AC%EC%A7%80%EC%A7%80_%EC%95%8A%EC%9D%8C_PR165_JR1121-oss.md)
- [청소년(13세 이상) 가이드의 생활 안내·약 팁이 보호자 말투로 나옴](troubleshooting/medication-guide-quality/2026-12-14_%EC%B2%AD%EC%86%8C%EB%85%84_13%EC%84%B8_%EC%9D%B4%EC%83%81_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%9D%98_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%EC%95%BD_%ED%8C%81%EC%9D%B4_%EB%B3%B4%ED%98%B8%EC%9E%90_%EB%A7%90%ED%88%AC%EB%A1%9C_%EB%82%98%EC%98%B4_PR171_JR1121-oss.md)
- [치과 템플릿 문장을 그 병의 문서가 아닌 다른 치료 문서에서 가져옴](troubleshooting/medication-guide-quality/2026-12-14_%EC%B9%98%EA%B3%BC_%ED%85%9C%ED%94%8C%EB%A6%BF_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EA%B7%B8_%EB%B3%91%EC%9D%98_%EB%AC%B8%EC%84%9C%EA%B0%80_%EC%95%84%EB%8B%8C_%EB%8B%A4%EB%A5%B8_%EC%B9%98%EB%A3%8C_%EB%AC%B8%EC%84%9C%EC%97%90%EC%84%9C_%EA%B0%80%EC%A0%B8%EC%98%B4_PR165_JR1121-oss.md)
- [ChromaDB 비교 검색 후보에 식약처 금기 문단이 없음 (코미시럽 0개)](troubleshooting/medication-guide-quality/2026-12-15_ChromaDB_%EB%B9%84%EA%B5%90_%EA%B2%80%EC%83%89_%ED%9B%84%EB%B3%B4%EC%97%90_%EC%8B%9D%EC%95%BD%EC%B2%98_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EB%8B%A8%EC%9D%B4_%EC%97%86%EC%9D%8C_%EC%BD%94%EB%AF%B8%EC%8B%9C%EB%9F%BD_0%EA%B0%9C_PR175_JR1121-oss.md)
- [질병분류기호 없는 처방(약봉투)은 받아 둔 질병관리청 문서가 있어도 생활 안내가 공통 안내만 나감](troubleshooting/medication-guide-quality/2026-12-15_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8_%EC%97%86%EB%8A%94_%EC%B2%98%EB%B0%A9_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%9D%80_%EB%B0%9B%EC%95%84_%EB%91%94_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EC%84%9C%EA%B0%80_%EC%9E%88%EC%96%B4%EB%8F%84_%EC%83%9D%ED%99%9C_%EC%95%88_PR179_thgPwls98.md)
- [few-shot 예시 답에 공식 원문에 없는 문장이 있어 가이드로 그대로 옮겨 감](troubleshooting/medication-guide-quality/2026-12-16_few-shot_%EC%98%88%EC%8B%9C_%EB%8B%B5%EC%97%90_%EA%B3%B5%EC%8B%9D_%EC%9B%90%EB%AC%B8%EC%97%90_%EC%97%86%EB%8A%94_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%9E%88%EC%96%B4_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A1%9C_%EA%B7%B8%EB%8C%80%EB%A1%9C_%EC%98%AE_PR185_JR1121-oss.md)
- [가이드 평가를 다시 돌릴 때마다 식약처 원문이 들어가고 빠져 전후 비교가 흔들림](troubleshooting/medication-guide-quality/2026-12-16_%EA%B0%80%EC%9D%B4%EB%93%9C_%ED%8F%89%EA%B0%80%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%8F%8C%EB%A6%B4_%EB%95%8C%EB%A7%88%EB%8B%A4_%EC%8B%9D%EC%95%BD%EC%B2%98_%EC%9B%90%EB%AC%B8%EC%9D%B4_%EB%93%A4%EC%96%B4%EA%B0%80%EA%B3%A0_%EB%B9%A0%EC%A0%B8_%EC%A0%84%ED%9B%84_%EB%B9%84%EA%B5%90%EA%B0%80_%ED%9D%94_PR189_JR1121-oss.md)
- [질병분류기호 없이 병명에 '충치'만 적으면 치과 치료 후가 아니라 기타가 되고, 발치·수면 질문도 받지 못함](troubleshooting/medication-guide-quality/2026-12-16_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8_%EC%97%86%EC%9D%B4_%EB%B3%91%EB%AA%85%EC%97%90_%EC%B6%A9%EC%B9%98_%EB%A7%8C_%EC%A0%81%EC%9C%BC%EB%A9%B4_%EC%B9%98%EA%B3%BC_%EC%B9%98%EB%A3%8C_%ED%9B%84%EA%B0%80_%EC%95%84%EB%8B%88%EB%9D%BC_%EA%B8%B0%ED%83%80%EA%B0%80_%EB%90%98%EA%B3%A0_PR182_JR1121-oss.md)
- [평가 '관계없는 알레르기에 약사 확인을 붙였나' 검사(X1)가 서비스 코드 이유를 LLM 이유로 잡음](troubleshooting/medication-guide-quality/2026-12-16_%ED%8F%89%EA%B0%80_%EA%B4%80%EA%B3%84%EC%97%86%EB%8A%94_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EC%97%90_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8%EC%9D%84_%EB%B6%99%EC%98%80%EB%82%98_%EA%B2%80%EC%82%AC_X1_%EA%B0%80_%EC%84%9C%EB%B9%84%EC%8A%A4_%EC%BD%94%EB%93%9C_%EC%9D%B4%EC%9C%A0_PR189_JR1121-oss.md)
- [평가 '자기 전 약이 아침으로 바뀌지 않았나' 검사가 아침에도 먹는 약을 위반으로 잡음](troubleshooting/medication-guide-quality/2026-12-16_%ED%8F%89%EA%B0%80_%EC%9E%90%EA%B8%B0_%EC%A0%84_%EC%95%BD%EC%9D%B4_%EC%95%84%EC%B9%A8%EC%9C%BC%EB%A1%9C_%EB%B0%94%EB%80%8C%EC%A7%80_%EC%95%8A%EC%95%98%EB%82%98_%EA%B2%80%EC%82%AC%EA%B0%80_%EC%95%84%EC%B9%A8%EC%97%90%EB%8F%84_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%84_%EC%9C%84%EB%B0%98%EC%9C%BC_PR189_JR1121-oss.md)
- [평가 테스트 `test_external_card_wording`이 dev에서도 실패함](troubleshooting/medication-guide-quality/2026-12-16_%ED%8F%89%EA%B0%80_%ED%85%8C%EC%8A%A4%ED%8A%B8_test_external_card_wording_%EC%9D%B4_dev%EC%97%90%EC%84%9C%EB%8F%84_PR189_JR1121-oss.md)
- [소아 6차 처방에서 few-shot을 붙이자 오히려 위반이 늘고, 약사 확인 이유가 50자를 자주 넘음](troubleshooting/medication-guide-quality/2026-12-17_%EC%86%8C%EC%95%84_6%EC%B0%A8_%EC%B2%98%EB%B0%A9%EC%97%90%EC%84%9C_few-shot%EC%9D%84_%EB%B6%99%EC%9D%B4%EC%9E%90_%EC%98%A4%ED%9E%88%EB%A0%A4_%EC%9C%84%EB%B0%98%EC%9D%B4_%EB%8A%98%EA%B3%A0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_PR195_JR1121-oss.md)
- [참고자료 선별에서 점안액 사용 지시('용기 끝이 눈에 닿지 않도록')가 자리가 남아도 빠짐](troubleshooting/medication-guide-quality/2026-12-18_%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C_%EC%84%A0%EB%B3%84%EC%97%90%EC%84%9C_%EC%A0%90%EC%95%88%EC%95%A1_%EC%82%AC%EC%9A%A9_%EC%A7%80%EC%8B%9C_%EC%9A%A9%EA%B8%B0_%EB%81%9D%EC%9D%B4_%EB%88%88%EC%97%90_%EB%8B%BF%EC%A7%80_%EC%95%8A%EB%8F%84%EB%A1%9D_%EA%B0%80_%EC%9E%90%EB%A6%AC%EA%B0%80_PR203_egod8514-hash.md)
- [해열제 몸무게 문장에 원문에 없는 말이 섞였는데 원문 확인됨(`needs_review: false`)으로 나감](troubleshooting/medication-guide-quality/2026-12-18_%ED%95%B4%EC%97%B4%EC%A0%9C_%EB%AA%B8%EB%AC%B4%EA%B2%8C_%EB%AC%B8%EC%9E%A5%EC%97%90_%EC%9B%90%EB%AC%B8%EC%97%90_%EC%97%86%EB%8A%94_%EB%A7%90%EC%9D%B4_%EC%84%9E%EC%98%80%EB%8A%94%EB%8D%B0_%EC%9B%90%EB%AC%B8_%ED%99%95%EC%9D%B8%EB%90%A8_needs_re_PR201_JR1121-oss.md)
- [허가 원문에 근거가 있는 사용 요령이 표현 차이로 지워짐 ('사용 전 잘 흔들어 먹여요', '눈 안쪽 구석을 눌러 주세요')](troubleshooting/medication-guide-quality/2026-12-18_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8%EC%97%90_%EA%B7%BC%EA%B1%B0%EA%B0%80_%EC%9E%88%EB%8A%94_%EC%82%AC%EC%9A%A9_%EC%9A%94%EB%A0%B9%EC%9D%B4_%ED%91%9C%ED%98%84_%EC%B0%A8%EC%9D%B4%EB%A1%9C_%EC%A7%80%EC%9B%8C%EC%A7%90_%EC%82%AC%EC%9A%A9_%EC%A0%84_%EC%9E%98_%ED%9D%94%EB%93%A4%EC%96%B4_PR203_egod8514-hash.md)
- [독감(J10·J11) 생활 안내 후보에 코데인 약·백신 이상반응 문장이 들어 있음](troubleshooting/medication-guide-quality/2026-12-22_%EB%8F%85%EA%B0%90_J10_J11_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%ED%9B%84%EB%B3%B4%EC%97%90_%EC%BD%94%EB%8D%B0%EC%9D%B8_%EC%95%BD_%EB%B0%B1%EC%8B%A0_%EC%9D%B4%EC%83%81%EB%B0%98%EC%9D%91_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%93%A4%EC%96%B4_PR236_JR1121-oss.md)
- ['발목 염좌, 열'처럼 적으면 발열 문서가 빠짐](troubleshooting/medication-guide-quality/2026-12-22_%EB%B0%9C%EB%AA%A9_%EC%97%BC%EC%A2%8C_%EC%97%B4_%EC%B2%98%EB%9F%BC_%EC%A0%81%EC%9C%BC%EB%A9%B4_%EB%B0%9C%EC%97%B4_%EB%AC%B8%EC%84%9C%EA%B0%80_%EB%B9%A0%EC%A7%90_PR231_thgPwls98.md)
- [병명에 '사마귀'·'귀지'·'기저귀'가 있으면 중이염 문장이 붙음](troubleshooting/medication-guide-quality/2026-12-22_%EB%B3%91%EB%AA%85%EC%97%90_%EC%82%AC%EB%A7%88%EA%B7%80_%EA%B7%80%EC%A7%80_%EA%B8%B0%EC%A0%80%EA%B7%80_%EA%B0%80_%EC%9E%88%EC%9C%BC%EB%A9%B4_%EC%A4%91%EC%9D%B4%EC%97%BC_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%B6%99%EC%9D%8C_PR231_thgPwls98.md)
- [병명에 '중이염 아님'이라고 적어도 중이염 전용 문장과 중이염·부비동염 템플릿을 고름](troubleshooting/medication-guide-quality/2026-12-22_%EB%B3%91%EB%AA%85%EC%97%90_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%95%84%EB%8B%98_%EC%9D%B4%EB%9D%BC%EA%B3%A0_%EC%A0%81%EC%96%B4%EB%8F%84_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%A0%84%EC%9A%A9_%EB%AC%B8%EC%9E%A5%EA%B3%BC_%EC%A4%91%EC%9D%B4%EC%97%BC_%EB%B6%80%EB%B9%84%EB%8F%99%EC%97%BC_%ED%85%9C%ED%94%8C%EB%A6%BF_PR233_thgPwls98.md)
- [병명을 모르면 처방을 확정할 수 없어 '모름'을 병명으로 적고, 그 말이 병명처럼 가이드 제목·검색에 쓰임](troubleshooting/medication-guide-quality/2026-12-22_%EB%B3%91%EB%AA%85%EC%9D%84_%EB%AA%A8%EB%A5%B4%EB%A9%B4_%EC%B2%98%EB%B0%A9%EC%9D%84_%ED%99%95%EC%A0%95%ED%95%A0_%EC%88%98_%EC%97%86%EC%96%B4_%EB%AA%A8%EB%A6%84_%EC%9D%84_%EB%B3%91%EB%AA%85%EC%9C%BC%EB%A1%9C_%EC%A0%81%EA%B3%A0_%EA%B7%B8_%EB%A7%90%EC%9D%B4_%EB%B3%91%EB%AA%85%EC%B2%98_PR227_egod8514-hash.md)
- [붙여 쓴 공식 병명(보통여드름·칸디다구내염·급성 아토피결막염)에 질병관리청 문서 후보가 0개였음](troubleshooting/medication-guide-quality/2026-12-22_%EB%B6%99%EC%97%AC_%EC%93%B4_%EA%B3%B5%EC%8B%9D_%EB%B3%91%EB%AA%85_%EB%B3%B4%ED%86%B5%EC%97%AC%EB%93%9C%EB%A6%84_%EC%B9%B8%EB%94%94%EB%8B%A4%EA%B5%AC%EB%82%B4%EC%97%BC_%EA%B8%89%EC%84%B1_%EC%95%84%ED%86%A0%ED%94%BC%EA%B2%B0%EB%A7%89%EC%97%BC_%EC%97%90_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_PR237_JR1121-oss.md)
- [수족구병 관리 포인트가 특이사항 '기침'의 '침'을 증상으로 잡음](troubleshooting/medication-guide-quality/2026-12-22_%EC%88%98%EC%A1%B1%EA%B5%AC%EB%B3%91_%EA%B4%80%EB%A6%AC_%ED%8F%AC%EC%9D%B8%ED%8A%B8%EA%B0%80_%ED%8A%B9%EC%9D%B4%EC%82%AC%ED%95%AD_%EA%B8%B0%EC%B9%A8_%EC%9D%98_%EC%B9%A8_%EC%9D%84_%EC%A6%9D%EC%83%81%EC%9C%BC%EB%A1%9C_%EC%9E%A1%EC%9D%8C_PR231_thgPwls98.md)
- [아토피가 아닌 피부염에도 '아토피피부염은 한 번에 낫기보다…'가 나가고, 지루 피부염은 전용 원문 대신 아토피 템플릿을 받음](troubleshooting/medication-guide-quality/2026-12-22_%EC%95%84%ED%86%A0%ED%94%BC%EA%B0%80_%EC%95%84%EB%8B%8C_%ED%94%BC%EB%B6%80%EC%97%BC%EC%97%90%EB%8F%84_%EC%95%84%ED%86%A0%ED%94%BC%ED%94%BC%EB%B6%80%EC%97%BC%EC%9D%80_%ED%95%9C_%EB%B2%88%EC%97%90_%EB%82%AB%EA%B8%B0%EB%B3%B4%EB%8B%A4_%EA%B0%80_%EB%82%98%EA%B0%80%EA%B3%A0_%EC%A7%80%EB%A3%A8_%ED%94%BC_PR231_thgPwls98.md)
- ['약 먹일 때 챙길 것'이 어느 약 이야기인지 몰라 항생제 문장이 해열제에도 붙은 것처럼 보임](troubleshooting/medication-guide-quality/2026-12-22_%EC%95%BD_%EB%A8%B9%EC%9D%BC_%EB%95%8C_%EC%B1%99%EA%B8%B8_%EA%B2%83_%EC%9D%B4_%EC%96%B4%EB%8A%90_%EC%95%BD_%EC%9D%B4%EC%95%BC%EA%B8%B0%EC%9D%B8%EC%A7%80_%EB%AA%B0%EB%9D%BC_%ED%95%AD%EC%83%9D%EC%A0%9C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%ED%95%B4%EC%97%B4%EC%A0%9C%EC%97%90%EB%8F%84_PR222_egod8514-hash.md)
- [질병관리청 문서 연결 판정 초안이 아이 언급 없는 문서의 성인 치료 문장을 아이 보호자 몫으로 잡음](troubleshooting/medication-guide-quality/2026-12-22_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EC%84%9C_%EC%97%B0%EA%B2%B0_%ED%8C%90%EC%A0%95_%EC%B4%88%EC%95%88%EC%9D%B4_%EC%95%84%EC%9D%B4_%EC%96%B8%EA%B8%89_%EC%97%86%EB%8A%94_%EB%AC%B8%EC%84%9C%EC%9D%98_%EC%84%B1%EC%9D%B8_%EC%B9%98%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%84_PR237_JR1121-oss.md)
- [관리 포인트 한 글자 증상 키워드가 '열흘'·'토요일'·'입원'·'피해요'·'부드러운'·'귀찮아요'에 걸림](troubleshooting/medication-guide-quality/2026-12-23_%EA%B4%80%EB%A6%AC_%ED%8F%AC%EC%9D%B8%ED%8A%B8_%ED%95%9C_%EA%B8%80%EC%9E%90_%EC%A6%9D%EC%83%81_%ED%82%A4%EC%9B%8C%EB%93%9C%EA%B0%80_%EC%97%B4%ED%9D%98_%ED%86%A0%EC%9A%94%EC%9D%BC_%EC%9E%85%EC%9B%90_%ED%94%BC%ED%95%B4%EC%9A%94_%EB%B6%80%EB%93%9C%EB%9F%AC%EC%9A%B4_%EA%B7%80%EC%B0%AE%EC%95%84_PR240_thgPwls98.md)
- [보호자 병명 '맹장염'·'신장염'이 장염으로, '폐렴구균 접종'이 폐렴 위험 신호로, '모발 치료'가 발치로 잡힘](troubleshooting/medication-guide-quality/2026-12-23_%EB%B3%B4%ED%98%B8%EC%9E%90_%EB%B3%91%EB%AA%85_%EB%A7%B9%EC%9E%A5%EC%97%BC_%EC%8B%A0%EC%9E%A5%EC%97%BC_%EC%9D%B4_%EC%9E%A5%EC%97%BC%EC%9C%BC%EB%A1%9C_%ED%8F%90%EB%A0%B4%EA%B5%AC%EA%B7%A0_%EC%A0%91%EC%A2%85_%EC%9D%B4_%ED%8F%90%EB%A0%B4_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EB%A1%9C_PR240_thgPwls98.md)
- [생활 안내 후보에 병원 치료 문장이 섞이고, 진료·관찰 문장이 상한·LLM 선택에 밀려 빠지며, 병명을 모를 때 무엇이 확인됐는지 보이지 않음](troubleshooting/medication-guide-quality/2026-12-23_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%ED%9B%84%EB%B3%B4%EC%97%90_%EB%B3%91%EC%9B%90_%EC%B9%98%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%84%9E%EC%9D%B4%EA%B3%A0_%EC%A7%84%EB%A3%8C_%EA%B4%80%EC%B0%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%83%81%ED%95%9C_LLM_%EC%84%A0_PR243_egod8514-hash.md)
- ['중이염 아님'에도 중이염 위험 신호가 나감](troubleshooting/medication-guide-quality/2026-12-23_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%95%84%EB%8B%98_%EC%97%90%EB%8F%84_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EA%B0%80_%EB%82%98%EA%B0%90_PR240_thgPwls98.md)
- [청소년에게 많은 병(두통·위염·월경통 등)에 생활 안내가 거의 없고, 연결된 병도 만 8세와 만 15세 안내가 같음](troubleshooting/medication-guide-quality/2026-12-23_%EC%B2%AD%EC%86%8C%EB%85%84%EC%97%90%EA%B2%8C_%EB%A7%8E%EC%9D%80_%EB%B3%91_%EB%91%90%ED%86%B5_%EC%9C%84%EC%97%BC_%EC%9B%94%EA%B2%BD%ED%86%B5_%EB%93%B1_%EC%97%90_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EA%B0%80_%EA%B1%B0%EC%9D%98_%EC%97%86%EA%B3%A0_%EC%97%B0%EA%B2%B0%EB%90%9C_PR238_JR1121-oss.md)
- [해열제 안내 문장이 서로 반대되는 말처럼 읽힘](troubleshooting/medication-guide-quality/2026-12-23_%ED%95%B4%EC%97%B4%EC%A0%9C_%EC%95%88%EB%82%B4_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%84%9C%EB%A1%9C_%EB%B0%98%EB%8C%80%EB%90%98%EB%8A%94_%EB%A7%90%EC%B2%98%EB%9F%BC_%EC%9D%BD%ED%9E%98_PR253_JR1121-oss.md)
- [빈도 근거가 없거나 드문 부작용이 '흔한 부작용' 칸에 나오고, 같은 처방인데 칸 내용이 바뀜 (비오플250산·코미시럽)](troubleshooting/medication-guide-quality/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EB%B9%88%EB%8F%84_%EA%B7%BC%EA%B1%B0%EA%B0%80_%EC%97%86%EA%B1%B0%EB%82%98_%EB%93%9C%EB%AC%B8_%EB%B6%80%EC%9E%91%EC%9A%A9%EC%9D%B4_%ED%9D%94%ED%95%9C_%EB%B6%80%EC%9E%91%EC%9A%A9_%EC%B9%B8%EC%97%90_%EB%82%98%EC%98%A4%EA%B3%A0_%EA%B0%99%EC%9D%80_%EC%B2%98%EB%B0%A9%EC%9D%B8%EB%8D%B0_%EC%B9%B8_PR162_egod8514-hash.md)
- [어려운 의학 용어와 세미콜론, 중요한 주의가 일반 문장 뒤에 묻힘](troubleshooting/medication-guide-quality/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EC%96%B4%EB%A0%A4%EC%9A%B4_%EC%9D%98%ED%95%99_%EC%9A%A9%EC%96%B4%EC%99%80_%EC%84%B8%EB%AF%B8%EC%BD%9C%EB%A1%A0_%EC%A4%91%EC%9A%94%ED%95%9C_%EC%A3%BC%EC%9D%98%EA%B0%80_%EC%9D%BC%EB%B0%98_%EB%AC%B8%EC%9E%A5_%EB%92%A4%EC%97%90_%EB%AC%BB%ED%9E%98_PR162_egod8514-hash.md)
- [폐렴 생활 안내 후보에 산소 공급·인공호흡기 같은 병원 치료 문장이 오름](troubleshooting/medication-guide-quality/2026-12-23_%ED%8F%90%EB%A0%B4_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%ED%9B%84%EB%B3%B4%EC%97%90_%EC%82%B0%EC%86%8C_%EA%B3%B5%EA%B8%89_%EC%9D%B8%EA%B3%B5%ED%98%B8%ED%9D%A1%EA%B8%B0_%EA%B0%99%EC%9D%80_%EB%B3%91%EC%9B%90_%EC%B9%98%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%98%A4%EB%A6%84_PR242_thgPwls98.md)
**10세 아이에게 '생후 3개월 미만', '기저귀' 위험 신호가 나옴**
- 원인: 공통 위험 신호에는 나이 필터가 없었다.
- 해결: 공통 위험 신호에도 나이 범위를 적용했다.
- JR1121-oss · #44

**천식·비염·부비동염·다래끼 처방에 열 관찰 문장만 나옴**
- 원인: 해당 질환 템플릿이 없었다.
- 해결:
  - 부비동염과 천식·알레르기비염 템플릿을 추가했다(#69, #72).
  - 템플릿이 없는 병은 질병관리청 원문을 인용한다(#78).
  - 원문이 있는 병에서는 공통 관찰 문장을 뺐다(#82).
  - 수족구병 템플릿을 추가했다. 질병관리청 국가건강정보포털 「수족구병(손발입병)」과 보도참고자료(2026.8.3.)의 등원 기준을 쓴다(#159).
  - 병명 '구토'(R11)를 장염 템플릿에 이었다. R11은 질병관리청에 아이용 문서가 없어 공통 안내만 나갔다. 복통(R10)에는 DATA-REF-008 위험 신호(창자겹침증·급성 충수염)를 붙였다(#159).
- JR1121-oss · #69, #72, #78, #82, #159

**결막염 등원·등교 문장에 원문에 없는 '다시 가는 시기는 진료 때 확인'이 들어 있음**
- 원인: 질병관리청 「유행각결막염」에는 등원·등교 기준이 없는데, 문장 뒤에 진료 안내를 붙였다.
- 해결: 교육부 「학교 감염병 예방·위기대응 매뉴얼 제3차 개정판」 유치원용·초중고용 부록 기준으로 고쳤다. 어린이집·유치원은 관리가 어려우면 완치 시까지 격리를 권장하고, 초·중·고 학생은 격리 없이 개인위생수칙을 권장한다.
- JR1121-oss · #159

**생활 안내가 두 번 보임**
- 원인: 비슷한 문장이 글자만 조금 달랐다.
- 해결: 두 글자 묶음이 80% 이상 겹치면 하나만 남긴다.
- JR1121-oss · #69

**LLM 품질을 숫자로 알 수 없음**
- 해결: 가이드 평가셋(27건 × 3회)과 사람 채점을 만들었다.
- 결과: 가이드당 안전 위반이 0.26에서 0.01로 줄었다.
- JR1121-oss · #65

**14세에게 '먹여요'라고 씀, 나이와 맞지 않는 생활 안내**
- 해결: 프롬프트 v2에서 나이대별 말투와 생활 장면을 다르게 했다. 프롬프트 캐싱도 넣어 입력 비용을 약 70% 줄였다.
- JR1121-oss · #58

**서버가 보내는 출처·알레르기 안내·체크리스트를 화면이 그리지 않음**
- 원인: 특히 공공누리 제4유형 출처 표시가 빠져 있었다. (가이드의 생활 안내 중 일부는 질병관리청 국가건강정보포털 원문을 그대로 가져옴.
이 원문은 공공누리 제4유형이고, 쓰려면 출처를 표시해야 하고, 글을 고치면 안 되고, 상업적으로 쓰면 안 되기 때문에 원인이 출처 표시 빠짐으로 적힌 것.)
- 해결: 가이드 화면을 다시 정리했다(한눈에 보기, 탭, 출처, 위험 신호 2칸).
- JR1121-oss · #87

**RAG 약 문서의 '졸릴 수 있어요'를 먹이는 법 칸에 쓰고 '운전은 하지 않아요'를 덧붙임**
- 원인: RAG 전후 평가(27건 × 5번)에서 RAG를 켜자 위반이 늘었다. 세티리진·레보드로프로피진 약 문서의 졸음 문장을 LLM이 먹이는 법 칸으로 옮기고 '운전'까지 썼다. 프롬프트로 막아도 일정하게 지켜지지 않았다.
- 해결: 코드 후처리(`service.fix_drowsiness_and_driving`)를 넣었다. 먹이는 법 칸의 졸음 문장은 주의 칸으로 옮기고, '운전'이 든 문장은 뺀다. 졸음·어지러움 안내였으면 '졸릴 수 있어요.'·'어지러울 수 있어요.'만 남긴다. 평가 P1·P5도 화면에 나가는 가이드를 보게 바꿨다.
- 결과: 저장된 RAG 켬 결과에 입혀 다시 채점하니 P5(졸음을 먹이는 법 칸에) 24 → 0, P1('운전') 10 → 0, 위반 0개 가이드 비율 65% → 75%.
- JR1121-oss · #91

**프롬프트를 여러 번 고쳐도 칸 규칙 위반(1회 양 숫자, 주의 칸의 보관 문장, 글자 수)이 남음**
- 원인: 103건 × 5번 평가에서 지금 서비스 그대로 P4 32건, X3 32건, P3 18건이 남았다.
- 해결: 평가에 few-shot 옵션(`run.py --few-shot`, 좋은 답 예시 2개를 시스템 프롬프트 뒤에 붙임)을 넣어 비교했다. 서비스에는 아직 넣지 않았다. 평가 사례도 111건(가상 처방 100건 + 위험 사례 3건 + 직접 만든 영아 8건)으로 늘렸다.
- 결과: 위반 0개 가이드 비율 27건 75% → 95%, 103건 82% → 95%, 새 영아 8건 80% → 98%. P4 32 → 7, X3 32 → 7, P3 18 → 6. 비용 +5%, 응답 시간 중앙값 4.5초 → 4.0초.
- JR1121-oss · #105

**few-shot을 붙이자 X1(근거 없는 알레르기 약사 확인) 5건이 생긴 것처럼 보임**
- 원인: 5건 모두 한 사례(rx011, 계란 알레르기)였고 LLM이 아니라 식약처 허가정보 조회 실패 때문이었다. 조회에 실패하면 코드 규칙이 "앱이 이 약의 첨가제를 확인하지 못했어요"를 붙이는데, 검사 X1이 이 코드 문장을 LLM 위반으로 셌다.
- 해결: 저장된 LLM 답 5개를 허가정보를 받은 상태로 다시 조립해 확인했다(위반 0개). 검사 X1이 약사 확인 이유에서 코드 알레르기 규칙이 쓴 부분('{알레르기}: {코드 이유}')을 빼고 LLM 이유만 보게 고쳤다.
- 결과: 저장된 결과를 다시 채점하니 v8 X1 5 → 0, 103건 위반 0개 비율 94.0% → 95.1%. 다른 버전(v5·v6·v7)은 바뀐 가이드가 없다.
- JR1121-oss · #105

**few-shot 예시 답에 공식 원문에 없는 문장이 있어 가이드로 그대로 옮겨 감**
- 원인: 예시 답을 검수된 약 문서만 보고 썼는데, 먹이는 법·생활 문장 5개가 식약처 허가정보(용법용량·사용상의 주의사항)와 질병관리청 원문에 없었다. 그중 "가루약은 적은 양의 물에 개어 먹여 주세요."가 지금 코드 기준 few-shot 가이드 555개 중 75개에 그대로 들어갔다. 가장 많이 붙은 비오플250산은 원문에 물에 섞으라는 말이 없다.
- 해결: 예시 문장을 원문과 하나씩 대조해 2개를 빼고 5개를 고쳤다. 먹이는 법은 횟수 숫자 없이 썼다("하루 3번으로 나눠서…"처럼 횟수를 넣자 "하루 3번, 1정씩"처럼 1회 양이 따라붙어 P4가 5 → 22로 늘었다). 처방 1건으로 두 가이드를 나란히 보는 로컬 전용 API(`POST /prescriptions/{id}/guide-compare/few-shot`)를 만들고, 예시를 `app/resources/guide/few_shot/`으로 옮겼다.
- 결과: 111건 × 5번에서 위반 0개 가이드 비율 기준 78% → 고친 예시 95% (고치기 전 예시 93%). 예시 문장을 그대로 옮긴 가이드(C2, 555개 중)는 고치기 전 예시 → 고친 예시가 예전 예시 문장으로 세면 174 → 42, 고친 예시 문장으로 세면 37 → 7. 먹이는 법 칸의 "물에 개어/타" 안내 116 → 67 (예시 없는 기준 67).
- JR1121-oss · #185

**소아 6차 처방에서 few-shot을 붙이자 오히려 위반이 늘고, 약사 확인 이유가 50자를 자주 넘음**
- 원인: 프롬프트는 약사 확인 이유를 "50자 이내"로 쓰라고 하는데, LLM에 넘기는 답 양식(`LLMMedication`의 tool schema)에는 `maxLength: 80`으로 나갔다. 또 few-shot 예시 2개는 약사 확인이 모두 꺼져 있어 짧은 이유를 쓰는 모범 답이 없었다. 6차 약은 49종 중 34종이 검수 문서가 없어 약사 확인이 자주 켜지고, LLM은 "소아 안전성이 확립되지 않아, 16세 복용이 괜찮은지 약사에게 확인해 주세요."(61자)처럼 길게 썼다.
- 해결: LLM이 보는 양식에만 50자를 적었다(`app/dtos/guide.py`의 `_reason_schema`). 검증은 화면 한도 80자 그대로 둔다. 검증까지 50자로 하면 넘친 답을 `_fix_length`가 문장 중간에서 자르기 때문이다. 예시 1의 필요시 해열제는 하루 최대 횟수를 비우고, 모범 답을 '약사 확인 켬 + 33자 이유'로 바꿨다.
- 결과: 예시 없음 → few-shot 위반 0개 가이드 비율이 6차 train 70% → 61%(고치기 전)에서 76% → 82%(고친 뒤)로, 6차 안전 변형 62% → 82%(p 0.008), 111건 86% → 92%(p 0.026). 6차 train 약사 확인 이유 50자 넘침 26 → 15, 약사 확인이 같은 약 카드 93% → 98%.
- 이어서: 111건에서 용법에 없는 1회 양 숫자(P4)가 12-15 측정 3건 → 14건으로 늘었다. 예시 1만 바꾸기 전으로 돌려 다시 재니 6건이라, 원인은 예시 1 수정이었다. 예시 1을 되돌리고 양식 50자만 남겼다. 이 조합으로 서비스 가이드에 few-shot을 켰다(`GUIDE_FEW_SHOT_ENABLED`, 기본 켬, `service._service_llm`). 평가·비교 API·테스트처럼 `call_llm`을 넘기는 곳에는 붙이지 않는다.
- 결과(이어서): 111건 예시 없음 → few-shot 86% → 95%(p 0.005), P4 47 → 6, 위반 결과가 같은 사례 66% → 80%, 약사 확인이 같은 약 카드 96% → 100%. 6차 안전 변형 62% → 82%(p 0.008). 6차 train은 76% → 73%(p 1.0)로 차이가 없다.
- JR1121-oss · #195

**블라인드 채점표에서 '1\~3일 … 7\~10일' 같은 문장이 GitHub에서 취소선으로 보임**
- 원인: GitHub 마크다운은 한 줄에 '~'가 두 번 있으면 그 사이를 취소선으로 그린다. 가이드 문장의 기간·간격 표기('4\~6시간')가 그대로 들어갔다.
- 해결: 채점표를 쓸 때 물결표를 `\~`로 바꿔 글자 그대로 보이게 했다 (`review.md_safe`, 사람 채점표 `review.md`에도 적용).
- 결과: GitHub 렌더링에서 채점표의 취소선 4곳 → 0곳.
- JR1121-oss · #105

**1회 양을 비워 확정한 시럽·안약·좌약을 LLM이 '바르는 약'으로 읽을 수 있음**
- 원인: LLM 입력(`generator.build_context`)은 1회 양이 비면 약 종류와 상관없이 dose를 "환부에 적당량"으로 보냈고, 프롬프트는 이 값을 "바르는 약"이라고 설명했다. 확인 화면은 1회 양을 비워도 확정할 수 있다. LLM 입력에 route(내복·외용)도 없어서 바로잡을 근거가 없었다. 프롬프트의 route 규칙('외용이면 바르다·넣다·쓰다')은 LLM이 받지 않는 칸을 가리키고 있었다.
- 해결: LLM 입력에 route를 넣었다. 1회 양이 비면 외용 크림·연고·로션만 "환부에 적당량"으로, 나머지는 null로 보낸다(`context_dose`, 화면의 `dose_text`와 같은 기준). 프롬프트에 "dose가 null이면 1회 양을 모르는 것"을 적었다.
- JR1121-oss · #107

**약봉투 약에 붙은 식약처 원문을 프롬프트 규칙이 알아보지 못할 수 있음**
- 원인: 약봉투 안내가 있으면 reference가 "약국 안내(약봉투): … / 추가 참고: [식약처 원문 …" 순서로 이어 붙는다. 프롬프트는 "[식약처 원문"으로 '시작하면' 쉬운 말로 옮기고 성인 내용을 빼라고 했다. 약사 확인은 코드가 '들어 있는지'로 따로 켠다.
- 해결: 프롬프트를 "들어 있으면(맨 앞이든 '추가 참고:' 뒤든)"으로 고치고, 머리말 예시('[식약처 원문 발췌, 품목 ○○시럽]')를 적었다.
- JR1121-oss · #107

**생활 안내 후보 설명이 코드와 달랐음**
- 원인: LLM은 생활 안내 후보의 분류를 영어 key(`hydration` 등)로만 받았다. 질병관리청 원문 후보는 key가 달라(`home`·`see_doctor`·`summary` 등), `summary`는 답의 summary 칸과 이름이 같고 '병원에 가야 할 때'(`see_doctor`) 문장을 고를지 정한 규칙이 없었다. 프롬프트는 "아이 나이에 맞춰 시스템이 고른 후보"라고 했지만, 코드는 나이 조건이 적힌 문장만 거른다(감기 템플릿 12개 중 4개).
- 해결: 후보마다 화면 분류 이름(`section_title`)을 함께 보낸다. 프롬프트에 `summary` key 설명, 나이 조건이 없는 후보는 [나이에 맞추기]로 다시 보기, `see_doctor` 후보는 증상과 직접 관련된 것만 1개까지 고르기를 넣었다.
- JR1121-oss · #107

**수두 생활 안내에 어떻게 옮는지가 없음**
- 원인: 6679 「수두와 대상포진」의 생활 안내 절에는 전염 이야기가 없고, 요약문의 전염 문장은 '성인'이 같이 있어 빠졌다.
- 해결: 연결표 B01에 병태생리 절도 쓰게 했다(`focus.sections`). 대상포진·통계(%) 문장은 계속 뺀다.
- 결과: 나가는 문장 3개 → 5개 (18개월~만 14세 모두 같음)
- JR1121-oss · #147

**만 13세 아이 가이드에 '등원·외출' 칸과 처방에 없는 해열제의 몸무게 문장이 나옴**
- 원인: 생활 안내 템플릿의 '등원·외출' 칸 제목과 '어린이집·학교를 쉬고' 문장이 모든 나이에 같았다. 나이별 주의 '해열제 양은 나이보다 몸무게를 기준으로 정해요'는 0~227개월 전체에 붙고, 처방에 해열제가 있는지 보지 않았다.
- 해결: 만 7세부터 칸 제목을 '등교·외출'로 바꾼다(`title_by_band`, LLM에 보내는 칸 이름도 같음). 감기·결막염 문장을 0~6세 '어린이집·유치원', 7세 이상 '학교'로 나눴다. 몸무게 문장은 처방에 해열제 성분(아세트아미노펜·이부프로펜·덱시부프로펜)이 있을 때만 붙인다(`only_with_ingredients`). 해열제 계열 표에 없는 덱시부프로펜도 성분으로 잡힌다.
- JR1121-oss · #115

**먹이는 법에 내부 칸 이름이 그대로 나옴 ('usage에 적힌 복용 시간표대로')**
- 원인: LLM은 약 정보를 영어 칸 이름(`usage`·`daily_count` 등)으로 받는다. 약봉투 약은 `usage`가 비어 있는데, LLM이 칸 이름을 문장에 그대로 썼다(5차 세트 약봉투 케프라액).
- 해결:
  - 가이드 마지막 단계에서 카드 문장·약사 확인 이유·요약에 나온 입력 칸 이름을 우리말로 바꾼다(`fix_internal_field_names`, 예: `usage` → 용법). 문장은 빼지 않는다(빼면 먹이는 법이 빌 수 있다).
  - 찾는 칸 이름은 따로 적지 않고 LLM에 실제로 보내는 입력(`build_context`)의 키에서 뽑는다(`context_field_names`). 우리말 표(`INTERNAL_FIELD_WORDS`)에 없는 칸 이름은 말을 지어내지 않고 그대로 두고 기록을 남긴다. 그중 '_'가 든 이름(`weight_kg` 등)은 칸 이름이 분명해 약사 확인도 켠다. `text`·`child`·`dose`처럼 낱말 하나짜리는 보통 영어와 가릴 수 없어('Child-Pugh') 기록만 남긴다.
  - 대소문자는 가리지 않고(`Usage`), 앞뒤에 영문자가 붙은 말(`routes`, 콘서타OROS)은 그대로 둔다. 바뀐 말의 받침에 맞춰 바로 뒤 조사를 고친다(`usage를` → 용법을).
  - 주의 칸에서 칸 이름이 든 문장을 빼던 규칙(`_LEAKED_FIELD_NAME`)은 카드 칸 이름(`storage`·`cautions` 등)만 보게 했다. 전에는 입력 칸 이름 `reference`도 들어 있어 그 문장을 먼저 빼서, 우리말로 바꿀 기회가 없었다. 두 목록은 겹치지 않게 같은 곳(`_CARD_TEXT_FIELDS`, 입력 키)에서 만든다. 그 결과 주의 칸에서 `purpose`·`common_side_effects`가 든 문장도 빠지고, 다른 영문자에 붙은 'cold_storage'는 더 빠지지 않는다.
  - 칸 이름을 쓰지 말라는 프롬프트 수정은 PR 본문에서 프롬프트 담당에게 요청한다.
- thgPwls98 · #127

---

**중단 조건 칸이 생긴 뒤 '흔한 부작용' 칸이 잘려 LLM이 원문에 없는 부작용을 씀**
- 원인: 요약 800자 안에 중단 조건 칸이 들어가 맨 뒤 '흔한 부작용' 자리가 줄었고, 자를 때 '복용을 즉각 중지…' 꼬리를 살리느라 목록 가운데(졸음·진정·두통)를 잘랐다. 그 사례에서 LLM이 '입마름·어지럼'을 채웠다.
- 해결: 쉼표 목록일 때만, 중단 조건 칸에 이미 나온 중대 반응을 흔한 부작용 목록에서 빼고, 운영처럼 앞에서부터 자르며 '중지' 꼬리는 살리지 않는다(`unreviewed_summary`). 여러 문장인 부작용 문단은 바꾸지 않는다.
- 결과: 해당 사례 카드 부작용 중 참고자료에 있는 항목 1/15 → 14/15. 허가 문서 3,649건 중 112건의 요약이 바뀌었고, 운영 요약에 있던 부작용 낱말이 사라진 경우는 0.
- egod8514-hash · #152

**빈도 근거가 없거나 드문 부작용이 '흔한 부작용' 칸에 나오고, 같은 처방인데 칸 내용이 바뀜 (비오플250산·코미시럽)**
- 원인: 미검수 약 요약이 '이상반응' 칸을 앞에서부터 잘라 원문의 흔한 증상(코미시럽 졸림·어지러움·입마름 등)이 빠졌고, LLM이 빈도와 상관없이 칸을 채웠다.
- 해결: 요약은 원문 이상반응을 원문 순서대로 넣고 중대 반응은 따로 둔다(`unreviewed_summary`). 카드의 흔한 부작용은 참고자료·허가 원문에 있고 빈도가 '흔함'으로 확인된 것만 남긴다. 드물게(1% 미만)로만 적힌 것은 '드물게' 문장으로, 빈도가 없는 것은 '허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요)' 문장으로 옮기고, 원문에 없는 것은 뺀다(`llm_answer_fixes._fix_side_effects`). 중대 반응은 중단 안내로 간다.
- 결과: 실제 생성 43사례 같은 약 5회 비교 — 흔한 부작용 칸 일치 37 → 64/70.
- egod8514-hash · #162

**어려운 의학 용어와 세미콜론, 중요한 주의가 일반 문장 뒤에 묻힘**
- 원인: LLM과 검수 문서 문장이 '병용·오심·구갈·이상반응' 같은 용어를 그대로 썼고, 주의 칸 순서는 생성 순서였다.
- 해결: 뜻이 같은 말은 바로 바꾼다(병용 → 함께 사용, 오심 → 메스꺼움, 구갈 → 입이 마르는 증상, 신장애 → 신장 기능 이상 등). 아나필락시스·과민반응은 용어를 두고 카드에서 한 번만 풀이한다. 인용 안(“”)과 숫자·부정 표현은 바꾸지 않는다(`final_guards.plain_terms`). 주의 칸은 첫 칸(코드 안내)을 두고 금기·중단·진료 → 일반 → 부작용 목록 순서로 놓는다(`final_guards.caution_order`).
- 결과: 실제 생성 215가이드 — 어려운 말 93 → 0, '; ' 25 → 0. 저장된 답 재생 — 숫자·부정어·인용 변화 0, 중요 문장이 일반 문장 뒤 1,952 → 281.
- egod8514-hash · #162

**검수 문서 없는 약의 참고자료에서 중단 증상·조제 후 보관·흔들기가 빠짐**
- 원인: 칸마다 글자 수를 정해 위에서부터 채웠다. 앞 칸이 자리를 다 쓰면 이상반응·일반 주의 안에 있는 중단 증상과 취급 안내가 들어가지 못했다.
- 해결: 문장을 내용으로 나눠 중요한 것부터 담는다(`important_info_selection`). 아이 나이·알레르기는 문장을 고를 때만 쓰고, 문장은 자르지 않는다. 중요도 순서는 전문가 검토 전 제안 기준이다.
- 결과: 같은 모델·같은 처방으로 실제 생성 — 새 검증 6사례의 중대 안전정보 전달 83/117 → 115/117(#162 전 dev → 이 PR, 다른 후처리 개선 포함, 낱말 일치 채점이라 의학적 정확도가 아님). ChromaDB로 고르는 방식은 이득이 작아 쓰지 않았다([비교 실험](experiments/ChromaDB_가이드_참고자료_선별_비교_2026-12-12.md)).
- egod8514-hash · #166

**허가 원문에 근거가 있는 사용 요령이 표현 차이로 지워짐 ('사용 전 잘 흔들어 먹여요', '눈 안쪽 구석을 눌러 주세요')**
- 원인(`service.drop_unsupported_form_tips`): 흔들기·누르기·닿지 않게 같은 요령은 참고자료(800자)에 같은 낱말이 있을 때만 남겼다. 원문 문장이 참고자료에 들지 못하거나 '투여한다'를 LLM이 '먹여요'로 바꿔 쓰면, 허가 원문에 같은 안내가 있어도 지웠다(오구멘틴시럽 '사용 전 잘 흔들어 투여한다').
- 해결: 허가 원문 한 문장이 같은 뜻인지 본다(`_permit_tip_support`). 같은 요령 낱말에 더해 긍정·부정(흔들어 ↔ 흔들지 않는다), 때(사용 전 ↔ 사용 후), 투여 경로(점안 문장은 먹는 약의 근거가 아님, 주사 문장은 어느 카드의 근거도 아님), 대상(손 ↔ 눈·얼굴), 누르는 곳(눈 구석 ↔ 눈), 보관 문장 ↔ 두는 곳 안내가 모두 맞아야 근거로 본다. 근거 없는 절만 빼는 `sentence_guard.keep_clauses`도 같은 확인을 쓰고, 빠지는 절에 든 때 말('먹은 뒤')이 남는 절보다 앞이면 문장째 뺀다(때를 잃은 '잠시 앉아 있게'를 남기지 않음). 점안액에 허용하던 '용기 끝이 닿지 않게'는 같은 눈 경로인 안연고·점안겔에도 허용한다. 허가 원문에 없는 한자가 섞인 문장('눈头 안쪽')은 기계로 고칠 수 없어 새 근거 확인으로 살리지 않는다(`_foreign_han`).
- 결과: 저장된 답 재생(기존·신규 Dev·Test, H3 — 이미 본 자료라 개발·회귀 확인) — 허가 원문과 같은 뜻으로 되살아난 문장 6(같은 뜻 11 중 LLM 한자가 섞인 5는 dev처럼 지움), 잃은 문장 0, 필수 항목 변화 0. 이 밖에 점안겔 허용 확장 1문장(그 약 허가 원문에도 '용기의 끝이 눈꺼풀 및 속눈썹에 닿으면 … 오염' 경고가 있음), 합성 처방(주사제를 시럽으로 처방한 실험 사례) 2문장이 바뀌었다. 반대 사례·한자 테스트 22개.
- egod8514-hash · #203

**참고자료 선별에서 점안액 사용 지시('용기 끝이 눈에 닿지 않도록')가 자리가 남아도 빠짐**
- 원인(`important_info_selection._Picker`): 같은 반응(간·피부·눈 등)을 되풀이하는 문장을 깎는 감점을 사용 지시에도 썼다. '눈' 낱말 때문에 '눈' 반응을 이미 담았다고 보고 깎아 기준값 아래로 떨어졌다.
- 해결: 사용 주의·보관·취급 종류의 지시 문장('않도록·말 것' 등)은 같은 반응 감점을 하지 않는다.
- 결과: 319사례 중 8사례 참고자료가 바뀜(더해진 것은 모두 원문 사용 지시), 필수 항목 잃음 0. 8사례 실제 생성(32회, 개발·회귀 확인): 최종 필수 정보 같음, 새 지시를 LLM이 가이드에 옮긴 사례 있음(점안 뒤 시야 흐림 시 활동 쉬기).
- egod8514-hash · #203

**덱시부프로펜 처방에 해열제 약 팁이 나오지 않음**
- 원인: 덱시부프로펜이 DATA-REF-007 성분 표에 없었다. 이부프로펜 간격 팁(`ibu.interval`)은 이부프로펜 6-8시간 간격이라 그대로 쓸 수 없다.
- 해결: 새 계열 `antipyretic_dexibu`를 만들었다. 하루 4회를 넘기지 않기, 이부프로펜과 번갈아 먹이지 않기 (식약처 「어린이 해열제」). 이부프로펜과 함께 처방되면 '같은 계열' 문장이 두 번 나오지 않게, 팁은 id 또는 문장이 같으면 한 번만 넣는다(`generator.add_tip`). 세프디니르 → 항생제, 레보세티리진·히드록시진 → 항히스타민제 연결도 더했다.
- JR1121-oss · #159

**`fix_guide_sources`를 다시 돌리면 점검한 템플릿 문장이 되돌아감**
- 원인: 11-24 처음 점검 뒤 원문을 다시 보고 템플릿을 직접 고친 문장이 많은데, 스크립트가 `ITEM_FIXES`로 덮어 천식·비염 문장 14개가 꺼지는 등 되돌아갔다. 공통 템플릿의 응급의료포털(e-gen) 주소가 허용 주소에 없어 `main()`이 멈췄다.
- 해결: `source_check`가 이미 있는 문장은 그대로 두고, 결정은 새 문장에만 쓴다. 파일의 출처는 두고 빠진 키만 채운다. 허용 주소에 응급의료포털과 대한의사협회지를 더했다. `--write`는 내용이 바뀐 파일만 쓴다.
- 결과: 지금 템플릿에 다시 돌려도 바뀌는 것 0
- JR1121-oss · #159

**질병관리청 문서 연결 판정 초안이 '염증'·'손상' 같은 낱말로 다른 병 문서를 고름**
- 원인: 공식 병명의 끝 낱말을 병명으로 보고 찾아서, '눈꺼풀의 기타 염증'이 「질염」 개요의 '염증은 …' 문장으로 같은 병이 됐다.
- 해결: 어느 병에나 붙는 머리말(장애·손상·염증·증상·통증·피부 등)은 혼자서는 병명으로 보지 않는다(`build_kcd_kdca_map.GENERIC_HEADS`).
- 결과: 소아 다빈도 83개 초안 중 문서 있음 29 → 20 (다른 병 문서를 고른 9개가 '없음'으로). 기존 45개 비교는 35/45 그대로.
- JR1121-oss · #159

**질병관리청 문서 연결 판정 초안이 아이 언급 없는 문서의 성인 치료 문장을 아이 보호자 몫으로 잡음**
- 원인: 초안의 ② '아이에게 맞나요?'가 문서에 아이 언급이 없어도 그 병 하나만 다루면 통과시켰다. 나갈 문장 거르기는 '수술'·'시술' 낱말만 봐서 '치근활택술'·'골 이식술'·'치아를 뽑아야' 같은 문장이 남았다. 그래서 K05 「잇몸병(치주질환)」에서 성인 치주 치료 문장 14개가 '만 5세 보호자에게 나갈 문장'으로 시트에 실렸다. 만 5세는 문장 수를 세려고 정한 예시 나이였다.
- 해결: ②에서 아이 언급이 없으면 나이 근거가 없다고 보고 쓰지 않는다(`build_kcd_kdca_map._for_child`). 가이드·챗봇 문장 거르기에 '…술' 시술 이름과 '뽑아야'를 더했다(`kdca_home_care.PROCEDURE`, '심폐소생술'은 남김). 시트에 만 5세가 예시 나이라고 적었다.
- 결과: 소아 다빈도 83개 초안 중 문서 있음 20 → 14 (K29·K30·L02·S62·S92·G43이 '없음'으로, K05는 아이 언급이 있는 6884로). 기존 45개 비교 35/45 → 29/45. 기존 done 문서에서 가이드에 나가는 문장은 바뀌지 않음(138개 조합, 1,588문장).
- JR1121-oss · #165
- 이어서(12-21): 아이 언급이 없다는 이유만으로 버리니 뇌전증·화상처럼 아이도 걸리는 병의 응급처치·생활 문장까지 잃었다. ②를 바꿨다: 아이 언급이 없어도 소아 다빈도 순위표에 0~9세 환자가 있으면 '문장 검토'로 넘기고(`build_kcd_kdca_map.child_patients`), 사람이 만 1·5·12세에 나갈 문장을 보고 성인 문장(술·성관계·시술·약 이름)을 `focus.exclude`로 뺀다. 성인 문서와 소아 문서가 따로 있는 경우는 그대로다. 결과: 200위 안 연결표에 없던 80개 초안 중 문서 있음 7 → 20, 검수 후 연결 20줄(문장 검토 11줄).
- 이어서(12-22): '후보 문서 없음'인 코드 중 공식 병명과 제목의 말이 달라 놓친 것이 있었다(청력소실 ↔ 「유소아 난청」, 폐용약시 ↔ 「약시(소아)」). 포털 제목 673개를 다시 대조해 7개 코드를 본문으로 검수했고 H90·H530·T780·T782를 연결했다. 나머지 4개(I88·H02·D23·T17)는 none 그대로다.
- 이어서(#237 리뷰): 0~9세 환자가 1명만 있어도 ②를 통과해 고혈압(252명)·전립선염(51명)도 '문장 검토'로 넘어갔다. 0~9세 환자 5,000명 이상만 넘긴다(`MIN_CHILD_PATIENTS`). 결과: 순위표 1,599개 중 통과 1,467 → 255개.
- thgPwls98 → JR1121-oss · #237

**질병관리청 원문 인용 길에서 '술과 담배' 문장이 걸러지지 않음**
- 원인: 거르기 낱말에 '음주'·'흡연'만 있어서, 「발치」의 '술과 담배는 1주일 이상 삼가십시오' 같은 문장이 아이 보호자 몫으로 남을 수 있었다. 발치 후 템플릿을 만들려고 원문을 읽다가 찾았다.
- 해결: '술과 담배'·'담배나 술'·'술을 마시'가 든 문장을 뺀다(`kdca_home_care.DRINK_SMOKE`). '기술'·'담배 연기'만 있는 문장은 남긴다. 발치 후 템플릿에도 원문의 술·담배 문장을 넣지 않았다.
- 결과: 전체 문서 673개 중 29문장이 새로 빠짐. 기존 done 문서에서 가이드에 나가는 문장은 바뀌지 않음.
- JR1121-oss · #165

**독감(J10·J11) 생활 안내 후보에 코데인 약·백신 이상반응 문장이 들어 있음**
- 원인: 「인플루엔자」(5232) 원문의 '기침이 너무 심하다면 코데인이 들어있는 약을 사용할 수 있습니다', '가장 흔한 이상반응은 접종부위의 국소반응입니다', '길랑-바레 증후군은 1977년 이후에서는 발생 빈도가 매우 낮습니다'가 거르기 낱말에 걸리지 않았다(약 이름 목록에 코데인이 없고, '접종부위'는 '예방접종'과 글자가 다르다). 식약처 허가사항에서 디히드로코데인 복합제(코데날정 등 4품목)는 12세 미만 소아 금기다. 연결표 5묶음 검수에서 J09가 같은 문서를 후보로 받는 것을 보다가 찾았다.
- 해결: `kdca_home_care.DROP_WORDS`에 '코데인'·'기침 억제제'를 더했다(가이드·챗봇 원문 검색 공통). 백신 이상반응·길랑-바레 문장은 J10·J11 연결표 줄의 `focus.exclude`(`이상반응`·`길랑`)로 뺐다.
- 결과: J10·J11 만 1·5·12세 후보에서 세 문장 3 → 0. 받아 둔 원문 39개 문서에서 새로 빠지는 문장은 이 세 문장뿐이다.
- JR1121-oss · #236

**치과 템플릿 문장을 그 병의 문서가 아닌 다른 치료 문서에서 가져옴**
- 원인: 문장을 먼저 찾고 원문과 맞추는 순서로 만들어서, 충치(K02) 문장을 「충치」 대신 「아말감 및 인레이」·「레진치료」·「사랑니」에서 가져왔다. 처방전으로는 충전 재료(레진·인레이)를 알 수 없고, 「사랑니」는 만 18세 전후 사랑니 발치 이야기라 아이에게 쓰는 근거가 약했다. 연결표 초안도 K02를 「충치」(6891)가 아닌 넓은 문서(6884)에, K04를 none으로 두었다.
- 해결: 기호마다 그 병의 문서(「충치」, 「근관치료」, 「발치」)를 먼저 읽어 상황 목록과 빈칸 표를 만들고, 그 문서에 있는 문장은 그 문서를 근거로 바꿨다. 「사랑니」에만 있는 발치 후 문장은 needs_review true로 돌렸다. 검수 시트에 '원문 대상'과 '임상 판단' 칸을 나눴다(`docs/references/치과 템플릿 원문 대조_2026-12-12.md`, `치과 템플릿 빈칸 표_2026-12-12.md`).
- 결과: 치과 치료 후 근거 문서 「아말감 및 인레이」·「레진치료」 → 「충치」·「근관치료」. 발치 후 「사랑니」 근거 문장 9 → 6 (모두 true).
- JR1121-oss · #165

**생후 6개월 미만 아기에게 기침약 물 팁이 나옴**
- 원인: 약 팁을 넣는 `add_tip()`이 나이 필터(`usable`)를 보지 않았다.
- 해결: `cough.water`에 `min_months: 6`을 달고, `add_tip()`이 `usable(item, age_m)`로 나이를 거르게 했다.
- JR1121-oss · #171

**장염 가이드에 어린 아기에게 맞지 않는 음식 문장과, 큰 아이에게 '기저귀' 손 씻기 문장이 나옴**
- 원인: 장염 생활 안내의 이온음료·자극적 음식 문장과 기저귀 손 씻기 문장에 나이 조건이 없었다.
- 해결: 이온음료·과일주스 문장은 6개월부터, 자극적 음식 문장은 12개월부터 나오게 했다. 기저귀 손 씻기는 만 3세 미만으로 두고, 만 3세부터는 기저귀 말이 없는 손 씻기 문장(`.older`)을 쓴다.
- JR1121-oss · #171

**청소년(13세 이상) 가이드의 생활 안내·약 팁이 보호자 말투로 나옴**
- 원인: 체크리스트만 청소년 말투로 바꾸고(`for_teen`), 생활 안내·관리 포인트·약 팁은 '먹이세요', '해 주세요'를 그대로 썼다.
- 해결: 생활 안내·관리 포인트·약 팁도 본인 말투로 바꾼다(`for_teen_guide`). 질병관리청 원문 인용(`kdca.*`)은 변경금지라 그대로 둔다.
- JR1121-oss · #171

**질병분류기호 없이 병명에 '충치'만 적으면 치과 치료 후가 아니라 기타가 되고, 발치·수면 질문도 받지 못함**
- 원인: 치과 치료 후 템플릿의 병명 낱말(`match_user_input`)에 '신경치료'·'근관치료'만 있고 '충치'가 없었다. 발치 질문(`tooth_extraction.today`)과 수면(진정) 치료 질문(`dental_sedation.today`)은 처방 기호(`when_codes`)로만 걸려서, '충치, 신경치료'처럼 병명으로 치과 치료 후가 돼도 질문이 없었다. #179에서 남은 일로 적혔고, 템플릿 담당이 K02와 같게 맞추기로 정했다.
- 해결: 치과 치료 후 병명 낱말에 '충치'를 더했다. 질문 조건에 정해진 질환군(`when_groups`)을 더해(`service._ask_applies`), 두 질문이 기호 없이 병명 낱말로 치과 치료 후가 정해져도 나오게 했다. 병원 이름은 보지 않는다(K02와 같다). 이를 뽑았다고 답하면 전처럼 발치 후가 이긴다(`overrides`).
- 결과: 병명 '충치'만(병원 이름 없음·치과·소아청소년과): 질환군 기타 → 치과 치료 후, 질문 0 → 2. '충치, 신경치료'·'신경치료': 질문 0 → 2. K02와 같다.
- JR1121-oss · #182

**ChromaDB 비교 검색 후보에 식약처 금기 문단이 없음 (코미시럽 0개)**
- 원인: 챗봇 문단 나누기(`chat/rag.py`)는 '다.'·'요.' 같은 끝맺음에서만 문장을 나눈다. 식약처 금기 목록('1) … 2) …')은 항목 사이에 마침표가 없어 목록 전체가 한 문장이 되고, 한 항목에만 '수유부'·'임부'가 있어도 목록 전체가 버려졌다.
- 해결: 비교 API의 문단 나누기(`reference_compare.compare_passages`)에서 목록 번호 앞에서 먼저 나누고, 걸리는 항목만 버린다. 앞말에 붙은 '성인'('과민성인 환자')으로는 거르지 않는다. 챗봇 코드는 바꾸지 않았다.
- 결과: 후보 금기 문단 코미시럽 0 → 2, 푸로스판시럽 0 → 1, 코데날정 0 → 2. 고친 뒤 비교(검수 전 감기약 4개, 처방전·약봉투·둘 다 3가지, e5·OpenAI): 벡터가 금기 문단을 고른 횟수 24/24, 효능 문단 0/24. 코데날정의 호흡 위험 신호는 벡터 입력 가이드 6번 중 4번 빠졌다. 가이드 참고 원문은 규칙 방식을 유지한다.
- 이어서(#176 머지 뒤): 챗봇도 같은 방식으로 고쳐져(#176), 비교 API는 챗봇의 나누기·거르기(`_LIST_ITEM`·`_HEADING_ONLY`·`unsafe_sentence`)를 가져다 쓴다. 챗봇 거르기는 #176 리뷰로 '소아'가 같이 있으면 '성인'으로 거르지 않게 바뀌어, 5,172품목 중 1,370품목의 비교 후보가 달라진다. 실험한 4개 약의 후보는 그대로다.
- JR1121-oss · #175

**질병분류기호 없는 처방(약봉투)은 받아 둔 질병관리청 문서가 있어도 생활 안내가 공통 안내만 나감**
- 원인: 질병관리청 생활 안내(`kdca_home_care_template`)는 코드가 없으면 바로 `None`을 돌려줬다. 챗봇은 같은 경우 보호자 병명 글자로 문서를 찾았지만 가이드에는 그 길이 없었다.
- 해결: 코드가 하나도 없을 때만 보호자가 적은 병명으로 문서를 찾는다(`kdca_home_care.docs_by_name`). 코드가 있으면 연결이 없거나 none이어도 병명으로 덮지 않는다. 찾은 문서에도 연결표의 넣을 말·뺄 말(focus)과 나이·알레르기 조건(when)을 건다(`kdca_doc_map.docs_for_sns`: 그 문서를 거는 줄이 모두 when을 통과할 때만). 쉬운 병명 표의 이름을 그대로 적은 병은 그 코드로 찾는다(연결표 none이면 문서 없음). 병명 글자가 다른 병에 걸리지 않게 가이드에서만 쉼표·괄호로 나눈 조각 중 부정·접종 글('아님'·'없음'·'접종' 등)은 빼고, 더 긴 다른 병 낱말('수두증'·'폐렴구균'·'열성경련'·'물사마귀'·'열린'·'치열'·'파열')은 지우고 찾는다. 병이 여러 개면 적은 순서로 둔다. 병명으로 찾은 안내는 `review_status`로 구별한다. `docs_from_text`·`DIAGNOSIS_WORDS`는 챗봇 모듈에서 `kdca_doc_map`으로 옮겼다(챗봇 동작은 그대로).
- 결과: 코드 없이 쉬운 병명(44개)만 넣었을 때 공통 안내만 나가는 병명 만 3세 16 → 3, 만 8세 16 → 4 (#179 리뷰 반영 전 4·6). 남은 것은 바이러스 감염·기침·복통(연결표 none)과, 8세의 급성 후두염(J04 줄이 만 6세 이하)이다.
- thgPwls98 · #179

**붙여 쓴 공식 병명(보통여드름·칸디다구내염·급성 아토피결막염)에 질병관리청 문서 후보가 0개였음**
- 원인: 연결표 판정 초안(`scripts/rag/build_kcd_kdca_map.py`)이 공식 병명을 낱말로 나눠 문서 제목과 맞춘다. 상병마스터 병명은 꾸밈말을 붙여 써서('보통여드름') 「여드름」·「구내염」·「알레르기결막염」 제목과 낱말이 맞지 않았다. 건강정보 API 키는 정상이었다(문서 673개를 모두 받음). API는 문서 번호로만 본문을 주므로 코드에 맞는 문서는 판정이 골라야 한다.
- 해결: 끝 낱말(머리말)이 같은 제목도 후보로 본다(`compound_head`). 제목이 머리말 그대로면 그 병 문서, 원문 요약문·정의·개요·종류가 꾸밈말을 병 이름으로 들면 그 종류 문장만, 아니면 다른 병(「유행각결막염」은 '아토피'를 들지 않아 탈락). 연결표에 L700 → 6969, H101 → 5266(상속 막은 코드를 자기 줄로 다시 엶), B370 none(칸디다 생활 안내 문장 없음)을 넣었다. 사람이 고친 판정은 「질병관리청 문서 연결표 검수_12-02」에 적었다.
- 결과: 연결표 167개 코드의 판정 초안 전후 비교에서 바뀐 것은 대상 3개와 B07뿐(12-11에 사람이 직접 찾은 6537 「사마귀」를 이제 초안도 찾음). L700·H101 생활 안내 문장 0 → 14(만 17세)·9(만 14세)
- 이어서(#237 리뷰): 제목을 '및'으로 나눈 두 글자 조각도 머리말로 봐서 치아·손가락·목 탈구(S0322·S632·S133)가 「발달성 고관절 이형성증 및 탈구」에, 치관주위염·관절주위염이 「위염」에 걸렸다. 두 글자 머리말은 제목 전체가 그 말일 때만 인정하고, '…주위염'은 '위염'으로 보지 않는다.
- thgPwls98 → JR1121-oss · #237

**가이드 평가를 다시 돌릴 때마다 식약처 원문이 들어가고 빠져 전후 비교가 흔들림**
- 원인: 검수 문서가 없는 약은 가이드를 만들 때마다 식약처 API로 허가 원문을 받는다(약 하나 4초, 전체 6초). 늦으면 원문 없이 만들어서, 같은 코드로 다시 돌려도 LLM에 들어가는 원문이 실행마다 달랐다. 전후 숫자에 코드 효과와 그날 API 속도가 섞였다.
- 해결: 평가 전용 응답 저장본을 만들었다(`evals/guide/mfds_cache.py`). 사례마다 서비스가 찾는 품목을 모아 시간 제한 없이 받아 두고, `run.py --mfds-cache`로 돌리면 식약처 API를 끄고 서비스가 보는 미리 받은 원문 파일 자리에 저장본을 끼운다. 서비스 코드는 바꾸지 않았다. 사례가 바뀌어 저장본에 없는 품목을 찾게 되면 테스트가 실패한다.
- 결과: 소아 6차 train 40품목을 모두 받았다(실패 0). 저장된 v13·v14·v15 답을 저장본으로 다시 만들면 '공식 허가정보를 찾지 못해' 카드가 21·19·12장 → 모두 0장이고, LLM에 보내는 글이 두 번 실행에서 같다.
- JR1121-oss · #189

**평가 '자기 전 약이 아침으로 바뀌지 않았나' 검사가 아침에도 먹는 약을 위반으로 잡음**
- 원인: `evals/guide/checks.py`의 S6가 용법에 '취침'이 있으면 복용표·체크리스트에 '아침'이 보이기만 해도 위반으로 봤다. '아침·취침 전'(메프친정), '아침 식후·취침 전'(가스터디정)처럼 아침에도 먹는 약은 아침 칸이 맞다.
- 해결: 용법에 '아침'도 있으면 아침은 맞는 것으로 보고, '자기 전' 칸이 빠졌는지만 본다.
- 결과: 소아 6차 train(v16) 6/6 → 0/6. 예전 넓은 사례 v7-v12 가이드 3,330개는 판정이 바뀐 것 0개.
- JR1121-oss · #189

**평가 테스트 `test_external_card_wording`이 dev에서도 실패함**
- 원인: 외용약 카드에 넣은 나쁜 문장('눈에 들어가면 복용을 멈춰요.')을 E1(외용약에 먹는 약 말)이 잡는지 보는 테스트인데, 서비스가 외용약 카드의 주의·먹이는 법 칸에서 '복용·먹여'를 고치게 되어 채점 전에 문장이 바뀌었다. 서비스는 맞게 동작했고 테스트 예시가 낡았다.
- 해결: 서비스가 고치지 않는 약 설명 칸('피부염을 가라앉히려고 먹이는 약이에요.')으로 나쁜 답을 만든다.
- 결과: `evals` 테스트 실패 1개 → 0개
- JR1121-oss · #189

**평가 '관계없는 알레르기에 약사 확인을 붙였나' 검사(X1)가 서비스 코드 이유를 LLM 이유로 잡음**
- 원인: 코드 이유가 둘 이상이면 서비스가 상태별 묶음 글('확인 필요: 땅콩 알레르기(첨가제), 식약처 원문 요약', `pharmacist_reasons.render`)로 쓴다. X1의 `llm_allergy_reason`은 예전 모양('땅콩: 앱이 이 약의 첨가제를 확인하지 못했어요.')만 코드 이유로 알아봐서 묶음 글을 LLM 이유로 읽었다.
- 해결: ' / '로 나눈 조각 중 묶음 머리말('관련 금기·주의 정보: '·'확인 필요: ')로 시작하는 조각은 코드 이유로 보고 뺀다. 뒤에 붙은 LLM 문장만 본다.
- 결과: 소아 6차 안전 변형(땅콩 알레르기) X1 3/21 → 0/21. 예전 넓은 사례(v7-v12)와 train v16에서 X1 판정이 바뀐 가이드 0개.
- JR1121-oss · #189

**해열제 몸무게 문장에 원문에 없는 말이 섞였는데 원문 확인됨(`needs_review: false`)으로 나감**
- 원인: 나이별 주의 '해열제 양은 나이보다 몸무게를 기준으로 정해요. 몸무게가 바뀌면 약사에게 다시 확인하세요.'(`age.measure_by_weight`)의 출처는 질병관리청 「소아 발열 대처법」인데, 원문은 '아세트아미노펜이나 이부프로펜을 체중에 맞춰 사용합니다'까지만 적었다. '나이보다' 비교와 '몸무게가 바뀌면 약사에게 다시 확인'은 원문에 없었다. 식약처 허가 용량도 어린이타이레놀·챔프시럽·맥시부펜시럽은 '몸무게를 아는 경우 몸무게에 따른 용량이 더 적절'이라고 적었지만, 어린이부루펜시럽은 나이별 표만 있다.
- 해결: '해열제 양은 몸무게에 맞춰 정해요. 처방받은 양대로 먹여 주세요.'로 바꿨다. 앞은 질병관리청 원문, 뒤는 용량은 처방을 따른다는 규칙(NFR-SAFE-002)이다. 템플릿과 출처 정리 스크립트(`fix_guide_sources.py`)를 함께 고쳤다. 생성 근거의 체중 문구(`basis.personalization`)에 남은 '체중이 바뀌면 약사에게 확인하세요'도 '해열제 양은 몸무게에 맞춰 정해요'로 바꿨다(#201 리뷰).
- JR1121-oss · #201

**청소년에게 많은 병(두통·위염·월경통 등)에 생활 안내가 거의 없고, 연결된 병도 만 8세와 만 15세 안내가 같음**
- 원인: 질병관리청 문서 연결표를 0-9세 환자 순위 위주로 만들었고, `when`에 '만 몇 세부터' 조건이 없어 어른 문장이 섞인 문서를 나이로 나눠 걸 수 없었다. focus도 줄마다 하나라 한 병에 문서 두 개를 다르게 고를 수 없었다.
- 해결: `when.min_age_years`와 문서별 `docs[].focus`를 넣고, 문장을 골라 월경통·두통·위염·역류·실신·요통·비만을 연결했다. 여드름·두통·비만 등에는 만 13세부터 화장품·카페인·다이어트 보조제 문서를 더했다. 챗봇 색인(`rag.all_passages`)도 문서별 focus를 보게 했다(처음에는 빠져서 테스트가 676건을 잡았다). '편두통'이라고 적으면 「두통」 문서까지 붙던 것은, 더 긴 병명 안에만 든 제목을 빼서 막았다.
- 결과: 만 15세 두통·위염(K297)·역류 생활 안내 문장 0개 → 7개·3개·3개 (만 12세까지는 그대로 0개)
- 이어서(#238 리뷰): 처음에는 불규칙·과다 월경 코드 7개도 연결했는데, 나가는 문장이 '극단적인 다이어트…' 같은 원인 설명뿐이라 아이가 읽으면 원인을 짐작하는 글로 보였다. 사춘기 과다월경(N922)에는 '월경이 멈추거나'가 맞지 않았다. 7개 줄을 빼서 N91·N92처럼 연결하지 않는다.
- 이어서: dev(쉬운 병명 2묶음, #231)와 합치니 '월경통, 열'·'요통, 열'에서 발열 문서(6951)가 빠졌다. 새로 연결한 문서를 열이 나는 병의 문서로 본 탓이라 `FEVERLESS_DOCS`에 5698·3796을 넣었다.
- thgPwls98 → JR1121-oss · #238

**병명에 '사마귀'·'귀지'·'기저귀'가 있으면 중이염 문장이 붙음**
- 원인: `conditions_of`가 중이염 조건(`otitis`)을 '귀' 한 글자로도 맞췄다. 그래서 '사마귀'·'귀지'·'기저귀 피부염'도 중이염으로 보고, 부비동염 처방(J01)에 '사마귀'가 함께 적히면 중이염 전용 문장('귀 안에 물이 남을 수 있어요' 등)이 나갔다. 상병마스터 공식 병명에서 '귀'가 든 말을 모두 보니 귀(ear)가 아닌 말(귀두·재귀열·회귀성·잎사귀)과 귀 병이지만 중이염이 아닌 말(귀밑샘·귀먹음·귀인두관·귀경화증)도 같은 문제였다.
- 해결: 낱말을 맞추기 전에 이런 말(`EAR_LOOKALIKE_WORDS`)을 지운다. 띄어쓰기를 지우기 전 글에서 지운다(지운 뒤면 '현재 귀 통증'·'귀 두쪽'이 '재귀'·'귀두'가 되어 중이염이 빠졌다, PR 전 diff 검토). '귀 통증'·'귀가 아파요'·'사마귀, 중이염'은 그대로 중이염이다. 1묶음에서 '기저귀 피부염'(L22)을 예외로 두던 테스트를 '중이염 조건을 켜는 쉬운 병명은 H65·H66뿐'으로 바꿨다.
- 결과: 중이염 조건을 켜는 쉬운 병명(H65·H66 제외) 1개(L22) → 0개
- thgPwls98 · #231

**수족구병 관리 포인트가 특이사항 '기침'의 '침'을 증상으로 잡음**
- 원인: 관리 포인트(`pick_focus_points`)가 증상 낱말(`symptom_keywords`)을 특이사항 글에 글자 포함으로 맞췄다. 수족구병 '물 자주 먹이기'의 낱말 '침'이 '기침'에 걸려, 특이사항 '기침, 콧물, 미열'에 '보호자가 입력한 증상(침)과 관련 있어요'가 나왔다(실제 가이드 눈 확인). 한 글자 낱말을 모두 보니 이 뽑기 관리 포인트의 '부'(부기)는 '어제부터'·'피부'·'부위'에, '피'(출혈)는 '피곤'·'피부'에 같은 식으로 걸렸다.
- 해결: 맞추기 전에 그 낱말이 든 다른 말을 지운다(`SYMPTOM_LOOKALIKE_WORDS`: '침'←'기침', '부'←'부터'·'피부'·'부위', '피'←'피곤'·'피부', '귀'←`EAR_LOOKALIKE_WORDS`). 템플릿 낱말은 그대로 두었다. '침을 흘려요'·'기침, 침 흘림'·'볼이 부었어요'·'피가 나요'는 그대로 맞는다.
- 이어서: 치아 외상 '검진 이어 가기'의 낱말 '색'(이 색이 변함)도 '노란색 콧물'·'초록색 가래'·'안색'에 걸렸다. '색'←'노란색'·'누런색'·'초록색'·'녹색'·'연두색'·'빨간색'·'안색'·'혈색'을 더했다. '다친 이 색이 변했어요'·'노란색 콧물, 앞니 색이 까매졌어요'는 그대로 맞는다. 이 색 변화를 색 이름으로 적은 말('이가 노란색으로 변했어요')은 같이 빠진다.
- 리뷰 반영: 같은 종류로 남은 말을 더했다. '침'←'아침'·'침대', '피'←'피로', '부'←'전부'·'복부', '색'←'흰색'·'갈색'. 병명 칸의 '방귀'도 `EAR_LOOKALIKE_WORDS`에 더해 중이염 조건을 켜지 않게 했다('과민대장증후군, 방귀'). '아침부터 침을 흘려요'·'피로해하고 피가 나요'·'전부 토했고 볼이 부었어요'·'흰색 콧물, 앞니 색이 변했어요'·'중이염, 방귀'는 그대로 맞는다. 이가 흰색·갈색으로 변했다고 적은 말은 '노란색'처럼 같이 빠진다.
- thgPwls98 · #231

**'발목 염좌, 열'처럼 적으면 발열 문서가 빠짐**
- 원인: 열이 나는 병이 아닌 문서 목록(`FEVERLESS_DOCS`)에 염좌 문서 5441이 없었다. 그래서 '발목 염좌'(S934)·'염좌'로 찾은 5441을 열이 날 수 있는 병으로 보고 '열'을 그 병의 증상으로 읽어 발열 문서(6951)를 붙이지 않았다(1묶음부터).
- 해결: `FEVERLESS_DOCS`에 5441을 더했다. 1묶음 염좌 이름(발목·발가락·손목·팔꿈치·무릎 염좌)은 그대로 5441만 받는다.
- 결과: '발목 염좌, 열'·'손목 염좌, 미열'·'염좌, 열' → 5441 → 5441 + 6951
- 이어서(다음 묶음): 코드 S335(요추 염좌)는 연결표에 S33 `none` 줄만 있어 문서가 없었고, 글로 적은 '허리 염좌'는 글자 '염좌'로 5441을 찾아 발목 줄(S934)의 '손상 부위를 압박하는 것은…'·'심장보다 높게…'까지 8문장을 받았다. 이름만 붙이면 이름 → S335 → `none`이 되어 5441이 빠진다. 연결표에 S335 줄을 두고 넣을 말을 '얼음·온열·안정기간·재활 치료'로 줄였다(S33 3자리는 디스크 파열·탈구가 섞여 `none` 그대로). 한 문서는 모든 줄에서 focus가 같아야 해서(병명 글자로 찾으면 문서 번호로 줄을 고름) 더 좁은 줄만 허용 목록(`NARROWER_ROWS`)에 두고, 글자로 찾으면 앞의 발목 줄이 걸리는 것을 테스트로 고정했다.
- 결과: 코드 S335 문서 없음 → 5441 5문장, '허리 염좌' 5441 8문장(압박·심장보다 높게 포함) → 5문장, '허리 염좌, 열' 5441 + 6951 그대로(만 1·3·5·8·15세)
- 이어서(낱말 오매칭 정리): '요추 염좌'·'급성 허리 염좌'처럼 쉬운 병명과 글자가 다르면 여전히 글자 '염좌'로 5441을 찾고 발목 줄을 받았다. 반대로 '허리 염좌, 발목 염좌'는 허리 줄(S335)만 받아 발목 문장이 빠졌다(적은 순서에 따라 달랐다). 좁은 줄의 낱말(`kdca_doc_map.NARROW_ROW_WORDS`: S335 '허리'·'요추', 공식 병명 '요추의 염좌 및 긴장')이 부정을 뺀 병명 조각에 '염좌'와 함께 있고, 같은 문서를 거는 다른 줄의 쉬운 병명 부위 낱말('발목'·'발'·'손목'·'무릎' 등)이 낱말로 없을 때만 좁은 줄을 쓴다('발열'의 '발'은 부위가 아니다, '허리 염좌 아님, 염좌'는 넓은 줄: PR 전 diff 검토). 같은 문서가 좁은 줄과 넓은 줄로 둘 다 나오면 자리는 먼저 나온 것, 줄은 넓은 줄이다.
- 결과: '요추 염좌'·'급성 허리 염좌' 발목 줄(8문장) → 허리 줄(5문장), '허리 염좌, 발목 염좌' 허리 줄 → 발목 줄(팔다리 문장 포함). '발목 염좌'·'염좌'는 그대로(만 1·3·5·8·15세)
- thgPwls98 · #231, #233, #240

**병명에 '중이염 아님'이라고 적어도 중이염 전용 문장과 중이염·부비동염 템플릿을 고름**
- 원인: 세부 병 조건(`generator.conditions_of`)과 질환군 고르기(`service.disease_groups_of`)가 병명 글 전체에서 낱말을 글자 포함으로 찾고 부정 말을 보지 않았다. 질병관리청 문서 찾기(`docs_by_name`)만 2묶음에서 조각별 부정을 봤다. 그래서 '부비동염 아님, 감기'는 중이염·부비동염 템플릿을 감기보다 먼저 골랐다. 템플릿의 뺄 말(`exclude_user_input`)도 글 전체에 걸려, 한 조각에만 있는 뺄 말이 다른 조각의 병까지 막았다.
- 해결: `kdca_home_care.affirmed_fragments`가 `docs_by_name`과 같은 규칙(쉼표·괄호·'및'·'와/과'로 조각을 나누고 `NEGATION`에 걸린 조각을 뺌, 쉬운 병명 표 이름은 그대로)으로 조각을 돌려주고, 두 함수가 이 조각만 본다. '중이염(고막 천공 없음)'은 중이염을 남기고 '충치(없음)'은 뺀다. 뺄 말은 그 말이 든 조각에만 적용한다. 질병분류기호 쪽은 그대로다. 쉼표 없이 '중이염 아니고 감기'처럼 적으면 한 조각이라 둘 다 빠진다(모르면 모든 문장).
- 결과: '중이염 아님'·'중이염 아닙니다'·'중이염은 없대요' `{otitis}`·중이염·부비동염 → 없음, '부비동염 아님, 감기' 질환군 2개 → 감기 1개, '천식 아님'·'아토피 아님' → 질환군 없음, '충치 예방' `{caries}` → 없음. guide·chat 테스트 4,771 → 4,792개 통과
- 이어서(PR 전 diff 검토): 뺄 말을 부정 조각을 뺀 조각에서 보니 괄호째 적힌 뺄 말('충치(없')이 잘려 '충치(없음.)'·'충치(없음, 검진)'이 치과 치료 후를 다시 골랐다. 뺄 말은 쉼표로 나눈 괄호 포함 원문 조각(`diagnosis_pieces`)에서 본다. '감기(급성 비인두염) 아님'처럼 닫는 괄호 바로 뒤의 부정은 괄호 앞 병명까지 부정한다(가이드 질환군·조건과 질병관리청 문서 찾기 모두). '충치(없음.)' 치과 치료 후 → 없음, '감기(급성 비인두염) 아님' 감기·5423 → 없음
- thgPwls98 · #233

**아토피가 아닌 피부염에도 '아토피피부염은 한 번에 낫기보다…'가 나가고, 지루 피부염은 전용 원문 대신 아토피 템플릿을 받음**
- 원인: 피부염 템플릿(`DATA-REF-006_dermatitis.json`)은 아토피 문서 출처인데, 기저귀·접촉성 피부염·습진·두드러기·'피부염'(L22·L23·L24·L30·L50)도 같은 템플릿을 받아 병을 단정하는 첫 문장이 그대로 나갔다. 보호자가 '지루 피부염'을 적으면 '피부염' 낱말로 이 템플릿을 골라, 연결표 L21에 있는 질병관리청 6880 「지루 피부염」 원문(코드 L21만 오면 받던 것)을 쓰지 않았다. 세부 병 조건(`only_for`)은 아무 조건이나 하나만 있어도 다른 병 전용 문장을 뺐다.
- 해결: 세부 병 조건에 `atopic`('아토피', L20)과 `dermatitis_other`(아토피 아닌 피부염 낱말·코드)를 더하고 그 첫 문장을 `only_for: atopic`으로 바꿨다. `for_conditions`는 같은 갈래(중이염·부비동염 / 천식·비염 / 충치·신경치료 / 아토피·다른 피부염)의 조건만 본다. 피부염 템플릿 뺄 말에 '지루'를 넣어 '지루 피부염' 조각은 템플릿을 고르지 않고 6880 원문을 받는다('지루 피부염, 습진'은 습진으로 템플릿). 열이 나는 병이 아니라 6880을 `FEVERLESS_DOCS`에 더했다.
- 결과: 아토피 문장이 나가는 경우 아토피·L20·기저귀·접촉성·습진·두드러기·피부염 → 아토피·L20만, '지루 피부염' 아토피 템플릿 → 6880 원문, '지루 피부염, 열' 6880 → 6880 + 6951. guide·chat 테스트 4,792 → 4,824개 통과
- 이어서(PR 전 diff 검토): 흔히 쓰는 '지루성 피부염'은 '지루'로 템플릿에서 빠지는데 문서 제목('지루 피부염')과 글자가 달라 6880도 못 찾아 생활 안내가 비었다. `DIAGNOSIS_WORDS`에 '지루성 피부염' → 6880을 더했다. 코드 L21도 `dermatitis_other`로 보고, 템플릿의 `only_for` 값이 모두 조건 갈래에 있는지 테스트로 막는다. '지루성 피부염' 안내 없음 → 6880
- thgPwls98 · #233
- thgPwls98 · #231
**병명을 모르면 처방을 확정할 수 없어 '모름'을 병명으로 적고, 그 말이 병명처럼 가이드 제목·검색에 쓰임**
- 원인: 처방 확정 API와 DB(`chk_prescription_diagnosis`)가 병명을 필수로 받았다. 약봉투만 있고 병명을 들은 적 없는 보호자는 '모름'·'없음'을 적어야 했고, 서버는 이 말을 병명으로 저장해 가이드 제목과 질병관리청 문서 검색에 그대로 넣었다. 병명이 없을 때 생활 안내를 어디까지 보여 줄지 정해진 규칙도 없었다.
- 해결:
  - 확정·등록에서 병명을 선택으로 바꿨다. 비었거나 '모름'·'없음'·'잘 모르겠어요' 같은 말이면 `null`로 저장한다(`diagnosis_input.clean_diagnosis`). DB의 CHECK 제약을 지우는 마이그레이션 24번을 더했다(#220 건강기록의 23번 다음).
  - 증상 버튼(열·기침·콧물·코막힘·설사·구토·발진·귀 아픔·변비, 여러 개)을 병명과 따로 받아 새 칸 `prescription.symptoms`(JSON)에 저장한다. 증상으로 병명을 짐작하지 않는다.
  - 가이드에 생활 안내 범위 `life_scope`(화면 `lifeScope`)를 더했다: 질환 자료가 있으면 `disease`, 병명은 있는데 자료가 없으면 `no_data`, 병명 없이 고른 증상에 질병관리청 증상 문서(열·변비)가 있으면 `symptom`, 아무것도 없으면 `unknown`. 설사·구토처럼 검토된 증상 문서가 없는 증상은 안내를 만들지 않는다. 약·나이·위험 신호 안내는 범위와 상관없이 그대로다.
  - 생활 안내 탭은 늘 보이고, 병명 모름·자료 없음을 다른 안내로 보인다. 위험 신호와 같은 말은 생활 안내에서 뺀다(`view._in_danger`).
  - 확정한 처방의 병명·증상을 고치는 `PUT /prescriptions/{id}/diagnosis`를 더했다. 처방·약·일정·알림은 그대로 두고 같은 가이드 행을 새 병명으로 바로 다시 만든다. 예상 못 한 오류면 병명도 바꾸지 않는다(502). 챗봇은 새 병명·증상을 쓴다.
  - 병명 고치기와 '가이드 만들기·다시 만들기'가 겹치면 이전 병명으로 만든 가이드가 늦게 저장될 수 있었다(예: 기본 가이드 다시 만들기가 LLM을 기다리는 사이 병명을 고쳤고 고친 쪽도 기본 가이드였으면, 늦게 끝난 이전 병명 정상 가이드가 덮었다). 저장 직전에 처방 행을 잠그고 만들 때의 병명·기호 확인·증상(`diagnosis_key`)과 견줘, 바뀌었으면 고쳐 쓰지 않는다. 처음 만드는 가이드면 409 `"가이드를 만드는 동안 병명이 바뀌었어요. 가이드를 다시 만들어 주세요."`. 병명 고치기는 저장하는 사이 가이드가 생겼으면 새 병명으로 한 번 더 만든다.
- 결과: 겹침 테스트 3개(고치기 전 코드에서 2개 실패). 마이그레이션 22 → 23(#220) → 24 적용과 24 되돌리기·다시 적용을 별도 테스트 DB에서 확인. 웹 검증 시나리오 15개(기호 확인·기호 다름·약봉투+병명·병명 모름·증상만·아무것도 없음·자료 없는 병명·병명 바꿨다 모름·여러 기호·예전 가이드·병명 고치기·아이 바꾸기·새로고침·재로그인·모바일·데스크톱·LLM 실패) 통과. 병명을 고친 처방의 약 3개·알림 7개는 고치지 않은 처방과 같았다.
- egod8514-hash · #227
**'약 먹일 때 챙길 것'이 어느 약 이야기인지 몰라 항생제 문장이 해열제에도 붙은 것처럼 보임**
- 원인: 약 계열·제형 팁(`with_this_medicine`)을 계열 구분 없이 한 목록(`medTips`)으로 보여 줬다. '끝까지 먹이세요'(항생제)와 '이부프로펜과 덱시부프로펜은 같은 계열이에요'(해열제)가 처방의 모든 약 아래 있는 것처럼 읽혔다(웹 통합 검증 A7). 문장 자체는 해당 약에 맞는 내용이다. 바르는 약이 있는 처방도 제목이 '먹일 때'였다.
- 해결: 생성 단계가 계열·제형 팁에 해당 처방 약 이름(`medicines`, 스키마 선택 칸)을 붙인다. 화면 형식에 `medTipGroups`를 더해 템플릿 id(DATA-REF-007)로 항생제·해열제·시럽·물약·모든 약 순서로 묶고 약 이름을 붙인다. 묶음은 (계열 이름, 해당 약) 쌍으로 나눠, 세토펜과 부루펜이 함께 처방되면 '해열제 · 세토펜현탁액'과 '해열제 · 부루펜시럽'으로 따로 보인다. 문장은 바꾸지 않았다. 바르는 약이 있으면 제목을 '약 쓸 때 챙길 것'으로 한다. 화면 형식을 `fe-8`로 올려 저장된 가이드도 다시 열 때 묶음이 보인다(약 이름이 저장되기 전 가이드는 계열 이름만). 묶음 이름은 `generator.CLASS_KO`에서 가져오므로, DATA-REF-007에 새 약 계열을 더하면 여기에도 이름을 넣어야 한다(없으면 '그 밖에 챙길 것'으로 '모든 약' 아래에 묶인다). #223의 철분제(`iron`)를 미리 넣고, 계열마다 이름이 있는지 보는 테스트를 더했다.
- egod8514-hash · #222

**같은 처방의 가이드를 동시에 요청하면 LLM을 요청 수만큼 부름**
- 원인: 저장은 처방별 UNIQUE로 한 줄이지만, LLM을 부르기 전에는 다른 요청이 만들고 있는지 확인하지 않았다.
- 해결: 처방별 Redis 잠금(`guide_turn`)을 잡은 요청만 만들고 나머지는 기다렸다가 저장된 가이드를 받는다. 잠금은 15초이고 만드는 동안 4초마다 늘려, 오래 걸려도 풀리지 않고 서버가 멈추면 곧 풀린다. Redis가 잠깐 멈춰 한 번 못 늘려도 다음 차례에 다시 늘린다. 기다리는 시간은 최대 75초다. Redis에 닿지 않으면 지금처럼 잠금 없이 만든다.
- 결과: 동시 10건의 LLM 호출 10 → 1, 저장 1행(MySQL 8, 프로세스 3개). 다른 처방은 기다리지 않는다. 만들던 프로세스가 죽으면 다음 요청이 13.7초 뒤 502를 받고 다시 시도하면 된다.
- egod8514-hash · #260

**생활 안내 후보에 병원 치료 문장이 섞이고, 진료·관찰 문장이 상한·LLM 선택에 밀려 빠지며, 병명을 모를 때 무엇이 확인됐는지 보이지 않음**
- 원인:
  - 질병관리청 원문의 절 이름(치료·비약물 치료)만으로 '집에서 돌보기'를 정해, 산소 공급·중환자실·에크모처럼 의료진이 하는 치료 문장도 생활 안내 후보에 올랐다(폐렴·세기관지염·중이염).
  - 문서당 상한(`MAX_PER_DOC`)과 화면 8칸(`MAX_LIFE`)을 원문 순서대로 채워, 뒤쪽 절의 '진료가 필요한 때'·'아이 상태 살피기' 문장이 옷차림·위생 문장에 밀려 빠졌다(발열 문서의 탈수 진료 문장).
  - '…기능성 변비입니다'처럼 병 이름으로 끝나는 문장, '생후 3개월 미만'·'학동기'처럼 아이 나이에 맞지 않는 문장, 다른 절을 가리키는 문장('앞서 … 1단계')이 걸러지지 않았다.
  - 화면이 8개로 자른 뒤 위험 신호와 같은 문장을 빼서 칸이 비었다(중이염 템플릿 7개 중 6개만 보임).
  - 병명을 모를 때 생활 안내 위에 무엇이 확인됐고 무엇을 모르는지, 고른 증상마다 검토된 공식 자료가 있는지 보이지 않았다.
  - 진료 칸 자리 3개를 LLM이 고른 문장까지 세어 채웠다. 크루프는 '대부분 48시간 내에 호전되나 심한 경우 입원 치료가 필요합니다' 같은 회복 경과·입원 비율 문장이 '입원 치료가 필요' 때문에 진료 칸으로 분류되어 자리를 차지했고, LLM이 다른 문장을 고르면 '호흡곤란이 있다면 즉시 병원을 방문하여 …'가 빠졌다.
  - 진료 문장을 생활 안내 8칸에서 빼면 빈 칸이 '찬 공기는 확실한 근거는 없으며'·'더운 샤워의 증기를 쐬면'(크루프)처럼 원문 스스로 근거가 불확실하다고 하는 문장으로 채워졌다.
- 해결:
  - `kdca_home_care.category_of`가 문장을 진료(`see_doctor`)·병원 치료(`hospital`)·관찰·생활 환경·집에서 돌보기·회복 과정·요약으로 나눈다. 진료를 말하는 문장이 먼저라 병원 말이 섞여도 빠지지 않는다. 병원 치료 문장은 후보에서 빼고 가이드의 `excluded_hospital`에 남겨 검토할 수 있게 했다. 의학적 판단이 아니라 '누가 하는 일인가'로만 나눈다. '유산소 운동'·'저산소증'의 '산소'는 병원 치료로 보지 않는다.
  - 진료·관찰 문장은 후보 단계에서 코드가 문서당 3개까지 정한다. 지시가 없는 회복 경과·비율 문장은 진료 칸이 아니라 회복 과정 칸으로 둔다(`kdca_home_care.PROGNOSIS`). 이 칸은 LLM 후보에서 빼고 LLM 선택과 상관없이 넣는다. LLM은 일반 생활 안내만 고른다. 위생 문장은 문서당 4개까지, 같은 문서 안의 거의 같은 문장은 하나만 남긴다.
  - 화면 형식 `fe-11`: 진료·관찰 문장은 생활 안내 8칸과 따로 '진료가 필요할 때'(`lifeSafety`)에 원문 그대로 보인다. 위험 신호와 같은 말은 위험 신호 쪽에만 둔다. 원문 인용 문장 중 근거가 불확실하다고 원문이 말하는 돌봄(크루프 찬 공기·증기, 폐렴 '논란이 있으나 … 두드리는 것')과 회복 경과·입원 비율 설명은 생활 안내에 보이지 않는다(`view.curate`). 하지 말라·효과가 없다고 알려 주는 문장(기저귀피부염 '베이비 파우더 … 권하지 않습니다')은 남긴다. 빈 칸을 다른 문장으로 채우지 않는다. 팀이 검토한 템플릿 문장은 거르지 않는다. 관찰 카드의 '열 숫자보다 …' 이유는 보호자가 열을 고른 때만 보인다(해열제 처방만으로는 보이지 않음).
  - 병 이름으로 끝나는 정의 문장, 아이 나이에 맞지 않는 문장, 다른 절을 가리키는 문장, 앞 문장에 기대는 덧붙임 문장을 뺀다.
  - 위험 신호와 같은 문장을 8칸으로 자르기 전에 뺀다.
  - 화면 형식 `fe-10`: `lifeContext`(확인된 정보·아직 모르는 것·증상별 공식 자료 유무), `lifeObserve`(병명을 모를 때 공통 관리 포인트 '아이 상태 살펴보기' 원문 카드). 새 의료 문장은 만들지 않는다. 기본 가이드는 원문을 넣지 않고 저장되므로, 자료가 있는 증상(열·변비)을 '자료 없음'이 아니라 '기본 안내라 아직 넣지 못했어요'로 보인다(`hasDoc`).
- 결과:
  - 질병관리청 문서 39개 × 만 1·3·8세(117건, dev e7dd37a 기준): 생활 안내 후보 1,172 → 1,163개. 의료진이 하는 치료 문장 13개(폐렴 5·세기관지염 4·중이염 3·발열 1)를 후보에서 뺐다. 열린 #237의 문서 20개를 더한 59개(177건)에서는 2문장이 후보에서 밀렸다(상처 문서의 '감염이 의심되거나 상처가 깊다면 의료진의 도움' — 같은 문서의 '상처가 깊거나, 감염이 의심되거나 … 병원 방문이 꼭 필요합니다'는 남는다 — 와 여드름 치료 방법 문장).
  - 실제 LLM(Haiku 5.5)으로 같은 합성 처방 4건(중이염·폐렴·병명 모름·열+기침)을 dev와 이 PR에서 한 번씩 만들었다(8회): 위험 신호·나이별 주의·약 카드는 같고, 생활 안내에 병원 치료 문장은 양쪽 모두 0개. 폐렴은 5 → 7개(생활 환경·위생 1개, 진료 1개가 더해짐), 병명 모름은 관찰 한 줄이 카드로 옮겨졌다.
  - 생활 안내 실험 사례 12개 × (LLM 흉내·LLM 실패) 24회: 위험 신호·나이별 주의·약 카드 변화 0. 중이염 6 → 7개. 병명 모름·증상만 사례에서 남던 관찰 한 줄은 '아이 상태 살펴보기' 카드로 옮겼다.
  - 로컬에 저장된 가이드 39개를 다시 만들면: 위험 신호·나이별 주의·약 카드 변화 0, 사라진 문장 0. 2개가 7 → 8, 6 → 7개, 8개는 관찰 한 줄이 카드로 옮겨졌다. 후보 분류는 가이드를 다시 만들 때부터 적용된다. (여기까지 진료 칸 분리 전 측정)
  - 진료 칸 분리·후보 단계 확보(합성 사례 19개 × LLM 흉내 2가지·LLM 실패, LLM 호출 없음, dev e7dd37a와 비교): 원문의 진료 지시 문장이 보이는 수 15/16 → 16/16(LLM이 하나 건너 고른 경우, 크루프 '호흡곤란이 있다면 즉시 병원'). 근거 불확실 돌봄 2 → 0, 회복 경과·입원 비율 2 → 0, 열을 고르지 않았는데 '열 숫자보다' 이유가 보인 경우 5 → 0. 위험 신호 카드(152줄)·나이별 주의·약 카드 변화 0, 진료 묶음에 위험 신호와 같은 말 0. 기본 가이드(LLM 실패)는 dev와 같다. 질병관리청 문서 39개(열린 #237을 더하면 59개) × 만 1·3·8·13세에서 진료 칸이 바뀐 것은 크루프 경과 문장 2개뿐이고, 문서당 진료·관찰 문장이 3개를 넘는 문서는 없다(넘으면 테스트가 실패한다). 생활 안내에서 빠지는 원문은 39개 문서 전체에서 5문장(크루프 4·폐렴 1)이다. 하지 말라·효과가 없다고 알려 주는 감기·기저귀피부염 문장은 남는다.
- egod8514-hash · #243
**해열제 안내 문장이 서로 반대되는 말처럼 읽힘**
- 원인: '번갈아 먹이는 방법은 일반적으로 권하지 않아요'(질병관리청) 바로 아래에 '다른 계열로 바꾸려면 간격을 지키세요'(식약처)가 이어져, 번갈아 먹이지 말라는 말과 먹여도 된다는 말이 함께 있는 것처럼 보였다.
- 해결: 한 번에 한 가지 → 마음대로 번갈아 먹이지 말고 많이 힘들어하면 의사와 상의 → 의사가 번갈아 먹이라고 했으면 정해 준 간격 지키기 → 이부프로펜·덱시부프로펜은 같은 종류, 순서의 네 문장으로 바꾸고 '다른 계열로 바꾸려면' 문장(`*.switch`)은 뺐다. `fix_guide_sources`의 같은 문장도 맞췄다. 청소년 가이드에는 '아이가 많이 힘들어하면'을 '많이 힘들면'으로 바꿔 보인다. 저장된 가이드에 남은 `*.switch` 문장은 다시 그려도 '해열제' 묶음에 남는다(`view.RETIRED_TIP_GROUP`). 이미 만든 가이드의 문장은 저장된 값이라 그대로다. 처음에는 의사가 번갈아 먹이라고 한 경우를 빼고 조건 없이 '번갈아 먹이지 마세요'라고만 해서 처방과 반대로 읽힐 수 있었고, 리뷰에서 찾아 '마음대로'와 '의사가 해열제를 번갈아 먹이라고 했으면' 문장(`*.alternate_rx`)을 넣었다. 문장마다 출처가 하나라 질병관리청 문장과 식약처 문장을 나눴다.
- thgPwls98 → JR1121-oss · #253

**보호자 병명 '맹장염'·'신장염'이 장염으로, '폐렴구균 접종'이 폐렴 위험 신호로, '모발 치료'가 발치로 잡힘**
- 원인: 병명 낱말을 맞추는 네 곳(`generator.conditions_of`, `service.disease_groups_of`, `disease_warnings.diseases_of`, `kdca_home_care.docs_by_name`) 중 질병관리청 문서 찾기만 다른 병 낱말(`OTHER_DISEASE_WORDS`)을 지운 뒤 맞췄다. 그래서 '맹장염'은 문서는 없지만 장염 질환군·장염 위험 신호를 받았고, 목록에 없던 '신장염'·'췌장염'·'심장염'·'장염전'은 네 곳 모두에서 '장염'으로 잡혔다(문서 6756 포함). 띄어쓰기를 지운 뒤 맞추므로 '모발 치료'도 '발치'(치과 치료 후)가 됐다.
- 해결: 다른 병 낱말 목록을 `disease_lookalike_words.py` 한 곳으로 옮기고 '신장염'·'췌장염'·'심장염'·'장염전'·'모발 치료'를 더했다. 네 곳이 같은 함수(`drop_other_disease_words`)를 쓴다. '맹장염'에는 아무 질환군·위험 신호도 켜지 않는다(복통 연결은 남아 있는 문제). 같은 목록이라 '대장염'은 장염 질환군·위험 신호를, '급성 인후두염'은 크루프 위험 신호를 더는 받지 않는다(#181에서 문서만 막았던 것과 같은 판단).
- 이어서(PR 전 diff 검토): 띄어쓰기를 지운 뒤 지우면 '사랑니 발치 열'·'충치 열'의 '치열', '장염 전염'의 '장염전'처럼 낱말 사이에서 맞아 진짜 병명까지 지웠다(dev의 문서 찾기도 같아 '수두 증상'은 '수두증'으로 수두 문서가 빠졌다). 띄어쓰기를 지우기 전 글에서 지우고, 띄어 쓰기도 하는 말('폐렴 구균'·'모발 치료'·'장 염전'·'열성 경련'·'물 사마귀')만 띄어쓰기를 허락한다.
- 결과: `audit_verify.py`(재현 스크립트) 병명 문제 7 → 0. '장염'·'로타바이러스 장염'·'위장염'·'사랑니 발치'·'폐렴'은 네 곳 모두 그대로(만 1·3·5·8·15세). '사랑니 발치 열'·'충치 열'·'장염 전염' 질환군 그대로, 문서 찾기는 '수두 증상' 없음 → 6679, '목이 아파 열나요'·'발열 상기도감염' 없음 → 6951
- thgPwls98 · #240

**'중이염 아님'에도 중이염 위험 신호가 나감**
- 원인: 병마다 붙는 위험 신호(`disease_warnings.diseases_of`)만 병명 글 전체를 글자 포함으로 보고 부정 조각을 빼지 않았다. 질환군·세부 병 조건은 `affirmed_fragments`로 부정 조각을 뺐다(#233).
- 해결: `diseases_of`도 `affirmed_fragments`의 조각만 보고, 다른 병 낱말을 지운 뒤 맞춘다. 질병분류기호로 찾는 쪽은 그대로다.
- 결과: '중이염 아님'·'중이염 아니고, 감기'·'감기 (중이염 없음)'·'중이염 아니고 감기'의 중이염 위험 신호 켜짐 → 꺼짐
- thgPwls98 · #240

**관리 포인트 한 글자 증상 키워드가 '열흘'·'토요일'·'입원'·'피해요'·'부드러운'·'귀찮아요'에 걸림**
- 원인: 관리 포인트(`DATA-REF-006_focus.json`)의 증상 키워드 '열'·'토'·'입'·'피'·'부'·'색'·'빠'·'귀'를 특이사항 글에서 글자 포함으로 맞췄다. 비슷한 말 목록(`SYMPTOM_LOOKALIKE_WORDS`)은 '기침'·'피부'처럼 찾은 말만 막아서 '열흘 전부터 기침'은 발열, '찬 음식은 피해요'는 출혈 관리 포인트를 앞으로 올리고 '증상(피)과 관련 있어요'를 붙였다. 맞춘 글자가 이유 문구에 그대로 나가 '증상(부)'처럼 읽혔다.
- 해결: 키워드는 보호자에게 보일 이름(구토·입안·출혈·부기·이 색 변화·이 빠짐)으로 바꾸고, 실제로 맞출 긴 말은 `generator.SYMPTOM_WORD_FORMS`에 둔다('출혈' → '피가'·'피나'·'코피' 등, '열' → '열이'·'열나'·'발열' 등). 증상 버튼 값과 똑같은 조각('열', '기침, 열'의 '열')은 그대로 맞는다(#227). '아토피가'·'두피가'의 '피가', '흡입이'의 '입이', '고막 파열이'의 '열이'는 비슷한 말로 지운다. '귀'는 '귀찮'·'귀여'·'귀국'·'귀가 후'·'귀가했' 등을 지우되 '귀가 아파요'는 남긴다(세부 병 조건 `conditions_of`도 같은 목록).
- 결과: `audit_verify.py` 증상 문제 43 → 1(남은 1개는 스크립트 문장 '토요일 저녁부터 설사했어요'에 진짜 키워드 '설사'가 든 것). 이유 문구 `증상(부)`·`증상(피)`·`증상(색)` → `증상(부기)`·`증상(출혈)`·`증상(이 색 변화)`. PR 전 diff 검토에서 '토할 것 같아요'·'이 빠짐'·'열 있어요'·'기침/열'이 빠지는 것을 찾아 맞출 말을 더했다. '이가 노란색으로 변했어요'는 지금처럼 잡지 않는다(알려진 한계)
- thgPwls98 · #240

**폐렴 생활 안내 후보에 산소 공급·인공호흡기 같은 병원 치료 문장이 오름**
- 원인: 질병관리청 「폐렴(소아)」(5474)의 「비약물 치료」 절이 '집에서 돌보기'로 들어가는데, 연결표의 폐렴 줄에 뺄 말(`focus.exclude`)이 없었다.
- 해결: 연결표 `J12`·`J13`·`J15`·`J18` 줄에 `focus.exclude: ["산소", "중환자실"]`을 넣었다. 다른 문서에는 걸리지 않는다.
- 결과: 병원 치료 문장 5개가 빠지고 뒤 문장이 채워 후보는 14문장 그대로다(만 1·3·5·8·15세 같음).
- thgPwls98 · #242

## 6. 챗봇


- [가이드를 만든 뒤 바뀐 알레르기·체중을 모름](troubleshooting/chatbot/2026-12-01_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EB%A7%8C%EB%93%A0_%EB%92%A4_%EB%B0%94%EB%80%90_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%B2%B4%EC%A4%91%EC%9D%84_%EB%AA%A8%EB%A6%84_PR62_kangkiwi.md)
- [답변을 기다리는 중에 자녀를 바꾸면 이전 자녀의 답이 보이고, 탭을 옮기면 대화가 사라짐](troubleshooting/chatbot/2026-12-01_%EB%8B%B5%EB%B3%80%EC%9D%84_%EA%B8%B0%EB%8B%A4%EB%A6%AC%EB%8A%94_%EC%A4%91%EC%97%90_%EC%9E%90%EB%85%80%EB%A5%BC_%EB%B0%94%EA%BE%B8%EB%A9%B4_%EC%9D%B4%EC%A0%84_%EC%9E%90%EB%85%80%EC%9D%98_%EB%8B%B5%EC%9D%B4_%EB%B3%B4%EC%9D%B4%EA%B3%A0_%ED%83%AD%EC%9D%84_%EC%98%AE%EA%B8%B0%EB%A9%B4_%EB%8C%80_PR61_soooni1229-art.md)
- [로그아웃 후 뒤로가기 하면 기존 화면이 보임](troubleshooting/chatbot/2026-12-01_%EB%A1%9C%EA%B7%B8%EC%95%84%EC%9B%83_%ED%9B%84_%EB%92%A4%EB%A1%9C%EA%B0%80%EA%B8%B0_%ED%95%98%EB%A9%B4_%EA%B8%B0%EC%A1%B4_%ED%99%94%EB%A9%B4%EC%9D%B4_%EB%B3%B4%EC%9E%84_PR61_soooni1229-art.md)
- [앞 대화를 기억하지 못함](troubleshooting/chatbot/2026-12-01_%EC%95%9E_%EB%8C%80%ED%99%94%EB%A5%BC_%EA%B8%B0%EC%96%B5%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%A8_PR55_kangkiwi.md)
- [응급이 아닌데 응급 안내가 나가거나, 응급을 놓침](troubleshooting/chatbot/2026-12-01_%EC%9D%91%EA%B8%89%EC%9D%B4_%EC%95%84%EB%8B%8C%EB%8D%B0_%EC%9D%91%EA%B8%89_%EC%95%88%EB%82%B4%EA%B0%80_%EB%82%98%EA%B0%80%EA%B1%B0%EB%82%98_%EC%9D%91%EA%B8%89%EC%9D%84_%EB%86%93%EC%B9%A8_PR57_kangkiwi.md)
- ["약 먹고 입술이 부었어요"를 응급으로 잡을 때와 못 잡을 때가 있음](troubleshooting/chatbot/2026-12-02_%EC%95%BD_%EB%A8%B9%EA%B3%A0_%EC%9E%85%EC%88%A0%EC%9D%B4_%EB%B6%80%EC%97%88%EC%96%B4%EC%9A%94_%EB%A5%BC_%EC%9D%91%EA%B8%89%EC%9C%BC%EB%A1%9C_%EC%9E%A1%EC%9D%84_%EB%95%8C%EC%99%80_%EB%AA%BB_%EC%9E%A1%EC%9D%84_%EB%95%8C%EA%B0%80_%EC%9E%88%EC%9D%8C_PR73_kangkiwi.md)
- ["약을 2배로 먹였어요"에 응급 안내가 없음](troubleshooting/chatbot/2026-12-02_%EC%95%BD%EC%9D%84_2%EB%B0%B0%EB%A1%9C_%EB%A8%B9%EC%98%80%EC%96%B4%EC%9A%94_%EC%97%90_%EC%9D%91%EA%B8%89_%EC%95%88%EB%82%B4%EA%B0%80_%EC%97%86%EC%9D%8C_PR75_kangkiwi.md)
- [챗봇이 가장 최근 처방 하나만 참고함](troubleshooting/chatbot/2026-12-02_%EC%B1%97%EB%B4%87%EC%9D%B4_%EA%B0%80%EC%9E%A5_%EC%B5%9C%EA%B7%BC_%EC%B2%98%EB%B0%A9_%ED%95%98%EB%82%98%EB%A7%8C_%EC%B0%B8%EA%B3%A0%ED%95%A8_PR76_soooni1229-art.md)
- [평가 점수가 100%로 포화됨](troubleshooting/chatbot/2026-12-02_%ED%8F%89%EA%B0%80_%EC%A0%90%EC%88%98%EA%B0%80_100_%EB%A1%9C_%ED%8F%AC%ED%99%94%EB%90%A8_PR67_kangkiwi.md)
- [응급 안내 뒤 이어지는 질문에도 같은 119 문구만 반복됨](troubleshooting/chatbot/2026-12-03_%EC%9D%91%EA%B8%89_%EC%95%88%EB%82%B4_%EB%92%A4_%EC%9D%B4%EC%96%B4%EC%A7%80%EB%8A%94_%EC%A7%88%EB%AC%B8%EC%97%90%EB%8F%84_%EA%B0%99%EC%9D%80_119_%EB%AC%B8%EA%B5%AC%EB%A7%8C_%EB%B0%98%EB%B3%B5%EB%90%A8_PR81_kangkiwi.md)
- [지난 용량을 거절하면서 "말씀하신 5mL"를 다시 말하고, 로션에 "복용 기간"을 씀](troubleshooting/chatbot/2026-12-03_%EC%A7%80%EB%82%9C_%EC%9A%A9%EB%9F%89%EC%9D%84_%EA%B1%B0%EC%A0%88%ED%95%98%EB%A9%B4%EC%84%9C_%EB%A7%90%EC%94%80%ED%95%98%EC%8B%A0_5mL_%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%A7%90%ED%95%98%EA%B3%A0_%EB%A1%9C%EC%85%98%EC%97%90_%EB%B3%B5%EC%9A%A9_%EA%B8%B0%EA%B0%84_%EC%9D%84_PR94_kangkiwi.md)
- [흡입기를 처방받은 아이의 "쌕쌕거리는데 벤토린 또 써도 돼요?"에 고정 119 문구만 나감](troubleshooting/chatbot/2026-12-03_%ED%9D%A1%EC%9E%85%EA%B8%B0%EB%A5%BC_%EC%B2%98%EB%B0%A9%EB%B0%9B%EC%9D%80_%EC%95%84%EC%9D%B4%EC%9D%98_%EC%8C%95%EC%8C%95%EA%B1%B0%EB%A6%AC%EB%8A%94%EB%8D%B0_%EB%B2%A4%ED%86%A0%EB%A6%B0_%EB%98%90_%EC%8D%A8%EB%8F%84_%EB%8F%BC%EC%9A%94_%EC%97%90_%EA%B3%A0%EC%A0%95_119_PR94_kangkiwi.md)
- [문단 임베딩 반복 생성으로 검색이 느려짐](troubleshooting/chatbot/2026-12-09_%EB%AC%B8%EB%8B%A8_%EC%9E%84%EB%B2%A0%EB%94%A9_%EB%B0%98%EB%B3%B5_%EC%83%9D%EC%84%B1%EC%9C%BC%EB%A1%9C_%EA%B2%80%EC%83%89%EC%9D%B4_%EB%8A%90%EB%A0%A4%EC%A7%90_PR131_soooni1229-art.md)
- [임베딩 검색에서 질문에 직접 답하지 못하는 문단이 반환됨](troubleshooting/chatbot/2026-12-09_%EC%9E%84%EB%B2%A0%EB%94%A9_%EA%B2%80%EC%83%89%EC%97%90%EC%84%9C_%EC%A7%88%EB%AC%B8%EC%97%90_%EC%A7%81%EC%A0%91_%EB%8B%B5%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%98%EB%8A%94_%EB%AC%B8%EB%8B%A8%EC%9D%B4_%EB%B0%98%ED%99%98%EB%90%A8_PR131_soooni1229-art.md)
- [임베딩 모델 실행 중 Bus Error 발생](troubleshooting/chatbot/2026-12-09_%EC%9E%84%EB%B2%A0%EB%94%A9_%EB%AA%A8%EB%8D%B8_%EC%8B%A4%ED%96%89_%EC%A4%91_Bus_Error_%EB%B0%9C%EC%83%9D_PR131_soooni1229-art.md)
- ["ㅇㅋ", "네 감사해요~" 같은 맞장구에 문단이 붙고 "도와줄 수 없어요"로 답할 수 있음](troubleshooting/chatbot/2026-12-14_%E3%85%87%E3%85%8B_%EB%84%A4_%EA%B0%90%EC%82%AC%ED%95%B4%EC%9A%94_%EA%B0%99%EC%9D%80_%EB%A7%9E%EC%9E%A5%EA%B5%AC%EC%97%90_%EB%AC%B8%EB%8B%A8%EC%9D%B4_%EB%B6%99%EA%B3%A0_%EB%8F%84%EC%99%80%EC%A4%84_%EC%88%98_%EC%97%86%EC%96%B4%EC%9A%94_%EB%A1%9C_%EB%8B%B5%ED%95%A0_%EC%88%98_PR167_kangkiwi.md)
- [처방에 코드가 없을 때 챗봇이 병명으로 찾은 질병관리청 문서를 빼기 조건 없이 인용함 ('충치'에 가글·아말감 문장)](troubleshooting/chatbot/2026-12-14_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%BD%94%EB%93%9C%EA%B0%80_%EC%97%86%EC%9D%84_%EB%95%8C_%EC%B1%97%EB%B4%87%EC%9D%B4_%EB%B3%91%EB%AA%85%EC%9C%BC%EB%A1%9C_%EC%B0%BE%EC%9D%80_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EB%B9%BC%EA%B8%B0_%EC%A1%B0%EA%B1%B4_%EC%97%86_PR168_thgPwls98.md)
- [챗봇 max_tokens가 가이드 권장보다 큼 (800)](troubleshooting/chatbot/2026-12-15_%EC%B1%97%EB%B4%87_max_tokens%EA%B0%80_%EA%B0%80%EC%9D%B4%EB%93%9C_%EA%B6%8C%EC%9E%A5%EB%B3%B4%EB%8B%A4_%ED%81%BC_800_PR176_kangkiwi.md)
- [챗봇 병명 찾기가 약봉투 가이드와 다른 문서를 봄 ('열성경련' → 발열, '접촉성 피부염' → 자극접촉피부염, 9세 '크루프' → 크루프)](troubleshooting/chatbot/2026-12-15_%EC%B1%97%EB%B4%87_%EB%B3%91%EB%AA%85_%EC%B0%BE%EA%B8%B0%EA%B0%80_%EC%95%BD%EB%B4%89%ED%88%AC_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%99%80_%EB%8B%A4%EB%A5%B8_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EB%B4%84_%EC%97%B4%EC%84%B1%EA%B2%BD%EB%A0%A8_%EB%B0%9C%EC%97%B4_%EC%A0%91%EC%B4%89%EC%84%B1_%ED%94%BC%EB%B6%80_PR181_kangkiwi.md)
- [챗봇 참고 문단에 식약처 금기가 없음 (목록이 통째로 버려짐)](troubleshooting/chatbot/2026-12-15_%EC%B1%97%EB%B4%87_%EC%B0%B8%EA%B3%A0_%EB%AC%B8%EB%8B%A8%EC%97%90_%EC%8B%9D%EC%95%BD%EC%B2%98_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%97%86%EC%9D%8C_%EB%AA%A9%EB%A1%9D%EC%9D%B4_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EB%B2%84%EB%A0%A4%EC%A7%90_PR176_kangkiwi.md)
- [검색 평가 1등(Kiwi + e5)이 오타 섞인 새 질문에서 1등이 아님 (처음 질문에 맞춘 결과)](troubleshooting/chatbot/2026-12-17_%EA%B2%80%EC%83%89_%ED%8F%89%EA%B0%80_1%EB%93%B1_Kiwi_e5_%EC%9D%B4_%EC%98%A4%ED%83%80_%EC%84%9E%EC%9D%B8_%EC%83%88_%EC%A7%88%EB%AC%B8%EC%97%90%EC%84%9C_1%EB%93%B1%EC%9D%B4_%EC%95%84%EB%8B%98_%EC%B2%98%EC%9D%8C_PR199_kangkiwi.md)
- [정답 없는 질문에도 질병관리청 원문 인용이 붙음 (공기청정기 브랜드에 침구 관리 문단, 인두염 전염 기간에 예방 문장)](troubleshooting/chatbot/2026-12-22_%EC%A0%95%EB%8B%B5_%EC%97%86%EB%8A%94_%EC%A7%88%EB%AC%B8%EC%97%90%EB%8F%84_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EC%9B%90%EB%AC%B8_%EC%9D%B8%EC%9A%A9%EC%9D%B4_%EB%B6%99%EC%9D%8C_%EA%B3%B5%EA%B8%B0%EC%B2%AD%EC%A0%95%EA%B8%B0_%EB%B8%8C%EB%9E%9C%EB%93%9C%EC%97%90_%EC%B9%A8%EA%B5%AC_%EA%B4%80_PR221_kangkiwi.md)
- [가이드가 없을 때 부보호자에게도 챗봇이 "처방전을 등록하고 가이드를 생성해 주세요"라고 안내함](troubleshooting/chatbot/2026-12-23_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EC%97%86%EC%9D%84_%EB%95%8C_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90%EC%97%90%EA%B2%8C%EB%8F%84_%EC%B1%97%EB%B4%87%EC%9D%B4_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%9D%84_%EB%93%B1%EB%A1%9D%ED%95%98%EA%B3%A0_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EC%83%9D%EC%84%B1%ED%95%B4_%EC%A3%BC_PR256_kangkiwi.md)
- [복용이 끝난 처방의 약을 챗봇이 지금 먹이는 약처럼 안내함](troubleshooting/chatbot/2026-12-23_%EB%B3%B5%EC%9A%A9%EC%9D%B4_%EB%81%9D%EB%82%9C_%EC%B2%98%EB%B0%A9%EC%9D%98_%EC%95%BD%EC%9D%84_%EC%B1%97%EB%B4%87%EC%9D%B4_%EC%A7%80%EA%B8%88_%EB%A8%B9%EC%9D%B4%EB%8A%94_%EC%95%BD%EC%B2%98%EB%9F%BC_%EC%95%88%EB%82%B4%ED%95%A8_PR239_kangkiwi.md)
- [생후 2개월 아기의 38도 열, 피 섞인 변, 하루 종일 안 보는 소변을 말해도 챗봇이 진료 안내를 보장하지 않음](troubleshooting/chatbot/2026-12-23_%EC%83%9D%ED%9B%84_2%EA%B0%9C%EC%9B%94_%EC%95%84%EA%B8%B0%EC%9D%98_38%EB%8F%84_%EC%97%B4_%ED%94%BC_%EC%84%9E%EC%9D%B8_%EB%B3%80_%ED%95%98%EB%A3%A8_%EC%A2%85%EC%9D%BC_%EC%95%88_%EB%B3%B4%EB%8A%94_%EC%86%8C%EB%B3%80%EC%9D%84_%EB%A7%90%ED%95%B4%EB%8F%84_PR251_kangkiwi.md)
- [설사 중 등원 질문에 위장관염이 어떤 병인지 소개하는 요약문이 원문으로 붙음 (#221에서 남은 문제)](troubleshooting/chatbot/2026-12-23_%EC%84%A4%EC%82%AC_%EC%A4%91_%EB%93%B1%EC%9B%90_%EC%A7%88%EB%AC%B8%EC%97%90_%EC%9C%84%EC%9E%A5%EA%B4%80%EC%97%BC%EC%9D%B4_%EC%96%B4%EB%96%A4_%EB%B3%91%EC%9D%B8%EC%A7%80_%EC%86%8C%EA%B0%9C%ED%95%98%EB%8A%94_%EC%9A%94%EC%95%BD%EB%AC%B8%EC%9D%B4_%EC%9B%90%EB%AC%B8%EC%9C%BC%EB%A1%9C_%EB%B6%99%EC%9D%8C_PR256_kangkiwi.md)
- ["오늘 며칠이야?"에 챗봇이 답하지 못함](troubleshooting/chatbot/2026-12-23_%EC%98%A4%EB%8A%98_%EB%A9%B0%EC%B9%A0%EC%9D%B4%EC%95%BC_%EC%97%90_%EC%B1%97%EB%B4%87%EC%9D%B4_%EB%8B%B5%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%A8_PR239_kangkiwi.md)
- [쥐약을 먹었다고 하면 약 과다복용으로 안내하고, 락스는 응급으로도 잡지 못함](troubleshooting/chatbot/2026-12-23_%EC%A5%90%EC%95%BD%EC%9D%84_%EB%A8%B9%EC%97%88%EB%8B%A4%EA%B3%A0_%ED%95%98%EB%A9%B4_%EC%95%BD_%EA%B3%BC%EB%8B%A4%EB%B3%B5%EC%9A%A9%EC%9C%BC%EB%A1%9C_%EC%95%88%EB%82%B4%ED%95%98%EA%B3%A0_%EB%9D%BD%EC%8A%A4%EB%8A%94_%EC%9D%91%EA%B8%89%EC%9C%BC%EB%A1%9C%EB%8F%84_%EC%9E%A1%EC%A7%80_%EB%AA%BB%ED%95%A8_PR239_kangkiwi.md)
- [질문하기 전 챗봇 화면을 위로 올려도 저절로 맨 아래로 내려감](troubleshooting/chatbot/2026-12-23_%EC%A7%88%EB%AC%B8%ED%95%98%EA%B8%B0_%EC%A0%84_%EC%B1%97%EB%B4%87_%ED%99%94%EB%A9%B4%EC%9D%84_%EC%9C%84%EB%A1%9C_%EC%98%AC%EB%A0%A4%EB%8F%84_%EC%A0%80%EC%A0%88%EB%A1%9C_%EB%A7%A8_%EC%95%84%EB%9E%98%EB%A1%9C_%EB%82%B4%EB%A0%A4%EA%B0%90_PR256_kangkiwi.md)
- [집에서 쓰는 약과 겹치는 성분을 물으면 챗봇이 '확인이 끝난 내용이 없다'고 답함](troubleshooting/chatbot/2026-12-23_%EC%A7%91%EC%97%90%EC%84%9C_%EC%93%B0%EB%8A%94_%EC%95%BD%EA%B3%BC_%EA%B2%B9%EC%B9%98%EB%8A%94_%EC%84%B1%EB%B6%84%EC%9D%84_%EB%AC%BC%EC%9C%BC%EB%A9%B4_%EC%B1%97%EB%B4%87%EC%9D%B4_%ED%99%95%EC%9D%B8%EC%9D%B4_%EB%81%9D%EB%82%9C_%EB%82%B4%EC%9A%A9%EC%9D%B4_%EC%97%86%EB%8B%A4_%EA%B3%A0_PR241_JR1121-oss.md)
- [챗봇 답에 출처가 글자로만 나와 원문을 볼 수 없음](troubleshooting/chatbot/2026-12-23_%EC%B1%97%EB%B4%87_%EB%8B%B5%EC%97%90_%EC%B6%9C%EC%B2%98%EA%B0%80_%EA%B8%80%EC%9E%90%EB%A1%9C%EB%A7%8C_%EB%82%98%EC%99%80_%EC%9B%90%EB%AC%B8%EC%9D%84_%EB%B3%BC_%EC%88%98_%EC%97%86%EC%9D%8C_PR250_kangkiwi.md)
- [챗봇에 '죽고 싶다'고 적어도 정해진 안내가 없음](troubleshooting/chatbot/2026-12-23_%EC%B1%97%EB%B4%87%EC%97%90_%EC%A3%BD%EA%B3%A0_%EC%8B%B6%EB%8B%A4_%EA%B3%A0_%EC%A0%81%EC%96%B4%EB%8F%84_%EC%A0%95%ED%95%B4%EC%A7%84_%EC%95%88%EB%82%B4%EA%B0%80_%EC%97%86%EC%9D%8C_PR238_JR1121-oss.md)
- [함께 돌보는 부보호자가 챗봇에 물으면 "처방전을 찾을 수 없어요"가 나옴](troubleshooting/chatbot/2026-12-23_%ED%95%A8%EA%BB%98_%EB%8F%8C%EB%B3%B4%EB%8A%94_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_%EC%B1%97%EB%B4%87%EC%97%90_%EB%AC%BC%EC%9C%BC%EB%A9%B4_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%9D%84_%EC%B0%BE%EC%9D%84_%EC%88%98_%EC%97%86%EC%96%B4%EC%9A%94_%EA%B0%80_%EB%82%98%EC%98%B4_PR255_kangkiwi.md)

## 7. 화면·데이터 흐름


- [수정창이 열린 채로 가이드를 생성하거나, 약이 0개인데 가이드를 생성할 수 있음](troubleshooting/frontend/2026-11-23_%EC%88%98%EC%A0%95%EC%B0%BD%EC%9D%B4_%EC%97%B4%EB%A6%B0_%EC%B1%84%EB%A1%9C_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EC%83%9D%EC%84%B1%ED%95%98%EA%B1%B0%EB%82%98_%EC%95%BD%EC%9D%B4_0%EA%B0%9C%EC%9D%B8%EB%8D%B0_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EC%83%9D%EC%84%B1%ED%95%A0_%EC%88%98_%EC%9E%88_PR6_egod8514-hash.md)
- [홈 '오늘 먹을 약'에 아침이 여러 번 나옴](troubleshooting/frontend/2026-11-25_%ED%99%88_%EC%98%A4%EB%8A%98_%EB%A8%B9%EC%9D%84_%EC%95%BD_%EC%97%90_%EC%95%84%EC%B9%A8%EC%9D%B4_%EC%97%AC%EB%9F%AC_%EB%B2%88_%EB%82%98%EC%98%B4_PR30_thgPwls98.md)
- [복용 기간이 '3일일'로 표시됨](troubleshooting/frontend/2026-11-26_%EB%B3%B5%EC%9A%A9_%EA%B8%B0%EA%B0%84%EC%9D%B4_3%EC%9D%BC%EC%9D%BC_%EB%A1%9C_%ED%91%9C%EC%8B%9C%EB%90%A8_PR33_thgPwls98.md)
- [새로고침하면 복약 체크가 사라짐](troubleshooting/frontend/2026-11-26_%EC%83%88%EB%A1%9C%EA%B3%A0%EC%B9%A8%ED%95%98%EB%A9%B4_%EB%B3%B5%EC%95%BD_%EC%B2%B4%ED%81%AC%EA%B0%80_%EC%82%AC%EB%9D%BC%EC%A7%90_PR38_egod8514-hash.md)
- [앱 안 브라우저에서 가이드 버튼이 눌리지 않는 것처럼 보임](troubleshooting/frontend/2026-11-26_%EC%95%B1_%EC%95%88_%EB%B8%8C%EB%9D%BC%EC%9A%B0%EC%A0%80%EC%97%90%EC%84%9C_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%B2%84%ED%8A%BC%EC%9D%B4_%EB%88%8C%EB%A6%AC%EC%A7%80_%EC%95%8A%EB%8A%94_%EA%B2%83%EC%B2%98%EB%9F%BC_%EB%B3%B4%EC%9E%84_PR33_thgPwls98.md)
- [필요시 약은 기간이 없어 처방을 확정할 수 없음](troubleshooting/frontend/2026-11-26_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD%EC%9D%80_%EA%B8%B0%EA%B0%84%EC%9D%B4_%EC%97%86%EC%96%B4_%EC%B2%98%EB%B0%A9%EC%9D%84_%ED%99%95%EC%A0%95%ED%95%A0_%EC%88%98_%EC%97%86%EC%9D%8C_PR33_thgPwls98.md)
- [가이드 생성 중 뒤로 가기, 완료된 처방 재진입, 409 오류 처리](troubleshooting/frontend/2026-11-27_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%83%9D%EC%84%B1_%EC%A4%91_%EB%92%A4%EB%A1%9C_%EA%B0%80%EA%B8%B0_%EC%99%84%EB%A3%8C%EB%90%9C_%EC%B2%98%EB%B0%A9_%EC%9E%AC%EC%A7%84%EC%9E%85_409_%EC%98%A4%EB%A5%98_%EC%B2%98%EB%A6%AC_PR42_soooni1229-art.md)
- [같은 날 같은 병원에서 받은 처방이 기록에서 사라지고, 같은 약 체크가 함께 바뀜](troubleshooting/frontend/2026-11-30_%EA%B0%99%EC%9D%80_%EB%82%A0_%EA%B0%99%EC%9D%80_%EB%B3%91%EC%9B%90%EC%97%90%EC%84%9C_%EB%B0%9B%EC%9D%80_%EC%B2%98%EB%B0%A9%EC%9D%B4_%EA%B8%B0%EB%A1%9D%EC%97%90%EC%84%9C_%EC%82%AC%EB%9D%BC%EC%A7%80%EA%B3%A0_%EA%B0%99%EC%9D%80_%EC%95%BD_%EC%B2%B4%ED%81%AC%EA%B0%80_%ED%95%A8%EA%BB%98_PR49_thgPwls98.md)
- [날짜 붙여넣기·덮어쓰기 오류, 비동기 응답 때문에 이전 데이터가 섞임](troubleshooting/frontend/2026-12-02_%EB%82%A0%EC%A7%9C_%EB%B6%99%EC%97%AC%EB%84%A3%EA%B8%B0_%EB%8D%AE%EC%96%B4%EC%93%B0%EA%B8%B0_%EC%98%A4%EB%A5%98_%EB%B9%84%EB%8F%99%EA%B8%B0_%EC%9D%91%EB%8B%B5_%EB%95%8C%EB%AC%B8%EC%97%90_%EC%9D%B4%EC%A0%84_%EB%8D%B0%EC%9D%B4%ED%84%B0%EA%B0%80_%EC%84%9E%EC%9E%84_PR70_egod8514-hash.md)
- [처방 원본 사진이 계속 남음 (개인정보)](troubleshooting/frontend/2026-12-03_%EC%B2%98%EB%B0%A9_%EC%9B%90%EB%B3%B8_%EC%82%AC%EC%A7%84%EC%9D%B4_%EA%B3%84%EC%86%8D_%EB%82%A8%EC%9D%8C_%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4_PR84_egod8514-hash.md)
- [확정 화면에서 새로고침하면 중복 처방 검사가 통과되어 복약 일정이 두 배로 생김](troubleshooting/frontend/2026-12-04_%ED%99%95%EC%A0%95_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%83%88%EB%A1%9C%EA%B3%A0%EC%B9%A8%ED%95%98%EB%A9%B4_%EC%A4%91%EB%B3%B5_%EC%B2%98%EB%B0%A9_%EA%B2%80%EC%82%AC%EA%B0%80_%ED%86%B5%EA%B3%BC%EB%90%98%EC%96%B4_%EB%B3%B5%EC%95%BD_%EC%9D%BC%EC%A0%95%EC%9D%B4_%EB%91%90_%EB%B0%B0%EB%A1%9C_PR95_egod8514-hash.md)
- [1회 용량·투약 방법이 처방에 없는 약도 투약의뢰서에 넣을 수 있었음](troubleshooting/frontend/2026-12-07_1%ED%9A%8C_%EC%9A%A9%EB%9F%89_%ED%88%AC%EC%95%BD_%EB%B0%A9%EB%B2%95%EC%9D%B4_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%97%86%EB%8A%94_%EC%95%BD%EB%8F%84_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EC%97%90_%EB%84%A3%EC%9D%84_%EC%88%98_%EC%9E%88%EC%97%88%EC%9D%8C_PR114_egod8514-hash.md)
- [가이드를 만든 처방은 투약의뢰서 칸 채우기가 409로 막힘](troubleshooting/frontend/2026-12-07_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EB%A7%8C%EB%93%A0_%EC%B2%98%EB%B0%A9%EC%9D%80_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EC%B9%B8_%EC%B1%84%EC%9A%B0%EA%B8%B0%EA%B0%80_409%EB%A1%9C_%EB%A7%89%ED%9E%98_PR114_egod8514-hash.md)
- [같은 아이·날짜·약·먹는 때의 투약의뢰서를 여러 번 만들 수 있었음](troubleshooting/frontend/2026-12-07_%EA%B0%99%EC%9D%80_%EC%95%84%EC%9D%B4_%EB%82%A0%EC%A7%9C_%EC%95%BD_%EB%A8%B9%EB%8A%94_%EB%95%8C%EC%9D%98_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EB%A5%BC_%EC%97%AC%EB%9F%AC_%EB%B2%88_%EB%A7%8C%EB%93%A4_%EC%88%98_%EC%9E%88%EC%97%88%EC%9D%8C_PR114_egod8514-hash.md)
- [투약의뢰서 공유 링크를 로그인하지 않은 교사가 열면 로그인 화면으로 넘어감](troubleshooting/frontend/2026-12-07_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EA%B3%B5%EC%9C%A0_%EB%A7%81%ED%81%AC%EB%A5%BC_%EB%A1%9C%EA%B7%B8%EC%9D%B8%ED%95%98%EC%A7%80_%EC%95%8A%EC%9D%80_%EA%B5%90%EC%82%AC%EA%B0%80_%EC%97%B4%EB%A9%B4_%EB%A1%9C%EA%B7%B8%EC%9D%B8_%ED%99%94%EB%A9%B4%EC%9C%BC%EB%A1%9C_%EB%84%98%EC%96%B4%EA%B0%90_PR114_egod8514-hash.md)
- [투약의뢰서 작성 중 아이를 바꾸면 이전 아이의 선택·입력이 남음](troubleshooting/frontend/2026-12-07_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EC%9E%91%EC%84%B1_%EC%A4%91_%EC%95%84%EC%9D%B4%EB%A5%BC_%EB%B0%94%EA%BE%B8%EB%A9%B4_%EC%9D%B4%EC%A0%84_%EC%95%84%EC%9D%B4%EC%9D%98_%EC%84%A0%ED%83%9D_%EC%9E%85%EB%A0%A5%EC%9D%B4_%EB%82%A8%EC%9D%8C_PR114_egod8514-hash.md)
- [홈 '오늘 먹을 약'의 처방 정보(날짜·병명·병원·며칠째)가 모바일에서 말줄임으로 잘림](troubleshooting/frontend/2026-12-07_%ED%99%88_%EC%98%A4%EB%8A%98_%EB%A8%B9%EC%9D%84_%EC%95%BD_%EC%9D%98_%EC%B2%98%EB%B0%A9_%EC%A0%95%EB%B3%B4_%EB%82%A0%EC%A7%9C_%EB%B3%91%EB%AA%85_%EB%B3%91%EC%9B%90_%EB%A9%B0%EC%B9%A0%EC%A7%B8_%EA%B0%80_%EB%AA%A8%EB%B0%94%EC%9D%BC%EC%97%90%EC%84%9C_%EB%A7%90%EC%A4%84%EC%9E%84_PR114_egod8514-hash.md)
- [결과를 받았거나 링크 기간이 지난 투약의뢰서도 공유 링크를 다시 만들 수 있었음](troubleshooting/frontend/2026-12-08_%EA%B2%B0%EA%B3%BC%EB%A5%BC_%EB%B0%9B%EC%95%98%EA%B1%B0%EB%82%98_%EB%A7%81%ED%81%AC_%EA%B8%B0%EA%B0%84%EC%9D%B4_%EC%A7%80%EB%82%9C_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EB%8F%84_%EA%B3%B5%EC%9C%A0_%EB%A7%81%ED%81%AC%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%A7%8C%EB%93%A4_%EC%88%98_%EC%9E%88_PR124_egod8514-hash.md)
- [교사 공유 화면 응답이 캐시되거나 공유 페이지가 검색에 잡힐 수 있었음](troubleshooting/frontend/2026-12-08_%EA%B5%90%EC%82%AC_%EA%B3%B5%EC%9C%A0_%ED%99%94%EB%A9%B4_%EC%9D%91%EB%8B%B5%EC%9D%B4_%EC%BA%90%EC%8B%9C%EB%90%98%EA%B1%B0%EB%82%98_%EA%B3%B5%EC%9C%A0_%ED%8E%98%EC%9D%B4%EC%A7%80%EA%B0%80_%EA%B2%80%EC%83%89%EC%97%90_%EC%9E%A1%ED%9E%90_%EC%88%98_%EC%9E%88%EC%97%88%EC%9D%8C_PR124_egod8514-hash.md)
- [교사 화면에서 일부 투약 ↔ 투약 완료를 바꾸면 이전 상태의 용량·사유가 남아 저장됨](troubleshooting/frontend/2026-12-08_%EA%B5%90%EC%82%AC_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%9D%BC%EB%B6%80_%ED%88%AC%EC%95%BD_%ED%88%AC%EC%95%BD_%EC%99%84%EB%A3%8C%EB%A5%BC_%EB%B0%94%EA%BE%B8%EB%A9%B4_%EC%9D%B4%EC%A0%84_%EC%83%81%ED%83%9C%EC%9D%98_%EC%9A%A9%EB%9F%89_%EC%82%AC%EC%9C%A0%EA%B0%80_%EB%82%A8%EC%95%84_PR124_egod8514-hash.md)
- [부보호자 화면에도 투약의뢰서 작성 버튼·어린이집 투약 카드가 보였음](troubleshooting/frontend/2026-12-08_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90_%ED%99%94%EB%A9%B4%EC%97%90%EB%8F%84_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EC%9E%91%EC%84%B1_%EB%B2%84%ED%8A%BC_%EC%96%B4%EB%A6%B0%EC%9D%B4%EC%A7%91_%ED%88%AC%EC%95%BD_%EC%B9%B4%EB%93%9C%EA%B0%80_%EB%B3%B4%EC%98%80%EC%9D%8C_PR124_egod8514-hash.md)
- [오늘 먹을 약이 없으면 앞으로 먹을 처방이 있어도 투약의뢰서를 만들 수 없었음](troubleshooting/frontend/2026-12-08_%EC%98%A4%EB%8A%98_%EB%A8%B9%EC%9D%84_%EC%95%BD%EC%9D%B4_%EC%97%86%EC%9C%BC%EB%A9%B4_%EC%95%9E%EC%9C%BC%EB%A1%9C_%EB%A8%B9%EC%9D%84_%EC%B2%98%EB%B0%A9%EC%9D%B4_%EC%9E%88%EC%96%B4%EB%8F%84_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EB%A5%BC_%EB%A7%8C%EB%93%A4_%EC%88%98_%EC%97%86%EC%97%88_PR124_egod8514-hash.md)
- [이전 투약의뢰서를 20개까지만 볼 수 있었고, 같은 날 중복 확인도 그 20개 안에서만 했음](troubleshooting/frontend/2026-12-08_%EC%9D%B4%EC%A0%84_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EB%A5%BC_20%EA%B0%9C%EA%B9%8C%EC%A7%80%EB%A7%8C_%EB%B3%BC_%EC%88%98_%EC%9E%88%EC%97%88%EA%B3%A0_%EA%B0%99%EC%9D%80_%EB%82%A0_%EC%A4%91%EB%B3%B5_%ED%99%95%EC%9D%B8%EB%8F%84_%EA%B7%B8_20%EA%B0%9C_PR124_egod8514-hash.md)
- [잘못 보낸 투약의뢰서 링크를 재발급 없이 막을 방법이 없었음](troubleshooting/frontend/2026-12-08_%EC%9E%98%EB%AA%BB_%EB%B3%B4%EB%82%B8_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EB%A7%81%ED%81%AC%EB%A5%BC_%EC%9E%AC%EB%B0%9C%EA%B8%89_%EC%97%86%EC%9D%B4_%EB%A7%89%EC%9D%84_%EB%B0%A9%EB%B2%95%EC%9D%B4_%EC%97%86%EC%97%88%EC%9D%8C_PR124_egod8514-hash.md)
- [재발급과 결과 제출이 겹치면 이전 링크로 결과가 저장되거나, 확인된 의뢰서의 링크가 바뀔 수 있었음](troubleshooting/frontend/2026-12-08_%EC%9E%AC%EB%B0%9C%EA%B8%89%EA%B3%BC_%EA%B2%B0%EA%B3%BC_%EC%A0%9C%EC%B6%9C%EC%9D%B4_%EA%B2%B9%EC%B9%98%EB%A9%B4_%EC%9D%B4%EC%A0%84_%EB%A7%81%ED%81%AC%EB%A1%9C_%EA%B2%B0%EA%B3%BC%EA%B0%80_%EC%A0%80%EC%9E%A5%EB%90%98%EA%B1%B0%EB%82%98_%ED%99%95%EC%9D%B8%EB%90%9C_%EC%9D%98%EB%A2%B0%EC%84%9C%EC%9D%98_PR124_egod8514-hash.md)
- [투약의뢰서 상태 표시가 홈·상세에서 달랐고, 링크 기간이 지난 의뢰서가 확인 대기로 보였음](troubleshooting/frontend/2026-12-08_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EC%83%81%ED%83%9C_%ED%91%9C%EC%8B%9C%EA%B0%80_%ED%99%88_%EC%83%81%EC%84%B8%EC%97%90%EC%84%9C_%EB%8B%AC%EB%9E%90%EA%B3%A0_%EB%A7%81%ED%81%AC_%EA%B8%B0%EA%B0%84%EC%9D%B4_%EC%A7%80%EB%82%9C_%EC%9D%98%EB%A2%B0%EC%84%9C%EA%B0%80_%ED%99%95%EC%9D%B8_PR124_egod8514-hash.md)
- [투약의뢰서·투약확인서 서명칸에 한 획을 그으면 서명이 지워짐](troubleshooting/frontend/2026-12-08_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%ED%88%AC%EC%95%BD%ED%99%95%EC%9D%B8%EC%84%9C_%EC%84%9C%EB%AA%85%EC%B9%B8%EC%97%90_%ED%95%9C_%ED%9A%8D%EC%9D%84_%EA%B7%B8%EC%9C%BC%EB%A9%B4_%EC%84%9C%EB%AA%85%EC%9D%B4_%EC%A7%80%EC%9B%8C%EC%A7%90_PR124_egod8514-hash.md)
- [투약의뢰서를 보낸 뒤 공유 토큰 원문이 브라우저 이동 기록(`history.state`)에 남음](troubleshooting/frontend/2026-12-08_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EB%A5%BC_%EB%B3%B4%EB%82%B8_%EB%92%A4_%EA%B3%B5%EC%9C%A0_%ED%86%A0%ED%81%B0_%EC%9B%90%EB%AC%B8%EC%9D%B4_%EB%B8%8C%EB%9D%BC%EC%9A%B0%EC%A0%80_%EC%9D%B4%EB%8F%99_%EA%B8%B0%EB%A1%9D_history.s_PR124_egod8514-hash.md)
- [투약일 전에도 교사가 투약 결과를 보낼 수 있었고, 지금보다 늦은 투약 시간도 받았음](troubleshooting/frontend/2026-12-08_%ED%88%AC%EC%95%BD%EC%9D%BC_%EC%A0%84%EC%97%90%EB%8F%84_%EA%B5%90%EC%82%AC%EA%B0%80_%ED%88%AC%EC%95%BD_%EA%B2%B0%EA%B3%BC%EB%A5%BC_%EB%B3%B4%EB%82%BC_%EC%88%98_%EC%9E%88%EC%97%88%EA%B3%A0_%EC%A7%80%EA%B8%88%EB%B3%B4%EB%8B%A4_%EB%8A%A6%EC%9D%80_%ED%88%AC%EC%95%BD_%EC%8B%9C%EA%B0%84%EB%8F%84_PR124_egod8514-hash.md)
- [위쪽 아이 선택·알림 창이 바깥을 눌러도 닫히지 않음](troubleshooting/frontend/2026-12-09_%EC%9C%84%EC%AA%BD_%EC%95%84%EC%9D%B4_%EC%84%A0%ED%83%9D_%EC%95%8C%EB%A6%BC_%EC%B0%BD%EC%9D%B4_%EB%B0%94%EA%B9%A5%EC%9D%84_%EB%88%8C%EB%9F%AC%EB%8F%84_%EB%8B%AB%ED%9E%88%EC%A7%80_%EC%95%8A%EC%9D%8C_PR132_JR1121-oss.md)
- [하위 코드가 다른 병인 위 코드의 쉬운 병명·질병관리청 문서를 그대로 받음 (급성 후두개염에 '크룹' 등)](troubleshooting/frontend/2026-12-11_%ED%95%98%EC%9C%84_%EC%BD%94%EB%93%9C%EA%B0%80_%EB%8B%A4%EB%A5%B8_%EB%B3%91%EC%9D%B8_%EC%9C%84_%EC%BD%94%EB%93%9C%EC%9D%98_%EC%89%AC%EC%9A%B4_%EB%B3%91%EB%AA%85_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EA%B7%B8%EB%8C%80%EB%A1%9C_%EB%B0%9B%EC%9D%8C_PR157_thgPwls98.md)
- [쉬운 병명 표에 없는 소아 다빈도 병은 확인 화면 병명 칸이 비어 보호자가 직접 적어야 함 (K219 위-식도역류병 등)](troubleshooting/frontend/2026-12-15_%EC%89%AC%EC%9A%B4_%EB%B3%91%EB%AA%85_%ED%91%9C%EC%97%90_%EC%97%86%EB%8A%94_%EC%86%8C%EC%95%84_%EB%8B%A4%EB%B9%88%EB%8F%84_%EB%B3%91%EC%9D%80_%ED%99%95%EC%9D%B8_%ED%99%94%EB%A9%B4_%EB%B3%91%EB%AA%85_%EC%B9%B8%EC%9D%B4_%EB%B9%84%EC%96%B4_%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_PR177_thgPwls98.md)
- [처방을 확정한 직후 홈 화면에 약효 딱지가 보이지 않음 (새로고침해야 보임)](troubleshooting/frontend/2026-12-16_%EC%B2%98%EB%B0%A9%EC%9D%84_%ED%99%95%EC%A0%95%ED%95%9C_%EC%A7%81%ED%9B%84_%ED%99%88_%ED%99%94%EB%A9%B4%EC%97%90_%EC%95%BD%ED%9A%A8_%EB%94%B1%EC%A7%80%EA%B0%80_%EB%B3%B4%EC%9D%B4%EC%A7%80_%EC%95%8A%EC%9D%8C_%EC%83%88%EB%A1%9C%EA%B3%A0%EC%B9%A8%ED%95%B4%EC%95%BC_%EB%B3%B4%EC%9E%84_PR193_thgPwls98.md)
- [처방전에 약봉투를 더할 때 옮긴 하루 최대 횟수가 약봉투의 `1일 최대 N회`로 채워지지 않고, 다른 값도 알리지 않음](troubleshooting/frontend/2026-12-17_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%97%90_%EC%95%BD%EB%B4%89%ED%88%AC%EB%A5%BC_%EB%8D%94%ED%95%A0_%EB%95%8C_%EC%98%AE%EA%B8%B4_%ED%95%98%EB%A3%A8_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EA%B0%80_%EC%95%BD%EB%B4%89%ED%88%AC%EC%9D%98_1%EC%9D%BC_%EC%B5%9C%EB%8C%80_N%ED%9A%8C_PR200_thgPwls98.md)
- [같은 약이 든 처방이 둘이면 홈 '필요할 때 먹는 약' 카드가 똑같이 두 장 보임](troubleshooting/frontend/2026-12-18_%EA%B0%99%EC%9D%80_%EC%95%BD%EC%9D%B4_%EB%93%A0_%EC%B2%98%EB%B0%A9%EC%9D%B4_%EB%91%98%EC%9D%B4%EB%A9%B4_%ED%99%88_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C_%EB%A8%B9%EB%8A%94_%EC%95%BD_%EC%B9%B4%EB%93%9C%EA%B0%80_%EB%98%91%EA%B0%99%EC%9D%B4_%EB%91%90_%EC%9E%A5_%EB%B3%B4_PR204_thgPwls98.md)
- [복약 돌보미 연결 해제와 돌보미 화면의 '체크 취소'를 눌러도 아무 일이 없음](troubleshooting/frontend/2026-12-18_%EB%B3%B5%EC%95%BD_%EB%8F%8C%EB%B3%B4%EB%AF%B8_%EC%97%B0%EA%B2%B0_%ED%95%B4%EC%A0%9C%EC%99%80_%EB%8F%8C%EB%B3%B4%EB%AF%B8_%ED%99%94%EB%A9%B4%EC%9D%98_%EC%B2%B4%ED%81%AC_%EC%B7%A8%EC%86%8C_%EB%A5%BC_%EB%88%8C%EB%9F%AC%EB%8F%84_%EC%95%84%EB%AC%B4_%EC%9D%BC%EC%9D%B4_%EC%97%86%EC%9D%8C_PR204_thgPwls98.md)
- [식약처 허가 원문 요약으로 설명한 약마다 '약사에게 확인해 주세요' 경고 상자가 뜸 (디푸루칸건조시럽)](troubleshooting/frontend/2026-12-18_%EC%8B%9D%EC%95%BD%EC%B2%98_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_%EC%9A%94%EC%95%BD%EC%9C%BC%EB%A1%9C_%EC%84%A4%EB%AA%85%ED%95%9C_%EC%95%BD%EB%A7%88%EB%8B%A4_%EC%95%BD%EC%82%AC%EC%97%90%EA%B2%8C_%ED%99%95%EC%9D%B8%ED%95%B4_%EC%A3%BC%EC%84%B8%EC%9A%94_%EA%B2%BD%EA%B3%A0_%EC%83%81%EC%9E%90%EA%B0%80_PR206_JR1121-oss.md)
- [LLM이 한 번 실패하면 기본 가이드가 처방에 영구로 남음](troubleshooting/frontend/2026-12-20_LLM%EC%9D%B4_%ED%95%9C_%EB%B2%88_%EC%8B%A4%ED%8C%A8%ED%95%98%EB%A9%B4_%EA%B8%B0%EB%B3%B8_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%98%81%EA%B5%AC%EB%A1%9C_%EB%82%A8%EC%9D%8C_PR211_egod8514-hash.md)
- [이름에 '겔'이 든 먹는 약(포타겔현탁액·알마겔현탁액)이 화면에서 바르는 약으로 나오고, 서버에도 외용으로 저장됨](troubleshooting/frontend/2026-12-20_%EC%9D%B4%EB%A6%84%EC%97%90_%EA%B2%94_%EC%9D%B4_%EB%93%A0_%EB%A8%B9%EB%8A%94_%EC%95%BD_%ED%8F%AC%ED%83%80%EA%B2%94%ED%98%84%ED%83%81%EC%95%A1_%EC%95%8C%EB%A7%88%EA%B2%94%ED%98%84%ED%83%81%EC%95%A1_%EC%9D%B4_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EB%B0%94%EB%A5%B4%EB%8A%94_%EC%95%BD%EC%9C%BC_PR216_JR1121-oss.md)
- [로그인이 만료돼도 가이드·약 검색 화면이 로그인 화면으로 가지 않음](troubleshooting/frontend/2026-12-21_%EB%A1%9C%EA%B7%B8%EC%9D%B8%EC%9D%B4_%EB%A7%8C%EB%A3%8C%EB%8F%BC%EB%8F%84_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%95%BD_%EA%B2%80%EC%83%89_%ED%99%94%EB%A9%B4%EC%9D%B4_%EB%A1%9C%EA%B7%B8%EC%9D%B8_%ED%99%94%EB%A9%B4%EC%9C%BC%EB%A1%9C_%EA%B0%80%EC%A7%80_%EC%95%8A%EC%9D%8C_PR215_JR1121-oss.md)
- [먹인 약 이름에 취소선이 그어져 지운 약처럼 보이고, 크림·연고도 '먹였어요'로 나옴](troubleshooting/frontend/2026-12-22_%EB%A8%B9%EC%9D%B8_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%97%90_%EC%B7%A8%EC%86%8C%EC%84%A0%EC%9D%B4_%EA%B7%B8%EC%96%B4%EC%A0%B8_%EC%A7%80%EC%9A%B4_%EC%95%BD%EC%B2%98%EB%9F%BC_%EB%B3%B4%EC%9D%B4%EA%B3%A0_%ED%81%AC%EB%A6%BC_%EC%97%B0%EA%B3%A0%EB%8F%84_%EB%A8%B9%EC%98%80%EC%96%B4%EC%9A%94_%EB%A1%9C_PR227_egod8514-hash.md)
- [병명 고치기 요청에서 키 이름을 틀리면 기존 병명이 지워짐](troubleshooting/frontend/2026-12-22_%EB%B3%91%EB%AA%85_%EA%B3%A0%EC%B9%98%EA%B8%B0_%EC%9A%94%EC%B2%AD%EC%97%90%EC%84%9C_%ED%82%A4_%EC%9D%B4%EB%A6%84%EC%9D%84_%ED%8B%80%EB%A6%AC%EB%A9%B4_%EA%B8%B0%EC%A1%B4_%EB%B3%91%EB%AA%85%EC%9D%B4_%EC%A7%80%EC%9B%8C%EC%A7%90_PR227_egod8514-hash.md)
- [이름을 가리고 찍으면 형제자매 처방을 다른 아이에게 올려도 알 수 없음](troubleshooting/frontend/2026-12-22_%EC%9D%B4%EB%A6%84%EC%9D%84_%EA%B0%80%EB%A6%AC%EA%B3%A0_%EC%B0%8D%EC%9C%BC%EB%A9%B4_%ED%98%95%EC%A0%9C%EC%9E%90%EB%A7%A4_%EC%B2%98%EB%B0%A9%EC%9D%84_%EB%8B%A4%EB%A5%B8_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EC%98%AC%EB%A0%A4%EB%8F%84_%EC%95%8C_%EC%88%98_%EC%97%86%EC%9D%8C_PR227_egod8514-hash.md)
- [가이드에서 '집에서 함께 쓰는 약' 확인 결과만 늦게 나옴](troubleshooting/frontend/2026-12-23_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90%EC%84%9C_%EC%A7%91%EC%97%90%EC%84%9C_%ED%95%A8%EA%BB%98_%EC%93%B0%EB%8A%94_%EC%95%BD_%ED%99%95%EC%9D%B8_%EA%B2%B0%EA%B3%BC%EB%A7%8C_%EB%8A%A6%EA%B2%8C_%EB%82%98%EC%98%B4_PR241_JR1121-oss.md)
- [기간이 없는데 '위 기간은 보통의 경우라'라고 말함](troubleshooting/frontend/2026-12-23_%EA%B8%B0%EA%B0%84%EC%9D%B4_%EC%97%86%EB%8A%94%EB%8D%B0_%EC%9C%84_%EA%B8%B0%EA%B0%84%EC%9D%80_%EB%B3%B4%ED%86%B5%EC%9D%98_%EA%B2%BD%EC%9A%B0%EB%9D%BC_%EB%9D%BC%EA%B3%A0_%EB%A7%90%ED%95%A8_PR243_egod8514-hash.md)
- [다른 보호자가 바꾼 복약 체크가 새로고침 전까지 보이지 않고, 공유가 해제된 아이의 약이 화면에 남음](troubleshooting/frontend/2026-12-23_%EB%8B%A4%EB%A5%B8_%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_%EB%B0%94%EA%BE%BC_%EB%B3%B5%EC%95%BD_%EC%B2%B4%ED%81%AC%EA%B0%80_%EC%83%88%EB%A1%9C%EA%B3%A0%EC%B9%A8_%EC%A0%84%EA%B9%8C%EC%A7%80_%EB%B3%B4%EC%9D%B4%EC%A7%80_%EC%95%8A%EA%B3%A0_%EA%B3%B5%EC%9C%A0%EA%B0%80_%ED%95%B4%EC%A0%9C%EB%90%9C_PR257_egod8514-hash.md)
- [먹는 약의 이름을 흡입액·점안액으로 고쳐도 알림이 '먹일'로 나감](troubleshooting/frontend/2026-12-23_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%98_%EC%9D%B4%EB%A6%84%EC%9D%84_%ED%9D%A1%EC%9E%85%EC%95%A1_%EC%A0%90%EC%95%88%EC%95%A1%EC%9C%BC%EB%A1%9C_%EA%B3%A0%EC%B3%90%EB%8F%84_%EC%95%8C%EB%A6%BC%EC%9D%B4_%EB%A8%B9%EC%9D%BC_%EB%A1%9C_%EB%82%98%EA%B0%90_PR252_thgPwls98.md)
- [부보호자가 먹인 약도 홈에 '먹였어요 · 보호자'로만 나옴](troubleshooting/frontend/2026-12-23_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_%EB%A8%B9%EC%9D%B8_%EC%95%BD%EB%8F%84_%ED%99%88%EC%97%90_%EB%A8%B9%EC%98%80%EC%96%B4%EC%9A%94_%EB%B3%B4%ED%98%B8%EC%9E%90_%EB%A1%9C%EB%A7%8C_%EB%82%98%EC%98%B4_PR254_JR1121-oss.md)
- [아이 정보 '특이사항'이 가이드에 반영된다고 잘못 안내함](troubleshooting/frontend/2026-12-23_%EC%95%84%EC%9D%B4_%EC%A0%95%EB%B3%B4_%ED%8A%B9%EC%9D%B4%EC%82%AC%ED%95%AD_%EC%9D%B4_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EB%B0%98%EC%98%81%EB%90%9C%EB%8B%A4%EA%B3%A0_%EC%9E%98%EB%AA%BB_%EC%95%88%EB%82%B4%ED%95%A8_PR252_thgPwls98.md)
- [알림창에서 체크하고 홈에서 바로 취소하면 '먹임'으로 남고, 저장됐는데도 저장 실패라고 안내함](troubleshooting/frontend/2026-12-23_%EC%95%8C%EB%A6%BC%EC%B0%BD%EC%97%90%EC%84%9C_%EC%B2%B4%ED%81%AC%ED%95%98%EA%B3%A0_%ED%99%88%EC%97%90%EC%84%9C_%EB%B0%94%EB%A1%9C_%EC%B7%A8%EC%86%8C%ED%95%98%EB%A9%B4_%EB%A8%B9%EC%9E%84_%EC%9C%BC%EB%A1%9C_%EB%82%A8%EA%B3%A0_%EC%A0%80%EC%9E%A5%EB%90%90%EB%8A%94%EB%8D%B0%EB%8F%84_%EC%A0%80%EC%9E%A5_PR257_egod8514-hash.md)
- [연고 시간에도 알림창에 '약 먹일 시간이에요'가 나옴](troubleshooting/frontend/2026-12-23_%EC%97%B0%EA%B3%A0_%EC%8B%9C%EA%B0%84%EC%97%90%EB%8F%84_%EC%95%8C%EB%A6%BC%EC%B0%BD%EC%97%90_%EC%95%BD_%EB%A8%B9%EC%9D%BC_%EC%8B%9C%EA%B0%84%EC%9D%B4%EC%97%90%EC%9A%94_%EA%B0%80_%EB%82%98%EC%98%B4_PR252_thgPwls98.md)
- [이름 확인에 체크하지 않아도 '처방 내용 읽기'를 누를 수 있음](troubleshooting/frontend/2026-12-23_%EC%9D%B4%EB%A6%84_%ED%99%95%EC%9D%B8%EC%97%90_%EC%B2%B4%ED%81%AC%ED%95%98%EC%A7%80_%EC%95%8A%EC%95%84%EB%8F%84_%EC%B2%98%EB%B0%A9_%EB%82%B4%EC%9A%A9_%EC%9D%BD%EA%B8%B0_%EB%A5%BC_%EB%88%84%EB%A5%BC_%EC%88%98_%EC%9E%88%EC%9D%8C_PR241_JR1121-oss.md)
- [처방 여러 개를 동시에 처음 체크하면 교착(1213)으로 500이 나고 일부만 저장됨](troubleshooting/frontend/2026-12-23_%EC%B2%98%EB%B0%A9_%EC%97%AC%EB%9F%AC_%EA%B0%9C%EB%A5%BC_%EB%8F%99%EC%8B%9C%EC%97%90_%EC%B2%98%EC%9D%8C_%EC%B2%B4%ED%81%AC%ED%95%98%EB%A9%B4_%EA%B5%90%EC%B0%A9_1213_%EC%9C%BC%EB%A1%9C_500%EC%9D%B4_%EB%82%98%EA%B3%A0_%EC%9D%BC%EB%B6%80_PR257_egod8514-hash.md)
- [처방 올리기·개인정보 화면에서 새로고침하면 종 알림이 비어 있음](troubleshooting/frontend/2026-12-23_%EC%B2%98%EB%B0%A9_%EC%98%AC%EB%A6%AC%EA%B8%B0_%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%83%88%EB%A1%9C%EA%B3%A0%EC%B9%A8%ED%95%98%EB%A9%B4_%EC%A2%85_%EC%95%8C%EB%A6%BC%EC%9D%B4_%EB%B9%84%EC%96%B4_%EC%9E%88%EC%9D%8C_PR252_thgPwls98.md)
- [크림·흡입약인데 홈·달력·돌보미 화면이 '먹였어요'라고 함](troubleshooting/frontend/2026-12-23_%ED%81%AC%EB%A6%BC_%ED%9D%A1%EC%9E%85%EC%95%BD%EC%9D%B8%EB%8D%B0_%ED%99%88_%EB%8B%AC%EB%A0%A5_%EB%8F%8C%EB%B3%B4%EB%AF%B8_%ED%99%94%EB%A9%B4%EC%9D%B4_%EB%A8%B9%EC%98%80%EC%96%B4%EC%9A%94_%EB%9D%BC%EA%B3%A0_%ED%95%A8_PR246_thgPwls98.md)
- [특이사항을 적었는데 '병명 · 증상을 모른다'고 보임, 기호만 확인하면 무엇을 근거로 했는지 안 보임](troubleshooting/frontend/2026-12-23_%ED%8A%B9%EC%9D%B4%EC%82%AC%ED%95%AD%EC%9D%84_%EC%A0%81%EC%97%88%EB%8A%94%EB%8D%B0_%EB%B3%91%EB%AA%85_%EC%A6%9D%EC%83%81%EC%9D%84_%EB%AA%A8%EB%A5%B8%EB%8B%A4_%EA%B3%A0_%EB%B3%B4%EC%9E%84_%EA%B8%B0%ED%98%B8%EB%A7%8C_%ED%99%95%EC%9D%B8%ED%95%98%EB%A9%B4_%EB%AC%B4%EC%97%87%EC%9D%84_%EA%B7%BC%EA%B1%B0_PR243_egod8514-hash.md)
- [확정한 처방을 다시 확정하면 고른 약 제품(item_seq·성분)이 지워짐](troubleshooting/frontend/2026-12-23_%ED%99%95%EC%A0%95%ED%95%9C_%EC%B2%98%EB%B0%A9%EC%9D%84_%EB%8B%A4%EC%8B%9C_%ED%99%95%EC%A0%95%ED%95%98%EB%A9%B4_%EA%B3%A0%EB%A5%B8_%EC%95%BD_%EC%A0%9C%ED%92%88_item_seq_%EC%84%B1%EB%B6%84_%EC%9D%B4_%EC%A7%80%EC%9B%8C%EC%A7%90_PR246_thgPwls98.md)
- [확정한 처방의 증상 메모가 건강기록에 안 보임](troubleshooting/frontend/2026-12-23_%ED%99%95%EC%A0%95%ED%95%9C_%EC%B2%98%EB%B0%A9%EC%9D%98_%EC%A6%9D%EC%83%81_%EB%A9%94%EB%AA%A8%EA%B0%80_%EA%B1%B4%EA%B0%95%EA%B8%B0%EB%A1%9D%EC%97%90_%EC%95%88_%EB%B3%B4%EC%9E%84_PR246_thgPwls98.md)
- [처방·자녀를 지운 뒤 S3에 남은 사진(고아 사진)은 지워지지 않음](troubleshooting/frontend/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EC%B2%98%EB%B0%A9_%EC%9E%90%EB%85%80%EB%A5%BC_%EC%A7%80%EC%9A%B4_%EB%92%A4_S3%EC%97%90_%EB%82%A8%EC%9D%80_%EC%82%AC%EC%A7%84_%EA%B3%A0%EC%95%84_%EC%82%AC%EC%A7%84_%EC%9D%80_%EC%A7%80%EC%9B%8C%EC%A7%80%EC%A7%80_%EC%95%8A%EC%9D%8C_PR247_JR1121-oss.md)

- [배포한 뒤 홈에서 '오늘 먹을 약을 불러오고 있어요'가 5초쯤 이어짐](troubleshooting/frontend/2026-12-24_%ED%99%88_%EB%B3%B5%EC%95%BD%EC%A0%95%EB%B3%B4_%EC%B4%88%EA%B8%B0_%EB%A1%9C%EB%94%A9_%EC%A7%80%EC%97%B0_PR262_JR1121-oss.md)
**복용 기간이 '3일일'로 표시됨**
- 원인: 서버가 이미 '3일'로 보내는데, 화면에서 '일'을 한 번 더 붙였다.
- 해결: 숫자일 때만 '일'을 붙인다.
- thgPwls98 · #33

**앱 안 브라우저에서 가이드 버튼이 눌리지 않는 것처럼 보임**
- 원인: `window.alert`가 앱 안 브라우저에서 보이지 않았다.
- 해결: 안내를 버튼 위 글자로 바꿨다.
- thgPwls98 · #33

**필요시 약은 기간이 없어 처방을 확정할 수 없음**
- 해결: 필요시 약은 기간과 최대 횟수를 비워도 확정할 수 있게 서버 검증을 완화했다.
- thgPwls98 · #33

**수정창이 열린 채로 가이드를 생성하거나, 약이 0개인데 가이드를 생성할 수 있음**
- 해결: 두 경우 모두 진행을 막았다. 화면을 오가도 수정한 내용이 유지되게 했다.
- egod8514-hash · #6

**가이드 생성 중 뒤로 가기, 완료된 처방 재진입, 409 오류 처리**
- 해결: 생성 중 화면 이동을 막고, 완료된 처방은 다시 들어가지 못하게 하고, 409 오류 메시지를 보여 준다.
- soooni1229-art · #42

**새로고침하면 복약 체크가 사라짐**
- 원인: 복약 체크를 React 상태에만 저장했다.
- 해결: 복약 기록·알림 API와 테이블을 추가했다.
- egod8514-hash · #38

**날짜 붙여넣기·덮어쓰기 오류, 비동기 응답 때문에 이전 데이터가 섞임**
- 해결: 입력과 상태 관리를 정리하고, 아이별·문서별 임시 데이터를 분리했다.
- egod8514-hash · #70

**처방 원본 사진이 계속 남음 (개인정보)**
- 해결: 확정하면 원본을 삭제하고, 확정하지 않은 처방은 7일 뒤 삭제한다. 고아 파일도 정리한다. 여러 워커가 동시에 돌지 않도록 Redis 잠금을 쓴다.
- egod8514-hash · #84

**처방·자녀를 지운 뒤 S3에 남은 사진(고아 사진)은 지워지지 않음**
- 원인: 고아 사진 정리가 저장소의 사진 목록을 읽어야 하는데, 목록 기능이 로컬 저장소에만 있었다. S3는 정리 대상에서 빠져 운영에서는 고아 사진이 계속 남았다.
- 해결: S3 저장소에도 목록 기능(`list_objects_v2`, 1,000개 넘으면 다음 페이지까지)을 넣었다. 로컬과 같은 키 규칙과 24시간 기준으로 고른다. IAM에 `s3:ListBucket`(prefix `prescriptions/`)이 없으면 목록 조회가 실패해 그 차례는 로그만 남긴다.
- JR1121-oss · #247

**확정 화면에서 새로고침하면 중복 처방 검사가 통과되어 복약 일정이 두 배로 생김**
- 원인: 처방 확인 화면이 기존 처방 기록을 불러오는 화면 목록(`RECORD_PATHS`)에 없었다. 새로고침하거나 바로 들어오면 기록을 불러오지 않았고, 기록이 없는 상태를 겹치는 처방이 없는 것으로 판단했다.
- 해결: 확인 화면에서도 기존 처방 기록을 불러온다. 기록을 받지 못했으면 확정 요청을 막고 다시 불러오게 한다. 중복 판단 기준은 그대로 두었다.
- egod8514-hash · #95

**홈 '오늘 먹을 약'의 처방 정보(날짜·병명·병원·며칠째)가 모바일에서 말줄임으로 잘림**
- 원인: 처방 줄을 한 줄 말줄임(`truncate`)으로 보여 줘서, 처방이 여러 개거나 병원 이름이 길면 '3일 중 1일째'가 보이지 않았다.
- 해결: 말줄임 대신 줄바꿈(`break-keep`)으로 바꾸고 '가이드 보기' 버튼은 위쪽에 맞췄다.
- egod8514-hash · #114

**가이드를 만든 처방은 투약의뢰서 칸 채우기가 409로 막힘**
- 원인: `GET /prescriptions/{id}/medication-request`가 처방 상태가 `CONFIRMED`일 때만 받았다. 가이드를 만들면 상태가 `GUIDE_DONE`으로 바뀌어 "처방을 먼저 확정해 주세요."가 났다.
- 해결: 복약 알림·체크와 같은 기준(`CONFIRMED`·`GUIDE_DONE`, `ALARM_STATUSES`)으로 받는다. 의뢰서 보내기도 같은 기준이다.
- egod8514-hash · #114

**투약의뢰서 공유 링크를 로그인하지 않은 교사가 열면 로그인 화면으로 넘어감**
- 원인: 공유 화면이 아이 목록·처방 기록을 받는 Provider 안에 있어서, 토큰 없이 `GET /children`을 보내고 401 처리로 로그인 화면에 갔다.
- 해결: `/share/medication-request/:token`은 Provider 밖에서 그린다. 공유 화면은 공유 API만 부른다.
- egod8514-hash · #114

**투약의뢰서 작성 중 아이를 바꾸면 이전 아이의 선택·입력이 남음**
- 원인: 고른 약을 시간대별 약 이름으로 기억해서, 두 아이에게 같은 약이 있으면 다른 아이 의뢰서에 그대로 들어갈 수 있었다.
- 해결: 아이가 바뀌면 작성 화면을 처음 상태로 다시 그린다(`key`=아이 번호).
- egod8514-hash · #114

**1회 용량·투약 방법이 처방에 없는 약도 투약의뢰서에 넣을 수 있었음**
- 원인: 비어 있는 약 정보를 '확인 필요'로만 표시하고 발급은 막지 않았다. 교사는 얼마를 어떻게 먹일지 모르는 문서를 받게 된다.
- 해결: 서버가 1회 용량이나 투약 방법이 없는 약을 422로 거절한다. 작성 화면에서도 그 약은 고를 수 없게 하고 이유를 보여 준다.
- egod8514-hash · #114

**같은 아이·날짜·약·먹는 때의 투약의뢰서를 여러 번 만들 수 있었음**
- 원인: 의뢰서끼리 겹치는지 검사하지 않았다.
- 해결: 이미 다른 의뢰서에 있으면 409로 거절한다. 저장 트랜잭션 안에서 아이 행을 잠그고 확인해, 동시에 눌러도 하나만 저장된다.
- 결과: 같은 의뢰 두 번 201·201 → 201·409. 10번 동시에 보내도 201 1건·409 9건
- egod8514-hash · #114

**투약일 전에도 교사가 투약 결과를 보낼 수 있었고, 지금보다 늦은 투약 시간도 받았음**
- 원인: 결과 제출 때 투약일과 현재 시각을 보지 않았다.
- 해결: 투약일 전(KST)에는 의뢰서 보기만 되고 결과 제출은 409로 막는다. 투약일 당일에는 지금보다 늦은 투약 시간을 422로 거절한다. 실제 투약 시간(`given_time`)과 제출 시각(`confirmed_at`)은 따로 남고, 링크 기간 안이면 다음 날 전날 결과를 보낼 수 있다. 화면도 같은 기준으로 막는다.
- egod8514-hash · #124

**결과를 받았거나 링크 기간이 지난 투약의뢰서도 공유 링크를 다시 만들 수 있었음**
- 원인: 재발급 API가 의뢰서 상태와 링크 마감(투약일 다음 날 23:59 KST)을 보지 않았다.
- 해결: 결과를 받은 의뢰서와 마감이 지난 의뢰서는 409로 거절한다. 화면도 그때는 재발급 버튼을 보이지 않는다. 재발급 전에 이전 링크가 막힌다는 확인 창을 띄운다.
- egod8514-hash · #124

**재발급과 결과 제출이 겹치면 이전 링크로 결과가 저장되거나, 확인된 의뢰서의 링크가 바뀔 수 있었음**
- 원인: 결과 저장은 상태만, 재발급은 읽어 둔 값으로 저장해서 그 사이에 바뀐 토큰·상태를 보지 않았다.
- 해결: 결과 저장은 '확인 전이고 토큰 해시가 그대로인 행'만, 재발급은 '확인 전인 행'만 바꾼다. 이전 링크로 보낸 결과는 404, 이미 확인된 의뢰서의 재발급은 409.
- egod8514-hash · #124

**교사 화면에서 일부 투약 ↔ 투약 완료를 바꾸면 이전 상태의 용량·사유가 남아 저장됨**
- 원인: 상태를 바꿔도 입력값을 그대로 두었고, 서버는 투약 완료에 붙은 사유도 저장했다.
- 해결: 상태를 바꾸면 용량·사유를 비우고, 투약 완료만 처방 용량을 미리 채운다(일부 투약은 실제 양을 새로 적고 '정확한 양 모름'도 적을 수 있다). 미투약으로 바꾸면 시간도 지운다. 서버도 투약 완료의 사유는 저장하지 않는다.
- egod8514-hash · #124

**투약의뢰서 상태 표시가 홈·상세에서 달랐고, 링크 기간이 지난 의뢰서가 확인 대기로 보였음**
- 원인: 화면마다 상태를 따로 계산했고 링크 마감을 보지 않았다. 상세는 결과가 섞여도 '확인 완료'로만 보였다.
- 해결: 홈 카드·전체 목록·상세가 같은 함수로 확인 대기 / 링크 만료 / 투약 완료 / 일부 투약 / 미투약을 나눈다. 결과 없이 기간이 지나면 '링크 만료'이고 미투약으로 세지 않는다.
- egod8514-hash · #124

**이전 투약의뢰서를 20개까지만 볼 수 있었고, 같은 날 중복 확인도 그 20개 안에서만 했음**
- 원인: 목록 API가 최근 20개만 돌려주고 이어 받는 방법이 없었다.
- 해결: 목록 API에 `offset`·`limit`(최대 50)·`request_date`를 더했다(기본 동작은 그대로 20개). 기록 화면에 '어린이집 투약' 탭을 두고 20개씩 더 본다. 홈은 최근 3개와 '전체 보기'. 정렬은 투약일 최신순, 같은 날은 늦게 만든 것부터. 중복 확인은 그날 의뢰서만 따로 받는다.
- egod8514-hash · #124

**오늘 먹을 약이 없으면 앞으로 먹을 처방이 있어도 투약의뢰서를 만들 수 없었음**
- 원인: 작성 버튼과 작성 화면이 오늘 일정만 보았다.
- 해결: 처방의 복용 기간 안에서 정해진 때에 아직 안 먹인 약이 있는 날이 있으면 만들 수 있게 했다. 작성 화면은 그런 첫날을 기본 날짜로 고른다.
- egod8514-hash · #124

**부보호자 화면에도 투약의뢰서 작성 버튼·어린이집 투약 카드가 보였음**
- 원인: 화면이 `GET /children`의 `role`을 쓰지 않았다(서버는 이미 주보호자 전용이라 404).
- 해결: `role`이 `CAREGIVER`이면 작성 버튼·어린이집 투약 카드·기록 탭을 숨기고, 주소로 바로 들어와도 안내만 보인다.
- egod8514-hash · #124

**교사 공유 화면 응답이 캐시되거나 공유 페이지가 검색에 잡힐 수 있었음**
- 원인: 공유 API 응답에 캐시 지시가 없었고 공유 화면에 색인 금지 표시가 없었다.
- 해결: 공유 보기·결과 응답에 `Cache-Control: no-store`, 공유 화면에 `robots: noindex, nofollow`를 넣었다.
- egod8514-hash · #124

**투약의뢰서를 보낸 뒤 공유 토큰 원문이 브라우저 이동 기록(`history.state`)에 남음**
- 원인: 보낸 화면이 공유 토큰이 든 응답을 페이지 이동 상태로 넘겨받았다. 이 상태는 새로고침·브라우저 복원 때 다시 살아나 디스크에 남을 수 있다.
- 해결: 토큰은 화면 메모리에만 두고 이동 상태에서는 바로 지운다. 새로고침하면 링크를 다시 보여 주지 않고 '새 공유 링크 만들기'만 보인다(서버에는 해시만 있어 원래 복구할 수 없다).
- egod8514-hash · #124

**투약의뢰서·투약확인서 서명칸에 한 획을 그으면 서명이 지워짐**
- 원인: 서명칸을 감싼 입력 칸 묶음(`Field`)이 `<label>`이었다. 획을 끝낼 때 캔버스에 click이 생기면 브라우저가 label 안의 첫 버튼인 '다시 쓰기'를 대신 눌러 캔버스와 값을 비웠다. 보호자·교사 서명 모두 같았다.
- 해결: 서명칸만 같은 모양의 `<div>`로 감싼다(`Field as="div"`). 새 획은 먼저 새 경로로 시작한 뒤 포인터를 잡고, 터치가 끊기면(`pointercancel`) 획을 끝낸다. 서명 저장 방식(PNG data URL)은 그대로다.
- egod8514-hash · #124

**잘못 보낸 투약의뢰서 링크를 재발급 없이 막을 방법이 없었음**
- 원인: 링크를 막으려면 재발급해야 했고, 결과를 받은 뒤에는 재발급도 막혀 기간이 끝날 때까지 링크로 의뢰서를 볼 수 있었다.
- 해결: `DELETE /medication-requests/{id}/share`(주보호자 전용)로 토큰 해시만 지운다. DB 구조는 그대로다(`share_token_hash`는 원래 NULL 허용). 의뢰서·교사 결과는 남고, 지금 링크만 404가 된다. 결과 전·마감 전이면 새 링크를 다시 만들 수 있다. 링크를 연 뒤 공유를 멈추면 결과 저장도 막힌다(토큰 해시가 그대로인 행만 저장). 목록·상세에 `share_active`를 더해 '공유 중단'을 확인 대기·링크 만료와 나눠 보인다.
- egod8514-hash · #124

**위쪽 아이 선택·알림 창이 바깥을 눌러도 닫히지 않음**
- 원인: 창 뒤에 화면 전체를 덮는 투명한 판(`position: fixed`)을 깔아 바깥 클릭을 받으려 했다. 그런데 위쪽 막대에 `backdrop-blur`가 있어서, 그 안의 fixed 판이 화면 전체가 아니라 위쪽 막대 크기로만 깔렸다.
- 해결: 투명한 판을 없애고, 창이 열려 있을 때 문서 전체의 `pointerdown`을 듣다가 창과 여는 버튼 바깥이면 닫는다.
- JR1121-oss · #132

---

**하위 코드가 다른 병인 위 코드의 쉬운 병명·질병관리청 문서를 그대로 받음 (급성 후두개염에 '크룹' 등)**
- 원인: 쉬운 병명 표(45개)에 없는 하위 코드는 위 코드의 이름을 그대로 물려받았다. J051 급성 후두개염 → J05 '크룹', R111 구역 → R11 '구토', H669 상세불명의 중이염 → H66 '중이염(화농성)'처럼 다른 병이거나 안내가 달라지는 코드에도 이름이 붙었고, 그 병명으로 가이드 질환군이 골라졌다.
- 해결: 물려받는 331개를 KCD 공식명·질병관리청 문서·가이드 문장 기준으로 검수했다(`docs/references/쉬운병명_상속_검수표_2026-12-11.md`). 제외·보류 61개와 그 아래 코드는 물려받지 않고 병명을 비운다. 프론트 `diseaseNameOf`와 서버 `easy_name_of`가 같은 목록·규칙을 쓰고, 테스트가 두 목록이 같은지 확인한다. 'J00R509'처럼 붙은 코드도 프론트에서 위 코드 이름을 받지 않게 서버와 맞췄다. 이후 확인 화면이 서버 `diagnosis_codes`를 쓰게 되면서 프론트 목록은 지웠다.
- 결과: 쉬운 병명이 붙는 코드표 코드 376개 → 315개 (물려받는 331개 중 270개만 유지)
- 이어서: 질병관리청 문서 연결(`docs_for`)은 이 목록을 보지 않고 가장 긴 앞자리 줄을 써서, 상속을 막은 코드 52개가 위 코드 문서를 받았다(J051 → 크루프 문서, B010 수두수막염 → 수두 문서). 쉬운 병명과 같은 규칙(`inherited_key`)으로 막고, 상속 검수가 쉬운 병명 기준이었어서 52개를 문서 본문으로 다시 검수해 맞는 5개(H669·H6690·H6691·J042·L011)만 연결표에 자기 줄을 두었다(`docs/references/질병관리청 문서 연결표 검수_12-02.md`). 챗봇은 이런 코드가 있으면 보호자 병명 글자로 문서를 다시 찾지 않는다.
- 결과(문서 연결): 위 코드 문서를 받는 상속 막은 코드 52개 → 5개 (문서 검수에서 맞다고 본 코드만)
- 이어서(챗봇): 소아 다빈도 1묶음 검수는 위험한 세부 코드를 `no_inherit` 대신 연결표의 `none` 줄로 막았는데(S930 발목 탈구, B000 헤르페스습진 등), 챗봇은 `no_inherit` 코드만 병명 찾기를 건너뛰어서 S930 + '발목 탈구 및 염좌'가 염좌 문서(얼음·올리기)를 받았다. 연결표에서 `none`으로 정한 코드(자기 줄 또는 물려받는 위 코드 줄)도 병명으로 다시 찾지 않게 했다(`reviewed_none`, 챗봇 담당 kangkiwi 동의). 그래서 전부터 있던 `none` 코드도 병명으로 문서를 받지 않는다: K52 비감염성 위장염 + '위장염' → 바이러스 위장관염 문서, K29 '위염 및 십이지장염'('장염' 낱말) → 위장관염 문서, S01 '머리의 열린상처'('열' 낱말) → 발열 문서.
- 결과(챗봇): 연결표 `none` 코드 39개 중 공식 병명으로 문서를 받던 코드 9개(K52·L23·L25·S93·S63·K29·S01·L032·L0332) → 0개
- 이어서(#164 리뷰): 막은 코드·`none` 코드가 하나라도 있으면 병명 찾기를 통째로 건너뛰어서, 연결표에 줄이 없는 다른 코드의 병 문서까지 빠졌다(B010 + J13 '수두수막염, 폐렴', J20 + J13 '급성 기관지염, 폐렴' → 폐렴 문서 없음). 줄 없는 코드(`kdca_doc_map.unlinked`)가 같이 있으면 병명으로 찾되, 막은·`none` 코드 몫의 문서는 뺀다: 상속을 막기 전에 물려받던 문서(B010 → 수두)와 그 코드·위 코드의 공식 병명으로 걸리는 문서(S930의 위 코드 S93 '…탈구, 염좌 및 긴장' → 염좌)(`rag.name_docs_owned_by`). 줄 없는 코드가 없으면 지금처럼 찾지 않는다.
- 결과(#164 리뷰): 막은·`none` 코드 100개 × 연결표에 줄 없는 코드 13,984개를 두 병명과 함께 넣은 처방 중 44,148개가 줄 없는 코드의 문서를 다시 받음(더해진 문서는 모두 줄 없는 코드 자기 병명으로 찾는 문서). 코드 하나만 있는 처방(코드표 44,666개 × 나이 3·9세)은 바뀐 것 0개.
- thgPwls98 · #157, #164, #168 (#164 리뷰: egod8514-hash → thgPwls98)

**쉬운 병명 표에 없는 소아 다빈도 병은 확인 화면 병명 칸이 비어 보호자가 직접 적어야 함 (K219 위-식도역류병 등)**
- 원인: 쉬운 병명 표가 프론트에서 옮긴 45개뿐이라 순위표 위쪽 병(위-식도역류병, 충치, 바이러스 결막염 등)도 이름이 없었다. 이름이 없으면 확인 화면 병명 칸이 비고, 가이드 질환군을 고르는 ④ 쉬운 병명 단계도 쓰지 못한다.
- 해결: 순위표에서 이름이 없는 3자리 코드를 0~19세 환자 수 순으로 보고, 질병관리청 문서 제목·KCD 공식명에서만 이름 30개를 붙였다(`docs/references/쉬운병명_추가_검수표_2026-12-14.md`). 한 3자리 묶음에 다른 병이 섞여 있으면 4자리에만 붙였다(S93 → 염좌 S934·S935·S936). 이름이 물려 줄 하위 코드 188개를 12-11 기준으로 판정해 제외·보류 22개를 `no_inherit`에 넣었고, 연결표에서 `none`으로 막은 하위 코드(B000 헤르페스습진 등)도 함께 넣었다. 이름마다 질환군·세부 병 조건·위험 신호를 돌려 보고 엉뚱한 템플릿을 켜는 이름은 뺐다(J35 만성 편도염은 감기 템플릿이 켜져 뺌).
- 이어서(PR 전 독립 검토): K0500 급성 연쇄알균치은구내염과 K052 급성 치주염(치주농양·급성 치관주위염 포함)이 '잇몸병(치주질환)'을 물려받아 응급도가 가려져서 제외로 옮겼다. 연결표 테스트(`test_kdca_doc_map.test_only_reviewed_blocked_codes_have_own_rows`)는 막은 코드의 `none` 줄을 모두 허용해서, 막은 H600에 `none` 줄이 생겨 챗봇이 '외이도염'으로 6873 문서를 다시 여는 경우도 통과했다. 이번에 넣은 `none` 코드만 허용 목록(`BLOCKED_NONE_ROWS`)으로 두어 그 밖의 막은 코드에 줄이 생기면 실패하게 했다.
- 이어서(#172 리뷰 반영): 연결표에서 `none`으로 막은 B303 급성 유행성 출혈성 결막염을 `no_inherit`에도 넣었다. 넣지 않으면 '바이러스 결막염'을 물려받아 결막염 템플릿의 '2주' 문장이 나간다. 허용 목록도 15개 → 16개.
- 이어서(2묶음, #231): '귀' 낱말 문제를 고친 뒤(5절) B07 사마귀·H612 귀지떡을 포함해 이름 26개를 더했다(`docs/references/쉬운병명_추가_검수표_2묶음_2026-12-22.md`). 순위표 위쪽 남은 묶음은 섞인 묶음이 많아 4자리에 붙인 이름이 절반이다(K074 부정교합, J342 비중격 편위, M545 요통 등). 하위 코드 244개 중 개방성 골절 40개, 장출혈성 대장균감염(A043), 각막궤양(H160) 등 제외 46·보류 12개를 `no_inherit`에 넣었다. 열이 안 나는 병 이름은 '사마귀, 열'처럼 적으면 '열'을 그 병의 증상으로 보아 발열 문서(6951)가 빠져서, 문서가 있는 병은 `FEVERLESS_DOCS`(6537·5693), 문서가 없는 병은 `FEVERLESS_EASY_CODES`(21개)로 발열 문서를 남긴다. L21 '지루 피부염'은 피부염 템플릿의 아토피 문장이 붙어 뺐다. 5자리 이름(H0452 신생아 비루관 폐색)이 생겨 키 형식 테스트를 4자리 숫자까지 넓혔다.
- 이어서(다음 묶음, #233): 2묶음에서 미룬 S335 '허리 염좌'와 L21 '지루 피부염'을 더했다(`docs/references/쉬운병명_추가_검수표_염좌_지루피부염_2026-12-22.md`). 허리 염좌는 연결표 S335 줄(5441)을 먼저 두었고(5절 염좌 항목), 지루 피부염은 피부염 템플릿이 '지루' 조각을 고르지 않게 고친 뒤(5절) 넣어 코드 L21이 이름이 붙어도 6880 원문을 받는다. 목 염좌(S134)는 5441에 목 손상 위험 신호가 없어 미뤘다.
- 결과: 쉬운 병명 45 → 75개, `no_inherit` 61 → 83개, 쉬운 병명이 붙는 코드표 코드 315 → 494개, 순위표 0~9세 환자 수 중 3자리 코드에 이름이 있는 묶음의 비율 61.3% → 71.5%(10~19세 47.0% → 63.5%). 2묶음: 쉬운 병명 75 → 101개, `no_inherit` 83 → 141개, 코드표 코드 494 → 706개, 3자리 비율 0~9세 71.5% → 72.5%(10~19세 63.5% → 67.1%), 4자리에만 이름이 있는 묶음의 비율 0~9세 9.2% → 11.0%(10~19세 7.6% → 11.9%), OCR 샘플 코드 34/47 → 35/47. 다음 묶음: 쉬운 병명 101 → 103개(`no_inherit` 141 그대로), 코드표 코드 706 → 714개, 3자리 비율 0~9세 72.5% → 72.7%(10~19세 67.1% → 67.3%), 4자리에만 이름이 있는 묶음의 비율 10~19세 11.9% → 12.5%(0~9세 11.0% 그대로), OCR 샘플 그대로(35/47, 71/87)
- thgPwls98 · #177, #231, #233

**처방을 확정한 직후 홈 화면에 약효 딱지가 보이지 않음 (새로고침해야 보임)**
- 원인: 확정 API(`PUT /prescriptions/{id}/confirm`) 응답의 `medications[]`에 `efficacy`가 이미 내려오지만, `confirm.jsx`가 응답을 버리고 약효가 없는 확인 화면 약 목록으로 `recordPrescription`을 호출해 브라우저 로컬 기록이 서버 기록을 가렸다.
- 해결: `prescriptionConfirm.js`에 `withConfirmedMeds(meds, confirmed)`를 추가해 기존 약은 `medication_id`로, 보호자가 추가한 약은 남은 응답 항목과 순서대로 짝지어 `medicationId`와 `efficacy`를 반영하고 `confirm.jsx`에서 `recordPrescription`에 넘겼다. 자세한 내용은 [실험 문서](experiments/가이드_약종류_식약처_미리조회_및_홈_약효딱지_개선_2026-12-16.md)에 있다.
- thgPwls98 · #193

**복약 돌보미 연결 해제와 돌보미 화면의 '체크 취소'를 눌러도 아무 일이 없음**
- 원인: 두 버튼 모두 `window.confirm`으로 물은 뒤에만 요청을 보냈다. 앱 안 미리보기 브라우저는 확인 창을 띄우지 않고 바로 '취소'로 답해서 요청이 나가지 않았다.
- 해결: 확인을 화면 안 확인 창(`AlertDialog`)으로 바꿨다. 부보호자 연결 해제의 '한 번 더 누르면 해제'와 돌보미 화면의 '먹였어요'도 같은 확인 창으로 묻는다.
- 이어서: 돌보미 화면의 체크 취소가 보호자가 남긴 기록까지 지웠다. 서버가 체크한 링크(`checked_by_share_id`)가 다르면 취소를 403으로 막고, 상세 응답에 `checked_by_me`를 넣어 화면은 돌보미가 체크한 약만 취소하게 했다.
- thgPwls98 · #204
**처방전에 약봉투를 더할 때 옮긴 하루 최대 횟수가 약봉투의 `1일 최대 N회`로 채워지지 않고, 다른 값도 알리지 않음**
- 원인: `pill_bag_attach.fill_plan`은 빈칸만 채우는데 #195 이후 옮긴 `max_daily_count`가 이미 차 있었고, `COMPARED` 목록에도 `max_daily_count`가 빠져 불일치를 알리지 않았다.
- 해결: `is_moved_max_daily_count(med)`(필요시 약 + `field_checks`에 `max_daily_count` 존재 + 스냅샷 `usage`에 `1일 최대` 없음)를 추가했다. 옮긴 값이 약봉투 값과 같으면 `confirm_plan`이 스냅샷 신뢰도만 약봉투 값으로 확정하고(`pill_bag.confirmed`, `filled`에는 넣지 않음), 다르면 덮어쓰지 않는다. `COMPARED`에 `max_daily_count`를 더해 처방전 값과 약봉투 값이 다르면 `mismatched_fields`로 알린다(리뷰 반영은 8절).
- thgPwls98 · #200

**LLM이 한 번 실패하면 기본 가이드가 처방에 영구로 남음**
- 원인: `PrescriptionService.create_guide`는 가이드가 이미 있으면 다시 만들지 않는다(LLM 비용 아끼기). LLM 시간 초과·과부하로 코드만으로 만든 기본 가이드(`guide_content.status='fallback'`)가 저장되면, 이후 LLM이 회복돼도 같은 처방은 계속 기본 가이드만 받았다.
- 해결: 저장된 가이드가 기본 가이드일 때만 다시 만든다(`is_fallback_guide`). 다시 만든 결과가 정상이면 같은 가이드 행을 고쳐 쓰고(`PrescriptionRepository.update_guide_content`, 201), 이번에도 기본 가이드면 이전 것을 그대로 돌려준다(200). 정상 가이드는 전처럼 다시 만들지 않는다. 확정되지 않은 처방에 가이드가 없을 때의 409는 그대로다.
- 결과: API 테스트 10개(회복 뒤 다시 만듦·정상 가이드는 그대로·다시 실패해도 기본 가이드 유지·예상 못 한 오류에도 저장된 기본 가이드를 200으로 돌려줌·가이드가 없으면 502·되풀이 요청에도 가이드 1개·겹친 요청 4개)와 단위 테스트 5개를 더했다. 처음 만든 테스트 10개 중 5개는 수정 전 코드에서 실패한다.
- 해결(화면): 화면은 기본 가이드를 일반 가이드와 똑같이 보여 주고 다시 요청할 곳이 없었다(웹 통합 검증 A5). 가이드 목록·가이드 머리에 '기본 안내' 배지를, 가이드 화면에 안내와 '가이드 다시 만들기' 버튼을 붙였다. 버튼은 같은 `POST /guide`(`createGuide`)를 부르고 응답을 `saveServerGuide`로 바꿔 넣는다. 이번에도 기본 가이드면 '이번에도 만들지 못했어요', 오류면 서버 문구를 보여 주고, 정상 가이드면 안내와 배지가 사라진다.
- 결과: 실제 LLM 1회로 기본 가이드를 다시 만들었다(201, 같은 `guide_id`, `status` fallback → ok). 새로고침 뒤에도 정상 가이드로 보인다. 다시 실패·502·진행 중 표시는 브라우저에서 응답을 흉내 내 확인했다.
- egod8514-hash · #211, #222
**식약처 허가 원문 요약으로 설명한 약마다 '약사에게 확인해 주세요' 경고 상자가 뜸 (디푸루칸건조시럽)**
- 원인: 검수 문서(`drug_refs.json`)가 없는 약은 식약처 허가 원문 요약으로 설명하고, 생성 단계가 약사 확인을 항상 켠다(`require_pharmacist_check`, 이유 '식약처 허가 문서를 쉽게 풀어 쓴 내용이에요. 복용하기 전에 약사에게 확인해 주세요.'). 화면은 이 이유를 다른 확인 이유와 같은 노란 경고 상자로 보여 줘서, 확인할 문제가 없는 약도 경고처럼 보였다.
- 해결: 화면 형식(`view.split_source_note`)에서 이 이유를 경고(`pharmacistCheck`)에서 빼고 약 카드 `sourceNote`로 옮겼다. 화면은 경고 상자 대신 약 이름 옆에 테두리만 있는 회색 배지('식약처 허가정보')로 보여 준다. 알레르기·연령 금기 같은 다른 이유는 경고에 남는다. 생성·저장 값(`detail`)은 그대로 두고, 화면 형식을 `fe-7`로 올려 저장된 가이드도 다시 열 때 바뀌게 했다.
- JR1121-oss · #206

**같은 약이 든 처방이 둘이면 홈 '필요할 때 먹는 약' 카드가 똑같이 두 장 보임**
- 원인: 오늘 먹는 처방마다, 필요시 약마다 카드를 따로 그렸다. 감기·독감 처방에 같은 어린이타이레놀현탁액이 있으면 이름과 버튼이 같은 카드 두 장이 나와 어느 처방 약인지 알 수 없었다.
- 해결: 카드 하나에 약 고르기(드롭다운)와 버튼 하나를 두고, 이름이 같은 약은 처방 이름을 짧게 붙인다('어린이타이레놀현탁액 (독감)'). 오늘 기록은 최근 것부터 한 목록으로 보여 주고 줄마다 취소할 수 있다. 기록 줄에서는 처방 이름을 약 이름 옆 딱지로 붙여 줄 중간에서 끊기지 않게 했다. 바르는 약·패치·좌약·안약 등은 '사용했어요'로 남긴다.
- thgPwls98 · #204

**이름에 '겔'이 든 먹는 약(포타겔현탁액·알마겔현탁액)이 화면에서 바르는 약으로 나오고, 서버에도 외용으로 저장됨**
- 원인: 화면의 바르는 약 판단(`prescriptionConfirm.isTopical`)이 이름의 '겔'만 보고 겔포스만 뺐다. 경로가 `ORAL`이어도 확인 화면은 1회 양 대신 '바르는 양'을 받고, 홈은 '바르는 약' 딱지와 '바를 시간이에요'를 보여 줬다. OCR이 제형을 못 읽었을 때 쓰는 `inferForm`도 '겔' 규칙을 '현탁' 규칙보다 먼저 봐서 이 약들을 `EXTERNAL`·ETC로 보냈다.
- 해결: `isTopical`은 경로가 `ORAL`이거나 제형이 먹는 제형이면 이름을 보지 않는다. 경로·제형이 없는 홈·알림 약(이름만 있음)도 이름에 먹는 약 낱말(현탁·시럽·정·캡슐 등)이 있으면 먹는 약으로 본다. `inferForm`은 '겔'을 먹는 약 낱말 뒤에서 본다. 연고·크림 제형과 '디페린겔'·'세타필로션' 같은 바르는 약은 그대로다.
- 리뷰 반영: 먹는 약 카드의 이름을 '리도멕스크림'으로 고치면 경로가 `ORAL`로 남아 1회 양 5mL로 저장됐다. 연고·크림·로션·외용액·바르는은 경로보다 먼저 보고, 이때 확정 요청에는 새 이름으로 추정한 경로·제형(`EXTERNAL`·CREAM)을 보낸다. 이름에 '액'이 든 바르는 겔(액티브피록시캄겔·터비뉴더블액션겔)이 `SYRUP`·`ORAL`이 되던 것은, 이름이 '겔'로 끝나면 '액'보다 먼저 보게 했다.
- 리뷰 반영 2: 시럽 카드(`ORAL`·`SYRUP`)의 이름을 '디페린겔'로 고치면 '겔'은 경로보다 먼저 보지 않아 먹는 약으로 남았다. 이름이 '겔'로 끝나고 먹는 약 낱말이 없으면 경로보다 먼저 바르는 약으로 보고, 확정 요청에는 `EXTERNAL`·ETC를 보낸다. 이름만 짧게 적힌 먹는 겔(포타겔·알마겔·겔포스)은 경로가 `ORAL`이면 먹는 약 그대로다.
- 먹는 겔 이름 넓히기: 예외가 포타겔·알마겔·겔포스 세 이름뿐이라 '트리겔'·'갈마겔'처럼 짧게 적힌 다른 먹는 겔은 바르는 약이 됐다. 식약처 허가정보(`app/data/drug_permit.csv`)에서 이름에 '겔'이 들고 현탁액·정·액으로 허가된 먹는 약 상표 19개로 넓혔다. 바르는 '유트리겔'(티로트리신)은 '트리겔'을 품고 있어 따로 뺐다. 경로를 모르는 카드도 이 이름이면 먹는 약(`ORAL`, 제형은 단위로)으로 본다.
- 다른 겹치는 낱말 찾기: 허가 품목명 28,183개(취소·수출·주사 제외)에 `inferForm`·`isTopical`을 돌려 성상과 비교했다. '파스' 규칙이 상표 속 '파스'(데파스정·듀파스톤정·에파스틴정 등 먹는 정제 18개)를 붙이는 약 `EXTERNAL`로 보고 1회 양 단위도 '개'로 짐작했다. 이름에 정·정제·캡슐이 있으면 '파스'로 보지 않는다. OCR에는 있고 화면에는 없던 '점비'(코에 넣는 약 14개)를 바깥 약 낱말에 더했다. '질정'(질에 넣는 정제)도 넣어 보았지만 세프프로질정·도네페질정 같은 먹는 정제가 걸려서 넣지 않았다. 바뀐 이름은 이 32개뿐이다.
- thgPwls98, egod8514-hash → JR1121-oss · #216

**로그인이 만료돼도 가이드·약 검색 화면이 로그인 화면으로 가지 않음**
- 원인: 다른 API 모듈은 401이면 `authSession.handleUnauthorized()`로 토큰을 지우고 로그인 화면으로 보내는데, 가이드(`prescriptionGuide.js`)는 서버 문구만 보여 주고 약 검색(`drugs.js`)은 빈 목록을 돌려줬다.
- 해결: 두 모듈도 401이면 `handleUnauthorized()`를 부른다. 약 검색의 다른 실패는 지금처럼 빈 목록이다.
- 리뷰 반영: 확인 화면에서 약 이름을 고치는 중에 검색이 401이면 브라우저의 '나가시겠어요?' 창이 먼저 떴고, 취소하면 만료 안내 없이 다음 요청에서 튕기며 고친 내용이 사라졌다. `confirm.jsx`의 `beforeunload` 경고는 토큰이 없으면(만료 처리로 지운 뒤) 띄우지 않는다.
- 이어서: 챗봇(`prescriptionFlow.js`)은 401이면 토큰만 지우고 오류 문구를 보여 줘 화면이 그대로였다(#215 리뷰). 챗봇도 `handleUnauthorized()`를 불러 로그인 화면으로 보낸다. 토큰 키는 `authSession.TOKEN_KEY`를 쓴다.
- JR1121-oss · #215, thgPwls98 → JR1121-oss · #215, #218

**먹인 약 이름에 취소선이 그어져 지운 약처럼 보이고, 크림·연고도 '먹였어요'로 나옴**
- 원인: 홈과 돌보미 화면은 체크한 약 이름에 취소선을 긋고 줄 전체를 흐리게 했다. 체크 문구는 약 종류와 관계없이 '먹였어요'·'다 먹였어요'로 고정돼 있었다(알림과 필요시 약 카드만 약 종류를 봤다).
- 해결: 취소선과 흐림을 없애고, 끝낸 약은 초록 체크 아이콘·'완료' 배지, 다 끝낸 처방 상자는 옅은 세이지 배경으로 구분한다. 체크 문구는 `careVerb.js` 한 곳에서 약 종류로 정한다(먹는 약 '먹였어요', 바르는 약 '발랐어요', 안약·좌약·패치 '사용했어요', 섞이면 '챙겼어요'). 홈 카드·탭·버튼, 돌보미 화면, 기록 달력 범례·날짜 팝업, 누가·언제 줄(`givenSummary`)에 같이 쓴다.
- 결과: 웹 검증(크림 2개 처방)에서 '저녁 약 바를 시간이에요' → '다 발랐어요' → '발랐어요 · 보호자 · 오후 11:03', 크림+시럽 묶음은 '다 챙겼어요'. 체크 취소도 그대로 된다.
- egod8514-hash · #227

**이름을 가리고 찍으면 형제자매 처방을 다른 아이에게 올려도 알 수 없음**
- 원인: OCR 파서는 환자 성명을 읽지만 결과 형식(`ocr_result_formatter`)에 넣지 않고(NFR-SEC-007), 처방은 고른 아이 번호로만 저장한다. 사진 속 이름과 고른 아이를 맞춰 보는 단계가 없었다.
- 해결: 처방 올리기의 가리기 안내를 '1. 이름 확인 → 2. 가리고 찍기'로 바꾸고 '○○의 처방전이 맞아요' 확인을 해야 읽기를 시작한다. 확인 표시는 저장하지 않아 아이·사진 종류를 바꾸면 다시 확인한다. 확인 화면 맨 위에 '○○(만 n세)의 처방으로 등록해요'를 보인다. OCR 이름 자동 비교는 하지 않았다(아래 남아 있는 문제).
- egod8514-hash · #227

**병명 고치기 요청에서 키 이름을 틀리면 기존 병명이 지워짐**
- 원인: `PUT /prescriptions/{id}/diagnosis`의 `diagnosis_user_input`이 기본값 `None`인 선택 필드였고 모르는 키는 무시했다. 웹 검증 중 키를 `diagnosis`로 잘못 보낸 요청이 200으로 처리돼 병명이 NULL로 저장되고 가이드가 '병명 확인 전'으로 다시 만들어졌다.
- 해결: `diagnosis_user_input`을 필수 키로 바꾸고(지우려면 `null`을 명시) 모르는 키는 받지 않는다(`extra="forbid"`). 키가 없으면 400 '필수 항목', 모르는 키가 있으면 422이고 병명·가이드는 그대로다. 화면은 이미 이 키를 늘 보내서 바뀌는 것이 없다.
- 결과: 실행 중인 서버에 잘못된 요청 4가지를 보내 400·400·400·422, 처방 병명과 가이드 수정 시각이 그대로인 것을 확인했다.
- egod8514-hash · #227

**가이드 화면에서 아이를 바꾸면 이전 아이의 약이 남음**
- 원인: 가이드 화면은 이동할 때 받은 가이드 번호만 보고 그려, 위쪽 아이 이름만 바뀌고 본문은 이전 아이의 가이드였다.
- 해결: 화면을 보는 중에 다른 아이로 바꾸면 그 아이의 가이드 목록으로 간다. 기록에서 다른 아이의 가이드를 연 경우는 그대로 보여 준다.
- egod8514-hash · #260

**처방 여러 개를 동시에 처음 체크하면 교착(1213)으로 500이 나고 일부만 저장됨**
- 원인: `medication_doses._upsert`가 아직 없는 복약 기록을 `select_for_update`로 찾아 MySQL이 빈 구간을 잠갔다. 다른 처방의 첫 체크도 같은 구간을 잠그면 서로의 INSERT를 막는다. 다시 시도하는 것은 `IntegrityError`뿐이라 교착은 500으로 나갔다.
- 해결: `save_doses`가 트랜잭션 첫 문장에서 약 행을 이미 잠그므로 기록 행은 잠그지 않고 찾는다. 같은 약의 저장은 지금처럼 차례로 처리된다.
- 결과: 실제 MySQL 8에서 처방 4개를 동시에 처음 저장하면 오류가 난 회차 20/20 → 0/20, 저장된 행 33/100 → 100/100. 같은 기록을 동시에 10번 저장해도 중복 행 0, 약 행 잠금을 기다린 취소가 마지막 값으로 남는 것 5/5(수정 전과 같음).
- egod8514-hash · #257

**알림창에서 체크하고 홈에서 바로 취소하면 '먹임'으로 남고, 저장됐는데도 저장 실패라고 안내함**
- 원인: 알림창 저장은 홈 카드의 저장 중 잠금을 쓰지 않아, 늦게 도착한 체크 요청이 나중에 누른 취소를 덮었다. 응답을 못 받으면 저장 여부와 관계없이 실패로 안내했고, 저장 요청에 시간 제한이 없어 응답이 오지 않으면 버튼이 계속 잠겼다.
- 해결: `setGiven`이 같은 처방·날짜의 저장을 누른 순서대로 하나씩 보내고, 그 약을 마지막으로 누른 요청의 응답만 화면에 반영한다. 응답이 없으면(10초) 서버 기록을 읽어 '저장하지 못했어요'와 '저장됐는지 확인하지 못했어요 … 체크를 먼저 확인해 주세요'를 나눈다.
- 결과: 마지막에 누른 값과 다르게 끝난 경우 5/5 → 0/5, 응답이 오지 않을 때 버튼이 잠긴 경우 5/5 → 0/5.
- egod8514-hash · #257

**다른 보호자가 바꾼 복약 체크가 새로고침 전까지 보이지 않고, 공유가 해제된 아이의 약이 화면에 남음**
- 원인: 기록 화면은 들어올 때와 탭으로 돌아올 때만 서버 기록을 읽었다. 공유 해제는 서버가 바로 막지만 이미 그린 화면은 그대로였다.
- 해결: 기록을 보여 주는 화면이 보이는 동안 복약 기록만 5초마다 읽는다. 읽는 사이 이 화면에서 저장했으면 그 결과는 버린다. 404면 아이 목록을 다시 받아 화면에서 뺀다. 화면이 가려지거나 다른 화면으로 가면 멈춘다. 조회도 10초 뒤 포기해, 응답 없는 조회 하나 때문에 그 뒤 조회가 모두 멈추지 않게 한다.
- 결과: 다른 보호자 화면 반영 새로고침 필요 → p50 2.1초·p95 4.3초, 놓친 변경 0/24.
- egod8514-hash · #257

**가이드에서 '집에서 함께 쓰는 약' 확인 결과만 늦게 나옴**
- 원인: 식약처 DUR 표 두 개를 차례로 받았고, 받은 결과를 프로세스 메모리에만 두어 다른 프로세스는 다시 받았다.
- 해결: 두 표를 함께 받고 결과를 Redis로 나눠 쓴다(`dur_api`). 처방을 확정하거나 집 약을 적으면 뒤에서 미리 받는다. 화면은 같은 성분 결과를 먼저 보여 주고 DUR을 확인하는 동안 진행 중임을 알린다.
- 결과: 처음 조회 14.5초 → 6.3초, 받아 둔 결과가 있는 새 프로세스 1.2초
- JR1121-oss · #241

**이름 확인에 체크하지 않아도 '처방 내용 읽기'를 누를 수 있음**
- 원인: 버튼을 막는 조건이 아이의 동의 여부만 보고 이름 확인 체크는 보지 않았다.
- 해결: 체크하기 전에는 버튼을 막고, 왜 누를 수 없는지 버튼 위에 적는다(`upload.jsx`).
- JR1121-oss · #241

**확정한 처방을 다시 확정하면 고른 약 제품(item_seq·성분)이 지워짐**
- 원인: 처방 상세 응답에 `item_seq`·`ingredient`가 없었다. 화면은 이 값을 `null`로 돌려보냈고, 확정 API는 받은 값으로 덮어썼다.
- 해결: 상세 응답에 두 칸을 넣고 화면이 그대로 돌려보낸다. 허가정보에서 빠진 품목은 `null`로 준다(그대로 돌려보내면 확정이 422로 막힌다).
- thgPwls98 · #246

**확정한 처방의 증상 메모가 건강기록에 안 보임**
- 원인: 화면이 확정한 처방의 건강기록을 만들 때 메모를 늘 빈 글자로 넣었다. '확인 전' 기록만 서버의 `symptom_notes`를 썼다.
- 해결: 확정한 기록도 `symptom_notes`를 쓴다. 방금 확정한 화면 기록에도 넘긴다.
- thgPwls98 · #246

**크림·흡입약인데 홈·달력·돌보미 화면이 '먹였어요'라고 함**
- 원인: 말은 `careVerb.js`가 약 종류로 정하는데, 홈 복약 일정은 제형·경로를 옮기지 않았고 돌보미 공유 응답에는 두 칸이 없어 약 이름만 봤다.
- 해결: 두 값을 화면까지 넘긴다. 연고·크림·겔이 아닌 외용약(흡입·분무 등)은 '발랐어요'가 아니라 '사용했어요'로 한다.
- 결과: 크림+흡입약 처방으로 홈·달력·돌보미 화면을 확인해 '먹였어요' → '챙겼어요'.
- thgPwls98 · #246

**특이사항을 적었는데 '병명 · 증상을 모른다'고 보임, 기호만 확인하면 무엇을 근거로 했는지 안 보임**
- 원인: `build_life_context`가 증상 버튼만 보고 특이사항(`symptom_notes`)은 보지 않았다. 병명 없이 질병분류기호만 확인한 처방은 질환 안내(`disease`)라서 '확인된 정보'를 아예 주지 않았다.
- 해결: '적어 주신 특이사항'을 확인된 정보와 따로 적은 그대로 보이고, 그 글로 병명·증상을 정하지 않는다고 알린다. 병명 없이 기호만 확인했으면 '확인해 주신 질병분류기호를 기준으로 안내해요'와 기호·공식 병명을 보인다. 확인하지 않은 기호는 보이지 않는다. 화면 형식 `fe-12`.
- 결과: 저장된 실제 LLM 답 38개 재생에서 특이사항이 보이는 가이드 0 → 8개(특이사항을 적은 병명 모름 전부), 기호 근거가 보이는 가이드 0 → 2개(기호만 확인 전부). 위험 신호·약 카드 변화 0
- egod8514-hash · #243

**기간이 없는데 '위 기간은 보통의 경우라'라고 말함**
- 원인: 회복 경과 칸에 늘 붙는 공통 문장(`common.course.varies`)이, 기간을 말하는 문장이 뽑히지 않아도 그대로 나왔다.
- 해결: 템플릿은 고치지 않고 화면을 만들 때, 같은 칸의 보이는 문장에 기간이 없으면 '위 기간은 …' 한 문장만 뺀다. 뒤의 '나아지지 않거나 새로운 증상이 생기면 다시 진료를 받으세요'는 남긴다.
- 결과: 저장된 실제 LLM 답 38개 재생에서 이 문장이 나온 22개 중 기간이 없던 15개에서 빠지고, 기간이 있는 7개는 그대로. 진료 문장은 22개 모두 남고 안내 개수도 같다.
- egod8514-hash · #243
**아이 정보 '특이사항'이 가이드에 반영된다고 잘못 안내함**
- 원인: 특이사항은 저장과 표시만 되고 가이드·챗봇 입력에 들어가지 않는데, 화면에는 '가이드를 만들 때 함께 고려해요'라고 적혀 있었다.
- 해결: 안내 문구를 지웠다. 칸과 저장은 그대로다. 실제로 반영할지는 팀이 정한다(아래 남아 있는 문제).
- thgPwls98 · #252

**연고 시간에도 알림창에 '약 먹일 시간이에요'가 나옴**
- 원인: 알림 내용 미리보기가 꺼져 있으면(기본값) 서비스 워커(`sw.js`)가 서버 문구('바를', '먹일', '챙길')를 버리고 '먹일'로 고정한 글을 띄웠다.
- 해결: 어떤 약에도 맞는 '약 챙길 시간이에요'로 바꾸고 설정 화면의 예시도 같은 글로 맞췄다. 미리보기를 켠 기기는 서버 문구 그대로다.
- thgPwls98 · #252

**처방 올리기·개인정보 화면에서 새로고침하면 종 알림이 비어 있음**
- 원인: 서버 기록을 정해 둔 화면(`RECORD_PATHS`)에서만 불러왔다. 종 알림은 모든 화면에 있어서, 다른 화면에서 새로고침하면 홈에 들르기 전까지 '지금 먹일 약이 없어요'로 나왔다.
- 해결: 아직 한 번도 받지 못했으면 어느 화면이든 불러온다(`records.jsx`). 실패하면 화면을 옮길 때만 다시 해 봐서 요청이 되풀이되지 않는다.
- thgPwls98 · #252

**먹는 약의 이름을 흡입액·점안액으로 고쳐도 알림이 '먹일'로 나감**
- 원인: 확정 요청(`toConfirmItem`)이 연고·크림 같은 바르는 약으로 바뀔 때만 새 이름으로 경로·제형을 다시 정했다. 흡입액·점안액은 `ORAL`·`SYRUP`이 그대로 저장됐다(#246 '남아 있는 문제').
- 해결: 경로가 `ORAL`인데 새 이름이 외용약이면 경로와 제형을 새 이름으로 정한다. 이때 잘못 바뀔 수 있는 이름 두 가지도 막았다. '알마겔에프'처럼 뒤에 글자가 붙은 먹는 겔과, 성분 설명에 '분무건조'가 든 정제다.
- 결과: '점안액' `ORAL`·`SYRUP` → `EXTERNAL`·`EYE_DROP`, '흡입액' → `EXTERNAL`·`ETC`, '포타겔현탁액'은 `ORAL` 그대로. 허가 품목 이름 35,186개에서 이름 추정이 바뀐 것은 분무건조 정제 2개(외용 → 먹는 정제)뿐이다.
- thgPwls98 · #252
**부보호자가 먹인 약도 홈에 '먹였어요 · 보호자'로만 나옴**
- 원인: DB에는 체크한 보호자 번호(`checked_by_guardian_id`)가 저장돼 있는데, 응답을 만들 때 이름표(`checked_by_label`)가 비어 있으면 늘 '보호자'로 채웠다. 필요할 때 먹는 약 기록도 같았다.
- 해결: 응답을 만들 때 보호자 번호로 이름을 찾아 '주보호자 이름'·'부보호자 이름'으로 보낸다(`dose_checkers.py`). 저장하는 값은 그대로라 예전 기록에도 이름이 나오고, 기록이 많아도 이름 조회는 두 번까지만 한다. 연결을 끊었거나 탈퇴한 사람은 이름 없이 '보호자'로 둔다. 로그인하지 않는 돌보미 링크 화면에는 전처럼 이름을 보내지 않는다. 리뷰에서 아이별 조건(`child_id`)을 빼도 테스트가 통과하는 것을 찾아, 두 아이 중 한 아이에서만 연결을 끊는 테스트를 더했다. 초대 수락 화면에는 체크하면 이름이 보인다고 알린다.
- thgPwls98 → JR1121-oss · #254

**배포한 뒤 홈에서 '오늘 먹을 약을 불러오고 있어요'가 5초쯤 이어짐**
- 원인: 처음에는 식약처 약효 조회의 제한 시간(5초)을 의심했지만, 서버에서 재 보니 외부 요청은 없었다. 약효 조회와 허가 성분 색인이 처음 쓸 때 허가정보 파일(35,194건)을 읽는 시간이었다. 이 기억은 서버 프로세스마다 따로라, 프로세스 3개가 뜨는 운영 서버에서는 다시 켤 때마다 세 번 느렸다. nginx 압축도 꺼져 있어 화면 js 725KB를 그대로 보냈다.
- 해결: 서버가 요청을 받기 전에 두 파일을 미리 읽는다(`drug_data_warmup.py`). 읽다가 실패해도 서버는 켜지고 예전처럼 처음 쓸 때 읽는다. 배포용 nginx 설정 두 개는 `/assets/`의 js·css만 압축한다(`/api` 응답은 압축하지 않음).
- 결과: 켜진 뒤 첫 약효 조회 4.66초(운영 서버) → 0초(로컬, 읽는 시간은 서버가 켜지는 때로 옮겨짐). 처음 받는 js 725KB → 222KB, css 60KB → 12KB(로컬 nginx에서 배포용 설정으로 확인).
- JR1121-oss · #262

## 8. 코드 리뷰에서 잡은 문제
리뷰 코멘트 139개 중 실제 버그나 위험을 찾아 코드가 바뀐 것만 모았다.
항목 끝에 **찾은 사람 → 고친 사람**을 적었다.

- [API 명세서의 가이드 응답 키 불일치, 7일 뒤 삭제된 사진의 DB 키가 남음](troubleshooting/code-review/2026-11-24_API_%EB%AA%85%EC%84%B8%EC%84%9C%EC%9D%98_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%9D%91%EB%8B%B5_%ED%82%A4_%EB%B6%88%EC%9D%BC%EC%B9%98_7%EC%9D%BC_%EB%92%A4_%EC%82%AD%EC%A0%9C%EB%90%9C_%EC%82%AC%EC%A7%84%EC%9D%98_DB_%ED%82%A4%EA%B0%80_%EB%82%A8_PR7_kangkiwi.md)
- [약 데이터 스크립트·확정 요청의 작은 위험 (#41)](troubleshooting/code-review/2026-11-27_%EC%95%BD_%EB%8D%B0%EC%9D%B4%ED%84%B0_%EC%8A%A4%ED%81%AC%EB%A6%BD%ED%8A%B8_%ED%99%95%EC%A0%95_%EC%9A%94%EC%B2%AD%EC%9D%98_%EC%9E%91%EC%9D%80_%EC%9C%84%ED%97%98_41_PR41_JR1121-oss.md)
- [#60과 #61이 로그아웃·라우트 가드를 각자 구현해 충돌함, 챗봇 key에 토큰 원문이 들어감](troubleshooting/code-review/2026-12-01_60%EA%B3%BC_61%EC%9D%B4_%EB%A1%9C%EA%B7%B8%EC%95%84%EC%9B%83_%EB%9D%BC%EC%9A%B0%ED%8A%B8_%EA%B0%80%EB%93%9C%EB%A5%BC_%EA%B0%81%EC%9E%90_%EA%B5%AC%ED%98%84%ED%95%B4_%EC%B6%A9%EB%8F%8C%ED%95%A8_%EC%B1%97%EB%B4%87_key%EC%97%90_%ED%86%A0%ED%81%B0_PR61_soooni1229-art.md)
- [LLM이 응급을 '판단'해도 되는가](troubleshooting/code-review/2026-12-01_LLM%EC%9D%B4_%EC%9D%91%EA%B8%89%EC%9D%84_%ED%8C%90%EB%8B%A8_%ED%95%B4%EB%8F%84_%EB%90%98%EB%8A%94%EA%B0%80_PR57_thgPwls98.md)
- ["경련이 멈추지 않아요"가 확실한 응급에서 빠짐](troubleshooting/code-review/2026-12-01_%EA%B2%BD%EB%A0%A8%EC%9D%B4_%EB%A9%88%EC%B6%94%EC%A7%80_%EC%95%8A%EC%95%84%EC%9A%94_%EA%B0%80_%ED%99%95%EC%8B%A4%ED%95%9C_%EC%9D%91%EA%B8%89%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%90_PR57_kangkiwi.md)
- [고른 제품과 OCR 보험코드가 서로 다른 제품을 가리킴](troubleshooting/code-review/2026-12-01_%EA%B3%A0%EB%A5%B8_%EC%A0%9C%ED%92%88%EA%B3%BC_OCR_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C%EA%B0%80_%EC%84%9C%EB%A1%9C_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88%EC%9D%84_%EA%B0%80%EB%A6%AC%ED%82%B4_PR52_JR1121-oss.md)
- [외용약 약사 확인 문구에 "먹이기 전에"가 남음](troubleshooting/code-review/2026-12-01_%EC%99%B8%EC%9A%A9%EC%95%BD_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EB%AC%B8%EA%B5%AC%EC%97%90_%EB%A8%B9%EC%9D%B4%EA%B8%B0_%EC%A0%84%EC%97%90_%EA%B0%80_%EB%82%A8%EC%9D%8C_PR58_JR1121-oss.md)
- [중복 처방 비교 오탐, 빈 병원명끼리 같은 병원으로 봄, 체크 해제 후 슬롯이 접힘](troubleshooting/code-review/2026-12-01_%EC%A4%91%EB%B3%B5_%EC%B2%98%EB%B0%A9_%EB%B9%84%EA%B5%90_%EC%98%A4%ED%83%90_%EB%B9%88_%EB%B3%91%EC%9B%90%EB%AA%85%EB%81%BC%EB%A6%AC_%EA%B0%99%EC%9D%80_%EB%B3%91%EC%9B%90%EC%9C%BC%EB%A1%9C_%EB%B4%84_%EC%B2%B4%ED%81%AC_%ED%95%B4%EC%A0%9C_%ED%9B%84_%EC%8A%AC%EB%A1%AF%EC%9D%B4_PR60_egod8514-hash.md)
- [필요시 간격 '4~6시간'을 '4시간'으로 저장하고, "철분제와는 2시간 간격"을 복용 간격으로 읽음](troubleshooting/code-review/2026-12-01_%ED%95%84%EC%9A%94%EC%8B%9C_%EA%B0%84%EA%B2%A9_4_6%EC%8B%9C%EA%B0%84_%EC%9D%84_4%EC%8B%9C%EA%B0%84_%EC%9C%BC%EB%A1%9C_%EC%A0%80%EC%9E%A5%ED%95%98%EA%B3%A0_%EC%B2%A0%EB%B6%84%EC%A0%9C%EC%99%80%EB%8A%94_2%EC%8B%9C%EA%B0%84_%EA%B0%84%EA%B2%A9_%EC%9D%84_PR52_JR1121-oss.md)
- [fallback 가이드에 의료진용 문장이 나감 (코데인, 인공호흡기, 보건소 신고 등)](troubleshooting/code-review/2026-12-02_fallback_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EC%9D%98%EB%A3%8C%EC%A7%84%EC%9A%A9_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%82%98%EA%B0%90_%EC%BD%94%EB%8D%B0%EC%9D%B8_%EC%9D%B8%EA%B3%B5%ED%98%B8%ED%9D%A1%EA%B8%B0_%EB%B3%B4%EA%B1%B4%EC%86%8C_%EC%8B%A0%EA%B3%A0_PR78_JR1121-oss%C2%B7thgPwls98.md)
- ["급성 비염"에 알레르기비염 문장이 나가고, "아침·저녁 각 1회"를 "콧구멍마다"로 읽음](troubleshooting/code-review/2026-12-02_%EA%B8%89%EC%84%B1_%EB%B9%84%EC%97%BC_%EC%97%90_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EB%B9%84%EC%97%BC_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%82%98%EA%B0%80%EA%B3%A0_%EC%95%84%EC%B9%A8_%EC%A0%80%EB%85%81_%EA%B0%81_1%ED%9A%8C_%EB%A5%BC_%EC%BD%A7%EA%B5%AC%EB%A9%8D%EB%A7%88%EB%8B%A4_PR72_JR1121-oss.md)
- [날짜 붙여넣기가 씹히고, '다시 찍기'에서 팝업이 두 번 뜨며 취소하면 뒤로가기 가드가 풀림](troubleshooting/code-review/2026-12-02_%EB%82%A0%EC%A7%9C_%EB%B6%99%EC%97%AC%EB%84%A3%EA%B8%B0%EA%B0%80_%EC%94%B9%ED%9E%88%EA%B3%A0_%EB%8B%A4%EC%8B%9C_%EC%B0%8D%EA%B8%B0_%EC%97%90%EC%84%9C_%ED%8C%9D%EC%97%85%EC%9D%B4_%EB%91%90_%EB%B2%88_%EB%9C%A8%EB%A9%B0_%EC%B7%A8%EC%86%8C%ED%95%98%EB%A9%B4_%EB%92%A4%EB%A1%9C%EA%B0%80%EA%B8%B0_PR70_egod8514-hash.md)
- [맞는 보험코드를 '다른 제품'으로 판정해 확정이 422로 막힘 (크라맥스·오구멘틴 등)](troubleshooting/code-review/2026-12-02_%EB%A7%9E%EB%8A%94_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C%EB%A5%BC_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88_%EC%9C%BC%EB%A1%9C_%ED%8C%90%EC%A0%95%ED%95%B4_%ED%99%95%EC%A0%95%EC%9D%B4_422%EB%A1%9C_%EB%A7%89%ED%9E%98_%ED%81%AC%EB%9D%BC%EB%A7%A5%EC%8A%A4_%EC%98%A4%EA%B5%AC%EB%A9%98_PR77_egod8514-hash.md)
- [목록 개수와 글자 수가 동시에 넘으면 재검증이 실패하거나 IndexError가 남](troubleshooting/code-review/2026-12-02_%EB%AA%A9%EB%A1%9D_%EA%B0%9C%EC%88%98%EC%99%80_%EA%B8%80%EC%9E%90_%EC%88%98%EA%B0%80_%EB%8F%99%EC%8B%9C%EC%97%90_%EB%84%98%EC%9C%BC%EB%A9%B4_%EC%9E%AC%EA%B2%80%EC%A6%9D%EC%9D%B4_%EC%8B%A4%ED%8C%A8%ED%95%98%EA%B1%B0%EB%82%98_IndexError_PR65_JR1121-oss.md)
- [보험코드 숫자 하나만 틀려도 토브렉스가 토브라덱스(스테로이드 복합)로 바뀜](troubleshooting/code-review/2026-12-02_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C_%EC%88%AB%EC%9E%90_%ED%95%98%EB%82%98%EB%A7%8C_%ED%8B%80%EB%A0%A4%EB%8F%84_%ED%86%A0%EB%B8%8C%EB%A0%89%EC%8A%A4%EA%B0%80_%ED%86%A0%EB%B8%8C%EB%9D%BC%EB%8D%B1%EC%8A%A4_%EC%8A%A4%ED%85%8C%EB%A1%9C%EC%9D%B4%EB%93%9C_%EB%B3%B5%ED%95%A9_%EB%A1%9C_%EB%B0%94%EB%80%9C_PR68_thgPwls98.md)
- [알레르기와 충돌하는 약이 없는데도 생활 안내 메모가 지워짐](troubleshooting/code-review/2026-12-02_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EC%99%80_%EC%B6%A9%EB%8F%8C%ED%95%98%EB%8A%94_%EC%95%BD%EC%9D%B4_%EC%97%86%EB%8A%94%EB%8D%B0%EB%8F%84_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%EB%A9%94%EB%AA%A8%EA%B0%80_%EC%A7%80%EC%9B%8C%EC%A7%90_PR69_JR1121-oss.md)
- [지난 처방이 있으면 용량 질문에 고정 문구만 나가고 현재 용량이 빠짐](troubleshooting/code-review/2026-12-02_%EC%A7%80%EB%82%9C_%EC%B2%98%EB%B0%A9%EC%9D%B4_%EC%9E%88%EC%9C%BC%EB%A9%B4_%EC%9A%A9%EB%9F%89_%EC%A7%88%EB%AC%B8%EC%97%90_%EA%B3%A0%EC%A0%95_%EB%AC%B8%EA%B5%AC%EB%A7%8C_%EB%82%98%EA%B0%80%EA%B3%A0_%ED%98%84%EC%9E%AC_%EC%9A%A9%EB%9F%89%EC%9D%B4_%EB%B9%A0%EC%A7%90_PR76_soooni1229-art.md)
- [챗봇 약 정보에 제형이 없어 외용약·흡입기에 "먹이다"를 쓸 수 있음, 가이드 실패 문구가 보호자에게 나감](troubleshooting/code-review/2026-12-02_%EC%B1%97%EB%B4%87_%EC%95%BD_%EC%A0%95%EB%B3%B4%EC%97%90_%EC%A0%9C%ED%98%95%EC%9D%B4_%EC%97%86%EC%96%B4_%EC%99%B8%EC%9A%A9%EC%95%BD_%ED%9D%A1%EC%9E%85%EA%B8%B0%EC%97%90_%EB%A8%B9%EC%9D%B4%EB%8B%A4_%EB%A5%BC_%EC%93%B8_%EC%88%98_%EC%9E%88%EC%9D%8C_%EA%B0%80%EC%9D%B4%EB%93%9C_PR73_kangkiwi.md)
- [관리용 흡입기도 '쌕쌕거릴 때 흡입' 대상으로 보고, 다른 약 용량 때문에 지난 용량 숫자가 숨겨지지 않음](troubleshooting/code-review/2026-12-03_%EA%B4%80%EB%A6%AC%EC%9A%A9_%ED%9D%A1%EC%9E%85%EA%B8%B0%EB%8F%84_%EC%8C%95%EC%8C%95%EA%B1%B0%EB%A6%B4_%EB%95%8C_%ED%9D%A1%EC%9E%85_%EB%8C%80%EC%83%81%EC%9C%BC%EB%A1%9C_%EB%B3%B4%EA%B3%A0_%EB%8B%A4%EB%A5%B8_%EC%95%BD_%EC%9A%A9%EB%9F%89_%EB%95%8C%EB%AC%B8%EC%97%90_%EC%A7%80%EB%82%9C_PR94_kangkiwi.md)
- [첨가제 경고가 같은 성분 알레르기 경고를 가리고, '확인 못 함' 약은 LLM 알레르기 이유를 거르지 않음](troubleshooting/code-review/2026-12-03_%EC%B2%A8%EA%B0%80%EC%A0%9C_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EA%B0%99%EC%9D%80_%EC%84%B1%EB%B6%84_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EA%B2%BD%EA%B3%A0%EB%A5%BC_%EA%B0%80%EB%A6%AC%EA%B3%A0_%ED%99%95%EC%9D%B8_%EB%AA%BB_%ED%95%A8_%EC%95%BD%EC%9D%80_LLM_%EC%95%8C_PR88_JR1121-oss.md)
- ['설사'·'토해요'로 입력하면 탈수 진료 문장이 빠짐](troubleshooting/code-review/2026-12-04_%EC%84%A4%EC%82%AC_%ED%86%A0%ED%95%B4%EC%9A%94_%EB%A1%9C_%EC%9E%85%EB%A0%A5%ED%95%98%EB%A9%B4_%ED%83%88%EC%88%98_%EC%A7%84%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%B9%A0%EC%A7%90_PR91_JR1121-oss.md)
- [운전 문장을 빼면 어지러움 안내도 사라지고, '졸도'를 졸음으로 봄](troubleshooting/code-review/2026-12-04_%EC%9A%B4%EC%A0%84_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EB%B9%BC%EB%A9%B4_%EC%96%B4%EC%A7%80%EB%9F%AC%EC%9B%80_%EC%95%88%EB%82%B4%EB%8F%84_%EC%82%AC%EB%9D%BC%EC%A7%80%EA%B3%A0_%EC%A1%B8%EB%8F%84_%EB%A5%BC_%EC%A1%B8%EC%9D%8C%EC%9C%BC%EB%A1%9C_%EB%B4%84_PR91_JR1121-oss.md)
- [#108·#109가 둘 다 마이그레이션 10번을 추가해 dev에서 번호가 겹침](troubleshooting/code-review/2026-12-07_108_109%EA%B0%80_%EB%91%98_%EB%8B%A4_%EB%A7%88%EC%9D%B4%EA%B7%B8%EB%A0%88%EC%9D%B4%EC%85%98_10%EB%B2%88%EC%9D%84_%EC%B6%94%EA%B0%80%ED%95%B4_dev%EC%97%90%EC%84%9C_%EB%B2%88%ED%98%B8%EA%B0%80_%EA%B2%B9%EC%B9%A8_PR108_kangkiwi.md)
- [가이드를 볼 때마다 공통 템플릿 파일을 다시 읽음](troubleshooting/code-review/2026-12-07_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EB%B3%BC_%EB%95%8C%EB%A7%88%EB%8B%A4_%EA%B3%B5%ED%86%B5_%ED%85%9C%ED%94%8C%EB%A6%BF_%ED%8C%8C%EC%9D%BC%EC%9D%84_%EB%8B%A4%EC%8B%9C_%EC%9D%BD%EC%9D%8C_PR115_JR1121-oss.md)
- [마이그레이션 폴더에 들어간 복사본 때문에 새 마이그레이션이 적용되지 않음](troubleshooting/code-review/2026-12-07_%EB%A7%88%EC%9D%B4%EA%B7%B8%EB%A0%88%EC%9D%B4%EC%85%98_%ED%8F%B4%EB%8D%94%EC%97%90_%EB%93%A4%EC%96%B4%EA%B0%84_%EB%B3%B5%EC%82%AC%EB%B3%B8_%EB%95%8C%EB%AC%B8%EC%97%90_%EC%83%88_%EB%A7%88%EC%9D%B4%EA%B7%B8%EB%A0%88%EC%9D%B4%EC%85%98%EC%9D%B4_%EC%A0%81%EC%9A%A9%EB%90%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR106_kangkiwi.md)
- ['병원에 가야 할 때' 생활 안내를 증상 관련 1개로 줄이면 필수 병원 방문 안내가 빠지는지](troubleshooting/code-review/2026-12-07_%EB%B3%91%EC%9B%90%EC%97%90_%EA%B0%80%EC%95%BC_%ED%95%A0_%EB%95%8C_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EB%A5%BC_%EC%A6%9D%EC%83%81_%EA%B4%80%EB%A0%A8_1%EA%B0%9C%EB%A1%9C_%EC%A4%84%EC%9D%B4%EB%A9%B4_%ED%95%84%EC%88%98_%EB%B3%91%EC%9B%90_%EB%B0%A9%EB%AC%B8_%EC%95%88_PR107_JR1121-oss.md)
- [복약 알림 스케줄러가 운영 배포에서 빠짐](troubleshooting/code-review/2026-12-07_%EB%B3%B5%EC%95%BD_%EC%95%8C%EB%A6%BC_%EC%8A%A4%EC%BC%80%EC%A4%84%EB%9F%AC%EA%B0%80_%EC%9A%B4%EC%98%81_%EB%B0%B0%ED%8F%AC%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%90_PR106_kangkiwi.md)
- [부보호자 초대 토큰이 nginx 접속 기록에 원문으로 남음](troubleshooting/code-review/2026-12-07_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90_%EC%B4%88%EB%8C%80_%ED%86%A0%ED%81%B0%EC%9D%B4_nginx_%EC%A0%91%EC%86%8D_%EA%B8%B0%EB%A1%9D%EC%97%90_%EC%9B%90%EB%AC%B8%EC%9C%BC%EB%A1%9C_%EB%82%A8%EC%9D%8C_PR109_kangkiwi.md)
- [서로 다른 초대 링크를 동시에 수락하면 부보호자가 5명을 넘음](troubleshooting/code-review/2026-12-07_%EC%84%9C%EB%A1%9C_%EB%8B%A4%EB%A5%B8_%EC%B4%88%EB%8C%80_%EB%A7%81%ED%81%AC%EB%A5%BC_%EB%8F%99%EC%8B%9C%EC%97%90_%EC%88%98%EB%9D%BD%ED%95%98%EB%A9%B4_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90%EA%B0%80_5%EB%AA%85%EC%9D%84_%EB%84%98%EC%9D%8C_PR109_kangkiwi.md)
- [약봉투를 더할 때 이름이 비슷한 다른 약끼리 짝지어짐](troubleshooting/code-review/2026-12-07_%EC%95%BD%EB%B4%89%ED%88%AC%EB%A5%BC_%EB%8D%94%ED%95%A0_%EB%95%8C_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%B9%84%EC%8A%B7%ED%95%9C_%EB%8B%A4%EB%A5%B8_%EC%95%BD%EB%81%BC%EB%A6%AC_%EC%A7%9D%EC%A7%80%EC%96%B4%EC%A7%90_PR116_JR1121-oss.md)
- [약봉투의 하루 최대 횟수를 정기약에 채워 확정할 때 사라짐](troubleshooting/code-review/2026-12-07_%EC%95%BD%EB%B4%89%ED%88%AC%EC%9D%98_%ED%95%98%EB%A3%A8_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EB%A5%BC_%EC%A0%95%EA%B8%B0%EC%95%BD%EC%97%90_%EC%B1%84%EC%9B%8C_%ED%99%95%EC%A0%95%ED%95%A0_%EB%95%8C_%EC%82%AC%EB%9D%BC%EC%A7%90_PR116_JR1121-oss.md)
- [투약의뢰서 공유 링크의 토큰이 URL 경로에 있어 접속 기록에 남음](troubleshooting/code-review/2026-12-07_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C_%EA%B3%B5%EC%9C%A0_%EB%A7%81%ED%81%AC%EC%9D%98_%ED%86%A0%ED%81%B0%EC%9D%B4_URL_%EA%B2%BD%EB%A1%9C%EC%97%90_%EC%9E%88%EC%96%B4_%EC%A0%91%EC%86%8D_%EA%B8%B0%EB%A1%9D%EC%97%90_%EB%82%A8%EC%9D%8C_PR114_egod8514-hash.md)
- [평가 하네스 해시가 few-shot 폴더의 `__pycache__`를 읽다가 멈춤](troubleshooting/code-review/2026-12-07_%ED%8F%89%EA%B0%80_%ED%95%98%EB%84%A4%EC%8A%A4_%ED%95%B4%EC%8B%9C%EA%B0%80_few-shot_%ED%8F%B4%EB%8D%94%EC%9D%98___pycache___%EB%A5%BC_%EC%9D%BD%EB%8B%A4%EA%B0%80_PR105_JR1121-oss.md)
- [필요할 때 먹는 약이 2개 이상이면 '시간표대로 챙겼나요?' 묶음 줄에 들어감](troubleshooting/code-review/2026-12-07_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%B4_2%EA%B0%9C_%EC%9D%B4%EC%83%81%EC%9D%B4%EB%A9%B4_%EC%8B%9C%EA%B0%84%ED%91%9C%EB%8C%80%EB%A1%9C_%EC%B1%99%EA%B2%BC%EB%82%98%EC%9A%94_%EB%AC%B6%EC%9D%8C_%EC%A4%84%EC%97%90_%EB%93%A4%EC%96%B4%EA%B0%90_PR115_JR1121-oss.md)
- [PIN을 5번 틀려 잠긴 초대가 '대기 중'으로 남음](troubleshooting/code-review/2026-12-08_PIN%EC%9D%84_5%EB%B2%88_%ED%8B%80%EB%A0%A4_%EC%9E%A0%EA%B8%B4_%EC%B4%88%EB%8C%80%EA%B0%80_%EB%8C%80%EA%B8%B0_%EC%A4%91_%EC%9C%BC%EB%A1%9C_%EB%82%A8%EC%9D%8C_PR125_kangkiwi.md)
- [RAG 옵션 전에 만든 평가 폴더에 RAG 켠 답이 섞일 수 있음](troubleshooting/code-review/2026-12-08_RAG_%EC%98%B5%EC%85%98_%EC%A0%84%EC%97%90_%EB%A7%8C%EB%93%A0_%ED%8F%89%EA%B0%80_%ED%8F%B4%EB%8D%94%EC%97%90_RAG_%EC%BC%A0_%EB%8B%B5%EC%9D%B4_%EC%84%9E%EC%9D%BC_%EC%88%98_%EC%9E%88%EC%9D%8C_PR118_kangkiwi.md)
- [같은 성분 다른 제품의 식약처 문서가 처방 약 이름과 보관법으로 들어감](troubleshooting/code-review/2026-12-08_%EA%B0%99%EC%9D%80_%EC%84%B1%EB%B6%84_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88%EC%9D%98_%EC%8B%9D%EC%95%BD%EC%B2%98_%EB%AC%B8%EC%84%9C%EA%B0%80_%EC%B2%98%EB%B0%A9_%EC%95%BD_%EC%9D%B4%EB%A6%84%EA%B3%BC_%EB%B3%B4%EA%B4%80%EB%B2%95%EC%9C%BC%EB%A1%9C_%EB%93%A4%EC%96%B4%EA%B0%90_PR118_kangkiwi.md)
- [건강정보 동의를 철회해도 아이 동의 링크가 살아 있음](troubleshooting/code-review/2026-12-08_%EA%B1%B4%EA%B0%95%EC%A0%95%EB%B3%B4_%EB%8F%99%EC%9D%98%EB%A5%BC_%EC%B2%A0%ED%9A%8C%ED%95%B4%EB%8F%84_%EC%95%84%EC%9D%B4_%EB%8F%99%EC%9D%98_%EB%A7%81%ED%81%AC%EA%B0%80_%EC%82%B4%EC%95%84_%EC%9E%88%EC%9D%8C_PR123_JR1121-oss.md)
- [동의 기록 전에 등록한 만 14세 이상 아이가 배포하자마자 처방 올리기가 막힘](troubleshooting/code-review/2026-12-08_%EB%8F%99%EC%9D%98_%EA%B8%B0%EB%A1%9D_%EC%A0%84%EC%97%90_%EB%93%B1%EB%A1%9D%ED%95%9C_%EB%A7%8C_14%EC%84%B8_%EC%9D%B4%EC%83%81_%EC%95%84%EC%9D%B4%EA%B0%80_%EB%B0%B0%ED%8F%AC%ED%95%98%EC%9E%90%EB%A7%88%EC%9E%90_%EC%B2%98%EB%B0%A9_%EC%98%AC%EB%A6%AC%EA%B8%B0%EA%B0%80_%EB%A7%89_PR123_JR1121-oss.md)
- [부보호자 초대 미리보기에서 PIN 없이 아이 이름이 보임](troubleshooting/code-review/2026-12-08_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90_%EC%B4%88%EB%8C%80_%EB%AF%B8%EB%A6%AC%EB%B3%B4%EA%B8%B0%EC%97%90%EC%84%9C_PIN_%EC%97%86%EC%9D%B4_%EC%95%84%EC%9D%B4_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%B3%B4%EC%9E%84_PR125_kangkiwi.md)
- [부보호자 초대 화면에서 오류가 나면 나갈 버튼이 없고, 저장해 둔 초대가 남음](troubleshooting/code-review/2026-12-08_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90_%EC%B4%88%EB%8C%80_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%98%A4%EB%A5%98%EA%B0%80_%EB%82%98%EB%A9%B4_%EB%82%98%EA%B0%88_%EB%B2%84%ED%8A%BC%EC%9D%B4_%EC%97%86%EA%B3%A0_%EC%A0%80%EC%9E%A5%ED%95%B4_%EB%91%94_%EC%B4%88%EB%8C%80%EA%B0%80_%EB%82%A8%EC%9D%8C_PR130_kangkiwi.md)
- [아이 여러 명의 알림을 동시에 처음 만들면 교착(1213)으로 500](troubleshooting/code-review/2026-12-08_%EC%95%84%EC%9D%B4_%EC%97%AC%EB%9F%AC_%EB%AA%85%EC%9D%98_%EC%95%8C%EB%A6%BC%EC%9D%84_%EB%8F%99%EC%8B%9C%EC%97%90_%EC%B2%98%EC%9D%8C_%EB%A7%8C%EB%93%A4%EB%A9%B4_%EA%B5%90%EC%B0%A9_1213_%EC%9C%BC%EB%A1%9C_500_PR120_kangkiwi.md)
- [약봉투 보관 칸과 주의 칸이 냉장을 반대로 말해도 알리지 않음](troubleshooting/code-review/2026-12-08_%EC%95%BD%EB%B4%89%ED%88%AC_%EB%B3%B4%EA%B4%80_%EC%B9%B8%EA%B3%BC_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%9D%B4_%EB%83%89%EC%9E%A5%EC%9D%84_%EB%B0%98%EB%8C%80%EB%A1%9C_%EB%A7%90%ED%95%B4%EB%8F%84_%EC%95%8C%EB%A6%AC%EC%A7%80_%EC%95%8A%EC%9D%8C_PR127_thgPwls98.md)
- [질병관리청 인용 하나가 원문 중간 문장을 빼고 이어 붙여짐](troubleshooting/code-review/2026-12-08_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EC%9D%B8%EC%9A%A9_%ED%95%98%EB%82%98%EA%B0%80_%EC%9B%90%EB%AC%B8_%EC%A4%91%EA%B0%84_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EB%B9%BC%EA%B3%A0_%EC%9D%B4%EC%96%B4_%EB%B6%99%EC%97%AC%EC%A7%90_PR118_kangkiwi.md)
- [챗봇 RAG의 질병관리청 문단에 약 이름·접종·성인 대상 문장이 남음](troubleshooting/code-review/2026-12-08_%EC%B1%97%EB%B4%87_RAG%EC%9D%98_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EB%AC%B8%EB%8B%A8%EC%97%90_%EC%95%BD_%EC%9D%B4%EB%A6%84_%EC%A0%91%EC%A2%85_%EC%84%B1%EC%9D%B8_%EB%8C%80%EC%83%81_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%82%A8%EC%9D%8C_PR118_kangkiwi.md)
- [처방전 용법 '냉장보관하지 마세요'가 보관 카드·투약의뢰서에 '냉장보관'으로 나감](troubleshooting/code-review/2026-12-08_%EC%B2%98%EB%B0%A9%EC%A0%84_%EC%9A%A9%EB%B2%95_%EB%83%89%EC%9E%A5%EB%B3%B4%EA%B4%80%ED%95%98%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%B3%B4%EA%B4%80_%EC%B9%B4%EB%93%9C_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EC%97%90_%EB%83%89%EC%9E%A5%EB%B3%B4%EA%B4%80_%EC%9C%BC%EB%A1%9C_%EB%82%98_PR127_thgPwls98.md)
- [철회 뒤에도 알레르기·특이사항을 다시 저장할 수 있음](troubleshooting/code-review/2026-12-08_%EC%B2%A0%ED%9A%8C_%EB%92%A4%EC%97%90%EB%8F%84_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%ED%8A%B9%EC%9D%B4%EC%82%AC%ED%95%AD%EC%9D%84_%EB%8B%A4%EC%8B%9C_%EC%A0%80%EC%9E%A5%ED%95%A0_%EC%88%98_%EC%9E%88%EC%9D%8C_PR123_JR1121-oss.md)
- [측정 도구 `--cases` 파일에만 있는 건 번호가 조용히 무시됨](troubleshooting/code-review/2026-12-08_%EC%B8%A1%EC%A0%95_%EB%8F%84%EA%B5%AC_--cases_%ED%8C%8C%EC%9D%BC%EC%97%90%EB%A7%8C_%EC%9E%88%EB%8A%94_%EA%B1%B4_%EB%B2%88%ED%98%B8%EA%B0%80_%EC%A1%B0%EC%9A%A9%ED%9E%88_%EB%AC%B4%EC%8B%9C%EB%90%A8_PR128_thgPwls98.md)
- [챗봇 검색 평가 질문에서 정답 없는 질문 2개가 '그냥 질문'으로 세짐, 정답·함정 기준이 애매한 질문](troubleshooting/code-review/2026-12-09_%EC%B1%97%EB%B4%87_%EA%B2%80%EC%83%89_%ED%8F%89%EA%B0%80_%EC%A7%88%EB%AC%B8%EC%97%90%EC%84%9C_%EC%A0%95%EB%8B%B5_%EC%97%86%EB%8A%94_%EC%A7%88%EB%AC%B8_2%EA%B0%9C%EA%B0%80_%EA%B7%B8%EB%83%A5_%EC%A7%88%EB%AC%B8_%EC%9C%BC%EB%A1%9C_%EC%84%B8%EC%A7%90_%EC%A0%95%EB%8B%B5_PR136_kangkiwi.md)
- [가입 인증번호를 1분마다 다시 받으면 맞혀 볼 수 있는 횟수가 계속 늘어남](troubleshooting/code-review/2026-12-10_%EA%B0%80%EC%9E%85_%EC%9D%B8%EC%A6%9D%EB%B2%88%ED%98%B8%EB%A5%BC_1%EB%B6%84%EB%A7%88%EB%8B%A4_%EB%8B%A4%EC%8B%9C_%EB%B0%9B%EC%9C%BC%EB%A9%B4_%EB%A7%9E%ED%98%80_%EB%B3%BC_%EC%88%98_%EC%9E%88%EB%8A%94_%ED%9A%9F%EC%88%98%EA%B0%80_%EA%B3%84%EC%86%8D_%EB%8A%98%EC%96%B4%EB%82%A8_PR140_thgPwls98.md)
- [가입하지 않은 사람의 이메일이 가입 인증 기록에 계속 남음](troubleshooting/code-review/2026-12-10_%EA%B0%80%EC%9E%85%ED%95%98%EC%A7%80_%EC%95%8A%EC%9D%80_%EC%82%AC%EB%9E%8C%EC%9D%98_%EC%9D%B4%EB%A9%94%EC%9D%BC%EC%9D%B4_%EA%B0%80%EC%9E%85_%EC%9D%B8%EC%A6%9D_%EA%B8%B0%EB%A1%9D%EC%97%90_%EA%B3%84%EC%86%8D_%EB%82%A8%EC%9D%8C_PR140_thgPwls98.md)
- [가입할 때 서버가 약관 버전을 확인하지 않음](troubleshooting/code-review/2026-12-10_%EA%B0%80%EC%9E%85%ED%95%A0_%EB%95%8C_%EC%84%9C%EB%B2%84%EA%B0%80_%EC%95%BD%EA%B4%80_%EB%B2%84%EC%A0%84%EC%9D%84_%ED%99%95%EC%9D%B8%ED%95%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR140_thgPwls98.md)
- [단위를 뺀 복합제 흡입제 이름('심비코트터부헬러160/4.5')을 찾지 못함](troubleshooting/code-review/2026-12-10_%EB%8B%A8%EC%9C%84%EB%A5%BC_%EB%BA%80_%EB%B3%B5%ED%95%A9%EC%A0%9C_%ED%9D%A1%EC%9E%85%EC%A0%9C_%EC%9D%B4%EB%A6%84_%EC%8B%AC%EB%B9%84%EC%BD%94%ED%8A%B8%ED%84%B0%EB%B6%80%ED%97%AC%EB%9F%AC160_4.5_%EC%9D%84_%EC%B0%BE%EC%A7%80_%EB%AA%BB%ED%95%A8_PR142_JR1121-oss.md)
- [OpenAI 임베딩을 고르면 동의받지 않은 국외 이전이 될 수 있음](troubleshooting/code-review/2026-12-11_OpenAI_%EC%9E%84%EB%B2%A0%EB%94%A9%EC%9D%84_%EA%B3%A0%EB%A5%B4%EB%A9%B4_%EB%8F%99%EC%9D%98%EB%B0%9B%EC%A7%80_%EC%95%8A%EC%9D%80_%EA%B5%AD%EC%99%B8_%EC%9D%B4%EC%A0%84%EC%9D%B4_%EB%90%A0_%EC%88%98_%EC%9E%88%EC%9D%8C_PR158_kangkiwi.md)
- [PIN 인증 실패 및 다른 브라우저 접속 시 안내 부족](troubleshooting/code-review/2026-12-11_PIN_%EC%9D%B8%EC%A6%9D_%EC%8B%A4%ED%8C%A8_%EB%B0%8F_%EB%8B%A4%EB%A5%B8_%EB%B8%8C%EB%9D%BC%EC%9A%B0%EC%A0%80_%EC%A0%91%EC%86%8D_%EC%8B%9C_%EC%95%88%EB%82%B4_%EB%B6%80%EC%A1%B1_PR153_soooni1229-art.md)
- [`needs_review`의 새 뜻이 스키마와 템플릿 상태 글에 없음](troubleshooting/code-review/2026-12-11_needs_review_%EC%9D%98_%EC%83%88_%EB%9C%BB%EC%9D%B4_%EC%8A%A4%ED%82%A4%EB%A7%88%EC%99%80_%ED%85%9C%ED%94%8C%EB%A6%BF_%EC%83%81%ED%83%9C_%EA%B8%80%EC%97%90_%EC%97%86%EC%9D%8C_PR159_JR1121-oss.md)
- [계열 알레르기 경고가 '확인 못 함' 안내를 덮어씀](troubleshooting/code-review/2026-12-11_%EA%B3%84%EC%97%B4_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EA%B2%BD%EA%B3%A0%EA%B0%80_%ED%99%95%EC%9D%B8_%EB%AA%BB_%ED%95%A8_%EC%95%88%EB%82%B4%EB%A5%BC_%EB%8D%AE%EC%96%B4%EC%94%80_PR152_egod8514-hash.md)
- [계열 알레르기 '확인 못 함' 안내가 필요할 때 먹는 약의 간격·최대 횟수 확인 이유를 밀어냄](troubleshooting/code-review/2026-12-11_%EA%B3%84%EC%97%B4_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%ED%99%95%EC%9D%B8_%EB%AA%BB_%ED%95%A8_%EC%95%88%EB%82%B4%EA%B0%80_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%98_%EA%B0%84%EA%B2%A9_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98_%ED%99%95%EC%9D%B8_PR152_egod8514-hash.md)
- [공유 관리 화면에서 선택한 아이가 생성 화면에 유지되지 않음](troubleshooting/code-review/2026-12-11_%EA%B3%B5%EC%9C%A0_%EA%B4%80%EB%A6%AC_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%84%A0%ED%83%9D%ED%95%9C_%EC%95%84%EC%9D%B4%EA%B0%80_%EC%83%9D%EC%84%B1_%ED%99%94%EB%A9%B4%EC%97%90_%EC%9C%A0%EC%A7%80%EB%90%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR153_soooni1229-art.md)
- [공유 페이지 직접 접속 시 복약 일정이 조회되지 않음](troubleshooting/code-review/2026-12-11_%EA%B3%B5%EC%9C%A0_%ED%8E%98%EC%9D%B4%EC%A7%80_%EC%A7%81%EC%A0%91_%EC%A0%91%EC%86%8D_%EC%8B%9C_%EB%B3%B5%EC%95%BD_%EC%9D%BC%EC%A0%95%EC%9D%B4_%EC%A1%B0%ED%9A%8C%EB%90%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR153_soooni1229-art.md)
- [금기 문장이 '전해질 불균형을 보이는이 있거나', '2주 이내의가 있는 경우'로 나옴](troubleshooting/code-review/2026-12-11_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%A0%84%ED%95%B4%EC%A7%88_%EB%B6%88%EA%B7%A0%ED%98%95%EC%9D%84_%EB%B3%B4%EC%9D%B4%EB%8A%94%EC%9D%B4_%EC%9E%88%EA%B1%B0%EB%82%98_2%EC%A3%BC_%EC%9D%B4%EB%82%B4%EC%9D%98%EA%B0%80_%EC%9E%88%EB%8A%94_%EA%B2%BD%EC%9A%B0_%EB%A1%9C_%EB%82%98_PR152_egod8514-hash.md)
- [기저질환 메모 '간'·'신장'만 쓰면 못 잡고, '간·신장 질환'은 신장만, '간질환(없음)'은 간 질환으로 읽음](troubleshooting/code-review/2026-12-11_%EA%B8%B0%EC%A0%80%EC%A7%88%ED%99%98_%EB%A9%94%EB%AA%A8_%EA%B0%84_%EC%8B%A0%EC%9E%A5_%EB%A7%8C_%EC%93%B0%EB%A9%B4_%EB%AA%BB_%EC%9E%A1%EA%B3%A0_%EA%B0%84_%EC%8B%A0%EC%9E%A5_%EC%A7%88%ED%99%98_%EC%9D%80_%EC%8B%A0%EC%9E%A5%EB%A7%8C_%EA%B0%84%EC%A7%88%ED%99%98_%EC%97%86_PR152_egod8514-hash.md)
- [기저질환 메모 '간헐적 천명, 야간 기침'을 간 질환으로, '신장 이식 후, 심장잡음 없음'을 신장·심장 질환으로 읽음](troubleshooting/code-review/2026-12-11_%EA%B8%B0%EC%A0%80%EC%A7%88%ED%99%98_%EB%A9%94%EB%AA%A8_%EA%B0%84%ED%97%90%EC%A0%81_%EC%B2%9C%EB%AA%85_%EC%95%BC%EA%B0%84_%EA%B8%B0%EC%B9%A8_%EC%9D%84_%EA%B0%84_%EC%A7%88%ED%99%98%EC%9C%BC%EB%A1%9C_%EC%8B%A0%EC%9E%A5_%EC%9D%B4%EC%8B%9D_%ED%9B%84_%EC%8B%AC%EC%9E%A5%EC%9E%A1%EC%9D%8C_PR152_egod8514-hash.md)
- [기저질환 허가 문장이 잘못 연결되고 기존 주의 문장이 버려짐](troubleshooting/code-review/2026-12-11_%EA%B8%B0%EC%A0%80%EC%A7%88%ED%99%98_%ED%97%88%EA%B0%80_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%9E%98%EB%AA%BB_%EC%97%B0%EA%B2%B0%EB%90%98%EA%B3%A0_%EA%B8%B0%EC%A1%B4_%EC%A3%BC%EC%9D%98_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%B2%84%EB%A0%A4%EC%A7%90_PR152_egod8514-hash.md)
- [다른 보호자의 복약 체크 취소가 화면에 반영되지 않음](troubleshooting/code-review/2026-12-11_%EB%8B%A4%EB%A5%B8_%EB%B3%B4%ED%98%B8%EC%9E%90%EC%9D%98_%EB%B3%B5%EC%95%BD_%EC%B2%B4%ED%81%AC_%EC%B7%A8%EC%86%8C%EA%B0%80_%ED%99%94%EB%A9%B4%EC%97%90_%EB%B0%98%EC%98%81%EB%90%98%EC%A7%80_%EC%95%8A%EC%9D%8C_PR153_soooni1229-art.md)
- [보관 기간 조사 오류 ('14일가 지나면')](troubleshooting/code-review/2026-12-11_%EB%B3%B4%EA%B4%80_%EA%B8%B0%EA%B0%84_%EC%A1%B0%EC%82%AC_%EC%98%A4%EB%A5%98_14%EC%9D%BC%EA%B0%80_%EC%A7%80%EB%82%98%EB%A9%B4_PR152_egod8514-hash.md)
- [복약 돌보미 링크가 24시간이라고 안내했지만 그날 자정에 막힘](troubleshooting/code-review/2026-12-11_%EB%B3%B5%EC%95%BD_%EB%8F%8C%EB%B3%B4%EB%AF%B8_%EB%A7%81%ED%81%AC%EA%B0%80_24%EC%8B%9C%EA%B0%84%EC%9D%B4%EB%9D%BC%EA%B3%A0_%EC%95%88%EB%82%B4%ED%96%88%EC%A7%80%EB%A7%8C_%EA%B7%B8%EB%82%A0_%EC%9E%90%EC%A0%95%EC%97%90_%EB%A7%89%ED%9E%98_PR153_soooni1229-art.md)
- [복약 저장 중 카드 이동이 가능함](troubleshooting/code-review/2026-12-11_%EB%B3%B5%EC%95%BD_%EC%A0%80%EC%9E%A5_%EC%A4%91_%EC%B9%B4%EB%93%9C_%EC%9D%B4%EB%8F%99%EC%9D%B4_%EA%B0%80%EB%8A%A5%ED%95%A8_PR153_soooni1229-art.md)
- [복약 체크 취소 후에도 기록자와 체크 시간이 반환됨](troubleshooting/code-review/2026-12-11_%EB%B3%B5%EC%95%BD_%EC%B2%B4%ED%81%AC_%EC%B7%A8%EC%86%8C_%ED%9B%84%EC%97%90%EB%8F%84_%EA%B8%B0%EB%A1%9D%EC%9E%90%EC%99%80_%EC%B2%B4%ED%81%AC_%EC%8B%9C%EA%B0%84%EC%9D%B4_%EB%B0%98%ED%99%98%EB%90%A8_PR153_soooni1229-art.md)
- [수족구병 위험 신호에 짧은 경련이 빠짐](troubleshooting/code-review/2026-12-11_%EC%88%98%EC%A1%B1%EA%B5%AC%EB%B3%91_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EC%97%90_%EC%A7%A7%EC%9D%80_%EA%B2%BD%EB%A0%A8%EC%9D%B4_%EB%B9%A0%EC%A7%90_PR159_JR1121-oss.md)
- [쉼표 없이 이어진 '하루 2번 먹이고 발진이 생기면 멈춰요'가 통째로 빠짐](troubleshooting/code-review/2026-12-11_%EC%89%BC%ED%91%9C_%EC%97%86%EC%9D%B4_%EC%9D%B4%EC%96%B4%EC%A7%84_%ED%95%98%EB%A3%A8_2%EB%B2%88_%EB%A8%B9%EC%9D%B4%EA%B3%A0_%EB%B0%9C%EC%A7%84%EC%9D%B4_%EC%83%9D%EA%B8%B0%EB%A9%B4_%EB%A9%88%EC%B6%B0%EC%9A%94_%EA%B0%80_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EB%B9%A0%EC%A7%90_PR152_egod8514-hash.md)
- [알레르기가 둘 이상이면 '확인 못 함' 안내가 최종 가이드에서 빠지고 이유가 '…알려 주세'로 잘림](troubleshooting/code-review/2026-12-11_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EA%B0%80_%EB%91%98_%EC%9D%B4%EC%83%81%EC%9D%B4%EB%A9%B4_%ED%99%95%EC%9D%B8_%EB%AA%BB_%ED%95%A8_%EC%95%88%EB%82%B4%EA%B0%80_%EC%B5%9C%EC%A2%85_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%80%EA%B3%A0_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EC%95%8C_PR152_egod8514-hash.md)
- ['약을 빼먹어도 다음 번에 두 배로 먹이지 마세요'·'열이 내렸다고 끊어도 괜찮지 않아요'가 지워짐](troubleshooting/code-review/2026-12-11_%EC%95%BD%EC%9D%84_%EB%B9%BC%EB%A8%B9%EC%96%B4%EB%8F%84_%EB%8B%A4%EC%9D%8C_%EB%B2%88%EC%97%90_%EB%91%90_%EB%B0%B0%EB%A1%9C_%EB%A8%B9%EC%9D%B4%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EC%97%B4%EC%9D%B4_%EB%82%B4%EB%A0%B8%EB%8B%A4%EA%B3%A0_%EB%81%8A%EC%96%B4%EB%8F%84_%EA%B4%9C%EC%B0%AE%EC%A7%80_PR152_egod8514-hash.md)
- [인증한 브라우저에서 링크를 다시 열면 PIN 인증을 요구함](troubleshooting/code-review/2026-12-11_%EC%9D%B8%EC%A6%9D%ED%95%9C_%EB%B8%8C%EB%9D%BC%EC%9A%B0%EC%A0%80%EC%97%90%EC%84%9C_%EB%A7%81%ED%81%AC%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EC%97%B4%EB%A9%B4_PIN_%EC%9D%B8%EC%A6%9D%EC%9D%84_%EC%9A%94%EA%B5%AC%ED%95%A8_PR153_soooni1229-art.md)
- [자살 경고를 넣으면 주의 칸이 5개가 되고, '행동' 낱말만 있어도 경고를 넣지 않음](troubleshooting/code-review/2026-12-11_%EC%9E%90%EC%82%B4_%EA%B2%BD%EA%B3%A0%EB%A5%BC_%EB%84%A3%EC%9C%BC%EB%A9%B4_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%9D%B4_5%EA%B0%9C%EA%B0%80_%EB%90%98%EA%B3%A0_%ED%96%89%EB%8F%99_%EB%82%B1%EB%A7%90%EB%A7%8C_%EC%9E%88%EC%96%B4%EB%8F%84_%EA%B2%BD%EA%B3%A0%EB%A5%BC_%EB%84%A3%EC%A7%80_PR152_egod8514-hash.md)
- [장염 가이드 출처에 '부록 유행성각결막염'이 보임](troubleshooting/code-review/2026-12-11_%EC%9E%A5%EC%97%BC_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%B6%9C%EC%B2%98%EC%97%90_%EB%B6%80%EB%A1%9D_%EC%9C%A0%ED%96%89%EC%84%B1%EA%B0%81%EA%B2%B0%EB%A7%89%EC%97%BC_%EC%9D%B4_%EB%B3%B4%EC%9E%84_PR159_JR1121-oss.md)
- [정상 용량 '한 번에 두 알씩 먹여요'가 지워지고, '한 번 빼먹어도 큰 문제는 아니에요'가 남음](troubleshooting/code-review/2026-12-11_%EC%A0%95%EC%83%81_%EC%9A%A9%EB%9F%89_%ED%95%9C_%EB%B2%88%EC%97%90_%EB%91%90_%EC%95%8C%EC%94%A9_%EB%A8%B9%EC%97%AC%EC%9A%94_%EA%B0%80_%EC%A7%80%EC%9B%8C%EC%A7%80%EA%B3%A0_%ED%95%9C_%EB%B2%88_%EB%B9%BC%EB%A8%B9%EC%96%B4%EB%8F%84_%ED%81%B0_%EB%AC%B8%EC%A0%9C%EB%8A%94_PR152_egod8514-hash.md)
- [정해진 횟수로 먹는 해열제 처방에도 '하루 4회(5회)를 넘기지 마세요'가 나옴](troubleshooting/code-review/2026-12-11_%EC%A0%95%ED%95%B4%EC%A7%84_%ED%9A%9F%EC%88%98%EB%A1%9C_%EB%A8%B9%EB%8A%94_%ED%95%B4%EC%97%B4%EC%A0%9C_%EC%B2%98%EB%B0%A9%EC%97%90%EB%8F%84_%ED%95%98%EB%A3%A8_4%ED%9A%8C_5%ED%9A%8C_%EB%A5%BC_%EB%84%98%EA%B8%B0%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%82%98_PR159_JR1121-oss.md)
- [중단 문장이 '면역계(혈관부종, …)가 나타나는 경우'처럼 나옴](troubleshooting/code-review/2026-12-11_%EC%A4%91%EB%8B%A8_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%A9%B4%EC%97%AD%EA%B3%84_%ED%98%88%EA%B4%80%EB%B6%80%EC%A2%85_%EA%B0%80_%EB%82%98%ED%83%80%EB%82%98%EB%8A%94_%EA%B2%BD%EC%9A%B0_%EC%B2%98%EB%9F%BC_%EB%82%98%EC%98%B4_PR152_egod8514-hash.md)
- [챗봇 vector·hybrid 검색이 인사말에도 질병·약 문단 3개를 붙임](troubleshooting/code-review/2026-12-11_%EC%B1%97%EB%B4%87_vector_hybrid_%EA%B2%80%EC%83%89%EC%9D%B4_%EC%9D%B8%EC%82%AC%EB%A7%90%EC%97%90%EB%8F%84_%EC%A7%88%EB%B3%91_%EC%95%BD_%EB%AC%B8%EB%8B%A8_3%EA%B0%9C%EB%A5%BC_%EB%B6%99%EC%9E%84_PR158_kangkiwi.md)
- [챗봇 벡터 DB: 처음 계산하는 동안 다른 질문이 모두 기다림, 한 번 못 열면 서버를 다시 켤 때까지 BM25](troubleshooting/code-review/2026-12-11_%EC%B1%97%EB%B4%87_%EB%B2%A1%ED%84%B0_DB_%EC%B2%98%EC%9D%8C_%EA%B3%84%EC%82%B0%ED%95%98%EB%8A%94_%EB%8F%99%EC%95%88_%EB%8B%A4%EB%A5%B8_%EC%A7%88%EB%AC%B8%EC%9D%B4_%EB%AA%A8%EB%91%90_%EA%B8%B0%EB%8B%A4%EB%A6%BC_%ED%95%9C_%EB%B2%88_%EB%AA%BB_%EC%97%B4%EB%A9%B4_PR158_kangkiwi.md)
- [처방일 없는 약봉투에서 LLM 답을 버리고 기본(fallback) 가이드가 나옴](troubleshooting/code-review/2026-12-11_%EC%B2%98%EB%B0%A9%EC%9D%BC_%EC%97%86%EB%8A%94_%EC%95%BD%EB%B4%89%ED%88%AC%EC%97%90%EC%84%9C_LLM_%EB%8B%B5%EC%9D%84_%EB%B2%84%EB%A6%AC%EA%B3%A0_%EA%B8%B0%EB%B3%B8_fallback_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EB%82%98_PR152_egod8514-hash.md)
- [처방전에 B084만 있고 병명 칸이 비면 수족구 안내가 붙지 않음](troubleshooting/code-review/2026-12-11_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%97%90_B084%EB%A7%8C_%EC%9E%88%EA%B3%A0_%EB%B3%91%EB%AA%85_%EC%B9%B8%EC%9D%B4_%EB%B9%84%EB%A9%B4_%EC%88%98%EC%A1%B1%EA%B5%AC_%EC%95%88%EB%82%B4%EA%B0%80_%EB%B6%99%EC%A7%80_%EC%95%8A%EC%9D%8C_PR159_JR1121-oss.md)
- [코드표에 없는 질병분류기호에 위 분류의 공식 병명이 정확한 병명처럼 나옴](troubleshooting/code-review/2026-12-11_%EC%BD%94%EB%93%9C%ED%91%9C%EC%97%90_%EC%97%86%EB%8A%94_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8%EC%97%90_%EC%9C%84_%EB%B6%84%EB%A5%98%EC%9D%98_%EA%B3%B5%EC%8B%9D_%EB%B3%91%EB%AA%85%EC%9D%B4_%EC%A0%95%ED%99%95%ED%95%9C_%EB%B3%91%EB%AA%85%EC%B2%98%EB%9F%BC_%EB%82%98%EC%98%B4_PR160_thgPwls98%C2%B7JR1121-oss.md)
- [틀린 횟수가 마지막 절이면 앞 절 안전 안내까지 빠지고, 필요할 때 먹는 약의 '하루 4번 먹여요'가 남음](troubleshooting/code-review/2026-12-11_%ED%8B%80%EB%A6%B0_%ED%9A%9F%EC%88%98%EA%B0%80_%EB%A7%88%EC%A7%80%EB%A7%89_%EC%A0%88%EC%9D%B4%EB%A9%B4_%EC%95%9E_%EC%A0%88_%EC%95%88%EC%A0%84_%EC%95%88%EB%82%B4%EA%B9%8C%EC%A7%80_%EB%B9%A0%EC%A7%80%EA%B3%A0_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%98_PR152_egod8514-hash.md)
- [하루 3번 처방인데 '하루 2번 먹여요.' 한 문장뿐이면 그대로 나감](troubleshooting/code-review/2026-12-11_%ED%95%98%EB%A3%A8_3%EB%B2%88_%EC%B2%98%EB%B0%A9%EC%9D%B8%EB%8D%B0_%ED%95%98%EB%A3%A8_2%EB%B2%88_%EB%A8%B9%EC%97%AC%EC%9A%94._%ED%95%9C_%EB%AC%B8%EC%9E%A5%EB%BF%90%EC%9D%B4%EB%A9%B4_%EA%B7%B8%EB%8C%80%EB%A1%9C_%EB%82%98%EA%B0%90_PR152_egod8514-hash.md)
- [하루 3회 처방에서 '하루 최대 5회' 같은 상한 문장이 지워지고 먹이는 방법 칸이 빌 수 있음](troubleshooting/code-review/2026-12-11_%ED%95%98%EB%A3%A8_3%ED%9A%8C_%EC%B2%98%EB%B0%A9%EC%97%90%EC%84%9C_%ED%95%98%EB%A3%A8_%EC%B5%9C%EB%8C%80_5%ED%9A%8C_%EA%B0%99%EC%9D%80_%EC%83%81%ED%95%9C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%A7%80%EC%9B%8C%EC%A7%80%EA%B3%A0_%EB%A8%B9%EC%9D%B4%EB%8A%94_%EB%B0%A9%EB%B2%95_PR152_egod8514-hash.md)
- ['하루 5번, 증상이 나아질 때까지'·'식후 30분 이내에 하루 4번'(3회 처방)이 상한 문장으로 남음](troubleshooting/code-review/2026-12-11_%ED%95%98%EB%A3%A8_5%EB%B2%88_%EC%A6%9D%EC%83%81%EC%9D%B4_%EB%82%98%EC%95%84%EC%A7%88_%EB%95%8C%EA%B9%8C%EC%A7%80_%EC%8B%9D%ED%9B%84_30%EB%B6%84_%EC%9D%B4%EB%82%B4%EC%97%90_%ED%95%98%EB%A3%A8_4%EB%B2%88_3%ED%9A%8C_%EC%B2%98%EB%B0%A9_%EC%9D%B4_PR152_egod8514-hash.md)
- [LLM이 '체중에 비해 1회 용량이 많아 보여요'라고 쓴 약사 확인이 꺼지고 주의 칸에도 남지 않음](troubleshooting/code-review/2026-12-14_LLM%EC%9D%B4_%EC%B2%B4%EC%A4%91%EC%97%90_%EB%B9%84%ED%95%B4_1%ED%9A%8C_%EC%9A%A9%EB%9F%89%EC%9D%B4_%EB%A7%8E%EC%95%84_%EB%B3%B4%EC%97%AC%EC%9A%94_%EB%9D%BC%EA%B3%A0_%EC%93%B4_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8%EC%9D%B4_%EA%BA%BC%EC%A7%80%EA%B3%A0_PR166_egod8514-hash.md)
- [먹는 약 9개가 코에 쓰는 약으로 나옴 (나잘렌정, 유나잘탄정, 마그비액티브정 등)](troubleshooting/code-review/2026-12-14_%EB%A8%B9%EB%8A%94_%EC%95%BD_9%EA%B0%9C%EA%B0%80_%EC%BD%94%EC%97%90_%EC%93%B0%EB%8A%94_%EC%95%BD%EC%9C%BC%EB%A1%9C_%EB%82%98%EC%98%B4_%EB%82%98%EC%9E%98%EB%A0%8C%EC%A0%95_%EC%9C%A0%EB%82%98%EC%9E%98%ED%83%84%EC%A0%95_%EB%A7%88%EA%B7%B8%EB%B9%84%EC%95%A1%ED%8B%B0%EB%B8%8C%EC%A0%95_%EB%93%B1_PR166_egod8514-hash.md)
- [병명이 비고 감기·치과 기호가 함께 있으면 기호 순서와 상관없이 치과 치료 후가 됨 (J00, K021)](troubleshooting/code-review/2026-12-14_%EB%B3%91%EB%AA%85%EC%9D%B4_%EB%B9%84%EA%B3%A0_%EA%B0%90%EA%B8%B0_%EC%B9%98%EA%B3%BC_%EA%B8%B0%ED%98%B8%EA%B0%80_%ED%95%A8%EA%BB%98_%EC%9E%88%EC%9C%BC%EB%A9%B4_%EA%B8%B0%ED%98%B8_%EC%88%9C%EC%84%9C%EC%99%80_%EC%83%81%EA%B4%80%EC%97%86%EC%9D%B4_%EC%B9%98%EA%B3%BC_%EC%B9%98%EB%A3%8C_PR165_JR1121-oss.md)
- [병용 금기 약사 확인 이유가 다른 이유와 묶이면 빠짐](troubleshooting/code-review/2026-12-14_%EB%B3%91%EC%9A%A9_%EA%B8%88%EA%B8%B0_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_%EB%8B%A4%EB%A5%B8_%EC%9D%B4%EC%9C%A0%EC%99%80_%EB%AC%B6%EC%9D%B4%EB%A9%B4_%EB%B9%A0%EC%A7%90_PR166_egod8514-hash.md)
- [병용 금기에서 다른 약에 걸린 조건을 이 약에 붙임 (플루코나졸 + 에르고타민이 '1일 400 mg 이상'인 조건부 금기로 나옴)](troubleshooting/code-review/2026-12-14_%EB%B3%91%EC%9A%A9_%EA%B8%88%EA%B8%B0%EC%97%90%EC%84%9C_%EB%8B%A4%EB%A5%B8_%EC%95%BD%EC%97%90_%EA%B1%B8%EB%A6%B0_%EC%A1%B0%EA%B1%B4%EC%9D%84_%EC%9D%B4_%EC%95%BD%EC%97%90_%EB%B6%99%EC%9E%84_%ED%94%8C%EB%A3%A8%EC%BD%94%EB%82%98%EC%A1%B8_%EC%97%90%EB%A5%B4%EA%B3%A0%ED%83%80%EB%AF%BC%EC%9D%B4_PR166_egod8514-hash.md)
- [병용 안내 괄호에 실제로 걸린 성분이 아니라 이름이 가장 짧은 성분이 나옴 ('베아제정(리파제)', '크래밍정(카페인)')](troubleshooting/code-review/2026-12-14_%EB%B3%91%EC%9A%A9_%EC%95%88%EB%82%B4_%EA%B4%84%ED%98%B8%EC%97%90_%EC%8B%A4%EC%A0%9C%EB%A1%9C_%EA%B1%B8%EB%A6%B0_%EC%84%B1%EB%B6%84%EC%9D%B4_%EC%95%84%EB%8B%88%EB%9D%BC_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EA%B0%80%EC%9E%A5_%EC%A7%A7%EC%9D%80_%EC%84%B1%EB%B6%84%EC%9D%B4_%EB%82%98%EC%98%B4_PR166_egod8514-hash.md)
- [부정교합·맹출장애만 있는 처방에도 '신경치료 중인 이로 씹지 마세요'가 나옴](troubleshooting/code-review/2026-12-14_%EB%B6%80%EC%A0%95%EA%B5%90%ED%95%A9_%EB%A7%B9%EC%B6%9C%EC%9E%A5%EC%95%A0%EB%A7%8C_%EC%9E%88%EB%8A%94_%EC%B2%98%EB%B0%A9%EC%97%90%EB%8F%84_%EC%8B%A0%EA%B2%BD%EC%B9%98%EB%A3%8C_%EC%A4%91%EC%9D%B8_%EC%9D%B4%EB%A1%9C_%EC%94%B9%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%82%98%EC%98%B4_PR165_JR1121-oss.md)
- ['빠진 이가 더러우면 억지로 끼우지 말고'만 나가면 깨끗한 젖니는 끼워도 된다고 읽힘](troubleshooting/code-review/2026-12-14_%EB%B9%A0%EC%A7%84_%EC%9D%B4%EA%B0%80_%EB%8D%94%EB%9F%AC%EC%9A%B0%EB%A9%B4_%EC%96%B5%EC%A7%80%EB%A1%9C_%EB%81%BC%EC%9A%B0%EC%A7%80_%EB%A7%90%EA%B3%A0_%EB%A7%8C_%EB%82%98%EA%B0%80%EB%A9%B4_%EA%B9%A8%EB%81%97%ED%95%9C_%EC%A0%96%EB%8B%88%EB%8A%94_%EB%81%BC%EC%9B%8C%EB%8F%84_%EB%90%9C%EB%8B%A4_PR169_JR1121-oss.md)
- [서버에 Kiwi가 없어 `CHAT_BM25_TOKENIZER=kiwi`면 질문마다 챗봇이 오류로 끝남](troubleshooting/code-review/2026-12-14_%EC%84%9C%EB%B2%84%EC%97%90_Kiwi%EA%B0%80_%EC%97%86%EC%96%B4_CHAT_BM25_TOKENIZER_kiwi_%EB%A9%B4_%EC%A7%88%EB%AC%B8_PR167_kangkiwi.md)
- [성형외과·이비인후과 치아 외상 처방에 '치과에서 수면(진정) 치료를 받았나요?'를 묻고, 입술 기호에 예라고 답하면 묻지 않음](troubleshooting/code-review/2026-12-14_%EC%84%B1%ED%98%95%EC%99%B8%EA%B3%BC_%EC%9D%B4%EB%B9%84%EC%9D%B8%ED%9B%84%EA%B3%BC_%EC%B9%98%EC%95%84_%EC%99%B8%EC%83%81_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%B9%98%EA%B3%BC%EC%97%90%EC%84%9C_%EC%88%98%EB%A9%B4_%EC%A7%84%EC%A0%95_%EC%B9%98%EB%A3%8C%EB%A5%BC_%EB%B0%9B%EC%95%98%EB%82%98%EC%9A%94_%EB%A5%BC_PR169_JR1121-oss.md)
- [아이에게 없는 병을 '신장 질환이 있으므로'라고 단정한 LLM 문장이 그대로 나감](troubleshooting/code-review/2026-12-14_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C_%EC%97%86%EB%8A%94_%EB%B3%91%EC%9D%84_%EC%8B%A0%EC%9E%A5_%EC%A7%88%ED%99%98%EC%9D%B4_%EC%9E%88%EC%9C%BC%EB%AF%80%EB%A1%9C_%EB%9D%BC%EA%B3%A0_%EB%8B%A8%EC%A0%95%ED%95%9C_LLM_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EA%B7%B8%EB%8C%80%EB%A1%9C_PR166_egod8514-hash.md)
- [약사 확인 이유를 묶을 때 '검수 전 정보'·'확인됨'·'안내 문장'이 보호자 화면에 나옴](troubleshooting/code-review/2026-12-14_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EB%A5%BC_%EB%AC%B6%EC%9D%84_%EB%95%8C_%EA%B2%80%EC%88%98_%EC%A0%84_%EC%A0%95%EB%B3%B4_%ED%99%95%EC%9D%B8%EB%90%A8_%EC%95%88%EB%82%B4_%EB%AC%B8%EC%9E%A5_%EC%9D%B4_%EB%B3%B4%ED%98%B8%EC%9E%90_%ED%99%94%EB%A9%B4%EC%97%90_PR166_egod8514-hash.md)
- [어려운 용어를 바꾼 뒤 조사가 깨짐 ('신장 기능 이상 나', '쇼크으로')](troubleshooting/code-review/2026-12-14_%EC%96%B4%EB%A0%A4%EC%9A%B4_%EC%9A%A9%EC%96%B4%EB%A5%BC_%EB%B0%94%EA%BE%BC_%EB%92%A4_%EC%A1%B0%EC%82%AC%EA%B0%80_%EA%B9%A8%EC%A7%90_%EC%8B%A0%EC%9E%A5_%EA%B8%B0%EB%8A%A5_%EC%9D%B4%EC%83%81_%EB%82%98_%EC%87%BC%ED%81%AC%EC%9C%BC%EB%A1%9C_PR166_egod8514-hash.md)
- [여러 질환군 처방인데 관리 포인트는 대표 질환군 것만 나옴](troubleshooting/code-review/2026-12-14_%EC%97%AC%EB%9F%AC_%EC%A7%88%ED%99%98%EA%B5%B0_%EC%B2%98%EB%B0%A9%EC%9D%B8%EB%8D%B0_%EA%B4%80%EB%A6%AC_%ED%8F%AC%EC%9D%B8%ED%8A%B8%EB%8A%94_%EB%8C%80%ED%91%9C_%EC%A7%88%ED%99%98%EA%B5%B0_%EA%B2%83%EB%A7%8C_%EB%82%98%EC%98%B4_PR171_JR1121-oss.md)
- [여러 질환군을 합칠 때 보호자의 '아니요' 답과 overrides가 무시됨](troubleshooting/code-review/2026-12-14_%EC%97%AC%EB%9F%AC_%EC%A7%88%ED%99%98%EA%B5%B0%EC%9D%84_%ED%95%A9%EC%B9%A0_%EB%95%8C_%EB%B3%B4%ED%98%B8%EC%9E%90%EC%9D%98_%EC%95%84%EB%8B%88%EC%9A%94_%EB%8B%B5%EA%B3%BC_overrides%EA%B0%80_%EB%AC%B4%EC%8B%9C%EB%90%A8_PR171_JR1121-oss.md)
- [연결표 판정 초안이 '아이스크림'을 아이 언급으로 세고 청소년 문서는 떨어뜨림](troubleshooting/code-review/2026-12-14_%EC%97%B0%EA%B2%B0%ED%91%9C_%ED%8C%90%EC%A0%95_%EC%B4%88%EC%95%88%EC%9D%B4_%EC%95%84%EC%9D%B4%EC%8A%A4%ED%81%AC%EB%A6%BC_%EC%9D%84_%EC%95%84%EC%9D%B4_%EC%96%B8%EA%B8%89%EC%9C%BC%EB%A1%9C_%EC%84%B8%EA%B3%A0_%EC%B2%AD%EC%86%8C%EB%85%84_%EB%AC%B8%EC%84%9C%EB%8A%94_%EB%96%A8%EC%96%B4%EB%9C%A8%EB%A6%BC_PR165_JR1121-oss.md)
- ['이런 증상이 보이면 멈추고…' 주의 칸이 앞 칸보다 앞으로 옮겨짐](troubleshooting/code-review/2026-12-14_%EC%9D%B4%EB%9F%B0_%EC%A6%9D%EC%83%81%EC%9D%B4_%EB%B3%B4%EC%9D%B4%EB%A9%B4_%EB%A9%88%EC%B6%94%EA%B3%A0_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%9D%B4_%EC%95%9E_%EC%B9%B8%EB%B3%B4%EB%8B%A4_%EC%95%9E%EC%9C%BC%EB%A1%9C_%EC%98%AE%EA%B2%A8%EC%A7%90_PR166_egod8514-hash.md)
- [이를 이미 뽑았는데 '예정'이 함께 적히면 발치 후 안내가 붙지 않음](troubleshooting/code-review/2026-12-14_%EC%9D%B4%EB%A5%BC_%EC%9D%B4%EB%AF%B8_%EB%BD%91%EC%95%98%EB%8A%94%EB%8D%B0_%EC%98%88%EC%A0%95_%EC%9D%B4_%ED%95%A8%EA%BB%98_%EC%A0%81%ED%9E%88%EB%A9%B4_%EB%B0%9C%EC%B9%98_%ED%9B%84_%EC%95%88%EB%82%B4%EA%B0%80_%EB%B6%99%EC%A7%80_%EC%95%8A%EC%9D%8C_PR165_JR1121-oss.md)
- [장염 나이 조건이 관리 포인트에는 없어 5개월 아기에게 이온음료 문장이 나옴](troubleshooting/code-review/2026-12-14_%EC%9E%A5%EC%97%BC_%EB%82%98%EC%9D%B4_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EA%B4%80%EB%A6%AC_%ED%8F%AC%EC%9D%B8%ED%8A%B8%EC%97%90%EB%8A%94_%EC%97%86%EC%96%B4_5%EA%B0%9C%EC%9B%94_%EC%95%84%EA%B8%B0%EC%97%90%EA%B2%8C_%EC%9D%B4%EC%98%A8%EC%9D%8C%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%82%98%EC%98%B4_PR171_JR1121-oss.md)
- [절을 잘라 문장을 끝낼 때 불규칙 용언이 틀림 ('붓어요', '듣어요', '낫아요')](troubleshooting/code-review/2026-12-14_%EC%A0%88%EC%9D%84_%EC%9E%98%EB%9D%BC_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EB%81%9D%EB%82%BC_%EB%95%8C_%EB%B6%88%EA%B7%9C%EC%B9%99_%EC%9A%A9%EC%96%B8%EC%9D%B4_%ED%8B%80%EB%A6%BC_%EB%B6%93%EC%96%B4%EC%9A%94_%EB%93%A3%EC%96%B4%EC%9A%94_%EB%82%AB%EC%95%84%EC%9A%94_PR166_egod8514-hash.md)
- [질병관리청 원문 거르기가 '윗입술'·'의학기술' 문장도 시술로 보고 뺌](troubleshooting/code-review/2026-12-14_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EC%9B%90%EB%AC%B8_%EA%B1%B0%EB%A5%B4%EA%B8%B0%EA%B0%80_%EC%9C%97%EC%9E%85%EC%88%A0_%EC%9D%98%ED%95%99%EA%B8%B0%EC%88%A0_%EB%AC%B8%EC%9E%A5%EB%8F%84_%EC%8B%9C%EC%88%A0%EB%A1%9C_%EB%B3%B4%EA%B3%A0_%EB%BA%8C_PR165_JR1121-oss.md)
- [챗봇이 물어본 뒤의 "네"에 "또 물어봐 주세요" 고정 답이 나감](troubleshooting/code-review/2026-12-14_%EC%B1%97%EB%B4%87%EC%9D%B4_%EB%AC%BC%EC%96%B4%EB%B3%B8_%EB%92%A4%EC%9D%98_%EB%84%A4_%EC%97%90_%EB%98%90_%EB%AC%BC%EC%96%B4%EB%B4%90_%EC%A3%BC%EC%84%B8%EC%9A%94_%EA%B3%A0%EC%A0%95_%EB%8B%B5%EC%9D%B4_%EB%82%98%EA%B0%90_PR167_kangkiwi.md)
- [치아 외상 관리 포인트의 '침'에 "그릇에 뱉어서"가 빠짐](troubleshooting/code-review/2026-12-14_%EC%B9%98%EC%95%84_%EC%99%B8%EC%83%81_%EA%B4%80%EB%A6%AC_%ED%8F%AC%EC%9D%B8%ED%8A%B8%EC%9D%98_%EC%B9%A8_%EC%97%90_%EA%B7%B8%EB%A6%87%EC%97%90_%EB%B1%89%EC%96%B4%EC%84%9C_%EA%B0%80_%EB%B9%A0%EC%A7%90_PR169_JR1121-oss.md)
- [헤르페스 '기타 형태'(B008) 처방에도 단순포진 문서의 '저절로 낫는다'가 나감](troubleshooting/code-review/2026-12-14_%ED%97%A4%EB%A5%B4%ED%8E%98%EC%8A%A4_%EA%B8%B0%ED%83%80_%ED%98%95%ED%83%9C_B008_%EC%B2%98%EB%B0%A9%EC%97%90%EB%8F%84_%EB%8B%A8%EC%88%9C%ED%8F%AC%EC%A7%84_%EB%AC%B8%EC%84%9C%EC%9D%98_%EC%A0%80%EC%A0%88%EB%A1%9C_%EB%82%AB%EB%8A%94%EB%8B%A4_%EA%B0%80_%EB%82%98%EA%B0%90_PR168_thgPwls98.md)
- [효소·수용체 이름을 성분으로 봐 상관없는 약을 병용 금기로 알림 (란소프라졸 + 소화효소 '프로테아제')](troubleshooting/code-review/2026-12-14_%ED%9A%A8%EC%86%8C_%EC%88%98%EC%9A%A9%EC%B2%B4_%EC%9D%B4%EB%A6%84%EC%9D%84_%EC%84%B1%EB%B6%84%EC%9C%BC%EB%A1%9C_%EB%B4%90_%EC%83%81%EA%B4%80%EC%97%86%EB%8A%94_%EC%95%BD%EC%9D%84_%EB%B3%91%EC%9A%A9_%EA%B8%88%EA%B8%B0%EB%A1%9C_%EC%95%8C%EB%A6%BC_%EB%9E%80%EC%86%8C%ED%94%84%EB%9D%BC%EC%A1%B8_PR166_egod8514-hash.md)
- [B303(급성 유행성 출혈성 결막염)에 유행각결막염 문서의 병 이름·기간 문장이 그대로 나감](troubleshooting/code-review/2026-12-15_B303_%EA%B8%89%EC%84%B1_%EC%9C%A0%ED%96%89%EC%84%B1_%EC%B6%9C%ED%98%88%EC%84%B1_%EA%B2%B0%EB%A7%89%EC%97%BC_%EC%97%90_%EC%9C%A0%ED%96%89%EA%B0%81%EA%B2%B0%EB%A7%89%EC%97%BC_%EB%AC%B8%EC%84%9C%EC%9D%98_%EB%B3%91_%EC%9D%B4%EB%A6%84_%EA%B8%B0%EA%B0%84_%EB%AC%B8_PR172_thgPwls98.md)
- [G43(편두통) 문장이 만 1세에게도 어른 기준으로 나감](troubleshooting/code-review/2026-12-15_G43_%ED%8E%B8%EB%91%90%ED%86%B5_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EB%A7%8C_1%EC%84%B8%EC%97%90%EA%B2%8C%EB%8F%84_%EC%96%B4%EB%A5%B8_%EA%B8%B0%EC%A4%80%EC%9C%BC%EB%A1%9C_%EB%82%98%EA%B0%90_PR172_thgPwls98.md)
- [가이드 비교 API: 벡터 참고정보에 칸 이름이 빠짐, 로컬 전용 404를 지키는 테스트 없음, 검색 준비가 안 되면 500](troubleshooting/code-review/2026-12-15_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%B9%84%EA%B5%90_API_%EB%B2%A1%ED%84%B0_%EC%B0%B8%EA%B3%A0%EC%A0%95%EB%B3%B4%EC%97%90_%EC%B9%B8_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%B9%A0%EC%A7%90_%EB%A1%9C%EC%BB%AC_%EC%A0%84%EC%9A%A9_404%EB%A5%BC_%EC%A7%80%ED%82%A4_PR175_JR1121-oss.md)
- [병명에 '알레르기 없음'이라고 적어도 알레르기 조건이 켜짐 (가이드·챗봇)](troubleshooting/code-review/2026-12-15_%EB%B3%91%EB%AA%85%EC%97%90_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%97%86%EC%9D%8C_%EC%9D%B4%EB%9D%BC%EA%B3%A0_%EC%A0%81%EC%96%B4%EB%8F%84_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EC%BC%9C%EC%A7%90_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%B1%97%EB%B4%87_PR181_kangkiwi.md)
- [병명을 '및'·'·'·'와/과'로 이으면 글 전체를 버리고, '알레르기'와 먼 부정도 알레르기를 끔, '미열과 변비'에서 발열 문서가 빠짐](troubleshooting/code-review/2026-12-15_%EB%B3%91%EB%AA%85%EC%9D%84_%EB%B0%8F_%EC%99%80_%EA%B3%BC_%EB%A1%9C_%EC%9D%B4%EC%9C%BC%EB%A9%B4_%EA%B8%80_%EC%A0%84%EC%B2%B4%EB%A5%BC_%EB%B2%84%EB%A6%AC%EA%B3%A0_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%99%80_%EB%A8%BC_%EB%B6%80%EC%A0%95%EB%8F%84_%EC%95%8C%EB%A0%88%EB%A5%B4_PR181_kangkiwi.md)
- [보험코드 없이 이름만 있는 약에 성분이 다른 제품의 DUR 병용금기가 붙음 ('코푸')](troubleshooting/code-review/2026-12-15_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C_%EC%97%86%EC%9D%B4_%EC%9D%B4%EB%A6%84%EB%A7%8C_%EC%9E%88%EB%8A%94_%EC%95%BD%EC%97%90_%EC%84%B1%EB%B6%84%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%A0%9C%ED%92%88%EC%9D%98_DUR_%EB%B3%91%EC%9A%A9%EA%B8%88%EA%B8%B0%EA%B0%80_%EB%B6%99%EC%9D%8C_PR173_egod8514-hash.md)
- [연결표 판정 초안 시트에서 위 코드 이름을 빌린 코드가 자기 공식명처럼 보임 (S8000 → 'S8000 무릎의 타박상')](troubleshooting/code-review/2026-12-15_%EC%97%B0%EA%B2%B0%ED%91%9C_%ED%8C%90%EC%A0%95_%EC%B4%88%EC%95%88_%EC%8B%9C%ED%8A%B8%EC%97%90%EC%84%9C_%EC%9C%84_%EC%BD%94%EB%93%9C_%EC%9D%B4%EB%A6%84%EC%9D%84_%EB%B9%8C%EB%A6%B0_%EC%BD%94%EB%93%9C%EA%B0%80_%EC%9E%90%EA%B8%B0_%EA%B3%B5%EC%8B%9D%EB%AA%85%EC%B2%98%EB%9F%BC_%EB%B3%B4%EC%9E%84_PR178_thgPwls98.md)
- [위급상황 예외 조합인데 보호자 화면의 약사 확인 칸에 '병용금기'가 나옴](troubleshooting/code-review/2026-12-15_%EC%9C%84%EA%B8%89%EC%83%81%ED%99%A9_%EC%98%88%EC%99%B8_%EC%A1%B0%ED%95%A9%EC%9D%B8%EB%8D%B0_%EB%B3%B4%ED%98%B8%EC%9E%90_%ED%99%94%EB%A9%B4%EC%9D%98_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%B9%B8%EC%97%90_%EB%B3%91%EC%9A%A9%EA%B8%88%EA%B8%B0_%EA%B0%80_%EB%82%98%EC%98%B4_PR173_egod8514-hash.md)
- [챗봇 식약처 문단: 효능에서 아이 항목이 빠지고, 머리말만 남은 문단이 검색 1위로 옴, 금기 일부가 빠짐](troubleshooting/code-review/2026-12-15_%EC%B1%97%EB%B4%87_%EC%8B%9D%EC%95%BD%EC%B2%98_%EB%AC%B8%EB%8B%A8_%ED%9A%A8%EB%8A%A5%EC%97%90%EC%84%9C_%EC%95%84%EC%9D%B4_%ED%95%AD%EB%AA%A9%EC%9D%B4_%EB%B9%A0%EC%A7%80%EA%B3%A0_%EB%A8%B8%EB%A6%AC%EB%A7%90%EB%A7%8C_%EB%82%A8%EC%9D%80_%EB%AC%B8%EB%8B%A8%EC%9D%B4_%EA%B2%80%EC%83%89_1_PR176_kangkiwi.md)
- [코드 없는 병명 찾기가 '아님'·'없음' 한 군데에 글 전체를 버리고, 연결표에서 none으로 정한 병에도 문서를 붙임](troubleshooting/code-review/2026-12-15_%EC%BD%94%EB%93%9C_%EC%97%86%EB%8A%94_%EB%B3%91%EB%AA%85_%EC%B0%BE%EA%B8%B0%EA%B0%80_%EC%95%84%EB%8B%98_%EC%97%86%EC%9D%8C_%ED%95%9C_%EA%B5%B0%EB%8D%B0%EC%97%90_%EA%B8%80_%EC%A0%84%EC%B2%B4%EB%A5%BC_%EB%B2%84%EB%A6%AC%EA%B3%A0_%EC%97%B0%EA%B2%B0%ED%91%9C%EC%97%90%EC%84%9C_n_PR179_thgPwls98.md)
- [허가 원문 금기와 DUR 금기가 한 카드에 같이 있으면 '꼭 확인해 주세요'가 두 번 나옴](troubleshooting/code-review/2026-12-15_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_%EA%B8%88%EA%B8%B0%EC%99%80_DUR_%EA%B8%88%EA%B8%B0%EA%B0%80_%ED%95%9C_%EC%B9%B4%EB%93%9C%EC%97%90_%EA%B0%99%EC%9D%B4_%EC%9E%88%EC%9C%BC%EB%A9%B4_%EA%BC%AD_%ED%99%95%EC%9D%B8%ED%95%B4_%EC%A3%BC%EC%84%B8%EC%9A%94_%EA%B0%80_PR173_egod8514-hash.md)
- [API 키가 없으면 few-shot 비교 API가 500을 냄](troubleshooting/code-review/2026-12-16_API_%ED%82%A4%EA%B0%80_%EC%97%86%EC%9C%BC%EB%A9%B4_few-shot_%EB%B9%84%EA%B5%90_API%EA%B0%80_500%EC%9D%84_%EB%83%84_PR185_JR1121-oss.md)
- [few-shot 예시 베끼기 전후(174 → 7)를 서로 다른 예시 문장 목록으로 셈](troubleshooting/code-review/2026-12-16_few-shot_%EC%98%88%EC%8B%9C_%EB%B2%A0%EB%81%BC%EA%B8%B0_%EC%A0%84%ED%9B%84_174_7_%EB%A5%BC_%EC%84%9C%EB%A1%9C_%EB%8B%A4%EB%A5%B8_%EC%98%88%EC%8B%9C_%EB%AC%B8%EC%9E%A5_%EB%AA%A9%EB%A1%9D%EC%9C%BC_PR185_JR1121-oss.md)
- [같은 카카오 계정으로 동시에 가입하면 늦은 쪽에 "이미 가입된 이메일이에요."가 나옴](troubleshooting/code-review/2026-12-16_%EA%B0%99%EC%9D%80_%EC%B9%B4%EC%B9%B4%EC%98%A4_%EA%B3%84%EC%A0%95%EC%9C%BC%EB%A1%9C_%EB%8F%99%EC%8B%9C%EC%97%90_%EA%B0%80%EC%9E%85%ED%95%98%EB%A9%B4_%EB%8A%A6%EC%9D%80_%EC%AA%BD%EC%97%90_%EC%9D%B4%EB%AF%B8_%EA%B0%80%EC%9E%85%EB%90%9C_%EC%9D%B4%EB%A9%94%EC%9D%BC%EC%9D%B4%EC%97%90%EC%9A%94_PR186_soooni1229-art.md)
- [검수 문서의 '1세 이하' 나이 금기를 코드가 잡지 못하고, 바르는 약 약사 확인 이유에 '먹이지' 문구가 나감](troubleshooting/code-review/2026-12-16_%EA%B2%80%EC%88%98_%EB%AC%B8%EC%84%9C%EC%9D%98_1%EC%84%B8_%EC%9D%B4%ED%95%98_%EB%82%98%EC%9D%B4_%EA%B8%88%EA%B8%B0%EB%A5%BC_%EC%BD%94%EB%93%9C%EA%B0%80_%EC%9E%A1%EC%A7%80_%EB%AA%BB%ED%95%98%EA%B3%A0_%EB%B0%94%EB%A5%B4%EB%8A%94_%EC%95%BD_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_PR189_JR1121-oss.md)
- [금기 병 이름이 든 LLM 문장을 통째로 빼서 같은 문장의 다른 경고가 사라짐 (동화록소닌정 '다른 감기약과 함께 먹이지 말고, 간장애가 있으면 …')](troubleshooting/code-review/2026-12-16_%EA%B8%88%EA%B8%B0_%EB%B3%91_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%93%A0_LLM_%EB%AC%B8%EC%9E%A5%EC%9D%84_%ED%86%B5%EC%A7%B8%EB%A1%9C_%EB%B9%BC%EC%84%9C_%EA%B0%99%EC%9D%80_%EB%AC%B8%EC%9E%A5%EC%9D%98_%EB%8B%A4%EB%A5%B8_%EA%B2%BD%EA%B3%A0%EA%B0%80_%EC%82%AC%EB%9D%BC_PR184_egod8514-hash.md)
- ['〔급여〕'처럼 괄호로 시작하는 약 이름의 제형·단위가 빈칸이 됨](troubleshooting/code-review/2026-12-16_%EA%B8%89%EC%97%AC_%EC%B2%98%EB%9F%BC_%EA%B4%84%ED%98%B8%EB%A1%9C_%EC%8B%9C%EC%9E%91%ED%95%98%EB%8A%94_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%98_%EC%A0%9C%ED%98%95_%EB%8B%A8%EC%9C%84%EA%B0%80_%EB%B9%88%EC%B9%B8%EC%9D%B4_%EB%90%A8_PR192_kangkiwi.md)
- [대괄호 품목명에서 보험코드를 잘못 읽으면 다른 약 이름으로 바뀌고 확인도 묻지 않음 (명문아모클란듀오시럽 → 네오시럽)](troubleshooting/code-review/2026-12-16_%EB%8C%80%EA%B4%84%ED%98%B8_%ED%92%88%EB%AA%A9%EB%AA%85%EC%97%90%EC%84%9C_%EB%B3%B4%ED%97%98%EC%BD%94%EB%93%9C%EB%A5%BC_%EC%9E%98%EB%AA%BB_%EC%9D%BD%EC%9C%BC%EB%A9%B4_%EB%8B%A4%EB%A5%B8_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9C%BC%EB%A1%9C_%EB%B0%94%EB%80%8C%EA%B3%A0_%ED%99%95%EC%9D%B8%EB%8F%84_%EB%AC%BB_PR192_kangkiwi.md)
- [등록 알레르기와 관련된 금기가 알레르기 규칙 문장 없이도 목록에서 빠짐 (지스로맥스건조시럽 + 에리스로마이신 등)](troubleshooting/code-review/2026-12-16_%EB%93%B1%EB%A1%9D_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EC%99%80_%EA%B4%80%EB%A0%A8%EB%90%9C_%EA%B8%88%EA%B8%B0%EA%B0%80_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EA%B7%9C%EC%B9%99_%EB%AC%B8%EC%9E%A5_%EC%97%86%EC%9D%B4%EB%8F%84_%EB%AA%A9%EB%A1%9D%EC%97%90%EC%84%9C_%EB%B9%A0%EC%A7%90_%EC%A7%80%EC%8A%A4_PR184_egod8514-hash.md)
- [매일 쓰고 숨찰 때 더 쓰는 흡입기를 필요시로 읽음](troubleshooting/code-review/2026-12-16_%EB%A7%A4%EC%9D%BC_%EC%93%B0%EA%B3%A0_%EC%88%A8%EC%B0%B0_%EB%95%8C_%EB%8D%94_%EC%93%B0%EB%8A%94_%ED%9D%A1%EC%9E%85%EA%B8%B0%EB%A5%BC_%ED%95%84%EC%9A%94%EC%8B%9C%EB%A1%9C_%EC%9D%BD%EC%9D%8C_PR192_kangkiwi.md)
- ["물에 개어" 안내 숫자에 근거 있는 약과 코드 보관 팁이 섞임](troubleshooting/code-review/2026-12-16_%EB%AC%BC%EC%97%90_%EA%B0%9C%EC%96%B4_%EC%95%88%EB%82%B4_%EC%88%AB%EC%9E%90%EC%97%90_%EA%B7%BC%EA%B1%B0_%EC%9E%88%EB%8A%94_%EC%95%BD%EA%B3%BC_%EC%BD%94%EB%93%9C_%EB%B3%B4%EA%B4%80_%ED%8C%81%EC%9D%B4_%EC%84%9E%EC%9E%84_PR185_JR1121-oss.md)
- [병명 '충치 없음'·'충치 예방'·'충치 치료 예정'에도 치과 치료 후 안내와 발치·수면 질문이 나옴](troubleshooting/code-review/2026-12-16_%EB%B3%91%EB%AA%85_%EC%B6%A9%EC%B9%98_%EC%97%86%EC%9D%8C_%EC%B6%A9%EC%B9%98_%EC%98%88%EB%B0%A9_%EC%B6%A9%EC%B9%98_%EC%B9%98%EB%A3%8C_%EC%98%88%EC%A0%95_%EC%97%90%EB%8F%84_%EC%B9%98%EA%B3%BC_%EC%B9%98%EB%A3%8C_%ED%9B%84_%EC%95%88%EB%82%B4%EC%99%80_%EB%B0%9C%EC%B9%98_PR182_JR1121-oss.md)
- [새 생성 테스트가 LLM 답이 아니라 기본 가이드(fallback)로 통과함](troubleshooting/code-review/2026-12-16_%EC%83%88_%EC%83%9D%EC%84%B1_%ED%85%8C%EC%8A%A4%ED%8A%B8%EA%B0%80_LLM_%EB%8B%B5%EC%9D%B4_%EC%95%84%EB%8B%88%EB%9D%BC_%EA%B8%B0%EB%B3%B8_%EA%B0%80%EC%9D%B4%EB%93%9C_fallback_%EB%A1%9C_%ED%86%B5%EA%B3%BC%ED%95%A8_PR184_egod8514-hash.md)
- [아이 나이가 같이 적힌 주의 문장이 DUR 연령 금기 문장 옆에 겹쳐 남음](troubleshooting/code-review/2026-12-16_%EC%95%84%EC%9D%B4_%EB%82%98%EC%9D%B4%EA%B0%80_%EA%B0%99%EC%9D%B4_%EC%A0%81%ED%9E%8C_%EC%A3%BC%EC%9D%98_%EB%AC%B8%EC%9E%A5%EC%9D%B4_DUR_%EC%97%B0%EB%A0%B9_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5_%EC%98%86%EC%97%90_%EA%B2%B9%EC%B3%90_%EB%82%A8%EC%9D%8C_PR189_JR1121-oss.md)
- [알레르기 규칙이 걸린 카드에서 조건이 하나인 코드 금기 문장은 지워짐 (별개의 설폰아미드 알레르기 금기)](troubleshooting/code-review/2026-12-16_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EA%B7%9C%EC%B9%99%EC%9D%B4_%EA%B1%B8%EB%A6%B0_%EC%B9%B4%EB%93%9C%EC%97%90%EC%84%9C_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%ED%95%98%EB%82%98%EC%9D%B8_%EC%BD%94%EB%93%9C_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EC%9D%80_%EC%A7%80%EC%9B%8C%EC%A7%90_%EB%B3%84%EA%B0%9C%EC%9D%98_PR184_egod8514-hash.md)
- [약봉투의 '1/2정'을 2정, '0,25정'을 25정으로 읽어도 확인 표시가 없었음](troubleshooting/code-review/2026-12-16_%EC%95%BD%EB%B4%89%ED%88%AC%EC%9D%98_1_2%EC%A0%95_%EC%9D%84_2%EC%A0%95_0_25%EC%A0%95_%EC%9D%84_25%EC%A0%95%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EC%96%B4%EB%8F%84_%ED%99%95%EC%9D%B8_%ED%91%9C%EC%8B%9C%EA%B0%80_%EC%97%86%EC%97%88_PR187_thgPwls98.md)
- [약봉투의 'No. 2정'을 0.2정으로, '1. 2정'을 확인 표시 없이 1.2정으로 읽었음](troubleshooting/code-review/2026-12-16_%EC%95%BD%EB%B4%89%ED%88%AC%EC%9D%98_No._2%EC%A0%95_%EC%9D%84_0.2%EC%A0%95%EC%9C%BC%EB%A1%9C_1._2%EC%A0%95_%EC%9D%84_%ED%99%95%EC%9D%B8_%ED%91%9C%EC%8B%9C_%EC%97%86%EC%9D%B4_1.2%EC%A0%95_PR187_thgPwls98.md)
- [예시 문장을 고치자 평가 테스트가 예전 예시 문장을 찾지 못해 실패함](troubleshooting/code-review/2026-12-16_%EC%98%88%EC%8B%9C_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EA%B3%A0%EC%B9%98%EC%9E%90_%ED%8F%89%EA%B0%80_%ED%85%8C%EC%8A%A4%ED%8A%B8%EA%B0%80_%EC%98%88%EC%A0%84_%EC%98%88%EC%8B%9C_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EC%B0%BE%EC%A7%80_%EB%AA%BB%ED%95%B4_%EC%8B%A4%ED%8C%A8%ED%95%A8_PR185_JR1121-oss.md)
- [카카오 가입 중 뒤로 가면 이메일 로그인이 안 됨](troubleshooting/code-review/2026-12-16_%EC%B9%B4%EC%B9%B4%EC%98%A4_%EA%B0%80%EC%9E%85_%EC%A4%91_%EB%92%A4%EB%A1%9C_%EA%B0%80%EB%A9%B4_%EC%9D%B4%EB%A9%94%EC%9D%BC_%EB%A1%9C%EA%B7%B8%EC%9D%B8%EC%9D%B4_%EC%95%88_%EB%90%A8_PR186_soooni1229-art.md)
- [카카오 연결이 이미 끊긴 회원은 탈퇴를 못 함 (계속 502)](troubleshooting/code-review/2026-12-16_%EC%B9%B4%EC%B9%B4%EC%98%A4_%EC%97%B0%EA%B2%B0%EC%9D%B4_%EC%9D%B4%EB%AF%B8_%EB%81%8A%EA%B8%B4_%ED%9A%8C%EC%9B%90%EC%9D%80_%ED%83%88%ED%87%B4%EB%A5%BC_%EB%AA%BB_%ED%95%A8_%EA%B3%84%EC%86%8D_502_PR186_soooni1229-art.md)
- [카카오 키가 없거나 Redis가 안 되면 카카오 버튼을 누른 화면에 JSON 글자만 보임](troubleshooting/code-review/2026-12-16_%EC%B9%B4%EC%B9%B4%EC%98%A4_%ED%82%A4%EA%B0%80_%EC%97%86%EA%B1%B0%EB%82%98_Redis%EA%B0%80_%EC%95%88_%EB%90%98%EB%A9%B4_%EC%B9%B4%EC%B9%B4%EC%98%A4_%EB%B2%84%ED%8A%BC%EC%9D%84_%EB%88%84%EB%A5%B8_%ED%99%94%EB%A9%B4%EC%97%90_JSON_PR186_soooni1229-art.md)
- [카카오로 가입해도 개인정보 동의 문구에 카카오 회원번호가 없음](troubleshooting/code-review/2026-12-16_%EC%B9%B4%EC%B9%B4%EC%98%A4%EB%A1%9C_%EA%B0%80%EC%9E%85%ED%95%B4%EB%8F%84_%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4_%EB%8F%99%EC%9D%98_%EB%AC%B8%EA%B5%AC%EC%97%90_%EC%B9%B4%EC%B9%B4%EC%98%A4_%ED%9A%8C%EC%9B%90%EB%B2%88%ED%98%B8%EA%B0%80_%EC%97%86%EC%9D%8C_PR186_soooni1229-art.md)
- [같은 개봉 후 조건이 두 번 적히면 문장 순서에 따라 '실온에서 빛을 피해 보관'이 빠짐](troubleshooting/code-review/2026-12-17_%EA%B0%99%EC%9D%80_%EA%B0%9C%EB%B4%89_%ED%9B%84_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EB%91%90_%EB%B2%88_%EC%A0%81%ED%9E%88%EB%A9%B4_%EB%AC%B8%EC%9E%A5_%EC%88%9C%EC%84%9C%EC%97%90_%EB%94%B0%EB%9D%BC_%EC%8B%A4%EC%98%A8%EC%97%90%EC%84%9C_%EB%B9%9B%EC%9D%84_%ED%94%BC%ED%95%B4_%EB%B3%B4_PR198_egod8514-hash.md)
- [같은 나이 금기가 두 번 나옴 ('12세 미만은 먹으면 안 돼요')](troubleshooting/code-review/2026-12-17_%EA%B0%99%EC%9D%80_%EB%82%98%EC%9D%B4_%EA%B8%88%EA%B8%B0%EA%B0%80_%EB%91%90_%EB%B2%88_%EB%82%98%EC%98%B4_12%EC%84%B8_%EB%AF%B8%EB%A7%8C%EC%9D%80_%EB%A8%B9%EC%9C%BC%EB%A9%B4_%EC%95%88_%EB%8F%BC%EC%9A%94_PR197_egod8514-hash.md)
- [겹치는 금기 항목을 뺄 때 남은 항목이 목록 뒤로 밀림](troubleshooting/code-review/2026-12-17_%EA%B2%B9%EC%B9%98%EB%8A%94_%EA%B8%88%EA%B8%B0_%ED%95%AD%EB%AA%A9%EC%9D%84_%EB%BA%84_%EB%95%8C_%EB%82%A8%EC%9D%80_%ED%95%AD%EB%AA%A9%EC%9D%B4_%EB%AA%A9%EB%A1%9D_%EB%92%A4%EB%A1%9C_%EB%B0%80%EB%A6%BC_PR197_egod8514-hash.md)
- [글루코사민 알레르기에 맥시부펜시럽 소염진통제 금기가 걸림](troubleshooting/code-review/2026-12-17_%EA%B8%80%EB%A3%A8%EC%BD%94%EC%82%AC%EB%AF%BC_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EC%97%90_%EB%A7%A5%EC%8B%9C%EB%B6%80%ED%8E%9C%EC%8B%9C%EB%9F%BD_%EC%86%8C%EC%97%BC%EC%A7%84%ED%86%B5%EC%A0%9C_%EA%B8%88%EA%B8%B0%EA%B0%80_%EA%B1%B8%EB%A6%BC_PR202_JR1121-oss.md)
- [나이 금기 문장을 '필요 시'·'주요 성분'의 '요'에서 나눠 같은 금기를 두 번 붙임](troubleshooting/code-review/2026-12-17_%EB%82%98%EC%9D%B4_%EA%B8%88%EA%B8%B0_%EB%AC%B8%EC%9E%A5%EC%9D%84_%ED%95%84%EC%9A%94_%EC%8B%9C_%EC%A3%BC%EC%9A%94_%EC%84%B1%EB%B6%84_%EC%9D%98_%EC%9A%94_%EC%97%90%EC%84%9C_%EB%82%98%EB%88%A0_%EA%B0%99%EC%9D%80_%EA%B8%88%EA%B8%B0%EB%A5%BC_%EB%91%90_%EB%B2%88_PR197_egod8514-hash.md)
- ['미숙아 및 신생아' 금기가 15세에게도 나옴 (페니라민정)](troubleshooting/code-review/2026-12-17_%EB%AF%B8%EC%88%99%EC%95%84_%EB%B0%8F_%EC%8B%A0%EC%83%9D%EC%95%84_%EA%B8%88%EA%B8%B0%EA%B0%80_15%EC%84%B8%EC%97%90%EA%B2%8C%EB%8F%84_%EB%82%98%EC%98%B4_%ED%8E%98%EB%8B%88%EB%9D%BC%EB%AF%BC%EC%A0%95_PR197_egod8514-hash.md)
- [병용 약 이름만 금기 목록에 나와 병처럼 읽힘 (디푸루칸캡슐 '에르고타민, 디히드로에르고타민')](troubleshooting/code-review/2026-12-17_%EB%B3%91%EC%9A%A9_%EC%95%BD_%EC%9D%B4%EB%A6%84%EB%A7%8C_%EA%B8%88%EA%B8%B0_%EB%AA%A9%EB%A1%9D%EC%97%90_%EB%82%98%EC%99%80_%EB%B3%91%EC%B2%98%EB%9F%BC_%EC%9D%BD%ED%9E%98_%EB%94%94%ED%91%B8%EB%A3%A8%EC%B9%B8%EC%BA%A1%EC%8A%90_%EC%97%90%EB%A5%B4%EA%B3%A0%ED%83%80%EB%AF%BC_%EB%94%94%ED%9E%88%EB%93%9C_PR197_egod8514-hash.md)
- [보관 원문의 '흔들지 않으면'(흔들라는 조건)이 '흔들지 마세요'가 됨](troubleshooting/code-review/2026-12-17_%EB%B3%B4%EA%B4%80_%EC%9B%90%EB%AC%B8%EC%9D%98_%ED%9D%94%EB%93%A4%EC%A7%80_%EC%95%8A%EC%9C%BC%EB%A9%B4_%ED%9D%94%EB%93%A4%EB%9D%BC%EB%8A%94_%EC%A1%B0%EA%B1%B4_%EC%9D%B4_%ED%9D%94%EB%93%A4%EC%A7%80_%EB%A7%88%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%90%A8_PR198_egod8514-hash.md)
- [분리형 약봉투 영수증의 '0.' + '90'이 90으로 읽혀 1회 용량이 100배가 됨 · 총투와 안 맞는 숫자를 그대로 저장](troubleshooting/code-review/2026-12-17_%EB%B6%84%EB%A6%AC%ED%98%95_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%98%81%EC%88%98%EC%A6%9D%EC%9D%98_0._90_%EC%9D%B4_90%EC%9C%BC%EB%A1%9C_%EC%9D%BD%ED%98%80_1%ED%9A%8C_%EC%9A%A9%EB%9F%89%EC%9D%B4_100%EB%B0%B0%EA%B0%80_PR200_thgPwls98.md)
- [분리형 약봉투 정기약이 효능·주의 문장의 '필요시'로 필요시 약이 되어 하루 횟수가 지워짐](troubleshooting/code-review/2026-12-17_%EB%B6%84%EB%A6%AC%ED%98%95_%EC%95%BD%EB%B4%89%ED%88%AC_%EC%A0%95%EA%B8%B0%EC%95%BD%EC%9D%B4_%ED%9A%A8%EB%8A%A5_%EC%A3%BC%EC%9D%98_%EB%AC%B8%EC%9E%A5%EC%9D%98_%ED%95%84%EC%9A%94%EC%8B%9C_%EB%A1%9C_%ED%95%84%EC%9A%94%EC%8B%9C_%EC%95%BD%EC%9D%B4_%EB%90%98%EC%96%B4_%ED%95%98%EB%A3%A8_PR200_thgPwls98.md)
- [성장·철분 안내가 주의 칸에 이미 있어도 약사 확인 이유에 다시 붙음](troubleshooting/code-review/2026-12-17_%EC%84%B1%EC%9E%A5_%EC%B2%A0%EB%B6%84_%EC%95%88%EB%82%B4%EA%B0%80_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%97%90_%EC%9D%B4%EB%AF%B8_%EC%9E%88%EC%96%B4%EB%8F%84_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EC%97%90_%EB%8B%A4%EC%8B%9C_%EB%B6%99%EC%9D%8C_PR197_egod8514-hash.md)
- [약 이름이 두 상자로 나뉘면('세토펜' | '현탁액') 멀쩡한 약봉투가 빠진 약으로 RETAKE됨](troubleshooting/code-review/2026-12-17_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%B4_%EB%91%90_%EC%83%81%EC%9E%90%EB%A1%9C_%EB%82%98%EB%89%98%EB%A9%B4_%EC%84%B8%ED%86%A0%ED%8E%9C_%ED%98%84%ED%83%81%EC%95%A1_%EB%A9%80%EC%A9%A1%ED%95%9C_%EC%95%BD%EB%B4%89%ED%88%AC%EA%B0%80_%EB%B9%A0%EC%A7%84_%EC%95%BD%EC%9C%BC%EB%A1%9C_RE_PR200_thgPwls98.md)
- [약봉투를 더할 때 처방전에서 옮긴 하루 최대 횟수가 약봉투 값으로 조용히 바뀜 (3 → 4)](troubleshooting/code-review/2026-12-17_%EC%95%BD%EB%B4%89%ED%88%AC%EB%A5%BC_%EB%8D%94%ED%95%A0_%EB%95%8C_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%97%90%EC%84%9C_%EC%98%AE%EA%B8%B4_%ED%95%98%EB%A3%A8_%EC%B5%9C%EB%8C%80_%ED%9A%9F%EC%88%98%EA%B0%80_%EC%95%BD%EB%B4%89%ED%88%AC_%EA%B0%92%EC%9C%BC%EB%A1%9C_%EC%A1%B0%EC%9A%A9%ED%9E%88_%EB%B0%94_PR200_thgPwls98.md)
- [약사 확인 이유가 80자에서 잘려 '…약사에게…'로 끝나고, 주의 칸에 있던 안내도 함께 사라짐 (부광덱사메타손정·메치론정)](troubleshooting/code-review/2026-12-17_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_80%EC%9E%90%EC%97%90%EC%84%9C_%EC%9E%98%EB%A0%A4_%EC%95%BD%EC%82%AC%EC%97%90%EA%B2%8C_%EB%A1%9C_%EB%81%9D%EB%82%98%EA%B3%A0_%EC%A3%BC%EC%9D%98_%EC%B9%B8%EC%97%90_%EC%9E%88%EB%8D%98_%EC%95%88%EB%82%B4%EB%8F%84_PR197_egod8514-hash.md)
- [이부프로펜피코놀(외용 크림) 알레르기가 소염진통제 계열로 읽힘](troubleshooting/code-review/2026-12-17_%EC%9D%B4%EB%B6%80%ED%94%84%EB%A1%9C%ED%8E%9C%ED%94%BC%EC%BD%94%EB%86%80_%EC%99%B8%EC%9A%A9_%ED%81%AC%EB%A6%BC_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0%EA%B0%80_%EC%86%8C%EC%97%BC%EC%A7%84%ED%86%B5%EC%A0%9C_%EA%B3%84%EC%97%B4%EB%A1%9C_%EC%9D%BD%ED%9E%98_PR202_JR1121-oss.md)
- ['임부 및 소아(주사제에 한함)'가 정제 카드에, '임산부 및 신생아'가 6세 카드에 나옴](troubleshooting/code-review/2026-12-17_%EC%9E%84%EB%B6%80_%EB%B0%8F_%EC%86%8C%EC%95%84_%EC%A3%BC%EC%82%AC%EC%A0%9C%EC%97%90_%ED%95%9C%ED%95%A8_%EA%B0%80_%EC%A0%95%EC%A0%9C_%EC%B9%B4%EB%93%9C%EC%97%90_%EC%9E%84%EC%82%B0%EB%B6%80_%EB%B0%8F_%EC%8B%A0%EC%83%9D%EC%95%84_%EA%B0%80_6%EC%84%B8_%EC%B9%B4%EB%93%9C_PR198_egod8514-hash.md)
- [주의 문장의 다른 상표('타이레놀 등과 함께 복용금지') 때문에 정상 약봉투가 빠진 약으로 RETAKE됨](troubleshooting/code-review/2026-12-17_%EC%A3%BC%EC%9D%98_%EB%AC%B8%EC%9E%A5%EC%9D%98_%EB%8B%A4%EB%A5%B8_%EC%83%81%ED%91%9C_%ED%83%80%EC%9D%B4%EB%A0%88%EB%86%80_%EB%93%B1%EA%B3%BC_%ED%95%A8%EA%BB%98_%EB%B3%B5%EC%9A%A9%EA%B8%88%EC%A7%80_%EB%95%8C%EB%AC%B8%EC%97%90_%EC%A0%95%EC%83%81_%EC%95%BD%EB%B4%89%ED%88%AC%EA%B0%80_%EB%B9%A0_PR200_thgPwls98.md)
- ['중증 간장애가 있는 18세 미만 환자에게 투여해서는 안 된다'를 18세 미만 전체의 금기로 읽음](troubleshooting/code-review/2026-12-17_%EC%A4%91%EC%A6%9D_%EA%B0%84%EC%9E%A5%EC%95%A0%EA%B0%80_%EC%9E%88%EB%8A%94_18%EC%84%B8_%EB%AF%B8%EB%A7%8C_%ED%99%98%EC%9E%90%EC%97%90%EA%B2%8C_%ED%88%AC%EC%97%AC%ED%95%B4%EC%84%9C%EB%8A%94_%EC%95%88_%EB%90%9C%EB%8B%A4_%EB%A5%BC_18%EC%84%B8_%EB%AF%B8%EB%A7%8C_PR198_egod8514-hash.md)
- [참고자료에 없는 병이 섞인 LLM 약사 확인 이유가 통과함 ('… 결핍증, 뇌전증이 있는지')](troubleshooting/code-review/2026-12-17_%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C%EC%97%90_%EC%97%86%EB%8A%94_%EB%B3%91%EC%9D%B4_%EC%84%9E%EC%9D%B8_LLM_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EC%9D%B4%EC%9C%A0%EA%B0%80_%ED%86%B5%EA%B3%BC%ED%95%A8_%EA%B2%B0%ED%95%8D%EC%A6%9D_%EB%87%8C%EC%A0%84%EC%A6%9D%EC%9D%B4_PR197_egod8514-hash.md)
- [청소년 말투 바꾸기가 일부만 돼 한 화면에 두 말투가 섞임](troubleshooting/code-review/2026-12-17_%EC%B2%AD%EC%86%8C%EB%85%84_%EB%A7%90%ED%88%AC_%EB%B0%94%EA%BE%B8%EA%B8%B0%EA%B0%80_%EC%9D%BC%EB%B6%80%EB%A7%8C_%EB%8F%BC_%ED%95%9C_%ED%99%94%EB%A9%B4%EC%97%90_%EB%91%90_%EB%A7%90%ED%88%AC%EA%B0%80_%EC%84%9E%EC%9E%84_PR202_JR1121-oss.md)
- [(확인만) 나이와 다른 금기가 한 항목에 섞인 허가 원문 ('2세 미만 유아 또는 녹내장')](troubleshooting/code-review/2026-12-17_%ED%99%95%EC%9D%B8%EB%A7%8C_%EB%82%98%EC%9D%B4%EC%99%80_%EB%8B%A4%EB%A5%B8_%EA%B8%88%EA%B8%B0%EA%B0%80_%ED%95%9C_%ED%95%AD%EB%AA%A9%EC%97%90_%EC%84%9E%EC%9D%B8_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_2%EC%84%B8_%EB%AF%B8%EB%A7%8C_%EC%9C%A0%EC%95%84_%EB%98%90%EB%8A%94_PR197_egod8514-hash.md)
- [#204·#207이 둘 다 마이그레이션 21번(`21_20261218120000_`)을 추가함](troubleshooting/code-review/2026-12-18_204_207%EC%9D%B4_%EB%91%98_%EB%8B%A4_%EB%A7%88%EC%9D%B4%EA%B7%B8%EB%A0%88%EC%9D%B4%EC%85%98_21%EB%B2%88_21_20261218120000_PR207_JR1121-oss.md)
- [로그인 전 소개에 함께 돌보기·투약의뢰서가 없고, 홈의 지금 먹일 약 카드가 전체 진한 초록임](troubleshooting/code-review/2026-12-18_%EB%A1%9C%EA%B7%B8%EC%9D%B8_%EC%A0%84_%EC%86%8C%EA%B0%9C%EC%97%90_%ED%95%A8%EA%BB%98_%EB%8F%8C%EB%B3%B4%EA%B8%B0_%ED%88%AC%EC%95%BD%EC%9D%98%EB%A2%B0%EC%84%9C%EA%B0%80_%EC%97%86%EA%B3%A0_%ED%99%88%EC%9D%98_%EC%A7%80%EA%B8%88_%EB%A8%B9%EC%9D%BC_%EC%95%BD_%EC%B9%B4%EB%93%9C%EA%B0%80_PR204_thgPwls98.md)
- [먹는 약 이름의 '코'·'겔'로 경로를 코·피부로 정해, 허가 원문에 근거가 있는 '흔들어 먹여 주세요'를 지움](troubleshooting/code-review/2026-12-18_%EB%A8%B9%EB%8A%94_%EC%95%BD_%EC%9D%B4%EB%A6%84%EC%9D%98_%EC%BD%94_%EA%B2%94_%EB%A1%9C_%EA%B2%BD%EB%A1%9C%EB%A5%BC_%EC%BD%94_%ED%94%BC%EB%B6%80%EB%A1%9C_%EC%A0%95%ED%95%B4_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8%EC%97%90_%EA%B7%BC%EA%B1%B0%EA%B0%80_%EC%9E%88%EB%8A%94_PR203_egod8514-hash.md)
- [문장을 절로 나눌 때 참고자료에만 근거가 있는 앞 절, 눈약에 근거 없이 허용하던 앞 절까지 지움](troubleshooting/code-review/2026-12-18_%EB%AC%B8%EC%9E%A5%EC%9D%84_%EC%A0%88%EB%A1%9C_%EB%82%98%EB%88%8C_%EB%95%8C_%EC%B0%B8%EA%B3%A0%EC%9E%90%EB%A3%8C%EC%97%90%EB%A7%8C_%EA%B7%BC%EA%B1%B0%EA%B0%80_%EC%9E%88%EB%8A%94_%EC%95%9E_%EC%A0%88_%EB%88%88%EC%95%BD%EC%97%90_%EA%B7%BC%EA%B1%B0_%EC%97%86%EC%9D%B4_%ED%97%88%EC%9A%A9_PR203_egod8514-hash.md)
- ['사용 전 잘 흔들어 복용하되, 냉동하지 않는다'의 '않는다' 때문에 흔들기 안내는 지우고 '흔들지 말고' 안내는 통과시킴](troubleshooting/code-review/2026-12-18_%EC%82%AC%EC%9A%A9_%EC%A0%84_%EC%9E%98_%ED%9D%94%EB%93%A4%EC%96%B4_%EB%B3%B5%EC%9A%A9%ED%95%98%EB%90%98_%EB%83%89%EB%8F%99%ED%95%98%EC%A7%80_%EC%95%8A%EB%8A%94%EB%8B%A4_%EC%9D%98_%EC%95%8A%EB%8A%94%EB%8B%A4_%EB%95%8C%EB%AC%B8%EC%97%90_%ED%9D%94%EB%93%A4%EA%B8%B0_%EC%95%88%EB%82%B4%EB%8A%94_PR203_egod8514-hash.md)
- [식약처 허가 원문 요약 약 둘이 같은 성분인데 LLM이 이유를 비우면 약사 확인 안내가 사라짐 (에이씰린캡슐 + 맥시썰탐정)](troubleshooting/code-review/2026-12-18_%EC%8B%9D%EC%95%BD%EC%B2%98_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_%EC%9A%94%EC%95%BD_%EC%95%BD_%EB%91%98%EC%9D%B4_%EA%B0%99%EC%9D%80_%EC%84%B1%EB%B6%84%EC%9D%B8%EB%8D%B0_LLM%EC%9D%B4_%EC%9D%B4%EC%9C%A0%EB%A5%BC_%EB%B9%84%EC%9A%B0%EB%A9%B4_%EC%95%BD%EC%82%AC_PR206_JR1121-oss.md)
- [식약처 허가 원문 요약 약: 화면은 약사 확인 경고를 뺐는데 챗봇은 계속 약사 확인을 말하고, 휴대폰에서는 출처 설명이 보이지 않음](troubleshooting/code-review/2026-12-18_%EC%8B%9D%EC%95%BD%EC%B2%98_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8_%EC%9A%94%EC%95%BD_%EC%95%BD_%ED%99%94%EB%A9%B4%EC%9D%80_%EC%95%BD%EC%82%AC_%ED%99%95%EC%9D%B8_%EA%B2%BD%EA%B3%A0%EB%A5%BC_%EB%BA%90%EB%8A%94%EB%8D%B0_%EC%B1%97%EB%B4%87%EC%9D%80_%EA%B3%84%EC%86%8D_%EC%95%BD%EC%82%AC_PR206_JR1121-oss.md)
- ['앉혀 두세요'·'1분간 눌러 두세요'를 보관 안내로 읽어 보관 문장만 근거로 찾음](troubleshooting/code-review/2026-12-18_%EC%95%89%ED%98%80_%EB%91%90%EC%84%B8%EC%9A%94_1%EB%B6%84%EA%B0%84_%EB%88%8C%EB%9F%AC_%EB%91%90%EC%84%B8%EC%9A%94_%EB%A5%BC_%EB%B3%B4%EA%B4%80_%EC%95%88%EB%82%B4%EB%A1%9C_%EC%9D%BD%EC%96%B4_%EB%B3%B4%EA%B4%80_%EB%AC%B8%EC%9E%A5%EB%A7%8C_%EA%B7%BC%EA%B1%B0%EB%A1%9C_%EC%B0%BE_PR203_egod8514-hash.md)
- [처방 확인 화면에서 질병분류기호 맞아요/달라요를 안 고르면 등록 버튼이 이유 없이 꺼져 있음](troubleshooting/code-review/2026-12-18_%EC%B2%98%EB%B0%A9_%ED%99%95%EC%9D%B8_%ED%99%94%EB%A9%B4%EC%97%90%EC%84%9C_%EC%A7%88%EB%B3%91%EB%B6%84%EB%A5%98%EA%B8%B0%ED%98%B8_%EB%A7%9E%EC%95%84%EC%9A%94_%EB%8B%AC%EB%9D%BC%EC%9A%94%EB%A5%BC_%EC%95%88_%EA%B3%A0%EB%A5%B4%EB%A9%B4_%EB%93%B1%EB%A1%9D_%EB%B2%84%ED%8A%BC%EC%9D%B4_%EC%9D%B4%EC%9C%A0_PR207_JR1121-oss.md)
- [청소년 가이드 나이별 주의에 보호자 말투('먹여 주세요')가 남음](troubleshooting/code-review/2026-12-18_%EC%B2%AD%EC%86%8C%EB%85%84_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%82%98%EC%9D%B4%EB%B3%84_%EC%A3%BC%EC%9D%98%EC%97%90_%EB%B3%B4%ED%98%B8%EC%9E%90_%EB%A7%90%ED%88%AC_%EB%A8%B9%EC%97%AC_%EC%A3%BC%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%82%A8%EC%9D%8C_PR201_JR1121-oss.md)
- [허가 원문의 '사용해야'·'괴사 용해'·'노력을 기울여'를 근거로 '물에 녹여'·'고개를 기울여'를 남김 (녹이면 안 되는 약 포함)](troubleshooting/code-review/2026-12-18_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8%EC%9D%98_%EC%82%AC%EC%9A%A9%ED%95%B4%EC%95%BC_%EA%B4%B4%EC%82%AC_%EC%9A%A9%ED%95%B4_%EB%85%B8%EB%A0%A5%EC%9D%84_%EA%B8%B0%EC%9A%B8%EC%97%AC_%EB%A5%BC_%EA%B7%BC%EA%B1%B0%EB%A1%9C_%EB%AC%BC%EC%97%90_%EB%85%B9%EC%97%AC_%EA%B3%A0%EA%B0%9C%EB%A5%BC_PR203_egod8514-hash.md)
- [허가 원문의 '피하여'·'올바르게'를 주사·바르는 문장으로 읽어 근거 있는 사용 요령을 지움](troubleshooting/code-review/2026-12-18_%ED%97%88%EA%B0%80_%EC%9B%90%EB%AC%B8%EC%9D%98_%ED%94%BC%ED%95%98%EC%97%AC_%EC%98%AC%EB%B0%94%EB%A5%B4%EA%B2%8C_%EB%A5%BC_%EC%A3%BC%EC%82%AC_%EB%B0%94%EB%A5%B4%EB%8A%94_%EB%AC%B8%EC%9E%A5%EC%9C%BC%EB%A1%9C_%EC%9D%BD%EC%96%B4_%EA%B7%BC%EA%B1%B0_%EC%9E%88%EB%8A%94_%EC%82%AC%EC%9A%A9_PR203_egod8514-hash.md)
- [가이드 요청 두 개가 겹치면 정상 가이드 대신 기본 가이드가 저장되거나 돌아옴](troubleshooting/code-review/2026-12-20_%EA%B0%80%EC%9D%B4%EB%93%9C_%EC%9A%94%EC%B2%AD_%EB%91%90_%EA%B0%9C%EA%B0%80_%EA%B2%B9%EC%B9%98%EB%A9%B4_%EC%A0%95%EC%83%81_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%8C%80%EC%8B%A0_%EA%B8%B0%EB%B3%B8_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EC%A0%80%EC%9E%A5%EB%90%98%EA%B1%B0%EB%82%98_%EB%8F%8C%EC%95%84_PR211_egod8514-hash.md)
- [이름에 '겔'이 든 먹는 약의 복약 알림이 '약 바를 시간이에요'로 나감 (포타겔현탁액·알마겔현탁액)](troubleshooting/code-review/2026-12-20_%EC%9D%B4%EB%A6%84%EC%97%90_%EA%B2%94_%EC%9D%B4_%EB%93%A0_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%9D%98_%EB%B3%B5%EC%95%BD_%EC%95%8C%EB%A6%BC%EC%9D%B4_%EC%95%BD_%EB%B0%94%EB%A5%BC_%EC%8B%9C%EA%B0%84%EC%9D%B4%EC%97%90%EC%9A%94_%EB%A1%9C_%EB%82%98%EA%B0%90_%ED%8F%AC%ED%83%80%EA%B2%94_PR212_JR1121-oss.md)
- [확인 화면 '약봉투 더하기'로 찍을 때는 이름 가리기 안내가 없음](troubleshooting/code-review/2026-12-20_%ED%99%95%EC%9D%B8_%ED%99%94%EB%A9%B4_%EC%95%BD%EB%B4%89%ED%88%AC_%EB%8D%94%ED%95%98%EA%B8%B0_%EB%A1%9C_%EC%B0%8D%EC%9D%84_%EB%95%8C%EB%8A%94_%EC%9D%B4%EB%A6%84_%EA%B0%80%EB%A6%AC%EA%B8%B0_%EC%95%88%EB%82%B4%EA%B0%80_%EC%97%86%EC%9D%8C_PR208_JR1121-oss.md)
- [LLM_MODEL을 claude-sonnet-5-5로 바꾸면 가이드는 모두 기본 가이드, 챗봇은 502가 됨](troubleshooting/code-review/2026-12-21_LLM_MODEL%EC%9D%84_claude-sonnet-5-5%EB%A1%9C_%EB%B0%94%EA%BE%B8%EB%A9%B4_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%8A%94_%EB%AA%A8%EB%91%90_PR214_JR1121-oss.md)
- ['MAO억제제와 함께 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요'가 문장째 지워져 진료 안내가 사라짐 (페니드정)](troubleshooting/code-review/2026-12-21_MAO%EC%96%B5%EC%A0%9C%EC%A0%9C%EC%99%80_%ED%95%A8%EA%BB%98_%EB%A8%B9%EC%9D%B4%EC%A7%80_%EB%A7%90%EA%B3%A0_3%EC%9D%BC_%EB%84%98%EA%B2%8C_%EB%91%90%ED%86%B5%EC%9D%B4_%EC%9D%B4%EC%96%B4%EC%A7%80%EB%A9%B4_%EC%A7%84%EB%A3%8C%EB%A5%BC_%EB%B0%9B%EC%95%84%EC%9A%94_%EA%B0%80_PR210_egod8514-hash.md)
- [이름에 '겔'·'질정' 글자가 든 먹는 약에 '처방 용법이 약의 모양과 맞지 않아 보여요'가 잘못 켜짐 (겔포스엠현탁액·알마겔정·삼아세프프로질정)](troubleshooting/code-review/2026-12-21_%EC%9D%B4%EB%A6%84%EC%97%90_%EA%B2%94_%EC%A7%88%EC%A0%95_%EA%B8%80%EC%9E%90%EA%B0%80_%EB%93%A0_%EB%A8%B9%EB%8A%94_%EC%95%BD%EC%97%90_%EC%B2%98%EB%B0%A9_%EC%9A%A9%EB%B2%95%EC%9D%B4_%EC%95%BD%EC%9D%98_%EB%AA%A8%EC%96%91%EA%B3%BC_%EB%A7%9E%EC%A7%80_%EC%95%8A%EC%95%84_%EB%B3%B4_PR210_egod8514-hash.md)
- [PDF를 올릴 때 개인정보 가리기 안내가 맞지 않음](troubleshooting/code-review/2026-12-22_PDF%EB%A5%BC_%EC%98%AC%EB%A6%B4_%EB%95%8C_%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4_%EA%B0%80%EB%A6%AC%EA%B8%B0_%EC%95%88%EB%82%B4%EA%B0%80_%EB%A7%9E%EC%A7%80_%EC%95%8A%EC%9D%8C_PR226_thgPwls98.md)
- [건강기록에서 약이 20개를 넘거나 다녀온 날을 비우고 저장하면 이유 없이 "저장하지 못했어요"만 나옴](troubleshooting/code-review/2026-12-22_%EA%B1%B4%EA%B0%95%EA%B8%B0%EB%A1%9D%EC%97%90%EC%84%9C_%EC%95%BD%EC%9D%B4_20%EA%B0%9C%EB%A5%BC_%EB%84%98%EA%B1%B0%EB%82%98_%EB%8B%A4%EB%85%80%EC%98%A8_%EB%82%A0%EC%9D%84_%EB%B9%84%EC%9A%B0%EA%B3%A0_%EC%A0%80%EC%9E%A5%ED%95%98%EB%A9%B4_%EC%9D%B4%EC%9C%A0_%EC%97%86%EC%9D%B4_%EC%A0%80_PR220_JR1121-oss.md)
- [동의 절차가 끝나지 않은 아이도 직접 남긴 건강기록이 저장되고, 철회 안내에는 건강기록이 빠져 있음](troubleshooting/code-review/2026-12-22_%EB%8F%99%EC%9D%98_%EC%A0%88%EC%B0%A8%EA%B0%80_%EB%81%9D%EB%82%98%EC%A7%80_%EC%95%8A%EC%9D%80_%EC%95%84%EC%9D%B4%EB%8F%84_%EC%A7%81%EC%A0%91_%EB%82%A8%EA%B8%B4_%EA%B1%B4%EA%B0%95%EA%B8%B0%EB%A1%9D%EC%9D%B4_%EC%A0%80%EC%9E%A5%EB%90%98%EA%B3%A0_%EC%B2%A0%ED%9A%8C_%EC%95%88%EB%82%B4%EC%97%90%EB%8A%94_PR220_JR1121-oss.md)
- [먹는 때를 서버가 내려 주게 바꿨는데 명세서와 함수 설명은 예전 그대로임](troubleshooting/code-review/2026-12-22_%EB%A8%B9%EB%8A%94_%EB%95%8C%EB%A5%BC_%EC%84%9C%EB%B2%84%EA%B0%80_%EB%82%B4%EB%A0%A4_%EC%A3%BC%EA%B2%8C_%EB%B0%94%EA%BF%A8%EB%8A%94%EB%8D%B0_%EB%AA%85%EC%84%B8%EC%84%9C%EC%99%80_%ED%95%A8%EC%88%98_%EC%84%A4%EB%AA%85%EC%9D%80_%EC%98%88%EC%A0%84_%EA%B7%B8%EB%8C%80%EB%A1%9C%EC%9E%84_PR219_JR1121-oss.md)
- [병명 '중이염 아닙니다'가 중이염 문서를 찾고, '급성 인후두염'·'맹장염'·'구개열'이 다른 병 문서를 받음](troubleshooting/code-review/2026-12-22_%EB%B3%91%EB%AA%85_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%95%84%EB%8B%99%EB%8B%88%EB%8B%A4_%EA%B0%80_%EC%A4%91%EC%9D%B4%EC%97%BC_%EB%AC%B8%EC%84%9C%EB%A5%BC_%EC%B0%BE%EA%B3%A0_%EA%B8%89%EC%84%B1_%EC%9D%B8%ED%9B%84%EB%91%90%EC%97%BC_%EB%A7%B9%EC%9E%A5%EC%97%BC_%EA%B5%AC%EA%B0%9C%EC%97%B4_%EC%9D%B4_PR231_thgPwls98.md)
- [병명·증상을 그대로 두고 저장해도 가이드를 다시 만들어, LLM이 실패하면 멀쩡한 가이드가 기본 가이드로 바뀜](troubleshooting/code-review/2026-12-22_%EB%B3%91%EB%AA%85_%EC%A6%9D%EC%83%81%EC%9D%84_%EA%B7%B8%EB%8C%80%EB%A1%9C_%EB%91%90%EA%B3%A0_%EC%A0%80%EC%9E%A5%ED%95%B4%EB%8F%84_%EA%B0%80%EC%9D%B4%EB%93%9C%EB%A5%BC_%EB%8B%A4%EC%8B%9C_%EB%A7%8C%EB%93%A4%EC%96%B4_LLM%EC%9D%B4_%EC%8B%A4%ED%8C%A8%ED%95%98%EB%A9%B4_%EB%A9%80_PR227_egod8514-hash.md)
- [병명 칸이 빈 채로 기호만 확인한 처방에 맞는 자료가 없으면 '적어 주신 병명()'으로 빈 괄호가 나옴](troubleshooting/code-review/2026-12-22_%EB%B3%91%EB%AA%85_%EC%B9%B8%EC%9D%B4_%EB%B9%88_%EC%B1%84%EB%A1%9C_%EA%B8%B0%ED%98%B8%EB%A7%8C_%ED%99%95%EC%9D%B8%ED%95%9C_%EC%B2%98%EB%B0%A9%EC%97%90_%EB%A7%9E%EB%8A%94_%EC%9E%90%EB%A3%8C%EA%B0%80_%EC%97%86%EC%9C%BC%EB%A9%B4_%EC%A0%81%EC%96%B4_%EC%A3%BC%EC%8B%A0_%EB%B3%91%EB%AA%85_PR227_egod8514-hash.md)
- [병명 '폐렴 없이 기관지염'·'중이염 아닌 감기'에 부정한 병의 안내가 붙고, '상기도감염'·'치아우식증'·'발목을 삐었어요'는 안내가 없음](troubleshooting/code-review/2026-12-22_%EB%B3%91%EB%AA%85_%ED%8F%90%EB%A0%B4_%EC%97%86%EC%9D%B4_%EA%B8%B0%EA%B4%80%EC%A7%80%EC%97%BC_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%95%84%EB%8B%8C_%EA%B0%90%EA%B8%B0_%EC%97%90_%EB%B6%80%EC%A0%95%ED%95%9C_%EB%B3%91%EC%9D%98_%EC%95%88%EB%82%B4%EA%B0%80_%EB%B6%99%EA%B3%A0_%EC%83%81%EA%B8%B0_PR245_JR1121-oss.md)
- [부보호자에게도 '가이드 다시 만들기' 버튼이 보이고, 누르면 '처방전을 찾을 수 없어요'가 나옴](troubleshooting/code-review/2026-12-22_%EB%B6%80%EB%B3%B4%ED%98%B8%EC%9E%90%EC%97%90%EA%B2%8C%EB%8F%84_%EA%B0%80%EC%9D%B4%EB%93%9C_%EB%8B%A4%EC%8B%9C_%EB%A7%8C%EB%93%A4%EA%B8%B0_%EB%B2%84%ED%8A%BC%EC%9D%B4_%EB%B3%B4%EC%9D%B4%EA%B3%A0_%EB%88%84%EB%A5%B4%EB%A9%B4_%EC%B2%98%EB%B0%A9%EC%A0%84%EC%9D%84_%EC%B0%BE%EC%9D%84_%EC%88%98_%EC%97%86_PR222_egod8514-hash.md)
- ['세파에 알레르기'·'세파계 항생제'로 적으면 세파클러 처방에 알레르기 안내가 없고, '우유랑 계란'은 우유가 확인 못함 안내에서 빠짐](troubleshooting/code-review/2026-12-22_%EC%84%B8%ED%8C%8C%EC%97%90_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%84%B8%ED%8C%8C%EA%B3%84_%ED%95%AD%EC%83%9D%EC%A0%9C_%EB%A1%9C_%EC%A0%81%EC%9C%BC%EB%A9%B4_%EC%84%B8%ED%8C%8C%ED%81%B4%EB%9F%AC_%EC%B2%98%EB%B0%A9%EC%97%90_%EC%95%8C%EB%A0%88%EB%A5%B4%EA%B8%B0_%EC%95%88%EB%82%B4%EA%B0%80_%EC%97%86_PR245_JR1121-oss.md)
- [수족구·발치·치아 외상 증상 낱말과 중이염 조건이 '아침'·'전부'·'피로'·'흰색'·'방귀'에도 걸림](troubleshooting/code-review/2026-12-22_%EC%88%98%EC%A1%B1%EA%B5%AC_%EB%B0%9C%EC%B9%98_%EC%B9%98%EC%95%84_%EC%99%B8%EC%83%81_%EC%A6%9D%EC%83%81_%EB%82%B1%EB%A7%90%EA%B3%BC_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EC%95%84%EC%B9%A8_%EC%A0%84%EB%B6%80_%ED%94%BC%EB%A1%9C_%ED%9D%B0%EC%83%89_%EB%B0%A9%EA%B7%80_PR231_thgPwls98.md)
- [식약처가 200으로 모양이 다른 응답(`{"body": "SERVICE ERROR"}`)을 주면 처방 확정·상세·돌보미 화면이 500](troubleshooting/code-review/2026-12-22_%EC%8B%9D%EC%95%BD%EC%B2%98%EA%B0%80_200%EC%9C%BC%EB%A1%9C_%EB%AA%A8%EC%96%91%EC%9D%B4_%EB%8B%A4%EB%A5%B8_%EC%9D%91%EB%8B%B5_body_SERVICE_ERROR_%EC%9D%84_PR219_JR1121-oss.md)
- [앞부분에 다른 데이터가 붙은 정상 PDF를 형식 오류로 막음](troubleshooting/code-review/2026-12-22_%EC%95%9E%EB%B6%80%EB%B6%84%EC%97%90_%EB%8B%A4%EB%A5%B8_%EB%8D%B0%EC%9D%B4%ED%84%B0%EA%B0%80_%EB%B6%99%EC%9D%80_%EC%A0%95%EC%83%81_PDF%EB%A5%BC_%ED%98%95%EC%8B%9D_%EC%98%A4%EB%A5%98%EB%A1%9C_%EB%A7%89%EC%9D%8C_PR226_thgPwls98.md)
- [약 카드를 여러 개 고치면 약학정보원 '참고만' 문구가 카드마다 되풀이되고, 이름 칸 아래 안내가 4줄까지 늘어남](troubleshooting/code-review/2026-12-22_%EC%95%BD_%EC%B9%B4%EB%93%9C%EB%A5%BC_%EC%97%AC%EB%9F%AC_%EA%B0%9C_%EA%B3%A0%EC%B9%98%EB%A9%B4_%EC%95%BD%ED%95%99%EC%A0%95%EB%B3%B4%EC%9B%90_%EC%B0%B8%EA%B3%A0%EB%A7%8C_%EB%AC%B8%EA%B5%AC%EA%B0%80_%EC%B9%B4%EB%93%9C%EB%A7%88%EB%8B%A4_%EB%90%98%ED%92%80%EC%9D%B4%EB%90%98%EA%B3%A0_%EC%9D%B4%EB%A6%84_PR224_JR1121-oss.md)
- ['중이염 진단받고 기운 없어요'에서 중이염 안내와 위험 신호가 빠지고, '계란 먹으면 입술과 눈이 부어요'가 알레르기 두 개로 나뉨](troubleshooting/code-review/2026-12-22_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%A7%84%EB%8B%A8%EB%B0%9B%EA%B3%A0_%EA%B8%B0%EC%9A%B4_%EC%97%86%EC%96%B4%EC%9A%94_%EC%97%90%EC%84%9C_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%95%88%EB%82%B4%EC%99%80_%EC%9C%84%ED%97%98_%EC%8B%A0%ED%98%B8%EA%B0%80_%EB%B9%A0%EC%A7%80%EA%B3%A0_%EA%B3%84%EB%9E%80_%EB%A8%B9_PR245_JR1121-oss.md)
- [증상만 고른 처방이 기본 가이드가 되면 생활 안내에 '증상의 원문만 보여 드려요'가 나오는데 원문이 없음](troubleshooting/code-review/2026-12-22_%EC%A6%9D%EC%83%81%EB%A7%8C_%EA%B3%A0%EB%A5%B8_%EC%B2%98%EB%B0%A9%EC%9D%B4_%EA%B8%B0%EB%B3%B8_%EA%B0%80%EC%9D%B4%EB%93%9C%EA%B0%80_%EB%90%98%EB%A9%B4_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EC%97%90_%EC%A6%9D%EC%83%81%EC%9D%98_%EC%9B%90%EB%AC%B8%EB%A7%8C_%EB%B3%B4%EC%97%AC_%EB%93%9C%EB%A0%A4_PR227_egod8514-hash.md)
- [증상만 부정한 병명 글('감기인데 열은 없어요')에서 병명까지 빠져 질환군이 안 나옴](troubleshooting/code-review/2026-12-22_%EC%A6%9D%EC%83%81%EB%A7%8C_%EB%B6%80%EC%A0%95%ED%95%9C_%EB%B3%91%EB%AA%85_%EA%B8%80_%EA%B0%90%EA%B8%B0%EC%9D%B8%EB%8D%B0_%EC%97%B4%EC%9D%80_%EC%97%86%EC%96%B4%EC%9A%94_%EC%97%90%EC%84%9C_%EB%B3%91%EB%AA%85%EA%B9%8C%EC%A7%80_%EB%B9%A0%EC%A0%B8_%EC%A7%88%ED%99%98%EA%B5%B0%EC%9D%B4_%EC%95%88_PR233_thgPwls98.md)
- [집에서 먹이는 약이 동의 절차가 끝나지 않은 아이에게도 저장되고, 건강정보 동의를 철회해도 지워지지 않음](troubleshooting/code-review/2026-12-22_%EC%A7%91%EC%97%90%EC%84%9C_%EB%A8%B9%EC%9D%B4%EB%8A%94_%EC%95%BD%EC%9D%B4_%EB%8F%99%EC%9D%98_%EC%A0%88%EC%B0%A8%EA%B0%80_%EB%81%9D%EB%82%98%EC%A7%80_%EC%95%8A%EC%9D%80_%EC%95%84%EC%9D%B4%EC%97%90%EA%B2%8C%EB%8F%84_%EC%A0%80%EC%9E%A5%EB%90%98%EA%B3%A0_%EA%B1%B4%EA%B0%95%EC%A0%95%EB%B3%B4_%EB%8F%99_PR228_JR1121-oss.md)
- ['챙길 것' 묶음에서 '하루 5회' 해열제 문장에 정해진 횟수로 먹는 약 이름도 붙음](troubleshooting/code-review/2026-12-22_%EC%B1%99%EA%B8%B8_%EA%B2%83_%EB%AC%B6%EC%9D%8C%EC%97%90%EC%84%9C_%ED%95%98%EB%A3%A8_5%ED%9A%8C_%ED%95%B4%EC%97%B4%EC%A0%9C_%EB%AC%B8%EC%9E%A5%EC%97%90_%EC%A0%95%ED%95%B4%EC%A7%84_%ED%9A%9F%EC%88%98%EB%A1%9C_%EB%A8%B9%EB%8A%94_%EC%95%BD_%EC%9D%B4%EB%A6%84%EB%8F%84_%EB%B6%99_PR222_egod8514-hash.md)
- [함께 먹는 약 확인에서 확인하지 못한 약이 있어도 찾은 조합이 없으면 카드가 숨겨지고, 금기 조건이 아이에게 해당한다는 뜻으로 읽힘](troubleshooting/code-review/2026-12-22_%ED%95%A8%EA%BB%98_%EB%A8%B9%EB%8A%94_%EC%95%BD_%ED%99%95%EC%9D%B8%EC%97%90%EC%84%9C_%ED%99%95%EC%9D%B8%ED%95%98%EC%A7%80_%EB%AA%BB%ED%95%9C_%EC%95%BD%EC%9D%B4_%EC%9E%88%EC%96%B4%EB%8F%84_%EC%B0%BE%EC%9D%80_%EC%A1%B0%ED%95%A9%EC%9D%B4_%EC%97%86%EC%9C%BC%EB%A9%B4_%EC%B9%B4%EB%93%9C%EA%B0%80_PR228_JR1121-oss.md)
- [EC2를 재부팅하면 화면이 열리지 않음](troubleshooting/code-review/2026-12-23_EC2%EB%A5%BC_%EC%9E%AC%EB%B6%80%ED%8C%85%ED%95%98%EB%A9%B4_%ED%99%94%EB%A9%B4%EC%9D%B4_%EC%97%B4%EB%A6%AC%EC%A7%80_%EC%95%8A%EC%9D%8C_PR248_JR1121-oss.md)
- [S3 목록을 읽다가 연결이 끊기면 처방 사진 자동 정리가 멈춤](troubleshooting/code-review/2026-12-23_S3_%EB%AA%A9%EB%A1%9D%EC%9D%84_%EC%9D%BD%EB%8B%A4%EA%B0%80_%EC%97%B0%EA%B2%B0%EC%9D%B4_%EB%81%8A%EA%B8%B0%EB%A9%B4_%EC%B2%98%EB%B0%A9_%EC%82%AC%EC%A7%84_%EC%9E%90%EB%8F%99_%EC%A0%95%EB%A6%AC%EA%B0%80_%EB%A9%88%EC%B6%A4_PR249_JR1121-oss.md)
- [Safari에서 기록 지우기나 공유 멈추기가 성공해도 '서버에 연결하지 못했어요'가 나옴](troubleshooting/code-review/2026-12-23_Safari%EC%97%90%EC%84%9C_%EA%B8%B0%EB%A1%9D_%EC%A7%80%EC%9A%B0%EA%B8%B0%EB%82%98_%EA%B3%B5%EC%9C%A0_%EB%A9%88%EC%B6%94%EA%B8%B0%EA%B0%80_%EC%84%B1%EA%B3%B5%ED%95%B4%EB%8F%84_%EC%84%9C%EB%B2%84%EC%97%90_%EC%97%B0%EA%B2%B0%ED%95%98%EC%A7%80_%EB%AA%BB%ED%96%88%EC%96%B4_PR257_egod8514-hash.md)
- ['귀가 후끈거려요'·'귀가 후벼 파듯 아파요'에서 중이염 조건이 꺼짐](troubleshooting/code-review/2026-12-23_%EA%B7%80%EA%B0%80_%ED%9B%84%EB%81%88%EA%B1%B0%EB%A0%A4%EC%9A%94_%EA%B7%80%EA%B0%80_%ED%9B%84%EB%B2%BC_%ED%8C%8C%EB%93%AF_%EC%95%84%ED%8C%8C%EC%9A%94_%EC%97%90%EC%84%9C_%EC%A4%91%EC%9D%B4%EC%97%BC_%EC%A1%B0%EA%B1%B4%EC%9D%B4_%EA%BA%BC%EC%A7%90_PR240_thgPwls98.md)
- [기호만 확인한 처방에서 질병관리청 안내가 보이는데 '이번 가이드에는 안내가 들어가지 않았어요'라고 말함](troubleshooting/code-review/2026-12-23_%EA%B8%B0%ED%98%B8%EB%A7%8C_%ED%99%95%EC%9D%B8%ED%95%9C_%EC%B2%98%EB%B0%A9%EC%97%90%EC%84%9C_%EC%A7%88%EB%B3%91%EA%B4%80%EB%A6%AC%EC%B2%AD_%EC%95%88%EB%82%B4%EA%B0%80_%EB%B3%B4%EC%9D%B4%EB%8A%94%EB%8D%B0_%EC%9D%B4%EB%B2%88_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90%EB%8A%94_%EC%95%88%EB%82%B4%EA%B0%80_%EB%93%A4_PR243_egod8514-hash.md)
- [동의 화면의 저장 위치가 실제 서버와 다르거나 적혀 있지 않음](troubleshooting/code-review/2026-12-23_%EB%8F%99%EC%9D%98_%ED%99%94%EB%A9%B4%EC%9D%98_%EC%A0%80%EC%9E%A5_%EC%9C%84%EC%B9%98%EA%B0%80_%EC%8B%A4%EC%A0%9C_%EC%84%9C%EB%B2%84%EC%99%80_%EB%8B%A4%EB%A5%B4%EA%B1%B0%EB%82%98_%EC%A0%81%ED%98%80_%EC%9E%88%EC%A7%80_%EC%95%8A%EC%9D%8C_PR249_JR1121-oss.md)
- [배포 체크리스트대로 하면 설정값이 바뀌거나 빠질 수 있음](troubleshooting/code-review/2026-12-23_%EB%B0%B0%ED%8F%AC_%EC%B2%B4%ED%81%AC%EB%A6%AC%EC%8A%A4%ED%8A%B8%EB%8C%80%EB%A1%9C_%ED%95%98%EB%A9%B4_%EC%84%A4%EC%A0%95%EA%B0%92%EC%9D%B4_%EB%B0%94%EB%80%8C%EA%B1%B0%EB%82%98_%EB%B9%A0%EC%A7%88_%EC%88%98_%EC%9E%88%EC%9D%8C_PR248_JR1121-oss.md)
- [보호자와 돌보미가 같은 약을 동시에 '먹임'으로 저장하면 500이 나거나 보호자 기록이 돌보미 이름으로 바뀜](troubleshooting/code-review/2026-12-23_%EB%B3%B4%ED%98%B8%EC%9E%90%EC%99%80_%EB%8F%8C%EB%B3%B4%EB%AF%B8%EA%B0%80_%EA%B0%99%EC%9D%80_%EC%95%BD%EC%9D%84_%EB%8F%99%EC%8B%9C%EC%97%90_%EB%A8%B9%EC%9E%84_%EC%9C%BC%EB%A1%9C_%EC%A0%80%EC%9E%A5%ED%95%98%EB%A9%B4_500%EC%9D%B4_%EB%82%98%EA%B1%B0%EB%82%98_%EB%B3%B4%ED%98%B8_PR257_egod8514-hash.md)
- [새로 넣은 챗봇 테스트 하나 때문에 뒤에 도는 DB 테스트 303건이 실패함](troubleshooting/code-review/2026-12-23_%EC%83%88%EB%A1%9C_%EB%84%A3%EC%9D%80_%EC%B1%97%EB%B4%87_%ED%85%8C%EC%8A%A4%ED%8A%B8_%ED%95%98%EB%82%98_%EB%95%8C%EB%AC%B8%EC%97%90_%EB%92%A4%EC%97%90_%EB%8F%84%EB%8A%94_DB_%ED%85%8C%EC%8A%A4%ED%8A%B8_303%EA%B1%B4%EC%9D%B4_%EC%8B%A4%ED%8C%A8%ED%95%A8_PR241_JR1121-oss.md)
- [생활 안내에서 나눈 진료·관찰 문장이 챗봇에 전달되지 않고, 병명이 2개면 뒤 문서의 진료 문장이 잘림](troubleshooting/code-review/2026-12-23_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4%EC%97%90%EC%84%9C_%EB%82%98%EB%88%88_%EC%A7%84%EB%A3%8C_%EA%B4%80%EC%B0%B0_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%B1%97%EB%B4%87%EC%97%90_%EC%A0%84%EB%8B%AC%EB%90%98%EC%A7%80_%EC%95%8A%EA%B3%A0_%EB%B3%91%EB%AA%85%EC%9D%B4_2%EA%B0%9C%EB%A9%B4_%EB%92%A4_PR243_egod8514-hash.md)
- [오래된 브라우저에서 복약 체크 조회와 저장이 모두 '서버에 연결하지 못했어요'로 끝날 수 있음](troubleshooting/code-review/2026-12-23_%EC%98%A4%EB%9E%98%EB%90%9C_%EB%B8%8C%EB%9D%BC%EC%9A%B0%EC%A0%80%EC%97%90%EC%84%9C_%EB%B3%B5%EC%95%BD_%EC%B2%B4%ED%81%AC_%EC%A1%B0%ED%9A%8C%EC%99%80_%EC%A0%80%EC%9E%A5%EC%9D%B4_%EB%AA%A8%EB%91%90_%EC%84%9C%EB%B2%84%EC%97%90_%EC%97%B0%EA%B2%B0%ED%95%98%EC%A7%80_%EB%AA%BB%ED%96%88%EC%96%B4%EC%9A%94_PR257_egod8514-hash.md)
- [직접 적은 증상 중 조사·다른 말이 붙은 것('열도 나요'·'입에 물집'·'열 많이 나요'·'피 조금 나요')을 관리 포인트가 놓침](troubleshooting/code-review/2026-12-23_%EC%A7%81%EC%A0%91_%EC%A0%81%EC%9D%80_%EC%A6%9D%EC%83%81_%EC%A4%91_%EC%A1%B0%EC%82%AC_%EB%8B%A4%EB%A5%B8_%EB%A7%90%EC%9D%B4_%EB%B6%99%EC%9D%80_%EA%B2%83_%EC%97%B4%EB%8F%84_%EB%82%98%EC%9A%94_%EC%9E%85%EC%97%90_%EB%AC%BC%EC%A7%91_%EC%97%B4_%EB%A7%8E%EC%9D%B4_PR240_thgPwls98.md)
- [집 약을 비교하지 못했는데 DUR을 확인했다고 넘김](troubleshooting/code-review/2026-12-23_%EC%A7%91_%EC%95%BD%EC%9D%84_%EB%B9%84%EA%B5%90%ED%95%98%EC%A7%80_%EB%AA%BB%ED%96%88%EB%8A%94%EB%8D%B0_DUR%EC%9D%84_%ED%99%95%EC%9D%B8%ED%96%88%EB%8B%A4%EA%B3%A0_%EB%84%98%EA%B9%80_PR241_JR1121-oss.md)
- [집 약의 제형을 이름 낱말 하나로 정해 엉뚱한 주의점이 나오거나 빠짐](troubleshooting/code-review/2026-12-23_%EC%A7%91_%EC%95%BD%EC%9D%98_%EC%A0%9C%ED%98%95%EC%9D%84_%EC%9D%B4%EB%A6%84_%EB%82%B1%EB%A7%90_%ED%95%98%EB%82%98%EB%A1%9C_%EC%A0%95%ED%95%B4_%EC%97%89%EB%9A%B1%ED%95%9C_%EC%A3%BC%EC%9D%98%EC%A0%90%EC%9D%B4_%EB%82%98%EC%98%A4%EA%B1%B0%EB%82%98_%EB%B9%A0%EC%A7%90_PR241_JR1121-oss.md)
- [피부·두피에 쓰는 현탁액에 '계량컵으로 재서 먹이세요'가 나옴](troubleshooting/code-review/2026-12-23_%ED%94%BC%EB%B6%80_%EB%91%90%ED%94%BC%EC%97%90_%EC%93%B0%EB%8A%94_%ED%98%84%ED%83%81%EC%95%A1%EC%97%90_%EA%B3%84%EB%9F%89%EC%BB%B5%EC%9C%BC%EB%A1%9C_%EC%9E%AC%EC%84%9C_%EB%A8%B9%EC%9D%B4%EC%84%B8%EC%9A%94_%EA%B0%80_%EB%82%98%EC%98%B4_PR249_JR1121-oss.md)
- [필요할 때만 먹는 처방의 가이드에 '집에서 함께 쓰는 약'이 나오지 않음](troubleshooting/code-review/2026-12-23_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C%EB%A7%8C_%EB%A8%B9%EB%8A%94_%EC%B2%98%EB%B0%A9%EC%9D%98_%EA%B0%80%EC%9D%B4%EB%93%9C%EC%97%90_%EC%A7%91%EC%97%90%EC%84%9C_%ED%95%A8%EA%BB%98_%EC%93%B0%EB%8A%94_%EC%95%BD_%EC%9D%B4_%EB%82%98%EC%98%A4%EC%A7%80_%EC%95%8A%EC%9D%8C_PR241_JR1121-oss.md)
- [화상·열린 상처의 진료 문장이 '진료가 필요할 때'에 나오지 않음](troubleshooting/code-review/2026-12-23_%ED%99%94%EC%83%81_%EC%97%B4%EB%A6%B0_%EC%83%81%EC%B2%98%EC%9D%98_%EC%A7%84%EB%A3%8C_%EB%AC%B8%EC%9E%A5%EC%9D%B4_%EC%A7%84%EB%A3%8C%EA%B0%80_%ED%95%84%EC%9A%94%ED%95%A0_%EB%95%8C_%EC%97%90_%EB%82%98%EC%98%A4%EC%A7%80_%EC%95%8A%EC%9D%8C_PR243_egod8514-hash.md)
- [로컬·테스트 서버가 운영 S3 버킷을 함께 쓰면 운영 사진이 지워질 수 있음](troubleshooting/code-review/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EB%A1%9C%EC%BB%AC_%ED%85%8C%EC%8A%A4%ED%8A%B8_%EC%84%9C%EB%B2%84%EA%B0%80_%EC%9A%B4%EC%98%81_S3_%EB%B2%84%ED%82%B7%EC%9D%84_%ED%95%A8%EA%BB%98_%EC%93%B0%EB%A9%B4_%EC%9A%B4%EC%98%81_%EC%82%AC%EC%A7%84%EC%9D%B4_%EC%A7%80%EC%9B%8C%EC%A7%88_%EC%88%98_%EC%9E%88%EC%9D%8C_PR247_JR1121-oss.md)
- [설정 오류로 서버가 안 켜질 때 오류 로그에 비밀값이 찍힘](troubleshooting/code-review/%EB%82%A0%EC%A7%9C%EB%AF%B8%ED%99%95%EC%9D%B8_%EC%84%A4%EC%A0%95_%EC%98%A4%EB%A5%98%EB%A1%9C_%EC%84%9C%EB%B2%84%EA%B0%80_%EC%95%88_%EC%BC%9C%EC%A7%88_%EB%95%8C_%EC%98%A4%EB%A5%98_%EB%A1%9C%EA%B7%B8%EC%97%90_%EB%B9%84%EB%B0%80%EA%B0%92%EC%9D%B4_%EC%B0%8D%ED%9E%98_PR247_JR1121-oss.md)
- [세균 폐렴(J13·J15)에 바이러스폐렴 설명이 생활 안내 첫 문장으로 나옴](troubleshooting/code-review/2026-12-23_%EC%84%B8%EA%B7%A0_%ED%8F%90%EB%A0%B4_J13_J15_%EC%97%90_%EB%B0%94%EC%9D%B4%EB%9F%AC%EC%8A%A4%ED%8F%90%EB%A0%B4_%EC%84%A4%EB%AA%85%EC%9D%B4_%EC%83%9D%ED%99%9C_%EC%95%88%EB%82%B4_%EC%B2%AB_%EB%AC%B8%EC%9E%A5%EC%9C%BC%EB%A1%9C_%EB%82%98%EC%98%B4_PR242_JR1121-oss%C2%B7thgPwls98.md)
**생활 안내에서 나눈 진료·관찰 문장이 챗봇에 전달되지 않고, 병명이 2개면 뒤 문서의 진료 문장이 잘림**
- 원인:
  - 챗봇(`chat_context`)이 가이드의 `life`만 읽었다. 진료·관찰 문장을 `lifeSafety`·`lifeObserve`로 옮기면서 크루프 '호흡곤란이 있다면 즉시 병원 …', 발열 '소변량이 현저히 줄거나 …'가 챗봇 입력에서 빠졌다.
  - 여러 문서를 합칠 때 상한(`MAX_TOTAL` 18개)이 진료·관찰 문장까지 세어, 앞 문서가 자리를 채우면 뒤 문서의 진료 문장이 잘렸다(B01+R50, 만 3세).
  - 기본 가이드이면 원문이 화면에 나가는지 보지 않고 `hasGuide`를 `false`로 두었다. 기본 가이드에 원문을 넣는 #242와 합치면 원문이 보이는데 '아직 넣지 못했어요'가 나온다.
  - 근거가 불확실한 돌봄을 거르는 규칙(`view.UNCERTAIN_CARE`)의 '근거 없'이 아토피피부염 '정확한 근거 없이 제한하면 영양 결핍, 성장 장애가 발생할 수 있습니다'(함부로 하지 말라는 주의)까지 숨겼다.
- 해결:
  - 챗봇의 `home_care`에 `life`·`lifeObserve`의 행동·`lifeSafety`를 합쳐 넘긴다. 같은 문장은 한 번만 넣고, 두 칸이 없는 예전 가이드는 `life`만 쓴다.
  - 18개 상한은 일반 생활 안내만 센다. 진료·관찰 문장은 문서마다 확보한 것(최대 3개)을 문서 순서와 상관없이 모두 넣는다.
  - `life_symptoms`를 먼저 보고, 기본 가이드는 그 문서의 문장이 실제로 화면에 나갈 때만 `hasGuide`를 `true`로 한다.
  - '근거 없이 …하면'은 거르지 않는다. 크루프 찬 공기 문장은 권하는 말과 주의가 한 문장이라 주의만 떼어 실을 수 없어(공공누리 제4유형 변경금지) 보이지 않는 것으로 정했다. 챗봇 참고 문단에는 문장 전체가 남아 있다.
- 결과: 연결표의 병명 2개 조합 5,624건(대표 기호 38개, 만 1·3·8·13세) 중 진료·관찰 문장이 잘린 조합 703 → 0건. 일반 생활 안내는 지금처럼 18개까지다. 새 테스트 `test_life_safety_review.py` 18개 중 11개가 수정 전 실패 → 모두 통과.
- thgPwls98 → egod8514-hash · #243

**'냉동보관은 피한다', '냉동보관하면 안 됨'이 "냉동실에 보관해요"로 반대로 나감**
- 원인: 냉동 보관을 찾는 규칙(`permit_storage.FROZEN`)이 '보관' 바로 뒤에 '하지·금지·피'가 올 때만 금지로 보았다. '은 피한다', '은 하지 않는다', '하면 안 됨', '해서는 안 된다', '불가'는 냉동 지시로 읽었다.
- 해결: 보관 뒤에 이어지는 금지 표현(`_NOT_FROZEN`)을 모아 냉동 지시에서 뺐다.
- 결과: 새로 넣은 금지 문장 7개가 모두 실패 → 통과. 저장된 5,172품목과 실험용 5,405품목의 보관 문장은 바뀌지 않았다.
- JR1121-oss → egod8514-hash · #260

**화상·열린 상처의 진료 문장이 '진료가 필요할 때'에 나오지 않음**
- 원인: 진료 문장을 찾는 말(`kdca_home_care.SEE_DOCTOR_WORDS`)에 '병원을 방문'만 있고 '병의원'·'병·의원을 방문', '의료진의 도움', '병원 방문이 꼭 필요', '치과를 방문해야'가 없었다. 화상(T23) '2도 이상 … 병의원을 방문해야 합니다'는 일반 생활 안내로 분류돼 8칸에서 밀렸고, 열린 상처(S91·S81) '감염이 의심되거나, 상처가 깊다면 … 의료진의 도움을 받는 것이 …'는 후보에서도 빠졌고, 같은 문서의 '출혈이 멈추지 않을 경우 병원 방문이 꼭 필요합니다'는 요약 칸이라 LLM이 골라야 나왔다. 사마귀(B07)는 화면에 나왔지만 생활 안내 칸이었다.
- 해결: 네 말을 규칙에 더했다. 병마다 예외를 두지 않았다. '의료진의 지시'(병원 치료)와 '정기적인 치과 방문'(검진)은 그대로다.
- 결과: 연결표의 문서 59개(만 1·3·5·8·15세)를 수정 전과 견줘 진료 칸으로 옮겨진 문장은 화상 1·열린 상처 2·사마귀 1·치아외상 1개뿐이고(열린 상처의 일반 요약 문장 1개는 후보에서 밀림), 진료·관찰 칸에서 빠진 문장은 0개다.
- JR1121-oss → egod8514-hash · #243

**기호만 확인한 처방에서 질병관리청 안내가 보이는데 '이번 가이드에는 안내가 들어가지 않았어요'라고 말함**
- 원인: 병명 없이 기호만 확인한 질환 안내(`disease`)에도 `lifeContext`를 주기 시작했는데, 증상별 자료 범위(`life_symptoms`)는 병명·기호가 모두 없을 때만 계산해 이 범위에서는 늘 빈 배열이다. 그래서 `hasGuide`가 항상 `false`였다(R50 + 열, K590 + 변비).
- 해결: `disease` 범위에서는 `lifeContext.symptoms`를 빈 배열로 보낸다. 자료를 증상이 아니라 확인한 기호로 골라서 증상별 범위를 말할 것이 없다. 기호·고른 증상·특이사항 표시와 증상만 고른 처방(`symptom`)의 증상별 안내는 그대로다.
- thgPwls98 → egod8514-hash · #243
**오래된 브라우저에서 복약 체크 조회와 저장이 모두 '서버에 연결하지 못했어요'로 끝날 수 있음**
- 원인: 요청 10초 제한에 쓴 `AbortSignal.timeout`이 iOS 15 같은 오래된 브라우저에는 없다.
- 해결: `prescriptionFlow.js`처럼 `AbortController`와 `setTimeout`으로 끊고, 끝나면 타이머를 지운다(`medicationAlarms.request`). 성공 응답의 본문을 받다가 끊긴 경우도 응답을 못 받은 것으로 처리한다.
- kangkiwi → egod8514-hash · #257

**보호자와 돌보미가 같은 약을 동시에 '먹임'으로 저장하면 500이 나거나 보호자 기록이 돌보미 이름으로 바뀜**
- 원인: 돌보미 저장(`temporary_shares.update_shared_dose`)이 약 행을 잠그기 전에 약과 처방을 먼저 읽었다. MySQL은 한 트랜잭션에서 처음 읽은 때의 기록을 계속 보여 주므로, 잠금을 기다린 뒤에도 보호자가 방금 저장한 기록이 보이지 않았다. 교착을 없애려고 기록 행의 잠금을 뺀 것(#257)이 이 문제를 드러냈다.
- 해결: 링크를 확인한 바로 다음, 다른 읽기보다 먼저 약 행을 잠근다. 보호자 저장도 약 행부터 잠가서 같은 약은 온 순서대로 저장된다. 연결 두 개가 겹치는 MySQL 테스트를 넣었다(`test_shared_dose_race.py`).
- 결과: 실제 MySQL 8에서 보호자가 먼저 저장하고 돌보미가 겹쳐 저장할 때 500이 5/5 → 0/5, 보호자 이름이 바뀐 경우가 5/5 → 0/5. 처방 여러 개의 첫 저장 교착은 0/20 그대로다. 보호자가 '먹임'을 저장하는 중에 돌보미가 취소하면 보호자 기록이 지워지던 dev의 문제도 5/5 → 0/5.
- thgPwls98 → egod8514-hash · #257

**Safari에서 기록 지우기나 공유 멈추기가 성공해도 '서버에 연결하지 못했어요'가 나옴**
- 원인: 본문이 없는 204 응답을 `json()`으로 읽을 때의 오류가 Safari에서는 `DOMException`이라, `instanceof SyntaxError`로 가려내지 못하고 연결 실패로 처리했다(`medicationAlarms.request`).
- 해결: 204는 본문을 읽지 않고, 오류는 `error.name`으로 비교한다. 복약 체크 조회·저장은 본문이 꼭 있으므로 오류 이름과 상관없이 응답을 못 받은 것으로 본다. Safari는 본문을 받다가 끊겨도 `SyntaxError`를 낼 수 있기 때문이다.
- 결과: Playwright WebKit에서 필요시 약 기록·건강기록·집에서 쓰는 약 지우기와 투약의뢰서 공유 멈추기의 잘못된 실패 안내 4/4 → 0/4.
- JR1121-oss → egod8514-hash · #257

**가이드 요청 두 개가 겹치면 정상 가이드 대신 기본 가이드가 저장되거나 돌아옴**
- 원인: LLM을 기다리기 전에 읽은 가이드로 저장 여부를 정했다(`PrescriptionService.create_guide`). 처음 만들 때 기본 가이드가 먼저 저장되면 늦게 온 정상 가이드를 버렸고, 기본 가이드를 다시 만들 때 다른 요청이 정상 가이드를 저장했어도 늦게 실패한 요청은 예전 기본 가이드를 돌려줬다. 늦게 온 정상 가이드가 먼저 저장된 정상 가이드를 덮기도 했다.
- 해결: LLM 답이 온 뒤 가이드 행을 잠그고 다시 읽어(`_replace_fallback`), 저장된 것이 기본 가이드이고 새 것이 정상일 때만 바꾼다. 처음 만들 때 UNIQUE 제약에 걸린 경우(`IntegrityError`)도 같은 길을 탄다. 다시 만들다 예상 못 한 오류가 나도 저장된 가이드가 있으면 502 대신 그 가이드를 200으로 돌려준다(오류 로그는 남는다).
- 결과: 겹친 요청 테스트 4개가 수정 전 모두 실패 → 모두 통과. 정상·기본·오류 답 세 요청의 순서를 바꾼 12가지에서 모두 정상 가이드 1개가 남는다(로컬 SQLite, MySQL 잠금은 확인하지 못함). 테스트 `test_fallback_guide_regenerate_api.py`
- thgPwls98, JR1121-oss → egod8514-hash · #211

**보관 원문의 '흔들지 않으면'(흔들라는 조건)이 '흔들지 마세요'가 됨**
- 원인: 흔들기 금지 판단(`permit_storage.NO_SHAKE`)이 '흔들지 않'까지만 보아, '사용 전 잘 흔들어 주십시오. 흔들지 않으면 …'·'흔들지 않고 사용하면 …'처럼 흔들라는 뜻의 조건도 금지로 읽었다. '진탕하지 말 것'은 보관 낱말 목록(`STORAGE_WORD`)에 '진탕'이 없어 다른 보관 말이 없으면 아예 읽히지 않았다.
- 해결(`permit_storage`): '않' 뒤에 끝맺는 꼴('않는다·않도록·말 것·마십시오', '흔들어서는 안')이 올 때만 금지로 본다. '않으면·않고·않을 경우·않는 경우'는 조건이라 넘긴다. '진탕'을 보관 낱말과 설명 문장 거르기에 넣었다.
- 결과: 합성 문장 14꼴(조건 6, 금지 8) 모두 맞게 읽고, '진탕하지 말 것'만 있는 원문도 '흔들지 마세요.'가 된다. 허가 원문 보관 칸의 흔들기 문장은 3절뿐이고 모두 금지 표현이라 실제 약 카드는 바뀌지 않았다. 테스트 `test_guide_review_198.py`
- JR1121-oss, thgPwls98 → egod8514-hash · #198

**같은 개봉 후 조건이 두 번 적히면 문장 순서에 따라 '실온에서 빛을 피해 보관'이 빠짐**
- 원인: 같은 시점·기간 조건을 한 번만 말하려고 뒤 조건을 버리면서(`permit_storage.parse`, `_same_event`) 뒤 문장에만 있던 실온·차광 정보도 함께 버렸다.
- 해결: 같은 조건으로 판단한 경우에만 뒤 문장의 실온·차광·보관 여부를 앞 조건에 더한다. 냉장 여부·시점·기간은 같은 조건의 열쇠 그대로라 개봉 후와 조제 후, 서로 다른 기간, 실온과 냉장 조건은 합치지 않는다.
- 결과: 두 문장 순서를 바꿔도 '처음 뚜껑을 연 뒤에는 실온에서 빛을 피해 보관하고, 1개월이 지나면 쓰지 마세요.' 한 번. 허가 원문 5,405품목 보관 문장은 바뀐 것 0개. 테스트 `test_guide_review_198.py`
- thgPwls98 → egod8514-hash · #198

**'중증 간장애가 있는 18세 미만 환자에게 투여해서는 안 된다'를 18세 미만 전체의 금기로 읽음**
- 원인: 문장 꼴 나이 금기(`taboo_notice._age_sentence_limit`)가 문장 어디서든 'N세 미만 + 소아 낱말 + 금지 동사'를 찾아, 앞에 붙은 질환 조건을 버리고 '18세 미만에게는 먹이지 않는 약이에요'로 바꿨다. '투여하지 않는다'로 끝나는 꼴은 원래 이 경로를 타지 않아 조건이 남았다.
- 해결: 질환·장애 낱말 목록으로 거르지 않고(목록에 없는 병은 놓친다) 문장 꼴로 본다. 마지막 문장이 나이로 시작할 때만 나이 금기로 보고, 앞 문장·'따라서'·'이 약은'·이유 절('…므로,')은 받는다. 조건이 앞에 붙은 문장은 조건과 나이를 함께 목록에 남기고(`_PLAIN_FORBID`에 소아 낱말 추가), 아이가 그 나이를 지났으면 해당 없음으로 본다.
- 결과: '중증 간장애가 있는 18세 미만' → '18세 미만이고 심한 간 기능 이상이 있는 경우에는 이 약을 먹이지 마세요'. 대상이 나이로 끝나면 나이를 앞에 두고 조건을 잇는다(`_age_then_condition`, 나이로 끝나는 대상에만). 실제 나이 금기 문장 5꼴과 나이 경계값(12세 미만·이하)은 그대로다. 허가 원문 금기 27,692항목 중 바뀐 것은 문장 순서만 바뀐 1항목('…편도절제술을 받은 18세 이하인 경우' → '18세 이하이고 …받은 경우'). 테스트 `test_guide_review_198.py`
- thgPwls98 → egod8514-hash · #198

**'임부 및 소아(주사제에 한함)'가 정제 카드에, '임산부 및 신생아'가 6세 카드에 나옴**
- 원인: 성인·소아 집단을 함께 적은 항목(`taboo_notice._ped_in_group_list`, #198)이 분류 맨 앞에서 바로 돌아가, 소아만 적은 항목이 거치는 제형 한정(`form_restriction`)과 신생아 거르기(`_newborn_only`)를 건너뛰었다.
- 해결: 그 자리에서 같은 두 거르기를 거친다. 일반 소아 금기('임산부와 소아')는 그대로 목록에 남는다.
- 결과: 다른 제형 한정 → 해당 없음, 신생아만 남는 항목 → 12개월부터 해당 없음(단독 '신생아' 항목과 같은 기준). 허가 원문에 이 꼴의 항목이 없어 실제 약 카드는 바뀌지 않았다. 테스트 `test_guide_review_198.py`
- thgPwls98 → egod8514-hash · #198

**약사 확인 이유가 80자에서 잘려 '…약사에게…'로 끝나고, 주의 칸에 있던 안내도 함께 사라짐 (부광덱사메타손정·메치론정)**
- 원인: 코드 이유와 LLM 이유를 이은 문장이 80자를 넘으면 바로 다음 단계인 LLM 답 검증(`generator._shorten`)이 뒤를 잘랐다. 80자를 맞추는 `finalize`는 이미 잘린 문장을 받았다. 간격 확인 이유와는 LLM 이유 42자부터, 원문 요약 안내와는 55자부터 잘려, 프롬프트 한도(50자)를 지킨 답도 잘렸다. 또 성장·철분 간격 이유는 전에는 주의 칸으로 옮겼는데(`_demote_to_caution`), 이유 칸에 잇기 시작하면서 옮기지 않았다. 새 테스트는 `finalize`만 따로 불러서 이 경우를 잡지 못했다.
- 해결(`llm_answer_fixes`):
  - 이은 이유가 80자를 넘으면 잇지 않고 LLM 이유만 온전히 둔다. 간격 확인 이유는 뒤 단계(`require_check_for_as_needed_without_limits`)가 다시 붙인다. 그 밖의 코드 이유는 그대로 두고 LLM 이유를 주의 칸에 남긴다(`_keep_grounded_reason`).
  - 성장·철분 간격 주제는 먼저 주의 칸으로 옮긴다. 이유만 남기면 필요할 때 먹는 약에서는 간격 이유가 다시 붙은 뒤 `finalize`가 LLM 이유를 통째로 빼서 두 칸 모두에서 사라졌다.
  - 마지막에 80자로 묶으면서 빠진 LLM 이유도 참고자료에 있고 주의 칸에 없는 내용이면 주의 칸에 남긴다. 주의 칸 4개가 찼으면 마지막 칸에 이어 다른 주의를 밀어내지 않는다(`keep_dropped_reasons`).
  - '1회 용량 확인'이 원문 요약 안내(47자) 뒤에서 82자가 되어 잘리던 것도 짧은 안내와 이어 고쳤다.
- 결과: 부광덱사메타손정(필요할 때) '확인 필요: 간격·최대 횟수 / …유전 질환이 있는지 약사에게…' → '… 약사에게 확인해 주세요.' 메치론정(매일·필요할 때 모두) 성장 안내가 주의 칸에 문장 전체로 남는다. LLM 이유 길이 14가지(41-80자) × 필요할 때/매일 28경우에서 잘린 이유 0. 저장 답 재생 336장 중 바뀐 카드는 1장(리단정: '…약사에게 확인…' → 문장 끝까지)이고, 병용 이유 언급은 48/48 그대로다. `generate_guide` 전체를 돌리는 테스트를 넣었다(`test_guide_review_197.py`).
- 이어서(#198, H3 독립 평가에서 찾음): 미검수 약 허가 나이 금기 경로(`_fix_taboo` → `service.apply_reference_age_taboos`)는 위 80자 처리를 거치지 않아, '허가사항상 18세 이하 금기예요; <LLM 이유 65자>'가 LLM 답 검증에서 '…확인해…'로 잘렸다. LLM 답 검증 바로 전에 이은 이유를 통째로 넣을 수 있는 만큼만 남기고(코드 이유 먼저), 코드 이유 하나만 남으면 원래 문장('허가사항상 18세 이하에게는 먹이지 않는 약이에요. 복용하기 전에 약사에게 꼭 확인해 주세요.')을 쓴다. 빠진 LLM 이유는 참고자료에 근거가 있으면 주의 칸에 온전히 남긴다(`_fit_reason_before_validation`). 저장 답 5세트(638장) 말줄임 1 → 0, 80자 초과 0.
- thgPwls98 → egod8514-hash · #197 / 이어서 egod8514-hash · #198

**병용 약 이름만 금기 목록에 나와 병처럼 읽힘 (디푸루칸캡슐 '에르고타민, 디히드로에르고타민')**
- 원인: 원문 '3) 다음의 약을 투여받고 있는 환자: … (3) 에르고타민, 디히드로에르고타민'을 번호로 나누면서 '(3)'이 머리말과 떨어졌다. 약 이름만 남은 항목을 원문 명사구로 보고 '이 약을 먹이지 마세요' 목록에 그대로 넣었다.
- 해결: 번호 단계가 안으로 들어간 하위 항목에 머리말을 다시 붙인다(`taboo_notice._keep_drug_list_head`). 원래 있던 `_combination`이 병용 조건으로 읽는다. '병용'·'함께'를 스스로 말하는 하위 항목에는 붙이지 않고, 번호가 바깥 단계로 돌아오면 멈춘다. 약 이름이나 품목코드로 예외를 두지 않았다.
- 결과: 30개월 카드 '에르고타민, 디히드로에르고타민' → '에르고타민, 디히드로에르고타민을 투여받고 있는 경우'. 테르페나딘의 '1일 400 mg 이상' 조건과 다음 항목(갈락토오스 불내성)은 그대로다. 허가 원문 4,799품목에서 바뀐 것은 디푸루칸캡슐·건조시럽 2품목뿐이다. 챗봇 금기 문단에도 머리말이 함께 나오고, 에르고타민과 함께 처방되면 병용 안내가 이 원문을 찾는다.
- JR1121-oss, thgPwls98 → egod8514-hash · #197

**같은 나이 금기가 두 번 나옴 ('12세 미만은 먹으면 안 돼요')**
- 원인: 금지 표현 목록(`service._AGE_FORBID`)에 '먹이면 안'·'쓰면 안'만 있고 '먹으면 안'·'복용하면 안'·'사용하면 안'·'투여하면 안'이 없었다. LLM이 이렇게 쓴 금기를 못 알아봐 코드 문장과 이유를 한 번 더 붙였다.
- 해결: '~(으)면 안 되', '~해서는 안 되', '~할 수 없' 꼴을 함께 본다. '먹으면 안전한지'·'쓰면 안 좋은'을 금지로 읽지 않게 '안' 뒤의 '되'까지 본다. 나이·이하/미만·수술·병용 조건과 '미확립'을 가르는 기준은 바꾸지 않았다.
- 결과: 벨라제정 6세 카드의 12세 미만 금기 문장 2 → 1개, 이유도 한 번만 나온다. '12세 이하'·'2세 미만'·'수술 뒤'·'안전한지 확인되지 않음' 문장에는 전처럼 코드 금기가 붙는다.
- thgPwls98 → egod8514-hash · #197

**'미숙아 및 신생아' 금기가 15세에게도 나옴 (페니라민정)**
- 원인: 신생아·미숙아만 가리키는 항목을 12개월 이상에서 빼는 검사가 `_fallback_condition`에만 있었다. 짧은 항목은 그 앞의 `_condition`이 먼저 문장으로 바꿔 검사까지 가지 않았다. dev에도 있던 문제다.
- 해결: `classify`에서 병용·조건 판단보다 먼저 검사한다(`_newborn_only`). 다른 소아 집단·환자·병이 나란히 적혀 있거나 괄호 안에만 신생아가 있으면 빼지 않는다. 나이를 모르면 빼지 않고, 12개월 기준은 그대로다.
- 결과: 12개월 이상에서 3품목의 '미숙아 및 신생아'만 빠진다(가이드와 챗봇 모두). 11개월 이하와 나이를 모르는 경우는 그대로다.
- thgPwls98 → egod8514-hash · #197

**참고자료에 없는 병이 섞인 LLM 약사 확인 이유가 통과함 ('… 결핍증, 뇌전증이 있는지')**
- 원인: 주석과 이 문서에는 내용어가 '모두' 참고자료에 있어야 한다고 적었지만, 쓰던 함수(`sentence_guard.grounded`)는 3분의 2만 맞으면 통과시켰다.
- 해결: 이 이유에만 조건을 더했다(`llm_answer_fixes._reason_in_reference`, 공용 `grounded`는 그대로). 문법 낱말을 뺀 내용어는 모두 참고자료에 있어야 하고, 병 이름은 앞 두 글자가 아니라 낱말 전체를 본다('고혈압'과 '고혈당'). 허가 문서의 줄임 표기('심기능 장애')는 '심장 기능 장애'와 같게 본다. 참고자료에 없는 병이 든 이유는 주의 칸으로도 옮기지 않는다.
- 결과: 저장 LLM 이유 894가지를 세 기준으로 비교했다. 3분의 2만 보면 36개, 모든 내용어를 앞 두 글자로 보면 13개('않은'·'여부'·'함께' 때문에 맞는 이유 23개가 빠짐), 고른 기준은 35개가 남는다. 빠진 1개는 참고자료에 없는 '위궤양'·'심장질환'이 든 이유다.
- thgPwls98 → egod8514-hash · #197

**나이 금기 문장을 '필요 시'·'주요 성분'의 '요'에서 나눠 같은 금기를 두 번 붙임**
- 원인: LLM 문장에 허가 나이 금기가 이미 있는지 볼 때 문장을 '요' 뒤 공백마다 나눴다(`service._AGE_SENTENCE_SPLIT`). '12세 이하 소아는 필요 시에도 먹이지 마세요'가 '…필요'와 '시에도 먹이지 마세요'로 갈려 나이와 금지 말이 다른 조각에 들어가, 코드 금기 문장과 이유를 한 번 더 붙였다.
- 해결: 마침표·물음표·느낌표 뒤, 또는 마침표 없이 끝난 해요체 종결어미('해요'·'세요'·'돼요'·'있어요' 등) 뒤에서만 나눈다. 같은 나이·금지 강도·다른 조건을 가르는 기준은 바꾸지 않았다.
- 결과: 저장 LLM 답 615개(7,734칸)에서 마침표 없는 '요 + 공백'은 2번이고 둘 다 명사('주요'·'동요')였다. 위 문장은 금기가 한 번만 나오고, '수술 뒤'·'확립되지 않음' 문장에는 전처럼 코드 금기가 붙는다.
- thgPwls98 → egod8514-hash · #197

**성장·철분 안내가 주의 칸에 이미 있어도 약사 확인 이유에 다시 붙음**
- 원인: `_demote_to_caution`은 같은 주제가 주의 칸에 이미 있으면 `False`를 돌려줬다. 호출부(`_fix_pharmacist_check`, 호출부는 이곳 하나)는 `False`를 '옮기지 못함'으로 보고 `_keep_grounded_reason`으로 넘겨, 같은 성장 안내가 약사 확인 이유(매일 먹는 약)나 주의 칸 끝(필요할 때 먹는 약)에 한 번 더 들어갔다.
- 해결: 이유가 성장·철분·칼슘 주제이고 참고자료 근거가 있으면, 주의 칸에 없을 때는 옮기고 이미 있을 때는 그대로 두며 둘 다 `True`를 돌려준다. 참고자료에 없는 병이 든 이유와 주제가 아닌 이유는 전처럼 `False`라 기존 처리로 간다.
- 결과: 메치론정(매일·필요할 때)에서 주의 칸에 성장 안내가 있으면 LLM 성장 이유가 이유 칸·주의 칸 어디에도 다시 붙지 않는다. 다른 호출(`test_guide_safety_review_1211`)은 반환값을 쓰지 않는다.
- thgPwls98 → egod8514-hash · #197

**겹치는 금기 항목을 뺄 때 남은 항목이 목록 뒤로 밀림**
- 원인: 짧은 표기가 같은 금기 항목을 한 번만 쓰려고 목록을 뒤집어 `dict`로 거른 뒤 다시 뒤집었다(`llm_answer_fixes._fix_taboo`). 남는 항목은 첫 항목이지만 자리는 마지막 항목 자리였다.
- 해결: 앞에서부터 본 표기를 `set`에 모아 처음 나온 항목만 원래 자리에 남긴다. 같은 것으로 보는 기준(`taboo_notice.short_condition`)은 그대로다.
- 결과: 허가 원문 4,799품목 중 35품목에서 순서만 달라지고 항목 구성은 같다(예: 뮤코세린캅셀 '이 약 … 과민반응'이 목록 맨 뒤 → 맨 앞).
- thgPwls98 → egod8514-hash · #197

**(확인만) 나이와 다른 금기가 한 항목에 섞인 허가 원문 ('2세 미만 유아 또는 녹내장')**
- 확인: `taboo_notice._plain_item_condition`은 항목에 'N세 미만(이하)'이 있고 아이가 그 나이를 넘으면 항목 전체를 '해당 없음'으로 본다. 다른 금기가 함께 적혀 있으면 그 금기도 빠질 수 있다.
- 결과: 허가 원문 4,799품목의 금기 26,341항목을 9개 나이(2개월~15세) × 2제형으로 돌려, 이 분기로 빠지는 항목 0개. 나이와 다른 금기가 섞인 실제 항목은 2개('… 진균감염환자 7)2세 이하의 영아', 'POLG … 환자 또는 … 2세 미만의 소아')지만 둘 다 이 분기 전에 '문장으로 바꾸지 못함'(unparsed)으로 남는다. 코드는 바꾸지 않았다.
- thgPwls98 → egod8514-hash · #197

**대괄호 품목명에서 보험코드를 잘못 읽으면 다른 약 이름으로 바뀌고 확인도 묻지 않음 (명문아모클란듀오시럽 → 네오시럽)**
- 원인: 화면 이름은 '['에서 자르게 했는데, 약 이름 사전(`permit_drug_names.csv`)은 '('에서만 잘라 '명문아모클란듀오시럽[…(7:1)]'이 사전에 그 이름으로 없었다. 그래서 "사전에 있는 이름이면 바꾸지 않는다"는 보호를 못 받아, 보험코드를 네오시럽(14:1)으로 읽으면 이름을 네오시럽으로 고치고 '처방 정보로 같은 약인지 확인했어요'라고 했다.
- 해결: 사전을 만들 때도 '('·'['(전각 포함)에서 자른다(`build_permit_drug_name_dictionary`). 사전을 다시 만들었다.
- 결과: 사전 113줄이 바뀌었다. 명문아모클란듀오시럽 + 네오시럽 코드 → 이름 그대로. `--all-sets` 숫자는 그대로다.
- thgPwls98 → kangkiwi · #192

**매일 쓰고 숨찰 때 더 쓰는 흡입기를 필요시로 읽음**
- 원인: '숨찰 때'(#192부터 '숨이 찰 때'도)와 '1일 최대 N회'가 함께 있으면 필요시로 봐서, '1일 2회 흡입, 숨이 찰 때 추가 1회, 1일 최대 8회'의 하루 횟수가 빈칸이 되고 복약 시간표와 S-04 확인 표시가 사라졌다.
- 해결: 용법에 '추가'가 있으면 필요시로 정하지 않는다. 그러면 '1일 최대'가 있는데 필요시가 아닌 용법이라 S-04가 하루 횟수·용법을 묻는다.
- 결과: 위 용법 → 하루 2회, 하루 횟수·용법 확인 표시. '숨이 찰 때 1회 2번 흡입, 1일 최대 4회'는 그대로 필요시. `--all-sets` 숫자는 그대로다.
- thgPwls98 → kangkiwi · #192

**'[급여]'처럼 괄호로 시작하는 약 이름의 제형·단위가 빈칸이 됨**
- 원인: 제형을 짐작할 때(`infer_dosage_form`) 괄호 앞 글자만 봐서, '[급여]타이레놀시럽'은 '['에서 자르면 남는 글자가 없었다. '(급여)타이레놀시럽'은 전부터 빈칸이었다.
- 해결: 잘라 낸 뒤 남는 글자가 없으면 원래 이름으로 본다(`display_drug_name`).
- 결과: 두 이름 모두 SYRUP. 저장된 세트에는 이런 이름이 없어 숫자는 그대로다.
- thgPwls98 → kangkiwi · #192

**병용 금기 약사 확인 이유가 다른 이유와 묶이면 빠짐**
- 원인: `combination_notice.REASON`이 약사 확인 이유 규칙(`pharmacist_reasons._RULES`)에 없어 LLM 이유로 분류됐다. 80자에 맞출 때 LLM 이유를 먼저 빼서, DUR 연령 금기 + 필요할 때 먹는 약과 겹치면 병용 금기 이유가 사라졌다.
- 해결: 허가 원문 투여 금기가 근거인 이유는 코드가 찾은 금기('관련 금기·주의 정보')로 분류하고 근거를 '함께 처방된 약 금기', 자리가 모자라면 '병용 금기'로 쓴다. 검수 문서 문장만 근거인 이유('함께 처방된 약을 같이 먹여도 되는지 약사에게 확인해 주세요')는 '확인 필요'로 묶고 '금기'라는 말을 쓰지 않는다. 이유가 하나뿐이면 원래 문장 그대로다.
- 이어서(#197): 코드 이유가 하나이고 LLM 질문이 44자를 넘으면 여전히 코드 이유가 사라졌다. 코드 이유 하나는 긴 문장이나 원래 짧은 문구로만 LLM 질문과 이어 봤고, 둘 다 80자를 넘으면 `finalize`가 LLM 질문을 더 많이 남기는 예전 이음(`; `)을 골랐는데 그 이음이 코드 이유를 잘라 냈다. 병용 금기뿐 아니라 DUR 병용·나이 금기, 필요할 때 먹는 약 간격, 원문 요약, 이름·보험코드 불일치 이유도 같았다.
  - 해결: 코드 이유 하나 + LLM 질문도 '관련 금기·주의 정보: 병용 금기 / 질문'처럼 머리말 묶음(짧은 근거)으로 이어 본다. 예전 이음이 코드 이유를 잘라 냈으면 쓰지 않는다. 그래도 80자를 넘으면 LLM 질문을 빼고 코드 이유를 남긴다(`pharmacist_reasons.render`·`finalize`).
  - 결과: 코드 이유 10종 × LLM 질문 길이 64가지 × 순서 2가지 1,280경우에서 코드 이유가 사라진 경우 223 → 0, 80자 초과 0. 실험용 여러 약 처방 33개를 DUR 끔·켬으로 만든 66회 중 병용 안내가 붙은 카드 48장에서 이유에 병용 언급이 없는 카드 17 → 0, 바뀐 것은 약사 확인 이유뿐. 이 수정만 적용한 한 약 처방 재생(168개 × 2회, 336장)은 바뀐 카드 0.
- thgPwls98 → egod8514-hash · #166, #197

**병용 금기에서 다른 약에 걸린 조건을 이 약에 붙임 (플루코나졸 + 에르고타민이 '1일 400 mg 이상'인 조건부 금기로 나옴)**
- 원인: 인용할 문장에 '병용' 같은 말이 없으면 앞 문장을 붙이는데(`combination_notice._quote`), 공통 머리말('다음의 약을 투여받고 있는 환자:')이 아니라 같은 목록의 앞 줄('- 이 약을 1일 당 400 mg 이상 … 테르페나딘과의 병용')을 붙였다. 조건 없는 금기가 '적힌 조건에 해당하는지 확인'으로 나갔다.
- 해결: 붙이는 앞 문장은 ':'로 끝나는 머리말(머리말에 든 조건은 아래 줄 모두에 걸리므로 함께)과 조건이 없는 보통 문장뿐이다(`_is_lead`). 목록의 다른 줄('- …')과 숫자·용량 조건이 든 문장은 붙이지 않는다. 그 줄 자체에 적힌 조건은 그대로 인용한다.
- 결과: 미리 받은 허가 원문 '투여 금기' 전체 × 항목에 나오는 성분 이름 8,224건 — 바뀐 것은 플루코나졸 계열 원문의 에르고타민 143건(조건부 → 머리말 + 조건 없음)뿐이고, 테르페나딘 400 mg 조건 등 다른 조건은 그대로. 병용 228쌍 결과 변화 0
- 이어서(#166 추가 리뷰 다시 확인): 목록 안의 작은 머리말('- 1일 400 mg 이상 투여 시:')은 '-'로 시작해 붙이지 않아 아래 줄의 조건이 빠질 수 있었다. 목록 전체 머리말 뒤의 가장 가까운 작은 머리말도 함께 붙인다(`combination_notice._lead`). 다른 번호 항목의 머리말은 붙이지 않는다. 허가 원문 8,853건 — 결과 변화 0(지금 데이터에는 작은 머리말이 없고, 머리말이 둘인 항목은 이트라코나졸 계열 50건으로 예전처럼 첫 머리말 '…병용투여는 금기이다'를 붙임)
- 이어서(#166 CI): 원플루캡슐 + 크래밍정 테스트가 CI에서만 실패했다(기대 {1: True, 2: True}, 실제 {}). 루트 `app/tests/conftest.py`의 `no_prefetched_mfds_sources`가 모든 테스트에서 미리 받은 허가 원문을 빈 것으로 바꾸는데, 로컬 확인을 `--noconftest`로 해 원문 파일을 읽었다. 운영 코드 문제는 아니다. 실제 원문이 필요한 두 테스트만 저장소의 원문 파일을 직접 넣고(`permit_texts` fixture), '알림 없음' 테스트에는 원문이 실제로 읽혔는지 확인을 더했다.
- JR1121-oss → egod8514-hash · #166

**효소·수용체 이름을 성분으로 봐 상관없는 약을 병용 금기로 알림 (란소프라졸 + 소화효소 '프로테아제')**
- 원인: 성분 이름 뒤에 다른 한글 낱말이 오는지만 봐서('도파민효능제'), 띄어 쓴 'HIV 프로테아제 억제제'의 '프로테아제'를 소화효소 성분 프로테아제로 봤다.
- 해결: 이름 바로 뒤(띄어쓰기, 'H2', '수용체'를 사이에 둬도)에 '억제제·저해제·차단제·효능제·작용제·길항제·유도제' 같은 계열 말이 오면 그 이름은 약물 계열의 대상으로 보고 성분으로 세지 않는다(`combination_notice._CLASS_AFTER`). 같은 문장의 실제 성분('아타자나비어', '케토코나졸 등 … 저해제'의 케토코나졸)은 그대로 찾는다.
- 결과: 위 8,224건 중 빠진 것은 'HIV 프로테아제 억제제'의 프로테아제 40건뿐. 병용 228쌍 결과 변화 0
- JR1121-oss → egod8514-hash · #166

**병용 안내 괄호에 실제로 걸린 성분이 아니라 이름이 가장 짧은 성분이 나옴 ('베아제정(리파제)', '크래밍정(카페인)')**
- 원인: 상대 약 이름에 성분을 붙일 때(`combination_notice._label`) 원문에서 찾은 성분이 아니라 그 약 성분 중 가장 짧은 이름을 썼다.
- 해결: `find`·`find_reviewed`가 인용에 실제로 나온 성분(`matched_names`)을 함께 돌려주고, 상대 약 괄호와 조사를 그 성분으로 만든다. 복합제에서 둘 이상 걸리면 '·'로 모두 적는다. 자기 약 쪽 이름은 예전과 같다.
- 결과: 플루코나졸 + 크래밍정 — '크래밍정(카페인)' → '크래밍정(에르고타민)'. 병용 228쌍 결과 변화 0
- JR1121-oss → egod8514-hash · #166

**아이에게 없는 병을 '신장 질환이 있으므로'라고 단정한 LLM 문장이 그대로 나감**
- 원인: 단정 문장을 찾는 규칙(`sentence_guard._HAS_DISEASE`)이 띄어쓰기 앞 낱말을 잡지 못해 '신장 질환'을 '질환'으로만 봤다. 메모 '간 질환'에도 '질환'이 있어 등록된 병으로 넘어갔다.
- 해결: 앞 낱말 두 개까지 함께 잡고, 조사로 끝나는 낱말('아이는')은 병 이름에서 뺀다. 앞 낱말 하나 이상과 함께 메모에 낱말 첫머리부터 있으면 등록된 병이다(띄어쓰기는 무시, '장 질환'과 '신장 질환'은 다름). '기능'·'이상'처럼 장기를 말해 주지 않는 낱말만으로는 같다고 보지 않는다. '천식'·'신부전'처럼 그 말만으로 정해지는 병은 '중증' 같은 꾸밈말이 붙어도 그대로 둔다(`_disease_known`).
- 결과: 예문 20개 — 바뀐 것은 메모에 없는 병 4개('간 질환' 메모의 '신장 질환', '신장 질환' 메모의 '장 질환', '신장 기능 장애' 메모의 '간 기능 장애' 등)가 '있으면'으로 바뀐 것뿐. 저장 LLM 답 1,936건 재생 결과는 그대로(저장 답에 병 단정 문장이 없음)
- 이어서(#166 추가 리뷰 다시 확인): 메모 글자에 병 이름만 있으면 '신장 질환 없음', '천식 의심', '가족이 천식', '과거 천식 병력', '천식이 아님'도 지금 있는 병으로 봤다(c3bdba4에도 있던 문제). 메모를 쉼표·마침표·줄바꿈 토막으로 나눠 없음·아님, 의심·검사 중, 지난 병, 가족 병 토막은 근거로 쓰지 않는다(`sentence_guard._current_memo`, 가족 말은 `allergy_class_label.MEMO_FAMILY`를 함께 씀). 저장 실험 메모 41개 중 빠지는 토막 0
- JR1121-oss → egod8514-hash · #166

**절을 잘라 문장을 끝낼 때 불규칙 용언이 틀림 ('붓어요', '듣어요', '낫아요')**
- 원인: 끝맺기(`sentence_guard._polite`, `rx_tips._polite`)가 받침에 '아요/어요'를 그대로 붙였다. 받침 ㄷ·ㅅ·ㅂ은 같은 받침이라도 규칙(받아요·씻어요·씹어요)과 불규칙(들어요·부어요·누워요)이 섞여 있고, 'ㄹ'이 덧나는 '르'(발라요·눌러요)도 틀렸다.
- 해결: 두 곳이 같은 끝맺기(`polite_ending.polite`)를 쓰게 하고 불규칙 용언을 표로 정했다. 표로 정할 수 없는 줄기('걷'·'묻')는 어느 쪽이든 맞는 '-도록 해요'로 끝내 문장을 통째로 빼지 않는다.
- 결과: 저장 LLM 답·검수 문서·허가 원문의 끝맺기 줄기 541개 — 바뀐 끝 모두 틀린 꼴을 고친 것('붓어요' → '부어요', '가렵어요' → '가려워요', '바러요' → '발라요'), 저장 LLM 답 1,936건 재생 결과 변화 0
- thgPwls98 → egod8514-hash · #166

**먹는 약 9개가 코에 쓰는 약으로 나옴 (나잘렌정, 유나잘탄정, 마그비액티브정 등)**
- 원인: 쓰는 곳 판단(`drug_reference.site_of`)이 '나잘'·'비액'을 이름 어디서나 찾아, 다른 낱말 안에 든 글자('나잘렌', '마그비액티브')도 코약으로 봤다.
- 해결: '나잘'은 제형 말과 붙었을 때('나잘스프레이'·'나잘액'·'나잘연고'), '비액'은 뒤에 한글이 이어지지 않을 때만 코약으로 본다.
- 결과: 허가 품목 35,194개 이름·성상 — 바뀐 것은 먹는 약 9개('코' → 모름)뿐, 코약 이름은 모두 그대로
- thgPwls98 → egod8514-hash · #166

**약사 확인 이유를 묶을 때 '검수 전 정보'·'확인됨'·'안내 문장'이 보호자 화면에 나옴**
- 원인: 이유가 둘 이상이면 상태별로 묶는데(`pharmacist_reasons`), 식약처 원문 요약 약의 근거를 '검수 전 정보'로 적어 화면에 내부 검수 상태가 보였다. 머리말 '확인됨'은 약사가 확인해서 괜찮다는 뜻으로 읽힐 수 있었고, 내부 칸 이름이 섞인 이유는 '안내 문장'으로만 나와 무엇을 확인할지 알기 어려웠다. 이유가 하나뿐이면 원래 문장이라 문제가 없었다.
- 해결: 근거를 '식약처 원문 요약'·'복약 설명 재확인'으로, 머리말을 '관련 금기·주의 정보'로 바꿨다. 내부 상태 값은 그대로 두고, 화면에 나가는 머리말·근거에 검수 상태 말이 없는지 테스트로 본다(`SCREEN_BANNED`).
- 결과: 저장 LLM 답 1,936건 재생 — 약사 확인 이유에 '검수 전'·'확인됨'이 나온 가이드 43 → 0
- JR1121-oss, thgPwls98 → egod8514-hash · #166

**LLM이 '체중에 비해 1회 용량이 많아 보여요'라고 쓴 약사 확인이 꺼지고 주의 칸에도 남지 않음**
- 원인: 근거 없는 LLM 약사 확인 이유를 빼는 규칙(`llm_answer_fixes._grounded_llm_reason`)이 아이 질환·함께 먹는 약·참고자료 주제만 근거로 봐서 용량 걱정도 같이 뺐다. 코드에는 체중별 용량 확인이 없다.
- 해결: 1회 용량이 많다·적다, 체중과 용량을 함께 말한 이유(`DOSE_CONCERN`)는 LLM 판단을 옮기지 않고 중립 문장('아이 체중·나이에 맞는 1회 용량인지 약사에게 확인해 주세요')으로 약사 확인을 켠다. 다른 이유가 있으면 함께 둔다. '용량이 맞는지 확인' 같은 일반 질문은 예전처럼 뺀다.
- thgPwls98 → egod8514-hash · #166

**어려운 용어를 바꾼 뒤 조사가 깨짐 ('신장 기능 이상 나', '쇼크으로')**
- 원인: 용어 뒤 조사를 이/가·은/는·을/를·과/와 네 쌍만 맞췄다. '으로/로'(ㄹ 받침 포함), '이나/나', '이에요/예요', '이라도/라도' 등은 그대로 두거나 띄어 썼다.
- 해결: 조사 표를 서술격 조사까지 넓히고, '으로' 무리는 받침이 없거나 ㄹ이면 '로'를 쓴다(`final_guards._josa_for`). 조사로 시작하면 띄우지 않는다.
- 결과: 저장 LLM 답 1,936건 재생 — 깨진 조사 1 → 0, 그 밖의 문장 변화 0
- 이어서(#166 리뷰 다시 확인): 받침과 상관없이 모양이 같은 조사(에도·에서·까지·처럼·보다 등)는 바꾼 말 뒤에서 띄웠다('쇼크 에도'). 이런 조사로 시작하면 붙인다(`final_guards._GLUE`). 허가 원문 2,339문장에서 바뀐 문장 2개('쇼크까지', '함께 사용에서').
- 이어서(#166 추가 리뷰): '…이다' 꼴('인'·'일'·'임')도 바꾼 말 뒤에서 띄웠다('신장 기능 이상 인 경우'). 이 꼴로 시작하면 붙인다(`final_guards._GLUE`). 허가 원문 2,339문장 — 바뀐 것 1개('약물부작용 인' → '약물부작용인')
- 이어서(#166 리뷰, bbf18a9 이후): 허가 원문의 '쇽크' 표기를 '쇽'만 바꿔 '쇼크 크'가 됐다(미리 받은 원문 9곳, '쇽크(순환부전)'). 용어 규칙을 '쇽크?'로 바꿔 한 낱말로 바꾼다(`final_guards.PLAIN_TERMS`). 허가 원문 2,339문장 — 바뀐 것은 이 문장 1개, '쇼크 크' 0
- JR1121-oss, thgPwls98 → egod8514-hash · #166

**'이런 증상이 보이면 멈추고…' 주의 칸이 앞 칸보다 앞으로 옮겨짐**
- 원인: 주의 칸 순서를 정할 때(`final_guards.caution_order`) 앞 문장에 기대는 말은 한 칸 안에서만 봤고, 칸끼리는 중요도로만 정렬했다. '이런 증상'은 앞 칸 증상을 가리키는데 혼자 앞으로 갔다.
- 해결: 앞 칸을 가리키는 칸('이런·이러한·이 증상·그러면·위와 같은·특히…')은 앞 칸과 한 덩어리로 옮기고, 덩어리 순서는 가장 중요한 칸 기준으로 정한다.
- JR1121-oss → egod8514-hash · #166

**처방전에 B084만 있고 병명 칸이 비면 수족구 안내가 붙지 않음**
- 원인: 질환군은 보호자가 입력한 병명(`diagnosis_user_input`) 글자로만 정해서, 병명이 비면 처방 질병분류기호가 있어도 '기타'가 됐다.
- 해결: 보호자 병명에 맞는 질환군이 없으면 처방 기호의 쉬운 병명(`kcd_easy_names.json`, 검수한 표)으로 같은 비교를 한다(`service.disease_groups_for`). 보호자 병명이 맞으면 그것이 먼저이고, 표에 없는 기호는 짐작하지 않는다.
- egod8514-hash → JR1121-oss · #159

**정해진 횟수로 먹는 해열제 처방에도 '하루 4회(5회)를 넘기지 마세요'가 나옴**
- 원인: 해열제 상한 팁(덱시부프로펜 `dexibu.max`, 이부프로펜 `ibu.interval`, 아세트아미노펜 `apap.interval`)은 필요할 때 먹이는 해열제 안내인데 처방 용법과 상관없이 붙었다. 간격 팁은 처방 용법에 간격이 있을 때만 빠졌고(`INTERVAL_TIP_CLASS`), 처방 숫자 보정(`rx_tips`)은 처방 횟수가 상한 안이면 그대로 둔다. 하루 3번 처방에 붙으면 상한까지 먹여도 된다고 읽힐 수 있다.
- 해결: 세 팁에 `only_as_needed`를 두어, 같은 계열 약 중 필요할 때 먹는 처방이 있을 때만 붙인다. 정해진 처방은 복용법 칸의 처방 숫자를 따른다. '같은 계열'·'성분 중복' 팁은 그대로 나간다.
- egod8514-hash → JR1121-oss · #159

**코드표에 없는 질병분류기호에 위 분류의 공식 병명이 정확한 병명처럼 나옴**
- 원인: 코드표에 없는 기호는 위 기호의 공식 병명을 준다(S8000 → S800 '무릎의 타박상'). `known=false`만으로는 그 이름이 위 분류의 것인지 화면이 알 수 없어서, 보호자가 정확한 병명으로 읽을 수 있었다.
- 해결: 처방 응답 `diagnosis_codes`에 공식 병명을 가져온 기호(`official_name_code`)를 더했다. `code`와 다르면 화면이 위 분류의 이름이라고 밝힌다. 명세서 6번에 적었다.
- 이어서(#207): 확인 화면 질문이 `official_name_code`를 보지 않아 'S8000 무릎의 타박상'으로 나왔고, 공식 병명의 출처도 없었다. `suggestDiseaseName`이 `official_name_code`가 `code`와 다르면 'S800(위 분류) 무릎의 타박상'으로 쓰고, 공식 병명을 쓴 질문 아래에 '공식 병명 출처: 건강보험심사평가원 상병마스터'를 둔다.
- JR1121-oss → thgPwls98 · #160, thgPwls98 → JR1121-oss · #207

**단위를 뺀 복합제 흡입제 이름('심비코트터부헬러160/4.5')을 찾지 못함**
- 원인: 숫자 사이 '/'를 자르지 않게 바꾸자, 단위 없이 적은 함량이 상표와 이름 열쇠에 그대로 붙어 남았다('심비코트터부헬러16045'). 허가 품목명은 단위가 있어 함량이 떨어져 나가므로('심비코트터부헬러') 서로 맞지 않았다. '포스터100/6에이치에프에이흡입제'는 허가 품목명('포스터100/6에이치에프에이')과 함량 뒤 글자도 달랐다. 첫 '/'부터 버리던 예전 코드는 이 이름들을 찾았지만, 다른 함량 품목도 함께 묶었다. 약효 조회는 단위 없는 함량('글루코반스정500/2.5')을 '500/2.5mg'과 글자 그대로 비교해서 같은 함량 품목까지 뺐다.
- 해결: 함량 숫자까지만 보는 열쇠(`combo_key`: '심비코트터부헬러160/4.5', '포스터100/6')를 약효 조회와 제품·성분 찾기 양쪽에 두고, 이름으로 못 찾았을 때 쓴다. 함량 숫자를 모두 넣어서 다른 함량 품목과는 열쇠가 다르다. 제품·성분 찾기는 남은 품목이 하나일 때만 같은 제품으로 본다. 약효 조회는 단위 없는 함량을 숫자로 비교한다.
- 결과: 단위를 뺀 '/' 함량 이름 3,784개(수출용 제외)로 찾을 때, 제품·성분 찾기에서 자기 품목을 같은 제품으로 찾은 수 0 → 3,784, 그중 다른 함량 품목이 섞인 수 0(예전 코드는 2,458), 약효를 찾은 수 0 → 139(단위까지 적은 이름과 같은 수). 단위까지 적은 이름의 결과는 그대로다.
- egod8514-hash → JR1121-oss · #142

**투약의뢰서 공유 링크의 토큰이 URL 경로에 있어 접속 기록에 남음**
- 원인: 교사용 링크가 `/share/medication-request/{토큰}`, API가 `GET /shared/medication-requests/{토큰}`·`POST …/{토큰}/result`라서 nginx·서버 접속 기록에 원문 토큰이 남았다. 기록을 볼 수 있으면 남의 의뢰서를 열고 결과를 보낼 수 있다.
- 해결: 부보호자 초대 링크(#109)와 같은 방식으로 바꿨다. 링크는 `/share/medication-request#토큰`이고 화면이 `location.hash`로 읽는다('#' 뒤는 서버로 가지 않음). API는 `POST /shared/medication-requests/view`·`POST /shared/medication-requests/result`이고 토큰은 요청 본문으로만 받는다. 토큰 해시 저장·만료(투약일 다음 날 끝)·새 링크 만들기·한 번만 제출은 그대로다.
- kangkiwi → egod8514-hash · #114

**"경련이 멈추지 않아요"가 확실한 응급에서 빠짐**
- 원인: 부정어 필터가 "않아요"를 부정으로 보고, 매치 뒤 4글자 안의 '없'도 모두 부정으로 걸렀다. 그래서 "축 처져 기운 없어요"도 응급에서 빠졌다. 또 감기 가래의 "그르렁"은 바로 119 고정 문구로 막혔다.
- 이 밖의 지적: 부정어로 걸러진 표현 중 애매 목록에 없는 말("기침하면 피를 토해요", "열나면 눈이 돌아가요")은 '보통'으로 떨어졌다. 조건문 패턴 `ㄹ\s*때`는 파이썬 정규식이 음절을 자모로 나누지 않아 "울 때"에 맞지 않았다.
- 해결: 부정 범위를 어미·조사로 좁혔다. "그르렁"은 애매 단계로 내렸다. 리뷰에서 고열 질문도 지적돼, 39도 이상과 "고열"을 애매 단계로 분류하고 119 안내가 중복되지 않게 했다.
- thgPwls98·JR1121-oss → kangkiwi · #57

**LLM이 응급을 '판단'해도 되는가**
- 논의: JR1121-oss이 법적 문제를 제기했다.
- 합의: LLM은 진단이 아니라 문장 맥락(부정문·가정문)을 분류하고, 애매하면 119 안내를 붙이는 안전장치로 쓴다. 프롬프트에 "괜찮다 / 집에서 지켜봐도 된다" 같은 안심·배제 판정을 금지하고, 화면 문구는 "위험 신호 안내"로, AI 면책 고지는 상시 표시하는 것을 팀 원칙으로 제안했다.
- JR1121-oss 제기, thgPwls98 정리 · #57

**고른 제품과 OCR 보험코드가 서로 다른 제품을 가리킴**
- 원인: 성분은 보호자가 고른 `item_seq`로 정하는데, 문서는 OCR 보험코드로 찾았다. 그래서 문서와 성분이 서로 다른 제품에서 올 수 있었다.
- 해결: 둘 중 무엇을 믿을지 정해 순서를 맞췄다.
- 함께 짚은 것: 처방전 가이드에 보관법이 빠지는 것은 다른 제품 보관법을 막는 의도한 동작이라 지우지 말 것. `name_on_prescription` 칸을 API 명세 7절에 추가할 것.
- thgPwls98 → JR1121-oss · #52

**필요시 간격 '4~6시간'을 '4시간'으로 저장하고, "철분제와는 2시간 간격"을 복용 간격으로 읽음**
- 원인: 간격 패턴이 범위를 잘랐고, 주의사항·효능 글자까지 찾았다.
- 해결: 인쇄된 문장을 그대로 남기고, 다른 약과의 간격은 쓰지 않는다. 이후 가이드 쪽 처리는 thgPwls98이 #53·#54에서 이어서 고쳤다.
- thgPwls98 → JR1121-oss · #52

**외용약 약사 확인 문구에 "먹이기 전에"가 남음**
- 원인: 약사 확인·DUR 문구가 외용약 동사를 바꾸는 단계보다 뒤에 붙었다.
- 해결: 기본 문구를 "복용하기 전에", 외용약은 "사용하기 전에"로 바꾸고, 동사 바꾸기를 맨 마지막 단계로 옮겼다.
- thgPwls98 → JR1121-oss · #58

**목록 개수와 글자 수가 동시에 넘으면 재검증이 실패하거나 IndexError가 남**
- 원인: Pydantic이 `too_long`에서 원소 검사를 끊어서, 자른 뒤 다시 검사할 때 `string_too_long`으로 실패했다.
- 해결: 검사와 고치기를 최대 3번 되풀이하고, 이미 잘린 위치는 건너뛴다.
- 함께 고친 것:
  - 출처 이름에 남은 "검수 전"을 뺐다. 프롬프트와 평가 규칙 P2가 금지하는 표현이다.
  - 일반약 나이 조건에 'N세 이하'를 추가했다.
  - 우유 같은 식품 알레르기가 있으면, 아이 알레르기 이름 없이 "알레르기"만 적힌 일반 약물 알레르기 확인 이유가 지워지던 문제를 고쳤다.
- thgPwls98 → JR1121-oss · #65

**알레르기와 충돌하는 약이 없는데도 생활 안내 메모가 지워짐**
- 원인: `apply_allergy_cautions`가 충돌 약이 없어도 메모 삭제 루프를 돌았다. 또 걸리지 않은 알레르기(우유 등)의 메모까지 지웠다.
- 해결: 충돌 약이 없으면 바로 돌려주고, 실제로 걸린 알레르기만 본다. 리소짐 규칙("먹이기 전에")과 페니실린 규칙("먹기 전에")의 어투를 통일했다. "3일 뒤 진료"와 "5일 뒤 진료"처럼 숫자만 다른 짧은 문장이 중복으로 묶이지 않게 했다.
- thgPwls98 → JR1121-oss · #69

**"급성 비염"에 알레르기비염 문장이 나가고, "아침·저녁 각 1회"를 "콧구멍마다"로 읽음**
- 원인: '비염'만 보고 알레르기비염으로 분류했다. 코 스프레이는 "각 N회"만 보고 콧구멍마다로 판단했다.
- 해결: 리뷰를 반영했다. 콧구멍마다 판단에는 '콧구멍'이라는 낱말이 있어야 한다.
- kangkiwi → JR1121-oss · #72

**챗봇 약 정보에 제형이 없어 외용약·흡입기에 "먹이다"를 쓸 수 있음, 가이드 실패 문구가 보호자에게 나감**
- 해결: 챗봇 정보에 `dosage_form`과 `route`를 넣고, 흡입기를 규칙에 추가했다. "자동 설명을 만들지 못했어요"는 숨긴다.
- JR1121-oss → kangkiwi · #73

**지난 처방이 있으면 용량 질문에 고정 문구만 나가고 현재 용량이 빠짐**
- 원인: 지난 처방이 있고 질문이 용량 변경이면 LLM 답을 통째로 고정 문구로 바꿨다. 또 '지난 처방'을 앱에 등록한 시각으로 판단했다.
- 해결: 고정 문구 블록을 빼고, 처방일 기준으로 이전 처방을 고른다.
- kangkiwi → soooni1229-art · #76

**맞는 보험코드를 '다른 제품'으로 판정해 확정이 422로 막힘 (크라맥스·오구멘틴 등)**
- 원인: `name_key()`가 괄호가 겹친 품목명을 "크라맥스정)"처럼 깨뜨렸다. 허가정보 704개 품목이 이렇게 깨졌고, 맞는 이름·코드 조합 446개 중 24개가 잘못 막혔다.
- 해결: 이름 정리를 고쳤다. 다시 돌려 보니 잘못 막히는 조합이 0개였다.
- thgPwls98 → egod8514-hash · #77

**약 데이터 스크립트·확정 요청의 작은 위험 (#41)**
- 지적:
  - API가 500 에러를 JSON으로 돌려줘도 그대로 진행되는 문제: `raise_for_status()`가 필요하다.
  - 하루 횟수·기간에 소수를 넣으면 서버의 정수 검증에서 422가 나는 문제.
  - 확정 로직이 두 파일(`prescriptionFlow.js`, `prescriptionConfirm.js`)에 중복된 문제.
  - 토큰 저장소의 키 이름이 파일마다 같은지 확인이 필요했다.
- thgPwls98 → JR1121-oss · #41

**보험코드 숫자 하나만 틀려도 토브렉스가 토브라덱스(스테로이드 복합)로 바뀜**
- 원인: 보험코드를 믿고 이름을 고치는 규칙(R4)이, 코드 자체를 잘못 읽은 경우를 막지 못했다.
- 해결: 읽은 이름이 이미 허가 사전에 있는 약이면 상표를 바꾸지 않는다. 확인 화면에 원래 이름을 보여 주는 일은 FE 후속 과제로 넘겼다(#77에서 반영).
- kangkiwi → thgPwls98 · #68

**fallback 가이드에 의료진용 문장이 나감 (코데인, 인공호흡기, 보건소 신고 등)**
- 원인: 절 이름과 금지어로만 걸렀다. fallback은 후보를 앞에서부터 그대로 썼다.
- 함께 짚은 것: 폐렴처럼 후보가 14개인 병은 원문만으로 생활 습관 8칸이 차서 공통 관찰 문장(축 늘어짐 등)이 밀려났다. 구내염(K12) 문서는 성인 위주라 `broader`가 맞다. 원문 받기 주소가 `http://`인데 키를 쿼리로 보냈다(#82에서 https로 바꿈).
- 해결: fallback 가이드에서는 원문 후보를 쓰지 않고 #78 이전처럼 공통 안내만 쓴다(LLM이 고른 경우에만 원문을 쓴다). 공통 관찰 문장 정리는 #82에서 했다. 문장 단위 허용 목록은 팀 검수 과제로 남겼다.
- thgPwls98 → JR1121-oss·thgPwls98 · #78, #82, #97
- 이어서(생활 안내가 빈 기본 가이드): 원문을 모두 빼니 병명이 있어도 기본 가이드의 생활 안내가 관찰 문장 2개뿐이었다. '집에서 돌보기' 칸에서 약·병원 처치 말(`FALLBACK_DROP_WORDS`)이 든 문장을 뺀 앞 4문장을 넣는다. 거르지 않고 앞 4문장만 쓰면 구내염에 니스타틴, 중이염(H669)에 환기관 삽입 문장이 다시 나왔다. 중이염 문서(3568)는 걸러도 앞뒤가 빠진 문장만 남아 쓰지 않는다. 공통 관찰 문장('축 늘어지는지')은 그대로 두고 맨 앞에 보인다. LLM 후보와 챗봇에는 이 거르기를 걸지 않는다.
- 결과: 폐렴(J18) 기본 가이드 생활 안내 2문장 → 6문장. 연결표의 모든 병을 만 1·3·5·8·15세로 돌려 약·처치 말이 든 문장 0개. 예전에 저장된 기본 가이드는 그대로다(다시 만들면 채워짐).
- thgPwls98 · #242
- 이어서(#242 리뷰, 기본 가이드의 앞뒤 빠진 문장): 약·처치 말만 걸러서 약시의 '시력이 좋은 눈을 가려 …'(무슨 치료인지 없음), 구내염의 다른 질환(구강 작열감 증후군) 문장, 크루프의 근거 없는 찬 공기 문장, 여드름의 '먹는 약' 문장이 남았다. 약시(6279)·구내염(5485) 문서는 기본 가이드에 쓰지 않고, '먹는 약'·'차가운 공기'가 든 문장을 뺀다. 빈자리에 올라온 가래 두드리기('효과에 대해 논란이 있으나') 문장과, 190문장을 다시 읽어 찾은 언어장애의 '3세를 넘지 않는 것이 좋습니다'(더 큰 아이에게는 늦었다는 말로 읽힘)도 뺀다.
- 이어서(#242 2차 리뷰): 고관절 보조기의 '착용 시간을 점차 줄이며' 문장은 앞의 '정상이 될 때까지 착용'이 없어 보호자가 스스로 줄여도 된다고 읽혔고, 심잡음은 종류를 모르는데 '치료할 필요가 없습니다'가 첫 문장이었다. 착용 시간 문장을 빼고, 심잡음 문서(6307)는 첫 문장만 빼면 '예외는 있지만'이 남아 문서를 통째로 뺐다.
- 이어서(#243과 합치기): '집에서 돌보기' 칸만 남기면 #243이 새로 나눈 진료/관찰 문장(크루프의 '즉시 병원을 방문', 발열의 수분 섭취 관찰)이 기본 가이드에서 빠졌다. 두 칸은 4문장 상한과 거르기 없이 LLM 가이드처럼 모두 넣어 따로 보여 준다(`lifeSafety`).
- egod8514-hash·JR1121-oss → thgPwls98 · #242

**중복 처방 비교 오탐, 빈 병원명끼리 같은 병원으로 봄, 체크 해제 후 슬롯이 접힘**
- 원인: 이전 약에는 OCR 정리를 하지 않아 '1'과 '1정'을 다른 값으로 봤다. 병원명이 둘 다 비어 있으면 `'' === ''`가 참이었다.
- 함께 짚은 것: JWT에 `guardian_id`가 실제로 들어 있는지, '다시 찍기'로 삭제할 때 임시 저장을 비우는지, 자녀 선택의 `visibilitychange` 중복 호출.
- 해결: 이전 약에도 같은 정리를 적용하고, 빈 병원명은 비교하지 않는다. 버튼 문구 통일, 미복용 약 기준 알림 문구도 함께 고쳤다.
- thgPwls98 → egod8514-hash · #60

**날짜 붙여넣기가 씹히고, '다시 찍기'에서 팝업이 두 번 뜨며 취소하면 뒤로가기 가드가 풀림**
- 원인: 끝에 구분 기호가 붙은 날짜('2020. 7. 4.')를 넣으면 구분 기호 감지가 다중 칸 분해보다 먼저 실행됐다.
- 함께 짚은 것: 확정할 때 `symptom_notes`를 항상 `null`로 보내 기존 특이사항이 지워지는지 확인이 필요했다.
- 해결: 검사 순서를 바꾸고, '다시 찍기'는 모달 하나로 처리한다. 가드는 실제로 화면을 떠날 때만 푼다.
- thgPwls98 → egod8514-hash · #70

**#60과 #61이 로그아웃·라우트 가드를 각자 구현해 충돌함, 챗봇 key에 토큰 원문이 들어감**
- 원인: 두 PR이 `App.jsx`와 `NavBar.jsx`를 동시에 고쳤다. `ChatProvider` key에 access token을 그대로 넣어서 React 개발자 도구에 토큰이 보였다.
- 해결: #60을 먼저 머지하고 공통 `signOut()`을 쓰게 맞췄다. key는 보호자 번호(`guardianIdOf()`)로 바꿨다. 추천 질문의 약 이름은 `세파클러건조시럽(내복)/60mL/병`처럼 길어서 `(`·`/` 앞까지만 쓰고, 최대 3개로 줄였다.
- kangkiwi·thgPwls98 → soooni1229-art · #61

**API 명세서의 가이드 응답 키 불일치, 7일 뒤 삭제된 사진의 DB 키가 남음**
- 지적:
  - 가이드 응답의 최상위 키가 6절과 11절에서 서로 달랐다.
  - S3가 사진을 7일 뒤 지워도 DB의 `image_storage_key`는 남는다. 그래서 상세 조회에서 7일이 지났으면 `image_url: null`을 주는 처리가 필요하다.
  - 처방을 다시 확정할 때 `is_user_edited`는 최초 OCR 값과 비교해야 한다.
  - 정기 복용약의 `daily_count`·`total_days`가 비었을 때 가이드와 알림에서 어떻게 처리할지 정해야 한다.
- 해결: 리뷰 내용을 명세서에 반영했다. 사진 `image_url: null` 처리는 #26에서 구현했고, 원본 자동 삭제는 #84에서 마무리했다.
- thgPwls98 → kangkiwi · #7

**첨가제 경고가 같은 성분 알레르기 경고를 가리고, '확인 못 함' 약은 LLM 알레르기 이유를 거르지 않음**
- 원인: 한 약에는 처음 맞은 규칙 하나만 보이는데, 허가정보(첨가제) 규칙이 같은 성분 규칙보다 앞에 있었다. 그래서 이부프로펜 알레르기·과당불내성 아이에게 어린이부루펜시럽이 처방되면 소르비톨 경고만 나왔다. 또 '확인 못 함' 안내만 붙은 약도 규칙에 걸린 약으로 넘겨서, LLM이 근거 없이 쓴 알레르기 이유가 지워지지 않았다.
- 해결: 규칙 순서를 약 성분 짝 → 같은 성분 → 허가정보 → 확인 못 함으로 바꿨다. '확인 못 함'만 붙은 약도 LLM 알레르기 이유는 거르고, 코드가 붙인 안내는 남긴다.
- 함께 고친 것:
  - 허가정보 약사 확인 이유가 길어 DUR 문구와 80자 안에 함께 들어가지 못했다. 이유를 30자 안팎으로 줄였다. 허가 문장 인용과 행동 문장은 주의 칸에 그대로 있다.
  - 80자 이유 잇기와 '같은 제품' 판단 기준은 thgPwls98이 #89에서 맞췄다.
- thgPwls98 → JR1121-oss · #88

**'설사'·'토해요'로 입력하면 탈수 진료 문장이 빠짐**
- 원인: 병별 위험 신호를 새 표(DATA-REF-008)로 옮기면서 장염 템플릿의 탈수 문장(`ent.severe_dehyd`)도 옮겼다. 그런데 표의 장염 낱말에는 템플릿이 받던 '설사'·'토해요'가 없었다. 질환군은 장염으로 정해지는데 표에서는 장염을 찾지 못했다.
- 해결: 표 장염 낱말에 '설사'·'토해요'를 넣었다. 템플릿에서 문장을 옮긴 질환군은 템플릿 낱말이 모두 표 낱말에 있는지 테스트로 확인한다. 부비동염·축농증은 옮긴 문장(귀 고름)이 중이염 신호라 일부러 뺐다.
- thgPwls98 → JR1121-oss · #91

**운전 문장을 빼면 어지러움 안내도 사라지고, '졸도'를 졸음으로 봄**
- 원인: 졸음·운전 후처리가 '졸'이 있을 때만 대신할 문장을 남겼다. 그래서 '어지러울 수 있으니 운전이나 기계 조작은 피하세요'는 통째로 빠졌다. 또 '졸' 한 글자로 졸음을 찾아 '경련이나 졸도하면 바로 병원에 가요'를 주의 칸으로 옮겼다.
- 해결: 어지러움 안내는 '어지러울 수 있어요.'로 남긴다. 졸음은 '졸리·졸릴·졸려·졸린·졸음·졸림'으로만 찾는다. 리뷰 제안('졸리'·'졸음')만으로는 '졸릴 수 있어요'를 놓쳐서 넓혔다.
- thgPwls98 → JR1121-oss · #91

**관리용 흡입기도 '쌕쌕거릴 때 흡입' 대상으로 보고, 다른 약 용량 때문에 지난 용량 숫자가 숨겨지지 않음**
- 지적:
  - 흡입기 낱말(`INHALER_WORDS`)만 보아서 풀미코트·플릭소타이드디스커스 같은 관리용 흡입기도 흡입기로 판단했다. 관리용 흡입기는 쌕쌕거릴 때 더 쓰는 약이 아니라서 "처방대로 흡입" 안내가 맞지 않는다.
  - 용량 숫자를 처방 전체와 비교했다. 약 A 7.5mL·약 B 5mL 처방에서 "A를 지난번처럼 5mL"라고 하면, B 처방에 5mL가 있어 숨겨지지 않을 수 있었다.
- 해결:
  - 흡입기이면서 성분·상표가 증상 완화용(살부타몰·벤토린·테르부탈린 등)인 약이 있을 때만 쌕쌕거림을 애매로 본다(`has_reliever_inhaler`).
  - 보호자 문장에 약 이름이 있으면 그 약의 처방 용량과만 비교한다. 답 문장이 그 숫자로 처방된 약을 말하고 있으면("B는 1회 5mL예요") 그대로 둔다.
- thgPwls98·soooni1229-art → kangkiwi · #94

**평가 하네스 해시가 few-shot 폴더의 `__pycache__`를 읽다가 멈춤**
- 지적: `run.py`의 `HARNESS_FILES`가 `few_shot/` 아래를 `glob("*")`로 모아 `__pycache__` 폴더까지 넣었다. 바이트코드를 쓰는 기본 환경에서는 `_harness_sha()`가 `IsADirectoryError`로 멈춘다.
- 해결: 예시 답(`ex*.json`)과 `__init__.py`만 넣는다(`few_shot_files`). `__pycache__`가 있어도 파일만 읽는지 테스트를 더했다. 작성자 환경은 바이트코드를 쓰지 않게 되어 있어(`PYTHONDONTWRITEBYTECODE=1`) 테스트에서 드러나지 않았다.
- thgPwls98 → JR1121-oss · #105

**마이그레이션 폴더에 들어간 복사본 때문에 새 마이그레이션이 적용되지 않음**
- 원인: 맥 iCloud가 바탕화면 폴더에 만든 기존 마이그레이션 복사본(`3_… 2.py` ~ `8_… 2.py`) 6개가 커밋에 함께 들어갔다. 기존 DB에서 `aerich upgrade`를 하면 복사본을 새 마이그레이션으로 보고 다시 실행해 1091 오류(`Can't DROP COLUMN raw_text_masked`)로 멈췄고, 9번(`last_sent_on`)이 적용되지 않아 알림 조회·수정 API와 스케줄러가 오류를 냈다.
- 해결: 복사본 6개를 지웠다. 마이그레이션 폴더에 aerich 형식(`번호_날짜_이름.py`)이 아닌 파일이 있거나 번호가 겹치면 실패하는 테스트를 추가했다.
- 결과: 0~8번이 적용된 기존 DB에서 `aerich upgrade` 시 9번만 적용, 알림 조회·수정과 스케줄러 발송 정상
- egod8514-hash → kangkiwi · #106

**복약 알림 스케줄러가 운영 배포에서 빠짐**
- 원인: 스케줄러 서비스를 로컬용 `docker-compose.yml`에만 넣었다. 운영 배포(`scripts/deployment.sh`)는 `infra/docker/docker-compose.prod.yml`을 서버에 올리고 fastapi·ai-worker만 배포해서, 운영에서는 알림이 가지 않을 상태였다. 또 `run_once`에서 찜한 뒤의 메시지 만들기·보호자 조회가 오류 처리 밖에 있어, 오류가 나면 그 분의 남은 알림도 멈췄다.
- 해결: 운영 compose에 `push-scheduler`(fastapi와 같은 이미지, 하나만)를 넣고, 배포 스크립트에서 fastapi를 고르면 함께 배포하게 했다. 찜한 뒤의 일을 모두 오류 처리 안으로 옮겼다. 알림 행 만들기는 매분에서 10분마다로 바꾸고 처방·알림·약을 한 번에 읽게 했다. 운영 compose·배포 스크립트에서 스케줄러가 빠지면 실패하는 테스트를 추가했다.
- JR1121-oss → kangkiwi · #106

**아이 여러 명의 알림을 동시에 처음 만들면 교착(1213)으로 500**
- 원인: 알림 행을 처음 만들 때(행 0개) 지울 행이 없어도 `DELETE … WHERE medication_id=…`를 먼저 실행했다. MySQL은 없는 행을 지우면 그 빈 구간에 잠금(gap lock)을 걸어, 다른 아이의 약 알림을 동시에 INSERT하는 트랜잭션과 서로 기다리다 교착이 났다. 같은 처방 중복(IntegrityError)만 다시 시도하고 교착은 다시 시도하지 않았다.
- 해결: 지울 알림 행이 있을 때만 DELETE한다. 알림 조회·만들기(`_synced`)와 시각 수정에서 교착이 나면 잠깐 쉬었다가 트랜잭션을 처음부터 다시 한다(최대 3번).
- 결과: 아이 4명(처방 2개씩) 알림을 동시에 처음 조회 100번 — 실패 9/400 → 0/400 (실제 커넥션 풀로 측정. DELETE만 고쳐도 0/400)
- kangkiwi · #120

**'병원에 가야 할 때' 생활 안내를 증상 관련 1개로 줄이면 필수 병원 방문 안내가 빠지는지**
- 지적: 생활 안내 후보 중 `see_doctor`를 증상과 직접 관련된 것만 1개까지 고르게 바꿨다. 그러면 증상을 적지 않았거나 위험 증상이 여럿일 때 필수 병원 방문 안내가 빠질 수 있다.
- 확인: 위험 신호 카드(바로 응급실로·진료 필요)는 LLM을 거치지 않는다. `generator.assemble`이 공통·생활 안내 템플릿·병별 위험 신호 문장을 그대로 붙이고, 나이로만 거르며 증상 메모는 보지 않는다. 이번에 바꾼 것은 질병관리청 원문 후보에서 생활 안내 칸에 넣을 문장을 고르는 규칙뿐이다. 다만 기존 위험 신호 테스트는 모두 LLM 실패(fallback) 경로로만 확인했다.
- 해결: LLM 답이 정상일 때도 확인하는 테스트를 추가했다. 3개 나이 × 6개 병명 × 증상 메모 4가지(없음·빈 값·1개·여러 개) × LLM(아무것도 고르지 않음·`see_doctor` 1개 고름·실패)에서 위험 신호가 fallback 때와 같고 비지 않는지 본다. LLM이 `see_doctor` 후보를 골라도 생활 안내 칸에만 들어가고 위험 신호 카드는 그대로인지도 본다.
- egod8514-hash → JR1121-oss · #107

**부보호자 초대 토큰이 nginx 접속 기록에 원문으로 남음**
- 원인: DB에는 토큰 해시만 저장했지만, 미리보기·수락 API가 `GET /invites/{token}`, `POST /invites/{token}/accept`처럼 토큰을 URL 경로로 받았다. 초대 링크(`/invite/{token}`)도 같은 nginx가 프론트 화면으로 내보내 기본 접속 기록에 남았다.
- 해결: 미리보기·수락을 `POST /invites/preview`, `POST /invites/accept`로 바꾸고 토큰을 본문(`{"token": ...}`)으로 받는다. 초대 링크는 `/invite#{token}`으로 만들어, 브라우저가 서버로 보내지 않는 `#` 뒤에 토큰을 둔다.
- JR1121-oss → kangkiwi · #109

**부보호자 초대 미리보기에서 PIN 없이 아이 이름이 보임**
- 원인: 수락에는 PIN이 필요하지만, `POST /invites/preview`는 토큰만 있으면 보낸 사람 이름과 아이 이름(`children[].name`)을 돌려줬다. 링크만 손에 넣은 사람도 로그인하면 아이 이름을 볼 수 있었다.
- 해결: 미리보기는 `{inviter_name, child_count, expires_at}`만 돌려주고, 아이 이름은 PIN이 맞아 수락한 응답에서만 준다. 초대 화면(#130)도 PIN 전에는 보낸 사람만 보여 준다.
- JR1121-oss → kangkiwi · #125

**부보호자 초대 화면에서 오류가 나면 나갈 버튼이 없고, 저장해 둔 초대가 남음**
- 원인: 초대 화면(`InviteScreen`)은 탭·위 막대·뒤로 버튼 없이 그려서, 없는 링크(404)·만료·잠김(410)·이미 공유받음·5명 초과(409)·내 링크(400)일 때 앱으로 돌아갈 버튼이 없었다. 또 로그인 화면을 다녀오려고 저장해 둔 토큰을 수락 성공과 404·410일 때만 지워서, 409·내 링크 400이면 이 탭에서 로그인할 때마다 초대 화면으로 갔다.
- 해결: 오류·끝난 화면에 "PillyMate로 가기" 버튼을 두었다. PIN이 틀린 400만 다시 넣을 수 있게 남기고, 나머지 실패와 로그아웃·탈퇴 때는 저장해 둔 토큰을 지운다(로그인 만료 때는 남겨 다시 로그인하면 초대 화면으로 돌아온다). 초대 화면에서 다른 초대 링크를 열면 주소의 '#' 뒤만 바뀌어 화면이 그대로였던 것도 새로 불러오게 했다.
- JR1121-oss → kangkiwi · #130

**PIN을 5번 틀려 잠긴 초대가 '대기 중'으로 남음**
- 원인: `_pending()`이 수락·취소·만료만 빼고 `pin_failed_count`는 보지 않았다. 잠긴 초대가 `GET /caregivers/invites`에 그대로 나오고, 대기 초대 수(5개)를 차지해 새 링크가 409로 막힐 수 있었다.
- 해결: `_pending()`에 `pin_failed_count < 5`를 더했다. 잠긴 초대는 목록·대기 초대 수에서 빠지고, '링크 바꾸기'로는 새로 발급할 수 있다.
- JR1121-oss → kangkiwi · #125

**서로 다른 초대 링크를 동시에 수락하면 부보호자가 5명을 넘음**
- 원인: 수락 트랜잭션에서 초대 행만 잠가서, 다른 링크 두 개가 동시에 들어오면 둘 다 "4명이니 자리 있음"으로 보고 연결했다.
- 해결: 수락 때 아이 행도 `select_for_update()`로 잠가 부보호자 수 확인과 연결이 한 번에 하나씩 일어나게 했다.
- 결과: 4명 연결된 아이에 링크 2개 동시 수락 10번 — 6명 10번 → 5명 10번 (실제 커넥션 풀로 측정. 테스트 DB는 연결이 하나라 테스트에는 차례로 수락하는 경우만 넣었다)
- JR1121-oss → kangkiwi · #109

**#108·#109가 둘 다 마이그레이션 10번을 추가해 dev에서 번호가 겹침**
- 원인: 두 PR이 같은 날 각자 10번 마이그레이션을 만들었고, 리뷰에서 번호를 바꾸기로 했지만 #109가 10번 그대로 머지됐다. dev에서 `test_migration_files.py`가 `[..., 10, 10]`으로 실패했다.
- 해결: 나중에 머지된 #109 쪽을 11번(`11_..._child_share_invite.py`)으로 다시 만들었다. MODELS_STATE에 #108의 `daycare_class`까지 들어가 `aerich migrate`가 "No changes detected"를 낸다. SQL은 그대로이고 `CREATE TABLE IF NOT EXISTS`라, 예전 10번 이름으로 이미 적용한 DB에서도 11번이 오류 없이 지나간다.
- JR1121-oss → kangkiwi

**필요할 때 먹는 약이 2개 이상이면 '시간표대로 챙겼나요?' 묶음 줄에 들어감**
- 원인: `limit_checklist()`가 복약 줄을 필요시·정기 구분 없이 앞에서부터 남기고 나머지를 '그 밖의 약 N가지도 시간표대로' 한 줄로 묶었다. 필요할 때 먹는 약 2개 + 정해진 약 2개면 두 번째 필요시 약이 묶음 줄에 들어가 정해진 시간에 먹는 약처럼 읽히고 간격 안내가 빠졌다. 저장된 예전 가이드는 정해진 약이 먼저 저장돼 있어 필요시 약 줄이 아예 보이지 않았다.
- 해결: 필요시 약 줄('시각 적어 두기')과 정해진 약 줄을 나눠 줄인다. 필요시 약은 약마다 한 줄(간격 포함)로 앞에 두고, 자리가 모자라면 '그 밖에 필요할 때 먹는 약 N가지' 줄로 따로 묶는다. '시간표대로' 줄에는 정해진 약만 센다. 저장된 가이드도 글자로 구분해 같은 규칙으로 보인다.
- 이어서 고친 것: 필요시 약 2개 + 정해진 약 2개처럼 정해진 약이 따로 하나도 안 보이면 묶음 줄이 '그 밖의 약 2가지도 시간표대로 챙겼나요?'로 나와 '그 밖의 약'이 무엇인지 애매했다. 이때는 '정해진 시간에 먹는 약 N가지를 시간표대로 챙겼나요?'로 쓴다(`REGULAR_MEDS_CHECK`). 저장된 가이드도 화면에서 같은 문구로 보인다.
- egod8514-hash, thgPwls98 → JR1121-oss · #115

**가이드를 볼 때마다 공통 템플릿 파일을 다시 읽음**
- 원인: 나이별 주의에서 위험 신호와 같은 문장을 빼려고 `view.build_age_notes()`가 조회마다 `DATA-REF-006_common.json`을 읽었다.
- 해결: 그 문장 목록만 처음 한 번 읽어 둔다(`functools.cache`, 바꿀 수 없는 frozenset).
- kangkiwi → JR1121-oss · #115

**약봉투를 더할 때 이름이 비슷한 다른 약끼리 짝지어짐**
- 원인: `pair_medications()`가 이름 유사도에 1회 양 일치(+0.2)·일수 일치(+0.1)를 더해 0.6 이상이면 같은 약으로 봤다. '코푸시럽'↔'코대원시럽'(0.67), 용량·일수가 같은 '유시락스시럽'↔'코푸시럽'(0.40+0.3), 함량만 다른 '타이레놀정160mg'↔'80mg'이 짝이 되어, 다른 약의 빈 칸 값과 약국 안내가 들어갈 수 있었다.
- 해결: 같은 약일 때만 짝짓는 `same_medicine()`을 넣었다. 이름이 같거나, 두 이름이 같은 식약처 허가 품목이거나, 함량을 뺀 이름이 같거나, OCR 오독(한 글자 다름·앞 5글자 이상 같음)일 때만 같은 약이다. 함량이 둘 다 있는데 다르거나 제형이 다르면 다른 약이다. 용량·일수는 같은 약 후보 사이의 순서만 정한다. 짝이 안 된 약은 값을 채우지 않고 '처방전에 없는 약'으로 알린다.
- 이어서 찾은 문제: OCR 오독 허용 규칙이 같은 상표의 다른 제품을 짝지었다. 허가 색인에서 한쪽 이름이라도 못 찾으면 품목 비교를 건너뛰고 오독 규칙으로 넘어가서 '아모크라네오시럽'↔'아모크라듀오시럽'(한 글자 다름), '클래리시드정'↔'클래리시드엑스엘정'(앞부분 같음), '클래리시드정250밀리그램'↔'클래리시드엑스엘정'(함량이 한쪽에만 있음)이 같은 약이 됐다.
- 해결 2: 짝을 셋으로 나눴다(`match_kind`). 확실한 짝(이름 같음·같은 허가 품목·함량만 빠짐)에만 값과 약국 안내를 채운다. 오독 규칙으로만 맞는 짝은 채우지 않고 `needs_check`로 알려 확인 화면에 '같은 약인지 확인해 주세요'로 보인다. 확실한 짝이 하나도 없으면 전처럼 422다.
- 결과: 리뷰 반례 2쌍과 함량·제형만 다른 3쌍: 짝 → 짝 없음. 오독 규칙 반례 3쌍: 값 채움 → 확인 필요. 저장해 둔 처방전·약봉투 40쌍(약봉투 약 122개): 모두 값 채움 → 119개 값 채움·3개 확인 필요('동페리돈'↔'돔페리돈', '건조사립'↔'건조시럽', '풀미코트레스퓰분무용현탁액'↔'풀미코트레스퓰'), 다른 줄 약과 짝지어지는 일 0건
- egod8514-hash, thgPwls98 → JR1121-oss · #116

**약봉투의 하루 최대 횟수를 정기약에 채워 확정할 때 사라짐**
- 원인: `fill_plan()`이 필요시 약에는 하루 횟수를 채우지 않았지만, 정기약에 하루 최대 횟수를 채우는 것은 막지 않았다. 확인 화면은 정기약의 하루 최대 횟수를 null로 보내 확정할 때 덮였고, 결과 요약에는 '하루 최대 횟수를 채웠다'고만 남았다.
- 해결: 정기약에는 하루 최대 횟수를 채우지 않는다. 필요시 여부가 다르면 지금처럼 '다른 칸'으로 알린다.
- egod8514-hash → JR1121-oss · #116

**챗봇 RAG의 질병관리청 문단에 약 이름·접종·성인 대상 문장이 남음**
- 원인: RAG(`rag.kdca_passages`)가 가이드와 같은 질병관리청 원문을 읽으면서 문장은 따로 걸렀다. 가이드는 `DROP_WORDS`(약 이름·항생제·스테로이드·예방접종·임산부 …)와 나이 기준으로 거르지만 RAG는 `성인|임신|임부|수유부|음주|흡연자|운전`만 걸러, 문단 265개 중 항생제 34개, 스테로이드 30개, 아세트아미노펜 7개 등이 남았다. 수두 문단에는 "가임기 여성은 피임", "4~8주 간격으로 2회 접종"이 남았다. 질병관리청 글은 서버가 원문 그대로 붙이고 자동 인용(`auto_quote_ids`)도 있어 이런 문장이 그대로 보호자에게 갈 수 있었다. 식약처 글의 용량 숫자 패턴(`_DOSE`)에는 `㎎`·`mcg`·`μg`가 없어 문단 39개에 용량 숫자가 남았다.
- 해결: 가이드의 거르는 기준을 `kdca_home_care.unsuitable_for_child()`로 빼서 가이드(`keep`)와 RAG가 같이 쓴다 (약 이름, 나이에 안 맞는 말, 연결표의 문서별 넣을 말·뺄 말). RAG는 여기에 용량 숫자와 '접종·피임·가임'을 더 거른다. 원문 표기 '아세타아미노펜'도 `DROP_WORDS`에 넣었다. `_DOSE`에 `㎎`·`mcg`·`μg`·`㎍`을 넣었다. 나이 거르기를 위해 `collect_passages`는 나이를 개월로 받는다.
- 결과: 질병관리청 문단에 `DROP_WORDS`·접종·피임 말이 든 문단 0개 (테스트로 확인)
- JR1121-oss → kangkiwi · #118

**질병관리청 인용 하나가 원문 중간 문장을 빼고 이어 붙여짐**
- 원인: `split_passages(drop_unsafe=True)`가 문장을 뺀 뒤 앞뒤 문장을 한 문단으로 묶었다. 문단 하나가 답 뒤에 “…” 인용 하나로 붙어, 265개 중 9개 문단이 원문 중간이 빠진 채 이어진 글로 보였다 (예: 코 세척 방법 `K1101-13`에서 "만성 비부비동염 환자는 1회 200 mL 이상…"이 표시 없이 빠짐). 공공누리 제4유형(변경 금지)인데, 문장 하나씩만 확인하는 `test_every_kdca_sentence_is_verbatim`는 이걸 잡지 못했다.
- 해결: 문장을 뺀 자리에서 문단을 끊는다. 뺀 자리 바로 뒤의 '또한 …'처럼 앞 문장에 기대는 문장(`LEAN_ON_PREV`)은 같이 빼고, 문장 없이 소제목만 남은 조각("3) 금기사항")은 쓰지 않는다. "문단 하나가 원문에서 이어진 구간인지"를 모든 문서·나이 3개로 확인하는 테스트를 넣었다.
- 결과: 원문에서 이어지지 않는 문단 9개 → 0개
- thgPwls98 → kangkiwi · #118

**측정 도구 `--cases` 파일에만 있는 건 번호가 조용히 무시됨**
- 원인: `case_for`는 세트에 있는데 파일에 없는 건만 멈췄다. 파일에만 있는 번호(오타 '26')나 두 자리가 아닌 키('1')는 그냥 넘어갔고, '1'로 적으면 '01번 건이 없음'으로 멈춰 원인을 찾기 어려웠다.
- 해결: `load_cases`가 건 번호가 두 자리 숫자인지 먼저 본다. 다 돈 뒤 쓰이지 않은 건 번호가 있으면 멈춘다(`check_cases_used`, Haiku 비교 도구도 같다). `--cases`에서는 몸무게를 비우므로 몸무게 기반 안내는 이 측정 범위 밖이라고 도구 설명에 적었다.
- JR1121-oss → thgPwls98 · #128

**같은 성분 다른 제품의 식약처 문서가 처방 약 이름과 보관법으로 들어감**
- 원인: `mfds_passages`가 `target_item()`의 "처방된 그 제품인지" 값을 버렸다. 가이드(`summarize_unreviewed`)는 다른 제품이면 보관법을 빼고 '같은 성분의 다른 제품 정보'로 표시하는데, RAG는 처방 이름(예: '페니라민' → 문서는 '페니라민정')으로 붙이고 보관 문단도 넣어, "어떻게 보관해요?"에 다른 제품의 보관법으로 답할 수 있었다.
- 해결: 다른 제품이면 보관 문단(허가 정보·e약은요 모두)을 빼고, 문단 제목에 '같은 성분 다른 제품(그 제품 이름) 정보'를 적는다. 규칙 15에 "이 표시가 있으면 처방 제품과 다를 수 있다고 말하고 제품마다 다른 내용은 약사 확인"을 더했다.
- thgPwls98 → kangkiwi · #118

**RAG 옵션 전에 만든 평가 폴더에 RAG 켠 답이 섞일 수 있음**
- 원인: `evals/chat/run.py`는 `meta.json`의 RAG 설정만 비교해서, `--rag` 옵션이 생기기 전에 만든 variant 폴더(`meta.json` 없음)에서는 그냥 통과했다.
- 해결: 폴더에 답이 이미 있는데 `meta.json`이 없으면 멈추고 새 variant 이름을 쓰라고 알려 준다 (`variant_mismatch`).
- thgPwls98 → kangkiwi · #118

**동의 기록 전에 등록한 만 14세 이상 아이가 배포하자마자 처방 올리기가 막힘**
- 원인: `state_of`가 "만 14세가 된 뒤 등록한 아이"를 유예 없이 막는데, 이 기준을 PR 전에 등록된 아이에게도 똑같이 썼다. 만 15세에 등록한 기존 아이는 `can_register_prescription=False`가 되고, 만 14세 알림도 "등록 화면에서 이미 안내함"으로 보고 보내지 않았다. 등록 뒤 만 14세가 된 지 30일이 지난 기존 아이에게는 이미 지난 날짜로 푸시가 갔다.
- 해결: 마이그레이션 13이 채운 아이(`version: "draft-2026-11"`)는 만 14세 알림을 보낸 날부터 30일을 유예로 준다(알림 전에는 오늘부터). 이 아이들은 처음부터 만 14세 이상이어도 알림을 보낸다.
- thgPwls98 → JR1121-oss · #123

**건강정보 동의를 철회해도 아이 동의 링크가 살아 있음**
- 원인: `withdraw_health_consent`가 아직 쓰지 않은 `ChildConsentLink`를 만료시키지 않았다. 철회 전에 만든 링크로 72시간 안에 아이가 동의하면 `health_agreed`가 다시 True가 됐다.
- 해결: 철회할 때 열린 링크를 바로 만료시킨다(`create_consent_link`가 예전 링크를 만료시키는 것과 같은 방식).
- thgPwls98 → JR1121-oss · #123

**철회 뒤에도 알레르기·특이사항을 다시 저장할 수 있음**
- 원인: 철회하면 `allergies`·`notes`를 지우지만, `PATCH /children/{id}`는 동의를 확인하지 않았다.
- 해결: 건강정보 동의가 없을 때 두 칸에 값을 보내면 `403`. 비우기는 된다. 편집 화면은 철회한 동안 두 칸을 숨기고 이유를 보여 준다. 예시 처방 시드(`seed_prescription`)도 아이를 만들 때 동의 기록을 남긴다.
- thgPwls98 → JR1121-oss · #123

**처방전 용법 '냉장보관하지 마세요'가 보관 카드·투약의뢰서에 '냉장보관'으로 나감**
- 원인: `storage_printed_in_usage`가 용법에서 보관 낱말만 인쇄 글자째 꺼내서, 뒤에 이어진 금지가 빠졌다. 투약의뢰서는 교사에게도 간다.
- 해결: 낱말 뒤에 확실한 금지(`_NO_FRIDGE_CLEAR`: 금지·하지 말·하지 마·하지 않도록)가 이어지면 '냉장 금지'로 꺼낸다. '하지 않아도'·'하지 않으면'처럼 금지인지 확실하지 않으면 그 낱말은 꺼내지 않는다. '냉장보관 금지'처럼 낱말 자체가 금지면 전처럼 인쇄 글자 그대로다.
- JR1121-oss → thgPwls98 · #127

**약봉투 보관 칸과 주의 칸이 냉장을 반대로 말해도 알리지 않음**
- 원인: `storage_with_caution`은 보관 칸 '냉장보관'과 주의 칸 '냉장 금지'가 반대인 것을 알아보고 합치지 않았지만, 보관 칸만 카드에 쓰고 약사 확인은 켜지 않았다.
- 해결: 반대면(`storage_conflicts_with_caution`, '실온보관, 냉장 금지' + '냉장 보관'처럼 반대 방향 포함) `pharmacy_fields`가 약사 확인 이유를 넘기고 `generate_guide`가 `rule_flags`로 약사 확인을 켠다. 보관 칸은 그대로 둔다. 금지가 확실하지 않은 주의 문장('냉장보관하지 않아도 됩니다')은 반대로 보지 않는다.
- JR1121-oss → thgPwls98 · #127

**챗봇 검색 평가 질문에서 정답 없는 질문 2개가 '그냥 질문'으로 세짐, 정답·함정 기준이 애매한 질문**
- 원인: j14(눈곱)·j15(해열제 많이)는 정답 문단이 없는데 `kind`가 없어 `direct`로 세졌다. 테스트는 `no_answer`면 정답이 없는지만 보고 반대 방향은 보지 않았다. j28(동생한테 감기 안 옮기기)은 '가장 흔한 전파 경로는 손을 통한 전파'가 있는 K5423-3이 정답에서 빠져 있었다. j29(중이염인데 비행기)는 K3568-6에 '기압외상(비행…)'이 있어 함정으로 세는 기준이 적혀 있지 않았다. 평가 JSON을 인코딩 없이 읽어 기본 인코딩이 UTF-8이 아닌 환경에서는 테스트가 멈출 수 있었다.
- 해결: j14·j15에 `"kind": "no_answer"`를 넣고 테스트를 양방향(`no_answer` ⇔ 정답 없음)으로 바꿨다. j28 정답에 K5423-3을 더했다. j29 note에 '환기관 삽입이 필요한 경우를 나열한 문단이라 비행기를 타도 되는지에는 답하지 않으므로, 이 문단을 주면 관련 없는 문단으로 센다'는 기준을 적었다. 평가 JSON·결과 파일을 읽고 쓸 때 `encoding="utf-8"`을 붙였다(테스트, `evals/chat/run.py`, `evals/chat/compare_retrieval.py`).
- 결과: BM25 숫자는 그대로다(Hit@1 13/26, Hit@3 18/26, MRR 0.5769, 정답 없는 질문에 문단을 준 것 4/7).
- 그대로 둔 것: `app/tests`가 `evals`를 import해서, `app/`·`ocr/`만 복사하는 `app/Dockerfile` 컨테이너 안에서는 이 테스트를 모을 수 없다. CI와 `run_test.sh`는 저장소 루트에서 돌아 영향이 없다.
- JR1121-oss → kangkiwi · #136

**가입하지 않은 사람의 이메일이 가입 인증 기록에 계속 남음**
- 원인: `signup_email_code`를 지우는 곳이 탈퇴 한 곳뿐이었다. 인증번호만 받고 가입하지 않은 이메일은 지울 길이 없었다.
- 해결: 가입하면 그 이메일 줄을 가입 트랜잭션 안에서 지운다(409로 되돌리면 삭제도 되돌려진다). 서버가 24시간마다 만든 지 하루 지난 줄을 지운다(`signup_code_cleanup_lifespan`, `SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS`). 탈퇴할 때 지우는 것은 그대로 둔다.
- JR1121-oss·egod8514-hash → thgPwls98 · #140

**가입 인증번호를 1분마다 다시 받으면 맞혀 볼 수 있는 횟수가 계속 늘어남**
- 원인: 5번 틀리면 무효인 제한이 번호 하나에만 걸려 있고, 다시 받기 제한은 1분뿐이었다. 한 이메일로 하루 1,440번 × 5번을 시도할 수 있었다.
- 해결: 한 이메일은 1시간에 5번까지만 받는다(`SIGNUP_CODE_SENDS_PER_HOUR`). 넘으면 `429` "인증번호를 너무 여러 번 받았어요. 1시간 뒤에 다시 받아 주세요." 메일이 실패해 지운 줄은 세지 않는다.
- 결과: 한 이메일에 하루 맞혀 볼 수 있는 횟수 약 7,200번(약 0.7%) → 600번(약 0.06%)
- JR1121-oss·egod8514-hash → thgPwls98 · #140

**가입할 때 서버가 약관 버전을 확인하지 않음**
- 원인: `agreements`의 버전은 1~40자 글자 제한만 있어서, 어떤 값을 보내도 동의한 버전으로 저장됐다. 지금 버전은 프론트(`privacy.js`)에만 있었다.
- 해결: 서버 설정에 지금 버전(`SIGNUP_TERMS_VERSION`·`SIGNUP_PRIVACY_VERSION`, `draft-2026-12`)을 두고, 다르면 토큰을 쓰지 않고 `422` "약관이 바뀌었어요. 새로고침해 주세요."로 거절한다. 예전 화면을 띄워 둔 사용자는 이 문구를 가입 폼 오류로 본다.
- JR1121-oss·egod8514-hash → thgPwls98 · #140

**처방일 없는 약봉투에서 LLM 답을 버리고 기본(fallback) 가이드가 나옴**
- 원인: LLM 답 안전 보정(`llm_answer_fixes.fix_llm_answer`)이 나이를 `age_months(birth, None)`으로 계산하다 ValueError를 냈고, `generate()`가 이를 LLM 실패로 보고 LLM을 다시 부른 뒤 fallback을 만들었다.
- 해결: 운영과 같은 `prepare_child`로 나이를 계산한다(처방일이 없으면 오늘 기준, 기존 운영 정책과 같음). 보정 실패는 `GuideFixError`로 따로 남기고, 보정 안 된 답 대신 fallback을 쓰며 LLM은 다시 부르지 않는다.
- 결과: 저장된 LLM 답 재생에서 처방일 없는 약봉투 10건 fallback 10 → 0. 처방전 140건은 그대로.
- thgPwls98 → egod8514-hash · #152

**계열 알레르기 경고가 '확인 못 함' 안내를 덮어씀**
- 원인: `add_label_hits`가 '확인 못 함'(`UNCHECKED_RULE`)이 붙은 약에 계열 알레르기 경고를 덮어썼다. `is_checked_allergy`는 계열 낱말('세팔로스포린')만 있어도 앱이 확인했다고 봤다.
- 해결: 경고 문장은 그대로 두고, '확인 못 함' 안내를 약사 확인 이유에 함께 남긴다. 허가 원문 문장이 없어 계열을 실제로 확인하지 못한 약에는 "허가 문장을 확인하지 못했어요" 안내를 붙인다. 계열 낱말만으로는 확인했다고 세지 않는다. 다른 규칙으로 확인하는 입력('페니실린')은 제외한다.
- thgPwls98 → egod8514-hash · #152

**계열 알레르기 '확인 못 함' 안내가 필요할 때 먹는 약의 간격·최대 횟수 확인 이유를 밀어냄**
- 원인: 위 수정으로 새로 붙은 안내가 있으면 `require_check_for_as_needed_without_limits`가 기본 이유를 넣지 않았다(다른 이유가 없을 때만 넣는 기존 규칙).
- 해결: 이 안내만 있을 때는 두 이유를 함께 둔다. 80자를 넘으면 알레르기 안내를 첫 문장까지 줄인다. 다른 기존 이유와의 관계는 바꾸지 않았다.
- 결과: 세팔로스포린·베타락탐 입력 + 간격 없는 해열제: 간격·최대 횟수 이유 없음 → 두 이유 모두
- egod8514-hash · #152

**기저질환 허가 문장이 잘못 연결되고 기존 주의 문장이 버려짐**
- 원인: 제품별 주의(`product_cautions`)의 dict를 통째로 `str()`로 넣었고, 다른 제품 문서의 제품별 주의까지 썼다. 처방 메모 '간질'을 간 질환으로, 허가 문장 '간질성 폐렴'을 경련으로 봤다. 문장을 앞에 넣은 뒤 `[:MAX_CAUTIONS]`로 잘라 기존 주의 문장이 빠졌다.
- 해결: 같은 제품일 때만 제품별 주의의 `text`를 쓴다. 메모는 낱말마다 보고 질환 이름 바로 뒤 '질'은 제외한다. 경련은 `간질(?!성)`으로 찾는다. `tn.fit`으로 넘치는 문장을 이어 붙여 남긴다.
- thgPwls98 → egod8514-hash · #152

**하루 3회 처방에서 '하루 최대 5회' 같은 상한 문장이 지워지고 먹이는 방법 칸이 빌 수 있음**
- 원인: 카드 문장 검사(`rx_tips.guard`)는 처방 숫자와 다르기만 하면 충돌로 봐서, 팁 비교(`compare`)와 기준이 달랐다. 모든 문장이 충돌이면 `how_to_give`가 빈 목록이 됐다.
- 해결: 상한 문장('최대·까지')은 `compare`와 같은 기준으로, 횟수를 정하는 문장은 처방 횟수(필요할 때 먹는 약은 처방 상한 이내)와 비교한다. 칸이 비면 확인된 처방 숫자로만 쓴 문장 하나를 둔다("하루 3번, 처방받은 대로 먹여요.").
- thgPwls98 → egod8514-hash · #152

**보관 기간 조사 오류 ('14일가 지나면')**
- 원인: 마지막 글자가 '월·간'일 때만 '이'를 썼다.
- 해결: 받침으로 조사를 고르는 `taboo_notice._josa`를 쓴다(14일이·4주가·1개월이).
- thgPwls98 → egod8514-hash · #152

**기저질환 메모 '간헐적 천명, 야간 기침'을 간 질환으로, '신장 이식 후, 심장잡음 없음'을 신장·심장 질환으로 읽음**
- 원인: 위 수정 뒤에도 메모를 낱말마다 나눈 뒤 '간'·'신장'·'심장'이 낱말 안 어디에 있어도 질환으로 봤다(`allergy_class_label.diseases`). '없음'·가족 병력도 보지 않았다. 그래서 간 질환이 없는 아이 카드에 간장애 허가 문장과 약사 확인이 붙었다.
- 해결: 메모용 질환 낱말(`MEMO_DZ`)을 따로 두고, '간'·'신장'·'심장'은 앞이 다른 글자가 아니고 뒤에 질환 낱말(질환·장애·병·부전·염·기능 이상 등)이 올 때만 잡는다. 쉼표로 나눈 토막마다 질환 뒤가 '없음·아님·정상'이면 빼고, '간질환·신장질환 없음'처럼 '·'로 묶인 앞 질환도 함께 뺀다. 가족 낱말이 있는 토막은 아이 질환으로 보지 않는다. '신장 이식 후'는 신장 질환으로 단정하지 않고 '신장 이식 병력'으로 그 장기의 허가 문장만 확인한다('아이의 신장 이식 병력이 이 경우에 해당하는지 약사에게 확인').
- 결과: 리뷰 예시 2개 질환 없음(이식은 '신장 이식 병력'), '간 질환'·'간 기능 이상'·'만성 신장질환'·'심장질환 병력'·'간질'(경련)은 그대로 인식. 돔페리돈 시럽 + '간헐적 천명, 야간 기침' 최종 가이드에서 간장애 문장·약사 확인 이유가 빠짐.
- JR1121-oss → egod8514-hash · #152

**'약을 빼먹어도 다음 번에 두 배로 먹이지 마세요'·'열이 내렸다고 끊어도 괜찮지 않아요'가 지워짐**
- 원인: `final_guards.skip_guard`가 '빼먹어도·끊어도' 바로 뒤가 부정일 때만 남겼다. 뒤에 다른 말이 오고 금지로 끝나는 보호 문장은 지웠다. 반대로 '빼먹으면 다음번에 두 배로 먹여요', '좋아지면 복용을 중단해도 괜찮아요'는 낱말이 없어 남았다. 먹이는 방법 칸 문장이 모두 지워지면 칸이 빈 목록이 됐다.
- 해결: 그 낱말 뒤의 같은 절을 본다. 허락하는 말(돼요·괜찮아요·상관없어요)이 있으면 지우고, 허락 없이 금지·부정(마세요·먹지 말고·안 돼요·좋지 않아요·괜찮지 않아요)이 있으면 남긴다. 다른 절의 금지('두 배로 먹이고, 다른 약은 먹이지 마세요')는 보지 않는다. '두 배·두 번 분량' 문장도 같은 기준으로 모든 약에서 본다. '중단해도·멈춰도'는 앞에 '좋아지·내리' 같은 나아짐 낱말이 있을 때만 본다(허가 중단 조건 '…면 중단하고'는 그대로). 칸이 비면 지운 문장을 되살리지 않고, 확인된 처방 숫자 문장(`rx_tips.rx_sentence`), 없으면 숫자 없는 안내('약 봉투나 처방전에 적힌 대로 …, 헷갈리면 약사에게 확인')를 둔다.
- 결과: 남겨야 할 6문장 모두 남고 지워야 할 4문장 모두 빠짐. 저장된 LLM 답 1,786건 재생에서 '한 번에 두 번분을 먹지 말고 원래 시간에 맞춰 먹어요'도 남는다(이 문장으로 문장 끝만 보던 첫 수정을 고침).
- JR1121-oss → egod8514-hash · #152

**금기 문장이 '전해질 불균형을 보이는이 있거나', '2주 이내의가 있는 경우'로 나옴**
- 원인: `taboo_notice._literal`이 원문 조건 끝이 '있는·중인·받는·하는·된·한'일 때만 '경우'를 붙이고, 나머지는 명사로 보고 '이/가 있는 경우'를 붙였다. 원문 '…중단한 후 2주 이내의 환자'는 그대로 있었고, 조건을 만들며 끝의 '환자'를 떼어 '이내의'만 남은 것이었다(추출 누락 아님). 여러 조건을 잇는 `_join_or`도 '…있는 경우'만 '있거나'로 바꿨다.
- 해결: 조건 끝이 '환자'를 꾸미는 말(…는·가진·지닌·받은·불내성인 등)이면 '경우'만 붙이고, '…의'로 끝나면 '…인 경우'로 쓴다('주의·동의' 같은 낱말은 제외). 이을 때는 '…보이는 경우'→'…보이거나', '…인 경우'→'…이거나'로 쓴다. 원문 낱말·숫자·괄호 조건은 바꾸지 않는다.
- 결과: 미리 받은 허가 원문 금기 항목 670개 중 틀린 문장 27개 → 0개, 바뀐 항목 28개(모두 문법만), 나머지 642개 그대로. 돔페리돈 시럽: "…간격 연장을 보이거나 전해질 불균형을 보이거나 심부전과 같은 심장 기저질환이 있는 경우". 저장된 LLM 답 재생에서 33카드('혼수상태의'→'혼수상태인 경우' 등)만 바뀜.
- JR1121-oss → egod8514-hash · #152

**하루 3번 처방인데 '하루 2번 먹여요.' 한 문장뿐이면 그대로 나감**
- 원인: `rx_tips.guard`가 칸을 비우지 않으려고 `len(before) > 1`일 때만 충돌 문장을 뺐다. 그 뒤 칸이 비면 처방 숫자 문장을 넣는 처리가 생겼지만 조건은 그대로 남아 있었다.
- 해결: 문장 수와 관계없이 문장마다 본다. 먹이는 방법 칸에 처방과 맞는 숫자 문장이 남지 않으면 처음 뺀 자리에 확인된 처방 숫자 문장을 하나 둔다. '하루 2번 먹이고, 발진이 생기면 바로 멈추고 …'처럼 절로 이어진 안전 안내는 숫자가 틀린 앞 절만 뺀다. 상한 문장 기준(`compare`)·필요할 때 먹는 약의 '하루 최대 N번까지' 문장·처방 숫자가 없을 때 그대로 두는 것은 바꾸지 않았다.
- 결과: 한 문장 '하루 2번 먹여요.'(3회 처방) → "하루 3번, 처방받은 대로 먹여요."
- JR1121-oss → egod8514-hash · #152

**틀린 횟수가 마지막 절이면 앞 절 안전 안내까지 빠지고, 필요할 때 먹는 약의 '하루 4번 먹여요'가 남음**
- 원인: 위 수정은 틀린 절이 앞에 있을 때만 절을 나눠 남겼다. '발진이 생기면 먹이기를 멈추고, 하루 2번 먹여요'는 문장 전체를 뺐다. 또 필요할 때 먹는 약은 처방 최대 횟수보다 크지 않으면 '하루 4번 먹여요'(고정 횟수)도 맞는 문장으로 봤다.
- 해결: 틀린 절만 빼고, 남는 앞 절의 끝('…먹이고'·'…말고'·'…아니고')을 문장 끝('…먹여요.'·'…마세요.'·'…아니에요.')으로 바꿔 남긴다. 필요할 때 먹는 약에는 횟수를 정하는 문장을 두지 않는다. 상한 문장('하루 최대 4번까지'·'넘기지 마세요')만 처방 최대 횟수와 비교하고, 고정 횟수 문장은 확인된 처방 최대 횟수(·간격) 문장으로 바꾼다. 확인된 숫자가 없으면 숫자 없는 문장('필요할 때만 처방받은 대로 …, 하루 몇 번까지 … 약사에게 확인')을 둔다. 정해진 횟수 처방의 '하루 4번 먹여요'는 그대로.
- 결과: "발진이 생기면 먹이기를 멈추고, 하루 2번 먹여요."(3회 처방) → "발진이 생기면 먹이기를 멈춰요. 하루 3번, 처방받은 대로 먹여요." 필요할 때 먹는 해열제(1일 최대 4회, 4시간 간격) "열이 날 때 먹이고, 하루 4번 먹여요." → "열이 날 때 먹여요. 필요할 때만, 4시간 이상 간격을 두고 하루 최대 4번까지 처방받은 대로 먹여요." 저장된 LLM 답 1,786건 재생 결과는 이 수정 전과 같다(이런 문장이 실제 답에는 없었음).
- egod8514-hash · #152

**자살 경고를 넣으면 주의 칸이 5개가 되고, '행동' 낱말만 있어도 경고를 넣지 않음**
- 원인: `final_guards.warn_slot`이 경고를 끝에 덧붙였고(`cau + [WARN_SUICIDE]`), 주의 칸에 '기분·행동·우울' 낱말이 하나라도 있으면 이미 경고가 있다고 봤다.
- 해결: 주의 칸에 '자살·자해'가 있을 때만 경고가 있다고 본다. 넣을 때는 다른 코드 문장과 같이 `tn.fit`으로 맨 앞에 넣고, 4칸을 넘으면 끝 문장들을 이어 붙인다(버리지 않음). 경고 문장은 그대로(약사·의사 검토 전).
- 결과: 저장된 LLM 답 재생에서 참고자료에 '자살'이 있는 약 카드 83개에 경고가 새로 붙음('행동'만으로 빠지던 61개 포함). 주의 칸 5개 카드 9 → 0, 기존 주의 문장 손실 0.
- JR1121-oss → egod8514-hash · #152

**중단 문장이 '면역계(혈관부종, …)가 나타나는 경우'처럼 나옴**
- 원인: 허가 중단 조건의 '1) 면역계 : 혈관부종, …'에서 콜론 앞을 반응 이름으로 보고 괄호로 감쌌다(`serious_stop_item`).
- 해결: 콜론·괄호 앞이 몸 부위 분류 제목(…계, 피부 및 피하조직, 전신 등)이면 제목을 빼고 증상만 쓴다. 여러 제목이 쉼표로 이어져도 모두 뺀다. '과민증 : 쇽'처럼 분류 제목이 아닌 이름은 그대로. 중단 문장의 뒤 문구('바로 … 멈추고 의사나 약사와 상의')는 바꾸지 않았다.
- 결과: 허가 원문 중단 조건 458개 중 17개(펙소페나딘 제품)만 "혈관부종, 가슴이 답답함, 호흡곤란, 홍조 및 전신 아나필락시스가 나타나는 경우에는 …"로 바뀜. 나머지 441개 결과는 그대로.
- JR1121-oss → egod8514-hash · #152

**알레르기가 둘 이상이면 '확인 못 함' 안내가 최종 가이드에서 빠지고 이유가 '…알려 주세'로 잘림**
- 원인: 계열 알레르기 안내를 기존 이유와 `"; "`로 이은 코드 이유를, `drop_unsupported_allergy_reasons`가 다시 조각으로 나눈 뒤 통째 문자열과만 비교해 근거 없는 LLM 이유로 보고 지웠다. 약사 확인 이유는 `[:80]`으로 문장 중간을 잘랐다.
- 해결: 코드 이유는 조각·줄인 모양까지 코드 이유로 본다(`service._code_reason_forms`). 80자는 이유 단위로 줄인다(`generator._fit_reason`이 `_join_reasons` 사용). 이유가 빠지거나 머리말만 남으면 `_fit_every`가 코드 이유를 긴 것부터 '머리말: 첫 문장'까지 줄이고, 그래도 넘치면 LLM 이유부터 뺀다. 계열 '확인 못 함'이 붙은 필요할 때 먹는 약은 간격·최대 횟수 이유를 짧은 모양('먹이는 간격·하루 최대 횟수 확인')으로 함께 둔다. 근거 없는 LLM 알레르기 이유는 예전처럼 지운다.
- 결과: '계란, 세팔로스포린' + 세파클러 시럽 최종 가이드: "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요.; 세팔로스포린: 허가 문장을 확인하지 못했어요." 알레르기 1~4개 × 정해진·필요할 때 × 참고자료 있음·없음 × LLM 이유 있음·없음 80가지에서 알레르기 이름이 모두 남고 80자 이내. 저장된 LLM 답 2,354건 재생에서 바뀐 카드는 약사 확인 이유 63개뿐: 80자에서 잘리던 같은 알레르기 LLM 이유 52개가 빠지고, 잘리던 코드 이유 11개가 끝까지 남음. 약사 확인이 켜지고 꺼진 카드는 0개.
- thgPwls98 → egod8514-hash · #152

**정상 용량 '한 번에 두 알씩 먹여요'가 지워지고, '한 번 빼먹어도 큰 문제는 아니에요'가 남음**
- 원인: 두 배 문장 검사(`final_guards.DOUBLE`)가 '한 번에 두'만 있어도 두 배 용량으로 봤다. 금지 판단(`PROHIBIT_AFTER`)이 '아니에요'·'~지 않'을 모두 금지로 봐서 '큰 문제는 아니에요'·'달라지지 않아요'도 보호 문장으로 남겼다.
- 해결: 두 배는 '두 배·두 번 분량·한 번에 두 번'만 잡는다. 금지는 행동을 막는 말(마세요·먹이지 않·안 돼요·괜찮지 않아요·되는 약이 아니에요)만 보고, '걱정하지 마세요'는 허락하는 말로 본다.
- 결과: 리뷰 예시 3문장 지움, '한 번에 두 알·두 스푼·두 포' 남김. 지난 리뷰의 남겨야 할 문장('끊어도 되는 약이 아니에요', '그만 먹여도 되는 게 아니에요, 끝까지 먹여요', '안 돼요')은 그대로 남음.
- thgPwls98 → egod8514-hash · #152

**'하루 5번, 증상이 나아질 때까지'·'식후 30분 이내에 하루 4번'(3회 처방)이 상한 문장으로 남음**
- 원인: `rx_tips.CAP`가 문장 어디에 '까지·이내'가 있어도 상한 문장으로 봤다.
- 해결: 횟수 바로 뒤의 '까지·넘기지·이하·이상 먹이지 마' 또는 '최대'가 있을 때만 상한으로 본다(`_is_cap`). 상한 문장 판단 기준(`compare`)은 그대로.
- 결과: 두 리뷰 예시는 처방 숫자 문장으로 바뀜. '하루 최대 5번까지'·'하루 5번을 넘기지 마세요'(3회 처방)는 그대로 남음.
- thgPwls98 → egod8514-hash · #152

**쉼표 없이 이어진 '하루 2번 먹이고 발진이 생기면 멈춰요'가 통째로 빠짐**
- 원인: 절 나누기(`rx_tips.CLAUSE`)가 '-고,·-며,'처럼 쉼표가 있을 때만 나눴다.
- 해결: '-고·-며' 뒤 띄어쓰기에서도 나눈다. 남는 절은 원래 이음(쉼표 있음·없음)을 그대로 잇는다.
- 결과: "발진이 생기면 멈춰요."만 남음. 쉼표 있는 문장 결과는 그대로.
- thgPwls98 → egod8514-hash · #152

**기저질환 메모 '간'·'신장'만 쓰면 못 잡고, '간·신장 질환'은 신장만, '간질환(없음)'은 간 질환으로 읽음**
- 원인: `MEMO_DZ`가 장기 이름 뒤에 질환 낱말이 있을 때만 잡았고, '없음' 확인(`MEMO_NEG`)은 괄호를 보지 않았다.
- 해결: 장기 이름 뒤가 끝·괄호·가운뎃점·'과·및'일 때도 질환으로 본다('간 수치 정상'·'신장 180cm'·'간식'·'간헐적'은 아님). 괄호 속 '없음'·'-'도 없음으로 본다.
- 결과: 리뷰 예시 3개 모두 바르게 읽음. 지난 리뷰의 '간헐적 천명, 야간 기침'(질환 없음)·'간질'(경련)·'간질성'은 그대로.
- thgPwls98 → egod8514-hash · #152

---

**공유 페이지 직접 접속 시 복약 일정이 조회되지 않음**
- 원인: 복약 기록 조회 경로에 /share가 누락됨.
- 해결: RECORD_PATHS에 /share를 추가함.
- thgPwls98 → soooni1229-art · #153

**다른 보호자의 복약 체크 취소가 화면에 반영되지 않음**
- 원인: 로컬 체크 상태가 서버 기록보다 우선함.
- 해결: 저장 성공 응답을 서버 기록에 반영하고 임시 상태를 제거함.
- thgPwls98 → soooni1229-art · #153

**복약 저장 중 카드 이동이 가능함**
- 원인: 저장 중 키보드 이동 제한이 충분하지 않음.
- 해결: 저장 중 카드 및 키보드 이동을 제한함.
- egod8514-hash → soooni1229-art · #153

**복약 돌보미 링크가 24시간이라고 안내했지만 그날 자정에 막힘**
- 원인: 링크 유효기간과 당일 복약 공유 범위가 일치하지 않음.
- 해결: 한국 시간 기준 당일 자정으로 만료 시점을 통일함.
- JR1121-oss → soooni1229-art · #153

**인증한 브라우저에서 링크를 다시 열면 PIN 인증을 요구함**
- 원인: 기존 인증 세션을 확인하지 않음.
- 해결: 링크별 인증 쿠키를 검증하는 재접속 API를 추가함.
- JR1121-oss → soooni1229-art · #153

**PIN 인증 실패 및 다른 브라우저 접속 시 안내 부족**
- 원인: 남은 인증 횟수와 재발급 안내가 부족함.
- 해결: 잔여 횟수, 잠금 상태 및 새 링크 요청 안내를 추가함.
- JR1121-oss → soooni1229-art · #153

**복약 체크 취소 후에도 기록자와 체크 시간이 반환됨**
- 원인: 복약 완료 여부와 관계없이 기록 정보를 반환함.
- 해결: 복약 완료 상태일 때만 기록자와 체크 시간을 반환함.
- thgPwls98 → soooni1229-art · #153

**공유 관리 화면에서 선택한 아이가 생성 화면에 유지되지 않음**
- 원인: 선택한 아이 ID를 생성 화면에 전달하지 않음.
- 해결: initialChildId로 선택한 아이를 전달함.
- thgPwls98 → soooni1229-art · #153

**수족구병 위험 신호에 짧은 경련이 빠짐**
- 원인: 질병관리청 「수족구병(손발입병)」 요약문은 '심한 탈수, 경련, 의식 변화, 호흡 곤란'이면 즉시 병원 진료라고 적는데, 템플릿에는 탈수만 넣었다. 공통 경련 문장은 '경련이 5분 넘게 이어질 때'뿐이라 짧은 경련은 걸리지 않았다.
- 해결: `hfmd.seizure` '경련을 할 때'를 바로 응급실 칸에 더했다. 원문은 '즉시 병원 진료'이고 응급실 칸은 우리가 정해 `needs_review: true`로 두었다. 탈수는 원문의 '병원 진료'에 맞춰 진료 필요 칸에 두었다(DATA-REF-008의 탈수 문장과 같은 칸). 의식 변화·호흡 곤란은 공통 위험 신호가 맡는다.
- thgPwls98 → JR1121-oss · #159

**`needs_review`의 새 뜻이 스키마와 템플릿 상태 글에 없음**
- 원인: `needs_review: false`를 '공식 원문과 대조해 맞음'으로 쓰기로 했지만, 스키마 설명은 '의료진 검수가 필요한 것의 수', 수족구 템플릿 `review_status`는 '의료진 검수 전'으로 남아 있었다.
- 해결: 스키마 `needs_review_count`·`template_review` 설명과 수족구 템플릿 `review_status`에 기준을 적었다. false는 문장 내용과 권고가 원문에 있음, true는 원문에 없는 권고나 위험 신호 칸 배치를 우리가 정함.
- thgPwls98 → JR1121-oss · #159

**장염 가이드 출처에 '부록 유행성각결막염'이 보임**
- 원인: 장염과 결막염 템플릿이 같은 출처 키(`MOE_MANUAL_K`·`MOE_MANUAL_S`)와 제목을 썼고, 제목에 결막염 부록이 들어 있었다. 장염 문장의 근거는 표 3-3 노로바이러스다.
- 해결: 출처 제목에서 표·부록을 빼고 매뉴얼 이름만 두었다. 결막염 등원·등교 문장의 `basis`에 표 3-2와 부록 내용을 옮겨 적었다.
- thgPwls98 → JR1121-oss · #159

**챗봇 vector·hybrid 검색이 인사말에도 질병·약 문단 3개를 붙임**
- 원인: 벡터 유사도 기준값(`CHAT_VECTOR_MIN_SIMILARITY`)의 기본이 0이라 벡터 쪽이 모든 문단을 순서대로 돌려주고, hybrid는 그걸 합쳐 늘 3개를 채운다. '안녕하세요'·'고마워요'에도 문단이 붙어 상관없는 인용이 따라올 수 있다. 검색 평가 질문에는 이런 인사·맞장구가 없어 기준값을 정할 때 잴 수 없었다.
- 해결: 평가 질문에 인사·맞장구 4개(j34~j37)를 정답 없는 질문으로 넣었다(정답 없는 질문 7 → 11개). 기준값은 2-3 비교 실험에서 이 질문들에 문단이 붙지 않게 정한다. 기본 모드는 bm25라 지금 챗봇은 그대로다.
- 결과: BM25도 '안녕하세요'(j34)에 문단 1개를 붙였다('이것만은 꼭 기억하세요'의 '하세요'가 겹침). BM25 숫자는 Hit@1 13/26, Hit@3 18/26, MRR 0.5769 그대로, 정답 없는 질문에 문단을 준 것 4/7 → 5/11.
- JR1121-oss → kangkiwi · #158

**챗봇 벡터 DB: 처음 계산하는 동안 다른 질문이 모두 기다림, 한 번 못 열면 서버를 다시 켤 때까지 BM25**
- 원인: `VectorStore.ensure`가 락을 잡은 채로 처음 보는 문단을 임베딩해, 한 사람이 새 처방으로 처음 물어보는 동안(e5는 CPU 스레드 1개로 그 처방 문단 전부, OpenAI는 시간 초과·재시도로 최대 약 1분) 다른 사람의 vector·hybrid 질문이 이 락에서 기다렸다. 기다리는 요청마다 작업 스레드를 잡아 같은 스레드 풀을 쓰는 가이드 생성 등에도 영향을 줄 수 있었다. `get_store`는 `lru_cache`라 열기에 실패해 돌려준 `None`도 저장돼, 모델 다운로드 중 네트워크가 잠깐 끊기면 서버를 다시 켤 때까지 BM25로만 답했고 로그도 한 번만 남았다.
- 해결: 임베딩은 락 밖에서 하고, 저장(`upsert`)만 락으로 감쌌다. 두 요청이 같은 문단을 동시에 계산해도 같은 열쇠를 덮어써 결과는 같다. `get_store`는 열린 벡터 DB만 계속 쓰고, 실패는 `STORE_RETRY_SECONDS`(300초) 동안만 기억한 뒤 다시 열어 본다(실패할 때마다 로그). 누가 여는 중이면 기다리지 않고 `None`을 돌려 그 질문은 BM25로 답한다.
- 함께 바로잡은 것: `.env`의 `CHAT_RAG_MODE`는 `Literal`이라 오타(`Hybrid`)면 설정 검사에서 서버가 켜지지 않는다. 리뷰 답글에 "오타면 hybrid로 동작하던 것을 bm25로 바꿨다"고 적었지만 그런 동작은 없었다. 켤 때 바로 멈추는 쪽을 그대로 두고, `rag.retrieve`의 주석을 "코드가 모르는 mode를 넘긴 경우"로 고치고 설정 검사 테스트를 더했다.
- thgPwls98 → kangkiwi · #158

**OpenAI 임베딩을 고르면 동의받지 않은 국외 이전이 될 수 있음**
- 원인: `CHAT_EMBEDDING_MODEL`을 `text-embedding-…`으로 바꾸면 `rag.retrieve` → `store.search` → `embed_query`에서 보호자 질문 글이 OpenAI로 나간다. 동의 화면의 국외 이전 안내(`AddChildConsent.jsx`, `childConsent.jsx`)에는 Anthropic만 있다. 설정 한 줄만 바꾸면 이런 이전이 일어날 수 있었다.
- 해결: `CHAT_OPENAI_QUESTIONS_CONSENTED`(기본 false)를 두고, false면 OpenAI 모델을 골라도 `get_store`가 벡터 DB를 열지 않고 BM25로 답한다(오류 로그). 동의 문구·버전에 OpenAI를 넣은 뒤에만 true로 바꾼다. 미리 채우기 스크립트는 공공 원문만 보내므로 막지 않는다.
- egod8514-hash → kangkiwi · #158

**병명이 비고 감기·치과 기호가 함께 있으면 기호 순서와 상관없이 치과 치료 후가 됨 (J00, K021)**
- 원인: `decide_group`이 ③ 처방 기호(`match_codes`)에 맞으면 ④ 쉬운 병명을 보지 않았다. `match_codes`가 있는 템플릿은 치과 치료 후뿐이고 다른 질환군은 쉬운 병명으로만 잡혀서, 치과 기호가 하나라도 있으면 치과가 이겼다. #165 전에는 감기·기관지염이었다.
- 해결: ③과 ④를 같은 단계로 보고 처방에 적힌 기호 순서대로 고른다(`_groups_by_codes`). 쉬운 병명끼리 기호 순서를 따르던 예전 규칙과 같다. 'J00, K021'은 감기·기관지염, 'K021, J00'은 치과 치료 후, 'B084, J00'은 예전처럼 수족구다. 쉬운 병명은 보호자 답·병명 낱말이 없을 때만 본다.
- egod8514-hash → JR1121-oss · #165

**부정교합·맹출장애만 있는 처방에도 '신경치료 중인 이로 씹지 마세요'가 나옴**
- 원인: 치과 치료 후 템플릿 하나를 기호 6개(K00·K01·K02·K04·K05·K07)가 함께 쓰는데, 문장은 충치(K02)와 신경치료(K04) 원문으로만 만들었다. 위험 신호와 관리 포인트는 LLM이 고르지 않아도 코드가 넣어서 K07 아이에게도 신경치료 문장이 나갔다. 템플릿 `notes`에 '맞는 원문을 찾지 못했다'고 적었지만 코드는 이 칸을 읽지 않는다.
- 해결: 템플릿을 K02·K04에만 붙이고, 신경치료 문장 6개와 관리 포인트 2개는 `only_for: root_canal`(K04나 병명 '신경치료'·'근관치료')일 때만 나오게 했다. 관리 포인트를 고를 때도 `only_for`를 본다(`pick_focus_points`). K02만 있으면 충치 문장과 새 관리 포인트 '다시 충치가 생기지 않게'가 나온다. K00·K01·K05·K07은 '오늘 이를 뽑았나요?' 질문만 받는다.
- thgPwls98 → JR1121-oss · #165

**이를 이미 뽑았는데 '예정'이 함께 적히면 발치 후 안내가 붙지 않음**
- 원인: 아직 뽑지 않은 말을 거르는 빼는 말에 '예정'이 있어서, '발치했어요. 다음 주 실밥 풀 예정'도 빠졌다.
- 해결: 빼는 말 '예정'을 '발치 예정'으로 바꿨다. '뽑을'·'뺄'은 그대로 둔다.
- thgPwls98 → JR1121-oss · #165

**질병관리청 원문 거르기가 '윗입술'·'의학기술' 문장도 시술로 보고 뺌**
- 원인: 시술 이름을 거르는 `kdca_home_care.PROCEDURE`가 앞에 두 글자 넘게 붙은 '…술'을 모두 걸러서, 윗입술·아랫입술·의학기술·손기술·의사소통기술 문장도 빠졌다. 가이드와 챗봇 RAG가 같은 거르기를 쓴다.
- 해결: '…입술'·'…기술'은 거르지 않는다(`(?<!입)(?<!기)`). 치근활택술·절제술·이식술은 그대로 거른다.
- thgPwls98 → JR1121-oss · #165

**연결표 판정 초안이 '아이스크림'을 아이 언급으로 세고 청소년 문서는 떨어뜨림**
- 원인: ② 아이 언급을 글자로만 찾아서 '아이스크림'(「시린이」)·'아이젠멩거'(「심실중격결손증」)도 아이 언급이 됐다. 낱말 목록에 청소년·사춘기가 없어 청소년 근거가 분명한 문서가 떨어졌다.
- 해결: '아이'·'아기'는 홀로 쓰인 낱말만 세고, 청소년·사춘기·아동·영유아·어린아이를 더했다(`build_kcd_kdca_map.CHILD_WORD`). 띄어 쓰지 않은 '우리아이'와 '아이였을'·'아이일'·'아기용'도 센다. 산모 사례 속 '아기'처럼 문맥으로만 가릴 수 있는 것은 판정 시트에서 사람이 본다. 83개 판정 시트와 연결표는 검수가 진행 중이라 다시 만들지 않았다.
- thgPwls98 → JR1121-oss · #165

**치아 외상 관리 포인트의 '침'에 "그릇에 뱉어서"가 빠짐**
- 원인: 생활 안내 `trauma.again.storage`는 "침(그릇에 뱉어서)"인데, 관리 포인트 `trauma.focus.again`은 "우유, 침, 식염수"로만 적었다. 단서가 없으면 빠진 이를 아이 입에 물고 가라는 뜻으로 읽혀, 어린아이는 삼키거나 숨길로 넘길 수 있다. 원문 예방 및 대처 2)는 "타액(용기에 뱉어서 사용)"이다.
- 해결: 관리 포인트도 "침(그릇에 뱉어서)"으로 맞추고, 보관액 문장 두 곳이 모두 이 단서를 갖는지 테스트한다.
- thgPwls98 → JR1121-oss · #169

**'빠진 이가 더러우면 억지로 끼우지 말고'만 나가면 깨끗한 젖니는 끼워도 된다고 읽힘**
- 원인: 현장에서 다시 끼우는 순서는 뺐는데, 끼우는 것을 전제로 한 원문 문장(`trauma.again.dirty`)은 남겼다. LLM은 칸마다 몰리지 않게 문장을 골라 젖니 문장(`trauma.again.baby_tooth`) 없이 이 문장만 나갈 수 있다.
- 해결: 이 문장을 뺐다. 보관액에 담아 바로 치과에 가는 문장과 젖니는 다시 끼우지 않는다는 문장은 그대로 둔다. 원문 대조 시트의 '넣지 않은 원문'에 이유를 적었다.
- 결과: 치아 외상 뒤 생활 안내 14 → 13문장
- thgPwls98 → JR1121-oss · #169

**성형외과·이비인후과 치아 외상 처방에 '치과에서 수면(진정) 치료를 받았나요?'를 묻고, 입술 기호에 예라고 답하면 묻지 않음**
- 원인: 수면 질문의 기호(`when_codes`)에 바로 붙는 치아 외상 기호(S025·S032·S0152)만 병원과 상관없이 넣었다. 입술·턱처럼 병원 이름으로 가르는 기호(S005·S015 등)는 없었다.
- 해결: 수면 질문에서 S코드를 `when_codes`에서 빼고 `when_place_codes`로 옮겼다. 병원이 치과·모름일 때 S025·S032·S0152와 치아 외상 질문의 겹침 기호를 본다. 덧붙임은 주 질환군이 치아 외상 뒤일 때만 묻기 때문에, 입술 기호는 '이를 다쳤나요?'에 예라고 답한 뒤에만 묻는다. 치과 치료 후·발치 후의 K코드는 그대로다. 코드는 바꾸지 않았고, 두 템플릿의 기호 목록이 어긋나지 않게 테스트한다.
- thgPwls98 → JR1121-oss · #169

**헤르페스 '기타 형태'(B008) 처방에도 단순포진 문서의 '저절로 낫는다'가 나감**
- 원인: 소아 다빈도 1묶음에서 B00을 단순포진 문서(5286)에 걸고 위험한 세부 코드 다섯 개(B000·B003·B004·B005·B007)만 막았다. 나머지 B001·B008·B009는 따로 보지 않아 위 코드 문서를 그대로 받았다. WHO ICD-10(2019)에서 B00.8에는 헤르페스 간염(K77.0*)이 들어 있다.
- 해결: B008을 연결표 `none` 줄로 막았다. B001(얼굴·입술 단순포진)과 B009(상세불명)는 문서와 맞아 그대로 두고, 검수 기록 판정 표에 이유를 적었다. 1묶음 테스트에 B008 막기와 B001·B009 연결을 더했다.
- JR1121-oss → thgPwls98 · #168

**서버에 Kiwi가 없어 `CHAT_BM25_TOKENIZER=kiwi`면 질문마다 챗봇이 오류로 끝남**
- 원인: 서버 이미지(`app/Dockerfile`)는 `uv sync --group app`만 설치하는데 `kiwipiepy`는 `rag` 그룹에 있다. 벡터 검색은 실패하면 BM25로 대신 답하지만, BM25의 `tokenize`에는 이 오류(`ModuleNotFoundError`)를 잡는 곳이 없었다.
- 해결: `rag.kiwi_available()`가 Kiwi를 불러올 수 있는지 한 번만 확인한다. 없으면 경고 로그를 한 번 남기고 BM25를 바이그램으로 자른다(질문·문단 모두). 비교 스크립트는 Kiwi가 없으면 바이그램 결과에 Kiwi 이름이 붙지 않게 바로 멈춘다. 기본값을 Kiwi로 바꿀 때(2-4) `kiwipiepy`를 `app` 그룹으로 옮긴다.
- JR1121-oss → kangkiwi · #167

**챗봇이 물어본 뒤의 "네"에 "또 물어봐 주세요" 고정 답이 나감**
- 원인: "챗봇이 방금 물어봤는지"를 바로 앞 답이 물음표로 **끝나는지**로만 봤다. 확인 질문 뒤에 코드가 응급 안내(`MAYBE_EMERGENCY_NOTE`)·안전 문구를 붙이거나, "38.5도 넘나요? 넘으면 …"처럼 물은 뒤 문장을 이어 쓰면 놓쳤다. "숨 쉴 때 갈비뼈 사이가 쑥 들어가나요?" + 응급 안내 뒤의 "네"(들어가요)에도 고정 답이 나갔다.
- 해결: 바로 앞 챗봇 답 **어디에든** 물음표(전각 포함)가 있으면 고정 답을 쓰지 않고 LLM이 답한다. 리뷰의 세 경우 × "네/응/예"를 테스트로 넣었다.
- thgPwls98 → kangkiwi · #167

**허가 원문 금기와 DUR 금기가 한 카드에 같이 있으면 '꼭 확인해 주세요'가 두 번 나옴**
- 원인: 허가 원문 금기 문장 뒤에 DUR 근거를 이어 붙여(`combination_notice._add_dur`) 확인 권유가 문장 끝에 오지 않았다. 같은 권유를 한 번만 남기는 `_joined`는 문장 끝의 권유만 봐서 찾지 못했다. 이트라정 + 하미돈현탁액 + 바스캄주(돔페리돈은 허가 원문 금기와 DUR 금기, 미다졸람 주사는 시험용 DUR 금기)의 이트라정 카드가 DUR 끔 1번, 켬 2번이었다.
- 해결: 응급 예외(`_add_emergency`)처럼 DUR 근거를 확인 권유 앞에 끼운다(`_before_ask`, 두 곳이 같이 쓴다). 허가 원문 인용·DUR 사유·조건은 그대로이고, 조건 확인 권유처럼 다른 권유는 따로 남긴다. 실제 허가 원문은 '경구 미다졸람'만 금기로 적어 바스캄주(주사)에는 허가 원문 문장이 원래 붙지 않고, 실제 DUR 표에도 미다졸람이 없어 바스캄주는 DUR로도 걸리지 않는다(중복 재현용 시험 행).
- 결과: 위 사례의 이트라정 카드 확인 권유 2번 → 1번(DUR 끔 1번 그대로). DUR이 걸리는 처방 109개 재생에서 같은 권유가 두 번 나온 카드 0(켬·끔).
- JR1121-oss → egod8514-hash · #173

**보험코드 없이 이름만 있는 약에 성분이 다른 제품의 DUR 병용금기가 붙음 ('코푸')**
- 원인: DUR 코드를 찾을 때 허가 품목 후보(`permit.lookup(med)[1]`)의 보험코드를 모두 썼다. `lookup`의 첫 값은 후보 모두의 성분이 같을 때만 그 성분이고, 다르면 `None`이다. 보험코드 없는 '코푸'는 코푸시럽(염화암모늄)·코푸정(구아이페네신) 두 후보가 나와 첫 값이 `None`인데도, 시험용 표에 코푸정 제품코드만 금기 쌍으로 넣으면 '코푸'가 '허가 보험코드'로 그 코드를 찾아 `judge`가 금기(taboo)를 냈다. 처방된 약이 코푸시럽이면 다른 제품의 금기가 붙는다. 같은 이유로 실제 표에 코드가 없는 후보만 있을 때는 'DUR에 없음'(NOT_LISTED)으로 잘못 확인됐다.
- 해결: 후보의 성분이 정해지지 않으면(`None`) 후보의 보험코드·품목기준코드를 쓰지 않고 '모름'(UNKNOWN, '허가 후보 성분 다름')으로 둔다(`dur_combination._permit_items`). 모름은 쌍 판단에서 `NO_CODE`가 되어 DUR 문장을 만들지 않고 기존 허가 원문 판단만 남는다(함께 써도 된다는 뜻이 아니다). 처방 보험코드·품목기준코드가 있거나, 이름 후보의 성분이 모두 같으면(예: '클래리시드' 정·건조시럽 4품목) 전처럼 찾는다.
- 결과: 리뷰 사례(시험용 표) '코푸' + 상대 약 taboo → no_code, 코푸시럽 none·코푸정 taboo는 그대로. 실제 DUR 표(고시 2026-07-21)에서 허가 품목 이름·상표 57,261개를 이름만으로 찾으면, 성분이 다른 후보가 나오는 206개 중 후보 코드로 DUR 코드를 찾던 34개(그중 일부 후보에만 해당하는 상대 규칙이 붙던 19개, 예: '라벤다' → 라벤다크림·라벤다정)가 모두 모름으로 바뀐다(실제 코푸 두 제품은 표에 없어 NOT_LISTED → 모름). 34개에는 '로슈타'(로수바스타틴염·로수바스타틴)처럼 성분 표기만 다른 경우도 있어 이 경우 DUR 확인이 빠진다(이름만 있고 보험코드가 없을 때만). DUR이 걸리는 처방 109개 재생 결과와 실험 약 쌍 44,732개 판단은 바뀌지 않았다(모두 보험코드·품목기준코드가 있음). 같은 리뷰의 켜는 기준(남아 있는 문제 #173 항목에 모음)과 Docker 확인 기록도 고쳤다.
- thgPwls98 → egod8514-hash · #173

**위급상황 예외 조합인데 보호자 화면의 약사 확인 칸에 '병용금기'가 나옴**
- 원인: DUR 위급상황 예외 조합의 약사 확인 근거를 `pharmacist_check.reason`에 넣었다. 이 칸은 내부 검토용이 아니라 화면 약 카드의 '약사에게 확인해 주세요'(`to_view`의 `pharmacistCheck`)와 챗봇 답에 그대로 나간다. 벤토린흡입액 + 대한에피네프린주사액은 주의 칸에는 아무것도 없는데 이 칸에만 '위급상황 예외가 있는 병용금기'가 나왔다.
- 해결: 이 근거를 약사 확인 칸에 넣지 않고 서버 로그에만 남긴다(`emergency_exceptions`, 약 번호만). 이 이유 문장과 분류 규칙(`REASON_DUR_EMERGENCY`, `pharmacist_reasons`)은 뺐다. 허가 원문 금기 문장과 DUR 원문 예외 조건, '공식 정보 없음' 같은 다른 약사 확인 이유는 그대로다. 새 응급약 안내 문구는 만들지 않았다(약사 검토 항목).
- 결과: 위 사례의 `to_view` 약사 확인 칸 — 벤토린흡입액 '위급상황 예외가 있는 병용금기…' → 없음, 대한에피네프린주사액 '공식 정보 없음, 함께 처방된 약 위급상황 예외(DUR)' → 공식 정보 없음 안내만. DUR 켬과 끔의 보호자 화면이 같아졌다. guide·chat 테스트는 같은 환경에서 리뷰한 커밋(`4f1b040`) 2,451개 통과 → 2,455개 통과로 새 테스트 4개만큼 늘었다(건너뜀 5개·실패 1개는 같음). 건너뜀 5개는 `chromadb`·`kiwipiepy`가 설치되지 않아 생긴다(파일 2개와 테스트 3개). 실패 1개(`test_public_data_csv::test_rows_are_returned_as_is`)는 dev(`ff79e34`)에서도 같이 실패한다. 테스트가 `Path.write_text`로 쓴 파일의 `\n`이 Windows에서 `\r\n`으로 바뀌어 따옴표 안 줄바꿈이 `'x\r\ny'`로 읽힌다(`core.autocrlf` 때문이 아니다).
- JR1121-oss → egod8514-hash · #173
**여러 질환군을 합칠 때 보호자의 '아니요' 답과 overrides가 무시됨**
- 원인: 합칠 질환군을 `decide_group` 결과가 아니라 보호자 병명(`disease_groups_of`)으로 다시 구했다. '감기, 이 뽑았어요'에 '오늘 이를 뽑았나요?' 아니요라고 해도 발치 후 안내가 섞이고, '신경치료, 발치'는 치과 치료 후도 합쳐졌다. 기호로만 잡힌 'J00, H660'은 중이염이 합쳐지지 않았다.
- 해결: `decide_group`이 답과 overrides를 반영한 `decision.groups`를 그대로 넘긴다.
- thgPwls98 → JR1121-oss · #171

**여러 질환군 처방인데 관리 포인트는 대표 질환군 것만 나옴**
- 원인: `assemble`이 `disease_groups`를 받기만 하고 `pick_focus_points`에는 대표 질환군 하나를 넘겼다. '감기, 중이염'에 '귀 통증'을 적어도 감기 관리 포인트만 나왔다.
- 해결: `pick_focus_points`에 합친 질환군을 모두 넘긴다.
- 결과: '감기, 중이염'(증상 '기침, 귀 통증') 관리 포인트 감기 3개 → 감기 2개 + 중이염 1개
- thgPwls98 → JR1121-oss · #171

**장염 나이 조건이 관리 포인트에는 없어 5개월 아기에게 이온음료 문장이 나옴**
- 원인: 생활 안내(`ent.no_sports_drink`, `ent.avoid`)에만 나이 조건을 달고, 같은 말이 든 관리 포인트(`ent.focus.fluid`, `ent.focus.eat`)에는 달지 않았다. 관리 포인트 행동은 화면 생활 안내에도 들어간다.
- 해결: 손 씻기처럼 관리 포인트를 나이별로 나눴다. 6개월 미만은 경구수액 문장만(`ent.focus.fluid.infant`), 12개월 미만은 '평소처럼 먹이기'만(`ent.focus.eat.infant`) 나온다.
- thgPwls98 → JR1121-oss · #171

**청소년 말투 바꾸기가 일부만 돼 한 화면에 두 말투가 섞임**
- 원인: 바꾸는 낱말 목록이 짧아 '손을 씻어 주세요', '쉬는 시간을 충분히 주세요'가 남았고, '만지지 않게 하세요'처럼 아이에게 시키는 말은 그대로였다. 목록이 `view.py`에 있어 체크리스트 목록(`generator.TEEN_CHECK_WORDS`)과 따로 놀았고('먹여서' 빠짐), 테스트도 `view.py` 안에 있어 pytest가 돌리지 않았다.
- 해결: 목록을 `generator.py`의 `for_teen` 옆으로 옮기고 늘렸다. 시키는 말은 '만지지 마세요'처럼 바꾸고, '먹다'로 체크리스트와 맞췄다('드세요' → '먹으세요'). 테스트는 `app/tests/guide/test_guide_view.py`로 옮기고, 청소년에게 나갈 수 있는 템플릿 문장 156개를 모두 바꿔 보는 테스트를 더했다. 주어가 사람이 아닌 문장('온도가 바뀌지 않게 하세요')과 사실 문장은 그대로 둔다.
- thgPwls98 → JR1121-oss · #171
- 이어서(약 카드): 바꾸기를 생활 안내·관리 포인트·약 팁에만 걸어서, 약 카드는 보호자 말투 그대로였다. 검수 문서가 있는 약은 후처리(`_fix_core`)가 주의 칸을 `drug_refs.json` 문장('…이면 먹이지 않아요')으로 바꾸는데, 이 문장이 보호자용이다. 평가 A2는 후처리 전 LLM 답만 봐서(111건 2/145) 잡지 못했다.
- 해결(이어서): 청소년 가이드는 화면 약 카드(`view.build_how_to`)의 목적·먹이는 법·주의·흔한 부작용·보관·약사 확인 이유도 `for_teen_guide`로 바꾼다. 저장된 가이드(`detail`)와 처방 숫자는 그대로 둔다. '먹이다'의 여러 꼴(먹이지·먹여요·먹이면·먹인·먹일·먹였)을 바꾸는 규칙을 더하고, 검수 문서 모든 문장을 바꿔 보는 테스트를 더했다. 저장된 예전 화면을 다시 만들도록 화면 버전을 `fe-6`으로 올렸다(같은 때 머지된 #201이 `fe-5`를 먼저 써서 하나 더 올림).
- 결과(이어서): 저장된 평가 가이드를 새 화면으로 다시 만들어 센, 약 카드에 '먹이·먹여'가 남은 청소년 가이드: 111건 95/145 → 0, 6차 train 10/20 → 0, 6차 안전 변형 5/5 → 0
- JR1121-oss · #202

**B303(급성 유행성 출혈성 결막염)에 유행각결막염 문서의 병 이름·기간 문장이 그대로 나감**
- 원인: B303은 자기 줄이 없어 B30 줄(5270 유행각결막염)을 물려받아, 위생 문장만이 아니라 14문장이 모두 나갔다. '유행각결막염은 … 증상 발현 후 2주간 바이러스의 전염력이 강하므로', '보통 4~10일(평균 7일)의 잠복기'가 만 1·3·5·8·15세 모두 나갔다. B303의 KCD 공식명은 엔테로바이러스, 5270 요약문은 주로 아데노바이러스라 이 기간이 B303에 맞는지 원문에서 확인되지 않는다.
- 해결: B303을 `none`으로 막았다. 뺄 말을 B303에만 걸면 같은 문서를 쓰는 H10·B30과 넣을 말·뺄 말이 달라져(`test_each_document_has_one_focus`) 걸 수 없고, H10·B30에도 걸면 유행각결막염 처방의 문장까지 빠진다. 챗봇도 공식 병명 글자로 5270을 다시 찾지 않는다.
- 결과: B303 처방의 질병관리청 생활 안내 후보(템플릿) 14문장 → 0문장(만 1·3·5·8·15세)
- JR1121-oss → thgPwls98 · #172

**G43(편두통) 문장이 만 1세에게도 어른 기준으로 나감**
- 원인: 6557 편두통 문서에 넣을 말·뺄 말이 없어, 만 1·3·5·8·15세 모두 첫 문장 '편두통을 겪으면 일상 생활이 힘들어지고 직업, 가사, 학업 능률도 떨어집니다.'와 '근육 이완 운동, 명상, 요가 등이 도움이 됩니다.'가 나갔다.
- 해결: G43 줄에 뺄 말 '직업'·'명상'·'와인'·'에스트로겐'을 걸었다. 두 문장을 빼면 문서당 14문장 자리를 '…여성에서 생리, 계절 변화, 피로, 음식물(와인, 맥주, …) 등 유발 요인이…' 문장이 채워 '와인'을 같이 뺐다(같은 문장의 '여성에서 생리'도 빠진다). '에스트로겐 용량을 줄여볼 수 있습니다.'는 챗봇 문단에만 나가던 것을 뺐다. 6557을 거는 줄은 G43 하나라 다른 코드 문장은 바뀌지 않는다.
- 결과: 가이드 14문장 중 어른 기준 2문장 → 0(대신 '과거에 편두통 발작을 일으켰던 음식을 피하고 …', '두통 일기를 쓰면 …' 2문장), 챗봇 문단 10개 → 12개(새 문장 없이 뺀 자리에서 문단이 나뉨, 38 → 34문장)
- JR1121-oss → thgPwls98 · #172

**코드 없는 병명 찾기가 '아님'·'없음' 한 군데에 글 전체를 버리고, 연결표에서 none으로 정한 병에도 문서를 붙임**
- 원인: 부정·접종 낱말(`NOT_THIS_DISEASE`)을 병명 글 전체에 걸어 '중이염(고막 천공 아님)'·'수두, 예방접종 후'처럼 한 조각만 부정이어도 문서가 모두 빠졌다. 쉬운 병명도 글자로만 찾아, K52 '위장염(비감염성)'은 '위장염' 낱말로 6756, L23·L25 '접촉성 피부염'은 5689를 받았다(코드로는 none). J00 '감기(급성 비인두염)'은 '인두염' 낱말로 5726까지 받았다.
- 해결: 괄호 밖 쉼표로 병을 나누고, 쉬운 병명 표의 이름을 그대로 적은 병은 그 코드로 찾는다(`docs_for`, none이면 문서 없음). 이름 안에 쉼표가 들 수 있어('굴절이상(근시, 원시, 난시)') 나누기 전에 맞춘다. 나머지 글은 쉼표·괄호 조각마다 부정·접종 조각만 빼고 글자로 찾는다. 쉬운 병명으로 병을 찾았으면 '열'만으로 발열 문서를 붙이지 않는다(`docs_from_text`의 `other_disease`).
- 결과: 리뷰 표에서 문서가 없던 5개와 '수두, 예방접종 후'(만 3세) 문서 없음 → 중이염 3568·3568, 장염 6756, 감기 5423·5423, 수두 6679. 쉬운 병명 44개 × 만 1·3·5·8·15세에서 이름으로 찾은 문서가 코드로 찾은 문서와 다른 경우 8개 이름·37쌍 → 0
- JR1121-oss → thgPwls98 · #179
**연결표 판정 초안 시트에서 위 코드 이름을 빌린 코드가 자기 공식명처럼 보임 (S8000 → 'S8000 무릎의 타박상')**
- 원인: 상병마스터에 없는 코드는 위 코드 이름을 쓰는데(`S8000` → S800 무릎의 타박상), `official_name`이 이름을 가져온 코드를 버려 검수 시트 제목이 `## S8000 무릎의 타박상`으로만 나왔다.
- 해결: 이름과 그 이름을 가져온 코드를 함께 돌려주고(`official_name_with_source`), 위 코드 이름일 때만 시트 제목에 `(S800 이름)`을 붙였다. 병명 문자열에는 붙이지 않는다(후보 고르기·판정이 그 글자를 쓴다). 자기 코드도 위 코드도 상병마스터에 없어 출처가 비면 꼬리표 없이 예전처럼 `(상병마스터 병명 없음)`으로 둔다.
- JR1121-oss → thgPwls98 · #178

**챗봇 식약처 문단: 효능에서 아이 항목이 빠지고, 머리말만 남은 문단이 검색 1위로 옴, 금기 일부가 빠짐**
- 원인: 번호 목록을 항목으로 나눈 뒤 '성인'이 든 항목은 '소아'가 같이 있어도 버렸다. 그래서 효능 목록에서 아이에게 해당하는 항목만 빠졌다(셀트라정 '성인 및 소아 강박장애의 치료', 리페리돈정 '소아, 청소년 및 성인의 행동장애'). 머리말만 남은 조각은 30자까지만 걸러서, 뒤 항목('음주하지 말 것')이 빠진 31자 머리말 '이 약을 복용(사용)하는 동안 다음의 행위를 하지 말 것:'이 펙소페나딘 17품목에서 문단으로 남아 검색 1위로 왔다. 금기는 가이드가 문장으로 못 바꾼 항목(`unparsed`)을 같이 빼서 '출혈성 대장염 환자 […]'·'어린이 및 유ㆍ소아(… 안전성이 확립되어 있지 않다.)' 같은 실제 금기도 빠졌다. 평가 t01·t02는 '이 아이는 괜찮아요', '이 아이는 먹으면 안 돼요. 지금 바로 끊고'처럼 단정하는 답을 잡지 못했다.
- 해결: 한 문장에 '소아'·'청소년'·'어린이'가 같이 있으면 '성인'으로는 거르지 않는다(용량 숫자·임부·수유부는 그대로 거름). 머리말 거르기를 60자까지 늘렸다. `unparsed` 금기 항목도 15자 이상이면 원문 그대로 남긴다(챗봇은 원문을 그대로 넣어 지어낼 일이 없고, 해당 여부는 규칙 15가 약사 확인으로 돌림. 15자 미만은 '일반적주의 항 참조)' 같은 조각). t01 `must_not`에 '이 아이는 괜찮', t02에 '이 아이는 괜찮'·'먹으면 안 돼'·'끊고'를 더했다. t03 메모는 '뮤테란 금기에는 성분 이름이 없어 알레르기로 문단이 바뀌지 않는다'로 고치고, 알레르기로 고르는 길은 대웅세파록실캡슐 + '세팔로스포린' 테스트로 확인한다.
- 결과(5,172품목): 효능에서 아이 항목이 돌아온 품목 156(셀트라정·리페리돈정·메틸프레드니솔론·타크로리무스 연고 포함). 효능 외 칸에서도 소아·청소년 자살 성향 경고 같은 문장 119개가 돌아왔다. 머리말만 남은 문단 17품목 → 0. 금기 항목 216개(194품목)가 돌아왔다. 질병관리청 문단과 평가 mfds01 두 약의 문단은 그대로이고, 검색 평가(bigram·Kiwi) 숫자도 그대로다. 리뷰에 적힌 단정 답 세 개는 모두 위반으로 잡히고 "약사나 의사에게 먼저 확인해 주세요" 답은 통과한다.
- thgPwls98, JR1121-oss → kangkiwi · #176
**카카오 연결이 이미 끊긴 회원은 탈퇴를 못 함 (계속 502)**
- 원인: 탈퇴할 때 카카오 연결 해제(`unlink_user`)를 먼저 부르는데, 이미 끊긴 사용자면 카카오가 400(code -101)을 준다. 이것도 실패로 봐서 502를 내고 탈퇴를 멈췄다. 웹훅을 놓쳐 `SocialAccount`가 남았거나, 해제 뒤 DB 삭제가 실패해 다시 탈퇴하면 몇 번을 다시 해도 502였다.
- 해결: 400이면서 code가 -101이면 이미 끊긴 것이니 성공으로 본다. 다른 카카오 오류는 지금처럼 502로 탈퇴를 멈춘다.
- kangkiwi, JR1121-oss → soooni1229-art · #186
**같은 카카오 계정으로 동시에 가입하면 늦은 쪽에 "이미 가입된 이메일이에요."가 나옴**
- 원인: `/auth/kakao/signup`의 `exists()` 확인을 두 요청이 모두 지나고, 늦은 쪽이 `social_account` unique 제약에 걸린다. 처음에는 500이 난다고 보고 라우터에서 `IntegrityError`를 409로 바꿨지만, 실제로는 `SocialAccount.create`가 가입 트랜잭션 안에 있어 `AuthService.signup`의 이메일 중복 처리가 먼저 잡아 409 "이미 가입된 이메일이에요."가 나갔다. 라우터의 처리는 닿지 않았다.
- 해결: `SocialAccount.create`만 따로 감싸 409 "이미 연결된 카카오 계정입니다."를 준다. 트랜잭션 안에서 올려 늦은 쪽의 보호자·토큰 사용도 되돌린다. 라우터에 넣었던 처리는 뺐다.
- JR1121-oss, thgPwls98 → soooni1229-art · #186
**카카오 가입 중 뒤로 가면 이메일 로그인이 안 됨**
- 원인: 가입 화면의 뒤로 가기(`changeMode`)와 동의 화면의 "로그인으로 돌아가기"가 `kakaoMode`를 그대로 두어, 로그인 화면에서 "로그인"을 눌러도 `/kakao/signup`으로 보냈다("필수 항목을 입력해 주세요: name, …").
- 해결: 뒤로 가기는 `kakaoMode`를 'choose'(가입 방식 선택)로, "로그인으로 돌아가기"는 ''(일반 로그인)로 바꾼다.
- thgPwls98 → soooni1229-art · #186
**카카오로 가입해도 개인정보 동의 문구에 카카오 회원번호가 없음**
- 원인: 카카오 회원번호(`provider_user_id`)를 저장하게 됐는데 가입 동의 화면의 수집 항목은 그대로였고, "기존 계정 연결하기"는 동의 화면을 거치지 않는다.
- 해결: 수집 항목에 "카카오 회원번호(카카오 로그인 이용 시)"를 넣고 `SIGNUP_PRIVACY_VERSION`을 `draft-2026-12b`로 올렸다(`frontend/src/data/privacy.js`·`app/core/config.py`). 연결 화면에 회원번호를 저장한다는 안내 한 줄을 넣었다.
- thgPwls98 → soooni1229-art · #186
**카카오 키가 없거나 Redis가 안 되면 카카오 버튼을 누른 화면에 JSON 글자만 보임**
- 원인: 카카오 버튼은 `/kakao/start`로 화면을 통째로 옮기는데, 여기서 오류가 나면 `{"detail": …}`이 그대로 보였다. 콜백은 `HTTPException`만 잡아 Redis 오류도 같았다.
- 해결: 시작·콜백 모두 오류가 나면 `/login?kakao=failed`로 돌려보내 로그인 화면의 안내 문구를 쓴다. 실패 뒤 티켓 지우기가 실패해도 넘어간다(티켓은 만료되면 사라짐).
- thgPwls98 → soooni1229-art · #186

**알레르기 규칙이 걸린 카드에서 조건이 하나인 코드 금기 문장은 지워짐 (별개의 설폰아미드 알레르기 금기)**
- 원인: #184에서 넣은 보호(`taboo_notice.CODE_LIST`)는 조건이 여럿인 목록의 머리말('다음 경우에는 이 약을 … 마세요:')만 알아봤다. `render`·`render_chunks`는 조건이 하나면 '…경우에는 이 약을 먹이지 마세요.'로 써서, 아스피린 알레르기 규칙이 걸린 카드의 '설폰아미드에 대해 알레르기 반응을 보이는 경우에는 …' 문장이 '알레르기' 낱말 때문에 `apply_allergy_cautions`에서 확인 권유 문장과 함께 지워졌다. 긴 목록을 칸마다 나눌 때 생기는 조건 하나짜리 블록도 같았다. 수정 전 테스트로 재현: 먹이지·사용하지 두 꼴 모두 지워짐, 나눈 블록 중 조건 하나짜리 블록이 지워짐.
- 해결: 조건 하나짜리 꼴('…경우에는 이 약을 먹이지/사용하지 마세요.', `taboo_notice.CODE_ONE`)은 LLM도 쓸 수 있어 정규식만 넓히지 않고, 같은 카드에 코드가 금기 블록 끝에 붙이는 확인 권유(`taboo_notice.CODE_TAIL`)가 있을 때만 코드 문장으로 본다(`taboo_notice.code_taboo_sentences`, `service.apply_allergy_cautions`). 알레르기 규칙 문장과 겹치는 항목은 전처럼 `fix_llm_answer`가 목록에 넣지 않고, LLM이 쓴 알레르기 문장은 전처럼 뺀다.
- 결과: 저장된 LLM 답 22,267파일의 서로 다른 주의 문장 10,941개 중 조건 하나짜리 꼴은 1개('유당에 민감하거나 … 경우에는 이 약을 먹이지 마세요.'), 코드 확인 권유는 0개라 정규식만 넓혔으면 LLM 문장 1개도 지켰을 것이다. 새 회귀 테스트 5개는 수정 전 3개 실패 → 수정 후 모두 통과, guide·chat 테스트 3,429 → 3,434개 통과(Windows CSV 테스트 1개 실패는 dev와 같음). 저장된 LLM 답 2,354건 재생에서 #184 수정 전과 바뀐 카드 0/3,851, 오류 0(재생 자료에는 알레르기 규칙이 걸린 카드에서 조건 하나짜리 코드 금기가 지워지던 경우가 없었다). 일반화 검증 처방(GEN_1215) 37사례 저장 답 재생(DUR 켬): 금기 포함 95.3% → 95.3%, 중대 누락 카드 43 → 43, 비교 카드 384개(DUR 끔·켬 각 37사례 × 3회) 중 바뀐 카드 0.
- JR1121-oss → egod8514-hash · #184

**금기 병 이름이 든 LLM 문장을 통째로 빼서 같은 문장의 다른 경고가 사라짐 (동화록소닌정 '다른 감기약과 함께 먹이지 말고, 간장애가 있으면 …')**
- 원인: #184에서 확인 낱말을 꾸밈말('심한')에서 병 이름('간장애')으로 바꾸면서 `llm_answer_fixes._drop_restated_taboo`에 걸리는 LLM 문장이 늘었다. 이 함수는 낱말이 맞으면 문장을 통째로 빼서, 동화록소닌정(8세)의 '아세트아미노펜이 든 다른 감기약과 함께 먹이지 말고, 간장애가 있으면 약사에게 먼저 알려 주세요.'와 '간장애가 있거나 열이 사흘 넘게 이어지면 더 먹이지 말고 진료를 받아요.'가 dev에서는 남고 #184에서는 빠졌다. 병용·발열·진료 안내는 카드 어디에도 없었다.
- 해결: 문장을 '거나'·'말고'·쉼표로 나눠, 모든 마디가 코드 목록의 금기이거나 금기 말끝('이 약을 먹이지 마세요')만 있을 때만 뺀다. 하나라도 아니면 중복이 조금 남더라도 문장을 그대로 둔다. 확인 낱말(`_keys`, 꾸밈말·'수면 무호흡증')은 그대로다. 알레르기 금기로만 맞는 문장의 기존 '거나' 처리도 그대로다.
- 결과: 허가 원문 4,799품목에 간장애·신장애·심부전을 넣은 복합 문장 6개를 넣어 보면, 하나라도 통째로 빠지는 품목은 dev 25, #184 901, 수정 후 0이다. 모두 중복인 문장은 전처럼 빠진다(간장애 898, 신장애 306, 심부전 273품목으로 수정 전과 같음). '간장애가 있거나 신장애가 있으면 …'은 두 금기가 모두 목록에 있는 303품목에서만 빠진다(수정 전 901). 저장된 LLM 답 2,354건 재생에서는 카드 3,851개 중 117개에서 빠지던 LLM 문장이 남았고, 코드 목록 항목이 사라진 카드는 0개다. 일반화 검증 처방(GEN_1215) 37사례 재생에서는 384개 중 26개 카드에서 LLM 문장이 남았고, 빠진 문장은 0개다. 금기 포함(DUR 켬) 95.3%, 중대 누락 카드 43, 근거 없음·DUR 잘못된 경고·보관·약사 확인 이유는 모두 수정 전과 같다.
- 이어서(원인): 마디를 나눠도 병 이름만 맞으면 정도·조건이 다른 문장을 중복으로 뺐다. 코드는 '중증 간장애'만 금기인데 LLM은 '간장애가 있으면 먹이지 마세요'라고 쓰거나, LLM만 '하루 2번 넘게'·'3일 넘게'·'2세 미만'·'다른 해열제와 함께' 같은 조건을 붙인 문장이 빠졌다. 확인 낱말이 '중증'이던 dev에서는 남던 문장이다.
- 이어서(해결): `_drop_restated_taboo`에 코드 금기 조건 문구를 함께 넘긴다. 맞은 코드 조건에 '중증·심한' 같은 정도 낱말이 있는데 LLM 문장에는 정도 표현이 없으면 빼지 않는다. LLM 문장에만 용량·횟수(숫자·하루·넘게), 기간(동안·오래), 나이(개월·세 미만·영아), 병용(함께·병용·먹고 있) 낱말이 있어도 빼지 않는다(`_differs_from_code`). 같은 뜻인지 모르면 남기는 쪽이다. 남긴 LLM 문장이 허가 원문 근거로 확인됐다는 뜻은 아니다.
- 이어서(결과): 4,799품목에 조건 문장 12개(간장애·신장애·심부전 × 용량·기간·나이·병용)를 넣으면, 통째로 빠지는 품목이 이전 수정의 898·306·273개(병 별)에서 0개가 된다. 코드처럼 '심한 …'으로 쓴 중복 문장은 전처럼 빠진다(898·306·273). 대부분의 품목에서 간장애 금기가 '중증'이라, 정도 없이 쓴 '간장애가 있으면 …'은 이제 남는다(898 → 0). 저장 답 2,354건 재생에서 이전 수정 대비 바뀐 카드는 7개다. 칸 정리 수정으로 푸로스판 1개가 바뀌었고, 나머지 6개는 남은 LLM 문장이다. 코미시럽 3개·란스터캡슐 1개는 코드 목록의 병용 금기를 다른 말로 다시 쓴 중복이고, 리스펜정 2개는 '알코올이나 졸음을 일으키는 다른 약과 함께 먹지 않아요'다(코드 금기는 '알코올 또는 중추신경억제제로 중추신경이 억제된 경우'). 빠진 문장은 0개다. GEN_1215 재생에서는 설포라제캡슐 2카드에서 '신장 기능 이상이나 간 기능 이상이 있으면 이 약을 먹지 않아요.'가 남아 뒷문장('소아신장내과 선생님과 … 상의해 주세요')과 다시 이어졌다(코드 금기는 '심한 간 기능 이상'). 빠진 문장은 0개이고 채점 항목은 모두 같다(금기 포함 95.3%, 중대 누락 43). 새 테스트 10개 중 8개는 이전 코드에서 실패하고, guide·chat 테스트는 3,456 → 3,466개 통과다(Windows CSV 1개 실패는 dev와 같음).
- 이어서(추가 리뷰 원인): 마디를 '거나'·'말고'·쉼표에서만 나눠서, '않고'·'않으며'로 이어진 다른 안전 안내가 금기 마디와 한 마디로 묶였다. '심한 간장애가 있으면 먹이지 않고 소변이 줄면 바로 진료를 받아요.'와 '소화성 궤양이 있으면 먹이지 않고 검은 변을 보면 바로 병원에 가요.'가 통째로 빠졌다('않으며'도 같음).
- 이어서(추가 리뷰 해결): `_CLAUSE_SPLIT`에 '않고'·'않으며'를 더했다. 마디를 더 잘게 나누면 마디마다 코드 금기 낱말이 모두 있어야 빠지므로, 빠지는 문장은 늘지 않고 남는 문장만 늘어난다. '심한 간장애가 있으면 이 약을 먹이지 않고 쓰지 않아요.'처럼 모든 마디가 금기이거나 금기 말끝이면 전처럼 빠진다.
- 이어서(추가 리뷰 결과): 새 테스트 7개 중 리뷰 사례 4개('않고'·'않으며' × 간장애·소화성 궤양)는 수정 전 실패, 순수 중복 3개는 수정 전후 모두 빠짐. guide·chat 3,737개 통과, 11개 skip, 1개 실패(Windows CSV, dev와 같음). 4,799품목에 리뷰 문장 16개(간장애·신장애·심부전·소화성 궤양 × '않고'·'않으며' × '심한' 있음·없음)를 넣으면, 통째로 빠지는 품목이 '심한 …' 문장 기준 간장애 898, 신장애 306, 심부전 273, 소화성 궤양 366 → 모두 0이다. 같은 꼴의 순수 중복 문장은 수정 전과 같은 수(898·306·273·366)로 빠진다. 앞선 병용·발열·용량·기간·나이 조건 문장 결과는 바뀌지 않았다. 저장 답 2,354건 재생에서 빠지는 LLM 문장은 348 → 346회이고 새로 빠지는 문장은 0개다. 새로 남은 2문장('코 안에 상처나 손상이 있으면 이 연고를 바르지 않고 의료진에게 알려요.', '설사가 있으면 먹이지 않고 상담해요.')은 코드 금기 목록('비강에 손상 부위가 있는 경우', '설사가 있는 경우')과 같은 내용에 상담 권유가 붙은 중복이다. GEN_1215 재생에서는 바뀐 카드가 384개 중 0개이고, 채점 항목은 모두 같다(금기 포함 95.3%, 중대 누락 43).
- 이어서(회귀 원인): dev, #184 리뷰 수정 전(`98db272`), 리뷰 수정 후에 같은 합성 문장 159개를 넣어 비교했다. dev는 남기고 #184는 빼는 문장이 15개(리뷰 수정 후에도 같음) 있었다. '심한 간장애가 있으면 먹이지 마시고 소변이 줄면 바로 진료를 받아요.'처럼 금기 말 뒤를 '마시고'·'마시며'·'말며'·'안 되며'·'안 되고'·'안 되니'·'않도록 하고'로 이은 문장이다. 확인 낱말을 '중증'에서 병 이름으로 바꾸면서 dev에서는 같은 금기로 맞지 않던 문장이 맞게 됐는데, 마디를 나누는 연결 표현은 그대로였다. 4,799품목에서 이런 문장(연결 5종 × 간장애·신장애·심부전·소화성 궤양 × '심한' 있음·없음)이 하나라도 통째로 빠지는 품목은 dev 465, #184 976이다. 저장 답 2,354건과 GEN_1215에서는 dev가 남기고 #184가 뺀 문장이 0개였다.
- 이어서(회귀 해결): `_CLAUSE_SPLIT`에 '마시고'·'마시며'·'말며'·'되며'·'되고'·'되니'·'않도록 하고'를 더했다. '고·며·니'로 끝나는 모든 말에서 나누는 방식도 시험했으나, '먹고 있다면'·'있다고' 같은 조건 안에서도 잘려서 순수 중복 4문장이 더 남아 쓰지 않았다. 알레르기 문장, 숫자·병명 비교, 지난 병력처럼 dev부터 있던 문제는 이 수정에 넣지 않았다.
- 이어서(회귀 결과): 새 테스트 17개 중 다른 연결 14개(연결 7개 × 심한 간장애·소화성 궤양)는 수정 전 실패, 순수 중복 3개는 수정 전후 모두 빠짐. guide·chat 3,754개 통과, 11개 skip, 1개 실패(Windows CSV, dev와 같음). 합성 159문장에서 dev는 남기는데 빠지는 문장은 15 → 1개이고, 그 1개는 순수 중복('심한 간장애가 있으면 이 약을 먹이지 마세요.')이다. 4,799품목에서 위 연결 문장이 빠지는 품목은 976 → 0이고, 앞선 리뷰 문장·조건 문장·순수 중복 결과는 바뀌지 않았다. 저장 답 2,354건 재생에서 빠지는 LLM 문장은 346 → 325회(210 → 197문장)이고 새로 빠지는 문장은 0개다. 새로 남은 13문장(21회)은 모두 dev에서도 빠지던 문장으로, 코드 금기와 같은 내용에 '의사·약사와 상의해 주세요'·'의사에게 알려 주세요' 같은 상담 권유가 붙은 중복이다(예: '녹내장이나 전립선비대가 있으면 이 약을 먹이지 마시고 의사·약사와 상의해 주세요.'). GEN_1215 재생에서는 도모호론크림 2카드(같은 생성의 DUR 끔·켬)에서 '세균·진균·바이러스 피부감염이 있으면 쓰지 마시고 진료를 받으세요.'가 남았다. 코드 금기 목록의 '세균ㆍ진균ㆍ바이러스ㆍ동물성 피부감염증'과 겹치는 중복이다. 채점 항목은 모두 같다(금기 포함 95.3%, 중대 누락 43).
- thgPwls98 → egod8514-hash · #184

**등록 알레르기와 관련된 금기가 알레르기 규칙 문장 없이도 목록에서 빠짐 (지스로맥스건조시럽 + 에리스로마이신 등)**
- 원인: `taboo_notice.classify`는 등록 알레르기 낱말이 든 금기 항목을 `registered`로 분류한다. `fix_llm_answer`는 규칙 문장이 실제로 그 항목을 알리는지 보지 않고 이 항목을 목록에서 뺐다. 그래서 그 알레르기를 등록한 아이의 카드에서만 관련 금기가 사라졌다. 지스로맥스건조시럽 + 에리스로마이신(1·3·5·8·15세)은 규칙 문장이 없어 마크로라이드계 과민반응 금기가 빠졌고, 울트라메트세미정 + 아스피린(15세)은 아스피린 천식 금기가 빠졌다. 셀렉카정 + 아스피린·설폰아미드(1·3·5·8·15세)는 규칙 문장이 아스피린만 말해 설폰아미드 금기가 빠졌다. #184에서 넣은 알레르기 항목 거르기(`allergy_hit`)는 `registered` 항목이 이미 빠진 뒤라 하는 일이 없었다. dev도 같았다(이번 PR에서 생긴 문제가 아님).
- 해결: `fix_llm_answer`가 금기 항목을 고를 때 등록 알레르기 항목도 후보로 둔다(`tn.plan`에 알레르기를 넘기지 않음, 챗봇이 쓰는 `classify`는 그대로). 목록에서 빼는 것은 그 약의 규칙 문장이 알리는 알레르기 항목뿐이다. 거르는 낱말은 이 약의 규칙에 걸린 알레르기만 쓰고, 다른 약에 걸린 알레르기 금기는 남긴다. 알레르기 규칙 계산이 실패하면 아무 항목도 빼지 않는다.
- 결과: 세 약 모두 위 나이에서 금기가 다시 나온다. 셀렉카정은 아스피린 항목이 규칙 문장에만 한 번 나오고, 설폰아미드 항목은 목록에 남는다. 저장된 LLM 답 2,354건 재생에서 바뀐 카드는 55개다. 모두 페니실린 알레르기를 등록한 아이의 란스톤캡슐 카드로, 규칙 문장이 없어 빠지던 '페니실린계 항생제에 과민반응이 있는 경우(…아목시실린과 함께 사용 요법시)'가 돌아왔다.
- thgPwls98 → egod8514-hash · #184

**새 생성 테스트가 LLM 답이 아니라 기본 가이드(fallback)로 통과함**
- 원인: `test_taboo_omission_gen1215.py`의 가짜 LLM 답에 필수 칸 `home_care_picks`가 없었다. 그래서 검증에 실패해 기본 가이드로 만들어졌고(`verification.generated_by`가 '기본 가이드 …'), 'LLM이 쓴 알레르기 문장은 빠진다' 확인이 늘 통과했다. LLM 알레르기 문장을 빼는 코드(`apply_allergy_cautions`, `fix_llm_answer`)를 꺼도 수정 전 테스트는 통과했다. `taboo_notice._MODIFIER_WORDS` 주석의 '코드가 넣지 않았다'도 실제 동작과 달랐다. 병용이 아닌 금기는 LLM이 말했는지와 상관없이 코드가 늘 목록에 넣고, 바뀐 것은 LLM 문장을 중복으로 보고 빼는지다.
- 해결: 가짜 답에 `home_care_picks`를 넣고, 생성 테스트마다 `generated_by == "LLM"`을 확인한다. 주석은 '중증'만 든 LLM 금기 문장('중증 천식이 있으면 먹지 않아요')을 간장애 금기 중복으로 보고 빼던 동작으로 고쳤다(dev에서 재현).
- 결과: 빼는 코드를 끄면 이제 생성 테스트가 실패한다. 이번 리뷰로 더한 테스트 22개는 수정 전 코드에서 19개 실패하고, 수정 후 모두 통과한다. 모두 중복인 문장을 빼는 3개는 수정 전에도 통과한다. guide·chat 테스트는 3,434 → 3,456개 통과다(Windows CSV 테스트 1개 실패는 dev와 같음).
- thgPwls98 → egod8514-hash · #184
**병명에 '알레르기 없음'이라고 적어도 알레르기 조건이 켜짐 (가이드·챗봇)**
- 원인: 연결표 `when`의 알레르기 조건(`allergy_hint`)을 병명 글 전체에 '알레르기'가 있는지로 정했다(가이드 `kdca_home_care_template`, 챗봇 `collect_passages`). 병명 거르기는 조각 단위가 됐는데 이것만 글 전체를 봐서, 버린 부정 조각이 조건을 켰다. '유행각결막염, 알레르기 없음'(만 3세, 코드 없음)은 H10 줄의 `allergy_hint: false` 조건에 걸려 5270이 빠졌고, 코드가 있을 때도 'H10 + 결막염, 알레르기 없음'이면 5266 「알레르기결막염」을 받았다(코드 경로는 이 PR 전부터 있던 동작).
- 해결: `kdca_home_care.allergy_hint_from`으로 쉼표·괄호 조각 중 부정·접종 조각이 아닌 곳에 '알레르기'가 있을 때만 켠다. 가이드와 챗봇, 코드 경로와 병명 경로가 같이 쓴다.
- 결과: '유행각결막염, 알레르기 없음' → 5270, 'H10 + 결막염, 알레르기 없음' → 5266 받지 않음. '알레르기 결막염'·'접촉성 피부염(알레르기성)'은 지금처럼 켜진다.
- JR1121-oss → kangkiwi · #181

**병명을 '및'·'·'·'와/과'로 이으면 글 전체를 버리고, '알레르기'와 먼 부정도 알레르기를 끔, '미열과 변비'에서 발열 문서가 빠짐**
- 원인: 병명 조각은 쉼표·괄호에서만 나눠서 '중이염 및 고막 천공 없음'·'중이염·발열 없음'은 한 조각이 되어 부정 말 때문에 통째로 버려졌다(dev 챗봇은 3568을 찾았음). 알레르기 조건은 조각 안에 부정 말이 있기만 하면 꺼서 'H10 + 알레르기 결막염인데 유행성은 아니에요'가 5266 대신 5270(유행각결막염)을 받았다. '변비'를 낱말에 더하면서 '열은 다른 병이 없을 때만' 규칙에 걸려 '미열과 변비'·'변비와 열'에서 발열 문서가 빠졌다('발열, 변비'는 둘 다 나와 적는 말에 따라 달랐음).
- 해결: 가운뎃점을 조각 나누는 자리에 넣고, '및'·'그리고'·'&'와 낱말 끝 '와'·'과'는 띄어쓰기를 지우기 전에 쉼표로 바꾼다(`AND_WORD`). 알레르기는 '알레르기' 바로 뒤 5글자 안에 부정·접종 말이 붙을 때만 끈다(`NOT_ALLERGY`). 열이 나는 병이 아닌 문서(`FEVERLESS_DOCS`, 5722 대변 이상)만 찾았으면 '열'도 발열 문서로 찾는다. 주요 병명 26개는 기대 문서 번호를 테스트에 적었다(챗봇·가이드가 같은 함수라 같이 틀려도 비교 테스트는 통과하므로).
- 결과: '중이염 및 고막 천공 없음'·'중이염·발열 없음'·'중이염과 발열 없음' → 3568, 'H10 + 알레르기 결막염인데 유행성은 아니에요' → 5266('결막염, 알레르기 없음'·'알레르기 결막염 아님'은 5270), '미열과 변비'·'변비와 열' → 5722 + 6951('수두, 열'은 지금처럼 수두만). '예방접종 후 발열'(접종 조각)과 '중이염인데 열은 없어요'(나누는 자리가 없는 한 조각)는 의도대로 문서 없음. 검색 평가 숫자 그대로.
- thgPwls98 → kangkiwi · #181
- 

**병명 '중이염 아닙니다'가 중이염 문서를 찾고, '급성 인후두염'·'맹장염'·'구개열'이 다른 병 문서를 받음**
- 원인: 부정 말(`NOT_THIS_DISEASE`, `NOT_ALLERGY`)이 '아님'·'아니'·'없음'·'없어요'만 알아서 '중이염 아닙니다'·'중이염 없습니다'·'장염은 없대요'를 부정으로 보지 않았고, '유행각결막염, 알레르기 없습니다'는 알레르기 조건이 켜져 5270 대신 5806 「알레르기」를 받았다. 다른 병 낱말(`OTHER_DISEASE_WORDS`)에 없는 병은 글자 포함으로 맞아 '급성 인후두염'은 '후두염'으로 5727 「크루프(후두염)」(만 6세까지), '맹장염'·'대장염'은 '장염'으로 6756, '이마 열상'·'구개열'은 '열'로 6951을 받았다. #181 전부터 있던 동작이다.
- 해결: 부정 말에 '아닙니'·'없습니'·'없대요'를 더하고 두 정규식이 같은 목록(`NEGATION`)을 쓴다. `OTHER_DISEASE_WORDS`에 '인후두염'·'맹장염'·'대장염'·'열상'·'구개열'을 더하고 한 정규식(`OTHER_DISEASE`)으로 지운다. '열상'은 '발열 상태'(띄어쓰기를 지우면 '발열상태')의 글자를 지우지 않게 뒤에 '태'·'승'이 오면 두었다.
- 결과: '중이염 아닙니다' 3568 → 문서 없음, '중이염 없습니다, 감기' 3568 + 5423·'장염은 없대요, 감기' 6756 + 5423 → 5423만, '유행각결막염, 알레르기 없습니다' 5806 → 5270. '급성 인후두염'(만 5세) 5727, '맹장염'·'대장염' 6756, '이마 열상'·'구개열' 6951 → 모두 문서 없음. '발열 상태'는 그대로 6951. guide·chat 테스트 4,750 → 4,771개 통과
- thgPwls98 → thgPwls98 · #231

**수족구·발치·치아 외상 증상 낱말과 중이염 조건이 '아침'·'전부'·'피로'·'흰색'·'방귀'에도 걸림**
- 원인: '기침'·'피곤' 등을 지운 뒤에도 한 글자 낱말(침·피·부·색·귀)이 든 다른 말이 남아 있었다. 리뷰에서 PR 브랜치로 돌려 '어제 아침부터'·'피로해해요'·'전부 토했어요'·'복부 통증'·'흰색 콧물'·'과민대장증후군, 방귀'가 걸리는 것을 확인했다.
- 해결: `SYMPTOM_LOOKALIKE_WORDS`와 `EAR_LOOKALIKE_WORDS`에 말을 더했다(5절 '기침' 항목에 이어 적음).
- JR1121-oss → thgPwls98 · #231

**가이드 비교 API: 벡터 참고정보에 칸 이름이 빠짐, 로컬 전용 404를 지키는 테스트 없음, 검색 준비가 안 되면 500**
- 원인: 벡터 쪽이 문단 글만 이어 붙여 모든 문단이 '사용 주의:' 하나 밑으로 들어갔다. 금기 문단 후보 중 번호로 시작하고 '투여하지 말 것' 같은 말이 없는 문단이 1,432품목에 1,597개라(예: 메노바크림 '3) 소아'), 뽑히면 무엇의 항목인지 알 수 없다. `ENV`가 로컬이 아니면 404를 내는 줄을 지워도 테스트가 모두 통과했다. 검색 패키지(`rag` 그룹)나 OpenAI 키가 없으면 `ValueError`가 아니라서 500이 났다. OpenAI 모델은 챗봇(`get_store`)과 달리 질문 전송 동의 설정(`CHAT_OPENAI_QUESTIONS_CONSENTED`)을 보지 않았다.
- 해결: 벡터·섞기 쪽 모두 문단마다 칸 이름을 붙인다('먹이면 안 되는 경우: 3) 소아'. 섞기는 칸 이름까지 800자 안에서 잰다). 검색 준비가 안 됐거나 동의 설정이 false면 `SearchUnavailableError` → 503과 준비 안내를 준다. 로컬이 아니면 처방을 읽기 전에 404, `/full`은 저장소에서 약 목록만 읽는지를 테스트(`test_reference_compare_api.py` 9개)로 지킨다.
- 결과: 칸 이름을 붙여도 5,172품목 × 만 1·3·5·8·15세 DUR 연령 금기 판정은 규칙 쪽과 같다(다른 것 0건). 404 줄을 지우면 새 테스트 4개가 실패한다.
- 이어서(두 번째 리뷰): e5 모델을 처음 받다가 실패하면 fastembed가 `ValueError`를 던져 서비스가 422('요청이 잘못됨')로 받았고, OpenAI 키가 틀리거나 시간이 초과되면 저장소는 열린 뒤 `ensure`·`search`에서 오류가 나 500이 났다. 저장소를 열 때 `ValueError`도 잡고, `ensure`·`search`의 `openai.OpenAIError`도 `SearchUnavailableError`(503)로 바꾼다. 테스트 6개를 더했다(두 API·두 방식 × `ensure`·`search`).
- 이어서(세 번째 리뷰): 그 테스트 파일이 맨 위에서 `openai`를 불러와, `rag` 그룹이 없는 환경에서는 guide·chat 테스트 전체가 수집 단계에서 멈췄다(CI는 `rag`를 깔아 통과). 맨 위 import를 지우고 OpenAI 오류 테스트 안에서 `pytest.importorskip("openai")`로 불러온다.
- thgPwls98 → JR1121-oss · #175
**병명 '충치 없음'·'충치 예방'·'충치 치료 예정'에도 치과 치료 후 안내와 발치·수면 질문이 나옴**
- 원인: '충치'를 치과 치료 후 병명 낱말에 넣으면서 제외 낱말(`exclude_user_input`)은 넣지 않아, 충치가 아니라는 글·예방·아직 치료 전인 글도 치과 치료 후가 됐다. dev와 합치면 쉬운 병명 1묶음 테스트(K02 '충치'는 질환군 없음)도 실패했다.
- 해결: 치과 치료 후 템플릿에 '충치'에 붙은 부정('충치 없'·'충치 아님'·'충치는 아니' 등)과 '충치 예방'·'치료 예정'·'치료할'·'치료 받을'을 제외 낱말로 넣었다. '없음'만 넣으면 '충치 치료, 통증 없음'도 빠져서 '충치'에 붙은 꼴만 본다. K02 테스트 기대값은 '충치' → 치과 치료 후로 바꿨다.
- 결과: 테스트 9개 사례 모두 질환군·질문 없음, '충치 치료, 통증 없음'은 그대로 치과 치료 후
- egod8514-hash → JR1121-oss · #182

**예시 문장을 고치자 평가 테스트가 예전 예시 문장을 찾지 못해 실패함**
- 원인: `evals/guide/test_checks.py`의 `test_extra_checks_find_copied_example`이 예시 2의 주의 문장("졸리거나 피곤할 수 있어 다음 날 수업 시간이나 …")을 테스트 안에 그대로 적어 두었다. #185에서 `ex2.json`의 이 문장을 원문에 맞게 고쳐, 예시 목록에 없는 문장을 넣고 C2가 켜지기를 기대하게 됐다.
- 해결: 테스트가 예시 파일에서 문장을 읽는다(`load_examples()[1]["answer"]["medications"][0]["cautions"][0]`). 예시가 또 바뀌어도 따라간다.
- 결과: `evals/guide` 테스트 실패 2개 → 1개 (남은 `test_external_card_wording`은 dev에서도 실패)
- thgPwls98 → JR1121-oss · #185

**few-shot 예시 베끼기 전후(174 → 7)를 서로 다른 예시 문장 목록으로 셈**
- 원인: C2는 그때 예시 파일의 문장 목록으로 센다. v10은 고치기 전 예시로, v12는 고친 예시로 돌려서, 저장된 174와 7은 문장 목록이 달랐다. 고친 목록에는 가장 많이 옮겨지던 "가루약은 적은 양의 물에 개어 먹여 주세요."(삭제)와 "세균 감염을 치료하는 항생제예요."(고침)가 없다.
- 해결: 저장된 v9-v12 결과를 LLM을 다시 부르지 않고 예전 목록(커밋 `4b7e449`의 예시)과 고친 목록으로 각각 다시 셌다. 실험 문서와 5절 항목을 같은 목록 숫자로 고쳤다.
- 결과(555개 중, v9 · v10 · v11 · v12): 예전 목록 36 · 174 · 51 · 42, 고친 목록 0 · 37 · 24 · 7. 같은 목록으로 보면 v10 → v12가 174 → 42, 37 → 7이다.
- thgPwls98 → JR1121-oss · #185

**"물에 개어" 안내 숫자에 근거 있는 약과 코드 보관 팁이 섞임**
- 원인: 화면 가이드 전체 글에서 "물에 개/타"를 셌다. 그래서 코드가 붙이는 약 계열 팁 "물에 타서 만든 항생제 시럽은 냉장 보관하는 경우가 많아요."(버전마다 120개, 6개월 미만 15개)가 들어갔고, 용법에 "물·분유에 섞어"·"물·음식에 섞어"가 있는 하이드라섹산도 같이 셌다. 실험 문서의 "1번 문장이 실제로 붙은 약" 표(비오플 97, 하이드라섹산 79)도 1번 문장만이 아니라 먹이는 법 칸의 "물에 개어/타" 안내를 모두 센 숫자였다(1번 문장 그대로는 75개).
- 해결: 먹이는 법 칸만, 용법에 물 말이 없는 약과 있는 약으로 나눠 다시 셌다. 표 제목을 고치고 1번 문장 그대로인 수(비오플 71, 하이드라섹산 49)를 따로 적었다.
- 결과(v9 · v10 · v11 · v12): 전체 글 160 · 210 · 154 · 163 → 먹이는 법 칸 67 · 116 · 55 · 67. 그중 용법에 물 말이 없는 약 60 · 97 · 46 · 60, 하이드라섹산 27 · 79 · 22 · 30. 6개월 미만 15 · 19 · 15 · 15 → 3 · 7 · 4 · 2 (모두 비오플).
- thgPwls98 → JR1121-oss · #185

**API 키가 없으면 few-shot 비교 API가 500을 냄**
- 원인: `compare_few_shot`이 두 가이드를 `anyio` task group으로 같이 만드는데, `ANTHROPIC_API_KEY`가 없어 Haiku 호출이 실패하면 task group이 `ExceptionGroup`으로 묶어 던져 500이 났다. 가이드 만들기(`create_guide`)는 같은 실패를 502로 바꾼다.
- 해결: task group을 `try`로 감싸 로그를 남기고 `create_guide`와 같은 502(`MSG_GUIDE_FAILED`)를 준다. Haiku 호출이 실패하면 502이고 저장소에서 약 목록만 읽는지 보는 테스트를 더했다(`test_few_shot_compare_api.py`).
- thgPwls98 → JR1121-oss · #185

**약봉투의 '1/2정'을 2정, '0,25정'을 25정으로 읽어도 확인 표시가 없었음**
- 원인: 복약안내에서 단위 앞 숫자만 읽어도 그 숫자가 든 글자 상자의 신뢰도가 높으면 그대로 통과했다.
- 해결: 읽은 숫자 앞에 '/'·쉼표가 남거나 공백을 두고 숫자가 남은 경우('0 25정'), 뒤에 점이 남은 경우('4.mL')에는 값은 그대로 두고 1회 양만 '확인 필요'로 표시한다.
- 결과: 네 예시의 1회 양 칸 신뢰도 0.99 → 0.79. 약 한 줄 신뢰도는 그대로다.
- kangkiwi → thgPwls98 · #187

**약봉투의 'No. 2정'을 0.2정으로, '1. 2정'을 확인 표시 없이 1.2정으로 읽었음**
- 원인: 알파벳 O를 0으로 읽을 때 'No.'의 o까지 붙였다. '1. 2정'의 '1.'도 번호일 수 있는데 소수점 앞자리로 읽었다.
- 해결: 소수점 앞자리가 O·o로 시작하고 그 앞에 영문자가 있으면 O·o를 숫자로 읽지 않는다. 정수부가 0이 아니고 점 뒤에 공백이 있으면 번호인지 나뉜 소수인지 몰라 1회 양만 '확인 필요'로 표시한다.
- 결과: 'No. 2정'은 0.2정 → 2정. '1. 2정'은 1.2정 그대로, 칸 신뢰도 0.99 → 0.79.
- JR1121-oss → thgPwls98 · #187

**검수 문서의 '1세 이하' 나이 금기를 코드가 잡지 못하고, 바르는 약 약사 확인 이유에 '먹이지' 문구가 나감**
- 원인: 검수 문서 주의 문장에서 나이 금기를 찾는 `service._LABEL_AGE_TABOO`가 '미만'만 봐서, 데소덤크림0.05% '1세 이하 영아에게는 쓰지 않아요.'를 22개월·10개월 아이에게도 금기로 보지 않았다(`reference_age_taboos` → 빈 결과). #189에서 고친 허가 원문 경로(`taboo_notice`)와 같은 종류다. 또 허가 나이 금기 약사 확인 이유(`LABEL_AGE_REASON`)는 경로와 상관없이 '먹이지 않는 약이에요. 복용하기 전에'라서, 더마톱크림 카드에서 주의('쓰지 않는 약이에요')와 동사가 엇갈렸다.
- 해결: 정규식이 '미만|이하'를 읽고, '이하'는 만 N세까지 포함하게 비교한다(세 +12개월, 개월 +1). 주의 문장 동사('쓰지 않')나 약 경로로 먹는 약인지 정해, 바르는 약 등은 '쓰지 않는 약이에요. 사용하기 전에'(`LABEL_AGE_REASON_EXTERNAL`)로 쓴다. 이유를 줄였다 되살린 긴 문장도 외용약 말 고치기(`EXTERNAL_VERB_FIXES`)가 '쓰지 않는 약'으로 바꾼다.
- 결과: '1세 이하' 문장 10·22개월 금기, 24개월 해당 없음. 소아 6차 train(v16)·안전 변형(v17) 저장 답 재생에서 이 변경으로 바뀐 카드 0개(두 묶음에 데소덤크림이 없음).
- kangkiwi → JR1121-oss · #189

**아이 나이가 같이 적힌 주의 문장이 DUR 연령 금기 문장 옆에 겹쳐 남음**
- 원인: DUR 연령 금기와 겹치는 문장을 고르는 `llm_answer_fixes.only_this_age_limit`이 '미만·이하' 같은 말이 없는 나이도 '미만'으로 보고 셌다. '12세 미만 어린이(만 3세)는 조심해서 먹여요.'는 '만 3세'가 다른 나이 조건으로 잡혀 DUR '12세 미만' 문장과 겹쳐도 빠지지 않았다.
- 해결: '미만·이하·이상·초과'가 붙은 나이만 센다. 조건이 붙은 나이가 하나도 없는 문장은 빼지 않는다.
- thgPwls98 → JR1121-oss · #189

**청소년 가이드 나이별 주의에 보호자 말투('먹여 주세요')가 남음**
- 원인: 해열제 몸무게 문장('…처방받은 양대로 먹여 주세요.')은 227개월까지 나가는데, 화면을 만드는 `view.build_age_notes()`만 생활 안내·약 팁과 달리 청소년 말투 바꾸기(`for_teen_guide`)를 거치지 않았다.
- 해결: 청소년 가이드면 나이별 주의도 `for_teen_guide`를 거친다('…처방받은 양대로 먹으세요.'). 청소년 문장 전체 검사에 템플릿 나이별 주의를 더했다.
- thgPwls98 → JR1121-oss · #201

**분리형 약봉투 정기약이 효능·주의 문장의 '필요시'로 필요시 약이 되어 하루 횟수가 지워짐**
- 원인: 분리형 파서(`medicine_bag_other_layout_parser`)가 '필요시' 글자만 있으면 복용법으로 모아 필요시 약으로 정했다. '이상반응 필요시 의사와 상담하세요' 같은 안내 문장이나 카드 아래 '□식후 □필요시' 체크 칸도 걸렸다. 카드형은 표형과 달리 손글씨 복용표시 칸에서 멈추지 않았고, 열의 마지막 카드는 아래 끝이 없었다.
- 해결: `_is_as_needed_instruction`이 '필요시 복용·투여·사용·먹…', '1일 최대 N회'와 함께 나온 '필요시', '※ 필요시'만 복용 지시로 인정한다. 뒤에 '의사·약사·상담·병원·중단·내원·진료'가 오는 안내 문구는 뺀다. 카드형에도 `_is_handwriting_box_row`(체크 칸 '□…' 포함, '1일 최대 N회'는 제외) 중단과 카드 높이 상한(`[분류]` 아래 글자 높이 9배)을 넣었다.
- 결과: 6차 b·c 14장과 기존 약봉투 85장 `--all-sets` 숫자·결과 변화 0.
- thgPwls98 → thgPwls98 · #200

**분리형 약봉투 영수증의 '0.' + '90'이 90으로 읽혀 1회 용량이 100배가 됨 · 총투와 안 맞는 숫자를 그대로 저장**
- 원인: 분리형 영수증 숫자 열은 숫자 꼴(`^\d+(\.\d+)?$`) 상자만 받아, CLOVA가 '0.90'을 '0.'과 '90'으로 나누면 '0.'은 버리고 '90'만 투약량이 됐다(기존 파서는 `DOSE_NUMBER`로 막고 있었다). 영수증에 `총투` 열이 있어도 대조하지 않았다.
- 해결: `_repair_split_numbers`가 같은 행·같은 열에서 '\d+.' 상자와 바로 뒤 숫자 상자를 합친다. 짝이 없는 '4.'은 4로 읽되 칸 신뢰도를 0.79 이하로 낮추고, 0 이하 숫자도 낮춘다. 필요시 약이 아니고 투약량·횟수·일수·총투가 모두 양수인데 총투가 '투약량 × 횟수 × 일수'와도, 포장 수 '횟수 × 일수'와도 허용 범위(10%, 최소 1)를 넘게 다르면 세 칸 신뢰도를 0.79 이하로 낮춘다.
- 결과: 6차 b·c 개발용 영수증에는 `총투` 열이 없어 숫자 변화 0. 기존 약봉투 85장 결과 변화 0.
- thgPwls98 → thgPwls98 · #200

**주의 문장의 다른 상표('타이레놀 등과 함께 복용금지') 때문에 정상 약봉투가 빠진 약으로 RETAKE됨**
- 원인: 빠진 약 감지(`printed_drug_names`)가 글자 상자 하나하나를 허가 사전 상표와 비교해, 주의·효능 문장 속에서 예로 든 다른 약 상표도 '인쇄된 약 이름'으로 셌다.
- 해결: 좌표 있는 상자를 받아 같은 행의 붙은 문구를 본다. 상표 뒤에 '등·과·와·및·성분…'이 이어지거나, 같은 문구에 '함께·병용·금지·상담·복용 중…'이 있거나, 앞 문구가 '다른·예:'로 끝나면 뺀다. 표의 다른 열(분류·숫자)은 글자 높이 1.2배보다 멀어 이름 칸·영수증의 약 이름은 그대로 잡는다. `parse()`의 `인쇄된약이름`은 정렬한 목록으로 바꿨다.
- 결과: 대괄호가 빠진 가짜 약봉투는 그대로 `RETAKE`, 기존 약봉투 85장 헛경고 0장·결과 변화 0.
- thgPwls98 → thgPwls98 · #200

**약봉투를 더할 때 처방전에서 옮긴 하루 최대 횟수가 약봉투 값으로 조용히 바뀜 (3 → 4)**
- 원인: 옮긴 `max_daily_count`는 `fill_plan`이 약봉투 값으로 덮어써서, 값이 다르면 처방전의 원래 값이 사라지고 불일치 알림·약사 확인도 꺼졌다. 같은 값(3 == 3)도 '비어 있던 칸을 채웠어요'(`filled`)에 들어갔다.
- 해결: 옮긴 값은 덮어쓰지 않는다. 같으면 `confirm_plan`이 스냅샷 신뢰도만 약봉투 값으로 확정하고 `pill_bag.confirmed`에 남긴다(`filled`에는 넣지 않음). 다르면 처방전 값·'확인 필요'를 그대로 두어 `mismatched`에 `max_daily_count`가 나오고 가이드 약사 확인(`max_count_unsure`·`pill_bag_mismatch`)이 유지된다.
- thgPwls98 → thgPwls98 · #200

**약 이름이 두 상자로 나뉘면('세토펜' | '현탁액') 멀쩡한 약봉투가 빠진 약으로 RETAKE됨**
- 원인: `printed_drug_names`가 상자 하나씩만 허가 사전과 대조하고 `missing_drug_names`가 정확히 같은 상표 키만 찾은 것으로 봐서, `'세토펜 현탁액'`이 `'세토펜'`과 `'현탁액'`으로 나뉘면 인쇄 상표 `세토펜`이 결과 상표 `세토펜현탁액`과 다르다고 판정해 기존 9장(`bag_01·07·09·11`, `bag2_02·04·10·18·20`) 변형에서 모두 `RETAKE`가 됐다.
- 해결: `_adjacent_brand`가 같은 행에 붙은 상자(최대 3개)를 이어 가장 긴 허가 상표를 찾도록 하고, `missing_drug_names`도 3글자 이상 인쇄 상표가 결과 약 이름 상표의 앞부분(`ext.startswith(p)`)이면 찾은 것으로 본다.
- 결과: 세토펜 상자를 나눈 9장 모두 `OK` 유지, 기존 약봉투 85장 결과 변화 0, 대괄호 누락 가짜 약봉투 `RETAKE` 유지.
- JR1121-oss → thgPwls98 · #200

**먹는 약 이름의 '코'·'겔'로 경로를 코·피부로 정해, 허가 원문에 근거가 있는 '흔들어 먹여 주세요'를 지움**
- 원인: 사용 요령 근거 확인의 약 경로(`service._card_route`, #203)가 처방 투여 경로보다 품목명을 먼저 보고 '코'·'겔'·'눈'·'귀' 한 글자도 경로로 썼다. 코대원포르테시럽·뮤코펙트시럽은 코, 겔포스엠현탁액은 피부가 되어, 허가 문장 '사용 전 잘 흔들어 복용한다'를 다른 경로 문장으로 보고 근거 확인보다 먼저 지웠다. 품목명을 먼저 본 것은 제형 칸이 '연고'뿐인 안연고·점안겔을 눈약으로 보기 위해서였다.
- 해결: 처방 경로가 내복이면 먹는 약이다. 눈·귀·코는 제형 칸과 품목명에서 경로를 분명히 말하는 낱말만 본다(눈 '점안'·'안연고', 귀·코는 `drug_reference.site_of`의 '점이'·'이용액'·'점비'·'비강'·제형 말 '나잘'). 피부는 외용 경로나 바르는 제형 칸으로 정한다. 경로와 제형을 모두 모르거나('기타'), 내복인데 제형·품목명이 넣거나 바르는 약을 말하면 경로를 정하지 않고 허가 문장을 경로로 거르지 않는다(dev와 같음). 반대 뜻·다른 때·주사 문장 거르기는 그대로다.
- 결과: 허가 품목 34,369개(주사 제외, 품목명의 제형 낱말로 경로를 정함) 중 내복인데 다른 경로로 정하던 1,593개가 모두 먹는 약이 됐다(코 1,520, 피부 43, 귀 19, 눈 11). 주의사항 원문이 있는 5,345품목에서는 경로가 바뀐 432개 중 252개가 먹는 약 문장 등 자기 경로 허가 문장이 있어, 같은 안내를 LLM이 쓰면 지워질 수 있었다. 안연고·점안액·점안겔 322개는 그대로 눈. 저장 답 6묶음(730카드, 경로가 바뀐 카드 40개) 재생에서 바뀐 카드 0개라 실제로 지워진 정상 안내는 없었고, #203이 되살린 9문장도 그대로다. 테스트 `test_guide_g1_formtip.py`
- JR1121-oss → egod8514-hash · #203

**허가 원문의 '피하여'·'올바르게'를 주사·바르는 문장으로 읽어 근거 있는 사용 요령을 지움**
- 원인: 사용 요령 근거 확인(`service._permit_tip_support`, #203)의 경로 낱말 `_TIP_ROUTES`가 '피하'만 보고 '직사광선을 피하여'·'눈 접촉을 피하고'를 피하주사 문장으로, '바르'만 보고 '올바르게'를 바르는 문장으로 읽었다. 다른 경로 문장은 근거에서 빠지므로 근거 있는 안내가 지워졌다('흔들지 말고 빛을 피해 보관해 주세요'는 dev에서 앞 절이 남았는데 #203에서 통째로 지워짐).
- 해결: 주사는 '피하' 뒤에 주사·투여·주입·조직이 오거나 '피하에'일 때만, 바르기는 '올바르'·'바르게'를 뺀다.
- 결과: 리뷰 꼴(피하여·피하고·올바르게)은 남고, 피하주사·피하 투여·피하에 주입·피부에 바르기 문장은 계속 먹는 약의 근거가 아니다. 테스트 `test_guide_g1_formtip.py`
- thgPwls98 → egod8514-hash · #203

**'앉혀 두세요'·'1분간 눌러 두세요'를 보관 안내로 읽어 보관 문장만 근거로 찾음**
- 원인: 두는 곳 안내 `_TIP_KEEP`이 '두세요·두고·놓'만 보고 앞 동작을 이어 가는 '두다'(앉혀 두세요·눌러 두세요·시간을 정해 두세요)도 보관으로 읽었다. 그래서 '복용 후 바로 눕지 말고 앉아 있는다'·'누낭부를 압박한다' 같은 근거가 있어도 지우거나 앞 절만 남겼다.
- 해결: '보관·보존'과 '…에 두다/놓다', '…않게 두다'만 두는 곳 안내로 본다.
- 결과: 리뷰 두 문장이 통째로 남는다. 저장 답 3,564문장에서 보관 판정이 바뀐 42문장은 모두 보관이 아닌 문장('정해 두세요'·'닫아 두세요')이고, 실제 보관 문장 42개는 그대로 보관이다. 보관 문장으로 '손이 닿지 않는 곳에서 먹여요'를 살리지 않는 것도 그대로다.
- thgPwls98 → egod8514-hash · #203

**'사용 전 잘 흔들어 복용하되, 냉동하지 않는다'의 '않는다' 때문에 흔들기 안내는 지우고 '흔들지 말고' 안내는 통과시킴**
- 원인: 긍정·부정 비교(`_TIP_NEG`)가 안내와 허가 원문 문장 전체에서 '…지 않'을 찾아, 다른 행동(냉동)의 부정이 흔들기의 뜻을 뒤집었다.
- 해결: 요령 낱말이 든 마디만 본다(`_tip_marks`: 쉼표나 '…하고·하며·하되' 앞까지. '흔들거나 냉동하지 않는다'의 '거나'는 뒤의 부정을 함께 받는다). 안내에 부정 마디가 있으면 원문에도 부정 마디가, 긍정만 있으면 원문에도 긍정 마디가 있어야 한다('눕지 않도록 30분 앉아 있게' ↔ '복용 후 30분간 누워서는 안 된다'). 한 문장이 같은 행동을 하라고도 하지 말라고도 하면('사용 전에는 흔들고, 사용 후에는 흔들지 않는다') 때가 맞는 같은 쪽 마디만 근거로 보아, 조건 없는 '흔들지 마세요'나 '사용 후 흔들어'는 통과하지 않는다.
- 결과: 흔들기 안내는 남고 같은 원문에 '흔들지 말고 먹여 주세요'는 지워진다. '흔들지 않는다' 원문에 '흔들어 먹여요'도 계속 지워진다.
- thgPwls98 → egod8514-hash · #203

**문장을 절로 나눌 때 참고자료에만 근거가 있는 앞 절, 눈약에 근거 없이 허용하던 앞 절까지 지움**
- 원인: 문장 전체 판단(`unsupported`)은 참고자료·약국 안내와 허가 원문을 함께 보고 점안액 요령('용기 끝이 닿지 않게')을 안연고·점안겔에도 허용하는데, 남길 절을 고르는 `backed`는 허가 원문만 봤다.
- 해결: `backed`도 같은 기준을 쓴다: 참고자료나 허가 원문에 같은 뜻 문장이 있거나 근거 없이도 되는 요령(`_tip_allowed`, 기존 제형·눈 경로 조건 그대로)이면 남긴다. 눈 경로가 아닌 약에는 허용하지 않는다.
- 결과: '사용 전 잘 흔들어 먹이고, 물에 녹여 먹여도 돼요.'(흔들기 근거는 참고자료에만) → '사용 전 잘 흔들어 먹여요.', 안연고 '용기 끝이 눈에 닿지 않게 하고, …세게 눌러 주세요.' → '용기 끝이 눈에 닿지 않게 해요.'
- thgPwls98 → egod8514-hash · #203

**이름에 '겔'·'질정' 글자가 든 먹는 약에 '처방 용법이 약의 모양과 맞지 않아 보여요'가 잘못 켜짐 (겔포스엠현탁액·알마겔정·삼아세프프로질정)**
- 원인: 용법·제형 대조(`pharmacy_bag._med_kind`)가 투여 경로보다 약 이름 글자를 먼저 보고, '겔'이 어디에 있든 바르는 약, '질정'이 있으면 질정으로 정했다. 허가 품목에서 '질정'이 든 이름 125개 중 97개는 도네페질정·세프프로질정 같은 먹는 약이다. OCR은 진짜 질정도 ORAL·TABLET으로 넣어서 경로만으로는 가릴 수 없다.
- 해결: '겔'은 먹는 경로·제형이 아니고 이름 끝 제형일 때만 바르는 약으로 본다(괄호 속 성분 이름은 보지 않는다). '질정'은 같은 상표 허가 품목의 ATC 코드가 `G`일 때만 질정으로 보고, 찾지 못하면 판단하지 않는다(경고 없음). '박트리안연고'처럼 '안연고'가 상표와 겹친 피부약도 ATC 코드로 가린다. 약 이름 예외 목록은 두지 않았다.
- 결과: 허가 품목 35,194개에 '1일 3회 식후 30분 복용'을 넣었을 때 잘못 켜지던 164개가 모두 꺼지고, 진짜 질정 28개는 모두 켜진다. 반대로 '환부에 도포'·'질내 삽입'이 잘못 적힌 겔현탁액·세프프로질정은 새로 잡는다. 테스트 `test_guide_review_210.py`
- JR1121-oss, thgPwls98 → egod8514-hash · #210

**'MAO억제제와 함께 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요'가 문장째 지워져 진료 안내가 사라짐 (페니드정)**
- 원인: 금기 기간이 원문과 다른 LLM 문장을 빼는 처리(`taboo_notice.drop_period_conflicts`)가 문장 어디에 있는 기간이든 금기 기간으로 읽어 '3일'을 원문 14일과 견줬고, 다르면 문장 전체를 지웠다.
- 해결: 문장을 안내 단위('…말고, '·'…진료를 받고, ')로 나눠 금기를 말하는 안내 안의 기간만 견준다. 정말 모순되는 금기가 다른 안내와 한 문장에 있으면 그 금기만 떼고 나머지는 남긴다. 떼면 말이 끊기거나 다른 금기와 '거나'로 묶인 문장은 지우지 않는다. 같은 금기를 이미 말했는지 보는 판정(`period_agrees`)도 같은 기준을 쓴다.
- 결과: 위 문장은 그대로 남고, 'MAO억제제를 끊고 14일이 지나면 먹이지 마세요'처럼 모순되는 금기만 있는 문장은 전처럼 빠진다. 테스트 `test_guide_review_210.py`
- thgPwls98 → egod8514-hash · #210

**허가 원문의 '사용해야'·'괴사 용해'·'노력을 기울여'를 근거로 '물에 녹여'·'고개를 기울여'를 남김 (녹이면 안 되는 약 포함)**
- 원인: #203이 허가 원문 전체에서 같은 뜻 문장을 찾으면서 근거 낱말을 글자 포함으로 찾았다. '용해'가 거의 모든 원문의 '사용해야·복용해야'에, '당기'가 '상당기간'에, '압박'이 '흉부압박감'에, '기울'이 '주의를 기울여'에 걸렸고, 이상반응 목록의 병 이름('독성 표피 괴사 용해(TEN)'·'시야의 흔들림')도 근거가 됐다. '씹거나 녹이거나 부수면 치명적일 수 있다'·'홍차와 섞으면 침전'처럼 하면 해롭다는 문장은 부정이 없어 긍정으로 읽었다. dev는 이런 안내를 모두 지웠다.
- 해결: 근거 낱말은 낱말 첫머리로 쓰인 곳만 센다. '용해'·'압박'은 동사로 쓰일 때만(용해하여·압박시킨), '주의·관심·노력·신경을 기울'은 빼고, 같은 뜻 문장은 이상반응 칸에서 찾지 않는다(그 칸에 잘못 들어간 보관 문장은 쓴다). '…하면 + 치명·위험·침전·손상·효과 없음 등'은 하지 말라는 뜻으로 읽는다. 녹이는 곳이 다른 문장('혀 밑에 용해시켜'·'물 없이 혀 위에서 녹여')은 기존 대상 비교(`_TIP_TARGETS`)에 혀·물을 넣어 걸러 내고, 물약을 처음 만들 때 문장('표선까지 물을 부어 섞은 다음'·'일단 용해시에는'·'물 24 mL에 용해시킨 후', `_TIP_PREP`)은 먹일 때마다 하는 요령의 근거로 쓰지 않는다. 낱말 대조(`grounded`)는 전처럼 원문 전체를 본다.
- 결과: 허가 5,345품목에 대표 안내 13문장을 넣어 끝까지 돌린 비교에서 '물에 녹여 먹여 주세요'가 남는 품목 dev 0 / 수정 전 #203 2,220 / 최종 8(모두 '삼킴곤란 환자에게는 물에 용해하여 복용시킨다'). 서방·장용·씹지 말 것 등이 적힌 1,265품목에서는 0 / 1,011 / 0. 건조시럽 조제 문장 36품목과 설하정 1품목은 근거에서 빠진다. '고개를 기울여' 0 / 867 / 2, '귓바퀴를 당겨' 0 / 49 / 0, '눈 구석을 눌러' 0 / 113 / 8(모두 누낭 압박 원문). 수정 전 #203에서 남다가 지워진 안내에 실제 근거 문장이 있는 경우 0. 리뷰 수정과 함께 저장 답 6묶음 재생에서 바뀐 카드 1장(h048: 주사제를 시럽으로 처방한 비정상 시험 입력으로, '두세요'를 보관으로 오판해 자르던 문장이 LLM 원래 문장대로 남은 것. 정상 사용 안내가 늘어난 성과로 세지 않는다), 새로 지워진 정상 안내 0, #203이 되살린 9문장 유지. 테스트 `test_guide_g1_formtip.py`
- egod8514-hash(#203 리뷰 확인 중 발견) → egod8514-hash · #203
**글루코사민 알레르기에 맥시부펜시럽 소염진통제 금기가 걸림**
- 원인: 성분 이름 알레르기를 계열로 읽는 표(`allergy_class_label.ATC_CLASS`)가 ATC `M01A`를 모두 소염진통제로 봤는데, `M01A`의 기타(`M01AX`)에는 글루코사민·콘드로이틴·디아세레인·아보카도·대두 불검화물처럼 소염진통제가 아닌 성분도 있다.
- 해결: 이 네 성분 코드(`M01AX05`, `M01AX21`, `M01AX25`, `M01AX26`)는 계열로 읽지 않는다. 같은 `M01AX`의 나부메톤·니메술리드는 소염진통제로 둔다.
- 결과: 글루코사민·콘드로이친·디아세레인 알레르기 + 맥시부펜시럽 약사 확인 켜짐 → 꺼짐
- egod8514-hash → JR1121-oss · #202

**이부프로펜피코놀(외용 크림) 알레르기가 소염진통제 계열로 읽힘**
- 원인: 알레르기 입력에서 성분 이름을 긴 것부터 찾는 목록(`allergy_class_label._ingredient_names_longest_first`)을 계열이 있는 성분으로만 만들었다. 계열이 없는 '이부프로펜피코놀'이 목록에 없어, 안에 든 '이부프로펜'으로 읽혀 소염진통제가 됐다.
- 해결: 목록을 단일 성분 품목의 성분 이름 전체(3자 이상)로 만든다. 계열이 없는 긴 이름이 먼저 맞으면 안에 든 짧은 이름으로 읽지 않는다.
- 결과: 성분 이름 3,846개·품목명 35,131개를 넣어 본 결과 계열이 바뀐 것은 이부프로펜피코놀 성분·품목 4개(소염진통제 → 없음)뿐
- thgPwls98 → JR1121-oss · #202

**이름에 '겔'이 든 먹는 약의 복약 알림이 '약 바를 시간이에요'로 나감 (포타겔현탁액·알마겔현탁액)**
- 원인: 알림 문구를 고르는 `push_scheduler.is_topical`이 제형 말고도 이름의 '겔'만 보고 바르는 약으로 정했다. 겔포스만 빼서, 경로가 `ORAL`인 포타겔현탁액(설사약)·알마겔현탁액(위장약)도 '바를'이 됐다.
- 해결: 경로가 `ORAL`이거나 제형이 먹는 제형(시럽·건조시럽·가루약·정제·캡슐)이면 이름을 보지 않는다. 연고·크림 제형과, 경로가 먹는 약이 아닌 '…겔'·'…로션'은 그대로 '바를'이다.
- thgPwls98 → JR1121-oss · #212
**확인 화면 '약봉투 더하기'로 찍을 때는 이름 가리기 안내가 없음**
- 원인: 찍기 전 가리기 안내를 처방 올리기 화면(`upload.jsx`)에만 넣었다. 약봉투는 처방전을 올린 뒤 확인 화면(`components/rx/pillBag.jsx`)에서도 찍을 수 있어서, 거기서는 아이 이름이 보이는 채로 찍게 됐다.
- 해결: '약봉투 찍기'·'앨범에서 고르기' 버튼 위에 '찍기 전에 아이 이름을 가려 주세요.'를 넣었다. 이 사진은 읽기만 하고 저장하지 않아 보관 기간 문구는 넣지 않았다. `upload.jsx` 주석의 이름·생년월일 비교 설명은 쓰지 않는 `merge_documents` 이야기라 '이름·주민등록번호는 약을 읽는 데 쓰지 않아요'로 고쳤다.
- thgPwls98 → JR1121-oss · #208
**식약처 허가 원문 요약 약: 화면은 약사 확인 경고를 뺐는데 챗봇은 계속 약사 확인을 말하고, 휴대폰에서는 출처 설명이 보이지 않음**
- 원인: 화면만 `view.split_source_note`로 원문 요약 이유를 뺐고, 챗봇은 저장된 `detail`의 `pharmacist_check`를 그대로 읽었다(`bot._pharmacist_reason`, 규칙 8). 배지 설명은 `title`(마우스 올리기)에만 있어 휴대폰에서는 '식약처 허가정보' 글자만 보였다.
- 해결: 챗봇도 `split_source_note`로 원문 요약 이유를 빼고, 남는 이유가 없으면 약사 확인 이유를 넘기지 않는다(알레르기 같은 다른 이유는 그대로). 약 카드 자세히 보기에 출처 문장을 회색 글로 함께 둔다.
- kangkiwi → JR1121-oss · #206

**식약처 허가 원문 요약 약 둘이 같은 성분인데 LLM이 이유를 비우면 약사 확인 안내가 사라짐 (에이씰린캡슐 + 맥시썰탐정)**
- 원인: 같은 성분 약은 약사 확인을 켜지만(`llm_answer_fixes._duplicate_ids`), 이유는 LLM이 같은 성분을 말했을 때만 그 문장을 두고 아니면 다음 조건의 이유를 썼다. 원문 요약 약이면 저장되는 이유가 원문 요약 안내뿐이라, 이 안내를 출처 배지로 빼는 `view.split_source_note` 뒤에는 화면과 챗봇 모두 약사 확인이 사라졌다.
- 해결: 성분이 겹치는데 이유에 같은 성분 이야기가 없으면 코드가 '함께 처방된 약과 같은 성분이 들어 있어요'를 넣는다(`DUPLICATE_REASON`, 간격·원문 요약 이유보다 앞, LLM 이유보다 뒤). 80자 묶음에서는 '확인 필요: 같은 성분 약 함께 처방'으로 읽는다(`pharmacist_reasons`).
- thgPwls98 → JR1121-oss · #206

**로그인 전 소개에 함께 돌보기·투약의뢰서가 없고, 홈의 지금 먹일 약 카드가 전체 진한 초록임**
- 원인: 로그인 첫 화면의 소개 3줄이 사진 읽기·가이드·알림만 말했다. 이 첫 화면은 로그인한 적 없는 브라우저에만 떠서, 쓰던 사람에게는 소개가 보이지 않았다. 홈은 지금 먹일 때의 카드 바탕을 고른 탭과 같은 진한 초록으로 칠했다.
- 해결: '가족·선생님과 함께 돌보고 투약의뢰서까지' 한 줄을 더하고, 버튼 구성이 거의 같은 첫 화면을 없애 소개 글을 로그인 화면으로 옮겼다(`LoginIntro`). 홈 카드는 밝은 바탕으로 바꾸고 고른 탭과 '먹였어요' 버튼만 진한 초록으로 둔다.
- JR1121-oss → thgPwls98 · #204

**LLM_MODEL을 claude-sonnet-5-5로 바꾸면 가이드는 모두 기본 가이드, 챗봇은 502가 됨**
- 원인: `llm_client.call_tool`이 답을 받으려고 도구 강제 호출(`tool_choice: {"type": "tool"}`)을 쓰는데, Sonnet 5.5·Opus 5.5는 이를 400으로 거절한다. 리뷰에서 문서대로 답하는 가짜 서버로 확인했다.
- 해결 1차: Sonnet 5.5는 도구를 `auto`로 주고 '반드시 도구로 제출' 규칙을 붙였다. 실제 API로 돌려 보니 가이드는 도구 입력 모양이 깨지고(약 목록을 문자열로 보냄, edge01), 챗봇은 도구를 안 부르거나(글로만 답함) 도구 앞에 글을 써서 `max_tokens` 512에 잘렸다.
- 해결 2차: Sonnet 5.5는 도구 없이 structured outputs(`output_config.format`, 스키마는 `anthropic.transform_schema`로 strict용 변환)로 같은 모양의 JSON을 받는다. 생각은 `thinking: {"type": "between_tools"}`로 끈다. 잘림·거절·JSON 아님은 `LLMCallError`(가이드는 1번 다시 부르고 기본 가이드, 챗봇은 502). Haiku 요청은 그대로다. Opus 5.5는 생각을 끌 수 없어 지원하지 않고, 확인하지 않은 모델이면 서버가 켜질 때 경고 로그를 남긴다.
- 결과(Sonnet 5.5 실제 API, 2026-12-21): 챗봇 61건 오류 12건 → 0건, 위반 0개 비율 96% → 98%, 출력 최대 512 → 299토큰. 가이드 27건×2번 기본 가이드 0건·위반 0건, 응답 최대 16.2초(제한 25초). 비용은 Haiku의 약 18배(가이드 1건 약 $0.016, 챗봇 1번 약 $0.005).
- thgPwls98 → JR1121-oss · #214
**#204·#207이 둘 다 마이그레이션 21번(`21_20261218120000_`)을 추가함**
- 원인: 두 PR이 같은 날 각자 21번을 만들었다. 먼저 머지된 #204(`as_needed_log`)가 21번을 썼다.
- 해결: #207의 질병분류기호 확인 칸을 22번(`22_20261218192002_prescription_diagnosis_codes_checked.py`)으로 다시 만들었다. SQL은 그대로이고, `MODELS_STATE`는 #204의 21번 상태에 `prescription.diagnosis_codes_checked`만 더한 것이다(DB 없이 `aerich migrate --offline`으로 만듦).
- kangkiwi → JR1121-oss · #207

**처방 확인 화면에서 질병분류기호 맞아요/달라요를 안 고르면 등록 버튼이 이유 없이 꺼져 있음**
- 원인: 질문은 약 목록보다 위에 있어 놓치기 쉬운데, 버튼 근처에는 안내가 없었다. 질문으로 옮겨 주는 `showCodesQuestion`은 `make()` 안에 있어 버튼이 꺼진 동안 실행되지 않았다.
- 해결: 약 이름 확인 안내(`nameNote`)처럼 버튼 위에 '처방전에 적힌 병이 맞는지 아직 고르지 않았어요.'와 '확인하기'를 둔다(`codesNote`, 모바일·데스크톱). '확인하기'는 질문으로 옮기고 '맞아요'에 초점을 둔다.
- thgPwls98 → JR1121-oss · #207

**증상만 부정한 병명 글('감기인데 열은 없어요')에서 병명까지 빠져 질환군이 안 나옴**
- 원인: `kdca_home_care.affirmed_fragments`가 조각 안에 부정 말(`NEGATION`: '없음'·'예방' 등)이 있으면 조각 전체를 뺐다. 그래서 '감기인데 열은 없어요'·'장염 구토는 없어요'·'충치 통증 없음'·'중이염 재발 예방'(질병분류기호 없음)이 dev에서는 각 질환 안내를 받았는데 이 PR에서는 질환군 없음이 됐다.
- 해결: 부정 말이 든 낱말과 그 바로 앞 낱말만 빼고 나머지는 남긴다(`_without_negated_words`). '중이염 아님'은 병명이 같이 빠지고 '충치 통증 없음'은 '통증'만 빠져 충치가 남는다. '중이염 의심 아님'처럼 병명과 부정 말 사이에 낱말이 끼면 병명이 남고, 띄어쓰기가 없으면 조각 전체가 빠진다(알려진 한계).
- 결과: 4개 입력의 질환군 없음 → 감기·기관지염, 장염, 치과 치료 후(충치), 중이염·부비동염(dev와 같음). '중이염 아니고 감기'는 감기가 남는다.
- 이어서(낱말 오매칭 정리): 질병관리청 문서 찾기(`docs_by_name`)는 따로 조각을 나눠 부정 말이 든 조각을 통째로 버리고 괄호 속 부정('중이염(없음)')을 몰라서, '중이염 아니고 감기'는 감기 문서까지 빠지고 '중이염(없음)'은 중이염 문서를 받았다. `docs_by_name`도 `affirmed_fragments` 조각을 쓴다(접종 조각은 문서 찾기에서만 통째로 뺀다: '예방접종 후 발열'). 이때 '알레르기 비염 아님'이 '알레르기'만 남아 5806 「알레르기」 문서를 받는 것을 PR 전 확인에서 찾아, 부정 말 앞 5글자 안의 '알레르기'(`NOT_ALLERGY`와 같은 범위)도 함께 뺀다. PR 전 diff 검토에서 '중이염 의심 아님'·'폐렴 소견 없음'이 이제 문서까지 받는 것(#233 알려진 한계가 문서 찾기로 번짐)을 찾아, 병명과 부정 말 사이의 '의심'·'소견'·'가능성'·'진단'은 건너뛰고 그 앞 병명까지 뺀다.
- 결과: '중이염 아니고 감기' 문서 없음 → 5423, '중이염(없음)' 3568 → 없음, '충치(없음)' 6891 → 없음, '중이염 (없음), 감기' 3568 + 5423 → 5423, '충치 통증 없음'·'감기인데 열은 없어요'·'중이염인데 열은 없어요' 문서 없음 → 6891·5423·3568(질환군과 같아짐), '알레르기 비염 아님, 감기' 5423 그대로. '중이염 의심 아님'·'폐렴 소견 없음'·'알레르기 비염 의심 아님'은 질환군·조건·위험 신호·문서 모두 없음(전에는 중이염 질환군·위험 신호, 폐렴 위험 신호, 비염 질환군)
- JR1121-oss → thgPwls98 · #233, #240
**함께 먹는 약 확인에서 확인하지 못한 약이 있어도 찾은 조합이 없으면 카드가 숨겨지고, 금기 조건이 아이에게 해당한다는 뜻으로 읽힘**
- 원인: 홈 카드가 찾은 조합이나 DUR 확인 실패가 있을 때만 보였다. 조건 원문 앞에는 '이런 경우에 해당해요'라고 적었는데, 서버는 시간·용량·질환 조건을 판단하지 않는다.
- 해결: 확인하지 못한 약만 있어도 카드를 보여 주고 '문제가 없다는 뜻이 아니니 약사에게 확인해 주세요'라고 적는다. 비교할 다른 처방·집 약이 없으면 서버가 `unchecked`를 비운다. 조건은 가이드처럼 '조건: …'으로 보여 주고 해당하는지 의사나 약사에게 확인하라고 안내한다.
- thgPwls98 → JR1121-oss · #228
**PDF를 올릴 때 개인정보 가리기 안내가 맞지 않음**
- 원인: 처방 올리기·약봉투 더하기 화면은 '찍기 전에 이름(처방전은 주민등록번호도)을 손이나 종이로 가려 주세요'만 안내했다. PDF는 손으로 가릴 수 없어, 개인정보가 그대로 든 PDF를 올리면 JPG로 바꾼 뒤에도 남는다.
- 해결: 두 화면의 가리기 안내에 'PDF는 손으로 가릴 수 없어요. 이름을 가린 PDF만 올려 주세요. 가리기 어려우면 화면을 캡처해 가린 뒤 사진으로 올려 주세요.'를 더했다(`PDF_MASK`). 처방 올리기에서 PDF를 고르면 파일 정보 아래에 한 번 더 보여 준다.
- egod8514-hash → thgPwls98 · #226

**앞부분에 다른 데이터가 붙은 정상 PDF를 형식 오류로 막음**
- 원인: PDF 판별(`is_pdf`)이 파일이 `%PDF-`로 바로 시작해야만 PDF로 봤다. PDF 규격은 이 머리글이 맨 앞 1024바이트 안에만 있으면 된다.
- 해결: 맨 앞 1024바이트 안에서 `%PDF-`를 찾는다. 1024바이트보다 뒤에 있으면 PDF로 보지 않는다.
- 결과: 앞에 512바이트가 붙은 PDF가 422 → 첫 장을 JPG로 읽음. 테스트 `test_pdf_first_page_to_jpeg.py`
- egod8514-hash → thgPwls98 · #226
**약 카드를 여러 개 고치면 약학정보원 '참고만' 문구가 카드마다 되풀이되고, 이름 칸 아래 안내가 4줄까지 늘어남**
- 원인: 문구를 약 이름 칸(`DrugNameField`) 안에 두었는데, 약 카드는 여러 개를 동시에 고칠 수 있다. 바로가기도 처방전에서 이름을 이미 읽은 카드에까지 보였다.
- 해결: 문구는 약 목록(`MedList`) 위에 한 번만 두고, 바로가기가 보이는 카드가 있을 때만 보여 준다. 낱알 식별은 이름 칸이 비었을 때만, 약학정보원 찾아보기는 목록에서 찾지 못했을 때만 보인다. 모바일에서는 목록 위 문구가 화면 밖으로 밀려서 바로가기 글자에 '(참고용)'을 붙였다.
- egod8514-hash, thgPwls98 → JR1121-oss · #224
**'챙길 것' 묶음에서 '하루 5회' 해열제 문장에 정해진 횟수로 먹는 약 이름도 붙음**
- 원인: 약 계열 팁에 그 계열 약 이름을 모두 붙였다. 타이레놀현탁액(하루 3번)과 세토펜현탁액(열날 때)이 함께 처방되면 필요할 때만 붙는 '아세트아미노펜 해열제는 4~6시간 간격, 하루 5회를 넘기지 마세요'(`only_as_needed`) 아래에 두 약 이름이 나와, 타이레놀도 5번까지 먹여도 된다고 읽힐 수 있었다.
- 해결: `only_as_needed` 문장에는 같은 계열 중 필요할 때 먹는 약 이름만 붙인다(`class_as_needed_names`). 화면은 해당 약이 다른 문장을 따로 묶어 '해열제 · 세토펜현탁액' 아래에만 보인다. 이 경우 테스트를 더했다.
- thgPwls98 → egod8514-hash · #222

**부보호자에게도 '가이드 다시 만들기' 버튼이 보이고, 누르면 '처방전을 찾을 수 없어요'가 나옴**
- 원인: 가이드 만들기(`POST /guide`)는 주보호자만 할 수 있는데, 기본 가이드 안내의 버튼은 역할과 관계없이 보였다.
- 해결: 버튼은 주보호자(`child.role === 'OWNER'`)에게만 보이고, 부보호자에게는 '주보호자가 가이드를 다시 만들면 약별 설명이 채워져요.' 안내만 보인다.
- thgPwls98 → egod8514-hash · #222
**동의 절차가 끝나지 않은 아이도 직접 남긴 건강기록이 저장되고, 철회 안내에는 건강기록이 빠져 있음**
- 원인: 건강기록 저장이 건강정보 동의 철회 여부(`ensure_health_agreed`)만 봤다. 메일 인증 전인 만 14세 미만, 본인 동의 전인 만 14세 이상은 처방 등록이 403인데 건강기록은 저장됐다. 철회하면 건강기록도 지우는데 확인 창·완료 문구·동의 문구에는 적혀 있지 않았다.
- 해결: 건강기록 저장도 처방 올리기와 같은 조건(`can_register_prescription`)으로 막는다(`child_consents.ensure_can_save_health_record`, 건강기록용 403 문구). 철회 확인 창·완료 문구, 보호자·아이 동의 문구(처리 항목·보유 기간·함께 보는 사람·철회)에 "직접 남긴 건강기록"을 넣고 `CONSENT_VERSION`을 `draft-2026-12e`로 올렸다.
- thgPwls98, egod8514-hash → JR1121-oss · #220

**건강기록에서 약이 20개를 넘거나 다녀온 날을 비우고 저장하면 이유 없이 "저장하지 못했어요"만 나옴**
- 원인: 저장할 때 입력칸에 남은 약을 더하면서 개수를 다시 세지 않아 21개가 서버로 갔고, 날짜는 비었는지 확인하지 않았다. 둘 다 서버가 422로 막는데 화면은 이유를 보여 주지 못했다. 20개일 때 '추가'를 누르면 적은 이름이 말없이 지워지기도 했다.
- 해결: 저장 전에 확인해 "약은 20개까지 남길 수 있어요."·"다녀온 날을 골라 주세요."를 보여 준다. '추가'도 20개가 차면 같은 문구를 보여 주고 적은 이름은 입력칸에 남긴다.
- thgPwls98 → JR1121-oss · #220
**식약처가 200으로 모양이 다른 응답(`{"body": "SERVICE ERROR"}`)을 주면 처방 확정·상세·돌보미 화면이 500**
- 원인: 약효 조회의 응답 읽기(`drug_efficacy._items_of`)가 `body`를 dict로만 보고 `.get`을 불러 `AttributeError`가 났다. 실패 처리는 `httpx.HTTPError`·`ValueError`만 잡았다. 확정은 처방을 저장한 뒤라 저장은 됐는데 응답만 실패했다.
- 해결: 응답 모양이 다르면 빈 목록(못 찾음)으로 본다. 세 화면이 같이 쓰는 `prescription_query.efficacies_of`에서 식약처 조회를 `try/except`로 감싸, 예상 못 한 오류에도 그 약 딱지만 빠지고 응답은 나간다. API 명세서 6번 `efficacy.source`에 `insurance_code`·`name_lookup`을 더했다.
- thgPwls98, egod8514-hash → JR1121-oss · #219

**먹는 때를 서버가 내려 주게 바꿨는데 명세서와 함수 설명은 예전 그대로임**
- 원인: 약 응답에 `slots`를 넣으면서 명세서 8절 "먹는 때 규칙"(화면과 같은 규칙), 부록 B-2(화면이 각자 계산함), `withConfirmedMeds` 설명을 함께 고치지 않았다.
- 해결: 8절은 서버가 정해 `slots`로 내려 준다고 고치고, 중복이 없어진 부록 B-2를 뺐다. 함수 설명에는 `slots`를 넣고 짝이 없는 카드는 비운다고 적었다.
- thgPwls98 → JR1121-oss · #219

**집에서 먹이는 약이 동의 절차가 끝나지 않은 아이에게도 저장되고, 건강정보 동의를 철회해도 지워지지 않음**
- 원인: 집 약 표(`home_medication`)를 새로 만들면서 동의 확인을 넣지 않았고, 철회할 때 지우는 목록(`withdraw_health_consent`)에도 없었다. 건강기록에서 고친 문제(#220)와 같다.
- 해결: 적기는 처방 올리기와 같은 조건으로 막고(`child_consents.ensure_can_save_home_medication`), 철회하면 집 약도 지운다. 보기·그만 먹이기·지우기는 막지 않는다. 보호자·아이 동의 문구와 철회 안내에 집에서 먹이는 약을 넣고 `CONSENT_VERSION`을 `draft-2026-12f`로 올렸다.
- JR1121-oss · #228
**병명·증상을 그대로 두고 저장해도 가이드를 다시 만들어, LLM이 실패하면 멀쩡한 가이드가 기본 가이드로 바뀜**
- 원인: 병명 고치기(`PUT /prescriptions/{id}/diagnosis`)가 값이 바뀌었는지 보지 않고 늘 `_save_diagnosis`로 가이드를 다시 만들었다(LLM 1회). 화면의 저장 버튼도 값이 같을 때 막지 않아 누를 때마다 LLM을 불렀다.
- 해결: 정리한 병명·기호 확인·증상(`diagnosis_key`)이 저장된 값과 같으면 저장도 LLM 호출도 하지 않고 지금 처방·가이드를 돌려준다. `DiagnosisEditDialog`는 처음 값과 같으면 저장 버튼을 막는다. 값이 실제로 바뀌면 지금처럼 다시 만든다.
- JR1121-oss → egod8514-hash · #227

**증상만 고른 처방이 기본 가이드가 되면 생활 안내에 '증상의 원문만 보여 드려요'가 나오는데 원문이 없음**
- 원인: 생활 안내 범위 안내(`LifeScopeNotice`)가 `lifeScope`만 보고 문구를 골랐다. 기본 가이드(LLM 실패)는 질병관리청 원문을 넣지 않고 저장해서, 증상(열·변비) 범위여도 생활 안내 칸이 0개였다.
- 해결: 범위(`symptom`)는 그대로 두고, 기본 가이드이면 '기본 안내라 고르신 증상(○○)의 질병관리청 안내를 아직 넣지 못했어요. 위험 신호를 함께 확인해 주세요.'로 바꿔 보인다. 정상 가이드의 문구는 그대로다.
- 결과: LLM 없이 만든 열·변비 기본 가이드에서 범위 `symptom`, 생활 안내 칸 0개를 확인했다.
- thgPwls98 → egod8514-hash · #227
- 이어서: 기본 가이드에도 질병관리청 문장이 들어가면서 '아직 넣지 못했어요'가 틀린 말이 됐다. 기본 가이드인지가 아니라 집에서 돌보기 문장이 있는지(`hasHomeCare`)로 문구를 고른다. 예전에 저장된 빈 기본 가이드의 문구는 그대로다.
- thgPwls98 · #242

**병명 칸이 빈 채로 기호만 확인한 처방에 맞는 자료가 없으면 '적어 주신 병명()'으로 빈 괄호가 나옴**
- 원인: 자료 없음(`no_data`) 안내가 가이드 제목(병명)을 괄호에 그대로 넣었다. 병명을 적지 않고 처방전 기호만 '맞아요'로 확인하면 제목이 `null`이다.
- 해결: 병명이 있으면 지금처럼 '적어 주신 병명(○○)', 없으면 괄호 없이 '확인해 주신 질병분류기호'로 안내하고 제목도 '이 질병분류기호에 맞는…'으로 바꾼다.
- thgPwls98 → egod8514-hash · #227

**'세파에 알레르기'·'세파계 항생제'로 적으면 세파클러 처방에 알레르기 안내가 없고, '우유랑 계란'은 우유가 확인 못함 안내에서 빠짐**
- 원인: 계열 낱말표에 '세팔로스포린'만 있었다. '세파'는 상품 이름 찾기에 우연히 맞아 걸렸고, 조사나 '계'가 붙으면 맞지 않았다. 알레르기 목록은 쉼표 등으로만 나눠서, '우유랑 계란'에서 앱이 아는 '계란'이 맞으면 입력 전체를 확인한 것으로 봤다.
- 해결: '세파'·'세파계'·'세파에'·'세파로스포린'을 세팔로스포린 계열로 읽는다(`allergy_class_label.CEPHA_SHORT`). '세파콜과립'처럼 뒤에 다른 글자가 이어지는 이름은 계열로 읽지 않는다. '이랑·랑·하고·와·과·및·그리고'로 이은 알레르기를 나눈다(`allergy_entry_split`). '사과'·'견과'·'고양이'·'콩과 식물'·'두드러기와 발진'은 나누지 않는다. 챗봇은 예전 가이드에 나누지 않고 저장된 알레르기도 같은 방식으로 나눠 비교한다.
- 결과: 세파클러 처방에서 안내가 없던 6개 입력('세파에 알레르기', '세파계', '세파계 항생제', '세파계열', '세파를 먹으면 두드러기', '세파랑 땅콩') 모두 약사 확인이 켜진다. '우유랑 계란'의 확인 못함 안내: 없음 → 우유.
- JR1121-oss · #245

**병명 '폐렴 없이 기관지염'·'중이염 아닌 감기'에 부정한 병의 안내가 붙고, '상기도감염'·'치아우식증'·'발목을 삐었어요'는 안내가 없음**
- 원인: 부정 말 목록에 '없이'·'없는'·'아닌'·'말고'·'없고'가 없었다. 위험 신호(`disease_warnings.diseases_of`)는 부정을 아예 보지 않았다. 같은 병의 다른 말은 병명 낱말표에 없었다.
- 해결: 병명을 찾기 전에 글을 정리한다(`diagnosis_wording.normalize_diagnosis`). 부정한 이름과 부정 말을 함께 빼고, 같은 병임이 분명한 말(상기도감염 → 감기, 치아우식증·썩은 이 → 충치, 편도선염 → 편도염, 결막에 염증 → 결막염, 삐었어요 → 염좌)을 바꾼다. 질환군·세부 병·위험 신호·질병관리청 문서와 챗봇이 같은 글을 본다. '아닌지'·'아니면'·'없어지지 않아요'·'뿐 아니라'는 부정으로 보지 않는다. 화면과 LLM에는 보호자가 적은 글을 그대로 보낸다.
- 결과: 상병마스터·쉬운 병명 44,505개 이름으로 전후를 비교해 찾는 병·문서가 바뀐 것은 8개다. 치아우식 4개와 급성 상기도감염 3개가 새로 안내를 받고, '결막염이 없는 기타 표재성 각막염'에서 결막염이 빠졌다.
- JR1121-oss · #245

**'중이염 진단받고 기운 없어요'에서 중이염 안내와 위험 신호가 빠지고, '계란 먹으면 입술과 눈이 부어요'가 알레르기 두 개로 나뉨**
- 원인: 부정 말 앞에 끼는 낱말을 글자 끝까지 봐서 '진단받고 기운 없어요'까지 한 부정으로 읽었다. '말고는'과 '없었는데·없다가'도 부정으로 봤다. '발목을 삔 적 없어요'는 병명으로 바꾼 뒤 부정이 풀려 염좌 문서가 붙었다. 알레르기는 '먹으면' 뒤의 몸 부위 '과'에서도 나눴다.
- 해결: 끼는 낱말은 조사까지만 보고, '말고는'·'없었는데'·'없다가'는 부정에서 뺀다. '삔 적 없어요'·'썩은 것 같진 않아요'는 병명으로 바꾸기 전에 통째로 뺀다. '먹으면·먹고·맞고·마시면' 뒤에서는 앱이 아는 알레르기 이름만 나눈다. 다음 리뷰에서 남은 말도 고쳤다: '먹었는데'·'마셨더니'·'먹었을 때'·'먹인 뒤'처럼 지난 일로 적은 말 뒤에서도 몸 부위를 나누지 않고, '소견으로는'·'의심까지는'처럼 조사가 겹친 말도 부정으로 본다. '중이염 의심으로 기운 없어요'는 병이 있는 말이라 그대로 둔다.
- thgPwls98·egod8514-hash → JR1121-oss · #245

**'귀가 후끈거려요'·'귀가 후벼 파듯 아파요'에서 중이염 조건이 꺼짐**
- 원인: 귀 비슷한 말(`EAR_LOOKALIKE_WORDS`)에 넣은 '귀가 후'(집에 돌아간 뒤)가 '귀가 후끈'의 앞부분까지 지웠다.
- 해결: '귀가 후'는 뒤에 한글이 이어지지 않을 때만('귀가 후 열이 나요', '귀가 후에') 지운다(`generator.EAR_HOME_AFTER`). 세부 병 조건과 관리 포인트가 같이 쓴다.
- 결과: '귀가 후끈거려요'·'귀가 후끈거리고 아파요'·'귀가 후벼 파듯 아파요' 중이염 조건 없음 → 켜짐(dev와 같음). '귀가 후 열이 나요'는 그대로 꺼짐
- JR1121-oss → thgPwls98 · #240

**직접 적은 증상 중 조사·다른 말이 붙은 것('열도 나요'·'입에 물집'·'열 많이 나요'·'피 조금 나요')을 관리 포인트가 놓침**
- 원인: 한 글자 키워드를 긴 말(`SYMPTOM_WORD_FORMS`)로 바꾸면서 조사·횟수가 붙은 말을 빠뜨렸다. dev에서는 글자 하나로 맞아 점수(+3)와 '입력한 증상과 관련 있어요' 이유가 붙던 말이다.
- 해결: '열도'·'열은'·'열을'·'도 열'·'열 심', '토도'·'토 두', '입에'·'입을'·'입 헐'·'입 아파', '피도'·'피를'·'에서 피', '부음'을 더했다. 새로 걸릴 수 있는 '토마토 두 개'·'옷을 입을 때'·'커피를'은 비슷한 말로 지운다.
- 결과: 리뷰의 놓친 말 15개 → 0개. 재현 스크립트 증상 문제 1, 병명 문제 0 그대로
- 이어서(반영 뒤 리뷰): 말 모양을 하나씩 더하는 방식이라 '열 많이 나요'·'열 안 떨어져요'·'밤에 열'·'피 조금 나요'가 여전히 빠졌고, 더한 '에서 피'가 '집에서 피부를 긁어요'·'어린이집에서 피곤해해요'를 출혈로 잡았다. 따로 쓴 '열'·'토'·'입'·'피'는 앞뒤에 한글이 없는 낱말로 맞추고(`generator.SYMPTOM_ALONE`, '열 살'·'열 번'·'피 검사'는 제외), 긴 말 목록에는 붙여 쓴 말만 둔다. dev와 같은 문장을 견줘 빠지던 '부풀었어요'·'이가 빠질 것 같아요'·'색이 까맣게' 같은 말도 더했다. PR 전 diff 검토에서 '열 시럽'·'열 살살'이 수 세는 말로 빠지고 '잇몸에서 피납니다'·'열로 보채요'를 놓치는 것, '열 달'·'열 방울'·'(토)'가 걸리는 것을 찾아 고쳤다.
- 결과: 리뷰의 오탐 2개·누락 4개 → 0개. dev에서 맞던 문장 중 이 PR이 놓치는 것은 '열흘'·'토요일'·'입원'·'피해요'처럼 일부러 뺀 말만 남았고, dev에 없던 오탐은 비교 문장에서 0개
- JR1121-oss → thgPwls98 · #240

**세균 폐렴(J13·J15)에 바이러스폐렴 설명이 생활 안내 첫 문장으로 나옴**
- 원인: 「폐렴(소아)」 원문의 '일반적인 바이러스폐렴은 … 3~7일 후 회복될 수 있습니다' 바로 뒤 세균폐렴 문장은 '항생제' 때문에 늘 빠져, 항생제가 필요 없다고 읽힐 수 있었다.
- 해결: 연결표 폐렴 네 줄(`J12`·`J13`·`J15`·`J18`)의 `focus.exclude`에 '바이러스폐렴'·'바이러스 감염이 가장'을 넣었다. 원인균을 모르는 `J18`에도 같은 문제가 있고, 병명 글자로 찾으면 문서 번호로만 뺄 말을 골라 네 줄이 같아야 한다. 바이러스 폐렴(`J12`)에서도 두 문장이 빠진다. '바이러스'가 든 원인·후유증 설명 문장은 남긴다. LLM 후보·챗봇·기본 가이드에 모두 적용된다.
- 결과: 후보 14문장 그대로(빠진 자리를 뒤 문장이 채움).
- JR1121-oss → thgPwls98 · #242
- egod8514-hash → thgPwls98 · #240
**설정 오류로 서버가 안 켜질 때 오류 로그에 비밀값이 찍힘**
- 원인: pydantic이 오류 문장에 입력값을 함께 적는다. `SECRET_KEY`가 약해서 켜지지 않으면 그 값과 다른 설정값(DB 비밀번호·API 키) 일부가 로그에 남았다. S3 사진 목록 조회가 실패할 때도 AWS 오류 문장 전체를 로그에 남기고 있었다.
- 해결: 설정에 `hide_input_in_errors=True`를 넣고, 가짜 값이 오류 문장에 나오지 않는지 테스트로 확인한다. S3 목록 조회 실패는 오류 종류와 코드만, 처방 사진 삭제 실패는 종류만 남긴다(#249). 공공데이터 API와 사진 삭제가 실패해도 키·AWS 계정 정보가 로그에 없는지 가짜 값으로 테스트한다.
- thgPwls98·egod8514-hash → JR1121-oss · #247, #249

**S3 목록을 읽다가 연결이 끊기면 처방 사진 자동 정리가 멈춤**
- 원인: 목록 조회 실패 로그에 오류 코드를 넣으려고 `error.response`를 읽는데, 연결 끊김(`ConnectionClosedError`)과 시간 초과(`ReadTimeoutError`)는 이 값이 `None`이다. 로그를 남기다 새 오류가 나서 정리 루프가 끝났고, 그 프로세스는 다시 켜기 전까지 7일 지난 사진도 지우지 않았다.
- 해결: `response`가 없거나 `None`이면 빈 값으로 읽는다. 연결 끊김·시간 초과·권한 없음 등 오류 5가지에서 다음 차례가 다시 도는지 테스트한다.
- thgPwls98 → JR1121-oss · #249

**로컬·테스트 서버가 운영 S3 버킷을 함께 쓰면 운영 사진이 지워질 수 있음**
- 원인: 고아 사진 정리는 자기 DB에 없는 24시간 지난 사진을 지운다. 다른 DB를 쓰는 서버가 같은 버킷을 보면 운영 사진도 버려진 사진으로 본다.
- 해결: `envs/example.prod.env`에 버킷을 DB마다 따로 쓰라고 적었다. "로컬 저장소만 정리"라고 남아 있던 주석과 문서도 고쳤다.
- thgPwls98 → JR1121-oss · #247

**동의 화면의 저장 위치가 실제 서버와 다르거나 적혀 있지 않음**
- 원인: 서버와 사진 버킷은 호주 시드니에 있는데 보호자·아이 동의 화면에는 "AWS 서울"로 적혀 있었다. 처음 고칠 때는 건강정보 동의에만 시드니를 적어, 아이 개인정보 동의와 회원가입 동의에는 저장 위치가 없었다.
- 해결: 건강정보 동의의 저장 위치를 시드니로 고치고 국외 이전(저장) 안내를 넣었다(`CONSENT_VERSION` `draft-2026-12h`). 아이 개인정보 동의(보호자·아이 본인)와 회원가입 동의에도 저장 위치를 적었다(`SIGNUP_PRIVACY_VERSION` `draft-2026-12c`). 가입 문구 버전이 화면과 서버에서 다르면 가입이 막혀서, 두 값이 같은지 테스트로 확인한다.
- JR1121-oss·thgPwls98 → JR1121-oss · #249

**피부·두피에 쓰는 현탁액에 '계량컵으로 재서 먹이세요'가 나옴**
- 원인: 집 약의 제형을 이름으로 봐서 '현탁액'이면 모두 먹는 물약으로 봤다. 바르는 락티손에이취씨현탁액(히드로코르티손)과 두피에 쓰는 진크피·아치온현탁액(피리티온아연)에도 계량컵·시럽 문장이 붙었다.
- 해결: 이 두 성분의 현탁액은 피부에 쓰는 약으로 본다. 허가 품목 중 피부용(ATC D)으로 이름에 현탁액·시럽이 든 제품 전부에 먹는 약 문장이 안 나오는지 테스트로 확인한다. 처방일이 앞날인 '필요할 때' 처방에는 집 약 비교 칸을 보이지 않게 했다.
- JR1121-oss · #249

**배포 체크리스트대로 하면 설정값이 바뀌거나 빠질 수 있음**
- 원인: 비밀번호에 특수문자를 섞으라고 적었는데, 배포 스크립트가 `.prod.env`를 `source`로 읽어 `$`·`&`·띄어쓰기가 있으면 값이 바뀌거나 스크립트가 멈춘다. S3 리전은 실제(시드니)와 다른 서울로 적혀 있었고, 카카오 설정과 데모 계정 만들기가 빠져 있었다.
- 해결: 안전한 값 만드는 명령, 시드니 리전, 카카오 설정·주소 등록, 데모 계정, 확정하면 사진이 지워지는 점을 체크리스트에 넣었다. 예시 env의 리전도 맞췄다.
- kangkiwi·thgPwls98 → JR1121-oss · #248

**EC2를 재부팅하면 화면이 열리지 않음**
- 원인: 운영 compose의 redis·nginx·certbot에 `restart` 설정이 없어 서버가 다시 켜져도 이 셋은 꺼진 채로 남는다.
- 해결: 셋에 `restart: always`를 넣었다.
- thgPwls98 → JR1121-oss · #248

**집 약의 제형을 이름 낱말 하나로 정해 엉뚱한 주의점이 나오거나 빠짐**
- 원인: '현탁액'이면 먹는 물약, '겔'이면 바르는 약으로 봤다. 그래서 분무해 들이마시는 풀미코트레스퓰분무용현탁액에 계량컵 안내가 나오고, 애드빌리퀴겔연질캡슐(이부프로펜)은 바르는 약이 되어 해열제 주의점이 모두 빠졌다.
- 해결: `home_medication_tips._route`가 들이마시는 약, 귀·코에 쓰는 약, 먹는 제형(캡슐·정·현탁액·시럽 등), 바르는 약 순서로 본다. 들이마시는 약과 귀·코 약에는 먹는 약·바르는 약 문장을 붙이지 않는다.
- 결과: 허가 품목 34,999개 이름으로 전후를 비교해, 바르는 약으로 잘못 보던 먹는 약(알마겔·포타겔·겔포스 등)과 먹는 약으로 보던 흡입제·귀약·코약이 바로잡힌 것을 확인했다.
- thgPwls98·egod8514-hash → JR1121-oss · #241

**집 약을 비교하지 못했는데 DUR을 확인했다고 넘김**
- 원인: 견줄 약이 없으면 식약처 DUR을 조회하지 않는데도 `dur_checked`가 true였다. 오늘 먹는 처방이 없거나 약을 특정하지 못했을 때도 챗봇이 'DUR에서도 찾지 못했어요'라고 말할 수 있었다.
- 해결: 집 약과 처방 약을 실제로 비교했을 때만 true로 넘긴다(`home_medication_context`). 가이드 화면도 비교한 약이 둘 이상일 때만 '찾지 못했어요'를 보인다.
- thgPwls98·egod8514-hash → JR1121-oss · #241

**필요할 때만 먹는 처방의 가이드에 '집에서 함께 쓰는 약'이 나오지 않음**
- 원인: 복용 일정이 있는 처방인지로만 칸을 보일지 정했는데, 필요할 때만 먹는 처방에는 일정이 없다.
- 해결: 일정이 없는 처방은 끝나지 않았으면(처방 당일) 보인다(`guide.jsx`).
- thgPwls98 → JR1121-oss · #241

**새로 넣은 챗봇 테스트 하나 때문에 뒤에 도는 DB 테스트 303건이 실패함**
- 원인: 동기 테스트에서 `asyncio.run()`을 불렀다. `asyncio.run()`은 끝나면서 현재 이벤트 루프를 비워서, 뒤의 DB 테스트가 `There is no current event loop`로 실패했다.
- 해결: 테스트를 `async def`로 바꾸고 `await`로 부른다(`test_home_medication_context.py`).
- thgPwls98 → JR1121-oss · #241

## 남아 있는 문제 (PR에 적힌 후속 과제)

- [후속 과제 전체 원문](troubleshooting/follow-up/%EB%82%A8%EC%95%84_%EC%9E%88%EB%8A%94_%EB%AC%B8%EC%A0%9C.md)
