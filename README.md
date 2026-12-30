# zzz-full-body-port

**젠레스 존 제로(ZZZ) 캐릭터에 바디·밀착 의상을 이식할 때 쓰는 상체·목·하체 전신 AI 스킬, 읽기 전용 버퍼 감사기, 분석 노트**

고개를 돌리면 목이 벌어지거나, 팔을 비틀 때 팔뚝이 잘록해지거나, 공격할 때 고간이 패이는 문제를 다룹니다. 하체만 다룬 [1탄](https://github.com/VioletMoon42/zzz-lower-body-port)을 전신으로 넓힌 2탄입니다.

[웹에서 보기](https://violetmoon42.github.io/zzz-full-body-port/) · [**브라우저 3D 버퍼 진단기 (무설치)**](https://violetmoon42.github.io/zzz-full-body-port/inspector.html) · [Blender 원클릭 애드온](blender_addon/README.md) · [ZIP 받기](https://github.com/VioletMoon42/zzz-full-body-port/archive/refs/heads/main.zip) · [전체 분석 노트](KANOU_ZZZ_FULL_BODY_GUIDE.md) · [웹 채팅용 프롬프트](AI_PROMPT_GUIDE.md) · [수치표와 레시피](references/fullbody-svd-and-recipes.md) · [English](#english)

> **먼저 읽어 주세요**
> - 비공식 팬 분석입니다. **Kanou Sakura(狩野樱, 팬스좌)·HoYoverse와 무관하며 제휴·감수·승인을 받지 않았습니다.**
> - 게임 파일과 모드 에셋(`.buf`, `.ib`, `.dds`, `.blend`, `.fbx`, `.glb` 등)은 들어 있지 않습니다.
> - 분석과 문서 정리에 AI를 함께 썼습니다. 원작 16종의 본 이름은 **모두 게임 뼈대에 직접 연결**했고, 위치로 추정한 본은 없습니다.
> - 문서에서는 **관찰**(원작·공식 파일 실측), **실험**(공식 순정 메시로 돌린 비교), **권장**(이를 바탕으로 한 제안)을 구분합니다.
> - 감사기를 통과해도 끝이 아닙니다. **게임에서 직접 확인해야 합니다.**

---

## 바로 쓰기

| 내 상황 | 할 일 |
|---|---|
| **설치 없이 브라우저에서 3D 히트맵으로 눈으로 보고 싶다** | [**웹 3D 버퍼 진단기 열기 (`inspector.html`)**](https://violetmoon42.github.io/zzz-full-body-port/inspector.html) *(서버 전송 0바이트)* |
| **Blender 안에서 정수 그룹 이름표 + 원클릭 치료를 쓰고 싶다** | [**Blender 4.2~5.3 애드온 설치 (`blender_addon/zzz_fullbody_doctor.py`)**](blender_addon/README.md) |
| Claude Code, Codex, Antigravity, Cursor 등을 쓴다 | [A. 스킬 폴더에 넣기](#a-코딩-에이전트에-스킬로-넣기) |
| ChatGPT, Claude, Gemini 웹 채팅만 쓴다 | [B. 지시문 복사해 붙여넣기](#b-웹-채팅-ai에-붙여넣기) |
| 터미널에서 버퍼 검사·자동 치료·`TEXCOORD1` 재베이크를 돌리고 싶다 | [C. 감사기 및 비파괴 자동 치료기 실행](#c-감사기만-실행) |

### A. 코딩 에이전트에 스킬로 넣기

**방법 1: `git clone`** (PowerShell, Bash 공용)

```bash
# Claude Code
git clone https://github.com/VioletMoon42/zzz-full-body-port.git "$HOME/.claude/skills/zzz-full-body-port"

# Codex, Antigravity, Cursor
git clone https://github.com/VioletMoon42/zzz-full-body-port.git "$HOME/.agents/skills/zzz-full-body-port"
```

**방법 2: ZIP**

1. [ZIP](https://github.com/VioletMoon42/zzz-full-body-port/archive/refs/heads/main.zip)을 받아 풉니다.
2. 폴더 이름 `zzz-full-body-port-main`을 `zzz-full-body-port`로 바꿉니다.
3. 아래 위치로 옮깁니다. `SKILL.md`가 `zzz-full-body-port` 폴더 바로 안에 있어야 합니다.

| 도구 | 모든 프로젝트에서 쓰기 | 한 프로젝트에서만 쓰기 |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` | `.claude/skills/` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `~/.agents/skills/` | `.agents/skills/` |
| [Antigravity](https://antigravity.google/docs/skills) | `~/.agents/skills/` 또는 `~/.gemini/config/skills/` | `.agents/skills/` |
| [Cursor](https://cursor.com/docs/skills) | `~/.agents/skills/` 또는 `~/.cursor/skills/` | `.agents/skills/` 또는 `.cursor/skills/` |

`~`는 사용자 폴더이고, Windows에서는 `%USERPROFILE%`입니다. 스킬이 안 보이면 도구를 다시 시작하고 위 문서를 확인하세요. 다른 도구라면 에이전트에게 `SKILL.md`를 읽으라고 하면 됩니다.

넣은 뒤에는 이렇게 요청합니다.

> 이 캐릭터 전신 이식 웨이트랑 목 이음매, 버텍스 컬러 점검해 줘

1탄 스킬(`zzz-lower-body-port`)도 설치했다면 전신 작업에는 이 스킬을 쓰라고 말해 주세요. 하체 규칙은 이 저장소가 더 최신입니다.

### B. 웹 채팅 AI에 붙여넣기

- **한 번에 끝내기**: [웹 페이지의 지시문 블록](https://violetmoon42.github.io/zzz-full-body-port/#prompt)에서 복사 버튼을 누르고, 채팅에 붙인 뒤 맨 아래 빈칸을 채웁니다.
- **단계별로 하기**: [AI_PROMPT_GUIDE.md](AI_PROMPT_GUIDE.md)의 프롬프트 3종을 씁니다.
  1. 본 이름표로 골격과 목 이음매 컴포넌트 진단하기
  2. Blender 전신 웨이트·버텍스 컬러 스크립트 만들기
  3. 감사기 JSON 결과 해석하기

### C. 감사기만 실행

Python 3.10 이상과 NumPy가 필요합니다. 명령은 모두 이 폴더에서 실행합니다. macOS·Linux에서 `python`이 없으면 `python3`를 쓰세요.

```bash
pip install -r requirements.txt

# 내 PC에서 잘 도는지 확인 (마지막에 Ran 71 tests, OK)
python -B -X utf8 examples/test_synthetic_fullbody_audit.py

# 전신 검사
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --scope full --out-json full_body_audit.json
```

입력 파일은 고치지 않습니다. 결과 JSON만 새로 만들고, 같은 이름의 JSON이 이미 있으면 멈춥니다. 덮어쓰려면 `--force`를 붙이세요. `--palette`에 넣을 본 이름표가 없으면 [아래](#본-이름표palette_to_bonejson가-없을-때)를 보세요.

**부위가 나뉜 캐릭터는 컴포넌트마다 따로 검사합니다.** 상체만 있는 버퍼에 `--scope full`을 쓰면 하체를 검사할 수 없어 `INCONCLUSIVE`가 나옵니다.

```bash
# 상체만
python -B -X utf8 scripts/audit_full_body.py --pos TorsoPosition.buf --blend TorsoBlend.buf --palette Torso_palette_to_bone.json --tex TorsoTexcoord.buf --ib TorsoA.ib --scope upper

# 하체만
python -B -X utf8 scripts/audit_full_body.py --pos LegsPosition.buf --blend LegsBlend.buf --palette Legs_palette_to_bone.json --tex LegsTexcoord.buf --ib LegsA.ib --scope lower

# 목: 얼굴 버퍼와 직접 대조 (--ib 필수)
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --scope neck --face-pos FacePosition.buf --ref-body-pos VanillaBodyPosition.buf
```

- `--face-pos`: 게임에서 실제로 맞닿을 얼굴의 Position 버퍼입니다. 얼굴 모드를 함께 쓴다면 그 얼굴을 넣으세요.
- `--ref-body-pos`: 같은 캐릭터, 같은 컴포넌트의 **공식 순정** Position 버퍼입니다. 원래 목 뒤쪽이 높은 캐릭터와 실제 틈새를 구분할 때 씁니다. `FACE_SEAM_REAR_WALL_AMBIGUOUS`가 나오면 추가하세요.
- 얼굴 웨이트까지 비교하려면 `--face-blend FaceBlend.buf --face-palette Face_palette_to_bone.json`을 함께 넣습니다.

### D. 비파괴 자동 치료기 & 실시간 A/B 토글 생성 (`scripts/fix_full_body.py` v3.0.0)

진단에서 끝나지 않고 원본 폴더는 100% 읽기 전용으로 둔 채 `--out-dir` 새 폴더에만 패치된 `.buf`, **후보 A/B 버퍼**, **인게임 실시간 A/B 토글 INI 스니펫(`pelvis_ab_toggle_snippet.ini`)**, `BEFORE → AFTER` 자동 재감사 JSON을 만듭니다.

```bash
# 자가 테스트 (게임 파일 불필요, 10/10 PASS)
python -B -X utf8 examples/test_fullbody_fixer.py

# 안전 자동 치료 + TEXCOORD1 0.0000° 공식 재베이크 + 골반 후보 A/B 토글 INI 생성
python -B -X utf8 scripts/fix_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --ref-body-pos VanillaBodyPosition.buf --ref-body-tex VanillaBodyTexcoord.buf --out-dir ./fixed_out --preset safe-all --rebake-texcoord1 --fix-pelvis-ab
```

- 지원 치료: `COLOR.G` 감마 보정(공식 순정 손의 `G=255` 자동 보존)·`B` Bit 5 클리어·목 `COLOR.A` 순정 이식, 목 경계 `Head 1.0` 잠금(+선택적 Face 스냅), `Pelvis_FixN` 이관 & `Pelvis_01` 후보 A/B 생성, 좌우 섞임(`|X|>8mm`) 제거(물리 천 보호), 12mm 보정 급전환 엣지 국소 스무딩, 공식 16종 `0.0000°` 역공학 공식 `TEXCOORD1` 재베이크.
- **실물 검증**: 원작 `JaneBody`(70,066정점, 빈 `TEXCOORD1` 93.2%)와 `CaesarBody`(31,405정점, 오베이크)에 비파괴 실행 시 단차 파츠 경계 외곽선 용접률(`≤15°`)이 각각 **`0.0% → 97.0%`**, **`0.9% → 91.6%`**(각도차 `0.0°`)로 복원됐습니다(인게임 확인 필요).

---

## 목 이음매는 어느 컴포넌트에 있나

목은 항상 `Body`에 있지 않습니다. 공식 순정 16종에서 얼굴과 맞닿는 정점이 있는 컴포넌트를 찾은 결과입니다.

| 캐릭터 | `--scope neck`으로 검사할 컴포넌트 |
|---|---|
| 미야비, 유즈하 | `Legs` |
| 트리거, 야나기 | `Hair` |
| 아스트라 | `Torso` |
| 앨리스, 시저, 다이아린, 제인, 주푸푸, 루시아, 시드, 비비안, 엽빛나, 이드하리, 의현 | `Body` |

표에 없는 캐릭터는 각 컴포넌트를 불러와 턱 밑과 귀 뒤 테두리가 있는 쪽을 고르세요. 이음매는 목을 가로로 두르는 고리가 아니라 **턱 밑 → 귀 뒤 → 관자놀이**로 이어지는 가면 모양입니다.

---

## 본 이름표(`palette_to_bone.json`)가 없을 때

ZZMI 버퍼에는 본 이름이 없고 번호만 있습니다. 번호는 캐릭터와 컴포넌트마다 다릅니다. 이름표는 이 번호를 실제 본 이름에 연결하는 파일입니다.

**1. 감사기로 추정하기** (다른 도구 필요 없음)

```bash
python -B -X utf8 scripts/audit_full_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups
```

그룹 번호별 중심 위치, 좌우, 본 후보가 나옵니다. 번호 하나만 보려면 `--group-id 14`, 전부 보려면 `--top 0`을 붙입니다. **추정이므로** 아래 표를 보며 Weight Paint로 확인하세요.

| 부위 | Weight Paint에서 보이는 모양 | 실제 본 | 처리 |
|---|---|---|---|
| 상체 | 쇄골에서 어깨까지 한쪽을 넓게 (좌우 한 쌍) | `Bip001_L/R_Clavicle` | 어깨 주축 |
| 상체 | 어깨 뚜껑에 작게 | `Skn_L/R_Clavicle_A` | 남기기 |
| 상체 | 목 옆에서 승모근으로 흐름 | `Skn_L/R_Clavicle_B` | 남기기 |
| 상체 | 쇄골 앞에서 겨드랑이 앞, 윗가슴으로 이어짐 | `Skn_L/R_Clavicle_C` | 남기기 |
| 상체 | 상완·전완을 토막토막 감싸는 띠 | `Skn_L/R_UpArm_Twist*`, `ForeArm_Twist*` | 지우지 않기 |
| 상체 | 한쪽 가슴 안에서 여러 조각 | `Skn_L/R_Chest_Cj_*` | 남기기 |
| 목 | 목기둥을 고리처럼 감쌈 | `Bip001_Neck` | 얼굴 경계까지 올리지 않기 |
| 목 | 턱 밑과 귀 뒤 테두리가 `1.0`으로 꽉 참 | `Bip001_Head` | **얼굴 경계는 100%** |
| 하체 | 골반 전체와 고간 정중앙을 좌우 대칭으로 | `Bip001_Pelvis` | 합칠 목적지 |
| 하체 | 고간 앞~서혜부 한쪽에만 작게 | `Skn_L/R_Pelvis_01` | A/B 비교 대상 |
| 하체 | 엉덩이 볼 한가운데 한쪽에 둥글게 | `Skn_L/R_Pelvis_04` | 지우지 않기 |
| 하체 | 엉밑선~허벅지 뒤쪽 | `Skn_L/R_RouTui` | 지우지 않기 |
| 하체 | 허벅지 전체를 길게 | `Bip001_L/R_Thigh`, `Skn_L/R_Thigh_Twist` | 허벅지 주축 |

**2. 게임 파일에서 정확한 이름표 뽑기**

같은 계정의 공개 도구 [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)를 씁니다. 캐릭터를 뽑은 뒤 메뉴 **4. ZZMI 덤프와 뼈 이름 대조**를 실행하면 부위마다 `<부위>_palette_to_bone.json`이 생기고, 그대로 `--palette`에 넣을 수 있습니다. 설치된 게임, Blender, 해당 캐릭터의 ZZMI 덤프가 필요합니다.

<details>
<summary>이름표 파일 형식</summary>

```json
{
  "0": "Bip001 Pelvis",
  "14": "Skn_L_Pelvis_01",
  "31": "Skn_L_Clavicle_A",
  "40": "Bip001 Head"
}
```

형식만 보여 주는 예시입니다. 실제로는 버퍼에서 쓰는 번호를 전부 적어야 합니다.

</details>

---

## 다루는 문제

| 인게임 증상 | 관찰·실험에서 본 것 | 권장하는 첫 시도 |
|---|---|---|
| **고개를 돌리면 목이 벌어짐** | 얼굴 경계에 `Neck`을 절반만 섞어도 최대 틈새 중앙값이 `77.28mm`였다(16종). | 몸 쪽 경계를 `Bip001_Head` `100%`로. Smooth 뒤에 다시 확인 |
| **목에 색 띠가 보임** | 공식 메시는 경계 아래 약 `40mm`에서 `COLOR.A`가 `0`에서 `255` 쪽으로 오른다. | `A`를 `0`으로 채우지 말고 공식 몸 메시에서 복사 |
| **팔을 비틀면 팔뚝이 잘록해짐** | 트위스트를 합치자 측정 가능한 15종 중 12종에서 상완이 가늘어졌다. | 상완·전완 트위스트가 좌우 모두 남았는지 확인 |
| **공격할 때 고간 앞이 패임** | `Pelvis_01`만 옮기면 신형 14종 중 8종에서 줄고 6종은 그대로였다. 나빠진 경우는 없었다. | `Pelvis_01`을 `Bip001_Pelvis`로 **합친** 후보 B를 원본(후보 A)과 비교 |
| **엉덩이가 납작해짐** | 보조본을 지우고 재정규화하자 뒤 볼륨 최저가 9종에서 나빠졌다. | `Pelvis_04`, `RouTui`, `Thigh_Shake`는 남기기 |
| **외곽선 얼룩, 평평한 음영** | `COLOR.G`가 영점(`127~128`)에서 벗어나거나 `COLOR.B` Bit 5(`(B & 0x20) != 0`)가 켜져 있다. | 불투명 피부는 `R=85~102`, `G=128`, `B=0`에서 시작 |

실험은 공식 순정 메시로 했습니다. 내 모드에서는 효과가 다를 수 있으니 후보를 나란히 비교하세요.

### 적용 범위

| 대상 | 대상 아님 |
|---|---|
| ZZZ 캐릭터의 피부와 밀착 의상 (상체, 목, 하체) | 치마·코트·망토·리본 같은 물리 천, 얼굴 표정, 머리, 무기 |
| 하체 `Pelvis_01` 규칙은 **신형 골격만** (`Skn_*_Pelvis_01~04`가 있음) | 구형 골격(`Pelvis_L/R`, `Thigh_fix*`)의 골반 보조본 이관 |
| 구형 골격의 상체·목, 공통 하체 검사 | 다른 게임의 모드 |

출시 버전이 아니라 **본 이름**으로 구분합니다. 1.5 아스트라, 1.6 트리거, 1.7 비비안도 신형입니다. 이번 16종 가운데 구형은 시저와 미야비입니다.

---

## 1탄에서 달라진 점

| 항목 | [1탄](https://github.com/VioletMoon42/zzz-lower-body-port) (하체) | 2탄 (전신) |
|---|---|---|
| 부위 | 하체 9구역 | 상체 12구역 + 목 + 얼굴 경계 + 하체 9구역 |
| 본 이름 연결 | 8종 직접, 8종 위치 추정 | **16종 모두 직접 연결** |
| 공식 모션 | 11캐릭터 325클립 | 16캐릭터 **2,142클립 · 140,551프레임** |
| 골반 실험 | 레미엘 1종 | 신형 14종 |
| 새 실험 | — | 쇄골 12종, 팔 트위스트 16종, 목 틈새 16종 |
| 감사기 | `audit_lower_body.py` | `audit_full_body.py` v2.9.0, 합성 테스트 71종 |

**1탄에서 바로잡은 내용**

- **제인·야나기는 신형, 시저는 구형**으로 확정했습니다. 1탄 표의 시저 `Pelvis_01` 수치는 위치 추정이 만든 값이라 폐기합니다.
- **이드하리 `Pelvis_Fix`는 압축 본이 맞습니다.** 154클립에서 최소 `0.057×`까지 눌립니다. 다만 레미엘 `FixN`처럼 늘 눌려 있지는 않아 무조건 빼지는 않습니다.
- **`Pelvis_01` 이관이 모든 캐릭터에 듣지는 않습니다.** 1탄은 레미엘 1종 결과였고, 14종으로 넓히자 6종은 고간 최악값이 그대로였습니다.

---

## 분석 요약

원작 16종 `2,220,345`정점, 같은 캐릭터의 공식 순정 16종, 공식 모션 2,142클립을 쟀습니다. 측정 방법과 해석은 [전체 분석 노트](KANOU_ZZZ_FULL_BODY_GUIDE.md), 표 전체는 [수치표와 레시피](references/fullbody-svd-and-recipes.md)에 있습니다.

[![차트 3. 얼굴 경계의 COLOR.A 전환과 웨이트별 틈새](charts/fig03_neck_head_seam_and_color_a.png)](charts/fig03_neck_head_seam_and_color_a.png)

| 차트 1. 상체 보조본 눌림과 생존율 | 차트 2. 상체 12구역, 팔뚝 꼬임, 외곽선 |
|:---:|:---:|
| [![차트 1. 상체와 목 보조본의 SVD 범위와 원작 생존율](charts/fig01_upper_clavicle_svd_and_survival.png)](charts/fig01_upper_clavicle_svd_and_survival.png) | [![차트 2. 상체 12구역 본 비중, 트위스트 제거 실험, COLOR.R](charts/fig02_upper_zones_candy_and_vcolor.png)](charts/fig02_upper_zones_candy_and_vcolor.png) |
| **차트 4. 골격 세대와 하체 SVD** | **차트 5. 하체 9구역과 14종 비교 실험** |
| [![차트 4. 원작 16종 골격 세대와 하체 본 SVD 범위](charts/fig04_lower_revenge_yidhari_fix_and_16gen.png)](charts/fig04_lower_revenge_yidhari_fix_and_16gen.png) | [![차트 5. 신형 14종 하체 9구역 비중과 고간 눌림 실험](charts/fig05_lower_revenge_multichar_cf_and_9zones.png)](charts/fig05_lower_revenge_multichar_cf_and_9zones.png) |
| **차트 7 (v3.0). 16/16 팔꿈치·무릎 LBS & 4대 관절 통합 결론** | **차트 8 (v3.0). 16/16 `TEXCOORD1` 외곽선 스무스 노멀 역공학** |
| [![차트 7. 팔꿈치·무릎 반사실 LBS 및 4대 관절 통합 판정](charts/fig07_elbow_knee_cf_lbs.png)](charts/fig07_elbow_knee_cf_lbs.png) | [![차트 8. 공식 16종 0.0000도 공식 해독 vs 원작 16종 TEXCOORD1 실측](charts/fig08_texcoord1_outline_normal_forensics.png)](charts/fig08_texcoord1_outline_normal_forensics.png) |

[차트 6. 상체 실루엣 참고 범위](charts/fig06_fullbody_silhouette_anatomy_band.png)는 맞춰야 하는 규격이 아니라 비교용입니다. 그림을 누르면 원본 크기로 열립니다.

---

## 감사기 자세히

**기본 레이아웃**: `POSITION` `R32G32B32_FLOAT`(stride 40), `BLENDWEIGHT` `R32G32B32A32_FLOAT` + `BLENDINDICES` `R32G32B32A32_UINT`(stride 32), `COLOR` `R8G8B8A8_UNORM`. `.fmt`가 이와 다르면 [profiles/zzz_fullbody_layout.example.json](profiles/zzz_fullbody_layout.example.json)을 복사해 고친 뒤 `--profile`로 넘깁니다.

| 결과 | 뜻 | 종료 코드 |
|---|---|:---:|
| `PASS` | 검사한 항목에서 문제를 찾지 못함 | `0` |
| `WARN` | 눈으로 확인할 항목 있음 | `0` |
| `INSPECT_ONLY_ESTIMATED` | `--inspect-groups` 추정 결과. 통과 판정이 아님 | `0` |
| `FAIL` | 고쳐야 할 결함 있음 | `1` |
| `INCONCLUSIVE` | 요청한 부위를 다 검사하지 못함. 통과가 아님 | `1` |
| `UNSUPPORTED_RIG`, `INVALID_INPUT` | 지원하지 않는 골격, 입력 파일 오류 | `1` |
| 옵션 오류 | 함께 쓸 수 없는 옵션이나 빠진 필수 옵션 | `2` |

- **1탄 감사기와 종료 코드가 다릅니다.** 자동화에 쓴다면 JSON의 `overall_status`와 `region_status`를 읽으세요.
- `--tex`나 `--ib`를 빼면 관련 항목이 `NOT_EVALUATED`로 `skipped_checks`에 적힙니다. 전체 결과가 `PASS`여도 이 항목은 검사하지 않은 것입니다.
- `Pelvis_01`은 비중이 높아도 기본값에서 `WARN`까지만 나옵니다. 남아 있으면 불합격시키고 싶을 때만 `--strict-zero-tier1`을 씁니다.
- 버퍼 일부만 볼 때는 `--draw-range FIRST_INDEX INDEX_COUNT BASE_VERTEX`를, 인덱스 형식을 구분하지 못하면 `--ib-format r16_uint` 또는 `r32_uint`를 지정합니다.

합성 테스트 71종은 게임 파일 없이 정상, 결함, 구형 골격, 손상된 입력을 확인합니다. 게임 화면 품질을 보증하는 테스트가 아닙니다.

---

## 파일 구성

```text
zzz-full-body-port/
├── README.md                              # 이 문서
├── SKILL.md                               # AI 에이전트용 지침 (DO NOT 10가지 + 5단계 작업 순서)
├── AI_PROMPT_GUIDE.md                     # 웹 채팅 AI용 프롬프트 3종
├── KANOU_ZZZ_FULL_BODY_GUIDE.md           # 전체 분석 노트 (v3.0 팔꿈치·무릎·TEXCOORD1 완결판)
├── index.html                             # GitHub Pages 웹 페이지
├── inspector.html                         # 무설치 브라우저 3D 버퍼 진단기 (서버 전송 0바이트)
├── blender_addon/
│   ├── zzz_fullbody_doctor.py             # Blender 4.2~5.3 단일 파일 원클릭 진단·치료 애드온
│   └── README.md                          # 블렌더 애드온 설치·사용 가이드
├── references/
│   └── fullbody-svd-and-recipes.md        # SVD·실험·4대 관절·TEXCOORD1·구역별 레시피·COLOR.RGBA 표
├── scripts/
│   ├── audit_full_body.py                 # 읽기 전용 전신 버퍼 감사기 v2.9.0 (NumPy)
│   └── fix_full_body.py                   # 비파괴 전신 자동 치료기 + A/B 토글 INI + TEXCOORD1 재베이크 v3.0.0
├── profiles/
│   └── zzz_fullbody_layout.example.json   # 버퍼 레이아웃·임계값 프로파일 예시
├── examples/
│   ├── test_synthetic_fullbody_audit.py   # 감사기 합성 자가 테스트 71종
│   └── test_fullbody_fixer.py             # 자동 치료기 합성 자가 테스트 10종
├── charts/                                # 발표 차트 8장 (fig01~fig08)
├── requirements.txt
├── CREDITS.md
└── LICENSE
```

## 이용 조건과 문의

- **코드**(`scripts/`, `examples/`, `blender_addon/`, `inspector.html`)는 [MIT License](LICENSE)입니다.
- **문서와 차트**는 출처를 적으면 자유롭게 공유할 수 있습니다. 유료 재판매는 금지합니다.
- 출처와 권리 표기는 [CREDITS.md](CREDITS.md)에 있습니다.
- 틀린 수치, 반례, 원작자·권리자의 수정·삭제 요청은 [Issues](https://github.com/VioletMoon42/zzz-full-body-port/issues)로 알려 주세요.
- 1탄: [저장소](https://github.com/VioletMoon42/zzz-lower-body-port) · [아카라이브 글](https://arca.live/b/genshinskinmode/193743650)

---

## English

An AI agent skill, a read-only NumPy buffer auditor, and analysis notes for porting body skin and tight garments onto Zenless Zone Zero characters, covering the upper body, the neck and face seam, and the lower body. It expands the lower-body-only [part 1](https://github.com/VioletMoon42/zzz-lower-body-port). The documents are in Korean; bone names, commands, and audit statuses are in English.

- **v3.0 Toolkit**:
  - **Zero-install browser 3D buffer inspector** ([inspector.html](https://violetmoon42.github.io/zzz-full-body-port/inspector.html)): 100% local in-browser WebGL/3D heatmap & vertex inspector (0 bytes uploaded).
  - **Blender 4.2–5.3 one-click addon** ([blender_addon/zzz_fullbody_doctor.py](blender_addon/README.md)): maps integer vertex groups to real bone names without renaming/reordering, selects defect vertices in 3D, keeps scene-isolated backups, and runs 7 safe fixes including `TEXCOORD1` rebaking.
  - **Non-destructive auto-fixer** (`scripts/fix_full_body.py`): writes patched buffers, Candidate A/B + live in-game toggle INI, and `0.0000°`-formula `TEXCOORD1` outline normal rebaking to a new output folder, followed by automated `BEFORE→AFTER` re-audit (`10/10` tests PASS).
- **Install as a skill**: clone into `~/.claude/skills/zzz-full-body-port` (Claude Code) or `~/.agents/skills/zzz-full-body-port` (Codex, Antigravity, Cursor).
- **Run the auditor**: Python 3.10+ and NumPy. See the commands in [section C](#c-감사기만-실행). Use `--scope full|upper|neck|lower` to match what the component actually contains. It never modifies input files.
- **Neck seam component**: `Legs` for Miyabi and Yuzuha, `Hair` for Trigger and Yanagi, `Torso` for Astra, and `Body` for the other eleven characters studied.
- **No bone-name table?** Use `--inspect-groups` for an estimate, or [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract) to generate `palette_to_bone.json` from your own game files.
- **Data**: 16 Kanou Sakura mods with every bone name matched directly to the game skeleton, 16 official meshes, and 2,142 official motion clips (140,551 frames) — including v3.0 16/16 elbow (`Skn_Elbow_Aux`) & knee (`Knee_Aux`) counterfactual LBS and 16/16 `TEXCOORD1` smooth outline normal forensics (`119,861` official hard-edge vertices, median error `0.0000°`). The skinning experiments use official meshes and selected frames.
- **A clean audit is not a finished mod.** Always check the result in game.
- **Unofficial fan analysis.** Not affiliated with or endorsed by Kanou Sakura or HoYoverse. No game files or mod assets are included. AI tools assisted the analysis and writing.
- **License**: code under MIT; documents and charts may be shared with attribution, no paid resale.
