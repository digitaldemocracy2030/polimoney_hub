"""本人確認のメール認証の例外アドレスの API のスキーマ"""

from pydantic import BaseModel, Field, field_validator

from app.services.verification import email_domain, normalize_email


class EmailExceptionCreate(BaseModel):
    """例外アドレスの登録"""

    email: str = Field(..., min_length=3, max_length=255)
    # 例外にした理由（例: 「運営者の確認用」）
    note: str = Field(..., min_length=1, max_length=500)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        """形式を確かめ、照合に使う形（小文字）にする。ASCII 以外の文字は受け付けない"""
        normalized = normalize_email(value)
        if normalized is None or not email_domain(normalized):
            raise ValueError("メールアドレスの形式が正しくありません（半角英数字と記号だけ）")
        return normalized

    @field_validator("note")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("例外にする理由を入力してください")
        return value
