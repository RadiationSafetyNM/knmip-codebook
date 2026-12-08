"""KNMIP 로컬 규칙 — 병원이 코드북에 없는 방사성의약품·검사명을 스스로 만들어 임시로 쓰고, 중앙에 등록을 신청한다.

흐름
  병원(인터넷 불필요): 규칙대로 만듦 → 그 자리에서 형식·중복 검사 → 임시로 바로 사용 → 신청 파일 만들기
  중앙: 같은 검사(review)를 다시 돌림 → 중복·오류가 없으면 "승인 가능" → 승인하면 변경 목록(to_changes)이 되어 새 판본
  병원: 새 판본을 받으면 임시 값을 정식 값으로 잇는다(reconcile) — 옛 코드 → 새 코드

규칙
1. 기준은 코드명(속성을 조합한 이름·코드)이다. 코드북에 있는 속성만으로 만든 검사명은 어느 병원이 만들어도 코드가
   같으므로, 코드가 같으면 같은 검사다. 이미 코드북에 있는 코드면 새로 만들지 않고 그 항목을 쓴다.
2. 병원이 새로 만들 수 있는 속성은 방사성의약품뿐이다(다른 속성은 중앙에 요청). 이름은 EANM 표기를 따른다:
   "[질량수+원소]화합물" — 예: [18F]PSMA-1007, [68Ga]Ga-FAPI-46, [99mTc]Tc-PSMA. 대괄호 안은 질량수(준안정은 m)와 원소 기호.
3. 임시 의약품 번호는 "핵종 머리 두 글자 + 90~99" (예: F-90). 90~99 는 임시 전용이라 정식 번호와 겹치지 않는다.
   임시 번호는 그 병원 안에서만 뜻이 있다 — 병원끼리 같은 번호가 다른 약일 수 있으므로 중앙은 번호가 아니라 이름으로 맞춘다.
4. 임시 의약품이 들어간 검사명의 코드도 임시다. 승인되면 정식 번호를 받고 코드가 바뀌며, 옛 코드 → 새 코드가 기록된다.
5. 이름이 같은 것(표기 차이 무시)은 중복으로 막고, 비슷한 것은 경고로 알려 사람이 확인한다.
"""
from __future__ import annotations

import difflib
import json
import re
from datetime import date

from . import codebook as knmip

LOCAL_FORMAT, REQUEST_FORMAT = "knmip-local/1", "knmip-request/1"
RESERVED = range(90, 100)                     # 임시 의약품 번호 구간
RP = "Radiopharmaceuticals"
RP_NAME = re.compile(r"^\[(\d{1,3}m?)([A-Z][a-z]?)\](\S.*)$")
# 핵의학에서 쓰는 핵종(질량수+원소). 목록에 없으면 오류가 아니라 경고다.
NUCLIDES = {"11C", "13N", "15O", "18F", "32P", "51Cr", "62Cu", "64Cu", "67Cu", "67Ga", "68Ga", "75Se", "81mKr", "82Rb",
            "89Sr", "89Zr", "90Y", "99mTc", "111In", "123I", "124I", "125I", "131I", "133Xe", "153Sm", "161Tb", "166Ho",
            "177Lu", "186Re", "188Re", "201Tl", "203Pb", "211At", "212Pb", "213Bi", "223Ra", "225Ac", "44Sc", "47Sc",
            "52Mn", "55Co", "86Y", "152Tb", "155Tb", "134Ce"}
METALS = {"Cu", "Ga", "Zr", "Y", "Tc", "In", "Lu", "Re", "Tl", "Sc", "Tb", "Ac", "Bi", "Pb", "Ra", "Sm", "Ho", "Mn", "Co"}
DEFAULT_PICKS = {"pre.region": "not performed", "pre.acquisition": "not performed", "pre.modality": "not performed",
                 "pre.contrast": "not performed", "main.acquisition": "Static", "main.purpose": "unspecified",
                 "main.contrast": "not performed", "main.gating": "not performed", "main.pharmaceutical": "not performed",
                 "main.catheterization": "not Performed", "post.region": "not performed",
                 "post.acquisition": "not performed", "post.modality": "not performed", "post.contrast": "not performed"}
