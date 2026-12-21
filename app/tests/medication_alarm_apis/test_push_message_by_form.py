"""제형별 복약 알림 문구 (app/services/push_scheduler.py care_verb·med_label). DB 없이 돈다."""

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from app.models.medications import DosageForm, Route
from app.services.push_scheduler import care_verb, med_label


def med(
    name: str, form: DosageForm | None, route: Route | None, dose: str | None = None, unit: str | None = None
) -> Any:
    return SimpleNamespace(
        name=name, dosage_form=form, route=route, dose_per_time=Decimal(dose) if dose else None, unit=unit
    )


SYRUP = med("세토펜현탁액(아세트아미노펜)", DosageForm.SYRUP, Route.ORAL, "5.00", "mL")
POWDER = med("뮤코펙트건조시럽", DosageForm.DRY_SYRUP, Route.ORAL, "1", "포")
OINTMENT = med("리도멕스크림", DosageForm.CREAM, Route.EXTERNAL)
LOTION = med("세타필로션", DosageForm.ETC, Route.EXTERNAL)
EYE = med("크라비트점안액", DosageForm.EYE_DROP, Route.EXTERNAL, "1", "방울")
GELFOS = med("겔포스엠현탁액", DosageForm.SYRUP, Route.ORAL, "10", "mL")
POTAGEL = med("포타겔현탁액", DosageForm.SYRUP, Route.ORAL, "10", "mL")  # 이름에 '겔'이 든 먹는 설사약
ALMAGEL = med("알마겔현탁액", DosageForm.ETC, Route.ORAL, "10", "mL")  # 제형을 모르는데 경로가 먹는 약
POTAGEL_OLD = med("포타겔현탁액", DosageForm.SYRUP, None, "10", "mL")  # 경로가 비어 있는 예전 데이터
GEL = med("디페린겔", DosageForm.ETC, Route.EXTERNAL)  # 바르는 겔
GEL_NO_ROUTE = med("디페린겔", DosageForm.ETC, None)


@pytest.mark.parametrize(
    ("meds", "verb"),
    [
        ([SYRUP], "먹일"),
        ([SYRUP, POWDER], "먹일"),
        ([GELFOS], "먹일"),  # 겔포스는 먹는 위장약
        ([POTAGEL], "먹일"),  # 먹는 약은 이름의 '겔'을 보지 않는다 (#212 리뷰)
        ([ALMAGEL], "먹일"),
        ([POTAGEL_OLD], "먹일"),
        ([GEL], "바를"),
        ([GEL_NO_ROUTE], "바를"),
        ([OINTMENT], "바를"),
        ([OINTMENT, LOTION], "바를"),
        ([EYE], "챙길"),  # 안약은 먹이지도 바르지도 않는다
        ([SYRUP, OINTMENT], "챙길"),
    ],
)
def test_care_verb_by_form(meds: list[Any], verb: str) -> None:
    assert care_verb(meds) == verb


def test_oral_label_has_dose_without_trailing_zeros() -> None:
    assert med_label(SYRUP) == "세토펜현탁액 5mL"
    assert med_label(POWDER) == "뮤코펙트건조시럽 1포"
    assert med_label(med("타이레놀정", DosageForm.TABLET, Route.ORAL, "0.50", "정")) == "타이레놀정 0.5정"
    assert med_label(med("시럽", DosageForm.SYRUP, Route.ORAL, "10.00", "mL")) == "시럽 10mL"


def test_external_or_unknown_dose_label_is_name_only() -> None:
    assert med_label(OINTMENT) == "리도멕스크림"  # 바르는 양은 숫자로 안내하지 않는다 (NFR-SAFE-004)
    assert med_label(EYE) == "크라비트점안액"
    assert med_label(med("세토펜현탁액", DosageForm.SYRUP, Route.ORAL)) == "세토펜현탁액"
    assert med_label(med("세토펜현탁액", DosageForm.SYRUP, Route.ORAL, "5", None)) == "세토펜현탁액"
