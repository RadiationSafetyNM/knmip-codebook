import knmip


def test_baseline_reproduces_every_excel_name_and_code():
    book = knmip.load()
    assert book["version"] == "1.0" and len(book["entries"]) == 180
    result = knmip.check(book)
    assert result["mismatch"] == []                 # 180개 모두 엑셀 수식 결과와 같음
    # 원본에 있던 겹침(1.0 에서는 그대로 둠): 식별 번호 3 + 이름·코드가 같은 쌍 3
    assert len(result["duplicates"]) == 10                    # + 속성 번호 겹침 1(Tc00: MDP·HDP)
    assert sum(d.startswith("knmip_id") for d in result["duplicates"]) == 3


def test_compose_rules():
    picks = dict(knmip.load()["entries"][0]["picks"])
    picks.update({"rp": "[18F]FDG", "main.region": "Torso", "main.modality": "PET/CT"})
    assert knmip.compose(picks) == ("[18F]FDG Torso PET/CT", "F-00.xxxxxxxx.W00SuuPCTxuuxxx.xxxxxxxx")
    picks["main.contrast"] = "Contrast"              # 조영제는 " W/ " 로 붙고 코드의 해당 자리가 바뀜
    assert knmip.compose(picks) == ("[18F]FDG Torso PET/CT W/ Contrast", "F-00.xxxxxxxx.W00SuuPCTCuuxxx.xxxxxxxx")
    picks["main.acquisition"] = "Dynamic"            # 기본값(Static)이 아닌 획득방법은 이름에 나옴
    assert knmip.compose(picks)[0] == "[18F]FDG Torso Dynamic PET/CT W/ Contrast"
    picks["main.region"] = "없는 부위"
    try:
        knmip.compose(picks)
        raise AssertionError("없는 값인데 통과함")
    except ValueError as exc:
        assert "Region" in str(exc)
    names = {e["knmip_id"]: e["name"] for e in knmip.entries()}
    assert names["P000"] == "[18F]FDG Torso PET/CT" and names["P001"] == "[18F]FP-CIT Brain PET/CT"


def test_revision_is_built_from_change_list_and_ids_are_never_reused():
    base, change = knmip.load("1.0"), knmip.load_changes("1.1")
    book, diffs = knmip.apply(base, change)
    saved = knmip.load("1.1")
    assert [(e["knmip_id"], e["name"], e["code"]) for e in book["entries"]] == \
           [(e["knmip_id"], e["name"], e["code"]) for e in saved["entries"]]        # 저장된 1.1 = 1.0 + 변경 목록
    result = knmip.check(saved)
    assert result["mismatch"] == [] and not any(d.startswith("knmip_id") for d in result["duplicates"])
    assert result["duplicates"] == []                         # 1.1 에서는 겹침이 하나도 없다
    names = {e["knmip_id"]: e for e in saved["entries"]}
    assert names["P017"]["name"] == "[18F]Florapronol Brain PET/CT" and names["P017"]["last_update_date"] == "2026-12-08"
    assert (names["P028"]["name"], names["P027"]["name"], names["P025"]["name"]) == (
        "[18F]NaF Torso PET/CT", "[18F]NaF Whole body PET/CT", "[18F]NaF Regional PET/CT")
    assert names["GI15"]["name"] == "[99mTc]Tc-Phytate Liver Scan" and not any("SEPCT" in e["name"] for e in saved["entries"])
    assert names["P000"]["last_update_date"] is None and names["P000"]["first_release_date"] == "2021-12-08"
    assert len(base["entries"]) == 180 and base["entries"][0].get("name") is None        # 1.0 은 건드리지 않음
    notes = knmip.release_notes(change, diffs)
    assert "## 1.1" in notes and "`GI15`: 번호 `GI00` → `GI15`" in notes and "확인 필요" in notes
    # 이미 쓴 번호는 다시 못 쓴다 · 폐기는 지우지 않고 표시만
    bad = {**change, "changes": [{"op": "new_id", "knmip_id": "P000", "where": {}, "new_id": "P001", "reason": "x"}]}
    try:
        knmip.apply(base, bad)
        raise AssertionError("쓰인 번호인데 통과함")
    except ValueError as exc:
        assert "이미 쓰였음" in str(exc)
    retire = {**change, "changes": [{"op": "retire", "knmip_id": "CV13", "replaced_by": "CV06", "reason": "중복"}]}
    out, _ = knmip.apply(base, retire)
    cv13 = next(e for e in out["entries"] if e["knmip_id"] == "CV13")
    assert len(out["entries"]) == 180 and (cv13["status"], cv13["replaced_by"]) == ("retired", "CV06")


def test_v11_resolves_every_duplicate():
    book = knmip.load("1.1")
    by = {e["knmip_id"]: e for e in book["entries"]}
    assert (by["CV13"]["status"], by["CV13"]["replaced_by"]) == ("retired", "CV06")
    assert (by["CV16"]["status"], by["CV16"]["replaced_by"]) == ("retired", "CV10")
    assert by["CV15"]["picks"]["main.purpose"] == "Stress/Rest" and "Stress/Rest" in by["CV15"]["name"]
    assert next(it["id"] for it in book["attributes"]["Radiopharmaceuticals"] if it["name"] == "[99mTc]Tc-HDP") == "Tc20"
    assert not any(e["name"] != e["name"].strip() for e in knmip.entries(book))
    assert len(book["entries"]) == 180                        # 지우지 않고 폐기 표시만
    assert any(" Esophageal" in e["name"] for e in knmip.entries(knmip.load("1.0")))   # 1.0 은 그대로


def test_v11_edi_corrections():
    by = {e["knmip_id"]: e for e in knmip.load("1.1")["entries"]}
    assert by["CV00"]["edi"] == "HC292/HC302/HC303" and by["CV01"]["edi"] == "HC297/HC298/HC304/HC305"
    assert by["CV17"]["edi"] == "HC292/HC302/HC303" and by["MS12"]["edi"] == "HC341/HC342"
    assert by["CV00"]["code"] == next(e for e in knmip.entries(knmip.load("1.0")) if e["knmip_id"] == "CV00")["code"].replace("SPT", "SPT")
    assert knmip.load("1.0")["entries"][[e["knmip_id"] for e in knmip.load("1.0")["entries"]].index("CV00")]["edi"] == "HC305"  # 1.0 그대로


def test_two_step_approval_admin_date_per_entry_board_per_version():
    base = knmip.load("1.1")
    entry = {"knmip_id": "P900", "picks": dict(base["entries"][0]["picks"], **{"main.region": "Brain"})}
    change = {"version": "9.9", "based_on": "1.1", "date": "2027-01-05", "status": "개정안 — 학회 승인 전", "summary": "시험",
              "changes": [{"op": "add_entry", "entry": entry, "approved_on": "2026-12-20", "reason": "시험"}]}
    book, _ = knmip.apply(base, change)
    new = next(e for e in book["entries"] if e["knmip_id"] == "P900")
    assert new["approved_date"] == "2026-12-20" and "board" not in book           # 관리자 승인만 — 이사회 승인 전
    change.update(status="승인", board={"date": "2027-01-20", "meeting": "제27대 12차 정기이사회", "recorded": "2027-01-21"})
    book, diffs = knmip.apply(base, change)
    assert book["board"]["date"] == "2027-01-20" and "제27대 12차 정기이사회(2027-01-20)" in book["approved"]
    assert "이사회 승인: 대한핵의학회 제27대 12차 정기이사회 (2027-01-20)" in knmip.release_notes(change, diffs)