REQUIRED = ("rp", "main.region", "main.modality")


def new_local(site: str, book: dict | None = None) -> dict:
    """병원의 임시 목록(빈 것). site = 병원을 가리는 짧은 이름(신청 파일에 적힘)."""
    return {"format": LOCAL_FORMAT, "site": site, "based_on": (book or knmip.load())["version"],
            "attributes": [], "entries": [], "resolved": []}


def norm(name: str) -> str:
    """표기 차이를 지운 이름 — 대소문자·공백·붙임표·괄호를 무시한다. "[68Ga]Ga-DOTATOC" = "68ga gadotatoc"."""
    return re.sub(r"[^0-9a-z가-힣]", "", name.casefold().replace("labelled", "").replace("labeled", ""))


def _compound(name: str) -> str:
    m = RP_NAME.match(name)
    return norm(m.group(3) if m else name)


def merged(book: dict, local: dict) -> dict:
    """코드북 + 병원의 임시 의약품 — 임시 검사명을 조합할 때 쓴다."""
    out = {k: v for k, v in book.items() if k != "_ids"}
    out["attributes"] = {**book["attributes"], RP: book["attributes"][RP] + local["attributes"]}
    out["_ids"] = {s: dict(t) for s, t in book["_ids"].items()}
    for it in local["attributes"]:
        out["_ids"][RP].setdefault(it["name"].casefold(), it["id"])
    return out


def _prefix(book: dict, symbol: str) -> str:
    for it in book["attributes"][RP]:
        m = RP_NAME.match(it["name"])
        if m and m.group(2) == symbol and not it["id"].startswith("Mx"):
            return it["id"][:2]
    return symbol if len(symbol) == 2 else symbol + "-"


def is_provisional(rp_id: str) -> bool:
    return len(rp_id) == 4 and rp_id[2:].isdigit() and int(rp_id[2:]) in RESERVED


def check_rp_name(name: str, book: dict, others: list[dict] = ()) -> dict:
    """방사성의약품 이름 검사 → {"errors": [...], "warnings": [...], "exists": 같은 이름의 기존 항목 또는 None}."""
    errors, warnings, exists = [], [], None
    m = RP_NAME.match(name)
    if name != name.strip() or "  " in name:
        errors.append("이름 앞뒤·중간에 불필요한 공백이 있음")
    if not m:
        errors.append("이름은 '[질량수+원소]화합물' 꼴이어야 함 — 예: [18F]PSMA-1007, [68Ga]Ga-FAPI-46")
    else:
        mass, symbol, rest = m.groups()
        if mass + symbol not in NUCLIDES:
            warnings.append(f"핵종 {mass}{symbol} 은(는) 목록에 없음 — 질량수·원소 기호를 확인")
        if symbol in METALS and not rest.startswith(symbol + "-") and not rest.startswith(symbol):
            warnings.append(f"금속 핵종은 EANM 표기로 '[{mass}{symbol}]{symbol}-…' 꼴이 보통임")
    key, comp = norm(name), _compound(name)
    for it in list(book["attributes"][RP]) + list(others):
        if norm(it["name"]) == key:
            exists = it
            errors.append(f"이미 있는 방사성의약품: {it['name']} ({it['id']})")
            break
        other = _compound(it["name"])
        same_nuclide = (RP_NAME.match(it["name"]) and m and RP_NAME.match(it["name"]).group(1, 2) == m.group(1, 2))
        if comp and other and (comp == other or (same_nuclide and difflib.SequenceMatcher(None, comp, other).ratio() >= 0.8)):
            warnings.append(f"비슷한 항목이 있음 — 같은 약인지 확인: {it['name']} ({it['id']})")
    return {"errors": errors, "warnings": warnings, "exists": exists}


