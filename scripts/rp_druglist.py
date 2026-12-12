"""연도별 방사성의약품 청구 코드표 — 심평원 「약제급여목록 및 급여상한금액표」(누리집 게시판, 2008~)에서.

약가마스터 최신 판은 취소 품목의 보험 제품코드를 지운다. 그 품목이 급여 목록에 있던 때의 제품코드·주성분코드·
상한금액은 그 시점의 급여목록 파일에만 남아 있다. 이 스크립트는 받아 둔 급여목록 파일(연 1개)을 읽어
방사성의약품 줄만 모은다.

방사성의약품 판정 = 성분 기준(2026-12-13 Dr. Ben 결정). 분류번호는 해마다 달라졌으므로(2008~2011년 표지용 키트는 729)
그 해의 분류가 아니라 주성분코드(9자리)로 판정한다. 주성분코드가 방사성 성분표에 드는 조건:
  cls431       그 줄의 분류가 431 (그 해 급여목록)
  ingr431      같은 주성분코드가 어느 해든 분류 431 로 실린 적이 있다 (값 = 그 해들)
  master_code  약가마스터에서 방사성의약품으로 표시된 품목의 제품코드와 같다
  master_ingr  약가마스터에서 방사성의약품으로 표시된 품목의 성분코드와 같다
  manual       위 넷으로 안 잡혀 사람이 넣은 것 (MANUAL 에 사유·날짜)
줄마다 why(해당한 근거 전부)·at(파일 안 시트:줄)·use(쓰임)·use_why(쓰임 판정 근거)를 남긴다.

쓰임(use) = 핵의학의 세 갈래(2026-12-12 Dr. Ben 결정): 체내 진단(영상·비영상) / 치료 / 검체검사(체외).
ATC 로 가르지 않는다 — I-131 MIBG 는 진단용 20MBq 가 V10(치료), 100~200mCi 가 V09(진단)로 붙어 있다. 규칙은 use_of(). 주성분코드 4자리는
성분 열쇠로 쓰지 않는다 — 2271(사람혈청알부민)·9140·9170(검사 목적)처럼 방사성이 아닌 제품과 겹친다.

  uv run --with xlrd --with openpyxl python scripts/rp_druglist.py

입력(원자료, git 제외): data/nmstat/hira_druglist/약제급여목록_<기준일>.xls(x) · manifest.json
                      data/nmstat/의약품표준코드_<판>.csv
출력: stats/rp_druglist_by_year.json
"""
from __future__ import annotations

import csv
import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/nmstat"
LISTS = RAW / "hira_druglist"
OUT = ROOT / "stats/rp_druglist_by_year.json"

COLS = {  # 표준 이름 ← 해마다 달라진 머리글
    "cls": ("분류",), "ingr": ("주성분코드", "성분코드"), "code": ("신코드", "제품코드"),
    "name": ("제품명",), "firm": ("업체명", "업소명"), "spec": ("규격",), "unit": ("단위",), "price": ("상한금액", "상한금액표금액"),
}


MANUAL = {  # 주성분코드 → 사유. 근거 넷으로 안 잡히는 것만.
    "914006": "리아키 AFP IRMA 튜브(신진메딕스) — 분류 725 로 실렸으나 같은 업체 같은 계열(IRMA, I-125 표지 체외 시약) 7종이 분류 431. 2026-12-13 급여목록 전수 훑기에서 발견",
    "917009": "리아키 HBsAg IRMA 튜브(신진메딕스) — 위와 같음",
}
MANUAL_NAME = "리아키"       # MANUAL 은 주성분코드 앞 6자리 + 제품명에 이 말이 있을 때만 (같은 코드를 방사성 아닌 검사 시약도 쓴다)


def code9(v) -> str:
    """제품코드 9자리(엑셀이 숫자로 읽어 앞자리 0 이 떨어진 것을 되살린다)."""
    s = str(v).strip()
    if re.fullmatch(r"\d+(\.0)?", s):
        return str(int(float(s))).zfill(9)
    return s


