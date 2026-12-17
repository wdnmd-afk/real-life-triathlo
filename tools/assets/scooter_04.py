'''在 Blender 后台生成 04 号九号稳送款外卖踏板车（gz-scooter-04）。
对齐参考图 .data/art/references/vehicles/gz-scooter-04-ref-v1.png 与 docs/blender-agent-guide.md 规范：
- 沉稳哑光钛银车身 + 炭黑全包围防撞护杠 + 金铜色前后减震弹簧与四角弹簧减震底座
- 前围硬朗立体双透镜圆形 LED 头灯 + U 形日行灯带 + 前灯保护杠
- 后架配备硬壳圆角加固型无字亮黄色防倾倒保温箱（黑色卡扣锁具、橡胶密封边、底缘银白反光警示条、后铰链）
- 完整复用 gz-scooter-02 的 7 个运动枢轴与 5 个骑手挂点，同时导出样车 GLB 与轻量化 near.glb（<= 25,000 面）
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-scooter-04'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

# 稳送顶配宽厚胎与扎实轴距，轮胎接地精准 Z=0
RADIUS = 0.240
FRONT, REAR = -0.650, 0.650
SIDES = (-1, 1)


def material(name, color, metallic=0.0, roughness=0.45, glow=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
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


# 沉稳哑光钛银 + 炭黑防撞护杠 + 金铜色减震弹簧 + 亮黄硬壳 ABS 箱体
titanium = material('Matte titanium silver', 'A3A9B0', 0.66, 0.33)
armor_bar = material('Crash bar charcoal', '23252A', 0.38, 0.42)
trim = material('Graphite satin', '292B30', 0.26, 0.44)
black = material('Moulded plastic', '16171A', 0.08, 0.48)
rubber = material('Heavy tyre rubber', '1B1C1F', 0.0, 0.78)
leather = material('Seat vinyl', '25262A', 0.02, 0.56)
copper_gold = material('Copper gold spring', 'C88418', 0.86, 0.24)
alloy = material('Gunmetal alloy', '5C6068', 0.76, 0.30)
chrome = material('Aluminium', 'C4CFD6', 0.86, 0.20)
mirror = material('Mirror', 'A7C1D3', 0.88, 0.12)
glass = material('Headlight lens', '0B141E', 0.22, 0.10)
hard_yellow = material('Yellow hard ABS', 'F7BE00', 0.06, 0.26)
amber = material('Amber reflector', 'E98C0A', 0.22, 0.30, 0.15)
red = material('Stop lens', 'FF202C', 0.14, 0.23, 1.15)
led = material('Daylight LED', 'EAF5FF', 0.10, 0.16, 3.2)
silver_ref = material('Reflective strip', 'D8DCDF', 0.24, 0.34)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.035
        bpy.context.view_layer.update()
    return ob


# 核心运动枢轴命名严格对齐 scooter_02 与 client/drive3d/scene3d.ts
root = link('Scooter04')
steer = link('Steering', pos=(0, -0.450, 0.93), parent=root)
front = link('FrontWheel', pos=(0, FRONT, RADIUS), parent=steer)
rear = link('RearWheel', pos=(0, REAR, RADIUS), parent=root)
stand = link('Stand', pos=(0, 0.265, 0.160), parent=root)
Y = 0.765
# 箱体架设在四组金铜减震弹簧底座上方，底部抬高至 0.790m
cargo = link('CargoBox', pos=(0, Y, 0.790), parent=root)
lid = link('Lid', pos=(0, Y + 0.238, 1.115), parent=cargo)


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


def shell(name, sections, mat, parent=root, power=0.58, n=32):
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


def helix_spring(name, p_bot, p_top, coil_r, wire_r, turns, mat, parent=root, steps_per_turn=10):
    """生成沿 p_bot -> p_top 轴向延伸的螺旋弹簧管，用于前/后减震及货架防震底座。"""
    p0, p1 = Vector(p_bot), Vector(p_top)
    axis = p1 - p0
    length = axis.length
    z_dir = axis.normalized()
    u = z_dir.orthogonal().normalized()
    v = z_dir.cross(u).normalized()
    total = int(turns * steps_per_turn)
    pts = []
    for i in range(total + 1):
        t = i / total
        a = tau * turns * t
        pts.append(p0 + z_dir * (length * t) + coil_r * (cos(a) * u + sin(a) * v))
    return tube(name, pts, wire_r, mat, parent, n=6)


# 1. 重载深纹宽胎轮组与前后碟刹（总外径 0.480m，精准接地 Z=0）
def wheel(y, pivot, support):
    z = RADIUS

    def axle(x1, x2, radius, mat, parent=pivot):
        rod('Axle', (x1, y, z), (x2, y, z), radius, mat, parent, 28)

    ring('Tyre', (0, y, z), RADIUS - 0.058, 0.058, rubber, pivot, count=56, sections=14)
    ring('Cast rim', (0, y, z), 0.145, 0.020, trim, pivot, count=40, sections=10)
    for s in SIDES:
        ring('Bead', (s * 0.044, y, z), 0.154, 0.0045, black, pivot, count=36, sections=5)
        for i in range(24):
            path = []
            for j in range(4):
                a = tau * (i + 0.25 * s) / 24 + 0.008 * j * j
                b = 0.05 + j * 0.36
                r = (RADIUS - 0.058) + 0.0574 * cos(b)
                path.append((s * 0.057 * sin(b), y + r * cos(a), z + r * sin(a)))
            tube('Chunky tread', path, 0.0021, black, pivot, 4)

    axle(-0.050, 0.050, 0.048, trim)
    if pivot == rear:
        axle(-0.048, 0.048, 0.126, trim)
        axle(0.054, 0.060, 0.098, chrome)
    else:
        for i in range(5):
            a = tau * i / 5 + 0.22
            for d in SIDES:
                rod(
                    'Split spoke',
                    (d * 0.014, y + 0.032 * cos(a), z + 0.032 * sin(a)),
                    (d * 0.014, y + 0.146 * cos(a + d * 0.04), z + 0.146 * sin(a + d * 0.04)),
                    0.012,
                    trim,
                    pivot,
                    8,
                )
        axle(0.056, 0.062, 0.110, chrome)
        axle(0.062, 0.065, 0.070, trim)
        for i in range(20):
            a = tau * i / 20
            for r in (0.085, 0.099):
                rod('Disc vent', (0.062, y + r * cos(a), z + r * sin(a)), (0.0628, y + r * cos(a), z + r * sin(a)), 0.0032, trim, pivot, 6)
        box('Caliper', (0.068, y + 0.080, z + 0.038), (0.050, 0.048, 0.086), trim, 0.012, support, -0.35)

    axle(-0.115, 0.115, 0.015, chrome, support)
    for s in SIDES:
        rod('Wheel nut', (s * 0.104, y, z), (s * 0.120, y, z), 0.015, chrome, support, 6)


wheel(FRONT, front, steer)
wheel(REAR, rear, root)


# 2. 前后挡泥板（钛银前挡泥板 + 炭黑后挡泥板）
def mudguard(y, start, end, mat, parent, width=0.085):
    loops = []
    for i in range(21):
        a = radians(start + (end - start) * i / 20)
        cross = [
            (-width, 0.240), (-width * 0.92, 0.266), (-width * 0.68, 0.278),
            (0.0, 0.283),
            (width * 0.68, 0.278), (width * 0.92, 0.266), (width, 0.240),
            (width * 0.90, 0.240), (width * 0.64, 0.265), (0.0, 0.271),
            (-width * 0.64, 0.265), (-width * 0.90, 0.240),
        ]
        loops.append([(x, y + r * sin(a), RADIUS + r * cos(a)) for x, r in cross])
    return surface('Fender', loops, mat, parent)


mudguard(FRONT, -52, 48, titanium, steer, width=0.085)
mudguard(REAR, -70, 98, trim, root, width=0.082)

# 3. 标志性金铜色前减震双弹簧 & 金铜色后减震双弹簧（充分外露、参考图核心辨识细节）
for s in SIDES:
    x = s * 0.100
    # 前叉下筒与内芯 + 外露醒目金铜色螺旋减震弹簧（延长下移至前挡泥板上方充分展现）
    rod('Fork lower', (x, FRONT - 0.004, 0.218), (x, -0.614, 0.378), 0.025, trim, steer)
    rod('Fork stanchion', (x, -0.614, 0.376), (x, -0.560, 0.625), 0.018, chrome, steer)
    helix_spring('Front copper spring', (x, -0.610, 0.388), (x, -0.572, 0.566), 0.031, 0.0072, 7.0, copper_gold, steer, steps_per_turn=9)
    rod('Front spring seat low', (x, -0.612, 0.376), (x, -0.608, 0.392), 0.034, black, steer, 12)
    rod('Front spring seat top', (x, -0.574, 0.562), (x, -0.570, 0.578), 0.034, black, steer, 12)

    # 后平叉重型电机护壳
    box('Swingarm', (x, 0.450, 0.256), (0.074, 0.490, 0.086), trim, 0.024, tilt=-0.06)
    box('Swingarm armor', (s * 0.136, 0.515, 0.254), (0.024, 0.275, 0.084), armor_bar, 0.014, tilt=-0.05)
    rod('Swingarm hub', (x, REAR, RADIUS), (s * 0.148, REAR, RADIUS), 0.036, trim)

    # 后重型金铜色螺旋减震弹簧
    rod('Rear shock core', (s * 0.134, 0.618, 0.258), (s * 0.134, 0.530, 0.620), 0.017, chrome)
    helix_spring('Rear copper spring', (s * 0.134, 0.600, 0.312), (s * 0.134, 0.542, 0.575), 0.028, 0.0068, 7.5, copper_gold, root, steps_per_turn=9)
    for y_m, z_m in [(0.618, 0.258), (0.530, 0.620)]:
        rod('Shock mount', (x, y_m, z_m), (s * 0.160, y_m, z_m), 0.024, black)
rod('Fork crown', (-0.114, -0.562, 0.592), (0.114, -0.562, 0.592), 0.034, trim, steer)

# 4. 加厚防滑平踏板与底盘包围（重装平踏板，下方配护杠支座与落地中撑）
shell('Battery armor tub', [
    (0.118, -0.040, 0.156, 0.300),
    (0.140, -0.045, 0.192, 0.330),
    (0.220, -0.048, 0.210, 0.348),
    (0.252, -0.048, 0.204, 0.344),
], armor_bar, power=0.28)
shell('Step mat heavy', [
    (0.250, -0.048, 0.194, 0.334),
    (0.264, -0.048, 0.186, 0.322),
], rubber, power=0.28)

for s in SIDES:
    link('Foot.L' if s > 0 else 'Foot.R', pos=(s * 0.122, -0.120, 0.268), parent=root)
    for k in range(11):
        y_rib = -0.250 + k * 0.028
        box('Tread bar', (s * 0.098, y_rib, 0.266), (0.132, 0.012, 0.006), trim, 0.002, steps=1)
    # 落地双脚中撑
    tube('Stand leg', [(s * 0.078, 0.265, 0.160), (s * 0.094, 0.265, 0.112), (s * 0.124, 0.240, 0.024), (s * 0.130, 0.236, 0.010)], 0.012, trim, stand, 8)
    box('Stand foot', (s * 0.130, 0.238, 0.006), (0.038, 0.058, 0.012), black, 0.005, stand)
rod('Stand pivot', (-0.114, 0.265, 0.160), (0.114, 0.265, 0.160), 0.019, trim, stand)
tube('Stand kick', [(0.122, 0.240, 0.022), (0.156, 0.284, 0.026), (0.170, 0.392, 0.018)], 0.0095, trim, stand, 8)
box('Kick tip', (0.171, 0.392, 0.018), (0.036, 0.056, 0.014), rubber, 0.006, stand)

# 5. 硬朗钛银侧身装甲壳体与宽厚坐垫
shell('Seat column', [
    (0.168, 0.195, 0.132, 0.096),
    (0.255, 0.205, 0.184, 0.215),
    (0.350, 0.220, 0.186, 0.198),
    (0.490, 0.245, 0.176, 0.210),
    (0.610, 0.270, 0.172, 0.250),
    (0.675, 0.268, 0.148, 0.245),
], armor_bar, power=0.40)

shell('Rear cowl titanium', [
    (0.365, 0.265, 0.178, 0.152),
    (0.455, 0.292, 0.212, 0.198),
    (0.565, 0.332, 0.218, 0.252),
    (0.648, 0.352, 0.204, 0.288),
    (0.688, 0.320, 0.178, 0.270),
], titanium, power=0.40, n=36)

# 坐垫
seat_profile = [
    (-0.062, 0.042, 0.662, 0.706),
    (-0.048, 0.095, 0.656, 0.742),
    (-0.010, 0.136, 0.656, 0.774),
    (0.050, 0.162, 0.658, 0.786),
    (0.140, 0.174, 0.664, 0.778),
    (0.240, 0.182, 0.672, 0.782),
    (0.340, 0.186, 0.682, 0.802),
    (0.435, 0.180, 0.692, 0.818),
    (0.505, 0.155, 0.704, 0.805),
    (0.535, 0.088, 0.715, 0.778),
]
seat_sections = []
for y_s, w_s, b_s, t_s in seat_profile:
    sec = []
    for i in range(32):
        a = tau * i / 32
        sec.append((w_s * signed(cos(a), 0.58), y_s, (t_s + b_s) / 2 - (t_s - b_s) * signed(sin(a), 0.55) / 2))
    seat_sections.append(sec)
surface('Saddle', seat_sections, leather)
link('Seat', pos=(0, 0.175, 0.778), parent=root)

# 尾灯与后牌照架（补齐牌照支撑杆避免悬浮）
box('Tail bezel', (0, 0.798, 0.668), (0.232, 0.056, 0.056), black, 0.018)
box('Brake lens', (0, 0.826, 0.672), (0.212, 0.018, 0.032), red, 0.008)
box('Plate', (0, 0.790, 0.538), (0.184, 0.009, 0.094), trim, 0.004, tilt=0.34)
for s in SIDES:
    rod('Plate strut', (s * 0.052, 0.650, 0.662), (s * 0.052, 0.776, 0.568), 0.0075, trim)

# 6. 硬朗立体前围 + 黑色中脊盖板 + 双圆形透镜 LED 头灯 + U 形 LED 日行灯带
shell('Leg shield inner', [
    (0.160, -0.260, 0.150, 0.088),
    (0.240, -0.295, 0.190, 0.094),
    (0.360, -0.350, 0.198, 0.086),
    (0.520, -0.435, 0.194, 0.094),
    (0.680, -0.472, 0.184, 0.106),
    (0.860, -0.432, 0.166, 0.094),
    (0.960, -0.425, 0.140, 0.080),
], black, power=0.38)

# 钛银硬朗多面体前围主罩
shell('Front apron titanium', [
    (0.495, -0.560, 0.178, 0.118),
    (0.575, -0.608, 0.204, 0.148),
    (0.685, -0.592, 0.206, 0.146),
    (0.815, -0.545, 0.192, 0.132),
    (0.925, -0.492, 0.172, 0.114),
    (0.985, -0.460, 0.136, 0.088),
], titanium, power=0.40, n=36)

# 前围中央炭黑机甲中脊盖板（对齐参考图前额的梯形炭黑盖板）
box('Front center armor', (0, -0.618, 0.848), (0.188, 0.068, 0.255), armor_bar, 0.018, tilt=-0.46)

# 硬派双圆形透镜 LED 大灯组（水平宽矩形灯腔 + 两个大圆透镜 + 左右 U 形白光日行灯带）
lamp_y = -0.718
lamp_z = 0.678
box('Headlight housing', (0, lamp_y + 0.028, lamp_z), (0.368, 0.088, 0.144), black, 0.022, tilt=-0.22)
box('Headlight glass', (0, lamp_y - 0.008, lamp_z), (0.348, 0.026, 0.122), glass, 0.014, tilt=-0.22)
# 上下横贯 U 型 LED 日行灯带
box('DRL top strip', (0, lamp_y - 0.020, lamp_z + 0.044), (0.312, 0.014, 0.013), led, 0.004, tilt=-0.22)
box('DRL bottom strip', (0, lamp_y - 0.012, lamp_z - 0.042), (0.300, 0.014, 0.013), led, 0.004, tilt=-0.22)
for s in SIDES:
    # 外侧竖直 U 形折角 LED 灯带
    box('DRL side strip', (s * 0.156, lamp_y - 0.016, lamp_z + 0.002), (0.014, 0.014, 0.088), led, 0.004, tilt=-0.22)
    # 双圆形高亮 LED 透镜（左右各一只，外圈银环 + 中心亮白投射镜）
    c_pos = (s * 0.068, lamp_y - 0.016, lamp_z + 0.002)
    ring_lens = ring('Projector bezel', (0, 0, 0), 0.036, 0.0055, chrome, root, axis='Y', count=28, sections=6)
    ring_lens.rotation_euler.x = -0.22
    ring_lens.location = Vector(c_pos)
    halo_lens = ring('Projector halo', (0, 0, 0), 0.026, 0.004, led, root, axis='Y', count=24, sections=6)
    halo_lens.rotation_euler.x = -0.22
    halo_lens.location = Vector((s * 0.068, lamp_y - 0.020, lamp_z + 0.002))
    oval('Projector dome', (s * 0.068, lamp_y - 0.019, lamp_z + 0.002), (0.022, 0.012, 0.022), mirror, root, tilt=-0.22, n=16)

# 7. 全包围炭黑钢管防撞护杠（参考图最具特色的硬派装甲外骨骼！）
BAR_R = 0.0155
# 7a. 前大灯环绕护框（紧密包裹双透镜大灯四周）
tube('Headlight guard top', [
    (-0.208, -0.708, 0.742), (-0.185, -0.746, 0.752), (0.0, -0.754, 0.754),
    (0.185, -0.746, 0.752), (0.208, -0.708, 0.742),
], BAR_R * 0.88, armor_bar, root, 8)
tube('Headlight guard bot', [
    (-0.208, -0.692, 0.606), (-0.182, -0.730, 0.598), (0.0, -0.738, 0.596),
    (0.182, -0.730, 0.598), (0.208, -0.692, 0.606),
], BAR_R * 0.88, armor_bar, root, 8)
for s in SIDES:
    rod('Headlight guard side', (s * 0.208, -0.708, 0.742), (s * 0.208, -0.692, 0.606), BAR_R * 0.88, armor_bar, root, 8)

# 7b. 前围下横杠 + 侧身通长防撞主护杠（前护杠 -> 踏板外侧 -> 车身后侧 -> 后货架连接）
tube('Front lower bumper', [
    (-0.236, -0.585, 0.556), (-0.210, -0.742, 0.562), (0.0, -0.758, 0.566),
    (0.210, -0.742, 0.562), (0.236, -0.585, 0.556),
], BAR_R, armor_bar, root, 10)
for s in SIDES:
    # 主通长侧防撞护杠（沿踏板底部贯穿至后侧上扬接后架）
    tube('Main crash rail', [
        (s * 0.236, -0.585, 0.556),
        (s * 0.252, -0.455, 0.440),
        (s * 0.246, -0.340, 0.265),
        (s * 0.242, -0.255, 0.228),
        (s * 0.242, 0.240, 0.255),
        (s * 0.246, 0.365, 0.340),
        (s * 0.246, 0.485, 0.445),
        (s * 0.244, 0.640, 0.585),
        (s * 0.238, 0.720, 0.710),
    ], BAR_R, armor_bar, root, 10)
    # 前围斜撑加强管（双三角防撞支架）
    tube('Front crash brace', [
        (s * 0.212, -0.680, 0.560),
        (s * 0.238, -0.490, 0.330),
        (s * 0.242, -0.320, 0.235),
    ], BAR_R * 0.85, armor_bar, root, 8)
    rod('Rear crash stay', (s * 0.236, 0.445, 0.415), (s * 0.228, 0.680, 0.695), BAR_R * 0.82, armor_bar, root, 8)
    rod('Crash bar mount front', (s * 0.175, -0.420, 0.460), (s * 0.248, -0.455, 0.440), 0.012, armor_bar, root, 8)
    rod('Crash bar mount low', (s * 0.180, -0.050, 0.228), (s * 0.242, -0.050, 0.228), 0.012, armor_bar, root, 8)

# 8. 转向总成：硬派多面体仪表罩 + 外露车把 + 菱形后视镜 + 手机支架
rod('Head tube', (0, -0.560, 0.590), (0, -0.432, 1.005), 0.034, black, steer, 20)
rod('Neck collar', (0, -0.450, 0.945), (0, -0.438, 0.985), 0.052, trim, steer, 20)

# 硬派几何棱角仪表外壳（无高挡风板，对齐参考图）
shell('Instrument armor hood', [
    (0.975, -0.485, 0.075, 0.070),
    (1.015, -0.496, 0.118, 0.084),
    (1.068, -0.506, 0.112, 0.076),
    (1.112, -0.512, 0.088, 0.056),
], armor_bar, steer, power=0.36)
box('Instrument bezel', (0, -0.438, 1.045), (0.168, 0.026, 0.096), trim, 0.011, steer, 0.62)
box('LCD screen', (0, -0.426, 1.052), (0.144, 0.010, 0.076), glass, 0.004, steer, 0.62)

for s in SIDES:
    def handle(x_h):
        return (s * x_h, -0.485 + 0.21 * x_h, 1.032 + 0.020 * x_h)

    tube('Swept bar', [(0, -0.434, 0.985), (s * 0.062, -0.438, 0.985), (s * 0.115, -0.455, 1.022), handle(0.16), handle(0.365)], 0.014, armor_bar, steer, 10)
    rod('Grip', handle(0.232), handle(0.358), 0.0195, rubber, steer, 16)
    rod('Bar end', handle(0.358), handle(0.372), 0.017, chrome, steer, 14)
    link('Grip.L' if s > 0 else 'Grip.R', pos=handle(0.295), parent=steer)
    rod('Control pod', handle(0.180), handle(0.232), 0.034, black, steer, 14)
    box('Brake perch', (s * 0.190, -0.470, 1.036), (0.055, 0.060, 0.030), trim, 0.009, steer)
    tube('Brake lever', [(s * 0.190, -0.488, 1.035), (s * 0.245, -0.516, 1.030), (s * 0.345, -0.494, 1.016)], 0.006, armor_bar, steer, 8)
    tube('Mirror stem', [(s * 0.182, -0.478, 1.042), (s * 0.195, -0.486, 1.132), (s * 0.318, -0.492, 1.236)], 0.006, armor_bar, steer, 8)
    for name, dy, w, d, h, mat in [('Mirror case', 0, 0.088, 0.030, 0.052, armor_bar), ('Mirror glass', 0.025, 0.076, 0.005, 0.042, mirror)]:
        ob = oval(name, (s * (0.345 - dy * 0.25), -0.492 + dy, 1.255), (w, d, h), mat, steer, power=0.45)
        ob.rotation_euler.y = -s * 0.18
        ob.rotation_euler.z = s * 0.24

rod('Phone arm', (0.128, -0.448, 1.022), (0.126, -0.412, 1.100), 0.010, trim, steer)
box('Phone cradle', (0.126, -0.408, 1.118), (0.070, 0.022, 0.104), black, 0.010, steer, 0.56)

# 9. 重载黑色后货架 + 四角金铜色减震弹簧底座（稳送款防漏餐核心机械卖点！）
hx, hy = 0.262, 0.238
rack_low_z = 0.708
rack_top_z = 0.778
z0, z1 = 0.790, 1.115
zm, bh = (z0 + z1) * 0.5, z1 - z0

# 下层黑色钢架（固定在车身主架与侧护杠上）
for s in SIDES:
    tube('Lower carrier stay', [
        (s * 0.160, 0.430, 0.625),
        (s * 0.220, 0.510, 0.668),
        (s * 0.248, 0.555, rack_low_z),
        (s * 0.248, Y + hy - 0.015, rack_low_z),
    ], 0.014, armor_bar, root, 10)
rod('Lower rack front', (-0.248, Y - hy + 0.015, rack_low_z), (0.248, Y - hy + 0.015, rack_low_z), 0.013, armor_bar, root, 8)
rod('Lower rack rear', (-0.248, Y + hy - 0.015, rack_low_z), (0.248, Y + hy - 0.015, rack_low_z), 0.013, armor_bar, root, 8)

# 四角 4 组金铜色减震螺旋弹簧底座（挂在 CargoBox 下方清晰可见）
for sx in SIDES:
    for sy in SIDES:
        px = sx * 0.215
        py = Y + sy * 0.185
        # 上下金属垫座 + 中间导杆 + 外露金铜色减震弹簧
        rod('Damper pad bot', (px, py, rack_low_z), (px, py, rack_low_z + 0.014), 0.030, black, root, 12)
        rod('Damper pad top', (px, py, rack_top_z - 0.014), (px, py, rack_top_z), 0.030, black, cargo, 12)
        rod('Damper pin', (px, py, rack_low_z + 0.008), (px, py, rack_top_z - 0.008), 0.011, chrome, cargo, 8)
        helix_spring('Base copper spring', (px, py, rack_low_z + 0.010), (px, py, rack_top_z - 0.010), 0.024, 0.0056, 4.5, copper_gold, cargo, steps_per_turn=8)

# 上层减震托盘框（跟随 CargoBox）
for s in SIDES:
    rod('Upper tray side', (s * (hx + 0.006), Y - hy, rack_top_z), (s * (hx + 0.006), Y + hy, rack_top_z), 0.012, armor_bar, cargo, 8)
    rod('Upper tray end', (-hx - 0.006, Y + s * hy, rack_top_z), (hx + 0.006, Y + s * hy, rack_top_z), 0.012, armor_bar, cargo, 8)
box('Upper tray plate', (0, Y, rack_top_z + 0.006), (hx * 2, hy * 2, 0.012), armor_bar, 0.004, cargo, steps=1)

# 10. 硬壳加固型无字亮黄色防倾倒外卖保温箱（圆角注塑硬壳、黑色按压锁扣、底沿银白反光警示条、后铰链）
# 主硬壳箱体（四周留内腔，圆角光滑硬质 ABS 质感）
box('Hardbox base', (0, Y, z0 + 0.018), (hx * 2, hy * 2, 0.036), hard_yellow, 0.016, cargo, steps=3)
for s in SIDES:
    box('Hardbox wall side', (s * (hx - 0.016), Y, zm), (0.032, hy * 2 - 0.010, bh), hard_yellow, 0.014, cargo, steps=3)
    box('Hardbox wall end', (0, Y + s * (hy - 0.016), zm), (hx * 2 - 0.010, 0.032, bh), hard_yellow, 0.014, cargo, steps=3)
# 四角外圆倒角加强立柱（塑造硬朗圆角注塑箱轮廓）
for sx in SIDES:
    for sy in SIDES:
        rod('Hardbox corner', (sx * (hx - 0.022), Y + sy * (hy - 0.022), z0 + 0.016), (sx * (hx - 0.022), Y + sy * (hy - 0.022), z1 - 0.004), 0.024, hard_yellow, cargo, 12)
# 内胆铝箔隔热内衬
box('Hardbox liner base', (0, Y, z0 + 0.038), (hx * 2 - 0.068, hy * 2 - 0.068, 0.012), silver_ref, 0.004, cargo, steps=1)

# 箱体与顶盖结合处黑色防水密封胶条
for s in SIDES:
    box('Seal rim side', (s * (hx + 0.001), Y, z1 - 0.008), (0.014, hy * 2 + 0.006, 0.022), black, 0.004, cargo, steps=2)
    box('Seal rim end', (0, Y + s * (hy + 0.001), z1 - 0.008), (hx * 2 + 0.006, 0.014, 0.022), black, 0.004, cargo, steps=2)

# 箱体底部一圈高亮度银白反光警示边条（对齐参考图底沿反光条）
for s in SIDES:
    box('Reflector side', (s * (hx + 0.004), Y, z0 + 0.056), (0.006, hy * 2 - 0.044, 0.046), silver_ref, 0.002, cargo, steps=1)
    box('Reflector end', (0, Y + s * (hy + 0.004), z0 + 0.056), (hx * 2 - 0.044, 0.006, 0.046), silver_ref, 0.002, cargo, steps=1)

# 独立硬壳顶盖（挂在 Lid 后铰链上，带四组立体黑色按压锁扣）
lid_h = 0.058
box('Hard lid shell', (0, Y, z1 + lid_h * 0.5 + 0.004), (hx * 2 + 0.008, hy * 2 + 0.008, lid_h), hard_yellow, 0.022, lid, steps=3)
box('Hard lid seal', (0, Y, z1 + 0.006), (hx * 2 + 0.010, hy * 2 + 0.010, 0.014), black, 0.004, lid, steps=2)
box('Hard lid thermal pad', (0, Y, z1 + 0.004), (hx * 2 - 0.072, hy * 2 - 0.072, 0.010), silver_ref, 0.003, lid, steps=1)

# 正面与左右两侧重型黑色卡扣锁具（跨密封缝扣紧，贴合参考图细节）
for lx in (-0.165, 0.165):
    box('Front latch upper', (lx, Y - hy - 0.010, z1 + 0.018), (0.046, 0.022, 0.040), black, 0.005, lid, steps=2)
    box('Front latch lower', (lx, Y - hy - 0.010, z1 - 0.022), (0.042, 0.020, 0.042), black, 0.005, cargo, steps=2)
    box('Front latch clip', (lx, Y - hy - 0.017, z1 - 0.002), (0.032, 0.012, 0.054), armor_bar, 0.004, cargo, steps=2)
for s in SIDES:
    for ly in (Y - 0.115, Y + 0.115):
        box('Side latch upper', (s * (hx + 0.010), ly, z1 + 0.016), (0.020, 0.042, 0.036), black, 0.004, lid, steps=2)
        box('Side latch lower', (s * (hx + 0.010), ly, z1 - 0.020), (0.018, 0.038, 0.038), black, 0.004, cargo, steps=2)
# 后侧重型双铰链
for hx_pos in (-0.155, 0.155):
    box('Rear hinge', (hx_pos, Y + hy + 0.008, z1 + 0.002), (0.056, 0.020, 0.042), black, 0.005, lid, steps=2)


# 11. 棚拍与导出自检（严格遵循重导入 GLB 再渲染验收图）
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
        ob.rotation_euler = (Vector((0, 0.08, 0.68)) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (2.40, -2.65, 0.44), (0, 0.10, 0.68), lens=56)
    scene.camera = camera
    return camera


parts = list(scene.objects)
camera = studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'scooter-04.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 按运动枢轴分别合批，不吞掉骑手挂点 Empty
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

glb = out / 'scooter-04.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 导出满足 <= 25,000 面红线的运行时轻量化版 scooter-04-near.glb
near_glb = out / 'scooter-04-near.glb'
for ob in list(root.children_recursive):
    if ob.type != 'MESH':
        continue
    ob.data.calc_loop_triangles()
    tri_count = len(ob.data.loop_triangles)
    if tri_count > 1200:
        mod = ob.modifiers.new('RuntimeDecimate', 'DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = 0.36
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

# 重导入 near.glb 核验指标并出近景预览图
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
    'asset_id': 'gz-scooter-04',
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
print('Scooter04 output:', out, flush=True)
camera = studio()


def render(name):
    scene.render.filepath = str(out / (name + '.png'))
    bpy.ops.render.render(write_still=True)


render('front')
frame(camera, (4.2, 0, 0.08), (0, 0.10, 0.68), width=2.36)
render('side')
for name, axis, angle in [('Lid', (1, 0, 0), -104), ('Steering', (0, 0, 1), 16)]:
    pivot = scene.objects[name]
    pivot.rotation_mode = 'QUATERNION'
    pivot.rotation_quaternion = Quaternion(axis, radians(angle))
bpy.context.view_layer.update()
frame(camera, (-3.6, 0.90, 2.75), (0, 0.16, 0.82), width=2.76)
render('rear-open')
