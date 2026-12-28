"""파서 결과(한글 키)를 API 명세 7절 run_ocr() 반환 형식(snake_case)으로 바꾼다.

반환 형식:
{
  "prescription_date", "hospital_name", "diagnosis_extracted",
  "medications": [{ "name", "name_before_correction", "insurance_code", "dose_per_time", "unit", "daily_count",
                    "total_days", "max_daily_count", "as_needed", "usage", "route", "dosage_form", "confidence",
                    "confidence_before_correction", "unit_source", "name_correction", "field_confidence",
                    "as_needed_check", "as_needed_low_fields", "number_mismatch_fields" }]
}
약 이름은 허가정보 사전으로 OCR 오타를 고친다(drug_name_spelling_correction). 고쳤으면 원래 읽은 이름을
name_before_correction에 남기고 신뢰도를 CORRECTED_NAME_CONFIDENCE 이하로 낮춘다. 고치지 않았으면 None.
확인 화면 근거 칸 (2026-12-03, docs/discussions/OCR_항목별_신뢰도_연동_협의안_2026-12-02.md 1절·3절):
- confidence_before_correction: 이름 보정으로 낮추기 전 신뢰도. 보정하지 않았으면 confidence와 같다.
  영수증 표 상한(RECEIPT_TABLE_CONFIDENCE)은 이름 보정이 아니라서 건 뒤의 값이다.
- unit_source: "read"(처방전 1회량 칸이나 약봉투 단위 칸에서 읽음) · "inferred"(약 이름·제형으로 짐작) · None(단위 없음).
  처방전은 1회량과 같은 상자에 적힌 단위만 직접 읽는다.
- name_correction: 이름을 고쳤을 때만 {"rules", "code_checked", "code_confirmed", "matched_items"}. 안 고쳤으면 None.
  matched_items는 고친 이름에 맞은 OCR 사전 품목 [{"name", "edi_codes", "strength"}]이다.
- as_needed_check: 필요할 때만 쓰는 약인지 확인할지(bool). 처방전은 하루 최대 횟수나 증상 조건이 모호할 때,
  약봉투는 복용법에 그런 표현이 있거나 카드 안내줄에 '발열시' 같은 조건이 있을 때 켠다.
  이미 필요시이거나 복용법에 '추가'가 있거나 영수증만 읽었으면 False.
- as_needed_low_fields: 필요시 여부를 묻기 위해서만 신뢰도를 낮춘 처방전 칸 이름을 정렬한 목록.
  원래 신뢰도가 낮거나 없던 칸과 총량이 맞지 않는 칸은 뺀다. 약봉투와 영수증은 [].
- number_mismatch_fields: 총량 검산이나 약봉투 두 표의 숫자 대조에서 맞지 않은 칸 이름을 정렬한 목록. 없으면 [].
  처방전 총량이 다르면 1회량, 횟수, 일수를 넣고 횟수를 하루 최대로 옮겼으면 max_daily_count도 넣는다.
  용법에서 따로 읽은 하루 최대 횟수와 단위나 1회 양이 불확실해 낮춘 칸은 넣지 않는다.
- field_confidence: 칸별 신뢰도 {name, insurance_code, dose_per_time, unit, daily_count, max_daily_count,
  total_days, usage} → 0~1 또는 None. 8개 키가 항상 있다. 그 칸을 만든 CLOVA 상자들의 최솟값이고(반올림 안 함),
  이름은 화면 이름(괄호·'/' 앞) 상자만, 용법은 기호만 있는 상자를 빼고 본다. 값이 없는 칸과 짐작한 단위는 None.
  약 한 줄 confidence(평균)와 판정은 그대로다.
  처방전 용법에 '1일 최대 N회'나 증상 표현('가려울 때'·'복통시')이 있는데 필요시인지 모르는 약(needs_as_needed_check)은
  daily_count·usage를 UNSURE_AS_NEEDED_CONFIDENCE(0.79) 이하로 낮춰 S-04가 묻게 한다. 값(as_needed·daily_count)은 바꾸지 않는다.
  처방전 필요시 약에 '1일 최대 N회'가 없으면 1일 투여횟수를 max_daily_count로 옮기고 그 칸을 같은 상한으로 낮춘다
  (docs/discussions/OCR_6차_정답규칙과_OCR규칙_차이_2026-12-16.md 1번·5번).
  처방전 총량이 1회량×횟수×일수와 다르면 세 칸의 신뢰도를 TOTAL_AMOUNT_MISMATCH_CONFIDENCE(0.79) 이하로 낮춘다.
  약봉투는 같은 약의 영수증 숫자와 다르면 dose_per_time·daily_count·total_days를 RECEIPT_MISMATCH_CONFIDENCE(0.79)
  이하로 낮춘다. 글자가 흐린 것이 아니라 두 표가 다르다는 뜻이고, 값은 바꾸지 않는다 (bag_guide_receipt_comparison).
  약봉투 1회 양을 일부만 읽었거나 번호와 구분하기 어려우면 값은 그대로 두고 dose_per_time만 UNSURE_DOSE_CONFIDENCE(0.79) 이하로 낮춘다.
제형·경로와 직접 읽지 못한 단위는 고친 이름으로 짐작한다 ('토브렉스0.3%점인액' → '점안액'으로 고친 뒤 EYE_DROP).
약봉투 약에는 "pharmacy_info"가 더 붙는다: 약국이 인쇄한 {category, efficacy, looks, caution, storage}
(분류·효능·성상·주의 아이콘 글자·보관). 처방 등록 때 ocr_value_snapshot에 그대로 남고, 가이드가 약국 안내로 쓴다.
처방전 약에는 "name_on_prescription"이 더 붙는다: 괄호 속 성분까지 든 처방전 원래 이름.
name은 화면용으로 성분을 떼므로, 가이드가 성분 찾기·알레르기 확인에 이 이름을 쓴다 (ocr_value_snapshot에 남는다).
모르는 값은 None이다. 환자 성명·주민등록번호 같은 식별정보는 이 형식에 들어가지 않는다.
OCR 원문(마스킹본 포함)도 돌려주지 않는다 (11/24 멘토링 4절: 필요한 데이터만 구조화해 저장).

값 규칙은 API 명세 11절 결정 사항을 따른다.
- unit: mL · 포 · 정 · 캡슐 · g · 방울 · 개 (그 밖의 단위는 None)
- route: ORAL · EXTERNAL
- dosage_form: SYRUP · DRY_SYRUP · POWDER · TABLET · CAPSULE · OINTMENT · CREAM · EYE_DROP · SUPPOSITORY · ETC
- as_needed가 True이면 daily_count는 None (복용 횟수 대신 max_daily_count로 안내)
"""

import math
import re

from ocr.bag_category_spelling_correction import correct_bag_category
from ocr.bag_guide_receipt_comparison import receipt_mismatched_fields
from ocr.bag_missing_drug_check import missing_drug_names
from ocr.drug_name_spelling_correction import correct_drug_name, format_strength, official_forms_of
from ocr.medicine_bag_parser import needs_dose_check
from ocr.ocr_confidence_policy import (
    CORRECTED_NAME_CONFIDENCE,
    MISSING_DRUG_CONFIDENCE,
    RECEIPT_MISMATCH_CONFIDENCE,
    RECEIPT_TABLE_CONFIDENCE,
    TOTAL_AMOUNT_MISMATCH_CONFIDENCE,
    TRUNCATED_NAME_CONFIDENCE,
    UNSURE_AS_NEEDED_CONFIDENCE,
    UNSURE_DOSE_CONFIDENCE,
    is_low_confidence,
)
from ocr.text_layout_utils import min_confidence, span_confidence, text_confidence
from ocr.truncated_drug_name import guide_name_correction, receipt_hints
from ocr.vaginal_medicine_names import form_and_route