def text(v) -> str:
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v if v is not None else "").strip()


def sheets(path: Path):
    """파일의 시트마다 줄 목록. 확장자가 xls 여도 내용이 xlsx 인 해가 있다."""
    if path.read_bytes()[:2] == b"PK":
        import io
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(path.read_bytes()), read_only=True, data_only=True)   # 이름이 .xls 라 경로로는 거부된다
        for ws in wb.worksheets:
            yield ws.title, ws.iter_rows(values_only=True)
    else:
        import xlrd
        wb = xlrd.open_workbook(str(path))
        for sh in wb.sheets():
            yield sh.name, (sh.row_values(i) for i in range(sh.nrows))


THERAPY_ONLY = {  # 주성분코드 앞 4자리 → 치료에만 쓰는 성분
    "3692": "Sr-89 염화스트론튬 — 뼈 전이 통증 치료",
    "4206": "Ho-166 질산홀뮴(밀리칸주) — 간암 치료",
    "6913": "Lu-177 옥소도트레오타이드 — 신경내분비종양 치료",
}
MIBG_DX_MAX, MIBG_TX_MIN = 3.0, 30.0     # I-131 MIBG: 3mCi 이하 진단, 30mCi 이상 치료 (급여목록에 그 사이 용량 없음)


def mci(name: str) -> float | None:
    """성분 이름의 방사능량(mCi). 예: 'sodium iodide(I-131)   1.11GBq(30mCi)' → 30."""
    m = re.search(r"\(\s*([\d.]+)\s*mCi\s*\)", name)
    return float(m.group(1)) if m else None


def use_of(ingr: str, name: str) -> tuple[str, str]:
    """쓰임과 그 근거. name = 주성분코드의 성분 이름."""
    if ingr[:1] == "9":
        return "검체검사(체외)", "주성분코드가 검사 목적 코드(9…) — 검체에 쓰는 시약"
    if ingr[:4] in THERAPY_ONLY:
        return "치료", "치료 전용 성분: " + THERAPY_ONLY[ingr[:4]]
    if ingr[:4] == "3686" and "131" in name:
        if ingr[6:] == "ACH":
            return "치료", "I-131 요오드화나트륨 캡슐 — 급여목록의 캡슐은 5mCi 이상이고 제품명이 치료용"
        return "체내 진단", "I-131 요오드화나트륨 액(1mCi 단위) — 진단용으로 봄. 여러 단위를 합쳐 치료에 썼는지는 이 자료로 알 수 없음"
    if ingr[:4] == "4727":
        d = mci(name)
        if d is not None and d <= MIBG_DX_MAX:
            return "체내 진단", f"I-131 MIBG {d:g}mCi — {MIBG_DX_MAX:g}mCi 이하"
        if d is not None and d >= MIBG_TX_MIN:
            return "치료", f"I-131 MIBG {d:g}mCi — {MIBG_TX_MIN:g}mCi 이상"
        return "체내 진단", "I-131 MIBG — 용량을 읽지 못해 진단으로 둠(확인 필요)"
    return "체내 진단", "치료·검체검사 규칙에 해당 없음"


def master() -> tuple[set[str], set[str], dict[str, str], dict[str, set[str]]]:
    """약가마스터 모든 판에서 방사성의약품의 제품코드·성분코드, 제품코드 → 품목기준코드, 성분코드 → ATC."""
    codes, ingrs, item, atc = set(), set(), {}, {}
    for f in sorted(RAW.glob("의약품표준코드_*.csv")):
        raw = f.read_bytes()
        try:
            t = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = raw.decode("cp949", errors="ignore")
        for r in csv.DictReader(t.splitlines()):
            if (r.get("특수관리약품구분") or "").strip() != "방사성의약품":   # 판에 따라 칸 값에 공백이 붙어 있다
                continue
            c, g = (r.get("제품코드(개정후)") or "").strip(), (r.get("일반명코드(성분명코드)") or "").strip()
            if c:
                codes.add(c)
                item.setdefault(c, r["품목기준코드"].strip())
            if g:
                ingrs.add(g)
                a = (r.get("국제표준코드(ATC코드)") or "").strip()
                if a:
                    atc.setdefault(g, set()).add(a)
    return codes, ingrs, item, atc


