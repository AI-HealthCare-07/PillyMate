"""웹 푸시용 VAPID 키 한 쌍 만들기 — 서버에서 직접 만든다 (외부 생성 사이트에 비공개 키를 맡기지 않게).

실행:
    uv run python -m app.scripts.generate_vapid_keys

출력된 세 줄을 .env(로컬은 envs/.local.env, 운영은 envs/.prod.env)에 넣는다.
- VAPID_PRIVATE_KEY: 비공개 키. 저장소·채팅에 올리지 않는다.
- VAPID_PUBLIC_KEY: 브라우저가 구독할 때 쓰는 공개 키 (GET /api/v1/push/vapid-public-key가 내려 준다)
- VAPID_SUBJECT: 푸시 서비스가 문제 있을 때 연락할 주소 (mailto: 또는 https://)

키를 바꾸면 이전 키로 만든 구독은 더 이상 받지 못한다. 화면이 다음에 '알림 받기'를 누를 때 새 키로 다시 구독한다.
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate() -> tuple[str, str]:
    """(비공개 키, 공개 키) — 둘 다 URL-safe base64, '=' 없음. pywebpush·브라우저가 그대로 받는 형식."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_raw = private_key.private_numbers().private_value.to_bytes(32, "big")
    public_raw = private_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64url(private_raw), _b64url(public_raw)


def main() -> None:
    private, public = generate()
    print(f"VAPID_PRIVATE_KEY={private}")
    print(f"VAPID_PUBLIC_KEY={public}")
    print("VAPID_SUBJECT=mailto:팀-대표-메일@example.com")


if __name__ == "__main__":
    main()
