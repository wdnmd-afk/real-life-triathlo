'''在 Blender 后台生成广州道路施工水马与交通锥桶套件（gz-street-props）。

尺寸严格对齐 client/drive3d/collision3d.ts（BODY_DIMENSIONS.roadwork: halfWidth=2.2, halfLength=1.9, height=1.1）：
- 宽 × 深 × 高：约 3.80m × 2.86m × 1.12m（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：底面中心 (0, 0, 0)，最低点 Z = 0
- 结构：双联红白反光条塑料注水施工水马（梯形加宽防倾底座+注水口+反光贴带）+ 四只橙白双色反光橡胶交通雪糕筒 + 中央便携警示反光牌
'''

import json
from math import cos, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-street-props'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, metallic=0.0, roughness=0.45, glow=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if glow > 0:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


barrier_red = material('Barrier safety red', 'CC3126', metallic=0.0, roughness=0.40)
barrier_white = material('Barrier off-white', 'ECEBE6', metallic=0.0, roughness=0.42)
reflect_white = material('Reflective strip white', 'F5F8FA', metallic=0.10, roughness=0.22, glow=0.35)
cone_orange = material('Cone safety orange', 'E55324', metallic=0.0, roughness=0.44)
rubber_base = material('Cone rubber black', '22252A', metallic=0.0, roughness=0.84)
warn_yellow = material('Warning sign yellow', 'EBB026', metallic=0.08, roughness=0.38)
steel_post = material('Galvanized post', '8E98A0', metallic=0.72, roughness=0.34)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.06
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=None, steps=1):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(name, verts, faces, mat, parent, center)
    if radius > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bv.segments = steps
        bv.harden_normals = True
    return ob


def loft_profile(name, x0, x1, profile_yz, mat, parent):
    """沿 X 轴挤出闭合梯形截面（精准构建水马防倾倒梯形壳体）。"""
    n = len(profile_yz)
    verts = [(x0, y, z) for (y, z) in profile_yz] + [(x1, y, z) for (y, z) in profile_yz]
    faces = []
    for i in range(n):
        ni = (i + 1) % n
        faces.append((i, ni, n + ni, n + i))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range(n, 2 * n)))
    return make_mesh(name, verts, faces, mat, parent)


def add_water_barrier(prefix, cx, cy, body_mat, parent):
    """标准广州街头红/白塑料注水施工水马（宽 1.78m × 底深 0.56m × 高 0.88m）。"""
    hw = 0.89
    prof = [
        (-0.28, 0.0),
        (0.28, 0.0),
        (0.26, 0.16),
        (0.16, 0.34),
        (0.12, 0.84),
        (0.08, 0.88),
        (-0.08, 0.88),
        (-0.12, 0.84),
        (-0.16, 0.34),
        (-0.26, 0.16),
    ]
    loft_profile(f'{prefix}_Body', cx - hw, cx + hw, prof, body_mat, parent)
    # 顶部注水口盖与两侧凸起加强肋
    box(f'{prefix}_Cap', (cx, cy, 0.895), (0.11, 0.11, 0.03), rubber_base, radius=0.008, parent=parent)
    for rx in (-0.54, 0.0, 0.54):
        box(f'{prefix}_Rib_{rx}', (cx + rx, cy, 0.52), (0.06, 0.28, 0.44), body_mat, radius=0.008, parent=parent)
    # 前后两面白色反光警示贴条
    for sy in (-1, 1):
        box(f'{prefix}_Ref_{sy}', (cx, cy + sy * 0.145, 0.66), (1.46, 0.014, 0.14), reflect_white, parent=parent)


def add_traffic_cone(prefix, cx, cy, parent):
    """橙白双色橡胶防滑底座交通雪糕筒（底宽 0.38m × 高 0.78m，严格接地 Z = 0）。"""
    box(f'{prefix}_Base', (cx, cy, 0.025), (0.38, 0.38, 0.05), rubber_base, radius=0.008, parent=parent)
    segs = 12

    def frustum(suffix, z0, z1, r0, r1, mat):
        verts = []
        for z, r in ((z0, r0), (z1, r1)):
            for i in range(segs):
                a = tau * i / segs
                verts.append((cx + r * cos(a), cy + r * sin(a), z))
        faces = []
        for i in range(segs):
            ni = (i + 1) % segs
            faces.append((i, ni, segs + ni, segs + i))
        faces.append(tuple(range(segs, 2 * segs)))
        make_mesh(f'{prefix}_{suffix}', verts, faces, mat, parent, smooth=True)

    frustum('Low', 0.048, 0.34, 0.138, 0.095, cone_orange)
    frustum('Band1', 0.34, 0.47, 0.095, 0.076, reflect_white)
    frustum('Mid', 0.47, 0.57, 0.076, 0.062, cone_orange)
    frustum('Band2', 0.57, 0.66, 0.062, 0.048, reflect_white)
    frustum('Tip', 0.66, 0.78, 0.048, 0.026, cone_orange)


