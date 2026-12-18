"""KNMIP Codebook(선량조사용 영상검사 분류 및 명칭) — 속성을 고르면 표준명칭과 코드가 조합된다.

기준본 1.0 = 2021 TFT 검토용 엑셀(대한핵의학회 제25대 6차 이사회 2021-12-08 승인, 선량조사용)을 그대로 옮긴 것.
조합 규칙은 그 엑셀의 수식과 똑같이 만들었다(180개 전부 엑셀 결과와 일치하는지 시험으로 확인).

이름  = 방사성의약품 + [앞 촬영: 부위·획득방법·장비·조영제] + " + " + 본 검사[부위·획득방법·목적·장비·조영제·게이팅·약물·도뇨]
        + " +" + [뒤 촬영: 부위·획득방법·장비·조영제]      (해당 없음·미지정·표기 불필요인 속성은 이름에서 빠짐)
코드  = 의약품 . 앞(부위·획득·장비·조영) . 본(부위·획득·목적·장비·조영·목적·게이팅·약물·도뇨) . 뒤(부위·획득·장비·조영)

엑셀 수식을 그대로 따른 탓에 남아 있는 점 (1.0 에서는 고치지 않음 — 배포한 코드는 바꾸지 않는다):
- 코드의 본 검사 부분에 목적 ID 가 두 번 들어간다.
- 앞 촬영의 장비는 이름이 아니라 ID 로 이름에 들어간다(예: "PCT").
- 엑셀의 줄마다 수식이 조금 달랐던 두 곳은 다수·의도 쪽으로 통일했다(결과는 180개 모두 같음): 본 검사 장비를
  이름에서 빼는 조건("uuu"·"nnn", 69줄은 "uu"·"nn" 으로 적혀 있었음), 앞 촬영과 본 검사를 잇는 글자(" +").
- 엑셀의 글자 비교는 대소문자를 가리지 않는다. 그래서 ID 가 대문자 "S"·"U"·"N"·"X" 인 속성도 숨김 규칙에 걸린다.
바뀌지 않는 식별 번호는 KNMIPID 이고, 조합 코드는 내용을 설명하는 값이다.
"""
from __future__ import annotations

import difflib
import json
from functools import lru_cache
from importlib import resources

CURRENT = "1.0"        # 학회가 승인한 판본 — 기본으로 쓰는 것
VERSIONS = ["1.0", "1.1", "1.2"]   # 공개 순서. 개정은 "앞 판본 + 변경 목록(knmip_changes_v*.json)"으로 만들고 릴리스 노트에 남긴다
SHEET = {"rp": "Radiopharmaceuticals", "region": "Region", "acquisition": "Acquisition_Method", "purpose": "Purpose",
         "modality": "Modality", "contrast": "Contrast", "gating": "Gating", "pharmaceutical": "Pharmaceuticals",
         "catheterization": "Catheterization"}
HIDE3, HIDE1 = {"uuu", "xxx", "nnn"}, {"s", "u", "x", "n"}


@lru_cache
def load(version: str = CURRENT) -> dict:
    with resources.files("knmip").joinpath(f"data/knmip_codebook_v{version}.json").open(encoding="utf-8") as f:
        book = json.load(f)
    return index(book)


def index(book: dict) -> dict:
    """속성 이름 → ID 찾기 표를 (다시) 만든다. 엑셀 VLOOKUP 처럼 대소문자를 가리지 않고 첫 번째로 맞는 줄을 쓴다."""
    book["_ids"] = {}
    for sheet, items in book["attributes"].items():
        table = book["_ids"].setdefault(sheet, {})
        for it in items:
            table.setdefault(it["name"].casefold(), it["id"])
    return book


def attr_id(book: dict, kind: str, name: str) -> str:
    try:
        return book["_ids"][SHEET[kind]][name.casefold()]
    except KeyError:
        near = difflib.get_close_matches(name.casefold(), list(book["_ids"][SHEET[kind]]), n=3, cutoff=0.5)
        shown = [it["name"] for it in book["attributes"][SHEET[kind]] if it["name"].casefold() in near]
        hint = f" — 비슷한 값: {', '.join(shown)}" if shown else f" — `knmip values {kind}` 로 고를 수 있는 값을 보세요"
        raise ValueError(f"{SHEET[kind]} 표에 없는 값: {name!r}{hint}") from None


