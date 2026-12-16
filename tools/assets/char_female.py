'''在 Blender 后台照参考图生成玩家女性角色（gz-char-female，含默认日常服装与统一骨架）。

严格对照 .data/art/references/characters/gz-char-female-ref-v1.png：
- 身高约 1.65m（匀称健康七头半中国南方青年女性比例），正面自然 A-Pose
- 一体化顺滑黑色中分盘发 + 脑后发圈低马尾，自然清秀五官
- 柔和米白主体 + 浅灰肩袖/连帽/腋下侧拼色防晒薄拉链外套（圆肩零接缝双色插肩袖 + 一体化腋下拼色 + 柔和垂帽 + 抽绳 + 拉链）
- 内搭素米白圆领 T 恤
- 深蓝灰单连通无缝直筒工装长裤（大腿外侧带贴身翻盖贴袋）
- 浅灰白网面运动鞋（清爽浅灰中底与鞋带）
- 统一骨骼命名 + HelmetSocket（绑定 Head）+ HandProp.R（绑定 Hand.R）
'''

import sys
from math import cos, exp, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from char_common import (
    build_hand,
    build_head_and_neck,
    build_rounded_sleeve,
    build_seamless_pants,
    build_sneaker,
    create_humanoid_armature,
    export_verify_and_render,
    finish_bm,
    loft_open_jacket,
    loft_tube,
    make_fabric_material,
    make_face_material,
    make_solid_material,
)


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-char-female'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

# ---------------------------------------------------------------------------
# 对照图 2 精确调色与 PBR 材质
# ---------------------------------------------------------------------------
skin_face = make_face_material('FemaleFaceSkin', 'E8C2AC', gender='female')
skin_body = make_solid_material('FemaleBodySkin', 'E5BEAA', roughness=0.52)
hair_black = make_solid_material('FemaleHairBlack', '131417', roughness=0.45)
hair_tie = make_solid_material('HairTieDark', '1B1D22', roughness=0.72)

jacket_cream = make_fabric_material('FemaleJacketCream', 'DFDBD0', roughness=0.70, weave_scale=130.0, bump_strength=0.12, sheen=0.10)
jacket_gray = make_fabric_material('FemaleJacketGrayPanel', '9BA1A8', roughness=0.72, weave_scale=130.0, bump_strength=0.14, sheen=0.09)
zipper_silver = make_solid_material('ZipperSatinSilver', '7C828A', metallic=0.65, roughness=0.34)
cord_gray = make_solid_material('HoodCordGray', '9499A0', roughness=0.76)

tshirt_ivory = make_fabric_material('FemaleTShirtIvory', 'ECEAE4', roughness=0.84, weave_scale=130.0, bump_strength=0.10, sheen=0.10)
pants_navygray = make_fabric_material('FemaleCargoNavyGray', '2B3342', roughness=0.84, weave_scale=120.0, bump_strength=0.14, sheen=0.07)

shoe_upper = make_fabric_material('FemaleShoeMesh', 'C8CACD', roughness=0.78, weave_scale=110.0, bump_strength=0.20, sheen=0.08)
shoe_sole = make_solid_material('FemaleShoeSole', 'D7D9DC', roughness=0.66)
shoe_lace = make_solid_material('FemaleShoeLace', 'B9BDC2', roughness=0.74)

# ---------------------------------------------------------------------------
# 关键解剖尺寸与统一骨骼坐标（身高 ~1.65m）
# ---------------------------------------------------------------------------
HEAD_CENTER = Vector((0.0, 0.0, 1.508))
HEAD_RX, HEAD_RY, HEAD_RZ = 0.073, 0.088, 0.106

