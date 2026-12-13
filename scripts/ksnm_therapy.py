"""대한핵의학회 전국 핵의학 통계(연도별 항목별 검사 통계 파일)에서 치료 건수를 뽑는다 — 심평원 치료 건수 대조용.

    uv run --with xlrd python scripts/ksnm_therapy.py <학회 통계 4번 파일.xls> [--old <2011년판 전국 검사 통계.xls>]
                                                      [--beds <2012년판 치료 병실 파일.xls>] [--upload]

- 입력: 학회 홈페이지 통계 자료실(정회원 내려받기)의 「연도별 항목별 핵의학검사」 파일. 저장소에 두지 않는다.
- 「1. 치료」 표만 읽는다(전국 합계). 병원별 자료는 읽지 않는다.
- --old: 2011년판 「전국병원 검사통계」(1962~2011년, 2000년까지는 3년 간격) 의 「A치료」 표를 앞에 잇는다.
- --beds: 「옥소 치료병실 및 입원 환자수」(치료 병실 파일, 최신판)의 총계 줄에서 I-131 입원·외래 건수를 읽는다(병원별 줄은 읽지 않는다).
  입원·외래 계열을 만들고, 항목별 표가 없는 2012년 I-131 합계(입원 + 외래)를 채운다. 그 앞 해의 입원·외래는 --old 의 외래·입원 줄.
- 2012년 치료 합계는 어느 파일에도 없어 원자력연감 표에서 옮긴 값을 쓴다(YEARBOOK). --old 가 없으면 2011년도.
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


def opt(name: str) -> Path | None:
    return Path(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else None


def read_old(path: Path) -> tuple[list[dict], dict, dict]:
    """2011년판 전국 검사 통계의 「A치료」: 항목 줄들, 소계 줄, 맨 아래 요약의 「치료」 줄."""
    sh = xlrd.open_workbook(path).sheet_by_name("2000")
    head = sh.row_values(1)
    ycol = {}
    for c, h in enumerate(head):
        t = str(int(h)) if isinstance(h, float) else str(h).replace("년", "").strip()
        if t.isdigit() and len(t) == 4:
            ycol[t] = c
    top = next(r for r in range(sh.nrows) if "A치료" in str(sh.cell_value(r, 2)))
    num = lambda v: {y: int(v[c]) for y, c in ycol.items() if isinstance(v[c], float)}
    items, sub = [], None
    for r in range(top + 1, sh.nrows):
        v = sh.row_values(r)
        if str(v[2]).strip() == "소계":
            sub = num(v)
            break
        if any(isinstance(v[c], float) for c in ycol.values()):
            items.append({"name": str(v[2]).strip(), "name_en": str(v[3]).strip(), "years": num(v)})
    summary = next((num(sh.row_values(r)) for r in range(sh.nrows - 1, top, -1) if str(sh.cell_value(r, 2)).strip() == "치료"), {})
    return items, sub, summary


def read_beds(path: Path) -> dict:
    """2012년판 치료 병실 파일의 총계 줄: 입원·외래 환자 수(연도별)."""
    sh = xlrd.open_workbook(path).sheet_by_index(0)
    hr = next(r for r in range(sh.nrows) if str(sh.cell_value(r, 1)).strip() == "병원")
    kinds = sh.row_values(hr - 1)
    head, tot = sh.row_values(hr), sh.row_values(hr + 1)
    out, kind = {}, ""
    for c in range(2, len(head)):
        k = str(kinds[c]).replace(" ", "")
        kind = "입원" if k.startswith("입") else "외래" if k.startswith("외") else "병실" if k.startswith(("치료", "병실")) else kind
        y = str(int(head[c])) if isinstance(head[c], float) else str(head[c]).replace("년", "").strip()
        if kind in ("입원", "외래") and isinstance(tot[c], float):
            out.setdefault(y, {})[kind] = int(tot[c])
    return out


def main() -> None:
    skip = {i + 1 for i, a in enumerate(sys.argv) if a in ("--old", "--beds")}
    path = Path(next(a for i, a in enumerate(sys.argv) if i and i not in skip and not a.startswith("--")))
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
    i131_years = {y: sum(it["years"].get(y, 0) for it in i131) for y in ys}
    total_years, old_items, notes, files = dict(total), [], [], {"main": hashlib.sha256(path.read_bytes()).hexdigest()}
    cited = [f"대한핵의학회 통계 자료 「연도별 항목별 핵의학검사({ys[0]}-{ys[-1]}년)」 1. 치료"]
    yb = dict(YEARBOOK)
    if (old := opt("--old")):
        old_items, sub, summary = read_old(old)
        files["old"] = hashlib.sha256(old.read_bytes()).hexdigest()
        oy = sorted(sub)
        io = [it for it in old_items if it["name"].startswith("방사성옥소치료")]
        i131_years = {**{y: sum(it["years"].get(y, 0) for it in io) for y in oy if any(y in it["years"] for it in io)}, **i131_years}
        total_years = {**sub, **total_years}
        for y in oy:
            yb.pop(y, None)
            if summary.get(y) not in (None, sub[y]):
                diff[y] = {"subtotal": sub[y], "summary_row": summary[y]}
        cited.append(f"{oy[0]}~{oy[-1]}년은 「전국병원 검사통계」({oy[-1]}년판) A치료 — 2000년까지는 3년 간격")
        notes.append(f"{oy[-1]}년까지는 I-131 을 외래·입원으로, {ys[0]}년부터는 용량 구간으로 나눕니다.")
    if (beds := opt("--beds")):
        files["beds"] = hashlib.sha256(beds.read_bytes()).hexdigest()
        bd = read_beds(beds)
        io = {k: {y: v[k] for y, v in bd.items() if k in v} for k in ("입원", "외래")}
        for it in old_items:                      # 병실 파일보다 앞선 해는 옛 표의 외래·입원 줄
            for k in io:
                if it["name"].startswith("방사성옥소치료") and f"({k})" in it["name_en"]:
                    io[k] = {**{y: n for y, n in it["years"].items() if y not in io[k]}, **io[k]}
        both = set(io["입원"]) & set(io["외래"])      # 입원을 따로 세기 전(2004년까지)의 「외래」 줄은 I-131 전체라 뺀다
        io = {k: {y: n for y, n in v.items() if y in both} for k, v in io.items()}
        for y, v in bd.items():
            if y not in i131_years and {"입원", "외래"} <= set(v):
                i131_years[y] = v["입원"] + v["외래"]
                cited.append(f"{y}년 I-131 합계는 치료 병실 통계 총계의 입원 + 외래")
        cited.append(f"I-131 입원·외래는 「옥소 치료병실 및 입원 환자수」({max(bd)}년판) 총계, 그 앞 해는 「전국병원 검사통계」의 외래·입원 줄")
    total_years = {**{y: v for y, v in yb.items() if y not in total_years}, **total_years}
    if any(y in total_years for y in yb):
        cited.append("·".join(y for y in sorted(yb) if total_years.get(y) == yb[y]) + "년 치료 합계는 원자력연감 「의학분야 이용 현황」 표 「핵의학 검사건수」")
    srt = lambda d: dict(sorted(d.items()))
    io = locals().get("io", {})
    out = {
        "source": "대한핵의학회 전국 핵의학 통계(해마다 회원 기관이 입력한 값을 모은 집계)",
        "cited_from": " · ".join(cited) + " — 학회 홈페이지 통계 자료실",
        "note": "병원이 입력한 건수라 급여·비급여를 가리지 않고, 입력하지 않은 기관의 건수는 빠집니다." + "".join(" " + n for n in notes),
        "total_mismatch": diff,
        "file_sha256": files,
        "series": [
            {"key": "i131", "name": "I-131 치료", "hira": ["HD071"], "hira_name": "경구 치료 (HD071)", "years": srt(i131_years)},
            *[{"key": "i131_" + ("in" if k == "입원" else "out"), "name": f"I-131 {k} 치료", "hira": ["HD071"], "io": k,
               "hira_name": f"경구 치료 {k} (HD071)", "half": True, "years": srt(io[k])} for k in ("입원", "외래") if io.get(k)],
            {"key": "total", "name": "치료 합계", "hira": ["HD071", "HD072", "HD073"], "hira_name": "치료 합계 (HD071~073)",
             "years": srt(total_years)},
        ],
        "items": items,
        "items_old": old_items,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT.relative_to(ROOT)} · 항목 {len(items)} + 옛 항목 {len(old_items)} · {min(total_years)}~{max(total_years)}")
    print("  항목 합 ≠ 치료 합계:", diff or "없음")
    for s in out["series"]:
        print(" ", s["name"], s["years"])
    if "--upload" in sys.argv:
        print("회원 전용 DB 에 올렸습니다:", upload(out))


if __name__ == "__main__":
    main()
