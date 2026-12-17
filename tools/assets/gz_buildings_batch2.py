'''第三批（上）：广州四大片区 B 款建筑母版变体 + 琶洲国际会展中心展馆（Blender 后台运行）。

彻底消除全城每片区只有 1 栋楼反复复制的视觉单调，复用 pbr_textures.py 高精 PBR 纹理：
1. gz-bldg-cbd-b      （珠江新城 CBD 弧角横条铝板玻璃办公楼 B，~24×24×66m）
2. gz-bldg-village-b  （石牌东浅蓝灰条砖窄面握手楼 B + 蓝卷帘门 + 绿铁皮棚，~12×12×18.5m）
3. gz-bldg-qilou-b    （老西关青砖米黄镬耳山花骑楼 B + 彩玻满洲窗，~13×12×16m）
4. gz-bldg-haizhu-b   （海珠红褐陶土条砖 90 年代步梯楼 B + 浅绿阳台铁栏，~16.5×13×20m）
5. gz-bldg-pazhou-expo（琶洲国际会展中心波浪钢构大跨度展馆，~88×54×24m，坐落于 s6）
'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gz_landmarks_batch2 import add_box, add_strut, export_publish, finish_bm, link, mat
from pbr_textures import (
    create_cbd_curtain_material,
    create_cbd_lobby_material,
    create_concrete_material,
    create_lingnan_plaster_material,
    create_manchu_glass_material,
    create_qilou_door_material,
    create_shop_interior_material,
    create_stone_block_material,
    create_village_tile_material,
    create_window_curtain_material,
)

if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def build_cbd_b():
    """CBD 弧角横条铝板玻璃办公楼 B（与 gz-bldg-cbd 尺寸一致，风格互补）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_glass = create_cbd_curtain_material('CbdB_Glass', seed=701)
    m_lobby = create_cbd_lobby_material('CbdB_Lobby', seed=702)
    m_alu = mat('CbdB_SilverBand', 'D8DFE6', metallic=0.58, roughness=0.34)
    m_dark = mat('CbdB_DarkTrim', '2A3442', metallic=0.45, roughness=0.44)
    m_crown = mat('CbdB_CrownGlow', 'D6ECFF', roughness=0.22, glow=1.1)

    root = link(scene, 'GzBldgCbdB')
    # 底层双层挑高深灰金属框架+通透玻璃裙楼
    add_box(scene, 'PodiumCore', (0, 0, 5.2), (24.0, 24.0, 10.4), m_lobby, root, bevel=0.35, uv_scale=0.12)
    add_box(scene, 'PodiumRoof', (0, 0, 10.6), (25.2, 25.2, 0.7), m_dark, root, bevel=0.12)
    add_box(scene, 'EntryCanopy', (0, -13.6, 5.4), (12.0, 3.6, 0.36), m_alu, root, bevel=0.06)

    # 主塔（四角大圆角倒角 + 标志性银白横向楼层腰带，与 A 款竖肋石材楼形成鲜明对比）
    add_box(scene, 'TowerGlass', (0, 0, 36.5), (21.6, 21.6, 52.0), m_glass, root, bevel=2.8, uv_scale=0.08)
    for k in range(13):
        z = 13.0 + k * 4.0
        add_box(scene, f'HorizBand_{k}', (0, 0, z), (22.3, 22.3, 0.62), m_alu, root, bevel=2.9)

    # 顶层流线弧形飘檐与机电核
    add_box(scene, 'MechCore', (0, 0, 64.6), (14.5, 14.5, 4.4), m_dark, root, bevel=0.8)
    add_box(scene, 'CrownRim', (0, 0, 62.9), (23.2, 23.2, 0.75), m_alu, root, bevel=3.0)
    add_box(scene, 'CrownGlow', (0, 0, 63.4), (22.4, 22.4, 0.30), m_crown, root, bevel=2.8)

    return export_publish('gz-bldg-cbd-b', 'gz-bldg-cbd-b', root, cam_offset=(48, -72, 28), lens=40)


def build_village_b():
    """石牌东浅蓝灰条砖窄面握手楼 B（与骨白 A 款混排，打破城中村同质化）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_tile = create_village_tile_material('VilB_BlueTile', base_rgb=(0.74, 0.78, 0.81), grout_rgb=(0.38, 0.41, 0.44), seed=711)
    m_base = create_concrete_material('VilB_Plinth', base_rgb=(0.52, 0.54, 0.55), seed=712)
    m_win = create_window_curtain_material('VilB_Win', warm=True, seed=713)
    m_shop = create_shop_interior_material('VilB_Shop', seed=714)
    m_shutter = mat('VilB_BlueShutter', '3B668C', metallic=0.35, roughness=0.52)
    m_steel = mat('VilB_SteelCage', 'B8C0C8', metallic=0.72, roughness=0.36)
    m_roof = mat('VilB_GreenTin', '2E6E58', metallic=0.32, roughness=0.50)
    m_ac = mat('VilB_AC', 'DCDAD2', roughness=0.60)
    m_sign = mat('VilB_Sign', '1E5B88', roughness=0.45)

    root = link(scene, 'GzBldgVillageB')
    # 主体 6 层（11.6 × 11.4 × 17.6m）
    add_box(scene, 'MainBody', (0, 0, 9.0), (11.6, 11.4, 17.2), m_tile, root, uv_scale=0.32)
    add_box(scene, 'Plinth', (0, 0, 0.45), (11.8, 11.6, 0.90), m_base, root, uv_scale=0.30)

    # 首层：右侧蓝卷帘商铺 + 左侧不锈钢单元门
    add_box(scene, 'ShopRecess', (2.1, -5.62, 1.75), (5.4, 0.25, 2.7), m_shop, root, uv_scale=0.3)
    add_box(scene, 'BlueShutterTop', (2.1, -5.75, 2.75), (5.5, 0.14, 0.95), m_shutter, root)
    add_box(scene, 'ShopSign', (2.1, -5.82, 3.55), (5.6, 0.24, 0.72), m_sign, root, bevel=0.04)
    add_box(scene, 'UnitDoor', (-3.2, -5.74, 1.35), (2.1, 0.14, 2.5), m_steel, root)
    add_box(scene, 'UnitCanopy', (-3.2, -6.18, 2.72), (2.6, 0.95, 0.16), m_base, root)

    # 2-6 层铝合金窗 + 防盗网笼 + 空调外机 + 挑出小阳台
    for fl in range(1, 6):
        z = 1.5 + fl * 2.85
        # 左侧小阳台
        add_box(scene, f'BalcFloor_{fl}', (-2.9, -6.05, z - 0.85), (4.2, 0.95, 0.16), m_base, root)
        add_box(scene, f'BalcWall_{fl}', (-2.9, -6.48, z - 0.35), (4.2, 0.14, 0.95), m_tile, root, uv_scale=0.3)
        add_box(scene, f'BalcWin_{fl}', (-2.9, -5.72, z + 0.15), (3.4, 0.12, 1.9), m_win, root, uv_scale=0.4)
        # 右侧外凸不锈钢防盗网窗 + 空调外机
        add_box(scene, f'WinR_{fl}', (2.5, -5.72, z + 0.10), (3.8, 0.12, 1.65), m_win, root, uv_scale=0.4)
        add_box(scene, f'CageTop_{fl}', (2.5, -5.98, z + 0.95), (3.95, 0.56, 0.08), m_steel, root)
        add_box(scene, f'CageBot_{fl}', (2.5, -5.98, z - 0.72), (3.95, 0.56, 0.08), m_steel, root)
        add_box(scene, f'AC_{fl}', (4.85, -5.92, z - 0.45), (0.82, 0.36, 0.62), m_ac, root, bevel=0.02)
        # 侧立面窗
        for sx in (-5.82, 5.82):
            add_box(scene, f'SideWin_{fl}_{sx:.0f}', (sx, -1.6, z + 0.1), (0.12, 2.2, 1.4), m_win, root, uv_scale=0.4)

    # 天台：墨绿波纹铁皮棚 + 不锈钢圆柱水塔 + 楼梯间
    add_box(scene, 'ParapetF', (0, -5.55, 18.0), (11.6, 0.25, 0.9), m_tile, root, uv_scale=0.3)
    add_box(scene, 'ParapetB', (0, 5.55, 18.0), (11.6, 0.25, 0.9), m_tile, root, uv_scale=0.3)
    add_box(scene, 'StairHead', (-3.4, 2.8, 19.0), (3.6, 3.8, 2.8), m_tile, root, uv_scale=0.3)
    add_box(scene, 'GreenRoof', (2.1, -0.8, 19.6), (6.2, 6.8, 0.16), m_roof, root, rot=(radians(7), 0, 0))
    for px in (-0.8, 4.9):
        for py in (-3.8, 2.2):
            add_box(scene, f'RoofPost_{px:.1f}_{py:.1f}', (px, py, 18.55), (0.12, 0.12, 2.1), m_steel, root)
    bm_t = bmesh.new()
    bmesh.ops.create_cone(bm_t, cap_ends=True, cap_tris=False, segments=14, radius1=0.95, radius2=0.95, depth=2.3)
    finish_bm(scene, 'WaterTank', bm_t, m_steel, root, pos=(0.4, 3.4, 18.8), smooth=True)

    return export_publish('gz-bldg-village-b', 'gz-bldg-village-b', root, cam_offset=(18, -28, 11), lens=42)


def build_qilou_b():
    """老西关青砖米黄镬耳山花骑楼 B（与暖赭色 A 款混排，增强岭南老城层次）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_brick = create_stone_block_material('QilouB_GreyBrick', base_rgb=(0.48, 0.51, 0.54), rows=14, cols=7, seed=721)
    m_plaster = create_lingnan_plaster_material('QilouB_CreamPlaster', base_rgb=(0.86, 0.80, 0.68), seed=722)
    m_manchu = create_manchu_glass_material('QilouB_ManchuGlass')
    m_door = create_qilou_door_material('QilouB_WoodDoor', seed=723)
    m_wood = mat('QilouB_DarkWood', '4A3123', roughness=0.68)
    m_iron = mat('QilouB_IronRail', '23282E', metallic=0.60, roughness=0.45)

    root = link(scene, 'GzBldgQilouB')

    # 首层骑楼内退铺面 + 4 根米黄石砌方柱柱廊
    add_box(scene, 'GroundShopBack', (0, 1.5, 2.15), (12.8, 8.6, 4.3), m_brick, root, uv_scale=0.35)
    add_box(scene, 'GroundShopDoors', (0, -2.85, 1.85), (10.6, 0.18, 3.4), m_door, root, uv_scale=0.30)
    for cx in (-5.6, -1.9, 1.9, 5.6):
        add_box(scene, f'ColBase_{cx:.1f}', (cx, -5.2, 0.45), (0.98, 0.98, 0.90), m_brick, root)
        add_box(scene, f'ColShaft_{cx:.1f}', (cx, -5.2, 2.45), (0.76, 0.76, 3.3), m_plaster, root, uv_scale=0.25)
        add_box(scene, f'ColCap_{cx:.1f}', (cx, -5.2, 4.18), (0.98, 0.98, 0.34), m_plaster, root)
    add_box(scene, 'ArcadeBeam', (0, -5.2, 4.55), (13.0, 1.1, 0.55), m_plaster, root)

    # 2-3 层水磨青砖主墙 + 浅米黄灰塑壁柱与彩玻满洲长窗
    add_box(scene, 'UpperBody', (0, 0.1, 9.2), (12.9, 11.4, 9.0), m_brick, root, uv_scale=0.28)
    for px in (-6.1, -2.0, 2.0, 6.1):
        add_box(scene, f'Pilaster_{px:.1f}', (px, -5.65, 9.2), (0.52, 0.24, 9.0), m_plaster, root)
    for flz in (6.8, 11.2):
        add_box(scene, f'BeltCourse_{flz:.1f}', (0, -5.70, flz - 2.05), (13.1, 0.34, 0.38), m_plaster, root)
        for wx in (-4.0, 0.0, 4.0):
            add_box(scene, f'WinFrame_{flz:.1f}_{wx:.0f}', (wx, -5.66, flz), (2.25, 0.20, 2.85), m_plaster, root)
            add_box(scene, f'WinGlass_{flz:.1f}_{wx:.0f}', (wx, -5.72, flz), (1.85, 0.10, 2.45), m_manchu, root, uv_scale=0.5)
    # 2 层中央铸铁挑阳台
    add_box(scene, 'BalcSlab', (0, -6.25, 4.90), (4.6, 1.15, 0.22), m_plaster, root)
    add_box(scene, 'BalcRail', (0, -6.78, 5.48), (4.6, 0.10, 1.02), m_iron, root)

    # 顶部岭南特色阶梯山花牌坊（镬耳混搭西洋灰塑）
    add_box(scene, 'Cornice', (0, -5.72, 13.85), (13.3, 0.65, 0.45), m_plaster, root)
    add_box(scene, 'GableBase', (0, -5.55, 14.75), (12.8, 0.42, 1.35), m_plaster, root)
    add_box(scene, 'GableMid', (0, -5.55, 15.65), (6.4, 0.46, 1.10), m_plaster, root, bevel=0.14)
    add_box(scene, 'GablePeak', (0, -5.55, 16.40), (3.0, 0.48, 0.85), m_plaster, root, bevel=0.18)
    add_box(scene, 'WoodRoofPitch', (0, 0.2, 14.35), (12.2, 10.6, 1.2), m_wood, root)

    return export_publish('gz-bldg-qilou-b', 'gz-bldg-qilou-b', root, cam_offset=(18, -26, 9), lens=42)


def build_haizhu_b():
    """海珠红褐陶土条砖 90 年代步梯楼 B（与米褐马赛克 A 款混排）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_brick = create_village_tile_material('HaizhuB_RedTile', base_rgb=(0.68, 0.44, 0.36), grout_rgb=(0.38, 0.33, 0.30), seed=731)
    m_trim = create_concrete_material('HaizhuB_Trim', base_rgb=(0.82, 0.81, 0.78), seed=732)
    m_win = create_window_curtain_material('HaizhuB_Win', warm=False, seed=733)
    m_rail = mat('HaizhuB_GreenRail', '3B6E5B', metallic=0.35, roughness=0.52)
    m_door = mat('HaizhuB_IronDoor', '2C5246', metallic=0.45, roughness=0.50)
    m_steel = mat('HaizhuB_Tank', 'BAC2CA', metallic=0.72, roughness=0.34)

    root = link(scene, 'GzBldgHaizhuB')
    # 主体 7 层（16.2 × 12.8 × 19.8m）
    add_box(scene, 'MainBody', (0, 0, 9.9), (16.2, 12.8, 19.8), m_brick, root, uv_scale=0.30)
    add_box(scene, 'BasePlinth', (0, 0, 0.65), (16.5, 13.1, 1.30), m_trim, root, uv_scale=0.25)

    # 中央公共步梯间塔体 + 浅绿单元防盗门
    add_box(scene, 'StairTower', (0, -6.55, 10.2), (3.4, 1.2, 20.4), m_trim, root, uv_scale=0.28)
    add_box(scene, 'UnitDoor', (0, -7.18, 1.35), (1.9, 0.14, 2.4), m_door, root)
    add_box(scene, 'DoorCanopy', (0, -7.65, 2.75), (2.9, 1.1, 0.22), m_trim, root)

    for fl in range(1, 7):
        z = 1.45 + fl * 2.85
        # 楼梯间竖向采光窗
        add_box(scene, f'StairWin_{fl}', (0, -7.18, z + 0.5), (1.35, 0.10, 1.7), m_win, root, uv_scale=0.4)
        # 水平水刷石腰线
        add_box(scene, f'FloorLine_{fl}', (0, -6.44, z - 1.1), (16.4, 0.22, 0.26), m_trim, root)
        # 左右对称生活阳台（半墙+深绿铁艺护栏+铝合金移门）
        for sx in (-1, 1):
            bx = sx * 4.8
            add_box(scene, f'BalcFloor_{fl}_{sx}', (bx, -6.95, z - 0.95), (4.8, 1.25, 0.18), m_trim, root)
            add_box(scene, f'BalcLow_{fl}_{sx}', (bx, -7.52, z - 0.55), (4.8, 0.16, 0.62), m_brick, root, uv_scale=0.3)
            add_box(scene, f'BalcRail_{fl}_{sx}', (bx, -7.52, z + 0.02), (4.8, 0.08, 0.52), m_rail, root)
            add_box(scene, f'BalcWin_{fl}_{sx}', (bx, -6.45, z + 0.15), (3.6, 0.12, 1.95), m_win, root, uv_scale=0.4)

    # 顶层女儿墙与双水塔
    add_box(scene, 'RoofTrim', (0, 0, 20.15), (16.5, 13.1, 0.7), m_trim, root)
    for tx in (-3.2, 3.2):
        bm_t = bmesh.new()
        bmesh.ops.create_cone(bm_t, cap_ends=True, cap_tris=False, segments=12, radius1=0.9, radius2=0.9, depth=2.1)
        finish_bm(scene, f'Tank_{tx:.1f}', bm_t, m_steel, root, pos=(tx, 2.2, 21.1), smooth=True)

    return export_publish('gz-bldg-haizhu-b', 'gz-bldg-haizhu-b', root, cam_offset=(22, -32, 12), lens=42)


def build_pazhou_expo():
    """琶洲国际会展中心（广交会展馆标志性银白波浪形大跨度曲面屋顶与斜撑玻璃长廊）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_roof = mat('PazhouWaveRoof', 'DCE2E8', metallic=0.52, roughness=0.34)
    m_glass = create_cbd_curtain_material('PazhouGlass', seed=741)
    m_stone = create_stone_block_material('PazhouPlinth', base_rgb=(0.78, 0.79, 0.80), seed=742)
    m_steel = mat('PazhouTrussSteel', 'B8C4D0', metallic=0.72, roughness=0.30)
    m_glow = mat('PazhouRoofGlow', 'E4F2FF', roughness=0.25, glow=1.2)

    root = link(scene, 'PazhouExpoHall')
    W, D = 88.0, 52.0

    # 宽阔迎宾台阶基座 + 通透玻璃展厅主体
    add_box(scene, 'ExpoPlinth', (0, 0, 1.2), (W + 8.0, D + 8.0, 2.4), m_stone, root, bevel=0.3, uv_scale=0.10)
    add_box(scene, 'ExpoHallBody', (0, 0, 10.6), (W - 6.0, D - 6.0, 16.4), m_glass, root, uv_scale=0.06)

    # 标志性流线起伏波浪形大跨度金属屋面（三连浪峰，极具广交会展馆辨识度）
    bm = bmesh.new()
    nx, ny = 28, 12
    thick = 1.65
    top_grid, bot_grid = [], []
    for ix in range(nx + 1):
        u = ix / nx
        x = -W * 0.54 + u * (W * 1.08)
        # 沿长度方向优雅双峰大波浪起伏
        wave_z = 21.0 + 3.6 * sin(u * pi * 3.0) + 1.4 * sin(u * pi)
        t_row, b_row = [], []
        for iy in range(ny + 1):
            v = iy / ny
            y = -D * 0.56 + v * (D * 1.12)
            arch_z = 2.4 * sin(v * pi)
            t_row.append(bm.verts.new(Vector((x, y, wave_z + arch_z + thick))))
            b_row.append(bm.verts.new(Vector((x, y, wave_z + arch_z))))
        top_grid.append(t_row)
        bot_grid.append(b_row)
    for ix in range(nx):
        for iy in range(ny):
            bm.faces.new((top_grid[ix][iy], top_grid[ix + 1][iy], top_grid[ix + 1][iy + 1], top_grid[ix][iy + 1]))
            bm.faces.new((bot_grid[ix][iy], bot_grid[ix][iy + 1], bot_grid[ix + 1][iy + 1], bot_grid[ix + 1][iy]))
    # 四周封边
    for ix in range(nx):
        bm.faces.new((bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0], top_grid[ix][0]))
        bm.faces.new((bot_grid[ix][ny], top_grid[ix][ny], top_grid[ix + 1][ny], bot_grid[ix + 1][ny]))
    for iy in range(ny):
        bm.faces.new((bot_grid[0][iy], top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1]))
        bm.faces.new((bot_grid[nx][iy], bot_grid[nx][iy + 1], top_grid[nx][iy + 1], top_grid[nx][iy]))
    finish_bm(scene, 'ExpoWaveRoof', bm, m_roof, root, smooth=True, uv_scale=0.04)

    # 迎街斜撑 V 形白色钢柱长廊 + 檐口夜景光带
    bm_c = bmesh.new()
    for px in range(-40, 44, 10):
        for sy in (-1, 1):
            base_y = sy * (D * 0.52)
            top_y = sy * (D * 0.55)
            add_strut(bm_c, (px, base_y, 2.2), (px - 2.6, top_y, 21.0), 0.36, segs=6)
            add_strut(bm_c, (px, base_y, 2.2), (px + 2.6, top_y, 21.0), 0.36, segs=6)
    finish_bm(scene, 'ExpoVColumns', bm_c, m_steel, root, smooth=True)
    add_box(scene, 'ExpoFrontGlow', (0, -D * 0.56, 20.6), (W * 1.02, 0.35, 0.45), m_glow, root)

    return export_publish('gz-bldg-pazhou-expo', 'pazhou-expo', root, cam_offset=(70, -96, 36), lens=38)


def main():
    results = [
        build_cbd_b(),
        build_village_b(),
        build_qilou_b(),
        build_haizhu_b(),
        build_pazhou_expo(),
    ]
    (REPO / '.data/art/_batch3a_summary.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 3A COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
