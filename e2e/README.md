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
| `dose-save.spec.mjs` | 홈·달력·알림창 저장, 저장 전 실패, 응답 유실, 체크 직후 취소, 처방 두 개 |
| `two-guardians.spec.mjs` | 다른 보호자 화면 반영, 엇갈린 체크·취소, 재연결, 공유 해제, 조회 멈춤 |

화면 문구만 보지 않고 API 요청값과 DB에 저장된 값도 함께 확인합니다.

- `tests/waiting.mjs`: 다른 PR의 수정이 있어야 통과하는 테스트를 이유와 함께 건너뜁니다. 그 PR이 merge되면 해당 줄을 `null`로 바꿉니다. 모두 돌리려면 `E2E_ALL=1`을 줍니다. 지금은 #260을 기다리는 `child-switch.spec.mjs`의 가이드 테스트 2개만 건너뜁니다.
- `[예상 실패: 정책 미결정]`이 붙은 테스트는 OCR 판별 정책을 정하기 전이라 마지막 비교의 실패를 예상합니다(`test.fail`). 목록에는 `x`나 `✘`로 나오지만 Playwright는 `passed`에 넣어 셉니다. **모두 켠 뒤의 `21 passed`는 정상 통과 20개 + 예상 실패 1개**이고(#260을 기다리는 동안은 `19 passed, 2 skipped`), 24번 문제가 해결됐다는 뜻이 아닙니다. 로그인·업로드·등록이 깨지거나 정책이 바뀌어 통과하면 빨간불이 납니다.

CI는 PR에서 한 번씩, dev·main에 합쳐진 뒤에는 세 번씩 돌립니다. 세 번씩 돌리면 숫자도 3배라 모두 켠 뒤에는 `63 passed`(정상 통과 60 + 예상 실패 3)입니다. 실패해도 자동으로 다시 시도하지 않습니다.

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
