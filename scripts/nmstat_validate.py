"""자료 검증(내부 정합성): 받아 둔 심평원 통계(data/nmstat/counts.json)가 스스로 앞뒤가 맞는지 본다.

쓰는 법: uv run python scripts/nmstat_validate.py [--refetch 60] [--codes] [--out data/nmstat/validation.json]
방법의 정의 = docs/VALIDATION.md (2층 「내부 정합성」). 검사 이름(V1~V8)은 그 문서와 같다.

- V1 구조      : 받아야 할 (코드, 연도)가 다 있는가, 실패 응답이 섞였는가, 「계」 줄이 있는가
- V2 합계      : 종별 합 = 계 (횟수·금액). 환자 수는 가장 큰 종별 ≤ 계 ≤ 종별 합(한 환자가 여러 종별에 갈 수 있음)
- V3 환자≤횟수 : 환자 수 ≤ 시행 횟수
- V4 건당 금액 : 금액 ÷ 횟수 가 전년 대비 ±20 % 안인가, 종별 사이에 0.7~1.3 배 안인가(수가는 정해진 값이라 튀면 코드 혼입·단위 오류)
- V5 급변      : 시행 횟수가 전년 대비 ±30 % 넘게 바뀐 코드(두 해 모두 500건 이상) — 틀렸다는 뜻이 아니라 원인을 적어야 할 목록
- V6 코드 범위 : (--codes, 호출 필요) 지금 수가 목록의 핵의학 코드와 수집 대상이 같은가
- V7 재현성    : (--refetch N, 호출 필요) 무작위 N 건을 다시 받아 캐시와 같은가
- V8 원자료 지문: counts.json 의 SHA-256 — 논문 수치가 어느 원자료에서 나왔는지 남긴다

결과 파일에는 회원 전용 원자료의 값이 들어가므로 git 에 넣지 않는다(data/nmstat/ 는 제외 대상).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
CACHE = ROOT / "data" / "nmstat" / "counts.json"
TYPES = ["상급종합병원", "종합병원", "병원급", "의원급", "보건기관등"]
USE_CATS = ("핵의학 영상", "골밀도(따로)", "핵의학 치료")


def num(v):
    return int(v) if v not in (None, "") else None


def rows_of(items: list[dict]) -> dict[str, dict]:
    """응답 한 건 → {종별 이름: {p 환자, u 횟수, a 금액(천 원)}} (값이 없는 종별은 뺀다)."""
    out = {}
    for it in items:
        p, u, a = num(it.get("ptntCnt")), num(it.get("totUseQty")), num(it.get("diagAmt"))
        if p is None and u is None and a is None:
            continue
        out[it.get("diagCdNm", "?")] = {"p": p, "u": u, "a": a}
    return out


def expected_pairs(last: int) -> list[tuple[str, int]]:
    codes = [c["st5Cd"] for c in json.loads((ROOT / "stats" / "hira_nm_codes.json").read_text()) if c["category"] in USE_CATS]
    old = json.loads((ROOT / "stats" / "hira_nm_old_codes.json").read_text())
    years = range(2010, last + 1)
    return [(c, y) for c in codes for y in years] + [(o["old"], y) for o in old["codes"] for y in years if y <= old["until_year"]]


def check_internal(cache: dict) -> dict:
    last = max(int(k.split("|")[1]) for k in cache)
    rep: dict = {"last_year": last}

    # V1 구조
    exp = expected_pairs(last)
    missing = [f"{c}|{y}" for c, y in exp if f"{c}|{y}" not in cache]
    errors = [k for k, items in cache.items() if any("error" in it for it in items)]
    data = {k: rows_of(items) for k, items in cache.items()}
    no_total = [k for k, r in data.items() if r and "계" not in r]
    rep["V1"] = {"expected": len(exp), "cached": len(cache), "missing": missing, "error_items": errors,
                 "with_data": sum(1 for r in data.values() if r), "no_total_row": no_total}

    # V2 합계 · V3 환자 ≤ 횟수
    v2_u, v2_a, v2_p, v3 = [], [], [], []
    n2 = 0
    for k, r in data.items():
        if "계" not in r:
            continue
        n2 += 1
        t, parts = r["계"], [r[x] for x in TYPES if x in r]
        su = sum(x["u"] or 0 for x in parts)
        sa = sum(x["a"] or 0 for x in parts)
        ps = [x["p"] or 0 for x in parts]
        if (t["u"] or 0) != su:
            v2_u.append({"key": k, "total": t["u"], "sum": su})
        if abs((t["a"] or 0) - sa) > len(parts):               # 천 원 단위 반올림: 종별 수만큼은 어긋날 수 있다
            v2_a.append({"key": k, "total": t["a"], "sum": sa})
        if ps and not (max(ps) <= (t["p"] or 0) <= sum(ps)):
            v2_p.append({"key": k, "total": t["p"], "max": max(ps), "sum": sum(ps)})
        for name, x in r.items():
            if x["p"] is not None and x["u"] is not None and x["p"] > x["u"]:
                v3.append({"key": k, "type": name, "patients": x["p"], "uses": x["u"]})
    rep["V2"] = {"checked": n2, "uses_mismatch": v2_u, "amount_mismatch": v2_a, "patients_out_of_range": v2_p}
    rep["V3"] = {"violations": v3}

    # V4 건당 금액
    unit: dict[str, dict[int, float]] = defaultdict(dict)
    v4_type = []
    for k, r in data.items():
        c, y = k.split("|")
        t = r.get("계")
        if not t or not t["u"] or t["u"] < 100 or not t["a"]:
            continue
        unit[c][int(y)] = t["a"] / t["u"]
        for name in TYPES:
            x = r.get(name)
            if x and x["u"] and x["u"] >= 100 and x["a"]:
                ratio = (x["a"] / x["u"]) / unit[c][int(y)]
                if not 0.7 <= ratio <= 1.3:
                    v4_type.append({"key": k, "type": name, "ratio": round(ratio, 3)})
    v4_yoy = []
    for c, ys in unit.items():
        for y in sorted(ys):
            if y - 1 in ys:
                ch = ys[y] / ys[y - 1] - 1
                if abs(ch) > 0.20:
                    v4_yoy.append({"code": c, "year": y, "unit_prev": round(ys[y - 1], 1), "unit": round(ys[y], 1), "change": round(ch, 3)})
    rep["V4"] = {"codes_checked": len(unit), "yoy_over_20pct": v4_yoy, "type_ratio_out_of_range": v4_type}

    # V5 급변 — 가공 뒤 값(옛 PET 코드를 지금 코드에 더한 뒤)으로 본다
    import nmstat_build as b
    code_rows, count_rows, _ = b.build()
    name = {c["st5_cd"]: c["name"] for c in code_rows}
    tot: dict[str, dict[int, int]] = defaultdict(dict)
    for c, y, t, _p, u, _a in count_rows:
        if t == "계" and u is not None:
            tot[c][y] = u
    v5 = []
    for c, ys in tot.items():
        for y in sorted(ys):
            if y - 1 in ys and min(ys[y], ys[y - 1]) >= 500:
                ch = ys[y] / ys[y - 1] - 1
                if abs(ch) > 0.30:
                    v5.append({"code": c, "name": name.get(c, ""), "year": y, "prev": ys[y - 1], "uses": ys[y], "change": round(ch, 3)})
    first_last = [{"code": c, "name": name.get(c, ""), "first": min(ys), "last": max(ys)} for c, ys in sorted(tot.items())
                  if min(ys) > 2010 or max(ys) < last]
    rep["V5"] = {"codes": len(tot), "jumps_over_30pct": v5, "partial_span": first_last}
    return rep


def _retry(fn, tries: int = 4):
    """심평원 서버 부하(resultCode 99)는 잠시 뒤 풀린다 — 5·10·20초 쉬고 다시."""
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(5 * 2 ** i)


def check_codes() -> dict:
    """V6: 지금 수가 목록의 핵의학 코드(분류 번호 기준) ↔ 수집 대상."""
    import nmstat_explore as x
    listed = json.loads((ROOT / "stats" / "hira_nm_codes.json").read_text())
    have = {c["st5Cd"] for c in listed}
    now: dict[str, str] = {}
    for prefix in x.PREFIXES:
        page = 1
        while True:
            total, items = _retry(lambda: x.call("mdfeeCrtrInfoService/getDiagnossMdfeeList", pageNo=page, numOfRows=500, mdfeeCd=prefix))
            for it in items:
                cd = str(it.get("mdfeeCd", ""))[:5]
                if cd:
                    now.setdefault(cd, str(it.get("korNm", "")))
            if page * 500 >= total:
                break
            page += 1
    return {"listed_now": len(now), "in_inventory": len(have),
            "new_in_fee_list": sorted(f"{c} {now[c]}" for c in set(now) - have),
            "gone_from_fee_list": sorted(c for c in have - set(now) if c[:2] in x.PREFIXES)}


def check_refetch(cache: dict, n: int, seed: int) -> dict:
    """V7: 무작위 N 건을 다시 받아 캐시와 같은지(값 세 가지 × 종별)."""
    import nmstat_explore as x
    keys = sorted(k for k, items in cache.items() if rows_of(items))
    sample = random.Random(seed).sample(keys, min(n, len(keys)))
    diff, failed = [], []
    for k in sample:
        c, y = k.split("|")
        try:
            _, items = _retry(lambda: x.call("mdlrtActionInfoService/getMdlrtActionByClassesStats", pageNo=1, numOfRows=10,
                                             year=y, stdType="1", st5Cd=c))
        except Exception as exc:                      # 서버 부하(resultCode 99)는 차이가 아니라 "못 받음"
            failed.append({"key": k, "error": str(exc)[:80]})
            continue
        a, b = rows_of(cache[k]), rows_of(items)
        if a != b:
            diff.append({"key": k, "cached": a.get("계"), "now": b.get("계")})
    return {"seed": seed, "sampled": len(sample), "same": len(sample) - len(diff) - len(failed), "different": diff, "not_fetched": failed}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refetch", type=int, default=0, help="V7: 다시 받아 볼 건수(0 = 안 함)")
    ap.add_argument("--seed", type=int, default=20261210)
    ap.add_argument("--codes", action="store_true", help="V6: 지금 수가 목록과 코드 범위 대조(호출)")
    ap.add_argument("--out", default=str(ROOT / "data" / "nmstat" / "validation.json"))
    a = ap.parse_args()
    raw = CACHE.read_bytes()
    cache = json.loads(raw)
    rep = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "today": date.today().isoformat(),
           "V8": {"file": "data/nmstat/counts.json", "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "keys": len(cache)}}
    rep.update(check_internal(cache))
    if a.codes:
        try:
            rep["V6"] = check_codes()
        except Exception as exc:                      # 서버가 끝내 안 받으면 검사 자체를 "못 함"으로 남긴다(통과로 읽지 않게)
            rep["V6"] = {"not_done": str(exc)[:120]}
    if a.refetch:
        rep["V7"] = check_refetch(cache, a.refetch, a.seed)
    Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1))

    v1, v2, v4, v5 = rep["V1"], rep["V2"], rep["V4"], rep["V5"]
    print(f"V8 원자료 지문  {rep['V8']['sha256'][:16]}…  {rep['V8']['keys']}건")
    print(f"V1 구조        받아야 할 {v1['expected']} · 빠짐 {len(v1['missing'])} · 실패 응답 {len(v1['error_items'])} · 값 있는 건 {v1['with_data']} · 계 줄 없음 {len(v1['no_total_row'])}")
    print(f"V2 합계        {v2['checked']}건 중 횟수 불일치 {len(v2['uses_mismatch'])} · 금액 불일치 {len(v2['amount_mismatch'])} · 환자 수 범위 밖 {len(v2['patients_out_of_range'])}")
    print(f"V3 환자≤횟수   위반 {len(rep['V3']['violations'])}")
    print(f"V4 건당 금액   코드 {v4['codes_checked']} · 전년 대비 ±20% 초과 {len(v4['yoy_over_20pct'])} · 종별 비 범위 밖 {len(v4['type_ratio_out_of_range'])}")
    print(f"V5 급변        코드 {v5['codes']} · ±30% 초과 {len(v5['jumps_over_30pct'])} · 일부 연도만 있는 코드 {len(v5['partial_span'])}")
    if "V6" in rep:
        v6 = rep["V6"]
        if "not_done" in v6:
            print(f"V6 코드 범위   못 함 — {v6['not_done']}")
        else:
          print(f"V6 코드 범위   수가 목록 {v6['listed_now']} · 목록에 새로 보이는 코드 {len(v6['new_in_fee_list'])} · 목록에서 사라진 코드 {len(v6['gone_from_fee_list'])}")
    if "V7" in rep:
        v7 = rep["V7"]
        print(f"V7 재현성      {v7['sampled']}건 다시 받음 · 같음 {v7['same']} · 다름 {len(v7['different'])} · 못 받음 {len(v7['not_fetched'])}")
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
