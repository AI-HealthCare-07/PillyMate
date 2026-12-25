#!/bin/bash
# 백업을 복원한 뒤, 백업 다음에 지워진 정보를 다시 지운다. 운영 서버(EC2)에서 실행한다.
# 백업을 복원하면 그 뒤에 탈퇴·삭제·동의 철회한 사람의 정보가 되살아나기 때문이다.
# 사용법: db_redelete.sh <백업을 복원한 DB> <사고 직전까지 쓰던 DB>
#   두 DB가 같은 MySQL에 있고, 쓰던 DB를 읽을 수 있을 때만 쓴다. 쓰던 DB는 읽기만 한다.
#   지운 데이터를 되찾으려고 복원한 경우에는 쓰지 않는다 (되찾을 데이터까지 다시 지운다).
# 복구 순서: docs/guides/2026-12-24_DB_백업과_장애_복구_JR1121-oss.md
set -Eeuo pipefail

RESTORED=${1:?복원한 DB 이름이 필요합니다}
CURRENT=${2:?쓰던 DB 이름이 필요합니다}
DB_CONTAINER=${DB_CONTAINER:-mysql}
[[ "$RESTORED" =~ ^[A-Za-z0-9_]+$ && "$CURRENT" =~ ^[A-Za-z0-9_]+$ ]] || { echo "DB 이름이 이상합니다"; exit 2; }

# shellcheck disable=SC2016  # 비밀번호는 mysql 컨테이너 안의 값을 쓴다
sql() { docker exec -i "$DB_CONTAINER" sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql --default-character-set=utf8mb4 -uroot -N'; }

# 복원한 DB에 운영 서비스가 붙어 있거나 순서를 바꿔 넣으면 멀쩡한 정보를 지운다
IN_USE=$(docker exec "$DB_CONTAINER" printenv MYSQL_DATABASE)
[[ "$RESTORED" != "$IN_USE" && "$RESTORED" != "$CURRENT" ]] || { echo "첫 번째에는 새로 만든 복원용 DB를 넣으세요"; exit 2; }
# 쓰던 DB가 비었으면 '모두 지워졌다'고 보고 전부 지우게 된다
ROWS=$(sql <<<"SELECT COUNT(*) FROM \`$CURRENT\`.guardian;")
((ROWS > 0)) || { echo "쓰던 DB에 보호자가 없습니다. 비교할 수 없어 멈춥니다"; exit 1; }

# 두 DB에 모두 있는 표에서, 복원한 DB에만 있는 줄 = 백업 뒤에 지워진 줄
DELETES=$(sql <<EOSQL
SET SESSION group_concat_max_len = 1000000;
SELECT CONCAT('DELETE r FROM \`$RESTORED\`.\`', r.table_name, '\` r LEFT JOIN \`$CURRENT\`.\`', r.table_name,
              '\` c ON c.\`', r.column_name, '\` = r.\`', r.column_name, '\` WHERE c.\`', r.column_name, '\` IS NULL;',
              ' SELECT ''', r.table_name, ''', ROW_COUNT();')
  FROM information_schema.key_column_usage r
  JOIN information_schema.key_column_usage c
    ON c.table_schema = '$CURRENT' AND c.table_name = r.table_name
   AND c.constraint_name = 'PRIMARY' AND c.column_name = r.column_name
 WHERE r.table_schema = '$RESTORED' AND r.constraint_name = 'PRIMARY' AND r.table_name <> 'aerich'
 ORDER BY r.table_name;
EOSQL
)
[[ -n "$DELETES" ]] || { echo "비교할 표가 없습니다"; exit 1; }

echo "표 이름과 다시 지운 줄 수 (함께 지워진 하위 기록은 세지 않는다)"
sql <<EOSQL
USE \`$RESTORED\`;
START TRANSACTION;
$DELETES
-- 동의 철회는 줄을 지우지 않고 시각만 남기므로 따로 맞춘다
UPDATE \`$RESTORED\`.child_consent r JOIN \`$CURRENT\`.child_consent c USING (consent_id)
   SET r.withdrawn_at = c.withdrawn_at WHERE c.withdrawn_at IS NOT NULL AND r.withdrawn_at IS NULL;
SELECT '동의 철회', ROW_COUNT();
UPDATE \`$RESTORED\`.child r JOIN \`$CURRENT\`.child c USING (child_id)
   SET r.allergies = IF(c.allergies IS NULL, NULL, r.allergies), r.notes = IF(c.notes IS NULL, NULL, r.notes)
 WHERE (c.allergies IS NULL AND r.allergies IS NOT NULL) OR (c.notes IS NULL AND r.notes IS NOT NULL);
SELECT '알레르기·특이사항 비움', ROW_COUNT();
COMMIT;
EOSQL
# 링크 해제는 줄을 지우지 않아 위의 비교로는 맞춰지지 않는다
"$(dirname "$0")/db_close_shares.sh" "$RESTORED"
echo "완료"