ALLOWED_UNITS = ("mL", "포", "정", "캡슐", "g", "방울", "개")
UNIT_ALIASES = {
    "ml": "mL",
    "mℓ": "mL",
    "cc": "mL",
    "g": "g",
    "t": "정",
    "tab": "정",
    "c": "캡슐",
    "cap": "캡슐",
    "캅셀": "캡슐",
}

ORAL = "ORAL"
EXTERNAL = "EXTERNAL"
ORAL_FORMS = ("SYRUP", "DRY_SYRUP", "POWDER", "TABLET", "CAPSULE")
EXTERNAL_FORMS = ("OINTMENT", "CREAM", "EYE_DROP", "SUPPOSITORY")

# 위에서부터 먼저 맞는 제형을 고른다. '건조시럽'이 '시럽'보다, '점안액'이 '액'보다 먼저 와야 한다.
# '시럼'은 OCR이 '시럽'을 자주 잘못 읽는 글자다.
DOSAGE_FORM_PATTERNS = (
    ("EYE_DROP", re.compile(r"점안")),
    ("SUPPOSITORY", re.compile(r"좌약|좌제")),
    ("OINTMENT", re.compile(r"연고")),
    ("CREAM", re.compile(r"크림")),
    # '건조사립'은 OCR이 '건조시럽'을 잘못 읽은 글자다.
    ("DRY_SYRUP", re.compile(r"건조\s*[시사][럽럼립]|드라이\s*시[럽럼]")),
    ("CAPSULE", re.compile(r"캡슐")),
    # '내복액'은 먹는 물약. '~액'으로만 끝나는 이름(세노바액·씨잘액)은 짐작하지 않고 None으로 둔다
    # (심평원 공식 제형이 내복 액제인 품목만 official_dosage_form이 SYRUP으로 정한다).
    ("SYRUP", re.compile(r"시[럽럼]|현탁|내용액|내복액")),
    # 약봉투 분류 '제산제'는 제형이 아니라 위산을 줄이는 약이라는 뜻이다
    ("POWDER", re.compile(r"\d산$|산$|세립|과립|가루|(?<!제)산제")),
    ("TABLET", re.compile(r"정(?:제|\d|$)")),
)
# 위 제형에 없지만 몸에 바르거나 뿌리거나 들이마시는 약 → dosage_form ETC, route EXTERNAL.
# '레스퓰'이 맞는 이름(풀미코트레스퓰)이고 '레스풀'·'레스플'은 OCR이 자주 잘못 읽는 글자다.
EXTERNAL_ETC_PATTERN = re.compile(
    r"스프레이|분무|흡입|흠입|네뷸|할러|헬러|레스[퓰풀플]|점비|점이|이용액|귀약|외용|패[치취]|로션|겔|가글"
)
# 먹는 겔 상표. '포타겔'·'알마겔'처럼 '현탁액'·'정' 없이 짧게 적혀도 바르는 약이 아니다.
# 식약처 허가정보에서 이름에 '겔'이 들고 현탁액·정·액·캡슐로 허가된 먹는 약이다. 바르는 '유트리겔'(티로트리신)은 뺀다.
# 화면(frontend/src/api/prescriptionConfirm.js ORAL_GEL_NAME)과 같은 목록이라 한쪽을 고치면 다른 쪽도 고친다.
ORAL_GEL_NAME = re.compile(
    r"갈마겔|겔포스|더브루겔|마로겔|사포겔|신일겔|알리겔|알마겔|알미탄겔|윌로겔|노이겔|크로피겔|(?<!유)트리겔"
    r"|파티겔|포리겔|포타겔|프리겔|피도겔|헤파겔"
)
# 짧게 적힌 먹는 겔은 이름으로 현탁액인지 정제인지 몰라 단위로 정한다. '포'는 현탁액 1포(포타겔)일 수 있어 정하지 않는다.
ORAL_GEL_FORM_BY_UNIT = {"mL": "SYRUP", "정": "TABLET", "캡슐": "CAPSULE"}
# '패취'는 오타가 아니라 허가 제품명 표기다 (호쿠테롤패취·레스날린패취 등 툴로부테롤 패치 47품목이 모두 '패취').

# 흡입·분무 약. 약 이름에 이 낱말이 있으면 '현탁'·'캡슐' 같은 제형 낱말보다 먼저 ETC로 본다.
# '풀미코트레스퓰분무용현탁액'은 먹는 시럽이 아니고, '스피리바흡입용캡슐'은 삼키는 캡슐이 아니다.
# EXTERNAL_ETC_PATTERN 전체를 먼저 보지 않는 까닭: '알마겔현탁액'·'겔포스현탁액'처럼 '겔'이 든 먹는 약이 있다.
INHALED_OR_SPRAYED_PATTERN = re.compile(r"분무|흡입|흠입|네뷸|할러|헬러|레스[퓰풀플]|스프레이")

