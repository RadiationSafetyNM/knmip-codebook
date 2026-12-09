"""방사성의약품 생산·수입 실적 받기: 식약처 의약품 생산수입실적(공공데이터포털, 1471000) → stats/rp_perf.json

쓰는 법: DATA_GO_KR_KEY=… uv run python scripts/rp_perf.py [--from-year 2019]
- 이 API 는 품목 번호로 거르지 못해 연도 전체(약 2.3만 줄)를 넘겨 받으며 방사성의약품 품목만 남긴다.
- 자료는 2019년부터. 구분 = 생산 | 수입. **단위가 다르다: 생산 = 백만 원, 수입 = 미국 달러**(식약처 실적 보고 관행 — 2023년 유니텍 캡슐 1,957.9 = 19.6억 원, 이메딕스 919 = 약 130만 원으로 보도 값과 일치).
- 대상 품목 = stats/rp_products.json 의 ids(품목기준코드) — 먼저 scripts/rp_timeline.py 를 돌려 둔다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://apis.data.go.kr/1471000/MdcinPrdctnImportAcmsltService02/getMdcinPrdctnImportrstList02"
ROWS = 500


def page(key: str, year: int, no: int) -> tuple[int, list[dict]]:
    q = urllib.parse.urlencode({"serviceKey": key, "pageNo": no, "numOfRows": ROWS, "type": "json", "date_year": year})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
                b = json.loads(r.read().decode("utf-8"))
            if b["header"]["resultCode"] == "00":
                body = b["body"]
                return int(body["totalCount"]), [i["item"] for i in body.get("items", [])]
        except Exception:
            pass
        time.sleep(3 * 2 ** attempt)
    raise RuntimeError(f"{year}년 {no}쪽을 받지 못함")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2019)
    a = ap.parse_args()
    key = os.environ.get("DATA_GO_KR_KEY") or sys.exit("DATA_GO_KR_KEY 가 없습니다")
    want = {i for r in json.loads((ROOT / "stats/rp_products.json").read_text())["items"] for i in r["ids"]}
    out_path = ROOT / "stats/rp_perf.json"
    out = json.loads(out_path.read_text()) if out_path.exists() else {"unit": {"생산": "백만 원", "수입": "미국 달러"}, "years": [], "rows": {}}
    for year in range(a.from_year, date.today().year):
        if year in out["years"]:
            continue
        total, no, got, kept = 1, 0, 0, 0
        while got < total:
            no += 1
            total, items = page(key, year, no)
            if not items:
                break
            got += len(items)
            for it in items:
                if str(it.get("ITEM_SEQ")) in want and it.get("AMT") is not None:
                    d = out["rows"].setdefault(str(it["ITEM_SEQ"]), {}).setdefault(str(year), {})
                    part = (it.get("RESULT_PART") or "?").strip()
                    d[part] = round(d.get(part, 0) + float(it["AMT"]), 3)
                    kept += 1
        if got < total:
            sys.exit(f"{year}년: {total}줄 중 {got}줄만 받음 — 저장하지 않음")
        out["years"].append(year)
        out["made"] = date.today().isoformat()
        out_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        print(f"{year}년: {total}줄 중 방사성의약품 {kept}줄", flush=True)


if __name__ == "__main__":
    main()
