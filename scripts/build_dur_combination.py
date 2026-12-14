"""DUR 병용금기 공개 CSV → 가이드가 찾는 로컬 표(app/data/dur_combination.json.gz) + 생성 기록(manifest).

출처: 공공데이터포털 15089525 '한국의약품안전관리원_병용금기약물' (CSV, cp949, 무료).
라이선스: 공공누리 제2유형 (출처표시, 상업적 이용금지). 라이선스 확인 전에는 만든 파일을 Git에 넣지 않는다(.gitignore).

    uv run python scripts/build_dur_combination.py ~/Downloads/한국의약품안전관리원_병용금기약물_20260731.csv

- 같은 원본이면 같은 표가 나온다(바이트 단위): 정렬해서 쓰고 gzip 시각을 0으로 둔다. 만든 시각은 manifest에만 적는다.
- manifest: 원본·표 sha256, 원본 크기·건수, 가장 최근 고시적용일, 제품·성분·쌍 수, 비고(조건) 목록, 검증 문제.
- 검증: 칸 이름, 성분코드·제품코드 형식, 한 제품코드에 성분코드 하나, 한 성분 쌍에 비고 하나, 원본 2,000행 표본이 표에서 같은
  사유·비고로 나오는지. 문제가 있으면 표를 만들되 종료 코드 1로 알린다.
- 제품코드(보험코드)는 CSV에 숫자로 저장돼 앞자리 0이 빠진 것('75700010')이 있어 9자리로 채운다.
- 고시가 바뀌면 새 CSV로 다시 만든다. 가이드는 표가 없으면 DUR 확인을 건너뛴다(dur_combination.status()).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import random
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

COLUMNS = [
    *("성분명A", "성분코드A", "제품코드A", "제품명A", "업소명A", "구분A"),
    *("성분명B", "성분코드B", "제품코드B", "제품명B", "업소명B", "구분B"),
    *("고시번호", "고시적용일", "금기사유", "비고"),
]
CODE9 = re.compile(
    r"^[0-9A-Z]\d{5}[A-Z]{3}$"
)  # 주성분코드: 성분 4 + 함량 2 + 경로 1(A 내복·B 주사·C 외용·D 기타) + 제형 2
PROD9 = re.compile(r"^\d{9}$")  # 제품코드 = 보험코드
SOURCE = "공공데이터포털 15089525 한국의약품안전관리원_병용금기약물"
LICENSE = "공공누리 제2유형 (출처표시, 상업적 이용금지)"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "app" / "data"
SAMPLE = 2000


def _collect(rows: list[dict[str, str]]) -> tuple[dict, dict, dict, list[str], dict[str, int]]:
    """(제품코드 → 성분코드, 성분코드 → 성분명, 성분 쌍 → {(사유, 비고)}, 고시적용일, 형식 문제 수)."""
    prod: dict[str, str] = {}
    names: dict[str, str] = {}
    pairs: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
    dates: list[str] = []
    bad: dict[str, int] = defaultdict(int)
    for r in rows:
        a, b = r["성분코드A"].strip(), r["성분코드B"].strip()
        for side, code in (("A", a), ("B", b)):
            p = r[f"제품코드{side}"].strip().zfill(9)  # 숫자로 저장돼 앞자리 0이 빠진 코드 (075700010 → 75700010)
            if not CODE9.match(code):
                bad["성분코드 형식"] += 1
            if not PROD9.match(p):
                bad["제품코드 형식"] += 1
            elif prod.setdefault(p, code) != code:
                bad["한 제품코드에 성분코드 둘 이상"] += 1
            names[code] = r[f"성분명{side}"].strip()
        if not r["금기사유"].strip():
            bad["금기사유 빈칸"] += 1
        if a == b:
            bad["같은 성분끼리"] += 1
            continue
        pairs[(min(a, b), max(a, b))].add((r["금기사유"].strip(), r["비고"].strip()))
        dates.append(r["고시적용일"].strip())
    return prod, names, pairs, dates, dict(bad)


def _table(prod: dict, names: dict, pairs: dict) -> dict[str, Any]:
    reasons = sorted({x for v in pairs.values() for x, _ in v})
    notes = sorted({n for v in pairs.values() for _, n in v})
    ri, ni = {x: i for i, x in enumerate(reasons)}, {x: i for i, x in enumerate(notes)}
    return {
        "format_version": 1,
        "products": dict(sorted(prod.items())),
        "ingredients": dict(sorted(names.items())),
        "reasons": reasons,
        "notes": notes,
        "pairs": [[a, b, sorted([ri[x], ni[n]] for x, n in v)] for (a, b), v in sorted(pairs.items())],
    }


def _sample_misses(rows: list[dict[str, str]], table: dict[str, Any]) -> int:
    """원본 행을 무작위로 뽑아 표에서 같은 사유·비고가 나오는지."""
    reasons, notes = table["reasons"], table["notes"]
    lookup = {(a, b): {(reasons[i], notes[j]) for i, j in v} for a, b, v in table["pairs"]}
    rng = random.Random(0)
    miss = 0
    for r in rng.sample(rows, min(SAMPLE, len(rows))):
        a, b = sorted((r["성분코드A"].strip(), r["성분코드B"].strip()))
        if a != b and (r["금기사유"].strip(), r["비고"].strip()) not in lookup.get((a, b), set()):
            miss += 1
    return miss


def build(src: Path, out_dir: Path) -> dict[str, Any]:
    """표와 manifest를 쓰고 manifest를 돌려준다."""
    raw = src.read_bytes()
    text = raw.decode("cp949")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    problems: list[str] = [] if reader.fieldnames == COLUMNS else [f"칸 이름이 다름: {reader.fieldnames}"]
    prod, names, pairs, dates, bad = _collect(rows)
    table = _table(prod, names, pairs)
    body = json.dumps(table, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "dur_combination.json.gz").write_bytes(gzip.compress(body, mtime=0))
    if miss := _sample_misses(rows, table):
        problems.append(f"표본 행 중 표에서 못 찾은 행 {miss}")
    if bad:
        problems.append(f"형식 문제: {bad}")
    if mixed := sum(len({n for _, n in v}) > 1 for v in pairs.values()):
        problems.append(f"한 성분 쌍에 비고가 둘 이상인 쌍 {mixed} (조건이 섞일 수 있음)")
    manifest = {
        "source": SOURCE,
        "license": LICENSE,
        "source_file": src.name,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw),
        "records": len(rows),
        "latest_notice_date": max(dates, default=""),
        "products": len(prod),
        "ingredient_codes": len(names),
        "pairs": len(pairs),
        "reasons": len(table["reasons"]),
        "notes": table["notes"],
        "output_sha256": hashlib.sha256(body).hexdigest(),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "problems": problems,
    }
    (out_dir / "dur_combination.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return manifest


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    manifest = build(Path(sys.argv[1]).expanduser(), out_dir)
    print(json.dumps({k: v for k, v in manifest.items() if k != "notes"}, ensure_ascii=False, indent=1))
    return 1 if manifest["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
