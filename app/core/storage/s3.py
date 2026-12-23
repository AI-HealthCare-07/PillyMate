"""AWS S3 구현. 버킷은 비공개로 두고, 조회는 presigned URL로만 허용한다.

자격 증명은 코드에 넣지 않는다. EC2에서는 인스턴스 IAM 역할을, 로컬에서는 AWS CLI 프로필(~/.aws)을 boto3가 자동으로 읽는다.
IAM 권한: s3:PutObject·GetObject·DeleteObject(처방 사진 경로), 고아 사진 정리를 쓰면 s3:ListBucket(prefix prescriptions/)도.
ListBucket이 없으면 목록 조회가 실패하고, 자동 정리는 로그만 남기고 다음 차례(24시간 뒤)에 다시 해 본다.
"""

from datetime import datetime
from typing import Any

from app.core.storage.base import IMAGE_KEY_PATTERN, KEY_PREFIX, build_image_key


class S3ImageStorage:
    def __init__(self, bucket: str, region: str, default_expires_in: int, client: Any | None = None) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET 환경변수가 비어 있습니다.")
        self.bucket = bucket
        self.default_expires_in = default_expires_in
        if client is None:
            import boto3  # type: ignore[import-untyped]  # STORAGE_BACKEND=s3일 때만 필요

            client = boto3.client("s3", region_name=region)
        self.client = client

    def upload_image(self, child_id: int, data: bytes, content_type: str) -> str:
        key = build_image_key(child_id, content_type)
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        return key

    def get_presigned_url(self, key: str, expires_in: int | None = None) -> str:
        url: str = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in or self.default_expires_in,
        )
        return url

    def delete_image(self, key: str) -> None:
        # S3 delete_object는 키가 없어도 성공한다.
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def list_images(self, modified_before: datetime) -> list[str]:
        """처방 사진 경로(prescriptions/)에서 키 규칙에 맞고 modified_before 전에 저장된 사진의 키 (로컬 저장소와 같은 규칙).
        고아 사진 정리(services/prescription_image)가 쓴다. 1,000개가 넘으면 다음 페이지까지 읽는다.
        modified_before는 시간대가 붙은 시각이어야 한다(S3 LastModified가 UTC 시각이라 그대로 비교한다)."""
        if modified_before.tzinfo is None:
            raise ValueError("modified_before에 시간대가 필요합니다.")
        keys = []
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=f"{KEY_PREFIX}/"):
            for item in page.get("Contents", []):
                if IMAGE_KEY_PATTERN.fullmatch(item["Key"]) and item["LastModified"] < modified_before:
                    keys.append(item["Key"])
        return sorted(keys)
