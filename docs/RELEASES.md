# KNMIP Codebook 릴리스 노트

선량조사용 영상검사 분류 및 명칭. 이 파일은 변경 목록(`knmip_changes_v*.json`)에서 자동으로 만든다 — 직접 고치지 않는다.
원칙: 공개한 판본은 고치지 않는다 · 식별 번호(KNMIPID)는 다시 쓰지 않는다 · 항목은 지우지 않고 폐기한다.

## 1.1 — 2026-12-08 (개정안 — 학회 승인 전)

1.0(2021 이사회 승인본)을 프로그램으로 옮기면서 찾은 표기 오류·겹침과, 심평원 수가 목록·청구 통계로 확인한 EDI 대응 오류를 바로잡은 개정안. 검사의 뜻이 바뀌는 변경은 없다(겹친 항목은 폐기하고 대체 항목을 적음).

### 속성 표

- Modality: `SEPCT` → `SPECT` — 표기 오류 정정(SEPCT → SPECT)
- Modality: `Bone Densinometry` → `Bone Densitometry` — 표기 오류 정정(Densinometry → Densitometry)
- Radiopharmaceuticals: `[18F]Fluoropranol` → `[18F]Florapronol` — 표기 오류 정정(플로라플로놀의 영문 표기 Florapronol)
- Purpose: `Venograpy` → `Venography` — 표기 오류 정정(Venograpy → Venography)
- Pharmaceuticals: `T3 Supression` → `T3 Suppression` — 표기 오류 정정(Supression → Suppression)
- View: `Saggital` → `Sagittal` — 표기 오류 정정(Saggital → Sagittal)
- Radiopharmaceuticals: `[99mTc]Tc-HDP` 번호 → `Tc20` — 속성 번호 겹침 해소: [99mTc]Tc-MDP 와 [99mTc]Tc-HDP 가 같은 번호 Tc00 을 쓰고 있었음(HDP 로 검사명을 만들면 MDP 와 코드가 같아짐) — HDP 에 새 번호

### 검사명칭

**부위 정정: NaF 세 항목의 부위가 학회 통계 명칭·EDI 와 한 칸씩 어긋나 있었음(Wholebody 가 Torso 로, Regional 이 Whole body 로)** — 2개

- `P027`: [18F]NaF Torso PET/CT → [18F]NaF Whole body PET/CT · 코드 `F-08.xxxxxxxx.W00SuuPCTxuuxxx.xxxxxxxx` → `F-08.xxxxxxxx.W01SuuPCTxuuxxx.xxxxxxxx`
- `P025`: [18F]NaF Whole body PET/CT → [18F]NaF Regional PET/CT · 코드 `F-08.xxxxxxxx.W01SuuPCTxuuxxx.xxxxxxxx` → `F-08.xxxxxxxx.R00SuuPCTxuuxxx.xxxxxxxx`

**표기 오류 정정(플로라플로놀의 영문 표기 Florapronol)** — 1개

- `P017`: [18F]Fluoropranol Brain PET/CT → [18F]Florapronol Brain PET/CT

**식별 번호 겹침 해소: 한 번호를 콜로이드와 피테이트 두 항목이 함께 쓰고 있었음(피테이트 쪽에 새 번호)** — 2개

- `GI15`: 번호 `GI00` → `GI15` · [99mTc]Tc-Phytate Liver Scan
- `GI17`: 번호 `GI02` → `GI17` · [99mTc]Tc-Phytate Liver SPECT/CT

**표기 오류 정정(SEPCT → SPECT)** — 42개

