"""本人確認のメール認証の例外アドレスの管理 API（Hub 管理者専用、/api/admin/*）

本人確認の認証方式は公式メールのドメインで決まる（lg.jp はメール認証、それ以外は DNS TXT 認証）。
ここに登録したアドレスは、ドメインに関係なくメール認証になる（app/routers/verifications.py）。
運営者が本人確認の流れを確かめるためのアドレスなどに使う。例外で始めた申請も、承認には審査が要る。

- 一覧は管理者なら誰でも見られる。登録・削除は super_admin だけ
- 削除しても、そのアドレスで手続き中の申請はそのまま（認証方式は申請のときに決まる）
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from postgrest.exceptions import APIError
from supabase import Client

from app.core.admin_auth import AdminUser, require_admin_user
from app.database.supabase import get_admin_supabase_client_dep
from app.routers.verifications import EMAIL_EXCEPTIONS
from app.schemas.email_exception import EmailExceptionCreate

router = APIRouter()

# PostgreSQL の一意制約違反
UNIQUE_VIOLATION = "23505"


def _server_error(message: str, e: Exception) -> HTTPException:
    print(f"[EmailExceptions] {message}: {e}")
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=message)


def require_super_admin(admin: AdminUser = Depends(require_admin_user)) -> AdminUser:
    """例外アドレスの登録・削除は super_admin だけ"""
    if admin.role != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="例外アドレスの登録・削除は super_admin だけができます",
        )
    return admin


@router.get("/email-verification-exceptions")
def list_email_exceptions(supabase: Client = Depends(get_admin_supabase_client_dep)):
    """例外アドレスの一覧（登録の新しい順）"""
    try:
        rows = (
            supabase.table(EMAIL_EXCEPTIONS)
            .select("*")
            .order("created_at", desc=True)
            .execute()
            .data
        )
    except Exception as e:
        raise _server_error("例外アドレスの取得に失敗しました", e) from e
    return {"data": rows}


@router.post("/email-verification-exceptions", status_code=status.HTTP_201_CREATED)
def create_email_exception(
    body: EmailExceptionCreate,
    supabase: Client = Depends(get_admin_supabase_client_dep),
    admin: AdminUser = Depends(require_super_admin),
):
    """例外アドレスを登録する（同じアドレスは 409）"""
    try:
        row = (
            supabase.table(EMAIL_EXCEPTIONS)
            .insert({"email": body.email, "note": body.note, "created_by": admin.id})
            .execute()
            .data[0]
        )
    except APIError as e:
        if e.code == UNIQUE_VIOLATION:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="このアドレスは既に例外として登録されています",
            ) from e
        raise _server_error("例外アドレスの登録に失敗しました", e) from e
    except Exception as e:
        raise _server_error("例外アドレスの登録に失敗しました", e) from e
    return {"data": row}


@router.delete("/email-verification-exceptions/{exception_id}")
def delete_email_exception(
    exception_id: UUID,
    supabase: Client = Depends(get_admin_supabase_client_dep),
    _admin: AdminUser = Depends(require_super_admin),
):
    """例外アドレスを削除する"""
    try:
        rows = (
            supabase.table(EMAIL_EXCEPTIONS)
            .delete()
            .eq("id", str(exception_id))
            .execute()
            .data
        )
    except Exception as e:
        raise _server_error("例外アドレスの削除に失敗しました", e) from e
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="例外アドレスが見つかりません")
    return {"data": rows[0]}
