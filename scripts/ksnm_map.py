"""대한핵의학회 통계표의 줄 ↔ KNMIP 표준 검사명칭 대응표(누적 마스터)를 만든다.

    uv run --with xlrd python scripts/ksnm_map.py <학회 통계 4번 파일.xls>

- 입력: 학회 홈페이지 통계 자료실(정회원 내려받기)의 「연도별 항목별 핵의학검사」 파일. 저장소에 두지 않는다.
  이 표는 한 장에 여러 해가 쌓인 누적표라, 최신판 하나의 줄 목록을 기준으로 삼는다(없어진 줄도 남아 있다).
- 출력: stats/ksnm_map.json — 학회 표의 줄마다 표준명칭(knmip_id), 관계, 값이 있는 첫 해·마지막 해.
  **건수는 적지 않는다**(학회 회원용 값). 줄 이름과 값이 있는 기간만 적는다.
- 대응 방법: ① 코드북 항목에 적힌 학회 통계 명칭(ksnm_statistics_name, 2019년 통계 기준)과 표의 영문 명칭이
  같으면 잇는다. ② 영문 명칭이 여러 줄에 겹치거나 표기가 다른 줄, 2017년까지의 옛 PET 줄은 아래 MANUAL 로 잇는다.
- 영상검사만 대응한다. 치료·검체검사·체내검사 줄은 코드북 범위 밖이라 싣지 않는다(갑상선 섭취율 등 코드북에 있는 것은 예외).
"""
import collections
import json
import re
import sys
from datetime import date
from pathlib import Path

import xlrd

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "src/knmip/data/knmip_codebook_v1.1.json"
OUT = ROOT / "stats/ksnm_map.json"

# 한글 줄 이름(각주 번호·공백을 뺀 것) → 코드북 항목. 빈 목록 = 코드북에 없음.
MANUAL = {
    # 영문 명칭이 여러 줄에 겹치는 것
    "부갑상선스캔(Tc-99m/Tl-201감산스캔)": ["Th13"],
    "부갑상선SPECT(Tc-99mMIBI)": ["Th15"],
    "부갑상선SPECT/CT(Tc-99mMIBI)": ["Th16"],
    "심근SPECT(Tl/Tetrafosamin)r/s-휴식기": ["CV14"],
    "심근SPECT(Tl/Tetrafosamin)r/s-부하기": ["CV15"],
    "정맥조영스캔(상지정맥)": ["CV35"],
    "정맥조영스캔(하지정맥)": ["CV36"],
    "감시림프절스캔": ["TM01"],
    "감시림프절스캔&SPECT": ["TM02"],
    "감시림프절스캔&SPECT/CT": ["TM03"],
    "배뇨방광촬영술": ["UR08"],
    # 2017년까지의 옛 PET 줄(2018년 수가 개편 전)
    "Ga-68DOTATOC양전자단층영상": ["P012"],
    "F-18FDG뇌양전자단층영상": ["P003"],
    "F-18FDG심장양전자단층영상": ["P015"],
    "F-18FDG토르소양전자단층영상(조영제사용안함)": ["P000"],
    "F-18FDG토르소양전자단층영상(조영제사용함)": ["P006"],
    "F-18FDG전신양전자단층영상(조영제사용안함)": ["P002"],
    "F-18FDG전신양전자단층영상(조영제사용함)": ["P021"],
    "F-18FDG국소양전자단층영상": ["P014"],
    "F-18FDG추가양전자단층영상": ["P007", "P008"],
    "PET/MRI;F-18FDG뇌양전자/MRI단층영상": ["P030"],
    "PET/MRI;F-18FDG심장양전자/MRI단층영상": ["P018"],
    "PET/MRI;F-18FDG토르소양전자/MRI단층영상": ["P009"],
    "PET/MRI;F-18FDG전신양전자/MRI단층영상": ["P019"],
    "PET/MRI;F-18FDG국소양전자/MRI단층영상": ["P036"],
    "PET/MRI;F-18FDG추가양전자/MRI단층영상": ["P010", "P011"],
    "F-18FP-CIT뇌양전자단층영상": ["P001"],
    "F-18FLT양전자단층영상": ["P041"],
    "F-18NaF뼈양전자단층영상(토르소,전신,국소)": ["P028", "P027", "P025"],
    "F-18FES양전자단층영상": ["P043"],
    "F-18": ["P029", "P024", "P032", "P033", "P039", "P040"],   # 옛 표의 F-18 FDOPA 한 줄
    "F-18Flumazenil양전자단층영상": ["P046"],
    "C-11Acetate양전자단층영상": ["P026"],
    "C-11메치오닌양전자단층영상(뇌,국소)": ["P013", "P031"],
    "C-11PIB뇌양전자단층영상": ["P022"],
    "C-11Raclopride뇌양전자단층영상": ["P044"],
    "C-11NMSP뇌양전자단층영상": ["P045"],
    "C-11Flumazenil양전자단층영상": ["P034"],
    "N-13NH3양전자단층영상": ["P023"],
    "O-15Water양전자단층영상": ["P035"],
    "FDG연구": ["P049"],
    "FDG이외연구": ["P050"],
    "F-18Florbetaben(Neuraceq)뇌양전자단층영상": ["P004"],
    "F-18Flutemetamol(Vizamyl)뇌양전자단층영상": ["P005"],
    # 코드북에 없는 줄
    "종양스캔(I-131NP-59)": [],
    "양전자방출단층촬영-토르소_Ga-68전립선특이막항원-11": [],
    "양전자방출단층촬영-토르소_F-18전립선특이막항원-1007": [],
    "양전자방출단층촬영-토르소_F-18Flutupolastat": [],
}
# 구역마다 있는 「기타」 줄 → 코드북의 계통별 기타 항목
OTHER = {2: "GI14", 3: "Th17", 4: "Nr08", 5: "MS13", 6: "UR12", 7: "CV40", 8: "TM17"}
# 학회가 한 검사를 휴식기·부하기 두 줄로 세는 것. 코드북은 부하 약물로 나눠, 줄과 항목의 뜻이 어긋난다.
REST_STRESS = re.compile(r"r/s-(휴식기|부하기)")


