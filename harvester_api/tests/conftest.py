import os

os.environ.setdefault("PROWLARR_API_KEY", "test-prowlarr")
os.environ.setdefault("DATA_DIR", "/tmp/harvester-test-data")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from harvester_api.app import app

    with TestClient(app) as test_client:
        yield test_client
