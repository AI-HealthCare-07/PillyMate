"""소아 다빈도 질병분류기호 순위표 스크립트 (심평원 통계 API는 부르지 않는다)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "rank_pediatric_diseases", ROOT / "scripts/rag/rank_pediatric_diseases.py"
)
r = importlib.util.module_from_spec(spec)
sys.modules["rank_pediatric_diseases"] = r
spec.loader.exec_module(r)

XML = (
    "<response><header><resultCode>00</resultCode></header><body><items>"
    "<item><age>0_9세</age><ptntCnt>100</ptntCnt><sex>남</sex></item>"
    "<item><age>0_9세</age><ptntCnt>90</ptntCnt><sex>여</sex></item>"
    "<item><age>10_19세</age><ptntCnt>5</ptntCnt><sex>남</sex></item>"
    "</items></body></response>"
)


def test_parse_stats_adds_both_sexes():
    assert r.parse_stats(XML) == ("00", {"0_9세": 190, "10_19세": 5})


def test_busy_server_code_is_not_ok():
    assert r.parse_stats("<response><header><resultCode>99</resultCode></header><body/></response>") == ("99", {})


def test_rank_gives_ties_the_same_place_and_skips_zero():
    rows = [{"code": "A", "x": 10}, {"code": "B", "x": 10}, {"code": "C", "x": 3}, {"code": "D", "x": 0}]
    assert r.rank(rows, "x") == {"A": 1, "B": 1, "C": 3}


def test_build_rows_marks_map_status_and_drops_codes_no_child_had():
    codes = [("J20", "급성 기관지염"), ("J45", "천식"), ("Z99", "없는 병"), ("J35", "편도 및 아데노이드의 만성 질환")]
    stats = {"J20": {"0_9세": 50, "10_19세": 9}, "J45": {"0_9세": 70}, "J35": {"10_19세": 3}}
    rows = r.build_rows(codes, stats, "2025")
    assert [x["코드"] for x in rows] == ["J45", "J20", "J35"]
    assert rows[0]["0~9세_순위"] == 1 and rows[2]["0~9세_순위"] == ""
    assert {x["코드"]: x["연결표"] for x in rows} == {"J45": "done 문서있음", "J20": "done 문서없음", "J35": ""}


def test_codes_come_from_the_master_three_digit_rows():
    codes = dict(r.three_digit_codes())
    assert codes["J20"] == "급성 기관지염" and all(len(c) == 3 for c in codes)
