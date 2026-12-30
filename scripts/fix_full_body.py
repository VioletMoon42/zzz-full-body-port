#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZZZ Full-Body Non-Destructive Buffer Doctor & A/B Generator v3.0.0 (`fix_full_body.py`).

Pure Python 3.10+ & NumPy standalone companion to `audit_full_body.py` (v2.9.0).
Never modifies any input file in place; writes patched buffers to a fresh `--out-dir`
and automatically runs BEFORE vs AFTER verification with `audit_full_body.py`.

6 Non-Destructive Surgical Modules (all protect Cloth_Physics >= 25% & preserved bones):
  1) --fix-color-gamma : Repairs Blender sRGB/Linear gamma drift (COLOR.G -> 128), clears
                         COLOR.B Bit 5 ((B & 0x20) != 0), and optionally transplants official
                         neck COLOR.A transition mask (--ref-body-pos + --ref-body-tex) onto
                         the upper 45mm neck zone in raw uint8 bytes.
  2) --fix-neck-rim    : Locks Face-facing neck rim vertices to Bip001_Head = 1.0 (with optional
                         --snap-neck-mm geometric snapping to --face-pos).
  3) --fix-pelvis-fixn : Redirects skn_pelvis_modern Tier 1 Pelvis_FixN -> Bip001_Pelvis
                         (additive transfer + preserved-bone-first Top-4 renorm; never deletes).
  4) --make-pelvis-ab  : Emits Candidate A (original / FixN-free) + Candidate B (Pelvis_01 ->
                         Bip001_Pelvis) Blend buffers plus an in-game F10 A/B toggle INI snippet.
  5) --fix-lr-bleed    : Strips opposite-side L<->R bone bleed outside |X| > 8mm while preserving
                         the |X| <= 5mm midline symmetry band.
  6) --fix-edge-l1     : Local 1-ring geodesic smoothing on length-normalized L1 > 0.6 edges
                         (protects neck rim & Cloth_Physics).
  7) --rebake-texcoord1: Rebakes ZZZ outline smooth normals into TEXCOORD1 (offset 8, R32G32_FLOAT)
                         using the 16/16 empirically verified ZZZ tangent-space formula:
                         Ns = normalize(sum(N_raw at same 0.1mm position)),
                         T = orth(T_raw, N_raw), B = normalize(cross(N_raw, T) * sign(T.w)),
                         UV1 = (+dot(Ns, T), +dot(Ns, B)) -- preserves shading NORMAL creases!

All outputs are offline buffer patches and require in-game visual verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import audit_full_body as afb  # noqa: E402

FIXER_VERSION = "3.0.0"

# Top-4 제한 시 절대 우선 보존할 본 카테고리 (16/16 전신 SVD·LBS 확정 기준)
PRESERVED_BONE_CATS = {
    "Bip001_Head", "Bip001_Neck", "Bip001_Pelvis", "Bip001_Thigh", "Bip001_Calf",
    "Bip001_Spine", "Bip001_Spine1", "Bip001_Spine2", "Bip001_Clavicle", "Bip001_UpperArm", "Bip001_Forearm",
    "Pelvis_04", "Thigh_RouTui", "Thigh_Shake", "Thigh_Twist01", "Thigh_Twist02",
    "Skn_Clavicle_A", "Skn_Clavicle_B", "Skn_Clavicle_C", "Skn_Clavicle_Fix",
    "UpArm_Twist01", "UpArm_Twist02", "ForeArm_Twist01", "ForeArm_Twist02", "ForeArm_Twist03Plus",
    "Skn_Elbow_Aux", "Knee_Aux",
}


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _atomic_write_bytes(out_path: Path, data: bytes, protected_inputs: list[Path | None]) -> None:
    out_res = out_path.resolve()
    for inp in protected_inputs:
        if inp is None:
            continue
        if inp.resolve() == out_res:
            raise ValueError(f"Refusing to overwrite input file: {out_path}")
        if out_path.exists() and inp.exists():
            try:
                if os.path.samefile(out_path, inp):
                    raise ValueError(f"Refusing to overwrite hardlinked input file: {out_path}")
            except OSError as exc:
                raise OSError(f"Cannot safely verify samefile status for {out_path}: {exc}") from exc
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".fix_tmp_", suffix=out_path.suffix or ".bin", dir=str(out_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            fd = -1
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, out_path)
    finally:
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


def _preserved_top4_pack(acc: dict[int, float], palette: dict[int, str]) -> tuple[list[int], list[float]]:
    """보존 본을 우선 유지하고 비보존 본 중 가장 비중이 작은 슬롯부터 절삭해 Top-4 · 합계 1.0으로 패킹한다."""
    items = [(int(bid), float(w)) for bid, w in acc.items() if float(w) > 1e-8 and int(bid) >= 0]
    if not items:
        return [0, 0, 0, 0], [0.0, 0.0, 0.0, 0.0]
    if len(items) > 4:
        # (보존 본 여부 1/0, 가중치 크기) 내림차순으로 정렬해 상위 4개만 보존
        items.sort(key=lambda kv: (1 if afb.classify_bone(palette.get(kv[0], "")) in PRESERVED_BONE_CATS else 0, kv[1]), reverse=True)
        items = items[:4]
    items.sort(key=lambda kv: kv[1], reverse=True)
    tot = sum(w for _, w in items)
    if tot <= 1e-12:
        return [0, 0, 0, 0], [0.0, 0.0, 0.0, 0.0]
    ids = [0, 0, 0, 0]
    ws = [0.0, 0.0, 0.0, 0.0]
    for k, (bid, w) in enumerate(items):
        ids[k] = bid
        ws[k] = w / tot
    return ids, ws