JOINTS = {
    'hips': (0.0, 0.004, 0.895),
    'spine': (0.0, 0.005, 1.028),
    'chest': (0.0, 0.003, 1.188),
    'neck': (0.0, 0.006, 1.355),
    'head_base': (0.0, 0.004, 1.420),
    'head_top': (0.0, 0.000, 1.635),

    'clav_L': (-0.048, 0.004, 1.318),
    'shoulder_L': (-0.166, 0.006, 1.305),
    'elbow_L': (-0.274, 0.012, 1.090),
    'wrist_L': (-0.382, -0.005, 0.892),
    'hand_tip_L': (-0.422, -0.012, 0.778),

    'clav_R': (0.048, 0.004, 1.318),
    'shoulder_R': (0.166, 0.006, 1.305),
    'elbow_R': (0.274, 0.012, 1.090),
    'wrist_R': (0.382, -0.005, 0.892),
    'hand_tip_R': (0.422, -0.012, 0.778),

    'hip_L': (-0.094, 0.002, 0.875),
    'knee_L': (-0.112, -0.008, 0.475),
    'ankle_L': (-0.124, 0.006, 0.088),
    'toe_L': (-0.135, -0.105, 0.022),

    'hip_R': (0.094, 0.002, 0.875),
    'knee_R': (0.112, -0.008, 0.475),
    'ankle_R': (0.124, 0.006, 0.088),
    'toe_R': (0.135, -0.105, 0.022),

    'helmet_socket': (0.0, 0.002, 1.533),
    'hand_prop_r': (0.398, -0.018, 0.820),
}

arm_ob = create_humanoid_armature(scene, 'CharFemale', JOINTS)
parts = []


def add_part(ob):
    parts.append(ob)
    return ob


# ---------------------------------------------------------------------------
# 1. 头部、纤细自然颈肩与顺滑中分低马尾（照图 2）
# ---------------------------------------------------------------------------
for ob in build_head_and_neck(scene, HEAD_CENTER, HEAD_RX, HEAD_RY, HEAD_RZ, 1.350, 0.040, skin_face, skin_body, None):
    add_part(ob)


def build_female_hair():
    """顺滑中分束发发壳（含额前自然八字曲线发际线）+ 发圈 + 干练低马尾。"""
    bm = bmesh.new()
    n_u = 56
    n_v = 20
    rings = []
    for iv in range(n_v):
        fv = iv / (n_v - 1)
        ring = []
        for iu in range(n_u):
            a = -pi + (iu / n_u) * tau
            aa = abs(a)

            # 优雅柔和八字中分发际线（额头中央略高，平滑沿太阳穴弧下包至耳上）
            if aa < 0.72:
                center_peak = 0.16 * exp(-((aa / 0.24) ** 2))
                t_bot = 0.28 + center_peak - 0.12 * (aa / 0.72) ** 1.5
            elif aa < 1.65:
                t = (aa - 0.72) / (1.65 - 0.72)
                t_bot = 0.16 * (1.0 - t) + (-0.18) * t
            else:
                t_bot = -0.34

            theta = t_bot * (1.0 - fv) + (pi * 0.485) * fv
            ct, st = cos(theta), sin(theta)
            sx, sy = sin(a), -cos(a)

            edge_taper = 0.55 + 0.45 * min(1.0, fv * 4.0)
            part_dip = -0.004 * exp(-((aa / 0.16) ** 2)) * max(0.0, st)
            loft_th = (0.009 + 0.007 * max(0.0, st) + 0.006 * max(0.0, sy) + part_dip) * edge_taper
            rx = HEAD_RX + loft_th
            ry = HEAD_RY + loft_th + 0.005 * max(0.0, sy)
            rz = HEAD_RZ + 0.012 + part_dip
            pt = HEAD_CENTER + Vector((rx * ct * sx, ry * ct * sy, rz * st))
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    top_v = bm.verts.new(HEAD_CENTER + Vector((0.0, 0.004, HEAD_RZ + 0.012)))
    for iu in range(n_u):
        ni = (iu + 1) % n_u
        bm.faces.new((top_v, rings[-1][iu], rings[-1][ni]))
    for iv in range(len(rings) - 1):
        for iu in range(n_u):
            ni = (iu + 1) % n_u
            bm.faces.new((rings[iv][iu], rings[iv][ni], rings[iv + 1][ni], rings[iv + 1][iu]))
    inner_ring = [bm.verts.new(HEAD_CENTER + (v.co - HEAD_CENTER) * 0.90) for v in rings[0]]
    for iu in range(n_u):
        ni = (iu + 1) % n_u
        bm.faces.new((rings[0][iu], inner_ring[iu], inner_ring[ni], rings[0][ni]))
    add_part(finish_bm(scene, 'FemaleHairSculpted', bm, hair_black, None, uv_scale=6.0))

    # 脑后发圈 + 干练柔和低马尾（自然垂在后颈右侧，图 2 经典轮廓）
    tie_pos = Vector((0.016, 0.086, 1.454))
    bm_tie = bmesh.new()
    bmesh.ops.create_cone(bm_tie, cap_ends=True, segments=16, radius1=0.022, radius2=0.022, depth=0.011)
    tie_ob = finish_bm(scene, 'PonytailTie', bm_tie, hair_tie, None, pos=tie_pos)
    tie_ob.rotation_euler = Euler((radians(58), 0.0, radians(-14)), 'XYZ')
    add_part(tie_ob)

    add_part(loft_tube(scene, 'LowPonytail', [
        ((0.014, 0.084, 1.458), 0.020, 0.019),
        ((0.036, 0.096, 1.418), 0.029, 0.024),
        ((0.048, 0.102, 1.370), 0.030, 0.023),
        ((0.052, 0.102, 1.318), 0.023, 0.017),
        ((0.050, 0.098, 1.268), 0.010, 0.008),
    ], hair_black, None, segs=18))


