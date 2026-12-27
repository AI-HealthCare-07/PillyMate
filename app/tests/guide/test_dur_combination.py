"""식약처 DUR 병용금기 로컬 표로 허가 원문·검수 문서 판단을 보완한다 (dur_combination).

실제 DUR 표는 라이선스 확인 전이라 Git에 없다. 여기서는 작은 CSV로 scripts/build_dur_combination.py를 돌려 만든 표를 쓴다.
약은 실제 허가 품목(app/data/drug_permit.csv)의 보험코드를 쓰고, DUR 성분 코드는 실제 DUR 코드 형식을 따른다.
"""

from __future__ import annotations

import csv
import importlib.util
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.core import config
from app.services.guide import combination_notice as cn
from app.services.guide import drug_reference, service
from app.services.guide import dur_combination as dur
from app.services.guide import pharmacist_reasons as pr
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.view import to_view

ORIGINAL_DEFAULT_TABLE = dur.default_table  # 루트 conftest가 바꾸기 전 함수 (표 없음·깨진 표 시험용)
ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("build_dur_combination", ROOT / "scripts" / "build_dur_combination.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)  # type: ignore[union-attr]

CLARI, DOMPE, AZITHRO = "134901ATB", "148402ATB", "110701ASY"
REASON_QT = "QTc 연장 효과 증대로 심각한 위험 가능성"


def _permit(prefix: str) -> dict[str, str]:
    with open(ROOT / "app/data/drug_permit.csv", encoding="utf-8-sig") as f:
        return next(
            r for r in csv.DictReader(f) if r["ITEM_NAME"].startswith(prefix) and not r["CANCEL_DATE"] and r["EDI_CODE"]
        )


def _med(i: int, prefix: str, route: str = "ORAL") -> dict[str, Any]:
    r = _permit(prefix)
    return {
        "medication_id": i,
        "name": r["ITEM_NAME"].split("(")[0],
        "insurance_code": r["EDI_CODE"].split(",")[0].strip(),
        "item_seq": r["ITEM_SEQ"],
        "route": route,
    }


def _row(a: tuple[str, str], b: tuple[str, str], reason: str = REASON_QT, note: str = "") -> dict[str, str]:
    """(성분코드, 제품코드) 두 개 → DUR CSV 한 행."""
    return {
        **{
            "성분명A": f"ing {a[0]}",
            "성분코드A": a[0],
            "제품코드A": a[1],
            "제품명A": "A",
            "업소명A": "",
            "구분A": "급여",
        },
        **{
            "성분명B": f"ing {b[0]}",
            "성분코드B": b[0],
            "제품코드B": b[1],
            "제품명B": "B",
            "업소명B": "",
            "구분B": "급여",
        },
        **{"고시번호": "1", "고시적용일": "2026-07-21", "금기사유": reason, "비고": note},
    }


def _csv(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="cp949", newline="") as f:
        w = csv.DictWriter(f, fieldnames=build.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path


@pytest.fixture
def use_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[list[dict[str, str]]], dur.DurTable]:
    """작은 DUR 표를 만들어 가이드가 쓰게 한다."""

    def make(rows: list[dict[str, str]]) -> dur.DurTable:
        manifest = build.build(_csv(tmp_path / "dur.csv", rows), tmp_path)
        assert manifest["problems"] == []
        table = dur.load_table(tmp_path / "dur_combination.json.gz")
        monkeypatch.setattr(dur, "default_table", lambda: table)
        return table

    return make


def _edi(m: dict[str, Any]) -> str:
    return m["insurance_code"]


def _clari_dompe(use_table, note: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    a, b = _med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")
    use_table([_row((CLARI, _edi(a)), (DOMPE, _edi(b)), note=note)])
    return a, b


# ------------------------------------------------------------ 생성 스크립트
def test_build_keeps_leading_zero_and_is_reproducible(tmp_path: Path):
    src = _csv(
        tmp_path / "dur.csv",
        [_row((CLARI, "75700010"), (DOMPE, "642100010")), _row((DOMPE, "642100010"), (CLARI, "75700010"))],
    )
    m1 = build.build(src, tmp_path / "o1")
    m2 = build.build(src, tmp_path / "o2")
    assert m1["problems"] == [] and m1["records"] == 2 and m1["pairs"] == 1
    assert m1["latest_notice_date"] == "2026-07-21" and m1["license"].startswith("공공누리 제2유형")
    assert (tmp_path / "o1/dur_combination.json.gz").read_bytes() == (
        tmp_path / "o2/dur_combination.json.gz"
    ).read_bytes()
    assert m1["output_sha256"] == m2["output_sha256"] and len(m1["source_sha256"]) == 64
    table = dur.load_table(tmp_path / "o1/dur_combination.json.gz")
    assert table.products["075700010"] == CLARI  # CSV에 숫자로 저장돼 빠진 앞자리 0을 채운다
    assert table.manifest["output_sha256"] == m1["output_sha256"]


def test_build_reports_mixed_conditions_and_bad_codes(tmp_path: Path):
    rows = [
        _row((CLARI, "111111111"), (DOMPE, "222222222")),
        _row((CLARI, "111111111"), (DOMPE, "222222222"), note="48시간 이내 병용금기"),
    ]
    rows.append(_row(("BAD", "x"), (DOMPE, "222222222")))
    problems = build.build(_csv(tmp_path / "dur.csv", rows), tmp_path)["problems"]
    assert any("비고가 둘 이상" in p for p in problems) and any("형식 문제" in p for p in problems)


# ------------------------------------------------------------ 표가 없을 때
def test_without_table_guide_uses_existing_judgement_only():
    a, b = _med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")
    assert dur.default_table() is None and dur.status()["enabled"] is False
    out = cn.combinations([a, b])
    assert out and all(not taboo for _, taboo in out.values())  # 검수 문서 '확인'만 (예전 그대로)
    assert not any("DUR" in s for said, _ in out.values() for s in said)


def _settings(monkeypatch: pytest.MonkeyPatch, enabled: bool, path: Path, source: str = "table") -> None:
    """설정(DUR_COMBINATION_ENABLED·_SOURCE·_PATH)으로 루트 conftest가 바꾸기 전 default_table을 시험한다."""
    monkeypatch.setattr(config, "DUR_COMBINATION_ENABLED", enabled)
    monkeypatch.setattr(config, "DUR_COMBINATION_SOURCE", source)
    monkeypatch.setattr(config, "DUR_COMBINATION_PATH", str(path))
    monkeypatch.setattr(dur, "default_table", ORIGINAL_DEFAULT_TABLE)
    dur._table_at.cache_clear()


def _valid_table(tmp_path: Path) -> Path:
    a, b = _med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")
    assert (
        build.build(_csv(tmp_path / "dur.csv", [_row((CLARI, _edi(a)), (DOMPE, _edi(b)))]), tmp_path)["problems"] == []
    )
    return tmp_path / "dur_combination.json.gz"


def test_default_setting_is_off():
    assert type(config).model_fields["DUR_COMBINATION_ENABLED"].default is False
    assert type(config).model_fields["DUR_COMBINATION_SOURCE"].default == "api"  # 켜면 API (라이선스 제한 없음)
    assert type(config).model_fields["DUR_COMBINATION_PATH"].default.endswith("dur_combination.json.gz")


def test_off_ignores_existing_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _settings(monkeypatch, False, _valid_table(tmp_path))
    assert dur.default_table() is None
    st = dur.status()
    assert st["enabled"] is False and "설정 꺼짐" in st["off_reason"]
    out = cn.combinations([_med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")])
    assert not any("DUR" in t for said, _ in out.values() for t in said)  # 표가 있어도 기존 판단만


def test_on_uses_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _settings(monkeypatch, True, _valid_table(tmp_path))
    assert dur.default_table() is not None and dur.status()["enabled"] is True
    out = cn.combinations([_med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")])
    assert all(taboo for _, taboo in out.values())


@pytest.mark.parametrize("broken", [None, b"not gzip", b"\x1f\x8b\x08\x00garbage"])
def test_on_but_missing_or_broken_table_falls_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken):
    path = tmp_path / "dur_combination.json.gz"
    if broken is not None:
        path.write_bytes(broken)
    _settings(monkeypatch, True, path)
    assert dur.default_table() is None
    st = dur.status()
    assert st["enabled"] is False and "표 없음" in st["off_reason"]
    meds = [_full(_med(1, "클래리시드건조시럽")), _full(_med(2, "하미돈현탁액"))]
    on = service.generate_guide(_CHILD, _RX, meds, None, _quiet_llm)
    monkeypatch.setattr(config, "DUR_COMBINATION_ENABLED", False)
    off = service.generate_guide(_CHILD, _RX, meds, None, _quiet_llm)

    # 켜 두었는데 표를 못 읽으면 꺼진 것과 같은 가이드. 만든 시각(초 단위)은 두 번 만드는 사이 초가 바뀌면 달라서 뺀다
    def _without_time(guide: dict) -> dict:
        return {k: v for k, v in guide.items() if k != "generated_at"}

    assert _without_time(on) == _without_time(off)
    dur._table_at.cache_clear()


# ------------------------------------------------------------ 출처: 식약처 DUR API (12/22)
def _fake_dur(fail: bool = False):
    """클래리트로마이신(D000373) ↔ 돔페리돈(D000297) 금기만 있는 가짜 DUR API."""
    from app.services import dur_api
    from app.services.guide.mfds_drug_info_api import MfdsTemporaryError

    clari = dur_api.DurItemInfo(
        "clari", frozenset({"D000373"}), (dur_api.TabooRule("D000297", "돔페리돈", "", "QTc 연장", ""),), frozenset()
    )
    dompe = dur_api.DurItemInfo("dompe", frozenset({"D000297"}), (), frozenset())

    def fetch(seqs: set[str]) -> dict:
        if fail:
            raise MfdsTemporaryError("식약처 DUR API에 연결하지 못했어요")
        return {s: clari if s == CLARI_SEQ else dompe for s in seqs}

    return fetch


CLARI_SEQ = "200008815"


def test_on_with_api_source_uses_dur_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.services import dur_api

    _settings(monkeypatch, True, tmp_path / "없는표.json.gz", source="api")
    monkeypatch.setattr(dur_api, "fetch_items", _fake_dur())
    assert dur.default_table() is None  # 표는 쓰지 않는다
    st = dur.status()
    assert st["enabled"] is True and st["source"] == "api"
    a = {**_med(1, "클래리시드건조시럽"), "item_seq": CLARI_SEQ}
    b = _med(2, "하미돈현탁액")
    unknown = {"medication_id": 3, "name": "아무도모르는약물", "insurance_code": "", "item_seq": ""}

    got = dur.judge_all([a, b, unknown], 60)

    assert got[frozenset((1, 2))].verdict == dur.TABOO
    assert [r.reason for r in got[frozenset((1, 2))].rules] == ["QTc 연장"]
    assert got[frozenset((1, 3))].verdict == dur.NO_CODE  # 허가 품목을 못 찾으면 모름 (금기 없음이 아니다)
    out = cn.combinations([a, b])
    assert all(taboo for _, taboo in out.values())


def test_on_with_api_failure_falls_back_to_existing_judgement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.services import dur_api

    _settings(monkeypatch, True, tmp_path / "없는표.json.gz", source="api")
    monkeypatch.setattr(dur_api, "fetch_items", _fake_dur(fail=True))
    meds = [_full({**_med(1, "클래리시드건조시럽"), "item_seq": CLARI_SEQ}), _full(_med(2, "하미돈현탁액"))]

    assert dur.judge_all(meds, 60) == {}
    on = service.generate_guide(_CHILD, _RX, meds, None, _quiet_llm)
    monkeypatch.setattr(config, "DUR_COMBINATION_ENABLED", False)
    off = service.generate_guide(_CHILD, _RX, meds, None, _quiet_llm)
    assert {k: v for k, v in on.items() if k != "generated_at"} == {k: v for k, v in off.items() if k != "generated_at"}


# ------------------------------------------------------------ 대표 사례
def test_clarithromycin_domperidone_becomes_taboo_on_both_cards(use_table):
    a, b = _clari_dompe(use_table)
    out = cn.combinations([a, b])
    for mid in (1, 2):
        said, taboo = out[mid]
        assert taboo and len(said) == 1  # 같은 조합은 카드마다 문장 하나
        assert "식약처 DUR에 등록돼 있어요(사유: QTc" in said[0]
        assert (
            "설명에도 관련 내용이 있어요: “함께 먹으면 안 되는 약이 많아요(돔페리돈 등)" in said[0]
        )  # 검수 문서 인용 보존
        assert "같이 먹여도 되는지" not in said[0]
    assert "하미돈현탁액과" in out[1][0][0] and "클래리시드건조시럽" in out[2][0][0]


def test_azithromycin_domperidone_new_taboo(use_table):
    a, b = _med(1, "지스로맥스건조시럽"), _med(2, "하미돈현탁액")
    assert cn.combinations([a, b]) == {}  # DUR 없이는 알림 없음
    use_table([_row((AZITHRO, _edi(a)), (DOMPE, _edi(b)))])
    out = cn.combinations([a, b])
    assert {mid: taboo for mid, (_, taboo) in out.items()} == {1: True, 2: True}
    assert all(len(said) == 1 and "병용금기" in said[0] for said, _ in out.values())


def test_permit_quote_keeps_its_condition_and_gets_dur_source(use_table, monkeypatch: pytest.MonkeyPatch):
    a, b = _med(1, "클래리시드건조시럽"), _med(2, "하미돈현탁액")
    use_table([_row((CLARI, _edi(a)), (DOMPE, _edi(b)))])
    text = "다음 약을 투여 중인 환자: 1일 400 mg 이상 투여 시 돔페리돈과의 병용"
    monkeypatch.setattr(cn.tn, "full_contraindication", lambda m: text if m["medication_id"] == 1 else "")
    out = cn.combinations([a, b])
    for mid in (1, 2):
        said, taboo = out[mid]
        assert taboo and len(said) == 1
        assert "1일 400 mg 이상" in said[0] and "식약처 허가정보" in said[0]  # 원문 인용·조건 그대로
        assert said[0].count("DUR") == 1 and "식약처 DUR에도 병용금기로 등록돼 있어요(사유: QTc" in said[0]


# ------------------------------------------------------------ 조건부 금기
@pytest.mark.parametrize(
    "note", ["48시간 이내 병용금기", "1주에 MTX 15mg 이상 투여시 병용금기", "만성 림프구성 백혈병 환자 병용금기"]
)
def test_unverifiable_condition_is_check_with_condition_kept(use_table, note):
    a, b = _clari_dompe(use_table, note)
    out = cn.combinations([a, b])
    for said, taboo in out.values():
        assert not taboo and len(said) == 1  # 같은 처방이라고 조건 충족으로 정하지 않는다
        assert f"조건: {note}, 사유: QTc" in said[0] and "적힌 조건에 해당하는지" in said[0]
    guide = {"medications": [{"medication_id": 1, "cautions": []}, {"medication_id": 2, "cautions": []}]}
    assert set(cn.apply_prescribed_combinations(guide, [a, b], set()).values()) == {cn.REASON_DUR_CONDITION}


def test_adult_age_condition_does_not_apply_to_child_but_keeps_existing(use_table):
    a, b = _clari_dompe(use_table, "75세 이상 남성 병용금기")
    out = cn.combinations([a, b], age_months=60)
    assert dur.judge(a, b, dur.default_table(), 60).verdict == dur.NOT_MET
    assert not any("DUR" in s for said, _ in out.values() for s in said)
    assert all("같이 먹여도 되는지" in said[0] for said, _ in out.values())  # 기존 검수 문서 판단은 그대로
    assert dur.judge(a, b, dur.default_table(), None).verdict == dur.CONDITION  # 나이를 모르면 확인


def test_emergency_exception_has_no_guardian_sentence(use_table):
    a, b = _med(1, "벤토린흡입액"), _med(2, "대한에피네프린주사액")
    use_table(
        [
            _row(
                ("222501CSI", _edi(a)),
                ("153602BIJ", _edi(b)),
                "부정맥 또는 심정지",
                "(병용금기)소생 등의 위급상황 제외",
            )
        ]
    )
    assert dur.judge(a, b, dur.default_table()).verdict == dur.EMERGENCY
    out = cn.combinations([a, b])
    assert not any(
        "DUR" in s or "위급" in s for said, _ in out.values() for s in said
    )  # 금기 문장을 새로 만들지 않는다
    assert cn.emergency_exceptions([a, b]) == {1, 2}  # 서버 로그용으로 찾는다 (보호자 화면에는 안 냄, #173 리뷰)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """저장소의 허가 원문 파일을 쓴다 (루트 conftest는 기본으로 빈 파일로 본다)."""
    monkeypatch.setattr(udr, "default_prefetched", _prefetched)


def _prefetched() -> udr.PrefetchedSources:
    if not hasattr(_prefetched, "v"):
        _prefetched.v = udr.load_prefetched(udr.PREFETCHED_PATH)  # type: ignore[attr-defined]
    return _prefetched.v  # type: ignore[attr-defined]


def _patch_epinephrine(use_table) -> tuple[dict[str, Any], dict[str, Any]]:
    a, b = _med(1, "호쿠테롤패취", "EXTERNAL"), _med(2, "대한에피네프린주사액", "INJECTION")
    use_table(
        [
            _row(
                ("452101CPC", _edi(a)),
                ("153602BIJ", _edi(b)),
                "부정맥 또는 심정지",
                "(병용금기)소생 등의 위급상황 제외",
            )
        ]
    )
    return a, b


def test_emergency_exception_is_kept_next_to_permit_taboo(use_table, permit_texts):
    a, b = _patch_epinephrine(use_table)
    assert "에피네프린" in cn.tn.full_contraindication(a)  # 허가 원문 금기가 실제로 있다
    before = {m: said for m, (said, _) in cn.combinations([a, b]).items()}
    assert before  # 허가 원문 금기 문장은 그대로 나간다
    for said in before.values():
        assert len(said) == 1
        text = said[0]
        assert "식약처 허가정보" in text  # 기존 허가 원문 인용은 그대로
        assert "(병용금기)소생 등의 위급상황 제외" in text  # DUR 원문 예외 그대로 (쉬운 말 바꾸기 전)
        assert "부정맥 또는 심정지" in text
        assert text.index("위급상황 제외") < text.index("꼭 확인해 주세요")  # 확인 권유보다 예외가 먼저
        assert text.count("꼭 확인해 주세요") == 1


def test_emergency_guide_keeps_permit_text_without_dur(use_table, permit_texts):
    a, b = _patch_epinephrine(use_table)
    guide = service.generate_guide(_CHILD, _RX, [_full(a), _full(b)], None, _quiet_llm)
    for card in guide["medications"]:
        text = " ".join(card["cautions"])
        assert "식약처 허가정보" in text
        assert "(병용금기)소생 등의 위급상황 제외" not in text  # DUR에서 가져온 예외는 동일 처방 가이드에 붙이지 않는다
        if card["medication_id"] == 2:  # 응급약(에피네프린) 카드: 쓰지 말라는 문장이 없다
            assert not any(w in text for w in ("쓰지 마", "사용하지 마", "맞지 마", "투여하지 마", "먹이지 마"))
        reason = card["pharmacist_check"]["reason"]
        assert "함께 처방된 약 금기" in reason  # 허가 원문 금기의 약사 확인 근거는 그대로
        assert "위급" not in reason and "응급" not in reason  # DUR 응급 예외는 약사 확인 칸에 내지 않는다 (#173 리뷰)


# ------------------------------------------------------------ 약 연결·복합제·경로
def test_not_listed_and_unknown_are_different(use_table):
    a, b = _clari_dompe(use_table)
    table = dur.default_table()
    other = _med(3, "타이레놀")
    assert dur.codes(other, table)[0] == dur.NOT_LISTED  # 코드는 확인했지만 DUR에 없음
    unknown = {"medication_id": 4, "name": "처음보는약시럽"}
    assert dur.codes(unknown, table)[0] == dur.UNKNOWN
    assert dur.judge(a, unknown, table).verdict == dur.NO_CODE  # 모름은 '금기 없음'이 아니다
    assert dur.judge(a, other, table).verdict == dur.NONE


def test_found_by_permit_item_when_prescription_has_no_code(use_table):
    a, b = _clari_dompe(use_table)
    no_code = {**b, "insurance_code": ""}
    assert dur.codes(no_code, dur.default_table())[:2] == (dur.FOUND, frozenset({DOMPE}))


KOPU_TABLET_EDI = "642102300"  # 코푸정 (코푸시럽과 성분이 다름: 구아이페네신 ↔ 염화암모늄)
KOPU_X = "999801ATB"  # 시험용 성분코드


def _kopu_table(use_table) -> tuple[dur.DurTable, dict[str, Any]]:
    """시험용 DUR 표: 코푸정 제품코드만 하미돈(돔페리돈)과 금기 쌍 (#173 리뷰 재현)."""
    dompe = _med(2, "하미돈현탁액")
    return use_table([_row((KOPU_X, KOPU_TABLET_EDI), (DOMPE, _edi(dompe)))]), dompe


def test_name_with_different_ingredient_candidates_is_unknown(use_table):
    """보험코드 없는 '코푸' → 허가 후보 코푸시럽·코푸정(성분 다름). 코푸정의 DUR 금기를 붙이지 않고 모름으로 둔다."""
    table, dompe = _kopu_table(use_table)
    kopu = {"medication_id": 1, "name": "코푸"}
    ingredients, items, _ = drug_reference._default_index().permit.lookup(kopu)
    assert ingredients is None and {it.item_name for it in items} >= {"코푸시럽", "코푸정"}
    assert dur.codes(kopu, table) == (dur.UNKNOWN, frozenset(), "허가 후보 성분 다름")
    assert dur.judge(kopu, dompe, table).verdict == dur.NO_CODE  # 리뷰: 수정 전 TABOO
    assert not any("DUR" in " ".join(texts) for texts, _ in cn.combinations([kopu, dompe]).values())


def test_exact_name_seq_or_code_keeps_dur(use_table):
    """정확한 이름·품목기준코드·보험코드가 있으면 그 제품 코드로 그대로 판단한다."""
    table, dompe = _kopu_table(use_table)
    for med, how in (
        ({"medication_id": 1, "name": "코푸정"}, "허가 보험코드"),
        ({"medication_id": 1, "name": "코푸", "item_seq": "199604977"}, "허가 보험코드"),  # 코푸정 품목기준코드
        ({"medication_id": 1, "name": "코푸", "insurance_code": KOPU_TABLET_EDI}, "보험코드"),
    ):
        assert dur.codes(med, table) == (dur.FOUND, frozenset({KOPU_X}), how), med
        assert dur.judge(med, dompe, table).verdict == dur.TABOO
    syrup = {"medication_id": 1, "name": "코푸시럽"}
    assert dur.codes(syrup, table)[0] == dur.NOT_LISTED  # 코드는 확인, DUR 표에 없음
    assert dur.judge(syrup, dompe, table).verdict == dur.NONE


def test_name_with_same_ingredient_candidates_keeps_dur(use_table):
    """'클래리시드' → 정·건조시럽 등 4품목, 성분이 모두 같으면 후보 보험코드로 그대로 찾는다."""
    a, b = _clari_dompe(use_table)
    clari = {"medication_id": 1, "name": "클래리시드"}
    ingredients, items, _ = drug_reference._default_index().permit.lookup(clari)
    assert ingredients is not None and len(items) > 1
    assert dur.codes(clari, dur.default_table())[:2] == (dur.FOUND, frozenset({CLARI}))
    assert dur.judge(clari, b, dur.default_table()).verdict == dur.TABOO


def test_unknown_keeps_existing_permit_judgement(use_table, permit_texts, monkeypatch: pytest.MonkeyPatch):
    """DUR 모름(NO_CODE)은 '함께 써도 됨'이 아니다: DUR 문장만 없고 허가 원문 금기 판단은 DUR을 끈 것과 같다."""
    itra, dompe = _med(1, "이트라정"), _med(2, "하미돈현탁액")
    table = use_table([_row((ITRA, _edi(itra)), (DOMPE, _edi(dompe)))])
    real_codes = dur.codes

    def codes_unknown_itra(med: dict[str, Any], t: dur.DurTable) -> tuple[str, frozenset[str], str]:
        return (dur.UNKNOWN, frozenset(), "허가 후보 성분 다름") if med is itra else real_codes(med, t)

    monkeypatch.setattr(dur, "codes", codes_unknown_itra)
    assert dur.judge(itra, dompe, table).verdict == dur.NO_CODE
    on = cn.combinations([itra, dompe])
    monkeypatch.setattr(dur, "default_table", lambda: None)
    off = cn.combinations([itra, dompe])
    assert on == off  # 모름이면 DUR을 끈 것과 같다 (금기를 지우지도, 새로 만들지도 않음)
    assert "돔페리돈" in " ".join(on[1][0]) and "DUR" not in " ".join(on[1][0])  # 허가 원문 금기는 그대로


def test_combination_product_uses_its_registered_code_only(use_table):
    combo, single, dompe = _med(1, "코대원포르테시럽"), _med(2, "지스로맥스건조시럽"), _med(3, "하미돈현탁액")
    use_table(
        [
            _row(("E00100ASY", _edi(combo)), (DOMPE, _edi(dompe))),
            _row((AZITHRO, _edi(single)), ("999901ATB", "123456789")),
        ]
    )
    table = dur.default_table()
    assert dur.judge(combo, dompe, table).verdict == dur.TABOO  # 복합제 코드로 등록된 쌍
    assert dur.judge(single, dompe, table).verdict == dur.NONE  # 다른 쌍을 성분으로 쪼개 추정하지 않는다


def test_eye_drop_contraindication_is_kept(use_table):
    a, b = _med(1, "유시락스시럽"), _med(2, "크라비트점안액", route="EXTERNAL")
    use_table([_row(("172901ASY", _edi(a)), ("183245COS", _edi(b)), "심부정맥 위험 증가 가능")])
    out = cn.combinations([a, b])
    assert out[1][1] and out[2][1]
    assert "사용하기 전에" in out[2][0][0]  # 눈약 카드는 '사용하기'


# ------------------------------------------------------------ 약사 확인 이유·주의 칸
def test_dur_reasons_are_code_reasons_not_llm():
    assert pr.classify(cn.REASON_DUR).status == pr.CONFIRMED
    assert pr.classify(cn.REASON_DUR_CONDITION).status == pr.NEEDS_CHECK
    assert len(cn.REASON_DUR) <= 80 and len(cn.REASON_DUR_CONDITION) <= 80
    assert not pr.SCREEN_BANNED.search(cn.REASON_DUR + cn.REASON_DUR_CONDITION)


def test_dur_reason_survives_with_many_other_reasons():
    parts = [
        cn.REASON_DUR,
        "계란: 앱이 이 약의 첨가제를 확인하지 못했어요",
        "천식: 식약처 허가정보에 금기·주의로 적혀 있어요",
        "아이가 최근 다른 약을 먹었다면 함께 먹여도 되는지 약사에게 확인해 주세요 아주 긴 LLM 이유 문장이에요",
    ]
    text = service.finalize_pharmacist_reasons(
        {"medications": [{"pharmacist_check": {"needed": True, "reason": "; ".join(parts)}}]}
    )
    reason = text["medications"][0]["pharmacist_check"]["reason"]
    assert len(reason) <= 80 and "(DUR)" in reason


def _quiet_llm(_system: str, user: str) -> str:
    meds = json.loads(user)["medications"]
    full = ["처방대로 먹여요.", "열이 나면 알려요.", "토하면 알려요.", "약을 거르지 마요."]
    return json.dumps(
        {
            "summary": "오늘 처방 약을 정리했어요.",
            "medications": [
                {"medication_id": m["medication_id"], "purpose": "처방받은 약이에요.",
                 "how_to_give": ["처방대로 먹여요."], "cautions": full, "common_side_effects": [],
                 "pharmacist_check_needed": True, "pharmacist_check_reason": "다른 약과 함께 먹여도 되는지 약사에게 물어보세요"}
                for m in meds
            ],
            "home_care_picks": [],
        },
        ensure_ascii=False,
    )  # fmt: skip


_CHILD = {"birth_date": "2022-01-01", "allergies": ""}
_RX = {"prescription_id": 1, "prescription_date": "2026-12-14", "diagnosis_user_input": "감기"}


def _full(m: dict[str, Any]) -> dict[str, Any]:
    return {
        **m,
        "dose_per_time": 3,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 3,
        "dosage_form": "시럽",
        "usage": "1일 3회",
    }


@pytest.mark.parametrize("first", ["클래리시드건조시럽", "지스로맥스건조시럽"])
def test_guide_does_not_query_same_prescription_dur(use_table, monkeypatch: pytest.MonkeyPatch, first):
    a, b = _med(1, first), _med(2, "하미돈현탁액")
    use_table([_row((CLARI if first.startswith("클") else AZITHRO, _edi(a)), (DOMPE, _edi(b)))])
    assert dur.judge_all([a, b], 60)  # 같은 처방의 DUR 조합이 있어도 가이드에는 적용하지 않는다
    monkeypatch.setattr(config, "DUR_COMBINATION_ENABLED", True)

    def fail_if_called(*args, **kwargs):
        pytest.fail("동일 처방 가이드에서 DUR 병용금기 조회를 호출했어요")

    monkeypatch.setattr(dur, "judge_all", fail_if_called)
    guide = service.generate_guide(_CHILD, _RX, [_full(a), _full(b)], None, _quiet_llm)
    monkeypatch.setattr(config, "DUR_COMBINATION_ENABLED", False)
    off = service.generate_guide(_CHILD, _RX, [_full(a), _full(b)], None, _quiet_llm)
    assert {k: v for k, v in guide.items() if k != "generated_at"} == {
        k: v for k, v in off.items() if k != "generated_at"
    }
    for card in guide["medications"]:
        assert len(card["cautions"]) <= cn.MAX_CAUTIONS
        assert "식약처 DUR에 등록돼 있어요" not in " ".join(card["cautions"])
        assert "조건이 있는 금기 조합이 식약처 DUR" not in (card["pharmacist_check"]["reason"] or "")
        assert "함께 쓰면 안 되는 조합이 식약처 DUR" not in (card["pharmacist_check"]["reason"] or "")


# ------------------------------------------------------------ 한 카드에 금기가 여럿
def test_multiple_taboos_on_one_card_keep_all_reasons_without_repeated_ask(use_table):
    dompe, clari, azithro = _med(1, "하미돈현탁액"), _med(2, "클래리시드건조시럽"), _med(3, "지스로맥스건조시럽")
    use_table(
        [
            _row((DOMPE, _edi(dompe)), (CLARI, _edi(clari)), "사유 하나: QTc 연장"),
            _row((DOMPE, _edi(dompe)), (AZITHRO, _edi(azithro)), "사유 둘: 심실성 부정맥"),
        ]
    )
    meds = [dompe, clari, azithro]
    guide = {"medications": [{"medication_id": m["medication_id"], "cautions": ["가", "나", "다", "라"]} for m in meds]}
    cn.apply_prescribed_combinations(guide, meds, set())
    card = guide["medications"][0]
    text = " ".join(card["cautions"])
    assert len(card["cautions"]) == cn.MAX_CAUTIONS
    assert "사유 하나: QTc 연장" in text and "사유 둘: 심실성 부정맥" in text  # 사유는 둘 다
    assert "클래리시드건조시럽" in text and "지스로맥스건조시럽" in text
    assert text.count("처방한 의사나 약사에게 꼭 확인해 주세요") == 1  # 같은 확인 권유는 한 번
    assert card["cautions"][0].endswith("꼭 확인해 주세요.")  # 병용 문장 끝에 한 번


def test_different_asks_on_one_card_are_both_kept(use_table):
    dompe, clari, azithro = _med(1, "하미돈현탁액"), _med(2, "클래리시드건조시럽"), _med(3, "지스로맥스건조시럽")
    use_table(
        [
            _row((DOMPE, _edi(dompe)), (CLARI, _edi(clari))),
            _row((DOMPE, _edi(dompe)), (AZITHRO, _edi(azithro)), note="48시간 이내 병용금기"),
        ]
    )
    said = cn.combinations([dompe, clari, azithro])[1][0]
    text = " ".join(said)
    assert "적힌 조건에 해당하는지" in text and "48시간 이내" in text  # 조건 확인 권유는 금기 권유와 달라 둘 다 남긴다


# ------------------------------------------------------------ PR #173 리뷰 (JR1121-oss)
ITRA, MIDAZ_INJ = "179101ATB", "190001BIJ"  # 미다졸람 주사 코드는 시험용 (실제 DUR 표에는 바스캄주가 없다)
ASK_WORDS = "처방한 의사나 약사에게 꼭 확인해 주세요"


def _itra_dompe_midazolam(use_table) -> list[dict[str, Any]]:
    """허가 원문 금기(이트라코나졸 원문에 돔페리돈) + 같은 조합의 DUR 금기 + DUR에만 있는 조합(미다졸람 주사)."""
    itra, dompe, midaz = _med(1, "이트라정"), _med(2, "하미돈현탁액"), _med(3, "바스캄주", "INJECTION")
    use_table(
        [
            _row((ITRA, _edi(itra)), (DOMPE, _edi(dompe)), "사유 하나: 심실성 부정맥"),
            _row((ITRA, _edi(itra)), (MIDAZ_INJ, _edi(midaz)), "사유 둘: 진정 작용 증강"),
        ]
    )
    return [itra, dompe, midaz]


def test_permit_and_dur_taboo_on_one_card_ask_once(use_table, permit_texts, monkeypatch: pytest.MonkeyPatch):
    meds = _itra_dompe_midazolam(use_table)
    assert "돔페리돈" in cn.tn.full_contraindication(meds[0])  # 허가 원문 금기가 실제로 있다

    def itra_card(on: bool) -> str:
        if not on:
            monkeypatch.setattr(dur, "default_table", lambda: None)
        guide = {
            "medications": [{"medication_id": m["medication_id"], "cautions": ["가", "나", "다", "라"]} for m in meds]
        }
        cn.apply_prescribed_combinations(guide, meds, set())
        return " ".join(guide["medications"][0]["cautions"])

    on = itra_card(True)
    first = on.split(" 가 나 다 라")[0]
    assert first.endswith("꼭 확인해 주세요.")  # 병용 문장 끝에 한 번
    assert on.count(ASK_WORDS) == 1, on  # 리뷰: 켜면 2번이었다
    assert "식약처 허가정보" in on and "돔페리돈" in on  # 허가 원문 인용
    assert "사유 하나: 심실성 부정맥" in on and "사유 둘: 진정 작용 증강" in on  # DUR 근거 둘 다
    assert on.index("식약처 DUR에도") < on.index(ASK_WORDS)  # DUR 근거는 확인 권유 앞
    off = itra_card(False)
    assert off.count(ASK_WORDS) == 1 and "DUR" not in off


def test_permit_and_dur_condition_keep_different_asks(use_table, permit_texts):
    itra, dompe, midaz = _med(1, "이트라정"), _med(2, "하미돈현탁액"), _med(3, "바스캄주", "INJECTION")
    use_table(
        [
            _row((ITRA, _edi(itra)), (DOMPE, _edi(dompe))),
            _row((ITRA, _edi(itra)), (MIDAZ_INJ, _edi(midaz)), note="48시간 이내 병용금기"),
        ]
    )
    text = " ".join(cn.combinations([itra, dompe, midaz])[1][0])
    assert "적힌 조건에 해당하는지" in text and "48시간 이내" in text  # 조건 확인 권유는 따로 남긴다
    assert text.count("해당하는지 먹이기 전에") == 1  # 조건 확인 권유 1번
    assert text.count(ASK_WORDS) == 2  # 금기 확인 권유 1번 + 조건 확인 권유 1번
    assert text.index("식약처 DUR에도") < text.index("먹이기 전에")  # 허가 원문 문장 안에서 DUR 근거가 권유 앞


def _ventolin_epinephrine(use_table) -> list[dict[str, Any]]:
    a, b = _med(1, "벤토린흡입액"), _med(2, "대한에피네프린주사액", "INJECTION")
    use_table(
        [
            _row(
                ("225532CSI", _edi(a)),
                ("152630BIJ", _edi(b)),
                "부정맥 또는 심정지",
                "(병용금기)소생 등의 위급상황 제외",
            )
        ]
    )
    return [a, b]


EMERGENCY_WORDS = ("위급", "병용금기", "함께 사용 금기", "응급 예외", "(DUR)")


def test_emergency_exception_is_not_shown_to_guardian(use_table):
    meds = _ventolin_epinephrine(use_table)
    assert dur.judge(*meds, dur.default_table()).verdict == dur.EMERGENCY
    view = to_view(service.generate_guide(_CHILD, _RX, [_full(m) for m in meds], None, _quiet_llm))
    for card in view["howTo"]:
        shown = " ".join([card.get("pharmacistCheck") or "", card.get("note") or ""])
        assert not any(w in shown for w in EMERGENCY_WORDS), shown  # 리뷰: 약사 확인 칸에 '병용금기'가 나왔다
    epi = next(c for c in view["howTo"] if "에피네프린" in c["name"])
    assert "공식 정보" in (epi["pharmacistCheck"] or "")  # 다른 약사 확인 이유(공식 정보 없음)는 그대로


def test_emergency_off_and_on_show_the_same_guardian_view(use_table, monkeypatch: pytest.MonkeyPatch):
    meds = _ventolin_epinephrine(use_table)
    on = to_view(service.generate_guide(_CHILD, _RX, [_full(m) for m in meds], None, _quiet_llm))["howTo"]
    monkeypatch.setattr(dur, "default_table", lambda: None)
    off = to_view(service.generate_guide(_CHILD, _RX, [_full(m) for m in meds], None, _quiet_llm))["howTo"]
    assert on == off  # 허가 원문 문장이 없는 응급 예외 조합은 DUR을 켜도 보호자 화면이 같다