root = link('StreetPropsRoadwork')

# 1. 中央双联红白注水施工水马（错色拼接，街头高辨识度）
add_water_barrier('BarrierL', -0.92, 0.0, barrier_red, root)
add_water_barrier('BarrierR', 0.92, 0.0, barrier_white, root)
# 水马中央连接销与黄黑斜纹警示立牌
box('SignPole', (0.0, 0.0, 0.56), (0.045, 0.045, 1.12), steel_post, parent=root)
box('SignBoard', (0.0, 0.0, 1.02), (0.64, 0.036, 0.24), warn_yellow, radius=0.006, parent=root)
for sx in (-0.18, 0.0, 0.18):
    box(f'SignStripe_{sx}', (sx, 0.0, 1.02), (0.07, 0.042, 0.22), rubber_base, parent=root)

# 2. 四角橙白反光交通雪糕筒
for idx, (cx, cy) in enumerate([(-1.58, -1.16), (1.58, -1.16), (-1.58, 1.16), (1.58, 1.16)]):
    add_traffic_cone(f'Cone_{idx}', cx, cy, root)

# 合并静态网格为单 Mesh，保留多材质槽
bpy.context.view_layer.update()
meshes = [o for o in scene.objects if o.type == 'MESH']
for o in meshes:
    for mod in list(o.modifiers):
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)

bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.join()
joined = bpy.context.view_layer.objects.active
joined.name = 'StreetPropsRoadworkMesh'

bpy.ops.wm.save_as_mainfile(filepath=str(out / 'street-props.blend'))
glb_path = out / 'street-props.glb'
bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format='GLB', use_selection=False, export_apply=True)

# 重导入 GLB 校验与三视角 Cycles 棚拍
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb_path))
bpy.context.view_layer.update()

imported = [o for o in scene.objects if o.type == 'MESH']
mins = Vector((1e9, 1e9, 1e9))
maxs = Vector((-1e9, -1e9, -1e9))
tris = 0
mat_names = set()
for o in imported:
    for c in o.bound_box:
        wc = o.matrix_world @ Vector(c)
        mins = Vector((min(mins.x, wc.x), min(mins.y, wc.y), min(mins.z, wc.z)))
        maxs = Vector((max(maxs.x, wc.x), max(maxs.y, wc.y), max(maxs.z, wc.z)))
    o.data.calc_loop_triangles()
    tris += len(o.data.loop_triangles)
    for m in o.data.materials:
        if m:
            mat_names.add(m.name)

size = maxs - mins
asset_info = {
    'blender': bpy.app.version_string,
    'glb_bytes': glb_path.stat().st_size,
    'triangles': tris,
    'meshes': len(imported),
    'materials': sorted(mat_names),
    'width_length_height_m': [round(size.x, 4), round(size.y, 4), round(size.z, 4)],
    'lowest_z_m': round(mins.z, 5),
}
(out / 'asset.json').write_text(json.dumps(asset_info, indent=2, ensure_ascii=False), encoding='utf-8')

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = 960
scene.render.resolution_y = 720

world = bpy.data.worlds.new('Studio')
scene.world = world
bg = world.node_tree.nodes.get('Background')
bg.inputs['Color'].default_value = (0.72, 0.74, 0.76, 1.0)
bg.inputs['Strength'].default_value = 0.85

key_data = bpy.data.lights.new('Key', 'AREA')
key_data.energy = 320
key_data.size = 5.0
key = bpy.data.objects.new('Key', key_data)
scene.collection.objects.link(key)
key.location = (4.2, -4.8, 4.6)
key.rotation_euler = (Vector((0, 0, 0.5)) - key.location).to_track_quat('-Z', 'Y').to_euler()

fill_data = bpy.data.lights.new('Fill', 'AREA')
fill_data.energy = 140
fill_data.size = 5.0
fill = bpy.data.objects.new('Fill', fill_data)
scene.collection.objects.link(fill)
fill.location = (-4.0, -2.5, 3.0)
fill.rotation_euler = (Vector((0, 0, 0.5)) - fill.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Cam')
cam_data.lens = 40
cam = bpy.data.objects.new('Cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

aim = Vector((0.0, 0.0, 0.48))
for shot, loc in [
    ('front', (3.2, -4.6, 2.05)),
    ('side', (5.0, -0.4, 1.45)),
    ('rear', (-3.0, 4.6, 2.05)),
]:
    cam.location = Vector(loc)
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{shot}.png')
    bpy.ops.render.render(write_still=True)

print(f'StreetProps output: {out}')