def add_rp(local: dict, name: str, description: str | None = None, book: dict | None = None) -> dict:
    """임시 방사성의약품을 만든다 → {"name", "id", "warnings"}. 규칙 위반·중복이면 ValueError."""
    book = book or knmip.load()
    res = check_rp_name(name, book, local["attributes"])
    if res["errors"]:
        raise ValueError(" / ".join(res["errors"]))
    prefix = _prefix(book, RP_NAME.match(name).group(2))
    used = {it["id"] for it in local["attributes"]}
    free = [f"{prefix}{n}" for n in RESERVED if f"{prefix}{n}" not in used]
    if not free:
        raise ValueError(f"{prefix} 계열 임시 번호(90~99)를 다 썼음 — 먼저 등록을 신청해 정식 번호를 받으세요")
    item = {"name": name, "id": free[0], "created": date.today().isoformat()}
    if description:
        item["Description"] = description
    local["attributes"].append(item)
    return {"name": name, "id": free[0], "warnings": res["warnings"]}


def add_exam(local: dict, picks: dict, local_names: list[str] = (), book: dict | None = None) -> dict:
    """임시 검사명을 만든다. picks 는 rp · main.region · main.modality 가 필수이고 나머지는 기본값(해당 없음).
    → {"status": "official"(코드북에 이미 있음 — 그 항목을 쓰면 됨) | "local", "name", "code", "knmip_id"}"""
    book = book or knmip.load()
    missing = [k for k in REQUIRED if not picks.get(k)]
    if missing:
        raise ValueError("필수 속성이 빠짐: " + ", ".join(missing))
    unknown = set(picks) - set(DEFAULT_PICKS) - set(REQUIRED)
    if unknown:
        raise ValueError("모르는 속성: " + ", ".join(sorted(unknown)))
    full = {**DEFAULT_PICKS, **picks}
    full = {k: full[k] for k in knmip.load()["entries"][0]["picks"]}        # 코드북과 같은 순서
    both = merged(book, local)
    name, code = knmip.compose(full, both)
    for e in knmip.entries(book):
        if e["code"] == code and _status(book, e["knmip_id"]) != "retired":
            return {"status": "official", "name": e["name"], "code": code, "knmip_id": e["knmip_id"]}
    if any(e["code"] == code for e in local["entries"]):
        raise ValueError(f"이미 만든 임시 검사명: {name} ({code})")
    local["entries"].append({"picks": full, "name": name, "code": code, "local_names": list(local_names),
                             "created": date.today().isoformat()})
    return {"status": "local", "name": name, "code": code, "knmip_id": None}


def _status(book: dict, knmip_id: str) -> str:
    return next((e.get("status") or "active" for e in book["entries"] if e["knmip_id"] == knmip_id), "active")


def validate(local: dict, book: dict | None = None) -> list[str]:
    """임시 목록 전체를 다시 검사한다(병원·웹페이지·중앙이 같은 검사를 씀). 문제 목록을 돌려준다."""
    book = book or knmip.load()
    problems = []
    if local.get("format") not in (LOCAL_FORMAT, REQUEST_FORMAT):
        problems.append(f"모르는 파일 형식: {local.get('format')}")
    if not local.get("site"):
        problems.append("병원 이름(site)이 없음")
    seen = []
    for it in local.get("attributes", []):
        if not is_provisional(it.get("id", "")):
            problems.append(f"{it.get('name')}: 임시 번호는 90~99 여야 함 ({it.get('id')})")
        res = check_rp_name(it["name"], book, seen)
        problems += [f"{it['name']}: {e}" for e in res["errors"]]
        m = RP_NAME.match(it["name"])
        if m and is_provisional(it.get("id", "")) and it["id"][:2] != _prefix(book, m.group(2)):
            problems.append(f"{it['name']}: 번호 머리 글자가 핵종과 맞지 않음 ({it['id']})")
        if it.get("id") in {s["id"] for s in seen}:
            problems.append(f"임시 번호 겹침: {it['id']}")
        seen.append(it)
    both = merged(book, {**local, "attributes": seen})
    official = {e["code"]: e["knmip_id"] for e in knmip.entries(book)}
    codes = set()
    for e in local.get("entries", []):
        try:
            name, code = knmip.compose(e["picks"], both)
        except (ValueError, KeyError) as exc:
            problems.append(f"{e.get('name')}: {exc}")
            continue
        if (name, code) != (e.get("name"), e.get("code")):
            problems.append(f"{e.get('name')}: 적힌 이름·코드가 규칙으로 조합한 값과 다름 — {name} ({code})")
        if code in official:
            problems.append(f"{name}: 코드북에 이미 있는 검사명 ({official[code]})")
        if code in codes:
            problems.append(f"{name}: 임시 검사명이 겹침 ({code})")
        codes.add(code)
    return problems


