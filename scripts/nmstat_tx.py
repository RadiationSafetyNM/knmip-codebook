"""핵의학 치료(HD071~073)의 구분별 통계 — 심평원 진료행위 통계가 주는 구분을 받은 그대로 모은다.

    uv run python scripts/nmstat_tx.py [--from-year 2010] [--to-year 작년]

- 기능(mdlrtActionInfoService): getMdlrtActionByGenderIpatOpatStats(성별 × 입원·외래),
  getMdlrtActionByGenderAgeStats(성별 × 연령대 10세 단위), getMdlrtActionByAreaStats(요양기관 소재 시도),
  getMdlrtActionByClassesStats(요양기관 종별).
- 수집은 묶지 않는다: 성별·연령대·시도·종별을 주는 대로, 값도 셋(시행 횟수·환자 수·진료 금액) 모두 둔다.
  권역이나 넓은 연령대로 묶는 것은 화면에서 한다.
- 빈 칸(값 없음)은 0 으로 채우지 않고 뺀다 — 그래서 구분별 합이 계보다 작은 해가 있다(실행할 때 알려 준다).
- 출력: stats/hira_tx.json — 정부 공개 통계라 저장소에 둔다. 받은 연도만 바꿔 넣고 나머지는 그대로.
"""
import argparse
import json
import time
from datetime import date
from pathlib import Path

import nmstat_explore as x

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "stats/hira_tx.json"
CODES = ["HD071", "HD072", "HD073"]
SVC = "mdlrtActionInfoService/"
AREA_FIX = {"전남광주": "전남"}      # 광주가 따로 있다 — 이 줄은 전남
SUM = ("계", "소계")


def get(op: str, code: str, year: int) -> list[dict]:
    err = None
    for wait in (0, 3, 8, 15, 30):
        time.sleep(wait)
        try:
            return x.call(SVC + op, pageNo=1, numOfRows=100, year=str(year), stdType="1", st5Cd=code)[1]
        except Exception as e:      # 서버가 바쁠 때의 엉뚱한 응답 — 다시
            err = e
    raise RuntimeError(f"{op} {code} {year}: {err}")


def cell(it: dict) -> dict | None:
    """한 줄의 값 셋. 셋 다 비었으면 None."""
    v = {k: int(it[src]) for k, src in (("uses", "totUseQty"), ("patients", "ptntCnt"), ("amount_k", "diagAmt")) if it.get(src)}
    return v or None


def one(code: str, y: int) -> dict | None:
    row = {"total": None, "io": {}, "age": {}, "area": {}, "inst": {}}
    for it in get("getMdlrtActionByGenderIpatOpatStats", code, y):
        s, k, v = it.get("sexCdNm"), it.get("ipatOpatDgsTpCdNm"), cell(it)
        if s == "계":
            row["total"] = v
        elif v and k == "소계":
            row.setdefault("sex", {})[s] = v
        elif v:
            row["io"].setdefault(s, {})[k] = v
    if row["total"] is None:
        return None
    for it in get("getMdlrtActionByGenderAgeStats", code, y):
        s, b, v = it.get("sexCdNm"), it.get("ageCdNm"), cell(it)
        if v and s != "계" and b not in SUM:
            row["age"].setdefault(s, {})[b] = v
    for it in get("getMdlrtActionByAreaStats", code, y):
        a, v = it.get("ykihoCdNm"), cell(it)
        if v and a not in SUM:
            row["area"][AREA_FIX.get(a, a)] = v
    for it in get("getMdlrtActionByClassesStats", code, y):
        t, v = it.get("diagCdNm"), cell(it)
        if v and t not in SUM:
            row["inst"][t] = v
    tot = row["total"].get("uses")
    sums = {"입원·외래": sum(v.get("uses", 0) for s in row["io"].values() for v in s.values()),
            "연령대": sum(v.get("uses", 0) for s in row["age"].values() for v in s.values()),
            "시도": sum(v.get("uses", 0) for v in row["area"].values()),
            "종별": sum(v.get("uses", 0) for v in row["inst"].values())}
    off = {k: v for k, v in sums.items() if v != tot}
    if off:
        print(f"  {code} {y}: 계 {tot} ≠ {off}")
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2010)
    ap.add_argument("--to-year", type=int, default=date.today().year - 1)
    args = ap.parse_args()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    codes = old.get("codes", {}) if old.get("format") == 2 else {}      # 옛 모양(입원·외래만)은 버리고 다시 받는다
    for code in CODES:
        for y in range(args.from_year, args.to_year + 1):
            row = one(code, y)
            if row:
                codes.setdefault(code, {})[str(y)] = row
            time.sleep(0.3)
        print(code, {y: v["total"].get("uses") for y, v in sorted(codes.get(code, {}).items())})
    out = {"format": 2,
           "source": "건강보험심사평가원 진료행위정보서비스(공공데이터포털) — 성별·입원외래별, 성별·연령별, 지역별, 요양기관 종별 통계, 급여 청구 기준",
           "updated": date.today().isoformat(),
           "note": "uses = 시행 횟수, patients = 환자 수, amount_k = 진료 금액(천 원). io·age 는 성별 아래에 있다. 시도는 요양기관 소재지. 빈 칸은 뺐다.",
           "codes": {c: dict(sorted(v.items())) for c, v in sorted(codes.items())}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
