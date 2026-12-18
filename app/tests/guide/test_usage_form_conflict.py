"""처방 용법이 약 모양(제형)과 다른 경로를 말하면 약사 확인 이유를 켠다. 처방 글은 고치지 않는다.

용법 문구는 팀 시드·테스트의 실제 표현(식후 30분, 1일 2회 환부에 적당량, 양쪽 콧구멍에 각 1회 분무 등)을 바탕으로 했다.
약국이 모든 약에 찍기도 하는 '식후 30분'·'복용(사용)'만으로는 경고하지 않는다.
"""

import pytest

from app.services.guide.pharmacy_bag import USAGE_FORM_REASON, usage_form_conflict_reason

EYE = {"name": "히알산점안액0.1%", "dosage_form": "EYE_DROP"}
EYE_OINT = {"name": "타리비드안연고"}
PATCH = {"name": "케토톱플라스타"}
SUPP = {"name": "써스펜좌약"}
VAG = {"name": "카네스텐질정"}
OINT = {"name": "후시딘연고"}
NASAL = {"name": "나조넥스나잘스프레이"}
TAB = {"name": "타이레놀정500밀리그램", "dosage_form": "TABLET", "route": "ORAL"}
SYRUP = {"name": "세토펜현탁액", "dosage_form": "SYRUP", "route": "ORAL"}
INJ = {"name": "노보믹스30플렉스펜주"}

MISMATCH = [
    (EYE, "1일 3회 식후 30분 복용"),
    (EYE, "취침 전 복용"),
    (EYE, "1일 2회 환부에 얇게 도포"),
    (EYE, "1일 3회 물·분유에 섞어"),
    (EYE, "취침 전 씹어서 복용"),
    (EYE_OINT, "1일 3회 식후 30분 복용"),
    (PATCH, "1일 2회 환부에 얇게 도포"),
    (SUPP, "열날 때 1개 복용"),
    (SUPP, "환부에 얇게 도포"),
    (VAG, "1일 1회 식후 복용"),
    (OINT, "1일 3회 식후 30분 복용"),
    (TAB, "환부에 얇게 도포"),
    (TAB, "1일 1매 부착"),
    (TAB, "양쪽 눈에 1방울씩 점안"),
    (TAB, "양쪽 콧구멍에 각 1회 분무"),
]

NORMAL = [
    (EYE, "1일 4회 1회 1방울 점안"),
    (EYE, "양쪽 눈에 1방울씩 점안"),
    (EYE, "흔들어서 양쪽 눈에 점안"),
    (EYE, "1일 3회"),
    (EYE, "필요시"),
    (EYE, "1일 3회 복용(사용)"),
    (EYE, "식후 30분"),  # 때만 말함 — 약국이 두루 찍기도 한다
    (EYE_OINT, "1일 3회 눈꺼풀에 도포"),
    (EYE_OINT, "취침 전 눈에 적당량 바름"),
    (EYE_OINT, "1일 2회 환부에 적당량"),
    (EYE_OINT, "취침 전"),
    (PATCH, "1일 1회 1매 부착"),
    (PATCH, "1일 2회 환부에 붙임"),
    (PATCH, "1일 1회"),
    (PATCH, "1일 1회 1매 복용(사용)"),
    (SUPP, "열날 때 1개 항문에 넣음"),
    (SUPP, "발열 시 6시간 간격"),
    (SUPP, "1일 2회 복용(사용)"),
    (VAG, "취침 전 질내 삽입"),
    (VAG, "1일 1회 취침 전"),
    (OINT, "1일 2회 환부에 적당량"),
    (OINT, "환부에 얇게 도포"),
    (OINT, "얼굴·목 부위에 얇게 도포"),
    (OINT, "1일 2회 복용(사용)"),
    (OINT, "1일 3회 식후 30분"),
    (NASAL, "양쪽 콧구멍에 각 1회 분무"),
    (NASAL, "1일 1회"),
    (TAB, "식후 30분"),
    (TAB, "1일 3회 물·음식에 섞어"),
    (TAB, "취침 전 씹어서 복용"),
    (TAB, "1일 3회 복용(사용)"),
    (TAB, "아침·저녁 식후, 물 충분히"),
    (SYRUP, "열날 때 7.5mL씩, 4~6시간 간격"),
    (SYRUP, "1일 3회 물·분유에 섞어"),
    (SYRUP, "흔들어서 복용"),
    (SYRUP, "1일 1회 2방울"),
    (INJ, "1일 2회 식전 피하주사"),
    (INJ, "1일 1회"),
]


@pytest.mark.parametrize(("med", "usage"), MISMATCH)
def test_route_mismatch_turns_on_pharmacist_check(med: dict, usage: str) -> None:
    assert usage_form_conflict_reason({**med, "usage": usage}) == USAGE_FORM_REASON


@pytest.mark.parametrize(("med", "usage"), NORMAL)
def test_normal_usage_has_no_warning(med: dict, usage: str) -> None:
    assert usage_form_conflict_reason({**med, "usage": usage}) is None


def test_unknown_form_has_no_warning() -> None:
    assert usage_form_conflict_reason({"name": "알 수 없는 약", "usage": "1일 3회 환부에 도포"}) is None
