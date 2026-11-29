"""仕訳の公開データの削除（DELETE /api/v1/sync/journals/{journal_source_id}）のテスト

Supabase には接続しない（クライアントはモックに差し替える）。
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database.supabase import get_admin_supabase_client_dep
from app.main import app

PROD_KEY = "test-prod-key"
DEV_KEY = "test-dev-key"
PATH = "/api/v1/sync/journals/journal-1"


def _fake_supabase(existing=None):
    """public_journals の検索結果を返し、削除の呼び出しを記録するモック"""
    client = MagicMock()
    table = client.table.return_value
    select_chain = table.select.return_value.eq.return_value.maybe_single.return_value
    select_chain.execute.return_value = MagicMock(data=existing)
    return client


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(settings, "ledger_sync_api_key_prod", PROD_KEY)
    monkeypatch.setattr(settings, "ledger_sync_api_key_dev", DEV_KEY)


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def _use(fake):
    app.dependency_overrides[get_admin_supabase_client_dep] = lambda: fake


def test_requires_api_key(keys, client):
    _use(_fake_supabase())
    assert client.delete(PATH).status_code == 401


def test_deletes_existing_journal(keys, client):
    fake = _fake_supabase({"id": "hub-journal-1", "is_test": False})
    _use(fake)
    res = client.delete(PATH, headers={"X-API-Key": PROD_KEY})
    assert res.status_code == 200
    assert res.json() == {"data": {"deleted": True}}
    table = fake.table.return_value
    table.delete.assert_called_once()
    table.delete.return_value.eq.assert_called_once_with("id", "hub-journal-1")
    # journal_source_id で探す
    table.select.return_value.eq.assert_called_once_with("journal_source_id", "journal-1")


def test_missing_journal_is_noop(keys, client):
    fake = _fake_supabase(None)
    _use(fake)
    res = client.delete(PATH, headers={"X-API-Key": PROD_KEY})
    assert res.status_code == 200
    assert res.json() == {"data": {"deleted": False}}
    fake.table.return_value.delete.assert_not_called()


def test_dev_key_deletes_test_journal(keys, client):
    fake = _fake_supabase({"id": "hub-journal-1", "is_test": True})
    _use(fake)
    res = client.delete(PATH, headers={"X-API-Key": DEV_KEY})
    assert res.status_code == 200
    assert res.json() == {"data": {"deleted": True}}


def test_dev_key_cannot_delete_production_journal(keys, client):
    fake = _fake_supabase({"id": "hub-journal-1", "is_test": False})
    _use(fake)
    res = client.delete(PATH, headers={"X-API-Key": DEV_KEY})
    assert res.status_code == 403
    assert "本番データ" in res.json()["detail"]
    fake.table.return_value.delete.assert_not_called()
