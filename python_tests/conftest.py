import uuid

import pytest
from test_workflow import isolated_url

from reposhift.store import Store


@pytest.fixture
def isolated_store(monkeypatch):
    admin = Store()
    schema = "workflow_test_" + uuid.uuid4().hex
    with admin.connect() as connection:
        connection.execute(f"CREATE SCHEMA {schema}")
    url = isolated_url(admin.url, schema)
    monkeypatch.setenv("DATABASE_URL", url)
    store = Store(url)
    store.init()
    try:
        yield store
    finally:
        with admin.connect() as connection:
            connection.execute(f"DROP SCHEMA {schema} CASCADE")