def compose(picks: dict, book: dict | None = None) -> tuple[str, str]:
    """고른 속성(picks: "rp", "pre.region", "main.modality" …) → (표준명칭, 코드)."""
    book = book or load()
    i = {k: attr_id(book, k.split(".")[-1], v) for k, v in picks.items()}
    p = picks

    def part(key, hide, prefix=" ", by_id=False):
        # 엑셀의 글자 비교는 대소문자를 가리지 않는다 — 그래서 획득방법 Static(ID "S")도 "s" 규칙에 걸려 이름에서 빠진다
        return "" if i[key].casefold() in hide else prefix + (i[key] if by_id else p[key])

    name = ("" if i["rp"].casefold() in ("uuuu", "nnnn") else p["rp"])
    name += part("pre.region", HIDE3) + part("pre.acquisition", HIDE1)
    name += part("pre.modality", HIDE3 | {"sss"}, by_id=True) + part("pre.contrast", HIDE1, " W/ ")
    name += "" if i["pre.region"].casefold() == "xxx" else " +"
    name += part("main.region", HIDE3) + part("main.acquisition", HIDE1) + part("main.purpose", {"uu", "nn"})
    name += part("main.modality", {"uuu", "nnn"}) + part("main.contrast", HIDE1, " W/ ")
    name += part("main.gating", {"u", "x", "n"}) + part("main.pharmaceutical", {"u", "x", "n"}, " W/ ")
    name += part("main.catheterization", {"u", "x", "n"}, " w/ ")
    post = part("post.region", HIDE3) + part("post.acquisition", HIDE1) + part("post.modality", HIDE3 | {"sss"})
    # 엑셀: 뒤 촬영의 부위·획득방법·장비 중 하나라도 이름에 나오면 " +" 로 잇는다(조영제만 있으면 잇지 않음)
    name += (" +" if post else "") + post + part("post.contrast", HIDE1, " W/ ")
    if (book.get("rules") or {}).get("trim_names"):     # 1.1~: 의약품이 이름에서 빠질 때 생기는 앞 공백을 지움
        name = name.strip()
    code = ".".join([
        i["rp"],
        i["pre.region"] + i["pre.acquisition"] + i["pre.modality"] + i["pre.contrast"],
        i["main.region"] + i["main.acquisition"] + i["main.purpose"] + i["main.modality"] + i["main.contrast"]
        + i["main.purpose"] + i["main.gating"] + i["main.pharmaceutical"] + i["main.catheterization"],
        i["post.region"] + i["post.acquisition"] + i["post.modality"] + i["post.contrast"]])
    return name, code


def entries(book: dict | None = None) -> list[dict]:
    """검사명칭 목록 — KNMIPID, 표준명칭, 코드, EDI, 학회 통계 명칭."""
    book = book or load()
    out = []
    for e in book["entries"]:
        name, code = compose(e["picks"], book)
        out.append({"knmip_id": e["knmip_id"], "name": name, "code": code, "edi": e["edi"],
                    "ksnm_statistics_name": e["ksnm_statistics_name"], "picks": e["picks"]})
    return out


