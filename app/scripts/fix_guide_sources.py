"""가이드 템플릿(DATA-REF-006·007)의 출처를 공식 원문으로 바꾸는 스크립트.

규칙
- 출처 주소는 질병관리청·식약처·정부 정책브리핑·약학정보원(허가자료) 같은 공식 도메인만 허용한다.
  기사·블로그·업체 정리 글 주소는 모두 뺀다.
- 문장마다 공식 원문과 대조한 결과(status)를 붙인다.
    verified  원문과 내용이 맞음
    revised   원문에 맞게 문장을 고침
    check     공식 출처는 달았지만 이번에 원문을 다시 열어 대조하지 못함 → 사람이 확인
    internal  PillyMate 자체 안전 원칙
    removed   공식 출처를 찾지 못함 → 가이드에 나오지 않게 함
- removed 처리: 생활 안내(sections[].items)는 disabled로 끄고,
  위험 신호·나이별 주의·약 팁·관리 포인트는 목록에서 빼서 _removed_unverified에 보관한다.
- 템플릿이 기록이다: 이미 source_check가 붙은 문장은 건드리지 않는다. 처음 점검(11-24) 뒤 원문을 다시 보고
  템플릿을 직접 고친 문장이 많아, ITEM_FIXES로 덮으면 되돌아간다. 결정(ITEM_FIXES)은 source_check가 없는 새 문장에만 쓴다.
  파일의 sources·source_review도 그대로 두고, 빠진 출처 키만 SOURCES에서 채운다.

실행 (저장소 루트에서)
    uv run python -m app.scripts.fix_guide_sources            # 바뀔 내용만 보기
    uv run python -m app.scripts.fix_guide_sources --write    # 파일에 반영
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

REVIEW_DATE = "2026-11-24"
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "resources" / "guide" / "templates"

OFFICIAL_HOSTS = {
    "health.kdca.go.kr",
    "kdca.go.kr",
    "www.kdca.go.kr",
    "nedrug.mfds.go.kr",
    "mfds.go.kr",
    "www.mfds.go.kr",
    "korea.kr",
    "www.korea.kr",
    "common.health.kr",
    "moe.go.kr",
    "www.moe.go.kr",
    "www.gne.go.kr",  # 교육부 매뉴얼 초·중·고용은 교육부 누리집에 게시물이 없어 경상남도교육청 게시본을 쓴다
    # 국립중앙의료원 중앙응급의료센터 응급의료포털. 출처가 아니라 밤 진료 안내(care.moonlight_about)의 '문 연 곳 찾기' 링크
    "www.e-gen.or.kr",
    "jkma.org",  # 대한의사협회지: 대한이과학회 2014 소아 중이염 진료지침(KSO_OM_2014) 게재본 (국내 학회 진료지침)
}

_PORTAL = (
    "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn="
)

# 출처 목록. url이 None이면 주소가 없는 공식 문서(정보집 등)이거나 내부 원칙이다.
SOURCES: dict[str, dict[str, Any]] = {
    "KDCA_FEVER": {"title": "질병관리청 국가건강정보포털 「소아 발열 대처법」", "url": _PORTAL + "6951"},
    "KDCA_COLD": {"title": "질병관리청 국가건강정보포털 「감기」", "url": _PORTAL + "5423"},
    "KDCA_OM": {"title": "질병관리청 국가건강정보포털 「중이염」", "url": _PORTAL + "3568"},
    "KDCA_GE": {"title": "질병관리청 국가건강정보포털 「급성 바이러스 위장관염」", "url": _PORTAL + "6756"},
    "KDCA_STOOL": {"title": "질병관리청 국가건강정보포털 「대변 이상」", "url": _PORTAL + "5722"},
    "KDCA_AD": {
        "title": "질병관리청 국가건강정보포털 이달의 건강정보 「알레르기 예방관리수칙」 중 아토피피부염 예방관리수칙",
        "url": "https://health.kdca.go.kr/healthinfo/biz/health/ntcnInfo/healthSourc/thtimtCntnts/thtimtCntntsView.do?thtimt_cntnts_sn=25",
    },
    "KDCA_AD_INFO": {"title": "질병관리청 국가건강정보포털 「아토피피부염」", "url": _PORTAL + "6582"},
    "KDCA_EYE": {"title": "질병관리청 국가건강정보포털 「유행각결막염」", "url": _PORTAL + "5270"},
    "MOE_MANUAL_K": {
        "title": "교육부 「학교 감염병 예방·위기대응 매뉴얼 제3차 개정판(유치원용)」",
        "url": "https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=312&lev=0&statusYN=W&s=moe&m=0301&opType=N&boardSeq=102233",
    },
    "MOE_MANUAL_S": {
        "title": "교육부 「학교 감염병 예방·위기대응 매뉴얼 제3차 개정판(초·중·고·특수학교용)」 (경상남도교육청 게시)",
        "url": "https://www.gne.go.kr/user/bbs/BD_selectBbs.do?q_bbsSn=1464&q_bbsDocNo=20250109091653148",
    },
    "KDCA_HFMD": {"title": "질병관리청 국가건강정보포털 「수족구병(손발입병)」", "url": _PORTAL + "6768"},
    "KDCA_HFMD_PRESS": {
        "title": "질병관리청 보도참고자료(2026.8.3.) 「수족구병 유행 지속, 아프면 어린이집·유치원 등원하지 마세요!」",
        "url": "https://www.kdca.go.kr/bbs/kdca/42/308776/download.do",
    },
    "KDCA_EXTRACTION": {"title": "질병관리청 국가건강정보포털 「발치」", "url": _PORTAL + "6702"},
    "KDCA_WISDOM_TOOTH": {"title": "질병관리청 국가건강정보포털 「사랑니」", "url": _PORTAL + "5714"},
    "KDCA_ROOT_CANAL": {"title": "질병관리청 국가건강정보포털 「근관치료」", "url": _PORTAL + "6542"},
    "KDCA_CARIES": {"title": "질병관리청 국가건강정보포털 「충치」", "url": _PORTAL + "6891"},
    "KDCA_SENSITIVE": {"title": "질병관리청 국가건강정보포털 「시린이(치아지각과민)」", "url": _PORTAL + "5709"},
    "KDCA_DENTAL_SEDATION": {"title": "질병관리청 국가건강정보포털 「치과진정법」", "url": _PORTAL + "6455"},
    "KDCA_DENTAL_TRAUMA": {"title": "질병관리청 국가건강정보포털 「치아외상(치아손상)」", "url": _PORTAL + "6704"},
    "KDCA_ABX": {"title": "질병관리청 국가건강정보포털 「항생제」", "url": _PORTAL + "6475"},
    "KDCA_ABX_FAQ": {
        "title": "질병관리청 「항생제에 흔히 묻는 질문」",
        "url": "https://kdca.go.kr/gallery.es?act=view&bid=0002&list_no=144960&mid=a20108070000",
    },
    "MFDS_MANUAL_25": {
        "title": "식약처 의약품 안전사용 매뉴얼 ㉕ 「환절기, 어린이 감기약 올바르게 먹이세요!」",
        "url": "https://nedrug.mfds.go.kr/eBook/catImage/182/25.pdf",
    },
    "MFDS_SYRUP_BRIEF": {
        "title": "식약청 「어린이 감기약, 꼭 확인하고 먹이세요」 (정책브리핑 부처 브리핑)",
        "url": "https://www.korea.kr/briefing/policyBriefingView.do?newsId=148709458",
    },
    "MFDS_FEVER": {
        "title": "식약처 컨슈머 뉴스레터 Issue.2 「어린이 해열제 복용 방법은?」 (2026.1.9)",
        "url": "https://www.mfds.go.kr/brd/m_61/view.do?seq=54388",
    },
    "MFDS_FEVER_CARD": {
        "title": "식품의약품안전처 「어린이 해열제 언제 먹여야 할까요?」 (정책브리핑 카드뉴스, 2025.12.26)",
        "url": "https://www.korea.kr/multi/visualNewsView.do?newsId=148957155",
    },
    "LBL_BEPANTHEN": {
        "title": "의약품안전나라 비판텐연고(덱스판테놀) 허가정보 (품목기준코드 200510975)",
        "url": "https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=200510975",
    },
    "LBL_RACE": {
        "title": "의약품안전나라 하이드라섹산10mg(라세카도트릴) 허가정보 (품목기준코드 201405412)",
        "url": "https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=201405412",
    },
    "MFDS_GUIDE_186": {
        "title": "식약처 「소아·청소년에 대한 의약품 적정사용 정보집」(2022.12 개정) 186. Cetirizine (546~547쪽)",
        "url": "https://www.mfds.go.kr/brd/m_218/view.do?seq=33514",
    },
    "MFDS_GUIDE_9": {
        "title": "식약처 「소아·청소년에 대한 의약품 적정사용 정보집」(2022.12 개정) 9. Desonide (46~47쪽)",
        "url": "https://www.mfds.go.kr/brd/m_218/view.do?seq=33514",
    },
    "KPHA_2026": {"title": "대한소아청소년병원협회 해열제 교차복용 권고 (주제선정서 참고문헌 18)", "url": None},
    "PILLYMATE_RULE": {"title": "PillyMate 안전 원칙 (모르는 건 약사 확인)", "url": None},
    "TODO_SOURCE": {"title": "출처 확보 필요 - 출처를 찾기 전에는 가이드에 넣지 않음", "url": None},
}

V, R, C, INT, X = "verified", "revised", "check", "internal", "removed"

# 문장(item) 단위 결정. text가 있으면 문장을 바꾸고, 그 밖의 키(min_months 등)는 그대로 덮어쓴다.
ITEM_FIXES: dict[str, dict[str, Any]] = {
    # --- common: 위험 신호·나이별 주의 (소아 발열 대처법 원문과 대조)
    "er.under3m_fever": {"status": V, "source": "KDCA_FEVER"},
    "er.lethargy": {"status": V, "source": "KDCA_FEVER"},
    "er.breathing": {"status": V, "source": "KDCA_FEVER"},
    "er.cyanosis": {"status": V, "source": "KDCA_FEVER"},
    "er.rash": {"status": V, "source": "KDCA_FEVER"},
    "er.seizure": {"status": V, "source": "KDCA_FEVER"},
    "doc.fever5d": {"status": V, "source": "KDCA_FEVER"},
    "doc.3to6m_39": {"status": V, "source": "KDCA_FEVER"},
    "doc.diaper6h": {"status": V, "source": "KDCA_FEVER"},
    "age.under3m": {
        "status": R,
        "source": "KDCA_FEVER",
        "text": "생후 3개월 미만 아기가 38℃ 이상 열이 나면 컨디션과 상관없이 바로 응급실 진료를 받으세요.",
    },
    "age.3to6m": {"status": R, "source": "KDCA_FEVER", "text": "생후 3~6개월 아기가 39℃ 이상이면 진료를 받으세요."},
    "age.under12m_honey": {"status": X},
    "age.measure_by_weight": {
        # 질병관리청 「소아 발열 대처법」 요약 '아세트아미노펜이나 이부프로펜을 체중에 맞춰 사용합니다' + 용량은 처방을 따름(NFR-SAFE-002).
        # 전 문장의 '나이보다'·'몸무게가 바뀌면 약사에게 다시 확인'은 원문에 없었다 (어린이부루펜시럽 허가 용량은 나이별 표만, 2026-12-17)
        "status": R,
        "source": "KDCA_FEVER",
        "text": "해열제 양은 몸무게에 맞춰 정해요. 처방받은 양대로 먹여 주세요.",
    },
    # --- 감기·기관지염
    "cold.course.peak": {"status": V, "source": "KDCA_COLD"},
    "cold.water.often": {"status": R, "source": "KDCA_COLD", "min_months": 6},
    "cold.water.fever": {
        "status": R,
        "source": "KDCA_FEVER",
        "min_months": 6,
        "text": "열이 날 때는 평소보다 더 자주 수분을 챙겨 주세요.",
    },
    "cold.eat.small": {"status": R, "source": "KDCA_COLD", "text": "회복하려면 충분한 영양 섭취가 필요해요."},
    "cold.rest": {"status": V, "source": "KDCA_COLD"},
    "cold.clothes": {"status": V, "source": "KDCA_FEVER"},
    "cold.humidity": {"status": V, "source": "KDCA_COLD"},
    "cold.no_alcohol_rub": {"status": V, "source": "KDCA_FEVER"},
    "cold.handwash": {
        "status": R,
        "source": "KDCA_COLD",
        "text": "외출 뒤에는 손을 씻고, 손으로 코나 눈을 만지지 않게 해 주세요.",
    },
    "cold.daycare": {
        "status": R,
        "source": "KDCA_FEVER",
        "text": "열이 나는 동안에는 어린이집·학교를 쉬고 충분히 쉬게 해 주세요.",
        "disabled": False,
        "needs_review": False,
    },
    # --- 결막염 (유행각결막염 원문)
    "conj.course.contagious": {"status": V, "source": "KDCA_EYE"},
    "conj.handwash": {"status": R, "source": "KDCA_EYE", "text": "눈을 만졌다면 꼭 손을 깨끗이 씻게 해 주세요."},
    "conj.no_rub": {"status": V, "source": "KDCA_EYE"},
    "conj.towel": {"status": R, "source": "KDCA_EYE", "text": "수건, 세면도구, 침구는 따로 쓰게 해 주세요."},
    "conj.eyedrop_own": {"status": X},
    "conj.no_patch": {"status": R, "source": "KDCA_EYE", "text": "안대는 하지 않는 게 좋아요."},
    # 등원·등교: 교육부 매뉴얼 (유행성각결막염 감염 가능 기간 발병 후 14일, 어린이집·유치원은 관리가 어려우면 완치 시까지
    # 격리 권장, 초·중·고 학생은 격리 없이 개인위생수칙 권장, 다중이용시설·사람 많은 곳 피하기)
    "conj.daycare": {
        "status": R,
        "source": "MOE_MANUAL_K",
        "text": "증상이 시작된 뒤 약 2주 동안은 옮기기 쉬우니 사람이 많이 모이는 곳은 피해 주세요. "
        "어린이집·유치원에 따라 다 나을 때까지 쉬게 하는 곳도 있으니, 다니는 곳에 등원 기준을 물어보세요.",
        "needs_review": False,
    },
    "conj.school": {
        "status": R,
        "source": "MOE_MANUAL_S",
        "text": "증상이 시작된 뒤 약 2주 동안은 옮기기 쉬우니 학원·수영장·목욕탕처럼 사람이 많이 모이는 곳은 피해 주세요. "
        "학교는 등교 중지 대상은 아니지만, 손 씻기와 눈 비비지 않기를 꼭 지켜 주세요.",
        "needs_review": False,
    },
    "conj.vision": {"status": X},
    # --- 수족구병 (국가건강정보포털 「수족구병(손발입병)」, 보도참고자료 2026.8.3.). 문장은 템플릿에 있다
    "hfmd.course": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.water": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.cold_drink": {"status": V, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.avoid_spicy": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.handwash": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.no_alcohol_only": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.laundry": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.toys": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.separate": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.daycare": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.school": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "hfmd.dehydration": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    # 경련: 원문은 '즉시 병원 진료', 바로 응급실 칸은 우리가 정해 needs_review True
    "hfmd.seizure": {"status": R, "source": "KDCA_HFMD", "needs_review": True},
    # --- 발치 후 (국가건강정보포털 「발치」·「사랑니」). 문장은 템플릿에 있다. 술·담배 문장은 넣지 않는다
    "extract.course.bleeding": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.course.swelling": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.course.pain": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.gauze": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.no_spit": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.no_straw": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.no_touch": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.brush": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.soft_cold": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.re_bite": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.bleeding_er": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.avoid_hard_hot": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.other_side": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.ice": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.pillow": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.rest": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.bleeding_long": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.swelling_worse": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.dry_socket": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.pain_despite_medicine": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.infection": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "extract.drug_reaction": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    # --- 치과 치료 후 (국가건강정보포털 「근관치료」·「아말감 및 인레이」·「사랑니」·「치과진정법」). 문장은 템플릿에 있다
    "dental.root_canal.feel": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.prevent.brush": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "dental.prevent.toddler_paste": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "dental.prevent.snack": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "dental.prevent.checkup": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "dental.sensitive_persist": {"status": R, "source": "KDCA_SENSITIVE", "needs_review": True},
    "extract.jaw": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "dental.root_canal.no_chew": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.root_canal.next_visit": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.root_canal.hard_food": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.sensitive": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "dental.flare_up": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.call_if_pain": {"status": R, "source": "KDCA_WISDOM_TOOTH", "needs_review": True},
    "dental.temp_filling_lost": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.infection": {"status": R, "source": "KDCA_CARIES", "needs_review": True},
    # --- 수면(진정) 치료 뒤 덧붙임 (국가건강정보포털 「치과진정법」 치료 후 관리). 문장은 템플릿에 있다
    "sed.rest": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.water_meal": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.not_alone": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.no_bike": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.no_hot": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.no_hard_exercise": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.fever_possible": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.fever": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.pain": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    "sed.vomit": {"status": R, "source": "KDCA_DENTAL_SEDATION", "needs_review": False},
    # --- 치아 외상 뒤 (국가건강정보포털 「치아외상(치아손상)」). 문장은 템플릿에 있다
    "trauma.course.later": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.course.baby_tooth": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.course.sensitive": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.checkup.follow": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.checkup.regular": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.checkup.nerve_test": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.checkup.xray": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.again.fragment": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.again.storage": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.again.baby_tooth": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.again.moved": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.sensitive_go": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.course.splint": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": True},
    "trauma.tetanus": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": True},
    "trauma.gray": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": True},
    # --- 피부염 (아토피피부염 예방관리수칙)
    "derm.course.long": {"status": V, "source": "KDCA_AD_INFO"},
    "derm.course.moisturize_basic": {"status": R, "source": "KDCA_AD", "text": "보습과 피부 관리를 꾸준히 해 주세요."},
    "derm.bath.warm": {"status": V, "source": "KDCA_AD"},
    "derm.bath.pat": {"status": X},
    "derm.moist.3min": {"status": R, "source": "KDCA_AD", "text": "목욕 직후에 보습제를 발라 주세요."},
    "derm.moist.twice": {"status": V, "source": "KDCA_AD"},
    "derm.order": {"status": INT, "source": "PILLYMATE_RULE"},
    "derm.room": {"status": R, "source": "KDCA_AD", "text": "실내 온도와 습도가 너무 높거나 낮지 않게 유지해 주세요."},
    "derm.clothes": {"status": R, "source": "KDCA_AD", "text": "거친 옷감보다 부드러운 옷감의 옷을 입혀 주세요."},
    "derm.scratch": {
        "status": R,
        "source": "KDCA_AD",
        "text": "긁으면 피부가 더 상하고 가려움이 심해져요. 손톱을 짧게 깎아 주세요.",
    },
    "derm.ooze": {"status": X},
    # --- 장염 (급성 바이러스 위장관염·대변 이상)
    "ent.course.goal": {"status": R, "source": "KDCA_GE", "text": "장염 치료의 핵심은 탈수를 막고 바로잡는 거예요."},
    "ent.ors": {"status": R, "source": "KDCA_GE", "text": "처방받은 경구수액이 있으면 먹여서 잃은 수분을 채워 주세요."},
    "ent.no_sports_drink": {"status": V, "source": "KDCA_STOOL"},
    "ent.breastfeed": {"status": V, "source": "KDCA_GE"},
    "ent.no_fasting": {"status": V, "source": "KDCA_STOOL"},
    "ent.avoid": {"status": R, "source": "KDCA_GE", "text": "기름지거나 매우 자극적인 음식은 피해 주세요."},
    # 등원·등교: 교육부 학교 감염병 매뉴얼 표 3-3 노로바이러스 '증상 소실 후 48시간까지' (문장은 템플릿에 있다)
    "ent.daycare": {"status": R, "source": "MOE_MANUAL_K", "needs_review": False},
    "ent.school": {"status": R, "source": "MOE_MANUAL_S", "needs_review": False},
    "ent.handwash": {
        "status": R,
        "source": "KDCA_GE",
        "text": "화장실에 다녀온 뒤와 기저귀를 간 뒤에는 흐르는 물에 비누로 30초 이상 손을 씻으세요.",
    },
    "ent.severe_dehyd": {
        "status": R,
        "source": "KDCA_STOOL",
        "needs_review": False,
        "text": "잘 먹지 못하고 처지거나, 소변 양이 줄거나, 피나 점액이 섞인 변을 보면 진료를 받으세요.",
    },
    # --- 중이염
    "om.course.followup": {"status": V, "source": "KDCA_OM"},
    "om.course.abx": {"status": V, "source": "KDCA_ABX_FAQ"},
    "om.bottle.position": {"status": V, "source": "KDCA_OM"},
    "om.bottle.sleep": {"status": X},
    "om.smoke": {"status": V, "source": "KDCA_OM"},
    "om.handwash": {"status": V, "source": "KDCA_OM"},
    "om.vaccine": {"status": V, "source": "KDCA_OM"},
    "om.ear_discharge": {
        "status": R,
        "source": "KDCA_OM",
        "text": "귀에서 고름이나 분비물이 흘러나올 때",
        "disabled": False,
        "needs_review": False,
    },
    # --- 약 계열 팁 (DATA-REF-007)
    "form.liquid.measure": {
        "status": R,
        "source": "MFDS_MANUAL_25",
        "text": "밥숟가락 대신 약물용 계량컵이나 계량스푼으로 재세요. 쓴 뒤에는 물로 씻어 충분히 말려 두세요.",
    },
    "form.liquid.separate": {"status": V, "source": "MFDS_MANUAL_25"},
    "form.liquid.month": {"status": V, "source": "MFDS_SYRUP_BRIEF"},
    "common.missed": {
        "status": R,
        "source": "MFDS_SYRUP_BRIEF",
        "text": "먹이는 걸 잊었는데 다음 먹일 시간이 이미 됐다면 그때 한 번 양만 먹이세요.",
    },
    "common.storage": {"status": V, "source": "MFDS_MANUAL_25"},
    "abx.finish": {"status": V, "source": "KDCA_ABX_FAQ"},
    "abx.no_share": {"status": R, "source": "KDCA_ABX", "text": "남은 항생제를 두었다가 나중에 임의로 먹이지 마세요."},
    "abx.fridge": {"status": V, "source": "MFDS_MANUAL_25"},
    "apap.interval": {"status": V, "source": "KDCA_FEVER"},
    "apap.dup": {
        "status": R,
        "source": "MFDS_FEVER",
        "text": "감기로 병원에서 처방받은 약에 해열제 성분이 들어 있는지 확인하세요.",
    },
    "ibu.interval": {"status": V, "source": "KDCA_FEVER"},
    "ibu.same_family": {
        "status": R,
        "source": "MFDS_FEVER_CARD",
        "text": "이부프로펜과 덱시부프로펜은 같은 종류의 약이에요. 함께 먹이거나 번갈아 먹이지 마세요. (식약처 안내)",
    },
    # 덱시부프로펜: 식약처 「어린이 해열제 복용 방법은?」 '이부프로펜과 덱시부프로펜 시럽제: 1일 최대 4회'
    "dexibu.max": {"status": R, "source": "MFDS_FEVER", "needs_review": False},
    "dexibu.same_family": {
        "status": R,
        "source": "MFDS_FEVER_CARD",
        "text": "이부프로펜과 덱시부프로펜은 같은 종류의 약이에요. 함께 먹이거나 번갈아 먹이지 마세요. (식약처 안내)",
    },
    "pro.with_abx": {"status": X},
    "diar.fluids": {
        "status": R,
        "source": "LBL_RACE",
        "text": "이 약은 수분 보충을 돕는 약이에요. 설사할 때는 경구수액으로 수분을 채우는 게 꼭 필요해요.",
    },
    "diar.7days": {
        "status": R,
        "source": "LBL_RACE",
        "text": "이 약은 7일을 넘겨 먹이지 않아요. 증상이 5일 이상 계속되면 꼭 진료를 받으세요.",
    },
    "ah.sleepy": {
        "status": R,
        "source": "MFDS_GUIDE_186",
        "text": "졸리거나 어지러울 수 있어요. 주의나 집중이 필요한 활동은 조심하게 해 주세요.",
    },
    "cough.water": {
        "status": R,
        "source": "KDCA_COLD",
        "text": "가래가 잘 나오려면 물을 충분히 마시는 게 도움이 돼요.",
    },
    "ts.thin": {
        "status": R,
        "source": "MFDS_GUIDE_9",
        "text": "환부에 얇게 바르고, 붕대 등으로 덮어 밀봉하지 마세요. 피부가 접힌 부위가 밀봉되지 않게 주의하세요.",
    },
    "ts.wash": {"status": X},
    "eye.no_touch": {"status": X},
    "eye.own": {"status": R, "source": "KDCA_EYE", "text": "수건과 세면도구는 아이 혼자 쓰게 해 주세요."},
    # --- 오늘의 관리 포인트 (focus)
    "cold.focus.water": {
        "status": R,
        "source": "KDCA_COLD",
        "min_months": 6,
        "why": "수분이 부족하면 가래가 잘 안 나와요.",
        "actions": ["물을 평소보다 자주 챙겨 주세요.", "열이 날 때는 더 자주 챙겨 주세요."],
        "needs_review": False,
    },
    "cold.focus.rest": {"status": V, "source": "KDCA_COLD"},
    "cold.focus.air": {"status": V, "source": "KDCA_COLD", "needs_review": False},
    "om.focus.followup": {"status": V, "source": "KDCA_OM"},
    "om.focus.bottle": {
        "status": R,
        "source": "KDCA_OM",
        "why": "눕혀서 먹이면 중이염이 더 잘 생긴다고 안내돼요.",
        "actions": ["아기 머리를 배보다 높게 하고 먹이세요.", "눕혀서 먹이지 마세요."],
    },
    "om.focus.smoke": {"status": V, "source": "KDCA_OM"},
    "om.focus.hand": {"status": V, "source": "KDCA_OM"},
    "ent.focus.fluid": {
        "status": R,
        "source": "KDCA_GE",
        "actions": [
            "처방받은 경구수액이 있으면 먹여서 잃은 수분을 채워 주세요.",
            "이온음료나 과일주스는 탈수를 고치는 데 맞지 않아요.",
        ],
    },
    "ent.focus.eat": {
        "status": R,
        "source": "KDCA_STOOL",
        "why": "굶는다고 빨리 낫지 않아요. 적절히 먹는 게 회복에 도움이 돼요.",
        "actions": ["탈수가 나아지면 평소처럼 먹여 주세요.", "기름지거나 매우 자극적인 음식은 피해 주세요."],
    },
    "ent.focus.hand": {
        "status": R,
        "source": "KDCA_GE",
        "why": "손 씻기가 장염이 퍼지는 걸 막는 기본 수칙이에요.",
        "actions": ["화장실에 다녀온 뒤와 기저귀를 간 뒤에는 흐르는 물에 비누로 30초 이상 손을 씻으세요."],
    },
    "derm.focus.moist": {
        "status": R,
        "source": "KDCA_AD",
        "why": "보습과 피부 관리가 아토피피부염 예방관리수칙의 첫 번째예요.",
        "actions": ["목욕 직후에 보습제를 발라 주세요.", "보습제는 하루에 적어도 두 번 이상 발라 주세요."],
        "needs_review": False,
    },
    "derm.focus.bath": {
        "status": R,
        "source": "KDCA_AD",
        "why": "관리 수칙에서 미지근한 물로 10분 정도 목욕하라고 안내해요.",
        "actions": ["미지근한 물로 10분 정도 씻겨 주세요.", "때를 밀지 마세요."],
        "needs_review": False,
    },
    "derm.focus.env": {
        "status": R,
        "source": "KDCA_AD",
        "actions": [
            "거친 옷감보다 부드러운 옷감의 옷을 입혀 주세요.",
            "실내 온도와 습도가 너무 높거나 낮지 않게 해 주세요.",
        ],
    },
    "conj.focus.hand": {
        "status": R,
        "source": "KDCA_EYE",
        "why": "유행성 눈병은 눈 분비물이나 손을 통해 쉽게 옮아요.",
        "actions": ["눈을 만졌다면 꼭 손을 깨끗이 씻게 해 주세요.", "가려워도 눈을 비비지 않게 해 주세요."],
    },
    "conj.focus.separate": {
        "status": R,
        "source": "KDCA_EYE",
        "why": "수건이나 세면도구를 같이 쓰면 가족에게 옮을 수 있어요.",
        "actions": ["수건, 세면도구, 침구는 따로 쓰게 해 주세요."],
    },
    "hfmd.focus.water": {"status": R, "source": "KDCA_HFMD", "needs_review": False},
    "hfmd.focus.hand": {"status": R, "source": "KDCA_HFMD_PRESS", "needs_review": False},
    "extract.focus.bleeding": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "extract.focus.swelling": {"status": R, "source": "KDCA_EXTRACTION", "needs_review": False},
    "dental.focus.treated_tooth": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": False},
    "dental.focus.pain": {"status": R, "source": "KDCA_ROOT_CANAL", "needs_review": True},
    "dental.focus.prevent": {"status": R, "source": "KDCA_CARIES", "needs_review": False},
    "trauma.focus.checkup": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "trauma.focus.again": {"status": R, "source": "KDCA_DENTAL_TRAUMA", "needs_review": False},
    "common.focus.observe": {"status": V, "source": "KDCA_FEVER"},
    "cold.water.under6m": {"status": V, "source": "KDCA_FEVER"},
}

# 새로 넣는 문장: (파일, 섹션 key, 넣을 위치의 앞 문장 id, 문장)
NEW_ITEMS: list[tuple[str, str, str, dict[str, Any]]] = [
    (
        "DATA-REF-006_cold_bronchitis.json",
        "hydration",
        "cold.water.fever",
        {
            "id": "cold.water.under6m",
            "text": "생후 6개월 미만 아기는 의료진이 따로 말하지 않았다면 물을 더 먹이지 말고, "
            "모유나 분유를 조금씩 자주 먹이세요.",
            "source": "KDCA_FEVER",
            "needs_review": False,
            "max_months": 5,
            "source_check": V,
        },
    ),
]

# 위험 신호 안에서 옮길 문장: id → (원래 목록, 옮길 목록)
MOVES: dict[str, tuple[str, str]] = {"ent.severe_dehyd": ("go_to_er", "see_doctor")}


def host_ok(url: str | None) -> bool:
    return url is None or (urlparse(url).hostname or "") in OFFICIAL_HOSTS


def apply_fix(item: dict[str, Any], log: list[dict[str, Any]], fname: str) -> bool:
    """문장 하나에 결정을 적용한다. 남겨 두면 True, 목록에서 뺄 것이면 False."""
    old_source = item.get("source")
    if item.get("source_check"):  # 이미 점검한 문장: 템플릿이 기록이라 그대로 둔다
        status = item["source_check"]
        log.append(
            {"file": fname, "id": item["id"], "status": status, "old_source": old_source, "new_source": old_source}
        )
        return status != X
    fix = ITEM_FIXES.get(item["id"])
    if fix is None:
        # 결정이 없는 문장: 출처가 공식이면 check, 아니면 제거
        src = SOURCES.get(old_source or "")
        fix = {"status": C} if src and src["url"] is not None and host_ok(src["url"]) else {"status": X}
    status = fix["status"]
    entry = {"file": fname, "id": item["id"], "status": status, "old_source": old_source}
    if status == X:
        item["source"] = "TODO_SOURCE"
        item["source_check"] = X
        entry["new_source"] = "TODO_SOURCE"
        log.append(entry)
        return False
    before = item.get("text") or item.get("why")
    for key, value in fix.items():
        if key != "status":
            item[key] = value
    item["source_check"] = status
    entry["new_source"] = item.get("source")
    if "text" in fix and fix["text"] != before:
        entry["old_text"], entry["new_text"] = before, fix["text"]
    log.append(entry)
    return True


def walk(
    node: Any, fname: str, log: list[dict[str, Any]], removed: list[dict[str, Any]], in_items: bool = False
) -> Any:
    if isinstance(node, dict):
        return {k: walk(v, fname, log, removed, in_items=(k == "items")) for k, v in node.items()}
    if isinstance(node, list) and node and all(isinstance(x, dict) and "id" in x and "source" in x for x in node):
        kept = []
        for item in node:
            item = dict(item)
            if apply_fix(item, log, fname):
                kept.append(item)
            elif in_items:  # 생활 안내 문장은 남겨 두되 꺼서 가이드에 안 나오게
                item["disabled"] = True
                kept.append(item)
            else:
                removed.append(item)
        return kept
    if isinstance(node, list):
        return [walk(x, fname, log, removed) for x in node]
    return node


def used_sources(node: Any, acc: set[str]) -> set[str]:
    if isinstance(node, dict):
        if isinstance(node.get("source"), str) and "id" in node:
            acc.add(node["source"])
        for k, v in node.items():
            if k not in ("sources", "_removed_unverified"):
                used_sources(v, acc)
    elif isinstance(node, list):
        for x in node:
            used_sources(x, acc)
    return acc


def bad_urls(node: Any, acc: list[str]) -> list[str]:
    if isinstance(node, dict):
        for v in node.values():
            bad_urls(v, acc)
    elif isinstance(node, list):
        for x in node:
            bad_urls(x, acc)
    elif isinstance(node, str) and node.startswith("http") and not host_ok(node):
        acc.append(node)
    return acc


def process(path: Path, log: list[dict[str, Any]]) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    for fname, sec_key, after_id, new in NEW_ITEMS:
        if fname == path.name:
            for sec in data.get("sections", []):
                ids = [x["id"] for x in sec["items"]]
                if sec["key"] == sec_key and new["id"] not in ids and not has_id(data, new["id"]):
                    sec["items"].insert(ids.index(after_id) + 1 if after_id in ids else len(ids), dict(new))
                    log.append(
                        {
                            "file": fname,
                            "id": new["id"],
                            "status": "added",
                            "new_source": new["source"],
                            "new_text": new["text"],
                        }
                    )
    for block in ("warning_signs", "extra_warning_signs"):
        signs = data.get(block)
        if isinstance(signs, dict):
            for item_id, (src, dst) in MOVES.items():
                hit = [x for x in signs.get(src, []) if x.get("id") == item_id and not x.get("source_check")]
                if hit:
                    signs[src] = [x for x in signs[src] if x.get("id") != item_id]
                    signs.setdefault(dst, []).extend(hit)
    removed: list[dict[str, Any]] = list(data.pop("_removed_unverified", []))  # 다시 돌려도 중복되지 않게
    data = walk(data, path.name, log, removed)
    if removed:
        data["_removed_unverified"] = removed
    # 파일에 있는 출처는 그대로 두고(제목을 원문에 맞게 고친 것이 있다), 쓰는데 빠진 키만 SOURCES에서 채운다
    sources = dict(data.get("sources") or {})
    for k in sorted(used_sources(data, set()) - set(sources)):
        if k in SOURCES:
            sources[k] = {"title": SOURCES[k]["title"], "url": SOURCES[k]["url"]}
    data["sources"] = sources
    return data


def has_id(node: Any, item_id: str) -> bool:
    """파일 어디에든(_removed_unverified 포함) 이 id의 문장이 있는지. 뺀 문장을 NEW_ITEMS가 다시 넣지 않게."""
    if isinstance(node, dict):
        return node.get("id") == item_id or any(has_id(v, item_id) for v in node.values())
    if isinstance(node, list):
        return any(has_id(x, item_id) for x in node)
    return False


def main() -> int:  # noqa: C901
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="템플릿 폴더")
    ap.add_argument("--write", action="store_true", help="파일에 반영 (없으면 미리보기만)")
    ap.add_argument("--report", type=Path, help="결과 표를 마크다운으로 저장할 경로")
    args = ap.parse_args()

    bad_registry = [k for k, s in SOURCES.items() if not host_ok(s["url"])]
    if bad_registry:
        print(f"공식 도메인이 아닌 출처가 목록에 있어요: {bad_registry}", file=sys.stderr)
        return 1

    log: list[dict[str, Any]] = []
    results: dict[Path, dict[str, Any]] = {}
    for path in sorted(args.dir.glob("DATA-REF-00[67]_*.json")):
        results[path] = process(path, log)

    problems = []
    for path, data in results.items():
        for url in bad_urls(data, []):
            problems.append(f"{path.name}: 공식이 아닌 주소가 남아 있어요 {url}")
        for key in used_sources(data, set()):
            if key not in data["sources"]:
                problems.append(f"{path.name}: 목록에 없는 출처 키 {key}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    counts: dict[str, int] = {}
    for e in log:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    lines = [
        f"# 가이드 템플릿 출처 점검 결과 ({REVIEW_DATE})",
        "",
        "상태: " + ", ".join(f"{k} {v}개" for k, v in sorted(counts.items())),
        "",
        "| 파일 | 문장 id | 상태 | 이전 출처 → 새 출처 | 바뀐 문장 |",
        "| --- | --- | --- | --- | --- |",
    ]
    order = {"removed": 0, "check": 1, "revised": 2, "added": 3, "internal": 4, "verified": 5}
    for e in sorted(log, key=lambda e: (order.get(e["status"], 9), e["file"], e["id"])):
        change = e.get("new_text", "") if e.get("old_text") != e.get("new_text") else ""
        lines.append(
            f"| {e['file'].removesuffix('.json')} | {e['id']} | {e['status']} | "
            f"{e.get('old_source') or '-'} → {e.get('new_source') or '-'} | {change} |"
        )
    report = "\n".join(lines)
    print(report)
    if args.report:
        args.report.write_text(report + "\n", encoding="utf-8")

    if args.write:
        # 내용이 바뀐 파일만 쓴다 (손으로 맞춘 줄바꿈을 json.dumps 모양으로 바꾸지 않게)
        changed = [p for p, d in results.items() if d != json.loads(p.read_text(encoding="utf-8"))]
        for path in changed:
            path.write_text(json.dumps(results[path], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n{len(changed)}개 파일에 반영했어요: {args.dir}")
    else:
        print("\n미리보기만 했어요. 반영하려면 --write를 붙여 다시 실행하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
