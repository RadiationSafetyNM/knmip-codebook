"""조회 웹페이지 만들기: site/index.html + 판본마다 자료(JSON·CSV) → site/_build/  (GitHub Pages 가 이 폴더를 올린다)."""
import csv
import json
import shutil
from pathlib import Path

import knmip

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site/_build"


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "data").mkdir(parents=True)
    shutil.copy(ROOT / "site/index.html", OUT / "index.html")
    shutil.copy(ROOT / "docs/RELEASES.md", OUT / "RELEASES.md")
    index = []
    for v in knmip.VERSIONS:
        book = knmip.load(v)
        rows = []
        for e, c in zip(book["entries"], knmip.entries(book)):
            rows.append({"knmip_id": c["knmip_id"], "name": c["name"], "code": c["code"], "edi": e["edi"],
                         "ksnm_statistics_name": e["ksnm_statistics_name"], "exams_2019": e["exams_2019"],
                         "status": e.get("status") or "active", "first_release_date": e.get("first_release_date"),
                         "last_update_date": e.get("last_update_date"), "last_update_reason": e.get("last_update_reason"),
                         "replaced_by": e.get("replaced_by"), "picks": e["picks"]})
        data = {"version": v, "status": book["status"], "released": book["released"], "approved": book.get("approved"),
                "entries": rows, "attributes": book["attributes"]}
        (OUT / f"data/v{v}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        shutil.copy(ROOT / f"src/knmip/data/knmip_codebook_v{v}.json", OUT / f"data/knmip_codebook_v{v}.json")
        with open(OUT / f"data/knmip_v{v}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            cols = ["knmip_id", "name", "code", "edi", "ksnm_statistics_name", "status", "first_release_date",
                    "last_update_date", "last_update_reason", "replaced_by"]
            w.writerow(cols)
            w.writerows([["" if r[c] is None else r[c] for c in cols] for r in rows])
        index.append({"version": v, "status": book["status"], "released": book["released"], "n": len(rows)})
    (OUT / "data/index.json").write_text(json.dumps({"current": knmip.CURRENT, "versions": index}, ensure_ascii=False))
    print(f"site → {OUT} ({len(index)}개 판본)")


if __name__ == "__main__":
    main()
