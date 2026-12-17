'''在 Blender 后台生成 03 号九号长续航款外卖踏板车（gz-scooter-03）。
对齐参考图 .data/art/references/vehicles/gz-scooter-03-ref-v1.png 与 docs/blender-agent-guide.md 规范：
- 单位米制，正面朝 -Y，顶部朝 +Z，最低点落地 Z ≈ 0
- 完整复用 gz-scooter-02 的 7 个运动枢轴（Scooter03 / Steering / FrontWheel / RearWheel / Stand / CargoBox / Lid）
  与 5 个骑手挂点（Seat / Grip.L / Grip.R / Foot.L / Foot.R）
- 同时导出高精样车 scooter-03.glb 与运行时轻量化版 scooter-03-near.glb（<= 25,000 面）
'''

import json
from math import cos, exp, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-scooter-03'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

# 长续航版采用高抓地力宽胎与略微加长轴距，轮胎外径与接地精准控制为 Z=0
RADIUS = 0.236
FRONT, REAR = -0.655, 0.645
SIDES = (-1, 1)


def material(name, color, metallic=0.0, roughness=0.45, glow=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba[:3] + (alpha,)
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if alpha < 1.0:
        shader.inputs['Alpha'].default_value = alpha
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
    if glow:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


# 深海蓝灰 + 哑光银灰双色金属漆拼色（对齐参考图 gz-scooter-03-ref-v1.png）
blue_paint = material('Deep ocean slate', '384F60', 0.56, 0.34)
silver_paint = material('Matte silver metallic', 'A6ACB2', 0.62, 0.32)
trim = material('Graphite satin', '24272B', 0.28, 0.42)
black = material('Moulded plastic', '16171A', 0.08, 0.48)
rubber = material('Wide tyre rubber', '1B1C1F', 0.0, 0.76)
seat_dark = material('Seat vinyl dark', '242528', 0.02, 0.56)
seat_grey = material('Seat vinyl grey', '565A62', 0.02, 0.58)
alloy = material('Rack silver alloy', '8D949C', 0.78, 0.28)
chrome = material('Aluminium', 'C4CFD6', 0.86, 0.20)
mirror = material('Mirror', 'A7C1D3', 0.88, 0.12)
glass = material('Headlight lens', '0B141E', 0.22, 0.10)
smoke_screen = material('Smoked windshield', '1D232A', 0.08, 0.12, alpha=0.58)
gold = material('Yellow oxford', 'F5BD00', 0.0, 0.78)
webbing = material('Woven tape', '181719', 0.0, 0.82)
amber = material('Amber reflector', 'E98C0A', 0.22, 0.30, 0.15)
red = material('Stop lens', 'FF202C', 0.14, 0.23, 1.15)
led = material('Daylight LED', 'E4F3FF', 0.10, 0.16, 3.0)
lcd_glow = material('HD cluster screen', '1B3A4B', 0.12, 0.18, 0.45)
silver = material('Reflective tape', 'CFD2D5', 0.28, 0.44)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    # 制作时统一使用整车世界坐标，自动换算为父枢轴局部坐标
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.035
        bpy.context.view_layer.update()
    return ob


# 核心运动枢轴命名严格对齐 scooter_02 与 client/drive3d/scene3d.ts
root = link('Scooter03')
steer = link('Steering', pos=(0, -0.455, 0.93), parent=root)
front = link('FrontWheel', pos=(0, FRONT, RADIUS), parent=steer)
rear = link('RearWheel', pos=(0, REAR, RADIUS), parent=root)
stand = link('Stand', pos=(0, 0.265, 0.162), parent=root)
Y = 0.775
cargo = link('CargoBox', pos=(0, Y, 0.728), parent=root)
lid = link('Lid', pos=(0, Y + 0.245, 1.092), parent=cargo)


def mesh(name, verts, faces, mat, parent=root, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for face in data.polygons:
            face.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=root, tilt=0.0, steps=3, rot_z=0.0, rot_y=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    ob = mesh(
        name,
        verts,
        [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        mat,
        parent,
        center,
    )
    if radius:
        bevel = ob.modifiers.new('Soft edges', 'BEVEL')
        bevel.width = min(radius, a * 0.98, b * 0.98, c * 0.98)
        bevel.segments = steps
        bevel.harden_normals = True
    ob.rotation_euler = (tilt, rot_y, rot_z)
    return ob


def surface(name, rings, mat, parent=root, closed=False):
    n, k = len(rings[0]), len(rings)
    faces = []
    for j in range(k if closed else k - 1):
        a, b = j * n, ((j + 1) % k) * n
        for i in range(n):
            t = (i + 1) % n
            faces.append((a + i, a + t, b + t, b + i))
    if not closed:
        faces.extend([tuple(reversed(range(n))), tuple(range((k - 1) * n, k * n))])
    ob = mesh(name, [v for ring in rings for v in ring], faces, mat, parent, smooth=True)
    if not closed:
        for i in (-1, -2):
            ob.data.polygons[i].use_smooth = False
    return ob


def signed(x, p):
    return abs(x) ** p * (1 if x >= 0 else -1)


def shell(name, sections, mat, parent=root, power=0.70, n=32):
    loop = [(signed(cos(tau * i / n), power), signed(sin(tau * i / n), power)) for i in range(n)]
    return surface(name, [[(a * x, y + b * t, z) for x, t in loop] for z, y, a, b in sections], mat, parent)


def rod(name, p, q, r, mat, parent=root, n=12):
    p, q = Vector(p), Vector(q)
    rot = (q - p).to_track_quat('Z', 'Y')
    ring_pts = [rot @ Vector((r * cos(tau * i / n), r * sin(tau * i / n), 0)) for i in range(n)]
    return surface(name, [[v + c for v in ring_pts] for c in (p, q)], mat, parent)


def tube(name, points, r, mat, parent=root, n=8):
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        tangent = (pts[min(i + 1, len(pts) - 1)] - pts[max(0, i - 1)]).normalized()
        u = tangent.orthogonal().normalized() if i == 0 else (u - u.dot(tangent) * tangent).normalized()
        v = tangent.cross(u)
        rings.append([p + r * (cos(tau * j / n) * u + sin(tau * j / n) * v) for j in range(n)])
    return surface(name, rings, mat, parent)


def ring(name, center, radius, thickness, mat, parent, axis='X', count=48, sections=8):
    c = Vector(center)
    rot = Vector((0, 0, 1)).rotation_difference(Vector((1, 0, 0) if axis == 'X' else (0, -1, 0)))
    loops = []
    for j in range(sections):
        a = tau * j / sections
        d = radius + thickness * cos(a)
        loops.append([c + rot @ Vector((d * cos(tau * i / count), d * sin(tau * i / count), thickness * sin(a))) for i in range(count)])
    return surface(name, loops, mat, parent, True)


def oval(name, center, radii, mat, parent=root, tilt=0.0, power=0.78, n=20):
    rx, ry, rz = radii
    sections = []
    for j in range(1, 12):
        a = pi * (j / 12 - 0.5)
        sections.append((rz * signed(sin(a), power), 0, rx * cos(a) ** power, ry * cos(a) ** power))
    ob = shell(name, sections, mat, parent, power, n)
    ob.location += Vector(center)
    ob.rotation_euler.x = tilt
    return ob


# 1. 高抓地力宽胎轮组与碟刹（长续航宽胎截面 0.056m，总外径 0.472m 落地 Z=0）
def wheel(y, pivot, support):
    z = RADIUS

    def axle(x1, x2, radius, mat, parent=pivot):
        rod('Axle', (x1, y, z), (x2, y, z), radius, mat, parent, 28)

    ring('Tyre', (0, y, z), RADIUS - 0.056, 0.056, rubber, pivot, count=56, sections=14)
    ring('Cast rim', (0, y, z), 0.144, 0.020, trim, pivot, count=40, sections=10)
    for s in SIDES:
        ring('Bead', (s * 0.042, y, z), 0.153, 0.0045, black, pivot, count=36, sections=5)
        ring('Rim lip', (s * 0.025, y, z), 0.142, 0.0032, alloy, pivot, count=36, sections=5)
        # 宽胎排水花纹块
        for i in range(28):
            path = []
            for j in range(4):
                a = tau * (i + 0.25 * s) / 28 + 0.007 * j * j
                b = 0.05 + j * 0.36
                r = (RADIUS - 0.056) + 0.0554 * cos(b)
                path.append((s * 0.055 * sin(b), y + r * cos(a), z + r * sin(a)))
            tube('Tread', path, 0.0017, black, pivot, 4)

    axle(-0.048, 0.048, 0.048, trim)
    if pivot == rear:
        axle(-0.046, 0.046, 0.124, trim)
        for s in SIDES:
            ring('Motor trim', (s * 0.047, y, z), 0.104, 0.0035, alloy, pivot, count=32, sections=5)
        # 后轮同步配置打孔刹车盘
        axle(0.052, 0.058, 0.096, chrome)
    else:
        for i in range(5):
            a = tau * i / 5 + 0.22
            for d in SIDES:
                rod(
                    'Split spoke',
                    (d * 0.014, y + 0.032 * cos(a), z + 0.032 * sin(a)),
                    (d * 0.014, y + 0.145 * cos(a + d * 0.04), z + 0.145 * sin(a + d * 0.04)),
                    0.0115,
                    trim,
                    pivot,
                    8,
                )
        # 前轮大尺寸多孔通风刹车盘 + 双活塞卡钳
        axle(0.054, 0.060, 0.108, chrome)
        axle(0.060, 0.063, 0.068, trim)
        for i in range(20):
            a = tau * i / 20
            for r in (0.084, 0.097):
                rod('Disc vent', (0.060, y + r * cos(a), z + r * sin(a)), (0.0608, y + r * cos(a), z + r * sin(a)), 0.0032, trim, pivot, 6)
        box('Caliper', (0.066, y + 0.078, z + 0.038), (0.048, 0.048, 0.084), trim, 0.012, support, -0.35)
        for h in (0.025, 0.066):
            rod('Caliper bolt', (0.082, y + 0.072, z + h), (0.093, y + 0.072, z + h), 0.006, chrome, support, 6)

    axle(-0.112, 0.112, 0.015, chrome, support)
    for s in SIDES:
        rod('Wheel nut', (s * 0.102, y, z), (s * 0.118, y, z), 0.015, chrome, support, 6)


wheel(FRONT, front, steer)
wheel(REAR, rear, root)


# 2. 前后挡泥板（前挡泥板深海蓝灰流线型包边）
def mudguard(y, start, end, mat, parent, width=0.082):
    loops = []
    for i in range(21):
        a = radians(start + (end - start) * i / 20)
        cross = [
            (-width, 0.236), (-width * 0.92, 0.262), (-width * 0.68, 0.273),
            (0.0, 0.278),
            (width * 0.68, 0.273), (width * 0.92, 0.262), (width, 0.236),
            (width * 0.90, 0.236), (width * 0.64, 0.260), (0.0, 0.266),
            (-width * 0.64, 0.260), (-width * 0.90, 0.236),
        ]
        loops.append([(x, y + r * sin(a), RADIUS + r * cos(a)) for x, r in cross])
    return surface('Fender', loops, mat, parent)


mudguard(FRONT, -54, 72, blue_paint, steer, width=0.082)
mudguard(REAR, -72, 102, trim, root, width=0.080)

# 前叉、加粗后平叉、双后减震与侧反光片
for s in SIDES:
    x = s * 0.094
    rod('Fork lower', (x, FRONT - 0.004, 0.214), (x, -0.608, 0.415), 0.025, trim, steer)
    rod('Fork seal', (x, -0.612, 0.396), (x, -0.606, 0.422), 0.027, black, steer)
    rod('Stanchion', (x, -0.608, 0.414), (x, -0.564, 0.625), 0.017, chrome, steer)
    # 后平叉护壳（贴合参考图宽大电机端盖造型）
    box('Swingarm', (x, 0.445, 0.252), (0.072, 0.485, 0.082), trim, 0.024, tilt=-0.06)
    box('Swingarm cover', (s * 0.132, 0.505, 0.248), (0.018, 0.265, 0.074), trim, 0.012, tilt=-0.05)
    rod('Swingarm hub', (x, REAR, RADIUS), (s * 0.145, REAR, RADIUS), 0.036, trim)
    # 后液压螺旋减震
    rod('Shock', (s * 0.130, 0.620, 0.256), (s * 0.130, 0.515, 0.622), 0.017, trim)
    coil = []
    for i in range(65):
        a = tau * i / 8
        coil.append((s * 0.130 + 0.026 * cos(a), 0.598 - 0.074 * i / 64 + 0.025 * sin(a), 0.33 + 0.25 * i / 64 + 0.007 * sin(a)))
    tube('Spring', coil, 0.006, black, root, 6)
    for y_m, z_m in [(0.620, 0.256), (0.515, 0.622)]:
        rod('Shock mount', (x, y_m, z_m), (s * 0.156, y_m, z_m), 0.024, black)
    # 后泥瓦侧圆反光片（对齐参考图后部黄圆反光片）
    rod('Rear reflector', (s * 0.110, 0.805, 0.470), (s * 0.122, 0.805, 0.470), 0.020, amber, root, 16)
rod('Fork crown', (-0.108, -0.564, 0.588), (0.108, -0.564, 0.588), 0.033, trim, steer)

# 3. 加厚平踏板双电池仓（比 02 更厚实宽阔，突出长续航特征）
shell('Battery lower tub', [
    (0.112, -0.045, 0.150, 0.295),
    (0.132, -0.048, 0.184, 0.326),
    (0.215, -0.050, 0.204, 0.348),
    (0.242, -0.050, 0.200, 0.346),
], blue_paint, power=0.30)
shell('Deck silver skirt', [
    (0.212, -0.050, 0.205, 0.348),
    (0.232, -0.050, 0.212, 0.352),
    (0.252, -0.048, 0.208, 0.346),
    (0.258, -0.048, 0.194, 0.340),
], silver_paint, power=0.28)
shell('Step mat', [
    (0.254, -0.050, 0.190, 0.330),
    (0.265, -0.050, 0.184, 0.320),
], rubber, power=0.30)

# 踏板防滑纹、双脚落地中撑（去除突兀块状外挂，保持流线型底部双电池仓轮廓）
for s in SIDES:
    link('Foot.L' if s > 0 else 'Foot.R', pos=(s * 0.120, -0.125, 0.268), parent=root)
    for k in range(12):
        y_rib = -0.255 + k * 0.027
        tube('Grip rib', [(s * 0.036, y_rib, 0.265), (s * 0.094, y_rib + 0.012, 0.265), (s * 0.158, y_rib, 0.265)], 0.0024, trim, root, 4)
    # 踏板后端顺滑衔接车身的银灰低矮护杠饰条
    tube('Lower silver trim', [
        (s * 0.205, 0.175, 0.232),
        (s * 0.208, 0.255, 0.255),
        (s * 0.205, 0.345, 0.320),
    ], 0.018, silver_paint, root, 10)
    # 双脚落地中撑（稳稳接地 Z≈0）
    tube('Stand leg', [(s * 0.076, 0.265, 0.162), (s * 0.092, 0.265, 0.115), (s * 0.122, 0.242, 0.025), (s * 0.128, 0.238, 0.010)], 0.0115, trim, stand, 8)
    box('Stand foot', (s * 0.128, 0.240, 0.006), (0.036, 0.056, 0.012), black, 0.005, stand)
rod('Stand pivot', (-0.112, 0.265, 0.162), (0.112, 0.265, 0.162), 0.019, trim, stand)
tube('Stand kick', [(0.120, 0.242, 0.022), (0.154, 0.285, 0.026), (0.168, 0.395, 0.018)], 0.0095, trim, stand, 8)
box('Kick tip', (0.169, 0.395, 0.018), (0.036, 0.056, 0.014), rubber, 0.006, stand)

# 4. 车身中后段（流线一体化深海蓝灰前侧壳 + 哑光银灰后飞翼，零重叠穿模）
shell('Seat inner column', [
    (0.165, 0.195, 0.125, 0.092),
    (0.250, 0.205, 0.178, 0.212),
    (0.320, 0.220, 0.180, 0.190),
    (0.440, 0.230, 0.168, 0.182),
    (0.560, 0.258, 0.170, 0.228),
    (0.645, 0.268, 0.158, 0.258),
    (0.678, 0.262, 0.132, 0.242),
], trim, power=0.48)

# 侧身主壳体（深海蓝灰，流线柔和饱满，覆盖前中段）
shell('Rear cowl blue', [
    (0.345, 0.240, 0.166, 0.138),
    (0.415, 0.262, 0.198, 0.175),
    (0.515, 0.295, 0.210, 0.222),
    (0.605, 0.322, 0.208, 0.268),
    (0.662, 0.330, 0.194, 0.285),
    (0.692, 0.305, 0.166, 0.260),
], blue_paint, power=0.48, n=40)

# 后尾哑光银灰流畅双色尾翼护板（宽度略大于蓝壳 6mm 并沿斜线包覆尾段，消除锯齿交错线）
shell('Rear tail silver', [
    (0.395, 0.485, 0.180, 0.095),
    (0.475, 0.510, 0.214, 0.128),
    (0.565, 0.535, 0.220, 0.148),
    (0.635, 0.548, 0.208, 0.152),
    (0.676, 0.530, 0.180, 0.138),
    (0.695, 0.492, 0.146, 0.112),
], silver_paint, power=0.46, n=36)

# 5. 加宽舒适黑灰双色阶梯坐垫（纯连续曲面双色分界，彻底消除共面穿插）
seat_profile = [
    (-0.068, 0.038, 0.665, 0.708),
    (-0.056, 0.088, 0.658, 0.742),
    (-0.025, 0.130, 0.656, 0.775),
    (0.025, 0.156, 0.658, 0.790),
    (0.080, 0.168, 0.660, 0.790),
    (0.155, 0.178, 0.664, 0.782),
    (0.230, 0.185, 0.672, 0.780),
    (0.305, 0.192, 0.680, 0.798),
    (0.375, 0.196, 0.688, 0.822),
    (0.445, 0.192, 0.696, 0.832),
    (0.500, 0.175, 0.704, 0.828),
    (0.535, 0.132, 0.714, 0.808),
    (0.548, 0.075, 0.722, 0.782),
]
seat_sections = []
for y_s, w_s, b_s, t_s in seat_profile:
    sec = []
    for i in range(32):
        a = tau * i / 32
        sec.append((w_s * signed(cos(a), 0.60), y_s, (t_s + b_s) / 2 - (t_s - b_s) * signed(sin(a), 0.55) / 2))
    seat_sections.append(sec)
surface('Saddle main', seat_sections[:8], seat_dark)
surface('Saddle rear grey', seat_sections[7:], seat_grey)
tube('Saddle seam', seat_sections[7][16:] + seat_sections[7][:3], 0.0022, alloy, root, n=5)
link('Seat', pos=(0, 0.18, 0.78), parent=root)

# 尾灯与后牌照架（补齐牌照支撑杆避免悬浮）
box('Tail bezel', (0, 0.810, 0.675), (0.236, 0.058, 0.058), black, 0.020)
box('Brake lens', (0, 0.838, 0.678), (0.214, 0.018, 0.032), red, 0.008)
box('Plate', (0, 0.798, 0.545), (0.186, 0.009, 0.095), trim, 0.004, tilt=0.34)
for s in SIDES:
    rod('Plate strut', (s * 0.052, 0.655, 0.670), (s * 0.052, 0.784, 0.575), 0.0075, trim)
    rod('Tail stalk', (0, 0.790, 0.670), (s * 0.168, 0.790, 0.670), 0.009, black)
    oval('Rear signal', (s * 0.174, 0.790, 0.670), (0.038, 0.020, 0.015), trim)
    oval('Rear signal lens', (s * 0.176, 0.802, 0.670), (0.028, 0.011, 0.011), amber)

# 6. 流线型宽大前围（一体化银灰外包围流线壳体 + 内嵌深海蓝灰中央前罩 + 内嵌回旋镖大灯）
shell('Leg shield inner', [
    (0.155, -0.265, 0.142, 0.088),
    (0.220, -0.295, 0.182, 0.094),
    (0.320, -0.342, 0.192, 0.080),
    (0.490, -0.422, 0.188, 0.088),
    (0.650, -0.464, 0.178, 0.100),
    (0.840, -0.426, 0.160, 0.092),
    (0.955, -0.422, 0.138, 0.080),
    (0.985, -0.435, 0.102, 0.062),
], black, power=0.44)

# 哑光银灰一体化流线前侧围（从踏板前角顺滑上扬包裹前围两侧，彻底取代块状贴片）
front_silver = [
    (0.215, -0.325, 0.178, 0.068),
    (0.325, -0.382, 0.204, 0.084),
    (0.455, -0.458, 0.214, 0.108),
    (0.555, -0.538, 0.216, 0.142),
    (0.635, -0.558, 0.214, 0.148),
    (0.745, -0.525, 0.202, 0.132),
    (0.865, -0.482, 0.184, 0.114),
    (0.948, -0.454, 0.156, 0.092),
    (0.988, -0.442, 0.114, 0.066),
]
shell('Front silver shroud', front_silver, silver_paint, power=0.52, n=48)

# 中央深海蓝灰流线前脸盖板（比银灰外围略窄且略向前凸，形成清晰的层次双色拼色）
front_blue = [
    (0.510, -0.562, 0.156, 0.138),
    (0.575, -0.592, 0.172, 0.158),
    (0.675, -0.575, 0.168, 0.152),
    (0.795, -0.530, 0.158, 0.136),
    (0.910, -0.484, 0.142, 0.114),
    (0.972, -0.458, 0.116, 0.088),
    (0.996, -0.448, 0.082, 0.058),
]
shell('Front apron blue', front_blue, blue_paint, power=0.56, n=48)

for s in SIDES:
    # 嵌在银灰侧翼肩部的简洁小转向灯
    box('Front turn housing', (s * 0.204, -0.606, 0.620), (0.044, 0.036, 0.022), black, 0.007, tilt=-0.24, rot_z=s * 0.28)
    box('Front turn lens', (s * 0.209, -0.620, 0.620), (0.034, 0.012, 0.015), silver, 0.004, tilt=-0.24, rot_z=s * 0.28)

# 内嵌式宽幅熏黑大灯腔 + 双刃回旋镖 LED 日行灯带 + 三透镜横条主灯（明确探出前蓝壳外沿 3cm，杜绝被前罩吞没）
box('Headlight cavity', (0, -0.718, 0.674), (0.312, 0.088, 0.118), black, 0.022, tilt=-0.34)
box('Headlight glass', (0, -0.752, 0.680), (0.292, 0.026, 0.100), glass, 0.014, tilt=-0.34)
box('DRL top bar', (0, -0.764, 0.712), (0.278, 0.014, 0.014), led, 0.004, tilt=-0.34)
for s in SIDES:
    box('DRL upper wing', (s * 0.126, -0.754, 0.720), (0.064, 0.014, 0.012), led, 0.004, tilt=-0.34, rot_z=-s * 0.42, rot_y=s * 0.16)
    box('DRL lower blade', (s * 0.102, -0.756, 0.646), (0.104, 0.014, 0.013), led, 0.004, tilt=-0.34, rot_z=-s * 0.26, rot_y=s * 0.14)
    box('Main projector', (s * 0.072, -0.754, 0.680), (0.060, 0.016, 0.036), mirror, 0.007, tilt=-0.34)
    box('Main projector core', (s * 0.072, -0.762, 0.680), (0.040, 0.008, 0.022), led, 0.004, tilt=-0.34)
box('Center projector', (0, -0.756, 0.680), (0.052, 0.016, 0.032), mirror, 0.007, tilt=-0.34)

# 7. 转向总成：流线型熏黑高挡风罩 + 高清大尺寸仪表盘 + 双侧防风护手挡板 + 弯把与后视镜
rod('Head tube', (0, -0.564, 0.585), (0, -0.435, 1.005), 0.034, black, steer, 20)
rod('Neck collar', (0, -0.455, 0.945), (0, -0.442, 0.985), 0.052, trim, steer, 20)

# 流线型透明深熏黑高前挡风罩（参考图核心特征）
ws_rings = []
ws_profile = [
    (0.955, -0.525, 0.148, 0.016),
    (1.015, -0.538, 0.156, 0.016),
    (1.095, -0.542, 0.154, 0.015),
    (1.185, -0.536, 0.140, 0.014),
    (1.265, -0.520, 0.114, 0.013),
    (1.318, -0.502, 0.074, 0.011),
]
for z_w, y_w, half_w, thick in ws_profile:
    ring_pts = []
    # 构建微弧前凸的薄片截面
    steps_w = 10
    for i in range(steps_w + 1):
        t = -1.0 + 2.0 * i / steps_w
        x_p = half_w * t
        arc_y = y_w - 0.042 * (1.0 - t * t)
        ring_pts.append((x_p, arc_y, z_w))
    for i in range(steps_w, -1, -1):
        t = -1.0 + 2.0 * i / steps_w
        x_p = half_w * t
        arc_y = y_w - 0.042 * (1.0 - t * t) + thick
        ring_pts.append((x_p, arc_y, z_w))
    ws_rings.append(ring_pts)
surface('Windshield', ws_rings, smoke_screen, steer)
# 挡风罩底部黑色固定螺柱
for s in SIDES:
    rod('Windshield bolt', (s * 0.075, -0.562, 1.015), (s * 0.075, -0.542, 1.015), 0.008, black, steer, 8)

# 高清大尺寸仪表盘（比 02 更宽更大）
shell('Instrument housing', [
    (0.975, -0.488, 0.072, 0.068),
    (1.005, -0.495, 0.112, 0.076),
    (1.055, -0.505, 0.118, 0.068),
    (1.102, -0.514, 0.104, 0.052),
], black, steer, power=0.42)
box('Instrument bezel', (0, -0.442, 1.048), (0.205, 0.026, 0.112), trim, 0.012, steer, 0.62)
box('HD LCD', (0, -0.430, 1.055), (0.180, 0.010, 0.090), lcd_glow, 0.005, steer, 0.62)

# 车把、防风护手挡板、后视镜与手机支架
for s in SIDES:
    def handle(x_h):
        return (s * x_h, -0.488 + 0.22 * x_h, 1.032 + 0.022 * x_h)

    tube('Swept bar', [(0, -0.438, 0.985), (s * 0.062, -0.440, 0.985), (s * 0.115, -0.458, 1.022), handle(0.16), handle(0.365)], 0.0135, trim, steer, 10)
    rod('Grip', handle(0.232), handle(0.358), 0.019, rubber, steer, 16)
    rod('Bar end', handle(0.358), handle(0.372), 0.017, chrome, steer, 14)
    link('Grip.L' if s > 0 else 'Grip.R', pos=handle(0.295), parent=steer)
    rod('Control pod', handle(0.180), handle(0.232), 0.033, black, steer, 14)
    box('Brake perch', (s * 0.190, -0.474, 1.036), (0.055, 0.060, 0.030), trim, 0.009, steer)
    tube('Brake lever', [(s * 0.190, -0.492, 1.035), (s * 0.245, -0.520, 1.030), (s * 0.345, -0.496, 1.016)], 0.006, chrome, steer, 8)

    # 双侧熏黑防风护手挡板（长续航版高辨识配件）
    hg_y = -0.515 + 0.055
    box('Handguard bracket', (s * 0.285, -0.485, 1.035), (0.145, 0.016, 0.018), black, 0.005, steer, rot_z=s * 0.22)
    box('Handguard shield', (s * 0.315, -0.526, 1.045), (0.172, 0.066, 0.118), smoke_screen, 0.026, steer, tilt=0.20, rot_z=s * 0.24)
    box('Handguard lower trim', (s * 0.318, -0.522, 0.996), (0.166, 0.056, 0.022), trim, 0.008, steer, tilt=0.16, rot_z=s * 0.24)

    # 双侧后视镜
    tube('Mirror stem', [(s * 0.180, -0.482, 1.042), (s * 0.192, -0.490, 1.132), (s * 0.315, -0.494, 1.235)], 0.0058, trim, steer, 8)
    for name, dy, w, d, h, mat in [('Mirror case', 0, 0.084, 0.028, 0.050, trim), ('Mirror glass', 0.024, 0.074, 0.005, 0.041, mirror)]:
        ob = oval(name, (s * (0.342 - dy * 0.25), -0.494 + dy, 1.252), (w, d, h), mat, steer, power=0.60)
        ob.rotation_euler.y = -s * 0.18
        ob.rotation_euler.z = s * 0.24

# 手机支架
rod('Phone arm', (0.130, -0.452, 1.022), (0.128, -0.415, 1.102), 0.010, trim, steer)
box('Phone cradle', (0.128, -0.410, 1.120), (0.070, 0.022, 0.104), black, 0.010, steer, 0.56)

# 8. 加长银灰包围式金属后货架（参考图标志性银灰护栏管架）
hx, hy = 0.268, 0.245
z0, z1 = 0.728, 1.092
zm, bh = (z0 + z1) * 0.5, z1 - z0
rack_z = 0.715
rail_top_z = 0.808

for s in SIDES:
    # 货架主支撑纵梁（银灰金属管）
    tube('Carrier stay', [
        (s * 0.155, 0.420, 0.625),
        (s * 0.192, 0.488, 0.648),
        (s * 0.228, 0.560, rack_z),
        (s * 0.285, 0.560, rack_z),
        (s * 0.285, Y + hy + 0.024, rack_z),
    ], 0.0135, alloy, root, 10)
    # 货架上沿围栏管（围绕大容量保温箱底部一周）
    tube('Rack guard rail', [
        (s * 0.215, 0.515, 0.798),
        (s * 0.285, 0.548, rail_top_z),
        (s * 0.285, Y + hy + 0.024, rail_top_z),
        (0.0, Y + hy + 0.024, rail_top_z),
    ], 0.0115, alloy, root, 8)
    # 侧围栏立柱与斜撑
    for ry in (Y - 0.18, Y, Y + 0.18):
        rod('Rack post', (s * 0.285, ry, rack_z), (s * 0.285, ry, rail_top_z), 0.009, alloy, root, 8)
    rod('Rack brace', (s * 0.128, 0.530, 0.605), (s * 0.245, Y + 0.06, rack_z), 0.012, alloy, root, 8)
# 前护栏横梁（乘客扶手/防箱前滑）与底板
tube('Front rack bar', [(-0.215, 0.515, 0.798), (-0.175, 0.505, 0.816), (0.175, 0.505, 0.816), (0.215, 0.515, 0.798)], 0.012, alloy, root, 8)
rod('Rear rack bar', (-0.285, Y + hy + 0.024, rack_z), (0.285, Y + hy + 0.024, rack_z), 0.012, alloy, root, 8)
for ry in (Y - 0.13, Y + 0.11):
    rod('Rack cross', (-0.285, ry, rack_z), (0.285, ry, rack_z), 0.009, alloy, root, 8)
box('Rack plate', (0, Y, 0.720), (hx * 2 - 0.02, hy * 2 - 0.02, 0.012), alloy, 0.004, steps=1)


# 9. 大容量无字亮黄色牛津布外卖保温箱（宽 0.54m × 深 0.49m × 高 0.36m，带自然布面褶皱、黑包边与顶盖翻边）
def soft_wall(name, center, u, v, n, u_len, v_len, mat, parent=cargo, seed=0.0, bulge=0.008, crease=0.007, nu=10, nv=8):
    c, u, v, n = Vector(center), Vector(u).normalized(), Vector(v).normalized(), Vector(n).normalized()
    verts, faces = [], []
    for j in range(nv + 1):
        tv = j / nv
        sv = (tv - 0.5) * v_len
        for i in range(nu + 1):
            tu = i / nu
            su = (tu - 0.5) * u_len
            edge = sin(pi * tu) * sin(pi * tv)
            diag = sin((tu * 2.3 + tv * 1.7 + seed) * pi) * 0.55 + sin((tu * 3.6 - tv * 2.3 - seed) * pi) * 0.32
            pinch = exp(-((tu - 0.28) ** 2 + (tv - 0.40) ** 2) * 14) * -0.50
            disp = edge * (bulge * (1.15 - 0.45 * tv) + crease * (diag + pinch))
            verts.append(c + su * u + sv * v + disp * n)
    cols = nu + 1
    for j in range(nv):
        for i in range(nu):
            a, b = j * cols + i, (j + 1) * cols + i
            faces.append((a, a + 1, b + 1, b))
    return mesh(name, verts, faces, mat, parent, smooth=True)


# 内腔与底托
box('Base protector', (0, Y, z0 + 0.009), (hx * 2 + 0.004, hy * 2 + 0.004, 0.018), black, 0.006, cargo, steps=2)
box('Liner base', (0, Y, z0 + 0.022), (hx * 2 - 0.048, hy * 2 - 0.048, 0.016), silver, 0.005, cargo, steps=1)
for s in SIDES:
    box('Liner side', (s * (hx - 0.022), Y, zm + 0.004), (0.014, hy * 2 - 0.044, bh - 0.028), alloy, 0.003, cargo, steps=1)
    box('Liner end', (0, Y + s * (hy - 0.022), zm + 0.004), (hx * 2 - 0.044, 0.014, bh - 0.028), alloy, 0.003, cargo, steps=1)
    box('Wall backing side', (s * (hx - 0.011), Y, zm), (0.010, hy * 2 - 0.016, bh - 0.014), black, 0.002, cargo, steps=1)
    box('Wall backing end', (0, Y + s * (hy - 0.011), zm), (hx * 2 - 0.016, 0.010, bh - 0.014), black, 0.002, cargo, steps=1)

# 四面亮黄色牛津布软壁
soft_wall('Bag front', (0, Y - hy, zm), (1, 0, 0), (0, 0, 1), (0, -1, 0), hx * 2 - 0.01, bh - 0.016, gold, cargo, 0.40)
soft_wall('Bag rear', (0, Y + hy, zm), (-1, 0, 0), (0, 0, 1), (0, 1, 0), hx * 2 - 0.01, bh - 0.016, gold, cargo, 1.25)
soft_wall('Bag left', (hx, Y, zm), (0, 1, 0), (0, 0, 1), (1, 0, 0), hy * 2 - 0.01, bh - 0.016, gold, cargo, 2.10)
soft_wall('Bag right', (-hx, Y, zm), (0, -1, 0), (0, 0, 1), (-1, 0, 0), hy * 2 - 0.01, bh - 0.016, gold, cargo, 2.85)

# 四角粗黑包边与反光条
for sx in SIDES:
    for sy in SIDES:
        rod('Corner piping', (sx * (hx + 0.002), Y + sy * (hy + 0.002), z0 + 0.006), (sx * (hx + 0.002), Y + sy * (hy + 0.002), z1), 0.012, black, cargo, 8)
for s in SIDES:
    rod('Bottom piping side', (s * (hx + 0.002), Y - hy, z0 + 0.007), (s * (hx + 0.002), Y + hy, z0 + 0.007), 0.0095, black, cargo, 8)
    rod('Bottom piping end', (-hx, Y + s * (hy + 0.002), z0 + 0.007), (hx, Y + s * (hy + 0.002), z0 + 0.007), 0.0095, black, cargo, 8)
    box('Reflector strip', (0, Y + s * (hy + 0.005), z0 + 0.072), (hx * 2 - 0.030, 0.004, 0.042), silver, 0.0015, cargo, steps=1)

# 独立箱盖（带参考图标志性斜垂遮雨翻边与黑包边）
lid_top = z1 + 0.050
box('Lid body', (0, Y, z1 + 0.025), (hx * 2 + 0.012, hy * 2 + 0.012, 0.048), gold, 0.014, lid, steps=3)
soft_wall('Lid crown', (0, Y, lid_top), (1, 0, 0), (0, 1, 0), (0, 0, 1), hx * 2 - 0.016, hy * 2 - 0.016, gold, lid, 0.65, bulge=0.006, crease=0.0025, nu=8, nv=8)
box('Thermal pad', (0, Y, z1 + 0.004), (hx * 2 - 0.056, hy * 2 - 0.056, 0.010), chrome, 0.003, lid, steps=1)
# 遮雨裙边（参考图箱盖外翻的亮黄遮雨折沿+黑包边）
for s in SIDES:
    box('Lid flap side', (s * (hx + 0.010), Y, z1 - 0.016), (0.012, hy * 2 + 0.014, 0.056), gold, 0.005, lid, steps=1)
    box('Lid flap trim side', (s * (hx + 0.012), Y, z1 - 0.044), (0.014, hy * 2 + 0.018, 0.012), black, 0.003, lid, steps=1)
    box('Lid flap end', (0, Y + s * (hy + 0.010), z1 - 0.016), (hx * 2 + 0.014, 0.012, 0.056), gold, 0.005, lid, steps=1)
    box('Lid flap trim end', (0, Y + s * (hy + 0.012), z1 - 0.044), (hx * 2 + 0.018, 0.014, 0.012), black, 0.003, lid, steps=1)
box('Lid hinge', (0, Y + hy + 0.006, z1 + 0.003), (hx * 2 - 0.06, 0.014, 0.024), black, 0.004, lid, steps=1)


# 10. 棚拍与导出自检（严格遵循重导入 GLB 再渲染验收图）
def frame(camera, direction, aim, width=None, lens=None):
    camera.location = Vector(aim) + Vector(direction)
    camera.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()
    if lens is not None:
        camera.data.type = 'PERSP'
        camera.data.lens = lens
    else:
        camera.data.type = 'ORTHO'
        camera.data.ortho_scale = width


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
    bg.inputs['Color'].default_value = (0.64, 0.65, 0.67, 1.0)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'D6D8DC', 0.0, 0.86))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True
    for name, pos, energy, size, color in [
        ('Softbox', (2.6, -2.8, 3.6), 460, 3.8, (1.0, 0.98, 0.95)),
        ('Fill', (-2.4, -2.2, 2.4), 240, 3.2, (0.94, 0.96, 1.0)),
        ('Rim', (-2.0, 2.2, 2.8), 440, 2.6, (0.92, 0.96, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0.08, 0.66)) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (2.40, -2.65, 0.44), (0, 0.10, 0.66), lens=56)
    scene.camera = camera
    return camera


parts = list(scene.objects)
camera = studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'scooter-03.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 按枢轴分别合批，不跨运动枢轴、不吞掉骑手挂点 Empty
select([ob for ob in parts if ob.type in {'MESH', 'FONT'}])
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
pivots = [root, steer, front, rear, stand, cargo, lid]
for pivot in pivots:
    pieces = [ob for ob in pivot.children if ob.type == 'MESH']
    if not pieces:
        continue
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = pivot.name + '_Mesh'

glb = out / 'scooter-03.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 导出满足 <= 25,000 面红线的运行时轻量化版 scooter-03-near.glb
near_glb = out / 'scooter-03-near.glb'
for ob in list(root.children_recursive):
    if ob.type != 'MESH':
        continue
    ob.data.calc_loop_triangles()
    tri_count = len(ob.data.loop_triangles)
    if tri_count > 1200:
        mod = ob.modifiers.new('RuntimeDecimate', 'DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = 0.40
        mod.use_collapse_triangulate = True
        select([ob])
        bpy.ops.object.modifier_apply(modifier=mod.name)
    ob.data.validate(verbose=False)
bpy.context.view_layer.update()
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(near_glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 重导入 near.glb 核验面数、接地与枢轴，并出近景预览图
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(near_glb))
bpy.context.view_layer.update()
near_meshes = [ob for ob in scene.objects if ob.type == 'MESH']
for ob in near_meshes:
    ob.data.calc_loop_triangles()
near_points = [ob.matrix_world @ v.co for ob in near_meshes for v in ob.data.vertices]
near_lo_z = min(p[2] for p in near_points)
near_tris = sum(len(ob.data.loop_triangles) for ob in near_meshes)
near_pivots = sorted(ob.name for ob in scene.objects if ob.type == 'EMPTY')
camera_near = studio()
scene.render.filepath = str(out / 'near-front.png')
bpy.ops.render.render(write_still=True)

# 重导入主样车 GLB 输出完整指标与三视图（front / side / rear-open）
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()
objects = list(scene.objects)
meshes = [ob for ob in objects if ob.type == 'MESH']
for ob in meshes:
    ob.data.calc_loop_triangles()
points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]
report = {
    'asset_id': 'gz-scooter-03',
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'near_glb_bytes': near_glb.stat().st_size,
    'near_triangles': near_tris,
    'near_lowest_z_m': round(near_lo_z, 5),
    'near_pivots': near_pivots,
    'meshes': len(meshes),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'pivots_blender_world_m': {
        ob.name: {
            'parent': ob.parent.name if ob.parent else None,
            'xyz': [round(v, 5) for v in ob.matrix_world.translation],
        }
        for ob in objects
        if ob.type == 'EMPTY'
    },
}
(out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('Scooter03 output:', out, flush=True)
camera = studio()


def render(name):
    scene.render.filepath = str(out / (name + '.png'))
    bpy.ops.render.render(write_still=True)


render('front')
frame(camera, (4.2, 0, 0.08), (0, 0.10, 0.66), width=2.36)
render('side')
for name, axis, angle in [('Lid', (1, 0, 0), -104), ('Steering', (0, 0, 1), 16)]:
    pivot = scene.objects[name]
    pivot.rotation_mode = 'QUATERNION'
    pivot.rotation_quaternion = Quaternion(axis, radians(angle))
bpy.context.view_layer.update()
frame(camera, (-3.6, 0.90, 2.75), (0, 0.16, 0.80), width=2.76)
render('rear-open')
