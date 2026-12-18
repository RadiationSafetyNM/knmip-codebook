# KNMIP Codebook — 선량조사용 영상검사 분류 및 명칭

핵의학 영상검사의 표준명칭을 **속성의 조합**으로 만드는 체계입니다(Korea Nuclear Medicine Imaging Procedure Codebook).
대한핵의학회 제25대 6차 정기이사회(2021-12-08)에서 **선량조사용**으로 승인되었습니다.

- 병원이 쓰는 검사명은 그대로 둡니다. 선량 자료를 모을 때만 이 표준명칭으로 바꿉니다.
- 조회: <https://radiationsafetynm.github.io/knmip-codebook/>
- 바뀐 점: [릴리스 노트](docs/RELEASES.md)

## 판본

| 판본 | 상태 | 내용 |
|---|---|---|
| 1.0 | 승인 (2021-12-08) | 2021년 검토용 엑셀을 그대로 옮긴 기준본. 검사명칭 180개, 속성 표 11개 |
| 1.1 | 개정안 — 학회 승인 전 | 표기 오류 정정, NaF 부위 정정, 식별 번호 겹침 해소 |

태그 `v1.0` 은 승인본, `v1.1-rc1` 처럼 `-rc` 가 붙은 태그는 승인 전 개정안입니다.

## 이름과 코드가 만들어지는 방식

```
이름 = 방사성의약품 + [앞 촬영] + 본 검사(부위 · 획득방법 · 목적 · 장비 · 조영제 · 게이팅 · 약물 · 도뇨) + [뒤 촬영]
예   = [18F]FDG Torso PET/CT            코드 F-00.xxxxxxxx.W00SuuPCTxuuxxx.xxxxxxxx
```

해당 없음·미지정인 속성은 이름에서 빠집니다. 같은 속성을 고르면 누가 만들어도 같은 이름과 코드가 나옵니다.

## 개정 원칙

1. 공개한 판본 파일은 고치지 않습니다.
2. 식별 번호(KNMIPID)는 다시 쓰지 않습니다. 항목은 지우지 않고 폐기 표시와 대체 항목을 남깁니다.
3. 모든 변경은 사유와 함께 변경 목록(`src/knmip/data/knmip_changes_v*.json`)에 적습니다. 새 판본 파일과 릴리스 노트는 변경 목록에서 자동으로 만듭니다(`uv run python scripts/release.py 1.1`).
4. 코드가 정정되면 옛 코드와 새 코드가 릴리스 노트에 함께 남습니다.

## 병원에서 새 방사성의약품·검사명이 필요할 때 (로컬 규칙)

코드북에 없는 것은 병원이 규칙대로 직접 만들어 **임시로 바로 쓰고**, 등록을 신청합니다. 인터넷이 없어도 됩니다.

```
knmip find FP-CIT                                   # 이미 있는지 찾기
knmip values region --find skull                    # 고를 수 있는 값 보기
knmip new-rp "[18F]PSMA-1007" --site 우리병원       # 임시 방사성의약품 → 임시 번호 F-90
knmip new-exam --rp "[18F]PSMA-1007" --region Torso --modality PET/CT --local-name "PSMA PET-CT"
knmip check                                         # 규칙 점검
knmip request request.json --contact 담당자연락처   # 등록 신청 파일
knmip update                                        # 새 판본을 받은 뒤 임시 값을 정식 값에 잇기
```

- 병원이 새로 만들 수 있는 속성은 방사성의약품뿐입니다. 부위·장비·목적 등은 코드북에 있는 값에서 고릅니다.
- 방사성의약품 이름은 EANM 표기 `[질량수+원소]화합물` 을 따릅니다.
- 임시 번호는 90~99 입니다(정식 번호는 이 구간을 쓰지 않습니다). 임시 번호는 그 병원 안에서만 뜻이 있습니다.
- 표기만 다른 같은 이름은 중복으로 막고, 비슷한 이름은 경고로 알립니다.
- 신청 파일에는 병원 이름, 담당자 연락처, 임시 항목, 병원 검사명만 들어갑니다. 환자 정보는 없습니다.

신청 파일은 조회 웹페이지의 「등록 신청」에서 제출합니다. **신청은 승인된 회원만** 할 수 있습니다(조회는 누구나).