def read_list(path: Path) -> tuple[list[dict], dict[str, str]]:
    """파일의 모든 제품 줄(판정은 나중에)과 주성분코드 → 성분 이름."""
    rows, ingr_names = [], {}
    for sheet, it in sheets(path):
        col, iname, n = None, None, 0
        for r in it:
            n += 1
            v = [text(c) for c in r]
            if col is None:
                if n > 12:
                    break
                heads = [re.sub(r"\s+", "", c) for c in v]
                if any(h in heads for h in COLS["ingr"]) and "제품명" in heads:
                    col = {k: next(heads.index(h) for h in hs if h in heads) for k, hs in COLS.items()}
                    iname = heads.index("주성분명") if "주성분명" in heads else None   # 새 양식: 성분 이름이 칸으로
                continue
            if len(v) <= max(col.values()):
                continue
            ingr, name = v[col["ingr"]], v[col["name"]]
            if not name:                      # 성분 머리줄: 제품코드 칸에 성분 영문명이 들어 있다
                if ingr:
                    ingr_names[ingr] = v[col["code"]].strip()
                continue
            if iname is not None and ingr:
                ingr_names[ingr] = v[iname]
            try:
                price = float(v[col["price"]])
            except ValueError:
                price = None
            rows.append({"cls": v[col["cls"]], "ingr": ingr, "code": code9(v[col["code"]]), "name": name, "firm": v[col["firm"]],
                         "spec": v[col["spec"]], "unit": v[col["unit"]], "price": price, "at": f"{sheet}:{n}"})
    return rows, ingr_names


def is_manual(r: dict) -> bool:
    return r["ingr"][:6] in MANUAL and MANUAL_NAME in r["name"]


