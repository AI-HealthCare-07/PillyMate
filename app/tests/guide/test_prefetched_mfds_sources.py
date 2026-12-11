"""미리 받은 식약처 원문 파일 — unreviewed_drug_reference.py의 PrefetchedSources·load_prefetched, scripts/rag/prefetch_mfds_sources.py

식약처 API는 부르지 않는다. fetch에 가짜 함수를 넣고 호출 수를 센다.
"""

import argparse
import gzip
import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.easy_drug_info_fields import EasyDrugInfo
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem, ingredient_set
from app.services.guide.unreviewed_drug_reference import (
    PREFETCHED_FORMAT_VERSION,
    PrefetchedSources,
    UnreviewedSources,
    is_unreviewed,
    load_prefetched,
    sources_from_dict,
    sources_to_dict,
    summarize_unreviewed,
    unreviewed_references,
)

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def permit():
    return PermitIngredientIndex(
        [
            PermitItem("1", "포리부틴드라이시럽(트리메부틴)", ingredient_set("[M1]트리메부틴말레산염"), ("650000001",)),
            PermitItem("3", "에펙신이용액(오플록사신)", ingredient_set("[M2]오플록사신"), ()),
            PermitItem("5", "씨잘액(레보세티리진염산염)", ingredient_set("[M3]레보세티리진염산염"), ()),
        ]
    )


def _src(seq="1", name="포리부틴드라이시럽(트리메부틴)", easy=True):
    doc = PermitDocument(
        seq,
        name,
        efficacy="위 십이지장염의 소화기능이상(복통, 구역)",
        sections={
            "contraindication": "2. 투여하지 말 것: 과민증 환자",
            "child": "소아에 대한 안전성이 확립되지 않았다.",
            "side_effects": "4. 이상반응: 변비, 설사",
        },
        storage_method="기밀용기, 실온(1~30℃)보관",
    )
    info = (
        EasyDrugInfo(seq, name, {"효능": "배가 아플 때 쓰는 약입니다.", "보관": "실온에서 보관하십시오."})
        if easy
        else None
    )
    return UnreviewedSources(doc, "12세 미만 금기", info)


class CountingFetch:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, seq):
        self.calls.append(seq)
        return _src(seq, f"API 품목 {seq}")


def _write(path: Path, data) -> Path:
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def _file_data(items: dict[str, UnreviewedSources], missing=()):
    return {
        "format_version": PREFETCHED_FORMAT_VERSION,
        "items": {seq: {"fetched_at": "2026-12-02", **sources_to_dict(src)} for seq, src in items.items()},
        "missing": list(missing),
        "failed": [],
    }


# ------------------------------------------------------------------ 가이드에서 파일 먼저 보기


def test_prefetched_item_does_not_call_api(permit):
    fetch = CountingFetch()
    pre = PrefetchedSources({"1": _src("1")})
    refs = unreviewed_references(
        [{"medication_id": 1, "name": "포리부틴드라이시럽"}], permit=permit, fetch=fetch, prefetched=pre
    )
    assert fetch.calls == []
    assert is_unreviewed(refs[1]) and "포리부틴드라이시럽" in refs[1]


def test_item_not_in_file_goes_to_api(permit):
    fetch = CountingFetch()
    pre = PrefetchedSources({"1": _src("1")})
    meds = [{"medication_id": 1, "name": "포리부틴드라이시럽"}, {"medication_id": 2, "name": "씨잘액"}]
    refs = unreviewed_references(meds, permit=permit, fetch=fetch, prefetched=pre)
    assert fetch.calls == ["5"]
    assert set(refs) == {1, 2} and "API 품목 5" in refs[2]


def test_item_known_missing_in_file_is_not_fetched_again(permit):
    """받아 봤지만 허가 문서가 없던 품목은 API도 같은 결과라 다시 부르지 않는다."""
    fetch = CountingFetch()
    refs = unreviewed_references(
        [{"medication_id": 1, "name": "포리부틴드라이시럽"}],
        permit=permit,
        fetch=fetch,
        prefetched=PrefetchedSources(missing=frozenset({"1"})),
    )
    assert fetch.calls == [] and refs == {}


def test_prefetched_item_works_without_api_key(permit):
    """conftest가 lookup_enabled를 끈다(키 없음). fetch를 넘기지 않아도 파일에 있는 약은 요약이 나온다."""
    assert not udr.lookup_enabled()
    pre = PrefetchedSources({"1": _src("1")})
    meds = [{"medication_id": 1, "name": "포리부틴드라이시럽"}, {"medication_id": 2, "name": "씨잘액"}]
    refs = unreviewed_references(meds, permit=permit, prefetched=pre)
    assert set(refs) == {1}  # 파일에 없는 씨잘액은 키가 없어 찾지 않는다
    assert is_unreviewed(refs[1])  # 검수 전 머리글 그대로 → service가 약사 확인을 켠다


def test_no_key_and_empty_file_means_no_lookup(permit):
    assert unreviewed_references([{"medication_id": 1, "name": "포리부틴드라이시럽"}], permit=permit) == {}


