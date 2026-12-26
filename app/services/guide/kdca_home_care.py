"""질환 템플릿이 없는 병의 생활 안내 후보: 질병관리청 국가건강정보포털 원문 문장을 그대로 쓴다.

흐름: 처방 질병분류기호 → 연결표(kdca_doc_map) → 미리 받은 원문(app/data/kdca_docs_prefetched.json)
     (코드가 하나도 없으면(약봉투) 보호자가 적은 병명 글자로 문서를 찾고, 연결표의 focus·when을 그대로 건다)
     → 생활 안내 절의 문장 → 코드 규칙으로 거르기 → home_care 템플릿과 같은 모양 → LLM이 id로 고른다.

원문은 공공누리 제4유형(변경금지)이라 문장 글자를 고치지 않는다. 문장 앞의 글머리표(•)만 뗀다.
LLM은 고르기만 하고, personal_note는 붙이지 않는다(generator.assemble이 quote 문장의 메모를 버린다).
템플릿이 있는 병(감기·중이염 등)은 지금처럼 템플릿을 쓴다. 이 모듈은 disease_group == "other"일 때만 쓰인다.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from dataclasses import replace
from functools import cache
from pathlib import Path

from app.services.diagnosis_code_names import load_easy_names
from app.services.guide.diagnosis_wording import normalize_diagnosis
from app.services.guide.disease_lookalike_words import drop_other_disease_words
from app.services.guide.kdca_doc_map import (
    DIAGNOSIS_WORDS,
    FEVERLESS_DOCS,
    NARROW_ROW_WORDS,
    SYMPTOM_DOCS,
    KdcaDoc,
    docs_for,
    docs_for_sns,
    docs_from_text,
)
from app.services.kcd_master import normalize_code

logger = logging.getLogger(__name__)

# 열이 나는 병이 아니고 질병관리청 문서도 없는 쉬운 병명의 코드 (소아 다빈도 2묶음 검수표 '열이 나는 병인지').
# 쉬운 병명으로 찾은 병은 문서가 없으면 '열'을 그 병의 증상으로 보는데, 이 코드들은 '어지럼증, 열'처럼 적으면 발열 문서도 쓴다.
# 문서가 있는 열 안 나는 병은 문서 쪽(kdca_doc_map.FEVERLESS_DOCS)에 둔다
FEVERLESS_EASY_CODES = frozenset(
    {
        "K01", "K074", "K076", "H16", "K58", "B35", "R42", "S62", "S92", "H612", "H010", "J342", "J343",
        "H045", "H0452", "M545", "M542", "M796", "M791", "N944", "N946",
    }
)  # fmt: skip

PREFETCHED_PATH = Path(__file__).resolve().parents[2] / "data" / "kdca_docs_prefetched.json"
# 증상 버튼 전용 원문 (팀이 고른 문장만). 병명·기호로는 찾지 않는다
SYMPTOM_QUOTES_PATH = PREFETCHED_PATH.with_name("kdca_symptom_quotes.json")
KDCA_VIEW_URL = "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn={sn}"

# 생활 안내에 쓰는 절 → (화면 분류 key, 분류 이름). 순서대로 후보를 만든다.
USE_SECTIONS: dict[str, tuple[str, str]] = {
    "요약문": ("summary", "꼭 기억할 것"),
    "개요-경과 및 예후": ("course", "회복 과정"),
    "경과 및 예후": ("course", "회복 과정"),  # 건강정보 API는 하위 절 이름만 준다 (웹은 '개요-경과 및 예후')
    "치료": ("home", "집에서 돌보기"),
    "치료-비약물 치료": ("home", "집에서 돌보기"),
    "비약물 치료": ("home", "집에서 돌보기"),
    "자가 관리": ("home", "집에서 돌보기"),
    "생활습관 관리": ("home", "집에서 돌보기"),
    "위험요인 및 예방": ("prevention", "예방"),
    "예방": ("prevention", "예방"),
    "예방 및 예방접종": ("prevention", "예방"),
    "병원을 방문해야 하는 경우": ("see_doctor", "병원에 가야 할 때"),
}

# 이 말이 든 문장은 후보에서 뺀다.
# - 아이가 아닌 사람 이야기, 다른 병 이야기
# - 약·시술 이야기 (생활 안내가 아니라 처방·진료의 몫. 약 안내는 약 카드가 한다)
# - 통계·연구처럼 보호자가 할 일이 아닌 문장
#   ('코데인'·'기침 억제제': 「인플루엔자」 원문이 기침이 심하면 코데인 약을 쓸 수 있다고 한다. 식약처 허가사항에서
#   디히드로코데인 복합제는 12세 미만 소아 금기다. 약 안내는 약 카드 몫이라 문장째 뺀다)
DROP_WORDS = (
    "성인", "임신", "임산부", "산모", "노인", "고령", "당뇨", "암종", "악성", "폐경",
    "항생제", "스테로이드", "약물", "약제", "연고", "안약", "복용", "투여", "처방", "주사", "백신", "예방접종",
    "아스피린", "아세트아미노펜", "아세타아미노펜", "이부프로펜", "해열제", "진통제", "항히스타민", "항바이러스", "인공눈물",
    "벤조카인", "멘톨", "코데인", "기침 억제제", "수액", "금연", "흡연", "음주", "알코올", "근무", "직장",
    "수술", "절개", "시술", "마취", "조직검사", "검사",
    "통계", "연구", "%", "보고되",
    # 보호자가 읽기 어려운 전문 용어 (원문을 고칠 수 없으니 문장째 뺀다)
    "마이봄샘", "육아종", "배농", "화농", "안검염", "탈민감", "기후요법", "기저 질환",
)  # fmt: skip
# 가이드 후보에서만 더 빼는 말 (챗봇 rag에는 걸지 않는다). DROP_WORDS가 못 잡는 약 이름·의료진이 하는 처치·일터 이야기다.
# 보호자가 집에서 할 일이 아니어서, LLM이 고르면 생활 안내로 그대로 나갔다 (구내염 '클로나제팜 1 mg을 하루에 세 번씩 …',
# 유행각결막염 '거짓막 … 제거하는 것이 좋습니다'·'병원 내에서 환자 사이에 빠르게 전염 …').
# '거즈'(상처를 눌러 지혈)·'호르몬 보충'·'질병조절제'(중단하지 말고 꾸준히)는 보호자가 알아야 할 말이 섞여 있어 넣지 않는다
NOT_GUARDIAN_WORDS = (
    "니스타틴", "클로트리마졸", "질락틴", "콜킨", "클로나제팜", "항진균", "면역글로불린", "대체치료", "수축제",
    "방사선", "거짓막", "스펀지", "산성 용액", "병원 내에서", "작업 환경",
    "적절한 기구",  # 여드름 '일부 면포는 의료진이 적절한 기구를 이용하여 제거' (#292 리뷰)
)  # fmt: skip
# 약 용량과 횟수를 함께 말하는 문장 ('… 1 mg을 하루에 세 번씩'). 이름이 위에 없는 약도 여기서 걸린다.
# 카페인 '하루 최대 … 2.5 mg으로'처럼 횟수가 없는 섭취 상한은 남긴다
DOSE_SENTENCE = re.compile(r"\d ?(?:mg|g|mL|밀리그램|그램)(?:을|를|씩)? ?(?:하루|1일)(?:에)? ?(?:\d|한|두|세|네)")
INFANT_WORDS = ("신생아", "영아", "수유", "모유", "분유", "기저귀", "젖병")  # 만 2세가 넘으면 뺀다
TEEN_WORDS = ("콘택트렌즈", "렌즈")  # 만 13세 아래면 뺀다
SCHOOL_AGE_WORDS = ("학동기",)  # 만 6세 아래면 뺀다 ('학동기 아이는 발열이나 기침이 심한 경우에 진료를…')
# 병원에서 하는 시술 이름('치근활택술', '치은 절제술', '골 이식술')과 '뽑아야': DROP_WORDS의 '수술'·'시술'로는 안 걸린다.
# 앞에 두 글자 넘게 붙은 '…술'만 본다 ('예술'·'술을'은 그대로 둔다). 보호자가 집에서 할 일이 아니다.
# '…입술'(윗입술·아랫입술)·'…기술'(의학기술·손기술)은 시술이 아니라 남긴다 (#165 리뷰).
# '심폐소생술'·'가슴압박소생술'은 보호자가 하는 응급 처치라 남긴다
PROCEDURE = re.compile(r"[가-힣]{2,}(?<!입)(?<!기)(?<!소생)술(?=$|[^가-힣]|[을를이은과와로에도의])|뽑아야")
# 술·담배 이야기 ('술과 담배는 1주일 이상 삼가십시오'). '음주'·'흡연'은 DROP_WORDS에 있고, 이 말들은 '기술'·'담배 연기' 같은 말과
# 섞이지 않게 둘이 같이 나오거나 '술을 마시'일 때만 본다. 아이 보호자 안내에 넣지 않는다
DRINK_SMOKE = re.compile(r"술(과|이나|·|,)? ?담배|담배(와|나|·|,)? ?술|술을? ?(마시|드시)")
# 병을 설명하는 정의 문장 ('…은 …염증입니다', '…을 말합니다'): 집에서 할 일이 아니다.
# '…기능성 변비입니다'·'…중이염입니다'처럼 병 이름으로 끝나는 문장도 정의·분류라 뺀다 (증상만 고른 처방에서 병을 정해 버린다)
DEFINITION = re.compile(
    r"(질환|염증|상태|증상|질병)(이며|입니다|이고|으로)|말합니다\.$|나뉩니다\.$|(변비|[가-힣]염|[가-힣]증|[가-힣]병)입니다\.$"
)
# 앞 문장에 기대는 문장 ('또한 …', '과거에는 …'): 혼자 떼어 놓으면 뜻이 달라진다 (챗봇 rag도 같이 쓴다)
LEAN_ON_PREV = re.compile(r"(또한|그러나|하지만|따라서|그래서|이는|이때|이 때|이 경우|이런 경우|과거에는)[ ,]")
# 생활 안내에서만 더 빼는 덧붙임 문장 (챗봇 rag에는 영향 없음): '…것이 목적입니다'(앞 목록의 목적),
# '…것도 막을 수 있습니다'(앞 행동의 덤). '다만 …'은 빼지 않는다('다만, 심한 원시로 … 조기진단이 필요' 같은 안전 문장이 있다)
# '절대 사용해서는 안 됩니다.'처럼 무엇을 하지 말라는지 없이 앞 제목(알코올 마사지)에 기대는 금지 문장도 뺀다
TAIL_ONLY = re.compile(r"목적입니다\.$|것도 (막을|줄일) 수 있습니다\.$|^(절대|반드시) [가-힣]+(서는|면) 안 됩니다\.$")

# ---- 생활 안내 후보 분류 (2026-12-21 실험 D). 원문 절 이름만으로는 '치료'·'비약물 치료' 절의 병원 치료(산소·중환자실)와
# 집에서 할 일이 섞인다. 문장 글자로 다섯 갈래를 나눈다. 의학적 판단이 아니라 '누가 하는 일인가'로만 나눈다.
# - see_doctor(위험 신호·진료): 진료·응급실을 말하는 문장. 병원 치료 말이 섞여도 이 갈래가 먼저다 (안전 정보를 빼지 않는다)
# - hospital(의료기관의 전문 치료): 의료진이 병원에서 하는 일. 생활 안내 후보에서 뺀다 (excluded로 남겨 검토할 수 있게)
# - observe(증상 관찰) / environment(생활 환경·위생) / home(가정 내 돌봄) / course(회복 과정) / summary
# 진료하러 가라는 말만 본다 ('응급실보다 대기 시간이 짧고…'처럼 응급실을 설명하는 문장은 아니다)
# '병의원'·'병·의원'(화상 '2도 이상 … 병의원을 방문해야', 사마귀)과 '의료진의 도움을 받'·'병원 방문이 꼭 필요'(열린 상처),
# '치과를 방문해야'(빠진 치아)도 같은 말이다 (#243 리뷰).
# '의료진의 지시'(병원 치료)·'정기적인 치과 방문'·'치과를 방문하는 것이 좋습니다'(검진)은 넣지 않는다
SEE_DOCTOR_WORDS = re.compile(
    r"진료를 받|진료가 필요|진료받|응급실(로|을|에)? ?(가|방문|진료)|병원을 방문|병·?의원을 방문|병원에 가|병원 진료가 필요|119에"
    r"|입원 치료가 필요|의료진의 도움(을 받|이 필요)|병원 방문이 (꼭 )?필요|치과를 방문해야"
)
HOSPITAL_WORDS = re.compile(
    r"(?<![저유])산소|인공호흡|중환자실|에크모|체외막|환기관|기계장비|호흡부전|활력징후|정맥 ?주사|입원 폐렴|입원 환자|의료진의 지시|기관 삽입|삽입 후"
)
# '관찰'은 넣지 않는다: '무엇을 관찰하고 무엇을 기록해야 할지 알면…' 같은 목록 도입문이 관찰 칸 자리를 차지했다
OBSERVE_WORDS = re.compile(r"살펴|지켜보|확인해 보|판단합니다")
ENVIRONMENT_WORDS = re.compile(
    r"손을|손과|손 씻|씻도록|씻기|환기가 잘|마스크|소독|청소|사람이 (많|몰)|사람 많은|옷소매|보호장구|입을 맞추|따로 쓰"
)
COURSE_WORDS = re.compile(r"회복될 수|호전|좋아집니다|나아집니다|일 후|일 이내|주 이내")
# 보호자가 할 일에 가까운 분류부터 둔다 (LLM 없이 만든 가이드는 이 순서대로 앞에서부터 쓴다)
SECTION_ORDER = ("home", "environment", "observe", "see_doctor", "prevention", "course", "summary")
CATEGORY_TITLES = {
    "home": "집에서 돌보기",
    "observe": "아이 상태 살펴보기",
    "see_doctor": "병원에 가야 할 때",
    "environment": "생활 환경·위생",
    "prevention": "예방",
    "course": "회복 과정",
    "summary": "꼭 기억할 것",
}
MIN_LEN, MAX_LEN = 12, 150
MAX_PER_DOC = 14
MAX_TOTAL = 18  # 여러 문서를 합친 일반 생활 안내 상한. 진료·관찰 문장(RESERVED)은 세지 않는다 (_template_from_docs)
# 자리를 먼저 잡는 갈래: 진료가 필요한 때·아이 상태 살피기. 상한(MAX_PER_DOC) 때문에 안전 문장이 밀려나지 않게 한다
# (발열 문서의 탈수 관찰·진료 문장, 폐렴 문서의 '전문의 진료' 문장이 옷차림·위생 문장에 밀려 빠졌다)
RESERVED = ("see_doctor", "observe")
# 진료 칸 낱말('입원 치료가 필요')이 있어도 회복 경과·입원 비율 설명이고 보호자에게 할 일을 말하지 않으면 진료 조건이 아니다.
# 크루프 '대부분 48시간 내에 호전되나 심한 경우 입원 치료가 필요합니다'가 진료 칸 자리 3개 중 2개를 차지해
# '호흡곤란이 있다면 즉시 병원을 방문하여 …'가 빠졌다 (생활 안내 품질 실험 ⑧S). view.curate도 같은 규칙을 쓴다
PROGNOSIS = re.compile(r"대부분 .{0,20}(호전|좋아지|회복)|일 후 회복|주원인|퍼센트|%")
SEE_DOCTOR_DO = re.compile(r"받아야|방문해야|받고|받으세요|가야|받도록")
# 집에서 돌보기 문장이 MAX_PER_DOC을 다 채워 위생 문장이 하나도 못 들어가면 첫 위생 문장 하나는 더 넣는다
# (천식 '집안을 자주 청소하고 집먼지진드기에 과민한 사람은 … 않도록 합니다'). 할 일을 말하는 문장만 본다
ENVIRONMENT_DO = re.compile(r"(?:도록|야) 합니다\.$")
ENVIRONMENT_MAX = 4  # 위생 문장은 문서마다 비슷한 말이 되풀이된다 (폐렴 문서: 사람 많은 곳·마스크·손 씻기가 일곱 번)
RESERVED_MAX = 3  # 보장 자리는 문서당 3개까지 (발열 문서의 진료 경로 절이 옷차림·수분·휴식 문장을 모두 밀어냈다). 요약문 문장은 보장하지 않는다
# 원문의 다른 절·단계를 가리키는 문장 ('앞서 \'자가 진단\' 항목의 1단계 신호'): 그 절을 가이드에 싣지 않아 뜻이 끊긴다
POINTS_ELSEWHERE = re.compile(r"앞서|[123]단계|자가 진단")
# 아이 나이보다 어린 아기만의 이야기 ('단, 생후 3개월 미만 아기가 38℃ 이상…'): 그 나이가 지난 아이에게는 맞지 않는다
YOUNGER_THAN = re.compile(r"생후 (\d+)개월 (?:미만|이내|이하|전)")
NEAR_SAME = 0.8  # 같은 문서 안 거의 같은 문장 (폐렴 문서의 '사람 많은 곳 피하고 손 씻기'가 세 절에 되풀이됨)


def category_of(sentence: str, section_key: str) -> str:
    """원문 문장 → 생활 안내 갈래. section_key는 원문 절에서 온 기본 갈래(USE_SECTIONS)."""
    if SEE_DOCTOR_WORDS.search(sentence):
        return "see_doctor"
    if HOSPITAL_WORDS.search(sentence):
        return "hospital"
    if section_key == "summary":
        return section_key
    if section_key == "see_doctor":
        # '병원을 방문해야 하는 경우' 절인데 진료·응급실 말이 없는 문장('열이 나는 아이를 어디로 데려가야 할지는 … 다릅니다')은
        # 진료 칸 자리를 차지하지 않게 가장 뒤 갈래로 둔다
        return "summary"
    if OBSERVE_WORDS.search(sentence):
        return "observe"
    if ENVIRONMENT_WORDS.search(sentence):
        return "environment"
    if section_key == "course" or COURSE_WORDS.search(sentence):
        return "course"
    if section_key == "prevention":
        return "prevention"
    return "home"


# 기본 가이드(LLM 실패)는 문장을 고를 LLM이 없어 후보를 앞에서부터 쓴다. 후보는 문장 단위로 검수하지 않았으므로
# 약·병원 처치 말이 든 문장과, 한 문장만 떼면 잘못 읽히는 문장을 한 번 더 뺀다. LLM 후보와 챗봇에는 걸지 않는다
# (DROP_WORDS·NOT_GUARDIAN_WORDS와 다른 점).
FALLBACK_DROP_WORDS = (
    "호르몬", "질병조절제", "산소 공급", "인공호흡", "중환자실", "환기관", "거즈", "바르는 약", "먹는 약",
    # 원문이 근거가 불확실하다고 적은 방법 (크루프의 찬 공기, 폐렴의 가래 두드리기)
    "차가운 공기", "논란이 있으나",
    "3세를 넘지",  # 언어치료를 3세 전에 시작하라는 말인데, 더 큰 아이 보호자에게는 '이미 늦었다'로 읽힌다
    "착용 시간을 점차",  # 고관절 보조기: 앞의 '정상이 될 때까지 착용'이 없어 보호자가 스스로 줄여도 된다고 읽힌다
)  # fmt: skip
# 「중이염」(3568)의 집에서 돌보기 절은 환기관 수술 설명이라, 거르면 '중이염이 다시 발생할 수 있는 가능성이 감소한다.'처럼
# 앞뒤가 빠진 문장만 남는다. 「약시」(6279)는 '시력이 좋은 눈을 가려 …'가 무슨 치료인지 없이 나오고, 그 문장만 빼면
# 굴절이상 교정 문장만 남아 가림 치료는 필요 없다고 읽힌다. 「구내염」(5485)은 다른 병(구강 작열감 증후군·수족구병) 절의
# 문장이 섞여 나온다. 「심잡음」(6307)은 종류를 모르는데 '기능적 심잡음은 치료할 필요가 없습니다'가 먼저 나오고, 그
# 문장만 빼면 '예외는 있지만 …'이 남는다. 네 문서의 '집에서 돌보기' 칸은 기본 가이드에 쓰지 않는다
FALLBACK_SKIP_DOCS = (3568, 5485, 6279, 6307)
MAX_FALLBACK = 4

# 코드 없이 병명 글자로 찾을 때(가이드와 챗봇이 같이 쓴다, docs_by_name·allergy_hint_from):
# 그 병이 아니라는 글, 접종 이야기인 조각은 쓰지 않는다 ('구내염 아님', '발열 없음', '폐렴구균 예방접종').
# 병명 글 전체가 아니라 쉼표·괄호로 나눈 조각마다 본다 ('중이염(고막 천공 아님)'은 중이염을 찾는다, #179 리뷰)
# '아닙니다'·'없습니다'·'없대요'도 부정 말이다 (#181 리뷰: '중이염 아닙니다'가 중이염 문서를 찾았다)
NEGATION = r"아님|아니|아닙니|없음|없어요|없습니|없대요|접종|백신|예방"
NOT_THIS_DISEASE = re.compile(NEGATION)
# 병 하나씩 나누는 자리(괄호 밖)와, 쉬운 병명이 아닌 글을 더 잘게 나누는 자리
PIECE_SEPARATORS = ",，;/"
FRAGMENT_SPLIT = re.compile(r"[()\[\]（）,，;/·・]")
# 병을 잇는 말도 쉼표처럼 나눈다: '및'·'그리고'·'&', 띄어 쓰기 전 낱말 끝의 '와'·'과' ('중이염과 발열 없음' → 중이염 / 발열 없음,
# #181 리뷰). 나누면 부정·접종 말이 닿는 범위만 좁아지고 찾는 글자는 같다. 띄어쓰기를 지우기 전에 본다
AND_WORD = re.compile(r"\s*(?:및|그리고|&)\s*|(?<=[가-힣])[와과]\s+")
# '알레르기' 바로 뒤(5글자 안)에 부정·접종 말이 붙을 때만 알레르기가 아니라고 본다 ('알레르기 없음', '알레르기 결막염 아님').
# 조각 안 다른 말의 부정('알레르기 결막염인데 유행성은 아니에요')은 알레르기를 끄지 않는다 (#181 리뷰)
NOT_ALLERGY = re.compile(rf"알레르기[가-힣]{{0,5}}?({NEGATION})")
BY_NAME_STATUS = "질병관리청 원문 인용 (질병분류기호 없이 보호자가 적은 병명으로 찾음, 문장은 고치지 않음)"
BY_SYMPTOM_STATUS = "질병관리청 증상 문서 원문 인용 (병명 없이 보호자가 고른 증상으로 찾음, 문장은 고치지 않음)"


@cache
def _load_kdca(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        logger.warning("질병관리청 원문 파일을 읽지 못했어요: %s", type(e).__name__)
        return {}


def load_prefetched(path: Path = PREFETCHED_PATH) -> dict[str, dict]:
    return _load_kdca(path).get("docs", {})


def picked_symptom_quotes() -> dict[str, list[dict]]:
    return _load_kdca(SYMPTOM_QUOTES_PATH).get("symptoms", {})


def picked_quote_source(symptom: str, item_id: str, text: str) -> str | None:
    """설사와 구토, 열과 발진은 출처가 겹쳐 문서 번호와 고른 문장을 함께 본다."""
    for quote in picked_symptom_quotes().get(symptom, []):
        if item_id.startswith(f"kdca.{quote['sn']}.") and text == quote["text"]:
            return f"KDCA-{quote['sn']}"
    return None


def sentences(text: str) -> list[str]:
    """절 글 → 문장. 문단(줄) 안에서 '다.'·'요.' 뒤에서 나눈다. 글자는 바꾸지 않고 글머리표만 뗀다."""
    out = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*(?:[•·\-*]|\d+[.)])\s*", "", line).strip()
        out += [s.strip() for s in re.split(r"(?<=[다요]\.)\s+", line) if s.strip()]
    return out


def continued_lines(text: str) -> set[str]:
    """앞줄이 쉼표로 끝난 목록 줄의 첫 문장. 앞줄부터 이어진 한 문장의 뒷부분이라 혼자 떼어 놓으면 뜻이 끊긴다
    (수족구병 '탈수가 심해지면 / - 소변량과 횟수가 …줄고, / … / - 피부를 잡아당겼다 놓았을 때 … 증상이 나타납니다.')."""
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    return {s[0] for prev, line in zip(lines, lines[1:], strict=False) if prev.endswith(",") and (s := sentences(line))}


def unsuitable_for_child(sentence: str, age_months: int | None, doc: KdcaDoc | None = None) -> bool:
    """아이 보호자에게 보여 주지 않을 원문 문장. 가이드(keep)와 챗봇 RAG(rag.kdca_passages)가 같은 기준을 쓴다.

    다른 사람·약·시술·술담배·통계 이야기(DROP_WORDS, PROCEDURE, DRINK_SMOKE), 나이에 안 맞는 말, 연결표에서 그 문서에 정한 넣을 말·뺄 말.
    나이를 모르면(None) 영아 말은 두고 청소년 말(렌즈)은 뺀다."""
    if any(w in sentence for w in DROP_WORDS) or PROCEDURE.search(sentence) or DRINK_SMOKE.search(sentence):
        return True
    if age_months is not None and age_months >= 24 and any(w in sentence for w in INFANT_WORDS):
        return True
    if (age_months is None or age_months < 156) and any(w in sentence for w in TEEN_WORDS):
        return True
    if age_months is not None and age_months < 72 and any(w in sentence for w in SCHOOL_AGE_WORDS):
        return True
    if doc and doc.include and not any(w in sentence for w in doc.include):
        return True
    return bool(doc and any(w in sentence for w in doc.exclude))


def keep(sentence: str, age_months: int, doc: KdcaDoc) -> bool:
    if not (MIN_LEN <= len(sentence) <= MAX_LEN) or not sentence.endswith("."):
        return False
    plain = sentence
    for gloss in ENGLISH_GLOSS_KEPT:
        plain = plain.replace(gloss, "")
    if re.search(r"[A-Za-z]{3,}", plain):
        return False  # 영어 의학 용어가 섞인 문장은 보호자에게 어렵다
    if re.search(r"다음(과| 증상| 중|의| 항목)|아래(와|의)", sentence):
        return False  # 원문의 목록·표를 가리키는 문장은 혼자 떼어 놓으면 뜻이 끊긴다
    if DEFINITION.search(sentence) or LEAN_ON_PREV.match(sentence) or TAIL_ONLY.search(sentence):
        return False
    if POINTS_ELSEWHERE.search(sentence):
        return False
    if any(age_months >= int(m) for m in YOUNGER_THAN.findall(sentence)):
        return False
    return not unsuitable_for_child(sentence, age_months, doc)


def _picked_item(doc: KdcaDoc, quote: dict, number: str, age_months: int) -> tuple[str, str, dict] | None:
    if age_months < quote.get("min_months", 0) or unsuitable_for_child(quote["text"], age_months, doc):
        return None
    key = quote["key"]
    return (
        key,
        CATEGORY_TITLES[key],
        {
            "id": f"kdca.{doc.sn}.{number}",
            "text": quote["text"],
            "source": f"KDCA-{doc.sn}",
            "quote": True,
            "category": key,
        },
    )


def doc_items(
    doc: KdcaDoc, raw: dict, age_months: int, excluded: list[dict] | None = None
) -> list[tuple[str, str, dict]]:
    """[(분류 key, 분류 이름, item)]. 같은 문장은 한 번만 (요약문과 본문이 같은 말을 할 때가 많다).

    문장마다 갈래(category_of)를 붙이고, 의료기관의 전문 치료(hospital)는 후보에서 빼 excluded에 남긴다.
    SECTION_ORDER 순서로 MAX_PER_DOC개까지 (갈래마다 개수를 나누면 천식·기저귀피부염의 집안 관리 문장이 밀려나 쓰지 않는다).
    문장을 골라 둔 문서(items, SYMPTOM_QUOTES_PATH)는 나누지 않고 그대로 쓰되, 나이 규칙(min_months·INFANT_WORDS 등)은 똑같이 지킨다.
    """
    if "items" in raw:
        return [
            row for n, i in enumerate(raw["items"], 1) if (row := _picked_item(doc, i, str(n), age_months)) is not None
        ]
    out, seen = [], set()
    for sec in raw.get("sections", []):
        if sec["name"] not in USE_SECTIONS and sec["name"] not in doc.extra_sections:
            continue
        base_key, _ = USE_SECTIONS.get(sec["name"], ("home", "집에서 돌보기"))
        for s in sentences(sec["text"]):
            norm = re.sub(r"\s+", "", s)
            if norm in seen or not keep(s, age_months, doc):
                continue
            seen.add(norm)
            key = category_of(s, base_key)
            if key in RESERVED and PROGNOSIS.search(s) and not SEE_DOCTOR_DO.search(s):
                key = "course"
            item = {"id": f"kdca.{doc.sn}.{len(seen)}", "text": s, "source": f"KDCA-{doc.sn}", "quote": True}
            if key == "hospital":
                if excluded is not None:
                    excluded.append({**item, "category": "hospital"})
                continue
            # 거의 같은 문장은 본문 것을 남긴다 (요약문은 맨 뒤라 상한에 잘리기 쉽다: 폐렴 '물을 많이 마시고 … 휴식')
            if base_key != "summary" and any(_near_same(s, o["text"]) for _, _, o, b in out if b != "summary"):
                continue
            out.append((key, CATEGORY_TITLES[key], {**item, "category": key}, base_key))
    body = [o["text"] for _, _, o, b in out if b != "summary"]
    out = [x for x in out if x[3] != "summary" or not any(_near_same(x[2]["text"], t) for t in body)]
    env = [x for x in out if x[0] == "environment"]
    out = [x for x in out if x[0] != "environment" or x in env[:ENVIRONMENT_MAX]]
    ordered = sorted(out, key=lambda x: SECTION_ORDER.index(x[0]))
    picked = {id(x) for x in _within_limit(ordered)}
    tails = set().union(*(continued_lines(sec["text"]) for sec in raw.get("sections", [])))
    # 상한으로 고른 뒤에 뺀다: 먼저 빼면 빈 자리에 지금까지 상한에 밀려 있던 문장(구내염 '천연 알로에나 꿀이 사용되기도')이 새로 올라온다
    # 진료·관찰 칸은 빼지 않는다 (안전 정보)
    return [
        x[:3]
        for x in ordered
        if id(x) in picked and (x[0] in RESERVED or (x[2]["text"] not in tails and _for_guardian(x[2]["text"])))
    ]


def _within_limit(ordered: list[tuple]) -> list[tuple]:
    """문서당 상한(MAX_PER_DOC)까지 고른다. 진료·관찰 칸 자리를 먼저 두고, 환경 관리 문장이 하나도 없으면 하나를 더한다."""
    reserved = [x for x in ordered if x[0] in RESERVED and x[3] != "summary"][:RESERVED_MAX]
    rest = [x for x in ordered if x not in reserved][: MAX_PER_DOC - len(reserved)]
    if not any(x[0] == "environment" for x in rest):
        rest += [x for x in ordered if x[0] == "environment" and ENVIRONMENT_DO.search(x[2]["text"])][:1]
    return reserved + rest


def _for_guardian(sentence: str) -> bool:
    return not any(w in sentence for w in NOT_GUARDIAN_WORDS) and not DOSE_SENTENCE.search(sentence)


def _near_same(a: str, b: str) -> bool:
    """두 글자 묶음이 짧은 문장의 NEAR_SAME 이상 겹치면 같은 말 (view._similar와 같은 방식, 숫자가 다르면 다른 말)."""
    a, b = (re.sub(r"[^0-9가-힣]", "", t) for t in (a, b))
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    short, long_ = sorted((a, b), key=len)
    pairs = {short[i : i + 2] for i in range(len(short) - 1)}
    other = {long_[i : i + 2] for i in range(len(long_) - 1)}
    return bool(pairs) and len(pairs & other) / len(pairs) >= NEAR_SAME


def _name_position(sn: int, text: str, prefetched: dict[str, dict]) -> int:
    """병명 글에서 그 문서를 가리키는 말이 처음 나온 자리 (여러 병이면 보호자가 적은 순서로 둔다)."""
    title = re.sub(r"\(.*?\)", "", prefetched.get(str(sn), {}).get("title") or "").replace(" ", "")
    words = [title, *(w.replace(" ", "") for w, s in DIAGNOSIS_WORDS.items() if s == sn)]
    hits = [text.find(w) for w in words if w and w in text]
    return min(hits) if hits else len(text)


def _split_outside_brackets(text: str) -> list[str]:
    """괄호 밖의 쉼표·세미콜론·빗금에서 나눈다 ('굴절이상(근시,원시,난시),수두' → 2개)."""
    pieces, buf, depth = [], [], 0
    for ch in text:
        if ch in "([（":
            depth += 1
        elif ch in ")]）":
            depth = max(depth - 1, 0)
        if ch in PIECE_SEPARATORS and depth == 0:
            pieces.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    pieces.append("".join(buf))
    return [p for p in pieces if p]


def _fever_disease(codes: list[str], docs: list[KdcaDoc]) -> bool:
    """쉬운 병명으로 찾은 병이 열이 날 수 있는 병인지. 그렇다면(none이어도) '열'은 그 병의 증상으로 본다.

    문서가 있으면 문서로(변비 5722·사마귀 6537처럼 FEVERLESS_DOCS만이면 아님), 없으면 FEVERLESS_EASY_CODES로 본다."""
    if docs:
        return any(d.sn not in FEVERLESS_DOCS for d in docs)
    return not all(code in FEVERLESS_EASY_CODES for code in codes)


def _easy_name_codes() -> dict[str, list[str]]:
    """쉬운 병명(띄어쓰기 뺀 글) → 그 이름을 쓰는 코드들 ('독감(인플루엔자)' → J10, J11)."""
    out: dict[str, list[str]] = {}
    for code, name in (load_easy_names() or {}).items():
        out.setdefault(name.replace(" ", ""), []).append(code)
    return out


def allergy_hint_from(diagnosis: str | None) -> bool:
    """보호자가 적은 병명에 알레르기라고 적었는가 (연결표 when의 allergy_hint). 쉼표·괄호로 나눈 조각 중 부정·접종 조각
    ('알레르기 없음', '알레르기 아님')은 보지 않는다. 가이드와 챗봇이 코드로 찾을 때도 병명으로 찾을 때도 같이 쓴다
    (#181 리뷰: '유행각결막염, 알레르기 없음'이 5270을 빼고, 'H10 + 결막염, 알레르기 없음'이 알레르기결막염 문서를 받았다)."""
    text = _name_text(diagnosis)
    return any("알레르기" in f and not NOT_ALLERGY.search(f) for f in FRAGMENT_SPLIT.split(text))


def _name_text(diagnosis: str | None) -> str:
    """병명 글 → 띄어쓰기를 지운 글. 병을 잇는 말('및'·'그리고'·'&'·'와'·'과')은 쉼표로 바꿔 병을 나눈다."""
    return AND_WORD.sub(",", normalize_diagnosis(diagnosis)).replace(" ", "")


def _negated_after_bracket(piece: str) -> bool:
    """닫는 괄호 바로 뒤의 부정 말('감기(급성 비인두염) 아님')은 괄호 앞 병명까지 부정한다. 괄호 안 부정은 그 조각만."""
    after = re.search(r"[)\]）]([^(\[（)\]）,，;/·・]*)$", piece)
    return bool(after and NOT_THIS_DISEASE.search(after.group(1).replace(" ", "")))


def diagnosis_pieces(diagnosis: str | None) -> list[str]:
    """병명 글 → 괄호 밖 쉼표·'및'·'와/과'로 나눈 병 단위 조각 (띄어쓰기·괄호는 그대로)."""
    return _split_outside_brackets(AND_WORD.sub(",", normalize_diagnosis(diagnosis)))


def affirmed_fragments(diagnosis: str | None, *, skip_vaccination: bool = False) -> list[str]:
    """쉬운 병명은 통째로 두고, 나머지는 부정·접종 표현을 뺀 조각을 적은 순서대로 돌려준다."""
    if not diagnosis:
        return []
    easy = _easy_name_codes()
    parts = []
    for piece in diagnosis_pieces(diagnosis):
        if piece.replace(" ", "") in easy:
            parts.append(piece)
            continue
        if _negated_after_bracket(piece):
            continue
        # '충치(없음)'은 앞 병명의 부정이지만 '중이염(고막 천공 없음)'은 중이염을 남긴다.
        piece = re.sub(rf"[(\[（](?=\s*(?:{NEGATION})\s*[)\]）])", " ", piece)
        for frag in FRAGMENT_SPLIT.split(piece):
            name = frag.replace(" ", "")
            if not name:
                continue
            if name in easy or not NOT_THIS_DISEASE.search(name):
                parts.append(frag)
                continue
            # 문서를 찾을 때는 '예방접종 후 발열'에서 발열만 남지 않도록 접종 조각 전체를 뺀다.
            if skip_vaccination and ("접종" in name or "백신" in name):
                continue
            # '충치 통증 없음'은 통증만 없다는 말이라 충치는 남긴다 (#233 리뷰)
            kept = _without_negated_words(frag)
            if kept:
                parts.append(kept)
    return parts


# 병명과 부정 말 사이에 끼는 말. 이 말 앞의 병명이 부정된다
HEDGE_WORDS = ("의심", "소견", "가능성", "진단")


def _without_negated_words(frag: str) -> str:
    """부정 말이 든 낱말과 그 바로 앞 낱말만 뺀 글 ('충치 통증 없음' → '충치', '중이염 아님' → '').

    그 사이의 '의심'·'소견' 같은 말은 건너뛰고 그 앞 낱말을 뺀다. '중이염 의심 아님'·'중이염 아닌 감기'처럼 병명을 부정한 말은
    대부분 그 전에 normalize_diagnosis가 뺀다. 띄어쓰기가 없으면 낱말을 나눌 수 없어 조각 전체가 빠진다."""
    words = frag.split()
    drop: set[int] = set()
    for i, word in enumerate(words):
        if NOT_THIS_DISEASE.search(word):
            k = i - 1
            while k >= 0 and words[k].startswith(HEDGE_WORDS):
                k -= 1
            drop.update(range(max(k, 0), i + 1))
            # '알레르기 비염 아님'은 알레르기도 부정한다(NOT_ALLERGY). '알레르기'만 남으면 5806 「알레르기」 문서가 붙는다
            drop.update(j for j in range(i) if "알레르기" in words[j] and NOT_ALLERGY.search("".join(words[j : i + 1])))
    return " ".join(w for i, w in enumerate(words) if i not in drop)


def is_epiglottitis(diagnosis: str | None, codes: list[str]) -> bool:
    """급성 후두개염인가 (처방 기호 J051이나 부정하지 않은 병명)."""
    return any(normalize_code(c).startswith("J051") for c in codes) or any(
        "후두개염" in f.replace(" ", "") for f in affirmed_fragments(diagnosis)
    )


# '발목', '손목', '팔목'은 목이 아니고 '손등', '발등'은 등이 아니다. '목과 발열'의 '발'은 부위가 아니다.
# '대퇴 경부'는 넓적다리뼈의 목이라 뺀다
NECK = r"(?<![발손팔])(목|경추|(?<!퇴)경부)"
# 압박, 올려 두기 문장이 맞지 않는 부위 (전용 문서가 없다)
NOT_LIMB = (
    r"(?<![발손팔])(목|경추|(?<!퇴)경부|어깨|견부|견관절|견갑대|견갑부|견쇄|흉쇄|악관절|턱관절|턱|흉추|흉부|등쪽|등)"
)
NECK_CODES = ("S134", "S136")
NOT_LIMB_CODES = (*NECK_CODES, "S034", "S233", "S434", "S435", "S436", "S437")
# 「염좌」(5441) '대상별 맞춤 정보' 절은 부위마다 글이 달라 목 염좌에만 쓰고, 아래 말이 든 문장을 고른다
SITE_SECTION = "대상별 맞춤 정보"
NECK_SENTENCE_WORDS = ("간헐적인 얼음", "도수 치료")
# 영어 병기가 있어도 쓰는 원문 말 (원문은 고치지 않는다)
ENGLISH_GLOSS_KEPT = ("(cervical collar)",)
AFFIRMED_SPRAIN = re.compile(rf"염좌(?![(\[（]?(?:{NEGATION}))")


# 부위 말 바로 뒤의 '등'은 '그 밖에'이거나 바깥면('발목 등쪽')이라 등 부위가 아니다. 띄어쓰기를 없앤 글에서 지운다
DEUNG_AFTER_PART = re.compile(
    r"((?:발목|손목|팔목|무릎|팔꿈치|손가락|발가락|다리|허리|어깨|목|턱)(?:관절|부위|인대|부)?)"
    r"(?:등쪽의?|등의?)(?=(?:다발성)?염좌)"
)


def _joined_words(text: str) -> str:
    return DEUNG_AFTER_PART.sub(r"\1", text.replace(" ", ""))


def _sprain_at(site: str, prefixes: tuple[str, ...], diagnosis: str | None, codes: list[str]) -> bool:
    """처방 기호나 부정하지 않은 병명이 그 부위의 염좌인가."""
    if any(normalize_code(c).startswith(prefixes) for c in codes):
        return True
    direct = re.compile(site + r"(부위|부|뼈|인대|관절|근육|의)*염좌")
    if any(direct.search(_joined_words(f)) for f in affirmed_fragments(diagnosis)):
        return True
    # '목과 발목 염좌'처럼 잇는 말이 있으면 같은 구간 안에서만 염좌를 찾는다.
    joined = re.compile(
        site
        + r"(부위|부)?(의)?(관절및인대|긴장및염좌)|"
        + site
        + r"(과|와|및|/|·|・)(발목|손목|팔목|무릎|허리|요부|어깨|등|팔꿈치|턱|발(?!열|진|작)|손|팔)"
    )
    segments = [_joined_words(s) for s in re.split(r"[,，;]", normalize_diagnosis(diagnosis))]
    return any(joined.search(s) and AFFIRMED_SPRAIN.search(s) for s in segments)


def is_neck_sprain(diagnosis: str | None, codes: list[str]) -> bool:
    return _sprain_at(NECK, NECK_CODES, diagnosis, codes)


def excluded_doc_sns(diagnosis: str | None, codes: list[str]) -> set[int]:
    """이 처방에 쓰지 않을 문서. 가이드와 챗봇이 문서를 다 고른 뒤 한 번만 거른다.

    후두개염은 감기(5423)와 크루프(5727) 문서를 뺀다."""
    return {5423, 5727} if is_epiglottitis(diagnosis, codes) else set()


def without_limb_care(doc: KdcaDoc, diagnosis: str | None, codes: list[str]) -> KdcaDoc:
    """목, 어깨, 턱, 등, 흉추 염좌면 염좌 문서(5441)에서 안정, 얼음, 온열 금지 문장만 쓴다. 가이드와 챗봇이 같이 쓴다.

    압박, 올려 두기 문장은 팔다리용인데 어느 부위 것인지 적혀 있지 않아, 다른 부위를 함께 삐었어도 뺀다.
    목 염좌면 '대상별 맞춤 정보' 절의 경부(목) 염좌 두 문장을 더한다."""
    if doc.sn != 5441 or not _sprain_at(NOT_LIMB, NOT_LIMB_CODES, diagnosis, codes):
        return doc
    # '압박'을 뺄 말에도 두는 것은 요약문의 'PRICE 요법(…, 압박, 올림)' 문장에도 '얼음'이 있어서다
    neck = is_neck_sprain(diagnosis, codes)
    return replace(
        doc,
        include=("얼음", "온열", "안정기간", *(NECK_SENTENCE_WORDS if neck else ())),
        exclude=(*doc.exclude, "압박"),
        extra_sections=(SITE_SECTION,) if neck else (),
    )


def docs_by_name(
    diagnosis: str | None,
    age_years: int | None,
    allergy_hint: bool,
    prefetched: dict[str, dict],
    age_months: int | None = None,
) -> list[KdcaDoc]:
    """질병분류기호가 없는 처방: 보호자가 적은 병명 → 쓸 문서 (적은 순서).

    affirmed_fragments로 부정한 낱말과 접종 조각을 뺀 뒤 각 조각의 띄어쓰기를 지운다 ('중이염 아니고 감기' → '감기').
    쉬운 병명은 그 코드로만 찾는다(docs_for). 연결표에서 none으로 정한 병(K52 '위장염(비감염성)')은 문서가 없다.
    나머지 조각은 다른 병 낱말을 지운 뒤 병명 글자로 찾는다(docs_from_text → docs_for_sns)."""
    text = _name_text(diagnosis)
    if not text:
        return []
    easy = _easy_name_codes()
    code_hits: list[tuple[int, list[KdcaDoc]]] = []  # (글자 찾기 글에서의 자리, 그 코드로 찾은 문서)
    fever_disease = False  # 쉬운 병명으로 찾은 병 중 열이 날 수 있는 병이 있다
    parts: list[str] = []
    fragments = affirmed_fragments(diagnosis, skip_vaccination=True)
    for fragment in fragments:
        name = fragment.replace(" ", "")
        if name in easy:
            at = len("|".join(parts))
            docs = docs_for(easy[name], age_years, allergy_hint, age_months=age_months)
            code_hits.append((at, docs))
            fever_disease = fever_disease or _fever_disease(easy[name], docs)
            continue
        parts.append(drop_other_disease_words(fragment))
    search = "|".join(parts)
    found = docs_from_text(search, prefetched, other_disease=fever_disease)
    text_hits = [(_name_position(sn, search, prefetched), sn) for sn in found]
    by_sn: dict[int, KdcaDoc] = {}
    for _, hit in sorted([*code_hits, *text_hits], key=lambda x: x[0]):
        docs = (
            hit
            if isinstance(hit, list)
            else docs_for_sns([hit], age_years, allergy_hint, text="|".join(fragments), age_months=age_months)
        )
        for doc in docs:
            # 허리와 발목을 함께 적으면 처음 나온 문서 자리에 팔다리 문장도 담은 넓은 줄을 둔다.
            prev = by_sn.get(doc.sn)
            if prev is None or (prev.code in NARROW_ROW_WORDS and doc.code not in NARROW_ROW_WORDS):
                by_sn[doc.sn] = doc
    return list(by_sn.values())


def kdca_home_care_template(
    prescription: dict, age_months: int, prefetched: dict[str, dict] | None = None
) -> dict | None:
    """처방 질병분류기호로 원문 생활 안내 후보를 만든다. 쓸 문서·문장이 없으면 None.

    코드가 하나도 없을 때만(약봉투, OCR이 코드를 못 읽은 처방) 보호자가 적은 병명으로 찾는다. 코드가 있으면 연결이 없거나
    none이어도 병명으로 덮지 않는다(none은 사람이 정한 값)."""
    codes = [c.strip() for c in str(prescription.get("diagnosis_extracted") or "").split(",") if c.strip()]
    diagnosis = prescription.get("diagnosis_user_input") or ""
    if not codes and not diagnosis.strip():
        return None
    allergy_hint = allergy_hint_from(diagnosis)
    prefetched = load_prefetched() if prefetched is None else prefetched
    docs = (
        docs_for(codes, age_months // 12, allergy_hint, age_months=age_months)
        if codes
        else docs_by_name(diagnosis, age_months // 12, allergy_hint, prefetched, age_months=age_months)
    )
    excluded = excluded_doc_sns(diagnosis, codes)
    return _template_from_docs(
        [without_limb_care(doc, diagnosis, codes) for doc in docs if doc.sn not in excluded],
        age_months,
        prefetched,
        "질병관리청 원문 인용 (문장은 고치지 않음, 연결표 검수 완료)" if codes else BY_NAME_STATUS,
    )


def kdca_symptom_template(
    symptoms: list[str] | None, age_months: int, prefetched: dict[str, dict] | None = None
) -> dict | None:
    """병명도 확인한 질병분류기호도 없을 때 증상 문서(열, 설사, 변비)와 증상별로 고른 원문(구토, 발진)을 인용한다.

    증상으로 병을 짐작하지 않으므로 병별 문서는 붙이지 않는다. 쓸 문장이 없으면 None."""
    sns = [SYMPTOM_DOCS[s] for s in symptoms or [] if s in SYMPTOM_DOCS]
    picked = [s for s in symptoms or [] if s in picked_symptom_quotes()]
    if not sns and not picked:
        return None
    prefetched = load_prefetched() if prefetched is None else prefetched
    quotes = load_prefetched(SYMPTOM_QUOTES_PATH)
    docs: list[KdcaDoc] = []
    for sn in dict.fromkeys(sns):
        docs += (
            [KdcaDoc("", sn, "symptom")]
            if str(sn) in quotes
            else docs_for_sns([sn], age_months // 12, age_months=age_months)
        )
    prefetched = {**prefetched, **quotes}
    return _template_from_docs(docs, age_months, prefetched, BY_SYMPTOM_STATUS, picked=picked)


def _source(sn: int, raw: dict) -> dict:
    return {
        "title": f"질병관리청 국가건강정보포털 「{raw.get('title') or sn}」 (공공누리 제4유형, 원문 인용)",
        "url": KDCA_VIEW_URL.format(sn=sn),
    }


def _add_symptom_quotes(
    picked: list[str], age_months: int, prefetched: dict[str, dict], sections: dict[str, dict], sources: dict[str, dict]
) -> None:
    """기존 문서의 문장 뒤에 증상별로 고른 문장만 붙인다. 같은 원문은 한 번만 둔다."""
    seen = {i["text"] for section in sections.values() for i in section["items"]}
    number = 0
    for symptom, quotes in picked_symptom_quotes().items():
        for quote in quotes:
            # 고르지 않은 증상의 문장도 세어, 어떤 버튼을 골라도 같은 문장은 같은 번호다. 문서 문장 번호(숫자)와 겹치지 않게 p를 붙인다
            number += 1
            sn = quote["sn"]
            raw = prefetched.get(str(sn))
            if symptom not in picked or not raw or quote["text"] in seen:
                continue
            row = _picked_item(KdcaDoc("", sn, "symptom"), quote, f"p{number}", age_months)
            if row is None:
                continue
            key, title, item = row
            sections.setdefault(key, {"key": key, "title": title, "items": []})["items"].append(item)
            sources.setdefault(item["source"], _source(sn, raw))
            seen.add(item["text"])


def fallback_template(template: dict | None) -> dict | None:
    """기본 가이드(LLM 실패)에 쓸 원문. 남길 것이 없으면 None.

    - 진료/관찰 칸(RESERVED): LLM 가이드처럼 모두 넣는다. 문서당 개수는 후보 단계에서 이미 정해졌다.
    - '집에서 돌보기' 칸: 약/병원 처치 문장과 FALLBACK_SKIP_DOCS 문서를 뺀 MAX_FALLBACK개. 문서마다 앞 문장부터 번갈아
      골라 함께 고른 증상의 문서가 빠지지 않게 하고, 보여 주는 순서는 원문 순서 그대로 둔다 (한 문서의 문장은 섞지 않는다).
    - 그 밖의 칸은 넣지 않는다."""
    skipped = {f"KDCA-{sn}" for sn in FALLBACK_SKIP_DOCS}
    sections = []
    for section in (template or {}).get("sections", []):
        if section["key"] in RESERVED:
            sections.append(section)
        elif section["key"] == "home":
            picked = [
                i
                for i in section["items"]
                if i["source"] not in skipped and not any(w in i["text"] for w in FALLBACK_DROP_WORDS)
            ]
            seen: Counter[str] = Counter()
            turns = []  # (그 문서의 몇 번째 문장인지, 원래 위치)
            for at, i in enumerate(picked):
                turns.append((seen[i["source"]], at))
                seen[i["source"]] += 1
            chosen = {at for _, at in sorted(turns)[:MAX_FALLBACK]}
            # 목 염좌 전용 두 문장은 상한에 밀려나지 않게 한다
            chosen |= {
                at
                for at, i in enumerate(picked)
                if i["source"] == "KDCA-5441" and any(w in i["text"] for w in NECK_SENTENCE_WORDS)
            }
            items = [picked[at] for at in sorted(chosen)]
            if items:
                sections.append({**section, "items": items})
    if not sections:
        return None
    used = {i["source"] for section in sections for i in section["items"]}
    sources = {k: v for k, v in template["sources"].items() if k in used}
    return {**template, "template_id": _template_id(sources), "sections": sections, "sources": sources}


def _template_id(sources: dict[str, dict]) -> str:
    return "KDCA-" + "-".join(s.removeprefix("KDCA-") for s in sources)


def _template_from_docs(
    docs: list[KdcaDoc],
    age_months: int,
    prefetched: dict[str, dict],
    review_status: str,
    *,
    picked: list[str] | None = None,
) -> dict | None:
    """문서 목록 → 생활 안내 템플릿 (칸 순서대로, 문장은 고치지 않음). 쓸 문장이 없으면 None.

    일반 생활 안내는 앞 문서부터 합쳐 MAX_TOTAL개까지. 진료·관찰 문장(RESERVED)은 문서마다 doc_items가 확보한 것을 모두 넣는다
    (수두+발열이면 앞 문서가 상한을 거의 채워 발열 문서의 탈수 진료 문장이 잘렸다, #243 리뷰)."""
    sections: dict[str, dict] = {}
    sources: dict[str, dict] = {}
    excluded: list[dict] = []
    general = 0  # 지금까지 넣은 일반 생활 안내 수
    for doc in docs:
        raw = prefetched.get(str(doc.sn))
        if not raw:
            continue
        used = False
        for key, title, item in doc_items(doc, raw, age_months, excluded):
            if key not in RESERVED:
                if general >= MAX_TOTAL:
                    continue
                general += 1
            used = True
            # 회복 과정 칸에는 generator가 '보통의 경우라 아이에 따라 다를 수 있어요' 문장을 붙인다 (course_note)
            section = {"key": key, "title": title, "items": [], **({"course_note": True} if key == "course" else {})}
            sections.setdefault(key, section)["items"].append(item)
        if used:
            sources[f"KDCA-{doc.sn}"] = _source(doc.sn, raw)
    if picked:
        _add_symptom_quotes(picked, age_months, prefetched, sections, sources)
    if not sections:
        return None
    return {
        "template_id": _template_id(sources),
        "review_status": review_status,
        "sections": sorted(sections.values(), key=lambda s: SECTION_ORDER.index(s["key"])),
        "sources": sources,
        # 의료기관의 전문 치료라 후보에서 뺀 원문 문장 (화면에는 안 나오고 검토용으로만 남긴다)
        "excluded_hospital": excluded,
    }
