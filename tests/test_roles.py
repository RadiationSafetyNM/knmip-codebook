import pytest

from knmip import roles


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch, tmp_path):
    monkeypatch.setattr(roles, "ROOT", tmp_path)                       # 개발 PC 의 .env 를 읽지 않게
    for k in ("KNMIP_DEVELOPER_EMAILS", "KNMIP_ADMIN_EMAILS", "KNMIP_USER_EMAIL"):
        monkeypatch.delenv(k, raising=False)


def test_developer_doubles_as_admin(monkeypatch):
    monkeypatch.setenv("KNMIP_DEVELOPER_EMAILS", "Dev@Example.com")
    monkeypatch.setenv("KNMIP_ADMIN_EMAILS", "dev@example.com, other@example.com")
    assert roles.user() == "dev@example.com"                          # 개발자가 한 명이면 그 사람
    assert roles.require_admin() == "dev@example.com"


def test_only_admins_may_decide(monkeypatch):
    with pytest.raises(PermissionError, match="관리자가 정해지지"):
        roles.require_admin()
    monkeypatch.setenv("KNMIP_ADMIN_EMAILS", "admin@example.com")
    with pytest.raises(PermissionError, match="누가"):
        roles.require_admin()
    monkeypatch.setenv("KNMIP_USER_EMAIL", "dev@example.com")
    with pytest.raises(PermissionError, match="관리자만"):
        roles.require_admin()
    monkeypatch.setenv("KNMIP_USER_EMAIL", "admin@example.com")
    assert roles.require_admin() == "admin@example.com"


def test_reads_dotenv_when_not_in_environment(tmp_path):
    (tmp_path / ".env").write_text('KNMIP_DEVELOPER_EMAILS=a@example.com\nKNMIP_ADMIN_EMAILS="a@example.com"\n', encoding="utf-8")
    assert roles.require_admin() == "a@example.com"
