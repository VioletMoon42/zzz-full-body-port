# -*- coding: utf-8 -*-
"""ZZZ Full-Body Doctor - 젠레스 존 제로(ZZMI/XXMI) 전신 웨이트·버텍스 컬러 진단/치료 애드온.

비공식 팬 제작 도구입니다. Kanou Sakura(狩野樱) 및 HoYoverse와 무관하며 제휴·감수·승인을
받지 않았습니다. 게임 파일이나 모드 에셋은 들어 있지 않습니다.

이 애드온이 지키는 것
  - 버텍스 그룹의 이름과 순서를 바꾸지 않고, 그룹을 만들거나 지우지도 않는다.
    (XXMI Tools는 그룹 "순서"를 BLENDINDICES로 내보내므로 하나만 지워도 전부 밀린다.)
  - 고치기 전에 <오브젝트>_zzz_backup 복제본을 만든다. 복제본은 장면에 넣지 않는다.
    (XXMI Tools는 이름이 같은 말로 시작하는 오브젝트가 장면에 둘 있으면 내보내기를 멈춘다.)
  - 고친 뒤 다시 읽어서 확인하고, 기대와 다르면 되돌린다.
  - 여기서 문제가 0건이어도 끝이 아니다. 인게임 확인이 필요하다.

본 분류, 구역, 임계값은 같은 저장소의 scripts/audit_full_body.py v2.9와 같다.
"""
# Note: Blender 4.2~5.3 register_class() evaluates PropertyGroup/Operator annotations
# at runtime via typing.get_type_hints(), so `from __future__ import annotations` must NOT be used.

bl_info = {
    "name": "ZZZ Full-Body Doctor",
    "author": "zzz-full-body-port (unofficial fan project)",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar (N) > ZZZ Doctor",
    "description": "ZZMI 정수 그룹 이름표, 전신 웨이트/버텍스 컬러 진단과 백업 치료",
    "category": "Mesh",
}

import json
import os
import re
from collections import deque
from typing import Any

import bmesh
import bpy
import numpy as np
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from mathutils import kdtree

# =============================================================================
# 1. 임계값과 본 묶음 (audit_full_body.py v2.9와 동일)
# =============================================================================

TH = {
    "nonbody": 0.25,              # 물리 천·머리카락·무기 본 합계가 이 이상이면 작업에서 뺀다
    "sum_tol": 0.02,
    "side_x": 0.008,              # 좌우 섞임 판정 시작 |X| (m)
    "side_w": 0.01,
    "lr_warn": 1.5, "lr_fail": 5.0,
    "p01_warn": 10.0,
    "l1_gt": 0.6, "l1_ref": 0.012, "l1_max_len": 0.12, "l1_warn": 1.0, "l1_fail": 3.5,
    "rim_head_warn": 90.0, "rim_head_fail": 60.0,
    "rim_a_gt0_warn": 50.0, "rim_a_mean_warn": 128.0,
    "g_ok_warn": 80.0,
    "bit5_warn": 0.5, "bit5_fail": 5.0,
}
# (구역, WARN %, FAIL %)
SPINE_ZONES = (("CROTCH_FRONT", 5.0, 15.0), ("CROTCH_MIDLINE", 10.0, 20.0), ("BUTT_MID", None, 15.0))
SPINE_CATS = {"Bip001_Spine", "Bip001_Spine1", "Bip001_Spine2"}
NONBODY_CATS = {"Cloth_Physics", "Hair_Physics", "Pet_Or_Weapon"}
TIER1_CATS = {"Pelvis_FixN", "Pelvis_01"}

# 4본으로 줄일 때 먼저 남기는 본 (v3.0: 쇄골·팔꿈치·무릎 4대 관절 보존 반영)
PRESERVE_CATS = {
    "Pelvis_04", "Thigh_RouTui", "Thigh_Shake", "Bip001_Pelvis", "Bip001_Head",
    "Skn_Clavicle_A", "Skn_Clavicle_B", "Skn_Clavicle_C", "Skn_Clavicle_Fix",
    "Skn_Elbow_Aux", "Knee_Aux",
    "UpArm_Twist01", "UpArm_Twist02", "UpArm_Fix_Legacy",
    "ForeArm_Twist01", "ForeArm_Twist02", "ForeArm_Twist03Plus", "ForeArm_Adv",
    "Thigh_Twist01", "Thigh_Twist02",
}
PRESERVE_MIN = 0.01               # 이보다 작은 보존 본은 노이즈로 보고 우선권을 주지 않는다
MAIN_AXIS_MIN = 0.25              # 이 이상인 본은 보존 본이 아니어도 밀어내지 않는다

TIER_LABEL = {
    "Pelvis_FixN": "Tier 1 압축 본",
    "Pelvis_Fix": "Tier 1 가변",
    "Pelvis_01": "Tier 1 비교 대상",
    "Pelvis_04": "Tier 2 볼륨, 삭제 금지",
    "Thigh_RouTui": "Tier 4 볼륨, 삭제 금지",
    "Thigh_Shake": "Tier 4 볼륨, 삭제 금지",
    "Cloth_Physics": "물리 천, 작업 제외",
    "Hair_Physics": "머리카락, 작업 제외",
    "Pet_Or_Weapon": "무기·소환수, 작업 제외",
    "Bip001_Pelvis": "이관 목적지, 보존",
    "Bip001_Head": "목 경계 100%, 보존",
}

RIG_LABEL = {
    "skn_pelvis_modern": "신형 골반 (skn_pelvis_modern)",
    "legacy_pelvis_lr": "구형 골반 (legacy_pelvis_lr)",
    "wwmi_external": "다른 게임 뼈대 (wwmi_external)",
    "mixed_unsupported": "뼈대가 섞여 있음 (mixed_unsupported)",
    "zzz_upper_only": "골반 본 없음, 상체·목 파츠 (zzz_upper_only)",
    "unknown": "판별 불가 (unknown)",
}
WEIGHT_OK_RIGS = {"skn_pelvis_modern", "legacy_pelvis_lr", "zzz_upper_only"}

NECK_COMPONENT = (
    (("miyabi",), "Legs"), (("yuzuha",), "Legs"),
    (("trigger",), "Hair"), (("yanagi",), "Hair"),
    (("astra",), "Torso"),
)

UPPER_BODY_BONE_CATS = {
    "Bip001_Spine1", "Bip001_Spine2", "Bip001_Clavicle",
    "Skn_Clavicle_A", "Skn_Clavicle_B", "Skn_Clavicle_C", "Skn_Clavicle_Fix", "Skn_Shoulder_Aux",
    "Bip001_UpperArm", "UpArm_Twist01", "UpArm_Twist02", "UpArm_Fix_Legacy",
    "Skn_Elbow_Aux", "Bip001_Forearm", "ForeArm_Adv", "ForeArm_Twist01", "ForeArm_Twist02", "ForeArm_Twist03Plus",
    "Bip001_Hand", "Finger", "Chest_Breast_Main", "Chest_Breast_Physics",
}
LOWER_ANCHOR_BONE_CATS = {
    "Bip001_Pelvis", "Pelvis_01", "Pelvis_02", "Pelvis_03", "Pelvis_04", "Pelvis_Fix", "Pelvis_FixN",
    "Pelvis_LR_Legacy", "Pelvis_LR2_Legacy", "Thigh_Fix_Legacy",
    "Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02", "Thigh_RouTui", "Thigh_Shake", "Bip001_Calf_Knee",
}
SKN_PELVIS_MODERN_SIG_CATS = {
    "Pelvis_FixN",
    "Pelvis_Fix",
    "Pelvis_01",
    "Pelvis_02",
    "Pelvis_03",
    "Pelvis_04",
    "Thigh_RouTui",
    "Thigh_Shake",
}
LEGACY_PELVIS_LR_SIG_CATS = {"Pelvis_LR_Legacy", "Pelvis_LR2_Legacy", "Thigh_Fix_Legacy"}
WWMI_EXTERNAL_SIG_CATS = {"WWMI_Leg_Aux", "WWMI_Pelvis_M"}


class DoctorError(Exception):
    """사용자에게 그대로 보여 줄 중단 사유."""


# =============================================================================
# 2. 본 분류 · 좌우 · 골격 세대 · L1 · 목 경계 추출 (audit_full_body.py 원문 그대로)
# =============================================================================

def classify_bone(bone_name: str) -> str:
    """ZZZ/외부 전신 본 이름을 기능 카테고리로 정밀 분류한다."""
    nl = bone_name.strip().lower()
    if not nl:
        return "Other"

    # 0) 펫 / 소환수 / 무기 격리 (Bip002_L_Pelvis_01 등 _ 경계 엄격 적용)
    if re.match(r"^bip00[2-9](?:$|[\s_])", nl) or re.search(
        r"bird_|weapon|wpn|sword|kama|gun|shield|bottle|coin|(?:^|[\s_])(?:pot|disc|cockpit)(?:[\s_\d]|$)",
        nl,
    ):
        return "Pet_Or_Weapon"

    # 0-B) Biped 손가락(Bip001 L/R Thumb|Index|Middle|Ring|Pinky)은 Cloth의 ring 장식보다 우선 보호 (끝 경계 엄격 적용: Rings/RingAccessory 제외)
    if re.search(r"^bip001[\s_]+[lr][\s_]+(?:finger|thumb|index|middle|ring|pinky)(?:[\s_\d]|$)", nl):
        return "Finger"

    # 1) 치마 / 망토 / 리본 / 장식 / 천 물리 본 (HipCovering/LegRings/FootRing/Earring 등 ring 부분일치 Finger 오분류 차단!)
    if re.search(
        r"skirt|dress|coat|cape|cloth|ribbon|tassel|belt|strap|tail|wing|butterfly|furisode|piao|"
        r"cheongsam|corset|sleeve|collar|necklace|necktie|neckbt|chesttape|chest_tape|tape_|backorn|glasses|"
        r"tentacle|cable|backpack|string|lace|frill|apron|scarf|hairpin|choker|"
        r"earring|hipcovering|legring|footring|anklet|bracelet|pendant|brooch|jewel|"
        r"(?:^|[\s_])(?:ear|ears|hat|ring|rings|bow|bag|bib|tie|orn)(?:[\s_\d]|$)",
        nl,
    ):
        return "Cloth_Physics"
    if re.search(r"hair|bang|ahoge|braid|ponytail|twin", nl):
        return "Hair_Physics"

    # 2) 목 & 머리 & 얼굴
    if re.search(r"^bip001[\s_]+neck$", nl) or nl == "neck":
        return "Bip001_Neck"
    if re.search(r"^bip001[\s_]+head$", nl) or nl == "head":
        return "Bip001_Head"
    if re.search(r"eye|brow|lip|mouth|jaw|cheek|nose|tongue|teeth|face|facial|eyelid|pupil", nl):
        return "Face_Facial"

    # 3) 상체: 쇄골/어깨/팔/가슴/척추
    if re.search(r"^bip001[\s_]+[lr][\s_]+clavicle$", nl):
        return "Bip001_Clavicle"
    if re.search(r"(?:^|[\s_])clavicle_a(?:$|[\s_\d])", nl):
        return "Skn_Clavicle_A"
    if re.search(r"(?:^|[\s_])clavicle_b(?:$|[\s_\d])", nl):
        return "Skn_Clavicle_B"
    if re.search(r"(?:^|[\s_])clavicle_c(?:$|[\s_\d])", nl):
        return "Skn_Clavicle_C"
    if re.search(r"(?:^|[\s_])clavicle_fix(?:$|[\s_\d])", nl):
        return "Skn_Clavicle_Fix"
    if re.search(r"shoulder|armpit|deltoid|scapula", nl):
        return "Skn_Shoulder_Aux"

    if re.search(r"chest_cj|breast_cj|twist_brest", nl):
        return "Chest_Breast_Physics"
    if re.search(r"skn_[lr]_chest(?:001)?$|^chest_[lr]$|breast|boob|bust", nl):
        return "Chest_Breast_Main"

    if re.search(r"^bip001[\s_]+spine$", nl):
        return "Bip001_Spine"
    if re.search(r"^bip001[\s_]+spine1$", nl):
        return "Bip001_Spine1"
    if re.search(r"^bip001[\s_]+spine2$", nl):
        return "Bip001_Spine2"
    if re.search(r"^bip001[\s_]+spine\d+$", nl):
        return "Bip001_Spine_Other"

    if re.search(r"^bip001[\s_]+[lr][\s_]+upperarm$", nl):
        return "Bip001_UpperArm"
    if re.search(r"uparm_?twist0?1\b", nl):
        return "UpArm_Twist01"
    if re.search(r"uparm_?twist0?[2-9]\b", nl):
        return "UpArm_Twist02"
    if re.search(r"uparm_?fix(?:$|[\s_\d])", nl):
        return "UpArm_Fix_Legacy"
    if re.search(r"elbow", nl):
        return "Skn_Elbow_Aux"
    if re.search(r"^bip001[\s_]+[lr][\s_]+forearm$", nl):
        return "Bip001_Forearm"
    if re.search(r"forearm[\s_]+adv|fore_?adv", nl):
        return "ForeArm_Adv"
    if re.search(r"forearm_?twist0?1\b|foretwist$", nl):
        return "ForeArm_Twist01"
    if re.search(r"forearm_?twist0?2\b", nl):
        return "ForeArm_Twist02"
    if re.search(r"forearm_?twist0?[3-9]|forearm_?twist_new|forearm_?twist$", nl):
        return "ForeArm_Twist03Plus"
    if re.search(r"^bip001[\s_]+[lr][\s_]+hand$|wrist", nl):
        return "Bip001_Hand"
    if re.search(r"finger|(?:^|[\s_])(?:thumb|index|middle|ring|pinky)(?:[\s_\d]|$)", nl):
        return "Finger"

    # 4) 하체: 골반 보조본 (FixN vs Fix 엄격 분리, Pelvis_Fixture 오인 방지)
    if re.search(r"(?:^|[\s_])pelvis_fixn(?:$|[\s_\d])", nl) or re.search(r"pelvis.*(?:^|[\s_])fixn(?:$|[\s_\d])", nl):
        return "Pelvis_FixN"
    if re.search(r"(?:^|[\s_])pelvis_fix(?:$|[\s_](?!n(?:$|[\s_\d]))|\d+(?:$|[\s_]))", nl):
        return "Pelvis_Fix"
    if re.search(r"(?:^|[\s_])pelvis_0?1(?:$|[\s_])", nl):
        return "Pelvis_01"
    if re.search(r"(?:^|[\s_])pelvis_0?2(?:$|[\s_])", nl):
        return "Pelvis_02"
    if re.search(r"(?:^|[\s_])pelvis_0?3(?:$|[\s_])", nl):
        return "Pelvis_03"
    if re.search(r"(?:^|[\s_])pelvis_0?4(?:$|[\s_])", nl):
        return "Pelvis_04"

    # 구형 하체 및 타 게임 시그니처
    if re.search(r"(?:^|[\s_])pelvis_[lr]2(?:$|[\s_])", nl):
        return "Pelvis_LR2_Legacy"
    if re.search(r"(?:^|[\s_])pelvis_[lr](?:$|[\s_])", nl):
        return "Pelvis_LR_Legacy"
    if re.search(r"(?:^|[\s_])thigh_fix\d*(?:$|[\s_])", nl):
        return "Thigh_Fix_Legacy"
    if re.search(r"bip001_leg_[lr]_[bfm]\b", nl):
        return "WWMI_Leg_Aux"
    if re.search(r"^bone_pelvis_m$", nl):
        return "WWMI_Pelvis_M"

    if re.search(r"^bip001[\s_]+pelvis$", nl) or nl == "pelvis":
        return "Bip001_Pelvis"
    if re.search(r"thigh_?twist0?2\b", nl):
        return "Thigh_Twist02"
    if re.search(r"thigh_?twist0?1\b|thigh_?twis(?:t)?$", nl):
        return "Thigh_Twist01"
    if re.search(r"routui", nl):
        return "Thigh_RouTui"
    if re.search(r"thigh_shake|thigh_cj|thigh_meat", nl):
        return "Thigh_Shake"
    if re.search(r"^bip001[\s_]+[lr][\s_]+thigh$", nl):
        return "Bip001_Thigh"
    if re.search(r"^bip001[\s_]+[lr][\s_]+calf$|knee", nl):
        return "Bip001_Calf_Knee"

    return "Other"


