"""필요시 약인지 확인할 용법과 정해진 때에 쓰는 용법을 구분한다."""

import pytest

from ocr import ocr_result_formatter as formatter


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        ("1일 최대 3회", True),
        ("필요시 1일 최대 3회", False),
        ("1일 3회 식후", False),
        ("1일 2회 흡입, 숨이 찰 때 추가 1회, 1일 최대 8회", False),
        (None, False),
    ],
)
def test_asks_as_needed(usage, expected):
    assert formatter.asks_as_needed(usage) is expected
    med = formatter.format_prescription_medication({"명칭": "가나다정", "용법": usage})
    assert med["as_needed_check"] is expected
    assert med["number_mismatch_fields"] == []


@pytest.mark.parametrize(
    "usage",
    [
        "기침이 심한 경우 1정씩 3회",
        "열이 나면",
        "배가 아프면",
        "복통시에도",
        "38℃ 시",
        "열이 나는 때",
        "열이 나면 먹이고 증상이 계속되면 상의하세요",
        "증상이 지속되면 상의하고 기침이 심하면 복용",
        "열이 오르면",
        "열이 날 경우",
        "코막힘이 심하면",
        "코가 막히면",
        "쌕쌕거리면",
        "가려움이 심한 경우",
        "기침이 심해지면",
        "토하면",
        "숨이 차면",
        "속쓰릴 때",
        "복통시",
        "기침이 심한 경우에는 1정",
        "두통이 있을 경우",
        "기침이 심할 경우",
        "열이 있을 경우 복용",
        "열이 나는 때에는",
        "38℃ 이상이면",
        "발열이 있는 경우엔",
        "통증이 생기면",
        "통증이 심해질 경우",
        "설사를 할 경우",
        "복통시에는",
        "열시 2.5mL",
        "38℃ 이상인 경우",
        "38℃ 이상일 경우",
        "코가 막힌 경우",
        "코가 막히는 경우",
        "기침이 심해지는 경우",
        "기침이 심해진 경우",
        "쌕쌕거리는 경우",
        "콧물이 나오면",
    ],
)
def test_symptom_condition_is_asked(usage):
    assert formatter.needs_as_needed_check(usage) is True


@pytest.mark.parametrize(
    "usage",
    [
        "남으면 버리세요",
        "증상이 계속되면 의사와 상의하세요",
        "졸리면 운전하지 마세요",
        "열이 없어지는 경우에도 끝까지 복용",
        "식후 즉시",
        "취침 시",
        "흡입, 숨찰 때 추가 가능",
        "뚜껑을 열면 1개월 안에 사용",
        "마개를 열면",
        "열 시에 복용",
        "토요일에는 쉬세요",
        "토요일이면 쉬세요",
        "봉투가 파열되면",
        "목숨을 잃으면",
        "기침이 지속되는 경우",
        "기침이 심한 경우에도 끝까지 복용",
        "기침약, 남으면 버리세요",
        "기침약을 먹고 졸리면 쉬세요",
        "기침이 계속되면 상의하세요",
        "기침 완화. 남으면 버리세요",
        "기침약은 식후 즉시",
        "기침이 나고 약이 남으면 버리세요",
        "기침이 심해지지 않는 경우에도",
        "검토하면",
        "한숨이 나오면",
        "통증이 없으면 중단하세요",
        "열이 안 나면 중단",
        "증상이 좋아지면",
        "기침이 없는 경우",
    ],
)
def test_plain_instructions_are_not_asked(usage):
    assert formatter.needs_as_needed_check(usage) is False


@pytest.mark.parametrize(
    "usage", ["기침이 심한 경우 1정씩 3회 3일분", "발열시 1정씩 3회 3일분", "열날때 2.5mL씩 3회 3일분"]
)
def test_bag_usage_condition_sets_check(usage):
    med = formatter.format_bag_guide_medication({"명칭": "가나다정", "복용법": usage}, None)
    assert med["as_needed"] is False
    assert med["as_needed_check"] is True


