-- 本人確認のメール認証の例外アドレス
--
-- 本人確認（政治家・政治団体の管理者）の認証方式は、公式メールのドメインで決まる。
--   lg.jp → メール認証（確認コード）、それ以外 → DNS TXT 認証（フリーメールは不可）
-- この表に登録したアドレスは、ドメインに関係なくメール認証にする（Hub の運営者が確認するためのアドレスなど）。
-- 登録・削除は Hub の super_admin が管理 API（/api/admin/email-verification-exceptions）で行う。
-- 例外で始めた申請も、承認は通常どおり Hub の管理者の審査が要る。
--
-- 追加のみの変更なので、先に適用しても今のコードは壊れない。

BEGIN;

CREATE TABLE IF NOT EXISTS email_verification_exceptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- 小文字・前後の空白なしで保存する（照合も小文字で行う）
    email VARCHAR(255) NOT NULL CHECK (email = lower(btrim(email)) AND email LIKE '%_@_%'),
    -- 例外にした理由（例: 「運営者の確認用」）
    note VARCHAR(500) NOT NULL CHECK (btrim(note) <> ''),
    created_by UUID REFERENCES admin_users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_email_verification_exceptions_email
    ON email_verification_exceptions (email);

-- API は service_role で読み書きする。anon / authenticated からは見えないようにする
ALTER TABLE email_verification_exceptions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON email_verification_exceptions FROM PUBLIC, anon, authenticated;

-- 申請が例外アドレスとしてメール認証になったか（審査の画面で、lg.jp かどうかと区別して表示する）
ALTER TABLE politician_verifications
    ADD COLUMN IF NOT EXISTS is_email_exception BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE organization_manager_verifications
    ADD COLUMN IF NOT EXISTS is_email_exception BOOLEAN NOT NULL DEFAULT false;

-- 例外のアドレスはリポジトリ（公開）に書かない。管理 API か、適用後に DB へ直接登録する

COMMIT;
