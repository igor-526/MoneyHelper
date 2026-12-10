import os
import subprocess
import sys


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
from utils.s3_storage import S3ObjectStorage, S3Options
storage = S3ObjectStorage(S3Options(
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
