"""운영(ENV=prod)에서 약한 SECRET_KEY로는 서버가 켜지지 않는지 (NFR-SEC-002). 로컬·개발은 검사하지 않는다."""

import secrets

import pytest
from pydantic import ValidationError

from app.core.config import EXAMPLE_SECRET_KEYS, Config


def make(env: str, **kwargs: str) -> Config:
    """.env 파일을 읽지 않고 주어진 값만으로 설정을 만든다."""
    return Config(_env_file=None, **{"ENV": env, **kwargs})  # type: ignore[call-arg,arg-type]


@pytest.mark.parametrize(
    "key",
    ["", "short-key", next(iter(EXAMPLE_SECRET_KEYS)), "default-secret-key" + "0" * 32],
    ids=["empty", "short", "example", "default"],
)
def test_prod_rejects_weak_secret_key(key: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make("prod", SECRET_KEY=key)


def test_prod_rejects_missing_secret_key() -> None:
    """값을 안 넣으면 기본값(worker마다 다른 무작위 값)이 되는데, 운영에서는 로그인 토큰이 worker끼리 안 맞아 막는다."""
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make("prod")


def test_prod_accepts_random_secret_key() -> None:
    key = secrets.token_urlsafe(48)
    assert make("prod", SECRET_KEY=key).SECRET_KEY == key


@pytest.mark.parametrize("env", ["local", "dev"])
def test_local_and_dev_are_not_checked(env: str) -> None:
    assert make(env, SECRET_KEY="").ENV == env
