"""명령줄: knmip find|values|new-rp|new-exam|check|request|review|update"""
from __future__ import annotations

import argparse
import sys

from . import codebook as knmip, local as kl


def run(args) -> int:
    import os

    book = knmip.load()
    a = args.action
    if a == "find":
        text = (args.value or "").casefold()
        for e in knmip.entries(book):
            if text in e["name"].casefold() or text in (e["ksnm_statistics_name"] or "").casefold():
                print(f"{e['knmip_id']:6} {e['name']}   [{e['code']}]")
        return 0
    if a == "values":                       # 속성마다 고를 수 있는 값(new-exam 에 그대로 적는 표기)
        import os
        kinds = [args.value] if args.value else list(knmip.SHEET)
        if any(k not in knmip.SHEET for k in kinds):
            print("속성 이름: " + " · ".join(knmip.SHEET))
            return 2
        local = kl.read(args.file)["attributes"] if os.path.exists(args.file) else []
        text = (args.find or "").casefold()
        for k in kinds:
            items = book["attributes"][knmip.SHEET[k]] + (local if k == "rp" else [])
            hits = [it for it in items if text in it["name"].casefold() or text in str(it.get("Description", "")).casefold()]
            print(f"[{k}] {knmip.SHEET[k]} — {len(hits)}개" + (f" (전체 {len(items)}개 중)" if text else ""))
            if not args.value and not text:
                continue                    # 속성을 안 고르면 개수만
            for it in hits:
                mark = " (이 병원의 임시 값)" if k == "rp" and kl.is_provisional(it["id"]) else ""
                desc = str(it.get("Description", "")).replace("\n", " ")[:60]
                print(f"  {it['name']:34} {it['id']:5}{mark}{'  — ' + desc if desc else ''}")
        return 0
    if a == "inbox":                        # 관리자: 웹으로 들어온 신청 처리
        from . import inbox
        try:
            return _inbox(args, inbox)
        except ValueError as exc:
            print("안 됩니다:", exc)
            return 1
    if a == "review":                       # 중앙: 신청 파일 검사
        rv = kl.review(kl.read(args.value), book)
        for i in rv["items"]:
            print(f"{i['verdict']:8} {'의약품' if i['kind'] == 'rp' else '검사명'}  {i['name']}  {i['note']}")
        print("→ 승인 가능" if rv["approvable"] else "→ 사람이 확인해야 함")
        return 0 if rv["approvable"] else 1
    if os.path.exists(args.file):
        local = kl.read(args.file)
    elif args.site:
        local = kl.new_local(args.site, book)
    else:
        print("임시 목록 파일이 없습니다 — 처음에는 --site 로 병원 이름을 주세요.")
        return 2
    try:
        if a == "new-rp":
            r = kl.add_rp(local, args.value, args.desc, book)
            print(f"임시 방사성의약품: {r['name']} — 임시 번호 {r['id']}")
            for w in r["warnings"]:
                print("  경고:", w)
        elif a == "new-exam":
            picks = {k: v for k, v in (("rp", args.rp), ("main.region", args.region), ("main.modality", args.modality),
                                       ("main.purpose", args.purpose), ("main.acquisition", args.acquisition),
                                       ("main.contrast", args.contrast)) if v}
            r = kl.add_exam(local, picks, args.local_name, book)
            if r["status"] == "official":
                print(f"코드북에 이미 있습니다 — {r['knmip_id']} {r['name']} [{r['code']}]. 이 항목을 쓰세요.")
                return 0
            print(f"임시 검사명: {r['name']} [{r['code']}]")
        elif a == "check":
            problems = kl.validate(local, book)
            print("\n".join(problems) if problems else
                  f"문제 없음 — 임시 의약품 {len(local['attributes'])}개 · 임시 검사명 {len(local['entries'])}개")
            return 1 if problems else 0
        elif a == "request":
            kl.write(args.value, kl.request(local, args.contact, book))
            print(f"등록 신청 파일: {args.value} (의약품 {len(local['attributes'])} · 검사명 {len(local['entries'])})")
            return 0
        elif a == "update":                 # 새 판본을 받은 뒤 임시 값을 정식 값에 잇기
            for d in kl.reconcile(local, book):
                print(f"{'의약품' if d['kind'] == 'rp' else '검사명'} {d['name']}: {d['was']} → {d['now']}")
    except ValueError as exc:
        print("안 됩니다:", exc)
        return 1
    kl.write(args.file, local)
    return 0