# '발열시'·'발열·통증시'·'열날시'·'통증시'는 열·통증이 있을 때만 먹는다는 뜻이라 그것만으로 필요시다.
# '~시'를 넓게 잡지 않는다: '취침 시'는 정해진 때에 먹는 약이다.
AS_NEEDED_PATTERN = re.compile(
    r"필요\s*시|열\s*이?\s*날\s*(?:때|시)|아플\s*때|prn|발열\s*시|발열\s*·\s*통증\s*시|통증\s*시", re.IGNORECASE
)
# '숨찰 때'·'숨이 찰 때'는 같은 용법에 '1일 최대 N회'가 있을 때만 필요시다.
# '흡입, 숨찰 때 추가 가능'(기존 rx_10)은 하루 정해 쓰고 숨찰 때 더 쓰는 약이라 필요시가 아니다.
SHORT_OF_BREATH_PATTERN = re.compile(r"숨\s*(?:이\s*)?찰\s*때")
# 필요시일 수 있는 증상 표현 (값은 바꾸지 않고 S-04에서 묻는다, needs_as_needed_check).
# 낱말 목록 대신 꼴로 본다: '가려울 때'·'속쓰릴 때'처럼 받침 ㄹ로 끝나는 말 + '때', '복통시'처럼 낱말 + '시'.
# '즉시'(식후 즉시)·'취침 시'처럼 먹는 때를 뜻하는 '~시'는 뺀다. '잘 때'는 자기 전이라 뺀다.
WHEN_PATTERN = re.compile(r"([가-힣])\s*때")
CONDITION_SI_PATTERN = re.compile(r"([가-힣]+)\s*시(?:에만|에|만)?(?![가-힣])")
# 한 글자인 열, 토, 숨은 낱말 앞에서 증상을 나타내는 서술어와 함께 찾는다.
# 증상과 조건 사이에 아무 말이나 허용하면 '기침약을 먹고 졸리면'까지 잡힌다.
SYMPTOM_CONDITION = re.compile(
    r"(?:"
    r"(?<!\w)열이?\s*(?:나는|나|날|있으|있는|있을|오르는|오를|오르)"
    r"|(?<!\w)토\s*(?:하|한|할)"
    r"|(?<!\w)숨이?\s*(?:차는|차|찬|찰|가쁘|가쁜|가쁠)"
    r"|아프|아플|아픈|가려우|가려운|가려울|코가?\s*막(?:히는|히|힌|힐)|쌕쌕거리는|쌕쌕거리|쌕쌕거릴"
    r"|(?:발열|기침|통증|설사|구토|콧물|코막힘|복통|두통|발작|쌕쌕|가려움|℃)"
    r"[이가을를]?\s*(?:(?:매우|더|많이)\s*)?"
    r"(?:심해지는|심해지|심해진|심해질|심하|심한|심할|나는|나|날|있으|있는|있을|생기|생긴|생길|하는|하|한|할|발생하|발생한|발생할|나오는|나오|나올|이상(?:이|인|일)?)?"
    r")\s*(?:면|경우(?:에는|에도|에만|에|엔|는)?|때(?:에는|에도|에만|에|엔|만|는|마다)?|시(?:에는|에도|에만|에|엔|만)?)"
    r"(?![가-힣])"
)
CLAUSE_BREAK = re.compile(r"[,，.。!?;\n]|(?<=[고면])\s+|(?:지만|는데)\s+")
EXCLUDED_CONDITION = re.compile(r"계속|지속|없어지|경우에도")
USAGE_ACTION_WORDS = r"복용|사용|투여|투약|흡입|분사|점안|도포|보관|개봉"
TIMING_BEFORE_SI = re.compile(
    rf"(?:^(?:지|동|잠|일|표)$|(?:즉|취침|수면|공복|식사|기상|아침|점심|저녁|등원|등교|하원|하교|외출|수유|필요|{USAGE_ACTION_WORDS})$)"
)
TIMING_BEFORE_TTAE = re.compile(rf"(?:잘|먹을|(?:외출|식사|수유|{USAGE_ACTION_WORDS})(?:할|하실))$")
MAX_DAILY_COUNT_PATTERN = re.compile(r"(?:1\s*일|하루)\s*최대\s*\(?\s*(\d+)\s*\)?\s*(?:회|번)")
# 필요시 약의 복용 간격: '간격 4시간' / '4시간 간격' / '4~6시간 간격' / '6시간 이상 간격' → 적힌 가장 짧은 간격.
# 필요시 약의 복용 간격 문구: '간격 4시간' / '4시간 간격' / '4~6시간 간격' / '6시간 이상 간격'.
# 숫자만 뽑아 다시 쓰지 않고 인쇄된 글자를 그대로 쓴다 ('4~6시간'을 '4시간'으로 줄이면 더 자주 먹어도 되는 것처럼 읽힌다).
# 가이드는 이 글자를 app/services/guide/merge.py의 interval_hours()로 읽는다 (ocr 모듈은 app을 불러오지 않아서 따로 둔다).
INTERVAL_PATTERN = re.compile(r"간격\s*\d+\s*시간|\d+\s*(?:~\s*\d+\s*)?시간\s*(?:이상\s*)?간격")
# 같은 문장에서 간격 문구 앞에 이런 말이 있으면 다른 약과 사이의 간격이다
# ('철분제와는 2시간 간격', '다른 약과 2시간 간격', '다른 해열제는 2시간 간격').
OTHER_DRUG_BEFORE_INTERVAL = re.compile(r"다른\s*\S*(?:약|제)|(?:와|과)는?(?:\s|$)")
# 이 말이 있는 문장의 간격은 앞뒤 어디에 있든 다른 약과 번갈아 먹는 간격이다
# ('해열제 교차 복용 시 2시간 간격', '2시간 간격으로 교차 복용'). 그 문장은 통째로 보지 않는다.
# 이 약의 간격이 같은 문장에 함께 있으면 그것도 빠진다 — 간격을 비우는 쪽이 2시간을 이 약 간격으로 쓰는 것보다 안전하다.
ALTERNATING_DRUG_WORDS = re.compile(r"번갈아|교차|교대")
SENTENCE_END = re.compile(r"[.。!?\n]")

GUIDE_SYMPTOM = re.compile(
    r"발열|고열|(?<![가-힣])열(?:시|(?:\s*이)?\s*(?:나|날|있|오르|오를|떨어지지))"
    r"|기침|통증|아프|아플|아파|복통|두통|치통|생리통|인후통|설사|구토|(?<![가-힣])토\s*(?:하|할)"
    r"|콧물|코막힘|코가\s*막|가려|가렵|발작|쌕쌕|숨\s*이?\s*(?:차|찰|찬|가쁘|가쁠)"
    r"|변비|속\s*이?\s*(?:쓰리|쓰릴)|증상|℃|\d+(?:\.\d+)?\s*도\s*이상"
)
GUIDE_ADVICE = re.compile(
    r"중단|상담|의사|약사|병원|내원|진료|문의|연락|금지|주의|마세요|마시|마십|부작용|이상\s*반응"
    r"|약\s*(?:입니다|이에요)|치료|효과|완화|좋아지|나아지|호전|추가|나타나|나타날|발생"
)
# 먹는 때를 정하는 말('취침 시', '식사할 때', '수면 전')은 조건이 아니다. 조건을 찾기 전에 뺀다.
GUIDE_TIMING = re.compile(
    r"(?:잘|먹을|식사할|복용할|사용할)\s*때(?:에는|에만|에)?"
    r"|(?:취침|수면|공복|식사|기상|아침|점심|저녁|식전|식후|잠)(?:\s*[전후])?(?:\s*시(?:에는|에만|에)?)?|표면"
)
# 조건 줄 다음 줄이 이 말이면 두 줄로 접힌 주의 문장이다 ('설사가 심하면 / 복용을 중단하고 병원에').
GUIDE_WARNING = re.compile(r"중단|상담|의사|약사|병원|내원|진료|문의|연락")
GUIDE_OPEN_END = re.compile(r"(?:면|경우|때)(?:에는|에만|에|엔|는)?[\s,]*$")
# '즉시', '다시', '시럽'은 조건이 아니다.
GUIDE_CONDITION = re.compile(r"(?:(?<![즉다])시|때|면|경우)(?:에는|에만|에|엔|만|는|마다)?(?![가-힣])")
# 괄호 안에 조건이 있을 수 있어 줄 끝에 붙은 부분만 건너뛴다.
GUIDE_SUFFIX = (
    r"(?:[\s.,!?;:。！？…)\]）】]|\([^()]*\)|（[^（）]*）"
    rf"|\d+(?:[./]\d+)?\s*(?:포|정|캡슐|방울|개|mL|mg|g)씩?|(?:1\s*일\s*)?(?:최대\s*)?\d+\s*회|{INTERVAL_PATTERN.pattern})*$"
)
GUIDE_CONDITION_END = re.compile(GUIDE_CONDITION.pattern + GUIDE_SUFFIX, re.IGNORECASE)
GUIDE_ACTION_END = re.compile(
    r"(?:(?:복용|투여|투약|사용|흡입|분사|점안|도포)(?:\s*(?:하세요|해\s*주세요|합니다|가능))?"
    r"|먹이세요|먹여\s*주세요|먹어요|드세요|바르세요|바릅니다|붙이세요)" + GUIDE_SUFFIX,
    re.IGNORECASE,
)

