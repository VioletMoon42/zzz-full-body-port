---
name: zzz-full-body-port
description: >-
  Audit and port full-body (upper body, neck and Face-Body seam, lower body) skin and
  tight-garment meshes for Zenless Zone Zero (ZZZ) ZZMI/XXMI mods. Covers clavicle aux and
  arm-twist preservation, the Head-weighted face-rim weld, COLOR.A neck transition,
  Skn_Pelvis modern rig A/B candidates, 4-bone weight recipes, COLOR.RGBA and TEXCOORD1
  rules, and read-only NumPy buffer auditing (audit_full_body.py). Detects rig generation
  by bone names; legacy Pelvis_L/R rigs get only the shared checks. Not for cloth-physics
  skirts, facial expressions, hair, weapons, or other games (WWMI).
  Triggers on 젠존제/ZZZ 전신 이식, 바디 이식, 목 이음매, 목 벌어짐, 목 색 띠, 쇄골 웨이트, 어깨 찌그러짐,
  팔뚝 꼬임, 캔디래퍼, 가슴골 외곽선, 골반 웨이트, 고간 패임, 엉덩이 납작, 버텍스 컬러, 외곽선 얼룩.
---

# ZZZ 전신(상체·목·하체) 바디·의상 이식 스킬 (`zzz-full-body-port`)

> **투명성 고지**: 비공식 팬 분석 자료이며 **Kanou Sakura(狩野樱, 팬스좌)·HoYoverse와 무관하고 제휴·감수·승인을 받지 않았습니다.** 게임 파일과 모드 에셋은 들어 있지 않고, 분석과 정리에 AI를 함께 썼습니다. 원작 16종의 본 이름은 모두 게임 뼈대에 직접 연결했습니다. 권장값은 모두 **인게임 확인이 필요합니다.**

수치표, 실험 결과, 구역별 4뼈 템플릿은 [references/fullbody-svd-and-recipes.md](references/fullbody-svd-and-recipes.md)에 있습니다. 웨이트를 직접 배합하거나 근거를 설명할 때 읽으세요.

## 적용 범위

| 대상 | 대상 아님 |
|---|---|
| ZZZ 캐릭터의 피부와 밀착 의상 (상체, 목, 하체) | 치마·코트·망토·리본 등 물리 본 비중 `25%` 이상인 정점 |
| 몸 쪽 얼굴 경계와 목 `COLOR.A` | 얼굴 표정, 머리카락, 무기, 이펙트 |
| 골반 보조본 A/B 규칙은 **신형 골격만** | 다른 게임(WWMI 등)의 버퍼 |

**골격은 출시 버전이 아니라 본 이름으로 판별합니다.**

