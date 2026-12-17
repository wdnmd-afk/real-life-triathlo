'''在 Blender 后台生成广州主干道蓝底 F 型单悬臂道路指路牌（gz-prop-road-sign-gz）。
对齐参考图 .data/art/references/props/gz-prop-road-sign-gz-ref-v1.png 与 docs/blender-agent-guide.md 规范：
- 单位米制，正面朝 -Y（导出 glTF 后朝 +Z 面向来车），顶部朝 +Z，底座法兰接地 Z=0
- 原点位于主立柱底面圆心 (0, 0, 0)，悬臂向 -X 伸入机动车道上方（导出 glTF 后在来车视角为左侧伸入行车道上方）
- 预留独立零变形 UV 空白蓝底平面 `SignFace`（正面朝 -Y），供 Three.js 运行时动态贴上广州路名/桥名 Canvas 纹理
- 单件 <= 1,500 三角面，轻量化适合全城主干道节点批量加载
'''

import json
from math import cos, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-prop-road-sign-gz'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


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


galv_steel = material('GalvanizedSteel', 'AEB6BF', 0.80, 0.34)
galv_dark = material('GalvanizedClamp', '7E8791', 0.78, 0.40)
sign_blue = material('SignBlueReflective', '0D5BB8', 0.08, 0.30)
sign_white = material('SignWhiteBorder', 'F2F5F8', 0.05, 0.34)
lamp_body = material('LampBodyDark', '2E333A', 0.35, 0.48)
lamp_led = material('LampLedWarm', 'E9F4FF', 0.05, 0.20, glow=1.6)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.08
        bpy.context.view_layer.update()
    return ob


root = link('RoadSignGZ')


def mesh(name, verts, faces, mat, parent=root, pos=(0, 0, 0), smooth=False, uvs=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    if uvs:
        uv_layer = data.uv_layers.new(name='UVMap')
        for poly in data.polygons:
            for loop_idx in poly.loop_indices:
                v_idx = data.loops[loop_idx].vertex_index
                uv_layer.data[loop_idx].uv = uvs[v_idx]
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=root, rot=(0, 0, 0), steps=2):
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
        bev = ob.modifiers.new('Bevel', 'BEVEL')
        bev.width = min(radius, a * 0.95, b * 0.95, c * 0.95)
        bev.segments = steps
    ob.rotation_euler = rot
    return ob


def rod(name, p, q, r, mat, parent=root, n=16):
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
    ob = mesh(name, verts, faces, mat, parent, smooth=True)
    ob.data.polygons[-1].use_smooth = False
    ob.data.polygons[-2].use_smooth = False
    return ob


# 1. 底部法兰盘 + 6 颗地脚螺栓 + 镀锌主立柱（高 6.35m，底座精准接地 Z=0）
rod('BaseFlange', (0, 0, 0.0), (0, 0, 0.055), 0.34, galv_dark, n=20)
for i in range(6):
    a = tau * i / 6
    bx, by = 0.27 * cos(a), 0.27 * sin(a)
    rod('AnchorBolt', (bx, by, 0.055), (bx, by, 0.145), 0.024, galv_steel, n=6)
    box('BaseRib', (0.21 * cos(a), 0.21 * sin(a), 0.14), (0.025, 0.13, 0.18), galv_dark, 0.004, rot=(0, 0, a - 1.5708), steps=1)

# 主立柱（从法兰起至 6.35m）+ 顶部防雨盖 + 底部检修门
rod('MainPole', (0, 0, 0.05), (0, 0, 6.32), 0.165, galv_steel, n=20)
rod('PoleCap', (0, 0, 6.32), (0, 0, 6.39), 0.185, galv_dark, n=20)
box('AccessDoor', (0, -0.158, 1.05), (0.18, 0.035, 0.54), galv_dark, 0.008, steps=1)
box('DoorLatch', (-0.055, -0.180, 1.05), (0.025, 0.016, 0.045), galv_steel, 0.004, steps=1)

# 2. F 型双横臂镀锌悬臂梁 + 抱箍法兰（向 +X 伸展 4.8m，对应车行道上方，牌面净空 >= 4.2m）
# 牌面宽 3.60m × 高 1.95m，中心位于 X = 2.90m, Z = 5.20m
for arm_z in (4.65, 5.75):
    # 立柱抱箍 + 法兰
    rod('PoleCollar', (0, 0, arm_z - 0.12), (0, 0, arm_z + 0.12), 0.190, galv_dark, n=18)
    box('CollarFlange', (0.24, 0, arm_z), (0.14, 0.26, 0.28), galv_dark, 0.012, steps=1)
    # 主悬臂圆管贯穿至牌背滑槽
    rod('CantileverArm', (0.16, 0, arm_z), (4.55, 0, arm_z), 0.092, galv_steel, n=14)
    # 牌背铝滑槽与 U 型卡件
    for sx in (1.55, 2.90, 4.25):
        box('BackClamp', (sx, -0.09, arm_z), (0.14, 0.10, 0.22), galv_dark, 0.010, steps=1)

