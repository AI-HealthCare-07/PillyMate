"""가입 동의 문구 버전은 화면과 서버가 같아야 한다. 다르면 가입이 모두 422로 막힌다."""

import re
from pathlib import Path

import pytest

from app.core.config import Config

PRIVACY_JS = Path(__file__).resolve().parents[3] / "frontend/src/data/privacy.js"


@pytest.mark.parametrize("name", ["SIGNUP_TERMS_VERSION", "SIGNUP_PRIVACY_VERSION"])
def test_signup_consent_version_matches_frontend(name: str) -> None:
    found = re.search(rf"export const {name} = '([^']+)'", PRIVACY_JS.read_text(encoding="utf-8"))
    assert found and found.group(1) == Config.model_fields[name].default


def test_chat_keep_days_matches_consent_text() -> None:
    """챗봇 대화 보관 일수는 서버 설정·화면·동의 문구 네 곳이 같아야 한다."""
    days = Config.model_fields["CHAT_HISTORY_DAYS"].default
    src = PRIVACY_JS.parents[1]
    assert f"CHAT_KEEP_DAYS = {days};" in (src / "api/prescriptionFlow.js").read_text(encoding="utf-8")
    for name in ("components/child/AddChildConsent.jsx", "screens/childConsent.jsx", "screens/auth.jsx"):
        assert f"챗봇 대화는 {days}일 뒤 자동으로" in (src / name).read_text(encoding="utf-8"), name
