"""StorageGateway (ARCH.png): MinIO / S3 access. Keys follow DATA_PIPELINE.md §9."""
import io
import json
from functools import lru_cache
from typing import BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from ..config import get_settings

URL_TTL_S = 15 * 60  # presigned URLs live 15 minutes (ARCHITECTURE §6)


class StorageGateway:
    def __init__(self, endpoint: str, public_endpoint: str, bucket: str, key: str, secret: str):
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        kw = dict(aws_access_key_id=key, aws_secret_access_key=secret, region_name="us-east-1", config=cfg)
        self.s3 = boto3.client("s3", endpoint_url=endpoint, **kw)
        self._signer = boto3.client("s3", endpoint_url=public_endpoint, **kw)
        self.bucket = bucket

    # -- writes
    def put(self, key: str, data: bytes | BinaryIO, content_type: str = "application/octet-stream") -> None:
        body = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
        self.s3.upload_fileobj(body, self.bucket, key, ExtraArgs={"ContentType": content_type})

    def put_json(self, key: str, obj) -> None:
        self.put(key, json.dumps(obj, separators=(",", ":"), default=str).encode(), "application/json")

    def copy(self, src: str, dst: str) -> None:
        self.s3.copy_object(Bucket=self.bucket, Key=dst, CopySource={"Bucket": self.bucket, "Key": src})

    # -- reads
    def get(self, key: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def get_json(self, key: str):
        return json.loads(self.get(key))

    def get_json_or_none(self, key: str):
        try:
            return self.get_json(key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise

    def download(self, key: str, path: str) -> None:
        self.s3.download_file(self.bucket, key, path)

    def exists(self, key: str) -> bool:
        try:
            self.s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    def size(self, key: str) -> int:
        return int(self.s3.head_object(Bucket=self.bucket, Key=key)["ContentLength"])

    def signed_url(self, key: str, download_name: str | None = None) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        if download_name:
            params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
        return self._signer.generate_presigned_url("get_object", Params=params, ExpiresIn=URL_TTL_S)

    def ensure_bucket(self) -> None:
        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.s3.create_bucket(Bucket=self.bucket)


@lru_cache
def get_storage() -> StorageGateway:
    s = get_settings()
    return StorageGateway(s.s3_endpoint, s.s3_public_endpoint, s.s3_bucket, s.minio_root_user, s.minio_root_password)


# Key conventions (DATA_PIPELINE.md §9)
def scan_key(case_id, scan_id, fmt: str) -> str:
    return f"cases/{case_id}/scans/{scan_id}/original.{fmt}"


def scan_metadata_key(case_id, scan_id) -> str:
    return f"cases/{case_id}/scans/{scan_id}/metadata.json"


def job_params_key(job_id) -> str:
    return f"jobs/{job_id}/params.json"


def job_result_key(job_id) -> str:
    return f"jobs/{job_id}/result.json"


def seg_key(job_id, name: str) -> str:
    return f"jobs/{job_id}/seg/{name}"


def tooth_key(job_id, fdi: int) -> str:
    return f"jobs/{job_id}/teeth/{fdi}.stl"