# 3. 3.60m × 1.95m 圆角铝合金反光蓝牌框体 + 白色内边框 + 独立空白蓝底 SignFace（供运行时贴 Canvas 广州路名）
SIGN_CX = 2.90
SIGN_CZ = 5.20
SIGN_W = 3.60
SIGN_H = 1.95

# 铝背板与银白外框
box('SignBackPlate', (SIGN_CX, -0.155, SIGN_CZ), (SIGN_W, 0.065, SIGN_H), galv_steel, 0.055, steps=2)
# 白色反光外框层
box('SignWhiteRim', (SIGN_CX, -0.186, SIGN_CZ), (SIGN_W - 0.04, 0.018, SIGN_H - 0.04), sign_white, 0.045, steps=2)
# 独立 UV 精准映射的空白蓝底正面 SignFace（正面朝 -Y，UV [0,1] 完整铺满牌面，导出后直接替换为动态广州指路牌 CanvasTexture）
fw = (SIGN_W - 0.14) * 0.5
fh = (SIGN_H - 0.14) * 0.5
fy = -0.199
# 面向 -Y（在 Blender 从 -Y 看向 +Y 时：左为 -X，右为 +X，上为 +Z，下为 -Z）
# 导出 glTF（+Z 朝前）后：屏幕看牌面时左为 +X、右为 -X，需保证 UV u=0 在查看者左侧、u=1 在查看者右侧
face_verts = [
    (SIGN_CX - fw, fy, SIGN_CZ - fh),
    (SIGN_CX + fw, fy, SIGN_CZ - fh),
    (SIGN_CX + fw, fy, SIGN_CZ + fh),
    (SIGN_CX - fw, fy, SIGN_CZ + fh),
]
# 反转法线使其明确朝向 -Y，并使 u 从左(-X在-Y视角是左? 在Blender从(0,-10,5)看原点: +X在右, -X在左!)
# 注意 Three.js CanvasTexture flipY=false 与 flipY=true 约定：这里用标准 glTF UV (0,0)左下 -> (1,1)右上
face_uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
sign_face_ob = mesh('SignFace', face_verts, [(0, 1, 2, 3)], sign_blue, root, uvs=face_uvs)

# 4. 顶部两盏长臂 LED 牌面投光灯（对齐参考图顶部双投光灯）
for lx in (1.95, 3.85):
    rod('LampStemUp', (lx, -0.16, SIGN_CZ + SIGN_H * 0.5), (lx, -0.16, SIGN_CZ + SIGN_H * 0.5 + 0.22), 0.022, galv_dark, n=8)
    rod('LampStemOut', (lx, -0.16, SIGN_CZ + SIGN_H * 0.5 + 0.22), (lx, -0.68, SIGN_CZ + SIGN_H * 0.5 + 0.44), 0.020, galv_dark, n=8)
    box('LampHead', (lx, -0.74, SIGN_CZ + SIGN_H * 0.5 + 0.42), (0.34, 0.20, 0.08), lamp_body, 0.014, rot=(0.35, 0, 0), steps=1)
    box('LampEmit', (lx, -0.73, SIGN_CZ + SIGN_H * 0.5 + 0.375), (0.28, 0.14, 0.018), lamp_led, 0.004, rot=(0.35, 0, 0), steps=1)


# 5. 棚拍、导出 GLB 并重导入自检
def frame(camera, direction, aim, lens=50):
    camera.location = Vector(aim) + Vector(direction)
    camera.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()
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
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.68, 0.69, 0.71, 1.0)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.image_settings.file_format = 'PNG'
    for name, pos, energy, size in [
        ('Key', (6.0, -9.0, 10.0), 1800, 6.0),
        ('Fill', (-6.0, -7.0, 6.0), 900, 5.0),
        ('Rim', (2.0, 8.0, 8.0), 1000, 5.0),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size = energy, size
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((2.0, 0, 3.5)) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    cam = add('Camera', bpy.data.cameras.new('Camera'))
    frame(cam, (3.2, -10.5, 1.4), (2.1, 0, 3.4), lens=46)
    scene.camera = cam
    return cam


parts = list(scene.objects)
cam = studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'road-sign-gz.blend'))

# 保留 SignFace 为独立节点（方便运行时直接 findNodeByName('SignFace') 替换材质），其余结构合批为一个网格
static_meshes = [ob for ob in parts if ob.type == 'MESH' and ob != sign_face_ob]
bpy.ops.object.select_all(action='DESELECT')
for ob in static_meshes:
    ob.select_set(True)
bpy.context.view_layer.objects.active = static_meshes[0]
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
for ob in static_meshes:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
bpy.ops.object.join()
bpy.context.object.name = 'RoadSignFrame'

glb = out / 'road-sign-gz.glb'
bpy.ops.object.select_all(action='DESELECT')
for ob in [root, *root.children_recursive]:
    ob.select_set(True)
bpy.context.view_layer.objects.active = root
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 重导入 GLB 自检并出图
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
report = {
    'asset_id': 'gz-prop-road-sign-gz',
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'meshes': len(meshes),
    'mesh_names': sorted(ob.name for ob in meshes),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
}
(out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('RoadSignGZ output:', out, report, flush=True)

cam = studio()
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)
frame(cam, (-5.5, -9.0, 1.2), (2.0, 0, 3.4), lens=46)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)