# 처방전 약 이름의 포장 단위 표기: '/1포', '/1정', '/100(1)mL/병', '0.5mg/2mL(…)/1관'.
# 마지막 표기가 1회 투약량의 단위다. 관·회·병처럼 허용 목록에 없는 단위가 마지막이면 None이 된다.
# '/1앰플'도 포장 단위다(앞의 '/2ml'를 1회 단위로 쓰지 않게). 숫자 없는 '/g'·'/mL'도 읽는다('씨투스건조시럽/g').
# 숫자 없는 '/병'·'/개'는 용기 표기('/100(1)mL/병', '/20g/개')라 읽지 않는다.
PACKAGE_UNIT_PATTERN = re.compile(
    r"/\s*(?:\d+(?:\.\d+)?\s*(?:\(\s*\d+\s*\))?\s*(mL|ml|포|정|캡슐|g|개|관|회|병|방울|앰플)"
    r"|(g|mL|ml)(?![가-힣A-Za-z]))"
)
# 크림·연고·뿌리는 약(ETC)의 '/1개'는 포장 수(1통·1병)라 1회 단위가 아니다. 좌약의 '/1개'는 1회 1개라 그대로 쓴다.
PACKAGE_COUNT_IS_NOT_DOSE_FORMS = ("ETC", "CREAM", "OINTMENT")
EAR_DROP_PATTERN = re.compile(r"점이|이용액|귀약")
# 가루약은 한 번 먹을 양을 1포씩 나눠 싸 주고, 좌약은 한 번에 1개를 넣는다.
DEFAULT_UNIT_BY_FORM = {
    "SYRUP": "mL",
    "DRY_SYRUP": "mL",
    "POWDER": "포",
    "TABLET": "정",
    "CAPSULE": "캡슐",
    "EYE_DROP": "방울",
    "SUPPOSITORY": "개",
}


def main_drug_name(name):
    """'세파클러건조시럽(내복)/60(1)mL/병' → '세파클러건조시럽'. 괄호나 '/'가 처음 나오기 전까지만 남긴다.

    대괄호도 자른다: 허가 품목명 '듀오넥스건조시럽[(아목시실린.클라불란산칼륨(7:1)]'처럼 성분을 대괄호에 넣은 품목이 있고,
    허가 품목명의 '['는 모두 이름 뒤 꼬리표(성분·[수출명: …])에만 나온다.
    """
    return re.split(r"[(\[/（［／]", name or "", maxsplit=1)[0].strip()


def display_drug_name(name):
    """보호자에게 보여 줄 약 이름. '맥시부펜시럽(덱시부프로펜)/100(1)mL/병' → '맥시부펜시럽'.

    성분·포장 표기는 단위·제형을 짐작하는 데만 쓰고(그래서 원래 이름으로 먼저 판단한다) 출력에서는 뗀다.
    '(급여)타이레놀'처럼 괄호로 시작해 남는 글자가 없으면 원래 이름을 그대로 둔다.
    """
    return main_drug_name(name) or name


def name_with_corrected_spelling(name, insurance_code=None, *, correction=None):
    """제형·단위·경로를 짐작할 이름. 화면 이름(괄호·'/' 앞)의 OCR 오타만 고치고 뒤의 성분·포장 표기는 그대로 둔다.

    '토브렉스0.3%점인액/5mL' → '토브렉스0.3%점안액/5mL'. 고칠 것이 없으면 원래 이름.
    """
    shown = display_drug_name(name)
    correction = correction or correct_drug_name(shown, insurance_code)
    if not correction.corrected:
        return name
    position = name.find(shown)
    return correction.name + (name[position + len(shown) :] if position >= 0 else "")


def match_dosage_form(text):
    for form, pattern in DOSAGE_FORM_PATTERNS:
        if pattern.search(text):
            return form
    return None


def is_oral_gel_name(name):
    """'포타겔'·'알마겔'처럼 먹는 겔 상표인지. 상표를 뺀 나머지에 바르거나 뿌리는 말이 있으면 아니다."""
    main_name = display_drug_name(name) or ""
    rest = ORAL_GEL_NAME.sub("", main_name)
    return rest != main_name and not EXTERNAL_ETC_PATTERN.search(rest)


def oral_gel_dosage_form(name, raw_unit=None):
    """짧게 적힌 먹는 겔의 제형을 단위로 정한다. 먹는 겔이 아니거나 단위로 알 수 없으면 None."""
    if not is_oral_gel_name(name):
        return None
    return ORAL_GEL_FORM_BY_UNIT.get(unit_and_source_of(raw_unit, name, None)[0])


def infer_dosage_form(name, *hints):
    """약 이름을 먼저 보고, 모르겠으면 분류·성상 같은 보조 글자를 본다. 알 수 없으면 None.

    보조 글자는 '흰색 비강 분무 현탁액'처럼 뿌리는 약에도 '현탁액'이 들어가므로,
    뿌리기·흡입 같은 표현을 제형 낱말보다 먼저 본다.
    """
    # '[급여]타이레놀시럽'·'(급여)타이레놀시럽'처럼 괄호로 시작하는 이름은 잘라 낸 뒤 남는 글자가 없으니 원래 이름으로 본다
    main_name = display_drug_name(name)
    oral_gel = is_oral_gel_name(name)
    if main_name:
        if INHALED_OR_SPRAYED_PATTERN.search(main_name):
            return "ETC"
        form = match_dosage_form(main_name)
        if form:
            return form
        if not oral_gel and EXTERNAL_ETC_PATTERN.search(main_name):
            return "ETC"
    for hint in hints:
        if not hint:
            continue
        if not oral_gel and EXTERNAL_ETC_PATTERN.search(hint):
            return "ETC"
        form = match_dosage_form(hint)
        if form:
            return form
    return None


# 심평원 주성분코드 제형 중 먹는 물약: 액제(LQ)·시럽제(SY)·현탁액제(SS). DB 제형 목록에 액제가 없어 SYRUP으로 묶는다.
ORAL_LIQUID_OFFICIAL_FORMS = frozenset({"내복 LQ", "내복 SY", "내복 SS"})


def official_dosage_form(name, insurance_code=None):
    """이름으로 제형을 못 정한 약을 공식 제형으로 정한다. 보험코드나 똑같은 허가 이름의 품목이 모두 먹는 물약이면 SYRUP.

    '케프라액'(레비티라세탐, 심평원 488530ALQ)처럼 '~액'으로만 끝나는 이름은 먹는 약인지 바르는·들이마시는 약인지
    이름으로는 알 수 없다(보령뮤코미스트액은 외용 액제). 그래서 짐작하지 않고 허가 사전의 official_form만 본다.
    공식 제형이 없는 품목(소아 다빈도 표 밖)은 None으로 둔다.
    """
    forms = official_forms_of(display_drug_name(name), insurance_code)
    return "SYRUP" if forms and forms <= ORAL_LIQUID_OFFICIAL_FORMS else None


