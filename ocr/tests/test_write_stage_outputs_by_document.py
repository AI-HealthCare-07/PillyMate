from ocr.tests.fake_clova_fields import fake_prescription_fields
from ocr.tools.write_stage_outputs_by_document import markdown_block, people_texts, readable_boxes


def test_boxes_hide_people_but_keep_drug_and_hospital_text():
    """1단계 글자 상자를 그대로 적되, 환자·의료인 이름과 연락처는 가린다 (가상 문서라도 사람 칸은 적지 않는다)."""
    fields = fake_prescription_fields()
    parsed = {"환자": "김하윤", "처방의료인": "박정민", "의료기관": {"전화번호": "031-764-2210"}}

    texts = [text for _, text, _ in readable_boxes(fields, people_texts(parsed))]

    assert "김하윤" not in texts and "박정민" not in texts and "031-764-2210" not in texts
    assert "230512-4083217" not in texts  # 주민등록번호 모양
    assert "haesol.ped@example.com" not in texts  # 이메일 모양
    assert "(가림)" in texts
    assert "해솔소아청소년과의원" in texts
    assert "세파클러건조시럽(내복)/60(1)mL/병" in texts


def test_boxes_keep_order_and_confidence():
    fields = fake_prescription_fields()

    first = readable_boxes(fields, set())[0]

    assert first == (1, "V", 0.95)


def test_list_of_dicts_becomes_table_with_every_key():
    md = markdown_block([{"name": "가", "dose": 1}, {"name": "나", "unit": "mL"}])

    assert md.splitlines()[0] == "| name | dose | unit |"
    assert "| 나 | | mL |" in md


def test_nested_values_and_pipes_stay_in_one_cell():
    md = markdown_block([{"name": "a|b", "schedule": {"slots": ["아침", "저녁"]}, "note": "줄\n바꿈"}])

    row = md.splitlines()[2]
    assert row.count(" | ") == 2  # 칸 3개
    assert "a\\|b" in row
    assert '{"slots": ["아침", "저녁"]}' in row
    assert "줄 바꿈" in row


def test_long_text_goes_below_table_with_row_label():
    long = "가" * 300
    md = markdown_block([{"medication_id": 1, "reference": long}])

    assert long not in md.split("\n\n")[0]  # 표 안에는 없다
    assert "medication_id 1 · reference" in md
    assert long in md


def test_dict_becomes_key_value_table_and_sub_lists_become_tables():
    md = markdown_block({"교부일": "2026-12-06", "처방의약품": [{"코드": "1", "명칭": "가"}]})

    assert "| 교부일 | 2026-12-06 |" in md
    assert "**처방의약품**" in md
    assert "| 코드 | 명칭 |" in md


def test_answer_check_separates_judged_wrong_from_unjudged_differences(tmp_path):
    """약봉투 용법·병원명처럼 판정하지 않는 칸이 정답과 달라도 '틀린 칸'에 넣지 않고 따로 보인다 (리포트 3절 기준)."""
    from ocr.tools.write_stage_outputs_by_document import answer_check

    expected = tmp_path / "e.json"
    expected.write_text(
        '{"prescription_date": "2026-12-06", "hospital_name": "가", "diagnosis_extracted": null,'
        ' "medications": [{"name": "약", "dose_per_time": 1, "usage": null}]}',
        encoding="utf-8",
    )
    result = {
        "prescription_date": "2026-12-06",
        "hospital_name": "나",
        "diagnosis_extracted": None,
        "medications": [{"name": "약", "dose_per_time": 2, "usage": "식후 30분"}],
    }

    check = answer_check(result, expected)

    assert [w["칸"] for w in check["wrong"]] == ["medications[0].dose_per_time"]
    assert [d["칸"] for d in check["unjudged_differences"]] == ["hospital_name", "medications[0].usage"]
