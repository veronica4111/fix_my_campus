"""Private S3 or Azure Blob storage for report photos."""
from __future__ import annotations

import logging
import os
from uuid import uuid4

logger = logging.getLogger(__name__)
AZURE_CONTAINER_DEFAULT = "report-images"


def backend() -> str:
    selected = os.environ.get("STORAGE_BACKEND", "s3").strip().lower()
    if selected not in {"s3", "azure_blob"}:
        raise ValueError(f"Unsupported STORAGE_BACKEND: {selected}")
    return selected


def is_configured() -> bool:
    if backend() == "s3":
        return bool(os.environ.get("S3_BUCKET"))
    return bool(os.environ.get("AZURE_STORAGE_ACCOUNT_NAME") or
                os.environ.get("AZURE_STORAGE_CONNECTION_STRING"))


def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(signature_version="s3v4"),
    )


def _azure_service_client():
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient

    connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if connection_string:
        return BlobServiceClient.from_connection_string(connection_string)
    account = os.environ["AZURE_STORAGE_ACCOUNT_NAME"]
    return BlobServiceClient(
        account_url=f"https://{account}.blob.core.windows.net",
        credential=DefaultAzureCredential(),
    )


def _azure_container():
    return _azure_service_client().get_container_client(
        os.environ.get("AZURE_STORAGE_CONTAINER", AZURE_CONTAINER_DEFAULT)
    )


def _azure_content_settings(content_type: str):
    from azure.storage.blob import ContentSettings

    return ContentSettings(content_type=content_type)


def check_backend() -> bool:
    """Perform a small authenticated connectivity check without exposing credentials."""
    if backend() == "azure_blob":
        _azure_container().get_container_properties()
    else:
        _client().head_bucket(Bucket=os.environ["S3_BUCKET"])
    return True


def upload_report_image(file_storage) -> str:
    extensions = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
    extension = extensions.get(file_storage.mimetype)
    if extension is None:
        raise ValueError("Unsupported report image type.")
    file_storage.stream.seek(0)
    key = f"reports/{uuid4().hex}.{extension}"
    if backend() == "azure_blob":
        _azure_container().upload_blob(
            name=key, data=file_storage.stream,
            content_settings=_azure_content_settings(file_storage.mimetype),
        )
        return key
    _client().put_object(
        Bucket=os.environ["S3_BUCKET"],
        Key=key,
        Body=file_storage.stream,
        ContentType=file_storage.mimetype,
    )
    return key


def presigned_url(key: str, expires: int = 300) -> str:
    if backend() == "azure_blob":
        from datetime import datetime, timedelta, timezone
        from azure.storage.blob import BlobSasPermissions, generate_blob_sas

        service = _azure_service_client()
        container = os.environ.get("AZURE_STORAGE_CONTAINER", AZURE_CONTAINER_DEFAULT)
        account_name = os.environ.get("AZURE_STORAGE_ACCOUNT_NAME") or service.account_name
        starts_on = datetime.now(timezone.utc) - timedelta(minutes=5)
        expiry = datetime.now(timezone.utc) + timedelta(seconds=expires)
        connection_string = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if connection_string:
            from azure.storage.blob import BlobServiceClient
            parsed = BlobServiceClient.from_connection_string(connection_string)
            account_name = parsed.account_name
            credential = parsed.credential
            account_key = getattr(credential, "account_key", None) or credential
            sas = generate_blob_sas(
                account_name=account_name, container_name=container, blob_name=key,
                account_key=account_key,
                permission=BlobSasPermissions(read=True), start=starts_on, expiry=expiry,
            )
        else:
            delegation_key = service.get_user_delegation_key(
                key_start_time=starts_on, key_expiry_time=expiry
            )
            sas = generate_blob_sas(
                account_name=account_name, container_name=container, blob_name=key,
                user_delegation_key=delegation_key,
                permission=BlobSasPermissions(read=True), start=starts_on, expiry=expiry,
            )
        return f"https://{account_name}.blob.core.windows.net/{container}/{key}?{sas}"
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": os.environ["S3_BUCKET"], "Key": key},
        ExpiresIn=expires,
    )


def delete_object(key: str) -> None:
    try:
        if backend() == "azure_blob":
            _azure_container().delete_blob(key)
        else:
            _client().delete_object(Bucket=os.environ["S3_BUCKET"], Key=key)
    except Exception:
        logger.exception("Could not clean up uploaded report image %s", key)
