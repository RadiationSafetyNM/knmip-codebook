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



def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="knmip", description="KNMIP Codebook — 찾기, 병원의 임시 의약품·검사명 만들기, 등록 신청")
    p.add_argument("action", choices=["find", "values", "new-rp", "new-exam", "check", "request", "review", "update"])
    p.add_argument("value", nargs="?", help="find: 찾을 글자 · values: 속성(rp·region·modality·purpose·acquisition·contrast …) [찾을 글자는 --find] · new-rp: 의약품 이름 · request: 나올 파일 · review: 신청 파일")
    p.add_argument("--file", default="knmip_local.json", help="이 병원의 임시 목록 파일")
    p.add_argument("--site", help="병원을 가리는 짧은 이름(임시 목록을 처음 만들 때)")
    p.add_argument("--desc", help="new-rp: 설명(상품명 등)")
    p.add_argument("--rp"), p.add_argument("--region"), p.add_argument("--modality")
    p.add_argument("--purpose"), p.add_argument("--acquisition"), p.add_argument("--contrast")
    p.add_argument("--local-name", action="append", default=[], help="new-exam: 이 병원에서 쓰는 검사명(여러 번 가능)")
    p.add_argument("--contact", help="request: 담당자 연락처")
    p.add_argument("--find", help="values: 이 글자가 들어간 값만")
    return run(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
