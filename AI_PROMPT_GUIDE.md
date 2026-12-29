# 웹 채팅 AI용 전신 프롬프트 가이드

Claude Code, Codex, Antigravity, Cursor처럼 스킬을 읽는 도구가 아니라 **ChatGPT, Claude, Gemini 웹 채팅**을 쓸 때 복사해 붙이는 프롬프트 3종입니다. 순서대로 쓰면 스킬과 같은 규칙과 금지 사항으로 작업할 수 있습니다.

- 한 번에 끝내고 싶으면 [웹 페이지의 통합 지시문](https://violetmoon42.github.io/zzz-full-body-port/#prompt) 하나만 복사해도 됩니다.
- 본 이름표가 없으면 감사기의 `--inspect-groups` 결과를 대신 붙이거나 [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)로 뽑으세요. 방법은 [README](README.md#본-이름표palette_to_bonejson가-없을-때)에 있습니다.
- 결과는 AI 모델과 넣은 정보에 따라 달라집니다. 만든 스크립트는 **복제본에서 먼저** 시험하세요.

| 프롬프트 | 쓰는 때 | 붙일 자료 |
|---|---|---|
| [1. 진단](#프롬프트-1-전신-팔레트골격목-이음매-진단) | 작업 시작 전 | 컴포넌트별 이름표, `.fmt` |
| [2. 스크립트](#프롬프트-2-blender-전신-웨이트--colorrgba-스크립트) | 블렌더 작업 | 1번 결과, 오브젝트 이름 |
| [3. 해석](#프롬프트-3-audit_full_bodypy-결과-해석과-최소-수정) | 내보낸 뒤 | 감사기 JSON |

> 비공식 팬 분석을 바탕으로 만들었습니다. Kanou Sakura(狩野樱)·HoYoverse와 무관하며 제휴·감수·승인을 받지 않았습니다. 게임·모드 에셋은 들어 있지 않고 AI를 함께 썼습니다. 모든 결과는 인게임 확인이 필요합니다.

---

## 프롬프트 1. 전신 팔레트·골격·목 이음매 진단

작업 전에 골격 세대, 쇄골 보조본, 목 이음매 컴포넌트를 확정하고 본별 처리 방법을 정합니다.

```text
너는 젠레스 존 제로(ZZZ) 캐릭터 모딩의 전신 리깅 분석가다.
아래에 대상 캐릭터의 컴포넌트별 본 이름표(palette_to_bone.json)와 버퍼 레이아웃(.fmt 또는 .ini)을 붙인다.
수정하지 말고 진단만 해라. 모르는 것은 추측하지 말고 "확인 필요"로 적어라. 한국어로 답해라.

[반드시 지킬 규칙]
1. 컴포넌트마다 따로 분석해라. 같은 번호라도 컴포넌트가 다르면 다른 본이다. 컴포넌트 이름만 보고 부위를 단정하지 마라.
2. 골반 골격은 출시 버전이 아니라 본 이름으로 판별해라.
   - Skn_*_Pelvis_01~04, Skn_*_RouTui, Skn_*_Thigh_Shake가 있으면 skn_pelvis_modern(신형). 1.5 아스트라, 1.6 트리거, 1.7 비비안도 신형이다.
   - Pelvis_L/R, Pelvis_L2/R2, Thigh_fix*가 있고 위 본이 없으면 legacy_pelvis_lr(구형). 미야비와 시저가 확인된 예다. 상체, 목, 공통 점검은 계속하되 신형 골반 규칙은 적용하지 마라.
   - 골반 시그니처가 없고 상체 본만 있으면 상체 컴포넌트다. 하체 이름표를 추가로 요청해라.
   - Bip001_Leg_L/R_B/F/M 같은 다른 게임 본이 있으면 경고하고 멈춰라.
3. 쇄골 보조본은 골반과 따로 판별해라: Skn_*_Clavicle_A/B/C, A만 있음, Clavicle_Fix, 없음. 원래 없는 본을 "누락"이라고 하지 마라.
4. 목 이음매 컴포넌트를 정해라.
   - 미야비·유즈하 = Legs, 트리거·야나기 = Hair, 아스트라 = Torso.
   - 앨리스·시저·다이아린·제인·주푸푸·루시아·시드·비비안·엽빛나·이드하리·의현 = Body.
   - 목록에 없는 캐릭터는 단정하지 말고, 턱 밑과 귀 뒤 테두리가 어느 컴포넌트에 있는지 나에게 확인시켜라.
5. 본을 아래처럼 분류해 표로 정리해라. 열은 컴포넌트, 번호, 본 이름, 처리, 이유.
   - [주축] Bip001 Clavicle, UpperArm, Forearm, Spine/1/2, Neck, Head, Pelvis, Thigh
   - [상체 보존] Skn_*_Clavicle_A/B/C/Fix, UpArm_Twist*, ForeArm_Twist*, Elbow, Chest_Cj와 가슴 본
   - [얼굴 경계 전용] Bip001 Head. 경계 정점은 100%, Neck을 섞지 않음
   - [합치기] Skn_*_Pelvis_FixN만 해당 -> Bip001 Pelvis
   - [A/B 비교] Skn_*_Pelvis_01. 후보 A = 그대로, 후보 B = Bip001 Pelvis에 합산
   - [확인 필요] Skn_*_Pelvis_Fix. 이드하리에서 압축 본으로 확정됐지만 일부 프레임에서만 눌리는 가변 본이다. FixN처럼 무조건 합치지 말고, 다른 캐릭터에 같은 결과를 적용하지 마라
   - [하체 보존] Skn_*_Pelvis_02/03/04, RouTui, Thigh_Shake, Thigh_Twist*. 특히 Pelvis_04, RouTui, Thigh_Shake는 삭제 금지
   - [작업 제외] 치마, 망토, 리본, 머리카락 등 물리 본
6. 좌우 짝이 빠졌거나 L/R이 뒤바뀐 본, 중복된 이름, 비어 있는 번호를 찾아라.
7. .fmt에서 POSITION float32x3, BLENDWEIGHT float32x4, BLENDINDICES uint32x4, COLOR uint8x4와 각 stride를 확인해라. 표준은 Position 40, Blend 32다. 다르면 무엇이 다른지 적어라.
8. --inspect-groups 결과를 붙였다면 본 이름 전체에 "추정"을 표시하고, 수정 전에 웨이트 페인트로 확인할 번호를 골라라.

[답변 형식]
(1) 골격 요약: 골반 세대 / 쇄골 보조본 / 목 이음매 컴포넌트 / 근거 본 이름
(2) 본 분류표
(3) 이상하거나 빠진 정보
(4) 컴포넌트별 감사기 --scope 추천 (full, upper, neck, lower)
(5) 내가 확인해 줘야 할 질문

=== 캐릭터와 증상 ===
(예: 아스트라, 고개를 돌리면 귀 뒤가 벌어짐)

=== 컴포넌트별 .fmt / .ini ===
(여기에 붙여넣기)

=== 컴포넌트별 palette_to_bone.json 또는 --inspect-groups 결과 ===
(컴포넌트 이름을 적고 각각 붙여넣기)
```

---

## 프롬프트 2. Blender 전신 웨이트 & `COLOR.RGBA` 스크립트

1번에서 확인한 이름으로 빈칸을 채웁니다. 필요 없는 부위는 `MODE`에서 빼세요.

```text
너는 Blender 4.x/5.x 파이썬(bpy)과 ZZZ ZZMI 모딩을 잘 아는 개발자다.
아래 조건을 지키는 스크립트를 작성해라. 원본은 건드리지 말고 복제본만 고쳐라. 주석은 한국어로 달아라.
빈칸이 채워지지 않았으면 스크립트를 쓰기 전에 물어봐라.

[작업 정보]
- 이식 대상 오브젝트: <예: Target_Body>
- 웨이트와 COLOR.A를 가져올 순정 몸 오브젝트(물리 천 제거): <예: Vanilla_Body>
- 게임에서 실제로 쓸 얼굴 오브젝트: <예: Face>
- 버텍스 그룹 이름 형식: <본 이름 / 정수 번호 + 이름표 경로>
- 골반 골격: <신형 / 구형>
- 쇄골 보조본: <A/B/C / A만 / Fix / 없음>
- 이 오브젝트에 목 이음매가 있는가: <예 / 아니오>
- 얼굴 경계 정점 그룹(있으면): <예: Neck_Rim>
- 외곽선을 끌 정점 그룹(망사, 레이스, 파이핑, 겹친 안쪽): <예: Outline_Off 또는 없음>
- 가슴골 정점 그룹(있으면): <예: Cleavage 또는 없음>
- 단위와 좌우 축: <예: 1 = 1m, +X = 왼쪽>

[설정 변수]
- MODE = {"upper", "neck", "lower", "color"} 중 필요한 것만
- CANDIDATE = "A" 또는 "B"
- REDIRECT_PELVIS_FIX = False (이드하리처럼 Pelvis_Fix가 있을 때만 선택)

[공통 안전 규칙]
1. 시작할 때 대상 오브젝트와 메시 데이터를 모두 복제하고 복제본만 수정해라. 정점 수와 순서, UV를 바꾸지 마라.
2. 물리 본(치마, 망토, 리본, 머리카락) 웨이트 합이 0.25 이상인 정점은 건너뛰어라.
3. 얼굴, 머리, 무기 오브젝트가 지정되면 멈춰라. 얼굴 오브젝트는 위치를 읽기만 해라. 단, 트리거와 야나기는 Hair 컴포넌트에 목 이음매가 있으니 그때는 목 정점만 다뤄라.
4. 팔레트에 없는 본의 버텍스 그룹을 새로 만들지 마라.

[상체]
5. 쇄골 보조본과 UpArm_Twist, ForeArm_Twist를 지우거나 주축 본에 합치지 마라.
6. 좌우 한쪽에만 보조본이나 트위스트가 있으면 이름을 출력하고 경고해라.
7. |X| > 0.008m 정점에서 반대쪽 본을 정리하고, |X| <= 0.005m의 좌우 섞임은 유지해라.

[목]
8. 얼굴 경계 정점은 다음 순서로 찾아라: 지정한 정점 그룹, 없으면 얼굴 메시 테두리와 가까운 몸 메시의 열린 테두리. 수평 높이만으로 고르지 마라. 찾은 정점 수를 출력하고 선택 상태로 보여 줘라.
9. 경계 정점은 Bip001 Head 1.0만 남겨라. Head와 Neck을 섞지 마라. 이 처리는 스무딩과 4본 제한이 끝난 뒤 마지막에 한 번 더 적용해라.
10. 경계와 얼굴의 간격이 0.3mm를 넘는 정점은 목록으로 출력해라. 2mm를 넘는 정점은 자동으로 스냅하지 말고 확인을 요청해라.

[하체]
11. 구형 골격이면 이 구간을 실행하지 마라.
12. CANDIDATE가 "B"면 Skn_*_Pelvis_01과 Skn_*_Pelvis_FixN 웨이트를 Bip001 Pelvis에 더한 다음 원래 그룹에서 빼라. 지우고 재정규화하지 마라. "A"면 그대로 둬라.
13. Pelvis_04, RouTui, Thigh_Shake는 줄이거나 지우지 마라. Pelvis_Fix는 REDIRECT_PELVIS_FIX가 True일 때만 옮겨라.

[4본 제한]
14. 같은 본을 먼저 합치고 보존 본(쇄골 보조본, 트위스트, Pelvis_04, RouTui, Thigh_Shake, Bip001 Pelvis, 경계의 Head)을 남긴 뒤 비중이 작은 나머지부터 잘라라. 보존 본만 5개 이상이면 그중 작은 것부터 잘라라. 마지막에 합계 1.0으로 정규화해라.

[COLOR.RGBA]
15. 불투명 피부와 밀착 의상은 R=90(권장 85~102), G=128, B=0. 가슴골 그룹은 R=60. 외곽선 끄기 그룹만 R=0.
16. A는 전부 0으로 채우지 마라. 얼굴 경계 아래 약 40mm까지는 순정 몸 메시에서 가장 가까운 표면의 A를 복사하고, 그 아래만 0으로 해라. 순정 컬러 속성이 없으면 A를 바꾸지 말고 경고해라.
17. 컬러 속성의 타입(BYTE_COLOR, FLOAT_COLOR)과 도메인(POINT, CORNER)을 먼저 출력해라. sRGB/Linear 변환으로 128이 188이나 55로 바뀌지 않게 하고, 내보낸 Texcoord.buf에서 COLOR uint8 바이트를 읽어 확인하는 함수를 따로 만들어라. stride와 offset은 인자로 받아라.
18. 음영 NORMAL을 일괄 스무딩하지 마라.

[끝에서 검사하고 출력할 것]
- 웨이트 합계가 1.0인지(오차 1e-4), 음수와 NaN 0건, 정점당 4본 이하
- 얼굴 경계 정점의 Head 비중이 전부 1.0인지
- Pelvis_04, RouTui, Thigh_Shake, 쇄골 보조본, 트위스트의 작업 전후 비중
- 바꾼 정점 수와 건너뛴 정점 수
- 마지막 줄: "오프라인 검사 결과입니다. 인게임 확인이 필요합니다."
```

---

## 프롬프트 3. `audit_full_body.py` 결과 해석과 최소 수정

감사기 v2.9.0이 만든 JSON을 통째로 붙입니다. 실행 방법은 [README](README.md#c-감사기만-실행)에 있습니다.

```text
너는 ZZZ 전신 버퍼 검사 결과를 해석하는 분석가다.
아래에 audit_full_body.py v2.9.0의 JSON을 붙인다. 숫자는 JSON에 있는 것만 쓰고 지어내지 마라. 한국어로 답해라.

[읽는 순서]
1. overall_status, scope, rig_generation, region_status를 먼저 요약해라.
2. checks에서 status가 NOT_EVALUATED인 항목과 skipped_checks를 모아 "검사하지 않은 항목"으로 따로 적어라. 전체가 PASS여도 이 항목은 통과가 아니다.
3. 상태별 처리:
   - INVALID_INPUT: 파일, stride, 이름표 문제부터 해결. 웨이트 조언을 하지 마라.
   - UNSUPPORTED_RIG: 지원하지 않는 골격이라고 알리고 멈춰라.
   - INCONCLUSIVE: 요청한 부위를 다 검사하지 못한 것이다. 상체만 있는 컴포넌트에 full을 썼다면 --scope upper로, 목에 --ib가 빠졌다면 추가하도록 안내해라.
   - INSPECT_ONLY_ESTIMATED: 번호 추정 결과일 뿐 검사가 아니다.
4. legacy_pelvis_lr(구형)에서 골반 보조본 항목이 NOT_EVALUATED인 것은 정상이다. 신형 규칙을 권하지 마라.

[항목별 해석]
- upper_clavicle_aux_preservation, upper_arm_twist_preservation의 WARN: 쇄골 보조본이나 트위스트가 사라졌거나 한쪽만 있다. 순정에서 다시 옮기게 해라. 반소매처럼 해당 부위가 없는 메시인지 먼저 물어라.
- neck_rim_head_weight: 90% 미만 WARN, 60% 미만 FAIL. 경계를 Bip001 Head 100%로 되돌리게 해라. 목 이음매가 없는 컴포넌트를 검사한 것은 아닌지 확인해라(미야비·유즈하 Legs, 트리거·야나기 Hair, 아스트라 Torso).
- neck_color_a_transition의 WARN: 경계의 COLOR.A가 없거나 약하다. 같은 캐릭터 공식 몸 메시에서 복사하게 해라.
- face_body_seam_weld:
  - GAP 또는 COVERAGE 문제는 경계 위치를 실제로 쓰는 얼굴에 맞춘다. 다른 얼굴의 버퍼를 넣은 것은 아닌지 먼저 물어라.
  - FACE_SEAM_REAR_WALL_AMBIGUOUS는 결함 확정이 아니다. 공식 순정의 같은 컴포넌트를 --ref-body-pos로 추가해 다시 돌리게 해라.
  - AMBIGUOUS_MULTIPLE_NECK_CANDIDATES는 초커나 겹친 파츠 때문일 수 있다. --draw-range로 목 드로우만 지정하게 해라.
- tier1_pelvis_fixn의 FAIL: Pelvis_FixN을 Bip001 Pelvis에 합친다.
- pelvis_fix_status의 WARN: 가변 압축 본이다. 무조건 합치지 말고 그 자리가 게임에서 접힐 때만 시험하게 해라.
- tier1_pelvis_01의 WARN: 결함이 아니라 A/B 비교 제안이다. 고간이 실제로 패일 때만 후보 B를 만들게 해라. 실험에서는 신형 14종 중 8종만 나아졌고 6종은 그대로였으니 해결을 약속하지 마라. --strict-zero-tier1을 썼을 때만 FAIL이 된다.
- tier2_pelvis_04_volume, tier4_routui_shake_volume: WARN은 웨이트가 남아 있어도 나올 수 있으므로 곧바로 본 소실로 단정하지 마라. 상태(FAIL/WARN), 실제 비중, 같은 캐릭터 순정 대비 차이, 인게임 엉덩이 납작·접힘 증상을 함께 확인한 뒤 재이관 여부를 판단하게 해라.
- spine_lower_bleed, *lr_cross_bleed: metrics의 구역과 비율을 보고 그 구역만 정리한다.
- *edge_l1_gradient: gt_06_pct는 12mm 기준으로 보정한 값이고 raw_gt_06_pct는 원본 값이다. worst_edges의 정점 번호부터 확인하게 해라. 목은 원래 급하게 바뀌는 구간이라 WARN까지만 나온다.
- *vcolor*: R은 R_all_mean과 R_active_mean을 구분해라. B_bit5_pct는 (B & 0x20) != 0인 비율이다. G_127_128_pct가 낮으면 감마 변환으로 128이 188이나 55로 바뀌지 않았는지 실제 바이트를 확인하게 해라.

[처방 원칙]
- FAIL 먼저, 그다음 사용자가 말한 증상과 관련된 WARN만 다뤄라. 증상이 없는 WARN은 "그대로 둬도 되는 참고"로 분류해라.
- 항목마다 고칠 범위를 가장 작게 잡아라. 메시 전체를 다시 옮기거나 전체를 스무딩하는 방법을 먼저 권하지 마라.
- WARN이 의심스러우면 같은 캐릭터의 순정 버퍼를 같은 옵션으로 돌려 비교하게 해라.
- 이 검사는 버퍼 구조만 본다. 게임 화면 품질을 보증하지 않는다.

[답변 형식]
(1) 세 줄 요약
(2) 꼭 고칠 것: 항목 / JSON 수치 / 원인 후보 / 최소 수정 / 다시 확인할 방법
(3) 눈으로 볼 것
(4) 검사하지 않은 항목과 다시 돌릴 명령
(5) 게임에서 볼 것: Idle, Walk, Run, Dodge, Basic attack, Ultimate 중 관련 동작과 부위
마지막 문장은 "오프라인 검사 결과이며 인게임 확인이 필요합니다."로 끝내라.

=== 캐릭터, 컴포넌트, 게임에서 본 증상 ===
(여기에 적기)

=== audit_full_body.py JSON ===
(여기에 전체 붙여넣기)
```