def check(book: dict | None = None) -> dict:
    """기준본 점검 → {"mismatch": 조합 결과가 엑셀과 다른 것(없어야 함), "duplicates": 식별 번호·이름·코드가 겹치는 것}.
    겹침은 원본 엑셀에 있던 것으로, 1.0 에서는 그대로 두고 개정(1.1) 때 고친다."""
    book = book or load()
    mismatch, duplicates, seen = [], [], {"knmip_id": {}, "name": {}, "code": {}}
    for e in book["entries"]:
        try:
            name, code = compose(e["picks"], book)
        except ValueError as exc:
            mismatch.append(f"{e['knmip_id']}: {exc}")
            continue
        # 1.0 은 엑셀이 만든 값, 그 뒤 판본은 공개할 때 굳혀 둔 값과 견준다
        want_name, want_code = e.get("name", e.get("excel_name")), e.get("code", e.get("excel_code"))
        if name != want_name:
            mismatch.append(f"{e['knmip_id']}: 이름이 적힌 값과 다름 — {name!r} / {want_name!r}")
        if code != want_code:
            mismatch.append(f"{e['knmip_id']}: 코드가 적힌 값과 다름 — {code!r} / {want_code!r}")
        retired = (e.get("status") or "active") == "retired"      # 폐기 항목은 이름·코드 겹침에서 뺀다(번호는 계속 고유)
        for k, v in (("knmip_id", e["knmip_id"]), ("name", name), ("code", code)):
            if retired and k != "knmip_id":
                continue
            if v in seen[k]:
                duplicates.append(f"{k}: {v!r} — {seen[k][v]} · {e['knmip_id']}")
            seen[k].setdefault(v, e["knmip_id"])
    for sheet, items in book["attributes"].items():
        ids: dict[str, str] = {}
        for it in items:
            if it["id"] in ids and it["id"] not in ("uuuu", "nnnn", "uuu", "nnn", "xxx", "uu", "nn", "u", "n", "x", "s", "sss"):
                duplicates.append(f"속성 번호({sheet}): {it['id']!r} — {ids[it['id']]} · {it['name']}")
            ids.setdefault(it["id"], it["name"])
    return {"mismatch": mismatch, "duplicates": duplicates}


# ── 개정 관리 ─────────────────────────────────────────────────────────────────────────────
# 원칙: ① 공개한 판본 파일은 고치지 않는다 ② 식별 번호(KNMIPID)는 다시 쓰지 않고, 항목은 지우지 않고 폐기(retire)한다
#       ③ 모든 변경은 변경 목록에 사유와 함께 적고, 릴리스 노트는 그 목록에서 만든다.
# 변경 종류(op):
#   rename_attribute  속성 값의 표기를 고침(ID 는 그대로) — sheet, old, new
#   add_attribute     속성 값을 추가 — sheet, item{name, id, …}
#   set_pick          한 항목의 속성 선택을 바꿈 — knmip_id, [where], pick, value
#   new_id            식별 번호가 겹친 항목에 새 번호를 줌 — knmip_id, where, new_id
#   add_entry         항목 추가 — entry{knmip_id, picks, edi, …}
#   retire            항목 폐기 — knmip_id, [replaced_by]
#   reid_attribute    속성 값의 번호를 바꿈(번호가 겹칠 때) — sheet, name, new_id
#   set_edi           항목의 보험 EDI 대응을 고침(이름·코드는 그대로) — knmip_id, value. "/" = 이 중 하나, "+" = 함께 청구
#   rule_trim_names   이름 앞뒤 공백을 지우는 규칙을 켬(그 판본부터)
def load_changes(version: str) -> dict:
    with resources.files("knmip").joinpath(f"data/knmip_changes_v{version}.json").open(encoding="utf-8") as f:
        return json.load(f)


def _find(book: dict, knmip_id: str, where: dict | None) -> dict:
    hits = [e for e in book["entries"] if e["knmip_id"] == knmip_id
            and all(e["picks"].get(k) == v for k, v in (where or {}).items())]
    if len(hits) != 1:
        raise ValueError(f"{knmip_id} {where or ''}: 항목이 {len(hits)}개 — 정확히 하나여야 함")
    return hits[0]


