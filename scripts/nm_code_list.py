"""핵의학 행위 코드 목록(진료행위정보서비스 조회용 입력 목록)을 만든다.

재료 세 가지를 합친다.
  1. stats/nm_fee_history.json  — 요양급여비용 책자 16개 판(2012~2026)에서 읽은 영상·치료 코드
  2. stats/nm_lab_history.json  — 같은 책자에서 읽은 체외검사·기능검사 코드
  3. data/nmstat/scan.json      — 번호 전수 조회(scripts/nmstat_scan.py)에서 줄이 나온 코드
책자에 없고 전수 조회에만 있는 코드는 이름으로 핵의학 것만 고른다(EXTRA).

출력: stats/nm_code_list.json
실행: uv run python scripts/nm_code_list.py
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "stats" / "nm_fee_history.json"
LAB = ROOT / "stats" / "nm_lab_history.json"
SCAN = ROOT / "data" / "nmstat" / "scan.json"
OUT = ROOT / "stats" / "nm_code_list.json"

# 책자의 핵의학 절에서 읽히지 않았지만 전수 조회에서 나온 핵의학 코드
EXTRA = {
    "책자 밖 급여": ["HC391", "HC392"],
    "비급여": ["HZ221", "HZ222", "HZ224", "HZ225", "HZ226", "HZ227", "HZ228"],
    "제목(윗단계)": ["HC072", "HC110", "HC140", "HC150", "HC160", "HC185",
                 "HC200", "HC260", "HC270", "HC280"],
}


def main():
    hist = json.loads(HIST.read_text())
    scan = json.loads(SCAN.read_text()) if SCAN.exists() else {}
    seen = {}
    for key, v in scan.items():
        if v:
            code, year = key.split("|")
            seen.setdefault(code, {"name": v["name"], "years": []})["years"].append(year)

    rows = []
    for code, c in sorted(hist["codes"].items()):
        rows.append({
            "code": code, "name": c["name"], "div": c["div"], "section": c["section"],
            "kind": "주 가산" if c["in_note"] else "본 항목",
            "source": "책자", "first": c["first"], "last": c["last"],
        })
    for kind, codes in EXTRA.items():
        for code in codes:
            if code in hist["codes"]:
                continue
            rows.append({
                "code": code, "name": seen.get(code, {}).get("name", ""), "div": None,
                "section": "핵의학 영상", "kind": kind, "source": "전수 조회",
                "first": None, "last": None,
            })
    lab = json.loads(LAB.read_text()) if LAB.exists() else {"codes": {}}
    for code, c in sorted(lab["codes"].items()):
        name = c["name"] if c["section"] == "기능검사" else " ".join(x for x in (c["head"], c["name"]) if x)
        rows.append({
            "code": code, "name": name, "div": c["div"], "section": c["section"],
            "kind": c["kind"] if c["section"] == "기능검사" else "핵의학 방법 코드",
            "source": "책자", "first": c["first"], "last": c["last"],
        })
    rows.sort(key=lambda r: r["code"])
    out = {
        "note": "진료행위정보서비스에 넣을 핵의학 행위 코드 목록. 책자(2012~2026년 16개 판)와 "
                "번호 전수 조회의 합집합. 2010년 1월판(스캔본)은 눈으로 읽어 2012년 1월판과 "
                "코드 120개가 같음을 확인했다. first·last 는 책자 판 기준이며 시행일이 아니다.",
        "count": len(rows),
        "by_section": dict(Counter(r["section"] for r in rows)),
        "by_kind": dict(Counter(r["kind"] for r in rows)),
        "codes": rows,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(out["count"], out["by_section"], out["by_kind"])


if __name__ == "__main__":
    main()
