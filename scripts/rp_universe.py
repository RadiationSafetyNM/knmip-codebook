"""국내 방사성의약품 품목 전체 목록(최대 목록) — 세 자료원을 합쳐 다시 만들 수 있게.

  ① 약가마스터(받아 둔 모든 판의 합집합)          — 뼈대. 열쇠 = 품목기준코드
  ② 식약처 의약품 제품 허가정보 API(분류 04310)   — ①에 없는 허가 품목을 찾는다
  ③ 급여목록 연도별 코드표(rp_druglist_by_year)   — 제품코드를 ①의 품목에 이름으로 맞댄다. 안 맞는 것 = 검토 대상

  uv run python scripts/rp_universe.py            # ②는 받아 둔 것이 있으면 다시 받지 않는다
  uv run python scripts/rp_universe.py --refetch  # ②를 새로 받는다(약 430번 호출)

입력: data/nmstat/의약품표준코드_<판>.csv · stats/rp_druglist_by_year.json · .env 의 DATA_GO_KR_KEY
출력: stats/rp_universe.json (품목 목록 + 맞대기 결과 + 검토 대상)
      data/nmstat/mfds_permit_radiopharm.json (②에서 추린 원자료, git 제외)
"""
from __future__ import annotations

import csv
import datetime
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/nmstat"
MFDS_CACHE = RAW / "mfds_permit_radiopharm.json"
DRUGLIST = ROOT / "stats/rp_druglist_by_year.json"
OUT = ROOT / "stats/rp_universe.json"
MFDS_URL = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService07/getDrugPrdtPrmsnInq07"

# 약가마스터에 '방사성의약품'으로 잘못 표시된 품목(사람이 확인) — 목록에서 뺀다
EXCLUDE = {
    "202200423": "포시타정10/100밀리그램 — 방사성의약품 아님(2022-10-01판에만 표시)",
}


def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("캅셀", "캡슐").replace("ⅰ", "i")
    return re.sub(r"[\s·ㆍ,_]", "", s)


def norm_firm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"\(주\)|주식회사|\(유\)|\(재\)|\(사\)|유한회사", "", s)
    s = re.sub(r"[\s]", "", s)
    return re.sub(r"(종로|서울|부산|대구)?지점$", "", s)


def base_name(n: str) -> str:
    """끝에 붙은 용량·규격 표기를 뗀 이름(이미 norm_name 을 거친 것)."""
    n = re.sub(r"\([^()]*\d[^()]*\)$", "", n)                  # 끝 괄호 속 규격
    n = re.sub(r"[\d.]+(gbq|mbq|mci|밀리퀴리|마이크로퀴리)$", "", n)
    return n


def read_master() -> tuple[dict[str, dict], list[str]]:
    items: dict[str, dict] = {}
    versions = []
    for f in sorted(RAW.glob("의약품표준코드_*.csv")):
        v = re.search(r"_(\d{8})", f.name).group(1)
        versions.append(v)
        raw = f.read_bytes()
        try:
            t = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = raw.decode("cp949", errors="ignore")
        for r in csv.DictReader(t.splitlines()):
            if (r.get("특수관리약품구분") or "").strip() != "방사성의약품":
                continue
            k = r["품목기준코드"].strip()
            if k in EXCLUDE:
                continue
            it = items.setdefault(k, {"item": k, "names": set(), "firms": set(), "permit": None, "cancel": None,
                                      "atc": set(), "ingr": set(), "codes": set(), "std": set(), "versions": []})
            it["names"].add(r["한글상품명"].strip())
            it["firms"].add(r["업체명"].strip())
            it["permit"] = (r.get("품목허가일자") or "").strip() or it["permit"]
            it["cancel"] = (r.get("취소일자") or "").strip() or it["cancel"]
            atc = (r.get("국제표준코드(ATC코드)") or r.get("ATC코드") or "").strip()
            for key, val in (("atc", atc), ("ingr", (r.get("일반명코드(성분명코드)") or "").strip()),
                             ("codes", (r.get("제품코드(개정후)") or "").strip()), ("std", r["표준코드"].strip())):
                if val:
                    it[key].add(val)
            if v not in it["versions"]:
                it["versions"].append(v)
    return items, versions


def fetch_mfds(key: str) -> dict:
    """허가정보 전체를 넘겨 받아 분류 04310(방사성 의약품)만 남긴다. 분류 조건은 API 에 없다."""
    rows, page, total = [], 1, None
    while total is None or (page - 1) * 100 < total:
        q = urllib.parse.urlencode({"serviceKey": key, "type": "json", "numOfRows": 100, "pageNo": page})
        for attempt in range(5):
            try:
                body = json.loads(urllib.request.urlopen(f"{MFDS_URL}?{q}", timeout=60).read())["body"]
                break
            except Exception:                                   # 일시 오류 — 잠깐 쉬고 다시
                time.sleep(3 + attempt * 3)
        else:
            raise SystemExit(f"허가정보 {page}쪽을 받지 못했습니다.")
        total = int(body["totalCount"])
        rows += [x for x in body.get("items", []) if "04310" in (x.get("PRDUCT_TYPE") or "")]
        if page % 50 == 0:
            print(f"  허가정보 {page}/{-(-total // 100)}쪽 · 방사성 {len(rows)}", flush=True)
        page += 1
        time.sleep(0.25)
    return {"fetched": datetime.date.today().isoformat(), "total_all": total, "rows": rows}