def apply(base: dict, change: dict) -> tuple[dict, list[dict]]:
    """앞 판본 + 변경 목록 → (새 판본, 항목별 달라진 점). base 는 건드리지 않는다."""
    if change["based_on"] != base["version"]:
        raise ValueError(f"변경 목록은 {change['based_on']} 기준인데 받은 판본은 {base['version']}")
    old_ids = base.get("_ids") or load(base["version"])["_ids"]
    old_book = {**base, "_ids": old_ids}
    book = json.loads(json.dumps({k: v for k, v in base.items() if k != "_ids"}))
    before = {id(e): (o["knmip_id"], *compose(o["picks"], old_book)) for e, o in zip(book["entries"], base["entries"])}
    before_edi = {id(e): o.get("edi") for e, o in zip(book["entries"], base["entries"])}
    reasons: dict[int, list] = {}
    used = {e["knmip_id"] for e in book["entries"]}
    date = change["date"]
    trim_reason = None
    for c in change["changes"]:
        op = c["op"]
        if op == "rename_attribute":
            items = [it for it in book["attributes"][c["sheet"]] if it["name"] == c["old"]]
            if len(items) != 1:
                raise ValueError(f"{c['sheet']} 표에 {c['old']!r} 이(가) {len(items)}개")
            items[0]["name"] = c["new"]
            kinds = [k for k, v in SHEET.items() if v == c["sheet"]]
            for e in book["entries"]:
                for key, val in e["picks"].items():
                    if key.split(".")[-1] in kinds and val == c["old"]:
                        e["picks"][key] = c["new"]
                        reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "reid_attribute":
            items = [it for it in book["attributes"][c["sheet"]] if it["name"] == c["name"]]
            if len(items) != 1:
                raise ValueError(f"{c['sheet']} 표에 {c['name']!r} 이(가) {len(items)}개")
            if any(it["id"] == c["new_id"] for it in book["attributes"][c["sheet"]]):
                raise ValueError(f"{c['sheet']} 표에 이미 있는 번호: {c['new_id']}")
            items[0]["id"] = c["new_id"]
            kinds = [k for k, v in SHEET.items() if v == c["sheet"]]
            for e in book["entries"]:
                if any(key.split(".")[-1] in kinds and val == c["name"] for key, val in e["picks"].items()):
                    reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "set_edi":
            e = _find(book, c["knmip_id"], c.get("where"))
            e["edi"] = c["value"]
            reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "rule_trim_names":
            book.setdefault("rules", {})["trim_names"] = True
            trim_reason = c["reason"]
        elif op == "add_attribute":
            if any(it["id"] == c["item"]["id"] or it["name"].casefold() == c["item"]["name"].casefold()
                   for it in book["attributes"][c["sheet"]]):
                raise ValueError(f"{c['sheet']} 표에 이미 있는 이름·ID: {c['item']}")
            if c["sheet"] == "Radiopharmaceuticals" and c["item"]["id"][2:].isdigit() and int(c["item"]["id"][2:]) >= 90:
                raise ValueError(f"의약품 번호 90~99 는 병원의 임시 번호 전용: {c['item']['id']}")
            book["attributes"][c["sheet"]].append(c["item"])
        elif op == "set_pick":
            e = _find(book, c["knmip_id"], c.get("where"))
            e["picks"][c["pick"]] = c["value"]
            reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "new_id":
            e = _find(book, c["knmip_id"], c["where"])
            if c["new_id"] in used:
                raise ValueError(f"식별 번호 {c['new_id']} 는 이미 쓰였음(다시 쓰지 않는다)")
            used.add(c["new_id"])
            e["knmip_id"] = c["new_id"]
            reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "add_entry":
            if c["entry"]["knmip_id"] in used:
                raise ValueError(f"식별 번호 {c['entry']['knmip_id']} 는 이미 쓰였음")
            used.add(c["entry"]["knmip_id"])
            e = {"edi": None, "ksnm_statistics_name": None, "ksnm_statistics_order": None, "exams_2019": None,
                 "last_update_date": None, "last_update_reason": None, "expire_date": None, "expire_reason": None,
                 "replaced_by": None, **c["entry"], "status": "active", "first_release_date": date,
                 "approved_date": c.get("approved_on")}          # 관리자가 승인한 날(이사회 승인은 판본의 board)
            book["entries"].append(e)
            before[id(e)] = (None, None, None)
            reasons.setdefault(id(e), []).append(c["reason"])
        elif op == "retire":
            e = _find(book, c["knmip_id"], c.get("where"))
            e.update(status="retired", expire_date=date, expire_reason=c["reason"], replaced_by=c.get("replaced_by"))
            reasons.setdefault(id(e), []).append(c["reason"])
        else:
            raise ValueError(f"모르는 변경 종류: {op}")
    book.update(version=change["version"], released=date, status=change["status"], based_on=base["version"])
    if change.get("board"):                          # 이사회 승인은 판본 단위 — 날짜·회의 이름
        book["board"] = change["board"]
        book["approved"] = f"대한핵의학회 {change['board']['meeting']}({change['board']['date']})"
    book.pop("source", None)
    book["_ids"] = {}
    for sheet, items in book["attributes"].items():
        for it in items:
            book["_ids"].setdefault(sheet, {}).setdefault(it["name"].casefold(), it["id"])
    diffs = []
    for e in book["entries"]:
        name, code = compose(e["picks"], book)
        if trim_reason and before[id(e)][1] is not None and before[id(e)][1] != before[id(e)][1].strip():
            reasons.setdefault(id(e), []).append(trim_reason)
        e.pop("excel_name", None), e.pop("excel_code", None)
        e["name"], e["code"] = name, code
        was = before[id(e)]
        now = (e["knmip_id"], name, code)
        edi_changed = before_edi.get(id(e)) != e.get("edi")
        if id(e) in reasons and (was != now or e["status"] == "retired" or edi_changed):
            if e["status"] != "retired" and was[0] is not None:
                e["last_update_date"], e["last_update_reason"] = date, " / ".join(dict.fromkeys(reasons[id(e)]))
            diffs.append({"knmip_id": e["knmip_id"], "was": was, "now": now, "status": e["status"],
                          "new": was[0] is None, "reasons": list(dict.fromkeys(reasons[id(e)])),
                          "edi": (before_edi.get(id(e)), e.get("edi")) if edi_changed else None})
    del book["_ids"]
    return book, diffs


