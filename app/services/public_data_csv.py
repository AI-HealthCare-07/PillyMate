"""공공데이터 포털에서 받은 CSV 읽기.

공공데이터 파일은 cp949인 경우가 많아 utf-8-sig(BOM 포함 UTF-8)와 cp949를 차례로 시도한다.
행은 csv.DictReader가 준 그대로 돌려준다. 공백 다듬기·빈칸 처리·열 이름 바꾸기는 쓰는 쪽이 한다
(짧은 행이면 값이 None, 넘치는 칸이 있으면 None 키가 생길 수 있다).

쓰는 곳: drug_lookup.load_records (식약처 허가정보), app/scripts/build_kcd_master.py (심평원 상병마스터)
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

ENCODINGS = ("utf-8-sig", "cp949")


def read_public_csv_rows(path: str | Path) -> list[dict[str | None, str | None]]:
    raw = Path(path).read_bytes()
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"인코딩을 알 수 없어요: {path}")
    return list(csv.DictReader(io.StringIO(text, newline="")))  # 따옴표 안 줄바꿈(성상 등)이 있어도 한 줄로 읽는다
