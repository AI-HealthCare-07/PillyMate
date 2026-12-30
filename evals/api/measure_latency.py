"""API 응답시간(P50·P95·P99)을 잰다. 로컬 측정 서버에서만 실행한다. 실행 방법은 같은 폴더의 README.md.

- api:   외부 AI를 부르지 않는 API를 동시 요청 수별로 잰다.
- guide: 모의 LLM으로 가이드 여러 건을 한 건씩, 그리고 동시에 만들어 걸린 시간을 견준다.
         동시에 만드는 동안 다른 API의 응답시간도 잰다.
"""

import argparse
import asyncio
import json
import math
import platform
import random
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx

from evals.api.seed_perf_data import GUARDIANS, PASSWORD, email_of

LIMIT_SECONDS = 3.0
Call = Callable[[httpx.AsyncClient, dict[str, Any]], Awaitable[httpx.Response]]


def percentile(values: list[float], percent: float) -> float:
    """가장 가까운 순위 방식. 값을 지어내지 않고 실제로 잰 값 하나를 고른다."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * percent / 100) - 1)]


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def get(path: str) -> Call:
    return lambda client, user: client.get(path.format(**user), headers=user["headers"])


def send(method: str, path: str, body: Callable[[dict[str, Any]], dict[str, Any]]) -> Call:
    return lambda client, user: client.request(
        method, path.format(**user), headers=user["headers"], json=body(user) if body else None
    )


def dose_body(user: dict[str, Any]) -> dict[str, Any]:
    item = {"medication_id": user["medication"], "slot": "아침", "is_taken": random.random() < 0.5}
    return {"dose_date": today().isoformat(), "items": [item]}


CALLS: dict[str, Call] = {
    "POST /auth/login": lambda client, user: client.post(
        "/auth/login", json={"email": user["email"], "password": PASSWORD}
    ),
    "GET /me": get("/me"),
    "GET /children": get("/children"),
    "GET /children/versions": get("/children/versions"),
    "GET /children/{id}/prescriptions": get("/children/{child}/prescriptions"),
    "GET /prescriptions/{id}": get("/prescriptions/{prescription}"),
    "GET /prescriptions/{id}/guide": get("/prescriptions/{guided}/guide"),
    "GET /children/{id}/doses": get("/children/{child}/doses"),
    "GET /children/{id}/alarms": get("/children/{child}/alarms"),
    "GET /children/{id}/health-records": get("/children/{child}/health-records"),
    "GET /children/{id}/home-medications": get("/children/{child}/home-medications"),
    "GET /children/{id}/medication-interactions": get("/children/{child}/medication-interactions"),
    "GET /children/{id}/allergy-warnings": get("/children/{child}/allergy-warnings"),
    "GET /children/{id}/consents": get("/children/{child}/consents"),
    "GET /prescriptions/{id}/chat": get("/prescriptions/{guided}/chat"),
    "GET /caregivers": get("/caregivers"),
    "GET /drugs/search": get("/drugs/search?q=타이레놀"),
    "PUT /prescriptions/{id}/doses": send("PUT", "/prescriptions/{prescription}/doses", dose_body),
    "PATCH /prescriptions/{id}/alarms": send(
        "PATCH", "/prescriptions/{prescription}/alarms", lambda user: {"enabled": random.random() < 0.5}
    ),
    "POST /children/{id}/health-records": send(
        "POST",
        "/children/{child}/health-records",
        lambda user: {"visit_date": today().isoformat(), "hospital": "가상의원", "title": "검진"},
    ),
}


async def load_users(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """미리 만든 보호자로 로그인하고 아이·처방·약 번호를 모은다."""

    async def load(index: int) -> dict[str, Any]:
        login = await client.post("/auth/login", json={"email": email_of(index), "password": PASSWORD})
        login.raise_for_status()
        user: dict[str, Any] = {
            "email": email_of(index),
            "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
        }
        user["child"] = (await get("/children")(client, user)).raise_for_status().json()[0]["child_id"]
        page = (await get("/children/{child}/prescriptions")(client, user)).raise_for_status().json()
        rows = page if isinstance(page, list) else page["items"]
        user["prescription"] = max(row["prescription_id"] for row in rows)
        user["guided"] = min(row["prescription_id"] for row in rows)
        detail = (await get("/prescriptions/{prescription}")(client, user)).raise_for_status().json()
        user["medication"] = detail["medications"][0]["medication_id"]
        return user

    return await asyncio.gather(*(load(index) for index in range(GUARDIANS)))


async def run_calls(
    client: httpx.AsyncClient, users: list[dict[str, Any]], names: list[str], concurrency: int
) -> dict[str, dict[str, Any]]:
    """names를 순서대로 concurrency명이 나눠 보낸다. API별 걸린 시간(초)과 상태 코드를 돌려준다."""
    queue = iter(names)
    out: dict[str, dict[str, Any]] = defaultdict(lambda: {"seconds": [], "errors": defaultdict(int)})

    async def worker(number: int) -> None:
        # 한 사람(worker)은 자기 계정만 쓴다. 같은 이메일로 동시에 로그인하면 시도 횟수 제한에 걸린다.
        user = users[number]
        for name in queue:
            started = time.perf_counter()
            try:
                status = (await CALLS[name](client, user)).status_code
            except httpx.HTTPError as error:
                status = type(error).__name__  # type: ignore[assignment]
            out[name]["seconds"].append(time.perf_counter() - started)
            if not (isinstance(status, int) and status < 400):
                out[name]["errors"][str(status)] += 1

    await asyncio.gather(*(worker(number) for number in range(concurrency)))
    return out


def summary(seconds: list[float]) -> dict[str, float | int]:
    return {
        "count": len(seconds),
        **{f"p{p}_ms": round(percentile(seconds, p) * 1000, 1) for p in (50, 95, 99)},
        "max_ms": round(max(seconds) * 1000, 1),
        "over_3s": sum(s > LIMIT_SECONDS for s in seconds),
    }


def report(result: dict[str, dict[str, Any]]) -> dict[str, Any]:
    everything = [s for row in result.values() for s in row["seconds"]]
    return {
        "all": {**summary(everything), "errors": sum(sum(row["errors"].values()) for row in result.values())},
        "by_api": {name: {**summary(row["seconds"]), "errors": dict(row["errors"])} for name, row in result.items()},
    }


async def measure_api(
    client: httpx.AsyncClient, users: list[dict[str, Any]], calls: list[str], repeat: int, levels: list[int]
) -> dict:
    out = {}
    for level in levels:
        names = calls * repeat
        random.shuffle(names)
        started = time.perf_counter()
        out[str(level)] = report(await run_calls(client, users, names, level))
        out[str(level)]["requests_per_second"] = round(len(names) / (time.perf_counter() - started), 1)
        print(level, out[str(level)]["all"], out[str(level)]["requests_per_second"], "req/s")
    return out


async def make_guide(client: httpx.AsyncClient, user: dict[str, Any]) -> tuple[float, str]:
    started = time.perf_counter()
    response = await client.post(f"/prescriptions/{user['prescription']}/guide", headers=user["headers"])
    seconds = time.perf_counter() - started
    label = str(response.status_code)
    if response.is_success and "fallback" in json.dumps(response.json().get("guide_content", {}).get("status", "")):
        label += " fallback"
    return seconds, label


async def measure_guide(client: httpx.AsyncClient, users: list[dict[str, Any]], count: int) -> dict:
    """처방 하나에 가이드는 하나라서 서로 다른 보호자의 처방을 쓴다. 앞 count명은 한 건씩, 다음 count명은 동시에."""
    others = users[count * 2 :]
    names = [name for name in CALLS if name != "POST /auth/login"] * 20
    random.shuffle(names)
    before = report(await run_calls(client, others, names, 10))["all"]

    started = time.perf_counter()
    one_by_one = [await make_guide(client, user) for user in users[:count]]
    serial_seconds = time.perf_counter() - started

    async def all_guides() -> tuple[list[tuple[float, str]], float]:
        begun = time.perf_counter()
        done = await asyncio.gather(*(make_guide(client, user) for user in users[count : count * 2]))
        return done, time.perf_counter() - begun

    guides = asyncio.create_task(all_guides())
    await asyncio.sleep(0.5)  # 가이드 요청이 서버에 들어간 뒤부터 잰다
    during_names: list[float] = []
    errors = 0
    while not guides.done():
        part = await run_calls(client, others, random.sample(names, 40), 10)
        during_names += [s for row in part.values() for s in row["seconds"]]
        errors += sum(sum(row["errors"].values()) for row in part.values())
    together, together_seconds = await guides
    return {
        "guides": count,
        "one_by_one_seconds": round(serial_seconds, 1),
        "together_seconds": round(together_seconds, 1),
        "statuses": sorted({label for _, label in [*one_by_one, *together]}),
        "other_api_before": before,
        "other_api_during": {**summary(during_names), "errors": errors},
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["api", "guide"])
    parser.add_argument("--base-url", default="http://127.0.0.1:8099")
    parser.add_argument("--repeat", type=int, default=60, help="동시 요청 수마다 API 하나를 몇 번 부를지")
    parser.add_argument("--levels", type=int, nargs="+", default=[1, 10, 30])
    parser.add_argument("--without-login", action="store_true", help="로그인을 빼고 잰다 (다른 API에 주는 영향 확인용)")
    parser.add_argument("--guides", type=int, default=10)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if urlparse(args.base_url).hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("로컬 측정 서버에서만 실행할 수 있어요.")
    if max(args.levels) > GUARDIANS or args.guides * 2 + 10 > GUARDIANS:
        raise SystemExit(f"가상 보호자가 {GUARDIANS}명이라 그보다 많이 동시에 보낼 수 없어요.")

    random.seed(7)
    async with httpx.AsyncClient(
        base_url=f"{args.base_url}/api/v1", timeout=60, limits=httpx.Limits(max_connections=100)
    ) as client:
        users = await load_users(client)
        await run_calls(client, users, list(CALLS) * 3, 3)  # 첫 요청의 파일 읽기 시간은 빼고 잰다
        calls = [name for name in CALLS if not (args.without_login and name == "POST /auth/login")]
        measured: dict[str, Any]
        if args.mode == "api":
            measured = await measure_api(client, users, calls, args.repeat, args.levels)
        else:
            measured = await measure_guide(client, users, args.guides)
    result = {
        "measured_at": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="minutes"),
        "machine": f"{platform.system()} {platform.machine()}",
        "mode": args.mode,
        "result": measured,
    }
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text if args.mode == "guide" else "완료")


if __name__ == "__main__":
    asyncio.run(main())
