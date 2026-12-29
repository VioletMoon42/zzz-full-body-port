#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZZZ Full-Body (Upper Body / Neck & Head-Body Seam / Lower Body) Read-Only Forensic Auditor v2.9.

Pure Python 3.10+ & NumPy standalone verifier for Zenless Zone Zero (ZZMI/XXMI)
character body and tight-garment vertex buffers.

Covers 3 full-body domains (--scope full|upper|neck|lower):
  1) Upper Body: Skn_Clavicle_A/B/C aux preservation (L/R split), UpArm/ForeArm Twist
     candy-wrapper guard (L/R & segment split), lateral L/R cross-bleed, 4-bone density,
     length-normalized internal & boundary edge L1 gradient (with worst-edge IDs), COLOR.RGBA (all vs R>0 active).
  2) Neck & Head-Body Seam: 0.1mm position-welded open boundary loop detection on the single primary
     neck component (`neck_rim_head_weight`), optional direct Face<->Body geometric/normal/weight
     weld check (`--face-pos`, `--face-blend`, `--face-palette`), COLOR.A neck transition mask
     presence + strength (`A_mean`), neck edge L1.
  3) Lower Body: skn_pelvis_modern Tier 1~4 checks (FixN FAIL, Pelvis_Fix dynamic-reference WARN,
     Pelvis_01 reference WARN / --strict-zero-tier1 FAIL, Pelvis_04 volume, RouTui/Shake volume,
     Spine overbleed with per-zone metrics, L/R cross-bleed, 4-bone density, length-normalized
     edge L1, COLOR.RGBA) with strict rig-signature guarding.

Security & Integrity Guarantees:
  - 100% read-only on all input files; refuses --out-json matching any input path, auto-read
    dump_map_report.json, or samefile/hardlink inode (even with --force), requires .json extension,
    and requires --force to overwrite any pre-existing non-input .json file; writes JSON atomically
    via temp file + os.replace() with allow_nan=False.
  - O(V) memory & time safety via compressed bone ID mapping and vectorized bincount
    (immune to corrupt uint32 4294967295).
  - Strict draw_range raw-byte isolation (out-of-range signaling NaNs never touch float64 FPU).
  - Ambiguous R16/R32 IB detection (requires explicit --ib-format instead of silent guessing).
  - Region-level completeness gating (requested scope returns INCONCLUSIVE if any region is
    unevaluated or misses required modern checks).
  - Palette-less --inspect-groups mode for estimating Blender integer vertex group roles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA_VERSION = "2.9.0"
TOOL_VERSION = "2.9.0"

STATUS_PASS = "PASS"
STATUS_WARN = "WARN"
STATUS_FAIL = "FAIL"
STATUS_NOT_EVALUATED = "NOT_EVALUATED"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"
STATUS_INVALID_INPUT = "INVALID_INPUT"
STATUS_UNSUPPORTED_RIG = "UNSUPPORTED_RIG"
STATUS_INSPECT_ONLY_ESTIMATED = "INSPECT_ONLY_ESTIMATED"
STATUS_GROUP_NOT_FOUND = "GROUP_NOT_FOUND"

VALID_IB_FORMATS = {"auto", "r16_uint", "r32_uint"}
VALID_DRAW_RANGE_KEYS = {"first_index", "index_count", "base_vertex", "description", "_notes"}
VALID_SCOPES = {"full", "upper", "neck", "lower"}

DEFAULT_PROFILE: dict[str, Any] = {
    "axis_flip": [-1.0, 1.0, 1.0],
    "unit_scale": "auto",
    "position_stride": 40,
    "position_offset": 0,
    "normal_offset": 12,
    "blend_stride": 32,
    "weights_offset": 0,
    "indices_offset": 16,
    "texcoord_stride": None,
    "color_offset": 0,
    "ib_format": "auto",
    "draw_range": None,
    "max_valid_edge_m": 0.12,
    "thresholds": {
        "raw_weight_sum_tol": 0.02,
        "crotch_front_pelvis01_warn_pct": 10.0,
        "butt_mid_pelvis04_fail_pct": 0.5,
        "butt_mid_pelvis04_warn_pct": 10.0,
        "butt_fold_routui_shake_warn_pct": 5.0,
        "spine_crotch_front_warn_pct": 5.0,
        "spine_crotch_front_fail_pct": 15.0,
        "spine_crotch_midline_warn_pct": 10.0,
        "spine_crotch_midline_fail_pct": 20.0,
        "spine_butt_mid_fail_pct": 15.0,
        "spine_butt_upper_warn_pct": 35.0,
        "lr_bleed_warn_pct": 1.5,
        "lr_bleed_fail_pct": 5.0,
        "four_bone_warn_pct": 45.0,
        "upper_four_bone_warn_pct": 35.0,
        "upper_clavicle_aux_warn_pct": 0.2,
        "upper_twist_warn_pct": 1.0,
        "neck_rim_head_min_warn_pct": 90.0,
        "neck_rim_head_min_fail_pct": 60.0,
        "neck_rim_color_a_gt0_warn_pct": 50.0,
        "neck_rim_color_a_mean_warn": 128.0,
        "face_seam_match_radius_mm": 2.0,
        "face_seam_facing_radius_mm": 9.0,
        "face_seam_cov_warn_pct": 85.0,
        "face_seam_cov_fail_pct": 70.0,
        "face_seam_gap_warn_mm": 0.5,
        "face_seam_gap_fail_mm": 1.5,
        "face_seam_facing_p95_fail_mm": 6.5,
        "face_seam_rear_gap_fail_mm": 4.5,
        "face_seam_rear_z_drop_fail_mm": 15.0,
        "face_seam_mid_ear_gap_fail_mm": 8.0,
        "face_seam_l1_warn": 0.05,
        "face_seam_l1_fail": 0.20,
        "edge_l1_ref_length_mm": 12.0,
        "edge_l1_gt06_warn_pct": 1.0,
        "edge_l1_gt06_fail_pct": 3.5,
        "upper_edge_l1_gt06_warn_pct": 2.0,
        "upper_edge_l1_gt06_fail_pct": 5.0,
        "neck_edge_l1_gt06_warn_pct": 20.0,
        "edge_l1_mean_warn": 0.22,
        "color_b_gt0_warn_pct": 0.5,
        "color_b_gt0_fail_pct": 5.0,
        "color_b_bit5_warn_pct": 0.5,
        "color_b_bit5_fail_pct": 5.0,
        "color_g_127_128_warn_pct": 80.0,
        "color_g_ge250_warn_pct": 25.0,
        "color_a_eq0_warn_pct": 90.0,
        "color_r_high_warn": 160.0,
    },
}

VALID_THRESHOLD_KEYS = set(DEFAULT_PROFILE["thresholds"].keys())
PCT_THRESHOLD_KEYS = {k for k in VALID_THRESHOLD_KEYS if k.endswith("_pct")}
VALID_PROFILE_TOP_KEYS = set(DEFAULT_PROFILE.keys()) | {"profile_name", "description", "tex_stride"}