def text(v) -> str:
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else str(v)
    return str(v).strip().replace("\n", " ")


def read_lines(path: str) -> list[dict]:
    """표의 줄. 구역 제목(「2. 소화기계 영상」)과 연도 머리줄을 따라가며 값이 있는 줄만 모은다."""
    sheet = xlrd.open_workbook(path).sheet_by_index(0)
    rows, sec, ycol, last = [], None, {}, None
    for r in range(sheet.nrows):
        raw = sheet.row_values(r)
        row = [text(x) for x in raw]
        if re.match(r"^\d+\.\s", row[1]):
            sec = row[1]
            continue
        if row[1].startswith("EDI"):
            ycol = {int(m.group(1)): i for i, c in enumerate(row) if (m := re.match(r"(\d{4})\s*년", c))}
            continue
        if not sec:
            continue
        vals = {y: raw[i] for y, i in ycol.items() if isinstance(raw[i], float)}
        if not vals:
            if last and not row[1] and row[2]:      # 이름이 두 줄에 걸친 경우
                last["name"] += " " + row[2]
            continue
        last = {"sec": sec, "edi": row[1], "name": row[2], "eng": row[3], "vals": vals}
        rows.append(last)
    return rows


def key_ko(name: str) -> str:
    name = re.sub(r"\s\d\)$", "", name.strip())        # 각주 번호 「 1)」
    name = re.sub(r"(?<=[가-힣)])\d\)$", "", name)      # 붙어 있는 각주 「전 후)1)」
    return re.sub(r"\s", "", name)


def key_en(name: str) -> str:
    return re.sub(r"[\s\-_/(),.`'\[\]]", "", (name or "").lower())