def bone_side(bone_name: str) -> str:
    n = bone_name.strip()
    if not n:
        return "C"
    has_l = bool(
        re.search(r"(?:^|[\s_.-])l(?:[\s_.-]|$)", n, re.IGNORECASE)
        or re.search(r"(?:^|[\s_.-])l\d+$", n, re.IGNORECASE)
        or re.search(r"bip00\d[\s_]*l(?=[\s_]|thigh|calf|foot|toe|clavicle|upperarm|forearm|hand|leg)", n, re.IGNORECASE)
    )
    has_r = bool(
        re.search(r"(?:^|[\s_.-])r(?:[\s_.-]|$)", n, re.IGNORECASE)
        or re.search(r"(?:^|[\s_.-])r\d+$", n, re.IGNORECASE)
        or re.search(r"bip00\d[\s_]*r(?=[\s_]|thigh|calf|foot|toe|clavicle|upperarm|forearm|hand|leg)", n, re.IGNORECASE)
    )
    if has_l and not has_r:
        return "L"
    if has_r and not has_l:
        return "R"
    return "C"


def detect_rig_generation(palette: dict[int, str]) -> tuple[str, dict[str, Any]]:
    cats = {classify_bone(v) for v in palette.values()}
    sig_modern = sorted(cats & SKN_PELVIS_MODERN_SIG_CATS)
    sig_legacy = sorted(cats & LEGACY_PELVIS_LR_SIG_CATS)
    sig_wwmi = sorted(cats & WWMI_EXTERNAL_SIG_CATS)
    upper_sig_cats = sorted(cats & (UPPER_BODY_BONE_CATS | {"Bip001_Neck"}))
    has_upper_zzz = bool(upper_sig_cats)

    evidence = {
        "skn_pelvis_modern_signals": sig_modern,
        "legacy_pelvis_lr_signals": sig_legacy,
        "wwmi_external_signals": sig_wwmi,
        "zzz_upper_signals": upper_sig_cats,
        "has_zzz_upper_signals": has_upper_zzz,
        "component_capabilities": {
            "upper_possible": bool(cats & UPPER_BODY_BONE_CATS),
            "neck_possible": ("Bip001_Neck" in cats and "Bip001_Head" in cats),
            "lower_possible": bool(cats & LOWER_ANCHOR_BONE_CATS),
        },
    }
    has_zzz_pel = bool(sig_modern or sig_legacy)
    if (has_zzz_pel and sig_wwmi) or (sig_modern and sig_legacy):
        return "mixed_unsupported", evidence
    if sig_modern:
        return "skn_pelvis_modern", evidence
    if sig_legacy:
        return "legacy_pelvis_lr", evidence
    if sig_wwmi:
        return "wwmi_external", evidence
    if has_upper_zzz:
        return "zzz_upper_only", evidence
    return "unknown", evidence


def collapse_duplicate_bones(I: np.ndarray, W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    i_arr = np.asarray(I, dtype=np.int64)
    w_arr = np.asarray(W, dtype=np.float64)
    if not np.all(np.isfinite(w_arr)):
        raise ValueError("collapse_duplicate_bones requires finite weights (NaN/Inf rejected).")
    if np.any(w_arr < 0.0):
        raise ValueError("collapse_duplicate_bones requires non-negative weights (< 0.0 rejected).")
    n, k = i_arr.shape
    w_c = np.where(w_arr > 0.0, w_arr, 0.0).astype(np.float64, copy=True)
    i_c = np.where(w_c > 0.0, i_arr, -1).astype(np.int64, copy=True)
    for a in range(k):
        ia = i_c[:, a]
        for b in range(a + 1, k):
            dup = (ia >= 0) & (ia == i_c[:, b])
            if np.any(dup):
                w_c[:, a] = np.where(dup, w_c[:, a] + w_c[:, b], w_c[:, a])
                w_c[:, b] = np.where(dup, 0.0, w_c[:, b])
                i_c[:, b] = np.where(dup, -1, i_c[:, b])
    return i_c, w_c


def compute_sparse_l1(
    I_u: np.ndarray, W_u: np.ndarray, I_v: np.ndarray, W_v: np.ndarray,
    *, already_collapsed: bool = False, chunk_size: int = 50000,
) -> np.ndarray:
    iu = np.asarray(I_u, dtype=np.int64)
    wu = np.asarray(W_u, dtype=np.float64)
    iv = np.asarray(I_v, dtype=np.int64)
    wv = np.asarray(W_v, dtype=np.float64)
    if not already_collapsed:
        iu, wu = collapse_duplicate_bones(iu, wu)
        iv, wv = collapse_duplicate_bones(iv, wv)
    out = np.empty(len(iu), dtype=np.float64)
    for start in range(0, len(iu), chunk_size):
        end = min(start + chunk_size, len(iu))
        ia, wa, ib, wb = iu[start:end], wu[start:end], iv[start:end], wv[start:end]
        match = (ia[:, :, None] >= 0) & (ia[:, :, None] == ib[:, None, :])
        overlap = np.where(match, np.minimum(wa[:, :, None], wb[:, None, :]), 0.0).sum(axis=(1, 2))
        out[start:end] = np.maximum(0.0, wa.sum(axis=1) + wb.sum(axis=1) - 2.0 * overlap)
    return out


def _extract_open_rim_for_component(
    P: np.ndarray,
    pid: np.ndarray,
    n_pos: int,
    ue: np.ndarray,
    edge_cnt: np.ndarray,
    ca: np.ndarray,
    body_core: np.ndarray,
    m_nk: np.ndarray,
    nk_w: np.ndarray,
    hd_w: np.ndarray,
    nk_w_sum: float,
    hd_w_sum: float,
    hair_frac: float,
    n_upper_verts: int,
) -> tuple[np.ndarray, np.ndarray, str]:
    """단일 연결 요소 `ca`에 대해 목 기둥과 상단 열린 경계 루프(좌우 2분할 대칭 짝꿍 병합 포함)를 추출한다."""
    n = len(P)
    in_comp_pos = np.zeros(n_pos, dtype=bool)
    in_comp_pos[ca] = True
    primary_v = body_core & in_comp_pos[pid]
    m_nk_p = m_nk & primary_v
    if int(m_nk_p.sum()) < 5:
        return np.zeros(n, dtype=bool), np.zeros(n, dtype=bool), "no_primary_neck_seeds"

    c_nk = np.average(P[m_nk_p], axis=0, weights=nk_w[m_nk_p])
    z_p02, z_p98 = float(np.percentile(P[m_nk_p, 2], 2)), float(np.percentile(P[m_nk_p, 2], 98))
    z_mid = float(np.median(P[m_nk_p, 2]))
    ax = np.abs(P[:, 0])

    neck_col = (
        primary_v
        & (ax <= 0.115)
        & (np.abs(P[:, 1] - float(c_nk[1])) <= 0.125)
        & (P[:, 2] >= z_p02 - 0.040)
        & (P[:, 2] <= z_p98 + 0.180)
        & ((nk_w + hd_w) >= 0.25)
    )
    if int((neck_col & (nk_w >= 0.25)).sum()) < 5 or float(np.ptp(P[neck_col, 2])) < 0.030:
        return np.zeros(n, dtype=bool), np.zeros(n, dtype=bool), "neck_col_too_short"

    be = ue[edge_cnt == 1]
    be_in = be[in_comp_pos[be[:, 0]] & in_comp_pos[be[:, 1]]]
    if len(be_in) == 0:
        return neck_col, np.zeros(n, dtype=bool), "closed_neck_no_open_boundary"

    nh_loop_cand = (
        primary_v
        & (ax <= 0.125)
        & (np.abs(P[:, 1] - float(c_nk[1])) <= 0.135)
        & (P[:, 2] >= z_p02 - 0.120)
        & (P[:, 2] <= z_p98 + 0.180)
        & ((nk_w + hd_w) >= 0.25)
    )
    is_hair_neck_hybrid = (hair_frac >= 0.03) or (n_upper_verts < 10 and hd_w_sum > 3.0 * max(nk_w_sum, 1e-6))
    if is_hair_neck_hybrid and int(nh_loop_cand.sum()) >= 5:
        nk_pts = P[m_nk_p]
        tc_idx = np.flatnonzero(nh_loop_cand)
        d_to_nk = np.empty(len(tc_idx), dtype=np.float64)
        for s in range(0, len(tc_idx), 512):
            e = min(s + 512, len(tc_idx))
            d2 = np.sum((P[tc_idx[s:e], None, :] - nk_pts[None, :, :]) ** 2, axis=2)
            d_to_nk[s:e] = np.sqrt(d2.min(axis=1))
        nh_loop_cand = nh_loop_cand.copy()
        nh_loop_cand[tc_idx[d_to_nk > 0.100]] = False

    pos_cand = np.zeros(n_pos, dtype=bool)
    pos_cand[pid[nh_loop_cand]] = True
    be_cand = be_in[pos_cand[be_in[:, 0]] & pos_cand[be_in[:, 1]]]
    if len(be_cand) == 0:
        return neck_col, np.zeros(n, dtype=bool), "no_top_open_boundary_loop"

    b_adj: dict[int, list[int]] = {}
    for u, v in be_cand:
        iu, iv = int(u), int(v)
        b_adj.setdefault(iu, []).append(iv)
        b_adj.setdefault(iv, []).append(iu)
    b_vis: set[int] = set()
    loops: list[tuple[int, float, int, float, np.ndarray]] = []
    for node in b_adj:
        if node in b_vis:
            continue
        lp: list[int] = []
        q2: deque[int] = deque([node])
        b_vis.add(node)
        while q2:
            cur = q2.popleft()
            lp.append(cur)
            for nb in b_adj[cur]:
                if nb not in b_vis:
                    b_vis.add(nb)
                    q2.append(nb)
        lp_arr = np.asarray(lp, dtype=np.int64)
        lp_v = np.isin(pid, lp_arr) & nh_loop_cand
        cnt_v = int(lp_v.sum())
        if cnt_v >= 5:
            lp_z_max = float(P[lp_v, 2].max())
            lp_hd_mean = float(hd_w[lp_v].mean())
            is_upper_loop = 1 if lp_z_max >= z_mid - 0.005 else 0
            loops.append((is_upper_loop, round(lp_hd_mean, 2), cnt_v, lp_z_max, lp_v))
    if not loops:
        return neck_col, np.zeros(n, dtype=bool), "no_valid_boundary_loop_ge5"
    loops.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
    rim = loops[0][4].copy()
    # 좌우 대칭 2분할 루프 보완 (예: MiyabiLegs 모드처럼 X=0에서 살짝 끊긴 좌/우 반쪽 상단 림 짝꿍 병합)
    if len(loops) >= 2 and loops[0][0] == 1 and loops[0][1] >= 0.70:
        x0 = P[rim, 0]
        one_sided_l = float(x0.min()) > -0.005
        one_sided_r = float(x0.max()) < 0.005
        if one_sided_l or one_sided_r:
            for u_flag, hd_m, _, _, lv2 in loops[1:]:
                if u_flag == 1 and hd_m >= 0.70:
                    x2 = P[lv2, 0]
                    if (one_sided_l and float(x2.min()) < -0.005) or (one_sided_r and float(x2.max()) > 0.005):
                        rim |= lv2
                        break
    return neck_col, rim, "open_boundary_loop"


def mirror_bone_name(name: str) -> str | None:
    """'Skn_L_Pelvis_04' <-> 'Skn_R_Pelvis_04'. 좌우가 없으면 None."""
    side = bone_side(name)
    if side == "C":
        return None
    src, dst = (("Ll", "Rr") if side == "L" else ("Rr", "Ll"))
    out = re.sub(r"(?<![A-Za-z])[%s](?![A-Za-z])" % src, lambda m: dst[src.index(m.group(0))], name)
    return out if out != name else None


# =============================================================================
# 3. 이름표(palette_to_bone.json)
# =============================================================================

def parse_palette_json(path: str) -> dict[int, str]:
    """감사기와 같은 형식을 읽는다: {"0": "Bip001 Pelvis"}, {"palette_to_bone": {...}}, 목록."""
    if not os.path.isfile(path):
        raise DoctorError("이름표 파일이 없습니다.")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError) as exc:
        raise DoctorError(f"이름표 JSON을 읽지 못했습니다: {type(exc).__name__}") from exc
    if isinstance(raw, dict):
        for key in ("palette_to_bone", "palette"):
            if isinstance(raw.get(key), dict):
                raw = raw[key]
                break
        items = [(int(k), v) for k, v in raw.items() if str(k).isdigit()]
    elif isinstance(raw, list):
        items = list(enumerate(raw))
    else:
        items = []
    out = {}
    for idx, val in items:
        name = val.get("bone") if isinstance(val, dict) else val
        if isinstance(name, str) and name.strip():
            out[idx] = name.strip()
    if not out:
        raise DoctorError("이름표에서 본 이름을 하나도 찾지 못했습니다.")
    return out


def object_palette(obj) -> dict[int, str]:
    raw = obj.zzz_doctor.palette_json
    if not raw:
        return {}
    try:
        return {int(k): str(v) for k, v in json.loads(raw).items()}
    except (ValueError, AttributeError):
        return {}


def is_mask_group(name: str) -> bool:
    """XXMI Tools가 내보낼 때 0으로 처리하는 보조 그룹."""
    return name.startswith("MASK")


def resolve_bones(obj, palette: dict[int, str]) -> list[str | None]:
    """버텍스 그룹 순서대로 본 이름. 모르면 None."""
    out: list[str | None] = []
    for vg in obj.vertex_groups:
        if vg.name.isdigit():
            out.append(palette.get(int(vg.name)))
        elif classify_bone(vg.name) != "Other" or vg.name.lower().startswith(("bip00", "skn_", "ctr_")):
            out.append(vg.name)
        else:
            out.append(None)
    return out


