'''在 Blender 后台生成粤 A 新能源网约车第一人称高质感精模驾驶舱（gz-car-cockpit v004）。

全面重塑观感（对齐现代广汽埃安 / 极简新能源纯电座舱）：
- 内嵌程序化深炭黑微粒真皮 PBR 法线贴图 + 暗钛拉丝铝饰条 + 贯通式柔和青蓝座舱氛围灯带，告别塑料块面感；
- 完整环抱式侧门饰板、加宽贴边双 A 柱、顶棚眉梁与左右外后视镜，彻底消除第一人称视野边缘露白缝隙；
- 精巧无框内后视镜上移至风挡顶端（Z=1.69m），不遮挡红绿灯与前方主视野；
- 方向盘适度下移（Z=1.068m）与悬浮宽屏液晶仪表（ClusterFace，Z=1.155m）错落对齐，时速读数完整落于方向盘上拱视野内，零遮挡；
- 中控 16:10 轻薄悬浮横屏（NavScreenFace）右移微倾 8° 面向主驾，与方向盘留出优雅间距。
'''

import json
import shutil
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]
base = REPO / '.data/art/gz-car-cockpit'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
ver_str = f'v{version:03}'
out = base / ver_str
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def _pack_image(name, rgb, colorspace='sRGB'):
    h, w, c = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :c] = rgb
    flipped = np.flipud(np.clip(rgba, 0.0, 1.0))
    img = bpy.data.images.new(name, width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(flipped.ravel())
    img.pack()
    return img


def _height_to_normal(height, strength=1.1):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def leather_material(name, hex_c, roughness=0.56, bump=0.18, seed=17):
    """生成细腻软质搪塑/真皮微粒 PBR 材质（带柔和皮纹法线，近看有质感且无噪点）。"""
    size = 128
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.5, 0.16, (size, size)).astype(np.float32)
    # 轻微高斯平滑形成细腻荔枝皮纹
    smooth = (
        noise * 0.40
        + np.roll(noise, 1, 0) * 0.15 + np.roll(noise, -1, 0) * 0.15
        + np.roll(noise, 1, 1) * 0.15 + np.roll(noise, -1, 1) * 0.15
    )
    height = np.clip(smooth, 0.0, 1.0)
    base = np.array([int(hex_c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)
    color = np.clip(base[None, None, :] * (0.93 + 0.12 * height[:, :, None]), 0.0, 1.0)
    normal = _height_to_normal(height, strength=0.85)

    img_c = _pack_image(f'{name}_C', color, 'sRGB')
    img_n = _pack_image(f'{name}_N', normal, 'Non-Color')

    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.03
    bsdf.inputs['Roughness'].default_value = roughness
    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = img_n
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = bump
    nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return m


def material(name, color, metallic=0.0, roughness=0.5, glow=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if glow:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


dash_upper = leather_material('DashGraphiteLeather', '181C23', roughness=0.58, bump=0.20, seed=11)
dash_mid = leather_material('DashSlateSoft', '2A313D', roughness=0.52, bump=0.16, seed=23)
dash_stitch = leather_material('DashAlcantara', '222730', roughness=0.72, bump=0.22, seed=37)
pillar_fabric = leather_material('PillarHeadlinerDark', '1F242C', roughness=0.78, bump=0.14, seed=41)
satin_titanium = material('SatinTitanium', '8D98A6', 0.84, 0.26)
piano_black = material('PianoBlackBezel', '0D1015', 0.14, 0.10)
leather_wheel = leather_material('SteeringLeather', '14171D', roughness=0.44, bump=0.22, seed=53)
ambient_cyan = material('AmbientStripCyan', '29D6C8', 0.05, 0.22, glow=1.65)
orange_mark = material('SteeringCenterMark', 'E57D32', 0.08, 0.34)
mirror_glass = material('MirrorReflective', '6E7E8D', 0.92, 0.06)
screen_cluster = material('ClusterScreenBlack', '08131E', 0.10, 0.10, glow=0.22)
screen_nav = material('NavScreenBlack', '0A1520', 0.10, 0.10, glow=0.20)
hood_paint = material('HoodPearlSilver', 'CDD6E0', 0.28, 0.26)
vent_slat = material('VentDarkSlat', '101319', 0.18, 0.45)


def link(name, data=None, pos=(0, 0, 0), parent=None, local=False):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    if local:
        ob.location = Vector(pos)
    else:
        ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.04
        bpy.context.view_layer.update()
    return ob


root = link('CarCockpit')
# 方向盘枢轴适度下沉至 Z=1.068m，与上方仪表盘形成自然错落，完全不遮挡时速数字
steer_mount = link('SteeringMount', pos=(0.38, -0.60, 1.068), parent=root)
steer_mount.rotation_euler.x = -0.26
bpy.context.view_layer.update()
steer_pivot = link('SteeringWheel', pos=(0, 0, 0), parent=steer_mount, local=True)


def mesh(name, verts, faces, mat, parent=root, pos=(0, 0, 0), smooth=False, uvs=None, local=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    uv_layer = data.uv_layers.new(name='UVMap')
    if uvs:
        for poly in data.polygons:
            for loop_idx in poly.loop_indices:
                v_idx = data.loops[loop_idx].vertex_index
                uv_layer.data[loop_idx].uv = uvs[v_idx]
    else:
        for poly in data.polygons:
            for loop_idx in poly.loop_indices:
                v = data.vertices[data.loops[loop_idx].vertex_index].co
                uv_layer.data[loop_idx].uv = (v.x * 3.5 + v.y * 2.0, v.z * 3.5 + v.y * 2.0)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent, local=local)


def box(name, center, size, mat, radius=0.0, parent=root, rot=(0, 0, 0), steps=2, local=False):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    ob = mesh(
        name,
        verts,
        [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        mat,
        parent,
        center,
        local=local,
    )
    if radius:
        bev = ob.modifiers.new('Bevel', 'BEVEL')
        bev.width = min(radius, a * 0.94, b * 0.94, c * 0.94)
        bev.segments = steps
    ob.rotation_euler = rot
    return ob


def rod(name, p, q, r, mat, parent=root, n=14, local=False):
    p, q = Vector(p), Vector(q)
    rot = (q - p).to_track_quat('Z', 'Y')
    ring = [rot @ Vector((r * cos(tau * i / n), r * sin(tau * i / n), 0)) for i in range(n)]
    verts = [v + p for v in ring] + [v + q for v in ring]
    faces = []
    for i in range(n):
        t = (i + 1) % n
        faces.append((i, t, n + t, n + i))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range(n, 2 * n)))
    ob = mesh(name, verts, faces, mat, parent, smooth=True, local=local)
    ob.data.polygons[-1].use_smooth = False
    ob.data.polygons[-2].use_smooth = False
    return ob


def surface(name, rings, mat, parent=root, closed=False, local=False):
    n, k = len(rings[0]), len(rings)
    faces = []
    for j in range(k if closed else k - 1):
        a, b = j * n, ((j + 1) % k) * n
        for i in range(n):
            t = (i + 1) % n
            faces.append((a + i, a + t, b + t, b + i))
    if not closed:
        faces.extend([tuple(reversed(range(n))), tuple(range((k - 1) * n, k * n))])
    return mesh(name, [v for r in rings for v in r], faces, mat, parent, smooth=True, local=local)


# 1. 低趴流线前机盖轮廓（微微带筋线，不挡近处路面）+ 黑色雨刮导流槽
box('HoodCenter', (0.0, -1.66, 0.92), (1.42, 1.12, 0.06), hood_paint, 0.025, rot=(0.055, 0, 0), steps=2)
for sx in (-1, 1):
    box(f'HoodFender_{sx}', (sx * 0.74, -1.60, 0.94), (0.28, 1.06, 0.07), hood_paint, 0.03, rot=(0.06, sx * -0.08, 0), steps=2)
box('WiperCowl', (0.0, -1.14, 0.985), (1.84, 0.16, 0.05), vent_slat, 0.015, steps=1)

# 2. 环抱式分层现代纯电中控台（深炭黑真皮上台面 + 纤细青蓝氛围光带 + 暗钛拉丝铝贯通风口 + 深石板软包）
box('DashTopPad', (0.0, -0.94, 1.028), (1.84, 0.48, 0.085), dash_upper, 0.036, rot=(0.045, 0, 0), steps=3)
# 贯通空调风口深邃黑槽 + 上下暗钛金属饰条 + 柔和青蓝氛围细线
box('DashVentSlot', (0.0, -0.73, 0.980), (1.74, 0.08, 0.032), vent_slat, 0.008, steps=1)
box('DashTitaniumTop', (0.0, -0.702, 0.998), (1.76, 0.020, 0.009), satin_titanium, 0.003, steps=1)
box('DashAmbientLine', (0.0, -0.696, 0.964), (1.74, 0.014, 0.006), ambient_cyan, 0.002, steps=1)
box('DashMidSoft', (0.0, -0.78, 0.912), (1.80, 0.24, 0.095), dash_mid, 0.028, steps=2)
box('DashLower', (0.0, -0.84, 0.760), (1.78, 0.30, 0.240), dash_upper, 0.022, steps=2)

# 主驾仪表前方极简低矮曲面底座（取消笨重方盒遮光罩，呈现现代新能源悬浮无框仪表质感）
box('ClusterStand', (0.38, -0.875, 1.055), (0.24, 0.08, 0.045), dash_upper, 0.010, steps=1)

# 环抱式中控扶手岛台 + 无线充电板
box('CenterConsoleBase', (0.0, -0.45, 0.65), (0.34, 0.92, 0.28), dash_upper, 0.028, steps=2)
box('ConsoleTrimL', (0.155, -0.46, 0.795), (0.022, 0.80, 0.016), satin_titanium, 0.006, steps=1)
box('ConsoleTrimR', (-0.155, -0.46, 0.795), (0.022, 0.80, 0.016), satin_titanium, 0.006, steps=1)
box('ArmrestLid', (0.0, -0.10, 0.815), (0.28, 0.44, 0.072), dash_mid, 0.026, steps=2)

# 3. 完整左右门板窗台 + 外后视镜轮廓 + 紧贴边角的深色 A 柱与顶棚眉梁（自然收边无杂乱块体）
for sx in (-1, 1):
    # 车门上沿包裹一直延伸至 A 柱根部，堵死左右下方空洞
    box(f'DoorUpper_{sx}', (sx * 0.91, -0.46, 0.955), (0.14, 1.24, 0.20), dash_upper, 0.028, steps=2)
    box(f'DoorAmbient_{sx}', (sx * 0.845, -0.48, 0.960), (0.012, 0.86, 0.006), ambient_cyan, 0.002, steps=1)
    box(f'DoorArmrest_{sx}', (sx * 0.86, -0.34, 0.80), (0.12, 0.72, 0.08), dash_mid, 0.022, steps=2)
    # 外扩流线深色 A 柱（宽厚贴边、斜向自然过渡至车顶）
    rod(f'APillar_{sx}', (sx * 0.93, -1.04, 1.01), (sx * 0.88, -0.48, 1.72), 0.032, pillar_fabric, n=12)
    # 侧窗上沿深色车顶纵梁（防止顶角露空）
    box(f'RoofRail_{sx}', (sx * 0.89, -0.22, 1.73), (0.11, 0.72, 0.08), pillar_fabric, 0.02, steps=1)
    # 车外流线双色后视镜（从车内可自然余光瞥见，增强实车沉浸感）
    box(f'WingMirrorArm_{sx}', (sx * 1.00, -0.96, 1.06), (0.14, 0.06, 0.035), piano_black, 0.01, steps=1)
    box(f'WingMirrorShell_{sx}', (sx * 1.10, -0.95, 1.10), (0.17, 0.09, 0.10), hood_paint, 0.025, steps=2)
    box(f'WingMirrorGlass_{sx}', (sx * 1.10, -0.90, 1.10), (0.14, 0.010, 0.082), mirror_glass, 0.008, steps=1)

# 顶棚宽眉梁（压住前风挡上沿，与 A 柱无缝相接）+ 精巧无框内后视镜（抬高至 Z=1.685 不挡路口红绿灯）
box('RoofHeader', (0.0, -0.48, 1.77), (1.84, 0.26, 0.075), pillar_fabric, 0.022, steps=2)
box('OverheadConsole', (0.0, -0.50, 1.735), (0.18, 0.14, 0.032), dash_upper, 0.012, steps=1)
rod('MirrorStalk', (0.0, -0.62, 1.74), (0.0, -0.65, 1.695), 0.007, piano_black, n=8)
box('RearviewMirrorCase', (0.0, -0.662, 1.685), (0.185, 0.016, 0.046), piano_black, 0.010, steps=2)
box('RearviewMirrorGlass', (0.0, -0.653, 1.685), (0.175, 0.005, 0.038), mirror_glass, 0.005, steps=1)

# 4. 方向盘后方宽屏悬浮液晶仪表盘（ClusterFace 精准对准方向盘上拱视野，零遮挡）
box('ClusterBody', (0.38, -0.865, 1.132), (0.34, 0.018, 0.122), piano_black, 0.008, steps=2)
box('ClusterRim', (0.38, -0.868, 1.132), (0.346, 0.012, 0.128), satin_titanium, 0.005, steps=1)
cw, ch = 0.160, 0.054
cy = -0.854
c_verts = [
    (0.38 + cw, cy, 1.132 - ch),
    (0.38 - cw, cy, 1.132 - ch),
    (0.38 - cw, cy, 1.132 + ch),
    (0.38 + cw, cy, 1.132 + ch),
]
c_uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
cluster_face_ob = mesh('ClusterFace', c_verts, [(0, 1, 2, 3)], screen_cluster, root, uvs=c_uvs)

# 5. 中控 16:10 轻薄悬浮横屏（右移至 X=-0.08，微倾 8° 面向主驾，超窄黑边）
nav_angle = radians(-8.0)
nav_cx, nav_cy, nav_cz = -0.09, -0.785, 1.120
box('NavScreenStand', (nav_cx, nav_cy - 0.03, 1.032), (0.12, 0.06, 0.055), dash_upper, 0.008, steps=1)
box('NavScreenBody', (nav_cx, nav_cy, nav_cz), (0.340, 0.016, 0.205), piano_black, 0.008, rot=(0, 0, nav_angle), steps=2)
box('NavScreenRim', (nav_cx, nav_cy - 0.003, nav_cz), (0.346, 0.010, 0.211), satin_titanium, 0.005, rot=(0, 0, nav_angle), steps=1)

nw, nh = 0.162, 0.094
ca, sa = cos(nav_angle), sin(nav_angle)


def nav_pt(lx, ly, lz):
    return (nav_cx + lx * ca - ly * sa, nav_cy + lx * sa + ly * ca, nav_cz + lz)


n_verts = [
    nav_pt(nw, 0.010, -nh),
    nav_pt(-nw, 0.010, -nh),
    nav_pt(-nw, 0.010, nh),
    nav_pt(nw, 0.010, nh),
]
n_uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
nav_face_ob = mesh('NavScreenFace', n_verts, [(0, 1, 2, 3)], screen_nav, root, uvs=n_uvs)

# 转向柱管壳与精致拨杆
rod('SteerColumn', (0.38, -0.84, 1.022), (0.38, -0.63, 1.060), 0.048, dash_upper, n=14)
rod('TurnStalkL', (0.42, -0.69, 1.065), (0.54, -0.69, 1.085), 0.008, piano_black, n=8)
rod('WiperStalkR', (0.34, -0.69, 1.065), (0.22, -0.69, 1.085), 0.008, piano_black, n=8)

# 6. 精致运动三辐平底真皮方向盘（修长利落，中央气囊盖收紧不挡仪表）
rim_rings = []
N_SEG = 40
N_TUBE = 12
R_WHEEL = 0.168
R_GRIP = 0.0165
for i in range(N_SEG):
    a = tau * i / N_SEG
    cx = R_WHEEL * cos(a)
    cz = R_WHEEL * sin(a)
    if cz < -0.142:
        cz = -0.142 + (cz + 0.142) * 0.25
    center_pt = Vector((cx, 0.0, cz))
    rad_dir = Vector((cx, 0.0, cz)).normalized()
    y_dir = Vector((0.0, 1.0, 0.0))
    ring_pts = [center_pt + R_GRIP * (cos(tau * j / N_TUBE) * rad_dir + sin(tau * j / N_TUBE) * y_dir) for j in range(N_TUBE)]
    rim_rings.append(ring_pts)
surface('WheelRim', rim_rings, leather_wheel, parent=steer_pivot, closed=True, local=True)

# 顶部极简贴合细回正标（紧贴轮缘不凸出）+ 紧凑圆形气囊盖 + 暗钛三辐骨架
box('WheelTopMark', (0.0, 0.0, R_WHEEL), (0.011, 0.033, 0.033), orange_mark, 0.003, parent=steer_pivot, steps=1, local=True)
box('WheelHubPad', (0.0, 0.014, -0.012), (0.112, 0.048, 0.092), leather_wheel, 0.024, parent=steer_pivot, steps=3, local=True)
box('WheelBadgeRing', (0.0, 0.038, -0.012), (0.036, 0.006, 0.022), satin_titanium, 0.004, parent=steer_pivot, steps=1, local=True)
for sx in (-1, 1):
    box(f'SpokeHoriz_{sx}', (sx * 0.102, 0.004, -0.012), (0.112, 0.022, 0.030), dash_stitch, 0.007, parent=steer_pivot, steps=1, local=True)
    box(f'SpokeBtnPod_{sx}', (sx * 0.096, 0.013, -0.012), (0.052, 0.014, 0.024), piano_black, 0.004, parent=steer_pivot, steps=1, local=True)
    box(f'SpokeSilverTrim_{sx}', (sx * 0.102, 0.014, -0.026), (0.092, 0.007, 0.006), satin_titanium, 0.002, parent=steer_pivot, steps=1, local=True)
    rod(f'SpokeBotLeg_{sx}', (sx * 0.038, 0.004, -0.050), (sx * 0.028, 0.002, -0.138), 0.0095, satin_titanium, parent=steer_pivot, n=8, local=True)
rod('SpokeBotBar', (-0.030, 0.002, -0.134), (0.030, 0.002, -0.134), 0.0095, satin_titanium, parent=steer_pivot, n=8, local=True)


# 7. 棚拍（对齐最新第一人称眼点）+ 导出 GLB + 自动发布入库
def frame(camera, pos, aim, lens=28):
    camera.location = Vector(pos)
    camera.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'PERSP'
    camera.data.lens = lens


def studio():
    sg = bpy.data.collections.new('Studio')
    scene.collection.children.link(sg)

    def add(name, data, pos=(0, 0, 0)):
        ob = bpy.data.objects.new(name, data)
        sg.objects.link(ob)
        ob.location = pos
        return ob

    world = bpy.data.worlds.new('Sky')
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.52, 0.62, 0.74, 1.0)
    bg.inputs['Strength'].default_value = 0.95
    scene.world = world
    scene.render.engine = 'BLENDER_EEVEE'
    scene.view_settings.view_transform = 'AgX'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'
    for name, pos, energy, size in [
        ('Key', (0.3, 0.6, 2.2), 180, 2.2),
        ('Fill', (-1.4, 0.3, 1.6), 95, 1.8),
        ('FrontFill', (0.0, -2.2, 2.0), 130, 2.0),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size = energy, size
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0.0, -0.75, 1.05)) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    cam = add('Camera', bpy.data.cameras.new('Camera'))
    frame(cam, (0.38, -0.02, 1.385), (0.33, -4.0, 1.18), lens=19)
    scene.camera = cam
    return cam


