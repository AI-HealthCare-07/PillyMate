# 화면 자동 테스트 (Playwright)

실제 화면과 FastAPI, MySQL, Redis를 띄우고 보호자가 쓰는 순서대로 눌러 봅니다. OCR과 LLM만 모의 응답입니다.

- 모의 서버(`server/mock_app.py`)는 바깥 서비스 키를 비우고 시작해 유료 호출이 나가지 않습니다.
- DB 이름이 `_e2e`로 끝나지 않으면 켜지지 않습니다. 개발 DB에 테스트 자료가 섞이지 않게 하기 위해서입니다.
- 사람·아이·처방은 테스트마다 새로 만드는 지어낸 값입니다. OCR 응답은 `ocr/tests`에 있는 가상 처방전 24번입니다.

## 무엇을 확인하나

| 파일 | 내용 |
|---|---|
| `user-flow.spec.mjs` | 로그인 → 아이 선택 → 처방 등록 → 가이드 → 복약 완료 → 새로고침, 24번 필요시 최대 3회 |
| `child-switch.spec.mjs` | A→B→A 전환, 늦게 온 이전 아이의 응답 |
| `dose-save.spec.mjs` | 홈과 달력 저장, 알림에서 홈으로 가서 체크, 저장 전 실패, 응답 유실, 체크 직후 취소, 처방 두 개 |
| `record-pages.spec.mjs` | 기록의 가이드, 건강, 어린이집 목록을 10개씩 나눠 보기, 돌아왔을 때 보던 쪽, 이어 받기 실패 |
| `two-guardians.spec.mjs` | 다른 보호자 화면 반영, 엇갈린 체크·취소, 재연결, 공유 해제, 조회 멈춤 |
| `push-child.spec.mjs` | 두 아이의 푸시, 푸시를 누르면 그 아이의 홈, 적던 글 확인, 종 알림 정각. 푸시 도착은 Chrome 개발자 도구 기능으로, 누르기는 서비스 워커 함수를 불러 흉내 내요 |

화면 문구만 보지 않고 API 요청값과 DB에 저장된 값도 함께 확인합니다.

- `tests/waiting.mjs`: 다른 PR의 수정이 있어야 통과하는 테스트를 이유와 함께 건너뜁니다. 그 PR이 merge되면 해당 줄을 `null`로 바꿉니다. 모두 돌리려면 `E2E_ALL=1`을 줍니다. 지금은 #260을 기다리는 `child-switch.spec.mjs`의 가이드 테스트 2개만 건너뜁니다.
- 24번 처방에서 아나프록스정은 이미 필요시라 묻지 않습니다. 부스코판당의정에만 “필요할 때만 쓰는 약인가요?”라고 묻고, 고른 답에 따라 저장된 횟수와 일정이 맞는지 봅니다.

브라우저는 CI와 로컬 모두 Playwright의 일반 Chromium(`channel: 'chromium'`)을 씁니다. 간이 브라우저인 headless shell에서는 알림 권한을 줘도 알림이 뜨지 않아 푸시 테스트가 실패합니다.

CI는 PR에서 한 번씩, dev와 main에 합쳐진 뒤에는 세 번씩 돌립니다. 실패해도 자동으로 다시 시도하지 않습니다.

## 로컬에서 돌리기

```bash
docker compose up -d mysql redis
# <DB_USER>는 .env의 DB_USER 값으로 바꿉니다. root가 아니면 이 권한이 있어야 테스트용 DB를 쓸 수 있습니다
docker compose exec mysql mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS ai_health_e2e; GRANT ALL PRIVILEGES ON ai_health_e2e.* TO '<DB_USER>'@'%';"

# 저장소 루트. DB_PASSWORD 등은 .env 값을 쓰고 DB 이름만 바꿉니다
export DB_HOST=localhost DB_NAME=ai_health_e2e REDIS_URL=redis://localhost:6379/0
uv sync --group app
uv run aerich upgrade

(cd frontend && npm ci && npm run build)
cd e2e
npm ci
npx playwright install chromium   # 설치된 Chrome을 쓰려면 대신 E2E_CHANNEL=chrome
npm test                          # 5번 반복은 npm run test:repeat
```

PowerShell에서는 `export` 대신 `$env:DB_NAME = "ai_health_e2e"`처럼 넣습니다.

실패하면 `playwright-report/`에 스크린샷, 화면 기록(trace), 화면 오류 목록이 남습니다. CI에서는 `e2e-report` 파일로 7일 동안 받을 수 있습니다.