def test_fetch_sources_looks_at_file_first(monkeypatch):
    def no_api(client, seq):
        raise AssertionError("API를 부르면 안 돼요")

    monkeypatch.setattr(udr, "fetch_permit_document", no_api)
    monkeypatch.setattr(udr, "default_prefetched", lambda: PrefetchedSources({"77": _src("77")}, frozenset({"88"})))
    udr._cache.clear()
    assert udr.fetch_sources("77").doc.item_seq == "77"
    assert udr.fetch_sources("88") is None


# ------------------------------------------------------------------ 파일에서 되살리기


@pytest.mark.parametrize("easy", [True, False])
@pytest.mark.parametrize("same_product", [True, False])
def test_restored_sources_summarize_like_api_sources(easy, same_product):
    src = _src(easy=easy)
    restored = sources_from_dict(json.loads(json.dumps(sources_to_dict(src), ensure_ascii=False)))
    assert summarize_unreviewed(restored, same_product) == summarize_unreviewed(src, same_product)
    assert isinstance(restored.doc, PermitDocument)
    assert (restored.easy is None) == (not easy)


def test_load_prefetched_reads_items_and_missing(tmp_path):
    path = _write(tmp_path / "p.json.gz", _file_data({"1": _src("1")}, missing=["9"]))
    pre = load_prefetched(path)
    assert set(pre.items) == {"1"} and pre.missing == frozenset({"9"})
    assert pre.lookup("1")[0] and pre.lookup("9") == (True, None) and pre.lookup("2") == (False, None)


def test_load_prefetched_skips_broken_item(tmp_path):
    data = _file_data({"1": _src("1")})
    data["items"]["2"] = {"doc": {"item_name": "item_seq 칸 없음"}}
    data["items"]["3"] = "글자"
    assert set(load_prefetched(_write(tmp_path / "p.json.gz", data)).items) == {"1"}


def _broken_files(tmp_path: Path) -> dict[str, Path]:
    (tmp_path / "plain.json.gz").write_text('{"format_version": 1}', encoding="utf-8")  # gzip이 아님
    (tmp_path / "empty.json.gz").write_bytes(b"")
    with gzip.open(tmp_path / "half.json.gz", "wt", encoding="utf-8") as f:
        f.write('{"format_version": 1, "items": {')
    _write(tmp_path / "list.json.gz", [1, 2])
    _write(tmp_path / "old.json.gz", {**_file_data({"1": _src("1")}), "format_version": 0})
    return {p.name: p for p in tmp_path.iterdir()} | {"none": tmp_path / "없는파일.json.gz"}


def test_broken_empty_or_missing_file_is_empty(tmp_path):
    for name, path in _broken_files(tmp_path).items():
        assert len(load_prefetched(path)) == 0, name


def test_broken_file_falls_back_to_api(tmp_path, permit):
    for path in _broken_files(tmp_path).values():
        fetch = CountingFetch()
        refs = unreviewed_references(
            [{"medication_id": 1, "name": "포리부틴드라이시럽"}],
            permit=permit,
            fetch=fetch,
            prefetched=load_prefetched(path),
        )
        assert fetch.calls == ["1"] and is_unreviewed(refs[1])