build_female_hair()

# ---------------------------------------------------------------------------
# 2. 内搭素米白圆领 T 恤
# ---------------------------------------------------------------------------
add_part(loft_tube(scene, 'FemaleInnerTShirt', [
    ((0.0, 0.002, 0.896), 0.145, 0.100),
    ((0.0, 0.003, 0.995), 0.130, 0.092),
    ((0.0, 0.002, 1.095), 0.136, 0.098),
    ((0.0, -0.006, 1.195), 0.146, 0.110),
    ((0.0, 0.002, 1.292), 0.148, 0.096),
    ((0.0, 0.005, 1.345), 0.074, 0.062),
], tshirt_ivory, None, segs=26, uv_scale=4.5))

bm_col = bmesh.new()
n_c = 28
c_rings = []
for i in range(n_c):
    a = (i / n_c) * tau
    z_dip = -0.024 * max(0.0, -sin(a)) ** 1.2
    center = Vector((cos(a) * 0.062, 0.004 + sin(a) * 0.055, 1.348 + z_dip))
    out_d = Vector((cos(a), sin(a), 0.0)).normalized()
    ring = [bm_col.verts.new(center + out_d * (cos((k / 8) * tau) * 0.006) + Vector((0, 0, sin((k / 8) * tau) * 0.008))) for k in range(8)]
    c_rings.append(ring)
for i in range(n_c):
    ni = (i + 1) % n_c
    for k in range(8):
        nk = (k + 1) % 8
        bm_col.faces.new((c_rings[i][k], c_rings[ni][k], c_rings[ni][nk], c_rings[i][nk]))
add_part(finish_bm(scene, 'FemaleTShirtCollar', bm_col, tshirt_ivory, None, uv_scale=8.0))

# ---------------------------------------------------------------------------
# 3. 柔和米白拼浅灰拉链连帽薄外套（一体化腋下侧拼色零重叠 + 圆润叠落连帽 + 抽绳）
# ---------------------------------------------------------------------------
jacket_slices = [
    (0.0, 0.002, 0.890, 0.148, 0.103),
    (0.0, 0.003, 0.916, 0.152, 0.107),
    (0.0, 0.003, 1.020, 0.146, 0.105),
    (0.0, 0.000, 1.135, 0.156, 0.114),
    (0.0, -0.003, 1.235, 0.165, 0.119),
    (0.0, 0.003, 1.300, 0.162, 0.108),
    (0.0, 0.005, 1.335, 0.125, 0.090),
    (0.0, 0.006, 1.352, 0.082, 0.070),
]


def female_gap_angle(si):
    gaps = [0.39, 0.38, 0.36, 0.34, 0.32, 0.31, 0.36, 0.48]
    return gaps[si]


