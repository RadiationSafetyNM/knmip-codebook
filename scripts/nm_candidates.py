"""신규 검사 후보 목록 — 국가 자료 두 가지(심평원 수가 목록·식약처 허가 목록)에 있는데 코드북에 없는 검사를 찾아
표준명칭 초안을 붙인다. 관리자가 승인한다.

    uv run python scripts/nm_candidates.py                       # 수가 목록과 허가 목록을 새로 받아 후보 목록 갱신(허가 목록은 약 90번 호출)
    uv run python scripts/nm_candidates.py --permits cache       # 허가 목록은 받아 둔 것을 쓴다
    uv run python scripts/nm_candidates.py --fees <받아 둔 수가 목록.json>
    uv run python scripts/nm_candidates.py --approve HK0100B0 HK0400B0 [--note 사유]   # 관리자 승인
    uv run python scripts/nm_candidates.py --reject HK0600B0 --note 사유               # 관리자 반려
    uv run python scripts/nm_candidates.py --changes 1.2         # 승인한 것만 모아 다음 판본의 변경 목록으로

- 찾는 방법: PET 수가 코드(HK)는 여덟 자리 중 일곱째 자리가 방사성의약품이다. 코드북의 FDG PET/CT 항목을 본으로 삼아
  그 자리만 바꾼 코드가 수가 목록에 있으면, 같은 부위·구성의 검사를 그 의약품으로 조합해 본다.
  코드북에 없으면 「새 검사명」 후보, 있는데 코드 칸이 다르면 「코드 칸 정정」 후보가 된다.
- 표준명칭 초안은 병원의 등록 신청과 같은 규칙(knmip.local)으로 만든다. 검토도 같은 함수(review)를 쓴다.
- 의약품 이름(EANM 표기)은 RP_KO 표에서 찾는다. 표에 없는 새 의약품은 「이름 필요」로 나오고, 관리자가 표에 더한 뒤 다시 돌린다.
- 허가 목록(식약처 의약품 제품 허가정보, 분류 04310): 성분이 코드북에 없는 진단용 방사성의약품을 찾는다. 성분 → 코드북 이름은
  INGR 표로 잇고, 표에 없는 성분은 「이름 필요」로 나온다. 수가 목록 후보와 같은 약이면 허가 정보를 근거로 붙이기만 하고,
  수가 목록에 아직 없는 약이면 허가 문서(효능·용법)의 촬영 범위로 검사명 초안을 만든다(열쇠 = MFDS-품목기준코드, 코드 칸은 비움).
  수가 코드가 나중에 생기면 그 코드의 후보로 바뀌어 나온다. 취소된 품목은 후보로 올리지 않는다.
- 임상시험(scripts/rp_trials.py 가 따로 받아 정리): 허가 전인 약은 후보가 아니라 「허가 전」 목록으로만 보여 준다(승인 대상 아님).
  그 약이 허가되거나 수가가 생기면 위의 두 경로로 후보가 되고, 국내 시험 기록이 근거로 붙는다.
- 근거: 수가 목록의 이름·적용일. 학회 게시판 제목(비공개 저장소 ksnm-stats 의 ksnm_board.py 가 받아 둔 것, 없으면 건너뜀)에서 같은 낱말이 든 글을 곁들인다.
- 출력: data/nmstat/nm_candidates.json (git 제외 — 학회 게시판 제목이 들어 있다). 승인·반려 기록도 여기에 남는다.
- 승인한 것만 --changes 로 변경 목록이 된다. 그다음은 병원 신청과 같다: scripts/release.py <판본>.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from knmip import codebook as kb, local as kl, roles   # noqa: E402

OUT = ROOT / "data/nmstat/nm_candidates.json"
BOARD = Path(os.environ.get("KSNM_STATS_DIR") or ROOT.parent / "ksnm-stats") / "data/ksnm_board.json"   # 학회 자료는 비공개 저장소에
TRIALS = ROOT / "data/nmstat/rp_trials.json"                    # rp_trials.py 가 만든 임상시험 속 방사성의약품
PERMITS = ROOT / "data/nmstat/mfds_permit_radiopharm.json"      # rp_universe.py 와 함께 쓰는 허가 목록
DETAIL_URL = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtPrmsnDtlInq08"
SITE = "자동 감시(심평원 수가 목록·식약처 허가 목록)"
REGION = {"HK010": "Torso", "HK020": "Cardiac", "HK030": "Brain", "HK040": "Whole body", "HK050": "Regional"}
# 수가 목록의 의약품 이름 → 코드북의 방사성의약품 이름(EANM 표기). 코드북에 없는 것은 여기 적은 이름으로 새로 신청한다.
RP_KO = {
    "F-18 FDG": "[18F]FDG", "F-18 플루오리드": "[18F]NaF", "F-18 FP-CIT": "[18F]FP-CIT", "C-11 메치오닌": "[11C]Methionine",
    "Ga-68 에도트레오타이드(도타톡)": "[68Ga]Ga-DOTATOC", "F-18 에프도파": "[18F]FDOPA",
    "F-18 플루오로미소니다졸": "[18F]FMISO", "F-18 플루오로에틸-L-티로신": "[18F]FET",
    "F-18 플루오로콜린": "[18F]F-Choline", "F-18 플루오로에스트라디올": "[18F]FES",
    "Ga-68 전립선특이막항원-11": "[68Ga]Ga-PSMA-11", "F-18 전립선특이막항원-1007": "[18F]PSMA-1007",
    "F-18 플루시클로빈": "[18F]Fluciclovine", "F-18 전립선특이막항원-7.3": "[18F]Flotufolastat",       # 옛 이름 rhPSMA-7.3, 허가 성분명을 따름
}
# 허가 목록의 성분 영문명(정규식, 위에서부터 먼저 맞는 것) → 코드북의 이름. None = 영상검사의 새 검사명과 무관(까닭은 주석)
INGR = [
    (r"deoxy-2-fluoro-d-glucose", "[18F]FDG"), (r"fluoropropyl-cit", "[18F]FP-CIT"), (r"florbetaben", "[18F]Florbetaben"),
    (r"flutemetamol", "[18F]Flutemetamol"), (r"florapronol", "[18F]Florapronol"), (r"fluoro ?estradiol", "[18F]FES"),
    (r"fluorodopa", "[18F]FDOPA"), (r"sodium fluoride", "[18F]NaF"), (r"fluorothymidine", "[18F]FLT"),
    (r"ammonia n13", "[13N]NH3"), (r"fluciclovine", "[18F]Fluciclovine"), (r"psma-1007", "[18F]PSMA-1007"),
    (r"flotufolastat", "[18F]Flotufolastat"), (r"florastamin", "[18F]Florastamin"),
    (r"4-\[123i\]iodophenyl\)nortropane", "[123I]FP-CIT"), (r"sodium iodide \(123i\)", "[123I]NaI"),
    (r"iodobenzylguanidine \(123i\)", "[123I]MIBG"), (r"iodobenzylguanidine \(131i\)", "[131I]MIBG"),
    (r"sodium iodide \(131i\)", "[131I]NaI"), (r"norcholest", "[131I]NP-59"),
    (r"thallium chloride", "[201Tl]Tl"), (r"pentetreotide", "[111In]In-Octreotide"),
    (r"sodium (molybdate|pertechnetate)", "[99mTc]TcO4-"), (r"mebrofenin", "[99mTc]Tc-Mebrofenin"),
    (r"oxidronate", "[99mTc]Tc-HDP"), (r"exametazime", "[99mTc]Tc-HMPAO"), (r"methylenediphosphonic", "[99mTc]Tc-MDP"),
    (r"pyrophosphate", "[99mTc]Tc-PYP"), (r"pentetic", "[99mTc]Tc-DTPA"), (r"dimercaptosuccinic", "[99mTc]Tc-DMSA"),
    (r"phytate", "[99mTc]Tc-Phytate"), (r"betiatide", "[99mTc]Tc-MAG3"), (r"isobutylisonitrile", "[99mTc]Tc-MIBI"),
    (r"tetrofosmin", "[99mTc]Tc-Tetrafosmin"), (r"propanedicarboxylic", "[99mTc]Tc-DPD"), (r"bicisate", "[99mTc]Tc-ECD"),
    (r"177lu|radium 223", None),                 # 치료
    (r"14c", None),                              # 요소 호기 검사
]
# 허가 문서로 검사 구성을 정하지 못하는 약 — 사람이 정한 초안. group = 검사 식별 번호의 머리 글자(PET 은 필요 없음)
PERMIT_EXAM = {
    "[131I]NP-59": {"picks": {"main.region": "unspecified", "main.acquisition": "Static", "main.purpose": "Tumor", "main.modality": "Scan"}, "group": "TM",      # 2026-12-18 결정: 종양 검사로
                    "note": "학회 통계표의 「종양 스캔(I-131 NP-59)」을 따라 종양 검사로 둠(허가 효능 = 부신 질환 부위의 위치 진단)"},
}

BASE = re.compile(r"^HK\d{3}0\w0$")          # 기본 코드(6세 미만·판독 가산이 아닌 것)


def fees(path: str | None) -> list[dict]:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from nmstat_explore import fee_list
    for wait in (10, 30, 60, 120, 180, None):        # 심평원 서버가 붐비면 오류를 낸다 — 쉬었다 다시
        try:
            rows = fee_list("HK")
            break
        except (RuntimeError, OSError) as exc:
            if wait is None:
                sys.exit(f"수가 목록을 받지 못했습니다(후보 목록은 그대로): {str(exc)[:120]}")
            time.sleep(wait)
    snap = ROOT / f"data/nmstat/fee_HK_{date.today():%Y-%m}.json"
    snap.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def permits(mode: str) -> list[dict]:
    """허가 목록(방사성의약품만). mode = cache 면 받아 둔 것을 쓴다."""
    if mode != "cache" or not PERMITS.exists():
        from nmstat_explore import key
        from rp_universe import fetch_mfds
        got = fetch_mfds(urllib.parse.unquote(key()))
        had = len(json.loads(PERMITS.read_text(encoding="utf-8"))["rows"]) if PERMITS.exists() else 0
        if len(got["rows"]) < had * 0.9:             # 받다가 잘린 목록으로 덮어쓰지 않는다
            sys.exit(f"허가 목록이 {had} → {len(got['rows'])}품목으로 줄었습니다. 받아 둔 것을 그대로 둡니다.")
        PERMITS.write_text(json.dumps(got, ensure_ascii=False), encoding="utf-8")
    return json.loads(PERMITS.read_text(encoding="utf-8"))["rows"]


def ingr_rp(ingr: str) -> tuple[bool, str | None]:
    """성분 영문명 → (표에 있나, 코드북 이름)."""
    for pat, rp in INGR:
        if re.search(pat, (ingr or "").lower()):
            return True, rp
    return False, None


def permit_detail(seq: str) -> dict:
    """허가 문서의 효능과 촬영 범위 문장."""
    from nmstat_explore import key
    q = urllib.parse.urlencode({"serviceKey": urllib.parse.unquote(key()), "type": "json", "item_seq": seq})
    it = json.loads(urllib.request.urlopen(f"{DETAIL_URL}?{q}", timeout=60).read())["body"]["items"][0]

    def text(x: str | None) -> str:
        x = " ".join(re.findall(r"CDATA\[(.*?)\]\]", x or "", re.S))
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(x)))).strip()
    scan = [s.strip() for s in re.split(r"(?<=다)\.", text(it.get("UD_DOC_DATA")))
            if re.search(r"대퇴|허벅지", s) and re.search(r"두개|두경부|머리|두정", s)]
    return {"atc": it.get("ATC_CODE"), "indication": text(it.get("EE_DOC_DATA"))[:400], "scan_range": scan[-1][-200:] if scan else ""}


def permit_info(r: dict) -> dict:
    return {"item_seq": r["ITEM_SEQ"], "name": re.sub(r"\s+", " ", r["ITEM_NAME"]), "firm": (r["ENTP_NAME"] or "").strip(),
            "permitted": r["ITEM_PERMIT_DATE"], "state": r["CANCEL_NAME"], "ingr": r["ITEM_INGR_NAME"]}


def permit_candidates(rows: list[dict], fee_cands: list[dict], book: dict) -> list[dict]:
    """허가 목록에만 있는 새 의약품의 후보. 수가 목록 후보에는 같은 약의 허가 정보를 붙인다."""
    by_rp, out = {}, []
    for r in sorted(rows, key=lambda r: r["ITEM_PERMIT_DATE"]):
        known, rp = ingr_rp(r["ITEM_INGR_NAME"])
        if known and rp:
            by_rp.setdefault(rp, []).append(r)
        elif not known and r["CANCEL_NAME"] == "정상":
            out.append({"key": f"MFDS-{r['ITEM_SEQ']}", "fee": [], "permits": [permit_info(r)], "rp_ko": r["ITEM_NAME"], "evidence": [],
                        "kind": "이름 필요", "note": f"성분 {r['ITEM_INGR_NAME']} 이(가) INGR 표에 없음 — 이름을 정해 표에 더할 것"})
    for c in fee_cands:
        c["permits"] = [permit_info(r) for r in by_rp.get(RP_KO.get(c["rp_ko"]), [])]
    have = {a["name"] for a in book["attributes"][kl.RP]} | {RP_KO.get(c["rp_ko"]) for c in fee_cands}
    for rp, rs in by_rp.items():
        live = [r for r in rs if r["CANCEL_NAME"] == "정상"]
        if rp in have or not live:
            continue
        r = live[0]
        d = permit_detail(r["ITEM_SEQ"])
        cand = {"key": f"MFDS-{r['ITEM_SEQ']}", "fee": [], "permits": [permit_info(x) | (d if x is r else {}) for x in live],
                "rp_ko": permit_info(r)["name"], "evidence": board_titles(re.split(r"주사|주\(", r["ITEM_NAME"])[0])}
        plan = PERMIT_EXAM.get(rp)
        if not plan and "양전자" in d["indication"] and d["scan_range"]:
            plan = {"picks": {"main.region": "Torso", "main.modality": "PET/CT"}, "note": f"허가 문서의 촬영 범위: {d['scan_range']}"}
        if not plan:
            out.append({**cand, "kind": "구성 필요", "new_rp": rp, "note": "허가 문서로 부위·장비를 정하지 못함 — PERMIT_EXAM 표에 적을 것"})
            continue
        local = kl.new_local(SITE, book)
        try:
            kl.add_rp(local, rp, description=f"허가 성분명: {r['ITEM_INGR_NAME']}", book=book)
            made = kl.add_exam(local, {"rp": rp, **plan["picks"]}, book=book)
        except ValueError as exc:
            out.append({**cand, "kind": "오류", "note": str(exc)})
            continue
        req = kl.request(local, book=book)
        out.append({**cand, "kind": "새 검사명", "name": made["name"], "code": made["code"], "new_rp": rp, "request": req,
                    "group": plan.get("group"), "review": verdict(kl.review(req, book)), "note": "수가 코드 없음. " + plan["note"]})
    return out


def trial_drugs() -> list[dict]:
    return json.loads(TRIALS.read_text(encoding="utf-8"))["drugs"] if TRIALS.exists() else []


def verdict(rv: dict) -> str:
    return "승인 가능" if rv["approvable"] else " / ".join(
        f"{i['name']}: {i['verdict']} {i['note']}" for i in rv["items"] if i["verdict"] not in ("ok", "exists"))


def board_titles(word: str) -> list[str]:
    if not BOARD.exists() or not word:
        return []
    posts = [p for v in json.loads(BOARD.read_text(encoding="utf-8"))["boards"].values() for p in v]
    return [f"{p['date']} {p['title']}" for p in sorted(posts, key=lambda p: p["date"] or "") if word in p["title"]]


def build(fee_rows: list[dict]) -> tuple[list[dict], list[str]]:
    book = kb.load(kb.VERSIONS[-1])
    base = {r["mdfeeCd"]: r for r in fee_rows if BASE.match(r["mdfeeCd"])}
    slot_rp = {}                                     # 일곱째 자리 → 수가 목록의 의약품 이름
    for c, r in base.items():
        slot_rp.setdefault(c[6], r["korNm"].split("_")[-1].strip(" /"))
    by_code = {e["code"]: e for e in kb.entries(book)}
    status = {e["knmip_id"]: e.get("status", "active") for e in book["entries"]}
    edi = {e["knmip_id"]: e.get("edi") for e in book["entries"]}
    rp_names = {a["name"] for a in book["attributes"][kl.RP]}
    templates, warnings = [], []
    for e in book["entries"]:
        p, codes = e["picks"], (e.get("edi") or "").split("+")
        if status[e["knmip_id"]] != "active" or p["rp"] != "[18F]FDG" or p["main.modality"] != "PET/CT" \
                or p["main.contrast"] != "not performed" or not all(re.fullmatch(r"HK\d{3}010", c) for c in codes):
            continue
        if REGION.get(codes[0][:5]) != p["main.region"]:
            warnings.append(f"{e['knmip_id']} {e['name']}: 코드 칸 {e['edi']} 이 부위({p['main.region']})와 맞지 않음 — 본으로 쓰지 않음")
            continue
        templates.append(e)

    out = []
    for slot, ko in sorted(slot_rp.items()):
        if slot == "1":                              # FDG — 본 자체
            continue
        rp = RP_KO.get(ko)
        for t in templates:
            codes = [c[:6] + slot + "0" for c in t["edi"].split("+")]
            if not all(c in base for c in codes):
                continue
            key = "+".join(codes)
            cand = {"key": key, "fee": [{"code": c, "name": base[c]["korNm"].strip(" /"), "pay": base[c].get("payTpCd"),
                                         "applied": base[c]["adtStaDd"]} for c in codes],
                    "rp_ko": ko, "template": t["knmip_id"], "evidence": board_titles(ko.split(" ", 1)[-1])}
            if not rp:
                out.append({**cand, "kind": "이름 필요", "note": "수가 목록의 의약품 이름이 RP_KO 표에 없음 — EANM 표기를 정해 표에 더할 것"})
                continue
            picks = {k: v for k, v in t["picks"].items()} | {"rp": rp}
            local = kl.new_local(SITE, book)
            new_rp = rp not in rp_names
            try:
                if new_rp:
                    kl.add_rp(local, rp, description=f"수가 목록 이름: {ko}", book=book)
                made = kl.add_exam(local, {k: v for k, v in picks.items() if v not in ("not performed", "not Performed")
                                           or k in kl.REQUIRED}, book=book)
            except ValueError as exc:
                out.append({**cand, "kind": "오류", "note": str(exc)})
                continue
            same_rp = [f"{e['knmip_id']} {e['name']} (코드 칸 {edi[e['knmip_id']] or '없음'})" for e in kb.entries(book)
                       if e["picks"]["rp"] == rp and status[e["knmip_id"]] == "active"]
            if made["status"] == "official":
                if (edi[made["knmip_id"]] or "") == key:
                    continue                          # 이미 맞게 들어 있음
                out.append({**cand, "kind": "코드 칸 정정", "knmip_id": made["knmip_id"], "name": made["name"],
                            "old_edi": edi[made["knmip_id"]], "note": ""})
                continue
            req = kl.request(local, book=book)
            rv = kl.review(req, book)
            out.append({**cand, "kind": "새 검사명", "name": made["name"], "code": made["code"], "new_rp": rp if new_rp else None,
                        "request": req, "review": verdict(rv),
                        "note": ("같은 의약품의 기존 항목: " + "; ".join(same_rp)) if same_rp else ""})
    return out, warnings


def changes(cands: list[dict], version: str) -> dict:
    """승인한 후보 → 변경 목록. 새 검사명은 병원 신청과 같은 함수로, 코드 칸 정정은 set_edi 로."""
    book = kb.load(kb.VERSIONS[-1])
    on = date.today().isoformat()
    out = {"version": version, "based_on": book["version"], "date": on, "status": "개정안 — 학회 승인 전",
           "summary": "심평원 수가 목록과 식약처 허가 목록에서 찾은 신규 검사를 반영(관리자 승인분).", "changes": []}
    ok = [c for c in cands if c.get("status") == "승인"]
    for c in ok:
        if c["kind"] == "코드 칸 정정":
            out["changes"].append({"op": "set_edi", "knmip_id": c["knmip_id"], "value": c["key"],
                                   "approved_on": c.get("decided"),
                                   "reason": f"EDI 정정 — 수가 목록 {c['key']} ({c['fee'][0]['name']}, 적용 {c['fee'][0]['applied']})"})
    new = [c for c in ok if c["kind"] == "새 검사명"]
    if new:
        # 승인한 새 검사명을 신청 하나로 다시 만든다 — 후보마다 따로 만든 임시 번호(F-90 …)는 서로 겹치므로 그대로 모으면 안 된다
        local = kl.new_local(SITE, book)
        for c in new:
            for it in c["request"]["attributes"]:
                if it["name"] not in {x["name"] for x in local["attributes"]}:
                    kl.add_rp(local, it["name"], description=it.get("Description"), book=book)
        for c in new:
            for e in c["request"]["entries"]:
                kl.add_exam(local, e["picks"], book=book)
        req = kl.request(local, book=book)
        groups = {c["group"] for c in new if c.get("group")}
        if len(groups) > 1:
            sys.exit(f"통계 분류가 다른 검사({', '.join(sorted(groups))})는 한 번에 변경 목록으로 만들 수 없습니다. 나눠 승인하세요.")
        steps = kl.to_changes(req, version, on, book=book, group=next(iter(groups), None))["changes"]
        keys = iter(c for c in new)
        for step in steps:
            if step["op"] == "add_entry":
                c = next(keys)
                step["approved_on"] = c.get("decided")          # 관리자가 승인한 날
                why = [f"수가 목록 {c['key']} ({c['fee'][0]['name']}, 적용 {c['fee'][0]['applied']})"] if c["fee"] else []
                why += [f"식약처 허가 {p['item_seq']} ({p['name']}, {p['permitted']})" for p in c.get("permits", [])[:1]]
                if c["fee"]:
                    step["entry"]["edi"] = c["key"]
                step["reason"] = "신규 검사명 등록 — " + " · ".join(why)
            else:
                step["reason"] = step["reason"].replace(f"({SITE} 신청)", "— 수가 목록 또는 허가 목록에 새로 오른 의약품")
        out["changes"] += steps
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fees")
    ap.add_argument("--permits", choices=["fetch", "cache"], default="fetch")
    ap.add_argument("--approve", nargs="+")
    ap.add_argument("--reject", nargs="+")
    ap.add_argument("--note")
    ap.add_argument("--changes", metavar="판본")
    a = ap.parse_args()
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"candidates": []}
    if a.approve or a.reject:
        want, to = (a.approve, "승인") if a.approve else (a.reject, "반려")
        try:
            by = roles.require_admin()               # 승인·반려는 관리자만 — 누가 했는지 남긴다
        except PermissionError as e:
            sys.exit(str(e))
        hit = [c for c in saved["candidates"] if c["key"] in want or any(k in want for k in c["key"].split("+")) and "+" not in c["key"]]
        for c in hit:
            if to == "승인" and c["kind"] not in ("새 검사명", "코드 칸 정정"):
                sys.exit(f"{c['key']}: 「{c['kind']}」 상태는 승인할 수 없습니다.")
            if to == "승인" and c["kind"] == "새 검사명" and c["review"] != "승인 가능":
                sys.exit(f"{c['key']}: 검토에 걸린 것이 있어 승인할 수 없습니다 — {c['review']}")
            c.update(status=to, decided=date.today().isoformat(), decided_by=by, decision_note=a.note)
            print(f"{to}: {c['key']} {c.get('name', '')}")
        missing = set(want) - {c["key"] for c in hit}
        if missing:
            print("목록에 없는 코드:", ", ".join(sorted(missing)))
        OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return
    if a.changes:
        ch = changes(saved["candidates"], a.changes)
        if not ch["changes"]:
            sys.exit("승인한 후보가 없습니다.")
        path = ROOT / f"src/knmip/data/knmip_changes_v{a.changes}.json"
        if path.exists():
            sys.exit(f"{path.name} 이 이미 있습니다 — 덮어쓰지 않습니다.")
        path.write_text(json.dumps(ch, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"변경 {len(ch['changes'])}개 → {path.relative_to(ROOT)}")
        return

    cands, warnings = build(fees(a.fees))
    cands += permit_candidates(permits(a.permits), cands, kb.load(kb.VERSIONS[-1]))
    drugs = trial_drugs()
    by_name = {d["name"]: d for d in drugs}
    for c in cands:                                  # 같은 약의 국내 임상시험을 근거로 붙인다
        d = by_name.get(c.get("new_rp") or RP_KO.get(c["rp_ko"]))
        c["trials"] = [f"{t['src']} {t['id']} {t['date']} {t['phase']} {t['title'][:80]}" for t in d["trials"]] if d else []
    old = {c["key"]: c for c in saved["candidates"]}
    for c in cands:
        prev = old.get(c["key"], {})
        c["first_seen"] = prev.get("first_seen", date.today().isoformat())
        c["status"] = prev.get("status", "후보")
        for k in ("decided", "decided_by", "decision_note"):
            if k in prev:
                c[k] = prev[k]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"made": date.today().isoformat(), "warnings": warnings, "candidates": cands},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    new = [c for c in cands if c["key"] not in old]
    print(f"후보 {len(cands)}개 (이번에 새로 {len(new)}개) → {OUT.relative_to(ROOT)}")
    for c in cands:
        mark = "*" if c["key"] not in old else " "
        print(f"{mark} [{c['status']}] {c['kind']:7} {c['key']:19} {c.get('name') or c['rp_ko']}"
              + (f"  ← {c['knmip_id']} 코드 칸 {c['old_edi'] or '없음'}" if c["kind"] == "코드 칸 정정" else "")
              + (f"  (새 의약품 {c['new_rp']})" if c.get("new_rp") else "")
              + (f"  ! {c['review']}" if c.get("review") not in (None, "승인 가능") else ""))
    pre = [d for d in drugs if d["state"] == "허가 전" and d["use"] == "영상" and d["open"]]
    if pre:
        print(f"허가 전(임상시험 진행 중인 영상용, 승인 대상 아님) {len(pre)}개: " + ", ".join(d["name"] for d in pre))
    for w in warnings:
        print("! " + w)


if __name__ == "__main__":
    main()
