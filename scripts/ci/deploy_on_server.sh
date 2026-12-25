#!/bin/bash
# 운영 서버 안에서 실행되는 배포 스크립트. GitHub Actions(.github/workflows/deploy.yml)가 부른다.
# 사용법: deploy.sh <버전> <꺼내 둔 묶음 폴더>
#
# 저장소가 공개라 Actions 기록도 누구나 볼 수 있다. 화면에는 단계 이름만 찍고,
# 자세한 출력(주소·SQL이 섞일 수 있음)은 서버의 ~/project/deploy-logs에만 남긴다.
set -Eeuo pipefail
umask 077

VERSION=${1:?버전이 필요합니다}
RELEASE=${2:?묶음 폴더가 필요합니다}
PROJECT=${PROJECT_DIR:-$HOME/project}
HEALTH_TRIES=${HEALTH_TRIES:-60}
HEALTH_WAIT=${HEALTH_WAIT:-3}

[[ "$VERSION" =~ ^[0-9a-f]{12}$ ]] || { echo "버전 형식이 다릅니다"; exit 1; }
cd "$PROJECT"

exec 9>.deploy.lock
flock -n 9 || { echo "다른 배포가 진행 중입니다"; exit 1; }

mkdir -p deploy-logs backups previous
LOG="deploy-logs/$(date +%Y%m%d-%H%M%S)-$VERSION.log"
exec 3>&1 >>"$LOG" 2>&1
say() { echo "$*" >&3; echo "== $*"; }

read_env() { grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- | tr -d "\"'\r"; }

SWAPPED=false
DB_CHANGE=none # none: 바꾸지 않음, running: 바꾸는 중, done: 모두 적용함

# DB를 바꾼 뒤 실패했을 때, 지금 켜져 있는 이전 버전이 바뀐 DB와 맞는지 비교해 알린다
# shellcheck disable=SC2329  # on_error가 부른다
report_db() {
  local result=0
  [[ "$DB_CHANGE" != "none" ]] || return 0
  if [[ "$DB_CHANGE" == "running" ]]; then
    say "[DB 확인 필요] DB를 바꾸는 중에 실패해서 DB 구조가 일부만 바뀌었을 수 있습니다. 정리하기 전에는 다시 배포하지 마세요"
  else
    say "[DB 확인 필요] DB 변경은 적용된 채로 남아 있습니다"
  fi
  timeout 60 docker exec -i fastapi uv run --no-sync python - <"$RELEASE/check_db_schema.py" || result=$?
  case "$result" in
    0) say "이전 버전과 지금 DB 구조를 비교해 문제를 찾지 못했습니다 (자료형과 데이터는 비교하지 않음)" ;;
    3) say "[DB 복구 필요] 이전 버전이 지금 DB 구조와 맞지 않습니다" ;;
    *) say "이전 버전과 DB 구조가 맞는지 비교하지 못했습니다. 직접 확인해 주세요" ;;
  esac
  say "다음에 할 일: 자동 배포 설정 문서의 '5. 배포가 실패하거나 중단됐을 때'"
}

# shellcheck disable=SC2329  # 아래 trap이 부른다
on_error() {
  local code=$?
  # $( ) 안에서 실패하면 안쪽과 바깥쪽에서 두 번 불린다. 되돌리기는 바깥쪽에서 한 번만 한다
  if ((BASH_SUBSHELL > 0)); then exit "$code"; fi
  trap - ERR
  set +e
  say "실패했습니다. 자세한 내용은 서버의 ~/project/$LOG 에 있습니다"
  if [[ "$SWAPPED" == "true" ]]; then
    say "이전 버전으로 되돌립니다 (DB는 되돌리지 않습니다)"
    cp -p previous/.env .env
    cp -p previous/docker-compose.yml docker-compose.yml
    cp previous/default.conf nginx/default.conf
    if [[ -d frontend.old ]]; then
      rm -rf frontend.new
      mv frontend frontend.new
      mv frontend.old frontend
    fi
    docker compose up -d --no-deps fastapi push-scheduler
    docker compose up -d --no-deps --force-recreate nginx
    if wait_healthy; then say "이전 버전으로 되돌렸습니다"; else say "되돌린 뒤에도 응답이 없습니다. 서버를 직접 확인해 주세요"; fi
  elif [[ "$DB_CHANGE" == "none" ]]; then
    say "운영 중인 서비스와 DB는 바꾸지 않았습니다"
  else
    say "서비스는 이전 버전 그대로입니다"
  fi
  report_db
  exit "$((code == 0 ? 1 : code))"
}

wait_healthy() {
  local i
  for ((i = 0; i < HEALTH_TRIES; i++)); do
    if docker exec fastapi python -c \
      "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/health', timeout=5)" 2>/dev/null; then
      return 0
    fi
    sleep "$HEALTH_WAIT"
  done
  return 1
}
trap on_error ERR

# ---------- 1. 준비: 여기서 실패하면 운영 서비스는 그대로다 ----------
OLD_VERSION=$(read_env APP_VERSION)
IMAGE="$(read_env DOCKER_USER)/$(read_env DOCKER_REPOSITORY)"
DOMAIN=$(awk '$1 == "server_name" { sub(/;$/, "", $2); print $2; exit }' nginx/default.conf)
[[ -n "$OLD_VERSION" && "$IMAGE" != "/" && "$DOMAIN" =~ ^[A-Za-z0-9.-]+$ ]]
# 인증서가 없는 http 서버에 https 설정을 올리면 nginx가 꺼지므로 막는다
grep -q "listen 443" nginx/default.conf

