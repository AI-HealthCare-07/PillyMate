"""S3 없이 로컬 폴더에 저장하는 개발용 구현. 운영에서는 쓰지 않는다."""

import re
from datetime import datetime
from pathlib import Path

from app.core.storage.base import ALLOWED_CONTENT_TYPES, KEY_PREFIX, build_image_key

# build_image_key가 만드는 키: prescriptions/{child_id}/{uuid hex}.{jpg|png}
IMAGE_KEY_PATTERN = re.compile(
    rf"{KEY_PREFIX}/\d+/[0-9a-f]{{32}}\.(?:{'|'.join(sorted(set(ALLOWED_CONTENT_TYPES.values())))})"
)


class LocalImageStorage:
    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir)

    def _path(self, key: str) -> Path:
        path = (self.base_dir / key).resolve()
        if self.base_dir.resolve() not in path.parents:
            raise ValueError("잘못된 저장 키입니다.")
        return path

    def upload_image(self, child_id: int, data: bytes, content_type: str) -> str:
        key = build_image_key(child_id, content_type)
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def get_presigned_url(self, key: str, expires_in: int | None = None) -> str:
        # 실제 서명은 없고, 로컬 파일 위치를 알려 주는 가짜 주소다.
        return self._path(key).as_uri()

    def delete_image(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def list_images(self, modified_before: datetime) -> list[str]:
        """처방 사진 경로(prescriptions/)에서 키 규칙에 맞고 modified_before 전에 저장된 사진의 키.
        고아 사진 정리(services/prescription_image)가 쓴다. 다른 파일·폴더는 보지 않는다."""
        root = self.base_dir / KEY_PREFIX
        if not root.is_dir():
            return []
        limit = modified_before.timestamp()
        keys = []
        for path in root.rglob("*"):
            key = path.relative_to(self.base_dir).as_posix()
            if path.is_file() and IMAGE_KEY_PATTERN.fullmatch(key) and path.stat().st_mtime < limit:
                keys.append(key)
        return sorted(keys)
