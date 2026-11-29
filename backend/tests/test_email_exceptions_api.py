"""本人確認のメール認証の例外アドレス（申請の認証方式と、管理 API）"""

import pytest
from postgrest.exceptions import APIError

from app.core.admin_auth import AdminUser, require_admin_user
from app.main import app
from tests.test_verification_api import (  # noqa: F401（client は pytest のフィクスチャ）
    ADMIN_ID,
    PROD,
    FakeDB,
    client,
    org_body,
    politician_body,
    use,
)

EXCEPTIONS = "email_verification_exceptions"
EXCEPTION_ROW = {
    "id": "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
    "email": "operator@example.org",
    "note": "運営者の確認用",
}


def as_super_admin():
    app.dependency_overrides[require_admin_user] = lambda: AdminUser(
        id=ADMIN_ID, email="admin@example.org", name="管理者", role="super_admin"
    )


# ============================================
# 申請の認証方式
# ============================================


def test_exception_address_uses_email_method(client):
    db = use(FakeDB(**{EXCEPTIONS: [EXCEPTION_ROW]}))
    res = client.post(
        "/api/v1/politician-verifications",
        # 大文字・前後の空白があっても例外として照合する
        json=politician_body(official_email="  Operator@Example.org "),
        headers=PROD,
    )
    assert res.status_code == 201
    data = res.json()["data"]
    assert data["verification_method"] == "email"
    assert data["is_lg_domain"] is False
    assert data["is_email_exception"] is True
    assert data["dns_txt_token"] is None
    assert db.all("politician_verifications")[0]["official_domain"] == "example.org"


def test_same_domain_other_address_is_not_exception(client):
    use(FakeDB(**{EXCEPTIONS: [EXCEPTION_ROW]}))
    res = client.post(
        "/api/v1/politician-verifications",
        json=politician_body(official_email="someone@example.org"),
        headers=PROD,
    )
    assert res.status_code == 201
    data = res.json()["data"]
    assert data["verification_method"] == "dns_txt"
    assert data["is_email_exception"] is False


def test_exception_allows_free_mail_address(client):
    use(FakeDB(**{EXCEPTIONS: [{**EXCEPTION_ROW, "email": "operator@gmail.com"}]}))
    res = client.post(
        "/api/v1/politician-verifications",
        json=politician_body(official_email="operator@gmail.com"),
        headers=PROD,
    )
    assert res.status_code == 201
    assert res.json()["data"]["verification_method"] == "email"


def test_unicode_case_folding_does_not_match_exception(client):
    # ケルビン記号（U+212A）は lower() で k になるが、例外とは別の宛先なので一致させない
    use(FakeDB(**{EXCEPTIONS: [{**EXCEPTION_ROW, "email": "kop@example.org"}]}))
    res = client.post(
        "/api/v1/politician-verifications",
        json=politician_body(official_email="\u212aop@example.org"),
        headers=PROD,
    )
    assert res.status_code == 201
    assert res.json()["data"]["verification_method"] == "dns_txt"
    assert res.json()["data"]["is_email_exception"] is False


def test_exception_lookup_failure_is_500(client):
    db = use(FakeDB())

    def broken_table(name):
        raise Exception("db down")

    db.table = broken_table
    res = client.post(
        "/api/v1/politician-verifications",
        json=politician_body(official_email="someone@example.org"),
        headers=PROD,
    )
    assert res.status_code == 500


def test_lg_jp_is_not_marked_as_exception(client):
    use(FakeDB())
    res = client.post("/api/v1/politician-verifications", json=politician_body(), headers=PROD)
    data = res.json()["data"]
    assert data["is_lg_domain"] is True
    assert data["is_email_exception"] is False


def test_exception_applies_to_org_manager(client):
    use(
        FakeDB(
            **{EXCEPTIONS: [EXCEPTION_ROW]},
            organizations=[{"id": "33333333-3333-3333-3333-333333333333", "is_test": False}],
        )
    )
    res = client.post(
        "/api/v1/organization-manager-verifications",
        json=org_body(official_email="operator@example.org"),
        headers=PROD,
    )
    assert res.status_code == 201, res.text
    assert res.json()["data"]["verification_method"] == "email"
    assert res.json()["data"]["is_email_exception"] is True


# ============================================
# 管理 API
# ============================================


def test_admin_can_list(client):
    use(FakeDB(**{EXCEPTIONS: [EXCEPTION_ROW]}))
    res = client.get("/api/admin/email-verification-exceptions")
    assert res.status_code == 200
    assert res.json()["data"][0]["email"] == "operator@example.org"


def test_list_requires_login(client):
    use(FakeDB(), admin=False)
    assert client.get("/api/admin/email-verification-exceptions").status_code == 401


def test_admin_cannot_create_or_delete(client):
    db = use(FakeDB(**{EXCEPTIONS: [EXCEPTION_ROW]}))
    res = client.post(
        "/api/admin/email-verification-exceptions",
        json={"email": "new@example.org", "note": "確認用"},
    )
    assert res.status_code == 403
    res = client.delete(f"/api/admin/email-verification-exceptions/{EXCEPTION_ROW['id']}")
    assert res.status_code == 403
    assert len(db.all(EXCEPTIONS)) == 1


def test_super_admin_creates_normalized(client):
    db = use(FakeDB())
    as_super_admin()
    res = client.post(
        "/api/admin/email-verification-exceptions",
        json={"email": "  New.Operator@Example.ORG ", "note": "  運営者の確認用 "},
    )
    assert res.status_code == 201
    row = db.all(EXCEPTIONS)[0]
    assert row["email"] == "new.operator@example.org"
    assert row["note"] == "運営者の確認用"
    assert row["created_by"] == ADMIN_ID


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "note": "確認用"},
        {"email": "\u212aop@example.org", "note": "確認用"},
        {"email": "a\u0000b@example.org", "note": "確認用"},
        {"email": "a@example.org", "note": "   "},
        {"email": "a@example.org"},
    ],
)
def test_create_validates(client, body):
    db = use(FakeDB())
    as_super_admin()
    res = client.post("/api/admin/email-verification-exceptions", json=body)
    assert res.status_code == 422
    assert db.all(EXCEPTIONS) == []


def test_create_duplicate_is_409(client):
    db = use(FakeDB())
    as_super_admin()

    def duplicate(db):
        raise APIError({"message": "duplicate key", "code": "23505"})

    db.before_write.append(duplicate)
    res = client.post(
        "/api/admin/email-verification-exceptions",
        json={"email": "operator@example.org", "note": "確認用"},
    )
    assert res.status_code == 409


def test_super_admin_deletes(client):
    db = use(FakeDB(**{EXCEPTIONS: [EXCEPTION_ROW]}))
    as_super_admin()
    res = client.delete(f"/api/admin/email-verification-exceptions/{EXCEPTION_ROW['id']}")
    assert res.status_code == 200
    assert db.all(EXCEPTIONS) == []
    res = client.delete(f"/api/admin/email-verification-exceptions/{EXCEPTION_ROW['id']}")
    assert res.status_code == 404
