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
                                  "a": r["품목허가일자"] or None, "x": r["취소일자"] or None, "atc": atc, "paid": False, "ids": [k]})
        it["paid"] = it["paid"] or bool((r.get("제품코드(개정후)") or "").strip())
    # 같은 업체가 같은 날 허가받아 같은 날 끝난 품목(용량만 다른 것)은 한 줄로 묶는다
    merged: dict[tuple, dict] = {}
    for it in items.values():
        if not it["a"]:
            continue
        it["g"], it["tx"] = group(it["atc"])
        k = (it["c"], it["g"], it["a"], it["x"])
        if k in merged:
            m = merged[k]
            i = 0
            while i < min(len(m["n"]), len(it["n"])) and m["n"][i] == it["n"][i]:
                i += 1
            m["n"] = (m["n"][:i].rstrip("(0123456789. ") or m["n"])
            m["k"] += 1
            m["ids"] += it["ids"]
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
    rows.sort(key=lambda r: (not r["tx"], r["g"], r["a"]))
    out = {"source": "건강보험심사평가원 약가마스터 의약품표준코드(공공데이터포털)", "made": date.today().isoformat(),
           "file": sys.argv[2] if len(sys.argv) > 2 else Path(sys.argv[1]).name,
           "perf_years": sorted(perf["years"]), "perf_source": "식품의약품안전처 의약품 생산수입실적(공공데이터포털)", "items": rows}
    (ROOT / "stats" / "rp_products.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"품목 {len(items)}개 → {len(rows)}줄(치료용 {sum(r['tx'] for r in rows)}) → stats/rp_products.json")


if __name__ == "__main__":
    main()