sed -E "s|server_name .*|server_name $DOMAIN;|; s|/etc/letsencrypt/live/[^/]*|/etc/letsencrypt/live/$DOMAIN|" \
  "$RELEASE/nginx.conf" >"$RELEASE/default.conf"

# 셸에서 준 APP_VERSION이 .env 값보다 먼저 쓰인다
new_compose() { APP_VERSION="$VERSION" docker compose --project-directory "$PROJECT" -f "$RELEASE/docker-compose.yml" "$@"; }
new_compose config -q

say "새 이미지 받기"
new_compose pull fastapi push-scheduler

say "nginx 설정 검사"
docker run --rm --network ws -v "$RELEASE/default.conf:/etc/nginx/conf.d/default.conf:ro" \
  -v certbot-conf:/etc/letsencrypt:ro nginx:latest nginx -t

# ---------- 2. DB 변경: 적용할 것이 있을 때만, 백업부터 ----------
HEADS=$(new_compose run --rm --no-deps -T fastapi uv run --no-sync aerich heads)
echo "$HEADS"
if grep -q "No available heads" <<<"$HEADS"; then
  say "DB 변경 없음"
else
  say "DB 변경 있음: 백업"
  if [[ -f backup.env ]]; then
    # 서버에 백업이 설치되어 있으면(#281) S3에도 남긴다. 덤프가 끊기거나 업로드가 실패하면 여기서 멈춘다
    bash ./db_backup.sh before-deploy
  else
    BACKUP="backups/$(date +%Y%m%d-%H%M%S)-before-$VERSION.sql.gz"
    # shellcheck disable=SC2016  # 비밀번호와 DB 이름은 mysql 컨테이너 안의 값을 쓴다
    docker exec mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --no-tablespaces "$MYSQL_DATABASE"' \
      | gzip >"$BACKUP.part"
    # 중간에 끊긴 덤프로는 되돌릴 수 없으니 DB를 바꾸지 않고 멈춘다
    [[ "$(gzip -dc "$BACKUP.part" | tail -n 1)" == "-- Dump completed"* ]]
    mv "$BACKUP.part" "$BACKUP"
  fi
  say "DB 변경 적용"
  DB_CHANGE=running
  new_compose run --rm --no-deps -T fastapi uv run --no-sync aerich upgrade
  DB_CHANGE=done
fi

# 되돌리기(예전 버전으로 다시 배포)는 적용할 DB 변경이 없어 위를 그냥 지나온다. 바뀐 DB에서 오류를 낼 버전이면
# 서비스를 바꾸기 전에 여기서 멈춘다. 비교하지 못했을 때도 맞는지 알 수 없으므로 멈춘다 (#283 리뷰)
say "배포할 버전과 DB 구조 비교"
SCHEMA=0
new_compose run --rm --no-deps -T fastapi uv run --no-sync python - <"$RELEASE/check_db_schema.py" || SCHEMA=$?
case "$SCHEMA" in
  0) ;;
  3) say "[배포 중단] 배포할 버전이 지금 DB 구조와 맞지 않습니다" ;;
  *) say "[배포 중단] 배포할 버전과 DB 구조가 맞는지 비교하지 못했습니다" ;;
esac
[[ "$SCHEMA" == "0" ]]

# ---------- 3. 바꾸기: 여기서부터 실패하면 이전 버전으로 되돌린다 ----------
say "새 버전으로 바꾸기"
cp -p .env docker-compose.yml previous/
cp nginx/default.conf previous/default.conf
rm -rf frontend.new frontend.old
cp -R "$RELEASE/frontend" frontend.new
chmod -R a+rX frontend.new

SWAPPED=true
sed -i "s|^APP_VERSION=.*|APP_VERSION=$VERSION|" .env
cp "$RELEASE/docker-compose.yml" docker-compose.yml
cat "$RELEASE/default.conf" >nginx/default.conf
mv frontend frontend.old
mv frontend.new frontend

docker compose up -d --no-deps fastapi push-scheduler
say "서버 응답 기다리기"
wait_healthy
# 프론트 폴더를 바꿔 끼웠고 fastapi 주소도 바뀌어서 reload가 아니라 다시 만든다
docker compose up -d --no-deps --force-recreate nginx

# ---------- 4. 확인 ----------
say "화면과 API 확인"
# nginx가 막 떴을 때는 연결이 잠깐 끊길 수 있어 다시 시도한다
check_url() { curl -s -o /dev/null -w '%{http_code}' --retry 10 --retry-delay 2 --retry-all-errors -m 10 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN$1"; }
[[ "$(check_url /)" == "200" ]]
# 로그인하지 않은 요청이라 401이 정상이다. 502·504면 nginx와 fastapi가 이어지지 않은 것이다
[[ "$(check_url /api/v1/me)" == "401" ]]
[[ "$(docker inspect -f '{{.State.Running}} {{.RestartCount}}' push-scheduler)" == "true 0" ]]

trap - ERR
set +e
# ---------- 5. 정리: 지금 버전과 바로 전 버전 이미지만 남긴다 ----------
docker image ls "$IMAGE" --format '{{.Tag}}' | grep -vxE "app-($VERSION|$OLD_VERSION)" \
  | sed "s|^|$IMAGE:|" | xargs -r docker image rm
find backups -name '*.part' -delete
# 백업에는 지운 정보도 들어 있어 오래 두지 않는다 (안내 문구: 백업에는 최대 5일)
find backups -name '*.sql.gz' -mmin +4320 -delete
find deploy-logs -name '*.log' | sort -r | tail -n +21 | xargs -r rm --
say "배포 완료: $VERSION"
exit 0
