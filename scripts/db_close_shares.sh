#!/bin/bash
# 백업을 복원하면 되살아나는 공유 링크와 초대를 모두 막는다. 운영 서버(EC2)에서 실행한다.
# 백업 뒤에 해제한 링크인지 확실히 가릴 수 없는 경우가 있어, 골라내지 않고 모두 막는다. 필요한 사람은 새로 만든다.
# 사용법: db_close_shares.sh <백업을 복원한 DB>                백업 뒤의 부보호자 연결 해제를 이미 맞춘 경우 (db_redelete.sh가 부른다)
#         db_close_shares.sh <백업을 복원한 DB> --caregivers   부보호자 연결도 모두 끊는다 (쓰던 DB를 읽을 수 없을 때)
#         db_close_shares.sh --check <DB>                      열린 링크가 있는지 보기만 한다. 있으면 실패로 끝난다
# 복구 순서: docs/guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md
set -Eeuo pipefail

CHECK_ONLY=false
if [[ "${1:-}" == "--check" ]]; then CHECK_ONLY=true; shift; fi
TARGET=${1:?DB 이름이 필요합니다}
CAREGIVERS=${2:-}
DB_CONTAINER=${DB_CONTAINER:-mysql}
[[ "$TARGET" =~ ^[A-Za-z0-9_]+$ ]] || { echo "DB 이름이 이상합니다"; exit 2; }
[[ -z "$CAREGIVERS" || "$CAREGIVERS" == "--caregivers" ]] || { echo "모르는 옵션입니다: $CAREGIVERS"; exit 2; }

# shellcheck disable=SC2016  # 비밀번호는 mysql 컨테이너 안의 값을 쓴다
sql() { docker exec -i "$DB_CONTAINER" sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql --default-character-set=utf8mb4 -uroot -N'; }

if [[ "$CHECK_ONLY" == "false" ]]; then
  # 운영 중인 DB에 하면 지금 쓰는 링크가 모두 끊긴다
  IN_USE=$(docker exec "$DB_CONTAINER" printenv MYSQL_DATABASE)
  [[ "$TARGET" != "$IN_USE" ]] || { echo "운영 DB에는 하지 않습니다. 복원용 DB를 넣으세요"; exit 2; }
  DISCONNECT=""
  if [[ -n "$CAREGIVERS" ]]; then DISCONNECT="DELETE FROM child_caregiver; SELECT '부보호자 연결 끊음', ROW_COUNT();"; fi
  sql <<EOSQL
USE \`$TARGET\`;
START TRANSACTION;
UPDATE temporary_share SET revoked_at = '2000-01-01', session_token_hash = NULL
 WHERE revoked_at IS NULL OR session_token_hash IS NOT NULL;
SELECT '돌보미 링크 막음', ROW_COUNT();
UPDATE medication_request SET share_token_hash = NULL WHERE share_token_hash IS NOT NULL;
SELECT '투약의뢰서 링크 막음', ROW_COUNT();
UPDATE child_invite SET revoked_at = '2000-01-01' WHERE accepted_at IS NULL AND revoked_at IS NULL;
SELECT '부보호자 초대 막음', ROW_COUNT();
UPDATE child_consent_link SET expires_at = '2000-01-01' WHERE used_at IS NULL AND expires_at > '2000-01-01';
SELECT '아이 본인 동의 링크 막음', ROW_COUNT();
$DISCONNECT
COMMIT;
EOSQL
fi

OPEN=$(sql <<EOSQL
USE \`$TARGET\`;
SELECT (SELECT COUNT(*) FROM temporary_share WHERE revoked_at IS NULL OR session_token_hash IS NOT NULL)
     + (SELECT COUNT(*) FROM medication_request WHERE share_token_hash IS NOT NULL)
     + (SELECT COUNT(*) FROM child_invite WHERE accepted_at IS NULL AND revoked_at IS NULL)
     + (SELECT COUNT(*) FROM child_consent_link WHERE used_at IS NULL AND expires_at > '2000-01-01');
EOSQL
)
[[ "$OPEN" == "0" ]] || { echo "열린 공유 링크가 ${OPEN}개 남아 있습니다. 앱을 띄우지 마세요"; exit 1; }
echo "열린 공유 링크 없음: $TARGET"
