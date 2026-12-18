from app.services.guide import generator
from app.services.guide.merge import allergy_ingredients, ingredient_of

BRUFEN = {"medication_id": 1, "name": "부루펜시럽", "ingredient": "ibuprofen"}
CHAMP = {"medication_id": 2, "name": "챔프시럽", "ingredient": "acetaminophen"}
AUGMENTIN = {"medication_id": 3, "name": "아모크라듀오시럽", "ingredient": "amoxicillin/clavulanate"}
AMOX = {"medication_id": 4, "name": "아목시실린캡슐", "ingredient": "amoxicillin"}
NO_INGREDIENT = {"medication_id": 5, "name": "모르는시럽", "ingredient": None}
MAXIBUFEN = {"medication_id": 6, "name": "맥시부펜시럽", "ingredient": "dexibuprofen"}


def test_tylenol_is_acetaminophen():
    assert ingredient_of("타이레놀") == "acetaminophen"


def test_same_ingredient_turns_on_check_and_caution():
    assert generator.allergy_flags(["이부프로펜"], [BRUFEN, CHAMP]) == {
        1: "이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요"
    }
    assert generator.allergy_flags(["부루펜"], [BRUFEN]) == {1: "부루펜 알레르기: 같은 성분이 들어 있는 약이에요"}
    assert set(generator.allergy_flags(["타이레놀"], [BRUFEN, CHAMP])) == {2}
    caution = generator.allergy_cautions(["이부프로펜"], [BRUFEN])[1]
    assert caution == (
        "이부프로펜 알레르기가 있다고 입력한 성분이 들어 있는 약이에요. "
        "먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
    )


def test_allergy_text_with_extra_words_still_matches():
    assert set(generator.allergy_flags(["이부프로펜 알러지"], [BRUFEN])) == {1}
    assert set(generator.allergy_flags(["부루펜(시럽)"], [BRUFEN])) == {1}


def test_only_matching_allergy_is_named():
    assert generator.allergy_hit_words(["부루펜", "우유"], [BRUFEN, CHAMP]) == ["부루펜"]


def test_component_of_combination_matches():
    assert set(generator.allergy_flags(["아목시실린"], [AUGMENTIN])) == {3}
    assert generator.allergy_flags(["클라불란산"], [AMOX]) == {}


def test_single_component_allergy_hits_combination_without_explicit_rule(monkeypatch):
    # 페니실린 규칙이 가리지 않게 비우고, 같은 성분 판정만으로 양방향을 확인한다
    monkeypatch.setattr(generator, "ALLERGY_RULES", [])
    assert generator.allergy_flags(["아목시실린"], [AUGMENTIN]) == {
        3: "아목시실린 알레르기: 같은 성분이 들어 있는 약이에요"
    }  # 단일 성분 알레르기 → 그 성분이 든 복합제: 걸려야 함
    assert generator.allergy_flags(["클라불란산"], [AMOX]) == {}  # 복합제 key 알레르기 → 단일 성분 약: 걸지 않음
    assert set(generator.allergy_flags(["클라불란산"], [AUGMENTIN])) == {3}  # 같은 복합제끼리는 걸림


def test_explicit_rule_wins_over_same_ingredient():
    # 페니실린 규칙이 먼저: 이유 문장은 기존 페니실린 문장 그대로
    assert generator.allergy_flags(["아목시실린"], [AMOX]) == {4: "아목시실린 알레르기: 페니실린 계열 항생제예요"}


def test_no_guess_without_ingredient_or_known_allergy():
    assert generator.allergy_flags(["이부프로펜"], [NO_INGREDIENT]) == {}
    assert generator.allergy_flags(["우유", "집먼지진드기"], [BRUFEN, CHAMP]) == {}


def test_same_ingredient_is_whole_component_not_substring():
    """성분 key 글자 포함이 아니라 성분 단위로 비교한다. 'ibuprofen'은 'dexibuprofen' 안에 글자로 있지만 다른 성분이다.

    이부프로펜↔덱시부프로펜은 같은 성분이 아니다. 대신 2026-12-17부터 '이부프로펜'을 식약처 허가 데이터 ATC(M01A)로
    소염진통제 계열로 읽고, 맥시부펜시럽 문서의 '아스피린 등 소염진통제로 … 알레르기가 생긴 적이 있으면 먹이지 않아요'
    문장으로 금기를 건다 (같은 성분 규칙이 아니라 그 약 문장 근거).
    """
    assert generator.has_allergy_ingredient("ibuprofen", "ibuprofen")
    assert generator.has_allergy_ingredient("amoxicillin/clavulanate", "amoxicillin")
    assert generator.has_allergy_ingredient("amoxicillin/clavulanate", "amoxicillin/clavulanate")
    assert not generator.has_allergy_ingredient("amoxicillin", "amoxicillin/clavulanate")
    assert not generator.has_allergy_ingredient("dexibuprofen", "ibuprofen")
    assert not generator.has_allergy_ingredient("hydrocortisone butyrate", "hydrocortisone")
    assert not generator.has_allergy_ingredient(None, "ibuprofen")
    assert not generator.has_allergy_ingredient("ibuprofen", None)
    flags = generator.allergy_flags(["이부프로펜"], [MAXIBUFEN])
    assert flags == {6: "이부프로펜 알레르기: 성분 정보에 금기로 적혀 있어요"}  # 같은 성분 문구가 아님


