import os, sys
os.environ["DB_PATH"] = ":memory:"
os.environ["COOKIE_SECURE"] = "0"
sys.path.insert(0, ".")

import pytest
from starlette.testclient import TestClient
import server


@pytest.fixture(scope="session")
def client():
    with TestClient(server.app) as c:
        yield c
