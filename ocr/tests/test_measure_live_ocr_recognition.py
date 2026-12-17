from ocr.tools.measure_live_ocr_recognition import approximate_substring_distance, date_in_text, measure_raw_text


def test_approximate_substring_distance_finds_closest_part():
    assert approximate_substring_distance("뮤코펙트시럽", "가나뮤코펙트시럽다라") == 0
    assert approximate_substring_distance("뮤코펙트정30밀리그램", "xx뮤코펙트정30밀리그림yy") == 1
    assert approximate_substring_distance("오구멘틴정375밀리그램", "오구멘틴정375밀리그") == 1


def test_date_in_text_accepts_common_formats():
    assert date_in_text("2026-11-12", "교부 2026-11-12 제")
    assert date_in_text("2026-11-02", "2026 년 11 월 2 일")
    assert date_in_text("2026-11-02", "20261102")
    assert not date_in_text("2026-11-02", "2026-11-21")


def test_measure_raw_text_counts_exact_and_cer():
    fields = [{"inferText": t} for t in ("해솔의원", "643901230", "세파클러건조사립", "2026.11.12")]
    expected = {
        "hospital_name": "해솔의원",
        "prescription_date": "2026-11-12",
        "medications": [{"name": "세파클러건조시럽", "insurance_code": "643901230"}],
    }
    found = measure_raw_text(fields, expected, "PRESCRIPTION")
    assert found["hospital_name"][0]["exact"]
    assert found["insurance_code"][0]["exact"]
    assert not found["drug_name"][0]["exact"]
    assert found["drug_name"][0]["cer"] == 2 / 8  # 시→사, 럽→립
    assert found["prescription_date"][0]["exact"]
