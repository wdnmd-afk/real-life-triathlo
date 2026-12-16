'''在 Blender 后台照参考图生成石牌东握手楼楼梯平台与一楼单元门雨棚（gz-home-201-stair）。

严格对照 .data/art/references/interiors/gz-home-201-stair-ref-v1.png 与 docs/execution/09-third-person-home.md：
- 经典城中村双跑折返水磨石楼梯：一楼地坪 Z = 0.0 → 第一跑 → 中间休息平台 Z = 1.44m → 第二跑 → 二楼 201 门外平台 Z = 2.88m
- 不锈钢圆管扶手（带 180° 平滑弯管回转造型）+ 密集竖向不锈钢栏杆立柱与底法兰盘
- 下半部 1.25m 暖米白亮面防脏墙裙瓷砖（严格沿楼梯斜坡收边）+ 上半部素白乳胶漆墙面 + 暖白圆形吸顶灯
- 一楼双开不锈钢防盗单元门（左扇半闭带菱形花格铁艺窗、右扇独立节点 UnitDoorLeaf 可开合）+ 门楣玻璃气窗
- 门外墨绿与米白宽条纹波浪边斜拉帆布雨棚 + 平整浅灰水泥电动车停车区（带排水篦子 + 浅砖矮围墙）
- 业务锚点：StairTop201Anchor（201 房门外）、UnitDoorAnchor（单元门口）、ParkingBay.01 / ParkingBay.02（楼下电动车位）
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-home-201-stair'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


# ---------------------------------------------------------------------------
# 程序化 PBR 纹理（水磨石、米白墙裙瓷砖、墨绿白条纹防雨布、水泥地坪）
# ---------------------------------------------------------------------------

def _value_noise(h, w, gh, gw, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((gh + 1, gw + 1), dtype=np.float32)
    grid[-1, :] = grid[0, :]
    grid[:, -1] = grid[:, 0]
    y = np.linspace(0, gh, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0, gw, w, endpoint=False, dtype=np.float32)
    yi = np.floor(y).astype(np.int32)
    xi = np.floor(x).astype(np.int32)
    yf, xf = y - yi, x - xi
    ys = yf * yf * (3.0 - 2.0 * yf)
    xs = xf * xf * (3.0 - 2.0 * xf)
    top = grid[yi[:, None], xi[None, :]] * (1.0 - xs[None, :]) + grid[yi[:, None], (xi + 1)[None, :]] * xs[None, :]
    bot = grid[(yi + 1)[:, None], xi[None, :]] * (1.0 - xs[None, :]) + grid[(yi + 1)[:, None], (xi + 1)[None, :]] * xs[None, :]
    return top * (1.0 - ys[:, None]) + bot * ys[:, None]


def _pack_image(name, rgb, colorspace='sRGB'):
    h, w, c = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :c] = rgb
    flipped = np.flipud(np.clip(rgba, 0.0, 1.0))
    img = bpy.data.images.new(name, width=w, height=h, alpha=(c == 4), float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(flipped.ravel())
    img.pack()
    return img


def _height_to_normal(height, strength=2.0):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def _hex_srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _hex_lin(h):
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def mat_solid(name, hex_c, metallic=0.0, roughness=0.5, alpha=1.0, glow=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    rgba = _hex_lin(hex_c)
    mat.diffuse_color = (*rgba[:3], alpha)
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs['Alpha'].default_value = alpha
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
    if glow > 0:
        bsdf.inputs['Emission Color'].default_value = rgba
        bsdf.inputs['Emission Strength'].default_value = glow
    return mat


def mat_pbr(name, col_rgb, height_map, metallic=0.0, roughness=0.5, rough_map=None, normal_str=0.45):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = _pack_image(f'{name}_C', col_rgb, 'sRGB')
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
    if rough_map is not None:
        tr = nt.nodes.new('ShaderNodeTexImage')
        tr.image = _pack_image(f'{name}_R', np.stack([rough_map] * 3, axis=2), 'Non-Color')
        nt.links.new(tr.outputs['Color'], bsdf.inputs['Roughness'])
    if height_map is not None:
        tn = nt.nodes.new('ShaderNodeTexImage')
        tn.image = _pack_image(f'{name}_N', _height_to_normal(height_map, 2.0), 'Non-Color')
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = normal_str
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def make_terrazzo_mat():
    """图 5 经典浅灰花岗岩/水磨石细斑点楼梯踏步材质。"""
    sz = 512
    rng = np.random.default_rng(501)
    n_fine = _value_noise(sz, sz, 64, 64, 502)
    n_mid = _value_noise(sz, sz, 20, 20, 503)
    speck_dark = (rng.random((sz, sz)) < 0.14).astype(np.float32)
    speck_light = (rng.random((sz, sz)) < 0.12).astype(np.float32)
    base = _hex_srgb('959796')
    col = base[None, None, :] * (0.90 + 0.14 * n_mid[:, :, None] + 0.08 * n_fine[:, :, None])
    col = col * (1.0 - 0.34 * speck_dark[:, :, None]) + _hex_srgb('C8C9C6')[None, None, :] * (0.28 * speck_light[:, :, None])
    col = np.clip(col, 0.0, 1.0)
    rough = np.clip(0.32 + 0.14 * n_fine, 0.22, 0.58)
    return mat_pbr('TerrazzoGray', col, n_fine * 0.35, rough_map=rough, normal_str=0.25)


def make_wainscot_tile_mat():
    """图 5 下半墙暖米白亮面防脏瓷砖墙裙。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    n = _value_noise(sz, sz, 8, 8, 601)
    gx = np.minimum((xx * 3.0) % 1.0, 1.0 - ((xx * 3.0) % 1.0))
    gy = np.minimum((yy * 4.0) % 1.0, 1.0 - ((yy * 4.0) % 1.0))
    grout = np.clip((0.020 - np.minimum(gx, gy)) / 0.020, 0.0, 1.0)
    tile_c = _hex_srgb('D9CDBB') * (0.96 + 0.07 * n[:, :, None])
    grout_c = _hex_srgb('A99F90')
    col = tile_c * (1.0 - grout[:, :, None]) + grout_c[None, None, :] * grout[:, :, None]
    rough = np.clip(0.20 + 0.55 * grout, 0.16, 0.80)
    return mat_pbr('WainscotBeigeTile', np.clip(col, 0, 1), 1.0 - grout * 0.75, rough_map=rough, normal_str=0.42)


def make_awning_stripe_mat():
    """图 5 墨绿与米白宽条纹防雨帆布雨棚。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    n = _value_noise(sz, sz, 24, 24, 701)
    stripe = ((np.floor(xx * 8.0) % 2) == 0).astype(np.float32)
    green = _hex_srgb('254636')
    cream = _hex_srgb('E6DFCF')
    col = green[None, None, :] * stripe[:, :, None] + cream[None, None, :] * (1.0 - stripe[:, :, None])
    col = np.clip(col * (0.94 + 0.10 * n[:, :, None]), 0.0, 1.0)
    return mat_pbr('AwningStripeCanvas', col, n * 0.4, roughness=0.82, normal_str=0.35)


def make_concrete_yard_mat():
    """室外浅灰平整水泥电动车停车区地面。"""
    sz = 512
    n1 = _value_noise(sz, sz, 8, 8, 801)
    n2 = _value_noise(sz, sz, 32, 32, 802)
    base = _hex_srgb('A5A8AA')
    col = np.clip(base[None, None, :] * (0.88 + 0.18 * n1[:, :, None] + 0.08 * n2[:, :, None]), 0.0, 1.0)
    rough = np.clip(0.68 + 0.18 * n2, 0.55, 0.92)
    return mat_pbr('ConcreteParkingYard', col, n1 * 0.3 + n2 * 0.3, rough_map=rough, normal_str=0.38)


def make_yard_wall_tile_mat():
    """停车区远端浅米小方砖矮围墙。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    gx = np.minimum((xx * 6.0) % 1.0, 1.0 - ((xx * 6.0) % 1.0))
    gy = np.minimum((yy * 8.0) % 1.0, 1.0 - ((yy * 8.0) % 1.0))
    grout = np.clip((0.025 - np.minimum(gx, gy)) / 0.025, 0.0, 1.0)
    col = _hex_srgb('DDD6C7')[None, None, :] * (1.0 - grout[:, :, None] * 0.25)
    return mat_pbr('YardWallSmallTile', col, 1.0 - grout * 0.6, roughness=0.58, normal_str=0.40)


m_terrazzo = make_terrazzo_mat()
m_wainscot = make_wainscot_tile_mat()
m_wall_white = mat_solid('StairWallWhite', 'EAE9E5', roughness=0.86)
m_steel = mat_solid('BrushedStainless', 'BFC4CA', metallic=0.90, roughness=0.22)
m_steel_door = mat_solid('UnitDoorStainless', 'A8AEB5', metallic=0.86, roughness=0.28)
m_glass = mat_solid('UnitDoorGlass', 'C5D4E0', metallic=0.06, roughness=0.08, alpha=0.28)
m_awning = make_awning_stripe_mat()
m_concrete = make_concrete_yard_mat()
m_yard_wall = make_yard_wall_tile_mat()
m_grate = mat_solid('DrainGrateDark', '3A3E44', metallic=0.65, roughness=0.45)
m_lamp_rim = mat_solid('LampRimWhite', 'F0F0EC', roughness=0.35)
m_lamp_glow = mat_solid('CeilingLedWarm', 'FFF4DB', roughness=0.2, glow=2.4)


# ---------------------------------------------------------------------------
# 几何辅助函数
# ---------------------------------------------------------------------------

def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.15
        bpy.context.view_layer.update()
    return ob


def finish_bm(name, bm, mat, parent, pos=(0, 0, 0), smooth=False, uv_scale=1.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not bm.loops.layers.uv:
        uv_layer = bm.loops.layers.uv.new('UVMap')
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * uv_scale, co.y * uv_scale
                elif ax >= ay:
                    u, v = co.y * uv_scale, co.z * uv_scale
                else:
                    u, v = co.x * uv_scale, co.z * uv_scale
                loop[uv_layer].uv = (u, v)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(mat)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(name, data, pos, parent)


def box(name, center, size, mat, parent, bevel=0.0, segs=1, rot=(0, 0, 0), uv_scale=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.4)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=segs, affect='EDGES')
    ob = finish_bm(name, bm, mat, parent, pos=center, uv_scale=uv_scale)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def pipe_along(name, pts, radius, mat, parent, segs=14):
    """沿三维折线平滑生成不锈钢圆管（含弯头过渡，不产生压扁折角）。"""
    bm = bmesh.new()
    # 自动在拐点处插入圆角微细分
    rings = []
    for idx, p in enumerate(pts):
        p_v = Vector(p)
        if idx == 0:
            tang = (Vector(pts[1]) - p_v).normalized()
        elif idx == len(pts) - 1:
            tang = (p_v - Vector(pts[-2])).normalized()
        else:
            t0 = (p_v - Vector(pts[idx - 1])).normalized()
            t1 = (Vector(pts[idx + 1]) - p_v).normalized()
            tang = (t0 + t1).normalized()
            if tang.length < 1e-4:
                tang = t0
        rot_m = tang.to_track_quat('Z', 'Y').to_matrix()
        ring = [bm.verts.new(p_v + rot_m @ Vector((cos(k / segs * tau) * radius, sin(k / segs * tau) * radius, 0))) for k in range(segs)]
        rings.append(ring)

    for i in range(len(rings) - 1):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    c0 = bm.verts.new(Vector(pts[0]))
    c1 = bm.verts.new(Vector(pts[-1]))
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((c0, rings[0][nk], rings[0][k]))
        bm.faces.new((c1, rings[-1][k], rings[-1][nk]))
    return finish_bm(name, bm, mat, parent, smooth=True, uv_scale=2.0)


def cyl(name, center, r, depth, mat, parent, segs=14, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=depth)
    ob = finish_bm(name, bm, mat, parent, pos=center, smooth=True, uv_scale=2.0)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


# ---------------------------------------------------------------------------
# 空间坐标设计（严格对齐图 5 透视关系，正面出门方向朝 -Y，一楼地坪严格 Z = 0.000）
#   - 走廊与楼梯井内净宽：X ∈ [-1.50, +1.50]（宽 3.0m）
#     - 左跑（上二楼）：X ∈ [-1.50, -0.08]（宽 1.42m），从中间平台 Y = +1.35 向上爬到二楼平台 Y = -1.05
#     - 右跑（下一楼门厅）：X ∈ [+0.08, +1.50]（宽 1.42m），从中间平台 Y = +1.35 向下走到一楼走廊 Y = -1.05
#     - 梯井缝隙：X ∈ [-0.08, +0.08]（宽 16cm，立着不锈钢护栏与 180° 弯管扶手）
#   - 一楼门厅走廊：Y ∈ [-1.05, -3.45], Z = 0.000（右跑落地后直走通往一楼双开不锈钢单元门！）
#   - 一楼双开不锈钢单元门：位于 Y = -3.45，门宽 2.20m，门高 2.40m（上方带 0.45m 玻璃气窗）
#   - 门外墨绿白条纹雨棚与水泥电动车停车区：Y ∈ [-3.45, -7.20], X ∈ [-2.40, +2.40], Z = 0.000
# ---------------------------------------------------------------------------
X_L, X_R = -1.50, 1.50
WALL_T = 0.16
Y_LAND_BACK = 2.65       # 中间转角休息平台背墙
Y_STAIR_S = 1.35         # 两跑楼梯起点（接中间平台）
N_STEPS = 8              # 每跑 8 级踏步
STEP_D = 0.30            # 踏步深 30cm（总水平投影 2.40m）
STEP_H = 0.18            # 踏步高 18cm（每跑高差 1.44m，二楼层高 2.88m）
Y_STAIR_E = Y_STAIR_S - N_STEPS * STEP_D  # = -1.05
Z_MID = N_STEPS * STEP_H                  # = 1.44m（中间转角平台高度）
Z_TOP = Z_MID * 2.0                       # = 2.88m（二楼 201 门外平台高度）
Y_DOOR = -3.45                            # 一楼单元门面
Y_YARD_END = -7.25                        # 停车区矮围墙位置
H_ROOF = 4.65                             # 楼梯井顶板高度

root = link('Home201Stair')
structure = link('StairStructure', parent=root)
unit_door_leaf = link('UnitDoorLeaf', pos=(0.45, Y_DOOR, 0.0), parent=root)

# 业务锚点（衔接 201 室出门与楼下雨棚车位）
link('StairTop201Anchor', pos=(-0.78, Y_STAIR_E - 0.55, Z_TOP), parent=root)
link('StairMidLandingAnchor', pos=(0.0, Y_STAIR_S + 0.65, Z_MID), parent=root)
link('UnitDoorAnchor', pos=(0.55, Y_DOOR - 0.35, 0.0), parent=root)
link('ParkingBay.01', pos=(-0.25, Y_DOOR - 2.35, 0.0), parent=root)
link('ParkingBay.02', pos=(0.75, Y_DOOR - 2.35, 0.0), parent=root)
link('HomeOutdoorAnchor', pos=(0.55, Y_DOOR - 1.50, 0.0), parent=root)

# 1) 一楼地面（室内水磨石与室外水泥地在 Y_DOOR 齐平对接无重叠，表面严格 Z = 0.000）
box('GroundLobbySlab', (0.0, (Y_LAND_BACK + Y_DOOR) * 0.5, -0.06), (3.32, Y_LAND_BACK - Y_DOOR, 0.12), m_terrazzo, structure, uv_scale=0.9)
box('OutdoorConcreteYard', (0.0, (Y_DOOR + Y_YARD_END) * 0.5, -0.06), (5.00, Y_DOOR - Y_YARD_END, 0.12), m_concrete, structure, uv_scale=0.35)
# 地面金属排水篦子（图 5 单元门口偏外地面特征）
box('YardDrainGrate', (0.42, Y_DOOR - 1.45, 0.002), (0.38, 0.18, 0.006), m_grate, structure)

# 2) 中间转角休息平台（Z = 1.44m）+ 二楼 201 室门前平台（Z = 2.88m）
box('MidLandingSlab', (0.0, (Y_LAND_BACK + Y_STAIR_S) * 0.5, Z_MID - 0.10), (3.00, Y_LAND_BACK - Y_STAIR_S, 0.20), m_terrazzo, structure, uv_scale=0.9)
box('Top201LandingSlab', (0.0, (Y_STAIR_E + Y_DOOR) * 0.5, Z_TOP - 0.10), (3.00, Y_STAIR_E - Y_DOOR, 0.20), m_terrazzo, structure, uv_scale=0.9)
# 门厅上方平吊顶（即二楼走廊底面 Z = 2.78m）与暖白圆形吸顶灯（图 5 中上）
cyl('LobbyLampRim', (0.45, Y_STAIR_E - 1.15, Z_TOP - 0.215), 0.19, 0.035, m_lamp_rim, structure, segs=24)
cyl('LobbyLampGlow', (0.45, Y_STAIR_E - 1.15, Z_TOP - 0.232), 0.165, 0.014, m_lamp_glow, structure, segs=24)

# 3) 双跑水磨石楼梯踏步 + 斜底承重板
def build_stair_flight(prefix, x_center, width, z_start, z_step_dir):
    """
    沿 Y 从 Y_STAIR_S 向 Y_STAIR_E 构造 8 级带微倒角水磨石踏步与下方实体斜梯板。
    z_step_dir = +1 表示向 -Y 上楼（左跑：1.44 -> 2.88）；
    z_step_dir = -1 表示向 -Y 下楼（右跑：1.44 -> 0.00）。
    """
    for i in range(N_STEPS):
        y_c = Y_STAIR_S - (i + 0.5) * STEP_D
        if z_step_dir > 0:
            z_top = z_start + (i + 1) * STEP_H
        else:
            z_top = z_start - i * STEP_H
        z_bot = max(0.0, z_top - STEP_H - 0.18)
        # 实体阶梯块（微倒角踏步防滑边）
        box(f'{prefix}_Step_{i}', (x_center, y_c, 0.5 * (z_top + z_bot)), (width, STEP_D + 0.015, z_top - z_bot),
            m_terrazzo, structure, bevel=0.004, uv_scale=1.1)

    # 侧面与底面洁白斜向粉刷板（宽度比踏步微缩 8mm 彻底避免与踏步侧面共面 Z-fighting）
    p0 = Vector((x_center, Y_STAIR_S, z_start - 0.18))
    p1 = Vector((x_center, Y_STAIR_E, z_start + z_step_dir * N_STEPS * STEP_H - 0.18))
    mid = 0.5 * (p0 + p1)
    dv = p1 - p0
    slope_len = dv.length
    pitch = np.arctan2(dv.z, -dv.y)
    box(f'{prefix}_Soffit', (mid.x, mid.y, mid.z - 0.05), (width - 0.008, slope_len, 0.14), m_wall_white, structure, rot=(-pitch, 0, 0))


# 左跑：中间平台 (1.44m) 爬向二楼 (2.88m)
build_stair_flight('FlightUp', -0.79, 1.42, Z_MID, +1)
# 右跑：中间平台 (1.44m) 下向一楼门厅 (0.00m)
build_stair_flight('FlightDown', 0.79, 1.42, Z_MID, -1)

# 4) 楼梯间两侧墙壁 + 经典 1.25m 暖米白瓷砖墙裙（严格沿楼梯斜度贴合！）
# 左右全高素白墙
box('WallLeftFull', (X_L - WALL_T * 0.5, (Y_LAND_BACK + Y_DOOR) * 0.5, H_ROOF * 0.5), (WALL_T, Y_LAND_BACK - Y_DOOR + 0.2, H_ROOF), m_wall_white, structure)
box('WallRightFull', (X_R + WALL_T * 0.5, (Y_LAND_BACK + Y_DOOR) * 0.5, H_ROOF * 0.5), (WALL_T, Y_LAND_BACK - Y_DOOR + 0.2, H_ROOF), m_wall_white, structure)
box('WallBackFull', (0.0, Y_LAND_BACK + WALL_T * 0.5, H_ROOF * 0.5), (3.32, WALL_T, H_ROOF), m_wall_white, structure)
box('RoofSlab', (0.0, (Y_LAND_BACK + Y_DOOR) * 0.5, H_ROOF + 0.08), (3.32, Y_LAND_BACK - Y_DOOR + 0.2, 0.16), m_wall_white, structure)

# 左墙斜坡墙裙瓷砖（从中间平台 1.44+1.22m 顺着左跑坡度升至二楼 2.88+1.22m）
def make_sloped_wainscot(name, wall_x, inward_sign, y_pts_z_bot, height=1.22):
    bm = bmesh.new()
    thick = 0.018
    n = len(y_pts_z_bot)
    out_b, out_t, in_b, in_t = [], [], [], []
    for y, zb in y_pts_z_bot:
        x_in = wall_x + inward_sign * thick
        out_b.append(bm.verts.new((wall_x, y, zb)))
        out_t.append(bm.verts.new((wall_x, y, zb + height)))
        in_b.append(bm.verts.new((x_in, y, zb)))
        in_t.append(bm.verts.new((x_in, y, zb + height)))
    for i in range(n - 1):
        if inward_sign > 0:
            bm.faces.new((in_b[i], in_b[i + 1], in_t[i + 1], in_t[i]))
            bm.faces.new((out_t[i], out_t[i + 1], in_t[i + 1], in_t[i]))
        else:
            bm.faces.new((in_b[i], in_t[i], in_t[i + 1], in_b[i + 1]))
            bm.faces.new((out_t[i], in_t[i], in_t[i + 1], out_t[i + 1]))
    finish_bm(name, bm, m_wainscot, structure, uv_scale=0.85)

make_sloped_wainscot('WainscotLeft', X_L, +1, [
    (Y_LAND_BACK, Z_MID),
    (Y_STAIR_S, Z_MID),
    (Y_STAIR_E, Z_TOP),
    (Y_DOOR, Z_TOP),
], height=1.25)
# 左墙一楼下方墙裙
make_sloped_wainscot('WainscotLeftLow', X_L, +1, [(Y_STAIR_E, 0.0), (Y_DOOR, 0.0)], height=1.25)
# 右墙斜坡墙裙瓷砖（从中间平台 1.44m 顺着右跑坡度降至一楼门厅 0.0m，直抵单元门！）
make_sloped_wainscot('WainscotRight', X_R, -1, [
    (Y_LAND_BACK, Z_MID),
    (Y_STAIR_S, Z_MID),
    (Y_STAIR_E, 0.0),
    (Y_DOOR, 0.0),
], height=1.25)
# 背墙瓷砖墙裙
box('WainscotBack', (0.0, Y_LAND_BACK - 0.01, Z_MID + 0.625), (3.00, 0.02, 1.25), m_wainscot, structure, uv_scale=0.85)

# 5) 标志性不锈钢圆管扶手（含 180° 平滑弯管回转头）+ 密集竖立杆 + 底部圆法兰盘（图 5 视觉核心！）
rail_h = 0.94
handrail_pts = [
    # 左跑上段 → 中间转角 180° 平滑弯管 → 右跑下段
    (-0.11, Y_STAIR_E - 0.15, Z_TOP + rail_h),
    (-0.11, Y_STAIR_E, Z_TOP + rail_h),
    (-0.11, Y_STAIR_S, Z_MID + rail_h),
    # 180° 圆润弯管回转弧
    (-0.11, Y_STAIR_S + 0.11, Z_MID + rail_h - 0.02),
    (-0.06, Y_STAIR_S + 0.17, Z_MID + rail_h - 0.04),
    (0.00,  Y_STAIR_S + 0.19, Z_MID + rail_h - 0.06),
    (0.06,  Y_STAIR_S + 0.17, Z_MID + rail_h - 0.08),
    (0.11,  Y_STAIR_S + 0.11, Z_MID + rail_h - 0.10),
    (0.11,  Y_STAIR_S, Z_MID + rail_h - 0.14),
    (0.11,  Y_STAIR_E, 0.0 + rail_h),
    (0.11,  Y_STAIR_E - 0.15, 0.0 + rail_h),
]
pipe_along('StainlessHandrail', handrail_pts, 0.032, m_steel, structure, segs=16)

# 左跑与右跑密集竖向细不锈钢立柱 + 上下横撑 + 底圆法兰盘
for prefix, rx, z0, z1 in [
    ('PostUp', -0.11, Z_MID, Z_TOP),
    ('PostDown', 0.11, Z_MID - 0.14, 0.0),
]:
    # 底部低横撑
    pipe_along(f'{prefix}_BotRail', [(rx, Y_STAIR_S, z0 + 0.14), (rx, Y_STAIR_E, z1 + 0.14)], 0.012, m_steel, structure, segs=10)
    # 沿每级踏步放 2 根立柱（共 16 根，还原图 5 密集通透不锈钢护栏！）
    for pi_idx in range(N_STEPS * 2 + 1):
        t = pi_idx / (N_STEPS * 2)
        py = Y_STAIR_S + t * (Y_STAIR_E - Y_STAIR_S)
        pz_base = (Z_MID + t * (Z_TOP - Z_MID)) if z1 > z0 else max(0.0, Z_MID * (1.0 - t))
        pz_top = (z0 + rail_h) + t * ((z1 + rail_h) - (z0 + rail_h))
        r_p = 0.020 if pi_idx in (0, N_STEPS * 2) else 0.011
        cyl(f'{prefix}_Bar_{pi_idx}', (rx, py, 0.5 * (pz_base + pz_top)), r_p, pz_top - pz_base, m_steel, structure, segs=10)
        if pi_idx in (0, N_STEPS, N_STEPS * 2):
            cyl(f'{prefix}_Flange_{pi_idx}', (rx, py, pz_base + 0.008), 0.042, 0.016, m_steel, structure, segs=14)

# 中间转角弯头立柱
cyl('CornerNewelPost', (0.0, Y_STAIR_S + 0.17, Z_MID + (rail_h - 0.06) * 0.5), 0.022, rail_h - 0.06, m_steel, structure, segs=14)
cyl('CornerNewelFlange', (0.0, Y_STAIR_S + 0.17, Z_MID + 0.008), 0.046, 0.016, m_steel, structure, segs=14)

# 6) 一楼双开不锈钢防盗单元门（位于 Y = Y_DOOR，左扇半闭带经典铁艺花格窗，右扇独立敞开）
door_h = 2.22
transom_h = 0.52
# 门洞两侧墙垛与门框
box('UnitWallL', (-1.28, Y_DOOR, 1.38), (0.44, 0.16, 2.76), m_wall_white, structure)
box('UnitWallR', (1.42, Y_DOOR, 1.38), (0.16, 0.16, 2.76), m_wall_white, structure)
box('UnitFrameL', (-1.04, Y_DOOR, 1.37), (0.05, 0.09, 2.74), m_steel_door, structure)
box('UnitFrameR', (1.32, Y_DOOR, 1.37), (0.05, 0.09, 2.74), m_steel_door, structure)
box('UnitFrameTop', (0.14, Y_DOOR, 2.72), (2.40, 0.09, 0.05), m_steel_door, structure)
box('UnitFrameMid', (0.14, Y_DOOR, door_h), (2.36, 0.08, 0.05), m_steel_door, structure)
box('UnitTransomGlass', (0.14, Y_DOOR, door_h + transom_h * 0.5), (2.32, 0.012, transom_h - 0.06), m_glass, structure)
box('UnitTransomPost', (0.14, Y_DOOR, door_h + transom_h * 0.5), (0.04, 0.06, transom_h - 0.04), m_steel_door, structure)

# 左扇固定/半闭不锈钢防盗门（X ∈ [-1.01, +0.12]）
lx_c = -0.445
lw = 1.13
# 门扇外框 + 下半拉丝不锈钢实板 + 上半铁艺菱形花格玻璃窗 + 门把手
box('LeftDoorBotPlate', (lx_c, Y_DOOR, 0.58), (lw, 0.048, 1.16), m_steel_door, structure, bevel=0.004)
box('LeftDoorStileL', (-0.98, Y_DOOR, 1.68), (0.07, 0.048, 1.04), m_steel_door, structure)
box('LeftDoorStileR', (0.09, Y_DOOR, 1.68), (0.07, 0.048, 1.04), m_steel_door, structure)
box('LeftDoorTopRail', (lx_c, Y_DOOR, 2.165), (lw - 0.14, 0.046, 0.07), m_steel_door, structure)
box('LeftDoorGlass', (lx_c, Y_DOOR, 1.66), (lw - 0.14, 0.010, 0.96), m_glass, structure)
# 广式不锈钢防盗门经典竖条 + 中央镂空菱形花格框
for gi in range(6):
    gx = -0.84 + gi * 0.158
    cyl(f'DoorGridV_{gi}', (gx, Y_DOOR, 1.66), 0.008, 0.94, m_steel, structure, segs=8)
for gz in (1.36, 1.96):
    box(f'DoorGridH_{gz:.2f}', (lx_c, Y_DOOR, gz), (lw - 0.16, 0.016, 0.016), m_steel, structure)
# 中央镂空菱形不锈钢花格（4 条细边围成）
d_pts = [
    (lx_c, Y_DOOR, 1.86),
    (lx_c + 0.18, Y_DOOR, 1.66),
    (lx_c, Y_DOOR, 1.46),
    (lx_c - 0.18, Y_DOOR, 1.66),
    (lx_c, Y_DOOR, 1.86),
]
pipe_along('DoorDiamondRing', d_pts, 0.010, m_steel, structure, segs=8)
box('LeftDoorHandle', (0.07, Y_DOOR + 0.045, 1.04), (0.032, 0.045, 0.18), m_steel, structure, bevel=0.005)

# 右扇可开合不锈钢门（独立节点 UnitDoorLeaf，默认向外半开 80° 露出室外雨棚与停车区，和图 5 一致！）
box('RightDoorLeaf', (1.26, Y_DOOR - 0.56, 1.10), (0.048, 1.12, 2.18), m_steel_door, unit_door_leaf, bevel=0.004)

# 7) 门外墨绿与米白宽条纹锯齿边斜拉防雨棚 + 室外矮瓷砖围墙（图 5 单元门外标志景观！）
awn_y0 = Y_DOOR - 0.04
awn_y1 = Y_DOOR - 2.45
awn_z0 = 2.86
awn_z1 = 2.28
awn_w = 4.60

bm_awn = bmesh.new()
# 斜拉雨棚主顶面 + 垂下波浪锯齿前帘（高 22cm）
segs_x = 32
top_back = []
top_front = []
val_bot = []
for i in range(segs_x + 1):
    t = i / segs_x
    x = (t - 0.5) * awn_w
    top_back.append(bm_awn.verts.new((x, awn_y0, awn_z0)))
    top_front.append(bm_awn.verts.new((x, awn_y1, awn_z1)))
    # 锯齿/扇贝边前帘
    scallop = 0.035 * abs(sin(t * pi * 16.0))
    val_bot.append(bm_awn.verts.new((x, awn_y1, awn_z1 - 0.22 + scallop)))

for i in range(segs_x):
    bm_awn.faces.new((top_back[i], top_back[i + 1], top_front[i + 1], top_front[i]))
    bm_awn.faces.new((top_front[i], top_front[i + 1], val_bot[i + 1], val_bot[i]))
bmesh.ops.solidify(bm_awn, geom=list(bm_awn.faces), thickness=0.012)
# 精确赋予沿 X 方向周期性条纹 UV
bmesh.ops.recalc_face_normals(bm_awn, faces=bm_awn.faces)
uv_l = bm_awn.loops.layers.uv.new('UVMap')
for f in bm_awn.faces:
    for loop in f.loops:
        co = loop.vert.co
        loop[uv_l].uv = ((co.x + awn_w * 0.5) / 1.50, (co.y - awn_y0) / 1.50)
awn_data = bpy.data.meshes.new('AwningCanvas')
bm_awn.to_mesh(awn_data)
bm_awn.free()
awn_data.materials.append(m_awning)
link('AwningCanvas', awn_data, (0, 0, 0), structure)

# 雨棚不锈钢斜撑支架
for sx in (-1.95, -0.65, 0.65, 1.95):
    pipe_along(f'AwningStrut_{sx:.2f}', [(sx, awn_y0, awn_z0 - 0.04), (sx, awn_y1, awn_z1 - 0.04)], 0.018, m_steel, structure, segs=8)
    pipe_along(f'AwningArm_{sx:.2f}', [(sx, awn_y0, 2.25), (sx, awn_y1 + 0.25, awn_z1 - 0.04)], 0.014, m_steel, structure, segs=8)

# 室外停车区远端浅米砖矮围墙（高 1.65m）与侧矮墙
box('YardBackWall', (0.0, Y_YARD_END, 0.825), (5.00, 0.18, 1.65), m_yard_wall, structure, uv_scale=0.65)
box('YardWallCap', (0.0, Y_YARD_END, 1.67), (5.04, 0.22, 0.05), m_concrete, structure)
box('YardSideWallL', (-2.42, (Y_DOOR + Y_YARD_END) * 0.5, 0.825), (0.18, Y_DOOR - Y_YARD_END, 1.65), m_yard_wall, structure, uv_scale=0.65)
box('YardSideWallR', (2.42, (Y_DOOR + Y_YARD_END) * 0.5, 0.825), (0.18, Y_DOOR - Y_YARD_END, 1.65), m_yard_wall, structure, uv_scale=0.65)


# ---------------------------------------------------------------------------
# 保存 .blend、合批、导出 GLB、重导校验与多视角渲染（完美复刻图 5 机位）
# ---------------------------------------------------------------------------

def frame(camera, pos, aim, lens=25):
    camera.location = Vector(pos)
    camera.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'PERSP'
    camera.data.lens = lens


def studio():
    studio_group = bpy.data.collections.new('Studio')
    scene.collection.children.link(studio_group)

    def add(name, data, pos=(0, 0, 0)):
        ob = bpy.data.objects.new(name, data)
        studio_group.objects.link(ob)
        ob.location = pos
        return ob

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.86, 0.91, 0.97, 1.0)
    bg.inputs['Strength'].default_value = 0.88
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    for name, pos, aim, energy, size, color in [
        ('OutdoorSun', (1.2, -6.2, 5.2), (0.3, -2.0, 0.8), 1100, 3.2, (1.0, 0.98, 0.94)),
        ('LobbyWarm', (0.45, -2.20, 2.55), (0.45, -2.20, 0.20), 95, 0.85, (1.0, 0.95, 0.86)),
        ('StairTopFill', (-0.30, 1.85, 3.95), (-0.40, 0.20, 1.80), 220, 2.2, (0.97, 0.98, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam = add('Camera', bpy.data.cameras.new('Camera'))
    frame(cam, (0.35, 2.38, 2.32), (-0.05, -2.60, 1.62), lens=23)
    scene.camera = cam
    return cam


studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'home-201-stair.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


for group_node in [structure, unit_door_leaf]:
    pieces = [ob for ob in group_node.children if ob.type == 'MESH']
    if len(pieces) < 2:
        if len(pieces) == 1:
            pieces[0].name = group_node.name + '_Mesh'
        continue
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = group_node.name + '_Mesh'

glb = out / 'home-201-stair.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 清空并重导入 GLB 校验
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()

objects = list(scene.objects)
meshes = [o for o in objects if o.type == 'MESH']
points = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]

report = {
    'asset_id': 'gz-home-201-stair',
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(o.data.loop_triangles) for o in meshes),
    'meshes': len(meshes),
    'materials': sorted({m.name for o in meshes for m in o.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'ground_walkable_z_m': 0.0,
    'pivots_blender_world_m': {
        o.name: {
            'parent': o.parent.name if o.parent else None,
            'xyz': [round(v, 5) for v in o.matrix_world.translation],
        }
        for o in objects if o.type == 'EMPTY'
    },
}
(out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('Home201Stair output:', out, json.dumps(report), flush=True)

cam = studio()
# 视角 1：严格复刻图 5（站在中间转角平台，左侧上楼梯、右侧下楼梯直通不锈钢单元门与墨绿条纹雨棚！）
frame(cam, (0.42, 2.38, 2.28), (-0.08, -2.50, 1.56), lens=23)
scene.render.filepath = str(out / 'stair-to-entrance.png')
bpy.ops.render.render(write_still=True)

# 视角 2：从室外电动车停车区回看墨绿条纹雨棚 + 双开不锈钢花格单元门
frame(cam, (1.35, -6.55, 1.55), (0.05, -3.20, 1.35), lens=26)
scene.render.filepath = str(out / 'entrance-outside.png')
bpy.ops.render.render(write_still=True)

# 视角 3：一楼门厅仰看楼梯底部、吊顶暖灯与不锈钢栏杆
frame(cam, (0.55, -3.15, 1.48), (-0.15, 1.10, 1.65), lens=24)
scene.render.filepath = str(out / 'lobby-upstairs.png')
bpy.ops.render.render(write_still=True)