| 판별 | 본 이름 | 처리 |
|---|---|---|
| `skn_pelvis_modern` (신형) | `Skn_*_Pelvis_01~04`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake` | 전체 규칙 적용. 1.5 아스트라, 1.6 트리거, 1.7 비비안도 신형 |
| `legacy_pelvis_lr` (구형) | `Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*` | 상체·목·공통 검사만. 골반 A/B 규칙 금지. 원작 16종 중 **미야비, 시저** 2종 확인 |
| `zzz_upper_only` | 골반 시그니처 없이 상체 본만 있음 | 상체 컴포넌트. `--scope upper` 또는 `neck` |
| `wwmi_external`, `mixed_unsupported`, `unknown` | `Bip001_Leg_L/R_B/F/M` 등 | **중단하고 사용자에게 알림** |

쇄골 보조본은 골반 세대와 별개입니다. `A/B/C`, `A`만(트리거), `Fix`(제인), 없음(야나기·시저·미야비)이 모두 있으니 따로 확인합니다.

---

## ZZZ 고유 사전지식

블렌더 기본 기능은 안다고 보고 ZZZ에서만 만나는 것만 적습니다.

### 1. 버텍스 그룹은 정수 번호뿐이다

ZZMI 버퍼에는 본 이름이 없습니다. 번호는 **캐릭터마다, 같은 캐릭터라도 컴포넌트마다** 다릅니다. 이름표(`palette_to_bone.json`)가 없으면 아래로 추정하고, 결과를 반드시 "추정"이라고 말합니다.

```bash
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups
```

| 부위 | Weight Paint에서 보이는 모양 | 본 | 처리 |
|---|---|---|---|
| 상체 | 쇄골~어깨 한쪽을 넓게 | `Bip001_L/R_Clavicle` | 주축 |
| 상체 | 어깨 뚜껑에 작게 | `Skn_L/R_Clavicle_A` | 보존 |
| 상체 | 목 옆~승모근 | `Skn_L/R_Clavicle_B` | 보존 |
| 상체 | 쇄골 앞~겨드랑이 앞~윗가슴 | `Skn_L/R_Clavicle_C` | 보존 |
| 상체 | 상완·전완을 토막토막 감싸는 띠 | `UpArm_Twist*`, `ForeArm_Twist*` | 보존 |
| 상체 | 한쪽 가슴 안의 여러 조각 | `Skn_L/R_Chest_Cj_*` | 보존 |
| 목 | 목기둥을 고리처럼 | `Bip001_Neck` | 얼굴 경계 침범 금지 |
| 목 | 턱 밑·귀 뒤 테두리가 `1.0` | `Bip001_Head` | 경계 `100%` |
| 하체 | 골반 전체 + 고간 정중앙, 좌우 대칭 | `Bip001_Pelvis` | 이관 목적지 |
| 하체 | 고간 앞 한쪽에만 작게 | `Skn_L/R_Pelvis_01` | A/B 대상 |
| 하체 | 엉덩이 볼 중앙에 둥글게 | `Skn_L/R_Pelvis_04` | **삭제 금지** |
| 하체 | 엉밑선~허벅지 뒤 | `Skn_L/R_RouTui` | **삭제 금지** |
| 하체 | 허벅지를 길게 | `Bip001_L/R_Thigh`, `Thigh_Twist*` | 주축 |

정확한 이름표는 [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)의 메뉴 4로 뽑을 수 있다고 안내합니다(설치된 게임, Blender, ZZMI 덤프 필요).

### 2. 목 이음매가 `Body`에 없는 캐릭터가 있다

| 캐릭터 | 목 이음매 컴포넌트 |
|---|---|
| 미야비, 유즈하 | `Legs` |
| 트리거, 야나기 | `Hair` |
| 아스트라 | `Torso` |
| 나머지 원작 11종 | `Body` |

표에 없는 캐릭터는 추측하지 말고 얼굴 테두리와 맞닿는 컴포넌트를 찾습니다. 이음매는 목을 가로로 두르는 고리가 아니라 **턱 밑 → 귀 뒤 → 관자놀이**의 가면 테두리입니다.

### 3. `min_sv`는 피부 눌림이 아니다

`min_sv`는 본 하나가 가장 세게 누르는 방향의 배율입니다(`1.0` 안 눌림, `0.05`는 95% 납작). 실제 피부는 웨이트 배합에 따라 다르므로 의심할 본을 찾는 데만 씁니다.

### 4. `COLOR.RGBA`와 감마 함정

| 채널 | 역할 | 시작값 `[권장]` |
|---|---|---|
| `R` | 외곽선 두께, `0`이면 없음 | 불투명 피부·밀착 의상 `85~102`, 가슴골 `50~65`. 망사·레이스·파이핑·겹친 안쪽만 `0` |
| `G` | 외곽선 깊이 보정 | `128` (`127~128`이 영점) |
| `B` | 음영 비트마스크. Bit 5는 `(B & 0x20) != 0` | `0` |
| `A` | **목 전환** | 목 아래는 `0`, 얼굴 경계 아래 약 `40mm`는 **공식 몸 메시에서 복사** |

- 공식 순정의 `A`는 경계 `40mm` 아래부터 올라 경계에서 `255`에 가까워집니다(16종 중앙값). 위치로 보아 얼굴과 몸의 음영을 잇는 마스크로 추정하지만 셰이더 동작은 검증하지 않았습니다.
- **`A`를 전부 `0`으로 채우지 않습니다.** 하체 표준값 `(R, 128, 0, 0)`을 목까지 칠하는 실수가 가장 흔합니다.
- Blender의 `BYTE_COLOR`/`FLOAT_COLOR`, `POINT`/`CORNER` 설정에 따라 sRGB↔Linear 변환이 걸려 `128`이 `188`이나 `55` 근처로 바뀝니다. **내보낸 `.buf`의 `uint8` 바이트로** 확인합니다.
- `R` 평균을 말할 때는 `R>0`만 센 값과 전체 평균을 구분합니다.

---

## `DO NOT` 10가지

1. **DO NOT — 구형 골격에 신형 골반 규칙을 쓰지 않는다.** `Pelvis_L/R`, `Thigh_fix*`는 `Pelvis_01`, `Pelvis_04`, `FixN`의 다른 이름이 아닙니다.
2. **DO NOT — 쇄골·팔꿈치·무릎 보조본과 팔 트위스트를 지우거나 통째로 합치지 않는다.** 트위스트를 합치자 측정 가능한 15종 중 12종에서 상완이 가늘어졌습니다. v3.0 16/16 풀 모션 실험에서 보조본을 주축에 합치면 쇄골은 어깨가 `9.6~31.2mm`, 팔꿈치(`n=14`)는 `14.2~100.4mm`(중앙 `56.0mm`), 무릎(`n=16`)은 16종 전원 `60.7~107.5mm`(중앙 `67.1mm`) 원본에서 벗어났습니다. 단, 쇄골·팔꿈치·무릎 모두 이관 시 면적 눌림 자체는 줄어드는 경우가 많으므로 **"남겨야 덜 찌그러진다"고 설명하지 않습니다.** 유지 이유는 관절 껍질의 공식 형태 보존입니다. 선별 A/B 이관 대상은 신형 골반 앞쪽 `Pelvis_FixN`/`Pelvis_01`뿐입니다.
3. **DO NOT — 얼굴 경계에 `Head`와 `Neck`을 섞지 않는다.** `50/50`이면 고개를 돌릴 때 16종 모두 벌어졌고 최대 틈새 중앙값이 `77.3mm`였습니다. 경계는 `Bip001_Head` `100%`입니다. 정지 화면에서는 틈이 보이지 않습니다.
4. **DO NOT — `Pelvis_04`, `RouTui`, `Thigh_Shake`를 지우지 않는다.** 골반 보조본을 일괄 삭제하고 재정규화하자 신형 14종 중 8종에서 고간이, 9종에서 엉덩이 뒤 볼륨이 나빠졌습니다.
5. **DO NOT — `Pelvis_Fix`와 `Pelvis_FixN`을 같은 본으로 다루지 않는다.**
   - `Skn_*_Pelvis_FixN`(레미엘): 1탄 측정에서 늘 `0.059×`. `Bip001_Pelvis`로 이관, 감사기 `FAIL`.
   - `Skn_*_Pelvis_Fix`(이드하리): 154클립에서 **Tier 1 압축 본으로 확정**(최소 `0.0573×`). 하지만 `0.1×` 아래로 눌리는 것은 `6~7%` 프레임뿐인 가변 본이라 감사기 `WARN`. 고간 정면 최악값은 이 본을 옮겨도 그대로였으니 `Pelvis_01`부터 비교합니다.
6. **DO NOT — 관찰, 실험, 권장을 섞지 않는다.** 아래 표현은 쓰지 않습니다.
   - "원작은 `Pelvis_01`을 `0`으로 지웠다" → 신형 14종 생존율 `17.5~105.5%`, 중앙값 `50.6%`
   - "`Pelvis_01`을 옮기면 고간이 해결된다" → 8종 개선, 6종 변화 없음
   - "원작자가 이렇게 의도했다" → 의도는 알 수 없음
   - 관찰된 실루엣 수치를 합격선으로 쓰거나 그에 맞춰 체형을 고치는 것
7. **DO NOT — `COLOR` 값을 한꺼번에 덮어쓰지 않는다.** 얼굴·무기·다른 게임 버퍼와 일반 머리 정점은 제외하고, 목의 `COLOR.A`는 순정 해당 컴포넌트에서 복사합니다(트리거·야나기처럼 목 이음매가 `Hair`에 있는 캐릭터는 그 목 이음매 정점에만 `COLOR.A` 복사를 예외 허용).
8. **DO NOT — 물리 천 정점을 `Bip001_Pelvis`나 `Spine`으로 합치지 않는다.** 물리 본 비중 `25%` 이상은 작업 대상에서 뺍니다.
9. **DO NOT — 모든 파츠 경계의 노멀을 똑같이 처리하지 않는다.** 이어지는 피부, 단차, 겹친 메시로 나눕니다(Step 4).
10. **DO NOT — 검사하지 않은 것을 `PASS`로, 게임에서 보지 않은 것을 "완료"로 보고하지 않는다.** `NOT_EVALUATED`, `INCONCLUSIVE`, `UNSUPPORTED_RIG`, `INSPECT_ONLY_ESTIMATED`는 통과가 아닙니다. 감사기가 `PASS`여도 **"인게임 확인 필요"**라고 씁니다.

---

## 5단계 작업 순서

모든 작업은 **원본을 복제한 작업본**에서 합니다. 이미 멀쩡한 부위는 건드리지 말고, 사용자가 말한 증상과 관련된 단계부터 진행합니다.

### Step 1. 준비와 리그 판별

1. 모든 컴포넌트의 파일과 `.fmt`를 확인합니다. 표준은 `Position` stride 40, `Blend` stride 32(`float32×4` + `uint32×4`), `COLOR` `R8G8B8A8_UNORM`입니다. 다르면 [profiles/zzz_fullbody_layout.example.json](profiles/zzz_fullbody_layout.example.json)을 복사해 고칩니다.
2. 컴포넌트마다 이름표를 준비합니다. **다른 컴포넌트의 이름표를 넣지 않습니다.**
3. 골반 골격, 쇄골 보조본 종류, 목 이음매 컴포넌트를 적습니다.
4. 정보가 부족하면 지어내지 말고 사용자에게 묻습니다.

### Step 2. 상체: 쇄골, 팔, 가슴

1. 대상 캐릭터의 순정 몸에서 물리 천을 숨기고 `Data Transfer` → `Vertex Groups` → `Nearest Face Interpolated`로 옮깁니다.
2. 쇄골 보조본과 상완·전완 트위스트가 **좌우 모두** 있는지 확인합니다. 외부 메시를 옮길 때 가장 먼저 사라집니다. 대상 팔레트에 없는 본은 만들지 않습니다.
3. `|X| > 8mm`에서 반대쪽 본을 지웁니다. 가슴골 정중앙의 좌우 섞임은 정상입니다.
4. 어깨와 겨드랑이를 먼저, 팔꿈치는 마지막에 다듬습니다. 팔꿈치는 원작에서도 급한 경계가 가장 많은 구역입니다.
5. 팔을 크게 들 때 어깨가 실제로 접혀 보이면, 그때만 `Clavicle_B`를 옮긴 후보를 따로 만들어 비교합니다.

### Step 3. 목과 얼굴 경계

1. 목 이음매가 있는 컴포넌트에서, 공식 몸 메시의 가면 테두리 정점을 찾습니다.
2. 새 메시의 테두리를 **게임에서 실제로 쓸 얼굴**에 맞춥니다. 얼굴 모드를 함께 쓴다면 그 얼굴이 기준입니다. 목표 간격은 `0.3mm` 이내입니다.
3. 테두리 정점은 `Bip001_Head` `1.0`으로 두고 잠급니다. 아래쪽에서 `Head → Neck → Spine2`로 넘깁니다.
4. 경계 아래 약 `40mm`의 `COLOR.A`를 공식 몸 메시의 가까운 정점에서 복사합니다.
5. Smooth나 `Limit Total`을 돌린 뒤 **테두리를 다시 확인합니다.** `Neck`이 번지는 가장 흔한 순간입니다.

### Step 4. 하체, 4뼈, 파츠 경계

1. **신형만** 후보 두 개를 만듭니다. 구형은 후보 A만 씁니다.
   - **후보 A**: 옮긴 순정 웨이트 그대로
   - **후보 B**: `Skn_*_Pelvis_01`(있으면 `Pelvis_FixN`도)의 웨이트를 `Bip001_Pelvis`에 **더한 뒤** 원래 그룹을 비움
   - 지우고 `Normalize All`을 누르는 방식은 금지
2. 차이가 안 보이면 A를 씁니다. B에서도 고간이 그대로 패이면 골반 보조본이 원인이 아닐 수 있으니 허벅지 웨이트와 메시 형태를 봅니다.
3. `Spine + Spine1 + Spine2` 합계 목표는 고간 정면 `5%`, 고간 중앙선 `8%`, 엉덩이 중앙 `10%` 이하입니다.
4. 정점당 4본으로 줄입니다. 같은 본 슬롯을 먼저 합치고, 보존 본(`Pelvis_04`, `RouTui`, `Thigh_Shake`, `Bip001_Pelvis`, 주력 트위스트, 쇄골 보조본, 경계의 `Head`)을 남긴 뒤 작은 것부터 잘라 합계 `1.0`으로 맞춥니다.
5. 버텍스 컬러를 위 표대로 맞추고 출력 바이트를 확인합니다.
6. 파츠 경계는 세 가지로 나눕니다.

| 경계 | 웨이트 | 음영 `NORMAL` | `COLOR.R`과 `TEXCOORD1` |
|---|---|---|---|
| 이어지는 피부, 얼굴 경계 | 양쪽 똑같이 | 맞춤 | `R` 연속, 공통 `Ns`로 재베이크 |
| 스타킹 밴드·절개선 단차 | 양쪽 똑같이 | **꺾임 유지** | `R` 연속, `TEXCOORD1`만 공통 `Ns`로 재베이크 |
| 겹친 메시 | 안팎을 비슷하게 | 각자 유지 | 안쪽·망사·파이핑만 `R=0` |

`Ns`는 원시 버퍼 좌표계에서 같은 위치(`0.1mm` 이내) 정점들의 **고유한 `NORMAL`을 단순 평균해 정규화한 값(`avg_N_dedup`)**입니다(공식 16종 119,861정점 검증 중앙 오차 `0.0000°`, `p95 = 0.01°`, `≤1° 96.36%`). `B = cross(N, T.xyz) * sign(T.w)`, `TEXCOORD1 = (+dot(Ns, T.xyz), +dot(Ns, B))` (평탄면 `<0.5°`는 `(0, 0)`). 자동 재베이크는 `scripts/fix_full_body.py --rebake-texcoord1` 또는 블렌더 애드온 `blender_addon/zzz_fullbody_doctor.py`의 7번 버튼으로 실행할 수 있습니다.

### Step 5. 감사기와 인게임 확인

`scripts/...`는 이 `SKILL.md`가 있는 폴더 기준입니다. 작업 폴더가 다르면 절대 경로로 부르고, `--out-json`은 사용자 작업 폴더로 지정합니다. Python 3.10 이상과 NumPy가 필요합니다.

```bash
# 상체와 하체가 한 컴포넌트에 있을 때
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --scope full --out-json full_body_audit.json

