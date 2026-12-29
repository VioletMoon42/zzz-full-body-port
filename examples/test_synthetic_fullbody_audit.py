#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""100% 합성 버퍼 기반 ZZZ 전신 통합 감사기 v2.9 회귀 테스트 (71개 시나리오).

원본 게임/모드 에셋을 단 1바이트도 사용하지 않고 임시 디렉터리에서 수학적 합성 버퍼를
생성해 상체·목(경사진 열린 경계 루프 & Face↔Body 직접 용접 포함)·하체·팔레트 공간 검증·
엣지 길이 정규화 L1·IB 모호성·보안·CLI를 검증한다.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import audit_full_body as afb  # noqa: E402


def _make_fullbody_fixture(
    tmp: Path,
    tag: str,
    *,
    legacy: bool = False,
    upper_only: bool = False,
    add_fixn: bool = False,
    pelvis01_w: float = 0.05,
    neck_head_pct: float = 1.0,
    neck_color_a: int = 255,
    drop_clav_aux_l: bool = False,
    drop_clav_aux_r: bool = False,
    drop_twist_l: bool = False,
    drop_twist_r: bool = False,
    color_b_val: int = 0,
    r_zero_bad_gba: bool = False,
    corrupt_uint32: bool = False,
    add_signaling_nan_outside_draw: bool = False,
    add_unref_zero_weight: bool = False,
    add_ref_zero_weight: bool = False,
    tiny_negative_w: bool = False,
    invert_palette_z: bool = False,
    add_detached_horn: bool = False,
    slanted_neck_mm: float = 0.0,
    jacket_hem_at_pelvis: bool = False,
    lower_lr_only_n: int | None = None,
    ib_format: str = "r32",
) -> dict[str, Any]:
    if legacy:
        pal = {
            0: "Bip001 Pelvis", 1: "Pelvis_L", 2: "Pelvis_R", 3: "Thigh_fix01_L", 17: "Thigh_fix01_R",
            4: "Bip001 L Thigh", 5: "Bip001 R Thigh", 6: "Bip001 Spine", 7: "Bip001 Spine1",
            8: "Bip001 Spine2", 9: "Bip001 L Clavicle", 10: "Bip001 R Clavicle",
            11: "Bip001 L UpperArm", 12: "Bip001 R UpperArm",
            13: "Skn_L_UpArm_Twist01", 14: "Skn_R_UpArm_Twist01",
            15: "Bip001 Neck", 16: "Bip001 Head",
        }
    elif upper_only:
        pal = {
            6: "Bip001 Spine", 7: "Bip001 Spine1", 8: "Bip001 Spine2",
            9: "Bip001 L Clavicle", 10: "Bip001 R Clavicle",
            11: "Skn_L_Clavicle_A", 12: "Skn_R_Clavicle_A",
            13: "Bip001 L UpperArm", 14: "Bip001 R UpperArm",
            15: "Skn_L_UpArm_Twist01", 16: "Skn_R_UpArm_Twist01",
        }
    else:
        pal = {
            0: "Bip001 Pelvis", 1: "Skn_L_Pelvis_01", 2: "Skn_R_Pelvis_01",
            3: "Skn_L_Pelvis_04", 4: "Skn_R_Pelvis_04",
            5: "Bip001 L Thigh", 6: "Bip001 R Thigh",
            7: "Skn_L_RouTui", 8: "Skn_R_RouTui",
            9: "Skn_L_Pelvis_FixN",
            10: "Bip001 Spine", 11: "Bip001 Spine1", 12: "Bip001 Spine2",
            13: "Bip001 L Clavicle", 14: "Bip001 R Clavicle",
            15: "Skn_L_Clavicle_A", 16: "Skn_R_Clavicle_A",
            17: "Bip001 L UpperArm", 18: "Bip001 R UpperArm",
            19: "Skn_L_UpArm_Twist01", 20: "Skn_R_UpArm_Twist01",
            21: "Bip001 Neck", 22: "Bip001 Head",
        }

    if invert_palette_z and not upper_only and not legacy:
        pal[0], pal[22] = pal[22], pal[0]  # Pelvis <-> Head 맞바꿈!

    P_list, I_list, W_list, C_list = [], [], [], []
    tris = []

    def add_strip(pts, bi_row, bw_row, col_row):
        base = len(P_list)
        for p in pts:
            P_list.append(p)
            I_list.append(list(bi_row))
            W_list.append(list(bw_row))
            C_list.append(list(col_row))
        for k in range(len(pts) - 2):
            tris.append((base + k, base + k + 1, base + k + 2))
        return base

    c_clean = [100, 128, color_b_val, 0]

    # 1) 하체 (z_pelvis ~ 0.90, y_center ~ 0.00, 앞 y=-0.06, 뒤 y=+0.08)
    if not upper_only:
        if lower_lr_only_n is not None:
            # 중앙선(x=0) 위주 + 극소수 외측 정점 (표본 부족 테스트)
            xs_front = [0.0] * (12 - lower_lr_only_n) + [0.05] * lower_lr_only_n
            add_strip([[xs_front[i], -0.06, 0.85 + 0.004 * i] for i in range(12)], [0, 6, 7, 1], [0.40, 0.30, 0.25, 0.05], c_clean)
            add_strip([[0.0, 0.08, 0.85 + 0.004 * i] for i in range(12)], [0, 3, 5, 7], [0.22, 0.28, 0.35, 0.15], c_clean)
            add_strip([[0.0, 0.06, 0.80 + 0.002 * i] for i in range(12)], [5, 7, 3, 0], [0.50, 0.35, 0.10, 0.05], c_clean)
        elif legacy:
            add_strip([[0.05, -0.06, 0.85 + 0.004 * i] for i in range(12)], [0, 1, 4, 3], [0.40, 0.20, 0.25, 0.15], c_clean)
            add_strip([[-0.05, -0.06, 0.85 + 0.004 * i] for i in range(12)], [0, 2, 5, 17], [0.40, 0.20, 0.25, 0.15], c_clean)
            add_strip([[0.06, 0.08, 0.85 + 0.004 * i] for i in range(12)], [0, 1, 4, 3], [0.30, 0.30, 0.25, 0.15], c_clean)
            add_strip([[0.06, 0.06, 0.80 + 0.002 * i] for i in range(12)], [4, 3, 1, 0], [0.40, 0.30, 0.20, 0.10], c_clean)
        else:
            # CROTCH_FRONT (y = -0.06 < y_center - 0.015)
            cf_i = [0, 9 if add_fixn else 5, 7, 1]
            rem = 1.0 - pelvis01_w
            cf_w = [round(rem * 0.40, 6), round(rem * 0.35, 6), round(rem * 0.25, 6), pelvis01_w]
            add_strip([[0.05, -0.06, 0.85 + 0.004 * i] for i in range(12)], cf_i, cf_w, c_clean)
            add_strip([[-0.05, -0.06, 0.85 + 0.004 * i] for i in range(12)], [0, 6, 8, 2], cf_w, c_clean)
            # BUTT_MID (y = +0.08 > y_center + 0.030)
            add_strip([[0.06, 0.08, 0.85 + 0.004 * i] for i in range(12)], [0, 3, 5, 7], [0.22, 0.28, 0.35, 0.15], c_clean)
            add_strip([[-0.06, 0.08, 0.85 + 0.004 * i] for i in range(12)], [0, 4, 6, 8], [0.22, 0.28, 0.35, 0.15], c_clean)
            # BUTT_FOLD (z = 0.790 ~ 0.801, y = +0.06 -> 12/12 전원 BUTT_FOLD 내부!)
            add_strip([[0.06, 0.06, 0.790 + 0.001 * i] for i in range(12)], [5, 7, 3, 0], [0.50, 0.35, 0.10, 0.05], c_clean)
            if r_zero_bad_gba:
                # R=0 차단 정점에만 이상 GBA 삽입 (활성 R>0 통계는 깨끗해야 함!)
                add_strip([[0.05, 0.07, 0.86 + 0.002 * i] for i in range(6)], [0, 3, 5, 7], [0.25, 0.25, 0.25, 0.25], [0, 255, 1, 50])

    # 2) 상체 Spine2 + L/R 어깨·팔 외측
    if upper_only:
        sp0_id, sp1_id, sp2_id = 6, 7, 8
        cl_l, cl_r, ca_l_id, ca_r_id = 9, 10, 11, 12
        ua_l, ua_r, tw_l_id, tw_r_id = 13, 14, 15, 16
    elif legacy:
        sp0_id, sp1_id, sp2_id = 6, 7, 8
        cl_l, cl_r, ca_l_id, ca_r_id = 9, 10, 9, 10
        ua_l, ua_r, tw_l_id, tw_r_id = 11, 12, 13, 14
    else:
        sp0_id, sp1_id, sp2_id = 10, 11, 12
        cl_l, cl_r, ca_l_id, ca_r_id = 13, 14, 15, 16
        ua_l, ua_r, tw_l_id, tw_r_id = 17, 18, 19, 20

    ca_l = cl_l if drop_clav_aux_l else ca_l_id
    ca_r = cl_r if drop_clav_aux_r else ca_r_id
    tw_l = ua_l if drop_twist_l else tw_l_id
    tw_r = ua_r if drop_twist_r else tw_r_id

    if legacy:
        sp2_base = add_strip([[0.02, -0.04, 1.14 + 0.004 * i] for i in range(12)], [sp2_id, cl_l, cl_r, sp1_id], [0.50, 0.20, 0.15, 0.15], c_clean)
        add_strip([[0.16, 0.01, 1.20 + 0.004 * i] for i in range(12)], [sp2_id, cl_l, ua_l, tw_l], [0.20, 0.25, 0.30, 0.25], c_clean)
        add_strip([[-0.16, 0.01, 1.20 + 0.004 * i] for i in range(12)], [sp2_id, cl_r, ua_r, tw_r], [0.20, 0.25, 0.30, 0.25], c_clean)
    else:
        sp2_base = add_strip([[0.02, -0.04, 1.14 + 0.004 * i] for i in range(12)], [sp2_id, cl_l, ca_l, sp1_id], [0.50, 0.20, 0.15, 0.15], c_clean)
        add_strip([[0.16, 0.01, 1.20 + 0.004 * i] for i in range(12)], [cl_l, ca_l, ua_l, tw_l], [0.25, 0.20, 0.30, 0.25], c_clean)
        add_strip([[-0.16, 0.01, 1.20 + 0.004 * i] for i in range(12)], [cl_r, ca_r, ua_r, tw_r], [0.25, 0.20, 0.30, 0.25], c_clean)

    if jacket_hem_at_pelvis:
        # 골반 높이에 걸친 상체 자켓 자락 (Spine+Spine1+Spine2+Clavicle 100%)
        add_strip([[0.05, -0.06, 0.85 + 0.004 * i] for i in range(12)], [sp0_id, sp1_id, sp2_id, cl_l], [0.25, 0.25, 0.25, 0.25], c_clean)
        add_strip([[0.06, 0.08, 0.85 + 0.004 * i] for i in range(12)], [sp0_id, sp1_id, sp2_id, cl_l], [0.25, 0.25, 0.25, 0.25], c_clean)

    # 3) 목 기둥 + Head↔Body 가면 링 (실제 게임과 동일한 닫힌 원통 튜브 -> 최상단 12점 림만 열린 경계!)
    neck_rim_pts = []
    if not upper_only:
        nk_id = 15 if legacy else 21
        hd_id = 16 if legacy else 22
        if not add_detached_horn:
            n_seg = 12
            ang = [2.0 * np.pi * i / n_seg for i in range(n_seg)]
            def _add_ring(z_base: float, rad: float, slant_mm: float, bi_row, bw_row, col_row):
                base = len(P_list)
                pts = []
                for a in ang:
                    # 뒤(+Y: sin>0)/옆으로 갈수록 z가 올라가는 실제 ZZZ 턱~귀 경사 구현
                    dz = (slant_mm / 1000.0) * (0.5 * (np.sin(a) + 1.0))
                    p = [rad * float(np.cos(a)), rad * float(np.sin(a)), z_base + dz]
                    pts.append(p)
                    P_list.append(p)
                    I_list.append(list(bi_row))
                    W_list.append(list(bw_row))
                    C_list.append(list(col_row))
                return base, pts

            def _stitch_rings(b0: int, b1: int):
                for i in range(n_seg):
                    inext = (i + 1) % n_seg
                    tris.append((b0 + i, b0 + inext, b1 + i))
                    tris.append((b0 + inext, b1 + inext, b1 + i))

            r0, _ = _add_ring(1.310, 0.032, 0.0, [nk_id, sp2_id, cl_l, hd_id], [0.65, 0.15, 0.05, 0.15], [100, 128, 0, 0])
            r1, _ = _add_ring(1.335, 0.031, slant_mm=slanted_neck_mm * 0.35, bi_row=[nk_id, hd_id, sp2_id, 0], bw_row=[0.60, 0.35, 0.05, 0.0], col_row=[100, 128, 0, 96])
            h_mid = 0.72 if neck_head_pct >= 0.72 else neck_head_pct
            r2, _ = _add_ring(1.360, 0.030, slant_mm=slanted_neck_mm * 0.70, bi_row=[hd_id, nk_id, 0, 0], bw_row=[h_mid, 1.0 - h_mid, 0.0, 0.0], col_row=[100, 128, 0, 192])
            r3, rim_pts = _add_ring(1.385, 0.030, slant_mm=slanted_neck_mm, bi_row=[hd_id, nk_id, 0, 0], bw_row=[neck_head_pct, 1.0 - neck_head_pct, 0.0, 0.0], col_row=[100, 128, 0, neck_color_a])
            neck_rim_pts = rim_pts
            _stitch_rings(r0, r1)
            _stitch_rings(r1, r2)
            _stitch_rings(r2, r3)
            # 몸통(Spine2) -> 목 하단(r0) IB 연결!
            tris.append((sp2_base + 11, r0, r0 + 1))
        else:
            # YuzuhaLegs 뿔(角) / Hair 장식물 패턴: Neck 6개는 아래(1.32m), 분리된 뿔 40개는 위(1.55m, IB 미연결!)
            add_strip([[0.02 * np.cos(i), 0.02 * np.sin(i), 1.32 + 0.002 * i] for i in range(6)], [nk_id, sp2_id, 0, 0], [0.70, 0.30, 0.0, 0.0], [100, 128, 0, 0])
            # 뿔은 Head 100%이지만 Neck과 단절되어 있고 z=1.55m로 높음!
            add_strip([[0.04 * np.cos(i), 0.04 * np.sin(i), 1.55 + 0.001 * i] for i in range(40)], [hd_id, 0, 0, 0], [1.0, 0.0, 0.0, 0.0], [100, 128, 0, 0])

    n_valid = len(P_list)

    if add_ref_zero_weight:
        idx0 = len(P_list)
        for k in range(3):
            P_list.append([0.05, -0.05, 0.87 + 0.001 * k])
            I_list.append([0, 0, 0, 0])
            W_list.append([0.0, 0.0, 0.0, 0.0] if k == 0 else [1.0, 0.0, 0.0, 0.0])
            C_list.append(c_clean)
        tris.append((idx0, idx0 + 1, idx0 + 2))

    if add_unref_zero_weight:
        # IB에 포함되지 않는 고아 0-가중치 정점
        P_list.append([0.0, 0.0, 0.90])
        I_list.append([0, 0, 0, 0])
        W_list.append([0.0, 0.0, 0.0, 0.0])
        C_list.append(c_clean)

    if add_signaling_nan_outside_draw:
        P_list.append([0.0, 0.0, 0.0])  # 나중에 원시 바이트에 signaling NaN 0x7f800001 기록!
        I_list.append([0, 0, 0, 0])
        W_list.append([1.0, 0.0, 0.0, 0.0])
        C_list.append(c_clean)

    P = np.array(P_list, dtype=np.float32)
    P_buf = P.copy()
    P_buf[:, 0] *= -1.0  # ZZZ axis_flip [-1, 1, 1]
    N_buf = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P), 1))
    T_buf = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P), 1))
    pos_arr = np.concatenate([P_buf, N_buf, T_buf], axis=1).astype(np.float32)
    pos_raw = bytearray(pos_arr.tobytes())
    if add_signaling_nan_outside_draw:
        # 마지막 정점 X좌표에 IEEE-754 float32 signaling NaN (0x7f800001) 직접 주입!
        off = (len(P) - 1) * 40
        pos_raw[off:off + 4] = struct.pack("<I", 0x7F800001)

    W_arr = np.array(W_list, dtype=np.float32)
    I_arr = np.array(I_list, dtype=np.uint32)
    if corrupt_uint32:
        I_arr[0, 3] = 4294967295
        W_arr[0, 0] += W_arr[0, 3]
        W_arr[0, 3] = 0.0
    if tiny_negative_w:
        W_arr[0, 3] = np.float32(-5e-7)

    blend_bytes = bytearray()
    for i in range(len(P)):
        blend_bytes += W_arr[i].tobytes() + I_arr[i].tobytes()

    tex_bytes = bytearray()
    for c in C_list:
        tex_bytes += bytes(c) + bytes(16)  # 20B stride (4B aligned)

    ib_dtype = np.uint16 if ib_format == "r16" else np.uint32
    ib_arr = np.array(tris, dtype=ib_dtype).ravel()

    d = tmp / tag
    d.mkdir(parents=True, exist_ok=True)
    p_pos = d / "Pos.buf"; p_pos.write_bytes(bytes(pos_raw))
    p_bl = d / "Blend.buf"; p_bl.write_bytes(bytes(blend_bytes))
    p_tx = d / "Tex.buf"; p_tx.write_bytes(bytes(tex_bytes))
    p_ib = d / "Mesh.ib"; p_ib.write_bytes(ib_arr.tobytes())
    p_pal = d / "pal.json"; p_pal.write_text(json.dumps({str(k): v for k, v in pal.items()}), encoding="utf-8")
    return {
        "dir": d, "pos": p_pos, "blend": p_bl, "tex": p_tx, "ib": p_ib, "pal": p_pal,
        "n_tris": len(tris), "n_valid": n_valid, "neck_rim_pts": neck_rim_pts,
    }


