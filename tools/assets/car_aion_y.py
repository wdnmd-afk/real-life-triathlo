'''在 Blender 后台生成广州平台网约车——广汽埃安 Aion Y（gz-car-aion-y）。

尺寸与锚点对齐 client/drive3d/collision3d.ts（BODY_DIMENSIONS.taxi）与 docs/blender-agent-guide.md：
- 长 × 宽 × 高：4.52m × 1.92m × 1.66m（Blender X=宽、Y=长且车头朝 -Y、Z=高）
- 根节点原点：前后轮中心连线地面投影中点 (0, 0, 0)，四轮最低点 Z = 0
- 运动枢轴：Steer.FL -> Wheel.FL、Steer.FR -> Wheel.FR、Wheel.RL、Wheel.RR（卡钳独立不随轮转）
- 业务挂点：PlateFront（含 PlateFrontFace）、PlateRear（含 PlateRearFace）、CamFirstPerson（主驾视角点）
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-car-aion-y'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, metallic=0.0, roughness=0.45, glow=0.0, clearcoat=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if clearcoat > 0 and 'Coat Weight' in shader.inputs:
        shader.inputs['Coat Weight'].default_value = clearcoat
        shader.inputs['Coat Roughness'].default_value = 0.08
    if glow > 0:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


# 广汽埃安 Aion Y 珠光银白车漆 + 悬浮黑顶 + 炭黑防擦裙边 + 侧裙亮橙点缀
body_paint = material('BodyPaint', 'DCE5EC', metallic=0.40, roughness=0.26, clearcoat=0.65)
roof_black = material('Floating roof black', '1B2029', metallic=0.30, roughness=0.24, clearcoat=0.55)
cladding_dark = material('Cladding plastic', '222730', metallic=0.06, roughness=0.72)
trim_orange = material('Accent orange', 'E66C29', metallic=0.14, roughness=0.38)
glass_tint = material('Tinted car glass', '1D3445', metallic=0.12, roughness=0.14, clearcoat=0.55)
pillar_gloss = material('Gloss pillar black', '13171E', metallic=0.20, roughness=0.18)
chrome_trim = material('Satin silver', 'B8C4CE', metallic=0.84, roughness=0.24)
tire_rubber = material('Tire rubber', '1B1D21', metallic=0.0, roughness=0.78)
rim_alloy = material('Alloy rim', 'C8D2DC', metallic=0.86, roughness=0.22)
rim_dark = material('Alloy rim dark', '2A3038', metallic=0.72, roughness=0.34)
drl_led = material('Wing DRL LED', 'EEF7FF', metallic=0.05, roughness=0.15, glow=2.4)
tail_led = material('Tail bar LED', 'DE2424', metallic=0.05, roughness=0.20, glow=1.5)
plate_blank = material('Blank license plate', '3BD17E', metallic=0.06, roughness=0.42)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.08
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=None, steps=2, tilt_x=0.0, tilt_z=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(name, verts, faces, mat, parent, center)
    if radius > 0:
        bevel = ob.modifiers.new('Bevel', 'BEVEL')
        bevel.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bevel.segments = steps
        bevel.harden_normals = True
    ob.rotation_euler.x = tilt_x
    ob.rotation_euler.z = tilt_z
    return ob


def extruded_car_section(name, slices, mat, parent, bevel_w=0.055, bevel_segs=3):
    """
    沿车身前后（Y 轴）按规整 8 点汽车横断剖面放样，彻底告别枕头鼓包：
    每个 slice = (y, z_bot, z_mid, z_top, hw_bot, hw_mid, hw_top)
    """
    rings = []
    for y, zb, zm, zt, hwb, hwm, hwt in slices:
        # 逆时针 8 点闭合截面（含顶拱与底收边），形态硬朗利落
        ring = [
            (-hwb * 0.88, y, zb),
            (hwb * 0.88, y, zb),
            (hwm, y, zm),
            (hwt, y, zt - 0.015),
            (hwt * 0.65, y, zt),
            (-hwt * 0.65, y, zt),
            (-hwt, y, zt - 0.015),
            (-hwm, y, zm),
        ]
        rings.append(ring)

    n = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for j in range(len(rings) - 1):
        a, b = j * n, (j + 1) * n
        for i in range(n):
            ni = (i + 1) % n
            # 截面从车头沿 +Y 排列，玻璃采用单面绘制，需要朝外法线。
            faces.append((a + i, b + i, b + ni, a + ni))
    # 前后端平直封口（交由 Bevel 自动倒出光滑车鼻与车尾圆角）
    faces.append(tuple(range(n)))
    faces.append(tuple(reversed(range((len(rings) - 1) * n, len(rings) * n))))

    ob = make_mesh(name, verts, faces, mat, parent, smooth=False)
    if bevel_w > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel_w
        bv.segments = bevel_segs
        bv.limit_method = 'ANGLE'
        bv.angle_limit = radians(22)
        bv.harden_normals = True
    return ob


def continuous_wheel_arch(name, side_x, wy, wheel_r, mat, parent):
    """构建平滑连续的 SUV 黑色防擦轮眉半圆弧壳，替代离散块。"""
    segs = 14
    r_in = wheel_r + 0.028
    r_out = wheel_r + 0.092
    x_in = side_x * 0.87
    x_out = side_x * 0.955
    verts = []
    for i in range(segs + 1):
        a = radians(-12 + i * (204.0 / segs))
        ca, sa = cos(a), sin(a)
        y_in, z_in = wy + r_in * ca, wheel_r + r_in * sa
        y_out, z_out = wy + r_out * ca, wheel_r + r_out * sa
        verts.extend([
            (x_in, y_in, z_in),
            (x_out, y_in, z_in),
            (x_out, y_out, z_out),
            (x_in, y_out, z_out),
        ])
    faces = []
    for i in range(segs):
        a, b = i * 4, (i + 1) * 4
        for k in range(4):
            nk = (k + 1) % 4
            if side_x > 0:
                faces.append((a + k, a + nk, b + nk, b + k))
            else:
                faces.append((a + k, b + k, b + nk, a + nk))
    return make_mesh(name, verts, faces, mat, parent, smooth=True)


def wheel_assembly(prefix, wx, wy, radius, width, steer_parent=None):
    """构建精准接地 Z=0 的胎肩倒角轮胎、防共面穿模双色五辐轮毂与独立不随轮转卡钳。"""
    parent_node = steer_parent if steer_parent is not None else root
    wheel_pivot = link(prefix, pos=(wx, wy, radius), parent=parent_node)

    n_rot = 36
    hw = width * 0.5
    r_rim = radius * 0.62
    profile = [
        (-hw * 0.78, r_rim),
        (-hw, r_rim + 0.03),
        (-hw, radius - 0.032),
        (-hw * 0.78, radius),
        (hw * 0.78, radius),
        (hw, radius - 0.032),
        (hw, r_rim + 0.03),
        (hw * 0.78, r_rim),
    ]
    np = len(profile)
    t_verts = []
    for i in range(n_rot):
        a = tau * i / n_rot
        ca, sa = cos(a), sin(a)
        for px, pr in profile:
            t_verts.append((px, pr * ca, pr * sa))
    t_faces = []
    for i in range(n_rot):
        ni = (i + 1) % n_rot
        for j in range(np):
            nj = (j + 1) % np
            t_faces.append((i * np + j, ni * np + j, ni * np + nj, i * np + nj))
    make_mesh(f'{prefix}_Tire', t_verts, t_faces, tire_rubber, wheel_pivot, pos=(wx, wy, radius), smooth=True)

    side_sign = 1.0 if wx > 0 else -1.0
    # 深灰轮毂底盘缩进在内部（距离轮辐外表面留 2.5cm 间隙，彻底杜绝 Z-fighting 穿模）
    disc_verts = []
    for s in (-1, 1):
        for i in range(20):
            a = tau * i / 20
            disc_verts.append((s * hw * 0.36, r_rim * 0.96 * cos(a), r_rim * 0.96 * sin(a)))
    disc_faces = []
    for i in range(20):
        ni = (i + 1) % 20
        disc_faces.append((i, ni, 20 + ni, 20 + i))
    disc_faces.append(tuple(reversed(range(20))))
    disc_faces.append(tuple(range(20, 40)))
    make_mesh(f'{prefix}_RimBarrel', disc_verts, disc_faces, rim_dark, wheel_pivot, pos=(wx, wy, radius), smooth=True)

    # 五辐立体铝合金轮辐（位于外侧清晰可见）
    hub_x = wx + side_sign * (hw * 0.56)
    for k in range(5):
        ang = tau * k / 5.0
        spoke_r = r_rim * 0.52
        sy = wy + spoke_r * cos(ang)
        sz = radius + spoke_r * sin(ang)
        sp = box(f'{prefix}_Spoke_{k}', (hub_x, sy, sz), (0.032, 0.052, r_rim * 0.88), rim_alloy, radius=0.006, parent=wheel_pivot, steps=1)
        sp.rotation_euler.x = ang - pi * 0.5
        # 分叉轮辐和内圈高光都随车轮滚动，沿用已有铝合金材质。
        a = ang + 0.21
        rib = box(f'{prefix}_Fin_{k}', (hub_x, wy + r_rim * 0.66 * cos(a), radius + r_rim * 0.66 * sin(a)),
                  (0.028, 0.017, r_rim * 0.73), rim_alloy, radius=0.004, parent=wheel_pivot, steps=1)
        rib.rotation_euler.x = a - pi * 0.5 + 0.28

    box(f'{prefix}_HubCap', (wx + side_sign * (hw * 0.64), wy, radius), (0.028, 0.095, 0.095), chrome_trim, radius=0.012, parent=wheel_pivot, steps=2)

    # 刹车卡钳（挂在转向节/车身，不随车轮自转）
    cal_x = wx - side_sign * 0.04
    cal_y = wy + (0.12 if wy < 0 else -0.12)
    box(f'{prefix}_Caliper', (cal_x, cal_y, radius + 0.02), (0.068, 0.085, 0.115), trim_orange, radius=0.010, parent=parent_node, steps=1)
    return wheel_pivot


# 核心车体尺寸（严格对齐 BODY_DIMENSIONS.taxi: 长 4.52m, 宽 1.92m, 高 1.66m）
WHEEL_R = 0.355
WHEEL_W = 0.235
FRONT_Y = -1.42
REAR_Y = 1.42
TRACK_X = 0.825

root = link('CarAionY')

steer_fl = link('Steer.FL', pos=(-TRACK_X, FRONT_Y, WHEEL_R), parent=root)
steer_fr = link('Steer.FR', pos=(TRACK_X, FRONT_Y, WHEEL_R), parent=root)
wheel_fl = wheel_assembly('Wheel.FL', -TRACK_X, FRONT_Y, WHEEL_R, WHEEL_W, steer_fl)
wheel_fr = wheel_assembly('Wheel.FR', TRACK_X, FRONT_Y, WHEEL_R, WHEEL_W, steer_fr)
wheel_rl = wheel_assembly('Wheel.RL', -TRACK_X, REAR_Y, WHEEL_R, WHEEL_W, root)
wheel_rr = wheel_assembly('Wheel.RR', TRACK_X, REAR_Y, WHEEL_R, WHEEL_W, root)

link('CamFirstPerson', pos=(0.38, 0.00, 1.42), parent=root)

# 1. 下车身主壳体（精准规整的紧凑 SUV 侧面与立体腰线，无枕头鼓包）
#    slice = (y, z_bot, z_mid, z_top, hw_bot, hw_mid, hw_top)
extruded_car_section('LowerBody', [
    (-2.22, 0.36, 0.62, 0.80, 0.72, 0.82, 0.78),   # 简洁封闭电车前脸
    (-2.02, 0.30, 0.68, 0.94, 0.86, 0.92, 0.88),   # 前机盖前缘
    (-1.18, 0.30, 0.70, 1.04, 0.93, 0.95, 0.90),   # A 柱根部与前翼子板
    (0.00,  0.30, 0.72, 1.05, 0.93, 0.95, 0.90),   # 前后门腰线
    (1.45,  0.31, 0.74, 1.08, 0.92, 0.94, 0.89),   # 后翼子板
    (2.08,  0.35, 0.76, 1.07, 0.86, 0.90, 0.85),   # 车尾收束
    (2.23,  0.42, 0.78, 1.02, 0.76, 0.82, 0.78),   # 尾门平面
], body_paint, root, bevel_w=0.055, bevel_segs=3)

# 2. 深炭黑 SUV 下包围裙边 + 连续轮眉 + 标志性橙色侧裙饰条
extruded_car_section('LowerCladding', [
    (-2.24, 0.24, 0.34, 0.42, 0.73, 0.78, 0.77),
    (-1.96, 0.22, 0.32, 0.41, 0.88, 0.92, 0.91),
    (1.96,  0.22, 0.32, 0.41, 0.88, 0.92, 0.91),
    (2.24,  0.28, 0.38, 0.46, 0.76, 0.81, 0.80),
], cladding_dark, root, bevel_w=0.025, bevel_segs=2)

for sx in (-1, 1):
    continuous_wheel_arch(f'ArchF_{sx}', sx, FRONT_Y, WHEEL_R, cladding_dark, root)
    continuous_wheel_arch(f'ArchR_{sx}', sx, REAR_Y, WHEEL_R, cladding_dark, root)
    box(f'OrangeSideTrim_{sx}', (sx * 0.935, 0.0, 0.32), (0.032, 1.84, 0.058), trim_orange, radius=0.008, parent=root, steps=1)

# 3. 熏黑乘员舱玻璃温室（规整梯形大倾角挡风玻璃 + 悬浮环绕窗带，与下车身严密咬合）
extruded_car_section('CabinGlass', [
    (-1.22, 0.98, 1.02, 1.05, 0.84, 0.84, 0.82),
    (-0.52, 1.00, 1.32, 1.56, 0.87, 0.82, 0.73),   # 利落大倾角 A 柱与前挡风
    (1.83,  1.02, 1.34, 1.56, 0.86, 0.81, 0.72),   # 宽敞高顶后排温室
    (2.17,  1.00, 1.05, 1.08, 0.80, 0.79, 0.76),   # 倾斜后尾窗
], glass_tint, root, bevel_w=0.032, bevel_segs=2)

# 两侧黑色 B/C 柱窗框（紧贴侧窗斜度，不突兀外露）
for sx in (-1, 1):
    for py in (0.12, 1.06, 1.79):
        p_ob = box(f'Pillar_{sx}_{py}', (sx * 0.801, py, 1.30), (0.044, 0.11, 0.51), pillar_gloss, radius=0.008, parent=root, steps=1)
        p_ob.rotation_euler.y = -sx * 0.28
    box('WindowSill', (sx * 0.878, 0.42, 1.045), (0.038, 2.94, 0.024), chrome_trim, 0.008, root, steps=1)
    box('Backrest', (sx * 0.38, 0.29, 1.06), (0.47, 0.15, 0.43), cladding_dark, 0.06, root, tilt_x=-0.12)
    box('Headrest', (sx * 0.38, 0.32, 1.35), (0.235, 0.135, 0.195), cladding_dark, 0.045, root)
    for py in (-0.94, 0.12, 0.97):
        for za, zb, xa, xb in [(0.40, 0.72, 0.861, 0.952), (0.72, 1.032, 0.952, 0.903)]:
            seam = box('DoorSeam', (sx * (xa+xb)/2, py, (za+zb)/2), (0.011, 0.009, zb-za+0.012), cladding_dark, parent=root)
            seam.rotation_euler.y = sx * (xb-xa)/(zb-za)

# 4. 黑色悬浮式车顶盖（严丝合缝盖住温室顶缘，带尾翼与鲨鱼鳍天线）
extruded_car_section('FloatingRoof', [
    (-0.54, 1.53, 1.58, 1.61, 0.74, 0.74, 0.70),
    (0.45,  1.55, 1.60, 1.63, 0.75, 0.75, 0.71),
    (1.48,  1.54, 1.59, 1.62, 0.74, 0.74, 0.70),
    (2.02,  1.49, 1.54, 1.56, 0.70, 0.70, 0.66),
], roof_black, root, bevel_w=0.022, bevel_segs=2)
box('RearSpoiler', (0.0, 2.04, 1.53), (1.43, 0.24, 0.065), roof_black, radius=0.018, parent=root, steps=2, tilt_x=0.06)
for sx in (-1, 1):
    box('RoofRail', (sx * 0.61, 0.65, 1.63), (0.048, 2.05, 0.046), chrome_trim, 0.018, root, tilt_x=0.006)
    for py in (-0.30, 1.56):
        box('RailSupport', (sx * 0.61, py, 1.609), (0.054, 0.21, 0.053), pillar_gloss, 0.016, root)
box('SharkFin', (0.0, 1.38, 1.645), (0.038, 0.18, 0.055), roof_black, radius=0.010, parent=root, steps=1, tilt_x=-0.16)

# 5. 嵌入式前格栅 + Aion Y 标志性“天使之翼”LED 日行灯（灯芯居前清晰发光，紧贴车鼻不外飘）
box('FrontGrille', (0.0, -2.21, 0.44), (1.16, 0.08, 0.15), pillar_gloss, radius=0.016, parent=root, steps=1)
box('FrontOrangeLip', (0.0, -2.23, 0.34), (0.94, 0.05, 0.035), trim_orange, radius=0.008, parent=root, steps=1)
for sx in (-1, 1):
    # 嵌入式黑色灯腔 + 居前清晰可见的白色眉灯与标志性双垂翼 LED
    box(f'HeadHousing_{sx}', (sx * 0.58, -2.14, 0.76), (0.34, 0.10, 0.10), pillar_gloss, radius=0.014, parent=root, steps=1, tilt_z=-sx * 0.10)
    box(f'HeadLightMain_{sx}', (sx * 0.58, -2.215, 0.765), (0.32, 0.045, 0.046), drl_led, radius=0.010, parent=root, steps=1, tilt_z=-sx * 0.10)
    box(f'WingDrlOuter_{sx}', (sx * 0.70, -2.212, 0.63), (0.042, 0.045, 0.22), drl_led, radius=0.008, parent=root, steps=1, tilt_z=-sx * 0.10)
    box(f'WingDrlInner_{sx}', (sx * 0.62, -2.216, 0.635), (0.032, 0.040, 0.15), drl_led, radius=0.007, parent=root, steps=1, tilt_z=-sx * 0.08)

    # 双侧流线外后视镜
    box(f'MirrorArm_{sx}', (sx * 0.90, -0.78, 1.08), (0.14, 0.05, 0.045), pillar_gloss, radius=0.008, parent=root, steps=1)
    box(f'MirrorCap_{sx}', (sx * 1.00, -0.75, 1.11), (0.16, 0.12, 0.095), roof_black, radius=0.022, parent=root, steps=2)

    # 隐藏式门把手亮条
    for hy in (-0.28, 0.68):
        box(f'DoorHandle_{sx}_{hy}', (sx * 0.935, hy, 0.89), (0.024, 0.17, 0.032), chrome_trim, radius=0.006, parent=root, steps=1)

# 6. 紧贴尾门的贯穿式熏黑红尾灯 + 高位刹车灯
box('TailHousing', (0.0, 2.19, 0.93), (1.56, 0.09, 0.105), pillar_gloss, radius=0.016, parent=root, steps=1)
box('TailLightBar', (0.0, 2.231, 0.952), (1.51, 0.028, 0.021), tail_led, 0.006, root, steps=1)
box('HighStopLight', (0.0, 2.158, 1.53), (0.41, 0.02, 0.022), tail_led, 0.005, root, steps=1)
# 后窗雨刮、尾门压线、牌照底座和分段光带复用车身材质，合并进静态壳体。
box('WiperPivot', (-0.22, 2.157, 1.103), (0.07, 0.07, 0.052), cladding_dark, 0.015, root)
box('WiperBlade', (0.055, 2.135, 1.141), (0.58, 0.03, 0.021), pillar_gloss, 0.007, root, tilt_x=-0.55)
box('HatchLip', (0, 2.229, 0.77), (0.67, 0.038, 0.034), chrome_trim, 0.009, root)
box('PlateInset', (0, 2.232, 0.62), (0.54, 0.026, 0.175), cladding_dark, 0.01, root)
box('HatchSeam', (0, 2.226, 0.475), (1.25, 0.016, 0.012), cladding_dark, parent=root)
box('Diffuser', (0, 2.227, 0.345), (1.14, 0.042, 0.086), rim_dark, 0.016, root)
box('RearSkid', (0, 2.236, 0.29), (1.05, 0.032, 0.03), chrome_trim, 0.009, root)
for sx in (-1, 1):
    for k in range(6):
        box('TailSegment', (sx * (0.48 + k * 0.045), 2.237, 0.908), (0.031, 0.016, 0.024 + k * 0.004), tail_led, parent=root)
    box('TailCorner', (sx * 0.75, 2.22, 0.887), (0.044, 0.048, 0.126), tail_led, 0.013, root)
    box('HatchEdge', (sx * 0.64, 2.229, 0.674), (0.012, 0.012, 0.39), cladding_dark, parent=root).rotation_euler.y = sx * 0.10
    box('Reflector', (sx * 0.698, 2.231, 0.402), (0.16, 0.026, 0.032), tail_led, 0.008, root)
    for k in range(3):
        box('DiffuserFin', (sx * (0.15 + 0.14*k), 2.245, 0.346), (0.022, 0.024, 0.069), pillar_gloss, parent=root)

# 7. 前后独立空白车牌挂点 PlateFront / PlateRear + 标准 UV 车牌面
def make_plate(empty_name, face_name, pos, facing_front):
    emp = link(empty_name, pos=pos, parent=root)
    pw, ph = 0.48, 0.14
    if facing_front:
        verts = [(-pw * 0.5, 0.0, -ph * 0.5), (pw * 0.5, 0.0, -ph * 0.5), (pw * 0.5, 0.0, ph * 0.5), (-pw * 0.5, 0.0, ph * 0.5)]
    else:
        verts = [(pw * 0.5, 0.0, -ph * 0.5), (-pw * 0.5, 0.0, -ph * 0.5), (-pw * 0.5, 0.0, ph * 0.5), (pw * 0.5, 0.0, ph * 0.5)]
    data = bpy.data.meshes.new(face_name)
    data.from_pydata(verts, [], [(0, 1, 2, 3)])
    data.materials.append(plate_blank)
    uv_layer = data.uv_layers.new(name='UVMap')
    for li, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv_layer.data[li].uv = uv
    data.update()
    link(face_name, data, pos=pos, parent=emp)
    return emp


make_plate('PlateFront', 'PlateFrontFace', (0.0, -2.238, 0.56), facing_front=True)
make_plate('PlateRear', 'PlateRearFace', (0.0, 2.248, 0.62), facing_front=False)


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
    bg.inputs['Color'].default_value = (0.60, 0.63, 0.67, 1.0)
    bg.inputs['Strength'].default_value = 0.85
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'CFD2D6', 0.0, 0.86))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('Softbox', (4.8, -5.4, 5.2), 950, 4.8, (1.0, 0.98, 0.95)),
        ('Fill', (-4.6, -4.4, 3.6), 460, 4.5, (0.93, 0.96, 1.0)),
        ('Rim', (-3.8, 5.2, 4.4), 680, 4.0, (0.92, 0.96, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0, 0.78)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (4.8, -5.6, 1.25), (0, 0.0, 0.78), lens=54)
    scene.camera = camera
    return camera


parts = list(scene.objects)
studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'car-aion-y.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


all_meshes = [ob for ob in parts if ob.type == 'MESH']
select(all_meshes)
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()

for pivot in [root, steer_fl, steer_fr, wheel_fl, wheel_fr, wheel_rl, wheel_rr]:
    pieces = [ob for ob in pivot.children if ob.type == 'MESH']
    if len(pieces) < 2:
        if len(pieces) == 1:
            pieces[0].name = pivot.name + '_Mesh'
        continue
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = pivot.name + '_Mesh'

glb = out / 'car-aion-y.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()

objects = list(scene.objects)
meshes = [ob for ob in objects if ob.type == 'MESH']
points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]
report = {
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'meshes': len(meshes),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'pivots_blender_world_m': {
        ob.name: {
            'parent': ob.parent.name if ob.parent else None,
            'xyz': [round(v, 5) for v in ob.matrix_world.translation],
        }
        for ob in objects if ob.type == 'EMPTY'
    },
}
(out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('CarAionY output:', out, flush=True)

camera = studio()
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)

frame(camera, (7.8, 0.0, 0.15), (0, 0.0, 0.80), width=5.5)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)

for sname in ('Steer.FL', 'Steer.FR'):
    if sname in scene.objects:
        sp = scene.objects[sname]
        sp.rotation_mode = 'QUATERNION'
        sp.rotation_quaternion = Quaternion((0, 0, 1), radians(22))
bpy.context.view_layer.update()
frame(camera, (-4.6, 5.4, 1.35), (0, 0.0, 0.80), lens=54)
scene.render.filepath = str(out / 'rear.png')
bpy.ops.render.render(write_still=True)
