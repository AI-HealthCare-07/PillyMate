"""같은 처방의 처방전·약봉투로 만든 가이드 카드 문장(먹이는 법·주의·보관)을 실제 Claude Haiku로 만들어 비교한다.

1) 생성 (돈이 드는 단계. 응답은 JSON으로 저장해 같은 칸을 다시 부르지 않는다)
    uv run --env-file envs/.local.env python -m ocr.tools.compare_rx_bag_guide_cards_with_haiku generate \
        --variant after --runs 2 --cache-dir <폴더> [--max-new-calls 5] [--budget-usd 2] [--cases 건별나이병명.json]
    # --cases는 measure_rx_bag_guide_gap의 --cases와 같다. 저장된 결과와 나이·병명이 다르면 멈춘다 (다른 --cache-dir를 쓴다)
    # 고치기 전 코드: 그 커밋의 worktree를 PYTHONPATH 맨 앞에 두고 이 파일 경로로 실행 (--variant before --runs 1)

2) 비교 (LLM을 부르지 않음. measure_rx_bag_guide_gap의 --json 결과로 약을 짝짓는다)
    uv run python -m ocr.tools.compare_rx_bag_guide_cards_with_haiku report --cache-dir <폴더> \
        --pairs after=<고친뒤.json> --pairs before=<고치기전.json> [--markdown 표.md] [--json 결과.json]

생성 흐름은 measure_rx_bag_guide_gap과 같다 (가짜 DB 행 → BE guide_inputs → service.generate_guide).
다른 점은 call_llm 자리에 실제 llm_client.call_haiku를 넣는 것뿐이다. 재시도(generate의 retries)도 그대로 두고,
재시도 호출도 1회로 센다. 토큰 수는 llm_client가 남기는 'LLM usage' 로그에서 읽는다(코드는 고치지 않음).

비교 방법 (의미가 같은지 짐작하지 않는다)
- 흔들림 기준: 같은 문서를 2번 돌린 두 카드의 글자 유사도. 처방전·약봉투 사이 유사도가 기준보다 0.1 넘게 낮을 때만 '문장 차이'.
  고치기 전은 1번만 돌리므로 같은 약 쌍의 고친 뒤 기준을 대신 쓴다.
- 사실 낱말: 보관(냉장·실온·차광·안내 문구), 간격 시간 숫자, 제형 요령(흔들·녹여·계량·씹어), 나이 조건, 약사 확인.
  한쪽에서는 모든 실행에 나오고 다른 쪽에서는 한 번도 안 나오면 '다름', 실행마다 나왔다 안 나왔다 하면 '판단 보류'.
  낱말이 같아도 뜻이 같은지는 사람이 확인한다 (예: '실온'과 '1~30℃').

개발용 측정 도구다. app/ 코드는 읽기만 한다. API 키 값은 출력하지 않는다.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import itertools
import json
import logging
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):  # 파일 경로로 실행(고치기 전 worktree)할 때 같은 폴더의 측정 도구를 찾게 한다
    sys.path.append(str(Path(__file__).resolve().parent))
    import measure_rx_bag_guide_gap as gap  # type: ignore[import-not-found]
else:
    from ocr.tools import measure_rx_bag_guide_gap as gap

# Claude Haiku 5.5 요금 (프롬프트 10만 토큰 이하, 백만 토큰당 달러). 캐시는 쓰지 않는다.
PRICE_INPUT_PER_MTOK = 0.10
PRICE_OUTPUT_PER_MTOK = 0.50
CARD_TEXT_KEYS = ("purpose", "how_to_give", "cautions", "common_side_effects", "storage")
NOISE_MARGIN = 0.10


def cost_of(usage: dict[str, int]) -> float:
    return (usage.get("input", 0) * PRICE_INPUT_PER_MTOK + usage.get("output", 0) * PRICE_OUTPUT_PER_MTOK) / 1e6


# ---------------------------------------------------------------- 1. 생성


class UsageCapture(logging.Handler):
    """llm_client의 'LLM usage(...): input=… output=…' 로그를 호출한 스레드별로 잡는다."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.local = threading.local()

    def emit(self, record: logging.LogRecord) -> None:
        if str(record.msg).startswith("LLM usage") and record.args:
            _, inp, out, cw, cr, stop = record.args  # type: ignore[misc]
            self.local.last = {"input": inp, "output": out, "cache_write": cw or 0, "cache_read": cr or 0, "stop": stop}


