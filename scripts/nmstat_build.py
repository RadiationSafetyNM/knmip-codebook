"""2단계 가공·올리기: 받아 둔 심평원 통계(data/nmstat/counts.json)를 검사군·표준명칭과 이어 DB(회원 전용 표)에 올린다.

쓰는 법: uv run python scripts/nmstat_build.py [--dry-run]
- 코드 분류 = stats/hira_nm_codes.json, 표준명칭 대응 = 코드북 최신 판본의 EDI 칸("/" = 이 중 하나, "+" = 함께 청구).
- 검사군은 심평원 수가 이름의 낱말로 정한다(아래 GROUPS — 위에서부터 처음 맞는 것).
- 올리기 두 가지
  · 관리자 PC(전부 다시): KNMIP_SUPABASE_URL · KNMIP_SUPABASE_SECRET_KEY — 표를 비우고 전부 넣는다.
  · 예약 실행(--load): KNMIP_SUPABASE_URL · KNMIP_PUBLISHABLE_KEY · NMSTAT_UPLOAD_TOKEN — 서버 키 없이 전용 함수
    nmstat_load 로, 받아 온 연도만 덮어쓴다(과거 연도는 그대로).
- --dry-run 이면 요약만.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import knmip

ROOT = Path(__file__).resolve().parent.parent
GROUPS = [
    ("PET", r"양전자"),
    ("골밀도", r"골밀도"),
    ("심장", r"심근|심장|심혈|일회통과|게이트심장"),
    ("폐", r"폐"),
    ("뇌·신경", r"뇌|척수|FP-CIT"),
    ("갑상선·내분비", r"갑상선|부신|TSH|T3|I131|I-131"),
    ("혈관", r"정맥촬영|동맥촬영|레이노드"),
    ("뼈·골수", r"골스캔|뼈|골수|관절"),
    ("비뇨생식", r"신장|방광|음낭|고환|요관|이뇨제|캅토프릴|신혈"),
    ("소화기", r"간|담도|담낭|위장|위음식물|식도|장내|소장|대장|비장|췌장|침샘|타액|메켈|게실|단백소실|위식도"),
    ("종양·염증·림프", r"종양|염증|갈륨|백혈구|림프|전신혈액|혈액풀|감시"),
]


# 핵의학 치료(분류 번호 다407 — 방사선치료 장 안): 개봉선원치료 = 투여 방법 단위(경구 HD071 ≈ I-131, 정맥 HD072 = MIBG·Lu-177·Ra-223 등 묶음,
# 기타 HD073 = Y-90 등). 체내섭취평가(다407-1, HD074~076)는 치료 뒤 촬영이라 "치료 후 영상"으로 따로 둔다(같은 환자를 치료와 겹쳐 세지 않게).
THERAPY = {"HD071", "HD072", "HD073"}


def group_of(name: str) -> str:
    return next((g for g, rx in GROUPS if re.search(rx, name)), "기타")


def knmip_links() -> dict[str, list[str]]:
    """5자리 코드 → 그 코드를 EDI 로 갖는 표준명칭 번호들(최신 판본, 폐기 항목 제외)."""
    book = knmip.load(knmip.VERSIONS[-1])
    out: dict[str, list[str]] = defaultdict(list)
    for e in book["entries"]:
        if (e.get("status") or "active") == "retired" or not e.get("edi"):
            continue
        for c in re.split(r"[+/,\s]+", str(e["edi"])):
            c = c.strip()
            if re.fullmatch(r"H[A-Z]\d{3}\w*", c):
                out[c[:5]].append(e["knmip_id"])
    return out


def build() -> tuple[list[dict], list[list], dict]:
    codes = [c for c in json.loads((ROOT / "stats" / "hira_nm_codes.json").read_text())
             if c["category"] in ("핵의학 영상", "골밀도(따로)", "핵의학 치료")]
    counts = json.loads((ROOT / "data" / "nmstat" / "counts.json").read_text())
    links = knmip_links()
    code_rows = [{"st5_cd": c["st5Cd"], "name": c["name"], "div_no": c["div"], "category": c["category"],
                  "grp": group_of(c["name"]) if c["category"] == "핵의학 영상" else "골밀도" if c["category"] == "골밀도(따로)"
                         else "치료" if c["st5Cd"] in THERAPY else "치료 후 영상",
                  "in_codebook": bool(links.get(c["st5Cd"])), "knmip_ids": sorted(set(links.get(c["st5Cd"], [])))}
                 for c in codes]
    known = {c["st5_cd"] for c in code_rows}
    # PET 옛 코드(2019 수가 개편 전) → 지금 코드에 더한다(지금 코드가 부위별로 여러 약을 묶으므로 뜻이 같다)
    old = json.loads((ROOT / "stats" / "hira_nm_old_codes.json").read_text())
    to_new = {o["old"]: o["new"] for o in old["codes"]}
    num = lambda v: int(v) if v not in (None, "") else None
    acc: dict[tuple, list] = {}
    for key, items in counts.items():
        code, year = key.split("|")
        if code in to_new:
            if int(year) > old["until_year"]:
                continue
            code = to_new[code]
        if code not in known:
            continue
        for it in items:
            if "error" in it or it.get("totUseQty") in (None, "") and it.get("ptntCnt") in (None, ""):
                continue
            k = (code, int(year), it.get("diagCdNm", "?"))
            vals = [num(it.get("ptntCnt")), num(it.get("totUseQty")), num(it.get("diagAmt"))]
            if k in acc:   # 같은 해·종별에 지금 코드와 옛 코드가 함께 있으면 더한다(환자 수는 겹칠 수 있어 근사)
                acc[k] = [None if a is None and b is None else (a or 0) + (b or 0) for a, b in zip(acc[k], vals)]
            else:
                acc[k] = vals
    count_rows = [[c, y, t, *v] for (c, y, t), v in sorted(acc.items())]
    years = {y for _, y, _ in acc}
    meta = {"updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": "건강보험심사평가원 진료행위정보서비스·수가기준정보조회서비스(공공데이터포털) — 급여 청구 기준",
            "years": f"{min(years)}-{max(years)}" if years else "",
            "note": "골밀도는 모든 진료과 합계. 치료(HD071~073)는 투여 방법 단위 — 경구 HD071 ≈ I-131, 정맥 HD072 는 여러 약 묶음, 비급여(플루빅토 등) 없음, Y-90 등은 다른 과 시행 포함 가능. PET 2010~2019 는 2019년 수가 개편 전 옛 코드(HZ331~336 등 20개)를 지금 코드(HK010~060)에 더한 값 — 대응표 stats/hira_nm_old_codes.json. 2019 는 옛·새 코드 합산(환자 수는 겹칠 수 있음)."}
    return code_rows, count_rows, meta


def _call(method: str, path: str, body=None, prefer: str | None = None):
    url, key = os.environ["KNMIP_SUPABASE_URL"], os.environ["KNMIP_SUPABASE_SECRET_KEY"]
    req = urllib.request.Request(f"{url}/rest/v1/{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          **({"Prefer": prefer} if prefer else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def upload(code_rows, count_rows, meta) -> None:
    _call("DELETE", "nmstat_counts?year=gte.0")
    _call("POST", "nmstat_codes", code_rows, prefer="resolution=merge-duplicates")
    keys = ("st5_cd", "year", "inst_type", "patients", "uses", "amount_k")
    for i in range(0, len(count_rows), 1000):
        _call("POST", "nmstat_counts", [dict(zip(keys, r)) for r in count_rows[i:i + 1000]])
    _call("POST", "nmstat_meta", {"id": 1, **meta}, prefer="resolution=merge-duplicates")


def load(code_rows, count_rows, meta) -> dict:
    url, key, token = (os.environ["KNMIP_SUPABASE_URL"], os.environ["KNMIP_PUBLISHABLE_KEY"],
                       os.environ["NMSTAT_UPLOAD_TOKEN"])
    body = {"upload_token": token, "codes": code_rows, "counts": count_rows, "meta": meta}
    req = urllib.request.Request(f"{url}/rest/v1/rpc/nmstat_load", method="POST", data=json.dumps(body).encode(),
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--load", action="store_true", help="예약 실행용: 전용 함수로 받아 온 연도만 덮어쓰기")
    ap.add_argument("--summary", help="실행 기록(숫자만)을 이 JSON 파일에 쓴다")
    a = ap.parse_args()
    code_rows, count_rows, meta = build()
    by = defaultdict(int)
    for r in count_rows:
        if r[2] == "계" and r[1] == int(meta["years"][-4:] or 0):
            by[next(c["grp"] for c in code_rows if c["st5_cd"] == r[0])] += r[4] or 0
    print(f"코드 {len(code_rows)} · 통계 줄 {len(count_rows)} · 연도 {meta['years']}")
    print("마지막 연도 검사군별 시행 횟수:", dict(sorted(by.items(), key=lambda x: -x[1])))
    print("검사군 '기타':", [c["st5_cd"] + " " + c["name"] for c in code_rows if c["grp"] == "기타"])
    if a.summary:
        Path(a.summary).write_text(json.dumps({"run_at": meta["updated_at"], "codes": len(code_rows),
                                               "count_rows": len(count_rows), "years": meta["years"],
                                               "by_group_last_year": dict(sorted(by.items()))},
                                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.dry_run:
        return
    if a.load:
        print("DB 에 올렸습니다(받아 온 연도만):", load(code_rows, count_rows, meta))
    else:
        upload(code_rows, count_rows, meta)
        print("DB 에 올렸습니다(전부).")


if __name__ == "__main__":
    sys.exit(main())
