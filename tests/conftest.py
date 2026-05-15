import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


CASE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE_ROOT))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "clientboard-test.db"
    monkeypatch.setenv("CLIENTBOARD_DATABASE_PATH", str(db_path))

    from app.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    os.environ.pop("CLIENTBOARD_DATABASE_PATH", None)
