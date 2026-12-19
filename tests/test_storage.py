import io
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import storage


@pytest.fixture(autouse=True)
def clean_storage_env(monkeypatch):
    for key in ("STORAGE_BACKEND", "S3_BUCKET", "AZURE_STORAGE_ACCOUNT_NAME",
                "AZURE_STORAGE_CONTAINER", "AZURE_STORAGE_CONNECTION_STRING"):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize("backend,setting", [("s3", "S3_BUCKET"), ("azure_blob", "AZURE_STORAGE_ACCOUNT_NAME")])
def test_is_configured_by_selected_backend(monkeypatch, backend, setting):
    monkeypatch.setenv("STORAGE_BACKEND", backend)
    assert not storage.is_configured()
    monkeypatch.setenv(setting, "configured")
    assert storage.is_configured()


def test_azure_connection_string_configures_backend(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "azure_blob")
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "connection")
    assert storage.is_configured()


@pytest.mark.parametrize("backend", ["s3", "azure_blob"])
def test_upload_key_format_and_backend_selection(monkeypatch, backend):
    monkeypatch.setenv("STORAGE_BACKEND", backend)
    upload = Mock()
    if backend == "s3":
        monkeypatch.setenv("S3_BUCKET", "bucket")
        monkeypatch.setattr(storage, "_client", lambda: SimpleNamespace(put_object=upload))
    else:
        monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_NAME", "account")
        monkeypatch.setattr(storage, "_azure_container", lambda: SimpleNamespace(upload_blob=upload))
        monkeypatch.setattr(storage, "_azure_content_settings", lambda content_type: {"content_type": content_type})
    file = SimpleNamespace(mimetype="image/png", stream=io.BytesIO(b"image"))
    key = storage.upload_report_image(file)
    assert key.startswith("reports/") and key.endswith(".png")
    assert len(key.removeprefix("reports/").removesuffix(".png")) == 32
    upload.assert_called_once()


def test_unsupported_mimetype_raises_value_error():
    file = SimpleNamespace(mimetype="image/gif", stream=io.BytesIO(b"image"))
    with pytest.raises(ValueError):
        storage.upload_report_image(file)
