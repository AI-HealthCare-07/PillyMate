# API 응답시간 측정

로컬 측정 전용 DB에 가상 자료를 만들고 API 응답시간을 잰다. 평소 쓰는 개발 DB는 쓰지 않는다.
가이드는 실제 Claude API 대신 정해진 시간 뒤 고정된 답을 돌려주는 모의 LLM(가짜 서버)으로 만들어 비용이 들지 않는다.
측정 결과는 [2026-12-30 API 응답시간 측정](../../docs/integration/experiments/2026-12-30_API_응답시간_측정_thgPwls98.md)에 정리했다.

| 파일 | 하는 일 |
| --- | --- |
| `seed_perf_data.py` | 가상 보호자 50명, 아이 100명, 처방 600건(아이마다 지난 처방 5건과 가이드 없는 최근 처방 1건), 약 1,800개, 복약 체크 22,500건, 알림, 건강기록, 집 약을 만든다. DB 이름에 `perf`가 없거나 이미 보호자 자료가 있으면 멈춘다 |
| `measure_latency.py` | AI를 부르지 않는 API 20개의 P50(중앙값), P95(95%가 끝난 시간), P99(99%가 끝난 시간)와 가이드 직렬 및 동시 생성 시간을 잰다. 대상 주소가 로컬(`127.0.0.1`, `localhost`)이 아니면 멈춘다 |
| `fake_llm.py` | 기본 5.5초(`FAKE_LLM_DELAY`로 조정 가능, 2026-12-26 실제 Haiku 5.5 가이드 평균 시간) 뒤 예시 답(`app/resources/guide/few_shot/ex1.json`)에 처방의 `medication_id`를 채워 돌려주는 모의 Claude 서버 |

## 실행

`uv`와 Docker가 필요하다. 아래 명령으로 측정 전용 MySQL(포트 `3399`, DB `pilly_perf`)과 Redis(포트 `6399`)를 띄우고, 환경 변수를 덮어써 평소 `.env`의 DB, 사진 저장소, 외부 API 키가 쓰이지 않게 한다(식약처 조회는 키가 없어 실패하고, 앱은 그 결과 없이 계속 동작한다). 그 뒤 테이블 생성과 가상 자료 입력을 진행한다. MySQL 컨테이너가 준비된 뒤 `aerich upgrade`부터 실행한다.

**사진 저장소 설정(`STORAGE_BACKEND`로 시작하는 줄)을 빼고 서버를 켜면 안 된다.** 앱은 켜지고 1분 뒤부터 DB의 어느 처방도 가리키지 않고 저장한 지 24시간이 지난 사진을 지운다. 측정 DB에는 평소 쓰던 처방이 없어서, 평소 저장소(`.local_storage`나 `.env`에 적힌 S3)에 연결되면 24시간이 지난 사진이 모두 지워질 수 있다. 그래서 빈 임시 폴더를 쓰고 자동 정리도 끈다.

`LLM_MODEL`은 모의 서버가 Haiku 호출 형식만 지원해서 Haiku로 정한다.

```bash
uv sync --group app --group dev
docker run -d --name pilly-perf-mysql -e MYSQL_ROOT_PASSWORD=perfpw -e MYSQL_DATABASE=pilly_perf -p 127.0.0.1:3399:3306 mysql:8.0 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
docker run -d --name pilly-perf-redis -p 127.0.0.1:6399:6379 redis:alpine

export ENV=local DB_HOST=127.0.0.1 DB_PORT=3399 DB_USER=root DB_PASSWORD=perfpw DB_NAME=pilly_perf
export REDIS_URL=redis://127.0.0.1:6399/0 SECRET_KEY=perf-only-secret-key-for-local-measurement-000
export LLM_MODEL=claude-haiku-5-5
export ANTHROPIC_API_KEY=fake ANTHROPIC_BASE_URL=http://127.0.0.1:8098 SMTP_HOST=
export MFDS_API_KEY= DATA_GO_KR_KEY= DUR_API_KEY=
export STORAGE_BACKEND=local LOCAL_STORAGE_DIR="$(mktemp -d)" PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS=0

uv run --no-sync aerich upgrade
uv run --no-sync python -m evals.api.seed_perf_data
```

서버 두 개(포트 `8098` 모의 LLM 서버, 포트 `8099` 운영 이미지 [app/Dockerfile](../../app/Dockerfile)과 같은 워커 3개의 FastAPI 서버)는 위 환경 변수를 넣은 터미널에서 각각 켠다.

```bash
uv run --no-sync uvicorn evals.api.fake_llm:app --port 8098
uv run --no-sync uvicorn app.main:app --port 8099 --workers 3
```

새 터미널에서 측정을 실행한다. 기본 대상 주소는 `http://127.0.0.1:8099`(`--base-url`로 변경 가능)이고, 본 측정 전에 API 20개를 3번씩 미리 호출해 첫 요청의 파일 읽기 시간을 뺀다.

- `api --out api.json`: AI를 부르지 않는 API 20개를 동시 사용자 1명, 10명, 30명일 때 각 60번씩(수준마다 1,200번) 잰다.
- `api --without-login --levels 10 30 --out api_without_login.json`: `POST /auth/login`을 뺀 API 19개를 동시 사용자 10명, 30명일 때 각 60번씩(수준마다 1,140번) 재서 로그인의 영향을 비교한다.
- `guide --out guide.json`: 가이드가 없는 서로 다른 처방 20건 중 10건은 한 건씩, 10건은 동시에 만들고, 동시에 만드는 전과 동안 로그인을 뺀 API 19개의 응답시간을 동시 사용자 10명으로 잰다.

```bash
uv run --no-sync python -m evals.api.measure_latency api --out api.json
uv run --no-sync python -m evals.api.measure_latency api --without-login --levels 10 30 --out api_without_login.json
uv run --no-sync python -m evals.api.measure_latency guide --out guide.json
```

`guide`는 앞쪽 보호자 20명의 첫째 아이 처방 20건에 가이드를 저장하므로, 같은 DB에서 다시 재면 결과가 달라진다. 다시 잴 때는 아래 명령으로 전용 컨테이너를 지우고 DB를 새로 만든다.

```bash
docker rm -f pilly-perf-mysql pilly-perf-redis
```