def infer_route(dosage_form, *texts):
    """제형으로 복용 경로를 정한다. ETC는 글자로 판단하고, 알 수 없으면 None. texts의 첫 글자는 약 이름이다."""
    if dosage_form in ORAL_FORMS:
        return ORAL
    if dosage_form in EXTERNAL_FORMS:
        return EXTERNAL
    if dosage_form == "ETC":
        if any(text and EXTERNAL_ETC_PATTERN.search(text) for text in texts):
            return EXTERNAL
        if any(text and "내복" in text for text in texts):
            return ORAL
    if dosage_form is None and texts and is_oral_gel_name(texts[0]):
        return ORAL
    return None


def normalize_unit(unit):
    if not unit:
        return None
    unit = UNIT_ALIASES.get(unit.strip().lower(), unit.strip())
    return unit if unit in ALLOWED_UNITS else None


def infer_prescription_unit(name, dosage_form):
    """단위를 직접 읽지 못했을 때 약 이름의 포장 표기나 제형으로 짐작한다.

    안약·귀약은 '/5mL/병'처럼 병 용량이 적혀 있어도 1회 투약량은 방울 수다.
    """
    if dosage_form == "EYE_DROP" or EAR_DROP_PATTERN.search(name or ""):
        return "방울"
    found = [with_number or without_number for with_number, without_number in PACKAGE_UNIT_PATTERN.findall(name or "")]
    if found:
        if found[-1] == "개" and dosage_form in PACKAGE_COUNT_IS_NOT_DOSE_FORMS:
            return None
        return normalize_unit(found[-1])
    if re.search(r"ml", name or "", re.IGNORECASE):
        return "mL"
    return DEFAULT_UNIT_BY_FORM.get(dosage_form)


READ = "read"
INFERRED = "inferred"


def bag_unit(raw_unit, name, dosage_form):
    """약봉투의 단위. 읽은 단위가 허용 목록에 없으면(앰플·흡입 등) 짐작하지 않고 None.

    짐작(약 이름의 포장 표기·제형)은 약봉투에 단위가 아예 없을 때만 한다.
    예: '1앰플씩'을 이름의 '/2mL'로 바꾸면 1앰플(2mL)이 1mL로 보여 양이 달라진다.
    """
    return unit_and_source_of(raw_unit, name, dosage_form)[0]


def unit_and_source_of(raw_unit, name, dosage_form):
    """처방전·약봉투의 단위와 그 출처. 단위가 None이면 출처도 None."""
    if raw_unit and str(raw_unit).strip():
        unit = normalize_unit(raw_unit)
        return unit, READ if unit else None
    return inferred_unit_and_source(infer_prescription_unit(name, dosage_form))


def inferred_unit_and_source(unit):
    """짐작한 단위와 그 출처. 짐작하지 못했으면 (None, None)."""
    return unit, INFERRED if unit else None


def clean_usage(text):
    """'->식후 30분' 같은 화살표·기호를 떼어 낸다."""
    if not text:
        return None
    cleaned = re.sub(r"^[\s\-–>→·:]+", "", text).strip()
    return cleaned or None


def to_float(value):
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def to_int(value):
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value) if float(value).is_integer() else None


def is_as_needed(usage):
    """처방전 용법이 필요할 때만 먹는 약인지."""
    text = usage or ""
    if AS_NEEDED_PATTERN.search(text):
        return True
    # '1일 2회 흡입, 숨이 찰 때 추가 1회, 1일 최대 8회'는 매일 쓰고 숨찰 때 더 쓰는 약이라 필요시가 아니다
    # '추가'가 있으면 칸 신뢰도만 낮추고 필요시 여부는 묻지 않는다.
    return bool(SHORT_OF_BREATH_PATTERN.search(text) and MAX_DAILY_COUNT_PATTERN.search(text) and "추가" not in text)


def has_rieul_final(syllable):
    code = ord(syllable) - 0xAC00
    return 0 <= code < 11172 and code % 28 == 8  # 받침 ㄹ


def has_condition_expression(usage):
    """'가려울 때'·'복통시'처럼 증상이 있을 때만 먹는다는 뜻일 수 있는 표현이 있는지 (꼴로만 본다).

    '숨찰 때'는 따로 정한 규칙(is_as_needed: '1일 최대'와 함께일 때만 필요시)이 있어 여기서 보지 않는다.
    '흡입, 숨찰 때 추가 가능'(기존 rx_10)은 매일 쓰는 흡입기라 묻지 않는다.
    """
    text = SHORT_OF_BREATH_PATTERN.sub(" ", usage or "")
    for found in WHEN_PATTERN.finditer(text):
        word = re.split(r"[\s,·()]", text[: found.end(1)])[-1]
        if has_rieul_final(found.group(1)) and not TIMING_BEFORE_TTAE.search(word):
            return True
    for found in CONDITION_SI_PATTERN.finditer(text):
        # '열 시에 복용'처럼 띄어 쓴 '열 시'는 시각이다. 붙여 쓴 '열시'는 열이 날 때로 본다.
        clock = found.group(1) == "열" and text[found.end(1) :][:1].isspace()
        if not clock and not TIMING_BEFORE_SI.search(found.group(1)):
            return True
    return any(
        SYMPTOM_CONDITION.search(clause) and not EXCLUDED_CONDITION.search(clause)
        for clause in CLAUSE_BREAK.split(text)
    )


def is_condition_instruction(line: str) -> bool:
    """약봉투 안내 한 줄이 증상 조건이나 그때 쓰라는 지시로 끝나는지 본다."""
    line = GUIDE_TIMING.sub(" ", line)
    if not GUIDE_SYMPTOM.search(line) or GUIDE_ADVICE.search(line) or EXCLUDED_CONDITION.search("".join(line.split())):
        return False

    if GUIDE_CONDITION_END.search(line):
        return True
    action = GUIDE_ACTION_END.search(line)
    return bool(action and GUIDE_CONDITION.search(line[: action.start()]))


def has_condition_instruction(lines: list[str]) -> bool:
    """카드 안내줄에 조건 지시가 있는지. 다음 줄의 상담, 중단 안내로 이어지는 줄은 뺀다."""
    return any(
        is_condition_instruction(line)
        and not (GUIDE_OPEN_END.search(line) and GUIDE_WARNING.search(" ".join(lines[i + 1 : i + 2])))
        for i, line in enumerate(lines)
    )


def needs_as_needed_check(usage):
    """처방전 용법으로 필요시 약인지 확실하지 않은지. 그러면 값은 그대로 두고 S-04에서 묻는다.

    - '1일 최대 N회'가 있다: 필요시 약에 흔한 말이라(소아 3·5차 18개 모두 필요시) 정기약으로 단정하지 않는다.
    - 증상 표현('가려울 때'·'속쓰릴 때'·'복통시')이 있다: 처방전에는 '1일 최대'가 없는 경우가 많아(6차 rx6_17) 따로 본다.
    낱말을 AS_NEEDED_PATTERN에 더하는 대신 묻는다: 새 표현이 세트마다 나온다.
    """
    if is_as_needed(usage):
        return False
    return bool(MAX_DAILY_COUNT_PATTERN.search(usage or "")) or has_condition_expression(usage)


def asks_as_needed(usage: str | None) -> bool:
    """매일 쓰면서 추가로 쓰는 약은 필요시 여부를 묻지 않는다."""
    return "추가" not in (usage or "") and needs_as_needed_check(usage)