# =============================================================================
# 4. 메시 읽기 · 좌표 맞추기 · 구역
# =============================================================================

def _foreach(coll, attr: str, width: int, dtype) -> np.ndarray:
    arr = np.empty(len(coll) * width, dtype=dtype)
    if len(arr):
        coll.foreach_get(attr, arr)
    return arr.reshape(-1, width) if width > 1 else arr


class Body:
    """활성 메시 한 개를 읽어 좌표·웨이트·구역을 정리한 읽기 전용 묶음."""

    def __init__(self, obj, palette: dict[int, str] | None = None, space: str = "AUTO"):
        if obj is None or obj.type != "MESH":
            raise DoctorError("메시 오브젝트를 선택하세요.")
        if obj.mode == "EDIT":
            obj.update_from_editmode()
        self.obj = obj
        me = obj.data
        self.n = len(me.vertices)
        if self.n == 0:
            raise DoctorError("정점이 없는 메시입니다.")
        self.palette = object_palette(obj) if palette is None else palette
        self.bones = resolve_bones(obj, self.palette)
        self.g = len(self.bones)
        self.group_names = [vg.name for vg in obj.vertex_groups]
        self.mask_group = np.array([is_mask_group(nm) for nm in self.group_names] + [True], dtype=bool)
        self.cats = [classify_bone(b) if b else "Other" for b in self.bones]
        self.sides = np.array([{"L": 1, "R": -1, "C": 0}[bone_side(b)] if b else 0 for b in self.bones] + [0])
        self.pal_cats = {c for b, c in zip(self.bones, self.cats) if b}
        self.named = any(b and c != "Other" for b, c in zip(self.bones, self.cats))
        named_map = {i: b for i, b in enumerate(self.bones) if b}
        self.rig, self.rig_evidence = detect_rig_generation(named_map) if named_map else ("unknown", {})

        co = _foreach(me.vertices, "co", 3, np.float32).astype(np.float64)
        if not np.all(np.isfinite(co)):
            raise DoctorError("좌표에 NaN/Inf가 있습니다. Mesh > Clean Up으로 먼저 고치세요.")
        self.co = co
        self.edges = _foreach(me.edges, "vertices", 2, np.int32).astype(np.int64)
        me.calc_loop_triangles()
        self.tris = _foreach(me.loop_triangles, "vertices", 3, np.int32).astype(np.int64)
        self.loop_v = _foreach(me.loops, "vertex_index", 1, np.int32).astype(np.int64)
        # 면에 쓰이지 않는 정점은 내보내지지 않는다. 면이 아예 없으면 전부 본다.
        self.ref = np.zeros(self.n, dtype=bool)
        self.ref[self.loop_v] = True
        if not len(self.loop_v):
            self.ref[:] = True

        self._read_weights(me)
        nonbody = self.wsum(NONBODY_CATS)
        self.nonbody = nonbody >= TH["nonbody"]
        self.core = ~self.nonbody
        self._orient(space)
        self.palette_problem = self._check_palette()
        self._zones()

    # --- 웨이트 ---
    def _read_weights(self, me) -> None:
        rows = [[(e.group, e.weight) for e in v.groups] for v in me.vertices]
        k = max(4, max((len(r) for r in rows), default=0))
        ids = np.full((self.n, k), self.g, dtype=np.int64)
        w = np.zeros((self.n, k), dtype=np.float64)
        for vi, r in enumerate(rows):
            for s, (gi, wt) in enumerate(r):
                if gi < self.g:
                    ids[vi, s] = gi
                    w[vi, s] = wt
        w[self.mask_group[ids]] = 0.0
        self.bad_weight = np.any(~np.isfinite(w) | (w < 0.0), axis=1)
        w = np.where(np.isfinite(w) & (w > 0.0), w, 0.0)
        self.raw_sum = w.sum(axis=1)
        self.count = (w > 1e-6).sum(axis=1)
        self.zero = self.raw_sum < 1e-6
        self.ids = ids
        self.w = np.where(self.zero[:, None], 0.0, w / np.maximum(self.raw_sum, 1e-12)[:, None])
        self.ids_l1 = np.where(self.w > 0.0, ids, -1)

    def wsum(self, cats, side: int | None = None) -> np.ndarray:
        """분류 묶음의 정점별 정규화 웨이트 합."""
        lut = np.zeros(self.g + 1, dtype=bool)
        for i, c in enumerate(self.cats):
            lut[i] = c in cats and self.bones[i] is not None and (side is None or self.sides[i] == side)
        return np.where(lut[self.ids], self.w, 0.0).sum(axis=1)

    def side_wsum(self, side: int) -> np.ndarray:
        return np.where(self.sides[self.ids] == side, self.w, 0.0).sum(axis=1)

    def dense(self, rows: np.ndarray) -> np.ndarray:
        d = np.zeros((len(rows), self.g + 1), dtype=np.float64)
        np.add.at(d, (np.arange(len(rows))[:, None], self.ids[rows]), self.w[rows])
        return d[:, :self.g]

    def group_of(self, cat: str) -> int | None:
        for i, c in enumerate(self.cats):
            if c == cat and self.bones[i]:
                return i
        return None

    # --- 좌표: 위 +Z, 앞 -Y, 왼쪽 +X, 단위 m ---
    def _centroid(self, p, cats, side=None):
        w = self.wsum(cats, side)
        m = self.core & (w >= 0.25)
        return np.average(p[m], axis=0, weights=w[m]) if int(m.sum()) >= 5 else None

    def _z_order(self, p) -> tuple[list[str], int]:
        anchors = {
            "Head": {"Bip001_Head"}, "Neck": {"Bip001_Neck"}, "Spine2": {"Bip001_Spine2"},
            "Pelvis": {"Bip001_Pelvis"}, "Thigh": {"Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02"},
            "Calf": {"Bip001_Calf_Knee"},
        }
        c = {k: self._centroid(p, v) for k, v in anchors.items()}
        bad, seen = [], 0
        for hi, lo, gap in (("Head", "Spine2", -0.02), ("Neck", "Pelvis", 0.05), ("Spine2", "Pelvis", 0.03),
                            ("Pelvis", "Thigh", -0.02), ("Thigh", "Calf", 0.03)):
            if c[hi] is not None and c[lo] is not None:
                seen += 1
                if c[hi][2] - c[lo][2] < gap:
                    bad.append(f"{hi}가 {lo}보다 낮음")
        return bad, seen

    @staticmethod
    def _unit(p) -> float:
        return 0.01 if (np.ptp(p[:, 2]) > 20.0 or np.ptp(p[:, 1]) > 20.0) else 1.0

    def _orient(self, space: str) -> None:
        m = np.array(self.obj.matrix_world, dtype=np.float64)
        self.world = self.co @ m[:3, :3].T + m[:3, 3]
        tries = {"LOCAL": [("LOCAL", self.co)], "WORLD": [("WORLD", self.world)]}.get(
            space, [("LOCAL", self.co), ("WORLD", self.world)])
        best = None
        for label, raw in tries:
            unit = self._unit(raw)
            bad, seen = self._z_order(raw * unit)
            if best is None or len(bad) < len(best[3]):
                best = (label, raw, unit, bad, seen)
        self.space, raw, self.unit, self.z_bad, _ = best
        p = raw * self.unit
        # 좌우 부호: 임포트 때 미러를 켰는지에 따라 뒤집히므로 본 좌우로 직접 판정한다.
        score = 0.0
        for cats in ({"Bip001_Clavicle"}, {"Bip001_UpperArm", "UpArm_Twist01", "UpArm_Twist02"},
                     {"Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02"}, {"Bip001_Forearm"}, {"Bip001_Calf_Knee"},
                     {"Pelvis_04"}, {"Pelvis_01"}, {"Chest_Breast_Main"}):
            for side in (1, -1):
                c = self._centroid(p, cats, side)
                if c is not None and abs(c[0]) > 0.005:
                    score += side * np.sign(c[0])
        self.x_known = score != 0.0
        flip_x = 1.0 if score > 0 else -1.0     # 근거가 없으면 ZZMI 원본 버퍼 기준(-1)
        # 앞뒤 부호: 엉덩이(04)는 고간(01)보다, 등은 가슴보다 뒤에 있다.
        flip_y = 1.0
        for back, front in (({"Pelvis_04"}, {"Pelvis_01"}), ({"Bip001_Spine2"}, {"Chest_Breast_Main"})):
            cb, cf = self._centroid(p, back), self._centroid(p, front)
            if cb is not None and cf is not None and abs(cb[1] - cf[1]) > 0.02:
                flip_y = 1.0 if cb[1] > cf[1] else -1.0
                break
        self.P = p * np.array([flip_x, flip_y, 1.0])

    def _check_palette(self) -> str:
        """이름표가 이 메시와 맞지 않으면 이유를 돌려준다(맞으면 빈 문자열)."""
        if not self.named:
            return ""
        used = np.unique(self.ids[self.w > 1e-6])
        missing = [self.group_names[i] for i in used if i < self.g and self.group_names[i].isdigit() and not self.bones[i]]
        if missing:
            return f"이름표에 없는 그룹이 쓰이고 있습니다({len(missing)}개: {', '.join(missing[:5])}). 다른 컴포넌트의 이름표인지 확인하세요."
        if self.z_bad:
            return f"본 위치가 몸과 맞지 않습니다({self.z_bad[0]}). 다른 컴포넌트의 이름표이거나 메시가 누워 있습니다."
        for label, cats in (("팔", {"Bip001_UpperArm", "UpArm_Twist01", "UpArm_Twist02"}),
                            ("허벅지", {"Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02"})):
            for side in (1, -1):
                c = self._centroid(self.P, cats, side)
                if c is not None and c[0] * side < -0.02:
                    return f"{label} 본의 좌우가 서로 맞지 않습니다. 이름표를 확인하세요."
        return ""

    # --- 구역 (audit_full_body.estimate_fullbody_zones와 같은 식) ---
    def _zones(self) -> None:
        n, p, core = self.n, self.P, self.core
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        ax = np.abs(x)
        none = np.zeros(n, dtype=bool)
        self.zones = {name: none for name in ("CROTCH_FRONT", "CROTCH_MIDLINE", "BUTT_MID")}
        self.neck_col = self.neck_rim = self.neck_comp = none
        self.neck_method = "본 이름 없음"
        self.lower_ok = False
        if not self.named:
            return
        lower_w = self.wsum(LOWER_ANCHOR_BONE_CATS)
        upper_w = self.wsum(UPPER_BODY_BONE_CATS)
        torso_w = self.wsum(UPPER_BODY_BONE_CATS | {"Bip001_Spine"})
        has_lower = core & (lower_w >= 0.25)
        self.lower_ok = self.rig != "zzz_upper_only" and int(has_lower.sum()) >= 10
        if self.lower_ok:
            c_pel = self._centroid(p, {"Bip001_Pelvis"})
            z_pel = float(c_pel[2]) if c_pel is not None else float(np.percentile(z[has_lower], 85))
            hem = core & (lower_w < 0.05) & (torso_w >= 0.85)
            skin = core & ~hem
            band = has_lower & (z >= z_pel - 0.12) & (z <= z_pel + 0.08) & (ax < 0.22)
            if int(band.sum()) >= 10:
                yc = 0.5 * (float(np.percentile(y[band], 5)) + float(np.percentile(y[band], 95)))
                x_hip = min(max(float(np.percentile(ax[band], 92)), 0.10), 0.23)
            else:
                yc, x_hip = float(np.median(y)), 0.15
            z_cr = z_pel - 0.085
            for zz in np.arange(z_pel - 0.145, z_pel - 0.030, 0.004):
                m0 = skin & (z >= zz) & (z < zz + 0.012) & (ax < 0.014) & (np.abs(y - yc) < 0.045)
                m1 = skin & (z >= zz + 0.012) & (z < zz + 0.032) & (ax < 0.018) & (np.abs(y - yc) < 0.055)
                if int(m0.sum()) >= 2 and int(m1.sum()) >= 6:
                    z_cr = float(zz)
                    break
            z_bp = z_cr + 0.068
            scan = (skin & (z >= z_cr + 0.020) & (z <= z_cr + 0.130) & (ax >= 0.025) & (ax <= 0.115)
                    & (y > yc + 0.025) & (y < yc + 0.185))
            if int(scan.sum()) > 30:
                zs = np.arange(z_cr + 0.020, z_cr + 0.125, 0.005)
                y85 = []
                for zz in zs:
                    s = scan & (z >= zz) & (z < zz + 0.010)
                    y85.append(float(np.percentile(y[s], 85)) if int(s.sum()) >= 5 else -1.0)
                bi = int(np.argmax(y85))
                if y85[bi] > -0.5:
                    z_bp = float(zs[bi] + 0.005)
            in_ly = (y >= yc - 0.18) & (y <= yc + 0.22)
            self.zones = {
                "CROTCH_FRONT": skin & (z >= z_cr + 0.005) & (z <= z_cr + 0.125) & (ax <= 0.11) & (y < yc - 0.015) & in_ly,
                "CROTCH_MIDLINE": skin & (z >= z_cr - 0.025) & (z <= z_cr + 0.120) & (ax < 0.005) & (y < yc + 0.020) & in_ly,
                "BUTT_MID": skin & (z >= z_cr + 0.025) & (z <= z_bp + 0.045) & (ax >= 0.020) & (ax <= x_hip * 0.90) & (y > yc + 0.030) & in_ly,
            }

        c_nk = self._centroid(p, {"Bip001_Neck"})
        z_nk = float(c_nk[2]) if c_nk is not None else np.inf
        n_upper = int((core & (upper_w >= 0.40) & (z <= z_nk + 0.05)).sum())
        hair_frac = float((self.wsum({"Hair_Physics"}) >= 0.25).mean())
        if c_nk is None or not len(self.tris):
            self.neck_method = "이 파츠에 목 본 웨이트가 없음" if c_nk is None else "면이 없는 메시"
        elif hair_frac >= 0.45 and n_upper < 10 and int((core & (self.wsum({"Bip001_Neck"}) >= 0.25)).sum()) < 5:
            self.neck_method = "머리카락 파츠"
        else:
            self.neck_col, self.neck_rim, self.neck_comp, self.neck_method = _find_neck_rim(
                p, self.tris, core, self.wsum({"Bip001_Neck"}), self.wsum({"Bip001_Head"}),
                torso_w + lower_w, hair_frac, n_upper)

    def neck_band(self, depth_m: float) -> np.ndarray:
        """얼굴 경계에서 depth 이내이고, 경계와 같은 피부로 이어진 목 정점."""
        out = np.zeros(self.n, dtype=bool)
        if int(self.neck_rim.sum()) < 5:
            return out
        cand = np.flatnonzero(self.neck_comp & self.core)
        tree = _kd(self.P[self.neck_rim])
        for vi in cand:
            if tree.find(self.P[vi])[2] <= depth_m:
                out[vi] = True
        return out | self.neck_rim


