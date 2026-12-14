"""요양급여비용 책자에서 핵의학 체외검사·기능검사의 코드와 점수를 판마다 뽑는다.

영상·치료(scripts/nm_fee_history.py)와 달리 별도 절이 아니라 「제2장 검사료」에 흩어져 있다.
  - 체외검사: 검체검사 항목에 붙은 주 「핵의학적 방법으로 검사한 경우에는 N점을 산정한다」 옆의 코드.
              2017년까지 C7xxx 등, 2018년부터 D 계열. 주가 없는 항목은 방법을 가릴 수 없어 뽑지 않는다.
  - 기능검사: 「제3절 기능 검사료」의 [핵의학 기능 검사] 묶음(E74xx, EX91x).

입력: data/nmstat/fee_books/txt/<YYYY-MM>.txt (pdftotext -layout)
출력: stats/nm_lab_history.json
실행: uv run python scripts/nm_lab_history.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / "data" / "nmstat" / "fee_books" / "txt"
OUT = ROOT / "stats" / "nm_lab_history.json"

CODE = r"[A-Z][A-Z0-9]\d{3}"
ROW = re.compile(r"^\s*(?:([가-힣]{1,2})\s?-\s?(\d{2,4}(?:-\d+)?)\s+)?(" + CODE + r")(?=\s|\*|$)\*?\s*(.*?)\s*$")
HEAD = re.compile(r"^\s*([가-힣]{1,2})\s?-\s?(\d{2,4}(?:-\d+)?)\s+(\S.*?)\s*$")
PTS = re.compile(r"\s+(\d{1,3}(?:,\d{3})*\.\d{2})\s*[†‡*]*\s*$")
NUM = r"(\d{1,3}(?:,\d{3})*\.\d{2})"
NOTE = re.compile(r"핵의학적방법으?로(?:검사한|하는)경우?(?:\d\))?에는.*?" + NUM + "점?")
SOLID = re.compile(r"고형조직을이용하여핵의학적방법으?로검사한(?:" + CODE + r")?(?:\d\))?경우?(?:\d\))?에는" + NUM)
ONLY = re.compile(r"^\s*(" + CODE + r")\s*$")
RANGE_END = re.compile(r"^\s*-\s*(" + CODE + r")(?=\s|$)")
FUNC_HEAD = re.compile(r"^\s*\[핵의학\s*기능\s*검사\]")
ANY_HEAD = re.compile(r"^\s*\[[^\]]+\]\s*$")


def ds(s):
    return re.sub(r"\s+", "", s)


def num(s):
    return float(s.replace(",", ""))


def parent_of(L, i, code):
    """주가 붙은 본 항목(코드·이름·점수)과 분류번호를 위로 올라가며 찾는다."""
    par = div = head = None
    for j in range(i - 1, max(i - 60, 0), -1):
        pj = ROW.match(L[j])
        if (pj and par is None and "핵의학적" not in L[j] and pj.group(4)
                and not re.match(r"\s*(주\s*[:：]|\d\.)", pj.group(4)) and pj.group(3) != code):
            pm = PTS.search(L[j])
            par = (pj.group(3), PTS.sub("", pj.group(4)).strip(), num(pm.group(1)) if pm else None)
            if pj.group(1):
                div = pj.group(1) + pj.group(2)
        h = HEAD.match(L[j])
        if h and div is None and not ROW.match(L[j]):
            div, head = h.group(1) + h.group(2), PTS.sub("", h.group(3)).strip()
        if par and div:
            break
    return par, div, head


def invitro(L, end):
    rows, left = [], []
    for i, line in enumerate(L[:end]):
        d = ds(line)
        if "핵의학적방" not in d or "제외" in d or "분류항목" in d or "이용하여" in d:
            continue
        w = ds(" ".join(L[i:i + 6]))
        kind = pts = None
        if "경우에도소정점수" in w[:80]:
            continue                      # 방법과 무관하게 같은 코드 — 가릴 수 없다
        if re.search(r"핵의학적방법으?로검사한경우에산정한다", w[:60]):
            kind = "핵의학 전용"
        elif re.search(r"핵의학적방법으로가,", w[:40]):
            kind = "주"                    # 점수가 항목마다 달라 한 값으로 적히지 않은 묶음
        else:
            m = NOTE.search(w[:220])
            if m:
                kind, pts = "주", num(m.group(1))
        if not kind:
            left.append((i + 1, line.strip()[:90]))
            continue
        code = None
        r = ROW.match(line)
        if kind == "주":
            if r:
                code = r.group(3)
            else:                          # 글자 층이 흐트러진 판: 코드가 이웃 줄에 혼자 있다
                for j in (i - 1, i + 1, i - 2, i + 2):
                    o = ONLY.match(L[j]) if 0 <= j < len(L) else None
                    if o:
                        code = o.group(1)
                        break
        par, div, head = parent_of(L, i, code)
        if kind == "핵의학 전용" and par:
            code, pts = par[0], par[2]
        if not code:
            left.append((i + 1, "코드 없음: " + line.strip()[:70]))
            continue
        base = {"parent": par[0] if par else None, "name": par[1] if par else None, "div": div, "head": head}
        codes = [code]
        for j in range(i + 1, min(i + 6, len(L))):      # CY701 -CY709 처럼 범위로 적힌 코드
            e = RANGE_END.match(L[j])
            if e and e.group(1)[:2] == code[:2]:
                codes = [f"{code[:2]}{n:03d}" for n in range(int(code[2:]), int(e.group(1)[2:]) + 1)]
                break
            if ROW.match(L[j]) and "핵의학적" in L[j]:
                break
        for c in codes:
            rows.append({"code": c, "kind": kind, "points": pts if len(codes) == 1 else None, **base})
        s = SOLID.search(w)                             # 고형조직 + 핵의학: 같은 주 안의 둘째 코드
        if s:
            for j in range(i + 1, min(i + 4, len(L))):
                o = ROW.match(L[j])
                if o and o.group(3) != code:
                    rows.append({"code": o.group(3), "kind": "주", "points": num(s.group(1)), **base,
                                 "name": (base["name"] or "") + " — 고형조직"})
                    break
    return rows, left


def functional(L, start):
    rows, div, head = [], None, None
    for line in L[start + 1:]:
        if ANY_HEAD.match(line) or re.match(r"\s*제\d+절", line):
            break
        r = ROW.match(line)
        h = HEAD.match(line)
        if h and not r:
            div, head = h.group(1) + h.group(2), PTS.sub("", h.group(3)).strip()
            continue
        if not r:
            continue
        if r.group(1):
            div, head = r.group(1) + r.group(2), None
        pm = PTS.search(line)
        rows.append({"code": r.group(3), "kind": "본 항목", "points": num(pm.group(1)) if pm else None,
                     "parent": None, "name": PTS.sub("", r.group(4)).strip(), "div": div, "head": head})
    return rows


def main():
    editions, problems = {}, {}
    for f in sorted(TXT.glob("*.txt")):
        text = f.read_text()
        if len(text) < 200_000:            # 스캔본(글자 층 없음)
            continue
        L = text.replace("\f", "\n").split("\n")
        fh = next((i for i, l in enumerate(L) if FUNC_HEAD.match(l)), None)
        iv, left = invitro(L, fh if fh is not None else len(L))
        fn = functional(L, fh) if fh is not None else []
        for r in iv:
            r["section"] = "체외검사"
        for r in fn:
            r["section"] = "기능검사"
        editions[f.stem] = iv + fn
        if left:
            problems[f.stem] = left
    codes = {}
    clean_last = sorted(editions, key=lambda e: (e[:4] in ("2017", "2018", "2019"), e))  # 깨끗한 판이 나중에 덮어쓴다
    for ed in reversed(clean_last):
        for r in editions[ed]:
            codes[r["code"]] = {k: r[k] for k in ("section", "kind", "div", "head", "name", "parent")}
    for c, v in codes.items():
        eds = [e for e in sorted(editions) if any(r["code"] == c for r in editions[e])]
        v["first"], v["last"] = eds[0], eds[-1]
        v["editions"] = len(eds)
    out = {
        "note": "핵의학 체외검사(주 「핵의학적 방법으로 검사한 경우」의 코드)와 기능검사([핵의학 기능 검사] 묶음). "
                "first·last 는 책자 판 기준이며 시행일이 아니다. 2017-01~2019-03 판은 글자 층이 흐트러져 일부 줄을 못 읽는다(unread).",
        "count": len(codes),
        "unread": {e: len(v) for e, v in problems.items()},
        "codes": dict(sorted(codes.items())),
        "editions": editions,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    for e in sorted(editions):
        n = lambda s: len({r["code"] for r in editions[e] if r["section"] == s})
        print(e, "체외", n("체외검사"), "기능", n("기능검사"), "못 읽음", len(problems.get(e, [])))
    print("코드", len(codes))


if __name__ == "__main__":
    main()
