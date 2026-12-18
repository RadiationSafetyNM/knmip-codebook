"""역할 — 누가 개발자이고 누가 관리자인가. 환경 변수(없으면 저장소의 .env)에 메일 주소로 적는다.

    KNMIP_DEVELOPER_EMAILS   개발자(쉼표로 여럿)
    KNMIP_ADMIN_EMAILS       관리자(쉼표로 여럿) — 후보·신청의 승인·반려는 관리자만
    KNMIP_USER_EMAIL         이 PC 에서 명령을 내리는 사람. 비우면 개발자가 한 명일 때 그 사람.

당분간은 개발자가 관리자를 겸한다(두 목록에 같은 주소). 관리자를 따로 두게 되면 그 사람 PC 의
KNMIP_USER_EMAIL 과 KNMIP_ADMIN_EMAILS 에 그 주소를 넣는다.
주소는 처리 기록(접수함의 decided_by, 후보 파일의 decided_by)에만 남는다. 공개되는 판본·변경 목록·웹페이지에는 넣지 않는다.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _env(name: str) -> str:
    got = os.environ.get(name)
    if got is None and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                got = value.strip().strip("\"'")
    return got or ""


def _emails(name: str) -> list[str]:
    return [e.strip().lower() for e in _env(name).split(",") if e.strip()]


def developers() -> list[str]:
    return _emails("KNMIP_DEVELOPER_EMAILS")


def admins() -> list[str]:
    return _emails("KNMIP_ADMIN_EMAILS")


def user() -> str:
    """지금 명령을 내리는 사람의 메일 주소. 알 수 없으면 빈 글자."""
    me = _env("KNMIP_USER_EMAIL").strip().lower()
    if not me and len(developers()) == 1:
        me = developers()[0]
    return me


def require_admin() -> str:
    """관리자가 아니면 멈춘다. 관리자면 그 주소를 돌려준다(처리 기록에 남길 값)."""
    me = user()
    if not admins():
        raise PermissionError("관리자가 정해지지 않았습니다 — 환경 변수(또는 .env) KNMIP_ADMIN_EMAILS 에 관리자 메일 주소를 넣으세요.")
    if not me:
        raise PermissionError("누가 명령을 내리는지 알 수 없습니다 — KNMIP_USER_EMAIL 을 넣으세요.")
    if me not in admins():
        raise PermissionError("관리자만 할 수 있습니다 — 이 PC 의 사용자는 KNMIP_ADMIN_EMAILS 에 없습니다.")
    return me
