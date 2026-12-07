"""운영 배포에 복약 알림 스케줄러가 빠지지 않게 (#106 리뷰: 로컬 compose에만 있으면 운영에서 알림이 안 간다)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_prod_compose_runs_push_scheduler_once() -> None:
    prod = (ROOT / "infra" / "docker" / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert prod.count("\n  push-scheduler:") == 1
    assert "app.scripts.push_scheduler" in prod


def test_deploy_script_deploys_push_scheduler_with_fastapi() -> None:
    script = (ROOT / "scripts" / "deployment.sh").read_text(encoding="utf-8")
    assert 'DEPLOY_SERVICES+=("fastapi" "push-scheduler")' in script
