# ZZZ Full-Body Doctor — Blender 4.2~5.3 원클릭 진단·치료 애드온

> **비공식 팬 제작 도구**: Kanou Sakura(狩野樱) 및 HoYoverse와 무관하며 제휴·감수·승인을 받지 않았습니다. 게임 파일·모드 에셋은 1바이트도 포함하지 않습니다.  
> **오프라인 검증 안내**: 이 애드온의 모든 진단·치료 결과는 오프라인 기하·웨이트·버텍스 컬러 기준이며, 최종 적용 전 **반드시 인게임 확인이 필요합니다.**

---

## 1. 왜 만들었는가?

ZZMI / XXMI Tools로 캐릭터 메시를 Blender에 불러오면 **버텍스 그룹 이름이 `0, 1, 2, 3...` 같은 정수 번호뿐**입니다. 게다가 XXMI Tools는 **그룹의 "순서"를 그대로 `BLENDINDICES`로 내보내기 때문에**, 그룹을 하나라도 지우거나 순서를 바꾸면 스키닝이 통째로 밀려 깨집니다.

**ZZZ Full-Body Doctor**는 이 문제를 Blender 뷰포트 안에서 원클릭으로 해결합니다:

1. **원본 정수 그룹 이름·순서 100% 무파괴**: `palette_to_bone.json`을 읽어도 버텍스 그룹을 개명·추가·삭제하지 않고, 사이드바에 **실제 게임 본 이름표와 Tier 라벨**만 매핑 표시합니다. 클릭 한 번으로 해당 그룹의 **Weight Paint** 화면으로 점프합니다.
2. **전신 12항목 실시간 진단 & 결함 정점 3D 선택**: 0-가중치, 5본 이상 초과, 합계 드리프트, 좌우 섞임(`|X|>8mm`), `Pelvis_FixN` 잔류, `Pelvis_01` 비중, `Spine` 하체 침투, 급전환 엣지(`L1>0.6`), 목 경계 `Head` 비중·`COLOR.A`, `COLOR.G` 감마 드리프트, `COLOR.B` Bit 5 켜짐을 한눈에 보고 `선택` 버튼으로 3D 뷰포트에서 바로 Edit Mode 선택합니다.
3. **씬 비노출 자동 백업 & 원클릭 되돌리기**: 모든 치료 전 `<오브젝트>_zzz_backup`을 만들되 **장면(Scene)에 링크하지 않아** XXMI Tools의 동명 오브젝트 내보내기 충돌을 100% 방지합니다.
4. **7대 안전 원클릭 치료**:
   1. **후보 B (골반 이관)**: 신형 골반(`skn_pelvis_modern`)의 `Pelvis_FixN`(및 선택적 `Pelvis_01`)을 `Bip001 Pelvis`로 안전 이관 (`Pelvis_04`, `RouTui`, `Shake`, 물리 천·머리카락 100% 보호).
   2. **좌우 섞임 지우기**: `|X| > 8mm` 반대측 본 오염 제거 후 재정규화 (물리 천·머리카락 보호).
   3. **목 경계 `Head 1.0` (+ 선택적 Face 스냅)**: 목 테두리 `Bip001 Head = 1.0` 잠금 및 참조 얼굴 스냅.
   4. **목 `COLOR.A` 복사**: 공식 순정 컴포넌트에서 목 이음매 `COLOR.A`만 최근접 이식 (`Hair`에 목이 있는 트리거·야나기 대응).
   5. **몸 `COLOR` 감마 보정 적용**: 내보낸 최종 바이트가 정확히 `R`, `G=128`, `B=0`이 되도록 감마 역보정 기록 + `POINT` 도메인 경고 + 얼굴/헤어 오적용 방지 확인 다이얼로그.
   6. **4본 제한과 정규화**: 보존 우선 본(`Pelvis_04`, `RouTui`, `Shake`, 쇄골·팔꿈치·무릎·트위스트·`Head`)을 우선 보호하며 4본 제한 및 합계 `1.0` 정규화.
   7. **외곽선 `TEXCOORD1` 재베이크 (`0.0000°` 공식)**: 공식 바닐라 16종 `119,861`정점 역공학 공식(`0.1mm` 위치 용접 고유 `N` 단순 평균 `avg_N_dedup` + `T.w` handedness)으로 `TEXCOORD1.xy` UV 레이어에 외곽선 스무스 노멀을 직접 베이크합니다.

---

## 2. 설치 방법 (Blender 4.2 ~ 5.3)

단일 `.py` 파일이라 설치가 10초면 끝납니다.

1. Blender 실행 → `Edit` → `Preferences` → `Add-ons`
2. 우측 상단 드롭다운(`Install from Disk...`, Blender 4.2+) 또는 `Install...` 클릭
3. `zzz_fullbody_doctor.py` 선택 → 체크박스 활성화
4. 3D 뷰포트에서 `N` 키를 눌러 사이드바의 **`ZZZ Doctor`** 탭을 엽니다.

---

## 3. 빠른 사용 순서

1. ZZMI / XXMI Tools로 임포트한 바디 메시 오브젝트를 선택합니다.
2. `ZZZ Doctor` 패널에서 **`이름표 불러오기`** → 해당 컴포넌트의 `*_palette_to_bone.json` 선택 (이름표가 없어도 위치 기반 추정·컬러 진단·4본 정리·`TEXCOORD1` 재베이크는 바로 사용 가능합니다).
3. **`진단`** 버튼을 눌러 12개 항목을 확인하고, 문제가 있는 항목의 **`선택`** 버튼으로 뷰포트에서 위치를 눈으로 확인합니다.
4. 필요한 치료 버튼(`1`~`7`)을 순서대로 실행합니다. 문제가 있으면 **`백업으로 되돌리기`**로 즉시 원상복구합니다.
5. **외곽선 `TEXCOORD1` 재베이크(`7번`) 사용 시 참고**:
   - XXMI Tools 내보내기 창에서 자체 **Outline Optimization** 옵션을 켜 두면 내보낼 때 `TEXCOORD1`을 다시 계산해 덮어씁니다.
   - 애드온이 구운 `TEXCOORD1.xy`를 그대로 쓰려면 XXMI Tools의 Outline Optimization을 끄거나, 내보낸 `.buf` 파일에 저장소의 [`scripts/fix_full_body.py`](../scripts/fix_full_body.py) `--rebake-texcoord1`을 실행하세요.
6. XXMI Tools로 내보낸 뒤 **게임에 띄워 일상 대기·앉기·달리기·전투·회피 동작으로 인게임 확인**을 진행합니다.

---

## 4. 지원 환경 및 검증

- **지원 버전**: Blender 4.2 LTS ~ Blender 5.3+ (로컬 Blender 5.3.1 헤드리스 환경에서 등록·진단·7대 치료·백업 비노출·원상복구·버텍스 그룹 불변 자동 테스트 통과)
- **의존성**: 없음 (Blender 내장 `bpy`, `bmesh`, `mathutils`, `numpy`만 사용)
- **임계값 기준**: 저장소의 [`scripts/audit_full_body.py`](../scripts/audit_full_body.py) v2.9.0 및 [`KANOU_ZZZ_FULL_BODY_GUIDE.md`](../KANOU_ZZZ_FULL_BODY_GUIDE.md)와 동일합니다.
