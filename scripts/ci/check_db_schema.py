"""이 스크립트를 실행한 컨테이너의 앱 버전이 지금 DB 구조와 맞는지 비교한다. 읽기만 한다.

배포 스크립트(deploy_on_server.sh)가 두 번 쓴다:
- 버전을 바꾸기 전, 배포할 버전으로 (예전 버전으로 되돌릴 때 바뀐 DB와 맞지 않으면 멈추려고)
- DB 변경 뒤에 실패했을 때, 켜져 있는 이전 버전으로 (DB 복구가 필요한지 알리려고)

종료 코드: 0 = 문제를 찾지 못함, 3 = 맞지 않음, 그 밖 = 비교하지 못함.
표와 열이 있는지, 앱이 모르는 필수 열이 생겼는지만 본다. 자료형과 데이터는 비교하지 않는다.
"""

import asyncio
import sys

from tortoise import Tortoise

from app.core.db.databases import TORTOISE_ORM

MISMATCH = 3

COLUMNS_SQL = """
SELECT TABLE_NAME AS t, COLUMN_NAME AS c,
       (IS_NULLABLE = 'NO' AND COLUMN_DEFAULT IS NULL AND EXTRA = '') AS must_fill
FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()
"""


async def find_problems() -> list[str]:
    await Tortoise.init(config=TORTOISE_ORM)
    try:
        rows = await Tortoise.get_connection("default").execute_query_dict(COLUMNS_SQL)
        tables: dict[str, dict[str, bool]] = {}
        for row in rows:
            tables.setdefault(row["t"], {})[row["c"]] = bool(row["must_fill"])

        problems = []
        for models in Tortoise.apps.values():
            for model in models.values():
                table = model._meta.db_table
                if table not in tables:
                    problems.append(f"표가 없음: {table}")
                    continue
                known = set(model._meta.fields_db_projection.values())
                actual = tables[table]
                problems += [f"열이 없음: {table}.{c}" for c in sorted(known - actual.keys())]
                # 이 버전은 이 열을 채우지 않으므로 새로 저장할 때 실패한다
                problems += [
                    f"앱이 모르는 필수 열: {table}.{c}"
                    for c, must_fill in sorted(actual.items())
                    if must_fill and c not in known
                ]
        return problems
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    found = asyncio.run(find_problems())
    print("\n".join(found) or "문제를 찾지 못함")
    sys.exit(MISMATCH if found else 0)