def _inbox(args, inbox) -> int:
    act = args.value or "list"
    label = {"received": "접수", "approved": "승인", "rejected": "반려", "merged": "반영"}
    if act == "members":
        got = inbox.members()
        for m in got:
            print(f"{m['username']:20} {m['status']:8} 가입 {m['created_at'][:10]}"
                  + (f" · 승인 {m['approved_at'][:10]}" if m.get("approved_at") else "")
                  + (f" · 퇴출 {m['banned_at'][:10]} ({m.get('ban_reason') or ''})" if m.get("banned_at") else ""))
        print(f"회원 {len(got)}명 (승인 대기 {sum(m['status'] == 'pending' for m in got)}명)")
        return 0
    if act in ("member-approve", "member-ban", "member-unban"):
        if not args.user:
            raise ValueError("--user 아이디 가 필요합니다")
        if act == "member-approve":
            inbox.approve_member(args.user, args.email)
            print(f"{args.user} 승인했습니다. 요청 메일은 지우세요(개인정보를 남기지 않음).")
        elif act == "member-ban":
            inbox.ban_member(args.user, args.note, args.email)
            print(f"{args.user} 퇴출했습니다" + (" — 메일 주소는 해시로만 남겼습니다." if args.email else "."))
        else:
            inbox.unban_member(args.user)
            print(f"{args.user} 퇴출을 풀었습니다.")
        return 0
    if act == "list":
        got = inbox.rows()
        for r in got:
            p = r["payload"]
            print(f"{r['id'][:8]}  {r['created_at'][:10]}  {label[r['status']]:3} {r['site']}  {r.get('submitter') or '-'}  "
                  f"의약품 {len(p.get('attributes', []))} · 검사명 {len(p.get('entries', []))}"
                  + (f"  → {r['released_in']}" if r.get("released_in") else ""))
        print(f"신청 {len(got)}건 (처리 전 {sum(r['status'] == 'received' for r in got)}건)")
        return 0
    if act in ("review", "approve", "reject"):
        if not args.id:
            raise ValueError("--id 접수번호 가 필요합니다")
        row = inbox.find(args.id)
        rv = inbox.review(row)
        print(f"{row['site']} · 신청 회원 {row.get('submitter') or '-'} · 기준 판본 {row.get('based_on')}")
        for i in rv["items"]:
            print(f"  {i['verdict']:8} {'의약품' if i['kind'] == 'rp' else '검사명'}  {i['name']}  {i['note']}")
        print("→ 승인 가능" if rv["approvable"] else "→ 사람이 확인해야 함")
        if act == "approve":
            if not rv["approvable"]:
                raise ValueError("승인 가능 판정이 아닌 신청은 승인할 수 없습니다(신청자에게 고쳐 다시 내도록 안내)")
            inbox.decide(row, "approved", args.note)
            print("승인했습니다 — `knmip inbox changes --version X` 로 변경 목록에 넣으세요.")
        elif act == "reject":
            inbox.decide(row, "rejected", args.note)
            print("반려했습니다.")
        return 0
    if act == "changes":
        if not args.version:
            raise ValueError("--version 이 필요합니다")
        ch = inbox.changes(args.version, args.based_on, args.group)
        if not ch["changes"]:
            print("승인된 신청에 새로 넣을 것이 없습니다.")
            return 0
        print(f"변경 {len(ch['changes'])}개(신청 {len(ch['requests'])}건) → {inbox.write_changes(ch)}")
        print(f"다음: VERSIONS 에 {args.version} 추가 → uv run python scripts/release.py {args.version} → knmip inbox merged --version {args.version}")
        return 0
    if act == "merged":
        print(f"반영 표시 {inbox.mark_merged(args.version)}건")
        return 0
    raise ValueError("inbox 뒤에는 list · review · approve · reject · changes · merged · members · member-approve · member-ban · member-unban")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="knmip", description="KNMIP Codebook — 찾기, 병원의 임시 의약품·검사명 만들기, 등록 신청")
    p.add_argument("action", choices=["find", "values", "new-rp", "new-exam", "check", "request", "review", "update", "inbox"])
    p.add_argument("value", nargs="?", help="find: 찾을 글자 · values: 속성(rp·region·modality·purpose·acquisition·contrast …) [찾을 글자는 --find] · new-rp: 의약품 이름 · request: 나올 파일 · review: 신청 파일")
    p.add_argument("--file", default="knmip_local.json", help="이 병원의 임시 목록 파일")
    p.add_argument("--site", help="병원을 가리는 짧은 이름(임시 목록을 처음 만들 때)")
    p.add_argument("--desc", help="new-rp: 설명(상품명 등)")
    p.add_argument("--rp"), p.add_argument("--region"), p.add_argument("--modality")
    p.add_argument("--purpose"), p.add_argument("--acquisition"), p.add_argument("--contrast")
    p.add_argument("--local-name", action="append", default=[], help="new-exam: 이 병원에서 쓰는 검사명(여러 번 가능)")
    p.add_argument("--contact", help="request: 담당자 연락처")
    p.add_argument("--find", help="values: 이 글자가 들어간 값만")
    p.add_argument("--id", help="inbox: 접수 번호(앞 몇 글자)")
    p.add_argument("--user", help="inbox member-*: 회원 아이디")
    p.add_argument("--email", help="inbox member-approve: 퇴출자 대조용 / member-ban: 퇴출자 목록에 해시로 남김 (원래 주소는 저장 안 함)")
    p.add_argument("--note", help="inbox approve·reject: 신청자에게 보일 메모")
    p.add_argument("--version", help="inbox changes·merged: 만들 판본")
    p.add_argument("--based-on", help="inbox changes: 기준 판본(기본 = 가장 최근)")
    p.add_argument("--group", help="inbox changes: PET 이 아닌 새 검사의 통계 분류 머리 글자(CV·GI …)")
    return run(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
