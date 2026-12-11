"""성분 → 약효 배지 낱말 표는 DATA-REF-007_med_tips.json 한 곳에만 둔다.

서버(drug_efficacy.py)와 화면(frontend/src/data/efficacy.js)이 같은 파일을 읽으므로
같은 약이 가이드·서버 배지·화면 배지에서 다른 낱말로 나오지 않는다.
"""

import json
import re
from pathlib import Path

from app.services import drug_efficacy as de

ROOT = Path(__file__).resolve().parents[3]
MED_TIPS = ROOT / "app" / "resources" / "guide" / "templates" / "DATA-REF-007_med_tips.json"
EFFICACY_JS = ROOT / "frontend" / "src" / "data" / "efficacy.js"


def test_server_reads_the_007_table() -> None:
    table = json.loads(MED_TIPS.read_text(encoding="utf-8"))["ingredient_labels"]
    assert de.INGREDIENT_LABELS == table


def test_labels_use_the_same_words_as_atc_labels() -> None:
    # ATC 코드로 찾든 성분으로 찾든 같은 약이면 같은 낱말이 나와야 한다
    assert set(de.INGREDIENT_LABELS.values()) <= set(de.ATC_LABELS.values())


def test_tip_ingredients_are_lowercase_keys() -> None:
    # 성분 이름은 소문자로 비교한다 (label_from_ingredient·efficacy.js 모두 lower()로 찾는다)
    assert all(k == k.lower().strip() for k in de.INGREDIENT_LABELS)


def test_frontend_imports_the_007_table_and_keeps_no_label_copy() -> None:
    js = EFFICACY_JS.read_text(encoding="utf-8")
    assert "DATA-REF-007_med_tips.json" in js and "ingredient_labels" in js
    # 화면 파일에 label: '…' 같은 성분별 낱말 복사본이 다시 생기지 않게
    assert not re.search(r"label:\s*'", js)


def test_dexibuprofen_found_by_ingredient_without_atc() -> None:
    result = de.efficacy_of_item({"ATC_CODE": "", "MAIN_INGR_ENG": "[M000000]Dexibuprofen"})
    assert result is not None and result.label == "해열진통소염제" and result.source == "mfds_ingredient"