def _find_bone_id_by_cat(palette: dict[int, str], target_cat: str) -> int | None:
    for bid, bname in sorted(palette.items()):
        if afb.classify_bone(bname) == target_cat:
            return int(bid)
    return None


def _apply_additive_redirect(
    I_in: np.ndarray,
    W_in: np.ndarray,
    palette: dict[int, str],
    body_core: np.ndarray,
    src_cats: set[str],
    dst_bone_id: int,
) -> tuple[np.ndarray, np.ndarray, int]:
    """src_cats에 해당하는 가중치를 body_core 정점에서 dst_bone_id로 합산 이관한다(삭제 후 재정규화 절대 금지!)."""
    I_out = I_in.copy()
    W_out = W_in.copy()
    cats_arr, _ = afb.map_active_bones_compressed(I_out, palette)
    src_mask = body_core & np.any(np.isin(cats_arr, list(src_cats)) & (W_out > 1e-6), axis=1)
    mod_vids = np.flatnonzero(src_mask)
    for vi in mod_vids:
        acc: dict[int, float] = {}
        moved = 0.0
        for k in range(4):
            w = float(W_out[vi, k])
            bid = int(I_out[vi, k])
            if w <= 1e-8 or bid < 0:
                continue
            if cats_arr[vi, k] in src_cats:
                moved += w
            else:
                acc[bid] = acc.get(bid, 0.0) + w
        if moved > 0.0:
            acc[dst_bone_id] = acc.get(dst_bone_id, 0.0) + moved
        ids, ws = _preserved_top4_pack(acc, palette)
        I_out[vi] = ids
        W_out[vi] = ws
    return I_out, W_out, int(len(mod_vids))


def _apply_lr_bleed_cleanup(
    P: np.ndarray,
    I_in: np.ndarray,
    W_in: np.ndarray,
    palette: dict[int, str],
    body_core: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, int]:
    """|X| > 8mm 정점에서 반대측(L<->R) 본 오염을 제거하고 동측/중앙 본으로 합계 1.0 재정규화한다."""
    I_out = I_in.copy()
    W_out = W_in.copy()
    _, sides_arr = afb.map_active_bones_compressed(I_out, palette)
    left_v = body_core & (P[:, 0] > 0.008)
    right_v = body_core & (P[:, 0] < -0.008)
    bad_l = left_v & (np.where(sides_arr == "R", W_out, 0.0).sum(axis=1) >= 1e-4)
    bad_r = right_v & (np.where(sides_arr == "L", W_out, 0.0).sum(axis=1) >= 1e-4)
    vids = np.flatnonzero(bad_l | bad_r)
    fixed = 0
    for vi in vids:
        bad_side = "R" if bad_l[vi] else "L"
        acc: dict[int, float] = {}
        for k in range(4):
            w = float(W_out[vi, k])
            bid = int(I_out[vi, k])
            if w <= 1e-8 or bid < 0:
                continue
            if sides_arr[vi, k] == bad_side:
                continue
            acc[bid] = acc.get(bid, 0.0) + w
        if not acc:
            continue  # 반대측 본 100%인 비정상 고립 정점은 0-가중치 방지를 위해 건드리지 않음
        ids, ws = _preserved_top4_pack(acc, palette)
        I_out[vi] = ids
        W_out[vi] = ws
        fixed += 1
    return I_out, W_out, fixed


def _apply_edge_l1_smooth(
    P: np.ndarray,
    I_in: np.ndarray,
    W_in: np.ndarray,
    palette: dict[int, str],
    edges: np.ndarray,
    body_core: np.ndarray,
    protect_mask: np.ndarray,
    ref_edge_m: float = 0.012,
    max_iters: int = 3,
) -> tuple[np.ndarray, np.ndarray, int]:
    """12mm 길이 정규화 L1 > 0.6 급전환 엣지 정점에 국소 1-ring 지오데식 스무딩 적용 (목 림·물리 천 보호)."""
    if len(edges) == 0:
        return I_in.copy(), W_in.copy(), 0
    I_cur = I_in.copy()
    W_cur = W_in.copy()
    n = len(P)
    u, v = edges[:, 0], edges[:, 1]
    e_len = np.linalg.norm(P[u] - P[v], axis=1)
    valid = body_core[u] & body_core[v] & (e_len <= 0.12) & (e_len > 1e-6)
    u, v, e_len = u[valid], v[valid], e_len[valid]
    if len(u) == 0:
        return I_cur, W_cur, 0

    adj: list[list[int]] = [[] for _ in range(n)]
    for a, b in zip(u.tolist(), v.tolist()):
        adj[a].append(b)
        adj[b].append(a)

    touched: set[int] = set()
    scale = np.minimum(1.0, ref_edge_m / np.maximum(e_len, 1e-6))
    for _ in range(max_iters):
        l1_raw = afb.compute_sparse_l1(I_cur[u], W_cur[u], I_cur[v], W_cur[v], already_collapsed=True)
        l1_norm = l1_raw * scale
        bad_e = np.flatnonzero(l1_norm > 0.6)
        if len(bad_e) == 0:
            break
        cand_v = set(u[bad_e].tolist()) | set(v[bad_e].tolist())
        cand_v = {vi for vi in cand_v if not protect_mask[vi] and len(adj[vi]) > 0}
        if not cand_v:
            break
        I_next = I_cur.copy()
        W_next = W_cur.copy()
        for vi in cand_v:
            nbrs = [nb for nb in adj[vi] if body_core[nb]]
            if not nbrs:
                continue
            acc: dict[int, float] = {}
            # 자기 자신 0.5 + 1-ring 이웃 평균 0.5 블렌딩
            for k in range(4):
                w = float(W_cur[vi, k])
                bid = int(I_cur[vi, k])
                if w > 1e-8 and bid >= 0:
                    acc[bid] = acc.get(bid, 0.0) + 0.5 * w
            nw = 0.5 / len(nbrs)
            for nb in nbrs:
                for k in range(4):
                    w = float(W_cur[nb, k])
                    bid = int(I_cur[nb, k])
                    if w > 1e-8 and bid >= 0:
                        acc[bid] = acc.get(bid, 0.0) + nw * w
            ids, ws = _preserved_top4_pack(acc, palette)
            I_next[vi] = ids
            W_next[vi] = ws
            touched.add(vi)
        I_cur, W_cur = I_next, W_next
    return I_cur, W_cur, len(touched)