# 목 이음매를 얼굴과 직접 대조 (이음매가 있는 컴포넌트, --ib 필수)
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --scope neck --face-pos FacePosition.buf --ref-body-pos VanillaBodyPosition.buf --out-json neck_audit.json

# (선택) 비파괴 자동 치료기 + 후보 A/B 토글 INI + TEXCOORD1 0.0000° 재베이크 (새 폴더에만 출력)
python -B -X utf8 scripts/fix_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --ref-body-pos VanillaBodyPosition.buf --ref-body-tex VanillaBodyTexcoord.buf --out-dir ./fixed_out --preset safe-all --rebake-texcoord1 --fix-pelvis-ab
```

- Blender 안에서 바로 작업할 때는 `blender_addon/zzz_fullbody_doctor.py` 애드온(원본 정수 그룹 무파괴 + 씬 비노출 백업 + 7대 원클릭 치료)을, 브라우저에서 3D 히트맵으로 눈으로 확인할 때는 `inspector.html`을 함께 안내할 수 있습니다.

- 컴포넌트에 실제로 들어 있는 부위에 맞춰 `--scope full|upper|neck|lower`를 고릅니다.
- `--ref-body-pos`는 **공식 순정의 같은 컴포넌트**여야 합니다. 검사 대상 파일을 넣으면 거부됩니다.
- 얼굴 웨이트까지 비교하려면 `--face-blend`와 `--face-palette`를 함께 넣습니다.
- 이미 있는 결과 JSON을 덮어쓰려면 `--force`가 필요합니다.

**전체 상태**

| `overall_status` | 할 일 | 종료 코드 |
|---|---|:---:|
| `PASS` | 인게임 확인으로 | `0` |
| `WARN` | 해당 부위를 눈으로 확인. 곧 불량이라는 뜻은 아님 | `0` |
| `FAIL` | `issues`를 고치고 재검사 | `1` |
| `INCONCLUSIVE` | `region_status`에서 빠진 부위를 보고 `--scope`를 맞추거나 `--ib`, `--ref-body-pos` 추가 | `1` |
| `UNSUPPORTED_RIG`, `INVALID_INPUT` | 중단하고 이유를 알림 | `1` |

**주요 임계값 (기본 프로파일)**

| 부위 | 검사 (`checks` 키) | `WARN` | `FAIL` |
|---|---|---:|---:|
| 상체 | `upper_clavicle_aux_preservation` 쇄골 보조본 비중 | `< 0.2%` 또는 한쪽 부족 | — |
| 상체 | `upper_arm_twist_preservation` 트위스트 비중 | `< 1%` 또는 한쪽 부족 | — |
| 상체 | `upper_edge_l1_gradient` `L1 > 0.6` 엣지 | `> 2%` | `> 5%` |
| 상체 | `upper_four_bone_density` 4뼈 비율 | `< 35%` | — |
| 목 | `neck_rim_head_weight` 테두리 `Head` 비중 | `< 90%` | `< 60%` |
| 목 | `neck_color_a_transition` 테두리 `A` | `A>0`이 `< 50%` 또는 평균 `< 128` | — |
| 목 | `face_body_seam_weld` 맞닿은 정점 간격 p95 | `> 0.5mm` | `> 1.5mm` |
| 목 | `face_body_seam_weld` 테두리 커버리지 | `< 85%` | `< 70%` |
| 하체 | `tier1_pelvis_fixn` `Pelvis_FixN` | — | 남아 있음 |
| 하체 | `pelvis_fix_status` `Pelvis_Fix` | 남아 있음 | — |
| 하체 | `tier1_pelvis_01` 고간 정면 `Pelvis_01` | `> 10%` | `--strict-zero-tier1`일 때만 |
| 하체 | `tier2_pelvis_04_volume` 엉덩이 중앙 `Pelvis_04` | `< 10%` | `< 0.5%` |
| 하체 | `tier4_routui_shake_volume` 밑선 `RouTui+Shake` | `< 5%` | — |
| 하체 | `spine_lower_bleed` 고간 정면 / 고간 중앙선 | `> 5%` / `> 10%` | `> 15%` / `> 20%` |
| 하체 | `spine_lower_bleed` 엉덩이 위 / 엉덩이 중앙 | `> 35%` / — | — / `> 15%` |
| 하체 | `edge_l1_gradient` `L1 > 0.6` 엣지 | `> 1%` | `> 3.5%` |
| 상·하체 | `*lr_cross_bleed` 좌우 섞임 | `> 1.5%` | `> 5%` |
| 상·하체 | `*vcolor*` `B>0` 또는 Bit 5 | `> 0.5%` | `> 5%` |

엣지 `L1`은 `12mm`보다 긴 엣지를 길이만큼 보정한 값입니다. 원본 값은 `raw_gt_06_pct`에 있습니다. 공식 순정과 원작에서도 `WARN`이 나올 수 있으니, 의심되면 **같은 캐릭터의 순정 버퍼를 같은 옵션으로 돌려 비교**합니다.

**인게임 6대 동작**

- [ ] **Idle**: 턱 밑과 귀 뒤에 틈이나 색 띠가 없는가
- [ ] **Walk**, **Run**: 오금이 구겨지지 않는가, 가슴이 옷을 뚫지 않는가
- [ ] **Dodge**: 어깨와 겨드랑이가 접히지 않는가
- [ ] **Basic attack**: 고간이 패이지 않는가, 팔뚝이 잘록해지지 않는가 (`Dash attack`도 함께)
- [ ] **Ultimate**: 고개가 크게 돌 때 얼굴 경계가 붙어 있는가

피격 동작도 고개와 어깨가 크게 꺾이므로 한 번 확인하면 좋습니다. 밝은 곳과 어두운 곳에서 얼굴과 목의 음영이 이어지는지도 봅니다.

## 보고 형식

1. 골격 판별 결과와 근거 (본 이름)
2. 바꾼 것과 바꾸지 않은 것
3. 감사기 결과. 검사하지 못한 항목은 `skipped_checks`에서 따로 적기
4. 사용자가 게임에서 볼 동작과 부위
5. 상태는 **"오프라인 검사 결과 + 인게임 확인 필요"**. 사용자가 확인하기 전에는 완료라고 쓰지 않음