parts = list(scene.objects)
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'car-cockpit.blend'))


def select(objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


# 1) 合批静态壳体（保留 ClusterFace、NavScreenFace 独立供运行时贴图；保留 SteeringWheel 子树独立旋转）
static_meshes = [
    ob for ob in parts
    if ob.type == 'MESH' and ob.parent == root and ob not in (cluster_face_ob, nav_face_ob)
]
select(static_meshes)
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
for ob in static_meshes:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
bpy.ops.object.join()
bpy.context.object.name = 'CockpitStatic'

# 2) 合批方向盘内部零件到单个网格（保持挂在 SteeringWheel 下）
wheel_meshes = [ob for ob in steer_pivot.children if ob.type == 'MESH']
select(wheel_meshes)
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
for ob in wheel_meshes:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
bpy.ops.object.join()
bpy.context.object.name = 'SteeringWheel_Mesh'

glb = out / 'car-cockpit.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 重导入 GLB 校验、出图并自动发布至 client/public/models/gz-car-cockpit/<ver>/near.glb
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()
meshes = [ob for ob in scene.objects if ob.type == 'MESH']
for ob in meshes:
    ob.data.calc_loop_triangles()
pts = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in pts) for i in range(3)]
hi = [max(p[i] for p in pts) for i in range(3)]
dim = [round(b - a, 4) for a, b in zip(lo, hi)]
report = {
    'asset_id': 'gz-car-cockpit',
    'version': ver_str,
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'meshes': len(meshes),
    'mesh_names': sorted(ob.name for ob in meshes),
    'pivots': sorted(ob.name for ob in scene.objects if ob.type == 'EMPTY'),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': dim,
}
(out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

pub_dir = REPO / 'client/public/models/gz-car-cockpit' / ver_str
pub_dir.mkdir(parents=True, exist_ok=True)
shutil.copy2(glb, pub_dir / 'near.glb')

# 同步更新 manifest.json 中 gz-car-cockpit 版本
manifest_path = REPO / 'client/public/models/manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
manifest['assets']['gz-car-cockpit'] = {
    'version': ver_str,
    'role': 'vehicle.taxi_cockpit',
    'near': f'/models/gz-car-cockpit/{ver_str}/near.glb',
    'dimensions_m': [round(dim[0], 2), round(dim[2], 2), round(dim[1], 2)],
}
manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('CarCockpit published:', ver_str, report, flush=True)

cam = studio()
scene.render.filepath = str(out / 'driver-pov.png')
bpy.ops.render.render(write_still=True)