def _kd(points: np.ndarray):
    tree = kdtree.KDTree(len(points))
    for i, pt in enumerate(points):
        tree.insert(pt, i)
    tree.balance()
    return tree


def weld_ids(p_m: np.ndarray) -> np.ndarray:
    """0.1mm 격자로 같은 자리 정점을 묶는다(UV로 갈라진 정점 대응)."""
    _, inv = np.unique(np.round(p_m * 10000.0).astype(np.int64), axis=0, return_inverse=True)
    return np.asarray(inv).reshape(-1)


def _find_neck_rim(P, tris, core, nk_w, hd_w, torso_w, hair_frac, n_upper):
    """감사기의 _extract_primary_neck_and_open_rim과 같은 순위로 주 목 덩어리와 열린 경계를 고른다."""
    n = len(P)
    none = np.zeros(n, dtype=bool)
    m_nk = core & (nk_w >= 0.25)
    if int(m_nk.sum()) < 5:
        return none, none, none, "목 본 정점 부족"
    pid = weld_ids(P)
    n_pos = int(pid.max()) + 1
    pf = pid[tris]
    ok = ((pf[:, 0] != pf[:, 1]) & (pf[:, 1] != pf[:, 2]) & (pf[:, 0] != pf[:, 2])
          & core[tris].all(axis=1))
    pf = pf[ok]
    if not len(pf):
        return none, none, none, "목 피부 면 없음"
    pf = np.unique(np.sort(pf, axis=1), axis=0)
    pe = np.sort(np.vstack([pf[:, [0, 1]], pf[:, [1, 2]], pf[:, [2, 0]]]), axis=1)
    ue, edge_cnt = np.unique(pe, axis=0, return_counts=True)
    adj: list[list[int]] = [[] for _ in range(n_pos)]
    for u, v in ue.tolist():
        adj[u].append(v)
        adj[v].append(u)

    def per_pos(vals):
        return np.bincount(pid, weights=np.where(core, vals, 0.0), minlength=n_pos)

    pos_nk, pos_hd, pos_to = per_pos(nk_w), per_pos(hd_w), per_pos(torso_w)
    pos_cnt = np.bincount(pid, weights=m_nk.astype(np.float64), minlength=n_pos)
    pos_v = np.bincount(pid, weights=core.astype(np.float64), minlength=n_pos)
    seen = np.zeros(n_pos, dtype=bool)
    comps = []
    for s in np.flatnonzero(pos_cnt > 0).tolist():
        if seen[s]:
            continue
        comp, q = [], deque([s])
        seen[s] = True
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nb in adj[cur]:
                if not seen[nb]:
                    seen[nb] = True
                    q.append(nb)
        ca = np.asarray(comp, dtype=np.int64)
        if pos_cnt[ca].sum() < 5:
            continue
        in_c = np.zeros(n_pos, dtype=bool)
        in_c[ca] = True
        c_nh = core & in_c[pid] & ((nk_w + hd_w) >= 0.25)
        span = float(np.ptp(P[c_nh, 2])) if int(c_nh.sum()) >= 5 else 0.0
        nks, hds, tws = float(pos_nk[ca].sum()), float(pos_hd[ca].sum()), float(pos_to[ca].sum())
        rat = hds / max(nks + hds, 1e-6)
        col, bridge = int(span >= 0.030), min(nks, hds)
        if col and tws >= 5.0 and 0.25 <= rat <= 0.95 and bridge >= 3.0:
            key = (2, col, round(tws, 2), round(bridge, 3))
        elif col and 0.25 <= rat <= 0.95 and hds >= 2.0:
            key = (1, col, round(bridge, 3), round(hds, 3))
        else:
            key = (0, col, round(nks, 3), round(tws, 2))
        comps.append((key + (int(pos_v[ca].sum()),), ca, nks, hds))
    if not comps:
        return none, none, none, "목 덩어리를 찾지 못함"
    comps.sort(key=lambda c: c[0], reverse=True)
    use = [c for c in comps if c[0][0] >= 1] or comps[:1]
    first = None
    for _, ca, nks, hds in use:
        nc, nr, why = _extract_open_rim_for_component(
            P, pid, n_pos, ue, edge_cnt, ca, core, m_nk, nk_w, hd_w, nks, hds, hair_frac, n_upper)
        in_c = np.zeros(n_pos, dtype=bool)
        in_c[ca] = True
        comp_v = core & in_c[pid]
        if int(nr.sum()) >= 5:
            return nc, nr, comp_v, "열린 경계 감지"
        first = first or (nc, none, comp_v, {
            "closed_neck_no_open_boundary": "목이 막혀 있어 열린 경계가 없음",
            "neck_col_too_short": "목 기둥이 너무 짧음",
        }.get(why, "얼굴과 맞닿는 열린 경계를 찾지 못함"))
    return first


# =============================================================================
# 5. 버텍스 컬러: 내보낸 uint8 기준으로 읽고 쓰기
# =============================================================================
#
# Blender 색 속성은 형식마다 값의 뜻이 다르다.
#   BYTE_COLOR  : 8비트 sRGB로 저장. .color_srgb = 저장 바이트/255, .color = 선형으로 변환한 값
#   FLOAT_COLOR : 실수 그대로 저장. .color = 저장값, .color_srgb = sRGB로 변환한 값
# XXMI Tools는 FLOAT_COLOR의 .color를, BYTE_COLOR(CORNER)는 저장 바이트를 그대로 x255 해서 내보낸다.
# 그래서 형식별로 "내보내기가 읽는 값"을 기준으로 역보정한다. 알파에는 감마가 걸리지 않는다.

def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


# BYTE_COLOR를 .color(선형)로 읽는 도구에서 저장 바이트 -> 내보낸 바이트
_BYTE_AS_LINEAR = np.rint(_srgb_to_linear(np.arange(256) / 255.0) * 255.0).astype(np.int64)


def color_attribute(me):
    """XXMI Tools가 내보내는 'COLOR'를 먼저 쓰고, 없으면 활성 색 속성을 쓴다."""
    attr = me.color_attributes.get("COLOR") or me.color_attributes.active_color
    if attr is None:
        return None
    if attr.data_type not in {"BYTE_COLOR", "FLOAT_COLOR"} or attr.domain not in {"POINT", "CORNER"}:
        raise DoctorError(f"지원하지 않는 색 속성입니다: {attr.data_type}/{attr.domain}")
    return attr


def _color_field(attr, reader: str) -> str:
    """내보내기 도구가 실제로 읽는 값의 속성 이름."""
    if reader == "SRGB" or (reader == "XXMI" and attr.data_type == "BYTE_COLOR"):
        return "color_srgb"
    return "color"


def read_export_bytes(attr, reader: str = "XXMI") -> np.ndarray:
    """내보냈을 때의 RGBA uint8. 행은 POINT면 정점, CORNER면 루프."""
    vals = _foreach(attr.data, _color_field(attr, reader), 4, np.float32).astype(np.float64)
    return np.clip(np.rint(np.nan_to_num(vals) * 255.0), 0, 255).astype(np.uint8)


def write_export_bytes(attr, rows: np.ndarray, channels: dict[int, Any], reader: str = "XXMI") -> None:
    """rows 행의 지정 채널만 바꿔 내보낸 바이트가 목표값이 되게 한다. 다시 읽어 다르면 되돌린다."""
    before = read_export_bytes(attr, reader)
    want = before.copy()
    for ch, val in channels.items():
        want[rows, ch] = val
    is_byte = attr.data_type == "BYTE_COLOR"
    store = "color_srgb" if is_byte else "color"      # 저장값과 1:1로 대응하는 쪽
    raw = _foreach(attr.data, store, 4, np.float32)
    new = raw.copy()
    field = _color_field(attr, reader)
    for ch in channels:
        t = want[rows, ch].astype(np.int64)
        if ch == 3 or field == store:
            v = t / 255.0
        elif is_byte:                                  # 선형으로 읽는 도구 + 8비트 sRGB 저장
            inv = np.array([int(np.argmin(np.abs(_BYTE_AS_LINEAR - k))) for k in range(256)])
            if np.any(_BYTE_AS_LINEAR[inv[t]] != t):
                raise DoctorError("BYTE_COLOR로는 이 값을 정확히 저장할 수 없습니다. 색 속성을 FLOAT_COLOR로 바꾸거나 '내보내기 방식'을 XXMI Tools로 두세요.")
            v = inv[t] / 255.0
        else:                                          # sRGB로 읽는 도구 + 실수 저장
            v = _srgb_to_linear(t / 255.0)
        new[rows, ch] = v
    attr.data.foreach_set(store, new.ravel())
    if not np.array_equal(read_export_bytes(attr, reader), want):
        attr.data.foreach_set(store, raw.ravel())
        raise DoctorError("색을 쓴 뒤 다시 읽은 값이 목표와 달라 되돌렸습니다.")


def color_rows(attr, body: Body, vmask: np.ndarray) -> np.ndarray:
    """정점 마스크 -> 색 속성 행 번호."""
    return np.flatnonzero(vmask if attr.domain == "POINT" else vmask[body.loop_v])


def any_corner(attr, body: Body, row_mask: np.ndarray) -> np.ndarray:
    """색 속성 행 마스크 -> 하나라도 걸린 정점 마스크."""
    if attr.domain == "POINT":
        return row_mask.copy()
    out = np.zeros(body.n, dtype=bool)
    out[body.loop_v[row_mask]] = True
    return out


# =============================================================================
# 6. 진단
# =============================================================================

OK, INFO, WARN, FAIL, NA = "OK", "INFO", "WARN", "FAIL", "NA"
STATUS_TEXT = {OK: "정상", INFO: "참고", WARN: "주의", FAIL: "결함", NA: "검사 안 함"}
STATUS_ICON = {OK: "CHECKMARK", INFO: "INFO", WARN: "ERROR", FAIL: "CANCEL", NA: "REMOVE"}

DEFECTS = (
    ("ZERO", "0-가중치"),
    ("OVER4", "4본 초과 (5본 이상)"),
    ("SUM", "합계가 1.0이 아님"),
    ("CROSS", "좌우 섞임 (|X| > 8mm)"),
    ("FIXN", "Pelvis_FixN 잔류"),
    ("P01", "Pelvis_01 사용"),
    ("SPINE", "Spine 하체 침투"),
    ("EDGE", "급전환 엣지 (L1 > 0.6)"),
    ("RIM_HEAD", "목 경계 Head < 90%"),
    ("RIM_A", "목 경계 COLOR.A = 0"),
    ("COLOR_G", "COLOR.G가 127~128 아님"),
    ("COLOR_B5", "COLOR.B Bit 5 켜짐"),
)


def _pct(m, total) -> float:
    return 100.0 * float(m.sum()) / total if total else 0.0


def _grade(pct: float, warn: float, fail: float | None, count: int) -> str:
    if fail is not None and pct > fail:
        return FAIL
    if pct > warn:
        return WARN
    return INFO if count else OK


