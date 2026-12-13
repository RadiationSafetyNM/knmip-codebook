"""핵의학 치료(HD071~073)의 입원·외래별 시행 횟수 — 심평원 진료행위 통계(성별·입원외래별).

    uv run python scripts/nmstat_io.py [--from-year 2010] [--to-year 작년]

- 기능: mdlrtActionInfoService/getMdlrtActionByGenderIpatOpatStats (연도 × 코드 → 성별 × 입원·외래 줄).
- 출력: stats/hira_tx_io.json — 정부 공개 통계라 저장소에 둔다. 받은 연도만 바꿔 넣고 나머지는 그대로.
- 학회 통계의 입원·외래 건수와 맞대는 데 쓴다(통계(회원) 탭 「치료 건수 대조」).
"""
import argparse
import json
import time
from datetime import date
from pathlib import Path

import nmstat_explore as x

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "stats/hira_tx_io.json"
CODES = ["HD071", "HD072", "HD073"]
OP = "mdlrtActionInfoService/getMdlrtActionByGenderIpatOpatStats"


def get(code: str, year: int) -> list[dict]:
    err = None
    for wait in (0, 3, 8, 15, 30):
        time.sleep(wait)
        try:
            return x.call(OP, pageNo=1, numOfRows=30, year=str(year), stdType="1", st5Cd=code)[1]
        except Exception as e:      # 서버가 바쁠 때의 엉뚱한 응답 — 다시
            err = e
    raise RuntimeError(f"{code} {year}: {err}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2010)
    ap.add_argument("--to-year", type=int, default=date.today().year - 1)
    a = ap.parse_args()
    out = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"codes": {}}
    for code in CODES:
        for y in range(a.from_year, a.to_year + 1):
            items = get(code, y)
            row = {"입원": {"uses": 0, "patients": 0}, "외래": {"uses": 0, "patients": 0}}
            sex = {}
            total = None
            for it in items:
                s, k = it.get("sexCdNm"), it.get("ipatOpatDgsTpCdNm")
                u, p = int(it.get("totUseQty") or 0), int(it.get("ptntCnt") or 0)
                if s == "계":
                    total = u
                elif k in row:
                    row[k]["uses"] += u
                    row[k]["patients"] += p      # 남·여를 더한 값(같은 해 입원과 외래를 모두 받은 사람은 양쪽에 있다)
                elif k == "소계":
                    sex[s] = u
            if not items:
                continue
            if total is not None and row["입원"]["uses"] + row["외래"]["uses"] != total:
                print(f"  {code} {y}: 입원 + 외래 {row['입원']['uses'] + row['외래']['uses']} ≠ 계 {total}")
            out["codes"].setdefault(code, {})[str(y)] = {**row, "total": total, "by_sex": sex}
            time.sleep(0.4)
        print(code, {y: (v["입원"]["uses"], v["외래"]["uses"]) for y, v in sorted(out["codes"].get(code, {}).items())})
    out = {"source": "건강보험심사평가원 진료행위정보서비스(공공데이터포털) — 성별·입원외래별 통계, 급여 청구 기준",
           "updated": date.today().isoformat(), "note": "uses = 시행 횟수, patients = 환자 수(남·여 합).",
           "codes": {c: dict(sorted(v.items())) for c, v in sorted(out["codes"].items())}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