LOWER_9_ZONES = (
    "CROTCH_FRONT",
    "CROTCH_BOTTOM",
    "CROTCH_MIDLINE",
    "BUTT_UPPER",
    "BUTT_MID",
    "BUTT_FOLD",
    "BUTT_CLEFT",
    "TROCHANTER",
    "UPPER_THIGH",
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


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


# =============================================================================
# 1. 전신 본 분류 · 대소문자 무관 좌우 판별 · 본 이름 기반 골격 분류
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


# =============================================================================
# 2. 중복 본 합산 · 정확 희소 L1 · O(V) 압축 매핑
# =============================================================================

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


def map_active_bones_compressed(I_col: np.ndarray, palette: dict[int, str]) -> tuple[np.ndarray, np.ndarray]:
    active = I_col >= 0
    uids = np.unique(I_col[active]) if np.any(active) else np.zeros(0, dtype=np.int64)
    k_cnt = len(uids)
    cat_lut = np.empty(k_cnt + 1, dtype=object)
    side_lut = np.empty(k_cnt + 1, dtype=object)
    for ci, orig_id in enumerate(uids):
        bn = palette.get(int(orig_id))
        if bn is not None:
            cat_lut[ci] = classify_bone(bn)
            side_lut[ci] = bone_side(bn)
        else:
            cat_lut[ci] = "Other"
            side_lut[ci] = "C"
    cat_lut[k_cnt] = "Empty"
    side_lut[k_cnt] = "C"
    I_comp = np.full(I_col.shape, k_cnt, dtype=np.int64)
    if k_cnt > 0:
        I_comp[active] = np.searchsorted(uids, I_col[active])
    return cat_lut[I_comp], side_lut[I_comp]


# =============================================================================
# 3. 입력 파일 · 프로파일 · 팔레트 · IB · Tex · 원시 가중치 검증
# =============================================================================

def sha256_file(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def load_profile(
    profile_path: Path | None,
    *,
    ib_format_override: str | None = None,
    draw_range_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prof = json.loads(json.dumps(DEFAULT_PROFILE))
    if profile_path is not None:
        if not profile_path.is_file():
            raise FileNotFoundError(f"Specified --profile file does not exist: {profile_path}")
        user = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        if not isinstance(user, dict):
            raise ValueError("Profile JSON root must be an object.")
        unk_top = sorted(str(k) for k in user if k not in VALID_PROFILE_TOP_KEYS)
        if unk_top:
            raise ValueError(f"Unknown top-level profile keys: {unk_top}")
        if "thresholds" in user:
            if not isinstance(user["thresholds"], dict):
                raise ValueError("Profile 'thresholds' must be an object.")
            unk_th = sorted(str(k) for k in user["thresholds"] if k not in VALID_THRESHOLD_KEYS)
            if unk_th:
                raise ValueError(f"Unknown threshold keys in profile: {unk_th}")
            for tk, tv in user["thresholds"].items():
                if not _is_finite_number(tv) or float(tv) < 0.0:
                    raise ValueError(f"Profile thresholds['{tk}'] must be non-negative finite number.")
                fv = float(tv)
                if tk in PCT_THRESHOLD_KEYS and fv > 100.0:
                    raise ValueError(f"Profile percentage threshold '{tk}'={fv} exceeds 100.0.")
                prof["thresholds"][tk] = fv
        has_tc, has_ts = "texcoord_stride" in user, "tex_stride" in user
        tc_val, ts_val = user.get("texcoord_stride"), user.get("tex_stride")
        for label, v in (("texcoord_stride", tc_val), ("tex_stride", ts_val)):
            if v is not None and (not _is_strict_int(v) or v <= 0):
                raise ValueError(f"Profile '{label}' must be positive int or null.")
        if tc_val is not None and ts_val is not None and int(tc_val) != int(ts_val):
            raise ValueError(f"Conflicting strides: texcoord_stride({tc_val}) != tex_stride({ts_val}).")
        if tc_val is not None:
            prof["texcoord_stride"] = int(tc_val)
        elif ts_val is not None:
            prof["texcoord_stride"] = int(ts_val)
        elif has_tc or has_ts:
            prof["texcoord_stride"] = None
        for k, v in user.items():
            if k in ("thresholds", "tex_stride", "texcoord_stride", "profile_name", "description"):
                continue
            prof[k] = v

    if ib_format_override is not None:
        prof["ib_format"] = ib_format_override
    if draw_range_override is not None:
        prof["draw_range"] = draw_range_override

    af = prof.get("axis_flip")
    if not isinstance(af, (list, tuple)) or len(af) != 3 or any((not _is_finite_number(e)) or float(e) not in (-1.0, 1.0) for e in af):
        raise ValueError("Profile 'axis_flip' must be 3-element list of +1/-1.")
    prof["axis_flip"] = [float(e) for e in af]
    us = prof.get("unit_scale")
    if us != "auto":
        if not _is_finite_number(us) or float(us) <= 0.0:
            raise ValueError("Profile 'unit_scale' must be 'auto' or positive finite number.")
        prof["unit_scale"] = float(us)
    for ik in ("position_stride", "position_offset", "normal_offset", "blend_stride", "weights_offset", "indices_offset", "color_offset"):
        if not _is_strict_int(prof.get(ik)):
            raise ValueError(f"Profile '{ik}' must be integer.")
    if prof["position_stride"] < max(prof["position_offset"] + 12, prof["normal_offset"] + 12) or prof["position_offset"] < 0 or prof["normal_offset"] < 0:
        raise ValueError("Invalid position stride/offset in profile.")
    if prof["blend_stride"] < max(prof["weights_offset"] + 16, prof["indices_offset"] + 16) or prof["weights_offset"] < 0 or prof["indices_offset"] < 0:
        raise ValueError("Invalid blend stride/offset in profile.")
    if prof["color_offset"] < 0 or (prof["texcoord_stride"] is not None and prof["color_offset"] + 4 > prof["texcoord_stride"]):
        raise ValueError("Invalid color_offset / texcoord_stride in profile.")
    if not _is_finite_number(prof.get("max_valid_edge_m")) or float(prof["max_valid_edge_m"]) <= 0.0:
        raise ValueError("Invalid max_valid_edge_m in profile.")
    prof["max_valid_edge_m"] = float(prof["max_valid_edge_m"])
    ib_fmt = str(prof.get("ib_format", "auto")).strip().lower()
    if ib_fmt not in VALID_IB_FORMATS:
        raise ValueError(f"Unsupported ib_format: {ib_fmt!r}")
    prof["ib_format"] = ib_fmt
    dr = prof.get("draw_range")
    if dr is not None:
        if not isinstance(dr, dict):
            raise ValueError("Profile 'draw_range' must be object or null.")
        unk = sorted(str(k) for k in dr if k not in VALID_DRAW_RANGE_KEYS)
        if unk:
            raise ValueError(f"Unknown keys in draw_range: {unk}")
        if "first_index" in dr and (not _is_strict_int(dr["first_index"]) or dr["first_index"] < 0):
            raise ValueError("Invalid draw_range.first_index.")
        if "index_count" in dr and dr["index_count"] is not None:
            if not _is_strict_int(dr["index_count"]) or dr["index_count"] <= 0 or dr["index_count"] % 3 != 0:
                raise ValueError("Invalid draw_range.index_count.")
        if "base_vertex" in dr and not _is_strict_int(dr["base_vertex"]):
            raise ValueError("Invalid draw_range.base_vertex.")

    # 임계치 방향별 순서 검증 (upper-bound: warn <= fail, lower-bound: fail <= warn)
    th = prof["thresholds"]
    if th["edge_l1_ref_length_mm"] <= 0.0:
        raise ValueError(f"Profile thresholds['edge_l1_ref_length_mm'] must be > 0 (got {th['edge_l1_ref_length_mm']}).")
    if th["face_seam_facing_radius_mm"] < th["face_seam_match_radius_mm"]:
        raise ValueError(
            f"Inverted face seam radii: face_seam_facing_radius_mm({th['face_seam_facing_radius_mm']}) "
            f"< face_seam_match_radius_mm({th['face_seam_match_radius_mm']})."
        )
    for wk, fk in (
        ("spine_crotch_front_warn_pct", "spine_crotch_front_fail_pct"),
        ("spine_crotch_midline_warn_pct", "spine_crotch_midline_fail_pct"),
        ("lr_bleed_warn_pct", "lr_bleed_fail_pct"),
        ("edge_l1_gt06_warn_pct", "edge_l1_gt06_fail_pct"),
        ("upper_edge_l1_gt06_warn_pct", "upper_edge_l1_gt06_fail_pct"),
        ("color_b_gt0_warn_pct", "color_b_gt0_fail_pct"),
        ("color_b_bit5_warn_pct", "color_b_bit5_fail_pct"),
        ("face_seam_gap_warn_mm", "face_seam_gap_fail_mm"),
        ("face_seam_l1_warn", "face_seam_l1_fail"),
    ):
        if th[wk] > th[fk]:
            raise ValueError(f"Inverted threshold order: {wk}({th[wk]}) > {fk}({th[fk]}).")
    for fk, wk in (
        ("butt_mid_pelvis04_fail_pct", "butt_mid_pelvis04_warn_pct"),
        ("neck_rim_head_min_fail_pct", "neck_rim_head_min_warn_pct"),
        ("face_seam_cov_fail_pct", "face_seam_cov_warn_pct"),
    ):
        if th[fk] > th[wk]:
            raise ValueError(f"Inverted lower-bound threshold order: {fk}({th[fk]}) > {wk}({th[wk]}).")
    return prof


def _is_zero_unmapped(val: Any) -> bool:
    """unmapped 필드가 엄격히 0(정수, bool 제외) 또는 빈 리스트([])인지 판정한다."""
    if isinstance(val, bool):
        return False
    if isinstance(val, int):
        return val == 0
    if isinstance(val, list):
        return len(val) == 0
    return False


def load_palette(palette_path: Path) -> tuple[dict[int, str], dict[int, str], dict[str, Any]]:
    if not palette_path.is_file():
        raise FileNotFoundError(f"Palette file does not exist: {palette_path}")
    raw = json.loads(palette_path.read_text(encoding="utf-8-sig"))
    out: dict[int, str] = {}
    invalid: dict[int, str] = {}
    meta: dict[str, Any] = {
        "has_verification_metadata": False,
        "reference_dump_verified": False,
        "target_buffer_bound": False,
        "verification_note": "Plain bone ID map without cryptographic target-buffer binding; verify group IDs via dump hash match or Blender Weight Paint.",
        "_loaded_report_path": None,
    }

    def _reg(idx: int, val: Any) -> None:
        bval = val.get("bone") if isinstance(val, dict) else val
        if not isinstance(bval, str) or not bval.strip():
            invalid[idx] = "null/non-string/empty bone name"
            return
        out[idx] = bval.strip()

    explicit_meta_failed = False
    if isinstance(raw, dict):
        # metadata와 _meta가 둘 다 존재하면 양쪽 모두 검증하고 해시/검증값 충돌 시 거부 (P2 차단!)
        meta_blocks: list[tuple[str, dict[str, Any]]] = []
        for mk_root in ("metadata", "_meta"):
            if mk_root in raw:
                if not isinstance(raw[mk_root], dict):
                    raise ValueError(f"Palette '{mk_root}' must be a JSON object.")
                meta_blocks.append((mk_root, raw[mk_root]))
        block_verified_flags: list[bool] = []
        seen_l1_vals: list[float] = []
        seen_unm_counts: list[int] = []
        seen_unm_zero: list[bool] = []
        for blk_name, src_meta in meta_blocks:
            meta["has_verification_metadata"] = True
            l1m = src_meta.get("check_weight_l1_max")
            if l1m is not None:
                if not _is_finite_number(l1m) or float(l1m) < 0.0:
                    raise ValueError(f"Invalid palette {blk_name}.check_weight_l1_max: {l1m!r} (must be >= 0).")
                seen_l1_vals.append(float(l1m))
                if float(l1m) > 0.01:
                    explicit_meta_failed = True
            has_unm = "unmapped" in src_meta
            unm = src_meta.get("unmapped")
            if has_unm:
                if isinstance(unm, bool) or not ((isinstance(unm, int) and unm >= 0) or isinstance(unm, list)):
                    raise ValueError(f"Invalid palette {blk_name}.unmapped: {unm!r}")
                unm_cnt = len(unm) if isinstance(unm, list) else int(unm)
                seen_unm_counts.append(unm_cnt)
                seen_unm_zero.append(_is_zero_unmapped(unm))
                if unm_cnt > 0:
                    explicit_meta_failed = True
            if "target_blend_sha256" in src_meta:
                tsha = src_meta.get("target_blend_sha256")
                if not isinstance(tsha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", tsha.strip()):
                    raise ValueError(f"Invalid palette {blk_name}.target_blend_sha256: {tsha!r} (must be 64-char hex string).")
                tsha_l = tsha.strip().lower()
                if "target_blend_sha256" in meta and meta["target_blend_sha256"] != tsha_l:
                    raise ValueError("Conflicting target_blend_sha256 between metadata and _meta in palette JSON.")
                meta["target_blend_sha256"] = tsha_l
            for mk in ("character", "component", "source_dump", "check_weight_l1_max", "unmapped"):
                if mk in src_meta and mk not in meta:
                    meta[mk] = src_meta[mk]
            # 자가 선언 verified=True 금지; 반드시 명시적 unmapped(0 또는 []) & 0 <= L1 <= 0.01 모두 충족해야 함!
            blk_ok = bool(l1m is not None and 0.0 <= float(l1m) <= 0.01 and has_unm and _is_zero_unmapped(unm))
            if (l1m is not None) or has_unm:
                block_verified_flags.append(blk_ok)
        if len(seen_l1_vals) >= 2 and abs(seen_l1_vals[0] - seen_l1_vals[1]) > 1e-9:
            raise ValueError(f"Conflicting check_weight_l1_max between metadata and _meta: {seen_l1_vals}")
        if len(seen_unm_counts) >= 2 and seen_unm_counts[0] != seen_unm_counts[1]:
            raise ValueError(f"Conflicting unmapped count between metadata and _meta: {seen_unm_counts}")
        if len(seen_unm_zero) >= 2 and seen_unm_zero[0] != seen_unm_zero[1]:
            raise ValueError("Conflicting unmapped verification status between metadata and _meta.")
        if block_verified_flags and all(block_verified_flags):
            meta["reference_dump_verified"] = True
        # 최상위 target_blend_sha256도 metadata와 동일하게 엄격 검증(우회 차단!)
        if "target_blend_sha256" in raw:
            top_tsha = raw.get("target_blend_sha256")
            if not isinstance(top_tsha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", top_tsha.strip()):
                raise ValueError(f"Invalid top-level palette target_blend_sha256: {top_tsha!r} (must be 64-char hex string).")
            top_tsha_l = top_tsha.strip().lower()
            if "target_blend_sha256" in meta and meta["target_blend_sha256"] != top_tsha_l:
                raise ValueError("Conflicting target_blend_sha256 between top-level and metadata in palette JSON.")
            meta["has_verification_metadata"] = True
            meta["target_blend_sha256"] = top_tsha_l
        if "palette_to_bone" in raw and isinstance(raw["palette_to_bone"], dict):
            raw_map = raw["palette_to_bone"]
        elif "palette" in raw and isinstance(raw["palette"], dict):
            raw_map = raw["palette"]
        else:
            raw_map = raw
        for k, v in raw_map.items():
            if str(k).isdigit():
                _reg(int(k), v)
    elif isinstance(raw, list):
        for i, v in enumerate(raw):
            _reg(i, v)
    else:
        raise ValueError("Unsupported palette JSON structure.")

    # 동반 dump_map_report.json 자동 연동 (실제 ZZZ_GameExtract 스키마 components.<comp> 우선 + parts.<comp> 호환)
    # 단, 팔레트 자체 metadata/_meta에 이미 실패 수치(L1>0.01 또는 unmapped>0)가 명시된 경우 동반 리포트로 승격 금지!
    rep_sibling = palette_path.parent / "dump_map_report.json"
    if (not meta["reference_dump_verified"]) and (not explicit_meta_failed) and rep_sibling.is_file() and palette_path.name.endswith("_palette_to_bone.json"):
        comp_name = palette_path.name[:-len("_palette_to_bone.json")]
        try:
            rep_data = json.loads(rep_sibling.read_text(encoding="utf-8-sig"))
            if isinstance(rep_data, dict):
                comp_table = rep_data.get("components") if isinstance(rep_data.get("components"), dict) else (
                    rep_data.get("parts") if isinstance(rep_data.get("parts"), dict) else None
                )
                if isinstance(comp_table, dict) and comp_name in comp_table and isinstance(comp_table[comp_name], dict):
                    pinfo = comp_table[comp_name]
                    meta["_loaded_report_path"] = str(rep_sibling)
                    l1_obj = pinfo.get("check_weight_L1")
                    l1_max = l1_obj.get("max") if isinstance(l1_obj, dict) else pinfo.get("check_weight_l1_max")
                    has_unm = "unmapped" in pinfo
                    unm = pinfo.get("unmapped")
                    if _is_finite_number(l1_max) and 0.0 <= float(l1_max) <= 0.01 and has_unm and _is_zero_unmapped(unm):
                        meta["has_verification_metadata"] = True
                        meta["reference_dump_verified"] = True
                        meta["component"] = comp_name
                        meta["check_weight_l1_max"] = float(l1_max)
                        meta["unmapped"] = 0
                        meta["report_source"] = rep_sibling.name
        except Exception:
            pass

    if not out:
        raise ValueError("Empty or invalid bone palette.")
    return out, invalid, meta


def read_pos_blend_raw_bytes(pos_path: Path, blend_path: Path, profile: dict[str, Any]):
    """원시 바이트 행 뷰(uint8)를 반환한다. draw_range 외부 signaling NaN 격리를 위해 float 변환을 지연한다."""
    if not pos_path.is_file():
        raise FileNotFoundError(f"Position buffer does not exist: {pos_path}")
    if not blend_path.is_file():
        raise FileNotFoundError(f"Blend buffer does not exist: {blend_path}")
    ps = int(profile["position_stride"])
    bs = int(profile["blend_stride"])
    p_bytes, b_bytes = pos_path.read_bytes(), blend_path.read_bytes()
    if len(p_bytes) == 0 or len(p_bytes) % ps != 0:
        raise ValueError(f"{pos_path.name}: size {len(p_bytes)} not divisible by stride {ps}")
    if len(b_bytes) == 0 or len(b_bytes) % bs != 0:
        raise ValueError(f"{blend_path.name}: size {len(b_bytes)} not divisible by stride {bs}")
    np_v, nb_v = len(p_bytes) // ps, len(b_bytes) // bs
    if np_v != nb_v:
        raise ValueError(f"Vertex count mismatch: Position={np_v} vs Blend={nb_v}")
    pb = np.frombuffer(p_bytes, dtype=np.uint8).reshape(np_v, ps)
    bb = np.frombuffer(b_bytes, dtype=np.uint8).reshape(nb_v, bs)
    return pb, bb, np_v


def decode_pos_blend_rows(pb: np.ndarray, bb: np.ndarray, profile: dict[str, Any]):
    po, no = int(profile["position_offset"]), int(profile["normal_offset"])
    wo, io = int(profile["weights_offset"]), int(profile["indices_offset"])
    nv = len(pb)
    P_raw = np.ascontiguousarray(pb[:, po:po + 12]).view(np.float32).reshape(nv, 3).astype(np.float64)
    N_raw = np.ascontiguousarray(pb[:, no:no + 12]).view(np.float32).reshape(nv, 3).astype(np.float64)
    W_raw = np.ascontiguousarray(bb[:, wo:wo + 16]).view(np.float32).reshape(nv, 4).astype(np.float64)
    I_raw = np.ascontiguousarray(bb[:, io:io + 16]).view(np.uint32).reshape(nv, 4).astype(np.int64)
    return P_raw, N_raw, W_raw, I_raw


def validate_raw_weights(
    I_raw: np.ndarray,
    W_raw: np.ndarray,
    palette: dict[int, str],
    invalid_palette_entries: dict[int, str] | None = None,
    sum_tol: float = 0.02,
    ib_ref_mask: np.ndarray | None = None,
) -> dict[str, Any]:
    n = len(W_raw)
    if n == 0:
        return {"fatal_invalid": True, "fatal_reason": "0 evaluated vertices."}
    nf = int((~np.all(np.isfinite(W_raw), axis=1)).sum())
    if nf > 0:
        return {"fatal_invalid": True, "fatal_reason": f"Non-finite blend weights on {nf} verts."}
    # 엄격 정책: 음수 가중치는 어떤 크기도 불허 (< 0.0)
    ng = int(np.any(W_raw < 0.0, axis=1).sum())
    if ng > 0:
        return {"fatal_invalid": True, "fatal_reason": f"Negative blend weights (< 0.0) on {ng} verts."}
    w_sum = W_raw.sum(axis=1)
    zs_mask = w_sum < 1e-6
    if ib_ref_mask is not None:
        zs_ref = int((zs_mask & ib_ref_mask).sum())
        zs_unref = int((zs_mask & (~ib_ref_mask)).sum())
        if int(ib_ref_mask.sum()) > 0 and zs_ref == int(ib_ref_mask.sum()):
            return {"fatal_invalid": True, "fatal_reason": "All IB-referenced vertices have zero weight sum."}
    else:
        zs_ref = int(zs_mask.sum())
        zs_unref = 0
        if zs_ref == n:
            return {"fatal_invalid": True, "fatal_reason": "All evaluated vertices have zero weight sum."}

    active_w = W_raw > 0.0
    used_ids = np.unique(I_raw[active_w]) if np.any(active_w) else np.zeros(0, dtype=np.int64)
    if invalid_palette_entries:
        bad = [int(bi) for bi in used_ids if int(bi) in invalid_palette_entries]
        if bad:
            return {"fatal_invalid": True, "fatal_reason": f"Active bone IDs point to invalid palette entries: {bad[:12]}"}
    drift_mask = (~zs_mask) & (np.abs(w_sum - 1.0) > sum_tol)
    if ib_ref_mask is not None:
        drift = int((drift_mask & ib_ref_mask).sum())
    else:
        drift = int(drift_mask.sum())
    pos_w = W_raw > 1e-6
    dup_m = np.zeros(n, dtype=bool)
    for a in range(4):
        for b in range(a + 1, 4):
            dup_m |= pos_w[:, a] & pos_w[:, b] & (I_raw[:, a] == I_raw[:, b])
    pal_set = set(palette.keys())
    unm_ids = sorted(int(bi) for bi in used_ids if int(bi) not in pal_set)
    unm_v = int(np.any(active_w & np.isin(I_raw, np.array(unm_ids, dtype=np.int64)), axis=1).sum()) if unm_ids else 0
    return {
        "fatal_invalid": False, "fatal_reason": None,
        "nonfinite_weight_verts": 0, "negative_weight_verts": 0,
        "zero_sum_verts": zs_ref,
        "unreferenced_zero_sum_verts": zs_unref,
        "sum_drift_verts": drift,
        "duplicate_bone_slot_verts": int(dup_m.sum()),
        "unmapped_bone_slot_verts": unm_v, "unmapped_bone_ids": unm_ids[:32],
    }


def _slice_and_check_ib(ib_all: np.ndarray, n_verts: int, draw_range: dict[str, Any] | None):
    base_v = 0
    dr_meta = None
    if isinstance(draw_range, dict):
        first = int(draw_range.get("first_index", 0))
        count = int(draw_range["index_count"]) if draw_range.get("index_count") is not None else (len(ib_all) - first)
        base_v = int(draw_range.get("base_vertex", 0))
        if first < 0 or count <= 0 or first + count > len(ib_all):
            return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), None, f"draw_range [{first}:{first+count}] exceeds IB len {len(ib_all)}."
        raw_sl = ib_all[first:first + count]
        dr_meta = {"first_index": first, "index_count": count, "base_vertex": base_v}
    else:
        raw_sl = ib_all
    if len(raw_sl) == 0 or len(raw_sl) % 3 != 0:
        return np.zeros(0, dtype=np.int64), raw_sl, dr_meta, f"IB index count ({len(raw_sl)}) empty or not multiple of 3."
    idx = raw_sl + base_v
    if int(idx.min()) < 0 or int(idx.max()) >= n_verts:
        return np.zeros(0, dtype=np.int64), raw_sl, dr_meta, f"IB index out of range [0,{n_verts}): [{int(idx.min())},{int(idx.max())}]"
    tri = idx.reshape(-1, 3)
    valid_tris = int(np.sum((tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])))
    if valid_tris == 0:
        return np.zeros(0, dtype=np.int64), raw_sl, dr_meta, "IB produced 0 non-degenerate triangles."
    return idx, raw_sl, dr_meta, None


def _looks_like_r32_zero_padded_as_r16(raw: bytes, raw_sl_u16: np.ndarray) -> bool:
    """base_vertex 적용 전 원시 uint16 스트림에서 손상/OOB R32의 상위 16비트 0-패딩 패턴을 감지한다.
    (예: [1, 2, 65539]*4 및 [2, 3, 65536]*4 -> 홀수 워드 0 비율 66.7% >= 50%로 정상 R16과 명확히 구별됨!)
    """
    if len(raw) % 4 != 0:
        return False
    full_u16 = np.frombuffer(raw, dtype=np.uint16)
    if len(full_u16) >= 4:
        full_hi_zero = float(np.mean(full_u16[1::2] == 0))
        full_lo_zero = float(np.mean(full_u16[0::2] == 0))
        full_lo_nz = float(np.mean(full_u16[0::2] > 0))
        if full_hi_zero >= 0.50 and full_lo_nz >= 0.30:
            return True
        if full_hi_zero >= 0.25 and full_hi_zero > (full_lo_zero * 2.5 + 0.15) and full_lo_nz >= 0.30:
            return True
    if len(raw_sl_u16) >= 4:
        sl_hi_zero = float(np.mean(raw_sl_u16[1::2] == 0))
        sl_lo_zero = float(np.mean(raw_sl_u16[0::2] == 0))
        if sl_hi_zero >= 0.50:
            return True
        if sl_hi_zero >= 0.25 and sl_hi_zero > (sl_lo_zero * 2.5 + 0.15):
            return True
    return False


def load_ib_topology_checked(ib_path: Path, n_verts: int, profile: dict[str, Any]):
    """IB를 엄격 검증(R16/R32 모호성 및 R32->R16 폴백 차단)하고 (edges, tris, meta, active_vids)를 반환한다."""
    if not ib_path.is_file():
        raise FileNotFoundError(f"IB file does not exist: {ib_path}")
    raw = ib_path.read_bytes()
    if not raw:
        raise ValueError("Empty IB file.")
    fmt = profile["ib_format"]
    dr = profile.get("draw_range")

    def _try_r32():
        if len(raw) % 4 != 0:
            return None, "IB size not divisible by 4 for R32_UINT."
        ib32 = np.frombuffer(raw, np.uint32).astype(np.int64)
        idx, _, meta, err = _slice_and_check_ib(ib32, n_verts, dr)
        if err:
            return None, err
        return (idx, meta, "R32_UINT"), None

    def _try_r16(*, check_padding_guard: bool):
        if len(raw) % 2 != 0:
            return None, "IB size not divisible by 2 for R16_UINT."
        ib16 = np.frombuffer(raw, np.uint16).astype(np.int64)
        idx, raw_sl, meta, err = _slice_and_check_ib(ib16, n_verts, dr)
        if err:
            return None, err
        if check_padding_guard and _looks_like_r32_zero_padded_as_r16(raw, raw_sl):
            return None, "R16 interpretation matches R32 zero-padded high-word signature."
        return (idx, meta, "R16_UINT"), None

    if fmt == "r16_uint":
        res, err = _try_r16(check_padding_guard=False)
        if err:
            raise ValueError(err)
        idx, dr_meta, used_fmt = res
    elif fmt == "r32_uint":
        res, err = _try_r32()
        if err:
            raise ValueError(err)
        idx, dr_meta, used_fmt = res
    else:
        # auto: R32와 R16 양쪽의 구조적 유효성을 모두 검사한다.
        res32, err32 = _try_r32()
        res16_raw, err16_raw = _try_r16(check_padding_guard=False)
        if res32 is not None and res16_raw is not None:
            # draw_range가 지정되면 R16(2B/idx)과 R32(4B/idx)의 오프셋·토폴로지 자체가 달라지므로
            # 양쪽 모두 유효한 경우 크기와 무관하게 무조건 Ambiguous 거부(명시적 --ib-format 요구)!
            if dr is not None:
                raise ValueError(
                    "Ambiguous IB with draw_range: buffer/draw_range is structurally valid as both R16_UINT and R32_UINT. "
                    "Specify --ib-format r16_uint or --ib-format r32_uint explicitly."
                )
            # draw_range=None 전체 IB에서만 명백한 R32 0-패딩 + R16 퇴화(~50%) + R32 저퇴화(<10%) 패턴으로 R32 확정
            full_u16 = np.frombuffer(raw, dtype=np.uint16)
            sl_r16_tri = res16_raw[0].reshape(-1, 3)
            sl_r32_tri = res32[0].reshape(-1, 3)
            sl_r16_deg_ratio = float(np.mean(
                (sl_r16_tri[:, 0] == sl_r16_tri[:, 1])
                | (sl_r16_tri[:, 1] == sl_r16_tri[:, 2])
                | (sl_r16_tri[:, 0] == sl_r16_tri[:, 2])
            ))
            sl_r32_deg_ratio = float(np.mean(
                (sl_r32_tri[:, 0] == sl_r32_tri[:, 1])
                | (sl_r32_tri[:, 1] == sl_r32_tri[:, 2])
                | (sl_r32_tri[:, 0] == sl_r32_tri[:, 2])
            ))
            is_unmistakable_r32 = (
                len(raw) >= 48
                and len(sl_r16_tri) >= 4
                and sl_r16_deg_ratio >= 0.35
                and sl_r32_deg_ratio < 0.10
                and float(np.mean(full_u16[1::2] == 0)) >= 0.90
                and float(np.mean(full_u16[0::2] > 0)) >= 0.50
            )
            if is_unmistakable_r32:
                idx, dr_meta, used_fmt = res32
            else:
                raise ValueError(
                    "Ambiguous IB: buffer is structurally valid as both R16_UINT and R32_UINT. "
                    "Specify --ib-format r16_uint or --ib-format r32_uint explicitly."
                )
        elif res32 is not None:
            idx, dr_meta, used_fmt = res32
        elif res16_raw is not None:
            # R32가 실패하고 R16만 통과한 경우, 손상/범위초과 R32의 R16 0-패딩 폴백인지 엄격 가드!
            res16_safe, err16_safe = _try_r16(check_padding_guard=True)
            if res16_safe is None:
                raise ValueError(f"IB auto-detection rejected R16 fallback (R32: {err32}; R16: {err16_safe}).")
            idx, dr_meta, used_fmt = res16_safe
        else:
            raise ValueError(f"IB auto-detection failed (R32: {err32}; R16: {err16_raw}).")

    tri_all = idx.reshape(-1, 3)
    active_vids = np.unique(tri_all)
    non_deg = (tri_all[:, 0] != tri_all[:, 1]) & (tri_all[:, 1] != tri_all[:, 2]) & (tri_all[:, 0] != tri_all[:, 2])
    tri = tri_all[non_deg]
    edges = np.unique(np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1), axis=0)
    return edges, tri, {"ib_format": used_fmt, "total_triangles": len(tri_all), "valid_triangles": len(tri), "draw_range": dr_meta}, active_vids


def load_ib_edges_checked(ib_path: Path, n_verts: int, profile: dict[str, Any]):
    """하위 호환 3-tuple 래퍼: (edges, ib_meta, active_vids)를 반환한다."""
    edges, _, ib_meta, active_vids = load_ib_topology_checked(ib_path, n_verts, profile)
    return edges, ib_meta, active_vids


def load_tex_color_checked(tex_path: Path, n_verts: int, tex_stride_override: int | None, profile: dict[str, Any]):
    if tex_stride_override is not None and (not _is_strict_int(tex_stride_override) or tex_stride_override <= 0):
        raise ValueError("--tex-stride must be positive int.")
    if not tex_path.is_file():
        raise FileNotFoundError(f"Texcoord file does not exist: {tex_path}")
    raw = tex_path.read_bytes()
    if not raw:
        raise ValueError("Empty Texcoord buffer.")
    stride = tex_stride_override if tex_stride_override is not None else profile.get("texcoord_stride")
    if stride is None:
        if len(raw) % n_verts != 0:
            raise ValueError(f"Cannot infer Texcoord stride from {len(raw)} bytes / {n_verts} verts.")
        stride = len(raw) // n_verts
        if stride % 4 != 0:
            raise ValueError(f"Auto-inferred Texcoord stride={stride} is not 4-byte aligned; pass --tex-stride explicitly.")
    c_off = int(profile["color_offset"])
    if stride < c_off + 4 or len(raw) != n_verts * stride:
        raise ValueError(f"Texcoord size mismatch: {len(raw)} != {n_verts}*{stride}")
    tb = np.frombuffer(raw, dtype=np.uint8).reshape(n_verts, stride)
    return tb[:, c_off:c_off + 4].copy(), int(stride)


def _prepare_eval_buffers(pos_path: Path, blend_path: Path, profile: dict[str, Any], *, ib_path: Path | None, tex_path: Path | None, tex_stride: int | None):
    dr_applied = profile.get("draw_range") is not None
    if dr_applied and ib_path is None:
        raise ValueError("draw_range requires --ib.")
    pb_full, bb_full, n_total = read_pos_blend_raw_bytes(pos_path, blend_path, profile)
    edges_full, tris_full, ib_meta, active_vids = (np.zeros((0, 2), dtype=np.int64), np.zeros((0, 3), dtype=np.int64), None, None)
    if ib_path is not None:
        edges_full, tris_full, ib_meta, active_vids = load_ib_topology_checked(ib_path, n_total, profile)
    col_full, ts_used = (None, None)
    if tex_path is not None:
        col_full, ts_used = load_tex_color_checked(tex_path, n_total, tex_stride, profile)

    if dr_applied:
        assert active_vids is not None and len(active_vids) > 0
        # 원시 uint8 행을 먼저 슬라이싱한 뒤 float64로 디코딩 (외부 signaling NaN 1비트 격리!)
        P_ev, N_ev, W_ev, I_ev = decode_pos_blend_rows(pb_full[active_vids], bb_full[active_vids], profile)
        col_ev = col_full[active_vids] if col_full is not None else None
        edges_ev = np.searchsorted(active_vids, edges_full) if len(edges_full) else edges_full
        tris_ev = np.searchsorted(active_vids, tris_full) if len(tris_full) else tris_full
        orig_vid_map = active_vids.copy()
        ib_ref_mask = np.ones(len(P_ev), dtype=bool)
    else:
        P_ev, N_ev, W_ev, I_ev = decode_pos_blend_rows(pb_full, bb_full, profile)
        col_ev, edges_ev, tris_ev = col_full, edges_full, tris_full
        orig_vid_map = np.arange(n_total, dtype=np.int64)
        if active_vids is not None:
            ib_ref_mask = np.zeros(n_total, dtype=bool)
            ib_ref_mask[active_vids] = True
        else:
            ib_ref_mask = None

    if not np.all(np.isfinite(P_ev)) or not np.all(np.isfinite(N_ev)):
        raise ValueError("Non-finite Position/Normal detected in evaluated vertices.")
    unit_cfg = profile.get("unit_scale", "auto")
    unit_used = (0.01 if (np.ptp(P_ev[:, 2]) > 20.0 or np.ptp(P_ev[:, 1]) > 20.0) else 1.0) if unit_cfg == "auto" else float(unit_cfg)
    flip = np.asarray(profile["axis_flip"], dtype=np.float64)
    return {
        "n_total": n_total, "n_eval": len(P_ev), "draw_range_applied": dr_applied,
        "draw_range_meta": ib_meta["draw_range"] if ib_meta else None,
        "orig_vid_map": orig_vid_map, "ib_ref_mask": ib_ref_mask,
        "P": P_ev * flip * unit_used, "N": N_ev * flip, "W_raw": W_ev, "I_raw": I_ev,
        "col": col_ev, "tex_stride_used": ts_used, "edges": edges_ev, "tris": tris_ev,
        "ib_meta": ib_meta, "unit_used": unit_used,
    }


# =============================================================================
# 4. 팔레트 공간 일관성 교차 검증 & 전신 해부학 랜드마크 · 구역 산출
# =============================================================================

def check_palette_spatial_sanity(
    P: np.ndarray, W_col: np.ndarray, I_cats: np.ndarray, I_sides: np.ndarray, body_core: np.ndarray,
) -> dict[str, Any]:
    """본 이름의 해부학적 위치(Z 순서 및 L/R X 부호)가 실제 3D 좌표와 모순되는지 교차 검증한다."""
    def _cat_pos(cats_set: set[str], side: str | None = None):
        m_slot = np.isin(I_cats, list(cats_set))
        if side is not None:
            m_slot = m_slot & (I_sides == side)
        w = np.where(m_slot, W_col, 0.0).sum(axis=1)
        m = body_core & (w >= 0.25)
        if int(m.sum()) < 5:
            return None
        return np.average(P[m], axis=0, weights=w[m])

    fails, warns = [], []
    anchors_raw: dict[str, np.ndarray] = {}
    anchors: dict[str, list[float]] = {}
    for label, cset in (
        ("Head", {"Bip001_Head"}),
        ("Neck", {"Bip001_Neck"}),
        ("Spine2", {"Bip001_Spine2"}),
        ("Pelvis", {"Bip001_Pelvis"}),
        ("Thigh", {"Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02"}),
        ("Calf", {"Bip001_Calf_Knee"}),
    ):
        c = _cat_pos(cset)
        if c is not None:
            anchors_raw[label] = c
            anchors[label] = [round(float(x), 4) for x in c]

    # 수직 Z 해부학 순서 검증 (반올림 전 원시 float64 비교!)
    z_pairs = [
        ("Head", "Spine2", -0.02),
        ("Neck", "Pelvis", 0.05),
        ("Spine2", "Pelvis", 0.03),
        ("Pelvis", "Thigh", -0.02),
        ("Thigh", "Calf", 0.03),
    ]
    for hi, lo, min_gap in z_pairs:
        if hi in anchors_raw and lo in anchors_raw:
            dz = float(anchors_raw[hi][2] - anchors_raw[lo][2])
            if dz < min_gap:
                fails.append(f"PALETTE_Z_INVERSION ({hi} Z={float(anchors_raw[hi][2]):.4f}m vs {lo} Z={float(anchors_raw[lo][2]):.4f}m, dz={dz:.4f}m < {min_gap}m)")

    # 좌우 L/R X 부호 검증 (FLIP=[-1,1,1] 적용 후 L은 X>0, R은 X<0)
    for label, cset in (
        ("UpperArm", {"Bip001_UpperArm", "UpArm_Twist01", "UpArm_Twist02"}),
        ("Thigh", {"Bip001_Thigh", "Thigh_Twist01", "Thigh_Twist02"}),
    ):
        cl = _cat_pos(cset, "L")
        cr = _cat_pos(cset, "R")
        if cl is not None and float(cl[0]) < -0.02:
            fails.append(f"PALETTE_LR_SIGN_MISMATCH (L {label} centroid X={float(cl[0]):+.3f}m < 0)")
        if cr is not None and float(cr[0]) > 0.02:
            fails.append(f"PALETTE_LR_SIGN_MISMATCH (R {label} centroid X={float(cr[0]):+.3f}m > 0)")

    st = STATUS_FAIL if fails else (STATUS_WARN if warns else (STATUS_PASS if anchors else STATUS_NOT_EVALUATED))
    summary = "; ".join(fails + warns) if (fails or warns) else (
        f"Spatial anatomy consistent across {len(anchors)} anchor groups." if anchors else "Insufficient anchor groups for spatial check."
    )
    return {"status": st, "summary": summary, "metrics": {"anchors_m": anchors, "mismatches": fails + warns}}


def _connected_to_seeds(n_verts: int, edges: np.ndarray, seed_mask: np.ndarray) -> np.ndarray:
    """edges 그래프에서 seed_mask와 직접 엣지로 연결된 모든 정점을 반환한다."""
    if len(edges) == 0 or not np.any(seed_mask):
        return seed_mask.copy()
    adj: list[list[int]] = [[] for _ in range(n_verts)]
    for u, v in edges:
        iu, iv = int(u), int(v)
        adj[iu].append(iv)
        adj[iv].append(iu)
    vis = np.zeros(n_verts, dtype=bool)
    q: deque[int] = deque()
    for idx in np.flatnonzero(seed_mask):
        ii = int(idx)
        vis[ii] = True
        q.append(ii)
    while q:
        cur = q.popleft()
        for nb in adj[cur]:
            if not vis[nb]:
                vis[nb] = True
                q.append(nb)
    return vis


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


def _extract_primary_neck_and_open_rim(
    P: np.ndarray,
    tris: np.ndarray,
    body_core: np.ndarray,
    nk_w: np.ndarray,
    hd_w: np.ndarray,
    torso_w: np.ndarray,
    hair_frac: float,
    n_upper_verts: int,
) -> tuple[np.ndarray, np.ndarray, str, list[dict[str, Any]]]:
    """0.1mm 위치-용접 + 중복 삼각형 제거 공간에서 주 목 컴포넌트와 모든 Tier>=1 다중 목 후보를 함께 추출한다.

    - Tier>=1 후보가 2개 이상 존재하면(예: 몸통 분리 목 + 40mm/8mm 분리 초커),
      Face 용접 단계에서 모든 대면 후보를 교차 평가해 결과가 갈리면 INCONCLUSIVE로 차단한다.
    """
    n = len(P)
    m_nk = body_core & (nk_w >= 0.25)
    if len(tris) == 0 or int(m_nk.sum()) < 5:
        return np.zeros(n, dtype=bool), np.zeros(n, dtype=bool), "no_ib_or_neck", []

    pos_keys = np.round(P * 10000.0).astype(np.int64)
    _, pid = np.unique(pos_keys, axis=0, return_inverse=True)
    n_pos = int(pid.max()) + 1

    pF = pid[tris]
    ok_tri = (
        (pF[:, 0] != pF[:, 1])
        & (pF[:, 1] != pF[:, 2])
        & (pF[:, 0] != pF[:, 2])
        & body_core[tris[:, 0]]
        & body_core[tris[:, 1]]
        & body_core[tris[:, 2]]
    )
    pF = pF[ok_tri]
    if len(pF) == 0:
        return np.zeros(n, dtype=bool), np.zeros(n, dtype=bool), "no_core_tris", []
    pF = np.unique(np.sort(pF, axis=1), axis=0)

    pe = np.sort(np.vstack([pF[:, [0, 1]], pF[:, [1, 2]], pF[:, [2, 0]]]), axis=1)
    ue, edge_cnt = np.unique(pe, axis=0, return_counts=True)
    adj: list[list[int]] = [[] for _ in range(n_pos)]
    for u, v in ue:
        iu, iv = int(u), int(v)
        adj[iu].append(iv)
        adj[iv].append(iu)

    pos_has_nk = np.zeros(n_pos, dtype=bool)
    pos_has_nk[pid[m_nk]] = True
    pos_nk_w = np.bincount(pid, weights=np.where(body_core, nk_w, 0.0), minlength=n_pos)
    pos_hd_w = np.bincount(pid, weights=np.where(body_core, hd_w, 0.0), minlength=n_pos)
    pos_torso_w = np.bincount(pid, weights=np.where(body_core, torso_w, 0.0), minlength=n_pos)
    pos_nk_cnt = np.bincount(pid, weights=m_nk.astype(np.int64), minlength=n_pos)
    pos_v_cnt = np.bincount(pid, weights=body_core.astype(np.int64), minlength=n_pos)

    vis = np.zeros(n_pos, dtype=bool)
    scored_comps: list[tuple[tuple[int, int, float, float, int], np.ndarray, float, float, int]] = []
    for s in np.flatnonzero(pos_has_nk):
        si = int(s)
        if vis[si]:
            continue
        comp: list[int] = []
        q: deque[int] = deque([si])
        vis[si] = True
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nb in adj[cur]:
                if not vis[nb]:
                    vis[nb] = True
                    q.append(nb)
        ca = np.asarray(comp, dtype=np.int64)
        if int(pos_nk_cnt[ca].sum()) < 5:
            continue
        in_c = np.zeros(n_pos, dtype=bool)
        in_c[ca] = True
        c_v = body_core & in_c[pid]
        c_nh = c_v & ((nk_w + hd_w) >= 0.25)
        z_span_nh = float(np.ptp(P[c_nh, 2])) if int(c_nh.sum()) >= 5 else 0.0
        nk_w_sum = float(pos_nk_w[ca].sum())
        hd_w_sum = float(pos_hd_w[ca].sum())
        tw_sum = float(pos_torso_w[ca].sum())
        hd_rat = hd_w_sum / max(nk_w_sum + hd_w_sum, 1e-6)
        has_col = 1 if z_span_nh >= 0.030 else 0
        nh_bridge = min(nk_w_sum, hd_w_sum)

        if has_col and tw_sum >= 5.0 and 0.25 <= hd_rat <= 0.95 and nh_bridge >= 3.0:
            tier = 2
            pri_val, sec_val = round(tw_sum, 2), round(nh_bridge, 3)
        elif has_col and 0.25 <= hd_rat <= 0.95 and hd_w_sum >= 2.0:
            tier = 1
            pri_val, sec_val = round(nh_bridge, 3), round(hd_w_sum, 3)
        else:
            tier = 0
            pri_val, sec_val = round(nk_w_sum, 3), round(tw_sum, 2)

        score = (tier, has_col, pri_val, sec_val, int(pos_v_cnt[ca].sum()))
        scored_comps.append((score, ca, nk_w_sum, hd_w_sum, tier))

    if not scored_comps:
        return np.zeros(n, dtype=bool), np.zeros(n, dtype=bool), "no_primary_neck_comp", []

    scored_comps.sort(key=lambda x: x[0], reverse=True)
    # Tier >= 1 후보 모두 추출 (없으면 최상위 Tier 0 폴백 1개만)
    tier1_plus = [x for x in scored_comps if x[4] >= 1]
    eval_list = tier1_plus if tier1_plus else scored_comps[:1]

    candidates: list[dict[str, Any]] = []
    for score, ca, nks, hds, tier in eval_list:
        nc, nr, meth = _extract_open_rim_for_component(
            P, pid, n_pos, ue, edge_cnt, ca, body_core, m_nk, nk_w, hd_w, nks, hds, hair_frac, n_upper_verts
        )
        if int(nr.sum()) >= 5:
            candidates.append({
                "tier": tier,
                "score": score,
                "neck_col": nc,
                "neck_rim": nr,
                "rim_method": meth,
                "nk_w_sum": round(nks, 2),
                "hd_w_sum": round(hds, 2),
            })

    if not candidates:
        # 최상위 컴포넌트의 neck_col이라도 반환(closed mesh 등 사유 보존)
        top_sc, top_ca, top_nk, top_hd, _ = eval_list[0]
        nc0, nr0, m0 = _extract_open_rim_for_component(
            P, pid, n_pos, ue, edge_cnt, top_ca, body_core, m_nk, nk_w, hd_w, top_nk, top_hd, hair_frac, n_upper_verts
        )
        return nc0, nr0, m0, []

    best = candidates[0]
    return best["neck_col"], best["neck_rim"], best["rim_method"], candidates


def estimate_fullbody_zones(
    P: np.ndarray,
    W_col: np.ndarray,
    I_col: np.ndarray,
    I_cats: np.ndarray,
    edges: np.ndarray,
    tris: np.ndarray,
    body_core: np.ndarray,
    rig_gen: str,
) -> dict[str, Any]:
    """실제 본 가중치·4mm 회음부 정중앙 스캔·0.1mm 위치-용접 열린 경계 루프로 전신 구역 마스크를 정밀 산출한다."""
    n = len(P)

    def _cat_stats(cats_set: set[str], min_w: float = 0.25):
        w = np.where(np.isin(I_cats, list(cats_set)), W_col, 0.0).sum(axis=1)
        m = body_core & (w >= min_w)
        cnt = int(m.sum())
        if cnt >= 5:
            return np.average(P[m], axis=0, weights=w[m]), m, cnt
        return None, m, cnt

    c_pel, m_pel, n_pel = _cat_stats({"Bip001_Pelvis"})
    c_sp2, _, n_sp2 = _cat_stats({"Bip001_Spine2"})
    c_nk, m_nk, n_nk = _cat_stats({"Bip001_Neck"})
    c_hd, _, n_hd = _cat_stats({"Bip001_Head"})

    z_min, z_max = float(np.percentile(P[:, 2], 0.5)), float(np.percentile(P[:, 2], 99.5))
    ax, y, z = np.abs(P[:, 0]), P[:, 1], P[:, 2]

    # --- 1) 하체 자격 판정 · 기하 중앙선 y_center · 4mm 회음부 정중앙 스캔 (P1 #3) ---
    lower_anchor_w = np.where(np.isin(I_cats, list(LOWER_ANCHOR_BONE_CATS)), W_col, 0.0).sum(axis=1)
    upper_bone_w = np.where(np.isin(I_cats, list(UPPER_BODY_BONE_CATS)), W_col, 0.0).sum(axis=1)
    # 주의: Spine1/Spine2는 UPPER_BODY_BONE_CATS에 이미 포함되므로 합집합으로 딱 1회만 합산(이중 가산 금지!)
    upper_or_spine_w = np.where(np.isin(I_cats, list(UPPER_BODY_BONE_CATS | {"Bip001_Spine"})), W_col, 0.0).sum(axis=1)

    has_lower_body_verts = body_core & (lower_anchor_w >= 0.25)
    n_lower_anchor = int(has_lower_body_verts.sum())
    lower_eligible = (rig_gen != "zzz_upper_only") and (n_lower_anchor >= 10)

    if c_pel is not None:
        z_pelvis = float(c_pel[2])
    elif lower_eligible:
        z_pelvis = float(np.percentile(z[has_lower_body_verts], 85))
    else:
        z_pelvis = 0.90

    # 순수 상체 자켓 자락(lower_anchor_w < 0.05 & upper_or_spine_w >= 0.85) 격리 (이중 가산 없음!)
    upper_hem_mask = body_core & (lower_anchor_w < 0.05) & (upper_or_spine_w >= 0.85)
    lower_skin_cand = body_core & (~upper_hem_mask) if lower_eligible else np.zeros(n, dtype=bool)

    # 기하 전후 중앙선 y_center: 가중치 비대칭에 흔들리지 않도록 골반 높이 대역의 (p05 + p95) / 2 사용
    pel_geom_band = has_lower_body_verts & (z >= z_pelvis - 0.12) & (z <= z_pelvis + 0.08) & (ax < 0.22)
    if int(pel_geom_band.sum()) >= 10:
        y_p05 = float(np.percentile(y[pel_geom_band], 5))
        y_p95 = float(np.percentile(y[pel_geom_band], 95))
        y_center = 0.5 * (y_p05 + y_p95)
        x_hip = min(max(float(np.percentile(ax[pel_geom_band], 92)), 0.10), 0.23)
    else:
        y_center = float(np.median(y))
        x_hip = 0.15

    # 회음부 최하단 z_crotch: 정밀 4mm 정중앙 슬래브 상승 스캔 (fullbody_common.classify_lower_9_zones_exact 동치!)
    z_crotch = z_pelvis - 0.085
    if lower_eligible:
        for zz in np.arange(z_pelvis - 0.145, z_pelvis - 0.030, 0.004):
            m0 = lower_skin_cand & (z >= zz) & (z < zz + 0.012) & (ax < 0.014) & (np.abs(y - y_center) < 0.045)
            m1 = lower_skin_cand & (z >= zz + 0.012) & (z < zz + 0.032) & (ax < 0.018) & (np.abs(y - y_center) < 0.055)
            if int(m0.sum()) >= 2 and int(m1.sum()) >= 6:
                z_crotch = float(zz)
                break

    # 엉덩이 최대 후면 돌출 Z 스캔
    z_butt_peak = z_crotch + 0.068
    butt_scan_band = (
        lower_skin_cand
        & (z >= z_crotch + 0.020)
        & (z <= z_crotch + 0.130)
        & (ax >= 0.025)
        & (ax <= 0.115)
        & (y > y_center + 0.025)
        & (y < y_center + 0.185)
    )
    if int(butt_scan_band.sum()) > 30:
        zs_b = np.arange(z_crotch + 0.020, z_crotch + 0.125, 0.005)
        y85_list = [
            float(np.percentile(y[butt_scan_band & (z >= zz) & (z < zz + 0.010)], 85))
            if int((butt_scan_band & (z >= zz) & (z < zz + 0.010)).sum()) >= 5 else -1.0
            for zz in zs_b
        ]
        bi = int(np.argmax(y85_list))
        if y85_list[bi] > -0.5:
            z_butt_peak = float(zs_b[bi] + 0.005)

    in_lx = ax <= (x_hip + 0.04)
    in_ly = (y >= y_center - 0.18) & (y <= y_center + 0.22)

    lower_zones = {
        "CROTCH_FRONT": lower_skin_cand & (z >= z_crotch + 0.005) & (z <= z_crotch + 0.125) & (ax <= 0.11) & (y < y_center - 0.015) & in_ly,
        "CROTCH_BOTTOM": lower_skin_cand & (z >= z_crotch - 0.030) & (z <= z_crotch + 0.030) & (ax <= 0.065) & (y >= y_center - 0.075) & (y <= y_center + 0.060),
        "CROTCH_MIDLINE": lower_skin_cand & (z >= z_crotch - 0.025) & (z <= z_crotch + 0.120) & (ax < 0.005) & (y < y_center + 0.020) & in_ly,
        "BUTT_UPPER": lower_skin_cand & (z >= z_butt_peak + 0.035) & (z <= z_butt_peak + 0.120) & (ax >= 0.015) & (ax <= x_hip * 0.92) & (y > y_center + 0.020) & in_ly,
        "BUTT_MID": lower_skin_cand & (z >= z_crotch + 0.025) & (z <= z_butt_peak + 0.045) & (ax >= 0.020) & (ax <= x_hip * 0.90) & (y > y_center + 0.030) & in_ly,
        "BUTT_FOLD": lower_skin_cand & (z >= z_crotch - 0.025) & (z <= z_crotch + 0.028) & (ax >= 0.020) & (ax <= x_hip * 0.85) & (y > y_center + 0.020) & in_ly,
        "BUTT_CLEFT": lower_skin_cand & (z >= z_crotch + 0.005) & (z <= z_butt_peak + 0.075) & (ax < 0.020) & (y > y_center + 0.015) & in_ly,
        "TROCHANTER": lower_skin_cand & (z >= z_crotch - 0.010) & (z <= z_butt_peak + 0.075) & (ax >= x_hip * 0.72) & in_lx & (y >= y_center - 0.065) & (y <= y_center + 0.065),
        "UPPER_THIGH": lower_skin_cand & (z >= z_crotch - 0.180) & (z <= z_crotch - 0.025) & in_lx & in_ly,
    }
    upper_hem_in_pelvis_box = int((upper_hem_mask & (z >= z_crotch - 0.03) & (z <= z_pelvis + 0.08) & in_lx & in_ly).sum())

    # --- 2) 상체 랜드마크 & 마스크 ---
    z_sp2 = float(c_sp2[2]) if c_sp2 is not None else (z_pelvis + 0.24)
    y_sp2 = float(c_sp2[1]) if c_sp2 is not None else y_center
    z_nk = float(c_nk[2]) if c_nk is not None else (z_sp2 + 0.19)
    y_nk = float(c_nk[1]) if c_nk is not None else y_sp2
    z_hd = float(c_hd[2]) if c_hd is not None else (z_nk + 0.065)

    # 팔 전용 파츠 포함: upper_bone_w >= 0.40이면 z 하한은 팔꿈치/손목까지 포용
    upper_union = body_core & (upper_bone_w >= 0.40) & (z <= z_nk + 0.05)
    arm_sh_w = np.where(np.isin(I_cats, [
        "Bip001_Clavicle", "Skn_Clavicle_A", "Skn_Clavicle_B", "Skn_Clavicle_C", "Skn_Clavicle_Fix", "Skn_Shoulder_Aux",
        "Bip001_UpperArm", "UpArm_Twist01", "UpArm_Twist02", "UpArm_Fix_Legacy",
        "Skn_Elbow_Aux", "Bip001_Forearm", "ForeArm_Adv", "ForeArm_Twist01", "ForeArm_Twist02", "ForeArm_Twist03Plus",
    ]), W_col, 0.0).sum(axis=1)
    upper_lateral = upper_union & (ax > 0.045) & (arm_sh_w >= 0.25)

    # --- 3) 목 기둥 & 실제 경사진 Head↔Body 열린 경계 루프 (P0 & P1 #1) ---
    hair_w = np.where(I_cats == "Hair_Physics", W_col, 0.0).sum(axis=1)
    hair_frac = float((hair_w >= 0.25).mean())
    is_pure_hair_comp = (hair_frac >= 0.45) and (int(upper_union.sum()) < 10)
    neck_only_w = np.where(I_cats == "Bip001_Neck", W_col, 0.0).sum(axis=1)
    head_only_w = np.where(I_cats == "Bip001_Head", W_col, 0.0).sum(axis=1)
    neck_head_w = neck_only_w + head_only_w
    neck_rim_method = "none"
    neck_candidates: list[dict[str, Any]] = []

    if (not is_pure_hair_comp) and n_nk >= 5 and c_nk is not None:
        if len(tris) > 0:
            torso_all_w = upper_or_spine_w + lower_anchor_w
            neck_col, neck_rim, neck_rim_method, neck_candidates = _extract_primary_neck_and_open_rim(
                P, tris, body_core, neck_only_w, head_only_w, torso_all_w, hair_frac, int(upper_union.sum())
            )
        else:
            # --ib 미제공 시: Body 단독 상단 경계 후보만 보수적 추정 (직접 Face 용접은 --ib 필수)
            z_nk_p02 = float(np.percentile(z[m_nk], 2))
            z_nk_p98 = float(np.percentile(z[m_nk], 98))
            neck_col = (
                body_core
                & (ax <= 0.115)
                & (np.abs(y - float(c_nk[1])) <= 0.125)
                & (z >= z_nk_p02 - 0.040)
                & (z <= z_nk_p98 + 0.180)
                & (neck_head_w >= 0.25)
            )
            if int((neck_col & (neck_only_w >= 0.25)).sum()) >= 5 and float(np.ptp(z[neck_col])) >= 0.030:
                z_neck_top = float(np.percentile(z[neck_col], 98))
                neck_rim = neck_col & (z >= z_neck_top - 0.015)
                neck_rim_method = "no_ib_height_fallback"
            else:
                neck_col = np.zeros(n, dtype=bool)
                neck_rim = np.zeros(n, dtype=bool)
                neck_rim_method = "no_ib_neck_col_too_short"
    else:
        neck_col = np.zeros(n, dtype=bool)
        neck_rim = np.zeros(n, dtype=bool)
        neck_rim_method = "pure_hair_or_no_neck"

    return {
        "lower_eligible": lower_eligible,
        "lower_anchor_verts": n_lower_anchor,
        "upper_hem_overlap_verts": upper_hem_in_pelvis_box,
        "lower_zones": lower_zones,
        "upper_union": upper_union,
        "upper_lateral": upper_lateral,
        "neck_col": neck_col,
        "neck_rim": neck_rim,
        "neck_rim_method": neck_rim_method,
        "neck_candidates": neck_candidates,
        "landmarks": {
            "z_min": round(z_min, 4), "z_max": round(z_max, 4),
            "z_pelvis": round(z_pelvis, 4), "z_crotch": round(z_crotch, 4),
            "z_butt_peak": round(z_butt_peak, 4),
            "z_spine2": round(z_sp2, 4), "z_neck": round(z_nk, 4), "z_head": round(z_hd, 4),
            "y_center": round(y_center, 4), "x_hip": round(x_hip, 4),
            "neck_seed_verts": n_nk,
        },
    }


# =============================================================================
# 5. 보조 평가 함수 (엣지 L1 · COLOR 전 채널 분리 · Face↔Body 직접 용접)
# =============================================================================

def _make_invalid_report(
    reason: str,
    input_hashes: dict[str, str | None],
    scope: str,
    *,
    mode: str = "audit",
    auto_read_inputs: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "mode": mode,
        "scope": scope,
        "overall_status": STATUS_INVALID_INPUT,
        "reason_code": "INVALID_INPUT",
        "ok": False,
        "read_only": True,
        "input_hashes": input_hashes,
        "auto_read_inputs": list(dict.fromkeys(auto_read_inputs or [])),
        "rig_generation": "unknown",
        "region_status": {},
        "checks": {"input_validation": {"status": STATUS_INVALID_INPUT, "summary": reason, "metrics": {}}},
        "skipped_checks": [],
        "issues": [f"INVALID_INPUT: {reason}"],
        "warnings": [],
    }


def _eval_edge_l1(
    edges: np.ndarray,
    P: np.ndarray,
    I_col: np.ndarray,
    W_col: np.ndarray,
    mask: np.ndarray,
    body_core: np.ndarray,
    orig_vid_map: np.ndarray,
    max_edge_m: float,
    ref_edge_m: float = 0.012,
):
    """구역 내부 엣지 + 구역 경계 교차 엣지의 원시 L1 및 길이 보정 L1(ref_edge_m 기준)을 함께 계측한다."""
    if len(edges) == 0:
        return None
    u_m, v_m = mask[edges[:, 0]], mask[edges[:, 1]]
    e_in = u_m & v_m
    e_cross = (u_m ^ v_m) & body_core[edges[:, 0]] & body_core[edges[:, 1]]
    e_all = e_in | e_cross
    le = edges[e_all]
    is_cross = e_cross[e_all]
    if len(le) == 0:
        return None
    elen = np.linalg.norm(P[le[:, 0]] - P[le[:, 1]], axis=1)
    ok = (elen > 1e-6) & (elen <= max_edge_m)
    le, elen, is_cross = le[ok], elen[ok], is_cross[ok]
    if len(le) < 5:
        return None
    l1_raw = compute_sparse_l1(I_col[le[:, 0]], W_col[le[:, 0]], I_col[le[:, 1]], W_col[le[:, 1]], already_collapsed=True)
    # 12mm 이하 고밀도 엣지는 그대로(scale=1.0), 긴 저폴리 엣지만 길이에 비례해 공정 정규화!
    len_scale = np.maximum(elen / max(ref_edge_m, 1e-6), 1.0)
    l1_norm = l1_raw / len_scale
    in_l1_n = l1_norm[~is_cross]
    cr_l1_n = l1_norm[is_cross]
    top_k = np.argsort(l1_norm)[::-1][:5]
    worst = [
        {
            "orig_v0": int(orig_vid_map[le[idx, 0]]),
            "orig_v1": int(orig_vid_map[le[idx, 1]]),
            "length_mm": round(float(elen[idx] * 1000.0), 3),
            "l1_norm": round(float(l1_norm[idx]), 4),
            "l1_raw": round(float(l1_raw[idx]), 4),
            "is_boundary": bool(is_cross[idx]),
        }
        for idx in top_k
    ]
    return {
        "evaluated_edges": int(len(le)),
        "internal_edges": int(len(in_l1_n)),
        "boundary_edges": int(len(cr_l1_n)),
        "ref_edge_mm": round(float(ref_edge_m * 1000.0), 2),
        "mean_l1": float(l1_norm.mean()),
        "p95_l1": float(np.percentile(l1_norm, 95)),
        "max_l1": float(l1_norm.max()),
        "gt_06_pct": float(np.mean(l1_norm > 0.6) * 100.0),
        "raw_mean_l1": float(l1_raw.mean()),
        "raw_p95_l1": float(np.percentile(l1_raw, 95)),
        "raw_max_l1": float(l1_raw.max()),
        "raw_gt_06_pct": float(np.mean(l1_raw > 0.6) * 100.0),
        "internal_gt_06_pct": float(np.mean(in_l1_n > 0.6) * 100.0) if len(in_l1_n) else None,
        "boundary_gt_06_pct": float(np.mean(cr_l1_n > 0.6) * 100.0) if len(cr_l1_n) else None,
        "worst_edges": worst,
    }


def _vcolor_block(sub: np.ndarray) -> dict[str, Any] | None:
    if len(sub) == 0:
        return None
    R, G, B, A = sub[:, 0], sub[:, 1], sub[:, 2], sub[:, 3]
    return {
        "verts": int(len(sub)),
        "R_mean": round(float(R.mean()), 2),
        "R_median": round(float(np.median(R)), 1),
        "G_127_128_pct": round(float(np.mean((G == 127) | (G == 128)) * 100.0), 2),
        "G_ge_250_pct": round(float(np.mean(G >= 250) * 100.0), 2),
        "B_gt_0_pct": round(float(np.mean(B > 0) * 100.0), 4),
        "B_bit5_pct": round(float(np.mean((B & 0x20) != 0) * 100.0), 4),
        "A_eq_0_pct": round(float(np.mean(A == 0) * 100.0), 2),
    }


def _eval_vcolor(col_sub: np.ndarray, th: dict[str, float], *, check_a_zero: bool) -> tuple[str, list[str], list[str], dict[str, Any]]:
    """전체 정점(all)과 활성 외곽선 정점(R>0) 각각에서 R/G/B/A 전 채널을 분리 집계한다."""
    R, G, B, A = col_sub[:, 0], col_sub[:, 1], col_sub[:, 2], col_sub[:, 3]
    r_act_mask = R > 0
    r_zero_pct = float(np.mean(R == 0) * 100.0)
    r_act_mean = float(R[r_act_mask].mean()) if np.any(r_act_mask) else None
    g_127_128 = float(np.mean((G == 127) | (G == 128)) * 100.0)
    g_ge250 = float(np.mean(G >= 250) * 100.0)
    b_gt0 = float(np.mean(B > 0) * 100.0)
    b_bit5 = float(np.mean((B & 0x20) != 0) * 100.0)
    a_eq0 = float(np.mean(A == 0) * 100.0)

    metrics = {
        "evaluated_verts": int(len(col_sub)),
        "active_r_gt0_verts": int(r_act_mask.sum()),
        "R_zero_pct": round(r_zero_pct, 2),
        "R_all_mean": round(float(R.mean()), 2),
        "R_active_mean": round(r_act_mean, 2) if r_act_mean is not None else None,
        "G_127_128_pct": round(g_127_128, 2),
        "B_gt_0_pct": round(b_gt0, 4),
        "B_bit5_pct": round(b_bit5, 4),
        "A_eq_0_pct": round(a_eq0, 2),
        "all": _vcolor_block(col_sub),
        "active_r_gt0": _vcolor_block(col_sub[r_act_mask]) if np.any(r_act_mask) else None,
    }
    fails, warns = [], []
    # B Bit 5 (0x20) 및 color_b_gt0_fail_pct 모두 명시 판정, 실제 b_bit5 수치 그대로 보고
    if b_bit5 > th["color_b_bit5_fail_pct"]:
        fails.append(f"BODY_COLOR_B_BIT5_SET (B_bit5={b_bit5:.2f}% > {th['color_b_bit5_fail_pct']}%, B>0={b_gt0:.2f}%)")
    elif b_gt0 > th["color_b_gt0_fail_pct"]:
        fails.append(f"BODY_COLOR_B_EXCESSIVE (B>0={b_gt0:.2f}% > {th['color_b_gt0_fail_pct']}%, B_bit5={b_bit5:.2f}%)")
    elif b_bit5 > th["color_b_bit5_warn_pct"]:
        warns.append(f"BODY_COLOR_B_BIT5_MINOR (B_bit5={b_bit5:.2f}%, B>0={b_gt0:.2f}%)")
    elif b_gt0 > th["color_b_gt0_warn_pct"]:
        warns.append(f"BODY_COLOR_B_NONZERO (B>0={b_gt0:.2f}%, B_bit5={b_bit5:.2f}%)")

    if g_ge250 > th["color_g_ge250_warn_pct"]:
        warns.append(f"HIGH_COLOR_G_GE250 ({g_ge250:.1f}%)")
    if g_127_128 < th["color_g_127_128_warn_pct"]:
        warns.append(f"LOW_COLOR_G_127_128 ({g_127_128:.1f}%)")
    if check_a_zero and a_eq0 < th["color_a_eq0_warn_pct"]:
        warns.append(f"NONZERO_COLOR_A ({100.0 - a_eq0:.1f}% != 0)")
    if r_act_mean is not None and r_act_mean > th["color_r_high_warn"]:
        warns.append(f"THICK_ACTIVE_COLOR_R (R_active_mean={r_act_mean:.1f})")
    status = STATUS_FAIL if fails else (STATUS_WARN if warns else STATUS_PASS)
    return status, fails, warns, metrics


def _eval_face_body_seam(
    face_pos_path: Path,
    face_blend_path: Path | None,
    face_palette_path: Path | None,
    profile: dict[str, Any],
    body_unit_used: float,
    body_P: np.ndarray,
    body_N: np.ndarray,
    body_I: np.ndarray,
    body_W: np.ndarray,
    body_palette: dict[int, str],
    neck_rim_mask: np.ndarray,
    *,
    body_tris: np.ndarray | None = None,
    ref_body_pos_path: Path | None = None,
    target_pos_path: Path | None = None,
    target_pos_sha256: str | None = None,
) -> dict[str, Any]:
    """Body 목 림 전체 정점을 기준으로 Face 버퍼와의 대응 커버리지·3D 간격·중간 귀 구멍·측면 Z 추락·노멀 각도·본 이름 웨이트 L1을 직접 측정한다."""
    if not face_pos_path.is_file():
        raise FileNotFoundError(f"--face-pos file does not exist: {face_pos_path}")
    ps, po, no = int(profile["position_stride"]), int(profile["position_offset"]), int(profile["normal_offset"])
    f_bytes = face_pos_path.read_bytes()
    if len(f_bytes) == 0 or len(f_bytes) % ps != 0:
        raise ValueError(f"--face-pos size {len(f_bytes)} not divisible by stride {ps}")
    nf = len(f_bytes) // ps
    fb = np.frombuffer(f_bytes, dtype=np.uint8).reshape(nf, ps)
    FP = np.ascontiguousarray(fb[:, po:po + 12]).view(np.float32).reshape(nf, 3).astype(np.float64)
    FN = np.ascontiguousarray(fb[:, no:no + 12]).view(np.float32).reshape(nf, 3).astype(np.float64)
    if not np.all(np.isfinite(FP)) or not np.all(np.isfinite(FN)):
        raise ValueError("Non-finite coordinates/normals in --face-pos.")
    unit_cfg = profile.get("unit_scale", "auto")
    if unit_cfg == "auto":
        f_unit = 0.01 if (np.ptp(FP[:, 2]) > 20.0 or np.ptp(FP[:, 1]) > 20.0) else float(body_unit_used)
    else:
        f_unit = float(unit_cfg)
    flip = np.asarray(profile["axis_flip"], dtype=np.float64)
    FP = FP * flip * f_unit
    FN = FN * flip
    FN = FN / np.maximum(np.linalg.norm(FN, axis=1, keepdims=True), 1e-12)

    # 선택적 순정 참조 Body Position.buf 로드 (--ref-body-pos)
    RP = None
    if ref_body_pos_path is not None:
        if not ref_body_pos_path.is_file():
            raise FileNotFoundError(f"--ref-body-pos file does not exist: {ref_body_pos_path}")
        r_bytes = ref_body_pos_path.read_bytes()
        if len(r_bytes) == 0 or len(r_bytes) % ps != 0:
            raise ValueError(f"--ref-body-pos size {len(r_bytes)} not divisible by stride {ps}")
        nr_b = len(r_bytes) // ps
        rb = np.frombuffer(r_bytes, dtype=np.uint8).reshape(nr_b, ps)
        RP = np.ascontiguousarray(rb[:, po:po + 12]).view(np.float32).reshape(nr_b, 3).astype(np.float64)
        if not np.all(np.isfinite(RP)):
            raise ValueError("Non-finite coordinates in --ref-body-pos.")
        r_unit = (0.01 if (np.ptp(RP[:, 2]) > 20.0 or np.ptp(RP[:, 1]) > 20.0) else float(body_unit_used)) if unit_cfg == "auto" else float(unit_cfg)
        RP = RP * flip * r_unit

    rim_idx = np.flatnonzero(neck_rim_mask)
    if len(rim_idx) < 5:
        return {
            "status": STATUS_FAIL,
            "summary": f"NO_BODY_NECK_RIM_FOR_FACE_WELD (only {len(rim_idx)} valid neck-connected rim verts in Body)",
            "metrics": {"body_rim_verts": int(len(rim_idx)), "matched_rim_verts": 0, "rim_coverage_pct": 0.0},
            "fails": [f"NO_BODY_NECK_RIM_FOR_FACE_WELD ({len(rim_idx)} < 5)"],
            "warns": [],
        }

    FW_raw = FW_norm = FI_raw = f_pal = None
    face_extra_fails: list[str] = []
    face_extra_warns: list[str] = []
    face_zero_mask: np.ndarray | None = None
    face_report_path: Path | None = None
    if face_blend_path is not None and face_palette_path is not None:
        bs, wo, io = int(profile["blend_stride"]), int(profile["weights_offset"]), int(profile["indices_offset"])
        if not face_blend_path.is_file():
            raise FileNotFoundError(f"--face-blend file does not exist: {face_blend_path}")
        fb_bytes = face_blend_path.read_bytes()
        if len(fb_bytes) != nf * bs:
            raise ValueError(f"--face-blend size {len(fb_bytes)} != {nf}*{bs}")
        fbb = np.frombuffer(fb_bytes, dtype=np.uint8).reshape(nf, bs)
        FW_raw = np.ascontiguousarray(fbb[:, wo:wo + 16]).view(np.float32).reshape(nf, 4).astype(np.float64)
        FI_raw = np.ascontiguousarray(fbb[:, io:io + 16]).view(np.uint32).reshape(nf, 4).astype(np.int64)
        f_pal, f_inv_pal, f_pal_meta = load_palette(face_palette_path)
        if f_pal_meta.get("_loaded_report_path"):
            face_report_path = Path(f_pal_meta["_loaded_report_path"])
        ft_sha = f_pal_meta.get("target_blend_sha256")
        if isinstance(ft_sha, str) and ft_sha.strip():
            actual_fb_sha = sha256_file(face_blend_path) or ""
            if ft_sha.strip().lower() != actual_fb_sha.lower():
                face_extra_fails.append(f"FACE_PALETTE_TARGET_BLEND_HASH_MISMATCH (palette={ft_sha.strip()[:12]} != face_blend={actual_fb_sha[:12]})")
        f_hyg = validate_raw_weights(FI_raw, FW_raw, f_pal, f_inv_pal, float(profile["thresholds"]["raw_weight_sum_tol"]))
        if f_hyg["fatal_invalid"]:
            raise ValueError(f"Invalid --face-blend weights: {f_hyg['fatal_reason']}")
        if f_hyg["unmapped_bone_slot_verts"] > 0:
            raise ValueError(f"Corrupt --face-blend (unmapped={f_hyg['unmapped_bone_slot_verts']}).")
        face_zero_mask = FW_raw.sum(axis=1) < 1e-6
        if f_hyg["sum_drift_verts"] > 0:
            face_extra_fails.append(f"FACE_BLEND_WEIGHT_SUM_DRIFT ({f_hyg['sum_drift_verts']} verts)")
        fws = FW_raw.sum(axis=1, keepdims=True)
        FW_norm = np.where(fws > 1e-12, FW_raw / np.maximum(fws, 1e-12), 0.0)

    BP = body_P[rim_idx]
    BN = body_N[rim_idx]
    BN = BN / np.maximum(np.linalg.norm(BN, axis=1, keepdims=True), 1e-12)

    n_rim = len(rim_idx)
    min_d = np.full(n_rim, np.inf, dtype=np.float64)
    min_fi = np.zeros(n_rim, dtype=np.int64)
    chunk = 512
    for s in range(0, n_rim, chunk):
        e = min(s + chunk, n_rim)
        d2 = np.sum((BP[s:e, None, :] - FP[None, :, :]) ** 2, axis=2)
        fi = np.argmin(d2, axis=1)
        min_fi[s:e] = fi
        min_d[s:e] = np.sqrt(d2[np.arange(e - s), fi])

    th = profile["thresholds"]
    rad_m = float(th["face_seam_match_radius_mm"]) / 1000.0
    facing_rad_m = float(th["face_seam_facing_radius_mm"]) / 1000.0
    y_fmax = float(FP[:, 1].max())
    facing_mask = ((min_d <= facing_rad_m) & (BP[:, 1] <= y_fmax + 0.001)) | (BP[:, 1] <= y_fmax)
    facing_cnt = int(facing_mask.sum())

    if facing_cnt < 5:
        gap_all_min = round(float(np.min(min_d) * 1000.0), 4)
        gap_all_med = round(float(np.median(min_d) * 1000.0), 4)
        msg_nf = f"NO_FACING_BODY_NECK_SEAM ({facing_cnt} < 5 facing open-boundary verts within {th['face_seam_facing_radius_mm']}mm; min_gap={gap_all_min}mm)"
        return {
            "status": STATUS_FAIL,
            "summary": msg_nf,
            "metrics": {
                "body_rim_verts": n_rim,
                "facing_rim_verts": facing_cnt,
                "matched_rim_verts": 0,
                "rim_coverage_pct": 0.0,
                "gap_min_mm": gap_all_min,
                "gap_median_mm": gap_all_med,
                "weight_l1_evaluated": False,
            },
            "fails": face_extra_fails + [msg_nf],
            "warns": face_extra_warns,
            "face_report_path": face_report_path,
        }

    fac_d = min_d[facing_mask]
    fac_fi = min_fi[facing_mask]
    fac_rim_idx = rim_idx[facing_mask]
    in_rad = fac_d <= rad_m
    matched_cnt = int(in_rad.sum())
    cov_pct = float(matched_cnt * 100.0 / facing_cnt)
    gaps_fac_mm = fac_d * 1000.0

    if face_zero_mask is not None and np.any(face_zero_mask):
        seam_zero_cnt = int(face_zero_mask[fac_fi].sum())
        total_zero_cnt = int(face_zero_mask.sum())
        if seam_zero_cnt > 0:
            raise ValueError(f"Corrupt --face-blend: {seam_zero_cnt} seam-matched Face vertices have zero weight sum.")
        face_extra_warns.append(f"FACE_BLEND_NONSEAM_ZERO_WEIGHT_ORPHANS ({total_zero_cnt} non-seam Face verts have zero weight)")

    cos_ang = np.clip(np.sum(BN[facing_mask] * FN[fac_fi], axis=1), -1.0, 1.0)
    norm_deg = np.degrees(np.arccos(cos_ang))

    matched_gaps_mm = gaps_fac_mm[in_rad]
    matched_gap_p95 = float(np.percentile(matched_gaps_mm, 95)) if matched_cnt >= 5 else float(np.percentile(gaps_fac_mm, 95))
    facing_gap_med = float(np.median(gaps_fac_mm))
    facing_gap_p95 = float(np.percentile(gaps_fac_mm, 95))
    eff_gap_eval_mm = max(matched_gap_p95, facing_gap_med)

    # 1) 귀 벽 중간 구멍 검출 (Opus P0-1 잔존 해소: 1D 열린 경계 루프에서 양 끝이 매칭되고 한쪽 면 |X|>20mm 에만 있는 미일치 구간 최대 거리!)
    mid_ear_gap_max_mm = 0.0
    if body_tris is not None and len(body_tris) > 0:
        # 0.1mm 위치-용접 공간에서 림 정점들의 1D 열린 경계 엣지 구축
        all_pkeys = np.round(body_P * 10000.0).astype(np.int64)
        _, all_pid = np.unique(all_pkeys, axis=0, return_inverse=True)
        rim_pids = all_pid[rim_idx]
        uniq_rpids, rim_inv = np.unique(rim_pids, return_inverse=True)
        m_rp = len(uniq_rpids)
        rpid_to_local = {int(gp): li for li, gp in enumerate(uniq_rpids)}
        # 위치 노드별 대표 최소 거리·좌표
        u_dist_m = np.full(m_rp, np.inf, dtype=np.float64)
        np.minimum.at(u_dist_m, rim_inv, min_d)
        u_matched = u_dist_m <= rad_m
        u_x = np.zeros(m_rp, dtype=np.float64)
        u_cnt = np.bincount(rim_inv, minlength=m_rp).astype(np.float64)
        np.add.at(u_x, rim_inv, BP[:, 0])
        u_x /= np.maximum(u_cnt, 1.0)

        pF = all_pid[body_tris]
        ok_t = (pF[:, 0] != pF[:, 1]) & (pF[:, 1] != pF[:, 2]) & (pF[:, 0] != pF[:, 2])
        pF = np.unique(np.sort(pF[ok_t], axis=1), axis=0)
        if len(pF) > 0:
            pe = np.sort(np.vstack([pF[:, [0, 1]], pF[:, [1, 2]], pF[:, [2, 0]]]), axis=1)
            ue_all, ec_all = np.unique(pe, axis=0, return_counts=True)
            be_open = ue_all[ec_all == 1]
            r_adj: list[list[int]] = [[] for _ in range(m_rp)]
            for u_g, v_g in be_open:
                lu = rpid_to_local.get(int(u_g))
                lv = rpid_to_local.get(int(v_g))
                if lu is not None and lv is not None and lu != lv:
                    r_adj[lu].append(lv)
                    r_adj[lv].append(lu)
            vis_u = np.zeros(m_rp, dtype=bool)
            for s_u in range(m_rp):
                if u_matched[s_u] or vis_u[s_u]:
                    continue
                seg: list[int] = []
                q_u: deque[int] = deque([s_u])
                vis_u[s_u] = True
                while q_u:
                    cur = q_u.popleft()
                    seg.append(cur)
                    for nb in r_adj[cur]:
                        if (not u_matched[nb]) and (not vis_u[nb]):
                            vis_u[nb] = True
                            q_u.append(nb)
                # 양 끝이 매칭된 정점에 닿고(>=2개 매칭 이웃), 구간 전체가 한쪽 측면(|x|>20mm, 동일 부호)에만 존재하면 귀 벽 중간 구멍!
                m_nbrs = {nb for u in seg for nb in r_adj[u] if u_matched[nb]}
                if len(m_nbrs) >= 2:
                    xs_seg = u_x[seg]
                    all_left = bool(np.all(xs_seg > 0.020))
                    all_right = bool(np.all(xs_seg < -0.020))
                    if all_left or all_right:
                        seg_gap_mm = float(np.max(u_dist_m[seg]) * 1000.0)
                        if seg_gap_mm > mid_ear_gap_max_mm:
                            mid_ear_gap_max_mm = seg_gap_mm

    # 2) 좌/우 각각 후방 Y 간격 & 측면 수직 Z 추락 (Astra P0-1/P0-4 + Opus 조건 1 완벽 통합!)
    mp_matched = BP[facing_mask][in_rad]
    near_fp_all = FP[min_fi]
    dx_abs_mm = np.abs(BP[:, 0] - near_fp_all[:, 0]) * 1000.0
    # +Y 평행 이탈 판별:
    # (1) 3D 최근접 Face 정점(min_fi) 기준 XZ 오차(<=2mm)는 z_drop>15mm 평행 이탈에 사용 (공식 16종·원작 15종 0/31 오탐 0건!)
    # (2) Face 후방 귀 벽(FP.y >= y_fmax - 20mm) 기준 정밀 XZ 일치(<=0.5mm)는 단일 최상단 정점 +Y 12~50mm 평행 이탈까지 100% 포착!
    dxz_minfi_mm = np.sqrt((BP[:, 0] - near_fp_all[:, 0]) ** 2 + (BP[:, 2] - near_fp_all[:, 2]) ** 2) * 1000.0
    rear_fp_m = FP[:, 1] >= (y_fmax - 0.020)
    FP_rear = FP[rear_fp_m] if np.any(rear_fp_m) else FP
    dxz_rear_mm = np.full(n_rim, np.inf, dtype=np.float64)
    for s in range(0, n_rim, chunk):
        e = min(s + chunk, n_rim)
        dy_m = BP[s:e, None, 1] - FP_rear[None, :, 1]
        in_par_band = (dy_m > 0.002) & (dy_m <= 0.080)
        d2_xz = (BP[s:e, None, 0] - FP_rear[None, :, 0]) ** 2 + (BP[s:e, None, 2] - FP_rear[None, :, 2]) ** 2
        d2_xz = np.where(in_par_band, d2_xz, np.inf)
        dxz_rear_mm[s:e] = np.sqrt(d2_xz.min(axis=1)) * 1000.0
    rear_gap_l_mm: float | None = None
    rear_gap_r_mm: float | None = None
    rear_zdrop_l_mm: float | None = None
    rear_zdrop_r_mm: float | None = None
    rear_zdrop_par_max_mm: float = 0.0
    rear_par_dist_max_mm: float = 0.0
    rear_beh_cnt_l: int = 0
    rear_beh_cnt_r: int = 0
    one_sided_missing: list[str] = []

    for side_key, sf_strict, sb_strict, sf, sb, sm in (
        ("L", FP[:, 0] > 0.005, BP[:, 0] > 0.005, FP[:, 0] >= -0.005, BP[:, 0] >= -0.005, mp_matched[:, 0] >= -0.005),
        ("R", FP[:, 0] < -0.005, BP[:, 0] < -0.005, FP[:, 0] <= 0.005, BP[:, 0] <= 0.005, mp_matched[:, 0] <= 0.005),
    ):
        # Astra P0-1: 중앙선(±5mm) 정점이 단측 Face 누락을 은폐하지 못하도록 독립 측면(|x|>5mm) 표본으로 존재 여부 판정!
        if int(sf_strict.sum()) == 0:
            if int(sb_strict.sum()) > 0:
                one_sided_missing.append(side_key)
            continue
        fps = FP[sf]
        bps = BP[sb]
        mps = mp_matched[sm]
        yfs = float(fps[:, 1].max())
        zfs = float(fps[:, 2].max())
        if len(mps) == 0:
            ry_v, zd_v, zd_par_v, par_d_v, nb_v = 999.0, 999.0, 999.0, 999.0, int(len(bps))
        else:
            ry_v = float((yfs - float(mps[:, 1].max())) * 1000.0)
            mp_zmax = float(mps[:, 2].max())
            beh_m = (
                (bps[:, 1] > yfs)
                & (bps[:, 1] <= yfs + 0.080)
                & (bps[:, 2] > mp_zmax + 0.005)
                & (bps[:, 2] <= zfs + 0.005)
                & (dx_abs_mm[sb] <= 12.0)
            )
            nb_v = int(beh_m.sum())
            # Astra P0-3: 표본 수(<4)를 이유로 실측 Z 추락 값을 절대 0.0으로 덮어쓰지 않고 있는 그대로 보고!
            zd_v = float((float(bps[beh_m, 2].max()) - mp_zmax) * 1000.0) if nb_v >= 1 else 0.0
            # Face 귀 벽과 XZ 평면 2mm 이내 평행 이동(+Y 순수 밀림) 정점은 공식 16종·원작 15종 CLEAN에서 0/31(0건)이며,
            # 단일 최상단 정점 +Y 12/20mm 이탈(z_drop=10mm<=15mm)까지 par_dist_max_mm > 8mm로 즉시 FAIL 차단! (Astra P0-4)
            beh_par_m = beh_m & ((dxz_minfi_mm[sb] <= 2.0) | (dxz_rear_mm[sb] <= 0.5))
            zd_par_v = float((float(bps[beh_par_m, 2].max()) - mp_zmax) * 1000.0) if int(beh_par_m.sum()) >= 1 else 0.0
            par_d_v = float(np.max(min_d[sb][beh_par_m]) * 1000.0) if int(beh_par_m.sum()) >= 1 else 0.0
        rear_zdrop_par_max_mm = max(rear_zdrop_par_max_mm, zd_par_v)
        rear_par_dist_max_mm = max(rear_par_dist_max_mm, par_d_v)
        if side_key == "L":
            rear_gap_l_mm, rear_zdrop_l_mm, rear_beh_cnt_l = ry_v, zd_v, nb_v
        else:
            rear_gap_r_mm, rear_zdrop_r_mm, rear_beh_cnt_r = ry_v, zd_v, nb_v

    rear_gap_max_mm = max([v for v in (rear_gap_l_mm, rear_gap_r_mm) if v is not None], default=0.0)
    rear_zdrop_max_mm = max([v for v in (rear_zdrop_l_mm, rear_zdrop_r_mm) if v is not None], default=0.0)

    # 3) 선택적 순정 Body 기준점 대조 (--ref-body-pos: Opus #1/#2 + Astra P0-2/P0-3 통합!)
    ref_eval_ok = False
    ref_metrics: dict[str, Any] = {}
    ref_fails: list[str] = []
    if RP is not None and ref_body_pos_path is not None:
        # Opus #2: 검사 대상(--pos) 자기 자신을 --ref-body-pos로 넣은 경우 승격 원천 차단!
        ref_is_self = False
        if target_pos_path is not None:
            try:
                if ref_body_pos_path.resolve() == target_pos_path.resolve() or os.path.samefile(ref_body_pos_path, target_pos_path):
                    ref_is_self = True
            except OSError:
                pass
        if (not ref_is_self) and target_pos_sha256:
            ref_sha = sha256_file(ref_body_pos_path)
            if ref_sha and ref_sha.lower() == target_pos_sha256.lower():
                ref_is_self = True
        if ref_is_self:
            ref_metrics = {"ref_seam_valid": False, "ref_equals_target": True}
            face_extra_warns.append("FACE_SEAM_REF_EQUALS_TARGET (--ref-body-pos matches target --pos; cannot disambiguate against itself)")
        else:
            d_r2f = np.full(len(RP), np.inf, dtype=np.float64)
            for s in range(0, len(RP), 512):
                e = min(s + 512, len(RP))
                d_r2f[s:e] = np.sqrt(np.sum((RP[s:e, None, :] - FP[None, :, :]) ** 2, axis=2).min(axis=1))
            ref_seam_pts = RP[d_r2f <= rad_m]
            # Astra P0-2: 중복 제거(0.1mm)를 먼저 수행한 뒤 고유점 >= 5개 AND 양측(|x|>5mm) 분포 검증!
            if len(ref_seam_pts) > 0:
                _, u_ri = np.unique(np.round(ref_seam_pts * 10000.0).astype(np.int64), axis=0, return_index=True)
                rs_pts = ref_seam_pts[u_ri]
            else:
                rs_pts = ref_seam_pts
            has_ref_l = bool(len(rs_pts) > 0 and np.any(rs_pts[:, 0] > 0.005))
            has_ref_r = bool(len(rs_pts) > 0 and np.any(rs_pts[:, 0] < -0.005))
            if len(rs_pts) < 5 or not (has_ref_l and has_ref_r):
                ref_metrics = {
                    "ref_seam_unique_verts": int(len(rs_pts)),
                    "ref_seam_bilateral": bool(has_ref_l and has_ref_r),
                    "ref_seam_valid": False,
                }
                face_extra_warns.append(
                    f"FACE_SEAM_REF_INSUFFICIENT_UNIQUE_POINTS (unique={len(rs_pts)}, bilateral={has_ref_l and has_ref_r}; requires >=5 bilateral unique seam points)"
                )
            else:
                # Astra P0-3: IB 미참조 고아 정점으로 결함을 은폐하지 못하도록 연결성이 입증된 목 후보 림(BP)에만 최근접 검색!
                d_rs2b = np.full(len(rs_pts), np.inf, dtype=np.float64)
                for s in range(0, len(rs_pts), 256):
                    e = min(s + 256, len(rs_pts))
                    d2 = np.sum((rs_pts[s:e, None, :] - BP[None, :, :]) ** 2, axis=2).min(axis=1)
                    d_rs2b[s:e] = np.sqrt(d2)
                ref_cov_pct = float(np.mean(d_rs2b <= rad_m) * 100.0)
                ref_p95_mm = float(np.percentile(d_rs2b * 1000.0, 95))
                ref_metrics = {
                    "ref_seam_unique_verts": int(len(rs_pts)),
                    "ref_seam_bilateral": True,
                    "ref_seam_valid": True,
                    "ref_seam_coverage_pct": round(ref_cov_pct, 2),
                    "ref_seam_gap_p95_mm": round(ref_p95_mm, 4),
                }
                if ref_cov_pct < 80.0 or ref_p95_mm > 3.0:
                    # Opus #1: 높은 뒤통수 벽 대조(rear_zdrop > fail_mm)일 때 불일치면 확실한 FAIL;
                    # 일반 통과 상태에서 이마/관자놀이 등 목 림 밖 접촉점 차이(Jane/Trigger/Miyabi/Yanagi)는 WARN으로 분리!
                    if rear_zdrop_max_mm > th["face_seam_rear_z_drop_fail_mm"]:
                        ref_fails.append(f"FACE_SEAM_REF_BODY_MISMATCH (ref_cov={ref_cov_pct:.2f}%, ref_p95={ref_p95_mm:.4f}mm)")
                    else:
                        face_extra_warns.append(
                            f"FACE_SEAM_REF_BODY_OUTSIDE_RIM_DIFF (ref_cov={ref_cov_pct:.2f}%, ref_p95={ref_p95_mm:.4f}mm; non-neck Face contacts differ from official Body)"
                        )
                else:
                    ref_eval_ok = True

    met: dict[str, Any] = {
        "body_rim_verts": n_rim,
        "facing_rim_verts": facing_cnt,
        "matched_rim_verts": matched_cnt,
        "rim_coverage_pct": round(cov_pct, 2),
        "gap_median_mm": round(facing_gap_med, 4),
        "gap_p95_mm": round(matched_gap_p95, 4),
        "facing_gap_p95_mm": round(facing_gap_p95, 4),
        "gap_max_mm": round(float(np.max(gaps_fac_mm)), 4),
        "mid_ear_gap_max_mm": round(mid_ear_gap_max_mm, 4),
        "rear_ear_gap_l_mm": round(rear_gap_l_mm, 4) if rear_gap_l_mm is not None else None,
        "rear_ear_gap_r_mm": round(rear_gap_r_mm, 4) if rear_gap_r_mm is not None else None,
        "rear_ear_z_drop_l_mm": round(rear_zdrop_l_mm, 2) if rear_zdrop_l_mm is not None else None,
        "rear_ear_z_drop_r_mm": round(rear_zdrop_r_mm, 2) if rear_zdrop_r_mm is not None else None,
        "rear_ear_z_drop_parallel_max_mm": round(rear_zdrop_par_max_mm, 2),
        "rear_ear_parallel_dist_max_mm": round(rear_par_dist_max_mm, 4),
        "rear_ear_behind_verts_l": rear_beh_cnt_l,
        "rear_ear_behind_verts_r": rear_beh_cnt_r,
        "normal_angle_median_deg": round(float(np.median(norm_deg)), 2),
        "normal_angle_p95_deg": round(float(np.percentile(norm_deg, 95)), 2),
        "weight_l1_evaluated": False,
        **ref_metrics,
    }

    fails, warns, inconcs = list(face_extra_fails) + ref_fails, list(face_extra_warns), []
    if cov_pct < th["face_seam_cov_fail_pct"]:
        fails.append(f"FACE_SEAM_PARTIAL_COVERAGE ({matched_cnt}/{facing_cnt}={cov_pct:.2f}% < {th['face_seam_cov_fail_pct']}% within {th['face_seam_match_radius_mm']}mm)")
    elif cov_pct < th["face_seam_cov_warn_pct"]:
        warns.append(f"FACE_SEAM_COVERAGE_BELOW_IDEAL ({matched_cnt}/{facing_cnt}={cov_pct:.2f}% < {th['face_seam_cov_warn_pct']}%)")
    if mid_ear_gap_max_mm > th["face_seam_mid_ear_gap_fail_mm"]:
        fails.append(f"FACE_SEAM_MID_EAR_GAP_FAIL (mid_ear_gap={mid_ear_gap_max_mm:.4f}mm > {th['face_seam_mid_ear_gap_fail_mm']}mm)")
    if rear_gap_max_mm > th["face_seam_rear_gap_fail_mm"]:
        fails.append(
            f"FACE_SEAM_REAR_EAR_GAP_FAIL (L={met['rear_ear_gap_l_mm']}mm, R={met['rear_ear_gap_r_mm']}mm > {th['face_seam_rear_gap_fail_mm']}mm; "
            f"if full IB merges overlapping toggle draws, specify the neck draw with --draw-range)"
        )
    if (rear_zdrop_par_max_mm > th["face_seam_rear_z_drop_fail_mm"]) or (rear_par_dist_max_mm > th["face_seam_mid_ear_gap_fail_mm"]):
        fails.append(
            f"FACE_SEAM_REAR_EAR_Z_DROP_FAIL (parallel_z_drop={rear_zdrop_par_max_mm:.2f}mm, parallel_dist={rear_par_dist_max_mm:.4f}mm, "
            f"L={met['rear_ear_z_drop_l_mm']}mm/{rear_beh_cnt_l}v, R={met['rear_ear_z_drop_r_mm']}mm/{rear_beh_cnt_r}v)"
        )
    elif (rear_zdrop_max_mm > th["face_seam_rear_z_drop_fail_mm"]) and (not ref_eval_ok):
        inconcs.append(
            f"FACE_SEAM_REAR_WALL_AMBIGUOUS (L={met['rear_ear_z_drop_l_mm']}mm/{rear_beh_cnt_l}v, "
            f"R={met['rear_ear_z_drop_r_mm']}mm/{rear_beh_cnt_r}v > {th['face_seam_rear_z_drop_fail_mm']}mm; "
            f"tall rear neck wall or diagonal ear gap -- pass --ref-body-pos to disambiguate against official Body)"
        )
    if one_sided_missing:
        inconcs.append(f"FACE_SEAM_ONE_SIDED_FACE_INCOMPLETE (missing independent lateral Face verts |x|>5mm on side={','.join(one_sided_missing)} where Body rim exists)")
    if facing_gap_p95 > th["face_seam_facing_p95_fail_mm"]:
        fails.append(f"FACE_SEAM_SEVERE_PARTIAL_GAP (facing_p95={facing_gap_p95:.4f}mm > {th['face_seam_facing_p95_fail_mm']}mm)")
    if eff_gap_eval_mm > th["face_seam_gap_fail_mm"]:
        fails.append(f"FACE_SEAM_GAP_FAIL (matched_p95={matched_gap_p95:.4f}mm, med={facing_gap_med:.4f}mm > {th['face_seam_gap_fail_mm']}mm)")
    elif eff_gap_eval_mm > th["face_seam_gap_warn_mm"]:
        warns.append(f"FACE_SEAM_GAP_WARN (matched_p95={matched_gap_p95:.4f}mm, med={facing_gap_med:.4f}mm > {th['face_seam_gap_warn_mm']}mm)")

    if float(np.percentile(norm_deg, 95)) > 90.0:
        fails.append(f"FACE_SEAM_NORMAL_FLIP (p95={met['normal_angle_p95_deg']}deg > 90deg)")
    elif float(np.percentile(norm_deg, 95)) > 45.0:
        warns.append(f"FACE_SEAM_NORMAL_DISCONTINUITY (p95={met['normal_angle_p95_deg']}deg > 45deg)")

    if FW_norm is not None and FI_raw is not None and f_pal is not None:
        l1_list = []
        for local_i, bi_idx in enumerate(fac_rim_idx):
            fi_idx = int(fac_fi[local_i])
            fd: dict[str, float] = {}
            bd: dict[str, float] = {}
            for k in range(4):
                if FW_norm[fi_idx, k] > 1e-6:
                    bn = f_pal.get(int(FI_raw[fi_idx, k]), f"__UNMAPPED_F_{int(FI_raw[fi_idx, k])}").strip().lower()
                    fd[bn] = fd.get(bn, 0.0) + float(FW_norm[fi_idx, k])
            for k in range(4):
                if body_W[bi_idx, k] > 1e-6 and body_I[bi_idx, k] >= 0:
                    bn = body_palette.get(int(body_I[bi_idx, k]), f"__UNMAPPED_B_{int(body_I[bi_idx, k])}").strip().lower()
                    bd[bn] = bd.get(bn, 0.0) + float(body_W[bi_idx, k])
            keys = set(fd.keys()) | set(bd.keys())
            l1_list.append(sum(abs(fd.get(k, 0.0) - bd.get(k, 0.0)) for k in keys))
        l1_arr = np.asarray(l1_list, dtype=np.float64)
        met["weight_l1_evaluated"] = True
        met["seam_weight_l1_mean"] = round(float(l1_arr.mean()), 5)
        met["seam_weight_l1_max"] = round(float(l1_arr.max()), 5)
        if float(l1_arr.mean()) > th["face_seam_l1_fail"]:
            fails.append(f"FACE_SEAM_WEIGHT_L1_FAIL (mean={met['seam_weight_l1_mean']})")
        elif float(l1_arr.mean()) > th["face_seam_l1_warn"]:
            warns.append(f"FACE_SEAM_WEIGHT_L1_WARN (mean={met['seam_weight_l1_mean']})")

    st = STATUS_FAIL if fails else (STATUS_INCONCLUSIVE if inconcs else (STATUS_WARN if warns else STATUS_PASS))
    summary = "; ".join(fails + inconcs + warns) if (fails or inconcs or warns) else (
        f"Direct Face<->Body seam welded ({matched_cnt}/{facing_cnt}={cov_pct:.1f}% of {n_rim} rim, gap_p95={met['gap_p95_mm']}mm, normal_p95={met['normal_angle_p95_deg']}deg)."
    )
    return {"status": st, "summary": summary, "metrics": met, "fails": fails, "warns": inconcs + warns, "face_report_path": face_report_path}


# =============================================================================
# 6. 메인 전신 읽기 전용 감사 엔진
# =============================================================================

def audit_full_body(
    pos_path: str | Path,
    blend_path: str | Path,
    palette_path: str | Path,
    *,
    scope: str = "full",
    tex_path: str | Path | None = None,
    ib_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    tex_stride: int | None = None,
    ib_format: str | None = None,
    draw_range: dict[str, Any] | None = None,
    face_pos_path: str | Path | None = None,
    face_blend_path: str | Path | None = None,
    face_palette_path: str | Path | None = None,
    ref_body_pos_path: str | Path | None = None,
    strict_zero_tier1: bool = False,
) -> dict[str, Any]:
    if scope not in VALID_SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    p_pos, p_blend, p_pal = Path(pos_path), Path(blend_path), Path(palette_path)
    p_tex = Path(tex_path) if tex_path else None
    p_ib = Path(ib_path) if ib_path else None
    p_prof = Path(profile_path) if profile_path else None
    p_fpos = Path(face_pos_path) if face_pos_path else None
    p_fbl = Path(face_blend_path) if face_blend_path else None
    p_fpal = Path(face_palette_path) if face_palette_path else None
    p_ref_bpos = Path(ref_body_pos_path) if ref_body_pos_path else None

    input_hashes = {
        "pos_sha256": sha256_file(p_pos), "blend_sha256": sha256_file(p_blend),
        "palette_sha256": sha256_file(p_pal), "palette_report_sha256": None,
        "tex_sha256": sha256_file(p_tex),
        "ib_sha256": sha256_file(p_ib), "profile_sha256": sha256_file(p_prof),
        "face_pos_sha256": sha256_file(p_fpos),
        "face_blend_sha256": sha256_file(p_fbl),
        "face_palette_sha256": sha256_file(p_fpal),
        "face_palette_report_sha256": None,
        "ref_body_pos_sha256": sha256_file(p_ref_bpos),
    }
    auto_read_inputs: list[str] = []
    b_sib = p_pal.parent / "dump_map_report.json"
    if b_sib.is_file():
        input_hashes["palette_report_sha256"] = sha256_file(b_sib)
        auto_read_inputs.append(str(b_sib))
    if p_fpal is not None:
        f_sib = p_fpal.parent / "dump_map_report.json"
        if f_sib.is_file():
            input_hashes["face_palette_report_sha256"] = sha256_file(f_sib)
            auto_read_inputs.append(str(f_sib))

    if p_tex is None and tex_stride is not None:
        return _make_invalid_report("--tex-stride requires --tex.", input_hashes, scope, auto_read_inputs=auto_read_inputs)
    if (p_fbl is not None) != (p_fpal is not None):
        return _make_invalid_report("--face-blend and --face-palette must be supplied together.", input_hashes, scope, auto_read_inputs=auto_read_inputs)
    if (p_fbl is not None or p_fpal is not None) and p_fpos is None:
        return _make_invalid_report("--face-blend/--face-palette require --face-pos.", input_hashes, scope, auto_read_inputs=auto_read_inputs)
    if p_ref_bpos is not None and p_fpos is None:
        return _make_invalid_report("--ref-body-pos requires --face-pos.", input_hashes, scope, auto_read_inputs=auto_read_inputs)
    if (p_fpos is not None or p_fbl is not None or p_fpal is not None or p_ref_bpos is not None) and scope not in ("full", "neck"):
        return _make_invalid_report(f"--face-*/--ref-body-pos options cannot be used with --scope {scope} (use --scope full or --scope neck).", input_hashes, scope, auto_read_inputs=auto_read_inputs)

    try:
        profile = load_profile(p_prof, ib_format_override=ib_format, draw_range_override=draw_range)
        palette, invalid_pal, pal_meta = load_palette(p_pal)
        loaded_rep_p = pal_meta.pop("_loaded_report_path", None)
        if loaded_rep_p:
            if loaded_rep_p not in auto_read_inputs:
                auto_read_inputs.append(loaded_rep_p)
            input_hashes["palette_report_sha256"] = sha256_file(Path(loaded_rep_p))
        # Face/Ref 옵션이 제공된 경우, IB 유무나 목 림 존재 분기와 무관하게 원시 버퍼(NaN/음수/미매핑) 및 팔레트 형식을 선행 검증! (Sol #1)
        ps_cfg = int(profile["position_stride"])
        po_cfg, no_cfg = int(profile["position_offset"]), int(profile["normal_offset"])
        bs_cfg = int(profile["blend_stride"])
        wo_cfg, io_cfg = int(profile["weights_offset"]), int(profile["indices_offset"])
        nf_pre = 0
        if p_fpos is not None:
            if not p_fpos.is_file():
                raise FileNotFoundError(f"--face-pos file does not exist: {p_fpos}")
            fpos_bytes = p_fpos.read_bytes()
            if len(fpos_bytes) == 0 or len(fpos_bytes) % ps_cfg != 0:
                raise ValueError(f"--face-pos size {len(fpos_bytes)} not divisible by stride {ps_cfg}")
            nf_pre = len(fpos_bytes) // ps_cfg
            fb_pre = np.frombuffer(fpos_bytes, dtype=np.uint8).reshape(nf_pre, ps_cfg)
            fp_pre = np.ascontiguousarray(fb_pre[:, po_cfg:po_cfg + 12]).view(np.float32).reshape(nf_pre, 3)
            fn_pre = np.ascontiguousarray(fb_pre[:, no_cfg:no_cfg + 12]).view(np.float32).reshape(nf_pre, 3)
            if not np.all(np.isfinite(fp_pre)) or not np.all(np.isfinite(fn_pre)):
                raise ValueError("Non-finite coordinates/normals in --face-pos.")
        if p_ref_bpos is not None:
            if not p_ref_bpos.is_file():
                raise FileNotFoundError(f"--ref-body-pos file does not exist: {p_ref_bpos}")
            rb_bytes = p_ref_bpos.read_bytes()
            if len(rb_bytes) == 0 or len(rb_bytes) % ps_cfg != 0:
                raise ValueError(f"--ref-body-pos size {len(rb_bytes)} not divisible by stride {ps_cfg}")
            nr_pre = len(rb_bytes) // ps_cfg
            rb_arr = np.frombuffer(rb_bytes, dtype=np.uint8).reshape(nr_pre, ps_cfg)
            rp_pre = np.ascontiguousarray(rb_arr[:, po_cfg:po_cfg + 12]).view(np.float32).reshape(nr_pre, 3)
            if not np.all(np.isfinite(rp_pre)):
                raise ValueError("Non-finite coordinates in --ref-body-pos.")
        if p_fpal is not None and p_fbl is not None:
            f_pal_pre, f_inv_pre, f_pal_pre_meta = load_palette(p_fpal)
            f_rep_pre = f_pal_pre_meta.pop("_loaded_report_path", None)
            if f_rep_pre and f_rep_pre not in auto_read_inputs:
                auto_read_inputs.append(f_rep_pre)
                input_hashes["face_palette_report_sha256"] = sha256_file(Path(f_rep_pre))
            if not p_fbl.is_file():
                raise FileNotFoundError(f"--face-blend file does not exist: {p_fbl}")
            fbl_bytes = p_fbl.read_bytes()
            if len(fbl_bytes) != nf_pre * bs_cfg:
                raise ValueError(f"--face-blend size {len(fbl_bytes)} != {nf_pre}*{bs_cfg}")
            fbb_pre = np.frombuffer(fbl_bytes, dtype=np.uint8).reshape(nf_pre, bs_cfg)
            fw_pre = np.ascontiguousarray(fbb_pre[:, wo_cfg:wo_cfg + 16]).view(np.float32).reshape(nf_pre, 4).astype(np.float64)
            fi_pre = np.ascontiguousarray(fbb_pre[:, io_cfg:io_cfg + 16]).view(np.uint32).reshape(nf_pre, 4).astype(np.int64)
            f_hyg_pre = validate_raw_weights(fi_pre, fw_pre, f_pal_pre, f_inv_pre, float(profile["thresholds"]["raw_weight_sum_tol"]))
            if f_hyg_pre["fatal_invalid"]:
                raise ValueError(f"Invalid --face-blend weights: {f_hyg_pre['fatal_reason']}")
            if f_hyg_pre["unmapped_bone_slot_verts"] > 0:
                raise ValueError(f"Corrupt --face-blend (unmapped={f_hyg_pre['unmapped_bone_slot_verts']}).")
        prep = _prepare_eval_buffers(p_pos, p_blend, profile, ib_path=p_ib, tex_path=p_tex, tex_stride=tex_stride)
    except Exception as exc:
        return _make_invalid_report(str(exc), input_hashes, scope, auto_read_inputs=auto_read_inputs)

    th = profile["thresholds"]
    raw_hyg = validate_raw_weights(
        prep["I_raw"], prep["W_raw"], palette, invalid_pal,
        float(th["raw_weight_sum_tol"]), ib_ref_mask=prep["ib_ref_mask"],
    )
    if raw_hyg["fatal_invalid"]:
        return _make_invalid_report(str(raw_hyg["fatal_reason"]), input_hashes, scope, auto_read_inputs=auto_read_inputs)

    P, N, edges, tris, col_arr = prep["P"], prep["N"], prep["edges"], prep["tris"], prep["col"]
    orig_vid_map = prep["orig_vid_map"]
    n_verts = prep["n_eval"]
    W_raw = prep["W_raw"]
    w_sum = W_raw.sum(axis=1, keepdims=True)
    W_norm = np.where(w_sum > 1e-12, W_raw / np.maximum(w_sum, 1e-12), 0.0)
    I_col, W_col = collapse_duplicate_bones(prep["I_raw"], W_norm)

    rig_gen, rig_ev = detect_rig_generation(palette)
    I_cats, I_sides = map_active_bones_compressed(I_col, palette)
    nonbody_w = np.where(np.isin(I_cats, ["Cloth_Physics", "Hair_Physics", "Pet_Or_Weapon"]), W_col, 0.0).sum(axis=1)
    body_core = nonbody_w < 0.25

    fb = estimate_fullbody_zones(P, W_col, I_col, I_cats, edges, tris, body_core, rig_gen)
    ref_edge_m = float(th["edge_l1_ref_length_mm"]) / 1000.0
    pal_cats = {classify_bone(v) for v in palette.values()}

    checks: dict[str, dict[str, Any]] = {}
    skipped: list[dict[str, str]] = []
    issues: list[str] = []
    warnings: list[str] = []

    def skip_ck(name: str, st: str, reason: str, metrics: dict[str, Any] | None = None, *, optional: bool = False):
        checks[name] = {"status": st, "summary": reason, "metrics": metrics or {}, "optional": optional}
        skipped.append({"check": name, "status": st, "reason": reason, "optional": str(optional).lower()})

    # 0-A. Raw weight hygiene (IB 참조 vs 미참조 0-가중치 분리)
    hi, hw = [], []
    if raw_hyg["unmapped_bone_slot_verts"] > 0:
        hi.append(f"UNMAPPED_BONE_ID ({raw_hyg['unmapped_bone_slot_verts']} verts)")
    if raw_hyg["zero_sum_verts"] > 0:
        hi.append(f"ZERO_SUM_WEIGHT ({raw_hyg['zero_sum_verts']} verts)")
    if raw_hyg["sum_drift_verts"] > 0:
        hi.append(f"WEIGHT_SUM_DRIFT ({raw_hyg['sum_drift_verts']} verts)")
    if raw_hyg["unreferenced_zero_sum_verts"] > 0:
        hw.append(f"UNREFERENCED_ZERO_SUM_WEIGHT ({raw_hyg['unreferenced_zero_sum_verts']} orphan verts not in IB)")
    if raw_hyg["duplicate_bone_slot_verts"] > 0:
        hw.append(f"DUPLICATE_BONE_SLOTS ({raw_hyg['duplicate_bone_slot_verts']} verts)")
    issues.extend(hi); warnings.extend(hw)
    checks["raw_weight_hygiene"] = {
        "status": STATUS_FAIL if hi else (STATUS_WARN if hw else STATUS_PASS),
        "summary": "; ".join(hi + hw) if (hi or hw) else "Raw weights clean.",
        "metrics": {k: v for k, v in raw_hyg.items() if k not in ("fatal_invalid", "fatal_reason")},
    }

    # 0-B. Palette target-buffer binding & spatial consistency check
    t_sha = pal_meta.get("target_blend_sha256")
    if isinstance(t_sha, str) and t_sha.strip():
        if t_sha.strip().lower() == (input_hashes.get("blend_sha256") or "").lower():
            pal_meta["target_buffer_bound"] = True
            pal_meta["verification_note"] = "Palette metadata target_blend_sha256 matches input --blend buffer."
        else:
            pal_meta["target_buffer_bound"] = False
            msg_pm = f"PALETTE_TARGET_BLEND_HASH_MISMATCH (palette={t_sha.strip()[:12]} != blend={(input_hashes.get('blend_sha256') or '')[:12]})"
            issues.append(msg_pm)
            checks["palette_target_binding"] = {"status": STATUS_FAIL, "summary": msg_pm, "metrics": {"expected_blend_sha256": t_sha.strip(), "actual_blend_sha256": input_hashes.get("blend_sha256")}}
    pal_san = check_palette_spatial_sanity(P, W_col, I_cats, I_sides, body_core)
    checks["palette_spatial_sanity"] = pal_san
    if pal_san["status"] == STATUS_FAIL:
        issues.extend(pal_san["metrics"].get("mismatches", []))
    elif pal_san["status"] == STATUS_WARN:
        warnings.extend(pal_san["metrics"].get("mismatches", []))

    runtime_cfg = {
        "unit_scale_used": prep["unit_used"],
        "axis_flip": profile["axis_flip"],
        "tex_stride_used": prep["tex_stride_used"],
        "ib_format_used": prep["ib_meta"]["ib_format"] if prep["ib_meta"] else None,
        "draw_range_applied": prep["draw_range_applied"],
        "draw_range": prep["draw_range_meta"],
        "scope": scope,
        "strict_zero_tier1": strict_zero_tier1,
    }

    if rig_gen in ("wwmi_external", "mixed_unsupported", "unknown"):
        return {
            "schema_version": SCHEMA_VERSION, "tool_version": TOOL_VERSION,
            "mode": "audit", "scope": scope,
            "overall_status": STATUS_UNSUPPORTED_RIG, "reason_code": f"UNSUPPORTED_RIG_{rig_gen.upper()}",
            "ok": False, "read_only": True,
            "input_hashes": input_hashes, "auto_read_inputs": list(dict.fromkeys(auto_read_inputs)),
            "runtime_config": runtime_cfg,
            "palette_verification": pal_meta,
            "rig_generation": rig_gen, "rig_evidence": rig_ev,
            "region_status": {}, "checks": checks, "skipped_checks": skipped,
            "issues": issues, "warnings": warnings,
        }

    # 공통 엄격 검사 (--strict-zero-tier1): scope(upper/neck/lower/full)와 무관하게 body_core 전체에서 Pelvis_01 및 Pelvis_FixN 누수 차단! (Astra P0-1)
    if strict_zero_tier1 and rig_gen == "skn_pelvis_modern":
        if "Pelvis_01" in pal_cats:
            p01_v = int(((np.where(I_cats == "Pelvis_01", W_col, 0.0).sum(axis=1) > 1e-6) & body_core).sum())
            if p01_v > 0:
                msg = f"TIER1_PELVIS_01_PRESENT_STRICT ({p01_v} body_core verts > 1e-6)"
                issues.append(msg)
                checks["tier1_pelvis_01"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"body_core_pelvis01_verts": p01_v}}
        if "Pelvis_FixN" in pal_cats:
            fxn_v = int(((np.where(I_cats == "Pelvis_FixN", W_col, 0.0).sum(axis=1) > 1e-6) & body_core).sum())
            if fxn_v > 0:
                msg = f"TIER1_PELVIS_FIXN_PRESENT_STRICT ({fxn_v} body_core verts > 1e-6)"
                issues.append(msg)
                checks["tier1_pelvis_fixn"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"pelvis_fixn_body_core_verts": fxn_v}}

    upper_m = fb["upper_union"]
    upper_lat_m = fb["upper_lateral"]
    neck_col_m = fb["neck_col"]
    neck_rim_m = fb["neck_rim"]
    lower_zones_core = fb["lower_zones"]
    lower_m = np.zeros(n_verts, dtype=bool)
    for zm in lower_zones_core.values():
        lower_m |= zm

    region_status: dict[str, str] = {}

    # ==================== A. UPPER BODY CHECKS ====================
    if scope in ("full", "upper"):
        n_up = int(upper_m.sum())
        up_ck_names = (
            "upper_clavicle_aux_preservation", "upper_arm_twist_preservation",
            "upper_lr_cross_bleed", "upper_four_bone_density",
            "upper_edge_l1_gradient", "upper_vcolor_hygiene",
        )
        if n_up < 10:
            for ck in up_ck_names:
                skip_ck(ck, STATUS_NOT_EVALUATED, f"Insufficient upper-body core verts ({n_up} < 10).")
            region_status["upper"] = STATUS_NOT_EVALUATED
        else:
            # A1. Clavicle A/B/C preservation (좌우 분리 검사로 편측 소실 방지!)
            clav_cats = ["Skn_Clavicle_A", "Skn_Clavicle_B", "Skn_Clavicle_C", "Skn_Clavicle_Fix"]
            if not (pal_cats & set(clav_cats)):
                skip_ck("upper_clavicle_aux_preservation", STATUS_NOT_EVALUATED, "Palette has no Skn_Clavicle_A/B/C/Fix.", optional=True)
            else:
                cw_all = np.where(np.isin(I_cats, clav_cats), W_col, 0.0).sum(axis=1)
                cpct = float(cw_all[upper_m].mean() * 100.0)
                sh_l = upper_lat_m & (P[:, 0] > 0.045)
                sh_r = upper_lat_m & (P[:, 0] < -0.045)
                cpct_l = float(cw_all[sh_l].mean() * 100.0) if int(sh_l.sum()) >= 5 else None
                cpct_r = float(cw_all[sh_r].mean() * 100.0) if int(sh_r.sum()) >= 5 else None
                c_warns = []
                if cpct < th["upper_clavicle_aux_warn_pct"]:
                    c_warns.append(f"LOW_CLAVICLE_AUX ({cpct:.3f}% < {th['upper_clavicle_aux_warn_pct']}%)")
                elif (cpct_l is not None and cpct_l < th["upper_clavicle_aux_warn_pct"]) or (cpct_r is not None and cpct_r < th["upper_clavicle_aux_warn_pct"]):
                    c_warns.append(f"ASYMMETRIC_LOW_CLAVICLE_AUX (L={cpct_l if cpct_l is not None else 'n/a'}%, R={cpct_r if cpct_r is not None else 'n/a'}%)")
                c_met = {
                    "clavicle_aux_pct": round(cpct, 4),
                    "left_shoulder_pct": round(cpct_l, 4) if cpct_l is not None else None,
                    "right_shoulder_pct": round(cpct_r, 4) if cpct_r is not None else None,
                    "left_verts": int(sh_l.sum()), "right_verts": int(sh_r.sum()),
                }
                if c_warns:
                    msg = "; ".join(c_warns)
                    warnings.append(msg)
                    checks["upper_clavicle_aux_preservation"] = {"status": STATUS_WARN, "summary": msg, "metrics": c_met}
                else:
                    checks["upper_clavicle_aux_preservation"] = {"status": STATUS_PASS, "summary": f"Clavicle aux active ({cpct:.2f}%, L={c_met['left_shoulder_pct']}, R={c_met['right_shoulder_pct']}).", "metrics": c_met}

            # A2. Arm Twist preservation (좌우 + 상완/전완 분리 검사로 편측 소실 방지!)
            twist_set = {"UpArm_Twist01", "UpArm_Twist02", "UpArm_Fix_Legacy", "ForeArm_Twist01", "ForeArm_Twist02", "ForeArm_Twist03Plus", "ForeArm_Adv"}
            if not (pal_cats & twist_set):
                skip_ck("upper_arm_twist_preservation", STATUS_NOT_EVALUATED, "Palette has no arm twist bones.", optional=True)
            else:
                tw_all = np.where(np.isin(I_cats, list(twist_set)), W_col, 0.0).sum(axis=1)
                tpct = float(tw_all[upper_m].mean() * 100.0)
                arm_l = upper_lat_m & (P[:, 0] > 0.045)
                arm_r = upper_lat_m & (P[:, 0] < -0.045)
                tpct_l = float(tw_all[arm_l].mean() * 100.0) if int(arm_l.sum()) >= 5 else None
                tpct_r = float(tw_all[arm_r].mean() * 100.0) if int(arm_r.sum()) >= 5 else None
                t_warns = []
                if tpct < th["upper_twist_warn_pct"]:
                    t_warns.append(f"LOW_ARM_TWIST ({tpct:.3f}% < {th['upper_twist_warn_pct']}%; risks candy-wrapper collapse)")
                elif (tpct_l is not None and tpct_l < th["upper_twist_warn_pct"]) or (tpct_r is not None and tpct_r < th["upper_twist_warn_pct"]):
                    t_warns.append(f"ASYMMETRIC_LOW_ARM_TWIST (L={tpct_l if tpct_l is not None else 'n/a'}%, R={tpct_r if tpct_r is not None else 'n/a'}%)")
                t_met = {
                    "arm_twist_pct": round(tpct, 4),
                    "left_arm_pct": round(tpct_l, 4) if tpct_l is not None else None,
                    "right_arm_pct": round(tpct_r, 4) if tpct_r is not None else None,
                    "left_verts": int(arm_l.sum()), "right_verts": int(arm_r.sum()),
                }
                if t_warns:
                    msg = "; ".join(t_warns)
                    warnings.append(msg)
                    checks["upper_arm_twist_preservation"] = {"status": STATUS_WARN, "summary": msg, "metrics": t_met}
                else:
                    checks["upper_arm_twist_preservation"] = {"status": STATUS_PASS, "summary": f"Arm twist bones active ({tpct:.2f}%, L={t_met['left_arm_pct']}, R={t_met['right_arm_pct']}).", "metrics": t_met}

            # A3. Upper lateral L/R cross bleed
            ml_u = upper_lat_m & (P[:, 0] > 0.008)
            mr_u = upper_lat_m & (P[:, 0] < -0.008)
            nt_u = int(ml_u.sum() + mr_u.sum())
            if nt_u < 10:
                skip_ck("upper_lr_cross_bleed", STATUS_NOT_EVALUATED, f"Insufficient lateral arm/shoulder verts ({nt_u} < 10).")
            else:
                bl = int((np.where(I_sides[ml_u] == "R", W_col[ml_u], 0.0).sum(axis=1) >= 0.01).sum()) if ml_u.any() else 0
                br = int((np.where(I_sides[mr_u] == "L", W_col[mr_u], 0.0).sum(axis=1) >= 0.01).sum()) if mr_u.any() else 0
                bpct = 100.0 * (bl + br) / nt_u
                lr_met = {"bleed_pct": round(bpct, 4), "evaluated_verts": nt_u, "left_verts": int(ml_u.sum()), "right_verts": int(mr_u.sum()), "bleed_left_verts": bl, "bleed_right_verts": br}
                if bpct > th["lr_bleed_fail_pct"]:
                    msg = f"UPPER_LR_BLEED_HIGH ({bpct:.2f}%)"; issues.append(msg)
                    checks["upper_lr_cross_bleed"] = {"status": STATUS_FAIL, "summary": msg, "metrics": lr_met}
                elif bpct > th["lr_bleed_warn_pct"]:
                    msg = f"UPPER_LR_BLEED_ELEVATED ({bpct:.2f}%)"; warnings.append(msg)
                    checks["upper_lr_cross_bleed"] = {"status": STATUS_WARN, "summary": msg, "metrics": lr_met}
                else:
                    checks["upper_lr_cross_bleed"] = {"status": STATUS_PASS, "summary": f"Upper lateral L/R bleed {bpct:.3f}%.", "metrics": lr_met}

            # A4. Upper 4-bone density (관절 보간 참고 지표)
            ab_u = np.sum((I_col[upper_m] >= 0) & (W_col[upper_m] > 1e-4), axis=1)
            fb_u = float(np.mean(ab_u >= 4) * 100.0)
            if fb_u < th["upper_four_bone_warn_pct"]:
                msg = f"LOW_UPPER_FOUR_BONE ({fb_u:.1f}% < {th['upper_four_bone_warn_pct']}%)"
                warnings.append(msg)
                checks["upper_four_bone_density"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"four_bone_pct": round(fb_u, 2), "evaluated_verts": n_up}}
            else:
                checks["upper_four_bone_density"] = {"status": STATUS_PASS, "summary": f"Upper 4-bone={fb_u:.1f}%.", "metrics": {"four_bone_pct": round(fb_u, 2), "evaluated_verts": n_up}}

            # A5. Upper edge L1 (손/손가락 경첩 관절 제외 + 12mm 길이 보정 내부/경계 교차 + 최악 상위 5개 엣지)
            hand_finger_w = np.where(np.isin(I_cats, ["Bip001_Hand", "Finger"]), W_col, 0.0).sum(axis=1)
            upper_l1_m = upper_m & (hand_finger_w < 0.25)
            el_u = _eval_edge_l1(edges, P, I_col, W_col, upper_l1_m, body_core & (hand_finger_w < 0.25), orig_vid_map, float(profile["max_valid_edge_m"]), ref_edge_m=ref_edge_m)
            if el_u is None:
                skip_ck("upper_edge_l1_gradient", STATUS_NOT_EVALUATED, "No --ib or <5 upper edges.", optional=(p_ib is None))
            else:
                st = STATUS_PASS
                msg = f"Upper edge L1(norm@{el_u['ref_edge_mm']}mm) mean={el_u['mean_l1']:.4f}, >0.6={el_u['gt_06_pct']:.2f}% (raw={el_u['raw_gt_06_pct']:.2f}%, in={el_u['internal_edges']}, bnd={el_u['boundary_edges']})."
                if el_u["gt_06_pct"] > th["upper_edge_l1_gt06_fail_pct"]:
                    st = STATUS_FAIL; msg = f"UPPER_EDGE_L1_DISCONTINUITY (norm>0.6={el_u['gt_06_pct']:.2f}%, raw={el_u['raw_gt_06_pct']:.2f}%)"; issues.append(msg)
                elif el_u["gt_06_pct"] > th["upper_edge_l1_gt06_warn_pct"] or el_u["mean_l1"] > th["edge_l1_mean_warn"]:
                    st = STATUS_WARN; msg = f"UPPER_EDGE_L1_ELEVATED (norm_mean={el_u['mean_l1']:.4f}, norm>0.6={el_u['gt_06_pct']:.2f}%, raw={el_u['raw_gt_06_pct']:.2f}%)"; warnings.append(msg)
                checks["upper_edge_l1_gradient"] = {"status": st, "summary": msg, "metrics": {k: round(v, 4) if isinstance(v, float) else v for k, v in el_u.items()}}

            # A6. Upper COLOR.RGBA (excluding neck transition zone)
            up_no_neck = upper_m & (~neck_col_m)
            if col_arr is None or int(up_no_neck.sum()) < 5:
                skip_ck("upper_vcolor_hygiene", STATUS_NOT_EVALUATED, "No --tex or insufficient upper verts.", optional=(col_arr is None))
            else:
                st, fl, wl, met = _eval_vcolor(col_arr[up_no_neck], th, check_a_zero=True)
                issues.extend(fl); warnings.extend(wl)
                checks["upper_vcolor_hygiene"] = {"status": st, "summary": "; ".join(fl + wl) if (fl or wl) else f"Upper COLOR clean (R_act={met['R_active_mean']}, G0={met['G_127_128_pct']}%).", "metrics": met}

            up_sts = [checks[k]["status"] for k in up_ck_names if k in checks]
            up_req_missing = [k for k in up_ck_names if k in checks and checks[k]["status"] == STATUS_NOT_EVALUATED and not checks[k].get("optional", False)]
            if STATUS_FAIL in up_sts:
                region_status["upper"] = STATUS_FAIL
            elif all(s == STATUS_NOT_EVALUATED for s in up_sts):
                region_status["upper"] = STATUS_NOT_EVALUATED
            elif up_req_missing:
                region_status["upper"] = STATUS_INCONCLUSIVE
                warnings.append(f"UPPER_REQUIRED_CHECKS_MISSING ({', '.join(up_req_missing)})")
            elif STATUS_WARN in up_sts:
                region_status["upper"] = STATUS_WARN
            else:
                region_status["upper"] = STATUS_PASS

    # ==================== B. NECK & HEAD-BODY SEAM CHECKS ====================
    if scope in ("full", "neck"):
        n_rim = int(neck_rim_m.sum())
        if n_rim < 5:
            skip_ck("neck_rim_head_weight", STATUS_NOT_EVALUATED, f"Insufficient neck-connected rim verts ({n_rim} < 5).")
            skip_ck("neck_color_a_transition", STATUS_NOT_EVALUATED, f"Insufficient neck-connected rim verts ({n_rim} < 5).")
        else:
            hd_w = np.where(I_cats[neck_rim_m] == "Bip001_Head", W_col[neck_rim_m], 0.0).sum(axis=1)
            hd_pct = float(hd_w.mean() * 100.0)
            note_body_only = "Body-only rim check; pass --face-pos to verify actual Face<->Body geometric weld"
            rim_met = {"rim_verts": n_rim, "rim_head_pct": round(hd_pct, 2), "rim_method": fb["neck_rim_method"]}
            if hd_pct < th["neck_rim_head_min_fail_pct"]:
                msg = f"NECK_RIM_HEAD_MISMATCH (rim Bip001_Head={hd_pct:.1f}% < {th['neck_rim_head_min_fail_pct']}%; if neck upper seam lives in Hair/Legs component for this character, audit that component instead; {note_body_only})"
                issues.append(msg)
                checks["neck_rim_head_weight"] = {"status": STATUS_FAIL, "summary": msg, "metrics": rim_met}
            elif hd_pct < th["neck_rim_head_min_warn_pct"]:
                msg = f"NECK_RIM_HEAD_PARTIAL (rim Bip001_Head={hd_pct:.1f}% < {th['neck_rim_head_min_warn_pct']}%; {note_body_only})"
                warnings.append(msg)
                checks["neck_rim_head_weight"] = {"status": STATUS_WARN, "summary": msg, "metrics": rim_met}
            else:
                checks["neck_rim_head_weight"] = {"status": STATUS_PASS, "summary": f"Neck rim Bip001_Head={hd_pct:.1f}% ({note_body_only}).", "metrics": rim_met}

            if col_arr is None:
                skip_ck("neck_color_a_transition", STATUS_NOT_EVALUATED, "No --tex provided.", optional=True)
            else:
                a_rim = col_arr[neck_rim_m, 3]
                a_gt0_pct = float(np.mean(a_rim > 0) * 100.0)
                a_eq255_pct = float(np.mean(a_rim == 255) * 100.0)
                a_mid_pct = float(np.mean((a_rim > 0) & (a_rim < 255)) * 100.0)
                a_mean = float(a_rim.mean())
                below_m = neck_col_m & (~neck_rim_m)
                a_below_mean = float(col_arr[below_m, 3].mean()) if np.any(below_m) else None
                na_met = {
                    "rim_verts": n_rim, "rim_method": fb["neck_rim_method"],
                    "rim_A_gt0_pct": round(a_gt0_pct, 2),
                    "rim_A_eq255_pct": round(a_eq255_pct, 2), "rim_A_mid_pct": round(a_mid_pct, 2),
                    "rim_A_mean": round(a_mean, 2),
                    "below_rim_A_mean": round(a_below_mean, 2) if a_below_mean is not None else None,
                }
                if a_gt0_pct < th["neck_rim_color_a_gt0_warn_pct"]:
                    msg = f"MISSING_NECK_COLOR_A_MASK (rim A>0={a_gt0_pct:.1f}% < {th['neck_rim_color_a_gt0_warn_pct']}%, mean={a_mean:.1f})"
                    warnings.append(msg)
                    checks["neck_color_a_transition"] = {"status": STATUS_WARN, "summary": msg, "metrics": na_met}
                elif a_mean < th["neck_rim_color_a_mean_warn"]:
                    msg = f"WEAK_NECK_COLOR_A_STRENGTH (rim A_mean={a_mean:.1f} < {th['neck_rim_color_a_mean_warn']}, A>0={a_gt0_pct:.1f}%, A=255={a_eq255_pct:.1f}%)"
                    warnings.append(msg)
                    checks["neck_color_a_transition"] = {"status": STATUS_WARN, "summary": msg, "metrics": na_met}
                else:
                    checks["neck_color_a_transition"] = {"status": STATUS_PASS, "summary": f"Neck COLOR.A mask active (A>0={a_gt0_pct:.1f}%, mean={a_mean:.1f}, A=255={a_eq255_pct:.1f}%).", "metrics": na_met}

        # B3. 선택적 직접 Face↔Body 용접 검사 (--face-pos 제공 시: --ib 연결성 입증 + 다중 후보 교차 평가!)
        if p_fpos is None:
            skip_ck("face_body_seam_weld", STATUS_NOT_EVALUATED, "Optional direct Face<->Body weld check skipped (no --face-pos).", optional=True)
        elif p_ib is None or len(edges) == 0:
            skip_ck(
                "face_body_seam_weld",
                STATUS_NOT_EVALUATED,
                "Direct Face<->Body seam weld requires --ib to verify Body neck connectivity (prevents detached horn/ornament false PASS).",
                optional=False,
            )
        else:
            try:
                nk_cands = fb.get("neck_candidates", [])
                if len(nk_cands) <= 1:
                    fw_res = _eval_face_body_seam(
                        p_fpos, p_fbl, p_fpal, profile, prep["unit_used"], P, N, I_col, W_col, palette, neck_rim_m,
                        body_tris=tris, ref_body_pos_path=p_ref_bpos,
                        target_pos_path=p_pos, target_pos_sha256=input_hashes.get("pos_sha256"),
                    )
                else:
                    # P0-2: Tier>=1 후보가 2개 이상이면 모두 평가해 대면 후보(facing>=5)끼리 충돌 시 INCONCLUSIVE 차단!
                    cand_evals = [
                        (ci, _eval_face_body_seam(
                            p_fpos, p_fbl, p_fpal, profile, prep["unit_used"], P, N, I_col, W_col, palette, c["neck_rim"],
                            body_tris=tris, ref_body_pos_path=p_ref_bpos,
                            target_pos_path=p_pos, target_pos_sha256=input_hashes.get("pos_sha256"),
                        ))
                        for ci, c in enumerate(nk_cands)
                    ]
                    facing_evals = [(ci, r) for ci, r in cand_evals if int(r["metrics"].get("facing_rim_verts", 0)) >= 5]
                    if len(facing_evals) == 0:
                        fw_res = cand_evals[0][1]
                    elif len(facing_evals) == 1:
                        fw_res = facing_evals[0][1]
                        fw_res["metrics"]["neck_candidates_total"] = len(nk_cands)
                        fw_res["metrics"]["neck_candidates_facing"] = 1
                    else:
                        statuses = [r["status"] for _, r in facing_evals]
                        has_ok = any(s in (STATUS_PASS, STATUS_WARN) for s in statuses)
                        has_bad = any(s in (STATUS_FAIL, STATUS_INCONCLUSIVE) for s in statuses)
                        if has_ok and has_bad:
                            msg_amb = (
                                f"AMBIGUOUS_MULTIPLE_NECK_CANDIDATES ({len(facing_evals)} facing neck candidates disagree: "
                                + ", ".join(f"cand#{ci}={r['status']}(cov={r['metrics'].get('rim_coverage_pct', 0)}%)" for ci, r in facing_evals)
                                + "; possible detached choker/decoy masking broken neck seam -- if intentional choker/collar, re-run with --draw-range excluding choker)"
                            )
                            fw_res = {
                                "status": STATUS_INCONCLUSIVE,
                                "summary": msg_amb,
                                "metrics": {
                                    "neck_candidates_total": len(nk_cands),
                                    "neck_candidates_facing": len(facing_evals),
                                    "candidate_statuses": [
                                        {"index": ci, "tier": nk_cands[ci]["tier"], "status": r["status"], "rim_coverage_pct": r["metrics"].get("rim_coverage_pct", 0.0)}
                                        for ci, r in facing_evals
                                    ],
                                },
                                "fails": [],
                                "warns": [msg_amb],
                                "face_report_path": facing_evals[0][1].get("face_report_path"),
                            }
                        else:
                            fw_res = facing_evals[0][1]
                            fw_res["metrics"]["neck_candidates_total"] = len(nk_cands)
                            fw_res["metrics"]["neck_candidates_facing"] = len(facing_evals)

                if fw_res.get("face_report_path"):
                    frp = str(fw_res["face_report_path"])
                    if frp not in auto_read_inputs:
                        auto_read_inputs.append(frp)
                    input_hashes["face_palette_report_sha256"] = sha256_file(Path(frp))
                issues.extend(fw_res.get("fails", []))
                warnings.extend(fw_res.get("warns", []))
                checks["face_body_seam_weld"] = {"status": fw_res["status"], "summary": fw_res["summary"], "metrics": fw_res["metrics"], "optional": False}
            except Exception as exc:
                inv_rep = _make_invalid_report(f"Face buffer error: {exc}", input_hashes, scope)
                inv_rep["auto_read_inputs"] = auto_read_inputs
                return inv_rep

        el_n = _eval_edge_l1(edges, P, I_col, W_col, neck_col_m, body_core, orig_vid_map, float(profile["max_valid_edge_m"]), ref_edge_m=ref_edge_m) if n_rim >= 5 else None
        if el_n is None:
            skip_ck("neck_edge_l1_gradient", STATUS_NOT_EVALUATED, "No --ib or <5 neck edges.", optional=(p_ib is None or n_rim < 5))
        else:
            # 목은 해부학적으로 ~10mm 짧은 구간에서 Neck->Head 급전환이 정상이므로 전용 참고 WARN 기준 적용 (순정 오탐 FAIL 금지!)
            st = STATUS_PASS
            msg = f"Neck edge L1(norm@{el_n['ref_edge_mm']}mm) mean={el_n['mean_l1']:.4f}, >0.6={el_n['gt_06_pct']:.2f}% (raw={el_n['raw_gt_06_pct']:.2f}%)."
            if el_n["gt_06_pct"] > th["neck_edge_l1_gt06_warn_pct"]:
                st = STATUS_WARN; msg = f"NECK_EDGE_L1_ELEVATED (norm>0.6={el_n['gt_06_pct']:.2f}% > {th['neck_edge_l1_gt06_warn_pct']}%, raw={el_n['raw_gt_06_pct']:.2f}%)"; warnings.append(msg)
            checks["neck_edge_l1_gradient"] = {"status": st, "summary": msg, "metrics": {k: round(v, 4) if isinstance(v, float) else v for k, v in el_n.items()}}

        nk_all = ["neck_rim_head_weight", "neck_color_a_transition", "face_body_seam_weld", "neck_edge_l1_gradient"]
        nk_sts = [checks[k]["status"] for k in nk_all if k in checks]
        nk_req_missing = [k for k in nk_all if k in checks and checks[k]["status"] == STATUS_NOT_EVALUATED and not checks[k].get("optional", False)]
        if STATUS_FAIL in nk_sts:
            region_status["neck"] = STATUS_FAIL
        elif all(s == STATUS_NOT_EVALUATED for s in nk_sts):
            region_status["neck"] = STATUS_NOT_EVALUATED
        elif STATUS_INCONCLUSIVE in nk_sts or nk_req_missing:
            region_status["neck"] = STATUS_INCONCLUSIVE
            if nk_req_missing:
                warnings.append(f"NECK_REQUIRED_CHECKS_MISSING ({', '.join(nk_req_missing)})")
        elif STATUS_WARN in nk_sts:
            region_status["neck"] = STATUS_WARN
        else:
            region_status["neck"] = STATUS_PASS

    # ==================== C. LOWER BODY CHECKS ====================
    if scope in ("full", "lower"):
        n_low = int(lower_m.sum())
        # strict_zero_tier1은 n_low < 10 여부와 무관하게 body_core 전체에서 선행 검사! (Astra P0 #2)
        p01_body_verts = int(((np.where(I_cats == "Pelvis_01", W_col, 0.0).sum(axis=1) > 1e-6) & body_core).sum())
        fixn_body_verts = int(((np.where(I_cats == "Pelvis_FixN", W_col, 0.0).sum(axis=1) > 1e-6) & body_core).sum())

        strict_p01_triggered = "tier1_pelvis_01" in checks and checks["tier1_pelvis_01"]["status"] == STATUS_FAIL
        if strict_zero_tier1 and (not strict_p01_triggered) and "Pelvis_01" in pal_cats and p01_body_verts > 0:
            msg = f"TIER1_PELVIS_01_PRESENT_STRICT ({p01_body_verts} body_core verts > 1e-6)"
            issues.append(msg)
            checks["tier1_pelvis_01"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"body_core_pelvis01_verts": p01_body_verts}}
            strict_p01_triggered = True

        if (not fb["lower_eligible"]) or n_low < 10:
            skip_reason = (
                f"No lower-body skeleton weights in component (rig={rig_gen}, lower_anchor_verts={fb['lower_anchor_verts']})."
                if not fb["lower_eligible"] else f"Insufficient lower-body core verts ({n_low} < 10)."
            )
            for ck in ("tier1_pelvis_fixn", "pelvis_fix_status", "tier1_pelvis_01", "tier2_pelvis_04_volume", "tier4_routui_shake_volume", "spine_lower_bleed", "lr_cross_bleed", "four_bone_density", "edge_l1_gradient", "vcolor_lower_hygiene"):
                if ck == "tier1_pelvis_01" and strict_p01_triggered:
                    continue
                if ck == "tier1_pelvis_fixn" and ck in checks and checks[ck]["status"] == STATUS_FAIL:
                    continue
                if ck == "tier1_pelvis_fixn" and "Pelvis_FixN" in pal_cats and fixn_body_verts > 0:
                    msg = f"TIER1_PELVIS_FIXN_PRESENT ({fixn_body_verts} body_core verts > 1e-6)"
                    issues.append(msg)
                    checks[ck] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"pelvis_fixn_verts": fixn_body_verts}}
                    continue
                skip_ck(ck, STATUS_NOT_EVALUATED, skip_reason)
            lo_sts = [checks[k]["status"] for k in checks if k in ("tier1_pelvis_fixn", "pelvis_fix_status", "tier1_pelvis_01", "tier2_pelvis_04_volume", "tier4_routui_shake_volume", "spine_lower_bleed", "lr_cross_bleed", "four_bone_density", "edge_l1_gradient", "vcolor_lower_hygiene")]
            region_status["lower"] = STATUS_FAIL if STATUS_FAIL in lo_sts else STATUS_NOT_EVALUATED
        else:
            missing_required_modern = []
            # 1) 신형 전용 규칙 (skn_pelvis_modern) vs 구형 안전 스킵
            if rig_gen != "skn_pelvis_modern":
                for ck in ("tier1_pelvis_fixn", "pelvis_fix_status", "tier1_pelvis_01", "tier2_pelvis_04_volume", "tier4_routui_shake_volume"):
                    if ck not in checks:
                        skip_ck(ck, STATUS_NOT_EVALUATED, f"Modern skn_pelvis check skipped for rig_generation={rig_gen}.", optional=True)
            else:
                def _z_cat_pct(zname: str, cat: str) -> tuple[int, float]:
                    zm = lower_zones_core[zname]
                    cnt = int(zm.sum())
                    if cnt == 0:
                        return 0, 0.0
                    return cnt, float(np.where(I_cats[zm] == cat, W_col[zm], 0.0).sum(axis=1).mean() * 100.0)

                # FixN
                if "Pelvis_FixN" not in pal_cats:
                    skip_ck("tier1_pelvis_fixn", STATUS_NOT_EVALUATED, "No Pelvis_FixN in palette.", optional=True)
                else:
                    fw = np.where(I_cats == "Pelvis_FixN", W_col, 0.0).sum(axis=1)
                    fv_core = int(((fw > 1e-6) & body_core).sum())
                    fv_low = int(((fw > 1e-6) & lower_m).sum())
                    if fv_core > 0:
                        msg = f"TIER1_PELVIS_FIXN_PRESENT ({fv_core} body_core verts, {fv_low} lower_zone verts > 1e-6; constant 0.059x collapse)"
                        issues.append(msg)
                        checks["tier1_pelvis_fixn"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"pelvis_fixn_body_core_verts": fv_core, "pelvis_fixn_lower_verts": fv_low}}
                    else:
                        checks["tier1_pelvis_fixn"] = {"status": STATUS_PASS, "summary": "0 verts on Pelvis_FixN.", "metrics": {"pelvis_fixn_body_core_verts": 0, "pelvis_fixn_lower_verts": 0}}

                # Pelvis_Fix (이드하리 154클립 실측 기준 참조 WARN — 타 캐릭터 일반화 금지)
                if "Pelvis_Fix" not in pal_cats:
                    checks["pelvis_fix_status"] = {"status": STATUS_PASS, "summary": "No Pelvis_Fix in palette.", "metrics": {"pelvis_fix_body_core_verts": 0, "pelvis_fix_lower_verts": 0}}
                else:
                    fxw = np.where(I_cats == "Pelvis_Fix", W_col, 0.0).sum(axis=1)
                    fxv_core = int(((fxw > 1e-4) & body_core).sum())
                    fxv_low = int(((fxw > 1e-4) & lower_m).sum())
                    if fxv_core > 0:
                        msg = (
                            f"TIER1_DYNAMIC_PELVIS_FIX_PRESENT ({fxv_core} body_core / {fxv_low} lower verts; "
                            f"Yidhari reference showed dynamic 2-axis 0.0573x collapse on ~6-7% frames — "
                            f"verify target character motion/LBS before redirecting to Bip001_Pelvis)"
                        )
                        warnings.append(msg)
                        checks["pelvis_fix_status"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"pelvis_fix_body_core_verts": fxv_core, "pelvis_fix_lower_verts": fxv_low}}
                    else:
                        checks["pelvis_fix_status"] = {"status": STATUS_PASS, "summary": "0 verts on Pelvis_Fix.", "metrics": {"pelvis_fix_body_core_verts": 0, "pelvis_fix_lower_verts": 0}}

                # Pelvis_01 (기본 모드는 참고 WARN — 공식 순정 신형 평균 31.6%이므로 관찰값을 FAIL 기준으로 고정하지 않음; --strict-zero-tier1만 FAIL)
                if not strict_p01_triggered:
                    cf_n, cf_p01 = _z_cat_pct("CROTCH_FRONT", "Pelvis_01")
                    if "Pelvis_01" not in pal_cats:
                        skip_ck("tier1_pelvis_01", STATUS_NOT_EVALUATED, "No Pelvis_01 in palette.", optional=True)
                    elif cf_n < 5:
                        skip_ck("tier1_pelvis_01", STATUS_NOT_EVALUATED, f"Insufficient CROTCH_FRONT verts ({cf_n} < 5).", metrics={"zone_verts": cf_n})
                        missing_required_modern.append("tier1_pelvis_01")
                    elif cf_p01 > th["crotch_front_pelvis01_warn_pct"]:
                        msg = (
                            f"TIER1_PELVIS_01_ELEVATED ({cf_p01:.2f}% > {th['crotch_front_pelvis01_warn_pct']}% reference; "
                            f"consider redirecting to Bip001_Pelvis for tight-bodysuit crotch stability, or use --strict-zero-tier1 to enforce 0%)"
                        )
                        warnings.append(msg)
                        checks["tier1_pelvis_01"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"crotch_front_pct": round(cf_p01, 4), "zone_verts": cf_n}}
                    else:
                        checks["tier1_pelvis_01"] = {"status": STATUS_PASS, "summary": f"CROTCH_FRONT Pelvis_01={cf_p01:.2f}%.", "metrics": {"crotch_front_pct": round(cf_p01, 4), "zone_verts": cf_n}}

                # Pelvis_04
                bm_n, bm_p04 = _z_cat_pct("BUTT_MID", "Pelvis_04")
                if "Pelvis_04" not in pal_cats:
                    skip_ck("tier2_pelvis_04_volume", STATUS_NOT_EVALUATED, "No Pelvis_04 in palette.", optional=True)
                elif bm_n < 5:
                    skip_ck("tier2_pelvis_04_volume", STATUS_NOT_EVALUATED, f"Insufficient BUTT_MID verts ({bm_n} < 5).", metrics={"zone_verts": bm_n})
                    missing_required_modern.append("tier2_pelvis_04_volume")
                elif bm_p04 < th["butt_mid_pelvis04_fail_pct"]:
                    msg = f"MISSING_PELVIS_04_VOLUME ({bm_p04:.2f}%)"; issues.append(msg)
                    checks["tier2_pelvis_04_volume"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"butt_mid_pelvis04_pct": round(bm_p04, 4), "zone_verts": bm_n}}
                elif bm_p04 < th["butt_mid_pelvis04_warn_pct"]:
                    msg = f"LOW_PELVIS_04_VOLUME ({bm_p04:.2f}%)"; warnings.append(msg)
                    checks["tier2_pelvis_04_volume"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"butt_mid_pelvis04_pct": round(bm_p04, 4), "zone_verts": bm_n}}
                else:
                    checks["tier2_pelvis_04_volume"] = {"status": STATUS_PASS, "summary": f"BUTT_MID Pelvis_04={bm_p04:.2f}%.", "metrics": {"butt_mid_pelvis04_pct": round(bm_p04, 4), "zone_verts": bm_n}}

                # RouTui + Shake
                bf_n, bf_rt = _z_cat_pct("BUTT_FOLD", "Thigh_RouTui")
                _, bf_sh = _z_cat_pct("BUTT_FOLD", "Thigh_Shake")
                if not (pal_cats & {"Thigh_RouTui", "Thigh_Shake"}):
                    skip_ck("tier4_routui_shake_volume", STATUS_NOT_EVALUATED, "No RouTui/Shake in palette.", optional=True)
                elif bf_n < 5:
                    skip_ck("tier4_routui_shake_volume", STATUS_NOT_EVALUATED, f"Insufficient BUTT_FOLD verts ({bf_n} < 5).", metrics={"zone_verts": bf_n})
                    missing_required_modern.append("tier4_routui_shake_volume")
                elif (bf_rt + bf_sh) < th["butt_fold_routui_shake_warn_pct"]:
                    msg = f"LOW_ROUTUI_SHAKE ({bf_rt + bf_sh:.2f}%)"; warnings.append(msg)
                    checks["tier4_routui_shake_volume"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"combined_pct": round(bf_rt + bf_sh, 4), "zone_verts": bf_n}}
                else:
                    checks["tier4_routui_shake_volume"] = {"status": STATUS_PASS, "summary": f"BUTT_FOLD RouTui+Shake={bf_rt+bf_sh:.2f}%.", "metrics": {"combined_pct": round(bf_rt + bf_sh, 4), "zone_verts": bf_n}}

            # 2) 공통 하체 위생 (신형/구형 모두 적용)
            sf, sw, sv_cnt = [], [], 0
            spine_zones_met: dict[str, Any] = {}
            for zn, w_th, f_th in (
                ("CROTCH_FRONT", th["spine_crotch_front_warn_pct"], th["spine_crotch_front_fail_pct"]),
                ("CROTCH_MIDLINE", th["spine_crotch_midline_warn_pct"], th["spine_crotch_midline_fail_pct"]),
                ("BUTT_MID", None, th["spine_butt_mid_fail_pct"]),
                ("BUTT_UPPER", th["spine_butt_upper_warn_pct"], None),
            ):
                zm = lower_zones_core[zn]
                cnt = int(zm.sum())
                if cnt < 5:
                    spine_zones_met[zn] = {"verts": cnt, "spine_pct": None}
                    continue
                sv_cnt += 1
                sp_v = float(np.where(np.isin(I_cats[zm], ["Bip001_Spine", "Bip001_Spine1", "Bip001_Spine2"]), W_col[zm], 0.0).sum(axis=1).mean() * 100.0)
                spine_zones_met[zn] = {"verts": cnt, "spine_pct": round(sp_v, 4)}
                if f_th is not None and sp_v > f_th:
                    sf.append(f"{zn}={sp_v:.2f}%")
                elif w_th is not None and sp_v > w_th:
                    sw.append(f"{zn}={sp_v:.2f}%")
            if sv_cnt == 0:
                skip_ck("spine_lower_bleed", STATUS_NOT_EVALUATED, "0 spine-checked zones have >=5 verts.", metrics={"zones": spine_zones_met})
            elif sf:
                msg = "SPINE_OVERBLEED (" + ", ".join(sf) + ")"; issues.append(msg)
                checks["spine_lower_bleed"] = {"status": STATUS_FAIL, "summary": msg, "metrics": {"zones": spine_zones_met}}
            elif sw:
                msg = "SPINE_ELEVATED (" + ", ".join(sw) + ")"; warnings.append(msg)
                checks["spine_lower_bleed"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"zones": spine_zones_met}}
            else:
                checks["spine_lower_bleed"] = {"status": STATUS_PASS, "summary": "Spine isolated cleanly from lower body.", "metrics": {"zones": spine_zones_met}}

            # L/R cross bleed (최소 표본 10개 통일 — 표본 1개 100% 오탐 FAIL 차단!)
            ml_l, mr_l = lower_m & (P[:, 0] > 0.008), lower_m & (P[:, 0] < -0.008)
            nt_l = int(ml_l.sum() + mr_l.sum())
            if nt_l < 10:
                skip_ck("lr_cross_bleed", STATUS_NOT_EVALUATED, f"Insufficient lower verts outside |X|<=8mm ({nt_l} < 10).", metrics={"evaluated_verts": nt_l})
            else:
                bl = int((np.where(I_sides[ml_l] == "R", W_col[ml_l], 0.0).sum(axis=1) >= 0.01).sum()) if ml_l.any() else 0
                br = int((np.where(I_sides[mr_l] == "L", W_col[mr_l], 0.0).sum(axis=1) >= 0.01).sum()) if mr_l.any() else 0
                bp = 100.0 * (bl + br) / nt_l
                lr_l_met = {"bleed_pct": round(bp, 4), "evaluated_verts": nt_l, "left_verts": int(ml_l.sum()), "right_verts": int(mr_l.sum()), "bleed_left_verts": bl, "bleed_right_verts": br}
                if bp > th["lr_bleed_fail_pct"]:
                    msg = f"LR_CROSS_BLEED_HIGH ({bp:.2f}%)"; issues.append(msg)
                    checks["lr_cross_bleed"] = {"status": STATUS_FAIL, "summary": msg, "metrics": lr_l_met}
                elif bp > th["lr_bleed_warn_pct"]:
                    msg = f"LR_CROSS_BLEED_ELEVATED ({bp:.2f}%)"; warnings.append(msg)
                    checks["lr_cross_bleed"] = {"status": STATUS_WARN, "summary": msg, "metrics": lr_l_met}
                else:
                    checks["lr_cross_bleed"] = {"status": STATUS_PASS, "summary": f"Lower L/R bleed {bp:.3f}%.", "metrics": lr_l_met}

            # 4-bone density
            ab_l = np.sum((I_col[lower_m] >= 0) & (W_col[lower_m] > 1e-4), axis=1)
            fb_l = float(np.mean(ab_l >= 4) * 100.0)
            if fb_l < th["four_bone_warn_pct"]:
                msg = f"LOW_LOWER_FOUR_BONE ({fb_l:.1f}% < {th['four_bone_warn_pct']}%)"
                warnings.append(msg)
                checks["four_bone_density"] = {"status": STATUS_WARN, "summary": msg, "metrics": {"four_bone_pct": round(fb_l, 2), "evaluated_verts": n_low}}
            else:
                checks["four_bone_density"] = {"status": STATUS_PASS, "summary": f"Lower 4-bone={fb_l:.1f}%.", "metrics": {"four_bone_pct": round(fb_l, 2), "evaluated_verts": n_low}}

            # Edge L1 (12mm 길이 정규화)
            el_l = _eval_edge_l1(edges, P, I_col, W_col, lower_m, body_core, orig_vid_map, float(profile["max_valid_edge_m"]), ref_edge_m=ref_edge_m)
            if el_l is None:
                skip_ck("edge_l1_gradient", STATUS_NOT_EVALUATED, "No --ib or <5 lower edges.", optional=(p_ib is None))
            else:
                st = STATUS_PASS
                msg = f"Lower edge L1(norm@{el_l['ref_edge_mm']}mm) mean={el_l['mean_l1']:.4f}, >0.6={el_l['gt_06_pct']:.3f}% (raw={el_l['raw_gt_06_pct']:.2f}%, in={el_l['internal_edges']}, bnd={el_l['boundary_edges']})."
                if el_l["gt_06_pct"] > th["edge_l1_gt06_fail_pct"]:
                    st = STATUS_FAIL; msg = f"SEVERE_LOWER_EDGE_L1 (norm>0.6={el_l['gt_06_pct']:.2f}%, raw={el_l['raw_gt_06_pct']:.2f}%)"; issues.append(msg)
                elif el_l["gt_06_pct"] > th["edge_l1_gt06_warn_pct"] or el_l["mean_l1"] > th["edge_l1_mean_warn"]:
                    st = STATUS_WARN; msg = f"ELEVATED_LOWER_EDGE_L1 (norm_mean={el_l['mean_l1']:.4f}, norm>0.6={el_l['gt_06_pct']:.2f}%, raw={el_l['raw_gt_06_pct']:.2f}%)"; warnings.append(msg)
                checks["edge_l1_gradient"] = {"status": st, "summary": msg, "metrics": {k: round(v, 4) if isinstance(v, float) else v for k, v in el_l.items()}}

            # Lower COLOR.RGBA
            if col_arr is None:
                skip_ck("vcolor_lower_hygiene", STATUS_NOT_EVALUATED, "No --tex provided.", optional=True)
            else:
                st, fl, wl, met = _eval_vcolor(col_arr[lower_m], th, check_a_zero=True)
                issues.extend(fl); warnings.extend(wl)
                checks["vcolor_lower_hygiene"] = {"status": st, "summary": "; ".join(fl + wl) if (fl or wl) else f"Lower COLOR clean (R_act={met['R_active_mean']}, G0={met['G_127_128_pct']}%).", "metrics": met}

            lo_ck_names = ("tier1_pelvis_fixn", "pelvis_fix_status", "tier1_pelvis_01", "tier2_pelvis_04_volume", "tier4_routui_shake_volume", "spine_lower_bleed", "lr_cross_bleed", "four_bone_density", "edge_l1_gradient", "vcolor_lower_hygiene")
            lo_sts = [checks[k]["status"] for k in lo_ck_names if k in checks]
            lo_req_missing = [k for k in lo_ck_names if k in checks and checks[k]["status"] == STATUS_NOT_EVALUATED and not checks[k].get("optional", False)]
            if STATUS_FAIL in lo_sts:
                region_status["lower"] = STATUS_FAIL
            elif all(s == STATUS_NOT_EVALUATED for s in lo_sts):
                region_status["lower"] = STATUS_NOT_EVALUATED
            elif missing_required_modern or lo_req_missing:
                region_status["lower"] = STATUS_INCONCLUSIVE
                all_miss = sorted(set(missing_required_modern) | set(lo_req_missing))
                warnings.append(f"LOWER_REQUIRED_CHECKS_MISSING ({', '.join(all_miss)})")
            elif STATUS_WARN in lo_sts:
                region_status["lower"] = STATUS_WARN
            else:
                region_status["lower"] = STATUS_PASS

    # ==================== 최종 판정 (요청 영역 완전성 게이트!) ====================
    all_sts = [c["status"] for c in checks.values()]
    incomplete_regions = [rk for rk, rv in region_status.items() if rv in (STATUS_NOT_EVALUATED, STATUS_INCONCLUSIVE)]

    if STATUS_FAIL in all_sts:
        overall, ok, reason_code = STATUS_FAIL, False, "AUDIT_CHECKS_FAILED"
    elif incomplete_regions:
        overall, ok, reason_code = STATUS_INCONCLUSIVE, False, "REQUESTED_SCOPE_INCOMPLETE"
        warnings.append(f"REQUESTED_SCOPE_INCOMPLETE (incomplete regions for --scope {scope}: {', '.join(incomplete_regions)})")
    elif STATUS_WARN in all_sts:
        overall, ok, reason_code = STATUS_WARN, True, "PASSED_WITH_WARNINGS"
    else:
        overall, ok, reason_code = STATUS_PASS, True, "ALL_REQUESTED_CHECKS_PASSED"

    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "mode": "audit",
        "scope": scope,
        "overall_status": overall,
        "reason_code": reason_code,
        "ok": ok,
        "read_only": True,
        "input_hashes": input_hashes,
        "auto_read_inputs": auto_read_inputs,
        "runtime_config": runtime_cfg,
        "palette_verification": pal_meta,
        "rig_generation": rig_gen,
        "rig_evidence": rig_ev,
        "region_status": region_status,
        "coverage": {
            "total_vertices": prep["n_total"],
            "evaluated_vertex_count": n_verts,
            "draw_range_applied": prep["draw_range_applied"],
            "body_core_vertices": int(body_core.sum()),
            "upper_core_vertices": int(upper_m.sum()),
            "neck_col_vertices": int(neck_col_m.sum()),
            "neck_rim_vertices": int(neck_rim_m.sum()),
            "lower_anchor_vertices": fb["lower_anchor_verts"],
            "lower_core_vertices": int(lower_m.sum()),
            "upper_hem_overlap_excluded_verts": fb["upper_hem_overlap_verts"],
            "lower_zone_counts": {zn: int(lower_zones_core[zn].sum()) for zn in LOWER_9_ZONES},
            "incomplete_regions": incomplete_regions,
        },
        "landmarks": fb["landmarks"],
        "checks": checks,
        "skipped_checks": skipped,
        "issues": issues,
        "warnings": warnings,
        "notes": [
            "오프라인 버퍼 감사 결과입니다. 인게임 동작 확인 전 완료로 선언하지 마세요.",
            "컴포넌트 분할 캐릭터(Torso/Legs/Arms 분리)는 해당 영역에 맞는 --scope upper|neck|lower를 지정하세요.",
        ] + (
            ["팔레트가 대상 Blend 버퍼 해시에 바인딩되지 않았습니다(target_buffer_bound=false; 동일 부위 내 국소 ID 스왑은 공간 검사만으로 100% 검출 불가하므로 동일 컴포넌트 해시 매칭 여부를 확인하세요)."]
            if not pal_meta.get("target_buffer_bound") else []
        ),
    }