def diagnose(b: Body, reader: str = "XXMI") -> dict[str, dict[str, Any]]:
    """결함별 {mask, edges, count, status, note}. mask는 정점, edges는 엣지 번호."""
    empty = np.zeros(b.n, dtype=bool)
    res = {k: {"mask": empty, "edges": None, "count": 0, "status": NA, "note": ""} for k, _ in DEFECTS}

    def put(key, mask, status, note="", edges=None):
        cnt = int(len(edges)) if edges is not None else int(mask.sum())
        res[key].update(mask=mask, edges=edges, count=cnt, status=status, note=note)

    core = b.core & b.ref
    n_core = int(core.sum())
    m = b.zero & b.ref
    put("ZERO", m, FAIL if m.any() else OK)
    m = core & (b.count > 4)
    put("OVER4", m, FAIL if m.any() else OK, "내보낼 때 5번째 본부터 버려짐" if m.any() else "")
    m = core & ~b.zero & ((np.abs(b.raw_sum - 1.0) > TH["sum_tol"]) | b.bad_weight)
    put("SUM", m, FAIL if m.any() else OK)

    # 엣지 L1: 손·손가락과 목 기둥 안쪽은 원래 급하므로 뺀다.
    if len(b.edges):
        soft = b.wsum({"Bip001_Hand", "Finger"}) < 0.25
        e = b.edges
        el = np.linalg.norm(b.P[e[:, 0]] - b.P[e[:, 1]], axis=1)
        use = (core[e] & soft[e] & ~b.zero[e]).all(axis=1) & ~b.neck_col[e].all(axis=1) & (el > 1e-6) & (el <= TH["l1_max_len"])
        ei = np.flatnonzero(use)
        if len(ei) >= 5:
            u, v = e[ei, 0], e[ei, 1]
            chunk = max(256, 800000 // b.ids.shape[1] ** 2)
            l1 = compute_sparse_l1(b.ids_l1[u], b.w[u], b.ids_l1[v], b.w[v], already_collapsed=True, chunk_size=chunk)
            l1 = l1 / np.maximum(el[ei] / TH["l1_ref"], 1.0)
            hit = ei[l1 > TH["l1_gt"]]
            m = empty.copy()
            m[e[hit].ravel()] = True
            pct = 100.0 * len(hit) / len(ei)
            put("EDGE", m, _grade(pct, TH["l1_warn"], TH["l1_fail"], len(hit)), f"엣지의 {pct:.2f}%", edges=hit)

    # 본 이름이 있어야 하는 검사
    if not b.named or b.palette_problem:
        for k in ("CROSS", "FIXN", "P01", "SPINE", "RIM_HEAD", "RIM_A"):
            res[k]["note"] = "이름표가 맞지 않음" if b.palette_problem else "이름표 필요"
    elif b.rig in ("wwmi_external", "mixed_unsupported"):
        for k in ("CROSS", "FIXN", "P01", "SPINE", "RIM_HEAD", "RIM_A"):
            res[k]["note"] = "지원하지 않는 뼈대"
    else:
        x = b.P[:, 0]
        side = core & (np.abs(x) > TH["side_x"])
        opp = np.where(x > 0, b.side_wsum(-1), b.side_wsum(1))
        m = side & (opp >= TH["side_w"])
        pct = _pct(m, int(side.sum()))
        put("CROSS", m, _grade(pct, TH["lr_warn"], TH["lr_fail"], int(m.sum())), f"{pct:.2f}%" if m.any() else "")

        if b.rig != "skn_pelvis_modern":
            why = "구형 골격은 해당 없음" if b.rig == "legacy_pelvis_lr" else "신형 골반 본 없음"
            res["FIXN"]["note"] = res["P01"]["note"] = why
        else:
            m = core & (b.wsum({"Pelvis_FixN"}) > 1e-6)
            put("FIXN", m, FAIL if m.any() else OK)
            w01 = b.wsum({"Pelvis_01"})
            m = core & (w01 > 1e-6)
            cf = b.zones["CROTCH_FRONT"]
            mean = float(w01[cf].mean() * 100.0) if int(cf.sum()) >= 5 else 0.0
            put("P01", m, WARN if mean > TH["p01_warn"] else (INFO if m.any() else OK),
                f"고간 정면 평균 {mean:.1f}%" if m.any() else "")

        if not b.lower_ok:
            res["SPINE"]["note"] = "이 파츠에 하체 없음"
        else:
            sp = b.wsum(SPINE_CATS) * 100.0
            m, st, parts = empty.copy(), OK, []
            for zn, warn, fail in SPINE_ZONES:
                zm = b.zones[zn] & b.ref
                if int(zm.sum()) < 5:
                    continue
                m |= zm & (sp > (warn if warn is not None else fail))
                mean = float(sp[zm].mean())
                if mean > fail:
                    st = FAIL
                    parts.append(f"{zn} {mean:.0f}%")
                elif warn is not None and mean > warn:
                    st = st if st == FAIL else WARN
                    parts.append(f"{zn} {mean:.0f}%")
            put("SPINE", m, INFO if (st == OK and m.any()) else st, ", ".join(parts))

        rim = b.neck_rim
        if int(rim.sum()) < 5:
            res["RIM_HEAD"]["note"] = res["RIM_A"]["note"] = b.neck_method
        else:
            hd = b.wsum({"Bip001_Head"}) * 100.0
            m = rim & (hd < TH["rim_head_warn"])
            mean = float(hd[rim].mean())
            st = FAIL if mean < TH["rim_head_fail"] else WARN if mean < TH["rim_head_warn"] else INFO if m.any() else OK
            put("RIM_HEAD", m, st, f"경계 {int(rim.sum())}정점, 평균 {mean:.0f}%")

    attr = color_attribute(b.obj.data)
    if attr is None:
        for k in ("RIM_A", "COLOR_G", "COLOR_B5"):
            res[k]["note"] = "색 속성 없음"
        return res
    col = read_export_bytes(attr, reader)
    rows = color_rows(attr, b, core)
    rmask = np.zeros(len(col), dtype=bool)
    rmask[rows] = True
    if len(rows):
        g, bl = col[:, 1], col[:, 2]
        bad = rmask & (g != 127) & (g != 128)
        ok_pct = 100.0 - _pct(bad, len(rows))
        note = ""
        if bad.any():
            twice = float(np.mean(np.isin(g[bad], (54, 55, 56, 187, 188, 189))))
            note = "128이 55/188로 바뀜: 감마 이중 변환" if twice > 0.5 else f"정상 비율 {ok_pct:.0f}%"
        put("COLOR_G", any_corner(attr, b, bad), WARN if ok_pct < TH["g_ok_warn"] else (INFO if bad.any() else OK), note)
        bit = rmask & ((bl & 0x20) != 0)
        pct = _pct(bit, len(rows))
        put("COLOR_B5", any_corner(attr, b, bit), _grade(pct, TH["bit5_warn"], TH["bit5_fail"], int(bit.sum())),
            f"{pct:.2f}%" if bit.any() else "")
    if not res["RIM_A"]["note"]:
        rr = color_rows(attr, b, b.neck_rim)
        a = col[rr, 3]
        z = np.zeros(len(col), dtype=bool)
        z[rr[a == 0]] = True
        m = any_corner(attr, b, z)
        weak = len(a) and (float(np.mean(a > 0)) * 100.0 < TH["rim_a_gt0_warn"] or float(a.mean()) < TH["rim_a_mean_warn"])
        put("RIM_A", m, WARN if weak else (INFO if m.any() else OK), f"경계 A 평균 {a.mean():.0f}" if len(a) else "")
    return res


# =============================================================================
# 7. 치료 계산 (여기서는 메시를 바꾸지 않는다)
# =============================================================================

def limit_top4(d: np.ndarray, cats: list[str], bones: list[str | None]) -> np.ndarray:
    """보존 본을 먼저 남기고 4본으로 줄인 뒤 합계를 1.0으로 맞춘다.

    순서: 가장 큰 본과 25% 이상인 본 -> 1% 이상인 보존 본 -> 나머지 큰 순.
    """
    d = np.where(np.isfinite(d) & (d > 0.0), d, 0.0)
    s = d.sum(axis=1, keepdims=True)
    d = np.where(s > 1e-12, d / np.maximum(s, 1e-12), 0.0)
    d[d <= 1e-6] = 0.0
    if d.shape[1] > 4:
        protect = np.array([bool(bn) and c in PRESERVE_CATS for bn, c in zip(bones, cats)], dtype=bool)
        top = d >= d.max(axis=1, keepdims=True)
        key = d + 10.0 * ((d >= MAIN_AXIS_MIN) | top) + 5.0 * (protect[None, :] & (d >= PRESERVE_MIN))
        key[d <= 0.0] = -1.0
        drop = np.argsort(-key, axis=1, kind="stable")[:, 4:]
        np.put_along_axis(d, drop, 0.0, axis=1)
    s = d.sum(axis=1, keepdims=True)
    return np.where(s > 1e-12, d / np.maximum(s, 1e-12), 0.0)


def plan_candidate_b(b: Body, cats: set[str]) -> tuple[np.ndarray, np.ndarray]:
    """Pelvis_FixN / Pelvis_01 -> Bip001_Pelvis 합산 이관."""
    if b.rig == "legacy_pelvis_lr":
        raise DoctorError("구형 골격(legacy_pelvis_lr)이라 막았습니다. Pelvis_L/R과 Thigh_fix는 Pelvis_01/FixN의 다른 이름이 아닙니다. 원래 웨이트를 그대로 쓰세요.")
    if b.rig != "skn_pelvis_modern":
        raise DoctorError(f"신형 골반 골격에서만 쓸 수 있습니다. 판별 결과: {RIG_LABEL.get(b.rig, b.rig)}")
    dst = b.group_of("Bip001_Pelvis")
    if dst is None:
        raise DoctorError("이 컴포넌트에 Bip001 Pelvis 그룹이 없습니다. 그룹을 새로 만들면 번호가 밀리므로 중단합니다.")
    rows = np.flatnonzero(b.core & (b.wsum(cats) > 1e-6))
    d = b.dense(rows)
    src = [i for i, c in enumerate(b.cats) if c in cats and b.bones[i]]
    d[:, dst] += d[:, src].sum(axis=1)
    d[:, src] = 0.0
    return rows, limit_top4(d, b.cats, b.bones)


def plan_cross_clean(b: Body) -> tuple[np.ndarray, np.ndarray, int]:
    """|X| > 8mm에서 반대쪽 본을 지운다. 남는 웨이트가 25% 미만이면 같은 쪽 짝 본으로 옮긴다."""
    x = b.P[:, 0]
    opp = np.where(x > 0, b.side_wsum(-1), b.side_wsum(1))
    rows = np.flatnonzero(b.core & ~b.zero & (np.abs(x) > TH["side_x"]) & (opp >= TH["side_w"]))
    d = b.dense(rows)
    sides = b.sides[:b.g]
    opposite = np.where(x[rows, None] > 0, sides[None, :] == -1, sides[None, :] == 1)
    moved = np.where(opposite, d, 0.0)
    d[opposite] = 0.0
    short = d.sum(axis=1) < 0.25
    if short.any():
        index = {bn: i for i, bn in enumerate(b.bones) if bn}
        for gi, bn in enumerate(b.bones):
            pair = index.get(mirror_bone_name(bn)) if bn else None
            if pair is not None:
                d[short, pair] += moved[short, gi]
    ok = d.sum(axis=1) > 1e-6
    return rows[ok], limit_top4(d[ok], b.cats, b.bones), int((~ok).sum())


def plan_top4(b: Body, include_cloth: bool, fill_zero: bool) -> tuple[np.ndarray, np.ndarray, int, int]:
    """(행, 새 웨이트, 이름표가 없어 못 줄인 수, 채우지 못한 0-가중치 수)."""
    scope = np.ones(b.n, dtype=bool) if include_cloth else b.core
    work = scope & ~b.zero & ((b.count > 4) | b.bad_weight | (np.abs(b.raw_sum - 1.0) > 1e-5))
    skipped = 0
    if not b.named:                                    # 보존 본을 모르면 자르지 않는다
        skipped = int((work & (b.count > 4)).sum())
        work &= b.count <= 4
    rows = np.flatnonzero(work)
    new = limit_top4(b.dense(rows), b.cats, b.bones)
    left = 0
    zero = np.flatnonzero(b.zero & b.ref)
    if fill_zero and len(zero) and not b.zero.all():
        donor = {}
        nbs: dict[int, list[int]] = {int(v): [] for v in zero}
        for u, v in b.edges[b.zero[b.edges].any(axis=1)].tolist():
            if u in nbs:
                nbs[u].append(v)
            if v in nbs:
                nbs[v].append(u)
        todo = set(nbs)
        while todo:                                    # 1) 이어진 정점에서 가까운 순으로
            step = {}
            for v in todo:
                have = [(float(np.linalg.norm(b.P[v] - b.P[q])), donor.get(q, q)) for q in nbs[v]
                        if q in donor or not b.zero[q]]
                if have:
                    step[v] = min(have)[1]
            if not step:
                break
            donor.update(step)
            todo -= set(step)
        if todo:                                       # 2) 떨어진 조각은 10mm 안의 같은 쪽 정점에서
            good = np.flatnonzero(~b.zero)
            tree = _kd(b.P[good])
            for v in sorted(todo):
                for _, i, dist in tree.find_n(b.P[v], 8):
                    q = int(good[i])
                    if dist <= 0.010 and not (abs(b.P[v][0]) > TH["side_x"] and b.P[v][0] * b.P[q][0] < 0):
                        donor[v] = q
                        break
        left = len(zero) - len(donor)
        if donor:
            zr = np.array(sorted(donor), dtype=np.int64)
            src = np.array([donor[int(v)] for v in zr], dtype=np.int64)
            if not b.named:
                few = b.count[src] <= 4
                left += int((~few).sum())
                zr, src = zr[few], src[few]
            rows = np.concatenate([rows, zr])
            new = np.vstack([new, limit_top4(b.dense(src), b.cats, b.bones)])
    else:
        left = len(zero)
    return rows, new, skipped, left


def write_weights(obj, b: Body, rows: np.ndarray, new: np.ndarray) -> None:
    """바뀐 항목만 쓴다. 그룹은 만들거나 지우지 않는다."""
    vgs = obj.vertex_groups
    verts = obj.data.vertices
    for r, vi in enumerate(rows.tolist()):
        row = new[r]
        keep = set(np.flatnonzero(row > 0.0).tolist())
        for gi in [e.group for e in verts[vi].groups]:
            if gi < b.g and gi not in keep and not b.mask_group[gi]:
                vgs[gi].remove([vi])
        for gi in keep:
            vgs[gi].add([vi], float(row[gi]), "REPLACE")


def check_written(obj, b: Body, rows: np.ndarray) -> None:
    """쓴 정점의 NaN·음수·합계·본 개수를 다시 확인한다."""
    after = Body(obj, b.palette, b.space)
    bad = after.bad_weight[rows] | (after.count[rows] > 4) | (np.abs(after.raw_sum[rows] - 1.0) > 1e-4)
    if bad.any():
        raise RuntimeError(f"쓰기 확인 실패: {int(bad.sum())}정점")


def pair_space(a: Body, r: Body, rows: np.ndarray, ref_rows: np.ndarray):
    """두 오브젝트를 겹쳐 볼 좌표를 고른다. 참조를 옆으로 치워 둬도 로컬 좌표로 맞춘다."""
    best = None
    for name, pa, pr in (("WORLD", a.world, r.world), ("LOCAL", a.co, r.co)):
        tree = _kd(pr[ref_rows])
        unit = a._unit(pa)
        hits = [tree.find(pa[v]) for v in rows]
        dist = np.array([h[2] for h in hits]) * unit
        idx = np.array([ref_rows[h[1]] for h in hits], dtype=np.int64)
        med = float(np.median(dist))
        if best is None or med < best[0] - 1e-6:
            best = (med, name, idx, dist, pr)
    return best[1:]


# =============================================================================
# 8. 설정과 저장 항목
# =============================================================================

def _is_mesh(_self, obj) -> bool:
    return obj.type == "MESH"


def _on_group_index(self, _context) -> None:
    """이름표에서 항목을 누르면 실제 버텍스 그룹도 활성화한다."""
    obj = self.id_data
    if 0 <= self.group_index < len(self.groups):
        vi = self.groups[self.group_index].vg_index
        if 0 <= vi < len(obj.vertex_groups):
            obj.vertex_groups.active_index = vi


class ZZZFD_GroupItem(bpy.types.PropertyGroup):
    vg_index: IntProperty()
    label: StringProperty()
    tier: StringProperty()
    count: IntProperty()
    estimated: BoolProperty()


class ZZZFD_ResultItem(bpy.types.PropertyGroup):
    label: StringProperty()
    note: StringProperty()
    status: StringProperty()
    count: IntProperty()


class ZZZFD_ObjectData(bpy.types.PropertyGroup):
    palette_json: StringProperty(options={"HIDDEN"})
    palette_name: StringProperty()
    groups: CollectionProperty(type=ZZZFD_GroupItem)
    group_index: IntProperty(update=_on_group_index)
    group_warning: StringProperty()
    results: CollectionProperty(type=ZZZFD_ResultItem)
    rig: StringProperty()
    summary: StringProperty()
    problem: StringProperty()


class ZZZFD_Settings(bpy.types.PropertyGroup):
    make_backup: BoolProperty(
        name="치료 전에 백업 만들기", default=True,
        description="<오브젝트>_zzz_backup 복제본을 만든다. 내보내기를 방해하지 않도록 장면 밖(ZZZ_Doctor_Backup)에 둔다")
    coord_space: EnumProperty(
        name="좌표", default="AUTO",
        items=[("AUTO", "자동", "본 위치로 로컬/월드 중 맞는 쪽을 고른다"),
               ("LOCAL", "로컬", "메시 좌표 그대로"), ("WORLD", "월드", "오브젝트 변형을 적용한 좌표")])
    color_reader: EnumProperty(
        name="내보내기 방식", default="XXMI",
        items=[("XXMI", "XXMI Tools", "FLOAT_COLOR는 값 그대로, BYTE_COLOR는 저장 바이트 그대로 내보낸다"),
               ("LINEAR", "선형값 x255", ".color 값을 그대로 x255 하는 스크립트용"),
               ("SRGB", "sRGB값 x255", ".color_srgb 값을 x255 하는 스크립트용")])
    rim_source: EnumProperty(
        name="경계", default="AUTO",
        items=[("AUTO", "자동 감지", "목 피부의 열린 경계를 찾는다"),
               ("SELECTED", "선택한 정점", "Edit Mode에서 직접 고른 정점을 경계로 쓴다")])
    use_snap: BoolProperty(name="참조 얼굴에 붙이기", default=False,
                           description="경계 정점을 아래 거리 안의 얼굴 경계 정점 위치로 옮긴다")
    ref_face: PointerProperty(name="얼굴", type=bpy.types.Object, poll=_is_mesh,
                              description="게임에서 실제로 쓸 얼굴 메시")
    snap_mm: FloatProperty(name="거리 (mm)", default=0.5, min=0.01, max=5.0)
    ref_body: PointerProperty(name="공식 몸", type=bpy.types.Object, poll=_is_mesh,
                              description="같은 캐릭터, 같은 컴포넌트의 공식 순정 메시")
    neck_depth_mm: FloatProperty(name="경계 아래 (mm)", default=40.0, min=5.0, max=80.0)
    match_mm: FloatProperty(name="짝 찾기 한도 (mm)", default=10.0, min=0.5, max=50.0,
                            description="이보다 먼 정점에서는 복사하지 않는다")
    r_mode: EnumProperty(name="R (외곽선)", default="90",
                         items=[("90", "90", "불투명 피부·밀착 의상"), ("102", "102", "조금 굵게"),
                                ("CUSTOM", "직접 입력", "")])
    r_custom: IntProperty(name="R", default=60, min=0, max=255)
    keep_r0: BoolProperty(name="R=0 정점은 그대로", default=True,
                          description="망사·레이스·겹친 안쪽처럼 일부러 외곽선을 끈 곳을 지킨다")
    a_mode: EnumProperty(name="A (목 전환)", default="NECK",
                         items=[("NECK", "목은 보존, 나머지 0", ""), ("KEEP", "전부 보존", "")])
    include_cloth: BoolProperty(name="물리 천도 포함", default=False,
                                description="기본은 물리 본 비중 25% 이상인 정점을 건드리지 않는다")
    fill_zero: BoolProperty(name="0-가중치는 이웃에서 채우기", default=True)


# =============================================================================
# 9. 이름표 · 진단 결과 갱신, 백업
# =============================================================================

def neck_hint(obj, b: Body | None = None) -> str:
    name = obj.name.lower()
    part = next((p for keys, p in NECK_COMPONENT if any(k in name for k in keys)), None)
    text = f"목 이음매 컴포넌트: {part}" if part else "목 이음매: 대부분 Body (미야비·유즈하 Legs, 트리거·야나기 Hair, 아스트라 Torso)"
    if b is not None and int(b.neck_rim.sum()) >= 5:
        text = f"이 메시에서 목 경계 {int(b.neck_rim.sum())}정점 감지"
    return text


def estimate_roles(b: Body) -> list[str]:
    """이름표가 없을 때 그룹 무게중심으로 역할을 추정한다(감사기 --inspect-groups와 같은 식)."""
    p = b.P
    z = p[:, 2]
    zmin, zmax = float(np.percentile(z, 0.5)), float(np.percentile(z, 99.5))
    if zmin < 0.30:
        base, height = zmin, max(zmax - zmin, 1.62)
    else:
        base, height = 0.0, max(zmax / 0.90 if zmax < 1.52 else zmax, 1.62)
    ymed = float(np.median(p[:, 1]))
    flat, w = b.ids.ravel(), b.w.ravel()
    ws = np.bincount(flat, weights=w, minlength=b.g + 1)
    cen = [np.bincount(flat, weights=w * np.repeat(p[:, a], b.ids.shape[1]), minlength=b.g + 1) / np.maximum(ws, 1e-9)
           for a in range(3)]
    out = []
    for i in range(b.g):
        if ws[i] <= 1e-4:
            out.append("비어 있음")
            continue
        cx, cy, zr = cen[0][i], cen[1][i], (cen[2][i] - base) / height
        mid, ax = abs(cx) < 0.015, abs(cx)
        if zr >= 0.84:
            role = "Head/Neck" if mid else "Hair/Ear"
        elif zr >= 0.72:
            role = "Spine2/Clavicle 중앙" if mid else "UpperArm/Shoulder" if ax > 0.12 else "Chest/Breast" if cy < ymed - 0.03 else "Clavicle/Scapula"
        elif zr >= 0.59:
            role = "Spine/Spine1" if mid else "Forearm/Hand" if ax > 0.18 else "Rib/Waist"
        elif zr >= 0.45:
            role = "Bip001 Pelvis" if mid else "Pelvis_01(앞)" if cy < ymed - 0.02 else "Pelvis_04(뒤)" if cy > ymed + 0.02 else "Pelvis_02/옆 골반"
        else:
            role = "Thigh/RouTui/Calf"
        out.append(role)
    return out


def refresh_groups(obj, b: Body) -> None:
    data = obj.zzz_doctor
    used = b.w > 1e-6
    counts = np.bincount(b.ids[used], minlength=b.g + 1)
    roles = estimate_roles(b) if any(bn is None for bn in b.bones) else None
    active = obj.vertex_groups.active_index
    data.groups.clear()
    for i, vg in enumerate(obj.vertex_groups):
        it = data.groups.add()
        it.vg_index = i
        it.count = int(counts[i])
        bone = b.bones[i]
        it.estimated = bone is None
        if bone:
            it.label = bone
            it.tier = TIER_LABEL.get(b.cats[i], "보존" if b.cats[i] in PRESERVE_CATS else b.cats[i])
        else:
            it.label = "내보내기에서 0 처리" if b.mask_group[i] else f"추정: {roles[i]}"
            it.tier = "" if b.palette else "이름표 없음"
        it.name = f"{vg.name} {it.label}"              # UIList 검색용
    data.group_index = max(active, 0)
    notes = []
    if any(nm.isdigit() and int(nm) != i for i, nm in enumerate(b.group_names)):
        notes.append("그룹 이름과 순서가 다릅니다. XXMI Tools는 순서로 내보냅니다.")
    extra = [nm for nm in b.group_names if not nm.isdigit() and not is_mask_group(nm)]
    if extra and any(nm.isdigit() for nm in b.group_names):
        notes.append(f"숫자가 아닌 그룹 {len(extra)}개도 함께 내보내집니다: {extra[0]}")
    data.group_warning = " ".join(notes)


def refresh_results(obj, b: Body, reader: str) -> dict[str, dict[str, Any]]:
    data = obj.zzz_doctor
    res = diagnose(b, reader)
    data.results.clear()
    for key, label in DEFECTS:
        it = data.results.add()
        it.name, it.label = key, label
        it.count, it.status, it.note = res[key]["count"], res[key]["status"], res[key]["note"]
    data.rig = RIG_LABEL.get(b.rig, b.rig) if b.named else "이름표를 불러오면 판별합니다"
    data.summary = f"몸 {int(b.core.sum()):,}정점 검사, 물리 천·머리카락 {int(b.nonbody.sum()):,}정점 제외"
    data.problem = b.palette_problem
    return res


BACKUP_COLLECTION = "ZZZ_Doctor_Backup"


def backups_of(obj) -> list:
    found = [o for o in bpy.data.objects if o.type == "MESH" and o.get("zzz_doctor_source") == obj.name]
    return sorted(found, key=lambda o: o.get("zzz_doctor_no", 0), reverse=True)


def make_backup(obj):
    """복제본을 장면 밖 컬렉션에 둔다. 가짜 사용자를 걸어 저장해도 지워지지 않는다."""
    no = max([o.get("zzz_doctor_no", 0) for o in backups_of(obj)], default=0) + 1
    bk = obj.copy()
    bk.data = obj.data.copy()
    bk.name = f"{obj.name}_zzz_backup"
    bk.data.name = bk.name
    bk["zzz_doctor_source"] = obj.name
    bk["zzz_doctor_no"] = no
    bk.use_fake_user = True
    coll = bpy.data.collections.get(BACKUP_COLLECTION) or bpy.data.collections.new(BACKUP_COLLECTION)
    coll.use_fake_user = True
    coll.objects.link(bk)
    return bk


def swap_mesh(obj, mesh) -> None:
    old = obj.data
    name = old.name
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    mesh.name = name


# =============================================================================
# 10. 오퍼레이터
# =============================================================================

def active_mesh(context):
    obj = context.active_object
    return obj if obj is not None and obj.type == "MESH" else None


class _Base:
    @classmethod
    def poll(cls, context):
        return active_mesh(context) is not None

    def body(self, context, **kw) -> Body:
        return Body(active_mesh(context), space=context.scene.zzz_doctor.coord_space, **kw)

    def execute(self, context):
        try:
            return self.run(context)
        except DoctorError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class ZZZFD_OT_load_palette(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.load_palette"
    bl_label = "이름표 불러오기"
    bl_description = "이 컴포넌트의 palette_to_bone.json을 고른다. 버텍스 그룹 이름은 바꾸지 않는다"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def run(self, context):
        obj = active_mesh(context)
        pal = parse_palette_json(bpy.path.abspath(self.filepath))
        b = self.body(context, palette=pal)
        obj.zzz_doctor.palette_json = json.dumps(pal, ensure_ascii=False)
        obj.zzz_doctor.palette_name = os.path.basename(self.filepath)
        refresh_groups(obj, b)
        refresh_results(obj, b, context.scene.zzz_doctor.color_reader)
        if b.palette_problem:
            self.report({"WARNING"}, b.palette_problem)
        else:
            self.report({"INFO"}, f"본 {len(pal)}개를 연결했습니다. 골격: {RIG_LABEL.get(b.rig, b.rig)}")
        return {"FINISHED"}


class ZZZFD_OT_clear_palette(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.clear_palette"
    bl_label = "이름표 떼기"
    bl_description = "연결한 이름표만 지운다. 버텍스 그룹은 그대로다"
    bl_options = {"REGISTER", "UNDO"}

    def run(self, context):
        obj = active_mesh(context)
        obj.zzz_doctor.palette_json = obj.zzz_doctor.palette_name = ""
        b = self.body(context)
        refresh_groups(obj, b)
        refresh_results(obj, b, context.scene.zzz_doctor.color_reader)
        return {"FINISHED"}


class ZZZFD_OT_refresh_groups(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.refresh_groups"
    bl_label = "목록 새로 고침"
    bl_description = "그룹 목록과 정점 수를 다시 센다. 이름표가 없으면 위치로 본 역할을 추정한다"
    bl_options = {"REGISTER", "UNDO"}

    def run(self, context):
        refresh_groups(active_mesh(context), self.body(context))
        return {"FINISHED"}


class ZZZFD_OT_focus_group(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.focus_group"
    bl_label = "Weight Paint로 보기"
    bl_description = "이 그룹을 활성화하고 Weight Paint로 분포를 본다"
    bl_options = {"REGISTER", "UNDO"}

    index: IntProperty(default=-1, options={"SKIP_SAVE"})

    def run(self, context):
        obj = active_mesh(context)
        idx = self.index if self.index >= 0 else obj.zzz_doctor.group_index
        if not 0 <= idx < len(obj.vertex_groups):
            raise DoctorError("고를 버텍스 그룹이 없습니다.")
        obj.vertex_groups.active_index = idx
        if idx < len(obj.zzz_doctor.groups) and obj.zzz_doctor.group_index != idx:
            obj.zzz_doctor.group_index = idx
        if obj.mode != "WEIGHT_PAINT":
            bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        return {"FINISHED"}


class ZZZFD_OT_diagnose(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.diagnose"
    bl_label = "진단"
    bl_description = "물리 천을 빼고 결함을 센다. 메시는 바꾸지 않는다"
    bl_options = {"REGISTER", "UNDO"}

    def run(self, context):
        obj = active_mesh(context)
        b = self.body(context)
        refresh_groups(obj, b)
        res = refresh_results(obj, b, context.scene.zzz_doctor.color_reader)
        bad = [k for k, r in res.items() if r["status"] in (WARN, FAIL)]
        skip = [k for k, r in res.items() if r["status"] == NA]
        self.report({"INFO"}, f"결함·주의 {len(bad)}항목, 검사 안 함 {len(skip)}항목")
        return {"FINISHED"}


class ZZZFD_OT_select_defect(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.select_defect"
    bl_label = "선택"
    bl_description = "Edit Mode로 들어가 이 결함에 걸린 곳만 선택한다"
    bl_options = {"REGISTER", "UNDO"}

    key: EnumProperty(items=[(k, lb, "") for k, lb in DEFECTS])

    def run(self, context):
        obj = active_mesh(context)
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        b = self.body(context)
        res = refresh_results(obj, b, context.scene.zzz_doctor.color_reader)[self.key]
        if res["status"] == NA:
            raise DoctorError(f"검사하지 못한 항목입니다: {res['note']}")
        bpy.ops.object.mode_set(mode="EDIT")
        by_edge = res["edges"] is not None
        context.tool_settings.mesh_select_mode = (not by_edge, by_edge, False)
        bm = bmesh.from_edit_mesh(obj.data)
        for seq in (bm.faces, bm.edges, bm.verts):
            for el in seq:
                el.select = False
        bm.select_history.clear()
        seq = bm.edges if by_edge else bm.verts
        seq.ensure_lookup_table()
        hit = res["edges"] if by_edge else np.flatnonzero(res["mask"])
        for i in hit.tolist():
            el = seq[i]
            for v in (el.verts if by_edge else (el,)):
                v.hide_set(False)
            el.hide_set(False)
            el.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        self.report({"INFO"}, f"{len(hit)}곳 선택. 숫자패드 . 키로 확대하세요.")
        return {"FINISHED"}


class _Fix(_Base):
    """계산 -> 백업 -> 쓰기 -> 다시 읽기. 중간에 실패하면 원래 메시로 되돌린다."""
    bl_options = {"REGISTER", "UNDO"}
    needs_names = True

    def guard(self, b: Body) -> None:
        if self.needs_names and not b.named:
            raise DoctorError("본 이름을 알아야 합니다. 먼저 이 컴포넌트의 이름표를 불러오세요. 위치 추정만으로는 고치지 않습니다.")
        if b.palette_problem:
            raise DoctorError(b.palette_problem)
        if b.rig in ("wwmi_external", "mixed_unsupported") or (self.needs_names and b.rig not in WEIGHT_OK_RIGS):
            raise DoctorError(f"지원하지 않는 뼈대라 중단합니다: {RIG_LABEL.get(b.rig, b.rig)}")

    def run(self, context):
        obj, st = active_mesh(context), context.scene.zzz_doctor
        if obj.library or obj.data.library:
            raise DoctorError("연결된 라이브러리 메시는 고칠 수 없습니다.")
        if obj.data.users - int(obj.data.use_fake_user) > 1:
            raise DoctorError("다른 오브젝트와 메시를 공유합니다. Object > Relations > Make Single User를 먼저 하세요.")
        mode = obj.mode
        if mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            b = self.body(context)
            self.guard(b)
            job, message = self.plan(context, obj, b, st)
            if job is None:
                self.report({"INFO"}, message)
                return {"FINISHED"}
            saved = make_backup(obj).name if st.make_backup else ""
            snap = obj.data.copy()
            try:
                job()
            except Exception as exc:
                swap_mesh(obj, snap)
                raise DoctorError(f"쓰는 중 문제가 생겨 되돌렸습니다: {exc}") from exc
            bpy.data.meshes.remove(snap)
            obj.data.update()
            after = self.body(context)
            refresh_groups(obj, after)
            refresh_results(obj, after, st.color_reader)
            self.report({"INFO"}, message + (f" 백업: {saved}." if saved else "") + " 인게임 확인이 필요합니다.")
            return {"FINISHED"}
        finally:
            if mode != "OBJECT" and obj.mode == "OBJECT":
                bpy.ops.object.mode_set(mode=mode)

    @staticmethod
    def weight_job(obj, b: Body, rows, new):
        def job():
            write_weights(obj, b, rows, new)
            check_written(obj, b, rows)
        return job


class ZZZFD_OT_fix_candidate_b(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.fix_candidate_b"
    bl_label = "후보 B 만들기"
    bl_description = "Pelvis_FixN과 Pelvis_01의 웨이트를 Bip001 Pelvis에 더한다. 신형 골격만. 원래 웨이트(후보 A)와 게임에서 비교해 고른다"

    use_fixn: BoolProperty(name="Pelvis_FixN", default=True)
    use_p01: BoolProperty(name="Pelvis_01", default=True)

    def plan(self, context, obj, b, st):
        cats = {c for c, on in (("Pelvis_FixN", self.use_fixn), ("Pelvis_01", self.use_p01)) if on}
        rows, new = plan_candidate_b(b, cats)
        if not len(rows):
            return None, "옮길 Pelvis_FixN/Pelvis_01 웨이트가 없습니다."
        return self.weight_job(obj, b, rows, new), f"{len(rows)}정점을 Bip001 Pelvis로 옮겼습니다."


class ZZZFD_OT_fix_cross(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.fix_cross"
    bl_label = "좌우 섞임 지우기"
    bl_description = "|X| > 8mm에서 반대쪽 본을 지운다. 정중앙과 물리 천은 건드리지 않는다"

    def plan(self, context, obj, b, st):
        rows, new, stuck = plan_cross_clean(b)
        tail = f" 대신할 본이 없어 남긴 정점 {stuck}개." if stuck else ""
        if not len(rows):
            return None, "지울 좌우 섞임이 없습니다." + tail
        return self.weight_job(obj, b, rows, new), f"{len(rows)}정점에서 반대쪽 본을 지웠습니다." + tail


class ZZZFD_OT_fix_rim_head(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.fix_rim_head"
    bl_label = "목 경계 Head 1.0"
    bl_description = "얼굴과 맞닿는 목 경계를 Bip001 Head 100%로 고정한다"

    def plan(self, context, obj, b, st):
        head = b.group_of("Bip001_Head")
        if head is None:
            raise DoctorError("이 컴포넌트에 Bip001 Head 그룹이 없습니다. 목 이음매가 있는 컴포넌트를 고르세요.")
        if st.rim_source == "SELECTED":
            rim = _foreach(obj.data.vertices, "select", 1, bool) & b.core
            if not rim.any():
                raise DoctorError("Edit Mode에서 경계 정점을 먼저 선택하세요.")
        else:
            rim = b.neck_rim
            if int(rim.sum()) < 5:
                raise DoctorError(f"목 경계를 찾지 못했습니다: {b.neck_method}. 경계를 '선택한 정점'으로 바꿔 직접 고를 수 있습니다.")
        pid = weld_ids(b.P)
        rim = np.isin(pid, pid[rim]) & b.core          # UV로 갈라진 같은 자리 정점까지
        hd = b.wsum({"Bip001_Head"})
        rows = np.flatnonzero(rim & ((hd < 1.0 - 1e-6) | (np.abs(b.raw_sum - 1.0) > 1e-6)))
        new = np.zeros((len(rows), b.g))
        new[:, head] = 1.0
        move, msg = None, f"경계 {int(rim.sum())}정점 중 {len(rows)}정점을 Head 1.0으로 바꿨습니다."
        if st.use_snap:
            if st.ref_face is None or st.ref_face == obj:
                raise DoctorError("붙일 얼굴 오브젝트를 고르세요.")
            move, far = self.snap_plan(b, np.flatnonzero(rim), st)
            msg += f" {len(move[0])}정점을 얼굴에 붙였고, {far}정점은 {st.snap_mm:g}mm보다 멀어 그대로 뒀습니다."
        if not len(rows) and (move is None or not len(move[0])):
            return None, "이미 경계가 모두 Head 1.0입니다." if move is None else msg

        def job():
            write_weights(obj, b, rows, new)
            if move is not None and len(move[0]):
                self.move_verts(obj, *move)
            check_written(obj, b, rows)
        return job, msg

    @staticmethod
    def snap_plan(b: Body, rim_rows, st):
        f = Body(st.ref_face, palette={}, space="LOCAL")
        pid = weld_ids(f.P)
        e = np.sort(pid[np.vstack([f.tris[:, [0, 1]], f.tris[:, [1, 2]], f.tris[:, [2, 0]]])], axis=1) if len(f.tris) else np.zeros((0, 2), int)
        e = e[e[:, 0] != e[:, 1]]
        ue, cnt = np.unique(e, axis=0, return_counts=True)
        edge_pos = np.unique(ue[cnt == 1])
        targets = np.flatnonzero(np.isin(pid, edge_pos)) if len(edge_pos) >= 5 else np.arange(f.n)
        space, idx, dist, pr = pair_space(b, f, rim_rows, targets)
        near = dist <= st.snap_mm / 1000.0
        dst = pr[idx[near]]
        if space == "WORLD":
            inv = np.linalg.inv(np.array(b.obj.matrix_world, dtype=np.float64))
            dst = dst @ inv[:3, :3].T + inv[:3, 3]
        rows = rim_rows[near]
        delta = dst - b.co[rows]
        go = np.abs(delta).max(axis=1) > 0.0 if len(delta) else np.zeros(0, bool)
        return (rows[go], delta[go]), int((~near).sum())

    @staticmethod
    def move_verts(obj, rows, delta) -> None:
        targets = [obj.data.vertices]
        if obj.data.shape_keys:                        # 셰이프 키가 있으면 전부 같은 만큼 옮긴다
            targets += [kb.data for kb in obj.data.shape_keys.key_blocks]
        for data in targets:
            co = _foreach(data, "co", 3, np.float32).astype(np.float64)
            co[rows] += delta
            data.foreach_set("co", co.astype(np.float32).ravel())
        obj.data.update()


class ZZZFD_OT_copy_neck_alpha(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.copy_neck_alpha"
    bl_label = "목 COLOR.A 복사"
    bl_description = "공식 몸의 가장 가까운 정점에서 목 COLOR.A만 가져온다. Hair에 목이 있는 캐릭터도 목 피부에만 적용한다"

    def plan(self, context, obj, b, st):
        ref = st.ref_body
        if ref is None or ref == obj:
            raise DoctorError("공식 순정의 같은 컴포넌트 메시를 참조로 고르세요.")
        attr = color_attribute(obj.data)
        if attr is None:
            raise DoctorError("이 메시에 COLOR 색 속성이 없습니다.")
        rattr = color_attribute(ref.data)
        if rattr is None:
            raise DoctorError("참조 메시에 COLOR 색 속성이 없습니다.")
        depth = st.neck_depth_mm / 1000.0
        band = b.neck_band(depth)
        if not band.any():
            raise DoctorError(f"목 경계를 찾지 못했습니다: {b.neck_method}")
        # 같은 컴포넌트의 순정이면 그룹 번호도 같으므로, 참조에 이름표가 없으면 이쪽 것을 쓴다.
        r = Body(ref, palette=object_palette(ref) or b.palette, space=st.coord_space)
        if r.named and not r.palette_problem:
            src = r.neck_band(depth + 0.010)
            if not src.any():
                src = r.core & (r.wsum({"Bip001_Neck", "Bip001_Head"}) >= 0.25)
        else:
            raise DoctorError("참조 메시의 본 이름을 확인할 수 없습니다. 같은 컴포넌트인지 보고, 필요하면 참조에도 이름표를 불러오세요.")
        src = np.flatnonzero(src & r.ref)
        if not len(src):
            raise DoctorError("참조 메시에 목 피부가 없습니다. 목 이음매가 있는 컴포넌트를 고르세요.")
        ra = read_export_bytes(rattr, st.color_reader)[:, 3].astype(np.float64)
        if rattr.domain == "CORNER":
            cnt = np.maximum(np.bincount(r.loop_v, minlength=r.n), 1)
            ra = np.bincount(r.loop_v, weights=ra, minlength=r.n) / cnt
        if ra[src].max() < 1.0:
            raise DoctorError("참조 메시의 목 COLOR.A가 전부 0입니다. 공식 순정 메시가 맞는지 확인하세요.")
        tgt = np.flatnonzero(band)
        _, idx, dist, _ = pair_space(b, r, tgt, src)
        near = dist <= st.match_mm / 1000.0
        if not near.any():
            raise DoctorError(f"{st.match_mm:g}mm 안에서 짝이 되는 참조 정점을 찾지 못했습니다. 두 메시의 위치를 맞추세요.")
        alpha = np.zeros(b.n)
        alpha[tgt[near]] = np.rint(ra[idx[near]])
        vmask = np.zeros(b.n, dtype=bool)
        vmask[tgt[near]] = True
        rows = color_rows(attr, b, vmask)
        vals = (alpha if attr.domain == "POINT" else alpha[b.loop_v])[rows].astype(np.uint8)
        name = attr.name

        def job():
            write_export_bytes(obj.data.color_attributes[name], rows, {3: vals}, st.color_reader)
        far = int((~near).sum())
        return job, f"목 {int(near.sum())}정점에 COLOR.A를 복사했습니다." + (f" 짝이 멀어 건너뛴 정점 {far}개." if far else "")


def color_risk(obj, b: Body) -> str:
    """몸이 아닐 수 있는 메시면 이유를 돌려준다."""
    if not b.named:
        return "이름표가 없어 몸인지 확인할 수 없습니다"
    total = max(int(b.ref.sum()), 1)
    for cats, label in (({"Hair_Physics"}, "머리카락"), ({"Face_Facial"}, "얼굴"), ({"Pet_Or_Weapon"}, "무기·소환수")):
        if int((b.ref & (b.wsum(cats) >= 0.25)).sum()) / total >= 0.20:
            return f"{label} 본이 많은 메시입니다"
    if re.search(r"hair|face|weapon|brow|eye", obj.name, re.IGNORECASE):
        return "이름이 머리카락·얼굴·무기 파츠처럼 보입니다"
    return ""


class ZZZFD_OT_apply_color(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.apply_color"
    bl_label = "몸 COLOR 적용"
    bl_description = "내보낸 값이 정확히 R, G=128, B=0이 되게 감마를 보정해 쓴다. 목 COLOR.A는 지킨다"
    needs_names = False

    confirmed: BoolProperty(name="몸·밀착 의상 메시가 맞습니다", default=False, options={"SKIP_SAVE"})

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        col = self.layout.column()
        col.label(text=f"대상: {context.active_object.name}")
        col.label(text="얼굴, 머리카락, 무기에는 쓰지 마세요. 음영과 외곽선이 망가집니다.", icon="ERROR")
        col.label(text="목 COLOR.A와 물리 천은 바꾸지 않습니다.")
        col.prop(self, "confirmed")

    def plan(self, context, obj, b, st):
        attr = color_attribute(obj.data)
        if attr is None:
            raise DoctorError("이 메시에 COLOR 색 속성이 없습니다.")
        risk = color_risk(obj, b)
        if risk and not self.confirmed:
            raise DoctorError(f"{risk}. 몸이 맞으면 확인 칸을 켜고 다시 실행하세요.")
        neck = b.neck_comp & b.neck_col
        head = b.wsum({"Bip001_Head", "Face_Facial"}) >= 0.5
        target = b.core & b.ref & ~(head & ~neck)       # 머리에 붙은 머리카락·얼굴은 몸이 아니다
        rows = color_rows(attr, b, target)
        if not len(rows):
            raise DoctorError("색을 바꿀 몸 정점이 없습니다.")
        cur = read_export_bytes(attr, st.color_reader)
        r_val = int(st.r_custom if st.r_mode == "CUSTOM" else st.r_mode)
        r = np.full(len(rows), r_val, dtype=np.uint8)
        if st.keep_r0:
            r[cur[rows, 0] == 0] = 0
        a = cur[rows, 3].copy()
        note = ""
        if st.a_mode == "NECK":
            if b.named:
                keep = neck if attr.domain == "POINT" else neck[b.loop_v]
                a[~keep[rows]] = 0
            else:
                note = " 이름표가 없어 목을 구분하지 못하므로 COLOR.A는 전부 그대로 뒀습니다."
        # 공식 순정 16종이 손(75%) 등에 의도적으로 쓰는 G>=250(255)은 덮어쓰지 않고 보존한다.
        g = np.full(len(rows), 128, dtype=np.uint8)
        keep_g255 = cur[rows, 1] >= 250
        g[keep_g255] = cur[rows, 1][keep_g255]
        want = cur[rows].copy()
        want[:, 0], want[:, 1], want[:, 2], want[:, 3] = r, g, 0, a
        if np.array_equal(want, cur[rows]):
            return None, "이미 목표값입니다."
        name = attr.name

        def job():
            write_export_bytes(obj.data.color_attributes[name], rows, {0: r, 1: g, 2: 0, 3: a}, st.color_reader)
        g255_note = f" (순정 G=255 {int(keep_g255.sum())}루프 보존)" if keep_g255.any() else ""
        return job, f"{int(target.sum())}정점에 R={r_val}, G=128, B=0을 적용했습니다.{g255_note}" + note


class ZZZFD_OT_fix_top4(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.fix_top4"
    bl_label = "4본 제한과 정규화"
    bl_description = "보존 본을 먼저 남기고 4본으로 줄인 뒤 합계를 1.0으로 맞춘다"
    needs_names = False

    def plan(self, context, obj, b, st):
        rows, new, skipped, left = plan_top4(b, st.include_cloth, st.fill_zero)
        notes = []
        if skipped:
            notes.append(f"이름표가 없어 5본 이상 {skipped}정점은 줄이지 않았습니다.")
        if left:
            notes.append(f"0-가중치 {left}정점은 그대로입니다.")
        cloth = int((b.nonbody & (b.count > 4)).sum()) if not st.include_cloth else 0
        if cloth:
            notes.append(f"물리 천의 5본 이상 {cloth}정점은 제외했습니다.")
        tail = (" " + " ".join(notes)) if notes else ""
        if not len(rows):
            return None, "정리할 정점이 없습니다." + tail
        return self.weight_job(obj, b, rows, new), f"{len(rows)}정점을 4본 이하, 합계 1.0으로 맞췄습니다." + tail


class ZZZFD_OT_rebake_texcoord1(_Fix, bpy.types.Operator):
    bl_idname = "zzzfd.rebake_texcoord1"
    bl_label = "외곽선 TEXCOORD1 재베이크"
    bl_description = (
        "공식 바닐라 16종 역공학 공식(0.1mm 용접 고유 N 평균 + T.w handedness)으로 "
        "외곽선 스무스 노멀을 TEXCOORD1.xy에 베이크한다"
    )
    needs_names = False

    def plan(self, context, obj, b, st):
        mesh = obj.data
        if len(mesh.loops) == 0 or len(mesh.polygons) == 0:
            raise DoctorError("면(폴리곤)이 없는 메시입니다.")
        if not len(mesh.uv_layers):
            raise DoctorError("UV0 레이어가 없어 탄젠트를 계산할 수 없습니다.")
        # N-gon(>4각) 검사 — Blender calc_tangents는 삼각형/사각형만 지원
        if any(len(p.vertices) > 4 for p in mesh.polygons):
            raise DoctorError("5각 이상 N-gon 면이 있습니다. 먼저 삼각화(Ctrl+T)한 뒤 실행하세요.")

        uv0 = mesh.uv_layers.get("TEXCOORD.xy") or mesh.uv_layers.active or mesh.uv_layers[0]
        uv1_name = "TEXCOORD1.xy"
        if uv1_name not in mesh.uv_layers:
            for ul in mesh.uv_layers:
                if ul.name.upper().startswith("TEXCOORD1"):
                    uv1_name = ul.name
                    break

        n_loops = len(mesh.loops)
        # 루프 기준 노멀·탄젠트·바이탄젠트 부호 추출
        mesh.calc_tangents(uvmap=uv0.name)
        try:
            loop_v = np.empty(n_loops, dtype=np.int32)
            mesh.loops.foreach_get("vertex_index", loop_v)
            vco = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", vco)
            vco = vco.reshape(-1, 3).astype(np.float64)
            lco = vco[loop_v]

            ln = np.empty(n_loops * 3, dtype=np.float32)
            mesh.loops.foreach_get("normal", ln)
            ln = ln.reshape(-1, 3).astype(np.float64)
            ln /= np.maximum(np.linalg.norm(ln, axis=1, keepdims=True), 1e-12)

            lt = np.empty(n_loops * 3, dtype=np.float32)
            mesh.loops.foreach_get("tangent", lt)
            lt = lt.reshape(-1, 3).astype(np.float64)

            lbs = np.empty(n_loops, dtype=np.float32)
            mesh.loops.foreach_get("bitangent_sign", lbs)
            lbs = np.where(lbs < 0.0, -1.0, 1.0)
        finally:
            mesh.free_tangents()

        # 0.1mm 위치-용접 고유 NORMAL 단순 평균 (avg_N_dedup: 공식 16종 중앙 오차 0.0000°)
        pkeys = np.round(lco * 10000.0).astype(np.int64)
        _, pid = np.unique(pkeys, axis=0, return_inverse=True)
        nkeys = np.round(ln * 10000.0).astype(np.int64)
        pn_keys = np.concatenate([pid[:, None], nkeys], axis=1)
        _, uniq_idx = np.unique(pn_keys, axis=0, return_index=True)

        m = int(pid.max()) + 1
        ns_acc = np.zeros((m, 3), dtype=np.float64)
        np.add.at(ns_acc, pid[uniq_idx], ln[uniq_idx])
        ns = ns_acc[pid]
        ns_len = np.linalg.norm(ns, axis=1, keepdims=True)
        ns = np.where(ns_len > 1e-8, ns / np.maximum(ns_len, 1e-12), ln)

        # 직교 탄젠트 기저 T, B 및 평면 투영 (+dot(Ns, T), +dot(Ns, B))
        t_orth = lt - np.sum(lt * ln, axis=1, keepdims=True) * ln
        t_len = np.linalg.norm(t_orth, axis=1, keepdims=True)
        t_orth = np.where(t_len > 1e-8, t_orth / np.maximum(t_len, 1e-12), lt)
        b_vec = np.cross(ln, t_orth) * lbs[:, None]
        b_len = np.linalg.norm(b_vec, axis=1, keepdims=True)
        b_vec = np.where(b_len > 1e-8, b_vec / np.maximum(b_len, 1e-12), b_vec)

        u = np.sum(ns * t_orth, axis=1)
        v = np.sum(ns * b_vec, axis=1)
        div_deg = np.degrees(np.arccos(np.clip(np.sum(ns * ln, axis=1), -1.0, 1.0)))
        flat = div_deg < 0.5
        u = np.where(flat, 0.0, u)
        v = np.where(flat, 0.0, v)

        # XXMI Tools 커스텀 속성 flip_v 자동 존중
        uv_meta = obj.get("3DMigoto:" + uv1_name)
        flip_v = bool(uv_meta.get("flip_v", False)) if hasattr(uv_meta, "get") else False
        v_store = (1.0 - v) if flip_v else v
        uv_flat = np.empty(n_loops * 2, dtype=np.float32)
        uv_flat[0::2] = u.astype(np.float32)
        uv_flat[1::2] = v_store.astype(np.float32)

        n_active = int(np.sum(~flat))
        flip_note = " (flip_v 보정 적용)" if flip_v else ""

        def job():
            m2 = obj.data
            ul = m2.uv_layers.get(uv1_name) or m2.uv_layers.new(name=uv1_name)
            ul.data.foreach_set("uv", uv_flat)
            m2.update()

        return job, (
            f"{uv1_name} 재베이크 완료: 하드엣지 {n_active:,}/{n_loops:,} 루프 갱신{flip_note}. "
            "XXMI Tools 내보내기 시 자체 Outline Optimization을 끄거나 fix_full_body.py를 사용하세요."
        )


_BACKUP_ITEMS: list[tuple[str, str, str]] = []         # 동적 Enum 문자열은 참조를 잡아 둬야 한다


def _backup_items(_self, context):
    obj = active_mesh(context)
    _BACKUP_ITEMS[:] = [(o.name, o.name, "") for o in backups_of(obj)] if obj else []
    return _BACKUP_ITEMS or [("NONE", "백업 없음", "")]


class ZZZFD_OT_restore_backup(_Base, bpy.types.Operator):
    bl_idname = "zzzfd.restore_backup"
    bl_label = "백업으로 되돌리기"
    bl_description = "고른 백업의 모양, 웨이트, 색을 지금 오브젝트에 되돌린다. 백업은 남는다"
    bl_options = {"REGISTER", "UNDO"}

    backup: EnumProperty(name="백업", items=_backup_items)

    @classmethod
    def poll(cls, context):
        obj = active_mesh(context)
        return obj is not None and any(o.get("zzz_doctor_source") == obj.name for o in bpy.data.objects)

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self)

    def run(self, context):
        obj, bk = active_mesh(context), bpy.data.objects.get(self.backup)
        if bk is None:
            raise DoctorError("백업이 없습니다.")
        if [g.name for g in bk.vertex_groups] != [g.name for g in obj.vertex_groups]:
            raise DoctorError("백업 뒤에 버텍스 그룹이 바뀌어 되돌릴 수 없습니다. 백업 오브젝트를 직접 꺼내 쓰세요.")
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        swap_mesh(obj, bk.data.copy())
        b = self.body(context)
        refresh_groups(obj, b)
        refresh_results(obj, b, context.scene.zzz_doctor.color_reader)
        self.report({"INFO"}, f"{bk.name}(으)로 되돌렸습니다.")
        return {"FINISHED"}


# =============================================================================
# 11. 패널
# =============================================================================

class ZZZFD_UL_groups(bpy.types.UIList):
    def draw_item(self, _context, layout, _data, item, _icon, _active_data, _active_prop, _index):
        obj = item.id_data
        name = obj.vertex_groups[item.vg_index].name if item.vg_index < len(obj.vertex_groups) else "?"
        split = layout.split(factor=0.13)
        split.label(text=name)
        split = split.split(factor=0.80)
        split.label(text=item.label + (f"  [{item.tier}]" if item.tier else ""))
        right = split.row()
        right.alignment = "RIGHT"
        right.label(text=f"{item.count:,}")


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ZZZ Doctor"


def _wrap(layout, text: str, icon: str = "NONE", width: int = 34) -> None:
    """사이드바 폭에 맞춰 띄어쓰기 기준으로 줄을 나눈다."""
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    col = layout.column(align=True)
    for i, line in enumerate(lines + [cur]):
        col.label(text=line, icon=icon if i == 0 else ("BLANK1" if icon != "NONE" else "NONE"))


class ZZZFD_PT_main(_Panel, bpy.types.Panel):
    bl_idname = "ZZZFD_PT_main"
    bl_label = "ZZZ Full-Body Doctor"

    def draw(self, context):
        layout, obj = self.layout, active_mesh(context)
        if obj is None:
            layout.label(text="메시 오브젝트를 선택하세요", icon="INFO")
            return
        data = obj.zzz_doctor
        layout.label(text=obj.name, icon="MESH_DATA")
        row = layout.row(align=True)
        row.operator("zzzfd.load_palette", icon="FILEBROWSER", text=data.palette_name or "이름표 불러오기")
        if data.palette_json:
            row.operator("zzzfd.clear_palette", text="", icon="X")
        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator("zzzfd.diagnose", icon="VIEWZOOM")
        if data.rig:
            layout.label(text=f"골격: {data.rig}")
        _wrap(layout, neck_hint(obj))
        if data.problem:
            _wrap(layout, data.problem, "ERROR")


class ZZZFD_PT_groups(_Panel, bpy.types.Panel):
    bl_idname = "ZZZFD_PT_groups"
    bl_parent_id = "ZZZFD_PT_main"
    bl_label = "그룹 번호와 본 이름"

    @classmethod
    def poll(cls, context):
        return active_mesh(context) is not None

    def draw(self, context):
        layout, data = self.layout, active_mesh(context).zzz_doctor
        row = layout.row()
        row.template_list("ZZZFD_UL_groups", "", data, "groups", data, "group_index", rows=8)
        side = row.column(align=True)
        side.operator("zzzfd.refresh_groups", text="", icon="FILE_REFRESH")
        side.operator("zzzfd.focus_group", text="", icon="WPAINT_HLT")
        if data.group_warning:
            _wrap(layout, data.group_warning, "ERROR")
        layout.label(text="그룹 이름과 순서는 바꾸지 않습니다")


class ZZZFD_PT_diag(_Panel, bpy.types.Panel):
    bl_idname = "ZZZFD_PT_diag"
    bl_parent_id = "ZZZFD_PT_main"
    bl_label = "진단 결과"

    @classmethod
    def poll(cls, context):
        return active_mesh(context) is not None

    def draw(self, context):
        layout, data = self.layout, active_mesh(context).zzz_doctor
        if not len(data.results):
            layout.label(text="진단을 누르면 결과가 나옵니다")
            return
        layout.label(text=data.summary)
        col = layout.column(align=True)
        for it in data.results:
            row = col.row(align=True)
            split = row.split(factor=0.62)
            split.label(text=it.label, icon=STATUS_ICON.get(it.status, "NONE"))
            right = split.row(align=True)
            text = STATUS_TEXT.get(it.status, "")
            right.label(text=text if it.status in (OK, NA) else f"{text} {it.count:,}")
            btn = right.row(align=True)
            btn.enabled = it.count > 0
            btn.operator("zzzfd.select_defect", text="선택").key = it.name
            if it.note:
                sub = col.row()
                sub.enabled = False
                sub.label(text=it.note, icon="BLANK1")


class ZZZFD_PT_fix(_Panel, bpy.types.Panel):
    bl_idname = "ZZZFD_PT_fix"
    bl_parent_id = "ZZZFD_PT_main"
    bl_label = "치료"

    @classmethod
    def poll(cls, context):
        return active_mesh(context) is not None

    def draw(self, context):
        layout, st = self.layout, context.scene.zzz_doctor
        layout.prop(st, "make_backup")
        layout.operator("zzzfd.restore_backup", icon="LOOP_BACK")

        box = layout.column(align=True)
        box.label(text="웨이트")
        box.operator("zzzfd.fix_candidate_b", icon="BONE_DATA", text="1. 후보 B (골반 이관)")
        box.operator("zzzfd.fix_cross", icon="MOD_MIRROR", text="2. 좌우 섞임 지우기")

        box = layout.column(align=True)
        box.label(text="목 경계")
        box.prop(st, "rim_source", text="")
        box.prop(st, "use_snap")
        if st.use_snap:
            box.prop(st, "ref_face")
            box.prop(st, "snap_mm")
        box.operator("zzzfd.fix_rim_head", icon="LOCKED", text="3. 목 경계 Head 1.0")
        box.separator()
        box.prop(st, "ref_body")
        box.prop(st, "neck_depth_mm")
        box.prop(st, "match_mm")
        box.operator("zzzfd.copy_neck_alpha", icon="PASTEDOWN", text="4. 목 COLOR.A 복사")

        box = layout.column(align=True)
        box.label(text="버텍스 컬러")
        box.prop(st, "r_mode")
        if st.r_mode == "CUSTOM":
            box.prop(st, "r_custom")
        box.prop(st, "a_mode")
        box.prop(st, "keep_r0")
        box.prop(st, "color_reader")
        attr = active_mesh(context).data.color_attributes.get("COLOR")
        if attr is not None and attr.domain == "POINT" and st.color_reader == "XXMI":
            _wrap(box, "COLOR가 POINT라 XXMI Tools가 읽지 못합니다. Face Corner로 변환하세요.", "ERROR")
        box.operator("zzzfd.apply_color", icon="VPAINT_HLT", text="5. 몸 COLOR 적용")

        box = layout.column(align=True)
        box.label(text="마무리")
        box.prop(st, "fill_zero")
        box.prop(st, "include_cloth")
        box.operator("zzzfd.fix_top4", icon="MOD_VERTEX_WEIGHT", text="6. 4본 제한과 정규화")
        box.operator("zzzfd.rebake_texcoord1", icon="NORMALS_VERTEX_FACE", text="7. 외곽선 TEXCOORD1 재베이크")

        layout.prop(st, "coord_space")
        _wrap(layout, "여기서 정상이어도 인게임 확인이 필요합니다.", "INFO")


CLASSES = (
    ZZZFD_GroupItem, ZZZFD_ResultItem, ZZZFD_ObjectData, ZZZFD_Settings,
    ZZZFD_OT_load_palette, ZZZFD_OT_clear_palette, ZZZFD_OT_refresh_groups, ZZZFD_OT_focus_group,
    ZZZFD_OT_diagnose, ZZZFD_OT_select_defect,
    ZZZFD_OT_fix_candidate_b, ZZZFD_OT_fix_cross, ZZZFD_OT_fix_rim_head, ZZZFD_OT_copy_neck_alpha,
    ZZZFD_OT_apply_color, ZZZFD_OT_fix_top4, ZZZFD_OT_rebake_texcoord1, ZZZFD_OT_restore_backup,
    ZZZFD_UL_groups, ZZZFD_PT_main, ZZZFD_PT_groups, ZZZFD_PT_diag, ZZZFD_PT_fix,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.zzz_doctor = PointerProperty(type=ZZZFD_ObjectData)
    bpy.types.Scene.zzz_doctor = PointerProperty(type=ZZZFD_Settings)


def unregister():
    del bpy.types.Scene.zzz_doctor
    del bpy.types.Object.zzz_doctor
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
