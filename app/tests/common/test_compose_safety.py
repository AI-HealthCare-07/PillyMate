"""compose 설정에서 빠지면 나중에야 문제가 드러나는 것들 (로그 크기, 인증서 다시 읽기, 개발용 포트)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROD = (ROOT / "infra" / "docker" / "docker-compose.prod.yml").read_text(encoding="utf-8")
LOCAL = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")


def test_every_prod_container_limits_log_size() -> None:
    assert 'max-size: "10m"' in PROD
    containers = re.findall(r"^    container_name: ", PROD, flags=re.M)
    assert containers
    assert PROD.count("    logging: *default-logging\n") == len(containers)


def test_prod_nginx_reloads_renewed_certificate() -> None:
    command = next(line for line in PROD.splitlines() if "nginx -s reload" in line)
    # exec가 없으면 nginx가 종료 신호를 받지 못해 배포 때 10초 늦게 멈춘다
    assert "exec nginx -g 'daemon off;'" in command


def test_local_db_and_redis_open_only_on_this_computer() -> None:
    assert '"127.0.0.1:6379:6379"' in LOCAL
    assert "- 127.0.0.1:${DB_EXPOSE_PORT}:${DB_PORT}" in LOCAL
