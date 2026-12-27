"""공공데이터 CSV 읽기 (app/services/public_data_csv.py).

drug_lookup.load_records가 쓰던 인코딩 처리를 떼어 냈다. load_records의 cp949·BOM·따옴표 안 줄바꿈
테스트는 test_drug_lookup.py에 그대로 있다.
"""

import pytest

from app.services.public_data_csv import read_public_csv_rows


def test_cp949_and_utf8_sig_read_the_same(tmp_path):
    text = "상병기호,한글명\nJ00,급성 비인두염[감기]\n"
    (tmp_path / "a.csv").write_bytes(text.encode("cp949"))
    (tmp_path / "b.csv").write_bytes(text.encode("utf-8-sig"))
    assert read_public_csv_rows(tmp_path / "a.csv") == read_public_csv_rows(tmp_path / "b.csv")
    assert read_public_csv_rows(tmp_path / "a.csv") == [{"상병기호": "J00", "한글명": "급성 비인두염[감기]"}]


def test_rows_are_returned_as_is(tmp_path):
    # 따옴표 안 줄바꿈은 한 칸으로, 앞뒤 공백은 다듬지 않는다 (다듬기는 쓰는 쪽 몫)
    (tmp_path / "c.csv").write_text('a,b\n"x\ny", z \n', encoding="utf-8", newline="\n")
    assert read_public_csv_rows(tmp_path / "c.csv") == [{"a": "x\ny", "b": " z "}]


def test_unknown_encoding_raises(tmp_path):
    (tmp_path / "d.csv").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ValueError, match="인코딩을 알 수 없어요"):
        read_public_csv_rows(tmp_path / "d.csv")