class BudgetStopError(Exception):
    pass


class Ledger:
    """새로 부른 횟수·토큰·비용을 세고, 상한을 넘기 전에 멈춘다."""

    def __init__(self, budget_usd: float, max_new_calls: int | None, spent_before: float, calls_before: int):
        self.budget, self.max_new = budget_usd, max_new_calls
        self.spent, self.calls_total = spent_before, calls_before
        self.new_calls, self.new_usage = 0, {"input": 0, "output": 0}
        self.lock = threading.Lock()

    def reserve(self) -> None:
        with self.lock:
            per_call = self.spent / self.calls_total if self.calls_total else 0.005  # 첫 호출 전 어림값
            if self.max_new is not None and self.new_calls >= self.max_new:
                raise BudgetStopError(f"이번 실행 새 호출 상한 {self.max_new}회")
            if self.spent + per_call > self.budget:
                raise BudgetStopError(f"누적 ${self.spent:.4f} + 1회 ${per_call:.4f} > 상한 ${self.budget}")
            self.new_calls += 1

    def add(self, usage: dict[str, Any]) -> None:
        with self.lock:
            self.calls_total += 1
            self.spent += cost_of(usage)
            for k in ("input", "output"):
                self.new_usage[k] += usage.get(k, 0)


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def cached_llm(cache: Path, ledger: Ledger, capture: UsageCapture, call_haiku):
    """attempt마다 파일 하나. 있으면 다시 부르지 않고 저장된 답(또는 저장된 실패)을 돌려준다."""
    attempt = itertools.count()

    def call(system: str, user: str) -> dict[str, Any]:
        path = cache.with_name(f"{cache.stem}_attempt{next(attempt)}.json")
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["user_sha"] != _sha(user) or saved["system_sha"] != _sha(system):
                raise RuntimeError(f"저장된 응답의 입력이 지금과 다름: {path}")
            if saved.get("error"):
                raise ValueError(saved["error"])
            return saved["output"]
        ledger.reserve()
        capture.local.last = None
        started = time.monotonic()
        record: dict[str, Any] = {"system_sha": _sha(system), "user_sha": _sha(user)}
        try:
            record["output"] = call_haiku(system, user)
        except ValueError as e:  # LLMCallError 포함. generate()가 다시 시도하거나 fallback으로 간다
            record["error"] = f"{type(e).__name__}: {e}"
        record["seconds"] = round(time.monotonic() - started, 1)
        record["usage"] = capture.local.last or {"input": 0, "output": 0, "note": "usage 로그 없음(호출 전 실패)"}
        ledger.add(record["usage"])
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        if record.get("error"):
            raise ValueError(record["error"])
        return record["output"]

    return call


def documents(responses_dir: Path, cases: dict[str, Any] | None = None) -> list[tuple[Path, Any, Any]]:
    """[(사진 경로, 처방일, 건 나이·병명)] — 쌍의 두 문서는 처방전 날짜·같은 건으로 맞춘다 (measure_rx_bag_guide_gap과 같음)."""
    out = []
    for rx_path in sorted(responses_dir.glob("rx*_*.json")):
        num = re.search(r"_(\d+)_", rx_path.name).group(1)  # type: ignore[union-attr]
        case = gap.case_for(cases or {}, num)
        bag = next(responses_dir.glob(f"{rx_path.name.split('_')[0].replace('rx', 'bag')}_{num}_*.json"))
        saved = json.loads(rx_path.read_text(encoding="utf-8"))
        rx_date = gap.build_result_from_fields(saved["fields"], saved["source_type"]).get("prescription_date")
        date = gap.dt.date.fromisoformat(rx_date) if rx_date else None
        out += [(rx_path, date, case), (bag, date, case)]
    gap.check_cases_used(cases or {}, {path.name.split("_")[1] for path, _, _ in out})
    return out