def main() -> None:
    lines = read_lines(sys.argv[1])
    book = json.loads(BOOK.read_text(encoding="utf-8"))
    entries = {e["knmip_id"]: e for e in book["entries"]}
    by_name = collections.defaultdict(list)
    for e in book["entries"]:
        if e.get("ksnm_statistics_name"):
            by_name[key_en(e["ksnm_statistics_name"])].append(e["knmip_id"])
    en_count = collections.Counter(key_en(x["eng"]) for x in lines)

    out = []
    for x in lines:
        n = int(x["sec"].split(".")[0])
        if n == 1 or 10 <= n <= 14:                   # 치료·검체검사 — 코드북 범위 밖
            continue
        years = sorted(y for y, v in x["vals"].items() if v)
        row = {"sec": x["sec"], "edi": x["edi"], "name": x["name"], "eng": x["eng"],
               "first_year": years[0] if years else None, "last_year": years[-1] if years else None,
               "knmip": [], "relation": "", "how": "", "note": ""}
        ko, en = key_ko(x["name"]), key_en(x["eng"])
        if "합계" in x["name"]:
            row["relation"] = "합계 줄"
        elif ko == "기타" and n in OTHER:
            row["knmip"], row["how"] = [OTHER[n]], "수동"
        elif ko in MANUAL:
            row["knmip"], row["how"] = MANUAL[ko], "수동"
        elif en in by_name and en_count[en] == 1:
            row["knmip"], row["how"] = by_name[en], "명칭 일치"
        elif n == 15:
            row["relation"] = "범위 밖(영상 아님)"
        if not row["relation"] and not row["knmip"]:
            row["relation"] = "코드북에 없음"
        if REST_STRESS.search(ko):
            row["note"] = "학회는 휴식기·부하기로 나눠 세고 코드북은 부하 약물로 나눔 — 뜻이 어긋남, 확인 필요"
        if not years:
            row["note"] = (row["note"] + " / " if row["note"] else "") + "값 없음(사용 안 함)"
        out.append(row)

    # 관계: 같은 시기에 한 항목이 여러 줄에 붙었는지(옛 PET 표와 새 PET 표는 시기가 달라 따로 센다)
    uses = collections.Counter((r["sec"], k) for r in out for k in r["knmip"])
    for r in out:
        if not r["knmip"]:
            continue
        many_book = len(r["knmip"]) > 1
        many_line = any(uses[(r["sec"], k)] > 1 for k in r["knmip"])
        r["relation"] = {(False, False): "1:1", (True, False): "학회 1 : 코드북 여럿",
                         (False, True): "학회 여럿 : 코드북 1", (True, True): "여럿 : 여럿"}[(many_book, many_line)]
        r["knmip"] = [{"id": k, "name": entries[k]["name"], "status": entries[k]["status"],
                       "name_2019": entries[k].get("ksnm_statistics_name")} for k in r["knmip"]]

    used = {k["id"] for r in out for k in r["knmip"]}
    unused = [{"id": e["knmip_id"], "name": e["name"], "status": e["status"], "edi": e.get("edi"),
               "name_2019": e.get("ksnm_statistics_name")} for e in book["entries"] if e["knmip_id"] not in used]
    years_all = sorted({y for x in lines for y in x["vals"]})
    result = {
        "title": "대한핵의학회 통계표 줄 ↔ KNMIP 표준 검사명칭 대응표(누적)",
        "source": f"대한핵의학회 전국 핵의학 통계 「연도별 항목별 핵의학검사({years_all[0]}-{years_all[-1]}년)」 — 줄 이름과 값이 있는 기간만 옮김(건수는 싣지 않음)",
        "codebook": book["version"], "made": date.today().isoformat(),
        "note": "first_year·last_year = 그 줄에 값이 있는 첫 해·마지막 해(연 단위). 수가 코드 시행일로 바꾸는 것은 다음 단계.",
        "lines": out, "codebook_only": unused,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rel = collections.Counter(r["relation"] for r in out)
    print(f"줄 {len(out)}개 → {OUT.relative_to(ROOT)}")
    for k, v in rel.most_common():
        print(f"  {k}: {v}")
    print(f"  대응 방법: {dict(collections.Counter(r['how'] for r in out if r['how']))}")
    print(f"  코드북에만 있는 항목: {len(unused)}개 (그중 폐기 {sum(1 for u in unused if u['status'] != 'active')})")
    miss = [k for k in MANUAL if k not in {key_ko(x['name']) for x in lines}]
    if miss:
        print("  ! 표에 없는 수동 대응 이름:", miss)


if __name__ == "__main__":
    main()