# ------------------------------------------------------------------ 미리 받기 스크립트


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location(
        "prefetch_mfds_sources", ROOT / "scripts/rag/prefetch_mfds_sources.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass가 모듈을 찾는다
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(spec.name, None)


def test_script_output_is_read_by_guide(tmp_path, script):
    state = {
        "1": {"item_seq": "1", "status": "ok", "fetched_at": "2026-12-02", "data": sources_to_dict(_src("1"))},
        "2": {"item_seq": "2", "status": "missing", "fetched_at": "2026-12-02"},
        "3": {"item_seq": "3", "status": "failed", "fetched_at": "2026-12-02", "error": "timeout"},
    }
    args = argparse.Namespace(ranking=tmp_path / "ranking.csv", top=100)
    out = tmp_path / "p.json.gz"
    counts = script.write_output(out, state, ["1", "2", "3", "4"], args)
    assert dict(counts) == {"ok": 1, "missing": 1, "failed": 1, "not_yet": 1}
    with gzip.open(out, "rt", encoding="utf-8") as f:
        raw = json.load(f)
    assert raw["items"]["1"]["fetched_at"] == "2026-12-02" and raw["failed"][0]["item_seq"] == "3"
    assert raw["parser"] and raw["source"]["top"] == 100
    pre = load_prefetched(out)
    assert summarize_unreviewed(pre.items["1"], True) == summarize_unreviewed(_src("1"), True)
    assert pre.missing == frozenset({"2"})  # 실패한 품목은 파일에 없는 것으로 보고 가이드가 API로 간다


def test_script_picks_items_up_to_top_rank(tmp_path, script):
    path = tmp_path / "ranking.csv"
    rows = [
        {"순위": 1, "순위_검수뺌": 1, "투여경로": "내복", "품목기준코드": "11 12"},
        {"순위": 1, "순위_검수뺌": 1, "투여경로": "주사", "품목기준코드": "13"},
        {"순위": 2, "순위_검수뺌": "", "투여경로": "내복", "품목기준코드": "21"},  # 검수 문서 있음
        {"순위": 3, "순위_검수뺌": 2, "투여경로": "외용", "품목기준코드": "31 11"},
        {"순위": 4, "순위_검수뺌": 3, "투여경로": "내복", "품목기준코드": "41"},
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        import csv

        w = csv.DictWriter(f, fieldnames=script.RANKING_FIELDS, restval="")
        w.writeheader()
        w.writerows(rows)
    assert script.items_to_fetch(path, top=2) == ["11", "12", "31"]


def test_script_picks_teen_rank_too(tmp_path, script):
    """10~19세 순위로만 들어오는 성분(0~9세 순위 밖이거나 0~9세 처방이 없음)도 받는다."""
    path = tmp_path / "ranking.csv"
    rows = [
        {"순위": 1, "순위_검수뺌": 1, "10~19세_순위_검수뺌": 5, "투여경로": "내복", "품목기준코드": "11"},
        {"순위": 9, "순위_검수뺌": 9, "10~19세_순위_검수뺌": 1, "투여경로": "내복", "품목기준코드": "91"},
        {"순위": 8, "순위_검수뺌": 8, "10~19세_순위_검수뺌": 7, "투여경로": "내복", "품목기준코드": "81"},
        {"순위": "", "순위_검수뺌": "", "10~19세_순위_검수뺌": 2, "투여경로": "외용", "품목기준코드": "71"},
        {
            "순위": "",
            "순위_검수뺌": "",
            "10~19세_순위_검수뺌": "",
            "투여경로": "내복",
            "품목기준코드": "61",
        },  # 검수 문서 있음
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        import csv

        w = csv.DictWriter(f, fieldnames=script.RANKING_FIELDS, restval="")
        w.writeheader()
        w.writerows(rows)
    assert script.items_to_fetch(path, top=2) == ["11", "91", "71"]


def test_script_ranks_each_age_band_separately(script):
    """나이대마다 따로 순위를 매기고, 검수 문서가 있는 성분은 검수뺌 순위를 비운다."""
    from collections import Counter

    usage = {
        "A": Counter({"0~9세_out": 100, "10~19세_out": 10}),
        "B": Counter({"0~9세_out": 50, "10~19세_out": 30}),
        "C": Counter({"10~19세_out": 20}),  # 10~19세에만 처방
    }
    reviewed = {"B": ["문서"]}
    assert script.band_ranks(usage, "0~9세", reviewed) == {"A": (1, 1), "B": (2, "")}
    assert script.band_ranks(usage, "10~19세", reviewed) == {"B": (1, ""), "C": (2, 1), "A": (3, 2)}


def test_script_carries_over_links_only_for_items_without_code(tmp_path, script):
    """새 표준코드에 성분코드가 빈 품목만 지난 순위표의 연결을 이어받는다. 성분코드가 있으면 새 판을 따른다."""
    from collections import defaultdict

    links = script.CodeLinks(defaultdict(set), defaultdict(set), defaultdict(set))
    links.seqs["111101ATB"].add("1")  # 새 판에도 있는 품목
    links.seq_to_codes["1"].add("111101ATB")
    links.seqs["222201ATB"].add("3")  # 새 판에서 다른 성분으로 옮겨 간 품목
    links.seq_to_codes["3"].add("222201ATB")
    previous = tmp_path / "previous.csv"
    with previous.open("w", encoding="utf-8", newline="") as f:
        import csv

        w = csv.DictWriter(f, fieldnames=script.RANKING_FIELDS, restval="")
        w.writeheader()
        w.writerow({"주성분코드9": "111101ATB 111102ATB", "품목기준코드": "1 2 3"})

    assert script.carry_over_links(links, previous) == {"2"}
    assert links.seqs["111101ATB"] == {"1", "2"} and links.seqs["111102ATB"] == {"2"}
    assert links.seq_to_codes["2"] == {"111101ATB", "111102ATB"}
    assert links.seq_to_codes["3"] == {"222201ATB"}  # 새 판을 따름


def test_script_stops_at_daily_limit_and_quota_response(tmp_path, script):
    book = script.CallBook(tmp_path / "calls.json", {"permit": 1, "dur": 0, "easy": 0})
    url = f"https://example.test/{script.PERMIT_DETAIL}"
    book.before_request(httpx.Request("GET", url))
    with pytest.raises(script.DailyLimitError):
        book.before_request(httpx.Request("GET", url))
    again = script.CallBook(tmp_path / "calls.json", {"permit": 1})  # 같은 날 다시 실행해도 센 수가 남는다
    assert again.calls["permit"] == 1

    quota = httpx.Response(
        200,
        text="<returnAuthMsg>LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR</returnAuthMsg>",
        request=httpx.Request("GET", url),
    )
    with pytest.raises(script.QuotaExceededError):
        script.check_quota(quota)
    with pytest.raises(script.QuotaExceededError):
        script.check_quota(httpx.Response(429, request=httpx.Request("GET", url)))
    script.check_quota(
        httpx.Response(200, json={"body": {}}, request=httpx.Request("GET", url))
    )  # 정상 응답은 지나간다
