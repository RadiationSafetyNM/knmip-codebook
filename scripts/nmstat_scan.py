"""행위 코드 찾기: 가능한 5자리 번호를 진료행위 통계에 차례로 넣어, 그 해에 청구가 있었던 코드와 이름을 모은다.

수가 목록 API 는 지금 시행 중인 코드만 주고(없어진 코드는 안 나옴), 통계 API 는 코드 없이·앞부분만으로는 0건이라
번호를 하나씩 넣는 수밖에 없다. 값이 있으면 이름(st5CdNm)과 종별 합계(계 줄)를 남긴다.

  uv run python scripts/nmstat_scan.py --prefix HC HZ --years 2010 2014 2018
받은 것은 data/nmstat/scan.json 에 쌓는다(이어 받기, git 제외). 오류는 저장하지 않아 다시 돌리면 그 칸만 다시 묻는다.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from nmstat_explore import call

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/nmstat/scan.json"
OP = "mdlrtActionInfoService/getMdlrtActionByClassesStats"


def one(job: tuple[str, str]):
    code, year = job
    for wait in (0, 3, 8, 20):
        time.sleep(wait)
        try:
            total, items = call(OP, pageNo=1, numOfRows=20, year=year, stdType="1", st5Cd=code)
        except Exception:
            continue
        if not total:
            return job, 0
        tot = next((i for i in items if i.get("diagCdNm") == "계"), items[0])
        return job, {"name": tot.get("st5CdNm"), "uses": int(float(tot.get("totUseQty") or 0)),
                     "patients": int(float(tot.get("ptntCnt") or 0))}
    return job, None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", nargs="+", required=True)
    ap.add_argument("--years", nargs="+", required=True)
    ap.add_argument("--workers", type=int, default=6)
    o = ap.parse_args()
    got = json.loads(OUT.read_text()) if OUT.exists() else {}
    jobs = [(f"{p}{n:03d}", y) for y in o.years for p in o.prefix for n in range(1000) if f"{p}{n:03d}|{y}" not in got]
    print("물을 칸", len(jobs), flush=True)
    fail = 0
    with ThreadPoolExecutor(o.workers) as ex:
        for i, (job, r) in enumerate(ex.map(one, jobs), 1):
            if r is None:
                fail += 1
            else:
                got[f"{job[0]}|{job[1]}"] = r
            if i % 300 == 0 or i == len(jobs):
                OUT.write_text(json.dumps(got, ensure_ascii=False))
                print(i, "/", len(jobs), "· 값 있음", sum(1 for v in got.values() if v), "· 실패", fail, flush=True)


if __name__ == "__main__":
    main()