def main() -> None:
    codes, ingrs, item, atc = master()
    files: dict[str, Path] = {}
    for f in sorted(glob.glob(str(LISTS / "약제급여목록_*.xls*"))):
        m = re.search(r"_(\d{8})\.xlsx?$", f)          # 덧붙은 파일(_1: 급여중지 목록 등)은 뺀다
        if m:
            files[m.group(1)] = Path(f)
    for f in glob.glob(str(LISTS / "z2008/*.xls")):    # 2008년은 zip 안
        files["20080401"] = Path(f)
    man = {m["basis"]: m for m in json.loads((LISTS / "manifest.json").read_text())} if (LISTS / "manifest.json").exists() else {}

    every, names = {}, {}
    for basis in sorted(files):                         # 1) 모든 해의 모든 줄
        every[basis], ingr_names = read_list(files[basis])
        names.update(ingr_names)
    y431: dict[str, set[str]] = {}                      # 2) 방사성 성분표: 주성분코드 → 분류 431 로 실린 해
    for basis, rows in every.items():
        for r in rows:
            if r["cls"].startswith("431") and r["ingr"]:
                y431.setdefault(r["ingr"], set()).add(basis[:4])

    out, table = [], {}
    for basis, allrows in every.items():                # 3) 줄마다 판정 + 근거
        rows = []
        for r in allrows:
            why = {}
            if r["cls"].startswith("431"):
                why["cls431"] = True
            if r["ingr"] in y431:
                why["ingr431"] = sorted(y431[r["ingr"]])
            if r["code"] in codes:
                why["master_code"] = True
            if r["ingr"] in ingrs:
                why["master_ingr"] = True
            if is_manual(r):
                why["manual"] = MANUAL[r["ingr"][:6]]
            if not why:
                continue
            use, use_why = use_of(r["ingr"], names.get(r["ingr"], ""))
            r = {**r, "why": why, "use": use, "use_why": use_why, "item": item.get(r["code"])}
            rows.append(r)
            a = sorted(atc.get(r["ingr"], ()))
            clash = bool(a) and ((use == "치료" and not any(x.startswith("V10") for x in a)) or (use == "체내 진단" and not any(x.startswith("V09") for x in a)))
            t = table.setdefault(r["ingr"], {"name": names.get(r["ingr"], ""), "use": use, "use_why": use_why, "atc": a, "atc_clash": clash,
                                             "why": set(), "years": set(), "cls": set()})
            t["why"].update(why); t["years"].add(basis[:4]); t["cls"].add(r["cls"])
        src = man.get(basis, {})
        out.append({"basis": basis, "listed_total": len(allrows), "post": src.get("post"), "sha256": src.get("sha256"),
                    "file": files[basis].name, "rows": rows})
        i131 = [r for r in rows if r["ingr"].startswith("3686")]
        print(f"{basis}: 급여 제품 {len(allrows):,} · 방사성 {len(rows)} (분류 431 {sum('cls431' in r['why'] for r in rows)}"
              f") · 체내 진단 {sum(r['use'] == '체내 진단' for r in rows)} · 치료 {sum(r['use'] == '치료' for r in rows)}"
              f" · 검체검사 {sum(r['use'] == '검체검사(체외)' for r in rows)} · 주성분코드 {len({r['ingr'] for r in rows})}"
              f" · 업체 {len({r['firm'] for r in rows})} · I-131 요오드화나트륨 {len(i131)}")
    OUT.write_text(json.dumps({
        "source": "건강보험심사평가원 「약제급여목록 및 급여상한금액표」(누리집 약제급여목록표 게시판) — 해마다 1월 1일(없으면 가장 가까운 달) 기준",
        "rule": "성분 기준 — 주성분코드(9자리)가 방사성 성분표에 들면 방사성의약품. 줄마다 why 에 해당한 근거를 모두 적는다",
        "why_keys": {
            "cls431": "그 줄의 분류가 431 (그 해 급여목록)",
            "ingr431": "같은 주성분코드가 분류 431 로 실린 해들",
            "master_code": "약가마스터에서 방사성의약품으로 표시된 품목의 제품코드",
            "master_ingr": "약가마스터에서 방사성의약품으로 표시된 품목의 성분코드",
            "manual": "사람이 넣음 — 값이 사유",
        },
        "row_fields": {"at": "원본 파일 안 위치(시트:줄)", "use": "쓰임 — 체내 진단(영상·비영상) / 치료 / 검체검사(체외)", "use_why": "쓰임 판정 근거(규칙은 스크립트 use_of)",
                       "item": "약가마스터로 이어진 품목기준코드(제품코드가 같을 때만)"},
        "manual": MANUAL,
        "use_rules": {"therapy_only": THERAPY_ONLY, "mibg_mci": {"진단 이하": MIBG_DX_MAX, "치료 이상": MIBG_TX_MIN},
                      "note": "ATC 는 쓰임 판정에 쓰지 않고 ingredients 의 atc·atc_clash(쓰임과 ATC 가 어긋남)로만 남긴다"},
        "master_versions": sorted(re.search(r"_(\d{8})", f.name).group(1) for f in RAW.glob("의약품표준코드_*.csv")),
        "ingredients": {k: {**v, "why": sorted(v["why"]), "years": [min(v["years"]), max(v["years"])], "cls": sorted(v["cls"])}
                        for k, v in sorted(table.items())},
        "years": out,
    }, ensure_ascii=False, indent=1) + "\n")
    print("→", OUT.relative_to(ROOT), f"· 방사성 주성분코드 {len(table)}:",
          {u: sum(v["use"] == u for v in table.values()) for u in ("체내 진단", "치료", "검체검사(체외)")},
          "· 쓰임과 ATC 가 어긋난 주성분코드", sorted(k for k, v in table.items() if v["atc_clash"]))


if __name__ == "__main__":
    main()
