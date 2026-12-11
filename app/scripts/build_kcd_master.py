"""건강보험심사평가원 상병마스터 CSV → app/data/kcd_master.csv (질병분류기호 코드표, kcd_master.py가 읽는 파일).

실행 (저장소 루트에서. 키·.env는 필요 없다):
    uv run --no-sync python -m app.scripts.build_kcd_master --src ~/Downloads/건강보험심사평가원_상병마스터_20260331.csv
    ... --out /tmp/kcd_master.csv       # 다른 곳에 써 보기
    ... --data-date 2026-03-31          # 파일 이름에 날짜가 없을 때

- 받는 곳: https://www.data.go.kr/data/15067467/fileData.do (공공누리 제1유형: 출처표시). 원본은 저장소에 넣지 않는다.
- 원본은 cp949, 한 코드에 여러 행이 있다. 첫 행이 대표 병명이고 나머지는 다른 이름(J00 → 급성 비인두염[감기],
  코감기(급성), …)이라 첫 행만 남긴다. 완전코드·주상병·성별·나이는 한 코드의 모든 행에서 같다 (2026-03-31 판 확인).
- 양한방구분이 '한방'인 행(U 코드)은 뺀다. 나머지는 모두 '양·한방 공통'이다.
- 해마다 새 판을 받으면 check_known_values가 머리글·값과 위 전제(한 코드의 행이 붙어 있고 플래그가 같음)를 확인한다.
  어긋나면 멈춘다 (완전코드구분 != "N" 같은 규칙이 새 값을 조용히 바꾸거나, 다른 행을 조용히 버리지 않게).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path

from app.services.kcd_master import MASTER_DATA_DATE, MASTER_PATH, normalize_code
from app.services.public_data_csv import read_public_csv_rows

OUT_FIELDS = ("code", "name_ko", "complete", "main_dx_ok", "sex", "age_min", "age_max")
HERBAL_ONLY = "한방"
SEX = {"": "", "X": "F", "Y": "M"}  # 상병마스터 성별구분: X 여성, Y 남성
# 머리글 → 알려진 값 (None이면 아래 check_known_values에서 따로 확인: 코드 모양, 빈 병명, 숫자 나이)
KNOWN_VALUES: dict[str, set[str] | None] = {
    "상병기호": None,
    "한글명": None,
    "완전코드구분": {"", "N"},
    "주상병사용구분": {"", "N"},
    "성별구분": set(SEX),
    "상한연령": None,
    "하한연령": None,
    "양한방구분": {"양·한방 공통", HERBAL_ONLY},
}
AGE_FIELDS = ("상한연령", "하한연령")
# 한 코드의 모든 행에서 같아야 하는 칸 (첫 행만 남기므로, 다르면 다른 행의 값을 조용히 버리게 된다)
SAME_PER_CODE = ("완전코드구분", "주상병사용구분", "성별구분", "상한연령", "하한연령", "양한방구분")
_DATE_IN_NAME = re.compile(r"_(\d{8})\.csv$")
_DIGITS = re.compile(r"[0-9]+")  # str.isdigit()은 '²'·'①'도 숫자로 본다


def _cell(row: Mapping[str | None, str | None], field: str) -> str:
    return (row.get(field) or "").strip()


def check_known_values(rows: Iterable[Mapping[str | None, str | None]]) -> None:
    """머리글이 다 있고 값이 알려진 범위인지 확인한다. 아니면 무엇이 낯선지 적어 ValueError."""
    rows = list(rows)
    if not rows:
        raise ValueError("행이 하나도 없어요.")
    missing = [f for f in KNOWN_VALUES if f not in rows[0]]
    if missing:
        raise ValueError(f"머리글이 없어요: {', '.join(missing)}")
    problems: list[str] = []
    for field, known in KNOWN_VALUES.items():
        values = {_cell(r, field) for r in rows}
        if known is not None and (strange := values - known):
            problems.append(f"{field}에 모르는 값 {sorted(strange)[:5]}")
    for field in AGE_FIELDS:
        if not_numbers := sorted(v for v in {_cell(r, field) for r in rows} if v and not _DIGITS.fullmatch(v)):
            problems.append(f"{field}에 숫자가 아닌 값 {not_numbers[:5]}")
    # 코드는 이미 다듬어진 모양이어야 한다 ('J06.9'와 'J069'가 함께 있으면 하나가 다른 이름처럼 조용히 버려진다)
    if odd := sorted({c for r in rows if (c := _cell(r, "상병기호")) != normalize_code(c) or not c}):
        problems.append(f"상병기호 모양이 낯선 값 {odd[:5]}")
    if not all(_cell(r, "한글명") for r in rows):
        problems.append("한글명이 빈 행이 있어요")
    # 첫 행만 남기는 규칙의 전제: 한 코드의 행은 붙어 있고, SAME_PER_CODE 칸이 모두 같다
    seen: dict[str, tuple[str, ...]] = {}
    previous = None
    for r in rows:
        code = _cell(r, "상병기호")
        flags = tuple(_cell(r, f) for f in SAME_PER_CODE)
        if code in seen and code != previous:
            problems.append(f"{code}의 행이 떨어져 있어요")
        elif code in seen and seen[code] != flags:
            problems.append(f"{code}의 행마다 {', '.join(SAME_PER_CODE)} 값이 달라요")
        seen.setdefault(code, flags)
        previous = code
    if problems:
        more = f" 외 {len(problems) - 10}건" if len(problems) > 10 else ""
        raise ValueError("상병마스터 형식이 바뀌었어요: " + "; ".join(problems[:10]) + more)


def to_master_rows(rows: Iterable[Mapping[str | None, str | None]]) -> list[dict[str, str]]:
    """원본 행 → kcd_master.csv 행. 한방 행은 빼고, 같은 코드는 파일 순서대로 첫 행만 남긴다."""
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        if _cell(row, "양한방구분") == HERBAL_ONLY:
            continue
        code = normalize_code(_cell(row, "상병기호"))
        if not code or code in out:
            continue
        out[code] = {
            "code": code,
            "name_ko": _cell(row, "한글명"),
            "complete": "N" if _cell(row, "완전코드구분") == "N" else "Y",
            "main_dx_ok": "N" if _cell(row, "주상병사용구분") == "N" else "Y",
            "sex": SEX[_cell(row, "성별구분")],
            "age_min": _cell(row, "하한연령"),
            "age_max": _cell(row, "상한연령"),
        }
    return list(out.values())


def data_date_from_name(path: Path) -> str | None:
    """'…_상병마스터_20260331.csv' → '2026-03-31'. 이름에 날짜가 없으면 None."""
    m = _DATE_IN_NAME.search(path.name)
    return date.fromisoformat(f"{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}").isoformat() if m else None


def write_master(rows: list[dict[str, str]], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:  # BOM 없이: 첫 줄이 바로 머리글
        writer = csv.DictWriter(f, fieldnames=OUT_FIELDS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: r["code"]))


def main() -> None:
    parser = argparse.ArgumentParser(description="심평원 상병마스터 → 질병분류기호 코드표 CSV")
    parser.add_argument("--src", type=Path, required=True, help="data.go.kr에서 받은 상병마스터 CSV")
    parser.add_argument("--out", type=Path, default=MASTER_PATH, help=f"저장 위치 (기본 {MASTER_PATH})")
    parser.add_argument("--data-date", type=date.fromisoformat, help="데이터 날짜 (기본: 파일 이름의 8자리 날짜)")
    args = parser.parse_args()

    try:
        data_date = args.data_date.isoformat() if args.data_date else data_date_from_name(args.src)
        raw = read_public_csv_rows(args.src)
        check_known_values(raw)
    except ValueError as e:  # 파일 이름의 날짜가 틀림, 인코딩을 모름, 형식이 바뀜
        sys.exit(str(e))
    rows = to_master_rows(raw)
    write_master(rows, args.out)
    print(f"원본 {len(raw)}행 → 코드 {len(rows)}개를 {args.out}에 저장했어요. 데이터 날짜: {data_date or '모름'}")
    if data_date is None:
        print("주의: 파일 이름에 날짜가 없어요. --data-date로 데이터 날짜를 주세요.")
    elif data_date != MASTER_DATA_DATE:
        print(f"주의: app/services/kcd_master.py의 MASTER_DATA_DATE({MASTER_DATA_DATE})를 {data_date}로 고치세요.")


if __name__ == "__main__":
    main()