def link_druglist(items: dict[str, dict]) -> tuple[list[dict], dict]:
    """급여목록의 제품코드 → 품목기준코드. 방법을 함께 적는다."""
    d = json.loads(DRUGLIST.read_text())
    prods: dict[str, dict] = {}
    for y in d["years"]:
        for r in y["rows"]:
            p = prods.setdefault(r["code"], {"code": r["code"], "names": set(), "firms": set(), "ingr": set(), "years": [], "cls": set()})
            p["names"].add(r["name"])
            p["firms"].add(r["firm"])
            p["ingr"].add(r["ingr"])
            p["cls"].add(r["cls"])
            p["years"].append(y["basis"][:4])
    by_code = {c: k for k, it in items.items() for c in it["codes"]}
    by_name: dict[str, set] = defaultdict(set)
    bases: list[tuple[str, str, set]] = []
    for k, it in items.items():
        firms = {norm_firm(f) for f in it["firms"]}
        for n in it["names"]:
            nn = norm_name(n)
            by_name[nn].add(k)
            bases.append((base_name(nn), k, firms))
    out, how = [], defaultdict(int)
    for p in prods.values():
        firms = {norm_firm(f) for f in p["firms"]}
        names = {norm_name(n) for n in p["names"]}
        cand, method = set(), None
        if p["code"] in by_code:
            cand, method = {by_code[p["code"]]}, "제품코드"
        if not cand:
            hit = set().union(*(by_name.get(n, set()) for n in names))
            same = {k for k in hit if firms & {norm_firm(f) for f in items[k]["firms"]}}
            if same:
                cand, method = same, "이름+업체"
            elif hit:
                cand, method = hit, "이름"
        if not cand:                                            # 품목 이름(용량 뗀 것)이 급여목록 이름의 앞머리 — 같은 업체일 때만
            best = 0
            for b, k, f in bases:
                if len(b) >= 6 and f & firms and any(n.startswith(b) or base_name(n) == b for n in names):
                    if len(b) > best:
                        cand, best = {k}, len(b)
                    elif len(b) == best:
                        cand.add(k)
            if cand:
                method = "앞머리+업체"
        if len(cand) > 1:
            method += "(여러 후보)"
        how[method or "못 맞춤"] += 1
        out.append({"code": p["code"], "name": sorted(p["names"])[0], "firm": sorted(p["firms"])[0], "ingr": sorted(p["ingr"]),
                    "cls": sorted(p["cls"]), "first": min(p["years"]), "last": max(p["years"]),
                    "items": sorted(cand), "method": method})
    return out, dict(how)


def main() -> None:
    items, versions = read_master()
    if "--refetch" in sys.argv or not MFDS_CACHE.exists():
        env = dict(l.strip().split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
        MFDS_CACHE.write_text(json.dumps(fetch_mfds(env["DATA_GO_KR_KEY"]), ensure_ascii=False))
    mfds = json.loads(MFDS_CACHE.read_text())
    m = {x["ITEM_SEQ"].strip(): x for x in mfds["rows"]}
    only_mfds = sorted(set(m) - set(items))
    both = set(m) & set(items)
    links, how = link_druglist(items)
    linked_items = {k for l in links for k in l["items"]}
    rows = []
    for k, it in sorted(items.items()):
        x = m.get(k)
        rows.append({"item": k, "name": sorted(it["names"], key=len)[0], "firm": sorted(it["firms"])[0], "permit": it["permit"],
                     "cancel": it["cancel"], "atc": sorted(it["atc"]), "ingr": sorted(it["ingr"]), "codes": sorted(it["codes"]),
                     "std_n": len(it["std"]), "master_versions": it["versions"], "in_latest_master": versions[-1] in it["versions"],
                     "mfds": {"state": x["CANCEL_NAME"], "cancel": x.get("CANCEL_DATE"), "ingr_eng": x.get("ITEM_INGR_NAME")} if x else None,
                     "druglist_codes": sorted(l["code"] for l in links if k in l["items"] and len(l["items"]) == 1)})
    extra = [{"item": k, "name": m[k]["ITEM_NAME"], "firm": m[k]["ENTP_NAME"], "permit": m[k].get("ITEM_PERMIT_DATE"),
              "state": m[k]["CANCEL_NAME"], "cancel": m[k].get("CANCEL_DATE"), "ingr_eng": m[k].get("ITEM_INGR_NAME"),
              "edi": m[k].get("EDI_CODE")} for k in only_mfds]
    review = [l for l in links if not l["items"] or len(l["items"]) > 1]
    OUT.write_text(json.dumps({
        "made": datetime.date.today().isoformat(),
        "sources": {"master_versions": versions, "mfds_fetched": mfds["fetched"], "mfds_total_all": mfds["total_all"],
                    "druglist": "stats/rp_druglist_by_year.json"},
        "excluded": EXCLUDE,
        "counts": {"master_union": len(items), "master_latest": sum(r["in_latest_master"] for r in rows),
                   "mfds_radiopharm": len(m), "both": len(both), "mfds_only": len(only_mfds),
                   "universe": len(items) + len(only_mfds),
                   "druglist_codes": len(links), "druglist_link_methods": how,
                   "items_with_druglist_code": len(linked_items)},
        "items": rows, "mfds_only": extra, "druglist_links": links, "review": review,
    }, ensure_ascii=False, indent=1) + "\n")
    c = json.loads(OUT.read_text())["counts"]
    print(f"약가마스터 합집합 {c['master_union']} (최신 판 {c['master_latest']}) · 식약처 방사성 {c['mfds_radiopharm']}"
          f" (겹침 {c['both']}, 식약처에만 {c['mfds_only']}) → 전체 {c['universe']}품목")
    print(f"급여목록 제품코드 {c['druglist_codes']} 맞대기: {how} · 검토 대상 {len(review)}")
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