- 회원은 아이디·비밀번호만으로 가입합니다(실명·이메일 없음). 가입할 때 **복구 코드**를 한 번 보여 주며, 비밀번호를 잊으면 이 코드로만 다시 정합니다.
- 승인은 회원이 관리자에게 메일로 아이디를 알려 요청합니다. 관리자는 메일의 개인정보를 기록하지 않고 승인 뒤 메일을 지웁니다.
- 학회 회원 여부는 본인 신고를 믿고, 문제가 있는 회원은 퇴출합니다. 퇴출한 사람의 메일 주소만 해시로 남겨 같은 주소의 재가입 요청을 알아봅니다.
- 로그인·복구 5번 실패하면 15분 잠금, 회원당 하루 신청 5건, 30일 안에 승인되지 않은 가입은 지웁니다.

중앙에서는 같은 검사를 다시 돌립니다(`knmip review request.json`). 중복과 오류가 없으면 승인 가능으로 판정되고,
승인된 항목은 변경 목록이 되어 다음 판본에 들어갑니다.

## 관리자: 신청 처리

접수함은 Supabase 표 `knmip_requests` 입니다(`supabase/` 의 SQL). 정본은 이 저장소이고 접수함에는 신청과 처리 상태만 있습니다.
관리자 PC 에 환경 변수 `KNMIP_SUPABASE_URL` · `KNMIP_SUPABASE_SECRET_KEY` 를 두고:

승인·반려는 관리자만 할 수 있습니다. 역할은 환경 변수(또는 저장소의 `.env`)에 메일 주소로 적습니다 —
`KNMIP_DEVELOPER_EMAILS`(개발자) · `KNMIP_ADMIN_EMAILS`(관리자) · `KNMIP_USER_EMAIL`(이 PC 의 사용자, 비우면 개발자가 한 명일 때 그 사람).
당분간은 개발자가 관리자를 겸합니다. 처리한 사람은 처리 기록에만 남고(접수함 `decided_by` — `supabase/006`, 후보 파일),
공개되는 판본·변경 목록·웹페이지에는 들어가지 않습니다.

승인은 두 단계입니다. ① 관리자 승인 — 후보·신청 한 건마다. 승인한 날이 변경 목록의 `approved_on` 을 거쳐 항목의 `approved_date` 로 남습니다.
② 이사회 승인 — 판본 하나마다. `uv run python scripts/release.py 1.2 --board-date 2027-01-20 --board-meeting "제27대 12차 정기이사회"` 가
변경 목록에 `board`(날짜·회의 이름)를 적고 상태를 「승인」으로 바꿉니다. 웹페이지는 새 항목에 「관리자 승인 날짜 · 이사회 승인 날짜(또는 승인 전)」를 보여 줍니다.

```
knmip inbox members                 # 회원 목록 (승인 대기 포함)
knmip inbox member-approve --user 아이디 [--email 요청메일주소]   # 승인 (메일 주소는 퇴출자 대조에만 쓰고 저장 안 함)
knmip inbox member-ban --user 아이디 --note 사유 [--email 주소]  # 퇴출 (주소는 해시로만)
knmip inbox                         # 신청 목록
knmip inbox review --id 접수번호    # 검사 (ok · exists · similar · error)
knmip inbox approve --id 접수번호   # 승인 (승인 가능 판정만) / reject --note 사유
knmip inbox changes --version 1.2   # 승인된 신청을 모아 변경 목록 파일로
uv run python scripts/release.py 1.2 && knmip inbox merged --version 1.2
```

## 설치

```
uv tool install git+https://github.com/RadiationSafetyNM/knmip-codebook      # 명령 knmip
```

파이썬에서: `import knmip; knmip.entries()` · `knmip.compose(picks)` · `knmip.check()`.

## 알려 둘 점

- 1.0 은 승인 당시 엑셀을 그대로 옮긴 것이라 표기 오류(SEPCT 등)와 겹침이 그대로 들어 있습니다. 정정은 1.1 개정안에 있습니다.
- 이용 조건(라이선스)은 대한핵의학회가 정하기 전입니다. 그때까지는 조회와 선량조사 목적의 사용을 전제로 합니다.
- 2021년 이후 새로 쓰이는 방사성의약품과 보험 EDI 코드 변경은 아직 반영되지 않았습니다.
