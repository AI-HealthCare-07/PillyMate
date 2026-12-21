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


def test_failed_images_stay_in_denominator(tmp_path):
    from unittest.mock import patch

    from ocr import OcrError
    from ocr.tools.measure_live_ocr_recognition import measure_image, measure_pipeline, summarize

    expected = {
        "prescription_date": "2026-12-16",
        "hospital_name": "테스트의원",
        "diagnosis_extracted": None,
        "medications": [
            {
                "name": "세토펜현탁액",
                "insurance_code": None,
                "dose_per_time": 5.0,
                "unit": "mL",
                "daily_count": 3,
                "total_days": 3,
                "max_daily_count": None,
                "as_needed": False,
                "usage": None,
                "route": "ORAL",
                "dosage_form": "SYRUP",
            },
            {
                "name": "코푸시럽",
                "insurance_code": None,
                "dose_per_time": 5.0,
                "unit": "mL",
                "daily_count": 3,
                "total_days": 3,
                "max_daily_count": None,
                "as_needed": False,
                "usage": None,
                "route": "ORAL",
                "dosage_form": "SYRUP",
            },
        ],
    }
    img = tmp_path / "rx_01_photo.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 16)
    exp_dir = tmp_path / "exp"
    exp_dir.mkdir()
    (exp_dir / "rx_01_photo.json").write_text(__import__("json").dumps(expected), encoding="utf-8")

    with patch("ocr.tools.measure_live_ocr_recognition.request_clova_ocr", side_effect=OcrError("timeout")):
        failed_call = measure_image(img, "PRESCRIPTION", credentials=None, save_fields_dir=None, expected_dir=exp_dir)
    assert failed_call["capture"] == "photo"

    with patch("ocr.tools.measure_live_ocr_recognition.build_result_from_fields", side_effect=OcrError("bad")):
        failed_parse = {
            "image": "rx_02_scan.jpg",
            "source_type": "PRESCRIPTION",
            "capture": "scan",
            "called": True,
            "latency_seconds": 1.0,
            "clova": {"mean_confidence": 0.9, "low_box_ratio": 0.0, "boxes": 10},
            "raw_text": {},
            "similarity_to_saved": None,
            "pipeline": measure_pipeline([], expected, "PRESCRIPTION"),
        }

    ok_item = {
        "image": "rx_03_scan.jpg",
        "source_type": "PRESCRIPTION",
        "capture": "scan",
        "called": True,
        "latency_seconds": 1.0,
        "clova": {"mean_confidence": 0.9, "low_box_ratio": 0.0, "boxes": 10},
        "raw_text": {},
        "similarity_to_saved": None,
        "pipeline": {
            "parsed": True,
            "checks": [{"field": "medications.name", "ok": True, "actual": "A", "expected": "A"}],
            "line_correct": [True],
            "wrong_kinds": {"empty": 0, "flagged": 0, "silent": 0},
            "verdict": "OK",
            "med_confidences": [0.95],
        },
    }
    summary = summarize([failed_call, failed_parse, ok_item], "all")
    assert summary["line_correct"] == {"correct": 1, "total": 5}
    assert summary["fields"]["medications.name"] == {"correct": 1, "total": 5}


def test_all_failed_group_still_counts_field_denominators(tmp_path, capsys):
    """묶음의 사진이 전부 CLOVA 호출에 실패해도 칸별 분모(0/N)와 약 한 줄 분모가 요약·출력에 남는다."""
    import json
    from unittest.mock import patch

    from ocr import OcrError
    from ocr.tools.measure_live_ocr_recognition import measure_image, print_summary, summarize

    expected = {
        "prescription_date": "2026-12-16",
        "hospital_name": "테스트의원",
        "diagnosis_extracted": None,
        "medications": [
            {
                "name": "코푸시럽",
                "insurance_code": None,
                "dose_per_time": 5.0,
                "unit": "mL",
                "daily_count": 3,
                "total_days": 3,
                "max_daily_count": None,
                "as_needed": False,
                "usage": None,
                "route": "ORAL",
                "dosage_form": "SYRUP",
            }
        ],
    }
    exp_dir = tmp_path / "exp"
    exp_dir.mkdir()
    results = []
    for stem in ("rx_01_photo", "rx_02_scan"):
        img = tmp_path / f"{stem}.jpg"
        img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 16)
        (exp_dir / f"{stem}.json").write_text(json.dumps(expected), encoding="utf-8")
        with patch("ocr.tools.measure_live_ocr_recognition.request_clova_ocr", side_effect=OcrError("timeout")):
            results.append(
                measure_image(img, "PRESCRIPTION", credentials=None, save_fields_dir=None, expected_dir=exp_dir)
            )

    summary = summarize(results, "all")
    assert summary["called"] == 0
    assert summary["fields"]["medications.name"] == {"correct": 0, "total": 2}
    assert summary["line_correct"] == {"correct": 0, "total": 2}
    print_summary("all", summary)
    assert "medications.name" in capsys.readouterr().out
