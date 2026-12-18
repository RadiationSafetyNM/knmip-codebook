"""허가 전 방사성의약품 목록 — 임상시험 등록 자료 세 곳에서 국내 시험에 쓰인 방사성의약품을 찾아 약 이름으로 묶는다.

    uv run python scripts/rp_trials.py            # 세 곳을 새로 받아 정리(약 2분)
    uv run python scripts/rp_trials.py --cache    # 받아 둔 것으로 다시 정리

- 자료원: 식약처 의약품 임상시험 계획(승인 2019년 이후, 전체를 받아 거른다) · 질병관리청 임상연구 DB(CRIS, 검색어로 받는다) ·
  ClinicalTrials.gov(실시 장소에 한국이 있는 것). 앞의 둘은 .env 의 DATA_GO_KR_KEY 로 부른다(공공데이터포털 활용신청 필요).
- 약 이름: NAMES 표(정규식 → EANM 표기). 핵종 표기가 있는데 표에 없으면 「이름 필요」로 모은다 — 표에 더한 뒤 다시 돌린다.
- 허가 여부: 식약처 허가 목록(nm_candidates.INGR 표)에 정상 품목이 있으면 허가된 약이다. 시험 자료의 「국내 허가 여부」 칸은 시험 당시 값이라 쓰지 않는다.
- 구분: 허가 전(허가도 수가 코드도 없음) / 수가 있음(허가 없이 수가 코드만 있음) / 허가됨.
- 한계: 상품이나 개발 번호만 적고 핵종을 밝히지 않은 시험은 NAMES 표에 있는 것만 잡힌다. CRIS 는 제목과 주요 결과변수만 본다.
- 출력: data/nmstat/rp_trials.json (git 제외). nm_candidates.py 가 읽어 후보 목록 끝에 함께 보여 준다.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "data/nmstat/rp_trials.json"
RAW = ROOT / "data/nmstat/rp_trials_raw.json"
PERMITS = ROOT / "data/nmstat/mfds_permit_radiopharm.json"
MFDS_URL = "https://apis.data.go.kr/1471000/ClncExamPlanDtlService03/getClncExamPlanDtlInq03"
CRIS_URL = "https://apis.data.go.kr/1352159/crisinfodataview/list"
CTG_URL = "https://clinicaltrials.gov/api/v2/studies"
CRIS_WORDS = ["PET", "SPECT/CT", "양전자", "신티그", "스캔", "방사성", "18F", "F-18", "68Ga", "Ga-68", "99mTc", "Tc-99m", "177Lu", "Lu-177",
              "131I", "I-131", "123I", "I-123", "124I", "64Cu", "Cu-64", "89Zr", "Zr-89", "225Ac", "Ac-225", "11C", "C-11", "C11", "111In",
              "PSMA", "FAP", "DOTA", "루테튬", "플로르", "아밀로이드", "tracer", "radio", "scintigraphy", "Positron"]
CTG_WORDS = ("PET OR SPECT OR scintigraphy OR radiotracer OR radiopharmaceutical OR radioligand OR 18F OR 68Ga OR 64Cu OR 89Zr OR 99mTc OR 177Lu "
             "OR 225Ac OR 131I OR 123I OR 124I OR 11C OR 111In OR PSMA OR FAPI OR DOTATATE OR lutetium OR actinium")

NUC = (r"(?:18-?F|F-?18|68-?Ga|Ga-?68|6[147]-?Cu|Cu-?6[147]|89-?Zr|Zr-?89|99m-?Tc|Tc-?99m|177-?Lu|Lu-?177|225-?Ac|Ac-?225|12[345]-?I|I-?12[345]"
       r"|131-?I|I-?131|11-?C|C-?11|90-?Y|Y-?90|166-?Ho|Ho-?166|188-?Re|Re-?188|212-?Pb|Pb-?212|211-?At|At-?211|111-?In|In-?111|161-?Tb|Tb-?161)")
NUC_RX = re.compile(rf"(?<![A-Za-z0-9/]){NUC}(?![0-9A-Za-z])", re.I)        # 「Ro 719-7597/F18」 같은 제형 번호는 뺀다
# 정규식 → (이름, 쓰임). 쓰임 = 영상 / 치료 / 분포(새 약이 몸에 퍼지는 모양을 보는 초기 시험)
IMG, TX, DIST = "영상", "치료", "분포"
NAMES = [
    (r"florastamin|플로라스타민", "[18F]Florastamin", IMG), (r"\bNGUL\b", "[68Ga]Ga-NGUL", IMG),
    (r"pentixafor", "[68Ga]Ga-Pentixafor", IMG), (r"\[?68Ga\]?\S*-NeoB|AAA603", "[68Ga]Ga-NeoB", IMG),
    (r"(111In|In-111)\S*ETN029", "[111In]In-ETN029", IMG), (r"FAPI-?74", "[18F]FAPI-74", IMG), (r"SMBT-?1", "[18F]SMBT-1", IMG),
    (r"BS224", "[18F]BS224", IMG), (r"fluorodeoxysorbitol|18F-FDS", "[18F]FDS", IMG), (r"DMPY2", "[18F]DMPY2", IMG),
    (r"FSPG|FluoroInflama", "[18F]FSPG", IMG), (r"\bGP1\b|Fluoroplatelet", "[18F]GP1", IMG), (r"PI-?2620", "[18F]PI-2620", IMG),
    (r"THK-?5351", "[18F]THK-5351", IMG), (r"AV-?1451|T807|flortaucipir", "[18F]Flortaucipir", IMG),
    (r"florzolotau", "[18F]Florzolotau", IMG), (r"fluciclatide", "[18F]Fluciclatide", IMG), (r"altanserin", "[18F]Altanserin", IMG),
    (r"SNUBH-NM-333", "[18F]SNUBH-NM-333", IMG), (r"(68-?Ga|Gallium)\S*-MSA", "[68Ga]Ga-MSA", IMG),
    (r"Tc-MSA.ICG", "[99mTc]Tc-MSA-ICG", IMG), (r"AZ1419 ?3391", "[11C]AZ14193391", IMG),
    (r"64Cu-DOTA-Rituximab", "[64Cu]Cu-DOTA-Rituximab", IMG), (r"64Cu-DOTA-Trastuzumab", "[64Cu]Cu-DOTA-Trastuzumab", IMG),
    (r"64Cu-NOTA-Trastuzumab", "[64Cu]Cu-NOTA-Trastuzumab", IMG), (r"\[?11C\]?.{0,3}verapamil", "[11C]Verapamil", IMG),
    (r"(124-?I|I-?124)", "[124I]NaI", IMG), (r"piflufolastat|DCFPyL", "[18F]Piflufolastat", IMG),
    (r"(68Ga|Ga-68)\S*PSMA-11|Ga-68 PSMA-11|AAA517|68Ga\S* ?gozetotide", "[68Ga]Ga-PSMA-11", IMG),
    (r"(68Ga|Ga-68)\S*DOTA-?TATE", "[68Ga]Ga-DOTATATE", IMG), (r"(68Ga|Ga-68)\S*DOTA-?TOC", "[68Ga]Ga-DOTATOC", IMG),
    (r"PSMA-1007", "[18F]PSMA-1007", IMG), (r"18F-FMT\b", "[18F]FMT", IMG), (r"acetate PET", "[11C]Acetate", IMG),
    (r"(11C|C-11).{0,2}methionine", "[11C]Methionine", IMG), (r"18F\]?-?FET\b", "[18F]FET", IMG),
    (r"\bFLT\b|fluorothymidine|fluorodeoxythymidine", "[18F]FLT", IMG), (r"\bFES\b|fluoro-?estradiol", "[18F]FES", IMG),
    (r"FP-?CIT|\(18F\)CIT", "[18F]FP-CIT", IMG), (r"F-?DOPA", "[18F]FDOPA", IMG), (r"\bNaF\b|sodium fluoride", "[18F]NaF", IMG),
    (r"florbetaben", "[18F]Florbetaben", IMG), (r"flutemetamol", "[18F]Flutemetamol", IMG), (r"MIBG", "[123I]MIBG", IMG),
    (r"ludotadipep|루도타다이펩|루도타디펩", "[177Lu]Lu-Ludotadipep", TX), (r"\bDGUL\b|포큐보타이드", "[177Lu]Lu-DGUL", TX),
    (r"177Lu\]?\S*NeoB|AAA503", "[177Lu]Lu-NeoB", TX), (r"(225Ac|Ac-225)\S*ETN029", "[225Ac]Ac-ETN029", TX),
    (r"AAA817|225Ac-PSMA-617", "[225Ac]Ac-PSMA-617", TX), (r"AZD2265|FPI-2265|Ac-?(225)?-?PSMA.I&T|zadavotide", "[225Ac]Ac-PSMA-I&T", TX),
    (r"RYZ101|(225Ac|Ac-225)\S*(DOTA-?TATE|도타테이트)", "[225Ac]Ac-DOTATATE", TX), (r"rosopatamab|로소파타맙", "[177Lu]Lu-Rosopatamab", TX),
    (r"131I-?rituxi|I-131 리툭시맙", "[131I]Rituximab", TX),
    (r"AAA617|177Lu\]?\S*PSMA-617|vipivotide|비피보타이드", "[177Lu]Lu-PSMA-617", TX),
    (r"AAA601|177Lu\]?\S*DOTA-?TATE|루타테라|SNU-KB-01", "[177Lu]Lu-DOTATATE", TX),
    (r"iN1011-N17", "[18F]iN1011-N17", DIST), (r"18F\S*-labeled Liporaxel", "[18F]Paclitaxel", DIST), (r"\[11C\] ?sertraline", "[11C]Sertraline", DIST),
]
NAMES = [(re.compile(p, re.I), n, u) for p, n, u in NAMES]
# 새 약이 아닌 것: FDG, 요오드 치료·추적 문구, 방사선 색전술, 치료 병력 문구
KNOWN = re.compile(rf"[\[(]?({NUC})?[\])]?[- ]?(FDG|(fluoro|flu|플루오로)?-?deoxy-?(fluoro-?)?(d-?)?glucose)( ?F-?18)?|"
                   r"fludeoxyglucose( F-?18)?|radioiodine|방사성 ?요오드|131I-refractory|(I-?131|131I|I-?123|123I)\b(?!-?\w*(uxi|tuz))"
                   r"|Y-?90|90Y|Lu-SSA|177-?\s?Lu-?(SSA| ?표지)|Lu-PSMA (Therapy|표적)", re.I)
PERMITTED_TX = {"[177Lu]Lu-PSMA-617": r"vipivotide", "[177Lu]Lu-DOTATATE": r"oxodotreotide"}       # 치료용 허가 성분
OPEN = {"모집중", "모집완료", "승인완료", "RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION", "진행"}


def get(url: str, secret: str = "", **params) -> dict:
    """JSON 한 번 받기. 붐비면 쉬었다 다시. 오류 문구에 인증키가 섞이지 않게 가린다."""
    q = urllib.parse.urlencode(({"serviceKey": secret} if secret else {}) | params)
    for wait in (5, 20, 60, None):
        try:
            return json.loads(urllib.request.urlopen(f"{url}?{q}", timeout=120).read())
        except (OSError, ValueError) as exc:
            if wait is None:
                msg = str(exc).replace(secret, "***") if secret else str(exc)
                sys.exit(f"{url.split('/')[2]} 자료를 받지 못했습니다(기존 목록은 그대로): {msg[:150]}")
            time.sleep(wait)


def fetch() -> dict:
    from nmstat_explore import key
    k = urllib.parse.unquote(key())
    mfds, page = [], 1
    while True:
        body = get(MFDS_URL, k, type="json", numOfRows=500, pageNo=page)["body"]
        mfds += body.get("items") or []
        if not body.get("items") or len(mfds) >= body["totalCount"]:
            break
        page += 1
    if len(mfds) < body["totalCount"]:
        sys.exit(f"식약처 임상시험 목록이 잘렸습니다({len(mfds)}/{body['totalCount']}). 기존 목록은 그대로 둡니다.")
    cris = {}
    for word in CRIS_WORDS:
        page, n = 1, 0
        while True:
            r = get(CRIS_URL, k, resultType="JSON", srchWord=word, numOfRows=50, pageNo=page)
            items = r.get("items") or []
            n += len(items)
            cris.update({x["trial_id"]: x for x in items})
            if not items or n >= int(r.get("totalCount") or 0):
                break
            page += 1
    ctg, token = {}, None
    while True:
        r = get(CTG_URL, **{"query.locn": 'AREA[LocationCountry]"South Korea" OR AREA[LocationCountry]"Korea, Republic of"',
                            "query.intr": CTG_WORDS, "pageSize": 200}, **({"pageToken": token} if token else {}))
        ctg.update({s["protocolSection"]["identificationModule"]["nctId"]: s["protocolSection"] for s in r["studies"]})
        token = r.get("nextPageToken")
        if not token:
            break
    return {"made": date.today().isoformat(), "mfds": mfds, "cris": list(cris.values()), "ctg": list(ctg.values())}


def trials(raw: dict) -> list[dict]:
    """세 자료원을 같은 모양으로. drug = 시험약 칸(없으면 제목), text = 이름을 찾을 글."""
    out, today = [], date.today().isoformat()
    for r in raw["mfds"]:
        drug = f"{r['PRDT_NM'] or ''} ; {r['GNRL_CD_NM'] or ''}"
        title = re.sub(r"\s+", " ", r["CLNC_TEST_TITLE"] or "")
        on, status = (r["CLST_APRV_DT"] or "")[:10], r["STATUS"]
        if status == "승인완료" and int(on[:4] or 0) < date.today().year - 2:
            status = "승인 후 시작 기록 없음"             # 승인만 받고 몇 해째 그대로인 시험은 진행으로 세지 않는다
        out.append({"src": "식약처", "id": r["CLNC_TEST_SN"], "date": on, "status": status, "phase": r["CLINIC_STEP_NM"],
                    "org": r["ORGN_DEV_BSSH_NM"], "dev": r["DMINT_DIVS_CD_NM"], "title": title, "drug": drug,
                    "text": f"{drug} ; {title} ; {r['CLNC_TEST_ENG_TITLE'] or ''}"})
    for r in raw["cris"]:
        title = re.sub(r"\s+", " ", r.get("scientific_title_kr") or "")
        end = r.get("results_date_completed") or ""
        out.append({"src": "CRIS", "id": r["trial_id"], "date": r.get("date_registration") or "", "status": "진행" if end >= today else "종료",
                    "phase": r.get("phase_kr") or "", "org": r.get("primary_sponsor_kr") or "", "dev": "", "title": title, "drug": title,
                    "text": f"{title} ; {r.get('scientific_title_en') or ''}"})
    for p in raw["ctg"]:
        st, title = p["statusModule"], p["identificationModule"]["briefTitle"]
        drug = " ; ".join(i["name"] for i in p.get("armsInterventionsModule", {}).get("interventions", []))
        out.append({"src": "ClinicalTrials.gov", "id": p["identificationModule"]["nctId"], "date": st.get("studyFirstSubmitDate") or "",
                    "status": st["overallStatus"], "phase": "/".join(p.get("designModule", {}).get("phases", [])),
                    "org": p["sponsorCollaboratorsModule"]["leadSponsor"]["name"], "dev": "", "title": title, "drug": drug,
                    "text": f"{drug} ; {title}"})
    return out


def build(raw: dict) -> dict:
    from nm_candidates import RP_KO, ingr_rp
    from knmip import codebook as kb, local as kl
    live = [r for r in json.loads(PERMITS.read_text(encoding="utf-8"))["rows"] if r["CANCEL_NAME"] == "정상"]
    permitted = {ingr_rp(r["ITEM_INGR_NAME"])[1] for r in live} - {None}
    permitted |= {n for n, pat in PERMITTED_TX.items() if any(re.search(pat, r["ITEM_INGR_NAME"] or "", re.I) for r in live)}
    in_book = {a["name"] for a in kb.load(kb.VERSIONS[-1])["attributes"][kl.RP]}
    drugs, unnamed = {}, []
    for t in trials(raw):
        keep = {k: t[k] for k in ("src", "id", "date", "status", "phase", "org", "dev", "title")}
        hits = [(n, u) for rx, n, u in NAMES if rx.search(t["text"])]
        for n, u in hits:
            drugs.setdefault(n, {"name": n, "use": u, "trials": []})["trials"].append(keep)
        if not hits and NUC_RX.search(KNOWN.sub(" ", t["text"])):
            unnamed.append(keep | {"drug": t["drug"][:160]})
    for d in drugs.values():
        d["trials"].sort(key=lambda t: t["date"])
        d["state"] = "허가됨" if d["name"] in permitted else "수가 있음" if d["name"] in RP_KO.values() else "허가 전"
        d["in_codebook"] = d["name"] in in_book
        d["open"] = sum(t["status"] in OPEN for t in d["trials"])
        d["first"], d["last"] = d["trials"][0]["date"], d["trials"][-1]["date"]
        d["domestic"] = any(t["dev"] == "국내개발" and t["phase"] != "연구자 임상시험" for t in d["trials"])
    rows = sorted(drugs.values(), key=lambda d: (d["state"] != "허가 전", [IMG, TX, DIST].index(d["use"]), -(d["open"] > 0), d["name"]))
    return {"made": raw["made"], "counts": {k: len(raw[k]) for k in ("mfds", "cris", "ctg")}, "drugs": rows, "unnamed": unnamed}


def show(res: dict) -> None:
    pre = [d for d in res["drugs"] if d["state"] == "허가 전"]
    print(f"허가 전 방사성의약품 {len(pre)}개 (자료 {res['made']}: 식약처 {res['counts']['mfds']}건 · CRIS {res['counts']['cris']}건 · "
          f"ClinicalTrials.gov {res['counts']['ctg']}건에서)")
    for d in pre:
        print(f"  {d['use']} {'진행' if d['open'] else '종료'} {d['name']:28} 시험 {len(d['trials'])}건({d['first'][:7]}~{d['last'][:7]})"
              + (" 국내 개발" if d["domestic"] else "") + (" 코드북에 있음" if d["in_codebook"] else "") + f"  최근: {d['trials'][-1]['org'][:24]}")
    for t in res["unnamed"]:
        print(f"! 이름 필요 {t['src']} {t['id']} {t['date'][:7]} {t['drug'][:90]} | {t['title'][:70]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true", help="받아 둔 자료로 다시 정리")
    a = ap.parse_args()
    if a.cache:
        if not RAW.exists():
            sys.exit("받아 둔 자료가 없습니다 — --cache 없이 먼저 돌리세요.")
        raw = json.loads(RAW.read_text(encoding="utf-8"))
    else:
        raw = fetch()
        RAW.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    res = build(raw)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    show(res)


if __name__ == "__main__":
    main()