def _make_face_fixture(d: Path, rim_pts: list[list[float]], *, gap_z_mm: float = 0.0, head_w: float = 1.0) -> dict[str, Path]:
    P = np.array([[p[0], p[1], p[2] + gap_z_mm / 1000.0] for p in rim_pts], dtype=np.float32)
    P[:, 0] *= -1.0
    N = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P), 1))
    T = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P), 1))
    pos = np.concatenate([P, N, T], axis=1).astype(np.float32)
    W = np.tile(np.array([head_w, 1.0 - head_w, 0.0, 0.0], dtype=np.float32), (len(P), 1))
    I = np.tile(np.array([0, 1, 0, 0], dtype=np.uint32), (len(P), 1))
    bl = bytearray()
    for i in range(len(P)):
        bl += W[i].tobytes() + I[i].tobytes()
    fp = d / "FacePos.buf"; fp.write_bytes(pos.tobytes())
    fb = d / "FaceBlend.buf"; fb.write_bytes(bytes(bl))
    fpal = d / "face_pal.json"; fpal.write_text(json.dumps({"0": "Bip001 Head", "1": "Bip001 Neck"}), encoding="utf-8")
    return {"face_pos": fp, "face_blend": fb, "face_pal": fpal}


class TestFullBodyAuditorV21(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_01_clean_modern_fullbody_pass(self):
        fx = _make_fullbody_fixture(self.tmp, "t01")
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["overall_status"], "PASS", rep)
        self.assertEqual(rep["rig_generation"], "skn_pelvis_modern")
        self.assertEqual(rep["region_status"], {"upper": "PASS", "neck": "PASS", "lower": "PASS"})
        # Astra P0 #2: 하체 핵심 3종이 NOT_EVALUATED가 아니라 실제로 PASS 되었음을 직접 단언!
        self.assertGreaterEqual(rep["coverage"]["lower_zone_counts"]["CROTCH_FRONT"], 10)
        self.assertGreaterEqual(rep["coverage"]["lower_zone_counts"]["BUTT_MID"], 10)
        self.assertGreaterEqual(rep["coverage"]["lower_zone_counts"]["BUTT_FOLD"], 10)
        self.assertEqual(rep["checks"]["tier1_pelvis_01"]["status"], "PASS")
        self.assertEqual(rep["checks"]["tier2_pelvis_04_volume"]["status"], "PASS")
        self.assertEqual(rep["checks"]["tier4_routui_shake_volume"]["status"], "PASS")

    def test_02_pelvis_fixn_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t02", add_fixn=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["overall_status"], "FAIL")
        self.assertEqual(rep["checks"]["tier1_pelvis_fixn"]["status"], "FAIL")

    def test_03_pelvis01_30pct_warn_default_and_fail_strict(self):
        fx = _make_fullbody_fixture(self.tmp, "t03", pelvis01_w=0.30)
        # v2.5: 공식 순정 신형 평균 31.6%이므로 기본 모드에서는 참고 WARN, --strict-zero-tier1에서만 FAIL!
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["overall_status"], "WARN")
        self.assertEqual(rep["checks"]["tier1_pelvis_01"]["status"], "WARN")
        rep_s = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full", strict_zero_tier1=True)
        self.assertEqual(rep_s["overall_status"], "FAIL")
        self.assertEqual(rep_s["checks"]["tier1_pelvis_01"]["status"], "FAIL")

    def test_04_upper_only_strict_pelvis01_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t04", upper_only=True)
        # 상체 단독 팔레트에 Pelvis_01을 추가하고 1정점에 15% 부여 + strict_zero_tier1=True -> FAIL!
        pal = json.loads(fx["pal"].read_text(encoding="utf-8"))
        pal["99"] = "Skn_L_Pelvis_01"
        fx["pal"].write_text(json.dumps(pal), encoding="utf-8")
        bb = bytearray(fx["blend"].read_bytes())
        w0 = np.array([0.50, 0.20, 0.15, 0.15], dtype=np.float32)
        i0 = np.array([8, 9, 11, 99], dtype=np.uint32)
        bb[0:32] = w0.tobytes() + i0.tobytes()
        fx["blend"].write_bytes(bytes(bb))
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="full", strict_zero_tier1=True)
        self.assertEqual(rep["overall_status"], "FAIL")
        self.assertEqual(rep["checks"]["tier1_pelvis_01"]["status"], "FAIL")

    def test_05_upper_only_scope_full_inconclusive(self):
        fx = _make_fullbody_fixture(self.tmp, "t05", upper_only=True)
        rep_full = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep_full["overall_status"], "INCONCLUSIVE")
        self.assertFalse(rep_full["ok"])
        self.assertEqual(rep_full["region_status"]["upper"], "PASS")
        self.assertEqual(rep_full["region_status"]["neck"], "NOT_EVALUATED")
        self.assertEqual(rep_full["region_status"]["lower"], "NOT_EVALUATED")
        # 명시적 --scope upper는 PASS!
        rep_up = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="upper")
        self.assertEqual(rep_up["overall_status"], "PASS")
        self.assertTrue(rep_up["ok"])

    def test_06_jacket_hem_at_pelvis_no_lower_false_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t06", upper_only=True, jacket_hem_at_pelvis=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["checks"]["spine_lower_bleed"]["status"], "NOT_EVALUATED")
        self.assertNotEqual(rep["overall_status"], "FAIL")

    def test_07_hair_horn_detached_not_neck_rim(self):
        fx = _make_fullbody_fixture(self.tmp, "t07", add_detached_horn=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="neck")
        # 분리된 뿔(z=1.56m)이 목 림으로 오인되면 안 됨!
        self.assertEqual(rep["checks"]["neck_rim_head_weight"]["status"], "NOT_EVALUATED")
        self.assertEqual(rep["overall_status"], "INCONCLUSIVE")

    def test_08_neck_seam_head_mismatch_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t08", neck_head_pct=0.3)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="neck")
        self.assertEqual(rep["overall_status"], "FAIL")
        self.assertEqual(rep["checks"]["neck_rim_head_weight"]["status"], "FAIL")

    def test_09_face_pos_direct_weld_pass_and_gap_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t09")
        ff_ok = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        rep_ok = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff_ok["face_pos"], face_blend_path=ff_ok["face_blend"], face_palette_path=ff_ok["face_pal"],
            scope="neck",
        )
        self.assertEqual(rep_ok["checks"]["face_body_seam_weld"]["status"], "PASS")
        self.assertEqual(rep_ok["checks"]["face_body_seam_weld"]["metrics"]["seam_weight_l1_mean"], 0.0)

        # 5mm 틈새 -> FAIL!
        ff_gap = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=5.0, head_w=1.0)
        rep_gap = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff_gap["face_pos"], scope="neck",
        )
        self.assertEqual(rep_gap["checks"]["face_body_seam_weld"]["status"], "FAIL")

    def test_10_neck_color_a_strength_distinguished(self):
        fx0 = _make_fullbody_fixture(self.tmp, "t10_a0", neck_color_a=0)
        rep0 = afb.audit_full_body(fx0["pos"], fx0["blend"], fx0["pal"], tex_path=fx0["tex"], ib_path=fx0["ib"], scope="neck")
        self.assertEqual(rep0["checks"]["neck_color_a_transition"]["status"], "WARN")
        self.assertIn("MISSING_NECK_COLOR_A_MASK", rep0["checks"]["neck_color_a_transition"]["summary"])

        # A=1 전부 채운 꼼수 -> A>0=100%여도 WEAK_NECK_COLOR_A_STRENGTH WARN!
        fx1 = _make_fullbody_fixture(self.tmp, "t10_a1", neck_color_a=1)
        rep1 = afb.audit_full_body(fx1["pos"], fx1["blend"], fx1["pal"], tex_path=fx1["tex"], ib_path=fx1["ib"], scope="neck")
        self.assertEqual(rep1["checks"]["neck_color_a_transition"]["status"], "WARN")
        self.assertIn("WEAK_NECK_COLOR_A_STRENGTH", rep1["checks"]["neck_color_a_transition"]["summary"])

    def test_11_asymmetric_left_drop_clavicle_and_twist_warn(self):
        fx = _make_fullbody_fixture(self.tmp, "t11", drop_clav_aux_l=True, drop_twist_l=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="upper")
        self.assertEqual(rep["checks"]["upper_clavicle_aux_preservation"]["status"], "WARN")
        self.assertIn("ASYMMETRIC_LOW_CLAVICLE_AUX", rep["checks"]["upper_clavicle_aux_preservation"]["summary"])
        self.assertEqual(rep["checks"]["upper_arm_twist_preservation"]["status"], "WARN")
        self.assertIn("ASYMMETRIC_LOW_ARM_TWIST", rep["checks"]["upper_arm_twist_preservation"]["summary"])

    def test_12_color_b_bit5_fail_vs_b1_warn_and_r_split(self):
        fx32 = _make_fullbody_fixture(self.tmp, "t12_b32", color_b_val=32)
        rep32 = afb.audit_full_body(fx32["pos"], fx32["blend"], fx32["pal"], tex_path=fx32["tex"], ib_path=fx32["ib"], scope="lower")
        self.assertEqual(rep32["checks"]["vcolor_lower_hygiene"]["status"], "FAIL")
        self.assertIn("BODY_COLOR_B_BIT5_SET", rep32["checks"]["vcolor_lower_hygiene"]["summary"])

        # B=1 100% (> color_b_gt0_fail_pct 5%) -> FAIL (BODY_COLOR_B_EXCESSIVE)
        fx1_all = _make_fullbody_fixture(self.tmp, "t12_b1_all", color_b_val=1)
        rep1_all = afb.audit_full_body(fx1_all["pos"], fx1_all["blend"], fx1_all["pal"], tex_path=fx1_all["tex"], ib_path=fx1_all["ib"], scope="lower")
        self.assertEqual(rep1_all["checks"]["vcolor_lower_hygiene"]["status"], "FAIL")
        self.assertIn("BODY_COLOR_B_EXCESSIVE", rep1_all["checks"]["vcolor_lower_hygiene"]["summary"])

        # B=1 소수(2/60=3.3%) + B=32 미소(0%) -> WARN (BODY_COLOR_B_NONZERO), NO_BIT5 오출력 금지
        fx1_w = _make_fullbody_fixture(self.tmp, "t12_b1_warn", color_b_val=0)
        tb = bytearray(fx1_w["tex"].read_bytes())
        tb[2] = 1; tb[20 + 2] = 1  # 2 verts B=1 (3.33% in lower 60 verts)
        fx1_w["tex"].write_bytes(bytes(tb))
        rep1_w = afb.audit_full_body(fx1_w["pos"], fx1_w["blend"], fx1_w["pal"], tex_path=fx1_w["tex"], ib_path=fx1_w["ib"], scope="lower")
        self.assertEqual(rep1_w["checks"]["vcolor_lower_hygiene"]["status"], "WARN")
        self.assertIn("BODY_COLOR_B_NONZERO", rep1_w["checks"]["vcolor_lower_hygiene"]["summary"])
        self.assertNotIn("NO_BIT5", rep1_w["checks"]["vcolor_lower_hygiene"]["summary"])

        # R=0 정점에만 이상 GBA 배치 -> active_r_gt0 블록과 all 블록이 명확히 분리되어야 함!
        fxr = _make_fullbody_fixture(self.tmp, "t12_rsplit", r_zero_bad_gba=True)
        reprs = afb.audit_full_body(fxr["pos"], fxr["blend"], fxr["pal"], tex_path=fxr["tex"], ib_path=fxr["ib"], scope="lower")
        met = reprs["checks"]["vcolor_lower_hygiene"]["metrics"]
        self.assertEqual(met["active_r_gt0"]["G_127_128_pct"], 100.0)
        self.assertEqual(met["active_r_gt0"]["B_gt_0_pct"], 0.0)
        self.assertLess(met["all"]["G_127_128_pct"], 100.0)

    def test_13_legacy_rig_skips_modern_pelvis_safely(self):
        fx = _make_fullbody_fixture(self.tmp, "t13", legacy=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["rig_generation"], "legacy_pelvis_lr")
        self.assertEqual(rep["checks"]["tier1_pelvis_01"]["status"], "NOT_EVALUATED")
        self.assertEqual(rep["overall_status"], "PASS")

    def test_14_mixed_rig_unsupported_and_arms_only_upper(self):
        fx = _make_fullbody_fixture(self.tmp, "t14")
        pal = json.loads(fx["pal"].read_text(encoding="utf-8"))
        pal["99"] = "Pelvis_L"
        fx["pal"].write_text(json.dumps(pal), encoding="utf-8")
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="full")
        self.assertEqual(rep["overall_status"], "UNSUPPORTED_RIG")

        # 팔 전용 팔레트(UpperArm + Forearm + ForeArm_Twist01)도 zzz_upper_only로 인식!
        rg, ev = afb.detect_rig_generation({0: "Bip001 L UpperArm", 1: "Bip001 L Forearm", 2: "Skn_L_ForeArm_Twist01"})
        self.assertEqual(rg, "zzz_upper_only")
        self.assertTrue(ev["component_capabilities"]["upper_possible"])

    def test_15_palette_spatial_inversion_fail(self):
        fx = _make_fullbody_fixture(self.tmp, "t15", invert_palette_z=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="full")
        self.assertEqual(rep["checks"]["palette_spatial_sanity"]["status"], "FAIL")
        self.assertEqual(rep["overall_status"], "FAIL")

    def test_16_lower_lr_small_sample_not_evaluated(self):
        fx = _make_fullbody_fixture(self.tmp, "t16", lower_lr_only_n=2)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="lower")
        self.assertEqual(rep["checks"]["lr_cross_bleed"]["status"], "NOT_EVALUATED")
        self.assertEqual(rep["overall_status"], "INCONCLUSIVE")

    def test_17_ib_r32_oob_no_r16_fallback_and_ambiguous_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t17")
        # 1) R32 범위 초과 [1, 2, 200] + draw_range.index_count=3 -> R16 fallback 차단!
        bad_ib = fx["dir"] / "bad_r32.ib"
        bad_ib.write_bytes(np.array([1, 2, 999], dtype=np.uint32).tobytes())
        rep_bad = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib,
            draw_range={"first_index": 0, "index_count": 3, "base_vertex": 0}, scope="full",
        )
        self.assertEqual(rep_bad["overall_status"], "INVALID_INPUT")

        # 2) R16과 R32 양쪽에서 모두 유효한 모호 IB (정점 100개 이상에서 작은 uint16 [1,2,3,4,5,6]이 R32로 해석되진 않지만,
        # uint16 [1, 0, 2, 0, 3, 0]은 R32 패딩 가드에 걸림; 진짜 양쪽 유효 케이스: R16=[1,0,2,0,3,0] 대신
        # 작은 버퍼가 아닌 큰 정점 수에서는 non-zero high word로 양쪽 유효 가능!)
        # 70,000개 중 1, 2, 3 대신 [0, 1, 2, 1, 3, 2] (uint16): uint32로는 [65536, 65538, 131075] -> n_verts=200000이면 양쪽 유효!
        amb_ib = fx["dir"] / "amb.ib"
        amb_ib.write_bytes(np.array([0, 1, 2, 1, 3, 2], dtype=np.uint16).tobytes())
        prof_auto = afb.load_profile(None)
        with self.assertRaises(ValueError) as cm:
            afb.load_ib_edges_checked(amb_ib, 200000, prof_auto)
        self.assertIn("Ambiguous IB", str(cm.exception))
        # 명시적 r16_uint는 성공!
        prof_r16 = afb.load_profile(None, ib_format_override="r16_uint")
        edges, meta, _ = afb.load_ib_edges_checked(amb_ib, 200000, prof_r16)
        self.assertEqual(meta["ib_format"], "R16_UINT")
        self.assertGreater(len(edges), 0)

    def test_18_unreferenced_zero_weight_warn_vs_referenced_fail(self):
        fx_u = _make_fullbody_fixture(self.tmp, "t18_unref", add_unref_zero_weight=True)
        rep_u = afb.audit_full_body(fx_u["pos"], fx_u["blend"], fx_u["pal"], tex_path=fx_u["tex"], ib_path=fx_u["ib"], scope="full")
        self.assertEqual(rep_u["checks"]["raw_weight_hygiene"]["status"], "WARN")
        self.assertEqual(rep_u["checks"]["raw_weight_hygiene"]["metrics"]["unreferenced_zero_sum_verts"], 1)
        self.assertEqual(rep_u["overall_status"], "WARN")

        fx_r = _make_fullbody_fixture(self.tmp, "t18_ref", add_ref_zero_weight=True)
        rep_r = afb.audit_full_body(fx_r["pos"], fx_r["blend"], fx_r["pal"], tex_path=fx_r["tex"], ib_path=fx_r["ib"], scope="full")
        self.assertEqual(rep_r["checks"]["raw_weight_hygiene"]["status"], "FAIL")

    def test_19_uint32_max_no_oom_and_uint32_collapse_direct(self):
        fx = _make_fullbody_fixture(self.tmp, "t19", corrupt_uint32=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["overall_status"], "PASS")
        # uint32 직접 입력 시 비활성 슬롯이 4294967295가 아니라 -1로 유지되는지 검증!
        I_u32 = np.array([[5, 5, 10, 4294967295]], dtype=np.uint32)
        W_f = np.array([[0.3, 0.2, 0.5, 0.0]], dtype=np.float64)
        ic, wc = afb.collapse_duplicate_bones(I_u32, W_f)
        self.assertEqual(ic.dtype, np.int64)
        self.assertEqual(ic[0].tolist(), [5, -1, 10, -1])

    def test_20_draw_range_isolates_external_signaling_nan(self):
        fx = _make_fullbody_fixture(self.tmp, "t20", add_signaling_nan_outside_draw=True)
        dr = {"first_index": 0, "index_count": fx["n_tris"] * 3, "base_vertex": 0}
        # 엄격 NumPy invalid='raise' 환경에서도 외부 signaling NaN이 FPU에 닿지 않아야 함!
        with np.errstate(invalid="raise"):
            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], ib_format="r32_uint", draw_range=dr, scope="full")
        self.assertEqual(rep["overall_status"], "PASS")
        self.assertTrue(rep["coverage"]["draw_range_applied"])

    def test_21_negative_tiny_weight_and_zero_all_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t21", tiny_negative_w=True)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="full")
        self.assertEqual(rep["overall_status"], "INVALID_INPUT")
        # --inspect-groups 전체 영합 거부!
        fxz = _make_fullbody_fixture(self.tmp, "t21_z")
        n_v = fxz["blend"].stat().st_size // 32
        fxz["blend"].write_bytes(bytes(n_v * 32))
        repz = afb.inspect_vertex_groups_fullbody(fxz["pos"], fxz["blend"])
        self.assertEqual(repz["overall_status"], "INVALID_INPUT")

    def test_22_samefile_overwrite_and_oserror_cleanup(self):
        fx = _make_fullbody_fixture(self.tmp, "t22")
        with self.assertRaises(ValueError):
            afb.atomic_write_json(fx["pos"], {"ok": True}, [fx["pos"]])
        # existing output에 대해 os.path.samefile OSError 발생 시 (--force라도!) 저장 거부 + 임시파일 미생성!
        out_p = fx["dir"] / "existing_out.json"
        out_p.write_text("ORIGINAL", encoding="utf-8")
        with mock.patch("os.path.samefile", side_effect=OSError("mocked samefile failure")):
            with self.assertRaises(OSError):
                afb.atomic_write_json(out_p, {"ok": True}, [fx["pos"]], force=True)
        self.assertEqual(out_p.read_text(encoding="utf-8"), "ORIGINAL")
        self.assertEqual(list(fx["dir"].glob(".audit_tmp_*")), [])

    def test_23_classify_bone_edge_cases_and_profile_validation(self):
        self.assertEqual(afb.classify_bone("Bip002_L_Pelvis_01"), "Pet_Or_Weapon")
        self.assertEqual(afb.classify_bone("Skn_L_Pelvis_Fixture"), "Other")
        self.assertEqual(afb.classify_bone("Skn_L_Pelvis_Fix"), "Pelvis_Fix")
        self.assertEqual(afb.classify_bone("Skn_L_Pelvis_FixN"), "Pelvis_FixN")
        self.assertEqual(afb.classify_bone("Skn_B_Cheongsam_01"), "Cloth_Physics")
        # 프로파일 오타 키 & 역순 임계치 거부!
        p_typo = self.tmp / "p_typo.json"
        p_typo.write_text(json.dumps({"thresholds": {"typo_key": 1.0}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            afb.load_profile(p_typo)
        p_inv = self.tmp / "p_inv.json"
        p_inv.write_text(json.dumps({"thresholds": {"lr_bleed_warn_pct": 10.0, "lr_bleed_fail_pct": 2.0}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            afb.load_profile(p_inv)
        # 5바이트 비정렬 tex_stride 자동 추론 거부!
        bad_tex = self.tmp / "bad5.buf"
        bad_tex.write_bytes(bytes(50))  # 10 verts * 5 bytes
        with self.assertRaises(ValueError):
            afb.load_tex_color_checked(bad_tex, 10, None, afb.DEFAULT_PROFILE)

    def test_24_cli_inspect_groups_and_bad_opt_combos(self):
        fx = _make_fullbody_fixture(self.tmp, "t24")
        script = SCRIPTS_DIR / "audit_full_body.py"
        # 1) --inspect-groups --sort-by id --group-id 0
        r1 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--inspect-groups", "--sort-by", "id", "--group-id", "0"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertIn("unique_groups=1", r1.stdout)
        # 2) --inspect-groups + --palette 충돌 -> argparse exit 2
        r2 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--inspect-groups", "--palette", str(fx["pal"])],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r2.returncode, 2)
        # 3) --tex-stride 단독 지정 -> argparse exit 2
        r3 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--tex-stride", "20"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r3.returncode, 2)
        # 4) --draw-range CLI 지정 (명시적 --ib-format r32_uint 병기)
        r4 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--ib-format", "r32_uint", "--draw-range", "0", str(fx["n_tris"] * 3), "0"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r4.returncode, 0, r4.stdout + r4.stderr)

    def test_25_face_partial_gap_normal_flip_horn_and_nan_blend(self):
        fx = _make_fullbody_fixture(self.tmp, "t25")
        # 1) 12점 중 7점만 8mm 벌리고 노멀 180도 반전 -> 부분 일치 커버리지 + 간격 + 노멀 반전 FAIL!
        rim = fx["neck_rim_pts"]
        P = np.array([[p[0], p[1], p[2] + (0.008 if i < 7 else 0.0)] for i, p in enumerate(rim)], dtype=np.float32)
        P[:, 0] *= -1.0
        N = np.array([[0.0, 1.0, 0.0] if i < 7 else [0.0, -1.0, 0.0] for i in range(len(rim))], dtype=np.float32)
        T = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(rim), 1))
        fp = fx["dir"] / "FacePart.buf"; fp.write_bytes(np.concatenate([P, N, T], axis=1).astype(np.float32).tobytes())
        rep_part = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=fp, scope="neck")
        self.assertEqual(rep_part["checks"]["face_body_seam_weld"]["status"], "FAIL")
        self.assertIn("FACE_SEAM_PARTIAL_COVERAGE", rep_part["checks"]["face_body_seam_weld"]["summary"])
        self.assertIn("FACE_SEAM_NORMAL_FLIP", rep_part["checks"]["face_body_seam_weld"]["summary"])

        # 2) 분리된 뿔(목 림 0점)에 동일 좌표 Face -> FAIL (NO_BODY_NECK_RIM_FOR_FACE_WELD)!
        fxh = _make_fullbody_fixture(self.tmp, "t25_horn", add_detached_horn=True)
        horn_pts = [[0.04 * np.cos(i), 0.04 * np.sin(i), 1.55 + 0.001 * i] for i in range(12)]
        ff_h = _make_face_fixture(fxh["dir"], horn_pts, gap_z_mm=0.0)
        rep_h = afb.audit_full_body(fxh["pos"], fxh["blend"], fxh["pal"], ib_path=fxh["ib"], face_pos_path=ff_h["face_pos"], scope="neck")
        self.assertEqual(rep_h["checks"]["face_body_seam_weld"]["status"], "FAIL")
        self.assertIn("NO_BODY_NECK_RIM_FOR_FACE_WELD", rep_h["checks"]["face_body_seam_weld"]["summary"])

        # 3) Face Blend에 [1, NaN, 0, 0] -> INVALID_INPUT! + 정상 Face Blend 해시 포함 확인!
        ff_ok = _make_face_fixture(fx["dir"], rim, gap_z_mm=0.0)
        rep_ok = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_ok["face_pos"], face_blend_path=ff_ok["face_blend"], face_palette_path=ff_ok["face_pal"], scope="neck")
        self.assertIsNotNone(rep_ok["input_hashes"]["face_blend_sha256"])
        self.assertIsNotNone(rep_ok["input_hashes"]["face_palette_sha256"])
        fbb = bytearray(ff_ok["face_blend"].read_bytes())
        fbb[0:16] = np.array([1.0, float("nan"), 0.0, 0.0], dtype=np.float32).tobytes()
        ff_ok["face_blend"].write_bytes(bytes(fbb))
        rep_nan = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_ok["face_pos"], face_blend_path=ff_ok["face_blend"], face_palette_path=ff_ok["face_pal"], scope="neck")
        self.assertEqual(rep_nan["overall_status"], "INVALID_INPUT")

    def test_26_spine1_45pct_in_crotch_not_excluded_as_jacket(self):
        fx = _make_fullbody_fixture(self.tmp, "t26")
        # 고간 정점 12개에 Spine1(11) 45% + Pelvis(0) 55% 부여 -> 이중 가산 버그 없이 spine_lower_bleed FAIL!
        bb = bytearray(fx["blend"].read_bytes())
        for i in range(12):
            w = np.array([0.55, 0.45, 0.0, 0.0], dtype=np.float32)
            idx = np.array([0, 11, 0, 0], dtype=np.uint32)
            bb[i * 32:(i + 1) * 32] = w.tobytes() + idx.tobytes()
        fx["blend"].write_bytes(bytes(bb))
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope="lower")
        self.assertEqual(rep["checks"]["spine_lower_bleed"]["status"], "FAIL")
        self.assertEqual(rep["overall_status"], "FAIL")

    def test_27_upper_lr_missing_propagates_inconclusive(self):
        fx = _make_fullbody_fixture(self.tmp, "t27")
        # 상체 외측 정점(X>0.045)을 모두 중앙 X=0으로 이동해 upper_lr_cross_bleed=NOT_EVALUATED 유도 -> INCONCLUSIVE 전파!
        pb = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        # 상체 영역(Z > 1.10)의 X 좌표를 0으로 이동
        pb[pb[:, 2] > 1.10, 0] = 0.0
        fx["pos"].write_bytes(pb.tobytes())
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep["checks"]["upper_lr_cross_bleed"]["status"], "NOT_EVALUATED")
        self.assertEqual(rep["region_status"]["upper"], "INCONCLUSIVE")
        self.assertEqual(rep["overall_status"], "INCONCLUSIVE")
        self.assertFalse(rep["ok"])

    def test_28_ib_ambiguous_padded_draw_range_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t28")
        # Sol 2차 재현: uint16 [1,0,2,0,3,0] + draw_range 0 3 0 -> R16=[1,0,2], R32=[1,2,3] 양쪽 유효 -> Ambiguous 거부!
        amb_ib = fx["dir"] / "amb_pad.ib"
        amb_ib.write_bytes(np.array([1, 0, 2, 0, 3, 0], dtype=np.uint16).tobytes())
        rep_auto = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=amb_ib, draw_range={"first_index": 0, "index_count": 3, "base_vertex": 0}, scope="full")
        self.assertEqual(rep_auto["overall_status"], "INVALID_INPUT")
        self.assertIn("Ambiguous IB", rep_auto["issues"][0])

    def test_29_palette_metadata_neg_l1_rejected_and_raw_z_boundary(self):
        fx = _make_fullbody_fixture(self.tmp, "t29")
        pal_raw = json.loads(fx["pal"].read_text(encoding="utf-8"))
        # 1) check_weight_l1_max = -1 거부!
        p_neg = fx["dir"] / "pal_neg.json"
        p_neg.write_text(json.dumps({"metadata": {"check_weight_l1_max": -1.0, "verified": True}, "palette": pal_raw}), encoding="utf-8")
        rep_neg = afb.audit_full_body(fx["pos"], fx["blend"], p_neg, scope="full")
        self.assertEqual(rep_neg["overall_status"], "INVALID_INPUT")
        # 2) verified=True 단독 주장은 reference_dump_verified=False!
        p_fake = fx["dir"] / "pal_fake.json"
        p_fake.write_text(json.dumps({"metadata": {"verified": True}, "palette": pal_raw}), encoding="utf-8")
        _, _, meta_fake = afb.load_palette(p_fake)
        self.assertFalse(meta_fake["reference_dump_verified"])
        # 2-b) target_blend_sha256 불일치 -> FAIL, 일치 -> target_buffer_bound=True!
        p_mis = fx["dir"] / "pal_mis.json"
        p_mis.write_text(json.dumps({"metadata": {"target_blend_sha256": "0" * 64}, "palette": pal_raw}), encoding="utf-8")
        rep_mis = afb.audit_full_body(fx["pos"], fx["blend"], p_mis, scope="full")
        self.assertEqual(rep_mis["overall_status"], "FAIL")
        self.assertEqual(rep_mis["checks"]["palette_target_binding"]["status"], "FAIL")
        p_ok = fx["dir"] / "pal_ok.json"
        p_ok.write_text(json.dumps({"metadata": {"target_blend_sha256": afb.sha256_file(fx["blend"])}, "palette": pal_raw}), encoding="utf-8")
        rep_ok = afb.audit_full_body(fx["pos"], fx["blend"], p_ok, tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep_ok["overall_status"], "PASS")
        self.assertTrue(rep_ok["palette_verification"]["target_buffer_bound"])
        # 3) 반올림 전 float64 비교: Spine2 Z - Pelvis Z = 0.02996m (< 0.030m) -> FAIL!
        P = np.array([[0.0, 0.0, 0.90000]] * 6 + [[0.0, 0.0, 0.92996]] * 6, dtype=np.float64)
        W = np.tile(np.array([1.0, 0.0, 0.0, 0.0]), (12, 1))
        I_cats = np.array([["Bip001_Pelvis", "Empty", "Empty", "Empty"]] * 6 + [["Bip001_Spine2", "Empty", "Empty", "Empty"]] * 6, dtype=object)
        I_sides = np.full((12, 4), "C", dtype=object)
        san = afb.check_palette_spatial_sanity(P, W, I_cats, I_sides, np.ones(12, dtype=bool))
        self.assertEqual(san["status"], "FAIL")

    def test_30_face_with_upper_scope_and_inspect_missing_group_id(self):
        fx = _make_fullbody_fixture(self.tmp, "t30")
        script = SCRIPTS_DIR / "audit_full_body.py"
        # 1) --scope upper + --face-pos -> 거부 (exit 2)
        r1 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--scope", "upper", "--face-pos", str(fx["dir"] / "nonexistent.buf")],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r1.returncode, 2)
        # 2) --inspect-groups --group-id 40000 -> GROUP_NOT_FOUND, ok=False, exit 1
        r2 = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--inspect-groups", "--group-id", "40000"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r2.returncode, 1)
        self.assertIn("GROUP_NOT_FOUND", r2.stdout)
        # 3) --inspect-groups --draw-range without --ib -> mode='inspect_groups', INVALID_INPUT
        rep3 = afb.inspect_vertex_groups_fullbody(fx["pos"], fx["blend"], draw_range={"first_index": 0, "index_count": 3, "base_vertex": 0})
        self.assertEqual(rep3["mode"], "inspect_groups")
        self.assertEqual(rep3["overall_status"], "INVALID_INPUT")

    def test_31_real_dump_map_report_schema_and_bool_unmapped_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t31")
        pal_path = fx["dir"] / "TestBody_palette_to_bone.json"
        pal_path.write_text(fx["pal"].read_text(encoding="utf-8"), encoding="utf-8")
        rep_path = fx["dir"] / "dump_map_report.json"
        # 실제 ZZZ_GameExtract 스키마: components.<comp>.unmapped=[], check_weight_L1.max=0.0
        rep_path.write_text(json.dumps({
            "components": {"TestBody": {"unmapped": [], "check_weight_L1": {"max": 0.0, "median": 0.0}}}
        }), encoding="utf-8")
        rep = afb.audit_full_body(fx["pos"], fx["blend"], pal_path, tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertTrue(rep["palette_verification"]["reference_dump_verified"])
        self.assertIsNotNone(rep["input_hashes"]["palette_report_sha256"])

        # unmapped=False (bool) 및 unmapped 생략은 절대 True가 되면 안 됨!
        rep_path.write_text(json.dumps({
            "components": {"TestBody": {"unmapped": False, "check_weight_L1": {"max": 0.0}}}
        }), encoding="utf-8")
        _, _, m_bool = afb.load_palette(pal_path)
        self.assertFalse(m_bool["reference_dump_verified"])

        p_omit = fx["dir"] / "omit_unm.json"
        p_omit.write_text(json.dumps({"metadata": {"check_weight_l1_max": 0.0}, "palette": json.loads(fx["pal"].read_text(encoding="utf-8"))}), encoding="utf-8")
        _, _, m_omit = afb.load_palette(p_omit)
        self.assertFalse(m_omit["reference_dump_verified"])

    def test_32_out_json_refuses_overwrite_auto_read_dump_map_report(self):
        fx = _make_fullbody_fixture(self.tmp, "t32")
        pal_path = fx["dir"] / "TestBody_palette_to_bone.json"
        pal_path.write_text(fx["pal"].read_text(encoding="utf-8"), encoding="utf-8")
        rep_path = fx["dir"] / "dump_map_report.json"
        orig_txt = json.dumps({"components": {"TestBody": {"unmapped": [], "check_weight_L1": {"max": 0.0}}}})
        rep_path.write_text(orig_txt, encoding="utf-8")
        script = SCRIPTS_DIR / "audit_full_body.py"
        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(pal_path), "--ib", str(fx["ib"]), "--out-json", str(rep_path)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(rep_path.read_text(encoding="utf-8"), orig_txt)

    def test_33_face_weld_requires_ib_no_detached_horn_pass(self):
        fxh = _make_fullbody_fixture(self.tmp, "t33_horn", add_detached_horn=True)
        horn_pts = [[0.04 * np.cos(i), 0.04 * np.sin(i), 1.55 + 0.001 * i] for i in range(12)]
        ff = _make_face_fixture(fxh["dir"], horn_pts, gap_z_mm=0.0)
        # --ib 생략 시 분리 장식이 PASS되면 안 됨 -> INCONCLUSIVE!
        rep = afb.audit_full_body(fxh["pos"], fxh["blend"], fxh["pal"], face_pos_path=ff["face_pos"], scope="neck")
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "NOT_EVALUATED")
        self.assertEqual(rep["overall_status"], "INCONCLUSIVE")
        self.assertFalse(rep["ok"])

    def test_34_ib_48byte_ambiguous_draw_range_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t34")
        # Sol 3차 재현: [1,0,2,0,3,0]*4 (48B) + draw_range 0 3 0 -> R16={0,1,2}, R32={1,2,3} 양쪽 유효 -> Ambiguous 거부!
        amb48 = fx["dir"] / "amb48.ib"
        amb48.write_bytes(np.array([1, 0, 2, 0, 3, 0] * 4, dtype=np.uint16).tobytes())
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=amb48, draw_range={"first_index": 0, "index_count": 3, "base_vertex": 0}, scope="full")
        self.assertEqual(rep["overall_status"], "INVALID_INPUT")
        self.assertIn("Ambiguous IB", rep["issues"][0])

    def test_35_face_blend_drift_hash_api_pair_and_cm_unit_inheritance(self):
        fx = _make_fullbody_fixture(self.tmp, "t35")
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0)
        # 1) API에서 face_blend_path만 단독 전달 -> INVALID_INPUT
        rep_half = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], scope="neck")
        self.assertEqual(rep_half["overall_status"], "INVALID_INPUT")

        # 2) Face Blend 합 드리프트 [2,0,0,0] -> FAIL!
        fb_drift = fx["dir"] / "FaceDrift.buf"
        raw_fb = bytearray(ff["face_blend"].read_bytes())
        raw_fb[0:16] = np.array([2.0, 0.0, 0.0, 0.0], dtype=np.float32).tobytes()
        fb_drift.write_bytes(bytes(raw_fb))
        rep_drift = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], face_blend_path=fb_drift, face_palette_path=ff["face_pal"], scope="neck")
        self.assertEqual(rep_drift["checks"]["face_body_seam_weld"]["status"], "FAIL")
        self.assertIn("FACE_BLEND_WEIGHT_SUM_DRIFT", rep_drift["checks"]["face_body_seam_weld"]["summary"])

        # 3) Face 팔레트 target_blend_sha256 불일치 -> FAIL!
        fpal_mis = fx["dir"] / "fpal_mis.json"
        fpal_mis.write_text(json.dumps({"metadata": {"target_blend_sha256": "0" * 64}, "palette": {"0": "Bip001 Head", "1": "Bip001 Neck"}}), encoding="utf-8")
        rep_fmis = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal_mis, scope="neck")
        self.assertEqual(rep_fmis["checks"]["face_body_seam_weld"]["status"], "FAIL")
        self.assertIn("FACE_PALETTE_TARGET_BLEND_HASH_MISMATCH", rep_fmis["checks"]["face_body_seam_weld"]["summary"])

        # 4) cm 단위(*100) Body + 작은 Face(15cm)에서 unit_scale=auto가 Body의 0.01을 상속해 PASS!
        bp_cm = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        bp_cm[:, :3] *= 100.0
        p_bp_cm = fx["dir"] / "BodyCM.buf"; p_bp_cm.write_bytes(bp_cm.tobytes())
        fp_cm = np.frombuffer(ff["face_pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        fp_cm[:, :3] *= 100.0
        p_fp_cm = fx["dir"] / "FaceCM.buf"; p_fp_cm.write_bytes(fp_cm.tobytes())
        rep_cm = afb.audit_full_body(p_bp_cm, fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=p_fp_cm, scope="neck")
        self.assertEqual(rep_cm["checks"]["face_body_seam_weld"]["status"], "PASS")
        self.assertEqual(rep_cm["checks"]["face_body_seam_weld"]["metrics"]["rim_coverage_pct"], 100.0)

    def test_36_face_error_protects_face_dump_map_report_and_records_hash(self):
        fx = _make_fullbody_fixture(self.tmp, "t36_body")
        fdir = self.tmp / "t36_face_separate"
        fdir.mkdir(parents=True, exist_ok=True)
        ff = _make_face_fixture(fdir, fx["neck_rim_pts"], gap_z_mm=0.0)
        fpal = fdir / "FaceComp_palette_to_bone.json"
        fpal.write_text(ff["face_pal"].read_text(encoding="utf-8"), encoding="utf-8")
        frep = fdir / "dump_map_report.json"
        orig_txt = json.dumps({"components": {"FaceComp": {"unmapped": [], "check_weight_L1": {"max": 0.0}}}})
        frep.write_text(orig_txt, encoding="utf-8")

        # 1) 정상 경로에서 face_palette_report_sha256 기록 확인
        rep_ok = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal, scope="neck")
        self.assertEqual(rep_ok["input_hashes"]["face_palette_report_sha256"], afb.sha256_file(frep))

        # 2) Face Blend에 NaN 주입 후 --out-json을 별도 폴더의 Face dump_map_report.json으로 지정 -> 덮어쓰기 거부 + 원본 보존!
        fbb = bytearray(ff["face_blend"].read_bytes())
        fbb[0:16] = np.array([1.0, float("nan"), 0.0, 0.0], dtype=np.float32).tobytes()
        ff["face_blend"].write_bytes(bytes(fbb))
        script = SCRIPTS_DIR / "audit_full_body.py"
        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--face-pos", str(ff["face_pos"]), "--face-blend", str(ff["face_blend"]), "--face-palette", str(fpal), "--scope", "neck", "--out-json", str(frep)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(frep.read_text(encoding="utf-8"), orig_txt)

    def test_37_detached_neck_mesh_cannot_replace_torso_neck_rim(self):
        fx = _make_fullbody_fixture(self.tmp, "t37")
        # Face는 몸통 연결 실제 목 림에서 +35mm 위로 떨어짐
        ff_far = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=35.0)
        rep_fail = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_far["face_pos"], scope="neck")
        self.assertEqual(rep_fail["checks"]["face_body_seam_weld"]["status"], "FAIL")

        # Face 위치(+35mm)에 Neck+Head 가중치를 가진 '분리된' 메시(몸통과 IB 단절)를 추가해도 FAIL 유지!
        pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        bl_old = fx["blend"].read_bytes()
        ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32)
        base = len(pos_old)
        dec_pts = [[p[0], p[1], p[2] + 0.035] for p in fx["neck_rim_pts"]]
        P_d = np.array(dec_pts, dtype=np.float32); P_d[:, 0] *= -1.0
        N_d = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P_d), 1))
        T_d = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P_d), 1))
        pos_new = np.vstack([pos_old, np.concatenate([P_d, N_d, T_d], axis=1)]).astype(np.float32)
        bl_extra = bytearray()
        for i in range(len(P_d)):
            w = np.array([0.5, 0.5, 0.0, 0.0], dtype=np.float32) if i < 6 else np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
            idx = np.array([22, 21, 0, 0], dtype=np.uint32)
            bl_extra += w.tobytes() + idx.tobytes()
        dec_tris = np.array([[base + k, base + k + 1, base + k + 2] for k in range(len(P_d) - 2)], dtype=np.uint32).ravel()
        ib_new = np.concatenate([ib_old, dec_tris])
        fx["pos"].write_bytes(pos_new.tobytes())
        fx["blend"].write_bytes(bl_old + bytes(bl_extra))
        fx["ib"].write_bytes(ib_new.tobytes())

        rep_still_fail = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_far["face_pos"], scope="neck")
        self.assertEqual(rep_still_fail["checks"]["face_body_seam_weld"]["status"], "FAIL")

    def test_38_ib_48byte_draw_range_0_12_0_ambiguous_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t38")
        # Sol 4차 재현: [1,0,2,0,3,0]*4 (48B) + draw_range 0 12 0 -> R16과 R32 토폴로지 상이 -> Ambiguous 거부!
        amb48 = fx["dir"] / "amb48_12.ib"
        amb48.write_bytes(np.array([1, 0, 2, 0, 3, 0] * 4, dtype=np.uint16).tobytes())
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=amb48, draw_range={"first_index": 0, "index_count": 12, "base_vertex": 0}, scope="full")
        self.assertEqual(rep["overall_status"], "INVALID_INPUT")
        self.assertIn("Ambiguous IB", rep["issues"][0])

    def test_39_invalid_target_blend_sha256_types_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t39")
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0)
        for bad_val in (123, "", None, "not-a-hex-sha"):
            fpal_bad = fx["dir"] / f"fpal_bad_{type(bad_val).__name__}.json"
            fpal_bad.write_text(json.dumps({"metadata": {"target_blend_sha256": bad_val}, "palette": {"0": "Bip001 Head", "1": "Bip001 Neck"}}), encoding="utf-8")
            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal_bad, scope="neck")
            self.assertEqual(rep["overall_status"], "INVALID_INPUT", f"Failed to reject {bad_val!r}")

    def test_40_slanted_80mm_neck_rim_weld_pass_and_partial_5mm_gap_fail(self):
        # Opus P0: 턱~귀 높이차 80mm 경사진 목 림 -> 열린 경계 루프로 100% PASS, 일부 5mm 틈새 -> FAIL!
        fx = _make_fullbody_fixture(self.tmp, "t40", slanted_neck_mm=80.0)
        ff_ok = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        rep_ok = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff_ok["face_pos"], face_blend_path=ff_ok["face_blend"], face_palette_path=ff_ok["face_pal"],
            scope="neck",
        )
        self.assertEqual(rep_ok["overall_status"], "PASS", rep_ok)
        self.assertEqual(rep_ok["checks"]["neck_rim_head_weight"]["metrics"]["rim_method"], "open_boundary_loop")
        self.assertEqual(rep_ok["checks"]["face_body_seam_weld"]["metrics"]["rim_coverage_pct"], 100.0)

        # 12점 중 6점(50%)만 5mm 아래로 내리면 즉시 FAIL!
        pts_brk = [[p[0], p[1], p[2] - (0.005 if i < 6 else 0.0)] for i, p in enumerate(fx["neck_rim_pts"])]
        ff_brk = _make_face_fixture(fx["dir"], pts_brk, gap_z_mm=0.0, head_w=1.0)
        rep_brk = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff_brk["face_pos"], scope="neck",
        )
        self.assertEqual(rep_brk["checks"]["face_body_seam_weld"]["status"], "FAIL")
        self.assertLess(rep_brk["checks"]["face_body_seam_weld"]["metrics"]["rim_coverage_pct"], 70.0)

    def test_41_detached_choker_with_spine2_030_cannot_bypass_face_weld(self):
        # Opus P1 #1: 분리 초커 하단 6정점에 Spine2 0.30을 섞어도 단일 최대 목 컴포넌트 선택에 막혀 FAIL 유지!
        fx = _make_fullbody_fixture(self.tmp, "t41")
        ff_far = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=35.0)
        pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        bl_old = fx["blend"].read_bytes()
        ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32)
        base = len(pos_old)
        dec_pts = [[p[0], p[1], p[2] + 0.035] for p in fx["neck_rim_pts"]]
        P_d = np.array(dec_pts, dtype=np.float32); P_d[:, 0] *= -1.0
        N_d = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P_d), 1))
        T_d = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P_d), 1))
        pos_new = np.vstack([pos_old, np.concatenate([P_d, N_d, T_d], axis=1)]).astype(np.float32)
        bl_extra = bytearray()
        for i in range(len(P_d)):
            if i < 6:
                # 하단 6정점에 Spine2(12) 0.30 + Neck(21) 0.40 + Head(22) 0.30 혼합!
                w = np.array([0.30, 0.40, 0.30, 0.0], dtype=np.float32)
                idx = np.array([12, 21, 22, 0], dtype=np.uint32)
            else:
                w = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
                idx = np.array([22, 0, 0, 0], dtype=np.uint32)
            bl_extra += w.tobytes() + idx.tobytes()
        dec_tris = np.array([[base + k, base + k + 1, base + k + 2] for k in range(len(P_d) - 2)], dtype=np.uint32).ravel()
        fx["pos"].write_bytes(pos_new.tobytes())
        fx["blend"].write_bytes(bl_old + bytes(bl_extra))
        fx["ib"].write_bytes(np.concatenate([ib_old, dec_tris]).tobytes())

        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_far["face_pos"], scope="neck")
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "FAIL")

    def test_42_ring_substring_bones_classified_as_cloth_not_finger(self):
        # Opus P1 #5: HipCovering/LegRings/FootRing/Earring -> Cloth_Physics, 실제 Finger -> Finger!
        for bname in ("HipCovering_L_01", "Skn_L_LegRings_02", "FootRing_R", "Bip_Earring_L_01", "Anklet_01", "Bracelet_R"):
            self.assertEqual(afb.classify_bone(bname), "Cloth_Physics", f"{bname} misclassified")
        for fname in ("Bip001 L Finger2", "Bip001_L_Ring01", "Bip001 R Thumb0", "Bip001 L Pinky1"):
            self.assertEqual(afb.classify_bone(fname), "Finger", f"{fname} misclassified")

    def test_43_top_level_target_blend_sha256_mismatch_and_invalid_rejected(self):
        fx = _make_fullbody_fixture(self.tmp, "t43")
        pal_raw = json.loads(fx["pal"].read_text(encoding="utf-8"))
        # 1) 최상위 target_blend_sha256 불일치 -> FAIL!
        p_mis = fx["dir"] / "pal_top_mis.json"
        p_mis.write_text(json.dumps({"target_blend_sha256": "a" * 64, "palette": pal_raw}), encoding="utf-8")
        rep_mis = afb.audit_full_body(fx["pos"], fx["blend"], p_mis, tex_path=fx["tex"], ib_path=fx["ib"], scope="full")
        self.assertEqual(rep_mis["overall_status"], "FAIL")
        self.assertEqual(rep_mis["checks"]["palette_target_binding"]["status"], "FAIL")
        # 2) 최상위 target_blend_sha256 잘못된 값 -> INVALID_INPUT!
        p_bad = fx["dir"] / "pal_top_bad.json"
        p_bad.write_text(json.dumps({"target_blend_sha256": 123, "palette": pal_raw}), encoding="utf-8")
        rep_bad = afb.audit_full_body(fx["pos"], fx["blend"], p_bad, scope="full")
        self.assertEqual(rep_bad["overall_status"], "INVALID_INPUT")
        # 3) 최상위 vs metadata 충돌 -> INVALID_INPUT!
        p_conf = fx["dir"] / "pal_conf.json"
        p_conf.write_text(json.dumps({"target_blend_sha256": "a" * 64, "metadata": {"target_blend_sha256": "b" * 64}, "palette": pal_raw}), encoding="utf-8")
        rep_conf = afb.audit_full_body(fx["pos"], fx["blend"], p_conf, scope="full")
        self.assertEqual(rep_conf["overall_status"], "INVALID_INPUT")

    def test_44_out_json_extension_force_guard_and_no_traceback(self):
        fx = _make_fullbody_fixture(self.tmp, "t44")
        script = SCRIPTS_DIR / "audit_full_body.py"
        # 1) .ini 확장자 거부 + 원본 보존 + traceback 없음 + 감사 결과 stdout 출력!
        mod_ini = fx["dir"] / "mod.ini"
        mod_ini.write_text("[TextureOverride]\n", encoding="utf-8")
        r_ini = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--out-json", str(mod_ini)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r_ini.returncode, 1)
        self.assertEqual(mod_ini.read_text(encoding="utf-8"), "[TextureOverride]\n")
        self.assertNotIn("Traceback", r_ini.stderr)
        self.assertIn("[OUT_JSON_REFUSED]", r_ini.stderr)
        self.assertIn("[PASS]", r_ini.stdout)

        # 2) 기존 .json은 --force 없으면 거부, --force 있으면 덮어쓰기!
        rep_out = fx["dir"] / "report.json"
        rep_out.write_text('{"old": true}', encoding="utf-8")
        r_nof = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--out-json", str(rep_out)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r_nof.returncode, 1)
        self.assertEqual(rep_out.read_text(encoding="utf-8"), '{"old": true}')
        r_f = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--out-json", str(rep_out), "--force"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r_f.returncode, 0, r_f.stderr)
        self.assertEqual(json.loads(rep_out.read_text(encoding="utf-8"))["overall_status"], "PASS")

        # 3) 입력 파일(pal.json)은 --force를 줘도 절대 덮어쓰기 불가!
        pal_orig = fx["pal"].read_text(encoding="utf-8")
        r_inp = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--ib", str(fx["ib"]), "--out-json", str(fx["pal"]), "--force"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r_inp.returncode, 1)
        self.assertEqual(fx["pal"].read_text(encoding="utf-8"), pal_orig)

    def test_45_face_nonseam_zero_weight_orphan_warn_vs_seam_zero_invalid(self):
        fx = _make_fullbody_fixture(self.tmp, "t45")
        # Face 12개 이음매 정점 + 1개 먼 이마 고아 정점(0-가중치) -> WARN (INVALID_INPUT 아님!)
        pts = list(fx["neck_rim_pts"]) + [[0.0, -0.10, 1.55]]
        ff = _make_face_fixture(fx["dir"], pts, gap_z_mm=0.0, head_w=1.0)
        fbb = bytearray(ff["face_blend"].read_bytes())
        # 마지막(13번째) 비이음매 고아 정점을 0-가중치로
        fbb[12 * 32:12 * 32 + 16] = np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float32).tobytes()
        ff["face_blend"].write_bytes(bytes(fbb))
        rep_w = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=ff["face_pal"], scope="neck",
        )
        self.assertEqual(rep_w["checks"]["face_body_seam_weld"]["status"], "WARN")
        self.assertIn("FACE_BLEND_NONSEAM_ZERO_WEIGHT_ORPHANS", rep_w["checks"]["face_body_seam_weld"]["summary"])

        # 반면 실제 이음매 정점(0번째)이 0-가중치이면 즉시 INVALID_INPUT!
        fbb[0:16] = np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float32).tobytes()
        ff["face_blend"].write_bytes(bytes(fbb))
        rep_bad = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=ff["face_pal"], scope="neck",
        )
        self.assertEqual(rep_bad["overall_status"], "INVALID_INPUT")

    def test_46_edge_l1_length_normalization_lowpoly_vs_highpoly(self):
        # 동일 L1=0.90 엣지 10개: 30mm 저폴리는 norm=0.36(0% >0.6), 8mm 고밀도는 norm=0.90(100% >0.6)!
        edges = np.array([[i, i + 10] for i in range(10)], dtype=np.int64)
        I = np.zeros((20, 4), dtype=np.int64); I[:, 1] = 1
        W = np.zeros((20, 4), dtype=np.float64)
        W[:10, 0], W[:10, 1] = 0.95, 0.05
        W[10:, 0], W[10:, 1] = 0.50, 0.50  # L1 = |0.95-0.50| + |0.05-0.50| = 0.90
        mask = np.ones(20, dtype=bool)
        orig = np.arange(20, dtype=np.int64)

        P_low = np.zeros((20, 3), dtype=np.float64); P_low[10:, 2] = 0.030  # 30mm
        res_low = afb._eval_edge_l1(edges, P_low, I, W, mask, mask, orig, 0.12, ref_edge_m=0.012)
        self.assertEqual(res_low["gt_06_pct"], 0.0)
        self.assertEqual(res_low["raw_gt_06_pct"], 100.0)

        P_hi = np.zeros((20, 3), dtype=np.float64); P_hi[10:, 2] = 0.008  # 8mm
        res_hi = afb._eval_edge_l1(edges, P_hi, I, W, mask, mask, orig, 0.12, ref_edge_m=0.012)
        self.assertEqual(res_hi["gt_06_pct"], 100.0)
        self.assertEqual(res_hi["raw_gt_06_pct"], 100.0)

    def test_47_inspect_groups_missing_reason_and_example_profile_valid(self):
        fx = _make_fullbody_fixture(self.tmp, "t47")
        script = SCRIPTS_DIR / "audit_full_body.py"
        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--inspect-groups", "--group-id", "40000"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r.returncode, 1)
        self.assertIn("GROUP_NOT_FOUND", r.stdout)
        self.assertIn("reason:", r.stdout)
        self.assertIn("40000", r.stdout)
        # 예시 프로파일(v2.6)이 load_profile에서 0오류로 로드되고 실제 감사에 적용되는지 검증!
        ex_prof = SCRIPTS_DIR.parent / "profiles" / "zzz_fullbody_layout.example.json"
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], profile_path=ex_prof, scope="full")
        self.assertEqual(rep["overall_status"], "PASS", rep)

    def test_48_large_25_30_40mm_half_seam_drop_all_fail(self):
        # Opus P0: 앞쪽 절반이 25mm, 30mm, 40mm 크게 벌어져도 절대 PASS로 빠져나가지 않고 전원 FAIL!
        for drop_mm in (25.0, 30.0, 40.0):
            fx = _make_fullbody_fixture(self.tmp, f"t48_{int(drop_mm)}")
            ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
            # Body 쪽 최상단 림(마지막 12정점) 중 앞쪽 절반(6정점)을 아래로 drop_mm 내림!
            pb = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
            rim_start = len(pb) - 12
            pb[rim_start:rim_start + 6, 2] -= np.float32(drop_mm / 1000.0)
            fx["pos"].write_bytes(pb.tobytes())
            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
            self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "FAIL", f"drop={drop_mm}mm escaped: {rep['checks']['face_body_seam_weld']}")
            self.assertEqual(rep["overall_status"], "FAIL")

    def test_49_partial_30pct_15mm_gap_fails_via_facing_p95(self):
        # Opus P1-4: 12정점 중 3정점(25%, cov=75% >= 70% WARN 구간)만 15mm 벌어져도 facing_p95 > 6.5mm로 즉시 FAIL!
        fx = _make_fullbody_fixture(self.tmp, "t49")
        pts = [[p[0], p[1], p[2] + (0.015 if i < 3 else 0.0)] for i, p in enumerate(fx["neck_rim_pts"])]
        ff = _make_face_fixture(fx["dir"], pts, gap_z_mm=0.0, head_w=1.0)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "FAIL", rep["checks"]["face_body_seam_weld"])
        self.assertIn("FACE_SEAM_SEVERE_PARTIAL_GAP", rep["checks"]["face_body_seam_weld"]["summary"])

    def test_50_tall_40mm_12ring_detached_choker_cannot_bypass_torso_neck(self):
        # Opus P1-2: 높이 40mm, 12링(144정점, Neck+Head 질량 >> 진짜 목) 분리 초커를 Face(+35mm) 위치에 추가해도 FAIL 유지!
        fx = _make_fullbody_fixture(self.tmp, "t50")
        ff_far = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=35.0)
        pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        bl_old = fx["blend"].read_bytes()
        ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32)
        base = len(pos_old)
        n_seg = 12
        ang = [2.0 * np.pi * i / n_seg for i in range(n_seg)]
        ch_pts, ch_bl, ch_tris = [], bytearray(), []
        for r in range(12):
            z_r = 1.385 + 0.035 - 0.040 * (11 - r) / 11.0  # 1.380 ~ 1.420 (높이 40mm, 상단이 Face와 0mm 일치!)
            h_w = 0.20 + 0.80 * (r / 11.0)
            n_w = 1.0 - h_w
            for a in ang:
                ch_pts.append([-0.03 * float(np.cos(a)), 0.03 * float(np.sin(a)), z_r])
                if r == 0:
                    w = np.array([0.20, n_w * 0.8, h_w * 0.8, 0.0], dtype=np.float32)
                    idx = np.array([12, 21, 22, 0], dtype=np.uint32)
                else:
                    w = np.array([h_w, n_w, 0.0, 0.0], dtype=np.float32)
                    idx = np.array([22, 21, 0, 0], dtype=np.uint32)
                ch_bl += w.tobytes() + idx.tobytes()
            if r > 0:
                b0 = base + (r - 1) * n_seg
                b1 = base + r * n_seg
                for i in range(n_seg):
                    inext = (i + 1) % n_seg
                    ch_tris.append((b0 + i, b0 + inext, b1 + i))
                    ch_tris.append((b0 + inext, b1 + inext, b1 + i))
        P_c = np.array(ch_pts, dtype=np.float32)
        N_c = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P_c), 1))
        T_c = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P_c), 1))
        fx["pos"].write_bytes(np.vstack([pos_old, np.concatenate([P_c, N_c, T_c], axis=1)]).astype(np.float32).tobytes())
        fx["blend"].write_bytes(bl_old + bytes(ch_bl))
        fx["ib"].write_bytes(np.concatenate([ib_old, np.array(ch_tris, dtype=np.uint32).ravel()]).tobytes())

        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_far["face_pos"], scope="neck")
        self.assertIn(rep["checks"]["face_body_seam_weld"]["status"], ("FAIL", "INCONCLUSIVE"), rep["checks"]["face_body_seam_weld"])
        self.assertIn(rep["overall_status"], ("FAIL", "INCONCLUSIVE"))
        self.assertFalse(rep["ok"])

    def test_51_double_sided_duplicate_faces_still_extract_open_neck_rim(self):
        # Opus P1-3 (VivianBody 패턴): 모든 삼각형을 반대 와인딩으로 이중 복제해도 dedup으로 열린 경계 루프 정상 추출!
        fx = _make_fullbody_fixture(self.tmp, "t51")
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        ib_orig = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
        ib_dup = np.vstack([ib_orig, ib_orig[:, [0, 2, 1]]]).ravel()
        fx["ib"].write_bytes(ib_dup.tobytes())
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
        self.assertEqual(rep["overall_status"], "PASS", rep)
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["metrics"]["rim_coverage_pct"], 100.0)

    def test_52_metadata_and_underscore_meta_hash_conflict_rejected(self):
        # Opus P2: metadata와 _meta가 함께 있을 때 _meta의 불일치 해시를 무시하지 않고 거부!
        fx = _make_fullbody_fixture(self.tmp, "t52")
        pal_raw = json.loads(fx["pal"].read_text(encoding="utf-8"))
        ok_sha = afb.sha256_file(fx["blend"])
        p_both = fx["dir"] / "pal_both.json"
        p_both.write_text(json.dumps({
            "metadata": {"target_blend_sha256": ok_sha},
            "_meta": {"target_blend_sha256": "f" * 64},
            "palette": pal_raw,
        }), encoding="utf-8")
        rep = afb.audit_full_body(fx["pos"], fx["blend"], p_both, scope="full")
        self.assertEqual(rep["overall_status"], "INVALID_INPUT")

    def test_53_rear_half_plus_y_12_20_30mm_and_single_ear_12mm_all_fail(self):
        # Opus GO 조건 1 (P0-1): 뒤쪽 절반 +Y 12·20·30mm 밀림 & 한쪽 귀만 +Y 12mm 밀림 전부 FAIL!
        for shift_mm in (12.0, 20.0, 30.0):
            fx = _make_fullbody_fixture(self.tmp, f"t53_rear_{int(shift_mm)}")
            ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
            pb = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
            rim_start = len(pb) - 12
            # 뒤쪽(y > 0) 절반 정점을 +Y(뒤)로 shift_mm 이동!
            for k in range(12):
                if pb[rim_start + k, 1] > 0.0:
                    pb[rim_start + k, 1] += np.float32(shift_mm / 1000.0)
            fx["pos"].write_bytes(pb.tobytes())
            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
            self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "FAIL", f"+Y {shift_mm}mm escaped: {rep['checks']['face_body_seam_weld']}")
            self.assertIn("FACE_SEAM_REAR_EAR_GAP_FAIL", rep["checks"]["face_body_seam_weld"]["summary"])

        # 한쪽 귀(왼쪽 X_buf < 0 -> flipped X > 0 & Y > 0)만 +Y 12mm 밀어도 FAIL!
        fx1 = _make_fullbody_fixture(self.tmp, "t53_one_ear")
        ff1 = _make_face_fixture(fx1["dir"], fx1["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        pb1 = np.frombuffer(fx1["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        rim_start = len(pb1) - 12
        for k in range(12):
            if pb1[rim_start + k, 0] < 0.0 and pb1[rim_start + k, 1] > 0.0:  # Left rear ear
                pb1[rim_start + k, 1] += np.float32(0.012)
        fx1["pos"].write_bytes(pb1.tobytes())
        rep1 = afb.audit_full_body(fx1["pos"], fx1["blend"], fx1["pal"], tex_path=fx1["tex"], ib_path=fx1["ib"], face_pos_path=ff1["face_pos"], scope="neck")
        self.assertEqual(rep1["checks"]["face_body_seam_weld"]["status"], "FAIL", rep1["checks"]["face_body_seam_weld"])
        self.assertIn("FACE_SEAM_REAR_EAR_GAP_FAIL", rep1["checks"]["face_body_seam_weld"]["summary"])

    def test_54_detached_neck_with_40mm_12ring_choker_spine2_0_and_30_blocked(self):
        # Opus GO 조건 2 (P0-2): 몸통과 분리된 목(Miyabi/JuFufu형) + 40mm·12링 초커 (Spine2 0% & 아래 4링 30% 둘 다 차단!)
        for sp2_w in (0.0, 0.30):
            fx = _make_fullbody_fixture(self.tmp, f"t54_sp{int(sp2_w * 100)}")
            # 몸통과 목 사이의 연결 삼각형(마지막 1개: (sp2_base+11, r0, r0+1)) 제거 -> 몸통 분리형 목 생성!
            ib_orig = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
            ib_det = ib_orig[:-1].copy()
            # Face는 +35mm 위로 올려 진짜 목과 단절
            ff_far = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=35.0)
            pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
            bl_old = fx["blend"].read_bytes()
            base = len(pos_old)
            n_seg = 12
            ang = [2.0 * np.pi * i / n_seg for i in range(n_seg)]
            ch_pts, ch_bl, ch_tris = [], bytearray(), []
            for r in range(12):
                z_r = 1.385 + 0.035 - 0.040 * (11 - r) / 11.0
                h_w = 0.20 + 0.80 * (r / 11.0)
                n_w = 1.0 - h_w
                for a in ang:
                    ch_pts.append([-0.03 * float(np.cos(a)), 0.03 * float(np.sin(a)), z_r])
                    if r < 4 and sp2_w > 0.0:
                        rem = 1.0 - sp2_w
                        w = np.array([sp2_w, n_w * rem, h_w * rem, 0.0], dtype=np.float32)
                        idx = np.array([12, 21, 22, 0], dtype=np.uint32)
                    else:
                        w = np.array([h_w, n_w, 0.0, 0.0], dtype=np.float32)
                        idx = np.array([22, 21, 0, 0], dtype=np.uint32)
                    ch_bl += w.tobytes() + idx.tobytes()
                if r > 0:
                    b0 = base + (r - 1) * n_seg
                    b1 = base + r * n_seg
                    for i in range(n_seg):
                        inext = (i + 1) % n_seg
                        ch_tris.append((b0 + i, b0 + inext, b1 + i))
                        ch_tris.append((b0 + inext, b1 + inext, b1 + i))
            P_c = np.array(ch_pts, dtype=np.float32)
            N_c = np.tile(np.array([0.0, -1.0, 0.0], dtype=np.float32), (len(P_c), 1))
            T_c = np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (len(P_c), 1))
            fx["pos"].write_bytes(np.vstack([pos_old, np.concatenate([P_c, N_c, T_c], axis=1)]).astype(np.float32).tobytes())
            fx["blend"].write_bytes(bl_old + bytes(ch_bl))
            fx["ib"].write_bytes(np.concatenate([ib_det.ravel(), np.array(ch_tris, dtype=np.uint32).ravel()]).tobytes())

            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"], face_pos_path=ff_far["face_pos"], scope="neck")
            self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "INCONCLUSIVE", f"sp2={sp2_w} bypassed: {rep['checks']['face_body_seam_weld']}")
            self.assertEqual(rep["overall_status"], "INCONCLUSIVE")
            self.assertFalse(rep["ok"])

    def test_55_metadata_and_underscore_meta_l1_unmapped_conflict_rejected(self):
        # Opus P2: metadata는 L1=0/unmapped=0이고 _meta는 L1=1.9/unmapped=7 -> 충돌 거부!
        fx = _make_fullbody_fixture(self.tmp, "t55")
        pal_raw = json.loads(fx["pal"].read_text(encoding="utf-8"))
        p_conf = fx["dir"] / "pal_l1_conf.json"
        p_conf.write_text(json.dumps({
            "metadata": {"check_weight_l1_max": 0.0, "unmapped": 0},
            "_meta": {"check_weight_l1_max": 1.9, "unmapped": 7},
            "palette": pal_raw,
        }), encoding="utf-8")
        rep = afb.audit_full_body(fx["pos"], fx["blend"], p_conf, scope="full")
        self.assertEqual(rep["overall_status"], "INVALID_INPUT")

    def test_56_split_left_right_symmetric_neck_rim_loops_merged(self):
        # MiyabiLegs 모드 패턴: 상단 목 림이 정중앙(i=3, 9)을 잇는 브리지 면으로 좌/우 2개 대칭 루프로 나뉘어도 짝꿍 병합 PASS!
        fx = _make_fullbody_fixture(self.tmp, "t56")
        # r3의 i=3(앞/뒤 중앙)과 i=9(반대 중앙)를 잇는 2개 브리지 삼각형으로 최상단 림을 좌/우 2개 열린 루프로 분할
        ib_orig = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
        pos_orig = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        bl_orig = fx["blend"].read_bytes()
        tx_orig = fx["tex"].read_bytes()
        n_v = len(pos_orig)
        r3_start = n_v - 12
        # 중앙점 1개 추가해 i=3 -- mid -- i=9 두 삼각형 브리지로 닫으면 정확히 좌/우 2개의 독립 상단 경계 루프 형성!
        mid_pt = np.array([[0.0, 0.0, 1.385, 0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 1.0]], dtype=np.float32)
        mid_bl = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32).tobytes() + np.array([22, 0, 0, 0], dtype=np.uint32).tobytes()
        mid_tx = bytes([100, 128, 0, 255]) + bytes(16)
        bridge = np.array([
            [r3_start + 3, n_v, r3_start + 9],
            [r3_start + 9, n_v, r3_start + 3],  # 동일 위치 dedup되므로 1면만
        ], dtype=np.uint32)[:1]
        # 좌측(i=0..2,10..11)과 우측(i=4..8)이 i=3, i=9를 경유하지 않도록 2개의 분리된 반원 튜브 브리지 생성:
        # 간단히 (3,4,9) 및 (3,9,8) 2개 삼각형으로 중앙 띠를 막으면 좌측(9-10-11-0-1-2-3)과 우측(4-5-6-7-8) 2개 독립 루프!
        ib_split = np.vstack([ib_orig, np.array([[r3_start + 3, r3_start + 4, r3_start + 9], [r3_start + 4, r3_start + 8, r3_start + 9]], dtype=np.uint32)])
        fx["ib"].write_bytes(ib_split.ravel().tobytes())
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "PASS", rep["checks"]["face_body_seam_weld"])
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["metrics"]["rear_ear_gap_l_mm"], 0.0)
        self.assertEqual(rep["checks"]["face_body_seam_weld"]["metrics"]["rear_ear_gap_r_mm"], 0.0)

    def test_57_steep_vertical_ear_wall_plus_y_and_diag_all_fail_despite_small_y_gap(self):
        # Astra/Dialyn/Seed/Vivian/Yixuan 패턴: 귀 뒤 수직 벽이 y_fmax 직전 2.5mm 안에 8정점 밀집해
        # 1D rear_ear_gap은 ~3mm(<=4.5mm)로 남아도 rear_ear_z_drop으로 +Y 12/20/30/50mm, +Y12/-Z15, 한쪽 귀 +Y12 전원 FAIL!
        n_seg = 24
        # 턱(-0.025, z=1.385) -> 볼(y=+0.0235, z=1.395) -> 귀 뒤 수직 벽(y=0.024~0.0265, z=1.405~1.460)
        def _steep_pts(z_off: float = 0.0):
            pts = []
            # 앞쪽 절반(12점, i=0..11): x in [-0.06, +0.06], y in [-0.020, +0.0235], z in [1.385, 1.395]
            for i in range(12):
                th = np.pi * (i / 11.0)  # 0(L) -> pi(R)
                x = 0.055 * float(np.cos(th))
                y = 0.0235 - 0.043 * float(np.sin(th))
                z = 1.385 + 0.010 * (1.0 - float(np.sin(th))) + z_off
                pts.append([-x, y, z])  # buf X = -world_X
            # 뒤쪽 귀 수직 벽 좌측 6점(i=12..17) + 우측 6점(i=18..23): y=0.0245~0.0265, z=1.405~1.460
            for side_idx, sx in enumerate((-1.0, 1.0)):  # buf_x=-0.06 (world L), +0.06 (world R)
                for k in range(6):
                    frac = (k + 1) / 6.0
                    pts.append([sx * (0.055 + 0.008 * frac), 0.0240 + 0.0025 * frac, 1.395 + 0.065 * frac + z_off])
            return pts

        def _make_steep_fixture(tag: str, mode: str):
            fx = _make_fullbody_fixture(self.tmp, tag)
            # 기본 목 튜브 대신 24정점 경사 귀 벽 목 튜브(4링)로 교체 (몸통은 유지)
            pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
            bl_old = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32)
            tx_old = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20)
            ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
            # 마지막 48정점(기존 목 4*12) 제거 후 새 경사 4*24 목 추가
            keep_n = len(pos_old) - 48
            pos_b = pos_old[:keep_n]
            bl_b = bl_old[:keep_n]
            tx_b = tx_old[:keep_n]
            ib_b = ib_old[(ib_old[:, 0] < keep_n) & (ib_old[:, 1] < keep_n) & (ib_old[:, 2] < keep_n)]

            face_pts = _steep_pts(0.0)
            neck_pos, neck_bl, neck_tx, neck_tris = [], bytearray(), bytearray(), []
            for r in range(4):
                z_off = -0.045 * (3 - r) / 3.0
                r_pts = _steep_pts(z_off)
                if r == 3 and mode != "clean":
                    for idx_p in range(12, 24):  # 뒤쪽 귀 수직 벽 (12..17=L, 18..23=R)
                        if mode == "one_ear_12" and idx_p >= 18:
                            continue
                        if mode == "r12_d15":
                            r_pts[idx_p][1] += 0.012
                            r_pts[idx_p][2] -= 0.015
                        else:
                            sh = float(mode.split("_")[-1]) / 1000.0
                            r_pts[idx_p][1] += sh
                hw = [0.0, 0.25, 0.70, 1.0][r]
                nw = [0.75, 0.75, 0.30, 0.0][r]
                sw = [0.25, 0.0, 0.0, 0.0][r]
                a_val = [0, 80, 190, 255][r]
                for p in r_pts:
                    neck_pos.append([p[0], p[1], p[2], 0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 1.0])
                    w = np.array([hw, nw, sw, 0.0], dtype=np.float32)
                    ii = np.array([22, 21, 12, 0], dtype=np.uint32)
                    neck_bl += w.tobytes() + ii.tobytes()
                    neck_tx += bytes([100, 128, 0, a_val]) + bytes(16)
                if r > 0:
                    b0 = keep_n + (r - 1) * n_seg
                    b1 = keep_n + r * n_seg
                    for i in range(n_seg):
                        inext = (i + 1) % n_seg
                        neck_tris.append((b0 + i, b0 + inext, b1 + i))
                        neck_tris.append((b0 + inext, b1 + inext, b1 + i))
            # Spine2와 첫 목 링 연결
            neck_tris.append((keep_n - 1, keep_n, keep_n + 1))
            fx["pos"].write_bytes(np.vstack([pos_b, np.array(neck_pos, dtype=np.float32)]).astype(np.float32).tobytes())
            fx["blend"].write_bytes(bl_b.tobytes() + bytes(neck_bl))
            fx["tex"].write_bytes(tx_b.tobytes() + bytes(neck_tx))
            fx["ib"].write_bytes(np.vstack([ib_b, np.array(neck_tris, dtype=np.uint32)]).ravel().tobytes())
            ff = _make_face_fixture(fx["dir"], face_pts, gap_z_mm=0.0, head_w=1.0)
            return fx, ff

        fx0, ff0 = _make_steep_fixture("t57_clean", "clean")
        rep0 = afb.audit_full_body(fx0["pos"], fx0["blend"], fx0["pal"], tex_path=fx0["tex"], ib_path=fx0["ib"], face_pos_path=ff0["face_pos"], scope="neck")
        self.assertEqual(rep0["checks"]["face_body_seam_weld"]["status"], "PASS", rep0["checks"]["face_body_seam_weld"])

        for md in ("r_12", "r_20", "r_30", "r_50", "r12_d15", "one_ear_12"):
            fxm, ffm = _make_steep_fixture(f"t57_{md}", md)
            repm = afb.audit_full_body(fxm["pos"], fxm["blend"], fxm["pal"], tex_path=fxm["tex"], ib_path=fxm["ib"], face_pos_path=ffm["face_pos"], scope="neck")
            fw = repm["checks"]["face_body_seam_weld"]
            self.assertFalse(repm["ok"], f"mode={md} bypassed ok=True: {fw}")
            # 1D rear_ear_gap은 ~3.0mm(<=4.5mm)지만 rear_ear_z_drop으로 정확히 차단되어야 함!
            self.assertLessEqual(fw["metrics"]["rear_ear_gap_l_mm"], 4.5, f"mode={md} expected small 1D y gap")
            if md == "r12_d15":
                self.assertIn(fw["status"], ("FAIL", "INCONCLUSIVE"), f"mode={md} escaped: {fw}")
            else:
                self.assertEqual(fw["status"], "FAIL", f"mode={md} escaped: {fw}")
                self.assertIn("FACE_SEAM_REAR_EAR_Z_DROP_FAIL", fw["summary"])

    def test_58_invalid_face_palette_rejected_without_ib_or_neck_rim_and_auto_read_preserved(self):
        # Sol 5차 P1: IB 생략 또는 목 림 없는 경우에도 잘못된 Face target_blend_sha256은 일관되게 INVALID_INPUT 거부!
        fx = _make_fullbody_fixture(self.tmp, "t58_noib")
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        fpal_bad = fx["dir"] / "face_pal_bad.json"
        fpal_bad.write_text(json.dumps({
            "metadata": {"target_blend_sha256": 123},
            "palette": json.loads(ff["face_pal"].read_text(encoding="utf-8")),
        }), encoding="utf-8")
        # 1) IB 생략
        rep1 = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"],
            face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal_bad, scope="neck",
        )
        self.assertEqual(rep1["overall_status"], "INVALID_INPUT")
        # 2) IB 있으나 목 림 0점(상체만 있는 메시)
        fx_up = _make_fullbody_fixture(self.tmp, "t58_norim", upper_only=True)
        rep2 = afb.audit_full_body(
            fx_up["pos"], fx_up["blend"], fx_up["pal"], ib_path=fx_up["ib"],
            face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal_bad, scope="neck",
        )
        self.assertEqual(rep2["overall_status"], "INVALID_INPUT")
        # 3) Body 팔레트 오류로 조기 종료 시에도 동반 리포트 auto_read_inputs 보존!
        fdir = fx["dir"] / "fsub"; fdir.mkdir()
        (fdir / "dump_map_report.json").write_text(json.dumps({"components": {}}), encoding="utf-8")
        fpal_ok = fdir / "Face_palette_to_bone.json"
        fpal_ok.write_text(ff["face_pal"].read_text(encoding="utf-8"), encoding="utf-8")
        bpal_bad = fx["dir"] / "body_pal_bad.json"
        bpal_bad.write_text("{not valid json", encoding="utf-8")
        rep3 = afb.audit_full_body(
            fx["pos"], fx["blend"], bpal_bad,
            face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=fpal_ok, scope="neck",
        )
        self.assertEqual(rep3["overall_status"], "INVALID_INPUT")
        self.assertIn(str(fdir / "dump_map_report.json"), rep3.get("auto_read_inputs", []))

    def test_59_strict_zero_tier1_enforced_under_upper_and_neck_scopes(self):
        # Astra P0-1: --scope upper / neck에서도 --strict-zero-tier1은 Pelvis_01 및 Pelvis_FixN 누수를 FAIL 차단!
        script = SCRIPTS_DIR / "audit_full_body.py"
        for bone_name, ck_name in (("Skn_L_Pelvis_01", "tier1_pelvis_01"), ("Skn_L_Pelvis_FixN", "tier1_pelvis_fixn")):
            fx = _make_fullbody_fixture(self.tmp, f"t59_{ck_name}", upper_only=True)
            pal = json.loads(fx["pal"].read_text(encoding="utf-8"))
            pal["99"] = bone_name
            fx["pal"].write_text(json.dumps(pal), encoding="utf-8")
            bb = bytearray(fx["blend"].read_bytes())
            bb[:16] = np.array([0.50, 0.20, 0.15, 0.15], dtype=np.float32).tobytes()
            bb[16:32] = np.array([8, 9, 11, 99], dtype=np.uint32).tobytes()
            fx["blend"].write_bytes(bytes(bb))
            for sc in ("upper", "neck", "lower", "full"):
                rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], scope=sc, strict_zero_tier1=True)
                self.assertEqual(rep["overall_status"], "FAIL", f"{bone_name} scope={sc}: {rep}")
                self.assertFalse(rep["ok"])
                self.assertEqual(rep["checks"][ck_name]["status"], "FAIL")
            # CLI 실제 실행 확인 (--scope upper --strict-zero-tier1 -> exit 1)
            r_cli = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script), "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]), "--scope", "upper", "--strict-zero-tier1"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_cli.returncode, 1)
            self.assertIn("[FAIL]", r_cli.stdout)

    def test_60_corrupt_oob_r32_ib_cannot_fallback_to_r16_in_auto(self):
        # Astra P0-2: 손상된 R32 IB([1, 2, 65539]*4)는 draw_range 유/무 무관하게 auto에서 R16 폴백 차단!
        fx = _make_fullbody_fixture(self.tmp, "t60")
        bad_ib = fx["dir"] / "corrupt_r32.ib"
        bad_ib.write_bytes(np.array([1, 2, 65539] * 4, dtype=np.uint32).tobytes())
        for dr in (None, {"first_index": 0, "index_count": 3, "base_vertex": 0}):
            rep_auto = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib, ib_format="auto", draw_range=dr, scope="full")
            self.assertEqual(rep_auto["overall_status"], "INVALID_INPUT", f"dr={dr} fell back to R16: {rep_auto}")
            rep_r32 = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib, ib_format="r32_uint", draw_range=dr, scope="full")
            self.assertEqual(rep_r32["overall_status"], "INVALID_INPUT")
            rep_r16 = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib, ib_format="r16_uint", draw_range=dr, scope="full")
            self.assertNotEqual(rep_r16["overall_status"], "INVALID_INPUT")

    def test_61_three_vert_rear_ear_shift_and_one_sided_face_never_pass(self):
        # Astra P0-3 (귀 벽 최상단 3정점 +Y 12mm -> 32.5mm 실측 보고 & FAIL) + P1 #1 (단측 Face -> INCONCLUSIVE)!
        n_seg = 24
        def _steep_pts(z_off: float = 0.0):
            pts = []
            for i in range(12):
                th = np.pi * (i / 11.0)
                x = 0.055 * float(np.cos(th)); y = 0.0235 - 0.043 * float(np.sin(th)); z = 1.385 + 0.010 * (1.0 - float(np.sin(th))) + z_off
                pts.append([-x, y, z])
            for sx in (-1.0, 1.0):
                for k in range(6):
                    frac = (k + 1) / 6.0
                    pts.append([sx * (0.055 + 0.008 * frac), 0.0240 + 0.0025 * frac, 1.395 + 0.065 * frac + z_off])
            return pts

        fx = _make_fullbody_fixture(self.tmp, "t61_3v")
        pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        bl_old = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32)
        tx_old = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20)
        ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
        keep_n = len(pos_old) - 48
        ib_b = ib_old[(ib_old[:, 0] < keep_n) & (ib_old[:, 1] < keep_n) & (ib_old[:, 2] < keep_n)]
        face_pts = _steep_pts(0.0)
        neck_pos, neck_bl, neck_tx, neck_tris = [], bytearray(), bytearray(), []
        for r in range(4):
            r_pts = _steep_pts(-0.045 * (3 - r) / 3.0)
            if r == 3:
                for idx_p in (15, 16, 17):  # 왼쪽 귀 최상단 딱 3정점만 +Y 12mm!
                    r_pts[idx_p][1] += 0.012
            hw, nw, sw, av = [0.0, 0.25, 0.70, 1.0][r], [0.75, 0.75, 0.30, 0.0][r], [0.25, 0.0, 0.0, 0.0][r], [0, 80, 190, 255][r]
            for p in r_pts:
                neck_pos.append([p[0], p[1], p[2], 0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 1.0])
                neck_bl += np.array([hw, nw, sw, 0.0], dtype=np.float32).tobytes() + np.array([22, 21, 12, 0], dtype=np.uint32).tobytes()
                neck_tx += bytes([100, 128, 0, av]) + bytes(16)
            if r > 0:
                b0, b1 = keep_n + (r - 1) * n_seg, keep_n + r * n_seg
                for i in range(n_seg):
                    inext = (i + 1) % n_seg
                    neck_tris.extend([(b0 + i, b0 + inext, b1 + i), (b0 + inext, b1 + inext, b1 + i)])
        neck_tris.append((keep_n - 1, keep_n, keep_n + 1))
        fx["pos"].write_bytes(np.vstack([pos_old[:keep_n], np.array(neck_pos, dtype=np.float32)]).astype(np.float32).tobytes())
        fx["blend"].write_bytes(bl_old[:keep_n].tobytes() + bytes(neck_bl))
        fx["tex"].write_bytes(tx_old[:keep_n].tobytes() + bytes(neck_tx))
        fx["ib"].write_bytes(np.vstack([ib_b, np.array(neck_tris, dtype=np.uint32)]).ravel().tobytes())
        ff = _make_face_fixture(fx["dir"], face_pts, gap_z_mm=0.0, head_w=1.0)
        rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
        fw = rep["checks"]["face_body_seam_weld"]
        self.assertEqual(fw["status"], "FAIL", fw)
        self.assertGreater(fw["metrics"]["rear_ear_z_drop_l_mm"], 25.0)
        self.assertEqual(fw["metrics"]["rear_ear_behind_verts_l"], 3)

        # 단측 Face 5점(왼쪽만) + 반대쪽 Body 림 이동 -> 절대 PASS 불가 (INCONCLUSIVE)!
        fx1 = _make_fullbody_fixture(self.tmp, "t61_onesided")
        left_pts = [p for p in fx1["neck_rim_pts"] if p[0] < -0.006]  # buf_x < -6mm -> world X > +6mm (Left only)
        while len(left_pts) < 5:
            left_pts.append([left_pts[0][0] - 0.001, left_pts[0][1], left_pts[0][2]])
        ff1 = _make_face_fixture(fx1["dir"], left_pts, gap_z_mm=0.0, head_w=1.0)
        pb1 = np.frombuffer(fx1["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        for k in range(12):
            if pb1[len(pb1) - 12 + k, 0] > 0.005:  # world Right side
                pb1[len(pb1) - 12 + k, 1] += 0.060
        fx1["pos"].write_bytes(pb1.tobytes())
        rep1 = afb.audit_full_body(fx1["pos"], fx1["blend"], fx1["pal"], tex_path=fx1["tex"], ib_path=fx1["ib"], face_pos_path=ff1["face_pos"], scope="neck")
        self.assertFalse(rep1["ok"], rep1["checks"]["face_body_seam_weld"])
        self.assertIn(rep1["checks"]["face_body_seam_weld"]["status"], ("FAIL", "INCONCLUSIVE"))

    def test_62_atomic_write_toctou_race_and_ads_colon_blocked(self):
        # Astra P0-4 (fsync 직후 동시 파일 생성 시 force=False 기존 파일 보존) + P2 #2 (ADS 콜론 임시 파일 생성 전 거부)!
        d = self.tmp / "t62"; d.mkdir()
        dst = d / "race_out.json"
        real_fsync = os.fsync
        def _race_fsync(fd):
            real_fsync(fd)
            dst.write_text('{"other": 1}', encoding="utf-8")
        with mock.patch.object(os, "fsync", side_effect=_race_fsync):
            with self.assertRaises(ValueError):
                afb.atomic_write_json(dst, {"new": 2}, [], force=False)
        self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), {"other": 1})
        self.assertEqual([p for p in d.iterdir() if p.name.startswith(".audit_tmp_")], [])

        # ADS 콜론 경로: mkstemp 호출 자체가 실행되지 않고 즉시 ValueError 거부!
        with mock.patch.object(afb.tempfile, "mkstemp", side_effect=AssertionError("mkstemp should not be called for ADS")):
            with self.assertRaises(ValueError):
                afb.atomic_write_json(d / "mod.ini:stream.json", {"x": 1}, [], force=True)

    def test_63_meta_unmapped_conflict_no_promotion_collapse_guard_and_ring_boundary(self):
        # Astra P1 #2: metadata.unmapped=1 vs _meta.unmapped=2 충돌 거부 + 오염 메타의 동반 리포트 승격 차단!
        d = self.tmp / "t63"; d.mkdir()
        p_conf = d / "Test_palette_to_bone.json"
        p_conf.write_text(json.dumps({"metadata": {"unmapped": 1}, "_meta": {"unmapped": 2}, "palette": {"0": "Bip001 Pelvis"}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            afb.load_palette(p_conf)

        (d / "dump_map_report.json").write_text(json.dumps({"components": {"Bad": {"check_weight_L1": {"max": 0.0}, "unmapped": []}}}), encoding="utf-8")
        p_dirty = d / "Bad_palette_to_bone.json"
        p_dirty.write_text(json.dumps({"metadata": {"check_weight_l1_max": 0.45, "unmapped": 2}, "palette": {"0": "Bip001 Pelvis"}}), encoding="utf-8")
        _, _, meta_d = afb.load_palette(p_dirty)
        self.assertFalse(meta_d["reference_dump_verified"])

        # Astra P1 #3: collapse_duplicate_bones 직접 호출 시 음수/NaN/Inf 거부!
        I_t = np.array([[0, 0, 1, 2]], dtype=np.int64)
        for bad_w in ([0.5, -0.1, 0.5, 0.1], [0.5, np.nan, 0.5, 0.0], [0.5, np.inf, 0.0, 0.0]):
            with self.assertRaises(ValueError):
                afb.collapse_duplicate_bones(I_t, np.array([bad_w], dtype=np.float64))

        # Astra P2 #1: Bip001 R Rings / Bip001 L RingAccessory는 Finger가 아님, Bip001 L Ring01은 Finger!
        self.assertEqual(afb.classify_bone("Bip001 L Ring01"), "Finger")
        self.assertEqual(afb.classify_bone("Bip001 R Ring"), "Finger")
        self.assertNotEqual(afb.classify_bone("Bip001 R Rings"), "Finger")
        self.assertNotEqual(afb.classify_bone("Bip001 L RingAccessory"), "Finger")

    def test_64_face_blend_nan_topology_independent_and_unsupported_auto_read(self):
        # Sol #1: FaceBlend NaN이 IB 생략 / IB 있음·목 림 0점 / 유효 목 림 모두 일관되게 INVALID_INPUT!
        fx = _make_fullbody_fixture(self.tmp, "t64")
        fx_up = _make_fullbody_fixture(self.tmp, "t64_up", upper_only=True)
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        fb_raw = bytearray(ff["face_blend"].read_bytes())
        fb_raw[4:8] = struct.pack("<f", float("nan"))
        ff["face_blend"].write_bytes(bytes(fb_raw))

        r_noib = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=ff["face_pal"], scope="neck")
        r_norim = afb.audit_full_body(fx_up["pos"], fx_up["blend"], fx_up["pal"], ib_path=fx_up["ib"], face_pos_path=ff["face_pos"], face_blend_path=ff["face_blend"], face_palette_path=ff["face_pal"], scope="neck")
        self.assertEqual(r_noib["overall_status"], "INVALID_INPUT")
        self.assertEqual(r_norim["overall_status"], "INVALID_INPUT")

        # Sol #2: UNSUPPORTED_RIG 보고서 및 옵션 오류 조기 반환에도 auto_read_inputs 보존 + inspect-groups profile_sha256!
        bdir = fx["dir"] / "bsub"; bdir.mkdir()
        (bdir / "dump_map_report.json").write_text(json.dumps({"components": {}}), encoding="utf-8")
        pal_mix = bdir / "Mix_palette_to_bone.json"
        pm = json.loads(fx["pal"].read_text(encoding="utf-8")); pm["99"] = "Pelvis_L"
        pal_mix.write_text(json.dumps(pm), encoding="utf-8")
        r_unsup = afb.audit_full_body(fx["pos"], fx["blend"], pal_mix, scope="full")
        self.assertEqual(r_unsup["overall_status"], "UNSUPPORTED_RIG")
        self.assertIn(str(bdir / "dump_map_report.json"), r_unsup.get("auto_read_inputs", []))

        r_opt = afb.audit_full_body(fx["pos"], fx["blend"], pal_mix, tex_stride=20, scope="full")
        self.assertEqual(r_opt["overall_status"], "INVALID_INPUT")
        self.assertIn(str(bdir / "dump_map_report.json"), r_opt.get("auto_read_inputs", []))
        self.assertIsNotNone(r_opt["input_hashes"].get("pos_sha256"))

        ex_prof = SCRIPTS_DIR.parent / "profiles" / "zzz_fullbody_layout.example.json"
        r_ig = afb.inspect_vertex_groups_fullbody(fx["pos"], fx["blend"], profile_path=ex_prof)
        self.assertEqual(r_ig["input_hashes"].get("profile_sha256"), afb.sha256_file(ex_prof))

    def test_65_mid_ear_gap_fail_and_tall_rear_wall_caesar_not_fail_with_ref_body(self):
        # Opus GO 조건 1 & 2:
        # (A) 귀 벽 중간 25%만 +Y 12/20/30mm 밀림(꼭대기·아래쪽은 붙어있음!) -> mid_ear_gap_fail FAIL!
        # (B) 뒤쪽 벽이 높은 정상 목(Caesar형, dxz>4mm, 이음매 정점 100% 용접) -> FAIL 아님(INCONCLUSIVE), --ref-body-pos 제공 시 PASS!
        n_seg = 24
        def _ear_loop_pts(z_off: float = 0.0):
            # 닫힌 1D 경계 루프 순서: 앞턱 0..7 -> L귀벽 8..13 -> 뒤통수 14..17 -> R귀벽 18..23
            pts = []
            # 0..7 앞쪽(L->R)
            for i in range(8):
                th = np.pi * (i / 7.0)
                x = 0.050 * float(np.cos(th)); y = 0.015 - 0.035 * float(np.sin(th)); z = 1.385 + 0.010 * (1.0 - float(np.sin(th))) + z_off
                pts.append([-x, y, z])
            # 8..13 R 귀벽(아래->위, buf_x > +0.050 -> world X < -0.050)
            for k in range(6):
                f = (k + 1) / 6.0
                pts.append([0.052 + 0.008 * f, 0.016 + 0.008 * np.sin(np.pi * f), 1.395 + 0.060 * f + z_off])
            # 14..17 뒤통수(R->L, y=+0.055, z=1.450)
            for k in range(4):
                x_b = -0.035 + 0.070 * (k / 3.0)
                pts.append([-x_b, 0.055, 1.448 + z_off])
            # 18..23 L 귀벽(위->아래, buf_x < -0.050 -> world X > +0.050)
            for k in range(6):
                f = (6 - k) / 6.0
                pts.append([-(0.052 + 0.008 * f), 0.016 + 0.008 * np.sin(np.pi * f), 1.395 + 0.060 * f + z_off])
            return pts

        def _build_loop_mesh(tag: str, mode: str):
            fx = _make_fullbody_fixture(self.tmp, tag)
            pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
            bl_old = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32)
            tx_old = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20)
            ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
            keep_n = len(pos_old) - 48
            ib_b = ib_old[(ib_old[:, 0] < keep_n) & (ib_old[:, 1] < keep_n) & (ib_old[:, 2] < keep_n)]

            base_top = _ear_loop_pts(0.0)
            # Face는 앞턱(0..7) + R귀벽(8..13) + L귀벽(18..23)에 일치(뒤통수 14..17 제외)
            if mode == "caesar_tall_wall":
                # Caesar형: 공식/Face 이음매는 아래쪽(0..9, 22..23)만 붙고, 뒤쪽 벽(10..21)은 50mm 높고 dxz>=6mm 뒤통수 캡!
                face_pts = [base_top[i] for i in list(range(10)) + [22, 23]]
                # 귀 상단 장식점(이음매 아님, y=0.026, z=1.480)
                face_pts += [[-0.068, 0.026, 1.480], [0.068, 0.026, 1.480]]
            else:
                face_pts = [base_top[i] for i in list(range(14)) + list(range(18, 24))]

            neck_pos, neck_bl, neck_tx, neck_tris = [], bytearray(), bytearray(), []
            for r in range(4):
                r_pts = _ear_loop_pts(-0.045 * (3 - r) / 3.0)
                if r == 3 and mode.startswith("mid_"):
                    sh = float(mode.split("_")[1]) / 1000.0
                    # 귀 벽 중간(10,11 및 20,21: 꼭대기 13/18과 아래 8/23은 그대로 붙어있음!)만 +Y 이동!
                    for idx_p in (10, 11, 20, 21):
                        r_pts[idx_p][1] += sh
                elif r == 3 and mode == "caesar_tall_wall":
                    # 뒤쪽 벽(10..21)을 뒤(y=+0.042~+0.065) & 위(z=+0.050) + X 오프셋(+6mm -> dxz>=6mm)로 높인 정상 Caesar형
                    for idx_p in (10, 11, 12, 13):
                        r_pts[idx_p][0] += 0.008; r_pts[idx_p][1] = 0.040 + 0.004 * (idx_p - 10); r_pts[idx_p][2] = 1.445 + 0.006 * (idx_p - 10)
                    for idx_p in (18, 19, 20, 21):
                        r_pts[idx_p][0] -= 0.008; r_pts[idx_p][1] = 0.040 + 0.004 * (21 - idx_p); r_pts[idx_p][2] = 1.445 + 0.006 * (21 - idx_p)
                hw, nw, sw, av = [0.0, 0.25, 0.70, 1.0][r], [0.75, 0.75, 0.30, 0.0][r], [0.25, 0.0, 0.0, 0.0][r], [0, 80, 190, 255][r]
                for p in r_pts:
                    neck_pos.append([p[0], p[1], p[2], 0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 1.0])
                    neck_bl += np.array([hw, nw, sw, 0.0], dtype=np.float32).tobytes() + np.array([22, 21, 12, 0], dtype=np.uint32).tobytes()
                    neck_tx += bytes([100, 128, 0, av]) + bytes(16)
                if r > 0:
                    b0, b1 = keep_n + (r - 1) * n_seg, keep_n + r * n_seg
                    for i in range(n_seg):
                        inext = (i + 1) % n_seg
                        neck_tris.extend([(b0 + i, b0 + inext, b1 + i), (b0 + inext, b1 + inext, b1 + i)])
            neck_tris.append((keep_n - 1, keep_n, keep_n + 1))
            fx["pos"].write_bytes(np.vstack([pos_old[:keep_n], np.array(neck_pos, dtype=np.float32)]).astype(np.float32).tobytes())
            fx["blend"].write_bytes(bl_old[:keep_n].tobytes() + bytes(neck_bl))
            fx["tex"].write_bytes(tx_old[:keep_n].tobytes() + bytes(neck_tx))
            fx["ib"].write_bytes(np.vstack([ib_b, np.array(neck_tris, dtype=np.uint32)]).ravel().tobytes())
            ff = _make_face_fixture(fx["dir"], face_pts, gap_z_mm=0.0, head_w=1.0)
            return fx, ff

        # (A) 정상은 PASS, 귀 벽 중간 12/20/30mm는 모두 mid_ear_gap FAIL!
        fx_ok, ff_ok = _build_loop_mesh("t65_ok", "clean")
        rep_ok = afb.audit_full_body(fx_ok["pos"], fx_ok["blend"], fx_ok["pal"], tex_path=fx_ok["tex"], ib_path=fx_ok["ib"], face_pos_path=ff_ok["face_pos"], scope="neck")
        self.assertEqual(rep_ok["checks"]["face_body_seam_weld"]["status"], "PASS", rep_ok["checks"]["face_body_seam_weld"])

        for sh in (12, 20, 30):
            fx_m, ff_m = _build_loop_mesh(f"t65_mid_{sh}", f"mid_{sh}")
            rep_m = afb.audit_full_body(fx_m["pos"], fx_m["blend"], fx_m["pal"], tex_path=fx_m["tex"], ib_path=fx_m["ib"], face_pos_path=ff_m["face_pos"], scope="neck")
            fw_m = rep_m["checks"]["face_body_seam_weld"]
            self.assertEqual(fw_m["status"], "FAIL", f"mid {sh}mm escaped: {fw_m}")
            self.assertIn("FACE_SEAM_MID_EAR_GAP_FAIL", fw_m["summary"])

        # (B) Caesar형 높은 뒤통수 벽: --ref-body-pos 없이는 FAIL이 아님(INCONCLUSIVE), 순정 --ref-body-pos 주면 PASS!
        fx_cs, ff_cs = _build_loop_mesh("t65_caesar", "caesar_tall_wall")
        rep_cs = afb.audit_full_body(fx_cs["pos"], fx_cs["blend"], fx_cs["pal"], tex_path=fx_cs["tex"], ib_path=fx_cs["ib"], face_pos_path=ff_cs["face_pos"], scope="neck")
        self.assertNotEqual(rep_cs["checks"]["face_body_seam_weld"]["status"], "FAIL", rep_cs["checks"]["face_body_seam_weld"])
        rep_cs_ref = afb.audit_full_body(
            fx_cs["pos"], fx_cs["blend"], fx_cs["pal"], tex_path=fx_cs["tex"], ib_path=fx_cs["ib"],
            face_pos_path=ff_cs["face_pos"], ref_body_pos_path=fx_ok["pos"], scope="neck",
        )
        self.assertEqual(rep_cs_ref["checks"]["face_body_seam_weld"]["status"], "PASS", rep_cs_ref["checks"]["face_body_seam_weld"])
        self.assertEqual(rep_cs_ref["checks"]["face_body_seam_weld"]["metrics"]["ref_seam_coverage_pct"], 100.0)

    def test_66_ref_body_outside_rim_diff_warns_and_self_ref_rejected(self):
        # Opus #1 & #2:
        # (A) 정상 이음매인데 순정 ref에 목 림 밖(이마/관자놀이) 접촉점이 섞인 경우 FAIL이 아닌 WARN(ok=True)!
        # (B) 깨진 목(rear_zdrop>15mm)에 자기 자신을 --ref-body-pos로 넘기면 승격 차단(INCONCLUSIVE 유지)!
        fx = _make_fullbody_fixture(self.tmp, "t66_ok")
        # 목 림 12점 + 이마/관자놀이(z=1.59) 4점이 있는 Face & 순정 ref 생성
        face_pts = list(fx["neck_rim_pts"]) + [
            [-0.04, -0.05, 1.59], [0.04, -0.05, 1.59], [-0.05, 0.00, 1.58], [0.05, 0.00, 1.58],
        ]
        ff = _make_face_fixture(fx["dir"], face_pts, gap_z_mm=0.0, head_w=1.0)
        # 순정 ref에는 이마 4점도 포함돼 있지만, 대상 모드에는 목 림 12점만 있음 (Jane/Trigger 패턴!)
        ref_p = fx["dir"] / "ref_with_forehead.buf"
        pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        extra = np.array([[p[0], p[1], p[2], 0, -1, 0, 1, 0, 0, 1] for p in face_pts[-4:]], dtype=np.float32)
        ref_p.write_bytes(np.vstack([pos_old, extra]).astype(np.float32).tobytes())

        rep = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], ref_body_pos_path=ref_p, scope="neck",
        )
        fw = rep["checks"]["face_body_seam_weld"]
        self.assertIn(fw["status"], ("PASS", "WARN"), fw)
        self.assertTrue(rep["ok"], rep)

        # (B) 자기 자신 --ref-body-pos 거부 확인
        rep_self = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], ref_body_pos_path=fx["pos"], scope="neck",
        )
        fw_self = rep_self["checks"]["face_body_seam_weld"]
        self.assertTrue(fw_self["metrics"].get("ref_equals_target"), fw_self)
        self.assertIn("FACE_SEAM_REF_EQUALS_TARGET", fw_self["summary"])

    def test_67_midline_verts_do_not_hide_one_sided_face_omission(self):
        # Astra P0-1: 중앙선(x=0) 정점이 남아 있어도 한쪽 측면(|x|>5mm) Face가 통째로 빠지면 INCONCLUSIVE 차단!
        fx = _make_fullbody_fixture(self.tmp, "t67")
        # _make_fullbody_fixture는 buf_x를 그대로 저장하고 audit이 [-1,1,1] 반전하므로 buf_x <= +0.005 가 world X >= -0.005 (좌측+중앙선)
        pts_half = [p for p in fx["neck_rim_pts"] if p[0] <= 0.005]
        ff = _make_face_fixture(fx["dir"], pts_half, gap_z_mm=0.0, head_w=1.0)
        # 누락된 반대측(world X > +0.005 -> buf_x < -0.005) Body 림 정점을 +Y 60mm 뒤로 이동
        pb = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        rim_sl = pb[-12:]
        for i in range(12):
            if rim_sl[i, 0] < -0.005:
                rim_sl[i, 1] += 0.060
        fx["pos"].write_bytes(pb.tobytes())
        rep = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], scope="neck",
        )
        fw = rep["checks"]["face_body_seam_weld"]
        self.assertEqual(fw["status"], "INCONCLUSIVE", fw)
        self.assertFalse(rep["ok"])
        self.assertIn("FACE_SEAM_ONE_SIDED_FACE_INCOMPLETE", fw["summary"])

    def test_68_ref_body_duplicate_point_and_orphan_vertex_blocked(self):
        # Astra P0-2 (동일점 5회 반복 ref 무효) & P0-3 (IB 미참조 고아 정점 추가 은폐 차단)
        fx = _make_fullbody_fixture(self.tmp, "t68")
        ff = _make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=0.0, head_w=1.0)
        # 동일점 5회 반복 ref -> 고유점 1개 -> ref_seam_valid=False!
        p0 = fx["neck_rim_pts"][0]
        dup_arr = np.tile(np.array([[p0[0], p0[1], p0[2], 0, -1, 0, 1, 0, 0, 1]], dtype=np.float32), (5, 1))
        dup_ref = fx["dir"] / "dup_ref.buf"
        dup_ref.write_bytes(dup_arr.tobytes())
        rep_dup = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], ref_body_pos_path=dup_ref, scope="neck",
        )
        fw_dup = rep_dup["checks"]["face_body_seam_weld"]
        self.assertFalse(fw_dup["metrics"].get("ref_seam_valid", True), fw_dup)
        self.assertEqual(fw_dup["metrics"].get("ref_seam_unique_verts"), 1)

        # P0-3: 원본 Body를 ref로 보관, 림 3점을 +X 3mm/+Y 12mm 이동 후 원래 좌표 고아 정점 3개를 IB 미참조로 추가 -> ref_cov < 100%!
        ref_clean = fx["dir"] / "ref_clean.buf"
        ref_clean.write_bytes(fx["pos"].read_bytes())
        pb = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10).copy()
        bl_old = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32)
        tx_old = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20)
        orphans_p = pb[-3:].copy()
        pb[-3:, 0] += 0.003; pb[-3:, 1] += 0.012
        fx["pos"].write_bytes(np.vstack([pb, orphans_p]).astype(np.float32).tobytes())
        fx["blend"].write_bytes(np.vstack([bl_old, bl_old[-3:]]).tobytes())
        fx["tex"].write_bytes(np.vstack([tx_old, tx_old[-3:]]).tobytes())
        rep_orp = afb.audit_full_body(
            fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"],
            face_pos_path=ff["face_pos"], ref_body_pos_path=ref_clean, scope="neck",
        )
        # BP(유효 림)에만 검색하므로 고아 정점에 속지 않고 ref_cov < 100%!
        self.assertLess(rep_orp["checks"]["face_body_seam_weld"]["metrics"]["ref_seam_coverage_pct"], 100.0)

    def test_69_single_top_ear_vertex_parallel_shift_fails(self):
        # Astra P0-4: 귀 벽 최상단 단일 정점 +Y 12mm / 20mm 평행 이탈(z_drop=10mm<=15mm)도 FAIL!
        n_seg = 24
        def _ear_loop(z_off: float = 0.0):
            pts = []
            for i in range(8):
                th = np.pi * (i / 7.0)
                x = 0.050 * float(np.cos(th)); y = 0.015 - 0.035 * float(np.sin(th)); z = 1.385 + 0.010 * (1.0 - float(np.sin(th))) + z_off
                pts.append([-x, y, z])
            for k in range(6):
                f = (k + 1) / 6.0
                pts.append([0.052 + 0.008 * f, 0.016 + 0.008 * np.sin(np.pi * f), 1.395 + 0.060 * f + z_off])
            for k in range(4):
                x_b = -0.035 + 0.070 * (k / 3.0)
                pts.append([-x_b, 0.055, 1.448 + z_off])
            for k in range(6):
                f = (6 - k) / 6.0
                pts.append([-(0.052 + 0.008 * f), 0.016 + 0.008 * np.sin(np.pi * f), 1.395 + 0.060 * f + z_off])
            return pts

        for sh_mm in (12.0, 20.0):
            fx = _make_fullbody_fixture(self.tmp, f"t69_{int(sh_mm)}")
            pos_old = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
            bl_old = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32)
            tx_old = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20)
            ib_old = np.frombuffer(fx["ib"].read_bytes(), dtype=np.uint32).reshape(-1, 3)
            keep_n = len(pos_old) - 48
            ib_b = ib_old[(ib_old[:, 0] < keep_n) & (ib_old[:, 1] < keep_n) & (ib_old[:, 2] < keep_n)]
            base_top = _ear_loop(0.0)
            face_pts = [base_top[i] for i in list(range(14)) + list(range(18, 24))]
            neck_pos, neck_bl, neck_tx, neck_tris = [], bytearray(), bytearray(), []
            for r in range(4):
                r_pts = _ear_loop(-0.045 * (3 - r) / 3.0)
                if r == 3:
                    # 최상단 귀 벽 단일 정점(idx 13)만 +Y 평행 이동!
                    r_pts[13][1] += sh_mm / 1000.0
                hw, nw, sw, av = [0.0, 0.25, 0.70, 1.0][r], [0.75, 0.75, 0.30, 0.0][r], [0.25, 0.0, 0.0, 0.0][r], [0, 80, 190, 255][r]
                for p in r_pts:
                    neck_pos.append([p[0], p[1], p[2], 0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 1.0])
                    neck_bl += np.array([hw, nw, sw, 0.0], dtype=np.float32).tobytes() + np.array([22, 21, 12, 0], dtype=np.uint32).tobytes()
                    neck_tx += bytes([100, 128, 0, av]) + bytes(16)
                if r > 0:
                    b0, b1 = keep_n + (r - 1) * n_seg, keep_n + r * n_seg
                    for i in range(n_seg):
                        inext = (i + 1) % n_seg
                        neck_tris.extend([(b0 + i, b0 + inext, b1 + i), (b0 + inext, b1 + inext, b1 + i)])
            neck_tris.append((keep_n - 1, keep_n, keep_n + 1))
            fx["pos"].write_bytes(np.vstack([pos_old[:keep_n], np.array(neck_pos, dtype=np.float32)]).astype(np.float32).tobytes())
            fx["blend"].write_bytes(bl_old[:keep_n].tobytes() + bytes(neck_bl))
            fx["tex"].write_bytes(tx_old[:keep_n].tobytes() + bytes(neck_tx))
            fx["ib"].write_bytes(np.vstack([ib_b, np.array(neck_tris, dtype=np.uint32)]).ravel().tobytes())
            ff = _make_face_fixture(fx["dir"], face_pts, gap_z_mm=0.0, head_w=1.0)
            rep = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck")
            self.assertEqual(rep["checks"]["face_body_seam_weld"]["status"], "FAIL", f"single ear +{sh_mm}mm escaped: {rep['checks']['face_body_seam_weld']}")

    def test_70_corrupt_r32_2_3_65536_auto_rejected(self):
        # Astra P1-1: [2, 3, 65536]*4 (hi_zero=66.7%, lo_zero=33.3%)가 auto에서 R16으로 폴백하지 않고 거부됨!
        fx = _make_fullbody_fixture(self.tmp, "t70")
        bad_ib = fx["dir"] / "bad_r32_65536.ib"
        bad_ib.write_bytes(np.array([2, 3, 65536] * 4, dtype=np.uint32).tobytes())
        r_full = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib, ib_format="auto")
        r_dr = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=bad_ib, ib_format="auto", draw_range={"first_index": 0, "index_count": 3, "base_vertex": 0})
        self.assertEqual(r_full["overall_status"], "INVALID_INPUT", r_full)
        self.assertEqual(r_dr["overall_status"], "INVALID_INPUT", r_dr)

    def test_71_no_hardlink_fallback_handles_partial_write_and_enospc_cleanup(self):
        # Astra P1-2: os.link 미지원 FS 폴백에서 부분 os.write 완결 및 ENOSPC 실패 시 0바이트 잔여 파일 0건!
        dst1 = self.tmp / "fb_partial.json"
        real_write = os.write
        def _one_byte_write(fd, buf):
            return real_write(fd, bytes(buf)[:1])
        with mock.patch.object(os, "link", side_effect=OSError("hardlink unsupported")), \
             mock.patch.object(os, "write", side_effect=_one_byte_write):
            afb.atomic_write_json(dst1, {"ok": True, "msg": "full_payload"}, [], force=False)
        self.assertEqual(json.loads(dst1.read_text(encoding="utf-8")), {"ok": True, "msg": "full_payload"})

        dst2 = self.tmp / "fb_enospc.json"
        with mock.patch.object(os, "link", side_effect=OSError("hardlink unsupported")), \
             mock.patch.object(os, "write", side_effect=OSError("No space left on device")):
            with self.assertRaises(OSError):
                afb.atomic_write_json(dst2, {"ok": True}, [], force=False)
        self.assertFalse(dst2.exists(), "0-byte partial file left behind after ENOSPC")


if __name__ == "__main__":
    unittest.main(verbosity=2)
