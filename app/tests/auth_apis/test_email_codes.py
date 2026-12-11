import hashlib

from app.services.email_codes import code_hash, mask_email, new_code


def test_new_code_is_six_digits() -> None:
    for _ in range(100):
        code = new_code()
        assert len(code) == 6
        assert code.isdigit()


def test_code_hash_matches_previous_format() -> None:
    assert code_hash("ab", "123456") == hashlib.sha256(b"ab:123456").hexdigest()


def test_mask_email() -> None:
    assert mask_email("abcd@naver.com") == "ab***@naver.com"
    assert mask_email("broken") == "***"
