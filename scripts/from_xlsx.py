"""KNMIP Codebook 엑셀(2021 TFT 검토용 파일) → 기계가 읽는 기준본 JSON.

쓰는 법: uv run --with openpyxl python scripts/from_xlsx.py <엑셀> <나올 JSON> --version 1.0
- 속성 표 11개와 검사명칭 표(고른 속성 값)를 옮긴다. 엑셀이 수식으로 만든 이름·코드는 excel_name·excel_code 로
  함께 적어 두어, 프로그램(knmip)이 조합한 결과와 대조한다.
- 검토자 의견 칸(…검토방법 시트)은 옮기지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import openpyxl

ATTR_SHEETS = ["Radiopharmaceuticals", "Region", "Acquisition_Method", "Purpose", "Modality", "Contrast", "Gating",
               "Pharmaceuticals", "Catheterization", "View", "Sequence"]
# 검사명칭 표에서 사람이 고르는 칸(엑셀 열 문자) → (부분, 속성 표)
PICKS = {"G": ("rp", "Radiopharmaceuticals"),
         "J": ("pre.region", "Region"), "M": ("pre.acquisition", "Acquisition_Method"), "P": ("pre.modality", "Modality"),
         "S": ("pre.contrast", "Contrast"),
         "W": ("main.region", "Region"), "Z": ("main.acquisition", "Acquisition_Method"), "AC": ("main.purpose", "Purpose"),
         "AF": ("main.modality", "Modality"), "AI": ("main.contrast", "Contrast"), "AL": ("main.gating", "Gating"),
         "AO": ("main.pharmaceutical", "Pharmaceuticals"), "AR": ("main.catheterization", "Catheterization"),
         "AV": ("post.region", "Region"), "AY": ("post.acquisition", "Acquisition_Method"), "BB": ("post.modality", "Modality"),
         "BE": ("post.contrast", "Contrast")}


def col(letter: str) -> int:
    n = 0
    for ch in letter:
        n = n * 26 + ord(ch) - 64
    return n - 1


def text(v):
    return None if v is None or str(v).strip() == "" else str(v) if isinstance(v, str) else v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("out")
    ap.add_argument("--version", default="1.0")
    ap.add_argument("--released", default="2021-12-08")
    a = ap.parse_args()
    wb = openpyxl.load_workbook(a.xlsx, read_only=True, data_only=True)
    attrs = {}
    for name in ATTR_SHEETS:
        rows = list(wb[name].iter_rows(max_row=400, max_col=16, values_only=True))
        head = [str(h).strip() if h else None for h in rows[0]]
        items = []
        for r in rows[1:]:
            if r[0] is None or r[1] is None:
                continue
            item = {"name": str(r[0]), "id": str(r[1])}
            for h, v in zip(head[2:], r[2:]):
                if h and text(v) is not None:
                    item["Memo" if h.startswith("Memo") else h] = text(v)
            items.append(item)
        attrs[name] = items
    entries = []
    for r in wb["KNMIP_Codebook"].iter_rows(min_row=3, max_row=1000, max_col=67, values_only=True):
        if not r[0]:
            continue
        e = {"knmip_id": str(r[0]), "edi": text(r[1]), "ksnm_statistics_name": text(r[2]),
             "ksnm_statistics_order": text(r[3]), "exams_2019": text(r[4]), "picks": {},
             "excel_name": text(r[col("BI")]), "excel_code": text(r[col("BH")]),
             # 판본 관리 칸은 엑셀에 비어 있었다 — 1.0 의 최초 공개일은 이사회 승인일로 채운다
             "status": "active", "first_release_date": a.released, "last_update_date": None,
             "last_update_reason": None, "expire_date": None, "expire_reason": None, "replaced_by": None}
        for letter, (part, _) in PICKS.items():
            e["picks"][part] = text(r[col(letter)])
        entries.append(e)
    out = {"title": "KNMIP Codebook — 선량조사용 영상검사 분류 및 명칭", "version": a.version,
           "released": a.released, "status": "승인",
           "approved": "대한핵의학회 제25대 6차 정기이사회(2021-12-08), 선량조사용",
           "author": "대한핵의학회 방사선안전이사(2021)",
           "source": {"file": "2021 TFT 검토용 엑셀(KNMIP Codebook 검토용파일)", "sha256": hashlib.sha256(Path(a.xlsx).read_bytes()).hexdigest()},
           "attributes": attrs, "entries": entries}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"속성 표 {len(attrs)}개 · 검사명칭 {len(entries)}개 → {a.out}")


if __name__ == "__main__":
    main()
