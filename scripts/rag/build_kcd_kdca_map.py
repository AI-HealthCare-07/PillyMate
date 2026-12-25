"""질병분류기호(KCD) → 질병관리청 국가건강정보포털 문서 연결표의 판정 초안 만들기.

    uv run --no-sync --env-file .env python scripts/rag/build_kcd_kdca_map.py --out /tmp/kcd_kdca_review.md
    ... --codes J20,J21          # 이 코드만 (기본: 쉬운 병명 표 app/data/kcd_easy_names.json의 코드)
    ... --write-map              # 연결표에 없는 코드를 status "todo"로 넣는다 (있는 줄은 건드리지 않음)
    ... --compare                # 연결표에 이미 done인 코드와 초안을 나란히 본다 (연결표는 쓰지 않음)
    ... --cache /tmp/kdca.json   # 받은 문서 본문을 저장해 두고 다시 쓴다 (처음 한 번 수 분 걸림)

    새로 연결할 코드는 소아 다빈도 순위표(app/data/pediatric_disease_ranking_2025.csv)에서 연결표에 아직 없는
    코드를 골라 --codes로 넣는다. --env-file .env는 질병관리청 건강정보 API 키를 읽을 때만 필요하다.

흐름
  1) 코드마다 공식 질병명: 심평원 상병마스터(app/data/kcd_master.csv)의 대표 병명. 그 코드가 없으면 위 코드 이름
     ('S8000' → 'S800 무릎의 타박상', 검수 시트 제목에 '(S800 이름)'). 심평원 질병정보 API는 쓰지 않는다
     (official_name_with_source)
  2) 국가건강정보포털 공개 목록(673개) 문서 본문을 질병관리청 건강정보 API(키가 없으면 공개 웹 페이지)로 받는다
  3) 후보: 제목에 공식 병명·쉬운 병명의 낱말이 든 문서 + 요약문·정의·개요에 그 병을 설명하는 문장('변비는 …')이 있는 문서
     + 붙여 쓴 공식 병명('보통여드름'·'칸디다구내염')과 끝 낱말(머리말)이 같은 제목의 문서 (compound_head)
  4) 검수 질문 4개를 공식 자료로 답해 판정 초안을 만든다 (judge). 답마다 근거가 된 원문을 검수 시트에 적는다
     ① 같은 병인가: 문서 제목(괄호 속 다른 이름 포함)에 병명이 한 낱말로 있는가, 없으면 요약문·정의·개요에
        그 병명으로 시작하는 문장('부비동염은 …')이 있는가
        ('수두증'의 '수두'처럼 더 긴 낱말의 일부, '지루 피부염'의 '지루'처럼 병명에 없는 꾸밈말이 붙으면 다른 병.
         문서 제목은 만성인데 공식 병명은 아니면 다른 병)
        붙여 쓴 병명은 머리말로 본다: 제목이 머리말 그대로면(보통여드름 → 「여드름」) 그 병 문서, 원문이
        꾸밈말을 종류로 들면(칸디다구내염 → 「구내염」의 '구강 칸디다증') 그 종류 문장만, 아니면 다른 병
        (아토피결막염 → 「유행각결막염」)
     ② 아이에게 맞는가: 제목의 '(성인)'·'(소아)', 같은 병의 소아 문서가 따로 있는가,
        요약문·정의·개요·대상별 맞춤 정보·역학 및 통계의 아이 언급 ('원인' 목록 속 '유아'는 세지 않는다)
        아이 언급이 없어도 소아 다빈도 순위표에 0~9세 환자가 MIN_CHILD_PATIENTS명 이상이면 '문장 검토'로 넘긴다 (12-21).
        뇌전증·화상처럼 아이도 걸리는 병의 일반 문서를 다 버리지 않으려는 것이다. 대신 사람이 만 1·5·12세에
        나갈 문장을 하나씩 보고 성인 이야기(술·시술·임신 등)는 focus.exclude로 뺀다. 같은 병의 소아 문서가
        있으면 그 문서를 쓴다 (12-11에는 아이 언급이 없으면 버렸다: K29 위염의 PPI·술 문장)
     ③ 집에서 할 일이 있는가: 가이드와 같은 거르기(kdca_home_care.doc_items)로 만 1·5·12세에 나갈 문장 수.
        이 나이들은 문장을 보려고 정한 예시 나이다 (그 나이에 맞는다는 근거가 아니다. 나이 근거는 ②)
     ④ 범위·나이: 제목에 다른 병이 같이 있으면 broader(그 병 문장만). 병명이 제목 괄호·본문에만 있고
        원문에 'N개월~M세 어린이에게 주로' 같은 말이 있으면 conditional(만 M세 이하)
  → 사람은 판정을 새로 하지 않는다. 검수 시트의 근거가 판정과 맞는지 확인하고 연결표의 status를 done으로 바꾼다.
    판정을 고쳤으면 고친 값과 이유를 docs/drug-data/references/2026-12-02_질병관리청_문서연결표_검수_JR1121-oss.md에 적는다.
    알레르기 단서처럼 원문에서 나오지 않는 조건(H10 결막염)은 초안이 만들지 못한다. 사람이 고친다.

가이드·챗봇은 status가 done인 줄만 쓴다 (kdca_doc_map.load_map). todo 줄은 화면에 나가지 않는다.
키는 로그·오류 문장에 남기지 않는다.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prefetch_kdca_docs import fetch  # noqa: E402

from app.services.diagnosis_code_names import load_easy_names  # noqa: E402
from app.services.guide.kdca_doc_map import MAP_PATH, KdcaDoc  # noqa: E402
from app.services.guide.kdca_home_care import KDCA_VIEW_URL, doc_items, sentences  # noqa: E402
from app.services.kcd_master import find_name, load_master, normalize_code  # noqa: E402

KDCA_LIST_URL = "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoMain.do"
# 후보를 고를 때 무시하는 낱말 (어느 병명에나 붙어서 후보를 흐린다)
STOP_WORDS = {"급성", "만성", "기타", "상세불명", "상세불명의", "및", "또는", "의", "성", "감염", "질환", "병"}
# 어느 병에나 붙는 머리말. 혼자서는 병명이 아니다: '눈꺼풀의 기타 염증'을 '염증'으로 찾으면 「질염」 개요의
# '염증은 …' 문장이 같은 병의 근거가 된다 (12-11 소아 다빈도 83개 초안에서 확인). 붙여 쓴 전체('눈꺼풀의기타염증')는 그대로 쓴다.
GENERIC_HEADS = {"장애", "손상", "염증", "증상", "징후", "통증", "병변", "병태", "이상", "피부", "질병", "감염증"}
MAX_CANDIDATES = 8
MAX_BODY_CANDIDATES = 4

NAME_SECTIONS = ("요약문", "정의", "개요")  # ① 병명이 본문에 있는지, ④ 나이 문장을 찾는 절
# ② 아이 언급을 찾는 절: 문서가 누구 이야기인지 말하는 곳. '원인' 목록 속 '유아의 항문폐쇄증' 같은 말은 세지 않는다
CHILD_SECTIONS = (*NAME_SECTIONS, "대상별 맞춤 정보", "역학 및 통계")
# 제목에 병명과 같이 있어도 다른 병을 뜻하지 않는 말 ('소아 발열 대처법')
NEUTRAL_TITLE_WORDS = ("대처법",)
# ② 아이 언급 낱말. 서비스 대상이 만 19세 미만이라 청소년·사춘기도 센다 (#165 리뷰).
# '아이'·'아기'는 홀로 쓰인 낱말만 센다: '아이스크림'(「시린이」)·'아이젠멩거'(「심실중격결손증」)는 아이 언급이 아니다.
# 띄어 쓰지 않은 '우리아이'와 '아이였을'·'아이일'·'아기용'도 센다. 붙는 말을 목록으로 정해서 목록 밖의 말은 놓칠 수 있다
# (형태소 분석기 Kiwi로 바꾸는 것은 서비스에서도 낱말 나누기가 필요해질 때 함께 본다).
# 산모 사례 속 '아기'처럼 문맥으로만 가릴 수 있는 것은 판정 시트에서 사람이 본다
CHILD_WORD = re.compile(
    r"소아|어린이|어린아이|영유아|영아|유아|신생아|아동|청소년|사춘기"
    r"|(?:(?<![가-힣])|(?<=우리))(?:아이|아기)(?:들)?(?=$|[^가-힣]|[은는이가을를의와과도로에께랑처마한만보였일용])"
)
CHILD_MARKERS = ("소아", "어린이", "영유아", "영아", "유아")  # 제목에 있으면 소아 문서
ADULT_MARKERS = ("성인",)
# 병명 바로 뒤에 붙어도 같은 낱말로 보는 조사 ('수두와', '중이염은'). 다른 글자가 붙으면 다른 낱말 ('수두증')
PARTICLES = "은는이가을를의와과도로에"
# 'N개월~M세 (사이) 어린이에게 주로 발생', 'M세 이하 소아에게 흔하다' → M
AGE_RANGE = re.compile(
    r"(?:\d+\s*(?:개월|세)?\s*[~∼-]\s*)?(\d+)\s*세\s*(?:이하|미만|사이)?\s*(?:의\s*)?(?:어린이|소아|아이|영유아)[^.]{0,15}(?:주로|흔)"
)
CHILD_MAX_AGE = 12  # 이보다 큰 나이 조건은 아이 모두에게 맞으니 조건으로 두지 않는다
CHECK_AGE_MONTHS = (12, 60, 144)  # ③ 나갈 문장은 만 1·5·12세에 나가는 것을 모두 본다
RANKING_PATH = ROOT / "app/data/pediatric_disease_ranking_2025.csv"
# ② 아이 언급이 없는 문서를 '문장 검토'로 넘길 0~9세 환자 수. 1명만 있어도 넘기면 순위표 1,599개 중 1,467개가 통과해
# 고혈압(I10 252명)·전립선염(N41 51명)도 걸러지지 않는다 (#237 리뷰). 이 수면 255개다
MIN_CHILD_PATIENTS = 5000


# ── 공식 자료 받기 ─────────────────────────────────────────────


def codes_from_table() -> dict[str, str]:
    """쉬운 병명 표의 {코드: 쉬운 병명} (app/data/kcd_easy_names.json). 프론트 표는 서버로 옮겨 지웠다.

    표를 못 읽으면 멈춘다 (빈 표로 문서 673개를 받고 빈 시트를 쓰지 않게).
    """
    table = load_easy_names()
    if not table:
        sys.exit("쉬운 병명 표(app/data/kcd_easy_names.json)를 읽지 못했어요.")
    return table


def official_name_with_source(code: str) -> tuple[str | None, str | None]:
    """(상병마스터 공식 병명, 그 이름을 가져온 코드). 그 코드가 없으면 위 코드 이름 ('S8000' → ('무릎의 타박상', 'S800')).
    자기 코드도 위 코드도 없으면 (None, None).

    전에는 상병마스터에 없는 코드를 심평원 질병정보 API로 물었다. 소아 다빈도 순위표·연결표·쉬운 병명 표의
    코드가 모두 상병마스터에 있어 API를 뺐다."""
    master = load_master()
    _, name_code = find_name(normalize_code(code), master)
    return (master[name_code].name_ko, name_code) if name_code else (None, None)


def official_name(code: str) -> str | None:
    """상병마스터(app/data/kcd_master.csv)의 공식 병명. 그 코드가 없으면 위 코드 이름 ('S8000' → 'S800')."""
    return official_name_with_source(code)[0]


def name_source_tag(code: str, name_from: str | None) -> str:
    """위 코드 이름을 빌려 왔으면 ' (S800 이름)'. 자기 코드 이름이거나 출처를 모르면(None·빈 문자열) ''.

    검수 시트 제목이 'S8000 무릎의 타박상'으로만 나오면 S8000의 공식명처럼 보여서 적는다 (#178 리뷰).
    병명 문자열(official)에는 붙이지 않는다: 후보 고르기·판정이 그 글자를 쓴다."""
    if not name_from or name_from == normalize_code(code):
        return ""
    return f" ({name_from} 이름)"


def kdca_documents(client: httpx.Client) -> dict[int, str]:
    """국가건강정보포털 건강정보 전체 목록 {문서 번호: 제목}. 쪽마다 새 문서가 없으면 멈춘다."""
    docs: dict[int, str] = {}
    for page in range(1, 30):
        html = client.post(KDCA_LIST_URL, data={"searchTy": "H", "pageIndex": page}).text
        found = re.findall(r"fn_goView\('(\d+)','([^']*)'\)", html)
        new = {int(sn): title.strip() for sn, title in found if int(sn) not in docs}
        if not new:
            break
        docs.update(new)
        time.sleep(0.3)
    return docs


def fetch_bodies(client: httpx.Client, sns: list[int], cache: dict[str, dict]) -> dict[str, dict]:
    """{문서 번호: {title, sections}}. 받는 법은 prefetch_kdca_docs.fetch와 같다 (API 키가 있으면 API)."""
    for sn in sns:
        if str(sn) in cache:
            continue
        try:
            title, sections, _ = fetch(client, sn)
        except (
            httpx.HTTPError,
            RuntimeError,
            ET.ParseError,
        ) as e:  # 오류 문장에 TOKEN이 든 주소가 있어 그대로 찍지 않는다
            print(f"{sn}: 본문 받기 실패 ({type(e).__name__})", file=sys.stderr)
            continue
        cache[str(sn)] = {"title": title, "sections": sections}
        time.sleep(0.3)
    return cache


# ── 후보 고르기 ────────────────────────────────────────────────


def words(*names: str | None) -> set[str]:
    out: set[str] = set()
    for name in names:
        for w in re.split(r"[^가-힣A-Za-z0-9]+", name or ""):
            if len(w) >= 2 and w not in STOP_WORDS and w not in GENERIC_HEADS:
                out.add(w)
                out.add(re.sub(r"^(급성|만성)", "", w))  # '급성부비동염' → '부비동염'
    return {w for w in out if len(w) >= 2 and w not in GENERIC_HEADS}


def name_words(*names: str | None) -> set[str]:
    """① 같은 병인지 볼 병명 낱말: 병명 조각마다 끝 낱말(머리말)과 띄어쓰기를 뺀 전체.
    '알레르기 비염' → {'비염', '알레르기비염'} ('알레르기'만으로는 같은 병이 아니다),
    '급성 비인두염[감기]' → {'비인두염', '감기'}, '폐렴(바이러스성)' → {'폐렴'} ('…성'은 꾸밈말이라 뺀다).
    'A 및 B C'는 'A C와 B C'다: '복부 및 골반 통증' → {'복부통증', '통증', '골반통증'} ('복부'만 떼지 않는다)."""
    out: set[str] = set()
    for name in names:
        for chunk in re.split(r"[\[\]()（）,]", name or ""):
            segs = [
                [t for t in re.split(r"[^가-힣A-Za-z0-9]+", seg) if t] for seg in re.split(r"\s및\s|\s또는\s", chunk)
            ]
            out |= _heads(segs)
    return out


def _heads(segs: list[list[str]]) -> set[str]:
    """'및'으로 나뉜 조각들(낱말 목록) → 머리말과 붙여 쓴 전체."""
    out: set[str] = set()
    for i, tokens in enumerate(segs):
        later = next((x for x in segs[i + 1 :] if len(x) >= 2), None)
        if len(tokens) == 1 and later and not tokens[0].endswith("성") and tokens[0] not in STOP_WORDS:
            tokens = [tokens[0], later[-1]]  # '복부' → '복부 통증'
        if not tokens or tokens[-1].endswith("성") or tokens[-1] in STOP_WORDS:
            continue
        for w in (tokens[-1], re.sub(r"^(급성|만성)", "", "".join(tokens))):
            if len(w) >= 2 and w not in STOP_WORDS and w not in GENERIC_HEADS:
                out.add(w)
    return out


def modifiers(text: str) -> set[str]:
    """'급성'·'만성' ('급성인지 만성인지 명시되지 않은'처럼 '…인지'는 빼고)."""
    return set(re.findall(r"(급성|만성)(?!인지)", text))


def compound_tokens(*names: str | None) -> set[str]:
    """띄어 쓰지 않고 꾸밈말을 붙인 병명 낱말 ('보통여드름', '아토피결막염', '칸디다구내염'). '급성'·'만성'은 뗀다.
    공식 병명은 이렇게 붙여 써서 국가건강정보포털 제목(「여드름」)과 낱말이 맞지 않는다."""
    out: set[str] = set()
    for name in names:
        for w in re.split(r"[^가-힣]+", name or ""):
            w = re.sub(r"^(급성|만성)", "", w)
            if len(w) >= 4 and w not in STOP_WORDS:
                out.add(w)
    return out


def compound_head(token: str, part: str, *, whole: bool = True) -> str | None:
    """붙여 쓴 병명과 제목 조각이 같이 끝나는 머리말. 우리말 병명은 끝 낱말이 병이고 앞은 종류다
    ('보통여드름'은 여드름의 한 종류). 제목 전체가 병명 끝이면 두 글자도 되고(whole), 둘 다 꾸밈말이 붙어
    끝만 같으면('아토피결막염'·'알레르기결막염') 세 글자부터 센다 ('결막염'·'각막염'의 '막염'은 머리말이 아니다).
    '및'·'와'로 나눈 조각(whole=False)은 두 글자를 인정하지 않는다: '다발탈구'(손가락)가 「발달성 고관절 이형성증 및
    탈구」에 걸린다 (#237 리뷰). '…주위염'(치관주위염)은 '주위'의 염증이라 '위염'의 종류가 아니다.
    꾸밈말(앞부분)이 두 글자보다 짧으면 머리말로 보지 않는다."""
    part = part.replace(" ", "")
    if token == part:
        return None
    if token.endswith(part) and len(part) >= (2 if whole else 3):
        head = part
    else:
        n = 0
        while n < min(len(token), len(part)) and token[-1 - n] == part[-1 - n]:
            n += 1
        head = token[len(token) - n :] if n >= 3 else ""
    if not head or head in STOP_WORDS or head in GENERIC_HEADS or len(token) - len(head) < 2:
        return None
    if head == "위염" and token.endswith("주위염"):
        return None
    return head


def candidates(names: tuple[str | None, ...], docs: dict[int, str]) -> list[tuple[int, str]]:
    """제목에 병명 낱말이 든 문서, 붙여 쓴 병명과 머리말이 같은 제목의 문서 (짧은 제목부터)."""
    ws, compounds = words(*names), compound_tokens(*names)
    hits = [
        (sn, t)
        for sn, t in docs.items()
        if any(w in t.replace(" ", "") for w in ws)
        or any(
            compound_head(c, p, whole=len(parts) == 1)
            for parts in [split_title(t)[0]]
            for c in compounds
            for p in parts
        )
    ]
    return sorted(hits, key=lambda x: len(x[1]))[:MAX_CANDIDATES]


def body_candidates(
    names: tuple[str | None, ...], bodies: dict[str, dict], skip: set[int], limit: int = MAX_BODY_CANDIDATES
) -> list[tuple[int, str]]:
    """제목에는 없지만 요약문·정의·개요에 그 병을 설명하는 문장('변비는 …')이 있는 문서.
    예: 변비 → 「대변 이상」(5722, 아기·소아 대변 문서). 설명하는 문장이 많은 문서부터."""
    heads = name_words(*names)
    scored = []
    for sn, body in bodies.items():
        if int(sn) in skip:
            continue
        n = sum(
            1
            for sec in body.get("sections") or []
            if sec["name"] in NAME_SECTIONS
            for line in sentences(sec["text"])
            if any(defines(w, line) for w in heads)
        )
        if n:
            scored.append((-n, len(body.get("title") or ""), int(sn), body.get("title") or ""))
    return [(sn, title) for _, _, sn, title in sorted(scored)[:limit]]


# ── 판정 초안 ─────────────────────────────────────────────────


@dataclass
class Check:
    """검수 질문 하나의 답. evidence는 공식 자료에서 그대로 옮긴 글."""

    question: str
    answer: str
    evidence: str = ""


@dataclass
class DocReview:
    sn: int
    title: str
    checks: list[Check] = field(default_factory=list)
    reject: str = ""  # 비어 있으면 통과
    level: int = 0  # 병명이 있는 곳: 3 제목, 2 제목 괄호, 1 본문
    child_doc: bool = False  # 제목이나 요약문이 아이 이야기
    child_mention: bool = False
    hit_word: str = ""
    focus_word: str = ""  # 넣을 말: 원문이 띄어 쓴 경우에도 맞게 hit_word의 가장 짧은 머리말 ('알레르기비염' → '비염')
    uncovered: list[str] = field(default_factory=list)  # 제목에 같이 있는 다른 병
    max_age: int | None = None
    lines: list[str] = field(default_factory=list)  # 만 1·5·12세 보호자에게 나갈 문장 (중복 없이)


@dataclass
class Draft:
    code: str
    easy: str
    official: str | None
    entry: dict
    chosen: DocReview | None
    reviews: list[DocReview]
    name_from: str | None = None  # official을 가져온 상병마스터 코드 (위 코드일 수 있음). 시트 제목에만 쓴다


def split_title(title: str) -> tuple[list[str], str, str]:
    """제목 → (병명들, 괄호 속 다른 이름, 괄호 속 대상).
    '수두와 대상포진' → (['수두', '대상포진'], '', ''), '크루프(후두염)' → (['크루프'], '후두염', ''),
    '폐렴(소아)' → (['폐렴'], '', '소아')."""
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", title)
    main, paren = (m.group(1), m.group(2).strip()) if m else (title, "")
    audience = paren if paren in CHILD_MARKERS + ADULT_MARKERS else ""
    alias = "" if audience else paren
    parts = [p.strip() for p in re.split(r"(?:와|과)\s+|\s*(?:및|,)\s*", main) if p.strip()]
    return parts, alias, audience


def standalone(word: str, text: str) -> bool:
    """text에 word가 한 낱말로 있는가. 앞은 한글이 아니거나 '급성'·'만성', 뒤는 한글이 아니거나 조사."""
    for m in re.finditer(re.escape(word), text):
        before, after = text[: m.start()], text[m.end() : m.end() + 1]
        left_ok = not before or not re.match(r"[가-힣]", before[-1]) or before.endswith(("급성", "만성"))
        right_ok = not after or not re.match(r"[가-힣]", after) or after in PARTICLES
        if left_ok and right_ok:
            return True
    return False


def defines(word: str, sentence: str) -> bool:
    """그 병을 설명하는 문장인가: 띄어쓰기를 빼고 '병명 + 은·는·이·가'로 시작 ('알레르기 비염은 …', '변비는 …').
    '인플루엔자, 폐렴알균 백신…'·'알레르기 비염, 결막염, 천식 등과…'처럼 병명을 늘어놓은 문장은 세지 않는다."""
    compact = re.sub(r"\s+", "", sentence)
    return compact.startswith(word) and compact[len(word) : len(word) + 1] in tuple("은는이가")


def first_sentence(sections: list[dict], names: tuple[str, ...], pred) -> tuple[str, str] | None:
    """(절 이름, 문장): names 절(비어 있으면 모든 절)에서 pred에 맞는 첫 문장."""
    for sec in sections:
        if names and sec["name"] not in names:
            continue
        for s in sentences(sec["text"]):
            if pred(s):
                return sec["name"], s
    return None


def eun(word: str) -> str:
    """'은'·'는': 마지막 글자에 받침이 있으면 '은' ('노인은', '지루는')."""
    last = word.rstrip("」')")[-1:] or "가"
    return "은" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "는"


def _no(r: DocReview, question: str, why: str) -> bool:
    r.checks.append(Check(question, "아니요", why))
    r.reject = why
    return False


def other_words(part: str, word: str, cover_words: set[str]) -> list[str]:
    """제목 조각에서 병명 낱말 말고 붙은 말 중, 공식 병명·쉬운 병명에 없는 것.
    '지루 피부염'(병명 '접촉성 피부염') → ['지루'], '귀의 통증'(병명 '복부 및 골반 통증') → ['귀의']."""
    return [
        t
        for t in part.split()
        if word not in t
        and t not in (*CHILD_MARKERS, *NEUTRAL_TITLE_WORDS, "급성", "만성")
        and not any(w in t or t in w for w in cover_words)
    ]


def _same_disease(
    r: DocReview, official: str | None, heads: set[str], cover_words: set[str], sections: list[dict]
) -> bool:
    """① 같은 병인가: 제목 → 제목 괄호 → 요약문·정의·개요 순으로 병명을 한 낱말로 찾는다.
    제목에 병명이 있어도 병명에 없는 꾸밈말이 붙어 있으면('지루 피부염') 다른 병이다. 본문에서 다시 찾지 않는다."""
    q = "① 같은 병인가요?"
    parts, alias, _ = split_title(r.title)
    by_len = sorted(heads, key=len, reverse=True)
    in_title = [(w, p) for w in by_len for p in parts if standalone(w, p)]
    clean = [(w, p) for w, p in in_title if not other_words(p, w, cover_words)]
    if in_title and not clean:
        w, p = in_title[0]
        extra = "·".join(other_words(p, w, cover_words))
        return _no(r, q, f"제목 「{r.title}」의 '{extra}'{eun(extra)} 병명에 없는 말이에요 ('{w}'만 같고 다른 병)")
    hit = next(((w, 3) for w, _ in clean), None)
    hit = hit or next(((w, 2) for w in by_len if alias and standalone(w, alias)), None)
    evidence = {3: f"제목 「{r.title}」", 2: f"제목 괄호 「{r.title}」"}.get(hit[1]) if hit else ""
    for w in (
        by_len if not hit else ()
    ):  # 본문: 그 병을 설명하는 문장('부비동염은 …')이 있어야 한다. 지나가는 언급은 세지 않는다
        found = first_sentence(sections, NAME_SECTIONS, lambda s, w=w: defines(w, s))
        if found:
            hit, evidence = (w, 1), f"{found[0]}: {found[1]}"
            break
    if not hit and (found := _compound_hit(r, official, sections, parts)):
        hit, evidence = found
    if not hit:
        longer = next((p for w in by_len for p in [*parts, alias] if p and w in p), "")
        if longer:
            return _no(r, q, f"제목의 '{longer}'{eun(longer)} 병명과 다른 낱말이에요 (병명이 더 긴 낱말의 일부)")
        return _no(r, q, "제목과 요약문·정의·개요에 병명이 없어요")
    r.hit_word, r.level = hit
    r.focus_word = min((w for w in heads if r.hit_word.endswith(w)), key=len, default=r.hit_word)
    if extra := modifiers(r.title) - modifiers(official or ""):
        return _no(
            r,
            q,
            f"문서 제목 「{r.title}」{eun(r.title)} {'·'.join(sorted(extra))}인데 공식 병명 '{official}'{eun(official or '')} 아니에요",
        )
    r.checks.append(Check(q, f"예 ('{r.hit_word}')", evidence))
    return True


def _compound_hit(
    r: DocReview, official: str | None, sections: list[dict], parts: list[str]
) -> tuple[tuple[str, int], str] | None:
    """① 붙여 쓴 공식 병명('보통여드름')과 제목이 머리말로만 맞을 때. ((낱말, 병명 위치), 근거) 또는 None.

    - 원문 요약문·정의·개요·종류가 그 꾸밈말을 병 이름으로 든다('아토피각결막염', '구강 칸디다증'): 넓은 문서라
      그 꾸밈말이 든 문장만 쓴다 (위치 1, 넣을 말 = 꾸밈말).
    - 제목이 머리말 그대로이고(「여드름」) 원문이 그 종류를 따로 들지 않는다: 그 병 전체 문서다 (위치 3).
    - 제목에 다른 꾸밈말이 붙었는데(「유행각결막염」) 원문이 우리 꾸밈말을 들지 않으면 다른 병이다.
    띄어 쓴 병명은 이 규칙을 타지 않는다 (위의 낱말 규칙이 본다)."""
    for token in sorted(compound_tokens(official), key=len, reverse=True):
        for part in parts:
            head = compound_head(token, part, whole=len(parts) == 1)
            if not head:
                continue
            kind = token[: -len(head)]
            # 꾸밈말 + 병 이름 끝('…증'·'…염'·'…병')이 한 낱말로 붙은 경우만 종류로 센다 ('보통 4~10일'의 '보통'은 아니다)
            named = re.compile(re.escape(kind) + r"[가-힣]*(?:증|염|병)")
            listed = first_sentence(sections, (*NAME_SECTIONS, "종류"), lambda s, p=named: bool(p.search(s)))
            if listed:
                why = f"제목 「{r.title}」의 '{head}' 종류로 '{kind}'{eun(kind)} 든 문장 — {listed[0]}: {listed[1]}"
                return (kind, 1), why
            if part.replace(" ", "") == head:
                return (head, 3), f"제목 「{r.title}」: 병명 '{token}'의 끝 낱말 '{head}' (그 병의 한 종류)"
    return None


def _for_child(r: DocReview, code: str, sections: list[dict]) -> bool:
    """② 아이에게 맞는가."""
    q = "② 아이에게 맞나요?"
    if split_title(r.title)[2] in ADULT_MARKERS:
        return _no(r, q, f"제목 「{r.title}」: 성인 문서예요")
    child_line = first_sentence(sections, CHILD_SECTIONS, lambda s: bool(CHILD_WORD.search(s)))
    summary_child = first_sentence(sections, ("요약문",), lambda s: bool(CHILD_WORD.search(s)))
    r.child_doc = any(m in r.title for m in CHILD_MARKERS) or bool(summary_child)
    r.child_mention = r.child_doc or bool(child_line)
    if any(m in r.title for m in CHILD_MARKERS):
        r.checks.append(Check(q, "예 (소아 문서)", f"제목 「{r.title}」"))
    elif summary_child:
        r.checks.append(Check(q, "예 (요약문이 아이 이야기)", f"요약문: {summary_child[1]}"))
    elif child_line:
        r.checks.append(Check(q, "예 (본문에 아이 언급)", f"{child_line[0]}: {child_line[1]}"))
    else:
        # 아이 언급이 없으면 순위표의 0~9세 환자 수를 나이 근거로 쓴다. 성인 문장(치주 시술 등)이 섞일 수 있어
        # 사람이 나갈 문장을 하나씩 본다
        kids = child_patients(code)
        no_mention = f"{'·'.join(CHILD_SECTIONS)}에 소아·어린이·청소년·아이 언급이 없어요"
        if not kids or kids[1] < MIN_CHILD_PATIENTS:
            count = f"{kids[0]}: 0~9세 {kids[1]:,}명으로 기준({MIN_CHILD_PATIENTS:,}명)보다 적어요" if kids else ""
            why = f"소아 다빈도 순위표 {count}" if count else "소아 다빈도 순위표에도 0~9세 환자가 없어요"
            return _no(r, q, f"{no_mention}. {why} (나이 근거 없음)")
        r.checks.append(
            Check(q, "문장 검토 (아이 언급 없음)", f"{no_mention}. 소아 다빈도 순위표 {kids[0]}: 0~9세 {kids[1]:,}명")
        )
    return True


def child_patients(code: str, path: Path = RANKING_PATH) -> tuple[str, int] | None:
    """소아 다빈도 순위표에서 (그 코드 또는 위 코드, 0~9세 환자 수). 없거나 0명이면 None."""
    table = _ranking(path)
    for c in (code, code[:4], code[:3]):
        if table.get(c):
            return c, table[c]
    return None


_RANKING: dict[Path, dict[str, int]] = {}


def _ranking(path: Path) -> dict[str, int]:
    if path not in _RANKING:
        import csv

        with path.open(encoding="utf-8") as f:
            _RANKING[path] = {
                row["코드"]: int(row["0~9세_환자수"] or 0) for row in csv.DictReader(f) if row.get("코드")
            }
    return _RANKING[path]


def _scope(r: DocReview, cover_words: set[str], sections: list[dict]) -> None:
    """④ 범위·나이. 제목에 다른 병이 같이 있으면 그 병 문장만, 병명이 제목 본 이름이 아니면 원문의 나이 조건."""
    q = "④ 범위·나이"
    if r.level == 3:  # 괄호 속 다른 이름으로 찾았으면 제목 본 이름은 같은 병의 다른 이름이다
        r.uncovered = [p for p in split_title(r.title)[0] if not any(w in p or p in w for w in cover_words)]
    else:
        age = first_sentence(sections, NAME_SECTIONS, lambda s: bool(AGE_RANGE.search(s)))
        max_age = int(AGE_RANGE.search(age[1]).group(1)) if age else None  # type: ignore[union-attr]
        if age and max_age is not None and max_age <= CHILD_MAX_AGE:
            r.max_age = max_age
            r.checks.append(Check(q, f"만 {max_age}세 이하만", f"{age[0]}: {age[1]}"))
    if r.uncovered:
        r.checks.append(
            Check(q, f"넓은 문서: '{r.focus_word}' 문장만", f"제목 「{r.title}」에 {', '.join(r.uncovered)}도 있어요")
        )
    elif r.level == 1:
        r.checks.append(Check(q, f"넓은 문서: '{r.focus_word}' 문장만", "병명이 제목이 아니라 본문에만 있어요"))


def _home_lines(r: DocReview, code: str, body: dict) -> bool:
    """③ 집에서 할 일: 가이드와 같은 거르기로 만 1·5·12세 보호자에게 나갈 문장 (중복 없이 모은다)."""
    q = "③ 집에서 할 일이 있나요?"
    include = (r.focus_word,) if r.uncovered or r.level == 1 else ()  # 넓은 문서는 그 병이 든 문장만
    focus = KdcaDoc(code=code, sn=r.sn, match="", include=include, exclude=tuple(r.uncovered))
    lines = [item["text"] for months in CHECK_AGE_MONTHS for _, _, item in doc_items(focus, body, months)]
    r.lines = list(dict.fromkeys(lines))
    if not r.lines:
        return _no(r, q, "만 1·5·12세 보호자에게 나갈 문장이 없어요 (생활 안내 절이 없거나 모두 약·수술·성인 이야기)")
    used = [s["name"] for s in body.get("sections") or [] if any(line in s["text"] for line in r.lines)]
    r.checks.append(Check(q, f"예 (문장 {len(r.lines)}개)", "절: " + ", ".join(dict.fromkeys(used))))
    return True


def review_doc(
    code: str, official: str | None, heads: set[str], cover_words: set[str], sn: int, body: dict
) -> DocReview:
    """후보 문서 하나에 검수 질문 ①~④를 답한다. 하나라도 '아니요'면 reject에 이유를 적는다.
    ④를 ③보다 먼저 본다: 넣을 말·뺄 말이 나갈 문장을 바꾼다."""
    r = DocReview(sn=sn, title=body.get("title") or "")
    sections = body.get("sections") or []
    if _same_disease(r, official, heads, cover_words, sections) and _for_child(r, code, sections):
        _scope(r, cover_words, sections)
        _home_lines(r, code, body)
    return r


def judge(code: str, easy: str, official: str | None, cands: list[tuple[int, str]], bodies: dict[str, dict]) -> Draft:
    """후보 문서들 → 판정 초안. 연결표 줄(entry)은 status "todo"."""
    heads, cover_words = name_words(easy, official), words(easy, official)
    reviews = []
    for sn, title in cands:
        body = bodies.get(str(sn))
        if body:
            reviews.append(review_doc(code, official, heads, cover_words, sn, body))
        else:
            reviews.append(DocReview(sn=sn, title=title, reject="본문을 받지 못했어요"))
    passed = [r for r in reviews if not r.reject]
    child = max((r for r in passed if r.child_doc), key=lambda r: r.level, default=None)
    for r in passed:
        # 같은 병의 소아 문서가 따로 있으면 나머지는 쓰지 않는다 (폐렴 5474 ↔ 5249, 변비 5827 ↔ 대변 이상 5722).
        # 아이 언급이 있는 문서는 소아 문서보다 병명이 더 잘 맞으면(제목) 남긴다
        if child and not r.child_doc and (not r.child_mention or child.level >= r.level):
            r.reject = f"소아 문서가 따로 있어요 ({child.sn} {child.title})"
    passed = sorted((r for r in passed if not r.reject), key=lambda r: (-r.level, -len(r.lines), len(r.title)))
    for r in passed[1:]:
        r.reject = f"{passed[0].sn} {passed[0].title} 쪽이 더 맞아요 (병명 위치, 나갈 문장 수 순)"
    chosen = passed[0] if passed else None
    # 키 순서는 연결표의 다른 줄과 같게: code, docs, focus, match, status
    entry: dict = {"code": code, "docs": []}
    match = "none"
    if chosen:
        doc: dict = {"sn": chosen.sn}
        if chosen.max_age is not None:
            doc["when"] = {"max_age_years": chosen.max_age}
            match = "conditional"
        else:
            match = "broader" if chosen.uncovered or chosen.level == 1 else "exact"
        entry["docs"] = [doc]
        if chosen.uncovered:
            entry["focus"] = {"include": [chosen.focus_word], "exclude": chosen.uncovered}
        elif chosen.level == 1:
            entry["focus"] = {"include": [chosen.focus_word]}
    entry |= {"match": match, "status": "todo"}
    return Draft(code=code, easy=easy, official=official, entry=entry, chosen=chosen, reviews=reviews)


# ── 출력 ──────────────────────────────────────────────────────


def verdict_text(entry: dict) -> str:
    if entry["match"] == "none":
        return "none (맞는 문서 없음)"
    docs = ", ".join(
        str(d["sn"])
        + (f" (만 {d['when']['max_age_years']}세 이하)" if "max_age_years" in d.get("when", {}) else "")
        + (f" (생후 {d['when']['min_age_months']}개월 이상)" if "min_age_months" in d.get("when", {}) else "")
        + (
            f" (알레르기 단서 {'있음' if d['when']['allergy_hint'] else '없음'})"
            if "allergy_hint" in d.get("when", {})
            else ""
        )
        for d in entry["docs"]
    )
    focus = entry.get("focus") or {}
    extra = "".join(f", {k} {focus[k]}" for k in ("include", "exclude", "sections") if focus.get(k))
    return f"{entry['match']} — {docs}{extra}"


def sheet(drafts: list[Draft]) -> str:
    """사람이 근거를 확인하는 검수 시트 (마크다운)."""
    out = [
        f"# 질병관리청 문서 연결 판정 초안 ({len(drafts)}개 코드)",
        "",
        "판정은 공식 자료(심평원 상병마스터 병명, 질병관리청 원문)로 정했어요. 근거 글은 원문을 그대로 옮겼어요.",
        "근거가 판정과 맞으면 연결표(app/data/kcd_kdca_map.json) 그 코드 줄의 status를 done으로 바꿔요.",
        "",
    ]
    for d in drafts:
        name = (d.official + name_source_tag(d.code, d.name_from)) if d.official else "(상병마스터 병명 없음)"
        out += [f"## {d.code} {name} — 쉬운 병명 '{d.easy}'", ""]
        out += [f"**판정 초안: {verdict_text(d.entry)}**", ""]
        if d.chosen:
            out += [f"문서: [{d.chosen.sn} {d.chosen.title}]({KDCA_VIEW_URL.format(sn=d.chosen.sn)})", ""]
            out += ["| 질문 | 답 | 근거 (공식 자료 원문) |", "|---|---|---|"]
            out += [f"| {c.question} | {c.answer} | {c.evidence.replace('|', '/')} |" for c in d.chosen.checks]
            out += ["", f"나갈 문장 {len(d.chosen.lines)}개 (예시 나이 만 1·5·12세로 거른 것. 나이 근거는 ②):", ""]
            out += [f"- {line}" for line in d.chosen.lines]
            out += [""]
        rejected = [r for r in d.reviews if r.reject]
        if rejected:
            out += ["탈락한 후보:", ""]
            out += [f"- {r.sn} {r.title}: {r.reject}" for r in rejected]
            out += [""]
        if not d.reviews:
            out += ["후보 문서 없음: 국가건강정보포털 공개 목록에 병명 낱말이 든 제목이 없어요.", ""]
    return "\n".join(out) + "\n"


def write_map(entries: list[dict], path: Path = MAP_PATH) -> None:
    """연결표를 지금과 같은 모양(한 줄에 한 코드)으로 쓴다."""
    head = json.dumps(json.loads(path.read_text(encoding="utf-8"))["_doc"], ensure_ascii=False)
    rows = ",\n".join("    " + json.dumps(e, ensure_ascii=False) for e in entries)
    path.write_text(f'{{\n  "_doc": {head},\n  "entries": [\n{rows}\n  ]\n}}\n', encoding="utf-8")


def add_todo_rows(drafts: list[Draft], path: Path = MAP_PATH) -> list[str]:
    """연결표에 없는 코드만 todo 줄로 붙인다. 이미 있는 줄(done·todo)은 고치지 않는다. 붙인 코드 목록."""
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    have = {e["code"] for e in entries}
    new = [d.entry for d in drafts if d.code not in have]
    if new:
        write_map(entries + new, path)
    return [e["code"] for e in new]


def compare(drafts: list[Draft], path: Path = MAP_PATH) -> str:
    """이미 done인 줄과 초안 비교표 (판정 값과 문서 번호가 같은가)."""
    done = {e["code"]: e for e in json.loads(path.read_text(encoding="utf-8"))["entries"] if e.get("status") == "done"}
    rows, same = [], 0
    for d in drafts:
        if d.code not in done:
            continue
        ok = (done[d.code]["match"], [x["sn"] for x in done[d.code]["docs"]]) == (
            d.entry["match"],
            [x["sn"] for x in d.entry["docs"]],
        )
        same += ok
        rows.append(f"| {d.code} | {verdict_text(done[d.code])} | {verdict_text(d.entry)} | {'✅' if ok else '❌'} |")
    head = [f"# 연결표(done)와 초안 비교: {same}/{len(rows)} 같음 (판정 값과 문서 번호)", ""]
    return "\n".join(head + ["| 코드 | 연결표 | 초안 | 같음 |", "|---|---|---|---|", *rows]) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, help="검수 시트(또는 --compare 표) 위치. 기본: 표준 출력")
    ap.add_argument("--codes", help="쉼표로 나눈 코드. 기본: 쉬운 병명 표의 코드")
    ap.add_argument("--write-map", action="store_true", help="연결표에 없는 코드를 status todo로 넣는다")
    ap.add_argument("--compare", action="store_true", help="이미 done인 줄과 초안을 비교한다")
    ap.add_argument("--cache", type=Path, help="받은 문서 본문 저장 파일 (다시 돌릴 때 재사용)")
    args = ap.parse_args()
    table = codes_from_table()
    if args.codes:
        table = {c: table.get(c, "") for c in (x.strip().upper() for x in args.codes.split(",")) if c}
    bodies: dict[str, dict] = {}
    if args.cache and args.cache.exists():  # 예전 캐시의 "names"(심평원 병명)는 읽지 않는다
        bodies = json.loads(args.cache.read_text(encoding="utf-8")).get("docs", {})
    drafts = []
    try:
        with httpx.Client(timeout=30) as client:
            docs = kdca_documents(client)
            # 요약문으로 후보를 찾으려면 모든 문서 본문이 있어야 한다 (처음 한 번 수 분, 다음부터 --cache)
            print(f"문서 본문 받기: {len(docs) - len(bodies)}개", file=sys.stderr)
            fetch_bodies(client, list(docs), bodies)
            for code, easy in table.items():
                official, name_from = official_name_with_source(code)
                cands = candidates((easy, official), docs)
                fetch_bodies(client, [sn for sn, _ in cands], bodies)
                cands += body_candidates((easy, official), bodies, {sn for sn, _ in cands})
                drafts.append(replace(judge(code, easy, official, cands, bodies), name_from=name_from))
                tag = name_source_tag(code, name_from)
                print(f"{code} {official}{tag}: {verdict_text(drafts[-1].entry)}", file=sys.stderr)
    finally:
        if args.cache:  # 중간에 멈춰도(네트워크 오류·Ctrl+C) 받은 본문까지 남긴다
            args.cache.write_text(json.dumps({"docs": bodies}, ensure_ascii=False), encoding="utf-8")
    text = compare(drafts) if args.compare else sheet(drafts)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"썼어요: {args.out}")
    else:
        print(text)
    if args.write_map and not args.compare:
        added = add_todo_rows(drafts)
        print(f"연결표에 todo로 넣었어요: {added or '없음 (모두 이미 있어요)'}")


if __name__ == "__main__":
    main()