def generate_one(
    path: Path, date: Any, case: Any, run: int, out_dir: Path, ledger: Ledger, capture: UsageCapture, haiku
) -> dict:
    """사진 1장·1번 실행 → 카드 문장. 결과 파일이 이미 있으면 그것을 읽는다 (나이·병명이 다르면 멈춘다)."""
    result_path = out_dir / f"{path.stem}_run{run}.json"
    if result_path.exists():
        done = json.loads(result_path.read_text(encoding="utf-8"))
        if done.get("case") != case:
            raise RuntimeError(f"저장된 결과의 나이·병명이 지금과 다름 (다른 --cache-dir를 쓴다): {result_path}")
        return done
    saved = json.loads(path.read_text(encoding="utf-8"))
    result = gap.build_result_from_fields(saved["fields"], saved["source_type"])
    child, p, rows = gap.fake_rows(result, saved["source_type"], date, case)
    child_d, prescription_d, meds_d = gap.be.guide_inputs(child, p, rows)
    prompt_box: dict[str, str] = {}
    llm = cached_llm(out_dir / "calls" / f"{path.stem}_run{run}.json", ledger, capture, haiku)

    def spy(system: str, user: str):
        prompt_box["user"] = user
        return llm(system, user)

    guide = gap.service.generate_guide(child_d, prescription_d, meds_d, call_llm=spy)
    prompt_path = out_dir / "prompts" / f"{path.stem}.txt"
    if prompt_box.get("user") and not prompt_path.exists():
        prompt_path.write_text(prompt_box["user"], encoding="utf-8")
    cards = [
        {
            "medication_id": c["medication_id"],
            "name": c["name"],
            **{k: c.get(k) for k in CARD_TEXT_KEYS},
            "pharmacist_check": c.get("pharmacist_check"),
        }
        for c in guide["medications"]
    ]
    out = {
        "photo": path.stem,
        "run": run,
        "status": guide["status"],
        "user_sha": _sha(prompt_box.get("user", "")),
        "cards": cards,
    }
    if case:
        out["case"] = case  # 없으면 적지 않아, --cases 없이 만든 예전 결과 파일과 모양이 같다
    result_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def cmd_generate(args: argparse.Namespace) -> None:
    from app.services.guide import llm_client  # 키가 필요할 때만

    logging.basicConfig(level=logging.WARNING)
    capture = UsageCapture()
    logging.getLogger(llm_client.__name__).addHandler(capture)
    logging.getLogger(llm_client.__name__).setLevel(logging.INFO)
    out_dir = args.cache_dir / args.variant
    for sub in ("calls", "prompts"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    # 이미 쓴 돈은 모든 variant의 저장된 호출에서 다시 센다 (상한은 전체 기준)
    old = [json.loads(f.read_text(encoding="utf-8")) for f in args.cache_dir.glob("*/calls/*.json")]
    ledger = Ledger(args.budget_usd, args.max_new_calls, sum(cost_of(r["usage"]) for r in old), len(old))
    docs = documents(args.responses_dir, gap.load_cases(args.cases))
    if args.limit_docs:
        docs = docs[: args.limit_docs]
    jobs = [(p, d, c, r) for r in range(args.runs) for p, d, c in docs]
    stopped = None
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(generate_one, p, d, c, r, out_dir, ledger, capture, llm_client.call_haiku)
            for p, d, c, r in jobs
        ]
        for f in futures:
            try:
                f.result()
            except BudgetStopError as e:
                stopped = str(e)
    done = len(list(out_dir.glob("*_run*.json")))
    print(
        f"[{args.variant}] 결과 {done}/{len(jobs)}개 · 이번 새 호출 {ledger.new_calls}회 "
        f"(입력 {ledger.new_usage['input']:,} / 출력 {ledger.new_usage['output']:,} 토큰)"
    )
    print(f"전체 누적 호출 {ledger.calls_total}회 · 누적 비용 ${ledger.spent:.4f} (상한 ${args.budget_usd})")
    if ledger.calls_total:
        print(
            f"1회 평균 ${ledger.spent / ledger.calls_total:.5f} → 150회 예상 ${ledger.spent / ledger.calls_total * 150:.3f}"
        )
    if stopped:
        print(f"멈춤: {stopped}")


# ---------------------------------------------------------------- 2. 비교