def capped_confidence(value, limit):
    """칸 신뢰도에 상한을 건다. 모르면(None) 상한 값."""
    return limit if value is None else min(value, limit)


def find_max_daily_count(*texts):
    for text in texts:
        found = MAX_DAILY_COUNT_PATTERN.search(text or "")
        if found:
            return int(found.group(1))
    return None


def find_interval_text(*texts):
    """약봉투 복용법·주의사항에 적힌 이 약의 복용 간격 문구 (인쇄된 글자 그대로). 없으면 None (짐작하지 않는다).

    효능 칸은 보지 않는다. 다른 약과 사이의 간격 문장('철분제와는 2시간 간격을 두세요')은 이 약의 복용 간격이 아니다.
    """
    for text in texts:
        for sentence in SENTENCE_END.split(text or ""):
            if ALTERNATING_DRUG_WORDS.search(sentence):
                continue
            for found in INTERVAL_PATTERN.finditer(sentence):
                if not OTHER_DRUG_BEFORE_INTERVAL.search(sentence[: found.start()]):
                    return found.group(0).strip()
    return None


# ------------------------------------------------------------------ 칸별 신뢰도 (field_confidence, 2026-12-03)
# docs/discussions/OCR_항목별_신뢰도_연동_협의안_2026-12-02.md 1절·3절. 백엔드 ocr_snapshot.field_checks()·code_is_reliable()이 읽는다.
# 8개 키는 항상 넣는다. insurance_code가 빠지면 백엔드가 처방전 보험코드를 모두 믿지 않는다.
FIELD_CONFIDENCE_KEYS = (
    "name", "insurance_code", "dose_per_time", "unit", "daily_count", "max_daily_count", "total_days", "usage",
)  # fmt: skip


def name_confidence(pieces, shown_name):
    """화면에 보이는 이름(괄호·'/' 앞)을 만든 상자들의 최솟값. 괄호 속 성분·포장 표기 상자는 보지 않는다."""
    if not pieces or not shown_name:
        return None
    found = text_confidence(pieces, shown_name, skip_symbols=False)
    return found if found is not None else min_confidence(pieces)


def max_daily_count_confidence(*cells):
    """find_max_daily_count와 같은 순서로 '1일 최대 N회'를 찾아, 그 글자를 만든 상자들의 최솟값."""
    for pieces in cells:
        text = " ".join(t for t, _ in pieces or [])
        found = MAX_DAILY_COUNT_PATTERN.search(text)
        if found:
            return span_confidence(pieces, *found.span(), skip_symbols=True)
    return None


def field_confidence_of(medication, read):
    """칸별로 읽은 신뢰도 → field_confidence. 값이 없는 칸, 짐작한 단위는 None."""
    result = {}
    for key in FIELD_CONFIDENCE_KEYS:
        value = medication[key]
        empty = value is None or value == ""
        guessed_unit = key == "unit" and medication["unit_source"] != READ
        result[key] = None if empty or guessed_unit else read.get(key)
    return result


def build_medication(
    *,
    name,
    insurance_code,
    dose_per_time,
    unit_and_source,
    daily_count,
    total_days,
    as_needed,
    usage,
    dosage_form,
    route,
    confidence,
    max_daily_count,
    read_confidence=None,
    as_needed_check=False,
    as_needed_low_fields=(),
    number_mismatch_fields=(),
    correction=None,
):
    """read_confidence: 칸별로 읽은 신뢰도 {FIELD_CONFIDENCE_KEYS 중 일부: 0~1}. 없는 칸은 None."""
    shown_name = display_drug_name(name)
    correction = correction or correct_drug_name(shown_name, insurance_code)
    confidence_before_correction = confidence
    if correction.corrected:
        confidence = CORRECTED_NAME_CONFIDENCE if confidence is None else min(confidence, CORRECTED_NAME_CONFIDENCE)
    unit, unit_source = unit_and_source
    medication = {
        "name": correction.name,
        "name_before_correction": shown_name if correction.corrected else None,
        "name_correction": name_correction_evidence(correction),
        "insurance_code": insurance_code,
        "dose_per_time": to_float(dose_per_time),
        "unit": unit,
        "unit_source": unit_source,
        # 명세 규칙: 필요시 복용약은 하루 횟수 대신 max_daily_count로 안내한다.
        "daily_count": None if as_needed else to_int(daily_count),
        "total_days": to_int(total_days),
        "max_daily_count": max_daily_count,
        "as_needed": as_needed,
        "as_needed_check": as_needed_check,
        "as_needed_low_fields": sorted(as_needed_low_fields),
        "number_mismatch_fields": sorted(number_mismatch_fields),
        "usage": usage,
        "route": route,
        "dosage_form": dosage_form,
        "confidence": confidence,
        "confidence_before_correction": confidence_before_correction,
    }
    medication["field_confidence"] = field_confidence_of(medication, read_confidence or {})
    return medication


def name_correction_evidence(correction):
    """약 이름을 고친 근거. 고치지 않았으면 None."""
    if not correction.corrected:
        return None
    return {
        "rules": list(correction.rules),
        "code_checked": correction.code_checked,
        "code_confirmed": correction.code_confirmed,
        "matched_items": [
            {"name": item.name, "edi_codes": list(item.edi_codes), "strength": format_strength(item.strength) or None}
            for item in correction.items
        ],
    }


def total_amount_mismatched(drug: dict) -> bool:
    """필요시 약도 처방전에 적힌 횟수로 검산하고, 총량을 정수로 올려 적은 경우는 허용한다."""
    dose, count, days, total = (drug.get(key) for key in ("1회투약량", "1일투여횟수", "총투약일수", "총량"))
    if None in (dose, count, days, total):
        return False
    product = round(dose * count * days, 6)
    return not math.isclose(product, total, rel_tol=0.01) and total != math.ceil(product)