BIOFLOR = {"medication_id": 7, "name": "비오플250산", "ingredient": "saccharomyces boulardii"}


def test_allergy_entry_can_name_several_ingredients():
    """칩 하나에 '타이레놀 부루펜'처럼 쉼표 없이 적어도 성분을 모두 본다 (리뷰 2026-12-03)."""
    assert allergy_ingredients("타이레놀 부루펜") == {"acetaminophen", "ibuprofen"}
    assert allergy_ingredients("이부프로펜 및 아세트아미노펜") == {"ibuprofen", "acetaminophen"}
    assert allergy_ingredients("이부프로펜 알러지") == {"ibuprofen"}
    assert set(generator.allergy_flags(["타이레놀 부루펜"], [BRUFEN, CHAMP])) == {1, 2}


def test_allergy_entry_keeps_name_order_rules():
    # 조각 하나에서는 ingredient_of처럼 먼저 맞는 성분 하나만: 챔프이부펜은 이부프로펜, 레보세티리진은 세티리진이 아님
    assert allergy_ingredients("챔프이부펜") == {"ibuprofen"}
    assert allergy_ingredients("레보세티리진") == {"levocetirizine"}
    assert allergy_ingredients("우유") == set()
    assert allergy_ingredients(None) == set()


def test_drug_name_prefix_word_is_not_used_for_allergy_text():
    """'사카로'는 약 이름 앞부분(사카로마이세스)용이라, '사카로스'(설탕) 알레르기를 정장제 성분으로 보지 않는다."""
    assert allergy_ingredients("사카로스") == set()
    assert generator.allergy_flags(["사카로스"], [BIOFLOR]) == {}
    assert ingredient_of("사카로마이세스보울라디") == "saccharomyces boulardii"  # 약 이름 쪽은 그대로


def test_ingredient_allergy_is_read_as_atc_class_only_from_permit_data():
    """성분·상품 이름 입력의 계열은 식약처 허가 데이터 ATC로만 읽는다. 짐작하지 않는다."""
    from app.services.guide import allergy_class_label as acl

    assert acl.atc_classes("이부프로펜") == ("소염진통제",)
    assert acl.atc_classes("부루펜") == ("소염진통제",)  # 상품 이름 → 허가 품목 성분
    assert acl.atc_classes("아목시실린") == ("페니실린",)
    assert acl.atc_classes("세프디니르") == ("세팔로스포린",)
    assert acl.atc_classes("타이레놀") == ()  # 아세트아미노펜(N02BE)은 소염진통제가 아님
    assert acl.atc_classes("우유") == ()
    assert acl.class_words("이부프로펜") == ()  # '확인 못 함' 안내는 계열 이름 입력에만 붙는다


def test_ingredient_class_needs_the_drug_sentence():
    """계열이 같아도 그 약 문장에 계열 낱말이 없으면 걸지 않는다 (이부프로펜 → 아세트아미노펜 약은 무관)."""
    assert generator.allergy_flags(["이부프로펜"], [CHAMP]) == {}


def test_non_nsaid_m01ax_is_not_read_as_nsaid_class():
    """#202 리뷰: ATC M01AX(기타)에 든 글루코사민·콘드로이틴·디아세레인은 소염진통제가 아니다.
    전에는 글루코사민 알레르기에 맥시부펜시럽 '소염진통제 … 알레르기' 금기가 걸렸다. 같은 M01AX라도 니메술리드는 소염진통제."""
    from app.services.guide import allergy_class_label as acl

    for name in ("글루코사민", "콘드로이친", "디아세레인"):
        assert acl.atc_classes(name) == ()
        assert generator.allergy_flags([name], [MAXIBUFEN]) == {}
    assert acl.atc_classes("니메술리드") == ("소염진통제",)
    assert acl.atc_classes("트리메토프림") == ()  # 단일 성분 품목에 J01E가 없어 설파로 읽지 않는다


def test_longer_non_class_ingredient_is_not_read_as_inner_name():
    """#202 리뷰: 계열이 없는 긴 성분 이름('이부프로펜피코놀', 외용 크림)은 안에 든 '이부프로펜'으로 읽지 않는다.
    전에는 긴 이름 목록을 계열 있는 성분으로만 만들어 이부프로펜피코놀이 빠졌고, 소염진통제로 읽혔다."""
    from app.services.guide import allergy_class_label as acl

    for entry in ("이부프로펜피코놀", "이부프로펜피코놀 연고", "이부톡톡크림(이부프로펜피코놀)"):
        assert acl.atc_classes(entry) == ()
        assert generator.allergy_flags([entry], [MAXIBUFEN]) == {}
    assert acl.atc_classes("이부프로펜") == ("소염진통제",)
    assert acl.atc_classes("덱시부프로펜") == ("소염진통제",)
