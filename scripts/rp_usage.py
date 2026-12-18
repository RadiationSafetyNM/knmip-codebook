"""방사성의약품 사용량(청구 수량·금액) — 심평원 의약품사용정보 API, 주성분코드 × 진료년월, 전국.

기능: msupUserInfoService1.2/getCmpnSickList1.2 (성분별 상병별 사용량). 지역 조건이 없어 한 번 호출로 그 달의
전국 값이 상병(3단 상병기호) × 보험자구분(4 건강보험, 5 의료급여, 7 보훈) 줄로 온다. 줄을 모두 더하면 전국 합계.
지역별·종별 기능(getCmpnAreaList·getCmpnClList)은 시도·시군구 코드를 둘 다 넣어야 값이 나와 전국 합계에 못 쓴다.

조회 조건(포털 명세 15047819): diagYm(진료년월) · gnlNmCd(주성분코드 9자리 — 부분 일치 안 됨) ·
insupTp(0 전체) · cpmdPrscTp(01 조제 기준, 02 처방 기준 — 방사성의약품은 값이 같았다).

주성분코드는 stats/rp_druglist_by_year.json 의 성분표에서 쓰임(use)으로 고른다. 조회 기간은 그 코드가
급여목록에 실린 첫 해 −1 ~ 마지막 해 +1 (목록이 해마다 1월 1일 한 장이라 앞뒤로 한 해씩 넓힌다).

  uv run python scripts/rp_usage.py --use 치료              # 받기(이어 받기) + 집계
  uv run python scripts/rp_usage.py --codes 368613ACH --from 200901 --to 201912
  uv run python scripts/rp_usage.py --no-fetch              # 받아 둔 것으로 집계만

받은 응답은 data/nmstat/msup/sick_<주성분코드>.json 에 달마다 쌓는다(git 제외). 0건은 한 번 더 물어 확인한다
(서버가 바쁠 때 오류 대신 0건을 줄 수 있는지 알 수 없어서). 하루 호출 한도에 걸리면 멈추고, 다시 돌리면 이어 받는다.
출력: stats/rp_usage.json
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data/nmstat/msup"
LIST = ROOT / "stats/rp_druglist_by_year.json"
OUT = ROOT / "stats/rp_usage.json"
URL = "https://apis.data.go.kr/B551182/msupUserInfoService1.2/getCmpnSickList1.2"
FIRST_YM = "200701"          # 이보다 앞은 묻지 않는다(자료가 어디서 시작하는지는 받아 보고 정한다)


class Quota(Exception):
    pass


def key() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("DATA_GO_KR_KEY"):
            return urllib.parse.unquote(line.split("=", 1)[1].strip().strip('"'))
    raise SystemExit(".env 에 DATA_GO_KR_KEY 가 없다")


def ask(k: str, code: str, ym: str, page: int = 1) -> tuple[int, list[dict]]:
    q = urllib.parse.urlencode({"serviceKey": k, "numOfRows": 100, "pageNo": page, "_type": "json",
                                "diagYm": ym, "gnlNmCd": code, "insupTp": "0", "cpmdPrscTp": "01"})
    last = ""
    for wait in (0, 4, 8, 15, 30):
        time.sleep(wait)
        try:
            t = urllib.request.urlopen(f"{URL}?{q}", timeout=40).read().decode()
        except Exception as e:                       # 연결 오류
            last = str(e)
            continue
        if "LIMITED_NUMBER" in t or "SERVICE_REQUESTS_EXCEEDS" in t:
            raise Quota(t[:200])
        try:
            r = json.loads(t)["response"]
        except Exception:
            last = t[:200]
            continue
        if str(r["header"].get("resultCode")) not in ("0", "00"):   # 99: 서버 자원 부족 — 다시
            last = str(r["header"])[:200]
            continue
        body = r["body"]
        items = body.get("items") or {}
        it = items.get("item", []) if isinstance(items, dict) else []
        return int(body.get("totalCount") or 0), [it] if isinstance(it, dict) else it
    raise RuntimeError(f"{code} {ym}: {last}")


def month(k: str, code: str, ym: str) -> dict:
    total, rows = ask(k, code, ym)
    checked = False
    if total == 0:
        time.sleep(3)
        total, rows = ask(k, code, ym)
        checked = True
    page = 1
    while len(rows) < total:
        page += 1
        rows += ask(k, code, ym, page)[1]
    return {"fetched": date.today().isoformat(), "total": total, "zero_checked": checked,
            "rows": [{"sick": r.get("st3SickSym"), "sick_nm": r.get("st3SickSymNm"), "ins": r.get("insupTpCd"),
                      "qty": r.get("totUseQty"), "amt": r.get("msupUseAmt")} for r in rows]}


def months(a: str, b: str) -> list[str]:
    out, y, m = [], int(a[:4]), int(a[4:])
    while f"{y}{m:02d}" <= b:
        out.append(f"{y}{m:02d}")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--use", default="치료")
    ap.add_argument("--codes", nargs="*")
    ap.add_argument("--from", dest="a")
    ap.add_argument("--to", dest="b")
    ap.add_argument("--max-calls", type=int, default=800)
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--pause", type=float, default=1.2)
    o = ap.parse_args()

    table = json.loads(LIST.read_text())["ingredients"]
    codes = o.codes or [c for c, v in table.items() if v["use"] == o.use]
    last_ym = f"{date.today().year}{date.today().month:02d}"
    CACHE.mkdir(parents=True, exist_ok=True)
    calls, stopped = 0, None
    for code in codes:
        f = CACHE / f"sick_{code}.json"
        got = json.loads(f.read_text()) if f.exists() else {}
        y0, y1 = (table[code]["years"] if code in table else ["2008", str(date.today().year)])
        a = o.a or max(FIRST_YM, f"{int(y0) - 1}01")
        b = o.b or min(last_ym, f"{int(y1) + 1}12")
        todo = [ym for ym in months(a, b) if ym not in got]
        if o.no_fetch or stopped or not todo:
            continue
        k = key()
        for ym in todo:
            if calls >= o.max_calls:
                stopped = f"호출 {calls}번에서 멈춤(--max-calls)"
                break
            try:
                got[ym] = month(k, code, ym)
            except Quota as e:
                stopped = f"하루 한도: {e}"
                break
            except RuntimeError as e:
                print("  건너뜀", e)
                continue
            calls += 2 if got[ym]["zero_checked"] else 1
            time.sleep(o.pause)
        f.write_text(json.dumps(dict(sorted(got.items())), ensure_ascii=False, indent=0) + "\n")
        n = sum(1 for v in got.values() if v["total"])
        print(f"{code} {table.get(code, {}).get('name', '')[:44]}: 받은 달 {len(got)} · 값 있는 달 {n}")

    out = {}
    for f in sorted(CACHE.glob("sick_*.json")):
        code = f.stem[5:]
        got = json.loads(f.read_text())
        years: dict[str, dict] = {}
        for ym, v in got.items():
            y = years.setdefault(ym[:4], {"qty": 0, "amt": 0, "months_asked": 0, "months_with_data": 0, "by_ins": {}, "by_sick": {}})
            y["months_asked"] += 1
            y["months_with_data"] += bool(v["total"])
            for r in v["rows"]:
                y["qty"] += r["qty"] or 0
                y["amt"] += r["amt"] or 0
                y["by_ins"][str(r["ins"])] = y["by_ins"].get(str(r["ins"]), 0) + (r["qty"] or 0)
                y["by_sick"][r["sick"]] = y["by_sick"].get(r["sick"], 0) + (r["qty"] or 0)
        for y in years.values():
            y["by_sick"] = dict(sorted(y["by_sick"].items(), key=lambda x: -x[1])[:5])
        vals = [ym for ym, v in got.items() if v["total"]]
        t = table.get(code, {})
        out[code] = {"name": t.get("name"), "use": t.get("use"), "listed": t.get("years"),
                     "asked": [min(got), max(got)] if got else None, "data": [min(vals), max(vals)] if vals else None, "years": years}
    OUT.write_text(json.dumps({
        "source": "건강보험심사평가원 의약품사용정보조회서비스 getCmpnSickList1.2 (공공데이터포털 15047819) — 주성분코드 × 진료년월, 전국, 상병·보험자구분 줄의 합",
        "note": "qty = 총사용량(totUseQty, 급여목록의 단위 수), amt = 금액(msupUseAmt, 원). months_with_data 가 12 보다 작으면 그 해는 일부만 있다",
        "made": date.today().isoformat(), "stopped": stopped, "codes": out,
    }, ensure_ascii=False, indent=1) + "\n")
    print("→", OUT.relative_to(ROOT), "· 호출", calls, "·", stopped or "끝")


if __name__ == "__main__":
    main()