@pytest.mark.parametrize(
    "extra", [{"주의사항": "열이 나면"}, {"복용법": "발열시 추가"}, {"복용법": "발열시", "필요시": True}]
)
def test_bag_does_not_ask_again(extra):
    med = formatter.format_bag_guide_medication({"명칭": "가나다정", **extra}, None)
    assert med["as_needed_check"] is False


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("발열시", True),
        ("발열시 복용하세요.", True),
        ("기침이 심한 경우", True),
        ("열이 날 때 1포 복용", True),
        ("통증시 투여", True),
        ("해열제 (38℃ 이상 발열시)", True),
        ("해열제 (발열시 5mL)", True),
        ("기침이 심하면 먹여 주세요 (1포씩).", True),
        ("통증시복용", True),
        ("두통이 있으면 이 약 사용", True),
        ("열이 떨어지지 않으면 다시 복용하세요", True),
        ("가려울 때 바르세요", True),
        ("숨찰 때 흡입하세요", True),
        ("속이 쓰리면 복용하세요", True),
        ("열시 1포", True),
        ("두통이 있을 때마다 5mL", True),
        ("38.5도 이상인 경우에만 4~6시간 간격", True),
        ("코가 막히면 분사해 주세요 (하루 2번)", True),
        ("발작시에는 투약합니다.", True),
        ("복용을 잊었을 때 생각난 즉시 복용하세요", False),
        ("다 나을 때까지 복용하세요", False),
        ("위장장애가 있을 때 식후에 복용하세요", False),
        ("식후시 복용하세요", False),
        ("열 시에 복용하세요", False),
        ("설사하면 복용을 중단하세요", False),
        ("발진 등 이상반응 발생시", False),
        ("열을 내리고 통증을 줄여 주는 약입니다", False),
        ("통증이 계속되면", False),
        ("뚜껑을 열면", False),
        ("식후 30분에 복용하세요", False),
        ("실온보관", False),
        ("기침약을 복용하세요", False),
        ("기침 시럽을 복용하세요", False),
        ("기침약을 다시 복용하세요", False),
        ("기침약은 식후 즉시 복용하세요", False),
        ("두통 완화시", False),
        ("증상이 지속되는 경우", False),
        ("기침이 심한 경우에도 복용", False),
        ("숨이 찰 때 추가 흡입", False),
        ("설사시 의사와 상담 후 복용", False),
        ("기침이 심하면 약사와 상의 후 복용", False),
        ("통증이 있으면 주의", False),
        # 때를 정하는 말은 조건이 아니다
        ("기침 증상, 취침 시 복용하세요", False),
        ("콧물 코막힘 (취침시)", False),
        ("기침 증상, 공복시 복용", False),
        ("기침 증상, 식사할 때 복용하세요", False),
        ("설사 증상, 잘 때 복용하세요", False),
        ("기침 증상, 수면 전 복용하세요", False),
        ("가려움, 피부 표면에 바르세요", False),
        ("취침 시 기침이 심하면 복용", True),
        # 이상반응을 알리는 말
        ("발열, 가려움 증상이 나타나면", False),
        ("발진과 가려움이 발생하면", False),
        ("열이 떨어지면", False),
        # 흔한 표현
        ("고열시 복용", True),
        ("열이 오를 때", True),
        ("속이 쓰릴 때 복용", True),
        ("발열시 복용 가능", True),
        ("발열시 1회", True),
        ("발열시 1일 최대 4회", True),
    ],
)
def test_condition_instruction(line, expected):
    assert formatter.is_condition_instruction(line) is expected


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["열이 심할 때", "의사와 상담하세요"], False),
        (["설사가 심하면", "복용을 중단하고 병원에 가세요"], False),
        (["발열시", "세균 감염을 치료하는 약입니다"], True),
        (["열이 날 때", "1포 복용"], True),
    ],
)
def test_wrapped_warning_is_not_asked(lines, expected):
    med = formatter.format_bag_guide_medication({"명칭": "가나다정", "안내줄": lines}, None)
    assert med["as_needed_check"] is expected


@pytest.mark.parametrize("extra", [{"필요시": True}, {"복용법": "추가 복용"}])
def test_guide_line_keeps_existing_exceptions(extra):
    med = formatter.format_bag_guide_medication({"명칭": "가나다정", "안내줄": ["발열시"], **extra}, None)
    assert med["as_needed_check"] is False


def test_guide_line_only_changes_question():
    drug = {"명칭": "가나다정", "1일횟수": 3, "신뢰도": 0.96, "칸신뢰도": {"1일횟수": 0.97}}
    regular = formatter.format_bag_guide_medication(drug, "식후 30분")
    asked = formatter.format_bag_guide_medication({**drug, "안내줄": ["발열시"]}, "식후 30분")
    assert regular["as_needed_check"] is False
    assert asked == {**regular, "as_needed_check": True}