STORAGE_FACTS = {
    "냉장": ("냉장",),
    "실온": ("실온", "1~30", "1-30", "상온"),
    "차광": ("차광", "빛을 피", "직사광선"),
    "냉장 금지": ("냉장 보관하지", "냉장하지", "냉장금지", "냉장 금지", "얼리지"),
    "안내 문구": ("설명서에 적힌 방법대로",),
}
TIP_FACTS = {
    "흔들기": ("흔들",),
    "녹이기·타기": ("녹여", "녹인", "녹이", "물에 타", "타서"),
    "계량": ("계량",),
    "씹기": ("씹어", "씹은", "씹기"),
    "끝까지 복용": ("끝까지",),
    "졸음": ("졸음", "졸릴"),
    "공복·식후": ("공복", "식후", "식전", "식사"),
}


def facts_of(card: dict[str, Any]) -> set[str]:
    """카드 문장에서 뽑은 사실 낱말. 뜻이 같은지는 판단하지 않는다 (낱말이 있고 없음만)."""
    text = " ".join(
        " ".join(v) if isinstance(v, list) else str(v or "")
        for k, v in card.items()
        if k in ("how_to_give", "cautions", "storage")
    )
    storage = str(card.get("storage") or "")
    out = {f"보관:{k}" for k, words in STORAGE_FACTS.items() if any(w in storage for w in words)}
    out |= {f"요령:{k}" for k, words in TIP_FACTS.items() if any(w in text for w in words)}
    out |= {f"간격:{n}시간" for n in re.findall(r"(\d+(?:\s*~\s*\d+)?)\s*시간", text)}
    out |= {f"나이:{n}{u}" for n, u in re.findall(r"(\d+)\s*(개월|세)", text)}
    if (card.get("pharmacist_check") or {}).get("needed"):
        out.add("약사 확인")
    return out


