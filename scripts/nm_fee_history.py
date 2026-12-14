"""핵의학 진료행위 수가 이력 — 「건강보험요양급여비용」 연도별 책자(심평원 전자책 PDF)에서 뽑는다.

대상: 제3장 제3절 핵의학영상진단 및 골밀도검사료 전체 + 제4절의 다-407(개봉선원치료)·다-407-1(체내섭취평가).
책자마다 코드·분류번호·이름·상대가치점수를 읽고, 같은 책자의 "유형별 점수당 단가"(환산지수)도 읽는다.
금액 = 점수 × 점수당 단가(10원 미만 4사5입) 는 화면·분석에서 계산한다(여기서는 재료만 둔다).

  uv run python scripts/nm_fee_history.py
입력: data/nmstat/fee_books/txt/<YYYY-MM>.txt  (pdftotext -layout 로 만든 것, git 제외)
출력: stats/nm_fee_history.json
글자 층이 없는 스캔본(2009~2011년판)은 건너뛴다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / "data/nmstat/fee_books/txt"
OUT = ROOT / "stats/nm_fee_history.json"

DIV = r"(다|더)\s?-\s?(\d{3}(?:-\d+)?)"
CODE = r"([A-Z]{2}\d{3})"
PTS = r"(\d{1,3}(?:,\d{3})*\.\d{2})"
RE_ROW = re.compile(rf"^\s*(?:{DIV}\s+)?{CODE}(?=\s|\*|$|[가-하]\.)\s*\*?\s*(.*?)\s*$")
RE_HEAD = re.compile(rf"^\s*{DIV}\s+(\S.*?)\s*$")
RE_PTS_END = re.compile(rf"^(.*?)\s*{PTS}$")
RE_MARK = re.compile(r"^(?:([가-하])\.|\((\d+)\)|\(([가-하])\))\s*")
SEC_A = re.compile(r"^\s*제\s*3\s*절\s*핵의학\s*영상진단\s*및\s*골밀도\s*검사료\s*$")
SEC_B = re.compile(r"^\s*제\s*4\s*절\s*방사선\s*치료료\s*$")


def clean(s: str) -> str:
    s = re.sub(r"[-\U000f0000-\U000fffff]", "", s)
    s = re.sub(r"\((?:\d)\)(?=\(|\s|$)", "", s) if re.search(r"[가-힣A-Za-z]\(\d\)", s) else s
    return re.sub(r"\s+", " ", s).strip()


def unit_prices(lines: list[str]) -> dict[str, float]:
    """유형별 점수당 단가 표에서 병원(병원·종합병원 등)과 의원 값만 — 핵의학 행위가 청구되는 두 유형."""
    for i, ln in enumerate(lines):
        if "유형별" in ln and "점수당 단가" in ln:
            win = re.sub(r"\s+", " ", " ".join(lines[i + 1:i + 40]))
            out = {}
            for seg in re.split(r"[「｢]?\s*의료법", win):      # 값이 이름 줄 사이에 끼는 판이 있어 항목 단위로 자른다
                v = re.search(r"(\d{2,3}\.\d)\s*원", seg)
                if not v:
                    continue
                if "종합병원" in seg and "병원" not in out:
                    out["병원"] = float(v.group(1))
                elif "의료기관 중 의원" in seg and "의원" not in out:
                    out["의원"] = float(v.group(1))
            if out:
                return out
    return {}


def body(lines: list[str]) -> list[tuple[str, list[str]]]:
    """(구역 이름, 줄들). 목차의 같은 제목은 뒤에 점선·쪽수가 붙어 걸러진다."""
    a = [i for i, ln in enumerate(lines) if SEC_A.match(ln)]
    b = [i for i, ln in enumerate(lines) if SEC_B.match(ln)]
    if not a or not b:
        return []
    s = a[0]
    e = next(i for i in b if i > s)
    img = lines[s:e]
    rest = lines[e:e + 2500]
    t0 = next((i for i, ln in enumerate(rest) if re.match(r"^\s*다\s?-\s?407\s", ln)), None)
    tx = []
    if t0 is not None:
        t1 = next((i for i in range(t0 + 1, len(rest)) if re.match(r"^\s*다\s?-\s?40[89]\s", rest[i])), t0 + 60)
        tx = rest[t0:t1]
    return [("핵의학 영상", img), ("핵의학 치료", tx)]


SKIP = re.compile(r"^\s*(?:\(\d\))+\s*$|^\s*\*\s*$|^\s*\d{2,3}m?\s*$|분류번호\s+코\s*드|^\s*[－-]?\s*\d{2,4}\s*[－-]?\s*$"
                  r"|제\d부\s*제\d장|제1편\s*행위|INSID")


def is_note(name: str) -> bool:
    return not name or name[0] in "주：:" or bool(re.match(r"^\d+\.\s", name))


def parse(section: str, lines: list[str]) -> list[dict]:
    rows, div, title, sub = [], None, None, {}
    lines = [ln for ln in lines if ln.strip() and not SKIP.search(ln)]
    for k in range(1, len(lines)):                    # 2018년판: 'Z' 가 윗줄로 떨어져 'H 331' 로 남은 코드
        m2 = re.match(r"^(\s*)H (\d{3})(\s.*)$", lines[k])
        if m2 and re.fullmatch(r"\s*[A-Z]\s*", lines[k - 1]):
            lines[k] = f"{m2.group(1)}H{lines[k - 1].strip()}{m2.group(2)}{m2.group(3)}"
            lines[k - 1] = ""
    lines = [ln for ln in lines if ln.strip()]
    lines = [re.sub(r"\bYH\s?(\d{3})", r"HY\1 ", ln) for ln in lines]   # 2018·2019년판 글자 층에 HY 가 'YH 303' 으로 뒤집혀 있다
    at = []                                           # rows 와 나란히: 그 줄의 위치
    for n, ln in enumerate(lines):
        m = RE_ROW.match(ln)
        if m:
            if m.group(1):
                div, title, sub = f"{m.group(1)}{m.group(2)}", None, {}
            code, rest = m.group(3), m.group(4) or ""
            if not rest and n + 1 < len(lines):       # 코드만 있는 줄 — 내용이 바로 아랫줄에 있는 판
                nx = lines[n + 1]
                if not RE_ROW.match(nx) and not RE_HEAD.match(nx) and RE_MARK.match(clean(nx)):
                    rest = nx.strip()
            p = RE_PTS_END.match(rest)
            name, pts = (p.group(1), float(p.group(2).replace(",", ""))) if p else (rest, None)
            name = clean(name)
            note = pts is None and is_note(name)
            if pts is None and not note:              # 위첨자 때문에 점수가 아래 줄로 밀린 판(2017~2019)
                for nx in lines[n + 1:n + 4]:
                    if RE_ROW.match(nx) or RE_HEAD.match(nx):
                        break
                    q = re.fullmatch(rf"\s*(.*?)\s*{PTS}\s*", nx)
                    if q:
                        pts = float(q.group(2).replace(",", ""))
                        name = clean(name + " " + q.group(1))
                        break
            mk = RE_MARK.match(name)
            if pts is None and not mk and not m.group(1):   # 주 문장이 이어지는 줄 옆의 코드
                note = True
            lvl = (1 if mk.group(1) else 2 if mk.group(2) else 3) if mk else 0
            if m.group(1) and not mk and not note:
                title = name
            path = [title] + [sub[k] for k in sorted(sub) if k < (lvl or 9)]
            if mk and not note:
                sub = {k: v for k, v in sub.items() if k < lvl}
                sub[lvl] = name
            rows.append({"code": code, "div": div, "section": section, "name": name,
                         "path": [x for x in path if x], "points": pts, "in_note": note})
            at.append(n)
            continue
        h = RE_HEAD.match(ln)
        if h:
            div, title, sub = f"{h.group(1)}{h.group(2)}", clean(h.group(3)), {}
            continue
        s = clean(ln)
        mk = RE_MARK.match(s)
        if mk and len(s) > 4 and not RE_PTS_END.match(s):
            lvl = 1 if mk.group(1) else 2 if mk.group(2) else 3
            sub = {k: v for k, v in sub.items() if k < lvl}
            sub[lvl] = s

    # '주' 옆에 적힌 코드: 이웃한 것끼리 묶어, 그 주 문장 안의 'N점' 을 차례로 붙인다(코드 수 = 점수 수 일 때만).
    i = 0
    while i < len(rows):
        if not rows[i]["in_note"]:
            i += 1
            continue
        j = i
        while j + 1 < len(rows) and rows[j + 1]["in_note"]:
            j += 1
        text = []
        for k in range(at[i], min(at[i] + 16, len(lines))):
            mm = RE_ROW.match(lines[k])
            if mm:
                nm = clean(mm.group(4) or "")
                if RE_PTS_END.match(nm) or k > at[i] and RE_MARK.match(nm):
                    break
                text.append(nm)
                continue
            if RE_HEAD.match(lines[k]):
                break
            sx = clean(lines[k])
            if RE_MARK.match(sx) and RE_PTS_END.match(sx) or re.match(r"^[가-하]\.\s", sx):
                break
            text.append(sx)
        text = clean(" ".join(text))
        nums = [float(x.replace(",", "")) for x in re.findall(rf"{PTS}\s*점", text)]
        for k, r in enumerate(rows[i:j + 1]):
            r["name"] = "주에 적힌 코드"
            r["note_text"] = text
            r["points"] = nums[k] if len(nums) == j + 1 - i else None
        i = j + 1
    return rows


def main() -> None:
    eds = {}
    for f in sorted(TXT.glob("*.txt")):
        text = f.read_text(encoding="utf-8", errors="replace")
        if len(text) < 200_000:
            print(f.stem, "글자 층 없음 — 건너뜀")
            continue
        lines = text.replace("\f", "\n").splitlines()
        rows = [r for sec, ls in body(lines) for r in parse(sec, ls)]
        up = unit_prices(lines)
        eds[f.stem] = {"unit_price": up, "rows": rows}
        print(f.stem, "코드", len({r["code"] for r in rows}), "· 점수 없는 줄", sum(1 for r in rows if r["points"] is None),
              "· 단가", len(up))
    # 코드별 요약: 실린 첫 판·마지막 판, 대표 이름(글자가 깨끗한 판 우선 — 2017~2019년판은 위첨자 때문에 이름이 흐트러진다)
    codes: dict[str, dict] = {}
    messy = {"2017-01", "2017-07", "2018-02", "2019-03"}
    for ed in sorted(eds, key=lambda e: (e not in messy, e)):   # 깨끗한 판이 뒤에 와서 덮어쓴다
        for r in eds[ed]["rows"]:
            c = codes.setdefault(r["code"], {"section": r["section"], "editions": []})
            c["editions"].append(ed)
            if not r["in_note"] or "name" not in c:
                c.update(div=r["div"], name=r["name"], path=r["path"], in_note=r["in_note"])
    for c in codes.values():
        c["editions"].sort()
        c["first"], c["last"] = c["editions"][0], c["editions"][-1]
        c["gaps"] = [e for e in sorted(eds) if c["first"] < e < c["last"] and e not in c["editions"]]
        del c["editions"]
    OUT.write_text(json.dumps({
        "source": "건강보험심사평가원 「건강보험요양급여비용」 연도별 책자(HIRA 전자자료) — 제3장 제3절 핵의학영상진단 및 골밀도검사료, 제4절 다-407·다-407-1",
        "note": "points = 상대가치점수. unit_price = 그 책자에 실린 유형별 점수당 단가(원). 금액 = points × 단가, 10원 미만 4사5입. "
                "in_note = 코드가 '주' 문장 옆에 적힌 줄(점수는 문장 안에 있음). path = 윗단계 이름.",
        "codes": dict(sorted(codes.items())), "editions": eds}, ensure_ascii=False, indent=1) + "\n")
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