def female_side_panel_mat(si, angle):
    """在腋下两侧（angle 靠近 0 或 pi）及肩顶处自然切换到浅灰拼色材质（索引 1）。"""
    # 距离纯左右侧（0 或 pi）的角距离
    dist_side = min(abs(angle), abs(angle - pi))
    if si >= 5:
        return 1 if dist_side < 0.72 else 0
    if si >= 2:
        return 1 if dist_side < 0.45 else 0
    return 0


add_part(loft_open_jacket(
    scene, 'FemaleJacketBody', jacket_slices, [jacket_cream, jacket_gray], None,
    female_gap_angle, thick=0.0052, segs=32, side_panel_fn=female_side_panel_mat,
))

# 柔和垂落浅灰连帽（用圆润双层管弧环绕后颈与肩背，零尖角零翻面）
hood_slices = [
    (0.0, 0.012, 1.338, 0.102, 0.080),
    (0.0, 0.022, 1.362, 0.116, 0.088),
    (0.0, 0.040, 1.364, 0.124, 0.090),
    (0.0, 0.056, 1.336, 0.128, 0.084),
]
add_part(loft_open_jacket(
    scene, 'FemaleJacketHood', hood_slices, jacket_gray, None,
    lambda si: [0.68, 0.62, 0.85, 1.20][si], thick=0.008, segs=24,
))

# 银灰拉链 + 拉链头 + 垂落抽绳
for sx in (-1, 1):
    zip_pts = []
    for si, (cx, cy, cz, rx, ry) in enumerate(jacket_slices):
        gap = female_gap_angle(si)
        a = -pi * 0.5 + sx * gap
        zip_pts.append(((cx + cos(a) * (rx + 0.0008), cy + sin(a) * (ry + 0.0008), cz), 0.0035, 0.0038))
    add_part(loft_tube(scene, f'FemaleZipper_{sx}', zip_pts, zipper_silver, None, segs=8))

    add_part(loft_tube(scene, f'HoodCord_{sx}', [
        ((sx * 0.068, -0.078, 1.338), 0.0022, 0.0022),
        ((sx * 0.082, -0.112, 1.262), 0.0022, 0.0022),
        ((sx * 0.086, -0.110, 1.190), 0.0022, 0.0022),
    ], cord_gray, None, segs=8))

bm_pull = bmesh.new()
bmesh.ops.create_cube(bm_pull, size=1.0)
bmesh.ops.scale(bm_pull, vec=(0.006, 0.004, 0.017), verts=bm_pull.verts)
add_part(finish_bm(scene, 'FemaleZipperPull', bm_pull, zipper_silver, None, pos=(0.056, -0.094, 0.884)))

# ---------------------------------------------------------------------------
# 4. 圆肩零接缝双色插肩长袖（上半浅灰 + 下半米白，一刀切零锯齿）+ 纤细五指手掌
# ---------------------------------------------------------------------------
for side_name, sx in [('L', -1), ('R', 1)]:
    p_sh_in = Vector((sx * 0.115, 0.005, 1.312))
    p_sh = Vector(JOINTS[f'shoulder_{side_name}'])
    p_el = Vector(JOINTS[f'elbow_{side_name}'])
    p_wr = Vector(JOINTS[f'wrist_{side_name}'])

    add_part(build_rounded_sleeve(
        scene, f'FemaleSleeve_{side_name}', p_sh_in, p_sh, p_el, p_wr,
        r_shoulder=0.055, r_elbow=0.046, r_wrist=0.033,
        mats=[jacket_cream, jacket_gray], parent=None,
        color_split_ratio=0.38,
    ))

    cuff_dir = (p_wr - p_el).normalized()
    cuff_rot = cuff_dir.to_track_quat('Z', 'Y').to_matrix()
    add_part(loft_tube(scene, f'FemaleCuff_{side_name}', [
        (p_wr - cuff_dir * 0.032, 0.033, 0.033, cuff_rot),
        (p_wr - cuff_dir * 0.012, 0.029, 0.029, cuff_rot),
        (p_wr + cuff_dir * 0.002, 0.026, 0.026, cuff_rot),
    ], jacket_cream, None, segs=18))

    add_part(loft_tube(scene, f'FemaleWrist_{side_name}', [
        (p_wr - cuff_dir * 0.010, 0.020, 0.018, cuff_rot),
        (p_wr + cuff_dir * 0.015, 0.019, 0.017, cuff_rot),
    ], skin_body, None, segs=14))
    add_part(build_hand(scene, sx, p_wr + cuff_dir * 0.009, cuff_dir, skin_body, None, scale=0.86))

