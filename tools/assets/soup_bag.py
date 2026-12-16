'''在 Blender 后台生成广州街坊面馆软质外卖汤面餐袋母版（gz-soup-bag）。

尺寸与锚点对齐 docs/execution/06-ai-semi-realistic-assets.md 与 docs/blender-agent-guide.md：
- 宽 × 高 × 深：约 0.28m × 0.36m × 0.24m（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：袋底中心 (0, 0, 0)，最低点 Z = 0
- 挂点：Ticket（位于袋身正面平整区域，下挂独立 UV 空白小票面 TicketFace，供 Three.js 运行时换 21/27 票号）
'''

import json
from math import cos, exp, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-soup-bag'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, metallic=0.0, roughness=0.45, sheen=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if 'Sheen Weight' in shader.inputs:
        shader.inputs['Sheen Weight'].default_value = sheen
    return mat


# 暖白略带微灰乳感的外卖塑料薄膜，克制反光并突出褶皱明暗体积
bag_film = material('Warm white film', 'E7DFCE', metallic=0.0, roughness=0.34, sheen=0.18)
bag_knot = material('Warm white film folded', 'DCD2BE', metallic=0.0, roughness=0.40, sheen=0.14)
# 略微偏暖亮白的热敏小票纸，便于在袋身正面一眼区分空白贴纸区
ticket_paper = material('Blank ticket paper', 'F6F2E8', metallic=0.0, roughness=0.86)
ticket_edge = material('Ticket shadow backing', 'CFC6B4', metallic=0.0, roughness=0.90)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.025
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent)


def loft_closed_rings(name, rings, mat, parent, cap_bottom=True, cap_top=True):
    n = len(rings[0])
    k = len(rings)
    verts = [v for r in rings for v in r]
    faces = []
    for j in range(k - 1):
        a, b = j * n, (j + 1) * n
        for i in range(n):
            ni = (i + 1) % n
            faces.append((a + i, a + ni, b + ni, b + i))
    if cap_bottom:
        c_idx = len(verts)
        bc = sum((Vector(v) for v in rings[0]), Vector()) / n
        verts.append((bc.x, bc.y, rings[0][0][2]))
        for i in range(n):
            ni = (i + 1) % n
            faces.append((c_idx, ni, i))
    if cap_top:
        c_idx = len(verts)
        top_start = (k - 1) * n
        tc = sum((Vector(v) for v in rings[-1]), Vector()) / n
        verts.append((tc.x, tc.y, tc.z))
        for i in range(n):
            ni = (i + 1) % n
            faces.append((c_idx, top_start + i, top_start + ni))
    ob = make_mesh(name, verts, faces, mat, parent, smooth=True)
    if cap_bottom:
        for p in ob.data.polygons:
            if all(ob.data.vertices[vi].co.z < 0.002 for vi in p.vertices):
                p.use_smooth = False
    return ob


def cubic_bezier(p0, p1, p2, p3, steps):
    pts = []
    for i in range(steps + 1):
        t = i / float(steps)
        mt = 1.0 - t
        p = (mt ** 3) * p0 + 3 * (mt ** 2) * t * p1 + 3 * mt * (t ** 2) * p2 + (t ** 3) * p3
        pts.append(p)
    return pts


def soft_handle_ear(name, p0, p1, p2, p3, w_start, w_mid, w_end, twist_rad, mat, parent, steps=16):
    """用三次贝塞尔曲线 + 柔薄双弧带截面构建自然软垂的塑料袋打结提手耳。"""
    pts = cubic_bezier(Vector(p0), Vector(p1), Vector(p2), Vector(p3), steps)
    rings = []
    for i, p in enumerate(pts):
        s = i / float(steps)
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((0.0, 1.0, 0.0))
        if abs(t.dot(ref)) > 0.88:
            ref = Vector((1.0, 0.0, 0.0))
        u0 = (ref - ref.dot(t) * t).normalized()
        v0 = t.cross(u0).normalized()
        # 提手沿曲线轻度自然翻卷
        ang = twist_rad * s
        u = u0 * cos(ang) + v0 * sin(ang)
        v = -u0 * sin(ang) + v0 * cos(ang)

        # 宽度先舒展再柔和收尖，带轻微中心折皱弧
        w = (1.0 - s) * (1.0 - s) * w_start + 2 * (1.0 - s) * s * w_mid + s * s * w_end
        hw = w * 0.5
        ht = 0.0022
        cup = 0.004 * sin(pi * s)
        profile = [
            (-hw, cup),
            (-hw * 0.55, ht * 0.6),
            (0.0, -cup * 0.5 + ht),
            (hw * 0.55, ht * 0.6),
            (hw, cup),
            (hw * 0.55, -ht * 0.6),
            (0.0, -cup * 0.5 - ht),
            (-hw * 0.55, -ht * 0.6),
        ]
        rings.append([tuple(p + px * u + py * v) for px, py in profile])
    return loft_closed_rings(name, rings, mat, parent, cap_bottom=True, cap_top=True)


