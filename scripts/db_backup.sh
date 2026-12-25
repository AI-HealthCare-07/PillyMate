#!/bin/bash
# 운영 DB 백업. 운영 서버(EC2)에서 실행한다. GitHub에는 이 스크립트만 있고, 백업 실행과 백업 파일은 GitHub에 없다.
# 사용법: db_backup.sh [daily|before-deploy]
#   daily         매일 자동 백업 (infra/systemd/pillymate-db-backup.timer가 부른다)
#   before-deploy 배포하면서 DB를 바꾸기 직전 백업
#
# 설정은 서버의 ~/project/backup.env에 둔다. .env는 배포할 때 통째로 덮어써서 따로 둔다.
#   BACKUP_BUCKET=백업 전용 버킷   (처방 사진 버킷과 다른 버킷)
#   AWS_REGION=버킷 리전
# 복원 방법: docs/guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md
set -Eeuo pipefail
umask 077

KIND=${1:-daily}
[[ "$KIND" == "daily" || "$KIND" == "before-deploy" ]] || { echo "사용법: db_backup.sh [daily|before-deploy]"; exit 2; }

cd "${PROJECT_DIR:-$HOME/project}"
if [[ -f backup.env ]]; then
  # shellcheck disable=SC1091
  source ./backup.env
fi
DB_CONTAINER=${DB_CONTAINER:-mysql}
LOCAL_KEEP_DAYS=${LOCAL_KEEP_DAYS:-3}
export AWS_REGION
PATH="$PATH:/snap/bin"  # snap으로 설치한 aws

say() { echo "[db-backup] $*"; }
fail() { say "실패: $*" >&2; exit 1; }

# ---------- 0. 오래된 서버 파일 지우기: 백업이 실패해도 한다 ----------
# 성공했을 때만 지우면 실패가 이어지는 동안 지운 정보가 안내한 기간(최대 5일)보다 오래 남는다
mkdir -p db-backups
for DIR in db-backups backups; do  # backups는 이 스크립트가 없을 때 배포 직전 백업을 두던 곳
  [[ -d "$DIR" ]] || continue
  find "$DIR" -type f \( -name '*.sql.gz' -o -name '*.part' \) -mmin "+$((LOCAL_KEEP_DAYS * 1440))" -delete \
    || say "오래된 백업을 지우지 못했습니다: $DIR" >&2
done

[[ -n "${BACKUP_BUCKET:-}" && -n "${AWS_REGION:-}" ]] || fail "backup.env에 BACKUP_BUCKET과 AWS_REGION이 필요합니다"

# 배포가 DB 구조를 바꾸는 동안 뜬 덤프는 앞뒤가 맞지 않을 수 있어, 배포가 끝나기를 기다린다.
# before-deploy는 배포 스크립트가 이미 이 잠금을 잡고 부르므로 다시 잡지 않는다.
if [[ "$KIND" == "daily" ]]; then
  exec 8>.deploy.lock
  flock -w "${LOCK_WAIT:-1800}" 8 || fail "배포가 끝나지 않아 백업하지 못했습니다"
fi

NAME="$KIND-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
FILE="db-backups/$NAME"
PART="$FILE.part"
find db-backups -name '*.part' -mmin +60 -delete
trap 'rm -f "$PART"' EXIT

# ---------- 1. 덤프 ----------
say "덤프 시작 ($KIND)"
# shellcheck disable=SC2016  # 비밀번호와 DB 이름은 mysql 컨테이너 안의 값을 쓴다
docker exec "$DB_CONTAINER" sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --no-tablespaces "$MYSQL_DATABASE"' \
  | gzip >"$PART" || fail "mysqldump가 끝까지 실행되지 않았습니다"

# ---------- 2. 검사: 통과한 것만 .sql.gz 이름을 얻는다 ----------
LAST_LINE=$(gzip -dc "$PART" | tail -n 1) || fail "압축 파일이 깨졌습니다"
[[ "$LAST_LINE" == "-- Dump completed"* ]] || fail "덤프가 중간에 끊겼습니다"
# 볼륨이 지워져 빈 DB가 새로 만들어져도 덤프는 성공한다. 그대로 두면 빈 백업이 쌓이는 동안 정상 백업이 만료된다
# shellcheck disable=SC2016  # 역따옴표는 mysqldump가 쓰는 표 이름 표시다
GUARDIAN_ROWS=$(gzip -dc "$PART" | grep -c '^INSERT INTO `guardian` ' || true)
((GUARDIAN_ROWS > 0)) || fail "보호자 정보가 한 건도 없습니다. DB가 비었는지 확인하세요"
mv "$PART" "$FILE"

# ---------- 3. 서버 밖으로 업로드 ----------
# S3가 SHA256을 다시 계산해 다르면 거절한다. 서버 권한은 새 파일 올리기뿐이라 백업을 읽거나 지우지 못한다
aws s3api put-object --bucket "$BACKUP_BUCKET" --key "db/$NAME" --body "$FILE" \
  --server-side-encryption AES256 --checksum-algorithm SHA256 --if-none-match '*' >/dev/null \
  || fail "S3에 올리지 못했습니다. 서버에는 $FILE 이 남아 있습니다"
say "완료: $NAME ($(du -h "$FILE" | cut -f1))"

# ---------- 4. 성공 신호: 26시간 동안 없으면 CloudWatch 경보가 메일을 보낸다 ----------
if [[ "$KIND" == "daily" ]]; then
  aws cloudwatch put-metric-data --namespace PillyMate/Backup --metric-name DailyBackupSuccess --value 1 \
    || say "백업은 됐지만 성공 신호를 보내지 못했습니다. 경보 메일이 올 수 있습니다" >&2
fi