def release_notes(change: dict, diffs: list[dict]) -> str:
    """한 판본의 릴리스 노트(마크다운) — 변경 목록과 항목별 달라진 점에서 만든다."""
    out = [f"## {change['version']} — {change['date']} ({change['status']})", "", change["summary"], ""]
    if change.get("board"):
        out += [f"이사회 승인: 대한핵의학회 {change['board']['meeting']} ({change['board']['date']})", ""]
    by_reason: dict[str, list] = {}
    for d in diffs:
        by_reason.setdefault(d["reasons"][0], []).append(d)
    attr = [c for c in change["changes"] if c["op"] in ("rename_attribute", "add_attribute", "reid_attribute")]
    if attr:
        out += ["### 속성 표", ""]
        for c in attr:
            out.append(f"- {c['sheet']}: `{c['old']}` → `{c['new']}` — {c['reason']}" if c["op"] == "rename_attribute"
                       else f"- {c['sheet']}: `{c['name']}` 번호 → `{c['new_id']}` — {c['reason']}" if c["op"] == "reid_attribute"
                       else f"- {c['sheet']}: `{c['item']['name']}` ({c['item']['id']}) 추가 — {c['reason']}")
        out.append("")
    out += ["### 검사명칭", ""]
    for reason, ds in by_reason.items():
        out.append(f"**{reason}** — {len(ds)}개")
        out.append("")
        for d in ds:
            (wi, wn, wc), (ni, nn, nc) = d["was"], d["now"]
            if d["new"]:
                out.append(f"- `{ni}` 신설: {nn}")
            elif d["status"] == "retired":
                out.append(f"- `{ni}` 폐기: {nn}")
            else:
                bits = ([f"번호 `{wi}` → `{ni}`"] if wi != ni else []) + ([f"{wn} → {nn}"] if wn != nn else [nn]) \
                    + ([f"코드 `{wc}` → `{nc}`"] if wc != nc else []) \
                    + ([f"EDI `{d['edi'][0]}` → `{d['edi'][1]}`"] if d.get("edi") else [])
                out.append(f"- `{ni}`: " + " · ".join(bits))
        out.append("")
    if change.get("open_issues"):
        out += ["### 이번에 고치지 않은 것 (확인 필요)", ""] + [f"- {x}" for x in change["open_issues"]] + [""]
    return "\n".join(out)