def format_prescription_medication(drug):
    name = drug.get("명칭") or None
    usage = clean_usage(drug.get("용법"))
    insurance_code = drug.get("코드")
    form_name = name_with_corrected_spelling(name, insurance_code)
    dosage_form = (
        infer_dosage_form(form_name)
        or official_dosage_form(form_name, insurance_code)
        or oral_gel_dosage_form(form_name, drug.get("단위"))
    )
    # 이름으로 못 정했는데 용법에 '가글·흡입·바르기' 같은 말이 있으면 바르거나 뿌리는 약(ETC)으로 본다.
    # 예: '헥사메딘액0.12%' + '양치 후 30초 가글 후 뱉음' → ETC, 경로는 아래 infer_route가 용법을 보고 EXTERNAL.
    # 용법 전체로 제형을 찾으면 '1정' 같은 글자가 정제로 잘못 잡히므로 외용 표현만 본다.
    if dosage_form is None and not is_oral_gel_name(form_name) and usage and EXTERNAL_ETC_PATTERN.search(usage):
        dosage_form = "ETC"
    pieces, cells = drug.get("글자상자") or {}, drug.get("칸신뢰도") or {}
    unit_and_source = unit_and_source_of(drug.get("단위"), form_name, dosage_form)
    dosage_form, route = form_and_route(
        form_name, dosage_form, infer_route(dosage_form, form_name, usage), insurance_code, usage
    )
    read_confidence = {
        "name": name_confidence(pieces.get("명칭"), display_drug_name(name)),
        "insurance_code": cells.get("코드"),
        "dose_per_time": cells.get("1회투약량"),
        "daily_count": cells.get("1일투여횟수"),
        "total_days": cells.get("총투약일수"),
        "usage": min_confidence(pieces.get("용법") or [], skip_symbols=True),
        "max_daily_count": max_daily_count_confidence(pieces.get("용법")),
    }
    if unit_and_source[1] == READ:
        read_confidence["unit"] = cells.get("1회투약량")
    mismatched = {"dose_per_time", "daily_count", "total_days"} if total_amount_mismatched(drug) else set()
    for key in mismatched:
        read_confidence[key] = capped_confidence(read_confidence[key], TOTAL_AMOUNT_MISMATCH_CONFIDENCE)
    as_needed_low_fields = []
    if needs_as_needed_check(usage):
        for key in ("daily_count", "usage"):
            score = read_confidence[key]
            if isinstance(score, int | float) and not isinstance(score, bool) and not is_low_confidence(score):
                as_needed_low_fields.append(key)
            read_confidence[key] = capped_confidence(score, UNSURE_AS_NEEDED_CONFIDENCE)
    as_needed = is_as_needed(usage)
    max_daily_count = find_max_daily_count(usage)
    if as_needed and max_daily_count is None and to_int(drug.get("1일투여횟수")) is not None:
        # 처방전에 '1일 최대 N회'가 없으면 1일 투여횟수를 하루 최대 횟수로 옮긴다(필요시 약은 daily_count를 비우므로
        # 옮기지 않으면 처방전 숫자가 사라진다). 처방한 횟수가 '최대'인지는 확실하지 않아 S-04에서 묻는다.
        max_daily_count = to_int(drug.get("1일투여횟수"))
        if mismatched:
            mismatched.add("max_daily_count")
        read_confidence["max_daily_count"] = capped_confidence(cells.get("1일투여횟수"), UNSURE_AS_NEEDED_CONFIDENCE)
    medication = build_medication(
        name=name,
        insurance_code=insurance_code,
        dose_per_time=drug.get("1회투약량"),
        unit_and_source=unit_and_source,
        daily_count=drug.get("1일투여횟수"),
        total_days=drug.get("총투약일수"),
        as_needed=as_needed,
        as_needed_check=asks_as_needed(usage),
        as_needed_low_fields=as_needed_low_fields,
        number_mismatch_fields=mismatched,
        usage=usage,
        dosage_form=dosage_form,
        route=route,
        confidence=drug.get("신뢰도"),
        max_daily_count=max_daily_count,
        read_confidence=read_confidence,
    )
    # 화면용 name은 '(아세트아미노펜)' 같은 성분을 떼므로 원래 이름을 따로 남긴다 (가이드의 성분 찾기·알레르기 확인용).
    medication["name_on_prescription"] = name
    return medication


def format_prescription_result(parsed):
    """prescription_parser.parse() 결과 → 명세 형식."""
    codes = parsed.get("질병분류기호") or []
    return {
        "prescription_date": parsed.get("교부일"),
        "hospital_name": (parsed.get("의료기관") or {}).get("명칭"),
        # 질병분류기호가 여러 개면 쉼표로 잇는다 (참고용 표시 값).
        "diagnosis_extracted": ",".join(codes) or None,
        "medications": [format_prescription_medication(drug) for drug in parsed.get("처방의약품") or []],
    }


def as_needed_confidence(dose_pieces, warning_pieces):
    """'필요시' 또는 공백/2상자로 나뉜 '필요 시' 글자의 신뢰도 최솟값."""
    direct = text_confidence(dose_pieces, "필요시")
    if direct is not None:
        return direct
    for src_pieces in (dose_pieces, warning_pieces):
        found = re.search(r"필요\s*시", " ".join(t for t, _ in src_pieces))
        if found:
            return span_confidence(src_pieces, *found.span(), skip_symbols=True)
    return None


def format_bag_guide_medication(drug, taking_time, mismatched=frozenset(), receipt_name=None, has_longer=False):
    """약봉투 오른쪽 '복약안내' 표의 약 한 줄. mismatched: 영수증과 숫자가 다른 칸 (receipt_mismatched_fields)."""
    name = drug.get("명칭")
    category, looks = drug.get("분류"), drug.get("성상")
    correction, truncated = guide_name_correction(display_drug_name(name), receipt_name, has_longer)
    form_name = name_with_corrected_spelling(name, correction=correction)
    dosage_form = (
        infer_dosage_form(form_name, category, looks)
        or official_dosage_form(form_name)
        or oral_gel_dosage_form(form_name, drug.get("단위"))
    )
    unit_and_source = unit_and_source_of(drug.get("단위"), form_name, dosage_form)
    dosage_form, route = form_and_route(
        form_name, dosage_form, infer_route(dosage_form, form_name, category, looks), usage=drug.get("복용법")
    )
    amount = drug.get("1회용량")
    as_needed = bool(drug.get("필요시"))
    directions = drug.get("복용법") or ""
    pieces, cells = drug.get("글자상자") or {}, drug.get("칸신뢰도") or {}
    dose_pieces, warning_pieces = pieces.get("복용법") or [], pieces.get("주의사항") or []

    # 약봉투 용법은 여러 칸의 글자를 이어 만든다. 칸별 신뢰도는 이 약 카드에서 읽은 글자(적당량·필요시·간격 문구)를
    # 만든 상자들의 최솟값이다. 맨 아래 '☑식후 30분' 체크 칸은 넣지 않는다(2026-12-03 결정: 체크 상자 신뢰도가
    # 0.5~0.7로 낮게 나와 봉투의 먹는 약 전부가 '용법 확인'이 됐다). 체크 칸 글자만으로 만든 용법은 신뢰도가 None이다.
    usage_parts, usage_confidences = [], []
    if amount == "적당량":
        usage_parts.append("적당량")
        usage_confidences.append(text_confidence(dose_pieces, "적당량"))
    if as_needed:
        usage_parts.append("필요시")
        usage_confidences.append(as_needed_confidence(dose_pieces, warning_pieces))
        # 가이드는 용법 글자에서 복용 간격을 읽는다(merge.interval_hours). 약봉투에 인쇄된 간격 문구를 그대로 용법에 남겨 둔다.
        # 샘플 약봉투는 '간격 4시간'이 주의사항 칸에 있어서 복용법과 주의사항을 본다. 효능 칸은 보지 않는다.
        interval = find_interval_text(drug.get("복용법"), drug.get("주의사항"))
        if interval:
            usage_parts.append(interval)
            found = text_confidence(dose_pieces, interval)
            usage_confidences.append(found if found is not None else text_confidence(warning_pieces, interval))
    elif route == ORAL and taking_time:
        # 약봉투 아래 '□식전 30분 □식후 30분' 체크 표시는 봉투 안의 먹는 약 전체에 해당한다.
        usage_parts.append(taking_time)
    known_usage_confidences = [c for c in usage_confidences if c is not None]

    read_confidence = {
        "name": name_confidence(pieces.get("명칭"), display_drug_name(name)),
        "dose_per_time": cells.get("1회용량"),
        "unit": cells.get("단위"),
        "daily_count": cells.get("1일횟수"),
        "total_days": cells.get("일수"),
        "usage": min(known_usage_confidences) if known_usage_confidences else None,
        "max_daily_count": max_daily_count_confidence(dose_pieces, warning_pieces),
    }
    if truncated:
        read_confidence["name"] = capped_confidence(read_confidence["name"], TRUNCATED_NAME_CONFIDENCE)
    if needs_dose_check(drug.get("복용법")):
        read_confidence["dose_per_time"] = capped_confidence(read_confidence["dose_per_time"], UNSURE_DOSE_CONFIDENCE)
    # 단위가 안 찍힌 분리형 약봉투의 세립(POWDER)·건조시럽(DRY_SYRUP)은 g/포/mL가 혼재한다.
    # 프론트 guessDoseUnit과의 정합을 위해 제형 짐작(inferred)은 유지하되, 카드에 '복용량 확인' 경고도 띄운다.
    if drug.get("단위미인쇄") and unit_and_source[1] != READ and dosage_form in ("POWDER", "DRY_SYRUP"):
        read_confidence["dose_per_time"] = capped_confidence(read_confidence["dose_per_time"], UNSURE_DOSE_CONFIDENCE)
    for field in mismatched:
        read_confidence[field] = capped_confidence(read_confidence[field], RECEIPT_MISMATCH_CONFIDENCE)
    medication = build_medication(
        name=name,
        correction=correction,
        insurance_code=None,
        dose_per_time=amount,
        # 약봉투 표에 단위가 없거나 흐릿하면 처방전처럼 약 이름·제형으로 짐작한다.
        unit_and_source=unit_and_source,
        daily_count=drug.get("1일횟수"),
        total_days=drug.get("일수"),
        as_needed=as_needed,
        as_needed_check=not as_needed
        and "추가" not in directions
        and (
            is_as_needed(directions)
            or needs_as_needed_check(directions)
            or has_condition_instruction(drug.get("안내줄") or [])
        ),
        number_mismatch_fields=mismatched.union(drug.get("총투불일치칸") or []),
        usage=" ".join(usage_parts) or None,
        dosage_form=dosage_form,
        route=route,
        confidence=drug.get("신뢰도"),
        max_daily_count=find_max_daily_count(drug.get("복용법"), drug.get("주의사항")),
        read_confidence=read_confidence,
    )
    medication["pharmacy_info"] = pharmacy_info(drug)
    return medication


