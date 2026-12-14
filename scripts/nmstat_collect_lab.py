"""핵의학 체외검사·기능검사 코드의 심평원 진료행위 통계를 코드 × 연도로 받아 쌓는다.

쓰는 법: uv run python scripts/nmstat_collect_lab.py [--from-year 2010] [--workers 4]
- 대상 코드 = stats/nm_code_list.json 의 체외검사·기능검사
- 결과 = data/nmstat/counts_lab.json {"<코드>|<연도>": [요양기관 종별 줄…]} — git 제외
- 이미 받은 칸은 건너뛴다. 실패한 칸은 저장하지 않아 다시 돌리면 그 칸만 다시 묻는다.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import nmstat_explore as x  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "nmstat" / "counts_lab.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2010)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    codes = [r["code"] for r in json.loads((ROOT / "stats" / "nm_code_list.json").read_text())["codes"]
             if r["section"] in ("체외검사", "기능검사")]
    years = range(a.from_year, date.today().year)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [(c, y) for c in codes for y in years if f"{c}|{y}" not in cache]
    print(f"코드 {len(codes)} × 연도 {years[0]}~{years[-1]} — 받을 것 {len(todo)}건(이미 {len(cache)}건)", flush=True)
    lock, failed, done = threading.Lock(), [], [0]

    def one(cy):
        c, y = cy
        for wait in (0, 3, 8, 20, 45):
            time.sleep(wait)
            try:
                _, items = x.call("mdlrtActionInfoService/getMdlrtActionByClassesStats", pageNo=1, numOfRows=10,
                                  year=str(y), stdType="1", st5Cd=c)
                break
            except Exception:
                items = None
        with lock:
            if items is None:
                failed.append(cy)
            else:
                cache[f"{c}|{y}"] = items
            done[0] += 1
            if done[0] % 100 == 0:
                CACHE.write_text(json.dumps(cache, ensure_ascii=False))
                print(f"  {done[0]}/{len(todo)} 실패 {len(failed)}", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    CACHE.write_text(json.dumps(cache, ensure_ascii=False))
    print(f"끝: 받은 것 {len(todo) - len(failed)}건, 실패 {len(failed)}건")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
