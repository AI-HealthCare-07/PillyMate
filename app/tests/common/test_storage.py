import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.storage.base import build_image_key
from app.core.storage.local import LocalImageStorage
from app.core.storage.s3 import S3ImageStorage


class TestImageKey:
    def test_key_follows_spec_rule(self) -> None:
        assert re.fullmatch(r"prescriptions/3/[0-9a-f]{32}\.jpg", build_image_key(3, "image/jpeg"))
        assert build_image_key(3, "image/png").endswith(".png")

    def test_unsupported_type_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            build_image_key(3, "image/heic")


class TestLocalImageStorage:
    def test_upload_url_delete(self, tmp_path: Path) -> None:
        storage = LocalImageStorage(base_dir=str(tmp_path))
        key = storage.upload_image(child_id=7, data=b"img", content_type="image/jpeg")
        stored = tmp_path / key
        assert stored.read_bytes() == b"img"
        assert storage.get_presigned_url(key).startswith("file://")
        storage.delete_image(key)
        assert not stored.exists()
        storage.delete_image(key)  # 이미 없어도 오류 없음

    def test_rejects_path_outside_base_dir(self, tmp_path: Path) -> None:
        storage = LocalImageStorage(base_dir=str(tmp_path))
        with pytest.raises(ValueError):
            storage.delete_image("../outside.jpg")


class TestS3ImageStorage:
    def test_calls_boto3_client(self) -> None:
        client = MagicMock()
        client.generate_presigned_url.return_value = "https://signed"
        storage = S3ImageStorage(bucket="pilly-bucket", region="ap-northeast-2", default_expires_in=600, client=client)

        key = storage.upload_image(child_id=1, data=b"img", content_type="image/png")
        client.put_object.assert_called_once()
        assert client.put_object.call_args.kwargs["Key"] == key

        assert storage.get_presigned_url(key) == "https://signed"
        assert client.generate_presigned_url.call_args.kwargs["ExpiresIn"] == 600

        storage.delete_image(key)
        client.delete_object.assert_called_once_with(Bucket="pilly-bucket", Key=key)

    def test_empty_bucket_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            S3ImageStorage(bucket="", region="ap-northeast-2", default_expires_in=600, client=MagicMock())


class TestS3ListImages:
    """고아 사진 정리용 S3 목록: prescriptions/ 아래 키 규칙에 맞고 기준 시각 전에 저장된 것만, 페이지를 넘겨 가며."""

    def test_filters_by_key_rule_and_age_across_pages(self) -> None:
        now = datetime(2026, 12, 18, 12, tzinfo=UTC)
        old, new = now - timedelta(days=2), now - timedelta(hours=1)
        a, b = "prescriptions/1/" + "a" * 32 + ".jpg", "prescriptions/2/" + "b" * 32 + ".png"
        recent = "prescriptions/3/" + "c" * 32 + ".png"
        pages = [
            {"Contents": [{"Key": b, "LastModified": old}, {"Key": "prescriptions/1/memo.txt", "LastModified": old}]},
            {"Contents": [{"Key": a, "LastModified": old}, {"Key": recent, "LastModified": new}]},
            {},  # 빈 페이지
        ]
        client = MagicMock()
        client.get_paginator.return_value.paginate.return_value = pages
        storage = S3ImageStorage(bucket="pilly-bucket", region="ap-northeast-2", default_expires_in=600, client=client)

        assert storage.list_images(now - timedelta(hours=24)) == [a, b]
        client.get_paginator.assert_called_once_with("list_objects_v2")
        client.get_paginator.return_value.paginate.assert_called_once_with(
            Bucket="pilly-bucket", Prefix="prescriptions/"
        )

    def test_naive_time_is_rejected(self) -> None:
        storage = S3ImageStorage(
            bucket="pilly-bucket", region="ap-northeast-2", default_expires_in=600, client=MagicMock()
        )
        with pytest.raises(ValueError):
            storage.list_images(datetime(2026, 12, 18))