# =============================================================================
# 7. 무팔레트 정수 그룹 추정 (--inspect-groups, O(V) 벡터화)
# =============================================================================

def inspect_vertex_groups_fullbody(
    pos_path: str | Path,
    blend_path: str | Path,
    *,
    ib_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    ib_format: str | None = None,
    draw_range: dict[str, Any] | None = None,
    group_id_filter: int | None = None,
    sort_by: str = "weight",
) -> dict[str, Any]:
    """무팔레트 모드: O(V) bincount 벡터화로 정수 버텍스 그룹 ID별 무게중심·범위·후보 역할을 추정한다."""
    p_pos, p_blend = Path(pos_path), Path(blend_path)
    p_ib = Path(ib_path) if ib_path else None
    p_prof = Path(profile_path) if profile_path else None
    hashes = {
        "pos_sha256": sha256_file(p_pos),
        "blend_sha256": sha256_file(p_blend),
        "ib_sha256": sha256_file(p_ib),
        "profile_sha256": sha256_file(p_prof),
    }
    try:
        prof = load_profile(p_prof, ib_format_override=ib_format, draw_range_override=draw_range)
        prep = _prepare_eval_buffers(p_pos, p_blend, prof, ib_path=p_ib, tex_path=None, tex_stride=None)
    except Exception as exc:
        return _make_invalid_report(str(exc), hashes, "inspect_groups", mode="inspect_groups")

    P, W_raw, I_raw = prep["P"], prep["W_raw"], prep["I_raw"]
    if not np.all(np.isfinite(W_raw)) or np.any(W_raw < 0.0):
        return _make_invalid_report("Non-finite or negative (< 0.0) weights in --inspect-groups.", hashes, "inspect_groups", mode="inspect_groups")
    ws = W_raw.sum(axis=1)
    if np.all(ws < 1e-6):
        return _make_invalid_report("All evaluated vertices have zero weight sum in --inspect-groups.", hashes, "inspect_groups", mode="inspect_groups")
    W_norm = np.where(ws[:, None] > 1e-12, W_raw / np.maximum(ws[:, None], 1e-12), 0.0)
    I_col, W_col = collapse_duplicate_bones(I_raw, W_norm)

    z_min, z_max = float(np.percentile(P[:, 2], 0.5)), float(np.percentile(P[:, 2], 99.5))
    if z_min < 0.30:
        z_base = z_min
        H = max(z_max - z_min, 1.62)
    else:
        z_base = 0.0
        H = max(z_max / 0.90 if z_max < 1.52 else z_max, 1.62)
    y_med = float(np.median(P[:, 1]))

    # O(V) 벡터화 집계 (np.unique + np.bincount)
    mask = (I_col >= 0) & (W_col > 1e-4)
    if not np.any(mask):
        return _make_invalid_report("No active vertex group weights > 1e-4.", hashes, "inspect_groups", mode="inspect_groups")
    v_idx, s_idx = np.nonzero(mask)
    gids_flat = I_col[v_idx, s_idx]
    w_flat = W_col[v_idx, s_idx]
    uids, inv = np.unique(gids_flat, return_inverse=True)
    k = len(uids)

    w_sum_g = np.bincount(inv, weights=w_flat, minlength=k)
    v_cnt_g = np.bincount(inv, minlength=k)
    wx_g = np.bincount(inv, weights=w_flat * P[v_idx, 0], minlength=k)
    wy_g = np.bincount(inv, weights=w_flat * P[v_idx, 1], minlength=k)
    wz_g = np.bincount(inv, weights=w_flat * P[v_idx, 2], minlength=k)

    max_w_g = np.zeros(k, dtype=np.float64)
    np.maximum.at(max_w_g, inv, w_flat)
    z_min_g = np.full(k, np.inf, dtype=np.float64)
    z_max_g = np.full(k, -np.inf, dtype=np.float64)
    np.minimum.at(z_min_g, inv, P[v_idx, 2])
    np.maximum.at(z_max_g, inv, P[v_idx, 2])

    groups = []
    for ci in range(k):
        gid = int(uids[ci])
        if group_id_filter is not None and gid != group_id_filter:
            continue
        wt = float(w_sum_g[ci])
        if wt <= 1e-4:
            continue
        cx, cy, cz = float(wx_g[ci] / wt), float(wy_g[ci] / wt), float(wz_g[ci] / wt)
        zr = (cz - z_base) / H
        sym = abs(cx) < 0.015
        side = "C" if sym else ("L" if cx > 0 else "R")
        if zr >= 0.84:
            role = "Head/Neck 후보" if sym else "Hair/Ear 후보"
        elif zr >= 0.72:
            role = "Spine2/Clavicle 중앙 후보" if sym else ("UpperArm/Shoulder 후보" if abs(cx) > 0.12 else ("Chest/Breast 후보" if cy < y_med - 0.03 else "Clavicle/Scapula 후보"))
        elif zr >= 0.59:
            role = "Spine/Spine1 후보" if sym else ("Forearm/Hand 후보" if abs(cx) > 0.18 else "Rib/Waist 후보")
        elif zr >= 0.45:
            role = "Bip001_Pelvis 후보" if sym else ("Pelvis_01(전면) 후보" if cy < y_med - 0.02 else ("Pelvis_04(후면) 후보" if cy > y_med + 0.02 else "Pelvis_02/Trochanter 후보"))
        else:
            role = "Thigh/RouTui/Calf 후보"
        groups.append({
            "group_id": gid,
            "weight_sum": round(wt, 3),
            "max_weight": round(float(max_w_g[ci]), 4),
            "vertex_count": int(v_cnt_g[ci]),
            "centroid_m": [round(cx, 4), round(cy, 4), round(cz, 4)],
            "z_range_m": [round(float(z_min_g[ci]), 4), round(float(z_max_g[ci]), 4)],
            "side_est": side,
            "candidate_role": role,
        })

    if sort_by == "id":
        groups.sort(key=lambda g: g["group_id"])
    else:
        groups.sort(key=lambda g: g["weight_sum"], reverse=True)

    if group_id_filter is not None and len(groups) == 0:
        return {
            "schema_version": SCHEMA_VERSION, "tool_version": TOOL_VERSION,
            "mode": "inspect_groups", "scope": "inspect_groups",
            "overall_status": STATUS_GROUP_NOT_FOUND,
            "reason_code": "GROUP_ID_NOT_FOUND",
            "ok": False, "read_only": True,
            "disclaimer": f"Requested --group-id {group_id_filter} was not found among active vertex groups (total_unique={k}).",
            "runtime_config": {
                "unit_scale_used": prep["unit_used"],
                "axis_flip": prof["axis_flip"],
                "ib_format_used": prep["ib_meta"]["ib_format"] if prep["ib_meta"] else None,
                "draw_range_applied": prep["draw_range_applied"],
            },
            "input_hashes": hashes,
            "unique_group_count": 0,
            "total_unique_groups_in_buffer": k,
            "groups": [],
        }

    return {
        "schema_version": SCHEMA_VERSION, "tool_version": TOOL_VERSION,
        "mode": "inspect_groups", "scope": "inspect_groups",
        "overall_status": STATUS_INSPECT_ONLY_ESTIMATED,
        "reason_code": "INSPECT_ONLY_ESTIMATED",
        "ok": True, "read_only": True,
        "disclaimer": "추정치입니다. 블렌더에서 [해당 컴포넌트 오브젝트 선택 -> Vertex Groups에서 번호 선택 -> Weight Paint로 분포 확인]으로 직접 검증하세요.",
        "runtime_config": {
            "unit_scale_used": prep["unit_used"],
            "axis_flip": prof["axis_flip"],
            "ib_format_used": prep["ib_meta"]["ib_format"] if prep["ib_meta"] else None,
            "draw_range_applied": prep["draw_range_applied"],
        },
        "input_hashes": hashes,
        "unique_group_count": len(groups),
        "groups": groups,
    }