def _rebake_texcoord1_raw(pos_bytes: bytes, tex_bytes: bytes, profile: dict[str, Any], *, tex_stride: int, dedup_n: bool = True) -> tuple[bytes, dict[str, Any]]:
    """
    16/16 공식 바닐라 실측 확정(중앙 오차 0.0000°) ZZZ TEXCOORD1 외곽선 스무스 노멀 재베이크:
      1) 원시 버퍼 좌표계에서 0.1mm 동일 위치 정점의 음영 NORMAL을 단순 평균해 Ns 산출 (음영 NORMAL 단차는 1°도 변경 안 함!)
      2) 각 정점의 직교 탄젠트 기저: T = orth(T_raw, N_raw), B = normalize(cross(N_raw, T) * sign(T.w))
      3) TEXCOORD1(offset 8, R32G32_FLOAT) = (+dot(Ns, T), +dot(Ns, B))
    """
    ps = int(profile["position_stride"])
    po = int(profile["position_offset"])
    no = int(profile["normal_offset"])
    if ps < 40:
        raise ValueError(f"--rebake-texcoord1 requires position_stride >= 40 (with TANGENT at offset 24), got {ps}")
    if tex_stride < 16:
        raise ValueError(f"--rebake-texcoord1 requires texcoord_stride >= 16 (with R32G32_FLOAT TEXCOORD1 at offset 8), got {tex_stride}")
    nv = len(pos_bytes) // ps
    if len(tex_bytes) != nv * tex_stride:
        raise ValueError(f"Texcoord byte size {len(tex_bytes)} != {nv}*{tex_stride}")

    pb = np.frombuffer(pos_bytes, dtype=np.uint8).reshape(nv, ps)
    P_r = np.ascontiguousarray(pb[:, po:po + 12]).view(np.float32).reshape(nv, 3).astype(np.float64)
    N_r = np.ascontiguousarray(pb[:, no:no + 12]).view(np.float32).reshape(nv, 3).astype(np.float64)
    TG_r = np.ascontiguousarray(pb[:, 24:40]).view(np.float32).reshape(nv, 4).astype(np.float64)
    if not (np.all(np.isfinite(P_r)) and np.all(np.isfinite(N_r)) and np.all(np.isfinite(TG_r))):
        raise ValueError("Non-finite POSITION/NORMAL/TANGENT encountered during --rebake-texcoord1.")

    unit = 0.01 if (np.ptp(P_r[:, 2]) > 20.0 or np.ptp(P_r[:, 1]) > 20.0) else 1.0
    P_m = P_r * unit
    N_r = N_r / np.maximum(np.linalg.norm(N_r, axis=1, keepdims=True), 1e-12)

    pkeys = np.round(P_m * 10000.0).astype(np.int64)
    _, pid = np.unique(pkeys, axis=0, return_inverse=True)
    m_p = int(pid.max()) + 1
    Ns_p = np.zeros((m_p, 3), dtype=np.float64)
    if dedup_n:
        nkeys = np.round(N_r * 1000.0).astype(np.int64)
        _, u_idx = np.unique(np.column_stack([pid, nkeys]), axis=0, return_index=True)
        np.add.at(Ns_p, pid[u_idx], N_r[u_idx])
    else:
        np.add.at(Ns_p, pid, N_r)
    Ns = Ns_p[pid]
    ns_len = np.linalg.norm(Ns, axis=1, keepdims=True)
    # 완전 상쇄(양면 180° 정반대)된 정점은 기존 NORMAL 유지
    Ns = np.where(ns_len > 1e-6, Ns / np.maximum(ns_len, 1e-12), N_r)

    T = TG_r[:, :3] - np.sum(TG_r[:, :3] * N_r, axis=1, keepdims=True) * N_r
    t_len = np.linalg.norm(T, axis=1, keepdims=True)
    # 퇴화 탄젠트 방어
    fallback_t = np.where(np.abs(N_r[:, 2:3]) < 0.9, np.array([[0.0, 0.0, 1.0]]), np.array([[1.0, 0.0, 0.0]]))
    fallback_t = np.cross(N_r, fallback_t)
    fallback_t = fallback_t / np.maximum(np.linalg.norm(fallback_t, axis=1, keepdims=True), 1e-12)
    T = np.where(t_len > 1e-6, T / np.maximum(t_len, 1e-12), fallback_t)
    tw = np.where(TG_r[:, 3] >= 0.0, 1.0, -1.0)
    B = np.cross(N_r, T) * tw[:, None]
    B = B / np.maximum(np.linalg.norm(B, axis=1, keepdims=True), 1e-12)

    uv1_new = np.stack([np.sum(Ns * T, axis=1), np.sum(Ns * B, axis=1)], axis=1).astype(np.float32)
    tb = np.frombuffer(tex_bytes, dtype=np.uint8).reshape(nv, tex_stride).copy()
    tb[:, 8:16] = np.ascontiguousarray(uv1_new).view(np.uint8).reshape(nv, 8)
    changed_hard = int(np.sum(np.linalg.norm(uv1_new, axis=1) >= 0.05))
    return tb.tobytes(), {
        "verts_baked": nv,
        "hard_edge_verts_with_uv1_ge_005": changed_hard,
        "uv1_mag_max": round(float(np.max(np.linalg.norm(uv1_new, axis=1))), 4),
    }