def twisted_knot_strand(name, p0, p1, p2, p3, rx, ry, mat, parent, steps=12):
    """用交叉拧紧的扁椭柱体构成真实的塑料袋双股打结结节，避免圆球感。"""
    pts = cubic_bezier(Vector(p0), Vector(p1), Vector(p2), Vector(p3), steps)
    rings = []
    segs = 10
    for i, p in enumerate(pts):
        s = i / float(steps)
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.85 else Vector((0.0, 1.0, 0.0))
        u = (ref - ref.dot(t) * t).normalized()
        v = t.cross(u).normalized()
        scale = 0.72 + 0.36 * sin(pi * s)
        ring = []
        for j in range(segs):
            a = tau * j / segs
            ring.append(tuple(p + (rx * scale * cos(a)) * u + (ry * scale * sin(a)) * v))
        rings.append(ring)
    return loft_closed_rings(name, rings, mat, parent, cap_bottom=True, cap_top=True)


root = link('SoupBag')

# 1. 袋身主体：44 细分环 × 13 层截面
#    底部稳贴地面 → 下部由圆形塑料汤碗撑出清晰鼓肚与碗沿过渡肩 → 上部放射状捏皱收拢进结口
# (z, rx, ry, wrinkle_amp, front_flat)
profile_sections = [
    (0.000, 0.098, 0.092, 0.0000, 0.0),
    (0.012, 0.120, 0.110, 0.0012, 0.15),
    (0.036, 0.134, 0.118, 0.0018, 0.45),
    (0.072, 0.140, 0.121, 0.0020, 0.85),  # 汤碗中腹（宽 0.28m × 深 0.24m）
    (0.105, 0.141, 0.120, 0.0024, 0.96),  # 汤碗顶沿处微凸支撑肩
    (0.126, 0.132, 0.113, 0.0038, 0.90),  # 碗沿上方开始向内收折
    (0.152, 0.116, 0.098, 0.0058, 0.55),
    (0.180, 0.092, 0.078, 0.0076, 0.18),  # 手攥袋口明显竖向褶皱区
    (0.208, 0.066, 0.056, 0.0082, 0.00),
    (0.234, 0.041, 0.035, 0.0068, 0.00),
    (0.256, 0.025, 0.021, 0.0040, 0.00),
    (0.272, 0.019, 0.017, 0.0022, 0.00),
]

N_SEG = 44
body_rings = []
for z, rx, ry, wamp, fflat in profile_sections:
    ring = []
    for i in range(N_SEG):
        ang = tau * i / N_SEG
        ca, sa = cos(ang), sin(ang)
        # 袋身正面朝 -Y（sa ≈ -1），为票号留出平稳微凹少褶区
        front_weight = exp(-(((sa + 1.0) / 0.38) ** 2)) * fflat
        # 竖向放射状捏皱（从碗沿斜拉汇集到袋口结节）
        pleat = (
            0.48 * sin(ang * 6.0 + 0.3)
            + 0.32 * cos(ang * 9.0 - z * 6.0)
            + 0.20 * sin(ang * 13.0 + 1.1)
        )
        wrinkle = wamp * pleat * (1.0 - 0.88 * front_weight)
        # 底部塑料袋左右侧折角略微饱满
        gusset = 0.0045 * (ca ** 4) * max(0.0, 1.0 - z / 0.18)
        x = (rx + gusset + wrinkle) * ca
        y = (ry + wrinkle) * sa
        if front_weight > 0.01 and y < 0:
            y = y * (1.0 - 0.055 * front_weight)
        ring.append((x, y, z))
    body_rings.append(ring)

loft_closed_rings('BagBody', body_rings, bag_film, root, cap_bottom=True, cap_top=True)

# 2. 真实双股斜向交叉打结结节（替代圆球结，高度 Z ≈ 0.260 ~ 0.302）
twisted_knot_strand(
    'KnotStrand_A',
    (-0.026, -0.016, 0.266),
    (-0.016, -0.026, 0.292),
    (0.018, 0.020, 0.298),
    (0.028, 0.014, 0.272),
    0.015,
    0.010,
    bag_knot,
    root,
)
twisted_knot_strand(
    'KnotStrand_B',
    (0.024, -0.018, 0.266),
    (0.012, -0.024, 0.288),
    (-0.014, 0.018, 0.294),
    (-0.026, 0.015, 0.270),
    0.014,
    0.009,
    bag_knot,
    root,
)

