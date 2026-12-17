'''第三批（下）：商铺门面变体、花城/广州塔广场景观、共享单车阵列、微巷限宽门、市政小品与交警巡逻车（Blender 后台运行）。

生成并发布 8 款高辨识广州街景与载具精模：
1. gz-shop-modern        （现代玻璃落地窗茶饮/轻食门面，含 SignFace 与 RackAnchor）
2. gz-shop-roast         （广式明档烧腊/牛杂/糖水门面，含 SignFace 与 RackAnchor）
3. gz-prop-plaza-fountain（花城广场/广州塔广场多层圆形石材喷泉水景池 + 夜景水下环灯）
4. gz-prop-plaza-bench   （防腐木条石材休闲长椅 + 庭院草坪矮灯）
5. gz-prop-shared-bikes  （地铁口/商圈成排 4 辆黄/蓝/青共享单车阵列 + 白色停放框）
6. gz-prop-alley-gate    （D 级微巷黄黑反光限宽立柱 + 红圈禁行立牌）
7. gz-prop-utility-box   （路边浅米灰市政配电变电箱 + 亮红室外消防栓）
8. gz-npc-car-police     （广州白底深藏蓝双拼交警执勤巡逻轿车 + 红蓝爆闪警灯）
'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gz_facilities_batch2 import add_cylinder, add_torus_tire, export_with_named_nodes, make_sign_plane
from gz_landmarks_batch2 import add_box, add_strut, export_publish, finish_bm, link, mat
from pbr_textures import create_shop_interior_material, create_stone_block_material, create_village_tile_material

if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def build_shop_modern():
    """现代极简落地窗茶饮/轻食门面（兼容 gz-shop-front 的 SignFace 与 RackAnchor 挂点）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_wall = mat('ShopModWall', 'EAE6DF', roughness=0.72)
    m_wood = mat('ShopModWood', 'B89166', roughness=0.58)
    m_frame = mat('ShopModFrame', '232830', metallic=0.45, roughness=0.38)
    m_glass = mat('ShopModGlass', '28424D', metallic=0.15, roughness=0.12, alpha=0.55)
    m_inner = create_shop_interior_material('ShopModInterior', seed=801)
    m_sign = mat('ShopModSignBlank', '1E5059', roughness=0.36)
    m_glow = mat('ShopModWarmLed', 'FFF0CE', roughness=0.22, glow=1.6)

    root = link(scene, 'GzShopModern')
    rack_anchor = link(scene, 'RackAnchor', pos=(1.22, -0.36, 0.0), parent=root)

    # 门面墙体与木色内凹框
    add_box(scene, 'FacadeWall', (0, 1.05, 1.90), (4.06, 2.05, 3.80), m_wall, root)
    add_box(scene, 'WoodTrimL', (-1.92, 0.02, 1.50), (0.20, 0.24, 3.00), m_wood, root)
    add_box(scene, 'WoodTrimR', (1.92, 0.02, 1.50), (0.20, 0.24, 3.00), m_wood, root)
    add_box(scene, 'WoodHeader', (0, 0.02, 2.95), (4.04, 0.26, 0.18), m_wood, root)

    # 现代大面积黑框落地窗 + 室内暖光吧台
    add_box(scene, 'InteriorBack', (0, 0.35, 1.48), (3.55, 0.12, 2.75), m_inner, root, uv_scale=0.32)
    add_box(scene, 'BarCounter', (-0.45, 0.18, 0.54), (2.25, 0.45, 0.96), m_wood, root)
    add_box(scene, 'WindowGlass', (0, -0.02, 1.48), (3.56, 0.04, 2.75), m_glass, root)
    for mx in (-1.78, -0.58, 0.62, 1.78):
        add_box(scene, f'Mullion_{mx:.2f}', (mx, -0.04, 1.48), (0.06, 0.09, 2.78), m_frame, root)
    add_box(scene, 'DoorHandle', (0.72, -0.08, 1.15), (0.04, 0.06, 0.55), m_wood, root)

    # 门头平整灯箱 + 独立 SignFace + 檐下暖光灯带
    add_box(scene, 'SignBox', (0, -0.08, 3.42), (3.96, 0.28, 0.76), m_frame, root, bevel=0.03)
    make_sign_plane(scene, 'SignFace', (0, -0.23, 3.42), 3.76, 0.64, m_sign, root)
    add_box(scene, 'UnderLed', (0, -0.14, 3.00), (3.70, 0.06, 0.04), m_glow, root)

    return export_with_named_nodes('gz-shop-modern', 'shop-modern', root, ['SignFace', 'RackAnchor'], cam_offset=(2.8, -5.2, 2.1))


def build_shop_roast():
    """广式明档烧腊/牛杂/糖水门面（怀旧广式瓷砖+不锈钢明档窗口+朱红灯箱）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_tile = create_village_tile_material('ShopRoastTile', base_rgb=(0.90, 0.85, 0.72), grout_rgb=(0.48, 0.44, 0.36), seed=811)
    m_green = mat('ShopRoastGreen', '265848', roughness=0.54)
    m_steel = mat('ShopRoastSteel', 'CBD2D8', metallic=0.78, roughness=0.28)
    m_inner = create_shop_interior_material('ShopRoastInterior', seed=812)
    m_awning = mat('AwningFabric', '9C362C', roughness=0.76)
    m_sign = mat('ShopRoastSign', 'A63326', roughness=0.38)
    m_warm = mat('RoastShowcaseGlow', 'FFD89C', roughness=0.20, glow=1.8)

    root = link(scene, 'GzShopRoast')
    rack_anchor = link(scene, 'RackAnchor', pos=(1.32, -0.40, 0.0), parent=root)

    add_box(scene, 'MainWall', (0, 1.05, 1.90), (4.06, 2.05, 3.80), m_tile, root, uv_scale=0.38)
    add_box(scene, 'LowerSkirt', (0, 0.02, 0.52), (4.08, 0.14, 1.04), m_green, root)

    # 左侧折叠门 + 右侧明档玻璃烧腊柜台
    add_box(scene, 'DoorRecess', (-1.05, 0.12, 1.40), (1.55, 0.18, 2.65), m_inner, root, uv_scale=0.32)
    add_box(scene, 'MingdangFrame', (0.85, 0.04, 1.72), (1.85, 0.28, 1.65), m_steel, root)
    add_box(scene, 'MingdangBack', (0.85, 0.22, 1.72), (1.68, 0.10, 1.48), m_inner, root, uv_scale=0.32)
    add_box(scene, 'MingdangCounter', (0.85, -0.18, 0.96), (1.92, 0.56, 0.08), m_steel, root, bevel=0.015)
    add_box(scene, 'ShowcaseLamp', (0.85, -0.04, 2.42), (1.55, 0.08, 0.05), m_warm, root)

    # 复古朱红灯箱 + 深红斜檐雨棚
    add_box(scene, 'SignBox', (0, -0.06, 3.45), (4.02, 0.28, 0.80), m_green, root, bevel=0.04)
    make_sign_plane(scene, 'SignFace', (0, -0.21, 3.45), 3.82, 0.66, m_sign, root)
    add_box(scene, 'Awning', (0, -0.58, 2.86), (4.04, 1.35, 0.09), m_awning, root, bevel=0.02, rot=(radians(15), 0, 0))

    return export_with_named_nodes('gz-shop-roast', 'shop-roast', root, ['SignFace', 'RackAnchor'], cam_offset=(2.8, -5.2, 2.1))


def build_plaza_fountain():
    """花城广场 / 广州塔广场多层圆形花岗岩石材喷泉水景池。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_stone = create_stone_block_material('FountainGranite', base_rgb=(0.76, 0.75, 0.72), seed=821)
    m_water = mat('FountainWater', '4CA6BA', metallic=0.15, roughness=0.08, alpha=0.82)
    m_spray = mat('FountainSpray', 'E6F7FF', roughness=0.18, alpha=0.68, glow=0.35)
    m_ring_glow = mat('FountainNightGlow', '8CF2E8', roughness=0.20, glow=2.0)

    root = link(scene, 'GzPlazaFountain')
    # 外圈石材池沿（半径 5.0m）
    add_cylinder(scene, 'OuterBasinWall', (0, 0, 0.34), 5.0, 0.68, m_stone, root, segs=24)
    add_cylinder(scene, 'WaterSurface', (0, 0, 0.56), 4.45, 0.14, m_water, root, segs=24)
    # 中心两级石材喷泉台与水下夜景灯环
    add_cylinder(scene, 'Tier1Stone', (0, 0, 0.85), 2.15, 0.65, m_stone, root, segs=18)
    add_cylinder(scene, 'Tier2Stone', (0, 0, 1.45), 1.05, 0.60, m_stone, root, segs=16)
    add_torus_tire(scene, 'GlowRingOuter', (0, 0, 0.64), 3.3, 0.07, m_ring_glow, root)
    add_torus_tire(scene, 'GlowRingInner', (0, 0, 1.22), 1.55, 0.06, m_ring_glow, root)

    # 舒展透明喷水主柱与外圈 8 道弧形水柱
    add_cylinder(scene, 'CenterJet', (0, 0, 2.75), 0.24, 2.25, m_spray, root, segs=12)
    bm_j = bmesh.new()
    for k in range(8):
        a = k / 8 * tau
        p0 = Vector((cos(a) * 1.45, sin(a) * 1.45, 1.15))
        p1 = Vector((cos(a) * 2.35, sin(a) * 2.35, 2.15))
        p2 = Vector((cos(a) * 3.45, sin(a) * 3.45, 0.68))
        add_strut(bm_j, p0, p1, 0.065, segs=6)
        add_strut(bm_j, p1, p2, 0.055, segs=6)
    finish_bm(scene, 'SideJets', bm_j, m_spray, root, smooth=True)

    return export_publish('gz-prop-plaza-fountain', 'plaza-fountain', root, cam_offset=(8.5, -10.5, 5.5), lens=42)


def build_plaza_bench():
    """岭南广场防腐木条石材休闲长椅 + 庭院草坪矮灯。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_wood = mat('BenchTeakWood', '8F603E', roughness=0.66)
    m_stone = mat('BenchStoneLeg', '6F757C', roughness=0.80)
    m_lamp_body = mat('BollardLampDark', '2F3640', metallic=0.52, roughness=0.38)
    m_lamp_glow = mat('BollardLampGlow', 'FFE7B3', roughness=0.18, glow=2.2)

    root = link(scene, 'GzPlazaBench')
    # 防腐木条座面（4 条拼板）+ 石材墩脚
    for sy in (-0.18, -0.06, 0.06, 0.18):
        add_box(scene, f'Slat_{sy:.2f}', (0.20, sy, 0.46), (2.15, 0.095, 0.055), m_wood, root, bevel=0.01)
    for sx in (-0.65, 1.05):
        add_box(scene, f'StoneFoot_{sx:.2f}', (sx, 0, 0.22), (0.24, 0.50, 0.44), m_stone, root, bevel=0.02)

    # 左侧庭院草坪景观矮灯
    add_cylinder(scene, 'LampPost', (-1.35, 0, 0.45), 0.085, 0.90, m_lamp_body, root, segs=12)
    add_cylinder(scene, 'LampGlow', (-1.35, 0, 0.98), 0.082, 0.22, m_lamp_glow, root, segs=12)
    add_cylinder(scene, 'LampCap', (-1.35, 0, 1.13), 0.105, 0.08, m_lamp_body, root, segs=12)

    return export_publish('gz-prop-plaza-bench', 'plaza-bench', root, cam_offset=(2.4, -3.4, 1.3), lens=46)


def build_shared_bikes():
    """广州地铁口/商圈成排 4 辆共享单车停放阵列（黄/黄/蓝/青，含停放白框）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_tire = mat('BikeTire', '1E2126', roughness=0.84)
    m_seat = mat('BikeSeatDark', '242830', roughness=0.70)
    m_line = mat('BikeParkLine', 'ECEFF2', roughness=0.80)
    colors = [
        mat('BikeYellow', 'F0B429', metallic=0.22, roughness=0.38),
        mat('BikeYellow2', 'E8A922', metallic=0.22, roughness=0.38),
        mat('BikeBlue', '2E86DE', metallic=0.22, roughness=0.38),
        mat('BikeCyan', '1DB9A0', metallic=0.22, roughness=0.38),
    ]

    root = link(scene, 'GzSharedBikesRow')
    # 地面白色矩形停放线框
    add_box(scene, 'LineF', (0, -0.95, 0.01), (3.1, 0.07, 0.015), m_line, root)
    add_box(scene, 'LineB', (0, 0.95, 0.01), (3.1, 0.07, 0.015), m_line, root)
    add_box(scene, 'LineL', (-1.52, 0, 0.01), (0.07, 1.95, 0.015), m_line, root)
    add_box(scene, 'LineR', (1.52, 0, 0.01), (0.07, 1.95, 0.015), m_line, root)

    xs = [-1.10, -0.36, 0.36, 1.10]
    yaws = [radians(4), radians(-3), radians(5), radians(-2)]
    for idx, (bx, byaw, m_fr) in enumerate(zip(xs, yaws, colors)):
        # 前后轮胎
        add_torus_tire(scene, f'WheelF_{idx}', (bx, -0.52, 0.31), 0.28, 0.032, m_tire, root, rot=(0, pi / 2, byaw))
        add_torus_tire(scene, f'WheelR_{idx}', (bx, 0.52, 0.31), 0.28, 0.032, m_tire, root, rot=(0, pi / 2, byaw))
        # 简洁三角车架与车把
        bm = bmesh.new()
        add_strut(bm, (bx, -0.52, 0.31), (bx, -0.36, 0.94), 0.022, segs=6)
        add_strut(bm, (bx, -0.40, 0.72), (bx, 0.18, 0.72), 0.024, segs=6)
        add_strut(bm, (bx, -0.42, 0.62), (bx, 0.08, 0.34), 0.024, segs=6)
        add_strut(bm, (bx, 0.08, 0.34), (bx, 0.22, 0.84), 0.022, segs=6)
        add_strut(bm, (bx, 0.08, 0.34), (bx, 0.52, 0.31), 0.018, segs=6)
        add_strut(bm, (bx, 0.20, 0.74), (bx, 0.52, 0.31), 0.018, segs=6)
        add_strut(bm, (bx - 0.24, -0.34, 0.95), (bx + 0.24, -0.34, 0.95), 0.016, segs=6)
        finish_bm(scene, f'Frame_{idx}', bm, m_fr, root, smooth=True)
        # 车座与前车篮
        add_box(scene, f'Seat_{idx}', (bx, 0.24, 0.86), (0.16, 0.25, 0.06), m_seat, root, bevel=0.02)
        add_box(scene, f'Basket_{idx}', (bx, -0.52, 0.78), (0.28, 0.22, 0.20), m_seat, root, bevel=0.015)

    return export_publish('gz-prop-shared-bikes', 'shared-bikes', root, cam_offset=(2.6, -3.8, 1.8), lens=44)


def build_alley_gate():
    """城中村 D 级微巷限宽石墩（黑黄斜纹立柱 ×2 + 禁行标牌立杆）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_yel = mat('AlleyBollardYellow', 'F0B828', roughness=0.40)
    m_blk = mat('AlleyBollardBlack', '22262C', roughness=0.52)
    m_pole = mat('AlleySignPole', 'C4CCD4', metallic=0.72, roughness=0.34)
    m_red = mat('AlleyNoEntryRed', 'D4352C', roughness=0.36)
    m_white = mat('AlleySignWhite', 'F4F6F8', roughness=0.40)

    root = link(scene, 'GzAlleyLimitGate')
    # 两根居中对称的黑黄防撞限宽立柱（间隔 2.4m，容电动车穿行、阻挡小汽车）
    for sx in (-1.2, 1.2):
        add_cylinder(scene, f'Flange_{sx:.1f}', (sx, 0, 0.03), 0.20, 0.06, m_blk, root, segs=12)
        add_cylinder(scene, f'PostBase_{sx:.1f}', (sx, 0, 0.28), 0.11, 0.44, m_yel, root, segs=12)
        add_cylinder(scene, f'PostBand1_{sx:.1f}', (sx, 0, 0.56), 0.114, 0.14, m_blk, root, segs=12)
        add_cylinder(scene, f'PostMid_{sx:.1f}', (sx, 0, 0.70), 0.11, 0.14, m_yel, root, segs=12)
        add_cylinder(scene, f'PostBand2_{sx:.1f}', (sx, 0, 0.84), 0.114, 0.14, m_blk, root, segs=12)
        add_cylinder(scene, f'PostTop_{sx:.1f}', (sx, 0, 0.94), 0.11, 0.08, m_yel, root, segs=12)

    # 右侧镀锌立杆 + 圆形红白禁行标牌
    add_cylinder(scene, 'SignPole', (2.35, 0, 1.35), 0.045, 2.70, m_pole, root, segs=10)
    add_cylinder(scene, 'SignOuterRed', (2.35, -0.05, 2.42), 0.36, 0.04, m_red, root, segs=18, rot=(pi / 2, 0, 0))
    add_cylinder(scene, 'SignInnerWhite', (2.35, -0.075, 2.42), 0.25, 0.02, m_white, root, segs=18, rot=(pi / 2, 0, 0))
    add_box(scene, 'SignSlash', (2.35, -0.09, 2.42), (0.48, 0.02, 0.08), m_red, root, rot=(0, radians(45), 0))

    return export_publish('gz-prop-alley-gate', 'alley-gate', root, cam_offset=(2.8, -4.8, 1.8), lens=44)


def build_utility_box():
    """路边浅米灰市政配电变电箱 + 亮红室外消防栓组合。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_box = mat('UtilityBoxPaint', 'D2D4CE', roughness=0.58)
    m_base = mat('UtilityConcrete', '7E8285', roughness=0.84)
    m_vent = mat('UtilityVentDark', '40464D', roughness=0.65)
    m_hydrant = mat('HydrantRed', 'C92E28', metallic=0.25, roughness=0.36)
    m_cap = mat('HydrantSilver', 'CFD6DC', metallic=0.72, roughness=0.30)

    root = link(scene, 'GzUtilityBoxHydrant')
    # 市政配电箱
    add_box(scene, 'BoxPlinth', (-0.25, 0, 0.14), (1.36, 0.82, 0.28), m_base, root, bevel=0.02)
    add_box(scene, 'BoxCabinet', (-0.25, 0, 0.92), (1.24, 0.72, 1.32), m_box, root, bevel=0.025)
    add_box(scene, 'BoxRoof', (-0.25, 0, 1.62), (1.36, 0.84, 0.10), m_box, root, bevel=0.02)
    add_box(scene, 'DoorSeam', (-0.25, -0.365, 0.92), (0.025, 0.015, 1.18), m_vent, root)
    for vz in (0.58, 0.68, 0.78):
        add_box(scene, f'VentL_{vz:.2f}', (-0.56, -0.365, vz), (0.36, 0.02, 0.04), m_vent, root)
        add_box(scene, f'VentR_{vz:.2f}', (0.06, -0.365, vz), (0.36, 0.02, 0.04), m_vent, root)

    # 亮红铸铁室外消防栓
    hx = 0.88
    add_cylinder(scene, 'HydrantBase', (hx, 0, 0.08), 0.16, 0.16, m_hydrant, root, segs=12)
    add_cylinder(scene, 'HydrantBody', (hx, 0, 0.44), 0.11, 0.62, m_hydrant, root, segs=12)
    add_cylinder(scene, 'HydrantDome', (hx, 0, 0.78), 0.125, 0.12, m_hydrant, root, segs=12)
    add_cylinder(scene, 'HydrantNut', (hx, 0, 0.88), 0.04, 0.09, m_cap, root, segs=6)
    add_cylinder(scene, 'NozzleSide', (hx, 0, 0.56), 0.055, 0.34, m_hydrant, root, segs=10, rot=(0, pi / 2, 0))
    add_cylinder(scene, 'NozzleFront', (hx, -0.14, 0.54), 0.06, 0.12, m_cap, root, segs=10, rot=(pi / 2, 0, 0))

    return export_publish('gz-prop-utility-box', 'utility-box', root, cam_offset=(2.2, -3.2, 1.3), lens=46)


def build_police_car():
    """广州交警执勤巡逻轿车（白底深藏蓝双拼涂装 + 金细腰线 + 红蓝爆闪警灯）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_white = mat('PoliceWhite', 'EEF2F6', metallic=0.18, roughness=0.30)
    m_navy = mat('PoliceNavy', '142A4E', metallic=0.22, roughness=0.32)
    m_gold = mat('PoliceGoldTrim', 'E2B642', metallic=0.55, roughness=0.32)
    m_glass = mat('CarGlass', '1A2430', metallic=0.20, roughness=0.12)
    m_tire = mat('CarTire', '1D2026', roughness=0.84)
    m_rim = mat('CarRim', 'C4CCD4', metallic=0.75, roughness=0.28)
    m_head = mat('Headlight', 'FFF7DC', roughness=0.16, glow=1.6)
    m_tail = mat('Taillight', 'E62D27', roughness=0.20, glow=1.2)
    m_bar_r = mat('PoliceBeaconRed', 'FF2E2E', roughness=0.18, glow=2.8)
    m_bar_b = mat('PoliceBeaconBlue', '2584FF', roughness=0.18, glow=2.8)

    root = link(scene, 'GuangzhouPoliceCar')
    # 下半车身深藏蓝 + 中段洁白车身 + 流线车厢
    add_box(scene, 'LowerBody', (0, 0, 0.56), (1.92, 4.64, 0.52), m_navy, root, bevel=0.14)
    add_box(scene, 'GoldBelt', (0, 0, 0.80), (1.94, 4.56, 0.06), m_gold, root)
    add_box(scene, 'MidBody', (0, 0.05, 0.94), (1.88, 4.46, 0.30), m_white, root, bevel=0.12)
    add_box(scene, 'HoodNavy', (0, -1.42, 0.98), (1.58, 1.48, 0.14), m_navy, root, bevel=0.06, rot=(radians(5), 0, 0))
    add_box(scene, 'Cabin', (0, 0.24, 1.32), (1.62, 2.26, 0.56), m_white, root, bevel=0.18)
    add_box(scene, 'GlassWrap', (0, 0.24, 1.30), (1.65, 2.02, 0.42), m_glass, root, bevel=0.10)

    # 车顶红蓝长条爆闪警灯
    add_box(scene, 'LightBarBase', (0, 0.12, 1.63), (1.16, 0.24, 0.06), m_navy, root)
    add_box(scene, 'LightBarRed', (-0.34, 0.12, 1.70), (0.46, 0.22, 0.11), m_bar_r, root, bevel=0.03)
    add_box(scene, 'LightBarWhite', (0.0, 0.12, 1.70), (0.22, 0.22, 0.11), m_white, root, bevel=0.02)
    add_box(scene, 'LightBarBlue', (0.34, 0.12, 1.70), (0.46, 0.22, 0.11), m_bar_b, root, bevel=0.03)

    # 前大灯与尾灯
    for sx in (-0.68, 0.68):
        add_box(scene, f'Head_{sx:.2f}', (sx, -2.30, 0.76), (0.42, 0.08, 0.16), m_head, root, bevel=0.02)
        add_box(scene, f'Tail_{sx:.2f}', (sx, 2.30, 0.80), (0.44, 0.08, 0.16), m_tail, root, bevel=0.02)

    # 四只独立圆润轮胎与轮毂
    for sx in (-0.88, 0.88):
        for sy in (-1.42, 1.42):
            add_torus_tire(scene, f'Tire_{sx:.1f}_{sy:.1f}', (sx, sy, 0.34), 0.25, 0.095, m_tire, root, rot=(0, pi / 2, 0))
            add_cylinder(scene, f'Rim_{sx:.1f}_{sy:.1f}', (sx, sy, 0.34), 0.19, 0.16, m_rim, root, segs=14, rot=(0, pi / 2, 0))

    return export_publish('gz-npc-car-police', 'npc-car-police', root, cam_offset=(-3.8, -5.2, 1.9), lens=44)


def main():
    results = [
        build_shop_modern(),
        build_shop_roast(),
        build_plaza_fountain(),
        build_plaza_bench(),
        build_shared_bikes(),
        build_alley_gate(),
        build_utility_box(),
        build_police_car(),
    ]
    (REPO / '.data/art/_batch3b_summary.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 3B COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
