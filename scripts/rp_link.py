"""약별 "공급 ↔ 검사" 잇기 자료 만들기 → stats/rp_link.json  (통계(회원) 탭의 「약별 공급과 검사」 표가 쓴다)

쓰는 법: uv run python scripts/rp_link.py     (먼저 rp_timeline.py · rp_perf.py 를 돌려 둔다)
- 다리 = KNMIP 코드북: 표준명칭마다 방사성의약품(picks.rp)과 EDI 가 있다 → 약 → 행위 코드 5자리.
- 한 코드에 약이 여럿이면(심근 SPECT 등) 코드북의 2019년 학회 건수 비로 나눈다(share). 건수가 모두 0 이면 똑같이 나눈다.
- 공급 = stats/rp_products.json 품목을 ATC 접두·제품 이름으로 묶는다(아래 GROUPS — 사람이 정한 규칙, 검토 대상).
- 검사 건수 자체는 여기 넣지 않는다(회원 전용 자료) — 화면이 회원 자료에 share 를 곱해 계산한다.
"""
from __future__ import annotations

import collections
import json
import re
from datetime import date
from pathlib import Path

import knmip

ROOT = Path(__file__).resolve().parent.parent
# (이름, 코드북 rp 정규식, 품목 ATC 접두, 품목 이름 정규식, 형태)
GROUPS = [
    ("뼈 — MDP·HDP", r"MDP", ("V09BA01", "V09BA02"), r"메드론|엠디피|MDP|메칠렌디포스폰|에치디피|HDP|옥시드론", "키트"),
    ("심근 — MIBI", r"MIBI", ("V09GA01",), r"세스타미비|카디올라이트|MIBI", "키트"),
    ("심근 — Tetrofosmin", r"Tetr[ao]fosmin", ("V09GA02",), r"마이오뷰|테트로포스민", "키트"),
    ("심근 — Tl-201", r"201Tl", ("V09GX01",), r"탈륨|탈리움", "완제품"),
    ("뇌혈류 — HMPAO·ECD", r"HMPAO(?! labelled)", ("V09AA",), r"엑사메타짐|세레텍|뉴롤라이트|비시세이트", "키트"),
    ("신장 — DTPA", r"DTPA", ("V09CA01",), r"디티피에이|펜테트|펜테틱|DTPA", "키트"),
    ("신장 — DMSA", r"DMSA", ("V09CA02",), r"디엠에스에이|DMSA|디메르캅토", "키트"),
    ("신장 — MAG3", r"MAG3", ("V09CA03", "V09CX"), r"매그3|엠에이지3|메르티아티드|베티아티드", "키트"),
    ("간·림프 — Phytate", r"Phytate", ("V09DB07",), r"피친산|피트산", "키트"),
    ("담도 — Mebrofenin", r"Mebrofenin", ("V09DA04",), r"메브로페닌", "키트"),
    ("폐 — MAA", r"MAA", ("V09EB01",), r"대응집|엠에이에이|MAA|마크로", "키트"),
    ("적혈구 표지 — PYP", r"RBC", ("V09BA03",), r"피와이피|피로인산", "키트"),
    ("PET — FDG", r"\[18F\]FDG", ("V09IX04",), r"에프디지|FDG|플루데옥시|플루오로-D-글루코스|플로로데옥시", "완제품"),
    ("PET — FP-CIT", r"FP-CIT", (), r"에프피씨아이티|FP-?CIT|피디뷰", "완제품"),
    ("PET — NaF", r"\[18F\]NaF", ("V09IX06",), r"소듐플루오라이드|플루오르화나트륨", "완제품"),
    ("PET — FDOPA", r"FDOPA", ("V09IX05",), r"에프도파|도파체크", "완제품"),
    ("I-123 MIBG", r"\[123I\]MIBG", ("V09IX01",), r"메타요오드벤질구아니딘\(123|엠아이비지\(123", "완제품"),
]
GEN = "Tc-99m 제너레이터 (Tc-99m 검사 전체)"


def main() -> None:
    book = knmip.load(knmip.VERSIONS[-1])
    num = lambda v: float(v) if isinstance(v, (int, float)) else 0.0
    w: dict[str, dict[str, float]] = collections.defaultdict(lambda: collections.defaultdict(float))
    for e in book["entries"]:
        if (e.get("status") or "active") == "retired" or not e.get("edi"):
            continue
        cs = [c[:5] for c in re.split(r"[+/,\s]+", str(e["edi"])) if re.fullmatch(r"H[A-Z]\d{3}\w*", c)]
        for c in cs:
            w[c][e["picks"]["rp"]] += num(e.get("exams_2019")) / len(cs)
    share: dict[str, dict[str, float]] = {}       # 코드 → {rp: 몫}
    for c, d in w.items():
        tot = sum(d.values())
        share[c] = {rp: (v / tot if tot else 1 / len(d)) for rp, v in d.items()}
    items = json.loads((ROOT / "stats/rp_products.json").read_text())
    dx = [r for r in items["items"] if not r["tx"]]

    def supply(rows: list[dict]) -> dict:
        act = [r for r in rows if not r["x"]]
        perf: dict[str, dict[str, float]] = {}
        for r in rows:
            for y, d in r.get("perf", {}).items():
                for part, v in d.items():
                    perf.setdefault(y, {})[part] = round(perf.get(y, {}).get(part, 0) + v, 3)
        return {"active": sum(r["k"] for r in act), "firms": sorted({r["c"] for r in act}), "perf": perf}

    def codes_for(pred) -> dict[str, float]:
        out = {c: round(sum(s for rp, s in d.items() if pred(rp)), 4) for c, d in share.items()}
        return {c: s for c, s in sorted(out.items()) if s > 0}

    groups = []
    for name, rx, atcs, nrx, kind in GROUPS:
        rows = [r for r in dx if "제너레이터" not in r["f"] and ((atcs and r["atc"].startswith(atcs)) or re.search(nrx, r["n"]))]
        groups.append({"name": name, "kind": kind, "codes": codes_for(lambda rp: re.search(rx, rp) is not None), **supply(rows)})
    gen = [r for r in dx if "제너레이터" in r["f"]]
    groups.append({"name": GEN, "kind": "제너레이터", "codes": codes_for(lambda rp: "99mTc" in rp), **supply(gen)})
    out = {"made": date.today().isoformat(), "book": knmip.VERSIONS[-1], "perf_years": items.get("perf_years", []),
           "note": "share = 코드북 2019년 학회 건수 비. 생산 = 백만 원, 수입 = 미국 달러.", "groups": groups}
    (ROOT / "stats/rp_link.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"묶음 {len(groups)}개 → stats/rp_link.json")


if __name__ == "__main__":
    main()
