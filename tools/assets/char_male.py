'''在 Blender 后台照参考图生成玩家男性角色（gz-char-male，含默认日常服装与统一骨架）。

严格对照 .data/art/references/characters/gz-char-male-ref-v1.png：
- 身高约 1.75m（真实七头半中国南方青年男性比例），正面自然 A-Pose
- 黑色利落偏分短发（一体化光滑发壳 + 前额自然微偏分碎发缘），自然朴实五官
- 浅炭灰立领敞开防晒拉链外套（圆肩无缝长袖、挺括轻薄立领、暗灰拉链与金属拉链头、左胸竖袋、松紧袖口）
- 内搭素白圆领 T 恤
- 深炭灰单连通无缝工装长裤（大腿外侧带贴身翻盖工装袋）
- 深炭黑网面运动鞋（厚实缓震灰黑中底与鞋带）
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

base = Path(__file__).resolve().parents[2] / '.data/art/gz-char-male'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

# ---------------------------------------------------------------------------
# 对照图 1 调色与 PBR 材质
# ---------------------------------------------------------------------------
skin_face = make_face_material('MaleFaceSkin', 'E0B598', gender='male')
skin_body = make_solid_material('MaleBodySkin', 'DCAC8E', roughness=0.54)
hair_black = make_solid_material('MaleHairBlack', '121316', roughness=0.46)
jacket_gray = make_fabric_material('MaleJacketGray', '5C6168', roughness=0.68, weave_scale=130.0, bump_strength=0.14, sheen=0.09)
jacket_cuff = make_fabric_material('MaleJacketCuff', '4D5259', roughness=0.76, weave_scale=140.0, bump_strength=0.16, sheen=0.08)
zipper_metal = make_solid_material('ZipperGunmetal', '282B30', metallic=0.72, roughness=0.32)
tshirt_white = make_fabric_material('MaleTShirtWhite', 'E5E7E6', roughness=0.84, weave_scale=130.0, bump_strength=0.10, sheen=0.10)
pants_charcoal = make_fabric_material('MaleCargoCharcoal', '24272C', roughness=0.84, weave_scale=120.0, bump_strength=0.15, sheen=0.07)
shoe_upper = make_fabric_material('MaleShoeMesh', '181A1E', roughness=0.82, weave_scale=110.0, bump_strength=0.25, sheen=0.06)
shoe_sole = make_solid_material('MaleShoeSole', '282B30', roughness=0.66)
shoe_lace = make_solid_material('MaleShoeLace', '121417', roughness=0.75)

# ---------------------------------------------------------------------------
# 关键解剖尺寸与统一骨骼坐标（身高 ~1.75m）
# ---------------------------------------------------------------------------
HEAD_CENTER = Vector((0.0, 0.0, 1.598))
HEAD_RX, HEAD_RY, HEAD_RZ = 0.078, 0.094, 0.114

JOINTS = {
    'hips': (0.0, 0.004, 0.935),
    'spine': (0.0, 0.006, 1.075),
    'chest': (0.0, 0.004, 1.245),
    'neck': (0.0, 0.006, 1.430),
    'head_base': (0.0, 0.004, 1.500),
    'head_top': (0.0, 0.000, 1.735),

    'clav_L': (-0.055, 0.004, 1.390),
    'shoulder_L': (-0.192, 0.006, 1.375),
    'elbow_L': (-0.282, 0.015, 1.130),
    'wrist_L': (-0.358, -0.004, 0.902),
    'hand_tip_L': (-0.380, -0.010, 0.775),

    'clav_R': (0.055, 0.004, 1.390),
    'shoulder_R': (0.192, 0.006, 1.375),
    'elbow_R': (0.282, 0.015, 1.130),
    'wrist_R': (0.358, -0.004, 0.902),
    'hand_tip_R': (0.380, -0.010, 0.775),

    'hip_L': (-0.102, 0.002, 0.915),
    'knee_L': (-0.128, -0.008, 0.495),
    'ankle_L': (-0.148, 0.008, 0.095),
    'toe_L': (-0.164, -0.115, 0.025),

    'hip_R': (0.102, 0.002, 0.915),
    'knee_R': (0.128, -0.008, 0.495),
    'ankle_R': (0.148, 0.008, 0.095),
    'toe_R': (0.164, -0.115, 0.025),

    'helmet_socket': (0.0, 0.002, 1.625),
    'hand_prop_r': (0.350, -0.018, 0.812),
}

arm_ob = create_humanoid_armature(scene, 'CharMale', JOINTS)
parts = []


def add_part(ob):
    parts.append(ob)
    return ob


# ---------------------------------------------------------------------------
# 1. 头部、自然解剖颈肩与一体化利落偏分黑色短发（照图 1，零葡萄球）
# ---------------------------------------------------------------------------
for ob in build_head_and_neck(scene, HEAD_CENTER, HEAD_RX, HEAD_RY, HEAD_RZ, 1.425, 0.047, skin_face, skin_body, None):
    add_part(ob)


def build_male_hair():
    """一体化平滑雕刻黑短发：蓬松头顶 + 前额自然微偏分碎发刘海缘 + 利落鬓角与后颈发际。"""
    bm = bmesh.new()
    n_u = 56
    n_v = 20
    rings = []
    for iv in range(n_v):
        fv = iv / (n_v - 1)  # 0=下发际边缘, 1=接近头顶
        ring = []
        for iu in range(n_u):
            a = -pi + (iu / n_u) * tau  # 0=正前 -Y
            aa = abs(a)

            # 精致前额偏分波浪刘海边缘（偏分缝在 a ≈ +0.20，左右刘海轻垂眉上方）
            if aa < 0.85:
                part_notch = 0.14 * exp(-(((a - 0.18) / 0.16) ** 2))
                wisp = 0.032 * sin(a * 9.0 + 0.6) - 0.018 * cos(a * 15.0)
                t_bot = 0.25 + part_notch + wisp
            elif aa < 1.58:
                # 鬓角流畅收窄至耳上
                t = (aa - 0.85) / (1.58 - 0.85)
                t_bot = 0.27 * (1.0 - t) + (-0.06) * t
            elif aa < 2.25:
                # 绕开双耳弧线后向下包覆后脑
                t = (aa - 1.58) / (2.25 - 1.58)
                t_bot = -0.06 + 0.10 * sin(t * pi) - 0.26 * t
            else:
                t_bot = -0.32

            theta = t_bot * (1.0 - fv) + (pi * 0.485) * fv
            ct, st = cos(theta), sin(theta)
            sx, sy = sin(a), -cos(a)

            # 发冠厚度：头顶前侧微蓬松（约 2.1cm），偏分缝处柔和微凹，两侧与后脑贴服利落（~1.0cm）
            crown_puff = 0.013 * max(0.0, st) ** 0.85 * (0.75 + 0.35 * max(0.0, -sy))
            part_groove = -0.0055 * exp(-(((a - 0.18) / 0.14) ** 2)) * (0.3 + 0.7 * fv) * max(0.0, -sy)
            # 边缘柔和内扣厚度，避免发边生硬悬空
            edge_taper = 0.55 + 0.45 * min(1.0, fv * 4.0)
            # 细密柔和发丝纹理微起伏（绝不结块成球）
            strand = 0.0018 * sin(a * 14.0 + fv * 3.5) * (1.0 - fv * 0.7)
            th = (0.0085 + crown_puff + part_groove + strand) * edge_taper

            rx = HEAD_RX + th
            ry = HEAD_RY + th + 0.003 * max(0.0, sy)
            rz = HEAD_RZ + 0.014 + 0.006 * max(0.0, -sy) * max(0.0, st)
            pt = HEAD_CENTER + Vector((rx * ct * sx, ry * ct * sy, rz * st))
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    top_v = bm.verts.new(HEAD_CENTER + Vector((0.0, 0.002, HEAD_RZ + 0.017)))
    for iu in range(n_u):
        ni = (iu + 1) % n_u
        bm.faces.new((top_v, rings[-1][iu], rings[-1][ni]))
    for iv in range(len(rings) - 1):
        for iu in range(n_u):
            ni = (iu + 1) % n_u
            bm.faces.new((rings[iv][iu], rings[iv][ni], rings[iv + 1][ni], rings[iv + 1][iu]))

    # 下边缘柔顺内折贴回头皮
    inner_ring = [bm.verts.new(HEAD_CENTER + (v.co - HEAD_CENTER) * 0.90) for v in rings[0]]
    for iu in range(n_u):
        ni = (iu + 1) % n_u
        bm.faces.new((rings[0][iu], inner_ring[iu], inner_ring[ni], rings[0][ni]))

    add_part(finish_bm(scene, 'MaleHairSculpted', bm, hair_black, None, uv_scale=6.0))


build_male_hair()

# ---------------------------------------------------------------------------
# 2. 内搭素白圆领 T 恤
# ---------------------------------------------------------------------------
add_part(loft_tube(scene, 'InnerTShirt', [
    ((0.0, 0.002, 0.938), 0.161, 0.107),
    ((0.0, 0.003, 1.030), 0.154, 0.105),
    ((0.0, 0.002, 1.135), 0.158, 0.110),
    ((0.0, 0.000, 1.260), 0.170, 0.116),
    ((0.0, 0.002, 1.360), 0.174, 0.108),
    ((0.0, 0.005, 1.418), 0.088, 0.072),
], tshirt_white, None, segs=26, uv_scale=4.5))

bm_col = bmesh.new()
n_c = 28
c_rings = []
for i in range(n_c):
    a = (i / n_c) * tau
    z_dip = -0.022 * max(0.0, -sin(a)) ** 1.3
    center = Vector((cos(a) * 0.072, 0.005 + sin(a) * 0.064, 1.420 + z_dip))
    out_d = Vector((cos(a), sin(a), 0.0)).normalized()
    ring = [bm_col.verts.new(center + out_d * (cos((k / 8) * tau) * 0.007) + Vector((0, 0, sin((k / 8) * tau) * 0.009))) for k in range(8)]
    c_rings.append(ring)
for i in range(n_c):
    ni = (i + 1) % n_c
    for k in range(8):
        nk = (k + 1) % 8
        bm_col.faces.new((c_rings[i][k], c_rings[ni][k], c_rings[ni][nk], c_rings[i][nk]))
add_part(finish_bm(scene, 'TShirtCollarRib', bm_col, tshirt_white, None, uv_scale=8.0))

# ---------------------------------------------------------------------------
# 3. 浅炭灰立领敞开防晒拉链外套（肩部柔顺收斜 + 轻薄自然立领 + 拉链 + 胸袋）
# ---------------------------------------------------------------------------
jacket_slices = [
    (0.0, 0.002, 0.935, 0.166, 0.115),
    (0.0, 0.003, 0.962, 0.170, 0.119),
    (0.0, 0.003, 1.072, 0.168, 0.119),
    (0.0, 0.002, 1.190, 0.178, 0.125),
    (0.0, 0.002, 1.300, 0.190, 0.128),
    (0.0, 0.004, 1.368, 0.186, 0.118),
    (0.0, 0.006, 1.406, 0.140, 0.098),
    (0.0, 0.007, 1.425, 0.090, 0.078),
]


def male_gap_angle(si):
    gaps = [0.40, 0.39, 0.36, 0.33, 0.30, 0.28, 0.32, 0.42]
    return gaps[si]


add_part(loft_open_jacket(scene, 'MaleJacketBody', jacket_slices, jacket_gray, None, male_gap_angle, thick=0.0055, segs=30))

# 轻薄自然敞开立领（比初版矮 1.2cm、略外翻贴颈，绝不生硬）
collar_slices = [
    (0.0, 0.007, 1.416, 0.088, 0.075),
    (0.0, 0.008, 1.448, 0.092, 0.078),
    (0.0, 0.009, 1.474, 0.099, 0.082),
]
add_part(loft_open_jacket(scene, 'MaleJacketCollar', collar_slices, jacket_gray, None,
                          lambda si: [0.46, 0.56, 0.68][si], thick=0.0045, segs=24))

# 前门襟暗灰拉链条 + 下摆金属拉链头 + 左胸竖袋拉链
for sx in (-1, 1):
    zip_pts = []
    for si, (cx, cy, cz, rx, ry) in enumerate(jacket_slices):
        gap = male_gap_angle(si)
        a = -pi * 0.5 + sx * gap
        zip_pts.append(((cx + cos(a) * (rx + 0.0008), cy + sin(a) * (ry + 0.0008), cz), 0.0038, 0.0040))
    add_part(loft_tube(scene, f'JacketZipper_{sx}', zip_pts, zipper_metal, None, segs=8))

bm_pull = bmesh.new()
bmesh.ops.create_cube(bm_pull, size=1.0)
bmesh.ops.scale(bm_pull, vec=(0.006, 0.004, 0.018), verts=bm_pull.verts)
bmesh.ops.bevel(bm_pull, geom=list(bm_pull.edges), offset=0.001, segments=1, affect='EDGES')
add_part(finish_bm(scene, 'ZipperPull', bm_pull, zipper_metal, None, pos=(0.066, -0.105, 0.928)))

add_part(loft_tube(scene, 'ChestPocketZip', [
    ((0.100, -0.110, 1.202), 0.0028, 0.0028),
    ((0.104, -0.114, 1.312), 0.0028, 0.0028),
], zipper_metal, None, segs=8))

# ---------------------------------------------------------------------------
# 4. 圆肩无缝长袖 + 松紧袖口 + 裸露手腕与五指自然手掌
# ---------------------------------------------------------------------------
for side_name, sx in [('L', -1), ('R', 1)]:
    p_sh_in = Vector((sx * 0.135, 0.005, 1.382))
    p_sh = Vector(JOINTS[f'shoulder_{side_name}'])
    p_el = Vector(JOINTS[f'elbow_{side_name}'])
    p_wr = Vector(JOINTS[f'wrist_{side_name}'])

    add_part(build_rounded_sleeve(
        scene, f'Sleeve_{side_name}', p_sh_in, p_sh, p_el, p_wr,
        r_shoulder=0.063, r_elbow=0.052, r_wrist=0.037,
        mats=jacket_gray, parent=None,
    ))

    cuff_dir = (p_wr - p_el).normalized()
    cuff_rot = cuff_dir.to_track_quat('Z', 'Y').to_matrix()
    add_part(loft_tube(scene, f'SleeveCuff_{side_name}', [
        (p_wr - cuff_dir * 0.035, 0.037, 0.037, cuff_rot),
        (p_wr - cuff_dir * 0.015, 0.033, 0.033, cuff_rot),
        (p_wr + cuff_dir * 0.002, 0.030, 0.030, cuff_rot),
    ], jacket_cuff, None, segs=18))

    add_part(loft_tube(scene, f'WristSkin_{side_name}', [
        (p_wr - cuff_dir * 0.012, 0.024, 0.021, cuff_rot),
        (p_wr + cuff_dir * 0.016, 0.023, 0.020, cuff_rot),
    ], skin_body, None, segs=14))
    add_part(build_hand(scene, sx, p_wr + cuff_dir * 0.010, cuff_dir, skin_body, None, scale=0.96))

# ---------------------------------------------------------------------------
# 5. 深炭灰单连通无缝工装长裤 + 贴身立体翻盖侧袋
# ---------------------------------------------------------------------------
def male_leg_pts(side_name, sx):
    p_hip = Vector(JOINTS[f'hip_{side_name}'])
    p_kn = Vector(JOINTS[f'knee_{side_name}'])
    p_an = Vector(JOINTS[f'ankle_{side_name}'])
    return [
        (Vector((sx * 0.095, 0.004, 0.798)), 0.092, 0.096),  # 裆下顶环（由 build_seamless_pants 桥接）
        (p_hip.lerp(p_kn, 0.36), 0.088, 0.092),
        (p_hip.lerp(p_kn, 0.68), 0.079, 0.084),
        (p_kn, 0.073, 0.078),
        (p_kn.lerp(p_an, 0.36), 0.071, 0.075),
        (p_kn.lerp(p_an, 0.72), 0.066, 0.070),
        (p_an + Vector((0.0, -0.006, 0.012)), 0.064, 0.069),
        (p_an + Vector((0.0, -0.010, -0.014)), 0.062, 0.066),
    ]


add_part(build_seamless_pants(
    scene,
    waist_z=0.968, hip_z=0.892, crotch_z=0.800,
    leg_l_pts=male_leg_pts('L', -1),
    leg_r_pts=male_leg_pts('R', 1),
    waist_rx=0.156, waist_ry=0.102,
    hip_rx=0.176, hip_ry=0.110,
    pants_mat=pants_charcoal, parent=None,
))

for side_name, sx in [('L', -1), ('R', 1)]:
    p_hip = Vector(JOINTS[f'hip_{side_name}'])
    p_kn = Vector(JOINTS[f'knee_{side_name}'])
    p_an = Vector(JOINTS[f'ankle_{side_name}'])

    thigh_mid = p_hip.lerp(p_kn, 0.44)
    bm_pk = bmesh.new()
    bmesh.ops.create_cube(bm_pk, size=1.0)
    bmesh.ops.scale(bm_pk, vec=(0.014, 0.106, 0.140), verts=bm_pk.verts)
    bmesh.ops.bevel(bm_pk, geom=list(bm_pk.edges), offset=0.004, segments=2, affect='EDGES')
    pk_ob = finish_bm(scene, f'CargoPocket_{side_name}', bm_pk, pants_charcoal, None,
                      pos=(thigh_mid.x + sx * 0.083, thigh_mid.y + 0.002, thigh_mid.z))
    pk_ob.rotation_euler = Euler((0.0, radians(-sx * 4.2), 0.0), 'XYZ')
    add_part(pk_ob)

    bm_fl = bmesh.new()
    bmesh.ops.create_cube(bm_fl, size=1.0)
    bmesh.ops.scale(bm_fl, vec=(0.017, 0.110, 0.034), verts=bm_fl.verts)
    bmesh.ops.bevel(bm_fl, geom=list(bm_fl.edges), offset=0.0035, segments=2, affect='EDGES')
    fl_ob = finish_bm(scene, f'CargoFlap_{side_name}', bm_fl, pants_charcoal, None,
                      pos=(thigh_mid.x + sx * 0.085, thigh_mid.y + 0.002, thigh_mid.z + 0.060))
    fl_ob.rotation_euler = Euler((0.0, radians(-sx * 4.2), 0.0), 'XYZ')
    add_part(fl_ob)

    for sob in build_sneaker(scene, sx, p_an.x, shoe_upper, shoe_sole, shoe_lace, None,
                             length=0.280, width=0.104, height=0.094, toe_out_deg=11.0):
        add_part(sob)

export_verify_and_render(scene, 'gz-char-male', 'char-male', out, arm_ob, parts, JOINTS)
