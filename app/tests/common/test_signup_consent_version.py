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