# ---------------------------------------------------------------------------
# 5. 深蓝灰单连通无缝直筒工装长裤 + 贴身立体翻盖侧袋
# ---------------------------------------------------------------------------
def female_leg_pts(side_name, sx):
    p_hip = Vector(JOINTS[f'hip_{side_name}'])
    p_kn = Vector(JOINTS[f'knee_{side_name}'])
    p_an = Vector(JOINTS[f'ankle_{side_name}'])
    return [
        (Vector((sx * 0.088, 0.004, 0.766)), 0.085, 0.089),
        (p_hip.lerp(p_kn, 0.36), 0.081, 0.084),
        (p_hip.lerp(p_kn, 0.68), 0.074, 0.077),
        (p_kn, 0.070, 0.073),
        (p_kn.lerp(p_an, 0.38), 0.069, 0.072),
        (p_kn.lerp(p_an, 0.74), 0.067, 0.070),
        (p_an + Vector((0.0, -0.005, 0.012)), 0.066, 0.069),
        (p_an + Vector((0.0, -0.009, -0.014)), 0.065, 0.068),
    ]


add_part(build_seamless_pants(
    scene,
    waist_z=0.922, hip_z=0.852, crotch_z=0.768,
    leg_l_pts=female_leg_pts('L', -1),
    leg_r_pts=female_leg_pts('R', 1),
    waist_rx=0.140, waist_ry=0.095,
    hip_rx=0.166, hip_ry=0.104,
    pants_mat=pants_navygray, parent=None,
))

for side_name, sx in [('L', -1), ('R', 1)]:
    p_hip = Vector(JOINTS[f'hip_{side_name}'])
    p_kn = Vector(JOINTS[f'knee_{side_name}'])
    p_an = Vector(JOINTS[f'ankle_{side_name}'])

    thigh_mid = p_hip.lerp(p_kn, 0.40)
    bm_pk = bmesh.new()
    bmesh.ops.create_cube(bm_pk, size=1.0)
    bmesh.ops.scale(bm_pk, vec=(0.013, 0.098, 0.130), verts=bm_pk.verts)
    bmesh.ops.bevel(bm_pk, geom=list(bm_pk.edges), offset=0.004, segments=2, affect='EDGES')
    pk_ob = finish_bm(scene, f'FemaleCargoPocket_{side_name}', bm_pk, pants_navygray, None,
                      pos=(thigh_mid.x + sx * 0.076, thigh_mid.y + 0.002, thigh_mid.z))
    pk_ob.rotation_euler = Euler((0.0, radians(-sx * 2.8), 0.0), 'XYZ')
    add_part(pk_ob)

    bm_fl = bmesh.new()
    bmesh.ops.create_cube(bm_fl, size=1.0)
    bmesh.ops.scale(bm_fl, vec=(0.015, 0.102, 0.032), verts=bm_fl.verts)
    bmesh.ops.bevel(bm_fl, geom=list(bm_fl.edges), offset=0.0035, segments=2, affect='EDGES')
    fl_ob = finish_bm(scene, f'FemaleCargoFlap_{side_name}', bm_fl, pants_navygray, None,
                      pos=(thigh_mid.x + sx * 0.078, thigh_mid.y + 0.002, thigh_mid.z + 0.055))
    fl_ob.rotation_euler = Euler((0.0, radians(-sx * 2.8), 0.0), 'XYZ')
    add_part(fl_ob)

    for sob in build_sneaker(scene, sx, p_an.x, shoe_upper, shoe_sole, shoe_lace, None,
                             length=0.250, width=0.094, height=0.086, toe_out_deg=7.0):
        add_part(sob)

export_verify_and_render(scene, 'gz-char-female', 'char-female', out, arm_ob, parts, JOINTS)
