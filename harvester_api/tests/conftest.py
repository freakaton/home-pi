import os
import tempfile
from collections.abc import Iterator

os.environ.setdefault("PROWLARR_API_KEY", "test-prowlarr")
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="harvester-test-data-"))

import pytest
from fastapi.testclient import TestClient

from harvester_api.app import app


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
