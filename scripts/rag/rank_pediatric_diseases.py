"""소아 다빈도 질병분류기호(KCD 3자리) 순위표 만들기: 심평원 질병정보서비스 성별·연령별 통계.

    uv run --no-sync --env-file .env python scripts/rag/rank_pediatric_diseases.py \
        --cache /tmp/hira_disease_stats_2025.json
    ... --year 2025                 # 통계 연도 (기본 2025, 약 순위표 pediatric_drug_ranking_2025.csv와 같은 해)
    ... --out app/data/pediatric_disease_ranking_2025.csv
    ... --limit 20                  # 앞 N개 코드만 (시험용)
    ... --workers 6                 # 동시에 묻는 수 (한 번에 7-15초가 걸려, 하나씩이면 2,054개에 5시간 넘게 걸린다)

흐름
  1) 코드 목록: app/data/kcd_master.csv(심평원 상병마스터)의 3자리 코드. 한방 전용(U)은 마스터에서 이미 빠져 있다
  2) 코드마다 getDissByGenderAgeStats1(medTp=1 의과, sickType=1 3자리)로 그 해 나이대·성별 환자 수를 받는다
     (medTp=2는 한방. 2026-12-11 J20으로 확인: 1은 0-9세 남아 1,277,189명, 2는 256명)
  3) 남녀를 더해 0-9세·10-19세 환자 수를 내고, 나이대마다 순위를 매긴다
  4) 질병관리청 문서 연결표(app/data/kcd_kdca_map.json)에 이미 있는 코드인지 적는다 → 늘릴 후보를 고르는 데 쓴다

심평원 API는 붐빌 때 HTTP 200에 resultCode 99(연결 풀 부족)를 준다. 다시 묻고(3, 6, 12, 24, 48초),
끝내 안 되면 멈춘다 (빈 통계로 넘기면 순위가 틀어진다). --cache에 받은 결과를 저장하므로 멈춘 뒤 다시 돌리면 이어 받는다.
통계가 없는 코드(resultCode 00, 결과 0건)는 환자 0명으로 둔다. 키는 로그·오류 문장에 남기지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.core import config  # noqa: E402
from app.services.guide.kdca_doc_map import MAP_PATH  # noqa: E402
from app.services.guide.mfds_drug_info_api import decoded  # noqa: E402
from app.services.kcd_master import MASTER_PATH  # noqa: E402

STATS_OP = "getDissByGenderAgeStats1"
AGES = ("0_9세", "10_19세")
FIELDS = (
    "0~9세_순위",
    "코드",
    "병명",
    "0~9세_환자수",
    "10~19세_순위",
    "10~19세_환자수",
    "연결표",
    "출처연도",
)


def three_digit_codes(master: Path = MASTER_PATH) -> list[tuple[str, str]]:
    with master.open(encoding="utf-8-sig", newline="") as f:
        return [(r["code"], r["name_ko"]) for r in csv.DictReader(f) if len(r["code"]) == 3]


def parse_stats(xml: str) -> tuple[str, dict[str, int]]:
    """(resultCode, {나이대: 남녀 합친 환자 수})."""
    result = (re.search(r"<resultCode>([^<]*)</resultCode>", xml) or [None, ""])[1]
    out: dict[str, int] = {}
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        age = re.search(r"<age>([^<]*)</age>", item)
        cnt = re.search(r"<ptntCnt>(\d+)</ptntCnt>", item)
        if age and cnt:
            out[age[1]] = out.get(age[1], 0) + int(cnt[1])
    return result, out


def fetch_stats(client: httpx.Client, code: str, year: str) -> dict[str, int]:
    key = decoded(config.HIRA_DISEASE_API_KEY)
    params = {"serviceKey": key, "numOfRows": 50, "pageNo": 1, "year": year, "sickCd": code, "sickType": 1, "medTp": 1}
    reason = ""
    for attempt in range(6):
        try:
            res = client.get(f"{config.HIRA_DISEASE_URL}/{STATS_OP}", params=params, timeout=60)
        except httpx.TimeoutException:
            reason = "시간 초과"
        else:
            if res.status_code == 200:
                result, stats = parse_stats(res.text)
                if result == "00":
                    return stats
                reason = f"resultCode {result}"
            elif res.status_code == 503:
                reason = "HTTP 503"
            else:
                raise RuntimeError(f"심평원 API {res.status_code}: {res.text[:120].replace(key, '***')}")
        time.sleep(3 * 2**attempt)
    raise RuntimeError(f"심평원 API {code}: {reason} (6번 시도)")


def map_status(path: Path = MAP_PATH) -> dict[str, str]:
    """연결표의 코드 → 'done 문서있음' / 'done 문서없음' / 'todo'."""
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    return {
        e["code"]: e["status"] if e["status"] != "done" else ("done 문서있음" if e["docs"] else "done 문서없음")
        for e in entries
    }


def rank(rows: list[dict], age: str) -> dict[str, int]:
    """환자 수가 0보다 큰 코드만 순위를 준다 (같은 수는 같은 순위)."""
    ordered = sorted((r for r in rows if r[age] > 0), key=lambda r: -r[age])
    out, prev, place = {}, None, 0
    for i, r in enumerate(ordered, 1):
        if r[age] != prev:
            place, prev = i, r[age]
        out[r["code"]] = place
    return out


def build_rows(codes: list[tuple[str, str]], stats: dict[str, dict[str, int]], year: str) -> list[dict]:
    status = map_status()
    rows = [{"code": c, "name": n, **{a: stats.get(c, {}).get(a, 0) for a in AGES}} for c, n in codes]
    r0, r1 = rank(rows, AGES[0]), rank(rows, AGES[1])
    out = [
        {
            "0~9세_순위": r0.get(r["code"], ""),
            "코드": r["code"],
            "병명": r["name"],
            "0~9세_환자수": r[AGES[0]],
            "10~19세_순위": r1.get(r["code"], ""),
            "10~19세_환자수": r[AGES[1]],
            "연결표": status.get(r["code"], ""),
            "출처연도": year,
        }
        for r in rows
        if r[AGES[0]] or r[AGES[1]]
    ]
    return sorted(out, key=lambda r: (-r["0~9세_환자수"], -r["10~19세_환자수"], r["코드"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", default="2025")
    ap.add_argument("--out", type=Path, help="기본: app/data/pediatric_disease_ranking_{year}.csv")
    ap.add_argument("--cache", type=Path, help="받은 통계 저장 파일 (멈춘 뒤 다시 돌리면 이어 받는다)")
    ap.add_argument("--limit", type=int, help="앞 N개 코드만 (시험용)")
    ap.add_argument("--workers", type=int, default=6, help="동시에 묻는 수")
    args = ap.parse_args()
    if not config.HIRA_DISEASE_API_KEY:
        sys.exit("HIRA_DISEASE_API_KEY가 없어요 (.env)")

    codes = three_digit_codes()[: args.limit]
    cache: dict[str, dict[str, int]] = {}
    if args.cache and args.cache.exists():
        cache = json.loads(args.cache.read_text(encoding="utf-8"))
    todo = [c for c, _ in codes if c not in cache]
    print(f"코드 {len(codes)}개, 저장된 것 {len(codes) - len(todo)}개, 새로 받을 것 {len(todo)}개", file=sys.stderr)
    with httpx.Client(timeout=90) as client, ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(fetch_stats, client, code, args.year): code for code in todo}
        try:
            for i, fut in enumerate(as_completed(futures), 1):
                cache[futures[fut]] = fut.result()
                if args.cache and (i % 50 == 0 or i == len(todo)):
                    args.cache.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                    print(f"  {i}/{len(todo)}", file=sys.stderr)
        finally:  # 멈춰도 받은 것까지는 저장해 두고 다시 돌리면 이어 받는다
            if args.cache:
                args.cache.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    rows = build_rows(codes, cache, args.year)
    out = args.out or ROOT / "app" / "data" / f"pediatric_disease_ranking_{args.year}.csv"
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)}개 코드 → {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
