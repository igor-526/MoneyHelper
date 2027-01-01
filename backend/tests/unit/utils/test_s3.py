import os
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

from settings import AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS
from tests.fakes import FakeS3PresignedGetUrl
from utils.s3 import S3Options, S3Storage


def test_s3_storage_import_without_development_stubs() -> None:
    script = """
import importlib.abc
import sys

class RejectDevelopmentStubs(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'mypy_boto3_s3' or fullname.startswith('mypy_boto3_s3.'):
            raise ModuleNotFoundError(fullname)
        return None

sys.meta_path.insert(0, RejectDevelopmentStubs())
from utils.s3 import S3Storage, S3Options
storage = S3Storage(S3Options(
    endpoint_url='http://localhost:9000', region='us-east-1', bucket='test',
    access_key_id='test', secret_access_key='test',
))
assert storage is not None
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "PYTHONPATH": "src"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


async def test_presigned_get_url_lives_300_seconds_and_uses_endpoint() -> None:
    storage = S3Storage(
        S3Options(
            endpoint_url="https://s3.ru-1.storage.selcloud.ru",
            region="ru-1",
            bucket="mh-files",
            access_key_id="key",
            secret_access_key="secret",
            addressing_style="path",
        )
    )
    url = await storage.presigned_get_url("ws/photo.jpg")
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "s3.ru-1.storage.selcloud.ru"
    assert "localhost" not in url
    assert "files.example.com" not in url
    assert query["X-Amz-Expires"] == [str(AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS)]
    assert AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS == 300
    assert "X-Amz-Signature" in query


async def test_fake_presigner_issues_distinct_urls() -> None:
    presigner = FakeS3PresignedGetUrl()
    first = await presigner.presigned_get_url("ws/photo.jpg")
    second = await presigner.presigned_get_url("ws/photo.jpg")
    assert first != second
    assert presigner.calls == ["ws/photo.jpg", "ws/photo.jpg"]
