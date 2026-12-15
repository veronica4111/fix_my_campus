"""Private S3 storage for report photos."""
from __future__ import annotations

import logging
import os
from uuid import uuid4

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(os.environ.get("S3_BUCKET"))


def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(signature_version="s3v4"),
    )


def upload_report_image(file_storage) -> str:
    extensions = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
    extension = extensions.get(file_storage.mimetype)
    if extension is None:
        raise ValueError("Unsupported report image type.")
    file_storage.stream.seek(0)
    key = f"reports/{uuid4().hex}.{extension}"
    _client().put_object(
        Bucket=os.environ["S3_BUCKET"],
        Key=key,
        Body=file_storage.stream,
        ContentType=file_storage.mimetype,
    )
    return key


def presigned_url(key: str, expires: int = 300) -> str:
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": os.environ["S3_BUCKET"], "Key": key},
        ExpiresIn=expires,
    )


def delete_object(key: str) -> None:
    try:
        _client().delete_object(Bucket=os.environ["S3_BUCKET"], Key=key)
    except Exception:
        logger.exception("Could not clean up uploaded report image %s", key)