# 3. 顶部两根柔顺自然翻折的半宽塑料袋提手耳（总高约 0.36m）
soft_handle_ear(
    'HandleEar_L',
    (-0.014, -0.004, 0.282),
    (-0.036, -0.014, 0.352),
    (-0.088, -0.010, 0.364),
    (-0.106, 0.018, 0.306),
    w_start=0.022,
    w_mid=0.044,
    w_end=0.028,
    twist_rad=0.65,
    mat=bag_film,
    parent=root,
    steps=16,
)
soft_handle_ear(
    'HandleEar_R',
    (0.014, 0.005, 0.282),
    (0.038, 0.012, 0.346),
    (0.086, -0.006, 0.352),
    (0.100, -0.022, 0.298),
    w_start=0.022,
    w_mid=0.042,
    w_end=0.026,
    twist_rad=-0.58,
    mat=bag_film,
    parent=root,
    steps=16,
)

# 4. 正面独立票号挂点 Ticket + 极薄热敏小票衬底与独立 UV 贴纸面 TicketFace
ticket_pos = (0.0, -0.116, 0.104)
ticket_empty = link('Ticket', pos=ticket_pos, parent=root)

tw, th = 0.072, 0.056
# 1.5mm 衬底增加微弱边缘厚度，视觉上清晰可辨小票位置
b_verts = [
    (-tw * 0.5 - 0.0015, 0.0012, -th * 0.5 - 0.0015),
    (tw * 0.5 + 0.0015, 0.0012, -th * 0.5 - 0.0015),
    (tw * 0.5 + 0.0015, 0.0038, th * 0.5 + 0.0015),
    (-tw * 0.5 - 0.0015, 0.0038, th * 0.5 + 0.0015),
]
back_ob = make_mesh('TicketBack', b_verts, [(0, 1, 2, 3)], ticket_edge, root, pos=ticket_pos, smooth=False)
back_ob.rotation_euler.x = -0.06

t_verts = [
    (-tw * 0.5, 0.0, -th * 0.5),
    (tw * 0.5, 0.0, -th * 0.5),
    (tw * 0.5, 0.0024, th * 0.5),
    (-tw * 0.5, 0.0024, th * 0.5),
]
t_mesh_data = bpy.data.meshes.new('TicketFace')
t_mesh_data.from_pydata(t_verts, [], [(0, 1, 2, 3)])
t_mesh_data.materials.append(ticket_paper)
uv_layer = t_mesh_data.uv_layers.new(name='UVMap')
for loop_idx, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
    uv_layer.data[loop_idx].uv = uv
t_mesh_data.update()
ticket_ob = link('TicketFace', t_mesh_data, pos=ticket_pos, parent=ticket_empty)
ticket_ob.rotation_euler.x = -0.06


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
    bg.inputs['Color'].default_value = (0.58, 0.60, 0.62, 1.0)
    bg.inputs['Strength'].default_value = 0.85
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 28
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-8, -8, 0), (8, -8, 0), (8, 8, 0), (-8, 8, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'CFD2D6', 0.0, 0.86))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('Softbox', (0.78, -0.82, 0.95), 42, 0.85, (1.0, 0.98, 0.94)),
        ('Fill', (-0.75, -0.70, 0.72), 18, 0.90, (0.93, 0.96, 1.0)),
        ('Rim', (-0.55, 0.85, 0.90), 38, 0.75, (0.92, 0.96, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0, 0.17)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (0.44, -0.76, 0.32), (0, 0, 0.175), lens=68)
    scene.camera = camera
    return camera


parts = list(scene.objects)
studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'soup-bag.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


bag_meshes = [ob for ob in root.children if ob.type == 'MESH']
select(bag_meshes)
for ob in bag_meshes:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()
bpy.ops.object.join()
bpy.context.object.name = 'SoupBag_Mesh'

glb = out / 'soup-bag.glb'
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
print('SoupBag output:', out, flush=True)

camera = studio()
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)

frame(camera, (0.95, 0.0, 0.06), (0, 0, 0.175), width=0.52)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)

frame(camera, (-0.42, 0.72, 0.36), (0, 0, 0.175), lens=68)
scene.render.filepath = str(out / 'rear.png')
bpy.ops.render.render(write_still=True)
