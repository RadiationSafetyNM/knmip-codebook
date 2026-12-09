"""2단계 수집: 심평원 진료행위 통계를 코드 × 연도 × 요양기관 종별로 받아 쌓는다(이어 받기·최근 연도 다시 받기).

쓰는 법: uv run python scripts/nmstat_collect.py [--from-year 2010] [--refresh 2]
- 대상 코드 = stats/hira_nm_codes.json 의 "핵의학 영상"·"골밀도(따로)" + stats/hira_nm_old_codes.json 의 PET 옛 코드
  (옛 코드는 until_year(2019)까지만 — 가공 단계에서 지금 코드에 더한다).
- 결과 = data/nmstat/counts.json  {"<코드>|<연도>": [요양기관 종별 줄…]} — git 제외(회원 전용 서비스의 원자료).
- 이미 받은 연도는 건너뛰고, 최근 --refresh 개 연도는 매번 다시 받는다(심평원이 늦게 고칠 수 있어서).
- 인증키 = DATA_GO_KR_KEY (.env). 개발계정 하루 10,000건.
- 한 건이라도 끝내 실패하면 종료 코드 1 — 예약 실행에서 뒤의 올리기(연도 단위 덮어쓰기)가 돌지 않게.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import nmstat_explore as x  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "nmstat" / "counts.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2010)
    ap.add_argument("--refresh", type=int, default=2, help="매번 다시 받을 최근 연도 수")
    a = ap.parse_args()
    codes = [c["st5Cd"] for c in json.loads((ROOT / "stats" / "hira_nm_codes.json").read_text())
             if c["category"] in ("핵의학 영상", "골밀도(따로)", "핵의학 치료")]
    old = json.loads((ROOT / "stats" / "hira_nm_old_codes.json").read_text())
    last = date.today().year - 1
    years = list(range(a.from_year, last + 1))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    pairs = [(c, y) for c in codes for y in years] + \
            [(o["old"], y) for o in old["codes"] for y in years if y <= old["until_year"]]
    todo = [(c, y) for c, y in pairs if f"{c}|{y}" not in cache or y > last - a.refresh]
    print(f"코드 {len(codes)}(+옛 PET {len(old['codes'])}) × 연도 {years[0]}~{years[-1]} — 받을 것 {len(todo)}건(이미 {len(cache)}건)")
    done, failed = 0, []
    for c, y in todo:
        for attempt in range(5):
            try:
                _, items = x.call("mdlrtActionInfoService/getMdlrtActionByClassesStats", pageNo=1, numOfRows=10,
                                  year=str(y), stdType="1", st5Cd=c)
                cache[f"{c}|{y}"] = items
                break
            except Exception as exc:
                if attempt == 4:
                    print(f"  실패 {c} {y}: {exc}", file=sys.stderr)
                    failed.append((c, y))
                time.sleep(5 * 2 ** attempt)          # 서버 자원 부족(resultCode 99)은 잠시 뒤 풀린다: 5·10·20·40초
        done += 1
        if done % 100 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False))
            print(f"  {done}/{len(todo)}", flush=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False))
    print(f"끝: {len(cache)}건 → {CACHE}")
    if failed:
        # 실패가 하나라도 있으면 멈춘다 — 그 연도를 빠진 채 올리면 DB 의 멀쩡한 줄이 지워진다(올리기는 연도 단위 덮어쓰기).
        sys.exit(f"실패 {len(failed)}건 — 올리기를 건너뜀")


if __name__ == "__main__":
    main()
