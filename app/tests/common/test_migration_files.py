"""마이그레이션 폴더에는 aerich가 만든 파일만 있어야 한다.

맥 iCloud(바탕화면·문서 동기화)가 만든 복사본("… 2.py")이 커밋되면, 기존 DB에서 aerich upgrade가 같은 마이그레이션을
다시 실행해 1091 오류로 멈추고 새 마이그레이션이 적용되지 않는다 (#106 리뷰).
"""

import re
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parents[2] / "core" / "db" / "migrations" / "models"
AERICH_NAME = re.compile(r"^\d+_\d{14}_[a-z0-9_]+\.py$")


def test_only_aerich_migration_files() -> None:
    files = [p.name for p in MIGRATIONS.glob("*.py") if p.name != "__init__.py"]
    assert files, "마이그레이션 파일을 찾지 못했어요"
    wrong = sorted(f for f in files if not AERICH_NAME.match(f))
    assert not wrong, f"aerich가 만든 형식이 아닌 파일 (복사본일 수 있어요): {wrong}"


def test_migration_numbers_are_unique_and_continuous() -> None:
    numbers = sorted(int(p.name.split("_", 1)[0]) for p in MIGRATIONS.glob("*.py") if AERICH_NAME.match(p.name))
    assert numbers == list(range(len(numbers))), f"번호가 겹치거나 빠졌어요: {numbers}"
