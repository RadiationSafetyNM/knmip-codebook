"""방사성의약품 허가·취소 연표 자료 만들기: 심평원 약가마스터(의약품표준코드, 공공데이터포털 15067462) → stats/rp_products.json

쓰는 법: uv run python scripts/rp_timeline.py <받은 CSV 경로(cp949 또는 utf-8)>
- 품목(품목기준코드) 하나가 한 줄. 방사성의약품 = 특수관리약품구분 "방사성의약품" 또는 ATC V09(진단)·V10(치료).
- 취소일자는 허가 취소·자진 취하·양도양수를 가리지 않는다(사유는 이 파일에 없음).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TX = {"V10XA01": "I-131 요오드화나트륨 (갑상선)", "V10XA02": "I-131 MIBG", "V10XA": "I-131 기타 화합물", "V10XX03": "Ra-223 (조피고)",
      "V10XX04": "Lu-177 옥소도트레오타이드 (루타테라)", "V10XX05": "Lu-177 PSMA (플루빅토)", "V10BX01": "Sr-89 (뼈 전이 통증)",
      "V10BX02": "Sm-153 (뼈 전이 통증)", "V10AA": "Y-90 (관절·간)", "V10XX": "기타 치료용"}
DX = {"V09A": "진단 — 뇌·신경", "V09B": "진단 — 뼈", "V09C": "진단 — 신장", "V09D": "진단 — 간·담도·소화기", "V09E": "진단 — 폐",
      "V09F": "진단 — 갑상선", "V09G": "진단 — 심혈관", "V09H": "진단 — 염증·감염", "V09I": "진단 — 종양", "V09X": "진단 — 기타"}


def group(atc: str) -> tuple[str, bool]:
    if atc.startswith("V10"):
        for k in (atc, atc[:5], "V10XX"):
            if k in TX:
                return TX[k], True
        return "기타 치료용", True
    return DX.get(atc[:4], "분류 없음(ATC 미기재)"), False


PET_ATC = ("V09AX04", "V09AX05", "V09AX06", "V09AX07", "V09GX04", "V09IX04", "V09IX05", "V09IX06", "V09IX07", "V09IX08",
           "V09IX09", "V09IX10", "V09IX11", "V09IX12", "V09IX13", "V09IX14", "V09IX15", "V09IX16", "V09IX17")
OTHER_ATC = ("V09GX01", "V09HX01", "V09FX02", "V09FX03", "V09AB", "V09IX01", "V09IX02", "V09IB", "V09XX", "V09CX01", "V09EX")


def form(name: str, atc: str) -> str:
    """진단용 품목의 공급 형태 — 제너레이터·키트는 병원에서 표지해 쓰고, 나머지는 바로 쓰는 완제품이다."""
    if re.search(r"제너레이터|제네레이터", name):
        return "① 제너레이터 (Mo-99/Tc-99m)"
    if atc.startswith("V04"):
        return "⑥ 기타 (C-14 요소 호기 검사 등)"
    if atc.startswith(PET_ATC) or re.search(r"18\s?F|F-?18|13N|N-13|11C|C-11|68Ga|Ga-68|에프디지|FDG", name):
        return "⑤ PET 완제품 (F-18 등)"
    if re.search(r"테크네튬\(99|99mTc|99MTC|99엠티씨|과테크네[튬티]", name):
        return "③ Tc-99m 조제 완제품 (표지된 단위 용량)"
    if atc.startswith(OTHER_ATC) or re.search(r"탈륨|201|갈륨|67Ga|123|131|인듐|111|크롬|51Cr|제논|133", name):
        return "④ 다른 핵종 완제품 (Tl-201·I-123·Ga-67 등)"
    if atc.startswith("V09"):
        return "② 키트 (Tc-99m 표지용 콜드 키트)"
    return "⑦ 분류 못함 (ATC 없음)"


def dose_mci(spec: str, name: str) -> float | None:
    """I-131 품목의 용량(mCi). 약품규격 칸("100밀리퀴리") → 없으면 제품 이름("…캅셀0.9GBq", "…(I-131)50캅셀")에서."""
    m = re.fullmatch(r"([\d.]+)밀리퀴리", spec or "")
    if m:
        return float(m.group(1))
    m = re.search(r"([\d.]+)\s*GBq", name)
    if m:
        return round(float(m.group(1)) * 27.027)
    m = re.search(r"\)(\d+)(?:캅셀|캡슐)", name)
    return float(m.group(1)) if m else None


def main() -> None:
    raw = Path(sys.argv[1]).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949", errors="ignore")
    items: dict[str, dict] = {}
    for r in csv.DictReader(text.splitlines()):
        atc = (r.get("국제표준코드(ATC코드)") or "").strip()
        if r.get("특수관리약품구분") != "방사성의약품" and not atc.startswith(("V09", "V10")):
            continue
        k = r["품목기준코드"]
        it = items.setdefault(k, {"n": re.sub(r"\s*\([^()]*\d[^()]*\)\s*$", "", r["한글상품명"]).strip(),
                                  "c": re.sub(r"\(주\)|주식회사|\(유\)|\(재\)", "", r["업체명"]).strip(),
                                  "full": r["한글상품명"], "a": r["품목허가일자"] or None, "x": r["취소일자"] or None, "atc": atc, "paid": False, "ids": [k]})
        it["paid"] = it["paid"] or bool((r.get("제품코드(개정후)") or "").strip())
        if atc.startswith("V10XA"):       # I-131: 업체마다 용량을 품목 이름에 넣기도, 규격 칸에만 넣기도 해서 한 형식으로 모은다
            it["n"] = re.sub(r"[\d.]+\s*GBq$", "", re.sub(r"\)\d+(캅셀|캡슐)$", r")\1", it["n"]))   # 이름 속 용량은 떼고 d 로 옮긴다
            d = dose_mci(r.get("약품규격") or "", r["한글상품명"])
            if d:
                it.setdefault("d", set()).add(d)
    # 같은 업체가 같은 날 허가받아 같은 날 끝난 품목(용량만 다른 것)은 한 줄로 묶는다
    merged: dict[tuple, dict] = {}
    for it in items.values():
        if not it["a"]:
            continue
        it["g"], it["tx"] = group(it["atc"])
        it["f"] = "치료용" if it["tx"] else form(it["full"], it["atc"])
        k = (it["c"], it["g"], it["f"], it["a"], it["x"])
        if k in merged:
            m = merged[k]
            i = 0
            while i < min(len(m["n"]), len(it["n"])) and m["n"][i] == it["n"][i]:
                i += 1
            if i >= 6:   # 앞머리가 충분히 같을 때만 줄인다(아니면 첫 품목 이름을 둔다)
                m["n"] = m["n"][:i].rstrip("(0123456789. ")
            m["k"] += 1
            m["ids"] += it["ids"]
            if it.get("d"):
                m["d"] = m.get("d", set()) | it["d"]
            m["paid"] = m["paid"] or it["paid"]
        else:
            merged[k] = {**it, "k": 1}
    rows = list(merged.values())
    # 생산·수입 실적(식약처, scripts/rp_perf.py 가 받아 둔 것)을 줄마다 더해 붙인다 — 생산 = 백만 원, 수입 = 미국 달러
    perf_path = ROOT / "stats" / "rp_perf.json"
    perf = json.loads(perf_path.read_text()) if perf_path.exists() else {"rows": {}, "years": []}
    for r in rows:
        p: dict[str, dict[str, float]] = {}
        for i in r["ids"]:
            for y, d in perf["rows"].get(i, {}).items():
                for part, v in d.items():
                    p.setdefault(y, {})[part] = round(p.get(y, {}).get(part, 0) + v, 3)
        if p:
            r["perf"] = p
    for r in rows:
        r.pop("full", None)
        if r.get("d"):
            r["d"] = sorted(r["d"])
    rows.sort(key=lambda r: (not r["tx"], r["g"], r["a"]))
    out = {"source": "건강보험심사평가원 약가마스터 의약품표준코드(공공데이터포털)", "made": date.today().isoformat(),
           "file": sys.argv[2] if len(sys.argv) > 2 else Path(sys.argv[1]).name,
           "perf_years": sorted(perf["years"]), "perf_source": "식품의약품안전처 의약품 생산수입실적(공공데이터포털)", "items": rows}
    (ROOT / "stats" / "rp_products.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"품목 {len(items)}개 → {len(rows)}줄(치료용 {sum(r['tx'] for r in rows)}) → stats/rp_products.json")


if __name__ == "__main__":
    main()