def request(local: dict, contact: str | None = None, book: dict | None = None) -> dict:
    """등록 신청 파일 — 임시 의약품·검사명과 병원이 쓰는 검사명(환자 정보 없음). 검사에 걸리면 만들지 않는다."""
    book = book or knmip.load()
    problems = validate(local, book)
    if problems:
        raise ValueError("신청 파일을 만들 수 없음: " + " / ".join(problems))
    return {"format": REQUEST_FORMAT, "site": local["site"], "contact": contact, "based_on": book["version"],
            "created": date.today().isoformat(), "attributes": local["attributes"], "entries": local["entries"]}


def review(req: dict, book: dict | None = None) -> dict:
    """중앙의 검사 → {"approvable": 사람이 볼 것 없이 승인 가능한가, "items": [항목별 판정]}.
    판정: ok(승인 가능) · exists(이미 있음 — 정식 항목에 연결) · similar(비슷한 항목 있음 — 사람이 확인) · error."""
    book = book or knmip.load()
    items, seen, id_map = [], [], {}
    for it in req.get("attributes", []):
        res = check_rp_name(it["name"], book, seen)
        if res["exists"] is not None and not is_provisional(res["exists"]["id"]):
            verdict, note = "exists", f"코드북의 {res['exists']['name']} ({res['exists']['id']})"
            id_map[it["name"]] = res["exists"]["name"]
        elif res["errors"] or not is_provisional(it.get("id", "")):
            verdict, note = "error", " / ".join(res["errors"] or ["임시 번호가 90~99 가 아님"])
        elif res["warnings"]:
            verdict, note = "similar", " / ".join(res["warnings"])
        else:
            verdict, note = "ok", ""
        seen.append(it)
        items.append({"kind": "rp", "name": it["name"], "verdict": verdict, "note": note})
    both = merged(book, {"attributes": [s for s in seen if s["name"] not in id_map]})
    official = {e["code"]: e for e in knmip.entries(book)}
    codes = set()
    for e in req.get("entries", []):
        picks = dict(e["picks"])
        picks["rp"] = id_map.get(picks["rp"], picks["rp"])           # 이미 있는 약이면 정식 이름으로 바꿔 조합
        try:
            name, code = knmip.compose(picks, both)
        except (ValueError, KeyError) as exc:
            items.append({"kind": "exam", "name": e.get("name"), "verdict": "error", "note": str(exc)})
            continue
        if code in official:
            verdict, note = "exists", f"코드북의 {official[code]['knmip_id']} {official[code]['name']}"
        elif code in codes:
            verdict, note = "error", "신청 안에서 겹침"
        elif picks["rp"] == e["picks"]["rp"] and (name, code) != (e.get("name"), e.get("code")):
            verdict, note = "error", f"적힌 이름·코드가 규칙으로 조합한 값과 다름 — {name} ({code})"
        else:
            verdict, note = "ok", ""
        codes.add(code)
        items.append({"kind": "exam", "name": name, "code": code, "verdict": verdict, "note": note})
    return {"site": req.get("site"), "approvable": bool(items) and all(i["verdict"] in ("ok", "exists") for i in items),
            "items": items}