def pharmacy_info(drug):
    """약봉투 복약안내 카드에 약국이 인쇄한 정보. 읽은 칸만 담고, 하나도 없으면 None.

    예: {"category": "외용스테로이드", "efficacy": "피부 염증과 가려움을 줄여 주는 약입니다. 얼굴에는 바르지 마세요.",
         "looks": "흰색 로션", "caution": "외용", "storage": "실온보관"}
    분류 오타를 고쳤으면 원래 읽은 값이 "category_before_correction"에 더 붙는다 (bag_category_spelling_correction).
    """
    info = {
        "category": drug.get("분류"),
        "efficacy": drug.get("효능"),
        "looks": drug.get("성상"),
        "caution": drug.get("주의사항"),
        "storage": drug.get("보관"),
    }
    info = {k: v.strip() for k, v in info.items() if isinstance(v, str) and v.strip()}
    if info.get("category"):
        category, corrected = correct_bag_category(info["category"])
        if corrected:  # 약 이름처럼 원래 읽은 값을 남긴다 ('흠입용 스테로이드' → '흡입용 스테로이드')
            info["category_before_correction"] = info["category"]
            info["category"] = category
    return info or None


def format_bag_receipt_medication(drug):
    """복약안내 표를 못 읽었을 때 쓰는 왼쪽 영수증의 '약품명 투약량 횟수 일수' 표의 약 한 줄.

    영수증 표에는 필요시·용법·약국 안내가 없어서, 글자를 잘 읽었어도 신뢰도를 RECEIPT_TABLE_CONFIDENCE 이하로 낮춰
    다시 찍기(RETAKE)로 막는다. 결과 형식은 바꾸지 않는다.
    """
    name = drug.get("명칭")
    form_name = name_with_corrected_spelling(name)
    dosage_form = infer_dosage_form(form_name) or official_dosage_form(form_name) or oral_gel_dosage_form(form_name)
    default_unit = DEFAULT_UNIT_BY_FORM.get(dosage_form)
    dosage_form, route = form_and_route(form_name, dosage_form, infer_route(dosage_form, form_name))
    confidence = drug.get("신뢰도")
    confidence = RECEIPT_TABLE_CONFIDENCE if confidence is None else min(confidence, RECEIPT_TABLE_CONFIDENCE)
    pieces, cells = drug.get("글자상자") or {}, drug.get("칸신뢰도") or {}
    read_confidence = {
        "name": name_confidence(pieces.get("명칭"), display_drug_name(name)),
        "dose_per_time": cells.get("투약량"),
        "daily_count": cells.get("횟수"),
        "total_days": cells.get("일수"),
    }
    return build_medication(
        name=name,
        insurance_code=None,
        dose_per_time=drug.get("투약량"),
        unit_and_source=inferred_unit_and_source(default_unit),
        daily_count=drug.get("횟수"),
        total_days=drug.get("일수"),
        as_needed=False,
        usage=None,
        dosage_form=dosage_form,
        route=route,
        confidence=confidence,
        max_daily_count=None,
        read_confidence=read_confidence,
    )


def format_medicine_bag_result(parsed):
    """medicine_bag_parser.parse() 결과 → 명세 형식.

    약봉투에는 처방일·질병분류기호가 없다. 대신 약 받은 날(조제일자)을 prescription_date로 돌려준다
    (11/26 결정: 앱은 약봉투의 날짜를 '약 받은 날'로 보여 주고 복약 일정을 이 날부터 시작한다).
    조제일자는 복약안내 쪽 값을 먼저 쓰고, 못 읽었으면 영수증 쪽 값을 쓴다. 질병분류기호는 None이다.
    """
    guide = parsed.get("복약안내") or {}
    receipt = parsed.get("영수증") or {}
    taking_time = (parsed.get("복용표시") or {}).get("복용시점")
    guide_drugs = parsed.get("약품") or []
    receipt_drugs = receipt.get("약품내역") or []
    if guide_drugs:
        mismatched = receipt_mismatched_fields(guide_drugs, receipt_drugs)
        hints = receipt_hints(guide_drugs, receipt_drugs)
        medications = [
            format_bag_guide_medication(drug, taking_time, fields, receipt_name, has_longer)
            for drug, fields, (receipt_name, has_longer) in zip(guide_drugs, mismatched, hints, strict=True)
        ]
    else:
        medications = [format_bag_receipt_medication(drug) for drug in receipt_drugs]
    printed = parsed.get("인쇄된약이름") or set()
    if medications and printed and missing_drug_names(printed, medications):
        for med in medications:
            med["confidence"] = capped_confidence(med.get("confidence"), MISSING_DRUG_CONFIDENCE)
            med["confidence_before_correction"] = capped_confidence(
                med.get("confidence_before_correction"), MISSING_DRUG_CONFIDENCE
            )
    return {
        "prescription_date": guide.get("조제일자") or receipt.get("조제일자"),
        "hospital_name": guide.get("병원"),
        "diagnosis_extracted": None,
        "medications": medications,
    }