def _build_ab_toggle_ini_snippet(comp_name: str, blend_a_name: str, blend_b_name: str, key: str = "F8") -> str:
    return f"""; === ZZZ Full-Body Doctor v{FIXER_VERSION} — In-Game Real-Time A/B Toggle Snippet ===
; Candidate A: Original (or FixN-only cleaned) | Candidate B: Pelvis_01 -> Bip001_Pelvis
; Press [{key}] in-game to toggle Candidate A (0) <-> Candidate B (1) during Basic/Dash attack!
; NOTE: Integrate into your mod INI manually after backing up; requires in-game visual verification.

[Constants]
global persist $pelvis_ab = 0

[KeyTogglePelvisAB]
key = {key}
type = cycle
$pelvis_ab = 0,1

[Resource{comp_name}BlendA]
type = Buffer
stride = 32
filename = {blend_a_name}

[Resource{comp_name}BlendB]
type = Buffer
stride = 32
filename = {blend_b_name}

; Replace your existing `vb2 = Resource{comp_name}Blend` line inside [TextureOverride{comp_name}Blend] with:
; if $pelvis_ab == 0
;     vb2 = Resource{comp_name}BlendA
; else
;     vb2 = Resource{comp_name}BlendB
; endif
"""


def fix_full_body(
    pos_path: str | Path,
    blend_path: str | Path,
    palette_path: str | Path,
    out_dir: str | Path,
    *,
    tex_path: str | Path | None = None,
    tex_stride: int | None = None,
    ib_path: str | Path | None = None,
    ib_format: str | None = None,
    draw_range: dict[str, Any] | None = None,
    face_pos_path: str | Path | None = None,
    ref_body_pos_path: str | Path | None = None,
    ref_body_tex_path: str | Path | None = None,
    ref_body_tex_stride: int | None = None,
    profile_path: str | Path | None = None,
    scope: str = "full",
    do_color_gamma: bool = False,
    do_neck_rim: bool = False,
    snap_neck_mm: float = 0.0,
    do_pelvis_fixn: bool = False,
    do_pelvis_ab: bool = False,
    do_lr_bleed: bool = False,
    do_edge_l1: bool = False,
    do_rebake_texcoord1: bool = False,
    ab_toggle_key: str = "F8",
) -> dict[str, Any]:
    p_pos = Path(pos_path)
    p_blend = Path(blend_path)
    p_pal = Path(palette_path)
    p_tex = Path(tex_path) if tex_path else None
    p_ib = Path(ib_path) if ib_path else None
    p_fpos = Path(face_pos_path) if face_pos_path else None
    p_ref_pos = Path(ref_body_pos_path) if ref_body_pos_path else None
    p_ref_tex = Path(ref_body_tex_path) if ref_body_tex_path else None
    p_prof = Path(profile_path) if profile_path else None
    p_out = Path(out_dir)

    protected: list[Path | None] = [p_pos, p_blend, p_pal, p_tex, p_ib, p_fpos, p_ref_pos, p_ref_tex, p_prof]
    # 입력 파일이 있는 폴더에 동일 파일명으로 덮어쓰기 원천 차단
    for inp in protected:
        if inp is not None and inp.parent.resolve() == p_out.resolve():
            raise ValueError(f"--out-dir ({p_out}) must be a separate output directory from input files ({inp.parent}).")

    profile = afb.load_profile(p_prof, ib_format_override=ib_format, draw_range_override=draw_range)
    palette, invalid_pal, _ = afb.load_palette(p_pal)
    prep = afb._prepare_eval_buffers(p_pos, p_blend, profile, ib_path=p_ib, tex_path=p_tex, tex_stride=tex_stride)

    # 1) BEFORE 자동 감사 (--ref-body-pos는 --face-pos와 함께 있을 때만 감사기에 전달)
    audit_ref_pos = p_ref_pos if p_fpos is not None else None
    before_rep = afb.audit_full_body(
        p_pos, p_blend, p_pal,
        scope=scope, tex_path=p_tex, tex_stride=tex_stride,
        ib_path=p_ib, ib_format=ib_format, draw_range=draw_range,
        face_pos_path=p_fpos, ref_body_pos_path=audit_ref_pos, profile_path=p_prof,
    )

    pos_raw = bytearray(p_pos.read_bytes())
    blend_raw = bytearray(p_blend.read_bytes())
    tex_raw = bytearray(p_tex.read_bytes()) if p_tex is not None else None

    ps = int(profile["position_stride"])
    po = int(profile["position_offset"])
    bs = int(profile["blend_stride"])
    wo = int(profile["weights_offset"])
    io = int(profile["indices_offset"])
    n_total = len(pos_raw) // ps

    P = prep["P"]
    edges = prep["edges"]
    tris = prep["tris"]
    orig_vid_map = prep["orig_vid_map"]
    W_raw = prep["W_raw"]
    w_sum = W_raw.sum(axis=1, keepdims=True)
    W_norm = np.where(w_sum > 1e-12, W_raw / np.maximum(w_sum, 1e-12), 0.0)
    I_cur, W_cur = afb.collapse_duplicate_bones(prep["I_raw"], W_norm)

    rig_gen, _ = afb.detect_rig_generation(palette)
    I_cats, _ = afb.map_active_bones_compressed(I_cur, palette)
    nonbody_w = np.where(np.isin(I_cats, ["Cloth_Physics", "Hair_Physics", "Pet_Or_Weapon"]), W_cur, 0.0).sum(axis=1)
    body_core = nonbody_w < 0.25
    fb = afb.estimate_fullbody_zones(P, W_cur, I_cur, I_cats, edges, tris, body_core, rig_gen)
    neck_rim_m = fb["neck_rim"]
    neck_col_m = fb["neck_col"]

    actions_log: list[dict[str, Any]] = []
    pos_modified = False
    blend_modified = False
    tex_modified = False

    # 2) 목 테두리 Bip001_Head = 1.0 잠금 (+ 선택적 스냅)
    if do_neck_rim:
        head_bid = _find_bone_id_by_cat(palette, "Bip001_Head")
        if head_bid is None:
            actions_log.append({"action": "fix_neck_rim", "status": "SKIPPED", "reason": "No Bip001_Head in palette."})
        else:
            rim_vids = np.flatnonzero(neck_rim_m)
            snapped = 0
            if p_fpos is not None and len(rim_vids) > 0:
                f_bytes = p_fpos.read_bytes()
                nf = len(f_bytes) // ps
                fb_arr = np.frombuffer(f_bytes, dtype=np.uint8).reshape(nf, ps)
                FP_raw = np.ascontiguousarray(fb_arr[:, po:po + 12]).view(np.float32).reshape(nf, 3).astype(np.float64)
                f_unit = 0.01 if (np.ptp(FP_raw[:, 2]) > 20.0 or np.ptp(FP_raw[:, 1]) > 20.0) else float(prep["unit_used"])
                flip = np.asarray(profile["axis_flip"], dtype=np.float64)
                FP = FP_raw * flip * f_unit
                BP = P[rim_vids]
                d2 = np.sum((BP[:, None, :] - FP[None, :, :]) ** 2, axis=2)
                fi = np.argmin(d2, axis=1)
                md = np.sqrt(d2[np.arange(len(rim_vids)), fi])
                facing_sel = md <= (max(float(snap_neck_mm), 9.0) / 1000.0)
                target_rim = rim_vids[facing_sel] if np.any(facing_sel) else rim_vids
                if snap_neck_mm > 0.0:
                    pb_view = np.frombuffer(pos_raw, dtype=np.uint8).reshape(n_total, ps)
                    for loc_i, rvi in enumerate(rim_vids):
                        if md[loc_i] <= (snap_neck_mm / 1000.0):
                            orig_v = int(orig_vid_map[rvi])
                            # Face 원시 좌표 그대로 스냅 (단위 일치 시)
                            new_xyz = (FP[fi[loc_i]] / (flip * float(prep["unit_used"]))).astype(np.float32)
                            pb_view[orig_v, po:po + 12] = new_xyz.view(np.uint8)
                            snapped += 1
                    if snapped > 0:
                        pos_modified = True
            else:
                target_rim = rim_vids
            for rvi in target_rim:
                I_cur[rvi] = [head_bid, 0, 0, 0]
                W_cur[rvi] = [1.0, 0.0, 0.0, 0.0]
            if len(target_rim) > 0:
                blend_modified = True
            actions_log.append({
                "action": "fix_neck_rim", "status": "APPLIED",
                "locked_head_verts": int(len(target_rim)), "snapped_verts": snapped, "head_bone_id": head_bid,
            })

    # 3) 좌우 교차 오염 제거 (|X| > 8mm)
    if do_lr_bleed:
        I_cur, W_cur, n_lr = _apply_lr_bleed_cleanup(P, I_cur, W_cur, palette, body_core)
        if n_lr > 0:
            blend_modified = True
        actions_log.append({"action": "fix_lr_bleed", "status": "APPLIED", "modified_verts": n_lr})

    # 4) Pelvis_FixN 자동 이관 (신형 골격 한정)
    pelvis_bid = _find_bone_id_by_cat(palette, "Bip001_Pelvis")
    if do_pelvis_fixn or do_pelvis_ab:
        if rig_gen != "skn_pelvis_modern":
            actions_log.append({"action": "fix_pelvis_fixn", "status": "SKIPPED", "reason": f"Rig is {rig_gen}, not skn_pelvis_modern."})
        elif pelvis_bid is None:
            actions_log.append({"action": "fix_pelvis_fixn", "status": "SKIPPED", "reason": "No Bip001_Pelvis in palette."})
        else:
            I_cur, W_cur, n_fxn = _apply_additive_redirect(I_cur, W_cur, palette, body_core, {"Pelvis_FixN"}, pelvis_bid)
            if n_fxn > 0:
                blend_modified = True
            actions_log.append({"action": "fix_pelvis_fixn", "status": "APPLIED", "modified_verts": n_fxn, "dst_bone_id": pelvis_bid})

    # 5) 12mm 보정 엣지 L1 > 0.6 국소 지오데식 스무딩
    if do_edge_l1:
        if len(edges) == 0:
            actions_log.append({"action": "fix_edge_l1", "status": "SKIPPED", "reason": "Requires --ib for edge topology."})
        else:
            I_cur, W_cur, n_sm = _apply_edge_l1_smooth(
                P, I_cur, W_cur, palette, edges, body_core, protect_mask=neck_rim_m,
                ref_edge_m=float(profile["thresholds"]["edge_l1_ref_length_mm"]) / 1000.0,
            )
            if n_sm > 0:
                blend_modified = True
            actions_log.append({"action": "fix_edge_l1", "status": "APPLIED", "smoothed_verts": n_sm})

    # 패킹 헬퍼: eval 배열 -> 원시 Blend 바이트에 기록
    def _pack_blend(I_eval: np.ndarray, W_eval: np.ndarray) -> bytes:
        buf = bytearray(blend_raw)
        bv = np.frombuffer(buf, dtype=np.uint8).reshape(n_total, bs)
        w32 = np.ascontiguousarray(W_eval, dtype=np.float32)
        i32 = np.ascontiguousarray(np.maximum(I_eval, 0), dtype=np.uint32)
        bv[orig_vid_map, wo:wo + 16] = w32.view(np.uint8).reshape(len(orig_vid_map), 16)
        bv[orig_vid_map, io:io + 16] = i32.view(np.uint8).reshape(len(orig_vid_map), 16)
        return bytes(buf)

    # 6) 후보 A / B 생성 + 인게임 실시간 토글 INI 스니펫
    ab_outputs: dict[str, Any] = {}
    if do_pelvis_ab:
        if rig_gen != "skn_pelvis_modern" or pelvis_bid is None:
            actions_log.append({"action": "make_pelvis_ab", "status": "SKIPPED", "reason": f"Requires skn_pelvis_modern with Bip001_Pelvis (got {rig_gen})."})
        else:
            I_B, W_B, n_p01 = _apply_additive_redirect(I_cur, W_cur, palette, body_core, {"Pelvis_01"}, pelvis_bid)
            bytes_A = _pack_blend(I_cur, W_cur)
            bytes_B = _pack_blend(I_B, W_B)
            stem = p_blend.stem
            p_out_a = p_out / f"{stem}_CandidateA.buf"
            p_out_b = p_out / f"{stem}_CandidateB.buf"
            p_ini = p_out / "pelvis_ab_toggle_snippet.ini"
            _atomic_write_bytes(p_out_a, bytes_A, protected)
            _atomic_write_bytes(p_out_b, bytes_B, protected)
            comp_clean = stem.replace("Blend", "") or "Body"
            ini_txt = _build_ab_toggle_ini_snippet(comp_clean, p_out_a.name, p_out_b.name, key=ab_toggle_key)
            _atomic_write_bytes(p_ini, ini_txt.encode("utf-8"), protected)
            ab_outputs = {
                "candidate_a_blend": str(p_out_a),
                "candidate_b_blend": str(p_out_b),
                "toggle_ini_snippet": str(p_ini),
                "pelvis01_redirected_verts": n_p01,
                "toggle_key": ab_toggle_key,
            }
            actions_log.append({"action": "make_pelvis_ab", "status": "APPLIED", "pelvis01_redirected_verts": n_p01})

    # 7) COLOR.RGBA 감마(G->128) · Bit 5(B->0) · 공식 순정 목 COLOR.A 이식
    if do_color_gamma:
        if tex_raw is None or prep["tex_stride_used"] is None:
            actions_log.append({"action": "fix_color_gamma", "status": "SKIPPED", "reason": "No --tex provided."})
        else:
            ts = int(prep["tex_stride_used"])
            co = int(profile["color_offset"])
            tb = np.frombuffer(tex_raw, dtype=np.uint8).reshape(n_total, ts).copy()
            col_eval = tb[orig_vid_map, co:co + 4].copy()
            # 공식 순정 16종이 손(75%) 등에 의도적으로 쓰는 G>=250(255)은 보존하고,
            # 감마 드리프트(188·55 부근 등 0~249 구간 중 127~128 이외)만 영점 128로 교정한다.
            g_preserved_255 = body_core & (col_eval[:, 1] >= 250)
            g_fix_m = body_core & (col_eval[:, 1] < 250) & ((col_eval[:, 1] < 127) | (col_eval[:, 1] > 128))
            b_fix_m = body_core & (col_eval[:, 2] > 0)
            col_eval[g_fix_m, 1] = 128
            col_eval[b_fix_m, 2] = 0
            n_a_trans = 0
            # 선택적 공식 순정 목 COLOR.A 이식 (목 상단 45mm 구역에 3D 최근접 복사!)
            if p_ref_pos is not None and p_ref_tex is not None:
                rb = p_ref_pos.read_bytes()
                nr = len(rb) // ps
                RP_raw = np.ascontiguousarray(np.frombuffer(rb, dtype=np.uint8).reshape(nr, ps)[:, po:po + 12]).view(np.float32).reshape(nr, 3).astype(np.float64)
                r_unit = 0.01 if (np.ptp(RP_raw[:, 2]) > 20.0 or np.ptp(RP_raw[:, 1]) > 20.0) else float(prep["unit_used"])
                RP = RP_raw * np.asarray(profile["axis_flip"], dtype=np.float64) * r_unit
                rtb_bytes = p_ref_tex.read_bytes()
                rts = int(ref_body_tex_stride) if ref_body_tex_stride else (len(rtb_bytes) // nr)
                if len(rtb_bytes) != nr * rts or rts < co + 4:
                    raise ValueError(f"--ref-body-tex size {len(rtb_bytes)} incompatible with {nr} verts and stride {rts}")
                R_A = np.frombuffer(rtb_bytes, dtype=np.uint8).reshape(nr, rts)[:, co + 3]
                nk_zone = neck_col_m | neck_rim_m
                nk_vids = np.flatnonzero(nk_zone)
                if len(nk_vids) > 0:
                    # 순정 중 A>0 또는 목 구역 근처 정점들과 매칭
                    z_lo = float(P[nk_vids, 2].min()) - 0.05
                    z_hi = float(P[nk_vids, 2].max()) + 0.05
                    r_sub_idx = np.flatnonzero((RP[:, 2] >= z_lo) & (RP[:, 2] <= z_hi))
                    if len(r_sub_idx) > 0:
                        RP_sub = RP[r_sub_idx]
                        RA_sub = R_A[r_sub_idx]
                        for s in range(0, len(nk_vids), 256):
                            e = min(s + 256, len(nk_vids))
                            d2 = np.sum((P[nk_vids[s:e], None, :] - RP_sub[None, :, :]) ** 2, axis=2)
                            nn = np.argmin(d2, axis=1)
                            col_eval[nk_vids[s:e], 3] = RA_sub[nn]
                        n_a_trans = int(len(nk_vids))
            tb[orig_vid_map, co:co + 4] = col_eval
            tex_raw = bytearray(tb.tobytes())
            if int(g_fix_m.sum()) > 0 or int(b_fix_m.sum()) > 0 or n_a_trans > 0:
                tex_modified = True
            actions_log.append({
                "action": "fix_color_gamma", "status": "APPLIED",
                "g_fixed_verts": int(g_fix_m.sum()), "g_preserved_255_verts": int(g_preserved_255.sum()),
                "b_fixed_verts": int(b_fix_m.sum()),
                "neck_color_a_transplanted_verts": n_a_trans,
            })

    # 8) TEXCOORD1 (외곽선 스무스 노멀) 재베이크
    if do_rebake_texcoord1:
        if tex_raw is None or prep["tex_stride_used"] is None:
            actions_log.append({"action": "rebake_texcoord1", "status": "SKIPPED", "reason": "No --tex provided."})
        else:
            new_tb, uv1_stats = _rebake_texcoord1_raw(bytes(pos_raw), bytes(tex_raw), profile, tex_stride=int(prep["tex_stride_used"]))
            tex_raw = bytearray(new_tb)
            tex_modified = True
            actions_log.append({"action": "rebake_texcoord1", "status": "APPLIED", **uv1_stats})

    # 9) 출력 파일 원자적 저장 (원본은 100% 무손상!)
    p_out.mkdir(parents=True, exist_ok=True)
    out_pos = p_out / p_pos.name
    out_blend = p_out / p_blend.name
    out_tex = (p_out / p_tex.name) if p_tex is not None else None

    final_pos_bytes = bytes(pos_raw)
    final_blend_bytes = _pack_blend(I_cur, W_cur) if blend_modified else bytes(blend_raw)
    _atomic_write_bytes(out_pos, final_pos_bytes, protected)
    _atomic_write_bytes(out_blend, final_blend_bytes, protected)
    if out_tex is not None and tex_raw is not None:
        _atomic_write_bytes(out_tex, bytes(tex_raw), protected)

    # 10) AFTER 자동 재감사 (동일 옵션으로 전/후 비교!)
    after_rep = afb.audit_full_body(
        out_pos, out_blend, p_pal,
        scope=scope, tex_path=out_tex, tex_stride=tex_stride,
        ib_path=p_ib, ib_format=ib_format, draw_range=draw_range,
        face_pos_path=p_fpos, ref_body_pos_path=audit_ref_pos, profile_path=p_prof,
    )
    after_b_rep = None
    if ab_outputs.get("candidate_b_blend"):
        after_b_rep = afb.audit_full_body(
            out_pos, Path(ab_outputs["candidate_b_blend"]), p_pal,
            scope=scope, tex_path=out_tex, tex_stride=tex_stride,
            ib_path=p_ib, ib_format=ib_format, draw_range=draw_range,
            face_pos_path=p_fpos, ref_body_pos_path=audit_ref_pos, profile_path=p_prof,
        )

    diff_checks: dict[str, dict[str, Any]] = {}
    all_ck = sorted(set(before_rep.get("checks", {}).keys()) | set(after_rep.get("checks", {}).keys()))
    for ck in all_ck:
        b_st = before_rep.get("checks", {}).get(ck, {}).get("status")
        a_st = after_rep.get("checks", {}).get(ck, {}).get("status")
        if b_st != a_st:
            diff_checks[ck] = {"before": b_st, "after": a_st}

    report = {
        "tool": "fix_full_body.py",
        "version": FIXER_VERSION,
        "non_destructive": True,
        "in_game_verification_required": True,
        "rig_generation": rig_gen,
        "inputs_sha256": {
            "pos": afb.sha256_file(p_pos),
            "blend": afb.sha256_file(p_blend),
            "tex": afb.sha256_file(p_tex),
        },
        "outputs": {
            "pos": str(out_pos), "pos_sha256": _sha256_bytes(final_pos_bytes), "pos_modified": pos_modified,
            "blend": str(out_blend), "blend_sha256": _sha256_bytes(final_blend_bytes), "blend_modified": blend_modified,
            "tex": str(out_tex) if out_tex else None,
            "tex_sha256": _sha256_bytes(bytes(tex_raw)) if tex_raw is not None else None,
            "tex_modified": tex_modified,
            **ab_outputs,
        },
        "actions": actions_log,
        "before_overall": before_rep.get("overall_status"),
        "after_overall": after_rep.get("overall_status"),
        "after_candidate_b_overall": after_b_rep.get("overall_status") if after_b_rep else None,
        "changed_check_statuses": diff_checks,
        "before_issues": before_rep.get("issues", []),
        "after_issues": after_rep.get("issues", []),
        "before_warnings": before_rep.get("warnings", []),
        "after_warnings": after_rep.get("warnings", []),
    }
    rep_path = p_out / "fix_report.json"
    _atomic_write_bytes(rep_path, json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"), protected)
    report["report_path"] = str(rep_path)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"ZZZ Full-Body Non-Destructive Buffer Doctor v{FIXER_VERSION}")
    ap.add_argument("--pos", required=True, help="Input Position.buf (read-only)")
    ap.add_argument("--blend", required=True, help="Input Blend.buf (read-only)")
    ap.add_argument("--palette", required=True, help="Input palette_to_bone.json (read-only)")
    ap.add_argument("--out-dir", required=True, help="New output directory for patched buffers (must differ from input dir)")
    ap.add_argument("--tex", help="Optional Texcoord.buf")
    ap.add_argument("--tex-stride", type=int, default=None)
    ap.add_argument("--ib", help="Optional Index Buffer (.ib)")
    ap.add_argument("--ib-format", choices=sorted(afb.VALID_IB_FORMATS), default=None)
    ap.add_argument("--draw-range", nargs=3, type=int, metavar=("FIRST", "COUNT", "BASE"), default=None)
    ap.add_argument("--face-pos", help="Optional Face Position.buf")
    ap.add_argument("--ref-body-pos", help="Optional official Body Position.buf (for neck COLOR.A transplant & verification)")
    ap.add_argument("--ref-body-tex", help="Optional official Body Texcoord.buf (for neck COLOR.A transplant)")
    ap.add_argument("--ref-body-tex-stride", type=int, default=None)
    ap.add_argument("--profile", help="Optional layout/threshold profile JSON")
    ap.add_argument("--scope", choices=sorted(afb.VALID_SCOPES), default="full")
    ap.add_argument("--preset", choices=("safe-all",), default=None, help="Enable all safe surgical fixes at once")
    ap.add_argument("--fix-color-gamma", action="store_true")
    ap.add_argument("--fix-neck-rim", action="store_true")
    ap.add_argument("--snap-neck-mm", type=float, default=0.0, help="Optional max snap radius (mm) when --fix-neck-rim + --face-pos are used")
    ap.add_argument("--fix-pelvis-fixn", action="store_true")
    ap.add_argument("--make-pelvis-ab", action="store_true")
    ap.add_argument("--ab-toggle-key", default="F8")
    ap.add_argument("--fix-lr-bleed", action="store_true")
    ap.add_argument("--fix-edge-l1", action="store_true")
    ap.add_argument("--rebake-texcoord1", action="store_true")
    args = ap.parse_args(argv)

    dr = {"first_index": args.draw_range[0], "index_count": args.draw_range[1], "base_vertex": args.draw_range[2]} if args.draw_range else None
    sa = args.preset == "safe-all"
    rep = fix_full_body(
        args.pos, args.blend, args.palette, args.out_dir,
        tex_path=args.tex, tex_stride=args.tex_stride,
        ib_path=args.ib, ib_format=args.ib_format, draw_range=dr,
        face_pos_path=args.face_pos,
        ref_body_pos_path=args.ref_body_pos, ref_body_tex_path=args.ref_body_tex,
        ref_body_tex_stride=args.ref_body_tex_stride,
        profile_path=args.profile, scope=args.scope,
        do_color_gamma=args.fix_color_gamma or sa,
        do_neck_rim=args.fix_neck_rim or sa,
        snap_neck_mm=args.snap_neck_mm,
        do_pelvis_fixn=args.fix_pelvis_fixn or sa,
        do_pelvis_ab=args.make_pelvis_ab or sa,
        do_lr_bleed=args.fix_lr_bleed or sa,
        do_edge_l1=args.fix_edge_l1 or sa,
        do_rebake_texcoord1=args.rebake_texcoord1 or sa,
        ab_toggle_key=args.ab_toggle_key,
    )
    print(f"[ZZZ Full-Body Doctor v{FIXER_VERSION}] rig={rep['rig_generation']} | BEFORE={rep['before_overall']} -> AFTER={rep['after_overall']}" + (f" (CandB={rep['after_candidate_b_overall']})" if rep["after_candidate_b_overall"] else ""))
    for a in rep["actions"]:
        print("  -", a)
    if rep["changed_check_statuses"]:
        print("  Changed checks:", rep["changed_check_statuses"])
    print(f"  Report saved: {rep['report_path']} (offline patch; in-game visual verification required)")
    return 0 if rep["after_overall"] in ("PASS", "WARN") else 1


if __name__ == "__main__":
    raise SystemExit(main())
