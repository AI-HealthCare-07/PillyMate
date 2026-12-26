"""소아 다빈도 약의 식약처 원문 미리 받기: 공식 처방 통계 순위표 → 허가 품목 → 허가 문서·DUR·e약은요 → 파일.

가이드는 검수 문서(app/data/drug_refs.json)가 없는 약을 식약처 API로 찾는데, 6초 예산 안에 못 끝나는 일이 많다.
자주 처방되는 약의 원문을 미리 받아 두면 가이드는 API 대신 이 파일을 먼저 본다 (unreviewed_drug_reference.py).
받은 원문은 검수 전 정보다. 가이드에서는 지금처럼 '약사 확인'이 켜진다. 용법·용량 문서(UD_DOC_DATA)는 받지 않는다(NFR-SAFE-002).

1) 순위표 만들기 (원자료는 저장소에 넣지 않는다. 받은 파일 경로만 넘긴다)
    uv run python scripts/rag/prefetch_mfds_sources.py rank \\
        --usage-zip "~/Downloads/MEDICINE_2025 (2026.11.27.).zip" \\
        --stdcode ~/Downloads/건강보험심사평가원_약가마스터_의약품표준코드_20260831.csv \\
        --master ~/Downloads/건강보험심사평가원_약가마스터_의약품주성분_20261105.csv \\
        --previous app/data/pediatric_drug_ranking_2025.csv
   → app/data/pediatric_drug_ranking_2025.csv

   - 국민건강보험공단 「의약품 사용통계」(성분 4자리, 10세 단위 연령)에서 0~9세(AGE_G=0)와 10~19세(AGE_G=10)
     원외처방(OUT) 명세서 건수로 나이대마다 따로 성분 순위를 매긴다. 앱은 만 19세 미만이 대상이라 10~19세도 본다
     (통계가 10세 단위라 10~19세에는 만 19세 처방도 섞인다). 0~9세 처방이 훨씬 많아 합치면 청소년 약이 묻히므로 순위를 따로 둔다.
     공개 파일은 일부 성분만 담고 있다(2025년 788개). 그 밖의 성분은 순위에 없다.
   - 성분 4자리 아래에 투여경로·제형 묶음(주성분코드 9자리의 ⑦, ⑧⑨)을 붙이고, 묶음마다 허가 품목을 잇는다.
     잇는 길: 주성분코드 → 심평원 약가마스터 표준코드 → (제품코드 → 허가 CSV EDI_CODE의 9자리 숫자) 또는 품목기준코드
   - --previous(지난 순위표)를 주면, 새 표준코드에서 성분코드(일반명코드)가 빈 품목은 지난 순위표의 연결을 이어받는다.
     표준코드는 지난 판을 다시 받을 수 없고, 새 판에서 코드만 비고 허가는 살아 있는 품목이 있다
     (20260831판 → 20261130판에서 미리 받던 107품목). 새 판에 성분코드가 있는 품목은 새 판을 따른다.
   - 검수 문서(status done)가 있는 성분에는 표시를 하고, 그것을 뺀 순위(순위_검수뺌)도 둔다.

2) 원문 받기 (MFDS_API_KEY·DATA_GO_KR_KEY 필요. 키는 출력하지 않는다)
    uv run --env-file envs/.local.env python scripts/rag/prefetch_mfds_sources.py fetch --top 100
    ... --dry-run          # 받을 품목 수와 예상 호출 수만
    ... --limit 20         # 앞에서부터 20품목만 (시험)
    ... --max-calls 10000  # API마다 하루 최대 호출 수 (허가·DUR·e약은요 각각). 닿으면 멈추고, 다음 날 같은 명령으로 이어 받는다
   → app/data/mfds_sources_prefetched.json.gz

   - 순위_검수뺌 또는 10~19세_순위_검수뺌 ≤ --top 인 성분의 내복(A)·외용(C) 묶음에 이어진 품목을 모두 받는다
     (가이드가 처방 제품마다 다른 품목을 고르므로)
   - 품목마다 허가 상세 1번, (허가 문서가 있으면) DUR 연령 금기 1번, e약은요 1번
   - 받은 결과는 --state 폴더에 한 줄씩 쌓는다. 끊겨도 같은 명령이면 받은 품목은 건너뛴다. 실패한 품목은 다음 실행에서 다시 받는다
   - 한도 초과 응답(HTTP 429, LIMITED_NUMBER_OF_SERVICE_REQUESTS…)이 오면 바로 멈춘다
   - 멈추든 끝나든 그때까지 받은 것으로 결과 파일을 다시 쓴다. 실패한 품목은 파일의 failed 목록에 남는다
3) 허가 문서만 다시 받기 (단락 고르기 규칙 permit_document_sections.PICK이 바뀌었을 때. DUR·e약은요는 파일 것 그대로)
    uv run --env-file envs/.local.env python scripts/rag/prefetch_mfds_sources.py refresh-permit --workers 6
    ... --atc J01 M01 N02B  # ATC 앞자리가 맞는 품목만 (허가 데이터 drug_permit.csv의 ATC_CODE)
   - 결과 파일의 품목마다 허가 상세 1번. 받은 허가 문서는 --state 폴더 permit_refresh.jsonl에 쌓아, 끊겨도 이어 받는다
   - 다시 받지 못한 품목은 예전 허가 문서를 그대로 둔다. 파일의 permit_refresh에 받은 수·실패 수를 적는다
4) 순위표에 없는 약 더 받기 (씬지로이드·아스피린프로텍트처럼 공개 통계에 없는 성분)
    uv run --env-file .env python scripts/rag/prefetch_mfds_sources.py add --items 200108429 200401821
   → app/data/mfds_sources_prefetched_extra.json (이미 받은 품목은 두고, 새 품목만 더한다)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.services.guide import easy_drug_info_fields, mfds_drug_info_api, permit_document_sections  # noqa: E402
from app.services.guide.mfds_drug_info_api import (  # noqa: E402
    DUR_AGE_TABOO,
    EASY_DRUG_LIST,
    PERMIT_DETAIL,
    MfdsApiError,
    fetch_dur_age_taboo,
    fetch_easy_drug,
    fetch_permit_document,
)
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, default_permit_index  # noqa: E402
from app.services.guide.unreviewed_drug_reference import (  # noqa: E402
    PREFETCHED_EXTRA_PATH,
    PREFETCHED_FORMAT_VERSION,
    PREFETCHED_PATH,
    UnreviewedSources,
    load_prefetched,
    lookup_enabled,
    sources_to_dict,
)

RANKING_PATH = ROOT / "app" / "data" / "pediatric_drug_ranking_2025.csv"
REFS_PATH = ROOT / "app" / "data" / "drug_refs.json"
DEFAULT_STATE = Path.home() / ".cache" / "pillymate" / "prefetch_mfds_sources"
KST = dt.timezone(dt.timedelta(hours=9))

USAGE_SOURCE = "국민건강보험공단 의약품 사용통계 (nhiss.nhis.or.kr, 공공데이터포털 15128709, 이용허락범위 제한 없음)"
CODE_SOURCE = "건강보험심사평가원 약가마스터 의약품표준코드·의약품주성분 (공공데이터포털 15067462·15067461, 공공누리 제1유형 출처표시)"
RANKING_BASIS = (
    "0~9세(AGE_G=0)·10~19세(AGE_G=10) 원외처방(OUT_IN_HOS=OUT) 명세서 건수, 1~12월 합계. 순위는 나이대마다 따로"
)
AGE_BANDS = {"0": "0~9세", "10": "10~19세"}  # 통계의 AGE_G → 칸 이름 앞머리
ROUTES_TO_FETCH = ("A", "C")  # 내복·외용. 주사(B)·기타(D)는 약봉투 가이드에 거의 나오지 않는다
ROUTE_NAME = {"A": "내복", "B": "주사", "C": "외용", "D": "기타"}
EDI9 = re.compile(r"\d{9}")
QUOTA_MARKERS = ("LIMITED_NUMBER_OF_SERVICE_REQUESTS", "API rate limit exceeded", "EXCEEDS_ERROR")

RANKING_FIELDS = [
    "순위",
    "순위_검수뺌",
    "주성분코드4",
    "성분",
    "투여경로",
    "제형코드",
    "제형",
    "주성분코드9",
    "함량",
    "0~9세_원외_처방건수",
    "0~9세_전체_처방건수",
    "10~19세_순위",
    "10~19세_순위_검수뺌",
    "10~19세_원외_처방건수",
    "10~19세_전체_처방건수",
    "검수문서",
    "품목기준코드",
    "출처연도",
]


# ------------------------------------------------------------------ 1) 순위표


def read_usage(zip_path: Path) -> tuple[dict[str, Counter[str]], str]:
    """성분 4자리별 나이대 건수 {'0~9세_out': 원외, '0~9세_all': 전체, '10~19세_out': …}와 연도."""
    agg: dict[str, Counter[str]] = defaultdict(Counter)
    years: set[str] = set()
    with zipfile.ZipFile(zip_path) as z:
        for name in sorted(n for n in z.namelist() if n.lower().endswith(".csv")):
            with z.open(name) as raw:
                for row in csv.DictReader(io.TextIOWrapper(raw, encoding="cp949")):
                    band = AGE_BANDS.get(row["AGE_G"])
                    if not band:
                        continue
                    years.add(row["STD_YYYYMM"][:4])
                    cnt = float(row["PRSCRPTN_TNDN_CNT"] or 0)
                    agg[row["WK_COMPN_4"]][f"{band}_all"] += cnt
                    if row["OUT_IN_HOS"] == "OUT":
                        agg[row["WK_COMPN_4"]][f"{band}_out"] += cnt
    if len(years) != 1:
        raise SystemExit(f"한 해 파일만 넣어 주세요: {sorted(years)}")
    return agg, years.pop()


def read_cp949_rows(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="cp949", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (v or "").strip() for k, v in row.items()}


@dataclass
class CodeLinks:
    products: dict[str, set[str]]  # 주성분코드 9자리 → 제품코드(보험코드)
    seqs: dict[str, set[str]]  # 주성분코드 9자리 → 품목기준코드
    seq_to_codes: dict[str, set[str]]  # 품목기준코드 → 주성분코드 9자리


def read_stdcode(path: Path) -> CodeLinks:
    links = CodeLinks(defaultdict(set), defaultdict(set), defaultdict(set))
    for r in read_cp949_rows(path):
        code9, product, seq = r["일반명코드(성분명코드)"], r["제품코드(개정후)"], r["품목기준코드"]
        if not code9:
            continue
        if product:
            links.products[code9].add(product)
        if seq:
            links.seqs[code9].add(seq)
            links.seq_to_codes[seq].add(code9)
    return links


def carry_over_links(links: CodeLinks, previous: Path) -> set[str]:
    """지난 순위표에서 품목 → 주성분코드9 연결을 이어받는다. 새 표준코드에 성분코드가 없는 품목만. 이어받은 품목을 돌려준다."""
    carried: set[str] = set()
    with previous.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            codes = row.get("주성분코드9", "").split()
            for seq in row.get("품목기준코드", "").split():
                if seq in links.seq_to_codes:
                    continue  # 새 판에 성분코드가 있으면 새 판을 따른다
                carried.add(seq)
                for code in codes:
                    links.seqs[code].add(seq)
    for code, seqs in links.seqs.items():
        for seq in seqs & carried:
            links.seq_to_codes[seq].add(code)
    return carried


def linked_items(codes: list[str], links: CodeLinks, permit: PermitIngredientIndex) -> list[str]:
    """주성분코드들 → 가이드가 고를 수 있는 허가 품목 (허가 CSV에 성분이 있고 취소되지 않은 것).

    EDI_CODE는 한 칸에 보험코드가 여러 개이거나 빈 품목이 많아, 제품코드 길과 품목기준코드 길을 합친다.
    """
    seqs: set[str] = set()
    for code in codes:
        for product in links.products.get(code, ()):
            seqs |= {it.item_seq for it in permit.by_edi.get(product, [])}
        seqs |= {s for s in links.seqs.get(code, ()) if s in permit.by_seq}
    return sorted(seqs)


def reviewed_by_code4(links: CodeLinks) -> dict[str, list[str]]:
    """검수 문서(status done) → 성분 4자리. 문서의 품목기준코드로 잇는다."""
    out: dict[str, list[str]] = defaultdict(list)
    for d in json.loads(REFS_PATH.read_text(encoding="utf-8"))["drugs"]:
        if d.get("status") != "done":
            continue
        for code4 in sorted({c[:4] for c in links.seq_to_codes.get(str(d.get("item_seq") or ""), ())}):
            out[code4].append(d["key"])
    return out


def band_ranks(
    usage: dict[str, Counter[str]], band: str, reviewed: dict[str, list[str]]
) -> dict[str, tuple[int, int | str]]:
    """나이대 하나의 원외처방 순위 {성분: (순위, 검수 문서 성분을 뺀 순위 또는 '')}. 건수가 같으면 성분코드 순."""
    ranked = sorted((c for c in usage if usage[c][f"{band}_out"] > 0), key=lambda c: (-usage[c][f"{band}_out"], c))
    out: dict[str, tuple[int, int | str]] = {}
    after = 0
    for rank, code4 in enumerate(ranked, 1):
        after += code4 not in reviewed
        out[code4] = (rank, "" if code4 in reviewed else after)
    return out


def build_ranking(usage_zip: Path, stdcode: Path, master: Path, previous: Path | None = None) -> list[dict[str, Any]]:
    usage, year = read_usage(usage_zip)
    names: dict[str, dict[str, str]] = {r["일반명코드"]: r for r in read_cp949_rows(master)}
    by_code4: dict[str, list[str]] = defaultdict(list)
    for code9 in names:
        by_code4[code9[:4]].append(code9)
    links = read_stdcode(stdcode)
    if previous:
        carried = carry_over_links(links, previous)
        print(f"지난 순위표에서 연결을 이어받은 품목 {len(carried)}개 (새 표준코드에 성분코드가 없는 품목)")
    reviewed = reviewed_by_code4(links)
    permit = default_permit_index()

    child, teen = band_ranks(usage, "0~9세", reviewed), band_ranks(usage, "10~19세", reviewed)
    # 0~9세 순위 순서, 그 뒤에 10~19세에만 처방된 성분을 10~19세 순위 순서로
    order = sorted(child, key=lambda c: child[c][0]) + sorted(
        (c for c in teen if c not in child), key=lambda c: teen[c][0]
    )
    rows: list[dict[str, Any]] = []
    for code4 in order:
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for code9 in sorted(by_code4.get(code4, [])):
            groups[(code9[6], code9[7:9])].append(code9)
        title = Counter(names[c]["일반명"] for c in by_code4.get(code4, [])).most_common(1)
        base = {
            "순위": child.get(code4, ("", ""))[0],
            "순위_검수뺌": child.get(code4, ("", ""))[1],
            "주성분코드4": code4,
            "성분": title[0][0] if title else "",
            "0~9세_원외_처방건수": round(usage[code4]["0~9세_out"]),
            "0~9세_전체_처방건수": round(usage[code4]["0~9세_all"]),
            "10~19세_순위": teen.get(code4, ("", ""))[0],
            "10~19세_순위_검수뺌": teen.get(code4, ("", ""))[1],
            "10~19세_원외_처방건수": round(usage[code4]["10~19세_out"]),
            "10~19세_전체_처방건수": round(usage[code4]["10~19세_all"]),
            "검수문서": " / ".join(reviewed.get(code4, [])),
            "출처연도": year,
        }
        if not groups:  # 주성분 마스터에 없는 코드
            rows.append(
                {**base, "투여경로": "", "제형코드": "", "제형": "", "주성분코드9": "", "함량": "", "품목기준코드": ""}
            )
        for (route, form), codes in sorted(groups.items()):
            items = linked_items(codes, links, permit) if route in ROUTES_TO_FETCH else []
            rows.append(
                {
                    **base,
                    "투여경로": ROUTE_NAME.get(route, route),
                    "제형코드": form,
                    "제형": names[codes[0]]["제형"],
                    "주성분코드9": " ".join(codes),
                    "함량": " | ".join(f"{names[c]['함량']}{names[c]['단위']}" for c in codes),
                    "품목기준코드": " ".join(items),
                }
            )
    return rows


def write_ranking(rows: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RANKING_FIELDS)
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------ 2) 원문 받기


def items_to_fetch(ranking: Path, top: int) -> list[str]:
    """0~9세 또는 10~19세 순위_검수뺌 ≤ top인 성분의 내복·외용 묶음에 이어진 품목. 표 순서, 겹치면 한 번."""
    seen: dict[str, None] = {}
    with ranking.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            ranks = [int(r) for r in (row["순위_검수뺌"], row.get("10~19세_순위_검수뺌") or "") if r]
            if not ranks or min(ranks) > top or row["투여경로"] not in ("내복", "외용"):
                continue
            for seq in row["품목기준코드"].split():
                seen.setdefault(seq, None)
    return list(seen)


class QuotaExceededError(RuntimeError):
    pass


class DailyLimitError(RuntimeError):
    pass


def api_of(url: str) -> str:
    if PERMIT_DETAIL in url:
        return "permit"
    if DUR_AGE_TABOO in url:
        return "dur"
    if EASY_DRUG_LIST in url:
        return "easy"
    return "other"


class CallBook:
    """API마다 오늘(KST) 부른 횟수. 파일에 남겨 다음 실행에서도 센다."""

    def __init__(self, path: Path, max_calls: dict[str, int]):
        self.path, self.max_calls = path, max_calls
        self.today = dt.datetime.now(KST).date().isoformat()
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.calls: Counter[str] = Counter(data.get("calls") or {}) if data.get("date") == self.today else Counter()

    def before_request(self, request: httpx.Request) -> None:
        api = api_of(str(request.url))
        if self.calls[api] >= self.max_calls.get(api, 0):
            raise DailyLimitError(f"{api} API 오늘 호출 {self.calls[api]}번 (최대 {self.max_calls.get(api)})")
        self.calls[api] += 1
        self.save()

    def save(self) -> None:
        self.path.write_text(json.dumps({"date": self.today, "calls": dict(self.calls)}), encoding="utf-8")


def check_quota(response: httpx.Response) -> None:
    """한도 초과 응답이면 바로 멈춘다. 공공데이터포털은 200에 XML 오류를 담아 보내기도 한다."""
    response.read()
    text = response.text[:500]
    if response.status_code == 429 or any(m in text for m in QUOTA_MARKERS):
        raise QuotaExceededError(
            f"{api_of(str(response.request.url))} API 한도 초과 응답 (HTTP {response.status_code})"
        )


def fetch_one(client: httpx.Client, item_seq: str) -> tuple[str, UnreviewedSources | None, str]:
    """('ok' | 'missing' | 'failed', 원문, 오류). fetch_sources와 같은 순서·규칙 (e약은요 실패는 허가 문서로 쓴다)."""
    try:
        doc, _ = fetch_permit_document(client, item_seq)
        if not doc or doc.is_empty():
            return "missing", None, ""
        src = UnreviewedSources(doc, fetch_dur_age_taboo(client, item_seq))
        try:
            src.easy = fetch_easy_drug(client, item_seq)
        except (MfdsApiError, httpx.HTTPError) as e:
            return "ok", src, f"e약은요 실패: {e}"
        return "ok", src, ""
    except (MfdsApiError, httpx.HTTPError) as e:
        return "failed", None, str(e)[:200]


def read_state(path: Path) -> dict[str, dict[str, Any]]:
    """받은 기록 (나중 줄이 앞 줄을 덮는다)."""
    out: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                out[entry["item_seq"]] = entry
    return out


def module_hash(module: Any) -> str:
    return hashlib.sha1(Path(module.__file__).read_bytes()).hexdigest()[:12]


def write_output(
    path: Path, state: dict[str, dict[str, Any]], wanted: list[str], args: argparse.Namespace
) -> Counter[str]:
    items, missing, failed = {}, [], []
    for seq in wanted:
        entry = state.get(seq)
        if not entry:
            continue
        if entry["status"] == "ok":
            items[seq] = {"fetched_at": entry["fetched_at"], **entry["data"]}
        elif entry["status"] == "missing":
            missing.append(seq)
        else:
            failed.append({"item_seq": seq, "error": entry.get("error", ""), "tried_at": entry["fetched_at"]})
    data = {
        "format_version": PREFETCHED_FORMAT_VERSION,
        "created_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "source": {
            "ranking": str(args.ranking.relative_to(ROOT)) if args.ranking.is_relative_to(ROOT) else str(args.ranking),
            "ranking_basis": RANKING_BASIS,
            "ranking_sources": [USAGE_SOURCE, CODE_SOURCE],
            "top": args.top,
            "routes": [ROUTE_NAME[r] for r in ROUTES_TO_FETCH],
            "apis": [PERMIT_DETAIL, DUR_AGE_TABOO, EASY_DRUG_LIST],
            "note": "검수 전 정보. 용법·용량 문서는 받지 않음 (NFR-SAFE-002)",
        },
        "parser": {  # 파싱 규칙이 바뀌면 다시 받는다 (python ... fetch --refetch)
            "permit_document_sections": module_hash(permit_document_sections),
            "easy_drug_info_fields": module_hash(easy_drug_info_fields),
            "mfds_drug_info_api": module_hash(mfds_drug_info_api),
        },
        "wanted": len(wanted),
        "items": items,
        "missing": missing,
        "failed": failed,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    tmp.replace(path)
    return Counter(
        ok=len(items),
        missing=len(missing),
        failed=len(failed),
        not_yet=len(wanted) - len(items) - len(missing) - len(failed),
    )


def run_fetch(args: argparse.Namespace) -> None:
    wanted = items_to_fetch(args.ranking, args.top)
    args.state.mkdir(parents=True, exist_ok=True)
    progress = args.state / "progress.jsonl"
    state = {} if args.refetch else read_state(progress)
    todo = [s for s in wanted if state.get(s, {}).get("status") not in ("ok", "missing")]
    if args.limit:
        todo = todo[: args.limit]
    print(
        f"받을 품목 {len(wanted)}개 (0~9세·10~19세 순위_검수뺌 ≤ {args.top}, 내복·외용) / 이번에 받을 것 {len(todo)}개"
    )
    print(f"예상 호출: 허가 {len(todo)}번, DUR·e약은요 각각 최대 {len(todo)}번 (허가 문서가 없으면 그 품목은 1번)")
    if args.dry_run:
        return
    if not lookup_enabled():
        raise SystemExit("MFDS_API_KEY가 없어요 (--env-file로 넘겨 주세요)")

    book = CallBook(
        args.state / "calls.json", {"permit": args.max_calls, "dur": args.max_calls, "easy": args.max_calls}
    )
    today = dt.datetime.now(KST).date().isoformat()
    stopped = ""
    done = Counter()
    hooks = {"request": [book.before_request], "response": [check_quota]}
    with httpx.Client(timeout=args.timeout, event_hooks=hooks) as client, progress.open("a", encoding="utf-8") as log:
        for i, seq in enumerate(todo, 1):
            try:
                status, src, error = fetch_one(client, seq)
            except (QuotaExceededError, DailyLimitError) as e:
                stopped = str(e)
                break
            entry = {"item_seq": seq, "status": status, "fetched_at": today, "error": error}
            if src:
                entry["data"] = sources_to_dict(src)
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            log.flush()
            state[seq] = entry
            done[status] += 1
            if i % 50 == 0:
                print(f"  {i}/{len(todo)} {dict(done)} 오늘 호출 {dict(book.calls)}")
            time.sleep(args.interval)
    counts = write_output(args.out, state, wanted, args)
    print(f"이번 실행: {dict(done)} / 오늘 호출 {dict(book.calls)}")
    print(f"결과 파일 {args.out}: {dict(counts)}")
    failed = [s for s in wanted if state.get(s, {}).get("status") == "failed"]
    if failed:
        print(
            f"실패한 품목 {len(failed)}개 (다음 실행에서 다시 받아요): {' '.join(failed[:30])}{' …' if len(failed) > 30 else ''}"
        )
    if stopped:
        print(f"멈춤: {stopped}. 내일 같은 명령으로 이어 받아요.")
        raise SystemExit(2)


def run_add(args: argparse.Namespace) -> None:
    """품목기준코드를 직접 넘겨 추가 파일에 더한다. 두 파일에 이미 있는 품목은 받지 않는다."""
    if not lookup_enabled():
        raise SystemExit("MFDS_API_KEY가 없어요 (--env-file로 넘겨 주세요)")
    out: Path = args.out
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    items: dict[str, Any] = dict(data.get("items") or {})
    main = load_prefetched(PREFETCHED_PATH)
    todo = [s for s in dict.fromkeys(args.items) if s not in items and s not in main.items]
    today = dt.datetime.now(KST).date().isoformat()
    result: Counter[str] = Counter()
    with httpx.Client(timeout=args.timeout, event_hooks={"response": [check_quota]}) as client:
        for seq in todo:
            status, src, error = fetch_one(client, seq)
            result[status] += 1
            print(f"  {seq} {status} {src.doc.item_name if src else ''} {error}".rstrip())
            if src:
                items[seq] = {"fetched_at": today, **sources_to_dict(src)}
            time.sleep(args.interval)
    new = {
        "format_version": PREFETCHED_FORMAT_VERSION,
        "created_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "items": items,
        "missing": [],
    }
    out.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{out}: 전체 {len(items)}품목, 이번 {dict(result)}, 이미 있어 건너뜀 {len(set(args.items)) - len(todo)}")


def run_refresh_permit(args: argparse.Namespace) -> None:  # noqa: C901
    """결과 파일의 허가 문서(doc)만 다시 받아 바꾼다. DUR 연령 금기·e약은요는 그대로."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    with gzip.open(args.out, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    seqs = sorted(data["items"])
    if args.atc:
        with (ROOT / "app" / "data" / "drug_permit.csv").open(encoding="utf-8-sig") as fh:
            atc = {r["ITEM_SEQ"]: (r.get("ATC_CODE") or "") for r in csv.DictReader(fh)}
        seqs = [q for q in seqs if atc.get(q, "").startswith(tuple(args.atc))]
    args.state.mkdir(parents=True, exist_ok=True)
    log_path = args.state / "permit_refresh.jsonl"
    hash_now = module_hash(permit_document_sections)
    done: dict[str, dict[str, Any]] = {}
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            e = json.loads(line) if line.strip() else None
            if e and e.get("parser") == hash_now:
                done[e["item_seq"]] = e
    todo = [q for q in seqs if q not in done or done[q]["status"] == "failed"]
    if args.limit:
        todo = todo[: args.limit]
    print(f"허가 문서 다시 받을 품목 {len(seqs)}개 / 이번에 받을 것 {len(todo)}개 (동시에 {args.workers}개)")
    if args.dry_run:
        return
    if not lookup_enabled():
        raise SystemExit("MFDS_API_KEY가 없어요 (--env-file로 넘겨 주세요)")
    book = CallBook(args.state / "calls.json", {"permit": args.max_calls, "dur": 0, "easy": 0})
    hooks = {"request": [book.before_request], "response": [check_quota]}
    today = dt.datetime.now(KST).date().isoformat()
    stopped = ""

    def one(client: httpx.Client, seq: str) -> dict[str, Any]:
        try:
            doc, _ = fetch_permit_document(client, seq)
        except (MfdsApiError, httpx.HTTPError) as e:
            return {"item_seq": seq, "status": "failed", "error": str(e)[:200]}
        if not doc or doc.is_empty():
            return {"item_seq": seq, "status": "failed", "error": "허가 문서가 비어 있음 (예전 것 유지)"}
        return {"item_seq": seq, "status": "ok", "doc": sources_to_dict(UnreviewedSources(doc, ""))["doc"]}

    n = 0
    with (
        httpx.Client(timeout=args.timeout, event_hooks=hooks) as client,
        log_path.open("a", encoding="utf-8") as log,
        ThreadPoolExecutor(max_workers=args.workers) as pool,
    ):
        futures = [pool.submit(one, client, q) for q in todo]
        try:
            for fut in as_completed(futures):
                e = {**fut.result(), "fetched_at": today, "parser": hash_now}
                log.write(json.dumps(e, ensure_ascii=False) + "\n")
                log.flush()
                done[e["item_seq"]] = e
                n += 1
                if n % 100 == 0:
                    ok = sum(1 for x in done.values() if x["status"] == "ok")
                    print(f"  {n}/{len(todo)} 받음 {ok} / 오늘 허가 호출 {book.calls['permit']}", flush=True)
        except (QuotaExceededError, DailyLimitError) as e:
            stopped = str(e)
            for f_ in futures:
                f_.cancel()
    ok = [q for q in seqs if done.get(q, {}).get("status") == "ok"]
    for q in ok:
        data["items"][q]["doc"] = done[q]["doc"]
        data["items"][q]["permit_fetched_at"] = done[q]["fetched_at"]
    failed = [q for q in seqs if done.get(q, {}).get("status") == "failed"]
    data["permit_refresh"] = {
        "at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "parser": hash_now,
        "atc": args.atc or [],
        "refreshed": len(ok),
        "failed": len(failed),
        "not_yet": len(seqs) - len(ok) - len(failed),
        "total_items": len(data["items"]),
    }
    if len(ok) == len(data["items"]):  # 모든 품목을 새 규칙으로 받았을 때만 파서 기록을 바꾼다
        data["parser"]["permit_document_sections"] = hash_now
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    tmp.replace(args.out)
    print(f"결과 파일 {args.out}: {data['permit_refresh']}")
    if failed:
        print(
            f"실패 {len(failed)}개 (같은 명령으로 다시 받아요): {' '.join(failed[:20])}{' …' if len(failed) > 20 else ''}"
        )
    if stopped:
        print(f"멈춤: {stopped}")
        raise SystemExit(2)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rank", help="공식 처방 통계 → 순위표 CSV")
    r.add_argument(
        "--usage-zip", type=Path, required=True, help="국민건강보험공단 의약품 사용통계 연도 zip (MEDICINE_YYYY)"
    )
    r.add_argument("--stdcode", type=Path, required=True, help="심평원 약가마스터 의약품표준코드 CSV")
    r.add_argument("--master", type=Path, required=True, help="심평원 약가마스터 의약품주성분 CSV")
    r.add_argument("--out", type=Path, default=RANKING_PATH)
    r.add_argument(
        "--previous", type=Path, help="지난 순위표 CSV. 새 표준코드에서 성분코드가 빈 품목은 이 표의 연결을 이어받는다"
    )
    f = sub.add_parser("fetch", help="순위표 → 식약처 원문 파일")
    f.add_argument("--ranking", type=Path, default=RANKING_PATH)
    f.add_argument("--top", type=int, default=100, help="검수 문서를 뺀 순위 몇 위까지 (기본 100)")
    f.add_argument("--out", type=Path, default=PREFETCHED_PATH)
    f.add_argument("--state", type=Path, default=DEFAULT_STATE, help="받은 기록·호출 수를 남길 폴더 (저장소 밖)")
    f.add_argument("--max-calls", type=int, default=10000, help="API마다 하루 최대 호출 수 (허가·DUR·e약은요 각각)")
    f.add_argument("--interval", type=float, default=0.3, help="품목 사이 쉬는 초")
    f.add_argument("--timeout", type=float, default=15.0)
    f.add_argument("--limit", type=int, default=0, help="이번 실행에서 받을 품목 수 (0이면 전부)")
    f.add_argument("--refetch", action="store_true", help="받은 기록을 무시하고 처음부터 (파싱 규칙이 바뀌었을 때)")
    f.add_argument("--dry-run", action="store_true")
    g = sub.add_parser("refresh-permit", help="결과 파일의 허가 문서만 다시 받기 (단락 고르기 규칙이 바뀌었을 때)")
    g.add_argument("--out", type=Path, default=PREFETCHED_PATH)
    g.add_argument("--state", type=Path, default=DEFAULT_STATE)
    g.add_argument("--atc", nargs="*", default=[], help="ATC 앞자리가 맞는 품목만 (예: J01 M01)")
    g.add_argument("--workers", type=int, default=4, help="동시에 부르는 수")
    g.add_argument("--max-calls", type=int, default=10000, help="허가 API 하루 최대 호출 수")
    g.add_argument("--timeout", type=float, default=60.0)
    g.add_argument("--limit", type=int, default=0)
    g.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("add", help="순위표에 없는 품목을 추가 파일에 더하기")
    a.add_argument("--items", nargs="+", required=True, help="품목기준코드")
    a.add_argument("--out", type=Path, default=PREFETCHED_EXTRA_PATH)
    a.add_argument("--interval", type=float, default=0.3)
    a.add_argument("--timeout", type=float, default=40.0)
    args = ap.parse_args()

    if args.cmd == "rank":
        rows = build_ranking(
            args.usage_zip.expanduser(),
            args.stdcode.expanduser(),
            args.master.expanduser(),
            args.previous.expanduser() if args.previous else None,
        )
        write_ranking(rows, args.out)
        codes = {r["주성분코드4"] for r in rows}
        items = {s for r in rows for s in r["품목기준코드"].split()}
        print(f"{args.out}: {len(rows)}줄, 성분 {len(codes)}개, 이어진 품목 {len(items)}개")
    elif args.cmd == "refresh-permit":
        run_refresh_permit(args)
    elif args.cmd == "add":
        run_add(args)
    else:
        run_fetch(args)


if __name__ == "__main__":
    main()