def to_changes(req: dict, version: str, on: str, status: str = "승인", book: dict | None = None,
               group: str | None = None) -> dict:
    """승인 → 변경 목록(knmip.apply 에 넣으면 새 판본). 정식 의약품 번호는 그 핵종 계열의 다음 번호(90 미만),
    검사 식별 번호는 PET 계열이면 P 다음 번호, 그 밖에는 group(통계 분류 머리 글자: CV·GI·Nr …)을 줘야 한다."""
    book = book or knmip.load()
    rv = review(req, book)
    bad = [i for i in rv["items"] if i["verdict"] in ("error", "similar")]
    if bad:
        raise ValueError("승인할 수 없는 항목이 있음: " + " / ".join(f"{i['name']}({i['verdict']})" for i in bad))
    changes, official_name = [], {}
    used_rp = {it["id"] for it in book["attributes"][RP]}
    for it, v in zip(req["attributes"], rv["items"]):
        if v["verdict"] == "exists":
            official_name[it["name"]] = next(o["name"] for o in book["attributes"][RP] if norm(o["name"]) == norm(it["name"]))
            continue
        prefix = it["id"][:2]
        n = next(n for n in range(0, RESERVED.start) if f"{prefix}{n:02d}" not in used_rp)
        used_rp.add(f"{prefix}{n:02d}")
        item = {k: v2 for k, v2 in it.items() if k not in ("id", "created")} | {"id": f"{prefix}{n:02d}"}
        changes.append({"op": "add_attribute", "sheet": RP, "item": item,
                        "reason": f"신규 방사성의약품 등록 ({req['site']} 신청)"})
    used = {e["knmip_id"] for e in book["entries"]}
    exams = [i for i in rv["items"] if i["kind"] == "exam"]
    for e, v in zip(req["entries"], exams):
        if v["verdict"] == "exists":
            continue
        picks = dict(e["picks"])
        picks["rp"] = official_name.get(picks["rp"], picks["rp"])
        head = "P" if picks["main.modality"].upper().startswith("PET") else group
        if not head:
            raise ValueError(f"{v['name']}: PET 이 아닌 검사는 통계 분류 머리 글자(group)를 정해야 함")
        width = 3 if head == "P" else 2
        nums = [int(k[len(head):]) for k in used if k.startswith(head) and k[len(head):].isdigit()
                and len(k) == len(head) + width and int(k[len(head):]) < 900]
        new_id = f"{head}{max(nums, default=-1) + 1:0{width}d}"
        used.add(new_id)
        changes.append({"op": "add_entry", "entry": {"knmip_id": new_id, "picks": picks},
                        "reason": f"신규 검사명 등록 ({req['site']} 신청)"})
    return {"version": version, "based_on": book["version"], "date": on, "status": status,
            "summary": f"{req['site']} 의 등록 신청을 반영.", "changes": changes}


def reconcile(local: dict, book: dict) -> list[dict]:
    """새 판본을 받은 뒤: 정식으로 등록된 임시 값을 정식 값에 잇는다. local 을 고치고,
    이어진 것의 목록 [{"kind", "name", "was", "now"}] 을 돌려준다(검사명은 옛 코드 → 새 코드)."""
    before = merged(knmip.load(local["based_on"]) if local["based_on"] in knmip.VERSIONS else book, local)
    done, rename = [], {}
    official = {norm(it["name"]): it for it in book["attributes"][RP]}
    for it in list(local["attributes"]):
        hit = official.get(norm(it["name"]))
        if hit:
            rename[it["name"]] = hit["name"]
            done.append({"kind": "rp", "name": hit["name"], "was": it["id"], "now": hit["id"]})
            local["attributes"].remove(it)
    after = merged(book, local)
    by_code = {e["code"]: e for e in knmip.entries(book)}
    for e in list(local["entries"]):
        old_code = knmip.compose(e["picks"], before)[1]
        e["picks"]["rp"] = rename.get(e["picks"]["rp"], e["picks"]["rp"])
        e["name"], e["code"] = knmip.compose(e["picks"], after)
        if e["code"] in by_code:
            done.append({"kind": "exam", "name": e["name"], "was": old_code, "now": e["code"],
                         "knmip_id": by_code[e["code"]]["knmip_id"], "local_names": e.get("local_names", [])})
            local["entries"].remove(e)
    local["based_on"] = book["version"]
    local.setdefault("resolved", []).extend(done)
    return done


def read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
