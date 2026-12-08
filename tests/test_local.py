import pytest

import knmip
from knmip import local as kl

PSMA = {"rp": "[18F]PSMA-1007", "main.region": "Torso", "main.modality": "PET/CT"}


def test_hospital_makes_provisional_rp_and_exam_by_rule():
    local = kl.new_local("병원A")
    r = kl.add_rp(local, "[18F]PSMA-1007", "전립선암")
    assert r["id"] == "F-90" and kl.is_provisional(r["id"])            # 임시 번호는 90~99
    assert kl.add_rp(local, "[68Ga]Ga-FAPI-46")["id"] == "Ga90"
    e = kl.add_exam(local, PSMA, ["PSMA PET/CT"])
    assert (e["status"], e["name"], e["code"]) == ("local", "[18F]PSMA-1007 Torso PET/CT", "F-90.xxxxxxxx.W00SuuPCTxuuxxx.xxxxxxxx")
    assert kl.validate(local) == []
    # 코드북에 이미 있는 조합이면 새로 만들지 않고 그 항목을 알려 준다
    hit = kl.add_exam(local, {"rp": "[18F]FDG", "main.region": "Torso", "main.modality": "PET/CT"})
    assert (hit["status"], hit["knmip_id"]) == ("official", "P000") and len(local["entries"]) == 1


def test_rules_block_bad_names_and_duplicates():
    local = kl.new_local("병원A")
    for bad in ["F-18 PSMA", "18F-PSMA", "[18f]PSMA", " [18F]PSMA-1007"]:
        with pytest.raises(ValueError):
            kl.add_rp(local, bad)
    with pytest.raises(ValueError, match="이미 있는"):
        kl.add_rp(local, "[18F]fdg")                                   # 표기만 다른 같은 약
    with pytest.raises(ValueError, match="이미 있는"):
        kl.add_rp(local, "[68Ga]Ga DOTATOC")
    assert any("비슷한" in w for w in kl.add_rp(local, "[18F]Florbetaben-2")["warnings"])
    assert any("목록에 없음" in w for w in kl.check_rp_name("[19F]Thing", knmip.load())["warnings"])
    kl.add_rp(local, "[18F]PSMA-1007")
    with pytest.raises(ValueError, match="이미 있는"):
        kl.add_rp(local, "[18F]PSMA 1007")                             # 임시 목록 안에서도 중복 금지
    kl.add_exam(local, PSMA)
    with pytest.raises(ValueError, match="이미 만든"):
        kl.add_exam(local, PSMA)
    with pytest.raises(ValueError, match="필수"):
        kl.add_exam(local, {"rp": "[18F]PSMA-1007"})
    local["attributes"][0]["id"] = "F-20"                              # 손으로 고쳐 정식 구간을 쓰면 걸림
    assert any("90~99" in p for p in kl.validate(local))


def test_request_review_approve_and_reconcile():
    book = knmip.load()
    a, b = kl.new_local("병원A"), kl.new_local("병원B")
    kl.add_rp(a, "[18F]PSMA-1007")
    kl.add_exam(a, PSMA, ["PSMA PET"])
    kl.add_rp(b, "[18F]Other-1")                                       # 병원 B 는 같은 임시 번호 F-90 을 다른 약에 씀
    kl.add_rp(b, "[18F]PSMA 1007")                                     # 같은 약을 다른 표기·다른 임시 번호(F-91)로
    kl.add_exam(b, {**PSMA, "rp": "[18F]PSMA 1007"})
    req = kl.request(a, "nm@example.org")
    rv = kl.review(req, book)
    assert rv["approvable"] and [i["verdict"] for i in rv["items"]] == ["ok", "ok"]
    change = kl.to_changes(req, "1.0.1", "2026-12-09", book=book)
    new, diffs = knmip.apply(book, change)
    rp = next(it for it in new["attributes"]["Radiopharmaceuticals"] if it["name"] == "[18F]PSMA-1007")
    entry = new["entries"][-1]
    assert not kl.is_provisional(rp["id"]) and entry["knmip_id"] == "P053" and entry["code"].startswith(rp["id"] + ".")
    assert "신설" in knmip.release_notes(change, diffs)
    new["_ids"] = {s: {it["name"].casefold(): it["id"] for it in reversed(items)} for s, items in new["attributes"].items()}
    # 병원 A: 임시 → 정식으로 이어짐(옛 코드 → 새 코드, 병원 검사명도 함께)
    done = kl.reconcile(a, new)
    assert [(d["kind"], d["was"]) for d in done] == [("rp", "F-90"), ("exam", "F-90.xxxxxxxx.W00SuuPCTxuuxxx.xxxxxxxx")]
    assert done[1]["now"] == entry["code"] and done[1]["local_names"] == ["PSMA PET"] and a["entries"] == []
    # 병원 B 가 나중에 신청하면: 같은 약은 "이미 있음", 다른 약만 새로 등록 대상
    rv_b = kl.review(kl.request(b), new)
    assert [(i["name"], i["verdict"]) for i in rv_b["items"]] == [
        ("[18F]Other-1", "ok"), ("[18F]PSMA 1007", "exists"), ("[18F]PSMA-1007 Torso PET/CT", "exists")]
    done_b = kl.reconcile(b, new)
    assert {d["kind"] for d in done_b} == {"rp", "exam"} and [it["name"] for it in b["attributes"]] == ["[18F]Other-1"]
    # 정식 번호로 임시 구간을 쓰려 하면 막힌다
    bad = {**change, "changes": [{"op": "add_attribute", "sheet": "Radiopharmaceuticals",
                                 "item": {"name": "[18F]X", "id": "F-95"}, "reason": "x"}]}
    with pytest.raises(ValueError, match="임시 번호 전용"):
        knmip.apply(book, bad)
