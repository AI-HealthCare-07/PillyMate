"""질병분류기호(KCD) → 질병관리청 국가건강정보포털 문서 연결표의 후보 만들기.

    uv run --no-sync --env-file .env python scripts/rag/build_kcd_kdca_map.py
    ... --out /tmp/kcd_kdca_candidates.md   # 후보 검수 시트 위치 (기본: 표준 출력)

흐름
  1) 대상 코드: 프론트 병명 표(frontend/src/data/diseaseCodes.js)의 코드
  2) 심평원 질병정보서비스(질병명칭/코드조회)로 코드마다 공식 질병명을 받는다 (HIRA_DISEASE_API_KEY)
  3) 국가건강정보포털 공개 목록(건강정보 전체)에서 문서 번호·제목을 모은다 (키 필요 없음)
  4) 공식 질병명·쉬운 병명의 낱말이 제목에 들어 있는 문서를 후보로 적는다
  → 사람이 후보 문서 본문을 확인하고 app/data/kcd_kdca_map.json(코드용 값)에 고른 문서를,
    docs/references/질병관리청 문서 연결표 검수_12-02.md(판단 이유)에 이유를 적는다. 이 스크립트는 연결표를 직접 고치지 않는다.

키는 로그·오류 문장에 남기지 않는다.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.core import config  # noqa: E402
from app.services.guide.mfds_drug_info_api import decoded  # noqa: E402

CODE_TABLE = ROOT / "frontend/src/data/diseaseCodes.js"
KDCA_LIST_URL = "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoMain.do"
KDCA_VIEW_URL = KDCA_LIST_URL.replace("gnrlzHealthInfoMain.do", "gnrlzHealthInfoView.do") + "?cntnts_sn={sn}"
NAME_LOOKUP = "getDissNameCodeList1"
# 후보를 고를 때 무시하는 낱말 (어느 병명에나 붙어서 후보를 흐린다)
STOP_WORDS = {"급성", "만성", "기타", "상세불명", "상세불명의", "및", "또는", "의", "성", "감염", "질환", "병"}


def codes_from_table(path: Path = CODE_TABLE) -> dict[str, str]:
    """프론트 표의 {코드: 쉬운 병명}."""
    return dict(re.findall(r"^\s*([A-Z]\d{2,3}):\s*'([^']+)'", path.read_text(encoding="utf-8"), re.M))


def hira_name(client: httpx.Client, code: str) -> str | None:
    """심평원 공식 질병명. 3자리는 sickType=1, 4자리는 2."""
    key = decoded(config.HIRA_DISEASE_API_KEY)
    params = {
        "serviceKey": key,
        "numOfRows": 5,
        "pageNo": 1,
        "sickType": 1 if len(code) == 3 else 2,
        "medTp": 2,
        "diseaseType": "SICK_CD",
        "searchText": code,
    }
    for attempt in range(3):  # 심평원 API가 가끔 SERVICETIMEOUT(503)을 준다
        res = client.get(f"{config.HIRA_DISEASE_URL}/{NAME_LOOKUP}", params=params)
        if res.status_code != 503:
            break
        time.sleep(2 * (attempt + 1))
    if res.status_code != 200:
        raise RuntimeError(f"심평원 API {res.status_code}: {res.text[:120].replace(key, '***')}")
    for item in ET.fromstring(res.text).iter("item"):
        if (item.findtext("sickCd") or "").strip() == code:
            return (item.findtext("sickNm") or "").strip() or None
    return None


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


def words(*names: str | None) -> set[str]:
    out: set[str] = set()
    for name in names:
        for w in re.split(r"[^가-힣A-Za-z0-9]+", name or ""):
            if len(w) >= 2 and w not in STOP_WORDS:
                out.add(w)
                out.add(re.sub(r"^(급성|만성)", "", w))  # '급성부비동염' → '부비동염'
    return {w for w in out if len(w) >= 2}


def candidates(names: tuple[str | None, ...], docs: dict[int, str]) -> list[tuple[int, str]]:
    ws = words(*names)
    hits = [(sn, t) for sn, t in docs.items() if any(w in t.replace(" ", "") for w in ws)]
    return sorted(hits, key=lambda x: len(x[1]))[:8]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if not config.HIRA_DISEASE_API_KEY:
        sys.exit("HIRA_DISEASE_API_KEY가 없어요 (.env).")
    table = codes_from_table()
    with httpx.Client(timeout=20) as client:
        docs = kdca_documents(client)
        lines = [f"# 질병분류기호 → 국가건강정보포털 문서 후보 (문서 {len(docs)}개, 코드 {len(table)}개)", ""]
        lines += ["| 코드 | 쉬운 병명 | 심평원 공식 병명 | 후보 문서 (번호 제목) |", "|---|---|---|---|"]
        for code, easy in table.items():
            official = hira_name(client, code)
            cands = candidates((easy, official), docs)
            cell = "<br>".join(f"{sn} {t}" for sn, t in cands) or "(후보 없음)"
            lines.append(f"| {code} | {easy} | {official or '(못 찾음)'} | {cell} |")
            time.sleep(0.1)
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"썼어요: {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
