"""KNMIP Codebook 개정판 만들기: 앞 판본 + 변경 목록 → 새 판본 파일, 릴리스 노트 다시 쓰기.

쓰는 법: uv run python scripts/release.py 1.1
  1) src/knmip/data/knmip_changes_v1.1.json (변경 목록)을 먼저 쓴다.
  2) 이 스크립트가 knmip_codebook_v1.1.json 을 만들고 docs/RELEASES.md 를 모든 판본에 대해 다시 쓴다.
공개한 판본 파일은 고치지 않는다 — 고칠 것이 있으면 다음 판본의 변경 목록에 적는다.

이사회 승인 적기(관리자만): uv run python scripts/release.py 1.1 --board-date 2027-01-20 --board-meeting "제27대 12차 정기이사회"
  변경 목록에 이사회 날짜·회의 이름을 적고 상태를 「승인」으로 바꾼 뒤 판본을 다시 만든다. 그다음 정식 태그(v1.1)를 붙인다.
  승인은 두 단계다 — 항목마다 관리자 승인일(변경 목록의 approved_on), 판본마다 이사회 승인(board).
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import knmip

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src/knmip/data"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--board-date", help="이사회 승인일 YYYY-MM-DD")
    ap.add_argument("--board-meeting", help='이사회 이름, 예: "제27대 12차 정기이사회"')
    a = ap.parse_args()
    target = a.target
    if a.board_date or a.board_meeting:
        if not (a.board_date and a.board_meeting):
            sys.exit("--board-date 와 --board-meeting 을 함께 주세요.")
        from knmip import roles
        try:
            roles.require_admin()                    # 이사회 승인 기록은 관리자만(누가 적었는지는 git 기록에 남는다)
        except PermissionError as e:
            sys.exit(str(e))
        when = date.fromisoformat(a.board_date).isoformat()
        path = DATA / f"knmip_changes_v{target}.json"
        ch = json.loads(path.read_text(encoding="utf-8"))
        if ch.get("board") and ch["board"] != {**ch["board"], "date": when, "meeting": a.board_meeting}:
            sys.exit(f"{target} 에는 이미 이사회 승인이 적혀 있습니다: {ch['board']} — 고치려면 변경 목록 파일을 직접 확인하세요.")
        if when < ch["date"]:
            sys.exit(f"이사회 승인일({when})이 판본 날짜({ch['date']})보다 앞섭니다.")
        ch["board"] = {"date": when, "meeting": a.board_meeting, "recorded": date.today().isoformat()}
        ch["status"] = "승인"
        path.write_text(json.dumps(ch, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{target}: 이사회 승인 기록 — {a.board_meeting} ({when}). 다음: 정식 태그 v{target}")
    change = knmip.load_changes(target)
    book, _ = knmip.apply(knmip.load(change["based_on"]), change)
    (DATA / f"knmip_codebook_v{target}.json").write_text(json.dumps(book, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    knmip.load.cache_clear()
    first = knmip.load(knmip.VERSIONS[0])
    notes = ["# KNMIP Codebook 릴리스 노트", "",
             "선량조사용 영상검사 분류 및 명칭. 이 파일은 변경 목록(`knmip_changes_v*.json`)에서 자동으로 만든다 — 직접 고치지 않는다.",
             "원칙: 공개한 판본은 고치지 않는다 · 식별 번호(KNMIPID)는 다시 쓰지 않는다 · 항목은 지우지 않고 폐기한다.", ""]
    later = []
    for v in knmip.VERSIONS[1:]:
        ch = knmip.load_changes(v)
        _, diffs = knmip.apply(knmip.load(ch["based_on"]), ch)
        later.append(knmip.release_notes(ch, diffs))
    notes += list(reversed(later))
    notes += [f"## {first['version']} — {first['released']} ({first['status']})", "",
              f"{first['approved']}. 검사명칭 {len(first['entries'])}개, 속성 표 {len(first['attributes'])}개.",
              "2021년 TFT 검토용 엑셀을 그대로 옮긴 기준본(이름·코드가 엑셀 수식 결과와 일치).", ""]
    out = ROOT / "docs/RELEASES.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(notes), encoding="utf-8")
    problems = knmip.check(knmip.load(target))
    print(f"{target}: 검사명칭 {len(book['entries'])}개 · 어긋남 {len(problems['mismatch'])} · 겹침 {len(problems['duplicates'])} → {out}")


if __name__ == "__main__":
    main()
