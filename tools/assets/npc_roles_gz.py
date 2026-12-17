'''第一批（下）：广州功能性职业人物与高精简模骑手载具（Blender 后台运行）。

生成并发布 5 款高辨识广州人物资产：
1. gz-npc-traffic-police （广州路口执勤交警：白警盔 + 荧光绿反光交通马甲 + 藏蓝警服 + 手持红白指挥棒）
2. gz-npc-guard          （社区值班保安：深藏青大檐帽 + 浅蓝灰短袖保安衬衫 + 肩章 + 黑腰带）
3. gz-npc-shop-clerk     （广式街坊餐饮店员：布艺工作帽 + 素白短袖 + 深咖帆布半身长围裙）
4. gz-npc-ebike-rider    （升级 v003：流线新国标电动自行车含独立可滚动 Wheel.F/Wheel.R + PBR 面部真实骑姿市民）
5. gz-npc-rider-delivery （新增 v001：广州同行外卖骑手电动车，带亮黄保温箱、头盔、独立前后轮与 TopCloth 可换黄/蓝制服）
'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from npc_char_v3 import (
    box,
    build_hand,
    build_head_mesh,
    build_shoe,
    export_verify_and_publish,
    finish_bm,
    hemi_dome,
    link,
    loft,
    make_fabric_mat,
    make_face_pbr_mat,
    make_solid_mat,
    sphere,
    tube_chain,
)


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def build_standing_role(asset_id, file_stem, root_name, role_kind):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    h = (1.76 if role_kind == 'police' else 1.72 if role_kind == 'guard' else 1.68) / 1.70
    m_face = make_face_pbr_mat('FacePBR', 'E5BC9E', gender='male', age='mid' if role_kind == 'guard' else 'young')
    m_skin = make_solid_mat('Skin', 'E5BC9E', roughness=0.54)
    m_hair = make_solid_mat('Hair', '1D1C1F', roughness=0.46)
    m_metal = make_solid_mat('Metal', 'C6CED6', metallic=0.84, roughness=0.25)
    m_belt = make_solid_mat('Belt', '1F2126', roughness=0.45)

    if role_kind == 'police':
        m_top = make_fabric_mat('TopCloth', '1A3358', roughness=0.74)
        m_vest = make_fabric_mat('HiVisVest', 'B7E82A', roughness=0.56)
        m_reflect = make_solid_mat('ReflectSilver', 'E8EEF2', metallic=0.45, roughness=0.26, glow=0.18)
        m_pants = make_fabric_mat('PantsCloth', '17263D', roughness=0.78)
        m_shoe = make_solid_mat('Shoes', '1B1D22', roughness=0.38)
        m_sole = make_solid_mat('ShoeSole', '15171B', roughness=0.65)
        m_helmet = make_solid_mat('PoliceHelmet', 'F2F5F8', roughness=0.26)
        m_visor = make_solid_mat('HelmetVisor', '1F2730', roughness=0.15)
        m_baton = make_solid_mat('BatonRed', 'E63B2E', roughness=0.32, glow=0.45)
    elif role_kind == 'guard':
        m_top = make_fabric_mat('TopCloth', '9AB2C9', roughness=0.76)
        m_pants = make_fabric_mat('PantsCloth', '1F2B3D', roughness=0.80)
        m_shoe = make_solid_mat('Shoes', '222428', roughness=0.45)
        m_sole = make_solid_mat('ShoeSole', '191B1F', roughness=0.68)
        m_cap = make_fabric_mat('GuardCap', '1C283B', roughness=0.68)
        m_gold = make_solid_mat('CapBandGold', 'D6AF4A', metallic=0.65, roughness=0.32)
    else:  # clerk
        m_top = make_fabric_mat('TopCloth', 'EFECE6', roughness=0.82)
        m_apron = make_fabric_mat('ApronCloth', '5C4332', roughness=0.84)
        m_pants = make_fabric_mat('PantsCloth', '343A42', roughness=0.82)
        m_shoe = make_solid_mat('Shoes', '26282C', roughness=0.62)
        m_sole = make_solid_mat('ShoeSole', 'D8DCE0', roughness=0.70)
        m_cap = make_fabric_mat('ClerkCap', '4E392B', roughness=0.74)

    root = link(scene, root_name)
    head_piv = link(scene, 'Head', pos=(0.0, 0.0, 1.44 * h), parent=root)
    sh_x = 0.194 * h
    arm_l = link(scene, 'Arm.L', pos=(-sh_x, 0.008 * h, 1.355 * h), parent=root)
    arm_r = link(scene, 'Arm.R', pos=(sh_x, 0.008 * h, 1.355 * h), parent=root)
    hip_x = 0.094 * h
    leg_l = link(scene, 'Leg.L', pos=(-hip_x, 0.0, 0.875 * h), parent=root)
    leg_r = link(scene, 'Leg.R', pos=(hip_x, 0.0, 0.875 * h), parent=root)

    # 头部 + 颈 + 帽/警盔
    hc = Vector((0.0, -0.006 * h, 1.568 * h))
    build_head_mesh(scene, 'HeadMesh', hc, (0.076 * h, 0.088 * h, 0.104 * h), m_face, head_piv)
    for sx in (-1, 1):
        sphere(scene, f'Ear_{sx}', hc + Vector((sx * 0.074 * h, 0.006 * h, -0.008 * h)),
               (0.013 * h, 0.018 * h, 0.025 * h), m_skin, head_piv, u=8, v=6)
    loft(scene, 'Neck', [
        ((0, 0.004 * h, 1.37 * h), 0.056 * h, 0.048 * h),
        ((0, -0.002 * h, 1.495 * h), 0.046 * h, 0.044 * h),
    ], m_skin, head_piv, segs=12)
    hemi_dome(scene, 'HairBase', hc + Vector((0, 0.012 * h, 0.014 * h)), (0.081 * h, 0.090 * h, 0.088 * h), m_hair, head_piv, z_cut=-0.02)

    if role_kind == 'police':
        # 白色警用半覆头盔（z_cut=0.10 完整露出五官与眉眼）+ 深色帽檐 + 蓝反光腰带
        hemi_dome(scene, 'PoliceHelmetShell', hc + Vector((0, 0.006 * h, 0.032 * h)), (0.094 * h, 0.105 * h, 0.098 * h), m_helmet, head_piv, z_cut=0.04)
        box(scene, 'HelmetBrim', hc + Vector((0, -0.098 * h, 0.048 * h)), (0.148 * h, 0.068 * h, 0.012 * h), m_visor, head_piv, bevel=0.004, rot=(radians(12), 0, 0))
        loft(scene, 'HelmetStripe', [
            (hc + Vector((0, 0.006 * h, 0.036 * h)), 0.096 * h, 0.107 * h),
            (hc + Vector((0, 0.006 * h, 0.054 * h)), 0.094 * h, 0.105 * h),
        ], m_top, head_piv, segs=14, cap_bottom=False, cap_top=False)
    elif role_kind == 'guard':
        # 保安大檐帽
        loft(scene, 'CapCrown', [
            (hc + Vector((0, 0.004 * h, 0.048 * h)), 0.086 * h, 0.095 * h),
            (hc + Vector((0, 0.000 * h, 0.112 * h)), 0.106 * h, 0.114 * h),
            (hc + Vector((0, 0.000 * h, 0.122 * h)), 0.098 * h, 0.106 * h),
        ], m_cap, head_piv, segs=14)
        loft(scene, 'CapBand', [
            (hc + Vector((0, 0.004 * h, 0.046 * h)), 0.088 * h, 0.097 * h),
            (hc + Vector((0, 0.004 * h, 0.064 * h)), 0.088 * h, 0.097 * h),
        ], m_gold, head_piv, segs=14, cap_bottom=False, cap_top=False)
        box(scene, 'CapVisor', hc + Vector((0, -0.102 * h, 0.046 * h)), (0.154 * h, 0.075 * h, 0.011 * h), m_belt, head_piv, bevel=0.004, rot=(radians(14), 0, 0))
    else:
        # 餐饮工作布帽
        hemi_dome(scene, 'ClerkCapDome', hc + Vector((0, 0.006 * h, 0.034 * h)), (0.087 * h, 0.096 * h, 0.084 * h), m_cap, head_piv, z_cut=0.06)
        box(scene, 'ClerkCapBrim', hc + Vector((0, -0.090 * h, 0.046 * h)), (0.138 * h, 0.072 * h, 0.010 * h), m_cap, head_piv, bevel=0.004, rot=(radians(10), 0, 0))

    # 躯干
    loft(scene, 'Torso', [
        ((0, 0.005 * h, 0.875 * h), 0.152 * h, 0.098 * h),
        ((0, 0.002 * h, 0.990 * h), 0.144 * h, 0.092 * h),
        ((0, -0.004 * h, 1.165 * h), 0.164 * h, 0.108 * h),
        ((0, 0.002 * h, 1.320 * h), 0.174 * h, 0.100 * h),
        ((0, 0.006 * h, 1.385 * h), 0.144 * h, 0.074 * h),
        ((0, 0.005 * h, 1.418 * h), 0.068 * h, 0.056 * h),
    ], m_top, root, segs=16)

    if role_kind == 'police':
        # 荧光黄绿反光交通马甲（整体外扩 +10mm 彻底避免与藏蓝内衫穿插）
        loft(scene, 'VestBody', [
            ((0, 0.005 * h, 0.905 * h), 0.164 * h, 0.108 * h),
            ((0, 0.002 * h, 1.040 * h), 0.162 * h, 0.108 * h),
            ((0, -0.004 * h, 1.205 * h), 0.178 * h, 0.120 * h),
            ((0, 0.002 * h, 1.325 * h), 0.180 * h, 0.110 * h),
        ], m_vest, root, segs=16)
        for rz in (0.97 * h, 1.12 * h):
            loft(scene, f'RefBand_{rz:.2f}', [
                ((0, 0.002 * h, rz), 0.170 * h, 0.116 * h),
                ((0, 0.002 * h, rz + 0.042 * h), 0.172 * h, 0.118 * h),
            ], m_reflect, root, segs=16, cap_bottom=False, cap_top=False)
        for sx in (-1, 1):
            box(scene, f'RefStrap_{sx}', (sx * 0.088 * h, -0.118 * h, 1.23 * h), (0.036 * h, 0.012 * h, 0.20 * h), m_reflect, root)
    elif role_kind == 'guard':
        # 保安肩袢 + 胸袋 + 金属扣腰带
        for sx in (-1, 1):
            box(scene, f'Epaulette_{sx}', (sx * 0.125 * h, 0.005 * h, 1.388 * h), (0.082 * h, 0.038 * h, 0.014 * h), m_cap, root, bevel=0.004)
            box(scene, f'Pocket_{sx}', (sx * 0.072 * h, -0.106 * h, 1.20 * h), (0.072 * h, 0.014 * h, 0.085 * h), m_top, root, bevel=0.004)
        box(scene, 'BeltBuckle', (0, -0.104 * h, 0.888 * h), (0.056 * h, 0.016 * h, 0.038 * h), m_metal, root, bevel=0.004)
    else:
        # 餐饮店员半身长围裙（护胸+围裙下摆）
        loft(scene, 'ApronSkirt', [
            ((0, -0.006 * h, 0.56 * h), 0.158 * h, 0.108 * h),
            ((0, -0.004 * h, 0.88 * h), 0.160 * h, 0.106 * h),
        ], m_apron, root, segs=14)
        box(scene, 'ApronBib', (0, -0.102 * h, 1.08 * h), (0.21 * h, 0.022 * h, 0.36 * h), m_apron, root, bevel=0.008, smooth=True)

    # 骨盆与腰带
    loft(scene, 'Pelvis', [
        ((0, 0.004 * h, 0.785 * h), 0.132 * h, 0.088 * h),
        ((0, 0.005 * h, 0.885 * h), 0.154 * h, 0.098 * h),
    ], m_pants, root, segs=14)
    loft(scene, 'BeltRing', [
        ((0, 0.004 * h, 0.870 * h), 0.156 * h, 0.101 * h),
        ((0, 0.004 * h, 0.906 * h), 0.156 * h, 0.101 * h),
    ], m_belt, root, segs=14)

    # 双臂（交警右手握指挥棒微微抬起提示）
    for sx, piv, nm in ((-1, arm_l, 'L'), (1, arm_r, 'R')):
        p_sh = (sx * sh_x, 0.006 * h, 1.352 * h)
        p_mid = (sx * (sh_x + 0.048 * h), 0.004 * h, 1.210 * h)
        p_elb = (sx * (sh_x + 0.072 * h), 0.012 * h, 1.095 * h)
        p_wri = (sx * (sh_x + 0.106 * h), -0.026 * h, 0.855 * h)
        sphere(scene, f'ShCap_{nm}', (sx * (sh_x - 0.01 * h), 0.006 * h, 1.350 * h), (0.050 * h, 0.048 * h, 0.049 * h), m_top, piv, u=10, v=8)
        tube_chain(scene, f'Sleeve_{nm}', [(p_sh, 0.050 * h, 0.048 * h), (p_mid, 0.045 * h, 0.044 * h)], m_top, piv, segs=10)
        tube_chain(scene, f'ArmSkin_{nm}', [(p_mid, 0.038 * h, 0.037 * h), (p_elb, 0.036 * h, 0.035 * h), (p_wri, 0.031 * h, 0.030 * h)], m_skin, piv, segs=10)
        build_hand(scene, f'Hand_{nm}', p_wri, sx, h, m_skin, piv)

        if role_kind == 'police' and nm == 'R':
            # 手持红白交通荧光指挥棒
            tube_chain(scene, 'BatonHandle', [
                ((p_wri[0], p_wri[1] - 0.03 * h, p_wri[2] - 0.05 * h), 0.015 * h, 0.015 * h),
                ((p_wri[0], p_wri[1] - 0.14 * h, p_wri[2] - 0.03 * h), 0.015 * h, 0.015 * h),
            ], m_belt, piv, segs=8)
            tube_chain(scene, 'BatonGlow', [
                ((p_wri[0], p_wri[1] - 0.14 * h, p_wri[2] - 0.03 * h), 0.016 * h, 0.016 * h),
                ((p_wri[0], p_wri[1] - 0.44 * h, p_wri[2] + 0.04 * h), 0.015 * h, 0.015 * h),
            ], m_baton, piv, segs=8)

    # 双腿 + 鞋
    for sx, piv, nm in ((-1, leg_l, 'L'), (1, leg_r, 'R')):
        lx = sx * hip_x
        tube_chain(scene, f'Leg_{nm}', [
            ((lx, 0.004 * h, 0.870 * h), 0.070 * h, 0.068 * h),
            ((lx, -0.004 * h, 0.490 * h), 0.056 * h, 0.054 * h),
            ((lx, 0.010 * h, 0.088 * h), 0.048 * h, 0.046 * h),
        ], m_pants, piv, segs=10)
        build_shoe(scene, f'Shoe_{nm}', lx, h, m_shoe, m_sole, piv)

    return export_verify_and_publish(asset_id, file_stem, root, [root, head_piv, arm_l, arm_r, leg_l, leg_r])


def build_wheel(scene, name, radius, width, m_tire, m_rim, parent):
    """制作圆润轮胎与五辐轮毂（中心在父节点原点，可绕 X 轴自由滚动）。"""
    bm = bmesh.new()
    segs = 18
    # 轮胎外圆环剖面
    r_in = radius * 0.56
    r_out = radius
    hw = width * 0.5
    prof = [
        (r_in, -hw * 0.72), (r_out * 0.90, -hw), (r_out, -hw * 0.55),
        (r_out, hw * 0.55), (r_out * 0.90, hw), (r_in, hw * 0.72),
    ]
    rings = []
    for k in range(segs):
        a = k / segs * tau
        ca, sa = cos(a), sin(a)
        ring = [bm.verts.new(Vector((px_w, ca * pr, sa * pr))) for pr, px_w in prof]
        rings.append(ring)
    np_len = len(prof)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(np_len):
            nj = (j + 1) % np_len
            bm.faces.new((rings[k][j], rings[nk][j], rings[nk][nj], rings[k][nj]))
    finish_bm(scene, f'{name}_Tire', bm, m_tire, parent, smooth=True, local=True)

    # 轮毂盘
    bm2 = bmesh.new()
    bmesh.ops.create_cone(bm2, cap_ends=True, cap_tris=False, segments=14, radius1=r_in * 1.04, radius2=r_in * 1.04, depth=width * 0.52)
    bmesh.ops.rotate(bm2, verts=bm2.verts, cent=(0, 0, 0), matrix=Euler((0, pi / 2, 0)).to_matrix())
    finish_bm(scene, f'{name}_Rim', bm2, m_rim, parent, smooth=True, local=True)


def build_rider_on_ebike(asset_id, file_stem, root_name, is_delivery=False):
    """构建带真实 PBR 面部/坐姿骑手与独立可滚动前后轮的轻量化电瓶车/外卖骑手。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_face = make_face_pbr_mat('FacePBR', 'E6BD9E', gender='male' if is_delivery else 'female', age='young')
    m_skin = make_solid_mat('Skin', 'E6BD9E', roughness=0.54)
    m_hair = make_solid_mat('Hair', '1D1C20', roughness=0.46)
    m_tire = make_solid_mat('TireRubber', '1D2024', roughness=0.84)
    m_rim = make_solid_mat('AlloyRim', '9EA8B4', metallic=0.72, roughness=0.32)
    m_frame = make_solid_mat('FrameDark', '2B313A', metallic=0.45, roughness=0.42)
    m_seat = make_solid_mat('SeatLeather', '23262C', roughness=0.68)
    m_headlight = make_solid_mat('Headlight', 'FFF7DC', roughness=0.15, glow=1.6)
    m_taillight = make_solid_mat('Taillight', 'E62B25', roughness=0.22, glow=1.2)
    m_visor = make_solid_mat('HelmetVisor', '202833', roughness=0.14, alpha=0.55)

    if is_delivery:
        m_body = make_solid_mat('ScooterPaint', '3E4652', metallic=0.28, roughness=0.38)
        m_top = make_fabric_mat('TopCloth', 'F2B632', roughness=0.74, neutral_tint=False)
        m_pants = make_fabric_mat('PantsCloth', '28303B', roughness=0.82)
        m_helmet = make_solid_mat('HelmetShell', 'F2B632', roughness=0.28)
        m_box = make_fabric_mat('DeliveryBox', 'F2B632', roughness=0.62)
        m_box_trim = make_solid_mat('BoxTrim', '242930', roughness=0.68)
        m_reflect = make_solid_mat('ReflectStrip', 'E6ECEF', roughness=0.28, glow=0.20)
        m_shoe = make_solid_mat('Shoes', '262A30', roughness=0.58)
    else:
        m_body = make_solid_mat('ScooterPaint', '8DB0C4', metallic=0.22, roughness=0.38)
        m_top = make_fabric_mat('TopCloth', '2F6673', roughness=0.78, neutral_tint=True)
        m_pants = make_fabric_mat('PantsCloth', '343D48', roughness=0.82)
        m_helmet = make_solid_mat('HelmetShell', 'E3E8EE', roughness=0.30)
        m_shoe = make_solid_mat('Shoes', 'E2E4E8', roughness=0.62)

    root = link(scene, root_name)
    r_wheel = 0.25 if is_delivery else 0.23
    w_wheel = 0.11 if is_delivery else 0.09
    front_y = -0.64 if is_delivery else -0.58
    rear_y = 0.62 if is_delivery else 0.56

    wheel_f = link(scene, 'Wheel.F', pos=(0.0, front_y, r_wheel), parent=root)
    wheel_r = link(scene, 'Wheel.R', pos=(0.0, rear_y, r_wheel), parent=root)
    build_wheel(scene, 'FrontWheel', r_wheel, w_wheel, m_tire, m_rim, wheel_f)
    build_wheel(scene, 'RearWheel', r_wheel, w_wheel, m_tire, m_rim, wheel_r)

    # 车身底板 + 前围挡风护板 + 后座壳体
    box(scene, 'Deck', (0, -0.02, 0.26), (0.36 if is_delivery else 0.30, 0.72, 0.11), m_body, root, bevel=0.03, smooth=True)
    box(scene, 'DeckMat', (0, -0.02, 0.32), (0.30 if is_delivery else 0.25, 0.62, 0.018), m_frame, root, bevel=0.006)

    # 前围流线面板与前叉
    loft(scene, 'FrontShield', [
        ((0, -0.44, 0.28), 0.18 if is_delivery else 0.14, 0.12),
        ((0, -0.52, 0.58), 0.20 if is_delivery else 0.15, 0.15),
        ((0, -0.44, 0.90), 0.17 if is_delivery else 0.13, 0.12),
    ], m_body, root, segs=12)
    for sx in (-1, 1):
        tube_chain(scene, f'Fork_{sx}', [
            ((sx * 0.085, front_y, r_wheel), 0.022, 0.022),
            ((sx * 0.075, -0.44, 0.88), 0.024, 0.024),
        ], m_frame, root, segs=8)
    # 车把 + 仪表 + 镜子
    tube_chain(scene, 'Handlebar', [
        ((-0.30, -0.36, 0.98), 0.016, 0.016),
        ((-0.14, -0.41, 0.98), 0.016, 0.016),
        ((0.0, -0.42, 0.96), 0.020, 0.020),
        ((0.14, -0.41, 0.98), 0.016, 0.016),
        ((0.30, -0.36, 0.98), 0.016, 0.016),
    ], m_frame, root, segs=8)
    box(scene, 'DashPod', (0, -0.44, 1.00), (0.14, 0.09, 0.06), m_frame, root, bevel=0.015, smooth=True)
    box(scene, 'Headlamp', (0, -0.60 if is_delivery else -0.56, 0.78), (0.14, 0.05, 0.07), m_headlight, root, bevel=0.012)

    # 后壳体 + 坐垫 + 尾灯
    loft(scene, 'RearBody', [
        ((0, 0.18, 0.36), 0.18, 0.22),
        ((0, 0.36, 0.56), 0.19, 0.30),
        ((0, 0.52, 0.66), 0.16, 0.22),
    ], m_body, root, segs=12)
    box(scene, 'Seat', (0, 0.28, 0.72), (0.28, 0.44, 0.11), m_seat, root, bevel=0.038, smooth=True)
    box(scene, 'Taillamp', (0, 0.72, 0.64), (0.15, 0.04, 0.06), m_taillight, root, bevel=0.008)

    if is_delivery:
        # 后金属货架 + 标志性亮黄外卖保温箱（带黑色包边与反光条）
        box(scene, 'RearRack', (0, 0.66, 0.70), (0.38, 0.40, 0.04), m_frame, root, bevel=0.008)
        box(scene, 'CargoBox', (0, 0.68, 0.95), (0.44, 0.42, 0.44), m_box, root, bevel=0.032, smooth=True)
        box(scene, 'CargoLidRim', (0, 0.68, 1.13), (0.455, 0.435, 0.038), m_box_trim, root, bevel=0.008)
        box(scene, 'CargoReflect', (0, 0.895, 0.94), (0.34, 0.012, 0.045), m_reflect, root)
        for sx in (-1, 1):
            box(scene, f'CargoSideRef_{sx}', (sx * 0.224, 0.68, 0.94), (0.012, 0.32, 0.045), m_reflect, root)
    else:
        # 市民买菜电瓶车前车篮 + 简易后靠背架
        box(scene, 'BasketBase', (0, -0.62, 0.64), (0.28, 0.24, 0.025), m_frame, root)
        for bx in (-0.135, 0.135):
            box(scene, f'BaskWallX_{bx:.2f}', (bx, -0.62, 0.75), (0.015, 0.24, 0.22), m_frame, root)
        for by in (-0.735, -0.505):
            box(scene, f'BaskWallY_{by:.2f}', (0, by, 0.75), (0.28, 0.015, 0.22), m_frame, root)
        box(scene, 'BackPad', (0, 0.66, 0.72), (0.24, 0.22, 0.06), m_seat, root, bevel=0.02)

    # === 坐姿骑手（真实七头身比例 + PBR 面部 + 安全头盔 + 握把双臂 + 踏板双腿） ===
    # 骨盆与前倾躯干
    loft(scene, 'RiderTorso', [
        ((0, 0.24, 0.76), 0.145, 0.105),
        ((0, 0.19, 0.94), 0.138, 0.098),
        ((0, 0.12, 1.12), 0.162, 0.108),
        ((0, 0.08, 1.26), 0.156, 0.096),
        ((0, 0.06, 1.33), 0.064, 0.056),
    ], m_top, root, segs=14)
    # 头部 + 颈 + 骑手半盔 + 面镜
    hc = Vector((0.0, 0.03, 1.47))
    build_head_mesh(scene, 'RiderHead', hc, (0.076, 0.086, 0.102), m_face, root)
    loft(scene, 'RiderNeck', [((0, 0.06, 1.31), 0.050, 0.046), ((0, 0.04, 1.40), 0.044, 0.042)], m_skin, root, segs=10)
    hemi_dome(scene, 'RiderHelmet', hc + Vector((0, 0.010, 0.020)), (0.102, 0.114, 0.106), m_helmet, root, z_cut=-0.06)
    hemi_dome(scene, 'RiderVisor', hc + Vector((0, -0.044, 0.012)), (0.095, 0.072, 0.056), m_visor, root, z_cut=-0.25)
    if not is_delivery:
        # 女性骑手后脑马尾露出头盔下缘
        tube_chain(scene, 'RiderPonytail', [
            ((0, 0.12, 1.42), 0.024, 0.022),
            ((0, 0.16, 1.28), 0.018, 0.018),
        ], m_hair, root, segs=8)

    # 双臂伸向车把握持
    for sx in (-1, 1):
        tube_chain(scene, f'RiderArm_{sx}', [
            ((sx * 0.17, 0.08, 1.25), 0.048, 0.046),
            ((sx * 0.24, -0.10, 1.09), 0.040, 0.038),
            ((sx * 0.27, -0.35, 0.98), 0.032, 0.030),
        ], m_top, root, segs=10)
        sphere(scene, f'RiderHand_{sx}', (sx * 0.28, -0.36, 0.98), (0.032, 0.036, 0.028), m_skin, root, u=8, v=6)

        # 双腿自然屈膝踩在平踏板上
        tube_chain(scene, f'RiderLeg_{sx}', [
            ((sx * 0.10, 0.22, 0.77), 0.068, 0.066),
            ((sx * 0.13, -0.06, 0.64), 0.055, 0.054),
            ((sx * 0.12, -0.12, 0.36), 0.045, 0.044),
        ], m_pants, root, segs=10)
        box(scene, f'RiderShoe_{sx}', (sx * 0.12, -0.17, 0.35), (0.085, 0.21, 0.065), m_shoe, root, bevel=0.016, smooth=True)

    return export_verify_and_publish(
        asset_id, file_stem, root, [root, wheel_f, wheel_r],
        cam_dir=(-1.8, -2.2, 0.55), lens=48,
    )


def main():
    results = [
        build_standing_role('gz-npc-traffic-police', 'npc-traffic-police', 'NpcTrafficPolice', 'police'),
        build_standing_role('gz-npc-guard', 'npc-guard', 'NpcGuard', 'guard'),
        build_standing_role('gz-npc-shop-clerk', 'npc-shop-clerk', 'NpcShopClerk', 'clerk'),
        build_rider_on_ebike('gz-npc-ebike-rider', 'npc-ebike-rider', 'NpcEbikeRider', is_delivery=False),
        build_rider_on_ebike('gz-npc-rider-delivery', 'npc-rider-delivery', 'NpcRiderDelivery', is_delivery=True),
    ]
    summary_path = REPO / '.data/art/_batch1b_summary.json'
    summary_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 1B COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