# =============================================================================
# 8. 원자적 JSON 출력 & CLI 엔트리포인트
# =============================================================================

def atomic_write_json(out_path: Path, data: dict[str, Any], input_paths: list[Path | None], *, force: bool = False) -> None:
    """하드링크/samefile 덮어쓰기·ADS(:)·TOCTOU 경쟁 조건을 원천 차단하고 원자적으로 JSON을 게시한다."""
    raw_str = str(out_path)
    after_drive = raw_str[len(out_path.drive):] if out_path.drive else raw_str
    if ":" in after_drive or ":" in out_path.name:
        raise ValueError(f"Refusing --out-json with colon / alternate data stream path: {out_path}")
    if out_path.suffix.lower() != ".json":
        raise ValueError(f"Refusing --out-json without .json extension (prevents overwriting .ini/.buf assets): {out_path}")
    out_resolved = out_path.resolve()
    for inp in input_paths:
        if inp is None:
            continue
        if inp.resolve() == out_resolved:
            raise ValueError(f"Refusing to overwrite input path with --out-json: {out_path}")
        if out_path.exists() and inp.exists():
            try:
                is_same = os.path.samefile(out_path, inp)
            except OSError as exc:
                raise OSError(f"Cannot safely verify samefile status for --out-json ({out_path}): {exc}") from exc
            if is_same:
                raise ValueError(f"Refusing to overwrite hardlinked input file: {out_path}")
    if out_path.exists() and not force:
        raise ValueError(f"Refusing to overwrite existing file without --force: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".audit_tmp_", suffix=".json", dir=str(out_path.parent))
    tmp_path = Path(tmp_name)
    file_obj = None
    try:
        file_obj = os.fdopen(fd, "w", encoding="utf-8", newline="\n")
        fd = -1
        json.dump(data, file_obj, ensure_ascii=False, indent=2, allow_nan=False)
        file_obj.flush()
        os.fsync(file_obj.fileno())
        file_obj.close()
        file_obj = None
        if force:
            os.replace(tmp_path, out_path)
        else:
            # 커널 수준 원자적 배타 게시(TOCTOU 경쟁 차단: fsync 직후 동시 생성된 기존 파일 절대 덮어쓰지 않음!)
            try:
                os.link(tmp_path, out_path)
            except FileExistsError as exc:
                raise ValueError(f"Refusing to overwrite existing file without --force (concurrent creation): {out_path}") from exc
            except OSError:
                # 하드링크 미지원 파일시스템 폴백: O_CREAT|O_EXCL 배타 생성 + 전 바이트 완전 쓰기 + 실패 시 0바이트/부분 파일 즉시 정리 (Astra P1-2)
                payload_bytes = tmp_path.read_bytes()
                try:
                    ex_fd = os.open(str(out_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError as exc:
                    raise ValueError(f"Refusing to overwrite existing file without --force (concurrent creation): {out_path}") from exc
                wrote_ok = False
                try:
                    view = memoryview(payload_bytes)
                    written = 0
                    total = len(payload_bytes)
                    while written < total:
                        n_wr = os.write(ex_fd, view[written:])
                        if n_wr <= 0:
                            raise OSError(f"Short/zero write ({written}/{total} bytes) while publishing --out-json: {out_path}")
                        written += n_wr
                    os.fsync(ex_fd)
                    wrote_ok = True
                finally:
                    try:
                        os.close(ex_fd)
                    finally:
                        if not wrote_ok and out_path.exists():
                            try:
                                out_path.unlink()
                            except OSError:
                                pass
    finally:
        if file_obj is not None:
            try:
                file_obj.close()
            except OSError:
                pass
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ZZZ Full-Body Read-Only Forensic Auditor v2.9")
    ap.add_argument("--pos", required=True, help="Position.buf path")
    ap.add_argument("--blend", required=True, help="Blend.buf path")
    ap.add_argument("--palette", help="palette_to_bone.json path (omit with --inspect-groups)")
    ap.add_argument("--scope", choices=sorted(VALID_SCOPES), default=None, help="Audit scope: full|upper|neck|lower (default: full)")
    ap.add_argument("--tex", help="Optional Texcoord.buf path")
    ap.add_argument("--tex-stride", type=int, default=None, help="Optional explicit Texcoord stride (requires --tex)")
    ap.add_argument("--ib", help="Optional Index Buffer (.ib) path")
    ap.add_argument("--ib-format", choices=sorted(VALID_IB_FORMATS), default=None, help="Override IB format: auto|r16_uint|r32_uint")
    ap.add_argument("--draw-range", nargs=3, type=int, metavar=("FIRST_INDEX", "INDEX_COUNT", "BASE_VERTEX"), default=None, help="Explicit IB drawindexed range (requires --ib)")
    ap.add_argument("--face-pos", help="Optional Face Position.buf for direct Face<->Body seam weld check")
    ap.add_argument("--face-blend", help="Optional Face Blend.buf (requires --face-pos and --face-palette)")
    ap.add_argument("--face-palette", help="Optional Face palette_to_bone.json (requires --face-pos and --face-blend)")
    ap.add_argument("--ref-body-pos", help="Optional official vanilla Body Position.buf to disambiguate tall rear neck walls (requires --face-pos)")
    ap.add_argument("--profile", help="Optional layout/threshold JSON profile")
    ap.add_argument("--strict-zero-tier1", action="store_true", help="Strict FAIL if any Pelvis_01 > 1e-6 on body_core")
    ap.add_argument("--inspect-groups", action="store_true", help="Palette-less integer vertex group role estimator")
    ap.add_argument("--group-id", type=int, default=None, help="Filter single group ID in --inspect-groups")
    ap.add_argument("--sort-by", choices=("weight", "id"), default="weight", help="Sort order in --inspect-groups")
    ap.add_argument("--top", type=int, default=40, help="Rows to print in --inspect-groups (0 = all)")
    ap.add_argument("--out-json", help="Optional .json report output path (never overwrites inputs; existing .json requires --force)")
    ap.add_argument("--force", action="store_true", help="Allow --out-json to overwrite an existing non-input .json file")
    args = ap.parse_args(argv)

    dr_override = None
    if args.draw_range is not None:
        dr_override = {"first_index": args.draw_range[0], "index_count": args.draw_range[1], "base_vertex": args.draw_range[2]}

    if args.inspect_groups:
        bad_opts = []
        if args.palette: bad_opts.append("--palette")
        if args.scope is not None: bad_opts.append("--scope")
        if args.tex: bad_opts.append("--tex")
        if args.tex_stride is not None: bad_opts.append("--tex-stride")
        if args.strict_zero_tier1: bad_opts.append("--strict-zero-tier1")
        if args.face_pos or args.face_blend or args.face_palette or args.ref_body_pos: bad_opts.append("--face-*/--ref-body-pos")
        if bad_opts:
            ap.error(f"Audit-only options cannot be combined with --inspect-groups: {', '.join(bad_opts)}")
        rep = inspect_vertex_groups_fullbody(
            args.pos, args.blend, ib_path=args.ib, profile_path=args.profile,
            ib_format=args.ib_format, draw_range=dr_override,
            group_id_filter=args.group_id, sort_by=args.sort_by,
        )
    else:
        if args.group_id is not None:
            ap.error("--group-id is only valid with --inspect-groups.")
        if args.tex_stride is not None and not args.tex:
            ap.error("--tex-stride requires --tex.")
        if (args.face_blend is not None) != (args.face_palette is not None):
            ap.error("--face-blend and --face-palette must be supplied together.")
        if (args.face_blend or args.face_palette) and not args.face_pos:
            ap.error("--face-blend/--face-palette require --face-pos.")
        if args.ref_body_pos and not args.face_pos:
            ap.error("--ref-body-pos requires --face-pos.")
        eff_scope = args.scope or "full"
        if (args.face_pos or args.face_blend or args.face_palette or args.ref_body_pos) and eff_scope not in ("full", "neck"):
            ap.error(f"--face-*/--ref-body-pos options cannot be combined with --scope {eff_scope}.")
        if not args.palette:
            ap.error("--palette is required unless --inspect-groups is specified.")
        rep = audit_full_body(
            args.pos, args.blend, args.palette,
            scope=eff_scope,
            tex_path=args.tex, ib_path=args.ib, profile_path=args.profile,
            tex_stride=args.tex_stride, ib_format=args.ib_format, draw_range=dr_override,
            face_pos_path=args.face_pos, face_blend_path=args.face_blend, face_palette_path=args.face_palette,
            ref_body_pos_path=args.ref_body_pos,
            strict_zero_tier1=args.strict_zero_tier1,
        )

    print(f"[{rep['overall_status']}] mode={rep.get('mode')} scope={rep.get('scope')} rig={rep.get('rig_generation', '-')} reason={rep.get('reason_code', '-')}")
    if rep.get("region_status"):
        rstr = " ".join(f"{k}={v}" for k, v in rep["region_status"].items())
        print(f"  regions: {rstr}")
    if rep.get("mode") == "inspect_groups":
        if rep.get("ok"):
            print(f"  guide: {rep.get('disclaimer', '')}")
            rows = rep.get("groups", [])
            lim = len(rows) if args.top <= 0 else min(args.top, len(rows))
            print(f"  unique_groups={len(rows)} (showing {lim}, sort={args.sort_by}, unit=meters)")
            print(f"  {'ID':>4}  {'Side':<4}  {'Verts':>6}  {'W_sum':>8}  {'MaxW':>5}  {'Centroid (X, Y, Z) m':<26}  {'Z_range m':<15}  Candidate Role")
            for g in rows[:lim]:
                cx, cy, cz = g["centroid_m"]
                z0, z1 = g["z_range_m"]
                print(f"  {g['group_id']:>4}  {g['side_est']:<4}  {g['vertex_count']:>6}  {g['weight_sum']:>8.1f}  {g['max_weight']:>5.2f}  ({cx:+.3f}, {cy:+.3f}, {cz:+.3f})  [{z0:.2f}..{z1:.2f}]    {g['candidate_role']}")
        else:
            reason_msg = rep.get("disclaimer") or "; ".join(rep.get("issues", [])) or "No matching groups."
            print(f"  reason: {reason_msg}")
    else:
        for k, v in rep.get("checks", {}).items():
            print(f"  - {k:<34} {v['status']:<14} {v['summary']}")

    if args.out_json:
        inputs = [Path(x) for x in (args.pos, args.blend, args.palette, args.tex, args.ib, args.profile, args.face_pos, args.face_blend, args.face_palette, args.ref_body_pos) if x]
        # Body/Face 양쪽의 자동 읽기 동반 dump_map_report.json을 성공·오류 무관하게 덮어쓰기 보호!
        for ap_str in rep.get("auto_read_inputs", []):
            inputs.append(Path(ap_str))
        for pal_arg in (args.palette, args.face_palette):
            if pal_arg:
                sib = Path(pal_arg).parent / "dump_map_report.json"
                if sib.exists():
                    inputs.append(sib)
        try:
            atomic_write_json(Path(args.out_json), rep, inputs, force=args.force)
        except (ValueError, OSError) as exc:
            print(f"[OUT_JSON_REFUSED] {exc}", file=sys.stderr)
            return 1

    return 0 if rep.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
