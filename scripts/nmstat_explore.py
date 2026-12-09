"""1단계 자료 확인: 심평원 수가 목록(코드 앞부분 검색)으로 핵의학 코드 전체를 받고, 5자리 기본 코드마다 진료행위 통계를 불러 본다.

쓰는 법: uv run python scripts/nmstat_explore.py [--years 2019 2023 2024]
인증키 = 환경 변수 DATA_GO_KR_KEY (.env). 결과 = data/nmstat/ (원자료 JSON) — 공개 정부 자료라 개인정보 없음.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "nmstat"
BASE = "http://apis.data.go.kr/B551182"
PREFIXES = ["HC", "HK", "HX", "HY"]


def key() -> str:
    k = os.environ.get("DATA_GO_KR_KEY")
    if not k and (ROOT / ".env").exists():
        for ln in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            if ln.startswith("DATA_GO_KR_KEY="):
                k = ln.split("=", 1)[1].strip()
    if not k:
        raise SystemExit("DATA_GO_KR_KEY 가 없습니다(.env)")
    return k


def call(path: str, **params) -> tuple[int, list[dict]]:
    q = urllib.parse.urlencode({"serviceKey": key(), **params})
    with urllib.request.urlopen(f"{BASE}/{path}?{q}", timeout=60) as r:
        t = r.read().decode("utf-8")
    err = re.search(r"<(?:errMsg|returnAuthMsg)>([^<]*)", t)
    if err and "NORMAL" not in err.group(1):
        raise RuntimeError(err.group(1))
    # 정상 응답 머리(resultCode 00)가 없으면 실패로 본다 — 부하 때 오는 엉뚱한 응답을 "자료 없음"으로 읽으면
    # 수집이 빈 값을 쌓고, 연도 단위 덮어쓰기에서 멀쩡한 줄이 지워진다.
    if not re.search(r"<resultCode>0+</resultCode>", t):
        raise RuntimeError("정상 응답이 아님: " + re.sub(r"\s+", " ", t[:160]))
    total = int((re.search(r"<totalCount>(\d+)", t) or [0, 0])[1])
    items = [dict(re.findall(r"<(\w+)>([^<]*)</\1>", it)) for it in re.findall(r"<item>(.*?)</item>", t, re.S)]
    return total, items


def fee_list(prefix: str) -> list[dict]:
    rows, page = [], 1
    while True:
        total, items = call("mdfeeCrtrInfoService/getDiagnossMdfeeList", pageNo=page, numOfRows=500, mdfeeCd=prefix)
        rows += items
        if len(rows) >= total or not items:
            return rows
        page += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", default=["2019", "2023", "2024"])
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    fees = []
    for p in PREFIXES:
        rows = fee_list(p)
        print(f"수가 {p}: {len(rows)}줄")
        fees += rows
    (OUT / "fees.json").write_text(json.dumps(fees, ensure_ascii=False, indent=1), encoding="utf-8")
    base: dict[str, dict] = {}
    for r in fees:
        c = r.get("mdfeeCd", "")
        b = c[:5]
        e = base.setdefault(b, {"st5Cd": b, "names": set(), "div": set(), "codes": set(), "pay": set()})
        e["names"].add(r.get("korNm", "").split("/")[0]); e["div"].add(r.get("mdfeeDivNo", "")); e["codes"].add(c)
        e["pay"].add(r.get("payTpCd", ""))
    print(f"5자리 기본 코드 {len(base)}개")
    stats = {}
    for i, b in enumerate(sorted(base)):
        for y in a.years:
            try:
                total, items = call("mdlrtActionInfoService/getMdlrtActionByClassesStats", pageNo=1, numOfRows=10,
                                    year=y, stdType="1", st5Cd=b)
            except Exception as exc:
                items = [{"error": str(exc)}]
            stats[f"{b}|{y}"] = items
            time.sleep(0.05)
        if i % 25 == 0:
            print(f"  통계 {i}/{len(base)}")
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = [{"st5Cd": b, "name": sorted(e["names"])[0] if e["names"] else "", "div": sorted(e["div"]),
                "n_codes": len(e["codes"]), "pay": sorted(e["pay"])} for b, e in sorted(base.items())]
    (OUT / "base_codes.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("저장:", OUT)


if __name__ == "__main__":
    main()
