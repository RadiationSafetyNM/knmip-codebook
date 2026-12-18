"""조회 웹페이지 만들기: site/index.html + 판본마다 자료(JSON·CSV) → site/_build/  (GitHub Pages 가 이 폴더를 올린다)."""
import csv
import json
import os
import shutil
from pathlib import Path

import knmip

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site/_build"


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "data").mkdir(parents=True)
    # 관리자 연락처는 저장소에 적지 않고 만들 때 넣는다(환경 변수 KNMIP_ADMIN_CONTACT — GitHub 저장소 변수에서 옴)
    page = (ROOT / "site/index.html").read_text(encoding="utf-8")
    (OUT / "index.html").write_text(page.replace("__ADMIN_CONTACT__", os.environ.get("KNMIP_ADMIN_CONTACT", "")), encoding="utf-8")
    shutil.copy(ROOT / "docs/RELEASES.md", OUT / "RELEASES.md")
    shutil.copy(ROOT / "stats/rp_link.json", OUT / "data/rp_link.json")           # 약별 공급 ↔ 검사 잇기(건수는 없음)
    shutil.copy(ROOT / "stats/rp_products.json", OUT / "data/rp_products.json")   # 방사성의약품 허가·취소 연표(공개 자료)
    shutil.copy(ROOT / "stats/hira_tx.json", OUT / "data/hira_tx.json")     # 치료 코드의 구분별(입원·외래, 성별·연령대, 시도, 종별) 통계(심평원 공개 통계)
    if (ROOT / "stats/hira_codes/index.json").exists():        # 행위 코드별 구분 통계(코드마다 파일 하나 — 화면에서 고른 코드만 불러온다)
        shutil.copytree(ROOT / "stats/hira_codes", OUT / "data/codes")
    index = []
    for v in knmip.VERSIONS:
        book = knmip.load(v)
        rows = []
        for e, c in zip(book["entries"], knmip.entries(book)):
            rows.append({"knmip_id": c["knmip_id"], "name": c["name"], "code": c["code"], "edi": e["edi"],
                         "ksnm_statistics_name": e["ksnm_statistics_name"], "exams_2019": e["exams_2019"],
                         "status": e.get("status") or "active", "first_release_date": e.get("first_release_date"),
                         "last_update_date": e.get("last_update_date"), "last_update_reason": e.get("last_update_reason"),
                         "replaced_by": e.get("replaced_by"), "approved_date": e.get("approved_date"), "picks": e["picks"]})
        data = {"version": v, "status": book["status"], "released": book["released"], "approved": book.get("approved"), "board": book.get("board"),
                "entries": rows, "attributes": book["attributes"]}
        (OUT / f"data/v{v}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        shutil.copy(ROOT / f"src/knmip/data/knmip_codebook_v{v}.json", OUT / f"data/knmip_codebook_v{v}.json")
        with open(OUT / f"data/knmip_v{v}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            cols = ["knmip_id", "name", "code", "edi", "ksnm_statistics_name", "status", "first_release_date",
                    "approved_date",
                    "last_update_date", "last_update_reason", "replaced_by"]
            w.writerow(cols)
            w.writerows([["" if r[c] is None else r[c] for c in cols] for r in rows])
        index.append({"version": v, "status": book["status"], "released": book["released"], "n": len(rows)})
    (OUT / "data/index.json").write_text(json.dumps({"current": knmip.CURRENT, "versions": index}, ensure_ascii=False))
    print(f"site → {OUT} ({len(index)}개 판본)")


if __name__ == "__main__":
    main()
