"""식약처 DUR API 응답 읽기 (dur_api) — 실제 API는 부르지 않고 httpx.MockTransport로 응답을 만든다."""

import httpx
import pytest

from app.services import dur_api
from app.services.guide.mfds_drug_info_api import MfdsApiError, MfdsTemporaryError

SEQ = "200008815"


def taboo_row(partner_code: str, partner: str, reason: str, remark: str | None = None, seq: str = SEQ) -> dict:
    return {
        "ITEM_SEQ": seq,
        "INGR_CODE": "D000373",
        "MIXTURE_INGR_CODE": partner_code,
        "MIXTURE_INGR_KOR_NAME": partner,
        "MIXTURE_ITEM_SEQ": "1",
        "PROHBT_CONTENT": reason + "\n",
        "REMARK": remark,
    }


def client_for(taboo: list[dict], efficacy: list[dict], page_size: int = 500, result_code: str = "00") -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        rows = taboo if request.url.path.endswith(dur_api.TABOO_OP) else efficacy
        page = int(request.url.params["pageNo"])
        chunk = rows[(page - 1) * page_size : page * page_size]
        return httpx.Response(
            200,
            json={"header": {"resultCode": result_code}, "body": {"totalCount": len(rows), "items": chunk}},
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def fresh_cache():
    dur_api.clear_cache()
    yield
    dur_api.clear_cache()


def test_reads_partners_reason_and_efficacy() -> None:
    taboo = [taboo_row("D000297", "돔페리돈", "QTc 연장"), taboo_row("D000297", "돔페리돈", "QTc 연장")]
    efficacy = [{"ITEM_SEQ": SEQ, "INGR_CODE": "D000373", "EFFECT_NAME": "항생제"}]

    info = dur_api.fetch_item(SEQ, client_for(taboo, efficacy))

    assert info.ingredient_codes == frozenset({"D000373"})
    assert [(t.partner_ingredient_name, t.reason, t.condition) for t in info.taboo] == [("돔페리돈", "QTc 연장", "")]
    assert info.effect_names == frozenset({"항생제"})


def test_reads_every_page_and_only_this_item(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dur_api, "PAGE_SIZE", 2)
    taboo = [taboo_row(f"D{i:06d}", f"성분{i}", "사유") for i in range(5)] + [taboo_row("D9", "남의", "사유", seq="9")]

    info = dur_api.fetch_item(SEQ, client_for(taboo, [], page_size=2))

    assert sorted(t.partner_ingredient_name for t in info.taboo) == [f"성분{i}" for i in range(5)]


def test_error_result_code_is_an_error_and_not_cached() -> None:
    with pytest.raises(MfdsApiError):
        dur_api.fetch_item(SEQ, client_for([], [], result_code="11"))
    info = dur_api.fetch_item(SEQ, client_for([taboo_row("D1", "가", "나")], []))
    assert len(info.taboo) == 1


def test_server_error_is_temporary() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(MfdsTemporaryError):
        dur_api.fetch_item(SEQ, client)


def test_taboo_between_matches_by_ingredient_code_either_way() -> None:
    a = dur_api.DurItemInfo("A", frozenset({"D1"}), (dur_api.TabooRule("D2", "비", "", "사유", ""),), frozenset())
    b = dur_api.DurItemInfo("B", frozenset({"D2"}), (dur_api.TabooRule("D1", "에이", "", "사유", ""),), frozenset())
    c = dur_api.DurItemInfo("C", frozenset({"D3"}), (), frozenset())

    assert [t.reason for t in dur_api.taboo_between(a, b)] == ["사유"]  # 양쪽 목록에 같은 사유는 한 번
    assert dur_api.taboo_between(a, c) == ()


def test_failure_cooldown_skips_new_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """실패한 뒤 잠시는 새 품목을 묻지 않고 바로 실패로 본다 (가이드·홈이 시간 초과를 거듭 기다리지 않게)."""
    calls: list[str] = []

    def failing(seq: str, client=None):
        calls.append(seq)
        raise MfdsTemporaryError("연결 실패")

    monkeypatch.setattr(dur_api, "fetch_item", failing)
    with pytest.raises(MfdsTemporaryError):
        dur_api.fetch_items({"1"})
    with pytest.raises(MfdsTemporaryError):
        dur_api.fetch_items({"2"})
    assert calls == ["1"]
    monkeypatch.setattr(dur_api, "FAILURE_COOLDOWN_SECONDS", 0)
    with pytest.raises(MfdsTemporaryError):
        dur_api.fetch_items({"2"})
    assert calls == ["1", "2"]
