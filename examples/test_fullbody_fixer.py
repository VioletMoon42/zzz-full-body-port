#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""100% 합성 버퍼 기반 ZZZ 비파괴 전신 자동 치료기(fix_full_body.py v3.0.0) 검증 테스트 (9개 시나리오).

원본 입력 파일 SHA-256 불변, Cloth_Physics>=25% 보호, 보존 본 우선 Top-4 정규화,
BEFORE FAIL -> AFTER PASS 전 모듈 개선, 후보 A/B & 토글 INI 생성,
ZZZ 0.0° 확정 TEXCOORD1 외곽선 스무스 노멀 재베이크를 검증한다.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

EXAMPLES_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = EXAMPLES_DIR.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(EXAMPLES_DIR))
import audit_full_body as afb  # noqa: E402
import fix_full_body as ffb  # noqa: E402
import test_synthetic_fullbody_audit as tsa  # noqa: E402


class TestFullBodyFixerV3(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_01_refuses_in_place_overwrite_same_dir(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f01")
        with self.assertRaises(ValueError):
            ffb.fix_full_body(fx["pos"], fx["blend"], fx["pal"], fx["dir"], do_color_gamma=True)

    def test_02_fix_pelvis_fixn_and_ab_candidates_before_fail_after_pass(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f02", add_fixn=True, pelvis01_w=0.22)
        h_before = afb.sha256_file(fx["blend"])
        out_dir = self.tmp / "f02_out"
        rep = ffb.fix_full_body(
            fx["pos"], fx["blend"], fx["pal"], out_dir,
            tex_path=fx["tex"], ib_path=fx["ib"],
            do_pelvis_fixn=True, do_pelvis_ab=True,
        )
        # 원본 입력 파일 100% 불변!
        self.assertEqual(afb.sha256_file(fx["blend"]), h_before)
        self.assertEqual(rep["before_overall"], "FAIL")
        self.assertIn(rep["after_overall"], ("PASS", "WARN"), rep)
        self.assertEqual(rep["after_candidate_b_overall"], "PASS", rep)
        # 후보 B에서는 --strict-zero-tier1도 PASS!
        rep_b_strict = afb.audit_full_body(
            out_dir / fx["pos"].name, Path(rep["outputs"]["candidate_b_blend"]), fx["pal"],
            tex_path=out_dir / fx["tex"].name, ib_path=fx["ib"], strict_zero_tier1=True,
        )
        self.assertEqual(rep_b_strict["overall_status"], "PASS", rep_b_strict)
        # 실시간 A/B 토글 INI 스니펫 존재 확인
        ini_p = Path(rep["outputs"]["toggle_ini_snippet"])
        self.assertTrue(ini_p.is_file())
        ini_txt = ini_p.read_text(encoding="utf-8")
        self.assertIn("$pelvis_ab", ini_txt)
        self.assertIn("CandidateA.buf", ini_txt)
        self.assertIn("CandidateB.buf", ini_txt)

    def test_03_fix_color_gamma_bit5_and_neck_color_a_transplant(self):
        fx_ref = tsa._make_fullbody_fixture(self.tmp, "f03_ref", neck_color_a=255)
        fx = tsa._make_fullbody_fixture(self.tmp, "f03_bad", neck_color_a=0, color_b_val=32)
        # 감마 드리프트(G=188) 직접 주입
        tb = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20).copy()
        tb[:, 1] = 188
        fx["tex"].write_bytes(tb.tobytes())
        out_dir = self.tmp / "f03_out"
        rep = ffb.fix_full_body(
            fx["pos"], fx["blend"], fx["pal"], out_dir,
            tex_path=fx["tex"], ib_path=fx["ib"],
            ref_body_pos_path=fx_ref["pos"], ref_body_tex_path=fx_ref["tex"],
            do_color_gamma=True,
        )
        self.assertEqual(rep["before_overall"], "FAIL")
        self.assertEqual(rep["after_issues"], [], rep)
        self.assertEqual(rep["after_overall"], "PASS", rep)
        # 목 COLOR.A가 순정 참조에서 정확히 이식돼 PASS 됐는지 검증
        a_rep = afb.audit_full_body(out_dir / fx["pos"].name, out_dir / fx["blend"].name, fx["pal"], tex_path=out_dir / fx["tex"].name, ib_path=fx["ib"])
        self.assertEqual(a_rep["checks"]["neck_color_a_transition"]["status"], "PASS", a_rep["checks"]["neck_color_a_transition"])
        self.assertGreater(a_rep["checks"]["neck_color_a_transition"]["metrics"]["rim_A_mean"], 200.0)

    def test_04_fix_neck_rim_head_lock_and_optional_snap(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f04", neck_head_pct=0.45)
        ff = tsa._make_face_fixture(fx["dir"], fx["neck_rim_pts"], gap_z_mm=1.2, head_w=1.0)
        out_dir = self.tmp / "f04_out"
        rep = ffb.fix_full_body(
            fx["pos"], fx["blend"], fx["pal"], out_dir,
            tex_path=fx["tex"], ib_path=fx["ib"], face_pos_path=ff["face_pos"],
            scope="neck", do_neck_rim=True, snap_neck_mm=3.0,
        )
        self.assertEqual(rep["before_overall"], "FAIL")
        self.assertEqual(rep["after_issues"], [], rep)
        self.assertEqual(rep["after_overall"], "PASS", rep)
        a_rep = afb.audit_full_body(
            out_dir / fx["pos"].name, out_dir / fx["blend"].name, fx["pal"],
            tex_path=out_dir / fx["tex"].name, ib_path=fx["ib"], face_pos_path=ff["face_pos"], scope="neck",
        )
        self.assertEqual(a_rep["checks"]["neck_rim_head_weight"]["metrics"]["rim_head_pct"], 100.0)
        self.assertLess(a_rep["checks"]["face_body_seam_weld"]["metrics"]["gap_p95_mm"], 0.05)

    def test_05_fix_lr_bleed_and_protect_cloth_physics(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f05")
        pal = json.loads(fx["pal"].read_text(encoding="utf-8"))
        pal["88"] = "Cloth_Skirt_01"
        fx["pal"].write_text(json.dumps(pal), encoding="utf-8")
        # 우측 본 ID 하나 찾기 (L측 world X > +0.008 정점에 반대측 R본 20% 오염 주입!)
        r_bid = next(int(k) for k, v in pal.items() if afb.bone_side(v) == "R")
        pos_arr = np.frombuffer(fx["pos"].read_bytes(), dtype=np.float32).reshape(-1, 10)
        wx = -pos_arr[:, 0]
        bb = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32).copy()
        w_view = np.ascontiguousarray(bb[:, :16]).view(np.float32).reshape(-1, 4).copy()
        i_view = np.ascontiguousarray(bb[:, 16:32]).view(np.uint32).reshape(-1, 4).copy()
        left_ids = np.flatnonzero(wx > 0.015)
        for vi in left_ids:
            w_view[vi] = [0.60, 0.20, 0.20, 0.0]
            i_view[vi, 2] = r_bid
        # 첫 좌측 정점을 물리 천 80% + 반대측 본 20%로 설정 -> 절대 건드리지 않아야 함!
        cloth_vi = int(left_ids[0])
        w_view[cloth_vi] = [0.80, 0.20, 0.0, 0.0]
        i_view[cloth_vi] = [88, r_bid, 0, 0]
        bb[:, :16] = w_view.view(np.uint8).reshape(-1, 16)
        bb[:, 16:32] = i_view.view(np.uint8).reshape(-1, 16)
        cloth_bytes = bytes(bb[cloth_vi])
        fx["blend"].write_bytes(bb.tobytes())

        out_dir = self.tmp / "f05_out"
        rep = ffb.fix_full_body(
            fx["pos"], fx["blend"], fx["pal"], out_dir,
            tex_path=fx["tex"], ib_path=fx["ib"], do_lr_bleed=True,
        )
        self.assertEqual(rep["before_overall"], "FAIL")
        self.assertEqual(rep["after_issues"], [], rep)
        self.assertEqual(rep["changed_check_statuses"]["lr_cross_bleed"], {"before": "FAIL", "after": "PASS"})
        self.assertEqual(rep["changed_check_statuses"]["upper_lr_cross_bleed"], {"before": "FAIL", "after": "PASS"})
        # 물리 천 정점 cloth_vi는 단 1바이트도 수정되지 않음!
        out_bb = np.frombuffer((out_dir / fx["blend"].name).read_bytes(), dtype=np.uint8).reshape(-1, 32)
        self.assertEqual(bytes(out_bb[cloth_vi]), cloth_bytes)

    def test_06_legacy_rig_safely_skips_modern_pelvis_fix(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f06_leg", legacy=True)
        out_dir = self.tmp / "f06_out"
        rep = ffb.fix_full_body(
            fx["pos"], fx["blend"], fx["pal"], out_dir,
            tex_path=fx["tex"], ib_path=fx["ib"], do_pelvis_fixn=True, do_pelvis_ab=True,
        )
        self.assertEqual(rep["rig_generation"], "legacy_pelvis_lr")
        skips = [a for a in rep["actions"] if a["status"] == "SKIPPED"]
        self.assertEqual(len(skips), 2)
        self.assertFalse(rep["outputs"]["blend_modified"])

    def test_07_rebake_texcoord1_welds_hard_crease_to_0deg_without_changing_normal(self):
        # 동일 위치에 90° 꺾인 두 정점(단차 경계!)에 TEXCOORD1 재베이크 -> 음영 NORMAL 불변, 복원 Ns 각도차 0.00°!
        n_v = 4
        # 0,1번 정점이 동일 위치 (0,0,1), NORMAL이 (+1,0,0) vs (0,+1,0) 90° 꺾임!
        P = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0], [0.1, 0.0, 1.0], [0.0, 0.1, 1.0]], dtype=np.float32)
        N = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
        TG = np.array([
            [0.0, 1.0, 0.0, 1.0],
            [-1.0, 0.0, 0.0, -1.0],  # 일부러 T.w = -1.0 혼합!
            [0.0, 1.0, 0.0, 1.0],
            [-1.0, 0.0, 0.0, -1.0],
        ], dtype=np.float32)
        pos_arr = np.hstack([P, N, TG]).astype(np.float32)
        tex_arr = np.zeros((n_v, 20), dtype=np.uint8)
        tex_arr[:, 0:4] = [100, 128, 0, 0]
        prof = afb.load_profile(None)
        new_tex, stats = ffb._rebake_texcoord1_raw(pos_arr.tobytes(), tex_arr.tobytes(), prof, tex_stride=20)
        self.assertEqual(stats["hard_edge_verts_with_uv1_ge_005"], 2)
        # 복원 검증: 두 정점의 UV1로부터 탄젠트 기저로 복원한 Ns가 정확히 (1/√2, 1/√2, 0)으로 0.00° 일치!
        tb = np.frombuffer(new_tex, dtype=np.uint8).reshape(n_v, 20)
        uv1 = np.ascontiguousarray(tb[:, 8:16]).view(np.float32).reshape(n_v, 2).astype(np.float64)
        rec = []
        for i in (0, 1):
            ni = N[i].astype(np.float64)
            ti = TG[i, :3].astype(np.float64)
            bi = np.cross(ni, ti) * float(TG[i, 3])
            u, v = uv1[i]
            z = np.sqrt(max(0.0, 1.0 - u * u - v * v))
            rec.append(u * ti + v * bi + z * ni)
        ang_diff = float(np.degrees(np.arccos(np.clip(np.dot(rec[0], rec[1]), -1.0, 1.0))))
        self.assertLess(ang_diff, 0.01, f"Crease TEXCOORD1 weld failed: diff={ang_diff}deg")
        # 음영 NORMAL(pos_arr)은 아예 건드리지 않았음!

    def test_08_cli_preset_safe_all_end_to_end(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f08", add_fixn=True, pelvis01_w=0.20, color_b_val=32, neck_head_pct=0.50)
        tb = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20).copy()
        tb[:, 1] = 188
        fx["tex"].write_bytes(tb.tobytes())
        out_dir = self.tmp / "f08_out"
        script = SCRIPTS_DIR / "fix_full_body.py"
        r = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8", str(script),
                "--pos", str(fx["pos"]), "--blend", str(fx["blend"]), "--palette", str(fx["pal"]),
                "--tex", str(fx["tex"]), "--ib", str(fx["ib"]),
                "--out-dir", str(out_dir), "--preset", "safe-all",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
        self.assertIn("BEFORE=FAIL -> AFTER=", r.stdout)
        rep = json.loads((out_dir / "fix_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["before_overall"], "FAIL")
        self.assertIn(rep["after_overall"], ("PASS", "WARN"))
        self.assertEqual(rep["after_candidate_b_overall"], "PASS")

    def test_09_fix_edge_l1_reduces_sharp_weight_step(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f09")
        # 하체 정점들 중 짝수/홀수 행에 급격한 본 스위치를 넣어 L1 > 0.6 유발
        pal = json.loads(fx["pal"].read_text(encoding="utf-8"))
        pel_id = next(int(k) for k, v in pal.items() if afb.classify_bone(v) == "Bip001_Pelvis")
        th_id = next(int(k) for k, v in pal.items() if afb.classify_bone(v) == "Bip001_Thigh")
        bb = np.frombuffer(fx["blend"].read_bytes(), dtype=np.uint8).reshape(-1, 32).copy()
        w_view = np.ascontiguousarray(bb[:, :16]).view(np.float32).reshape(-1, 4).copy()
        i_view = np.ascontiguousarray(bb[:, 16:32]).view(np.uint32).reshape(-1, 4).copy()
        for vi in range(0, 24, 2):
            w_view[vi] = [1.0, 0.0, 0.0, 0.0]; i_view[vi] = [pel_id, 0, 0, 0]
            w_view[vi + 1] = [1.0, 0.0, 0.0, 0.0]; i_view[vi + 1] = [th_id, 0, 0, 0]
        bb[:, :16] = w_view.view(np.uint8).reshape(-1, 16)
        bb[:, 16:32] = i_view.view(np.uint8).reshape(-1, 16)
        fx["blend"].write_bytes(bb.tobytes())
        out_dir = self.tmp / "f09_out"
        rep = ffb.fix_full_body(fx["pos"], fx["blend"], fx["pal"], out_dir, ib_path=fx["ib"], do_edge_l1=True)
        sm_act = [a for a in rep["actions"] if a["action"] == "fix_edge_l1"][0]
        self.assertGreater(sm_act["smoothed_verts"], 0)
        b_l1 = afb.audit_full_body(fx["pos"], fx["blend"], fx["pal"], ib_path=fx["ib"])["checks"]["edge_l1_gradient"]["metrics"]["gt_06_pct"]
        a_l1 = afb.audit_full_body(out_dir / fx["pos"].name, out_dir / fx["blend"].name, fx["pal"], ib_path=fx["ib"])["checks"]["edge_l1_gradient"]["metrics"]["gt_06_pct"]
        self.assertLess(a_l1, b_l1)

    def test_10_color_gamma_preserves_official_g255_hands(self):
        fx = tsa._make_fullbody_fixture(self.tmp, "f10")
        tb = np.frombuffer(fx["tex"].read_bytes(), dtype=np.uint8).reshape(-1, 20).copy()
        # 앞쪽 10정점은 공식 순정 손의 G=255, 나머지는 감마 드리프트 G=188 주입
        tb[:, 1] = 188
        tb[:10, 1] = 255
        fx["tex"].write_bytes(tb.tobytes())
        out_dir = self.tmp / "f10_out"
        rep = ffb.fix_full_body(fx["pos"], fx["blend"], fx["pal"], out_dir, tex_path=fx["tex"], ib_path=fx["ib"], do_color_gamma=True)
        act = [a for a in rep["actions"] if a["action"] == "fix_color_gamma"][0]
        self.assertEqual(act["g_preserved_255_verts"], 10)
        self.assertGreater(act["g_fixed_verts"], 0)
        out_tb = np.frombuffer((out_dir / fx["tex"].name).read_bytes(), dtype=np.uint8).reshape(-1, 20)
        self.assertTrue(np.all(out_tb[:10, 1] == 255), "Official G=255 vertices must be preserved!")
        self.assertTrue(np.all(out_tb[10:, 1] == 128), "Drifted G=188 vertices must be fixed to 128!")


if __name__ == "__main__":
    unittest.main(verbosity=2)
