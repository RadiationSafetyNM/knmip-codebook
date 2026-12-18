"""등록 신청 접수함(관리자용) — 웹으로 들어온 신청을 받아 검사하고, 승인한 것을 다음 판본의 변경 목록으로 만든다.

접수함은 Supabase 의 표 knmip_requests 다(정본은 이 저장소, 접수함에는 신청과 처리 상태만).
관리자 PC 의 환경 변수: KNMIP_SUPABASE_URL · KNMIP_SUPABASE_SECRET_KEY (서버 키 — 저장소·웹페이지에 넣지 않는다).

회원(신청 자격): 아이디·비밀번호만. 회원이 아이디를 적어 관리자에게 메일로 승인을 요청하면 members → member-approve.
메일의 개인정보는 기록하지 않는다. 퇴출할 때만 그 메일 주소를 해시로 남겨(member-ban --email) 같은 주소의 재가입 요청을
알아본다(member-approve --email 이 대조). 승인·퇴출 뒤 요청 메일은 지운다.

흐름: list → review <접수번호> → approve | reject → changes --version X (승인된 것들을 모아 변경 목록 파일)
      → scripts/release.py X 로 새 판본 → merged --version X (접수함에 반영 판본 표시)
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from . import codebook as knmip, local as kl, roles


def _call(method: str, path: str, body=None, prefer: str | None = None):
    url, key = os.environ.get("KNMIP_SUPABASE_URL"), os.environ.get("KNMIP_SUPABASE_SECRET_KEY")
    if not url or not key:
        raise ValueError("환경 변수 KNMIP_SUPABASE_URL · KNMIP_SUPABASE_SECRET_KEY 가 필요합니다")
    req = urllib.request.Request(f"{url}/rest/v1/{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          **({"Prefer": prefer} if prefer else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode()
    return json.loads(text) if text else None


def rows(status: str | None = None) -> list[dict]:
    q = "knmip_requests?select=*&order=created_at" + (f"&status=eq.{status}" if status else "")
    return _call("GET", q)


def find(receipt: str) -> dict:
    """접수 번호(앞 몇 글자만 줘도 됨)로 신청 하나."""
    hits = [r for r in rows() if r["id"].startswith(receipt)]
    if len(hits) != 1:
        raise ValueError(f"접수 번호 {receipt!r} 에 맞는 신청이 {len(hits)}건")
    return hits[0]


def _set(row: dict, **fields) -> None:
    _call("PATCH", f"knmip_requests?id=eq.{row['id']}", fields)


def review(row: dict, book: dict | None = None) -> dict:
    rv = kl.review(row["payload"], book or knmip.load(knmip.VERSIONS[-1]))
    _set(row, review=rv)
    return rv


def decide(row: dict, status: str, note: str | None = None) -> None:
    """승인·반려 — 관리자만. 처리한 사람과 시각을 남긴다."""
    by = roles.require_admin()
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        _set(row, status=status, note=note, decided_at=at, decided_by=by)
    except urllib.error.HTTPError as e:              # decided_by 칸이 아직 없는 DB(supabase/006 실행 전)
        if e.code != 400 or "decided_by" not in e.read().decode(errors="replace"):
            raise
        _set(row, status=status, note=note, decided_at=at)
        print("주의: 처리한 사람을 남기지 못했습니다 — supabase/006_knmip_decided_by.sql 을 실행하세요.")


def changes(version: str, based_on: str | None = None, group: str | None = None, on: str | None = None) -> dict:
    """승인된(아직 반영 안 된) 신청을 접수 순서대로 모아 한 판본의 변경 목록으로. 앞 신청이 넣은 항목은 뒤 신청에서 "이미 있음"이 된다."""
    based_on = based_on or knmip.VERSIONS[-1]
    book = knmip.load(based_on)
    on = on or date.today().isoformat()
    out = {"version": version, "based_on": based_on, "date": on, "status": "개정안 — 학회 승인 전",
           "summary": "병원의 등록 신청을 반영.", "changes": [], "requests": []}
    for row in rows("approved"):
        ch = kl.to_changes(row["payload"], version, on, book=book, group=group)
        step = {**ch, "based_on": book["version"]}
        book = knmip.index(knmip.apply(book, step)[0])
        book["version"] = based_on                  # 같은 판본 안에서 이어 붙이는 중
        for c in ch["changes"]:                      # 관리자가 승인한 날을 항목에 남긴다
            c["approved_on"] = (row.get("decided_at") or "")[:10] or None
        out["changes"] += ch["changes"]
        out["requests"].append(row["id"])
    return out


def write_changes(ch: dict, root: str = ".") -> Path:
    path = Path(root) / f"src/knmip/data/knmip_changes_v{ch['version']}.json"
    path.write_text(json.dumps(ch, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def mark_merged(version: str) -> int:
    ch = knmip.load_changes(version)
    for rid in ch.get("requests", []):
        _call("PATCH", f"knmip_requests?id=eq.{rid}", {"status": "merged", "released_in": version})
    return len(ch.get("requests", []))


# ── 회원 ───────────────────────────────────────────────────────────────────────────────
def email_hash(email: str) -> str:
    import hashlib
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def members(status: str | None = None) -> list[dict]:
    q = "knmip_members?select=username,status,created_at,approved_at,banned_at,ban_reason,last_login&order=created_at"
    return _call("GET", q + (f"&status=eq.{status}" if status else ""))


def _member(username: str) -> dict:
    got = _call("GET", f"knmip_members?select=username,status&username=eq.{username.strip().lower()}")
    if not got:
        raise ValueError(f"아이디 {username!r} 이(가) 없습니다")
    return got[0]


def approve_member(username: str, email: str | None = None) -> None:
    m = _member(username)
    if email and _call("GET", f"knmip_banned_emails?select=email_hash&email_hash=eq.{email_hash(email)}"):
        raise ValueError("퇴출한 사람의 메일 주소입니다 — 승인하지 않았습니다")
    if m["status"] == "banned":
        raise ValueError("퇴출된 아이디입니다 — 먼저 member-unban")
    _call("PATCH", f"knmip_members?username=eq.{m['username']}",
          {"status": "active", "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def ban_member(username: str, reason: str | None = None, email: str | None = None) -> None:
    m = _member(username)
    _call("PATCH", f"knmip_members?username=eq.{m['username']}",
          {"status": "banned", "banned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ban_reason": reason})
    _call("DELETE", f"knmip_sessions?username=eq.{m['username']}")
    if email:
        _call("POST", "knmip_banned_emails", {"email_hash": email_hash(email)}, prefer="resolution=ignore-duplicates")


def unban_member(username: str) -> None:
    m = _member(username)
    _call("PATCH", f"knmip_members?username=eq.{m['username']}", {"status": "active", "banned_at": None, "ban_reason": None})
