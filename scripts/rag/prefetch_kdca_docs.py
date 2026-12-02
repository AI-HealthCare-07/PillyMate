"""질병관리청 국가건강정보포털 원문 미리 받기: 연결표(app/data/kcd_kdca_map.json)의 문서 → 파일.

    uv run --no-sync --env-file .env python scripts/rag/prefetch_kdca_docs.py
    ... --dry-run   # 받을 문서 번호만 보기
   → app/data/kdca_docs_prefetched.json

- 가이드는 이 파일만 본다 (생성할 때 질병관리청에 묻지 않는다). 원문을 고치지 않고 인용하기 때문에 절 글을 그대로 둔다.
- 받는 곳: KDCA_HEALTH_API_KEY가 있으면 건강정보 API(활용 가이드 KDCA17-HEALTH-API01), 없으면 공개 웹 페이지.
  두 곳 모두 같은 문서를 절 이름(요약문·치료·위험요인 및 예방 …) + 절 글로 준다. 웹 페이지는 키 승인 전 개발용이다.
  API 쪽은 활용 가이드의 응답 예시(CNTNTS_CL_NM·CNTNTS_CL_CN)대로 짰고, 키가 나오면 실제 응답으로 확인해야 한다.
- 생활 안내에 쓰는 절만 저장한다 (app/services/guide/kdca_home_care.py의 USE_SECTIONS + 연결표 focus.sections).
- 라이선스: 공공누리 제4유형(출처표시·상업적 이용금지·변경금지). 저장한 글은 고치지 않는다.

키는 로그·오류 문장에 남기지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.core import config  # noqa: E402
from app.services.guide.kdca_doc_map import MAP_PATH  # noqa: E402
from app.services.guide.kdca_home_care import KDCA_VIEW_URL, PREFETCHED_PATH, USE_SECTIONS  # noqa: E402
from app.services.guide.mfds_drug_info_api import decoded  # noqa: E402

API_URL = "http://api.kdca.go.kr/api/provide/healthInfo"


def _clean(fragment: str) -> str:
    """HTML 조각 → 글. 문단(<p>, <br>, <li>)은 줄바꿈으로 남긴다. 글자는 바꾸지 않는다."""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", fragment)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def sections_from_web(page: str) -> tuple[str, list[dict]]:
    """공개 웹 페이지 → (제목, [{name, text}]). 절은 <div id="contentsDivN"><h3>절 이름</h3>…</div>."""
    title_m = re.search(r"<title>\s*([^|<]+?)\s*\|", page)
    parts = re.split(r'<div id="contentsDiv\d+"[^>]*>', page)[1:]
    sections = []
    for part in parts:
        m = re.match(r"\s*<h\d>([^<]*)</h\d>(.*)", part, re.S)
        if m:
            sections.append({"name": html.unescape(m.group(1)).strip(), "text": _clean(m.group(2))})
    return (title_m.group(1).strip() if title_m else ""), sections


def sections_from_api(xml_text: str) -> tuple[str, list[dict]]:
    """건강정보 API 응답(XML) → (제목, [{name, text}]). 같은 절 이름이 여러 번 오면(글·이미지 주소) 글만 잇는다."""
    root = ET.fromstring(xml_text)
    code = (root.findtext(".//CODE") or "").strip()
    if code and code != "S001":
        raise RuntimeError(f"건강정보 API 오류 {code}: {(root.findtext('.//MESSAGE') or '').strip()}")
    title = (root.findtext(".//CNTNTSSJ") or "").strip()
    sections: list[dict] = []
    for cl in root.iter("cntntsCl"):
        name = (cl.findtext("CNTNTS_CL_NM") or "").strip()
        text = _clean(cl.findtext("CNTNTS_CL_CN") or "")
        if not name or not text or text.startswith("http"):
            continue
        if sections and sections[-1]["name"] == name:
            sections[-1]["text"] += "\n" + text
        else:
            sections.append({"name": name, "text": text})
    return title, sections


def fetch(client: httpx.Client, sn: int) -> tuple[str, list[dict], str]:
    key = decoded(config.KDCA_HEALTH_API_KEY)
    if key:
        res = client.get(API_URL, params={"TOKEN": key, "cntntsSn": sn})
        res.raise_for_status()
        title, sections = sections_from_api(res.text)
        return title, sections, "api"
    res = client.get(KDCA_VIEW_URL.format(sn=sn))
    res.raise_for_status()
    title, sections = sections_from_web(res.text)
    return title, sections, "web"


def wanted_docs() -> dict[int, set[str]]:
    """{문서 번호: 저장할 절 이름}. 생활 안내 절 + 연결표 focus.sections."""
    entries = json.loads(MAP_PATH.read_text(encoding="utf-8"))["entries"]
    out: dict[int, set[str]] = {}
    for e in entries:
        if e.get("status") != "done":
            continue
        for d in e["docs"]:
            out.setdefault(d["sn"], set(USE_SECTIONS)).update((e.get("focus") or {}).get("sections", ()))
    return dict(sorted(out.items()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    wanted = wanted_docs()
    if args.dry_run:
        print(f"받을 문서 {len(wanted)}개: {list(wanted)}")
        return
    docs, failed = {}, []
    with httpx.Client(timeout=30) as client:
        for sn, use in wanted.items():
            try:
                title, sections, origin = fetch(client, sn)
            except (httpx.HTTPError, RuntimeError, ET.ParseError) as e:
                failed.append(sn)
                print(f"{sn}: 실패 ({type(e).__name__})")
                continue
            kept = [s for s in sections if s["name"] in use]
            docs[str(sn)] = {"title": title, "fetched_from": origin, "sections": kept}
            print(f"{sn} {title}: 절 {len(kept)}/{len(sections)}개")
            time.sleep(0.3)
    out = {
        "fetched_at": dt.date.today().isoformat(),
        "source": "질병관리청 국가건강정보포털 (공공누리 제4유형: 출처표시·상업적 이용금지·변경금지, 글은 고치지 않음)",
        "failed": failed,
        "docs": docs,
    }
    PREFETCHED_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"썼어요: {PREFETCHED_PATH} (문서 {len(docs)}개, 실패 {len(failed)}개)")


if __name__ == "__main__":
    main()
