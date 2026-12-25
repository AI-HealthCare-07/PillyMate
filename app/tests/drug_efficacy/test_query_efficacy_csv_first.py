"""처방 조회(홈 배지)의 약효 — 내부 허가정보 CSV로 먼저 찾고, 못 찾은 약만 식약처 API에 묻는다.
약봉투에 인쇄된 분류는 둘 다 못 찾았을 때만 쓴다 (같은 약이 처방전·약봉투에서 같은 배지로 보이게).

예전에는 조회 때마다 약마다 식약처 API를 불러서, 5초 안에 답이 없으면(ReadTimeout) 홈 배지가 비었다.
"""

import asyncio
from collections.abc import Coroutine
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.services import prescription_query as pq
from app.services.drug_efficacy import Efficacy


def _run[T](coro: Coroutine[Any, Any, T]) -> T:
    # asyncio.run()은 현재 이벤트 루프 설정을 지워 뒤에 도는 DB 테스트가 깨진다 (test_drug_efficacy.py와 같은 이유)
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def med(mid: int, name: str, snapshot: dict[str, Any] | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=mid, name=name, insurance_code=None, unit=None, ocr_value_snapshot=snapshot)


def test_csv_hit_skips_mfds_api():
    api = AsyncMock(return_value={})
    with patch.object(pq, "efficacy_for_medications", api):
        found = _run(pq.efficacies_of([med(1, "코대원시럽"), med(2, "어린이타이레놀현탁액")]))

    assert {k: (e.label, e.source) for k, e in found.items()} == {
        1: ("기침·가래약", "name_lookup"),
        2: ("해열진통제", "name_lookup"),
    }
    api.assert_not_called()


# 내부 CSV에 없는 이름. 실제 약 이름을 쓰면 CSV에 그 약이 들어오는 날 테스트가 깨진다.
NOT_IN_CSV = "가나다라없는시럽"


def test_only_csv_misses_go_to_mfds_api():
    api = AsyncMock(return_value={2: Efficacy(label="가래약(거담제)", atc_code="R05CB06", source="mfds_atc")})
    with patch.object(pq, "efficacy_for_medications", api):
        found = _run(pq.efficacies_of([med(1, "코대원시럽"), med(2, NOT_IN_CSV)]))

    assert [m.name for m in api.call_args.args[0]] == [NOT_IN_CSV]
    assert (found[1].label, found[1].source) == ("기침·가래약", "name_lookup")
    assert (found[2].label, found[2].atc_code, found[2].source) == ("가래약(거담제)", "R05CB06", "mfds_atc")


def bag(name: str, category: str) -> dict[str, Any]:
    return {"name": name, "pharmacy_info": {"category": category}}


@pytest.mark.parametrize(
    ("name", "printed"),
    [
        ("벤토린에보할러", "[기관지확장제]"),
        ("뮤코펙트정", "[거담제]"),
        ("타리비드점안액", "[항생점안제]"),
        ("콘서타OROS서방정18밀리그램", "[ADHD치료제]"),
    ],
)
def test_same_drug_has_same_badge_from_prescription_and_bag(name: str, printed: str):
    api = AsyncMock(return_value={})
    with patch.object(pq, "efficacy_for_medications", api):
        found = _run(pq.efficacies_of([med(1, name), med(2, name, bag(name, printed))]))

    assert found[1] == found[2]
    assert found[2].source != "pharmacy_bag"
    api.assert_not_called()


def test_mfds_api_comes_before_printed_bag_category():
    from_api = Efficacy(label="가래약(거담제)", atc_code="R05CB06", source="mfds_atc")
    with patch.object(pq, "efficacy_for_medications", AsyncMock(return_value={1: from_api})):
        found = _run(pq.efficacies_of([med(1, NOT_IN_CSV, bag(NOT_IN_CSV, "[거담제]"))]))

    assert found == {1: from_api}


@pytest.mark.parametrize("api", [AsyncMock(return_value={}), AsyncMock(side_effect=RuntimeError("조회 실패"))])
def test_printed_bag_category_is_used_when_nothing_else_found(api: AsyncMock):
    with patch.object(pq, "efficacy_for_medications", api):
        found = _run(pq.efficacies_of([med(1, NOT_IN_CSV, bag(NOT_IN_CSV, "[진해거담제]"))]))

    assert (found[1].label, found[1].source) == ("진해거담제", "pharmacy_bag")


def test_csv_lookup_error_falls_back_to_mfds_api():
    # CSV를 읽다 실패해도 처방 조회는 나가고, 그 약은 식약처 API로 찾는다
    api = AsyncMock(return_value={1: Efficacy(label="해열진통제", atc_code="N02BE01", source="mfds_atc")})
    with (
        patch.object(pq, "efficacy_of", side_effect=OSError("drug_permit.csv")),
        patch.object(pq, "efficacy_for_medications", api),
    ):
        found = _run(pq.efficacies_of([med(1, "어린이타이레놀현탁액")]))

    assert [m.name for m in api.call_args.args[0]] == ["어린이타이레놀현탁액"]
    assert (found[1].label, found[1].source) == ("해열진통제", "mfds_atc")


def test_unexpected_api_error_keeps_csv_badges():
    # 식약처 쪽에서 예상 못 한 오류가 나도 확정·상세·돌보미 응답은 나가고, CSV로 찾은 약 딱지는 남는다 (#219 리뷰)
    api = AsyncMock(side_effect=AttributeError("'str' object has no attribute 'get'"))
    with patch.object(pq, "efficacy_for_medications", api):
        found = _run(pq.efficacies_of([med(1, "코대원시럽"), med(2, NOT_IN_CSV)]))

    assert list(found) == [1]
    assert found[1].source == "name_lookup"
