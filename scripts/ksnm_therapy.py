"""대한핵의학회 전국 핵의학 통계(연도별 항목별 검사 통계 파일)에서 치료 건수를 뽑는다 — 심평원 치료 건수 대조용.

    uv run --with xlrd python scripts/ksnm_therapy.py <학회 통계 4번 파일.xls> [--upload]

- 입력: 학회 홈페이지 통계 자료실(정회원 내려받기)의 「연도별 항목별 핵의학검사」 파일. 저장소에 두지 않는다.
- 「1. 치료」 표만 읽는다(전국 합계). 병원별 자료는 읽지 않는다.
- 2011·2012년 치료 합계는 이 파일에 없어 원자력연감 표에서 옮긴 값을 쓴다(YEARBOOK).
- 출력: data/nmstat/ksnm_therapy.json (git 제외 — 학회 회원용 값이라 공개 저장소·공개 사이트에 두지 않는다)
- --upload: 회원 전용 DB(nmstat_ref, 열쇠 ksnm_therapy)에 올린다. 통계(회원) 탭이 nmstat_data 의 ref 로 받는다.
  KNMIP_SUPABASE_URL · KNMIP_PUBLISHABLE_KEY · NMSTAT_UPLOAD_TOKEN (없으면 .env 에서 읽는다). supabase/005_nmstat_ref.sql 이 먼저.
"""
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

import xlrd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/nmstat/ksnm_therapy.json"
YEARBOOK = {"2011": 29665, "2012": 31122}   # 원자력연감 「의학분야 이용 현황」 표 「핵의학 검사건수」


def upload(data: dict) -> dict:
    env = dict(os.environ)
    if (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip("'\""))
    url, key, token = env["KNMIP_SUPABASE_URL"], env["KNMIP_PUBLISHABLE_KEY"], env["NMSTAT_UPLOAD_TOKEN"]
    body = {"upload_token": token, "ref_key": "ksnm_therapy", "data": data}
    req = urllib.request.Request(f"{url}/rest/v1/rpc/nmstat_ref_load", method="POST", data=json.dumps(body).encode(),
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main() -> None:
    path = Path(next(a for a in sys.argv[1:] if not a.startswith("--")))
    sh = xlrd.open_workbook(path).sheet_by_index(0)
    top = next(r for r in range(sh.nrows) if str(sh.cell_value(r, 1)).strip().startswith("1. 치료"))
    head = sh.row_values(top + 1)
    ycol = {str(int(float(str(h).split()[0]))): c for c, h in enumerate(head) if str(h).strip().endswith("년")}
    items, total = [], None
    for r in range(top + 2, sh.nrows):
        v = sh.row_values(r)
        if not any(isinstance(v[c], float) for c in ycol.values()):
            if items and not str(v[2]).strip() == "" and items[-1].get("_open"):   # 다음 줄의 덧붙임 이름
                items[-1]["name"] += " " + str(v[2]).strip()
                items[-1]["_open"] = False
            continue
        years = {y: int(v[c]) for y, c in ycol.items() if isinstance(v[c], float)}
        if str(v[2]).strip() == "치료 합계" or str(v[1]).strip() == "치료 합계":
            total = years
            break
        items.append({"edi": str(v[1]).strip(), "name": str(v[2]).strip(), "dose": str(v[4]).strip(), "years": years, "_open": True})
    for it in items:
        it.pop("_open", None)
    assert total, "치료 합계 줄을 찾지 못함"
    ys = sorted(total)
    check = {y: sum(it["years"].get(y, 0) for it in items) for y in ys}
    diff = {y: {"items_sum": check[y], "stated_total": total[y]} for y in ys if check[y] != total[y]}   # 원본 안의 불일치는 고치지 않고 적어 둔다
    i131 = [it for it in items if it["name"].startswith("방사성옥소치료")]
    out = {
        "source": "대한핵의학회 전국 핵의학 통계(해마다 회원 기관이 입력한 값을 모은 집계)",
        "cited_from": f"대한핵의학회 통계 자료 「연도별 항목별 핵의학검사({ys[0]}-{ys[-1]}년)」 1. 치료 — 학회 홈페이지 통계 자료실. "
                      "2011·2012년 치료 합계는 원자력연감 「의학분야 이용 현황」 표 「핵의학 검사건수」",
        "note": "병원이 입력한 건수라 급여·비급여를 가리지 않고, 입력하지 않은 기관의 건수는 빠집니다.",
        "total_mismatch": diff,
        "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "series": [
            {"key": "i131", "name": "I-131 치료", "hira": ["HD071"], "hira_name": "경구 치료 (HD071)",
             "years": {y: sum(it["years"].get(y, 0) for it in i131) for y in ys}},
            {"key": "total", "name": "치료 합계", "hira": ["HD071", "HD072", "HD073"], "hira_name": "치료 합계 (HD071~073)",
             "years": {**YEARBOOK, **total}},
        ],
        "items": items,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT.relative_to(ROOT)} · 항목 {len(items)} · {ys[0]}~{ys[-1]}")
    print("  항목 합 ≠ 치료 합계:", diff or "없음")
    for s in out["series"]:
        print(" ", s["name"], s["years"])
    if "--upload" in sys.argv:
        print("회원 전용 DB 에 올렸습니다:", upload(out))


if __name__ == "__main__":
    main()
