"""검수 전(낮은 단계) 약 정보 — app/services/guide/unreviewed_drug_reference.py

식약처 API는 부르지 않는다. fetch에 가짜 함수를 넣는다.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, call, patch

import httpx
import pytest

from app.services.guide import permit_storage, service
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.easy_drug_info_fields import EasyDrugInfo
from app.services.guide.mfds_drug_info_api import MfdsApiError, MfdsTemporaryError, get_items
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem, ingredient_set
from app.services.guide.unreviewed_drug_reference import (
    UNREVIEWED_HEADER,
    UNREVIEWED_REASON,
    UnreviewedSources,
    is_unreviewed,
    summarize_unreviewed,
    target_item,
    unreviewed_references,
)


@pytest.fixture
def permit():
    return PermitIngredientIndex(
        [
            PermitItem("1", "포리부틴드라이시럽(트리메부틴)", ingredient_set("[M1]트리메부틴말레산염"), ("650000001",)),
            PermitItem("2", "트리메부틴정(트리메부틴말레산염)", ingredient_set("[M1]트리메부틴말레산염"), ()),
            PermitItem("3", "에펙신이용액(오플록사신)", ingredient_set("[M2]오플록사신"), ()),
        ]
    )


def _doc(seq="1", name="포리부틴드라이시럽(트리메부틴)"):
    return PermitDocument(
        seq,
        name,
        efficacy="위 십이지장염의 소화기능이상(복통, 구역)",
        sections={"contraindication": "2. 투여하지 말 것: 과민증 환자", "side_effects": "4. 이상반응: 변비, 설사"},
        storage_method="기밀용기, 실온(1~30℃)보관",
    )


def test_target_is_the_prescribed_product(permit):
    item, same = target_item({"name": "포리부틴드라이시럽"}, permit)
    assert (item.item_seq, same) == ("1", True)


def test_target_by_bracket_ingredient_prefers_same_form(permit):
    item, same = target_item({"name": "다른회사트리메부틴정(트리메부틴말레산염)"}, permit)
    assert (item.item_seq, same) == ("2", False)  # 같은 성분 다른 제품 → 요약에 표시


def test_target_with_other_route_is_dropped(permit):
    """귀에 넣는 약 문서를 먹는 약에 붙이지 않는다."""
    assert target_item({"name": "오플록사신정(오플록사신)", "route": "내복"}, permit) == (None, False)


def test_summary_header_and_fields():
    text = summarize_unreviewed(UnreviewedSources(_doc(), "12세 미만 금기"), same_product=True)
    assert text.startswith(UNREVIEWED_HEADER) and is_unreviewed(text)
    assert "효능: 위 십이지장염" in text
    assert "연령 금기(DUR): 12세 미만 금기" in text
    assert "보관: 기밀용기" in text
    assert "같은 성분의 다른 제품" not in text
    assert len(text) <= udr.UNREVIEWED_MAX_CHARS


def test_summary_prefers_easy_drug_sentences_and_marks_other_product():
    easy = EasyDrugInfo("1", "x", {"효능": "배가 아플 때 쓰는 약입니다.", "보관": "실온에서 보관하십시오."})
    text = summarize_unreviewed(UnreviewedSources(_doc(), "", easy), same_product=False)
    assert "효능: 배가 아플 때 쓰는 약입니다." in text
    # 다른 제품의 보관법은 처방된 약과 다를 수 있어 넣지 않는다 (검수 문서 drug_reference.summarize와 같게)
    assert "보관:" not in text
    assert "+ e약은요" in text and "같은 성분의 다른 제품" in text


def test_summary_of_other_product_drops_permit_storage_method():
    """e약은요가 없으면 허가 문서의 저장방법을 쓰는데, 다른 제품이면 이것도 뺀다."""
    text = summarize_unreviewed(UnreviewedSources(_doc(), "12세 미만 금기"), same_product=False)
    assert "보관:" not in text and "기밀용기" not in text
    assert "효능: 위 십이지장염" in text and "연령 금기(DUR): 12세 미만 금기" in text


def test_summary_is_cut_to_max_chars():
    long_doc = _doc()
    long_doc.sections = {k: "가" * 500 for k in ("contraindication", "child", "warning", "side_effects")}
    assert len(summarize_unreviewed(UnreviewedSources(long_doc), True)) <= udr.UNREVIEWED_MAX_CHARS


def test_references_only_for_found_items(permit):
    meds = [
        {"medication_id": 1, "name": "포리부틴드라이시럽"},
        {"medication_id": 2, "name": "어디에도없는약"},
    ]
    refs = unreviewed_references(meds, permit=permit, fetch=lambda seq: UnreviewedSources(_doc(seq)))
    assert set(refs) == {1} and is_unreviewed(refs[1])


def test_slow_lookup_is_left_out(permit):
    release = threading.Event()

    def slow(seq):
        release.wait(2)
        return UnreviewedSources(_doc(seq))

    try:
        refs = unreviewed_references(
            [{"medication_id": 1, "name": "포리부틴드라이시럽"}], permit=permit, fetch=slow, budget_seconds=0.05
        )
    finally:
        release.set()
    assert refs == {}


def test_failing_lookup_does_not_break(permit):
    def boom(seq):
        raise RuntimeError("네트워크")

    assert unreviewed_references([{"medication_id": 1, "name": "포리부틴드라이시럽"}], permit=permit, fetch=boom) == {}


def test_no_key_means_no_lookup():
    """conftest가 lookup_enabled를 끈다. 그러면 fetch를 넘기지 않은 호출은 아무것도 하지 않는다."""
    assert unreviewed_references([{"medication_id": 1, "name": "포리부틴드라이시럽"}]) == {}


def test_fetch_sources_caches_by_item_seq(monkeypatch):
    calls = []

    def fake_doc(client, seq):
        calls.append(seq)
        return _doc(seq), {}

    monkeypatch.setattr(udr, "fetch_permit_document", fake_doc)
    monkeypatch.setattr(udr, "fetch_dur_age_taboo", lambda c, s: "")
    monkeypatch.setattr(udr, "fetch_easy_drug", lambda c, s: None)
    udr._cache.clear()
    try:
        assert udr.fetch_sources("77").doc.item_seq == "77"
        assert udr.fetch_sources("77").doc.item_seq == "77"
    finally:
        udr._cache.clear()
    assert calls == ["77"]


def _fake_api(monkeypatch, docs, easy=None):
    """허가 문서 조회가 차례로 낼 결과(예외면 던진다)를 정하고, 부른 품목 목록을 돌려준다."""
    calls = []

    def permit(client, seq):
        result = docs[len(calls)]
        calls.append(seq)
        if isinstance(result, Exception):
            raise result
        return result, {}

    monkeypatch.setattr(udr, "fetch_permit_document", permit)
    monkeypatch.setattr(udr, "fetch_dur_age_taboo", lambda c, s: "6세 미만 금기")
    monkeypatch.setattr(udr, "fetch_easy_drug", easy or (lambda c, s: None))
    monkeypatch.setattr(udr, "_cache", {})
    return calls


def _ttl_left(seq: str) -> float:
    return udr._cache[seq][0] - time.monotonic()


@pytest.mark.parametrize(
    ("status", "error"),
    [(503, MfdsTemporaryError), (200, MfdsTemporaryError), (403, MfdsApiError)],
)
def test_get_items_classifies_http_and_html_errors(status, error, caplog):
    transport = httpx.MockTransport(lambda req: httpx.Response(status, text="<html>오류</html>"))
    with httpx.Client(transport=transport) as client, caplog.at_level("INFO"), pytest.raises(error) as exc:
        get_items(client, "https://example.test/", "test-secret", {})
    assert type(exc.value) is error
    assert "test-secret" not in caplog.text


@pytest.mark.parametrize("error", [httpx.ReadTimeout("느림"), MfdsTemporaryError("503")])
def test_temporary_failure_is_asked_again(monkeypatch, error):
    calls = _fake_api(monkeypatch, [error, _doc("77")])
    assert udr.fetch_sources("77").doc.item_seq == "77"
    assert calls == ["77", "77"]


@pytest.mark.parametrize(
    ("docs", "ttl"),
    [
        ([httpx.ReadTimeout("느림")] * 2, udr.ERROR_TTL),
        ([MfdsApiError("403")], udr.ERROR_TTL),
        ([None], udr.MISS_TTL),
        ([PermitDocument("77", "빈 문서")], udr.MISS_TTL),
    ],
)
def test_failure_is_remembered_shorter_than_missing_document(monkeypatch, docs, ttl):
    calls = _fake_api(monkeypatch, docs)
    assert udr.fetch_sources("77") is None and udr.fetch_sources("77") is None
    assert len(calls) == len(docs)
    assert ttl - 5 < _ttl_left("77") <= ttl
    assert udr.load_cached_source("77") is None


def test_failed_warmup_does_not_block_guide_lookup(monkeypatch):
    calls = _fake_api(monkeypatch, [MfdsApiError("403"), _doc("77")])
    assert udr.fetch_sources("77", remember_error=False) is None
    assert "77" not in udr._cache
    assert udr.fetch_sources("77") is not None
    assert calls == ["77", "77"]


def test_dur_retries_keep_permit_and_refresh_timeout(monkeypatch):
    clock = Mock(wraps=time)
    clock.monotonic.return_value = 100.0
    monkeypatch.setattr(udr, "time", clock)
    _fake_api(monkeypatch, [])
    timeouts = []

    def record(client):
        timeouts.append(client.timeout.read)
        clock.monotonic.return_value += 1

    def permit(client, seq):
        record(client)
        return _doc(seq), {}

    def dur(client, seq):
        record(client)
        if len(timeouts) == 2:
            raise MfdsTemporaryError("503")
        return "6세 미만 금기"

    monkeypatch.setattr(udr, "fetch_permit_document", permit)
    monkeypatch.setattr(udr, "fetch_dur_age_taboo", dur)
    monkeypatch.setattr(udr, "fetch_easy_drug", lambda client, seq: record(client))
    assert udr.fetch_sources("77", deadline=104.5).age_taboo == "6세 미만 금기"
    assert timeouts == [3.0, 3.0, 2.5, 1.5]


@pytest.mark.parametrize("error", [httpx.ReadTimeout("느림"), MfdsApiError("403")])
def test_missing_dur_never_returns_permit_alone(monkeypatch, error):
    calls = _fake_api(monkeypatch, [_doc("77")])
    dur = Mock(side_effect=error)
    monkeypatch.setattr(udr, "fetch_dur_age_taboo", dur)
    assert udr.fetch_sources("77") is None
    assert calls == ["77"]
    assert dur.call_count == (2 if isinstance(error, httpx.HTTPError) else 1)
    assert udr.ERROR_TTL - 5 < _ttl_left("77") <= udr.ERROR_TTL


@pytest.mark.parametrize(
    ("result", "ttl"),
    [
        (None, udr.FOUND_TTL),  # 전문의약품은 정상 조회해도 없다
        (EasyDrugInfo("77", "시험약", {"효능": "설명"}), udr.FOUND_TTL),
        (httpx.ReadTimeout("느림"), udr.MISS_TTL),
        (MfdsTemporaryError("503"), udr.MISS_TTL),
    ],
)
def test_easy_drug_ttl_depends_on_success_not_presence(monkeypatch, result, ttl):
    easy = Mock(side_effect=[result])
    _fake_api(monkeypatch, [_doc("77")], easy=easy)
    src = udr.fetch_sources("77")
    assert src.age_taboo == "6세 미만 금기"
    assert src.easy == (None if isinstance(result, Exception) else result)
    easy.assert_called_once()
    remaining, saved = udr.load_cached_source("77")
    assert saved == src
    assert ttl - 5 < remaining <= ttl
    assert ttl - 5 < _ttl_left("77") <= ttl


def test_easy_drug_is_skipped_when_time_is_short(monkeypatch):
    easy = Mock()
    _fake_api(monkeypatch, [_doc("77")], easy=easy)
    dur = Mock(return_value="6세 미만 금기")
    monkeypatch.setattr(udr, "fetch_dur_age_taboo", dur)
    src = udr.fetch_sources("77", deadline=time.monotonic() + 0.5)
    assert src.age_taboo == "6세 미만 금기"
    assert dur.call_args.args[0].timeout.read == udr.MIN_CALL_SECONDS
    easy.assert_not_called()
    assert udr.MISS_TTL - 5 < _ttl_left("77") <= udr.MISS_TTL
    assert udr.load_cached_source("77")[0] <= udr.MISS_TTL


@pytest.mark.parametrize(("remaining", "retry_wait"), [(0.5, 0.0), (2.5, 2.0)])
def test_no_retry_when_time_is_short(monkeypatch, remaining, retry_wait):
    calls = _fake_api(monkeypatch, [httpx.ReadTimeout("느림")] * 2)
    with patch.object(udr.time, "sleep") as sleep:
        assert udr.fetch_sources("77", deadline=time.monotonic() + remaining, retry_wait=retry_wait) is None
    sleep.assert_not_called()
    assert calls == ["77"]


def test_retry_wait_and_attempts(monkeypatch):
    calls = _fake_api(monkeypatch, [httpx.ReadTimeout("느림")] * 2 + [_doc("77")])
    with patch.object(udr.time, "sleep") as sleep:
        assert udr.fetch_sources("77", attempts=3, retry_wait=2.0, deadline=time.monotonic() + 40) is not None
    assert len(calls) == 3
    assert sleep.call_args_list == [call(2.0), call(2.0)]


def test_default_lookup_and_storage_use_different_limits(monkeypatch, permit):
    fetch = Mock(return_value=UnreviewedSources(_doc()))
    monkeypatch.setattr(udr, "lookup_enabled", lambda: True)
    monkeypatch.setattr(udr, "fetch_sources", fetch)
    start = time.monotonic()
    refs = unreviewed_references([{"medication_id": 1, "name": "포리부틴드라이시럽"}], permit=permit, budget_seconds=4)
    assert 1 in refs
    assert start + 3.5 <= fetch.call_args.kwargs["deadline"] <= time.monotonic() + 3.5
    permit_storage.permit_sources("1")
    fetch.assert_called_with("1", attempts=1)


# ------------------------------------------------------------------ 워커가 공유하는 원문 파일


def test_source_saved_by_one_worker_is_used_by_another(monkeypatch):
    calls = _fake_api(monkeypatch, [])
    src = UnreviewedSources(_doc("77"), "6세 미만 금기")
    udr.save_cached_source("77", src, ttl=60)
    udr._cache["77"] = (time.monotonic() + udr.ERROR_TTL, None)
    assert udr.fetch_sources("77") == src
    assert 55 < _ttl_left("77") <= 60
    (udr.SOURCE_CACHE_DIR / "77.json").unlink()
    assert udr.fetch_sources("77") == src
    assert calls == []


def test_memory_success_precedes_saved_file(monkeypatch):
    _fake_api(monkeypatch, [])
    src = UnreviewedSources(_doc("77"))
    udr._cache["77"] = (time.monotonic() + 60, src)
    with patch.object(udr, "load_cached_source") as load:
        assert udr.fetch_sources("77") is src
    load.assert_not_called()


@pytest.mark.parametrize("text", ["", "{", "null", '{"format_version": 0}'])
def test_broken_saved_source_is_ignored(text):
    udr.SOURCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (udr.SOURCE_CACHE_DIR / "77.json").write_text(text, encoding="utf-8")
    assert udr.load_cached_source("77") is None


@pytest.mark.parametrize("field", ["format_version", "expires_at", "doc", "age_taboo", "easy"])
def test_incomplete_saved_source_is_ignored(field):
    udr.save_cached_source("77", UnreviewedSources(_doc("77")))
    path = udr.SOURCE_CACHE_DIR / "77.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data[field]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert udr.load_cached_source("77") is None


def test_wrong_version_and_expired_source_are_ignored(monkeypatch):
    udr.save_cached_source("77", UnreviewedSources(_doc("77")), ttl=60)
    with monkeypatch.context() as m:
        m.setattr(udr, "PREFETCHED_FORMAT_VERSION", 0)
        assert udr.load_cached_source("77") is None
    later = time.time() + 61
    monkeypatch.setattr(udr.time, "time", lambda: later)
    assert udr.load_cached_source("77") is None


@pytest.mark.parametrize("seq", ["../77", "７７", "7a", ""])
def test_unsafe_code_never_accesses_file(seq):
    udr.save_cached_source(seq, UnreviewedSources(_doc(seq)))
    assert not (udr.SOURCE_CACHE_DIR.parent / "77.json").exists()
    assert not udr.SOURCE_CACHE_DIR.exists()
    with patch.object(udr.Path, "open") as opened:
        assert udr.load_cached_source(seq) is None
    opened.assert_not_called()


def test_saving_at_the_same_time_leaves_one_whole_file():
    src = UnreviewedSources(_doc("77"))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: udr.save_cached_source("77", src), range(40)))
    assert udr.load_cached_source("77")[1] == src
    assert [f.name for f in udr.SOURCE_CACHE_DIR.iterdir()] == ["77.json"]


def test_failed_replace_cleans_up_and_keeps_previous_file():
    src = UnreviewedSources(_doc("77"))
    udr.save_cached_source("77", src)
    with patch.object(udr.os, "replace", side_effect=OSError):
        udr.save_cached_source("77", UnreviewedSources(_doc("77"), "새 문서"))
    assert udr.load_cached_source("77")[1] == src
    assert [f.name for f in udr.SOURCE_CACHE_DIR.iterdir()] == ["77.json"]


def test_unavailable_cache_dir_does_not_block_lookup(monkeypatch):
    _fake_api(monkeypatch, [_doc("77")])
    udr.SOURCE_CACHE_DIR.write_text("폴더가 아님", encoding="utf-8")
    assert udr.fetch_sources("77").doc.item_seq == "77"


def test_warm_references_asks_only_drugs_without_any_document(monkeypatch):
    asked = []
    ready = udr.PrefetchedSources({"197400246": UnreviewedSources(_doc("197400246"))})
    monkeypatch.setattr(udr, "default_prefetched", lambda: ready)
    monkeypatch.setattr(udr, "lookup_enabled", lambda: True)
    monkeypatch.setattr(udr, "fetch_sources", lambda seq, **kw: asked.append((seq, kw)))
    names = [
        ("모닝엘시럽", "670502541"),
        ("모닝엘시럽", "670502541"),  # 같은 품목은 한 번만
        ("챔프시럽", None),  # 검수 문서 있음
        ("마그밀정", "653700240"),  # 미리 받은 원문 있음
    ]
    start = time.monotonic()
    service.warm_references(
        [{"medication_id": i, "name": n, "insurance_code": c, "route": "ORAL"} for i, (n, c) in enumerate(names, 1)]
    )
    [(seq, kw)] = asked
    assert seq == "202500805"
    assert start + 40 <= kw.pop("deadline") <= time.monotonic() + service.WARM_BUDGET_SECONDS
    assert kw == {"attempts": 3, "timeout": 10.0, "retry_wait": 2.0, "remember_error": False}


def test_warm_references_shares_deadline_across_concurrent_lookups(monkeypatch, permit):
    barrier = threading.Barrier(2, timeout=2)
    deadlines = {}

    def fetch(seq, **kwargs):
        barrier.wait()
        deadlines[seq] = kwargs["deadline"]

    monkeypatch.setattr(udr, "lookup_enabled", lambda: True)
    monkeypatch.setattr(udr, "fetch_sources", fetch)
    monkeypatch.setattr(service, "default_permit_index", lambda: permit)
    monkeypatch.setattr(service, "build_references_with_report", lambda meds: ({}, []))
    service.warm_references(
        [
            {"medication_id": 1, "name": "포리부틴드라이시럽", "route": "ORAL"},
            {"medication_id": 2, "name": "에펙신이용액", "route": "EXTERNAL"},
            {"medication_id": 3, "name": "트리메부틴정", "route": "EXTERNAL"},  # 투여 경로가 다름
        ]
    )
    assert set(deadlines) == {"1", "3"}
    assert deadlines["1"] == deadlines["3"]


def test_warm_references_without_key_skips_lookup():
    with patch.object(service, "build_references_with_report") as build:
        service.warm_references([{"medication_id": 1, "name": "모닝엘시럽"}])
    build.assert_not_called()


# ------------------------------------------------------------------ 가이드에서 약사 확인 켜기


def test_require_pharmacist_check_keeps_llm_reason():
    guide = {
        "medications": [
            {"medication_id": 1, "pharmacist_check": {"needed": False, "reason": None}},
            {"medication_id": 2, "pharmacist_check": {"needed": True, "reason": "알레르기 확인"}},
            {"medication_id": 3, "pharmacist_check": {"needed": False, "reason": None}},
            {"medication_id": 4, "pharmacist_check": {"needed": True, "reason": None}},
        ]
    }
    out = service.require_pharmacist_check(guide, {1, 2, 4})
    checks = {c["medication_id"]: c["pharmacist_check"] for c in out["medications"]}
    assert checks[1] == {"needed": True, "reason": UNREVIEWED_REASON}
    assert checks[2] == {"needed": True, "reason": "알레르기 확인"}
    assert checks[3]["needed"] is False
    assert checks[4] == {"needed": True, "reason": UNREVIEWED_REASON}  # LLM이 켜기만 하고 이유를 비운 경우


def test_generate_guide_turns_on_check_for_unreviewed_reference():
    """LLM이 약사 확인을 끄더라도 검수 전 정보로 설명한 약은 켜진다."""
    med = {"medication_id": 3, "name": "스멕타현탁액", "dosage_form": "SYRUP", "route": "ORAL",
           "dose_per_time": 3, "unit": "mL", "daily_count": 3, "total_days": 3, "as_needed": False,
           "max_daily_count": None, "usage": "식후 30분"}  # fmt: skip
    rx = {"prescription_id": 1, "prescription_date": "2026-11-20", "diagnosis_user_input": "장염"}
    child = {"birth_date": "2024-09-10", "weight_kg": 12.0, "allergies": []}

    def llm(system, user):
        return {
            "summary": "요약이에요. 오늘은 물을 자주 먹여 주세요.",
            "medications": [
                {"medication_id": 3, "purpose": "배 불편을 줄이는 약이에요.", "how_to_give": ["식후에 먹여요."],
                 "cautions": [], "common_side_effects": [], "storage": None, "pharmacist_check_needed": False}
            ],
            "home_care_picks": [],
        }  # fmt: skip

    with patch.object(service, "unreviewed_references", lambda meds, **_: {3: f"{UNREVIEWED_HEADER} — 시험]"}):
        guide = service.generate_guide(child, rx, [med], call_llm=llm)
    card = next(c for c in guide["medications"] if c["medication_id"] == 3)
    assert card["pharmacist_check"] == {"needed": True, "reason": UNREVIEWED_REASON}


# ------------------------------------------------------------------ DUR 연령 금기


def test_dur_age_alert_for_young_child():
    refs = {
        1: f"{UNREVIEWED_HEADER} — x] 효능: 기침 연령 금기(DUR): 12세 미만 소아는 호흡억제 위험. 투여 금기: 과민증",
        2: "[출처: 검수] 효능: 해열 연령 금기(DUR): 6개월 미만 영아 금기 보관: 실온",
        3: "[출처: 검수] 효능: 해열 주의: 12세 미만도 쓸 수 있어요",  # DUR 칸이 아니면 보지 않는다
    }
    alerts = service.dur_age_alerts(refs, age_months=26)  # 2살
    assert set(alerts) == {1}
    assert alerts[1].limit == "12세" and alerts[1].text == "12세 미만 소아는 호흡억제 위험."
    assert "12세 미만" in alerts[1].reason and len(alerts[1].reason) <= 80
    assert set(service.dur_age_alerts(refs, age_months=5)) == {1, 2}
    assert service.dur_age_alerts(refs, age_months=150) == {}  # 12세 6개월


def test_dur_age_alert_puts_official_caution_first_and_drops_soft_one():
    guide = {
        "medications": [
            {
                "medication_id": 1,
                "cautions": ["12세 미만 아이는 특히 조심해야 해요.", "졸릴 수 있어요.", "가", "나"],
                "pharmacist_check": {"needed": True, "reason": "LLM 이유"},
            }
        ]
    }
    alert = service.DurAgeAlert("12세", "12세 미만 소아는 호흡억제 감수성이 큼.")
    card = service.apply_dur_age_alerts(guide, {1: alert})["medications"][0]
    assert card["cautions"][0].startswith("식약처 연령 금기(DUR): 12세 미만 소아는 호흡억제 감수성이 큼.")
    assert not any("조심해야" in c for c in card["cautions"])
    assert len(card["cautions"]) <= service.MAX_CAUTIONS
    assert card["pharmacist_check"] == {"needed": True, "reason": f"{alert.short_reason}; LLM 이유"}


def test_dur_age_alert_keeps_sentence_with_other_age_taboo():
    """DUR '6세 미만'과 겹쳐도 '1세 미만' 금기가 함께 든 문장은 남긴다 (씨잘액 + 생후 10개월에서 1세 미만 금기가 빠졌다)."""
    both = "1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요."
    guide = {"medications": [{"medication_id": 1, "cautions": [both, "6세 미만은 액제로 먹여요.", "졸릴 수 있어요."]}]}
    alert = service.DurAgeAlert("6세", "(정제) 6세 미만의 유아에게는 정제가 아닌 액제를 투여할 것.")
    cautions = service.apply_dur_age_alerts(guide, {1: alert})["medications"][0]["cautions"]
    assert both in cautions
    assert "6세 미만은 액제로 먹여요." not in cautions


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("6세 미만은 액제로 먹여요.", True),
        ("1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요.", False),
        ("6세 이하는 먹이지 않아요.", False),
        ("졸릴 수 있어요.", False),
        ("6세 미만 어린이(만 3세)는 조심해서 먹여요.", True),
        ("만 3세 아이는 6세 이하라 먹이지 않아요.", False),
        ("만 3세는 조심해서 먹여요.", False),
    ],
)
def test_only_this_age_limit(sentence, expected):
    from app.services.guide.llm_answer_fixes import only_this_age_limit

    assert only_this_age_limit(sentence, "6", "세") is expected


def test_dur_age_alert_drops_sentence_with_child_age_beside_same_limit():
    """'12세 미만 어린이(만 3세)'처럼 조건이 아닌 나이가 같이 적힌 문장도 DUR '12세 미만'과 겹치면 뺀다 (#189 리뷰)."""
    dup = "12세 미만 어린이(만 3세)는 조심해서 먹여요."
    guide = {"medications": [{"medication_id": 1, "cautions": [dup, "졸릴 수 있어요."]}]}
    alert = service.DurAgeAlert("12세", "12세 미만의 소아에게는 투여하지 말 것.")
    cautions = service.apply_dur_age_alerts(guide, {1: alert})["medications"][0]["cautions"]
    assert dup not in cautions
    assert "졸릴 수 있어요." in cautions


@pytest.mark.parametrize(
    "reason",
    [
        None,
        service.UNREVIEWED_REASON,
        "12세 미만은 조심해서 먹여요",
        f"12세 미만은 조심해요; {service.UNREVIEWED_REASON}",
    ],
)
def test_dur_age_alert_replaces_generic_or_soft_reason(reason):
    guide = {
        "medications": [{"medication_id": 1, "cautions": [], "pharmacist_check": {"needed": True, "reason": reason}}]
    }
    alert = service.DurAgeAlert("12세", "12세 미만 소아에게 투여하지 않는다.")
    card = service.apply_dur_age_alerts(guide, {1: alert})["medications"][0]
    assert card["pharmacist_check"] == {"needed": True, "reason": alert.reason}


def test_join_reasons_fits_schema_length():
    first, second, third = "가" * 30, "나" * 30, "다" * 30
    assert service._join_reasons([first, second, third]) == f"{first}; {second}"  # 셋째는 80자를 넘겨 뺀다
    assert service._join_reasons([first, first]) == first
    assert service._join_reasons(["라" * 90]) == "라" * 90  # 첫 이유는 길어도 둔다


# ------------------------------------------------------------------ dev의 알레르기 규칙 이유가 후처리 뒤에도 남는지

_ALLERGY_MED = {
    "medication_id": 1,
    "name": "리소짐시럽",  # generator.ALLERGY_RULES: 계란 알레르기 ↔ 리소짐
    "dosage_form": "SYRUP",
    "route": "ORAL",
    "dose_per_time": 3,
    "unit": "mL",
    "daily_count": 3,
    "total_days": 3,
    "as_needed": False,
    "max_daily_count": None,
    "usage": "식후 30분",
}
_ALLERGY_CHILD = {"birth_date": "2024-09-10", "weight_kg": 12.0, "allergies": ["계란"]}  # 처방일 기준 2살
_ALLERGY_RX = {"prescription_id": 1, "prescription_date": "2026-11-20", "diagnosis_user_input": "감기"}


def _llm_with_reason(reason):
    def call(system, user):
        return {
            "summary": "2살 아이의 오늘 처방 약은 1개예요. 기침을 잘 지켜봐 주세요.",
            "medications": [
                {
                    "medication_id": 1,
                    "purpose": "기침을 줄여 주는 약이에요.",
                    "how_to_give": ["식후 30분에 먹여요."],
                    "cautions": [],
                    "common_side_effects": [],
                    "storage": None,
                    "pharmacist_check_needed": reason is not None,
                    "pharmacist_check_reason": reason,
                }
            ],
            "home_care_picks": [],
        }

    return call


def _final_reason(reference: str, llm_reason: str | None) -> str:
    guide = service.generate_guide(
        _ALLERGY_CHILD, _ALLERGY_RX, [_ALLERGY_MED], references={1: reference}, call_llm=_llm_with_reason(llm_reason)
    )
    check = guide["medications"][0]["pharmacist_check"]
    assert check["needed"]
    assert len(check["reason"]) <= service.REASON_MAX
    return check["reason"]


def test_allergy_reason_survives_dur_age_alert():
    reason = _final_reason(
        "[출처: 테스트] 효능: 기침을 줄여요. 연령 금기(DUR): 12세 미만 소아에게 투여하지 않는다.", None
    )
    assert reason.startswith(
        "관련 금기·주의 정보: 12세 미만 연령 금기(DUR)"
    )  # S11 후속 3차: 이유가 둘 이상이면 상태별 묶음('관련 금기·주의 정보: … / 확인 필요: …')
    assert "계란" in reason


def test_allergy_reason_survives_inapplicable_age_condition():
    reason = _final_reason("[출처: 테스트] 효능: 기침을 줄여요.", "10세 이상은 정제로 바꿀 수 있는지 물어보세요.")
    assert "계란 알레르기" in reason
    assert "10세 이상" not in reason


def test_leading_sentences_keeps_whole_sentences():
    text = "12세 미만 소아는 호흡억제 감수성이 큼.12세 미만 소아에서 중증 호흡억제 위험 보고 있음."
    assert (
        service._leading_sentences(text, 90)
        == "12세 미만 소아는 호흡억제 감수성이 큼. 12세 미만 소아에서 중증 호흡억제 위험 보고 있음."
    )
    assert service._leading_sentences(text, 30) == "12세 미만 소아는 호흡억제 감수성이 큼."
    assert service._leading_sentences("가" * 50, 10).endswith("…")


def test_dur_duplicates_with_different_punctuation_are_joined_once():
    from app.services.guide.mfds_drug_info_api import join_unique

    assert join_unique(["위험이 큼.12세 미만 보고 있음.", "위험이 큼, 12세 미만 보고 있음", "다른 문장"]) == (
        "위험이 큼.12세 미만 보고 있음. 다른 문장"
    )


# ------------------------------------------------------------------ 근거 없는 제형 요령 거르기


def test_unsupported_form_tips_are_dropped():
    guide = {
        "medications": [
            {
                "medication_id": 1,
                "how_to_give": [
                    "식후 30분에 먹여 주세요.",
                    "건조시럽은 물에 녹여 먹여 주세요.",
                    "물을 넣어 잘 섞은 뒤 먹여요.",
                ],
            },
            {
                "medication_id": 2,
                "how_to_give": [
                    "식후에 먹여요.",
                    "계량컵으로 재서 먹여 주세요.",
                    "계량 도구로 재요.",
                    "흔들어 먹여요.",
                ],
            },
            {"medication_id": 3, "how_to_give": ["잘 흔들어 먹여 주세요."]},
            {"medication_id": 4, "how_to_give": ["물에 녹여 먹여 주세요."]},  # 다 빠지면 그대로 둔다
        ]
    }
    meds = [
        {"medication_id": 1, "usage": "식후 30분"},
        {"medication_id": 2, "usage": "식후"},
        {"medication_id": 3, "usage": "식후", "pharmacy_caution": "잘 흔들어 드세요"},  # 약국 안내에 근거 있음
        {"medication_id": 4, "usage": ""},
    ]
    refs = {2: "보관: 실온. 사용 전 흔들어 주세요."}  # reference에 '흔들' 근거 있음
    out = {
        c["medication_id"]: c["how_to_give"]
        for c in service.drop_unsupported_form_tips(guide, meds, refs)["medications"]
    }
    assert out[1] == ["식후 30분에 먹여 주세요."]
    assert out[2] == ["식후에 먹여요.", "흔들어 먹여요."]
    assert out[3] == ["잘 흔들어 먹여 주세요."]
    assert out[4] == ["물에 녹여 먹여 주세요."]


# ------------------------------------------------------------------ 외용 약·귀약 낱말


def test_etc_form_is_inferred_from_name():
    ear = service.normalize_medication({"medication_id": 1, "name": "에펙신이용액(오플록사신)", "dosage_form": "ETC"})
    assert ear["dosage_form"] == "점이액"
    other = service.normalize_medication({"medication_id": 2, "name": "알수없는약", "dosage_form": "ETC"})
    assert other["dosage_form"] == "기타"
    syrup = service.normalize_medication({"medication_id": 3, "name": "코푸시럽", "dosage_form": "SYRUP"})
    assert syrup["dosage_form"] == "시럽"  # DB 값이 있으면 그대로


def test_external_wording_is_fixed():
    guide = {
        "summary": "항생제와 귀 점안약을 끝까지 쓰는 게 중요해요.",
        "medications": [
            {
                "medication_id": 1,
                "route": "외용",
                "dosage_form": "점이액",
                "purpose": "귀의 세균 감염을 치료하는 귀 점안약이에요.",
                "how_to_give": ["아픈 쪽 귀에 넣어요."],
                "cautions": ["과민증이 있었으면 먹이지 않아요.", "두드러기가 나면 먹이기를 멈추고 진료받아요."],
            },
            {
                "medication_id": 2,
                "route": "내복",
                "dosage_form": "시럽",
                "purpose": "열을 내리는 약이에요.",
                "cautions": ["알레르기가 있었으면 먹이지 않아요."],
            },
        ],
    }
    out = service.fix_external_wording(guide)
    ear, oral = out["medications"]
    assert ear["purpose"] == "귀의 세균 감염을 치료하는 귀약이에요."
    assert ear["cautions"] == ["과민증이 있었으면 쓰지 않아요.", "두드러기가 나면 쓰기를 멈추고 진료받아요."]
    assert oral["cautions"] == ["알레르기가 있었으면 먹이지 않아요."]  # 먹는 약은 그대로
    assert out["summary"] == "항생제와 귀약을 끝까지 쓰는 게 중요해요."


def test_generate_guide_says_take_for_oral_and_use_for_external():
    """코드가 붙이는 약사 확인 문구: 먹는 약은 '복용하기 전에', 외용약은 '사용하기 전에'."""
    oral = {"medication_id": 1, "name": "시험기침시럽", "dosage_form": "시럽", "route": "내복", "dose_per_time": 3,
            "unit": "mL", "daily_count": 3, "total_days": 3, "as_needed": False, "max_daily_count": None,
            "usage": "식후 30분"}  # fmt: skip
    ointment = {**oral, "medication_id": 2, "name": "시험피부연고", "dosage_form": "연고", "route": "외용",
                "dose_per_time": None, "unit": None, "usage": "하루 2번 바르기"}  # fmt: skip
    # 검수된 약 정보(drug_refs.json)에 없는 이름이어야 식약처 원문(unreviewed) 경로를 탄다
    rx = {"prescription_id": 1, "prescription_date": "2026-11-20", "diagnosis_user_input": "기침감기"}
    child = {"birth_date": "2023-04-05", "weight_kg": 16.0, "allergies": []}

    def llm(system, user):
        card = {"how_to_give": ["안내예요."], "cautions": [], "common_side_effects": [], "storage": None,
                "pharmacist_check_needed": False}  # fmt: skip
        return {
            "summary": "요약이에요. 오늘은 물을 자주 먹여 주세요.",
            "medications": [{"medication_id": 1, "purpose": "기침약이에요.", **card},
                            {"medication_id": 2, "purpose": "피부약이에요.", **card}],
            "home_care_picks": [],
        }  # fmt: skip

    refs = {
        1: f"{UNREVIEWED_HEADER} 발췌, 품목 X] 효능: 기침 연령 금기(DUR): 12세 미만 소아는 호흡억제 위험. 투여 금기: 과민증",
        2: f"{UNREVIEWED_HEADER} 발췌, 품목 Y] 효능: 피부 감염",
    }
    with patch.object(service, "unreviewed_references", lambda meds, **_: refs):
        guide = service.generate_guide(child, rx, [oral, ointment], call_llm=llm)
    cards = {c["medication_id"]: c for c in guide["medications"]}
    assert "복용하기 전에" in cards[1]["pharmacist_check"]["reason"]  # DUR 이유
    assert "복용하기 전에" in cards[1]["cautions"][0]  # DUR 주의
    assert cards[2]["pharmacist_check"]["reason"] == UNREVIEWED_REASON.replace("복용하기 전에", "사용하기 전에")


def test_ear_drop_tips_need_evidence_but_eye_drop_example_is_kept():
    guide = {
        "medications": [
            {
                "medication_id": 1,
                "dosage_form": "점이액",
                "how_to_give": [
                    "아픈 쪽 귀에 넣어요.",
                    "용기 끝이 귀에 닿지 않게 해요.",
                    "넣은 뒤 귀 입구를 가볍게 눌러요.",
                ],
            },
            {"medication_id": 2, "dosage_form": "점안액", "how_to_give": ["용기 끝이 눈에 닿지 않게 넣어요."]},
        ]
    }
    meds = [{"medication_id": 1, "usage": "아침, 저녁 귀에 넣기"}, {"medication_id": 2, "usage": "하루 3번"}]
    out = {
        c["medication_id"]: c["how_to_give"] for c in service.drop_unsupported_form_tips(guide, meds, {})["medications"]
    }
    assert out[1] == ["아픈 쪽 귀에 넣어요."]
    assert out[2] == ["용기 끝이 눈에 닿지 않게 넣어요."]


# ------------------------------------------------------------------ 아이가 지난 나이 조건 빼기


def test_inapplicable_age_conditions_are_dropped():
    guide = {
        "medications": [
            {
                "medication_id": 1,
                "cautions": [
                    "허가사항상 만 2세 미만은 의사 지시 없이는 먹이지 않는 약이에요. 이 아이는 만 2세 이상이에요.",
                    "1세 미만 영아에게는 안전성이 확립되어 있지 않아요.",
                    "6세 미만에게는 정제 대신 액제를 먹여요.",  # 2살에게 해당 → 둔다
                    "열이 3일 넘게 계속되면 진료를 받아요.",
                ],
                "pharmacist_check": {
                    "needed": True,
                    "reason": "만 2세 미만은 의사 지시 없이 먹이지 않는 약이에요. 복용 간격을 확인해 주세요.",
                },
            },
            {
                "medication_id": 2,
                "cautions": [],
                "pharmacist_check": {"needed": True, "reason": "생후 3개월 미만 아기는 먹이지 않아요."},
            },
        ]
    }
    out = service.drop_inapplicable_age_conditions(guide, age_months=26)["medications"]
    assert out[0]["cautions"] == ["6세 미만에게는 정제 대신 액제를 먹여요.", "열이 3일 넘게 계속되면 진료를 받아요."]
    assert out[0]["pharmacist_check"] == {"needed": False, "reason": None}  # 이유가 다 빠지면 확인을 끈다
    assert out[1]["pharmacist_check"] == {"needed": False, "reason": None}


def test_caution_item_is_dropped_whole_and_over_age_is_understood():
    guide = {
        "medications": [
            {
                "medication_id": 1,
                "cautions": [
                    "2세 미만은 의사 지시 없이 먹이지 않아요. 아이 나이가 이 기준에 해당하는지 확인해 주세요.",
                    "10세 이상에서 이상행동이 보고됐어요.",
                    "1세 이상 6세 미만 소아에서 발열·설사가 흔했어요.",
                    "졸릴 수 있어요.",
                ],
            }
        ]
    }
    two = service.drop_inapplicable_age_conditions(guide, age_months=26)["medications"][0]["cautions"]
    assert two == ["1세 이상 6세 미만 소아에서 발열·설사가 흔했어요.", "졸릴 수 있어요."]


def test_applicable_age_condition_is_kept_for_young_child():
    guide = {"medications": [{"medication_id": 1, "cautions": ["1세 미만 영아에게는 안전성이 확립되어 있지 않아요."]}]}
    out = service.drop_inapplicable_age_conditions(guide, age_months=8)["medications"][0]
    assert out["cautions"] == ["1세 미만 영아에게는 안전성이 확립되어 있지 않아요."]


def test_summary_keeps_last_field_instead_of_empty_ellipsis():
    """앞 칸이 길어도 끝 칸이 '흔한 부작용: …'처럼 비지 않는다 (자리가 없으면 아예 뺀다)."""
    long_doc = _doc()
    long_doc.sections = {
        k: "1) 소아에게 투여하지 말 것. " * 60 for k in ("contraindication", "child", "warning", "side_effects")
    }
    text = summarize_unreviewed(UnreviewedSources(long_doc, "12세 미만 금기"), True)
    assert len(text) <= udr.UNREVIEWED_MAX_CHARS
    assert not text.endswith(": …")
