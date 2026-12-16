'''在 Blender 后台照参考图生成石牌东 201 室单间与居家家具套件（gz-home-201-room）。

严格对照 .data/art/references/interiors/gz-home-201-room-ref-v1.png 与 docs/execution/09-third-person-home.md：
- 真实广州城中村 201 单间尺度：内净宽 4.00m × 深 5.00m × 高 2.85m（20㎡，中央过道宽敞易转身）
- 坐标系：正面（入户门方向）朝 -Y（面向门外走廊），室内地坪精准 Z = 0.000
- 独立可交互分件节点（供 Three.js 射线高亮与居家触发）：
  - Interact_Bed（深胡桃木格栅单人床 + 绗缝棉被 + 枕头）
  - Interact_DeskPhone（暖木矮桌 + 智能手机 + 墙面充电插头与电源线）
  - Interact_Fridge（银灰双门小冰箱）
  - Interact_Washbasin（白色陶瓷洗手盆 + 镀铬龙头 + 下水弯管 + 镜子）
  - Interact_BathroomDoor（铝合金框磨砂玻璃独立卫浴门）
  - Interact_KeyHook（入户门左侧墙面 5 钩金属钥匙架与钥匙）
  - Interact_ExitDoor（深胡桃木入户防盗门 + 门顶铁艺方格亮窗）
- 业务锚点：SpawnPoint（进屋站位）、DoorExitAnchor（出门衔接楼梯锚点）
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

base = Path(__file__).resolve().parents[2] / '.data/art/gz-home-201-room'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


# ---------------------------------------------------------------------------
# 程序化 PBR 纹理（全部打包进 GLB，零外部依赖）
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
    yf = y - yi
    xf = x - xi
    ys = yf * yf * (3.0 - 2.0 * yf)
    xs = xf * xf * (3.0 - 2.0 * xf)
    top = grid[yi[:, None], xi[None, :]] * (1.0 - xs[None, :]) + grid[yi[:, None], (xi + 1)[None, :]] * xs[None, :]
    bot = grid[(yi + 1)[:, None], xi[None, :]] * (1.0 - xs[None, :]) + grid[(yi + 1)[:, None], (xi + 1)[None, :]] * xs[None, :]
    return top * (1.0 - ys[:, None]) + bot * ys[:, None]


def _fbm(h, w, seed, octaves=((4, 0.5), (10, 0.3), (24, 0.2))):
    acc = np.zeros((h, w), dtype=np.float32)
    for idx, (g, amp) in enumerate(octaves):
        acc += _value_noise(h, w, g, g, seed + idx * 71) * amp
    return np.clip(acc, 0.0, 1.0)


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


def _height_to_normal(height, strength=1.8):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def _hex_srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _hex_lin(h):
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def mat_solid(name, hex_c, metallic=0.0, roughness=0.5, clearcoat=0.0, alpha=1.0, glow=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    rgba = _hex_lin(hex_c)
    mat.diffuse_color = (*rgba[:3], alpha)
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if clearcoat > 0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = clearcoat
        bsdf.inputs['Coat Roughness'].default_value = 0.12
    if alpha < 1.0:
        bsdf.inputs['Alpha'].default_value = alpha
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
    if glow > 0:
        bsdf.inputs['Emission Color'].default_value = rgba
        bsdf.inputs['Emission Strength'].default_value = glow
    return mat


def mat_pbr(name, color_rgb, height_map, metallic=0.0, roughness=0.5, rough_map=None, normal_str=0.45):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness

    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = _pack_image(f'{name}_C', color_rgb, 'sRGB')
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])

    if rough_map is not None:
        r3 = np.stack([rough_map, rough_map, rough_map], axis=2)
        tr = nt.nodes.new('ShaderNodeTexImage')
        tr.image = _pack_image(f'{name}_R', r3, 'Non-Color')
        nt.links.new(tr.outputs['Color'], bsdf.inputs['Roughness'])

    if height_map is not None:
        tn = nt.nodes.new('ShaderNodeTexImage')
        tn.image = _pack_image(f'{name}_N', _height_to_normal(height_map, strength=2.2), 'Non-Color')
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = normal_str
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def make_marble_floor_tile_mat():
    """图 4 标志性浅灰大理石纹仿石亮面地砖（600×600 拼缝 + 流动白色大理石脉纹）。"""
    sz = 512
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    n1 = _fbm(sz, sz, 101, ((3, 0.5), (7, 0.3), (18, 0.2)))
    n2 = _fbm(sz, sz, 202, ((5, 0.55), (14, 0.3), (32, 0.15)))
    # 大理石斜向云纹
    vein = np.abs(np.sin((xx * 2.5 + yy * 1.8 + n1 * 2.2) * pi))
    vein_line = np.clip((1.0 - vein) ** 5.5, 0.0, 1.0)

    base = _hex_srgb('8E9296')
    light_v = _hex_srgb('C9CDD0')
    dark_v = _hex_srgb('72777C')
    col = base[None, None, :] * (0.90 + 0.18 * n2[:, :, None])
    col = col * (1.0 - 0.55 * vein_line[:, :, None]) + light_v[None, None, :] * (0.55 * vein_line[:, :, None])
    # 2x2 砖格细缝
    gx = np.minimum((xx * 2.0) % 1.0, 1.0 - ((xx * 2.0) % 1.0))
    gy = np.minimum((yy * 2.0) % 1.0, 1.0 - ((yy * 2.0) % 1.0))
    grout = np.clip((0.008 - np.minimum(gx, gy)) / 0.008, 0.0, 1.0)
    col = col * (1.0 - grout[:, :, None] * 0.35) + dark_v[None, None, :] * (grout[:, :, None] * 0.35)
    height = 1.0 - grout * 0.75 + n2 * 0.04
    rough = np.clip(0.18 + 0.08 * n2 + 0.55 * grout, 0.12, 0.85)
    return mat_pbr('FloorMarbleTile', col, height, metallic=0.0, rough_map=rough, normal_str=0.35)


def make_wood_mat(name, base_hex, dark_hex, seed=31):
    """生成清晰胡桃木/暖实木纹理。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    n = _fbm(sz, sz, seed, ((4, 0.5), (12, 0.35), (28, 0.15)))
    grain = 0.5 + 0.5 * np.sin((xx * 18.0 + n * 3.8) * tau)
    c0, c1 = _hex_srgb(base_hex), _hex_srgb(dark_hex)
    col = c0[None, None, :] * (1.0 - 0.45 * grain[:, :, None]) + c1[None, None, :] * (0.45 * grain[:, :, None])
    return mat_pbr(name, col, grain * 0.4 + n * 0.2, roughness=0.46, normal_str=0.25)


def make_quilt_mat():
    """图 4 素雅浅米灰格纹绗缝棉被质感。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    n = _fbm(sz, sz, 77, ((6, 0.5), (18, 0.35), (42, 0.15)))
    sx = np.abs(np.sin(xx * pi * 6.0))
    sy = np.abs(np.sin(yy * pi * 6.0))
    puff = np.minimum(sx, sy) ** 0.45
    base = _hex_srgb('BEB3A5')
    col = base[None, None, :] * (0.86 + 0.16 * puff[:, :, None] + 0.04 * n[:, :, None])
    return mat_pbr('BedQuiltFabric', np.clip(col, 0, 1), puff * 0.7 + n * 0.2, roughness=0.88, normal_str=0.50)


def make_wet_wall_tile_mat():
    """洗手盆与卫生间区域浅白瓷砖贴面。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    gx = np.minimum((xx * 4.0) % 1.0, 1.0 - ((xx * 4.0) % 1.0))
    gy = np.minimum((yy * 6.0) % 1.0, 1.0 - ((yy * 6.0) % 1.0))
    grout = np.clip((0.022 - np.minimum(gx, gy)) / 0.022, 0.0, 1.0)
    base = _hex_srgb('E6E4DF')
    gcol = _hex_srgb('C3C1BC')
    col = base[None, None, :] * (1.0 - grout[:, :, None]) + gcol[None, None, :] * grout[:, :, None]
    rough = np.clip(0.24 + 0.50 * grout, 0.20, 0.80)
    return mat_pbr('WetAreaWhiteTile', col, 1.0 - grout * 0.7, rough_map=rough, normal_str=0.35)


# 全部材质实例
m_wall = mat_solid('WallCreamPaint', 'EAE2CE', roughness=0.86)
m_ceil = mat_solid('CeilingOffWhite', 'EFECE4', roughness=0.90)
m_floor = make_marble_floor_tile_mat()
m_skirting = mat_solid('SkirtingGray', '6E7277', roughness=0.42)
m_wet_tile = make_wet_wall_tile_mat()
m_walnut = make_wood_mat('WalnutWood', '493224', '2D1D14', seed=17)
m_desk_wood = make_wood_mat('WarmOakWood', '9C754F', '765536', seed=29)
m_quilt = make_quilt_mat()
m_sheet = mat_solid('BedSheetGray', '9E9993', roughness=0.86)
m_pillow = mat_solid('PillowLinen', 'CCC5BA', roughness=0.88)
m_alu = mat_solid('AluminumFrame', 'A7ACB2', metallic=0.82, roughness=0.30)
m_chrome = mat_solid('ChromeSteel', 'CFD4DA', metallic=0.94, roughness=0.14)
m_fridge = mat_solid('FridgeSilver', 'AEB4BC', metallic=0.72, roughness=0.28)
m_fridge_seam = mat_solid('FridgeDarkSeam', '2C3036', roughness=0.55)
m_ceramic = mat_solid('CeramicWhite', 'EFEFEF', roughness=0.18, clearcoat=0.65)
m_mirror = mat_solid('BathroomMirror', 'DCE4EC', metallic=0.96, roughness=0.04)
m_frosted = mat_solid('FrostedGlass', 'CDD4D9', metallic=0.05, roughness=0.36, alpha=0.72)
m_window_glass = mat_solid('WindowClearGlass', 'B9CBE0', metallic=0.05, roughness=0.06, alpha=0.24)
m_towel_gray = mat_solid('TowelDarkGray', '5D6166', roughness=0.92)
m_towel_beige = mat_solid('TowelWarmBeige', 'DECBB3', roughness=0.92)
m_plastic_w = mat_solid('SocketWhite', 'ECECE8', roughness=0.40)
m_phone_body = mat_solid('PhoneBodyDark', '1F2228', metallic=0.55, roughness=0.25)
m_phone_screen = mat_solid('PhoneScreenDark', '12161D', roughness=0.10, clearcoat=0.80)
m_cord_dark = mat_solid('ChargerCordBlack', '222428', roughness=0.55)
m_key_metal = mat_solid('KeyBrassSteel', '8C9096', metallic=0.88, roughness=0.28)
m_led_warm = mat_solid('CeilingLedWarm', 'FFF4DD', roughness=0.2, glow=1.6)


# ---------------------------------------------------------------------------
# 几何辅助函数
# ---------------------------------------------------------------------------

def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.12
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


def box(name, center, size, mat, parent, bevel=0.0, segs=1, rot=(0, 0, 0), uv_scale=1.0, smooth=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.42)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=segs, affect='EDGES')
    ob = finish_bm(name, bm, mat, parent, pos=center, smooth=smooth, uv_scale=uv_scale)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def cyl(name, center, r1, r2, depth, mat, parent, segs=16, rot=(0, 0, 0), uv_scale=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r1, radius2=r2, depth=depth)
    ob = finish_bm(name, bm, mat, parent, pos=center, smooth=True, uv_scale=uv_scale)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


# ---------------------------------------------------------------------------
# 房间空间布局（严格复刻图 4 布局：宽 X ∈ [-2.05, +2.05], 深 Y ∈ [-2.50, +2.50], 高 Z ∈ [0, 2.85]）
#   - 远端墙（入户门、洗手池、独立卫浴门）在 Y = -2.50（正面朝 -Y 对齐建筑出入口规范）
#   - 近端墙（室内相机背后）在 Y = +2.50
#   - 左侧墙（推拉窗 + 晾衣杆毛巾 + 深木单人床）在 X = -2.05
#   - 右侧墙（银灰小冰箱 + 暖木矮桌手机插座）在 X = +2.05
# ---------------------------------------------------------------------------
ROOM_W = 4.10
ROOM_D = 5.00
ROOM_H = 2.85
WALL_T = 0.14
X_L, X_R = -ROOM_W * 0.5, ROOM_W * 0.5
Y_FAR, Y_NEAR = -ROOM_D * 0.5, ROOM_D * 0.5

root = link('Home201Room')
shell = link('RoomShell', parent=root)

# 业务锚点（供 09-third-person-home.md 进屋站位与出门传送点对齐）
link('SpawnPoint', pos=(-0.10, 0.35, 0.0), parent=root)
link('DoorExitAnchor', pos=(-0.22, Y_FAR - 0.12, 0.0), parent=root)

# 1) 地坪（表面严格 Z = 0.000）+ 天花板 + 结构顶梁（图 4 经典城中村梁柱）
box('FloorSlab', (0.0, 0.0, -0.05), (ROOM_W + WALL_T * 2, ROOM_D + WALL_T * 2, 0.10), m_floor, shell, uv_scale=0.82)
box('CeilingSlab', (0.0, 0.0, ROOM_H + 0.06), (ROOM_W + WALL_T * 2, ROOM_D + WALL_T * 2, 0.12), m_ceil, shell)
# 顶部横梁与左侧纵梁（错开避免端面共面 Z-fighting）
box('BeamFront', (0.14, Y_FAR + 0.12, ROOM_H - 0.14), (ROOM_W - 0.28, 0.24, 0.28), m_wall, shell)
box('BeamLeft', (X_L + 0.14, 0.0, ROOM_H - 0.14), (0.28, ROOM_D, 0.28), m_wall, shell)
box('BeamMid', (0.14, 0.25, ROOM_H - 0.12), (ROOM_W - 0.28, 0.22, 0.24), m_wall, shell)
# 吸顶灯（中央柔和照明）
cyl('CeilingLampRing', (0.0, -0.40, ROOM_H - 0.03), 0.21, 0.21, 0.05, m_plastic_w, shell, segs=24)
cyl('CeilingLampGlow', (0.0, -0.40, ROOM_H - 0.052), 0.18, 0.18, 0.015, m_led_warm, shell, segs=24)

# 2) 右侧完整墙面 + 近端背墙 + 远端墙（留出入户门洞 X ∈ [-0.70, +0.26], Z ∈ [0, 2.48]）
box('WallRight', (X_R + WALL_T * 0.5, 0.0, ROOM_H * 0.5), (WALL_T, ROOM_D + WALL_T * 2, ROOM_H), m_wall, shell)
box('WallNear', (0.0, Y_NEAR + WALL_T * 0.5, ROOM_H * 0.5), (ROOM_W + WALL_T * 2, WALL_T, ROOM_H), m_wall, shell)

# 远端墙：左侧段（挂钥匙钩）+ 门上方墙垛 + 右侧湿区贴砖墙 + 卫生间独立隔间
box('WallFarLeft', (-1.375, Y_FAR - WALL_T * 0.5, ROOM_H * 0.5), (1.35, WALL_T, ROOM_H), m_wall, shell)
box('WallFarDoorTop', (-0.22, Y_FAR - WALL_T * 0.5, 2.665), (0.96, WALL_T, 0.37), m_wall, shell)
box('WallFarRight', (1.155, Y_FAR - WALL_T * 0.5, ROOM_H * 0.5), (1.79, WALL_T, ROOM_H), m_wall, shell)
# 湿区白瓷砖贴面（洗手盆背景）
box('WetAreaBackTile', (0.62, Y_FAR + 0.008, 1.32), (0.72, 0.016, 2.64), m_wet_tile, shell, uv_scale=1.1)

# 独立卫浴间围护（位于右远角 X ∈ [0.96, 2.05], Y ∈ [-2.50, -1.35]，门面朝向 +Y）
box('BathLeftWall', (0.98, -1.92, 1.32), (0.08, 1.16, 2.64), m_wet_tile, shell, uv_scale=1.0)
box('BathRoof', (1.535, -1.92, 2.64), (1.03, 1.158, 0.08), m_wall, shell)

# 左侧临街墙（留出推拉窗洞：Y ∈ [-1.65, +0.45], Z ∈ [1.18, 2.46]）
box('WallLeftBelowWin', (X_L - WALL_T * 0.5, 0.0, 0.59), (WALL_T, ROOM_D, 1.18), m_wall, shell)
box('WallLeftAboveWin', (X_L - WALL_T * 0.5, 0.0, 2.655), (WALL_T, ROOM_D, 0.39), m_wall, shell)
box('WallLeftFarPillar', (X_L - WALL_T * 0.5, -2.075, 1.82), (WALL_T, 0.85, 1.28), m_wall, shell)
box('WallLeftNearPillar', (X_L - WALL_T * 0.5, 1.475, 1.82), (WALL_T, 2.05, 1.28), m_wall, shell)

# 全屋墙脚灰色踢脚线（高 10cm）
box('SkirtLeft', (X_L + 0.008, 0.0, 0.05), (0.016, ROOM_D, 0.10), m_skirting, shell)
box('SkirtRight', (X_R - 0.008, 0.58, 0.05), (0.016, 3.84, 0.10), m_skirting, shell)
box('SkirtFarL', (-1.375, Y_FAR + 0.008, 0.05), (1.35, 0.016, 0.10), m_skirting, shell)
box('SkirtFarR', (0.62, Y_FAR + 0.014, 0.05), (0.72, 0.016, 0.10), m_skirting, shell)
box('SkirtNear', (0.0, Y_NEAR - 0.008, 0.05), (ROOM_W, 0.016, 0.10), m_skirting, shell)

# 3) 左侧铝合金推拉窗 + 室内防盗栅 + 不锈钢双晾衣杆与两块毛巾（图 4 左上）
win_y0, win_y1 = -1.65, 0.45
win_z0, win_z1 = 1.18, 2.46
win_yc = 0.5 * (win_y0 + win_y1)
win_zc = 0.5 * (win_z0 + win_z1)
win_w = win_y1 - win_y0
win_h = win_z1 - win_z0

# 窗外框与窗台
box('WinSill', (X_L - 0.04, win_yc, win_z0 - 0.015), (0.20, win_w + 0.04, 0.03), m_alu, shell)
box('WinTopFrame', (X_L - 0.04, win_yc, win_z1 - 0.025), (0.10, win_w, 0.05), m_alu, shell)
box('WinLeftFrame', (X_L - 0.04, win_y0 + 0.025, win_zc), (0.10, 0.05, win_h), m_alu, shell)
box('WinRightFrame', (X_L - 0.04, win_y1 - 0.025, win_zc), (0.10, 0.05, win_h), m_alu, shell)
# 两扇推拉中梃与横档 + 防盗横竖细杆 + 玻璃
for wy in (win_y0 + win_w * 0.34, win_y0 + win_w * 0.67):
    box(f'WinMullion_{wy:.2f}', (X_L - 0.03, wy, win_zc), (0.045, 0.04, win_h - 0.06), m_alu, shell)
box('WinTransom', (X_L - 0.03, win_yc, win_z1 - 0.36), (0.045, win_w - 0.06, 0.04), m_alu, shell)
for gz in (1.36, 1.56, 1.76):
    box(f'WinGuardH_{gz:.2f}', (X_L - 0.08, win_yc, gz), (0.016, win_w - 0.08, 0.016), m_alu, shell)
for gi in range(1, 9):
    gy = win_y0 + (gi / 9.0) * win_w
    box(f'WinGuardV_{gi}', (X_L - 0.08, gy, 1.54), (0.016, 0.016, 0.66), m_alu, shell)
box('WinGlassPane', (X_L - 0.05, win_yc, win_zc), (0.008, win_w - 0.08, win_h - 0.08), m_window_glass, shell)

# 窗内不锈钢双晾衣杆（挂灰、米两条柔顺毛巾）
for ri, (rx_off, rz) in enumerate([(0.075, 2.18), (0.145, 2.08)]):
    cyl(f'TowelRod_{ri}', (X_L + rx_off, win_yc + 0.05, rz), 0.012, 0.012, win_w + 0.16, m_chrome, shell, rot=(pi * 0.5, 0, 0))
    for end_y in (win_y0 - 0.02, win_y1 + 0.12):
        cyl(f'RodBracket_{ri}_{end_y:.2f}', (X_L + rx_off * 0.5, end_y, rz), 0.010, 0.010, rx_off + 0.01, m_chrome, shell, rot=(0, pi * 0.5, 0))

def make_hanging_towel(name, rod_x, yc, rod_z, width, drop, mat):
    bm = bmesh.new()
    segs_w = 12
    # 沿横杆垂下前后双片带柔褶毛巾
    profile = [
        (-0.018, -drop),
        (-0.016, -drop * 0.45),
        (-0.015, 0.0),
        (0.0, 0.016),
        (0.015, 0.0),
        (0.016, -drop * 0.48),
        (0.019, -drop * 0.94),
    ]
    rows = []
    for px, pz in profile:
        row = []
        for k in range(segs_w + 1):
            t = k / segs_w
            y = yc + (t - 0.5) * width
            wave = 0.007 * sin(t * pi * 3.5) * max(0.0, -pz / drop)
            row.append(bm.verts.new((rod_x + px + wave, y, rod_z + pz)))
        rows.append(row)
    for i in range(len(rows) - 1):
        for k in range(segs_w):
            bm.faces.new((rows[i][k], rows[i][k + 1], rows[i + 1][k + 1], rows[i + 1][k]))
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.005)
    finish_bm(name, bm, mat, shell, smooth=True, uv_scale=3.0)

make_hanging_towel('TowelGray', X_L + 0.145, -0.35, 2.08, 0.42, 0.62, m_towel_gray)
make_hanging_towel('TowelBeige', X_L + 0.145, -0.88, 2.08, 0.38, 0.56, m_towel_beige)


# ---------------------------------------------------------------------------
# 可交互套件 1：Interact_Bed（深胡桃木格栅单人床 + 绗缝被褥 + 枕头，靠左墙）
# ---------------------------------------------------------------------------
bed = link('Interact_Bed', pos=(-1.42, -0.45, 0.0), parent=root)
bw, bl = 1.14, 2.06
# 四只圆角床腿与床帮围框（精准接地 Z = 0）
for sx in (-1, 1):
    box(f'BedLegHead_{sx}', (-1.42 + sx * (bw * 0.5 - 0.03), -0.45 - bl * 0.5 + 0.03, 0.44), (0.06, 0.06, 0.88), m_walnut, bed, bevel=0.008)
    box(f'BedLegFoot_{sx}', (-1.42 + sx * (bw * 0.5 - 0.03), -0.45 + bl * 0.5 - 0.03, 0.24), (0.06, 0.06, 0.48), m_walnut, bed, bevel=0.008)
    box(f'BedSideRail_{sx}', (-1.42 + sx * (bw * 0.5 - 0.02), -0.45, 0.28), (0.04, bl - 0.08, 0.18), m_walnut, bed, bevel=0.006)
# 床头弧顶横梁 + 竖条格栅（图 4 经典深木竖栅床头）
box('BedHeadTop', (-1.42, -0.45 - bl * 0.5 + 0.03, 0.85), (bw, 0.055, 0.075), m_walnut, bed, bevel=0.012, segs=2)
box('BedHeadMid', (-1.42, -0.45 - bl * 0.5 + 0.03, 0.44), (bw - 0.08, 0.04, 0.06), m_walnut, bed, bevel=0.006)
for si in range(7):
    sx_pos = -1.42 + (-0.42 + si * 0.14)
    box(f'BedHeadSlat_{si}', (sx_pos, -0.45 - bl * 0.5 + 0.03, 0.64), (0.055, 0.024, 0.36), m_walnut, bed, bevel=0.004)
# 床尾板
box('BedFootBoard', (-1.42, -0.45 + bl * 0.5 - 0.03, 0.32), (bw, 0.055, 0.34), m_walnut, bed, bevel=0.010, segs=2)
# 床垫 + 蓬松圆角绗缝被褥 + 饱满枕头
box('BedMattress', (-1.42, -0.45, 0.42), (bw - 0.08, bl - 0.10, 0.18), m_sheet, bed, bevel=0.035, segs=3, smooth=True)
box('BedQuilt', (-1.41, -0.25, 0.47), (bw - 0.04, bl - 0.52, 0.14), m_quilt, bed, bevel=0.045, segs=3, uv_scale=1.4, smooth=True)
# 枕头（微凹鼓包枕）
bm_pil = bmesh.new()
bmesh.ops.create_uvsphere(bm_pil, u_segments=20, v_segments=14, radius=1.0)
for v in bm_pil.verts:
    v.co.x *= 0.36
    v.co.y *= 0.21
    v.co.z *= 0.085
    # 轻微枕面柔和压平
    v.co.z *= (0.88 + 0.12 * cos(v.co.x * 5.0))
finish_bm('BedPillow', bm_pil, m_pillow, bed, pos=(-1.42, -1.16, 0.565), smooth=True, uv_scale=2.0)


# ---------------------------------------------------------------------------
# 可交互套件 2：Interact_ExitDoor（深胡桃木入户防盗门 + 门顶铁艺亮窗）
# ---------------------------------------------------------------------------
door = link('Interact_ExitDoor', pos=(-0.22, Y_FAR, 0.0), parent=root)
# 门框（顶框夹于左右竖框之间，消除端角共面重叠）
box('DoorFrameL', (-0.70, Y_FAR + 0.01, 1.24), (0.06, 0.16, 2.48), m_walnut, door)
box('DoorFrameR', (0.26, Y_FAR + 0.01, 1.24), (0.06, 0.16, 2.48), m_walnut, door)
box('DoorFrameTop', (-0.22, Y_FAR + 0.01, 2.455), (0.90, 0.158, 0.05), m_walnut, door)
box('DoorTransomBar', (-0.22, Y_FAR + 0.01, 2.08), (0.90, 0.14, 0.05), m_walnut, door)
# 门扇（高 2.06m）+ 竖条门板线脚 + 银色执手锁
box('DoorLeaf', (-0.22, Y_FAR + 0.015, 1.03), (0.90, 0.055, 2.06), m_walnut, door, bevel=0.004)
for dx in (-0.48, -0.22, 0.04):
    box(f'DoorPanelUpper_{dx:.2f}', (dx, Y_FAR + 0.046, 1.48), (0.20, 0.012, 0.78), m_walnut, door, bevel=0.003)
    box(f'DoorPanelLower_{dx:.2f}', (dx, Y_FAR + 0.046, 0.52), (0.20, 0.012, 0.72), m_walnut, door, bevel=0.003)
box('DoorLockPlate', (-0.59, Y_FAR + 0.050, 0.98), (0.045, 0.014, 0.22), m_chrome, door, bevel=0.004)
cyl('DoorHandleAxis', (-0.59, Y_FAR + 0.075, 1.02), 0.010, 0.010, 0.045, m_chrome, door, rot=(pi * 0.5, 0, 0))
box('DoorHandleLever', (-0.535, Y_FAR + 0.095, 1.02), (0.125, 0.018, 0.022), m_chrome, door, bevel=0.005)
# 门顶方格铁艺亮窗
box('DoorTopGlass', (-0.22, Y_FAR + 0.01, 2.27), (0.88, 0.01, 0.34), m_window_glass, door)
for gx in np.linspace(-0.56, 0.12, 6):
    box(f'DoorTopGridV_{gx:.2f}', (float(gx), Y_FAR + 0.015, 2.27), (0.016, 0.018, 0.34), m_walnut, door)
for gz in (2.19, 2.34):
    box(f'DoorTopGridH_{gz:.2f}', (-0.22, Y_FAR + 0.015, gz), (0.88, 0.018, 0.016), m_walnut, door)


# ---------------------------------------------------------------------------
# 可交互套件 3：Interact_KeyHook（入户门左侧 5 钩金属钥匙架 + 钥匙 + 灯光开关）
# ---------------------------------------------------------------------------
key_hook = link('Interact_KeyHook', pos=(-1.12, Y_FAR + 0.02, 1.56), parent=root)
box('KeyRackBar', (-1.12, Y_FAR + 0.012, 1.58), (0.36, 0.016, 0.042), m_alu, key_hook, bevel=0.004)
for ki in range(5):
    kx = -1.26 + ki * 0.07
    cyl(f'KeyHookPin_{ki}', (kx, Y_FAR + 0.030, 1.572), 0.004, 0.004, 0.028, m_chrome, key_hook, rot=(pi * 0.5, 0, 0))
    if ki < 4:
        # 挂着 4 把金属钥匙
        cyl(f'KeyRing_{ki}', (kx, Y_FAR + 0.036, 1.545), 0.010, 0.010, 0.005, m_key_metal, key_hook, rot=(pi * 0.5, 0, 0))
        box(f'KeyBlade_{ki}', (kx, Y_FAR + 0.036, 1.505), (0.012, 0.004, 0.062), m_key_metal, key_hook)
# 门旁白色双开电灯开关
box('LightSwitch', (-0.90, Y_FAR + 0.008, 1.32), (0.086, 0.014, 0.086), m_plastic_w, shell, bevel=0.003)


# ---------------------------------------------------------------------------
# 可交互套件 4：Interact_Washbasin（白色陶瓷洗手盆 + 镀铬龙头 + 下水弯管 + 墙镜）
# ---------------------------------------------------------------------------
basin = link('Interact_Washbasin', pos=(0.62, Y_FAR + 0.24, 0.0), parent=root)
# 陶瓷洗手盆本体（外圆润梯形盆 + 内凹水盆）
box('BasinRim', (0.62, Y_FAR + 0.23, 0.84), (0.52, 0.42, 0.14), m_ceramic, basin, bevel=0.042, segs=3, smooth=True)
cyl('BasinTapBase', (0.62, Y_FAR + 0.08, 0.94), 0.020, 0.018, 0.11, m_chrome, basin)
cyl('BasinTapSpout', (0.62, Y_FAR + 0.14, 0.985), 0.011, 0.009, 0.13, m_chrome, basin, rot=(radians(72), 0, 0))
# 不锈钢下水 U 型弯管与立管（精准落地）
cyl('DrainVertical', (0.62, Y_FAR + 0.19, 0.64), 0.018, 0.018, 0.28, m_chrome, basin)
cyl('DrainPipeFloor', (0.68, Y_FAR + 0.11, 0.27), 0.018, 0.018, 0.54, m_chrome, basin)
cyl('DrainJoin', (0.65, Y_FAR + 0.15, 0.52), 0.018, 0.018, 0.11, m_chrome, basin, rot=(radians(52), radians(32), 0))
# 上方壁挂长方形镜子
box('MirrorFrame', (0.62, Y_FAR + 0.022, 1.56), (0.48, 0.022, 0.68), m_alu, basin, bevel=0.004)
box('MirrorGlass', (0.62, Y_FAR + 0.034, 1.56), (0.45, 0.006, 0.65), m_mirror, basin)


# ---------------------------------------------------------------------------
# 可交互套件 5：Interact_BathroomDoor（铝合金框磨砂玻璃独立卫浴门）
# ---------------------------------------------------------------------------
bath_door = link('Interact_BathroomDoor', pos=(1.48, -1.35, 0.0), parent=root)
# 外框与门扇（横框严密夹于竖框内侧，彻底消除角部共面黑块）
box('BathDoorFrameL', (1.06, -1.35, 1.18), (0.06, 0.08, 2.36), m_alu, bath_door)
box('BathDoorFrameR', (1.90, -1.35, 1.18), (0.06, 0.08, 2.36), m_alu, bath_door)
box('BathDoorFrameTop', (1.48, -1.35, 2.33), (0.78, 0.078, 0.06), m_alu, bath_door)
box('BathDoorFrameBot', (1.48, -1.35, 0.03), (0.78, 0.078, 0.06), m_alu, bath_door)
# 门扇铝框 + 中央大块磨砂玻璃 + 竖向拉手
box('BathLeafBorderL', (1.13, -1.34, 1.18), (0.07, 0.045, 2.24), m_alu, bath_door, bevel=0.004)
box('BathLeafBorderR', (1.83, -1.34, 1.18), (0.07, 0.045, 2.24), m_alu, bath_door, bevel=0.004)
box('BathLeafBorderT', (1.48, -1.34, 2.265), (0.63, 0.043, 0.07), m_alu, bath_door, bevel=0.004)
box('BathLeafBorderB', (1.48, -1.34, 0.11), (0.63, 0.043, 0.10), m_alu, bath_door, bevel=0.004)
box('BathFrostedGlass', (1.48, -1.34, 1.19), (0.64, 0.012, 2.08), m_frosted, bath_door)
cyl('BathHandle', (1.13, -1.29, 1.05), 0.009, 0.009, 0.22, m_chrome, bath_door)


# ---------------------------------------------------------------------------
# 可交互套件 6：Interact_Fridge（银灰拉丝双门小冰箱，靠右墙中段）
# ---------------------------------------------------------------------------
fridge = link('Interact_Fridge', pos=(1.71, -0.35, 0.0), parent=root)
# 四个防滑小底脚（Z = 0）+ 机身 + 上冷冻门 + 下冷藏门 + 隐藏扣手缝
for fx in (1.45, 1.96):
    for fy in (-0.61, -0.09):
        cyl(f'FridgeFoot_{fx:.2f}_{fy:.2f}', (fx, fy, 0.015), 0.022, 0.022, 0.03, m_fridge_seam, fridge)
box('FridgeBody', (1.72, -0.35, 0.69), (0.58, 0.56, 1.32), m_fridge, fridge, bevel=0.012, segs=2)
# 上小门（面向左过道 -X）
box('FridgeDoorTop', (1.415, -0.35, 1.12), (0.045, 0.555, 0.44), m_fridge, fridge, bevel=0.010, segs=2)
# 门缝分隔暗条
box('FridgeDoorGap', (1.425, -0.35, 0.89), (0.032, 0.54, 0.022), m_fridge_seam, fridge)
# 下大门
box('FridgeDoorBot', (1.415, -0.35, 0.46), (0.045, 0.555, 0.83), m_fridge, fridge, bevel=0.010, segs=2)


# ---------------------------------------------------------------------------
# 可交互套件 7：Interact_DeskPhone（暖木矮桌 + 智能手机 + 墙面充电器插头与电源线）
# ---------------------------------------------------------------------------
desk = link('Interact_DeskPhone', pos=(1.70, 0.92, 0.0), parent=root)
dw, dl, dh = 0.60, 1.16, 0.46
# 桌面与四只稳固木腿（精准接地 Z = 0）
box('DeskTop', (1.70, 0.92, dh - 0.022), (dw, dl, 0.044), m_desk_wood, desk, bevel=0.008, segs=2)
for sx in (-1, 1):
    for sy in (-1, 1):
        box(f'DeskLeg_{sx}_{sy}', (1.70 + sx * (dw * 0.5 - 0.05), 0.92 + sy * (dl * 0.5 - 0.06), (dh - 0.044) * 0.5),
            (0.055, 0.055, dh - 0.044), m_desk_wood, desk, bevel=0.004)
# 桌面下方纵横加固挡板
box('DeskApronL', (1.45, 0.92, dh - 0.075), (0.024, dl - 0.14, 0.065), m_desk_wood, desk)
box('DeskApronR', (1.95, 0.92, dh - 0.075), (0.024, dl - 0.14, 0.065), m_desk_wood, desk)

# 智能手机平放在矮桌上（交互主角）
box('DeskPhoneBody', (1.69, 0.84, dh + 0.005), (0.078, 0.162, 0.010), m_phone_body, desk, bevel=0.003, rot=(0, 0, radians(-18)))
box('DeskPhoneScreen', (1.69, 0.84, dh + 0.0105), (0.070, 0.150, 0.002), m_phone_screen, desk, rot=(0, 0, radians(-18)))

# 右侧墙面白色五孔插座 + 充电头 + 弯弧充电线连到手机
box('WallOutlet', (X_R - 0.008, 0.72, 0.66), (0.016, 0.10, 0.10), m_plastic_w, desk, bevel=0.003)
box('ChargerBlock', (X_R - 0.036, 0.72, 0.66), (0.044, 0.038, 0.042), m_plastic_w, desk, bevel=0.006)
bm_wire = bmesh.new()
wire_pts = [
    Vector((X_R - 0.056, 0.72, 0.66)),
    Vector((X_R - 0.10,  0.73, 0.58)),
    Vector((X_R - 0.14,  0.75, 0.49)),
    Vector((1.80,        0.77, dh + 0.008)),
    Vector((1.72,        0.78, dh + 0.006)),
]
w_rings = []
for idx, p in enumerate(wire_pts):
    tang = (wire_pts[min(idx + 1, len(wire_pts) - 1)] - wire_pts[max(idx - 1, 0)]).normalized()
    rot_m = tang.to_track_quat('Z', 'Y').to_matrix()
    ring = [bm_wire.verts.new(p + rot_m @ Vector((cos(k / 8 * tau) * 0.0028, sin(k / 8 * tau) * 0.0028, 0))) for k in range(8)]
    w_rings.append(ring)
for i in range(len(w_rings) - 1):
    for k in range(8):
        nk = (k + 1) % 8
        bm_wire.faces.new((w_rings[i][k], w_rings[i][nk], w_rings[i + 1][nk], w_rings[i + 1][k]))
finish_bm('ChargerCable', bm_wire, m_cord_dark, desk, smooth=True)


# ---------------------------------------------------------------------------
# 保存 .blend、按交互组合批、导出 GLB、重导校验与多视角渲染
# ---------------------------------------------------------------------------

def frame(camera, pos, aim, lens=26):
    camera.location = Vector(pos)
    camera.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'PERSP'
    camera.data.lens = lens


def studio(hide_near_wall=False):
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
    bg.inputs['Color'].default_value = (0.88, 0.92, 0.96, 1.0)
    bg.inputs['Strength'].default_value = 0.75
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    # 模拟窗外白昼自然天光 + 室内吸顶柔和补光（还原图 4 明亮通透的广州白昼出租屋光线）
    for name, pos, aim, energy, size, color in [
        ('WindowSun', (X_L - 0.65, -0.55, 1.85), (0.60, -0.55, 0.95), 420, 1.8, (1.0, 0.98, 0.94)),
        ('RoomFill', (0.0, 0.20, 2.55), (0.0, -0.60, 0.85), 140, 2.2, (1.0, 0.97, 0.90)),
        ('FarCornerFill', (0.45, -1.60, 2.45), (0.50, -2.20, 1.05), 65, 1.2, (0.98, 0.98, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam = add('Camera', bpy.data.cameras.new('Camera'))
    frame(cam, (0.06, 2.28, 1.38), (-0.06, -1.90, 1.12), lens=24)
    scene.camera = cam
    return cam


studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'home-201-room.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 按逻辑/交互节点合批网格（保持每个可交互家具独立可拾取！）
for group_node in [shell, bed, door, key_hook, basin, bath_door, fridge, desk]:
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

glb = out / 'home-201-room.glb'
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

# 地坪顶面为 Z = 0（地板厚 10cm 向下延伸至 -0.10，记录完整 bbox 与地坪基准）
report = {
    'asset_id': 'gz-home-201-room',
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(o.data.loop_triangles) for o in meshes),
    'meshes': len(meshes),
    'materials': sorted({m.name for o in meshes for m in o.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'floor_walkable_z_m': 0.0,
    'pivots_blender_world_m': {
        o.name: {
            'parent': o.parent.name if o.parent else None,
            'xyz': [round(v, 5) for v in o.matrix_world.translation],
        }
        for o in objects if o.type == 'EMPTY'
    },
}
(out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('Home201Room output:', out, json.dumps(report), flush=True)

cam = studio()
# 视角 1：完全复刻图 4 广角平视室内全景（站在房尾看整间 201 室）
frame(cam, (0.08, 2.26, 1.38), (-0.05, -2.00, 1.10), lens=23)
scene.render.filepath = str(out / 'interior-main.png')
bpy.ops.render.render(write_still=True)

# 视角 2：从床头侧斜看右侧冰箱 + 矮桌手机 + 卫浴门洗手池
frame(cam, (-1.60, 1.95, 1.48), (1.25, -1.10, 0.95), lens=28)
scene.render.filepath = str(out / 'interior-right.png')
bpy.ops.render.render(write_still=True)

# 视角 3：站在门边回头斜看单人床、推拉窗毛巾与矮桌
frame(cam, (0.65, -2.05, 1.46), (-0.85, 0.55, 0.85), lens=26)
scene.render.filepath = str(out / 'interior-bed-window.png')
bpy.ops.render.render(write_still=True)
