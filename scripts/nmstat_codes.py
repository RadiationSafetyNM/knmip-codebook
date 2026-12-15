"""행위 코드별 구분 통계 — 목록(stats/nm_code_list.json)의 코드마다 심평원 진료행위 통계를 구분별로 받아 코드별 파일로 둔다.

    uv run python scripts/nmstat_codes.py [--sections 영상,치료] [--from-year 2010] [--to-year 작년] [--refresh 0] [--workers 4]

- 줄 모양은 nmstat_tx.py(stats/hira_tx.json)와 같다: total · sex · io(성별 × 입원·외래) · age(성별 × 연령대) · area(시도) · inst(종별).
- 조회를 줄이려고 먼저 종별 통계로 받아 둔 건수(data/nmstat/counts.json, counts_lab.json)를 본다 —
  그 해 시행 횟수가 0 인 칸은 부르지 않고, 종별(inst)은 그 파일에서 채운다. 받아 둔 건수가 없는 칸은 건너뛴다.
- 이미 받은 칸은 다시 받지 않는다(--refresh N = 최근 N 년은 다시). 실패한 칸은 저장하지 않으니 다시 돌리면 그 칸만 받는다.
- 출력: stats/hira_codes/<코드>.json 과 index.json(코드·이름·분류·연도별 시행 횟수). 정부 공개 통계라 저장소에 둔다.
"""
import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import nmstat_tx as tx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "stats/hira_codes"
LIST = ROOT / "stats/nm_code_list.json"
CACHES = [ROOT / "data/nmstat/counts.json", ROOT / "data/nmstat/counts_lab.json"]
SEC = {"영상": "핵의학 영상", "치료": "핵의학 치료", "체외": "체외검사", "기능": "기능검사"}
lock = threading.Lock()


def fetch(code: str, y: int, inst_rows: list[dict]) -> dict | None:
    row = {"total": None, "io": {}, "age": {}, "area": {}, "inst": {}}
    for it in tx.get("getMdlrtActionByGenderIpatOpatStats", code, y):
        s, k, v = it.get("sexCdNm"), it.get("ipatOpatDgsTpCdNm"), tx.cell(it)
        if s == "계":
            row["total"] = v
        elif v and k == "소계":
            row.setdefault("sex", {})[s] = v
        elif v:
            row["io"].setdefault(s, {})[k] = v
    if row["total"] is None:
        return None
    for it in tx.get("getMdlrtActionByGenderAgeStats", code, y):
        s, b, v = it.get("sexCdNm"), it.get("ageCdNm"), tx.cell(it)
        if v and s != "계" and b not in tx.SUM:
            row["age"].setdefault(s, {})[b] = v
    for it in tx.get("getMdlrtActionByAreaStats", code, y):
        a, v = it.get("ykihoCdNm"), tx.cell(it)
        if v and a not in tx.SUM:
            row["area"][tx.AREA_FIX.get(a, a)] = v
    for it in inst_rows:
        t, v = it.get("diagCdNm"), tx.cell(it)
        if v and t not in tx.SUM:
            row["inst"][t] = v
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sections", default="영상,치료")
    ap.add_argument("--from-year", type=int, default=2010)
    ap.add_argument("--to-year", type=int, default=date.today().year - 1)
    ap.add_argument("--refresh", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    want = {SEC[s] for s in args.sections.split(",")}
    rows = [r for r in json.loads(LIST.read_text(encoding="utf-8"))["codes"] if r["section"] in want]
    cache = {}
    for p in CACHES:
        if p.exists():
            cache.update(json.loads(p.read_text(encoding="utf-8")))
    OUT.mkdir(parents=True, exist_ok=True)
    data, jobs = {}, []
    for r in rows:
        c, f = r["code"], OUT / f"{r['code']}.json"
        data[c] = json.loads(f.read_text(encoding="utf-8"))["years"] if f.exists() else {}
        for y in range(args.from_year, args.to_year + 1):
            inst = cache.get(f"{c}|{y}")
            tot = next((int(float(i.get("totUseQty") or 0)) for i in inst or [] if i.get("diagCdNm") == "계"), 0)
            if tot and (str(y) not in data[c] or y > args.to_year - args.refresh):
                jobs.append((c, y, inst))
    print(f"코드 {len(rows)}개, 받을 칸 {len(jobs)}개", flush=True)
    meta = {r["code"]: r for r in rows}
    done = fail = 0

    def save(c: str) -> None:
        r = meta[c]
        (OUT / f"{c}.json").write_text(json.dumps({"code": c, "name": r["name"], "section": r["section"], "kind": r["kind"],
                                                   "years": dict(sorted(data[c].items()))}, ensure_ascii=False) + "\n", encoding="utf-8")

    def work(j) -> None:
        nonlocal done, fail
        c, y, inst = j
        try:
            row = fetch(c, y, inst)
        except Exception as e:
            row = e
        with lock:
            if isinstance(row, Exception):
                fail += 1
            elif row:
                data[c][str(y)] = row
                save(c)
            done += 1
            if done % 100 == 0:
                print(f"  {done}/{len(jobs)} 실패 {fail}", flush=True)

    with ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(work, jobs))
    # 목차: 이 폴더에 있는 코드 파일 전부(다른 분류를 따로 돌려도 합쳐지게)
    index = []
    for f in sorted(OUT.glob("*.json")):
        if f.name == "index.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["years"]:
            # 이름은 심평원 통계가 돌려주는 이름(가장 최근 해) — 책자에서 읽은 이름은 마지막 단계만 있거나 깨진 곳이 있다
            api = next((i["st5CdNm"] for y in sorted(d["years"], reverse=True)
                        for i in cache.get(f"{d['code']}|{y}", []) if i.get("st5CdNm")), None)
            name = api or d["name"]
            tag = "골밀도" if "골밀도" in name else "가산" if d["kind"] == "주 가산" else None
            index.append({"code": d["code"], "name": name, "section": d["section"], "kind": d["kind"], "tag": tag,
                          "uses": {y: v["total"].get("uses", 0) for y, v in d["years"].items()}})
    (OUT / "index.json").write_text(json.dumps({
        "source": "건강보험심사평가원 진료행위정보서비스(공공데이터포털) — 성별·입원외래별, 성별·연령별, 지역별, 요양기관 종별 통계, 급여 청구 기준",
        "updated": date.today().isoformat(),
        "note": "uses = 시행 횟수, patients = 환자 수, amount_k = 진료 금액(천 원). 코드별 파일 <코드>.json 의 years 아래에 연도별 줄이 있다. tag = 골밀도(모든 진료과 합계) · 가산(본 검사에 덧붙는 코드, 검사 건수 아님).",
        "codes": index}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"끝: 받은 것 {done - fail}건, 실패 {fail}건, 목차 {len(index)}개", flush=True)
    raise SystemExit(1 if fail else 0)


if __name__ == "__main__":
    main()
