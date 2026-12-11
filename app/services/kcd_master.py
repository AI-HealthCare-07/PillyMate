"""질병분류기호(KCD) 코드표: 건강보험심사평가원 상병마스터를 줄인 app/data/kcd_master.csv.

출처: 건강보험심사평가원 상병마스터 (공공데이터포털 15067467, 공공누리 제1유형: 출처표시)
      https://www.data.go.kr/data/15067467/fileData.do
데이터: 건강보험심사평가원_상병마스터_20260331.csv (KCD 9차 반영). 연 1회 갱신된다.
만들기: uv run --no-sync python -m app.scripts.build_kcd_master --src <받은 CSV>
        파일을 새로 받으면 MASTER_DATA_DATE도 함께 고친다.

kcd_master.csv 열: code, name_ko(대표 병명), complete(완전코드 Y/N), main_dx_ok(주상병 가능 Y/N),
                   sex(빈칸/F/M), age_min·age_max(청구 가능 나이, 세)

이 모듈은 import할 때 설정(config)이나 DB를 부르지 않는다 (스크립트와 DB 없는 테스트가 그대로 쓴다).
"""

from __future__ import annotations

import re
from pathlib import Path

MASTER_PATH = Path(__file__).resolve().parents[1] / "data" / "kcd_master.csv"  # app/data/kcd_master.csv
MASTER_SOURCE = "건강보험심사평가원 상병마스터 (공공누리 제1유형)"
MASTER_DATA_DATE = "2026-03-31"

_NOT_CODE = re.compile(r"[^A-Z0-9]")


def normalize_code(text: str) -> str:
    """질병분류기호 다듬기: 대문자로, 영문·숫자만 남긴다. ' j06.9 ' → 'J069'."""
    return _NOT_CODE.sub("", text.upper())