- `GI01`: 99mTc-labelled Colloid Liver SEPCT → 99mTc-labelled Colloid Liver SPECT
- `GI16`: 번호 `GI01` → `GI16` · [99mTc]Tc-Phytate Liver SEPCT → [99mTc]Tc-Phytate Liver SPECT
- `GI04`: 99mTc-labelled RBC Hemangioma SEPCT → 99mTc-labelled RBC Hemangioma SPECT
- `Th15`: [99mTc]Tc-MIBI Parathyroid SEPCT → [99mTc]Tc-MIBI Parathyroid SPECT
- `Nr03`: [99mTc]Tc-HMPAO Brain Perfusion SEPCT → [99mTc]Tc-HMPAO Brain Perfusion SPECT
- `Nr04`: [99mTc]Tc-HMPAO Brain Baseline for Diamox SEPCT → [99mTc]Tc-HMPAO Brain Baseline for Diamox SPECT
- `Nr06`: [99mTc]Tc-HMPAO Brain SEPCT W/ Diamox → [99mTc]Tc-HMPAO Brain SPECT W/ Diamox
- `Nr07`: [123I]FP-CIT Brain SEPCT → [123I]FP-CIT Brain SPECT
- `MS03`: [99mTc]Tc-MDP Bone SEPCT → [99mTc]Tc-MDP Bone SPECT
- `MS07`: [99mTc]Tc-HMPAO labelled WBC SEPCT → [99mTc]Tc-HMPAO labelled WBC SPECT
- `MS10`: [67Ga]Ga SEPCT → [67Ga]Ga SPECT
- `UR07`: [99mTc]Tc-DMSA Kidney SEPCT → [99mTc]Tc-DMSA Kidney SPECT
- `CV00`: [201Tl]Tl Myocardial Stress/Rest SEPCT W/ Adenosine → [201Tl]Tl Myocardial Stress/Rest SPECT W/ Adenosine · EDI `HC305` → `HC292/HC302/HC303`
- `CV01`: [201Tl]Tl Myocardial Stress/Rest SEPCT W/ Dobutamine → [201Tl]Tl Myocardial Stress/Rest SPECT W/ Dobutamine · EDI `HC305` → `HC297/HC298/HC304/HC305`
- `CV02`: [201Tl]Tl Myocardial Stress only SEPCT W/ Adenosine → [201Tl]Tl Myocardial Stress only SPECT W/ Adenosine · EDI `None` → `HC297/HC298/HC304/HC305`
- `CV04`: [99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Adenosine → [99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Adenosine · EDI `HC305` → `HC292/HC302/HC303`
- `CV05`: [99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Dobutamine → [99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Dobutamine · EDI `HC305` → `HC297/HC298/HC304/HC305`
- `CV06`: [99mTc]Tc-MIBI Myocardial Stress only SEPCT W/ Adenosine → [99mTc]Tc-MIBI Myocardial Stress only SPECT W/ Adenosine · EDI `None` → `HC297/HC298/HC304/HC305`
- `CV08`: [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SEPCT W/ Adenosine → [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Adenosine · EDI `HC305` → `HC292/HC302/HC303`
- `CV09`: [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SEPCT W/ Dobutamine → [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Dobutamine · EDI `HC305` → `HC297/HC298/HC304/HC305`
- `CV10`: [99mTc]Tc-Tetrafosmin Myocardial Stress only SEPCT W/ Adenosine → [99mTc]Tc-Tetrafosmin Myocardial Stress only SPECT W/ Adenosine · EDI `None` → `HC297/HC298/HC304/HC305`
- `CV11`: [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Adenosine → [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Adenosine · EDI `HC305` → `HC292/HC302/HC303`
- `CV12`: [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Dobutamine → [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Dobutamine · EDI `HC305` → `HC297/HC298/HC304/HC305`
- `CV13` 폐기: [99mTc]Tc-MIBI Myocardial Stress only SPECT W/ Adenosine
- `CV14`: [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SEPCT W/ Adenosine → [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Adenosine · EDI `HC305` → `HC292/HC302/HC303`
- `CV15`: [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress only SEPCT W/ Dobutamine → [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Dobutamine · 코드 `Mx01.xxxxxxxx.O09SSoSPTxSoxBx.xxxxxxxx` → `Mx01.xxxxxxxx.O09SSRSPTxSRxBx.xxxxxxxx` · EDI `HC305` → `HC297/HC298/HC304/HC305`
- `CV16` 폐기: [99mTc]Tc-Tetrafosmin Myocardial Stress only SPECT W/ Adenosine
- `CV17`: [201Tl]Tl Myocardial Rest only SEPCT → [201Tl]Tl Myocardial Rest only SPECT · EDI `HC302` → `HC292/HC302/HC303`
- `CV18`: [99mTc]Tc-MIBI Myocardial Rest only SEPCT → [99mTc]Tc-MIBI Myocardial Rest only SPECT · EDI `None` → `HC292/HC302/HC303`
- `CV19`: [99mTc]Tc-Tetrafosmin Myocardial Rest only SEPCT → [99mTc]Tc-Tetrafosmin Myocardial Rest only SPECT · EDI `None` → `HC292/HC302/HC303`
- `CV20`: [201Tl]Tl Myocardial Stress/Rest SEPCT W/ Adenosine + Delayed → [201Tl]Tl Myocardial Stress/Rest SPECT W/ Adenosine + Delayed
- `CV21`: [99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Adenosine + Delayed → [99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Adenosine + Delayed
- `CV22`: [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SEPCT W/ Adenosine + Delayed → [99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Adenosine + Delayed
- `CV23`: [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SEPCT W/ Adenosine + Delayed → [201Tl]Tl/[99mTc]Tc-MIBI Myocardial Stress/Rest SPECT W/ Adenosine + Delayed
- `CV24`: [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SEPCT W/ Adenosine + Delayed → [201Tl]Tl/[99mTc]Tc-Tetrafosmin Myocardial Stress/Rest SPECT W/ Adenosine + Delayed
- `CV28`: 99mTc-labelled RBC Heart Blood Pool SEPCT gated → 99mTc-labelled RBC Heart Blood Pool SPECT gated
- `CV32`: 99mTc-labelled MAA Lung Perfusion SEPCT → 99mTc-labelled MAA Lung Perfusion SPECT
- `TM02`: [99mTc]Tc-Phytate Sentinel Lymphangio graphy + SEPCT → [99mTc]Tc-Phytate Sentinel Lymphangio graphy + SPECT
- `TM06`: [123I]MIBG Tumor SEPCT → [123I]MIBG Tumor SPECT
- `TM09`: [67Ga]Ga Tumor SEPCT → [67Ga]Ga Tumor SPECT
- `TM12`: [99mTc]Tc-MIBI Tumor SEPCT → [99mTc]Tc-MIBI Tumor SPECT
- `TM15`: [111In]In-Octreotide Tumor SEPCT → [111In]In-Octreotide Tumor SPECT

**이름 앞 공백 제거: 방사성의약품이 이름에 나오지 않는 검사(위 배출·출혈 등)의 표준명칭이 공백으로 시작하던 것** — 17개

- `GI08`:  Esophageal Transit Time Scan → Esophageal Transit Time Scan
- `GI09`:  Gastric Emptying Time Scan → Gastric Emptying Time Scan
- `GI10`:  GI Bleeding Scan → GI Bleeding Scan
- `GI11`:  Meckel's Diverticulum Scan → Meckel's Diverticulum Scan
- `GI12`:  Salivary gland Scan → Salivary gland Scan
- `GI13`:  Lacrimal duct Scan → Lacrimal duct Scan
- `GI14`:  Other GI system Scan → Other GI system Scan
- `Th10`:  Thyroid Washout Scan W/ KClO4 → Thyroid Washout Scan W/ KClO4
- `Th12`:  Thyroid Scan W/ TSH Stimulation → Thyroid Scan W/ TSH Stimulation
- `Th17`:  Other Endocrine system Scan → Other Endocrine system Scan
- `Nr08`:  Other Neurology system Scan → Other Neurology system Scan
- `MS13`:  Other Musculoskeletal system Scan → Other Musculoskeletal system Scan
- `UR10`:  Peno gram → Peno gram
- `UR11`:  Salpingo gram → Salpingo gram
- `UR12`:  Otrher Urology system Scan → Otrher Urology system Scan
- `CV40`:  Other Cardiorespiratory system Scan → Other Cardiorespiratory system Scan
- `TM17`:  Other Oncologic Scan → Other Oncologic Scan

**표기 오류 정정(Supression → Suppression)** — 1개

- `Th11`:  Thyroid Scan W/ T3 Supression → Thyroid Scan W/ T3 Suppression

**표기 오류 정정(Densinometry → Densitometry)** — 1개

- `MS12`:  Bone Densinometry → Bone Densitometry · EDI `HC341` → `HC341/HC342`

**표기 오류 정정(Venograpy → Venography)** — 2개

- `CV35`: [99mTc]TcO4- Upper Extremity Venograpy → [99mTc]TcO4- Upper Extremity Venography
- `CV36`: [99mTc]TcO4- Lower Extremity Venograpy → [99mTc]TcO4- Lower Extremity Venography

### 이번에 고치지 않은 것 (확인 필요)

- 심근 SPECT 부하/휴식 줄(CV00·CV01 등)의 이름에 붙은 부하 약물(Adenosine / Dobutamine)은 원래 학회 통계의 휴식/부하 두 줄을 구분하려고 쓴 것이라 뜻이 맞지 않는다(휴식 줄은 약물과 무관). EDI 는 1.1 에서 바로잡았고, 이름·속성 구조는 다음 개정에서 다룬다 — 한 검사를 휴식+부하 두 청구로 나타내는 방식(EDI '+')을 포함해.
- 코드의 본 검사 부분에 목적 ID 가 두 번 들어가고, 앞 촬영의 장비가 이름에 ID 로 들어간다. 이미 승인된 코드 모양이라 그대로 두었다.
- 2021년 이후 새로 쓰이는 방사성의약품·보험 EDI 코드 변경은 아직 반영하지 않았다.

## 1.0 — 2021-12-08 (승인)

대한핵의학회 제25대 6차 정기이사회(2021-12-08), 선량조사용. 검사명칭 180개, 속성 표 11개.
2021년 TFT 검토용 엑셀을 그대로 옮긴 기준본(이름·코드가 엑셀 수식 결과와 일치).