def card_text(card: dict[str, Any], keys: tuple[str, ...]) -> str:
    parts = []
    for k in keys:
        v = card.get(k)
        parts.append(" ".join(v) if isinstance(v, list) else str(v or ""))
    return " / ".join(parts)


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def load_runs(cache_dir: Path, variant: str) -> dict[str, list[dict]]:
    runs: dict[str, list[dict]] = {}
    for f in sorted((cache_dir / variant).glob("*_run*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        runs.setdefault(r["photo"], []).append(r)
    return runs


def card_for(run: dict, medication_id: int) -> dict:
    return next(c for c in run["cards"] if c["medication_id"] == medication_id)


TEXT_FIELDS = {"how_to_give": ("how_to_give",), "cautions": ("cautions",), "storage": ("storage",)}


def compare_variant(pairs_json: dict, runs: dict[str, list[dict]], noise_from: dict | None) -> list[dict]:
    """약 쌍마다: 칸별 유사도(처방전↔약봉투, 같은 문서끼리), 사실 낱말 차이."""
    rows = []
    for p in pairs_json["pairs"]:
        rx_runs, bag_runs = runs.get(p.get("rx_photo"), []), runs.get(p.get("bag_photo"), [])
        if not rx_runs or not bag_runs:
            continue
        for mp in p["med_pairs"]:
            rx_id, bag_id = mp["rx"]["medication_id"], mp["bag"]["medication_id"]
            rx_cards = [card_for(r, rx_id) for r in rx_runs]
            bag_cards = [card_for(r, bag_id) for r in bag_runs]
            row: dict[str, Any] = {
                "pair": p["pair"],
                "rx_name": mp["rx"]["name"],
                "bag_name": mp["bag"]["name"],
                "status": [r["status"] for r in rx_runs + bag_runs],
                "fields": {},
            }
            for field, keys in TEXT_FIELDS.items():
                cross = [similarity(card_text(a, keys), card_text(b, keys)) for a in rx_cards for b in bag_cards]
                within = [
                    similarity(card_text(a, keys), card_text(b, keys))
                    for cards in (rx_cards, bag_cards)
                    for a, b in itertools.combinations(cards, 2)
                ]
                if not within and noise_from:  # 고치기 전: 같은 약 쌍의 고친 뒤 흔들림을 대신 쓴다
                    ref = noise_from.get((p["pair"], mp["rx"]["name"]))
                    within = (
                        [ref["fields"][field]["within"]] if ref and ref["fields"][field]["within"] is not None else []
                    )
                w = min(within) if within else None
                c = sum(cross) / len(cross)
                row["fields"][field] = {
                    "cross": round(c, 3),
                    "within": round(w, 3) if w is not None else None,
                    "text_diff": (w is not None and c < w - NOISE_MARGIN),
                    "noise_source": "same_variant" if len(rx_cards) > 1 else ("after" if within else None),
                }
            rx_facts, bag_facts = [facts_of(c) for c in rx_cards], [facts_of(c) for c in bag_cards]
            stable_rx, stable_bag = set.intersection(*rx_facts), set.intersection(*bag_facts)
            any_rx, any_bag = set.union(*rx_facts), set.union(*bag_facts)
            row["facts"] = {
                "rx_only": sorted(stable_rx - any_bag),
                "bag_only": sorted(stable_bag - any_rx),
                "held": sorted((any_rx ^ any_bag) - (stable_rx - any_bag) - (stable_bag - any_rx)),
                "same": sorted(stable_rx & stable_bag),
            }
            row["examples"] = {
                "rx": {k: rx_cards[0].get(k) for k in ("how_to_give", "cautions", "storage", "pharmacist_check")},
                "bag": {k: bag_cards[0].get(k) for k in ("how_to_give", "cautions", "storage", "pharmacist_check")},
            }
            rows.append(row)
    return rows


def cmd_report(args: argparse.Namespace) -> None:
    pairs = dict(x.split("=", 1) for x in args.pairs)
    result: dict[str, Any] = {}
    noise: dict | None = None
    for variant in sorted(pairs, key=lambda v: v != "after"):  # after 먼저 (before가 흔들림 기준을 빌림)
        rows = compare_variant(
            json.loads(Path(pairs[variant]).read_text(encoding="utf-8")), load_runs(args.cache_dir, variant), noise
        )
        if variant == "after":
            noise = {(r["pair"], r["rx_name"]): r for r in rows}
        result[variant] = rows
    lines = []
    for variant, rows in result.items():
        n = len(rows)
        lines += [
            f"### {variant} (약 쌍 {n})",
            "",
            "| 칸 | 문장 차이 (흔들림 기준 넘음) | 평균 유사도 처방전↔약봉투 | 평균 흔들림 기준 |",
            "|---|---|---|---|",
        ]
        for field in TEXT_FIELDS:
            vals = [r["fields"][field] for r in rows]
            within = [v["within"] for v in vals if v["within"] is not None]
            lines.append(
                f"| {field} | {sum(v['text_diff'] for v in vals)} | "
                f"{sum(v['cross'] for v in vals) / max(n, 1):.2f} | "
                f"{(sum(within) / len(within)) if within else float('nan'):.2f} |"
            )
        lines += ["", "| 쌍 | 약 | 처방전에만 | 약봉투에만 | 판단 보류 |", "|---|---|---|---|---|"]
        for r in rows:
            f = r["facts"]
            if f["rx_only"] or f["bag_only"] or f["held"]:
                lines.append(
                    f"| {r['pair']} | {r['rx_name']} | {', '.join(f['rx_only']) or '-'} | "
                    f"{', '.join(f['bag_only']) or '-'} | {', '.join(f['held']) or '-'} |"
                )
        lines.append("")
    md = "\n".join(lines)
    print(md)
    if args.markdown:
        args.markdown.write_text(md + "\n", encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--variant", required=True)
    g.add_argument("--runs", type=int, required=True)
    g.add_argument("--cache-dir", type=Path, required=True)
    g.add_argument("--responses-dir", type=Path, default=gap.DEFAULT_RESPONSES_DIR)
    g.add_argument("--budget-usd", type=float, default=2.0)
    g.add_argument("--max-new-calls", type=int)
    g.add_argument("--limit-docs", type=int, help="앞에서부터 이 수의 문서만 (처음 시험 호출용)")
    g.add_argument("--workers", type=int, default=4)
    g.add_argument("--cases", type=Path, help="건 번호별 나이·병명 JSON (measure_rx_bag_guide_gap --cases와 같음)")
    r = sub.add_parser("report")
    r.add_argument("--cache-dir", type=Path, required=True)
    r.add_argument("--pairs", action="append", required=True, help="variant=measure_rx_bag_guide_gap --json 결과")
    r.add_argument("--markdown", type=Path)
    r.add_argument("--json", type=Path)
    args = ap.parse_args()
    cmd_generate(args) if args.cmd == "generate" else cmd_report(args)


if __name__ == "__main__":
    main()
