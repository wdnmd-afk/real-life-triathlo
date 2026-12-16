'''在 Blender 后台生成广州写字楼/小区户外智能外卖取餐柜（gz-delivery-locker）。

尺寸与锚点对齐 docs/美术资源需求表.md 与 docs/blender-agent-guide.md：
- 宽 × 深 × 高：3.40m × 0.80m × 2.30m（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：底面中心 (0, 0, 0)，最低点 Z = 0
- 结构：暖鹅黄与浅灰白拼色烤漆金属柜体、防雨挑檐、左右及中栏共 34 个带透明亚克力视窗与暖白隔板的格口、中央深色交互屏与金属支脚
'''

import json
from pathlib import Path

import bpy
from mathutils import Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-delivery-locker'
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


body_yellow = material('Locker warm yellow', 'E0AE38', metallic=0.10, roughness=0.38)
body_white = material('Locker off-white', 'E6E8E4', metallic=0.08, roughness=0.42)
frame_dark = material('Locker charcoal steel', '31373E', metallic=0.35, roughness=0.52)
cubby_inner = material('Cubby warm backing', 'EFE8D6', metallic=0.0, roughness=0.68, glow=0.22)
acrylic_win = material('Cubby acrylic window', '7D98A8', metallic=0.12, roughness=0.10)
screen_dark = material('Kiosk dark screen', '15212C', metallic=0.18, roughness=0.10, glow=0.24)
led_warm = material('Canopy warm LED', 'FFF2D2', metallic=0.0, roughness=0.20, glow=1.6)
accent_silver = material('Brushed silver', 'A9B2BA', metallic=0.80, roughness=0.30)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.06
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0)):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=None, steps=1, tilt_x=0.0):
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
    return ob


W, D, H = 3.40, 0.80, 2.30
LEG_H = 0.14
BODY_H = H - LEG_H - 0.10

root = link('DeliveryLocker')

# 1. 底部金属脚架与踢脚挡板（严格接地 Z = 0）
for lx in (-1.56, -0.54, 0.54, 1.56):
    for ly in (-0.30, 0.30):
        box(f'Leg_{lx}_{ly}', (lx, ly, LEG_H * 0.5), (0.07, 0.07, LEG_H), frame_dark, parent=root)
box('BaseRail', (0.0, 0.0, LEG_H - 0.03), (W - 0.08, D - 0.08, 0.06), frame_dark, parent=root)

# 2. 主柜体（浅灰白主箱 + 暖鹅黄左右侧包边与顶楣）
body_cz = LEG_H + BODY_H * 0.5
box('LockerBody', (0.0, 0.02, body_cz), (W - 0.04, D - 0.04, BODY_H), body_white, radius=0.012, parent=root)
for sx in (-1, 1):
    box(f'SideTrim_{sx}', (sx * (W * 0.5 - 0.045), 0.0, body_cz), (0.09, D, BODY_H), body_yellow, radius=0.010, parent=root)
box('BackPlate', (0.0, D * 0.5 - 0.025, body_cz), (W - 0.08, 0.05, BODY_H), body_white, parent=root)
box('TopHeader', (0.0, -D * 0.5 + 0.008, H - 0.22), (W - 0.14, 0.045, 0.20), body_yellow, radius=0.006, parent=root)

# 3. 轻薄防雨挑檐 + 檐下暖白细灯带
box('RainCanopy', (0.0, -0.18, H - 0.048), (W + 0.10, D + 0.40, 0.06), body_yellow, radius=0.010, parent=root, tilt_x=0.06)
box('CanopyLight', (0.0, -D * 0.5 - 0.18, H - 0.085), (W - 0.30, 0.04, 0.018), led_warm, parent=root)

# 4. 正面 34 个透明亚克力视窗外卖格口（左侧 3×5 + 右侧 3×5 + 中栏上下各 2×1）
front_y = -D * 0.5
cubby_w, cubby_h = 0.36, 0.31


def add_cubby(idx, cx, cz):
    box(f'CubbyBezel_{idx}', (cx, front_y + 0.004, cz), (cubby_w, 0.020, cubby_h), frame_dark, parent=root)
    box(f'CubbyDoor_{idx}', (cx, front_y - 0.004, cz), (cubby_w - 0.018, 0.016, cubby_h - 0.018), body_white, parent=root)
    box(f'CubbyInner_{idx}', (cx, front_y - 0.009, cz), (cubby_w - 0.068, 0.008, cubby_h - 0.068), cubby_inner, parent=root)
    box(f'CubbyGlass_{idx}', (cx, front_y - 0.015, cz), (cubby_w - 0.064, 0.006, cubby_h - 0.064), acrylic_win, parent=root)
    box(f'CubbyLatch_{idx}', (cx + cubby_w * 0.36, front_y - 0.015, cz), (0.014, 0.008, 0.042), accent_silver, parent=root)


c_idx = 0
row_zs = (0.36, 0.70, 1.04, 1.38, 1.72)
left_cols = (-1.36, -0.98, -0.60)
right_cols = (0.60, 0.98, 1.36)
for cx in left_cols + right_cols:
    for cz in row_zs:
        c_idx += 1
        add_cubby(c_idx, cx, cz)

for cx in (-0.19, 0.19):
    for cz in (0.36, 1.72):
        c_idx += 1
        add_cubby(c_idx, cx, cz)

# 5. 中央交互屏控制台（位于中栏上下格口之间，无字深色屏 + 扫码口）
box('ConsolePlate', (0.0, front_y + 0.002, 1.04), (0.76, 0.024, 0.98), body_yellow, radius=0.006, parent=root)
box('ScreenFrame', (0.0, front_y - 0.012, 1.18), (0.50, 0.018, 0.44), frame_dark, radius=0.006, parent=root)
box('ScreenGlass', (0.0, front_y - 0.022, 1.18), (0.45, 0.008, 0.38), screen_dark, parent=root)
box('ScannerBox', (0.0, front_y - 0.014, 0.78), (0.34, 0.022, 0.22), body_white, radius=0.005, parent=root)
box('ScannerWindow', (0.0, front_y - 0.026, 0.78), (0.14, 0.008, 0.10), screen_dark, parent=root)

# 合并所有静态网格为单 Mesh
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
joined.name = 'DeliveryLockerMesh'

bpy.ops.wm.save_as_mainfile(filepath=str(out / 'delivery-locker.blend'))
glb_path = out / 'delivery-locker.glb'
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
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
bg.inputs['Color'].default_value = (0.72, 0.74, 0.76, 1.0)
bg.inputs['Strength'].default_value = 0.85

key_data = bpy.data.lights.new('Key', 'AREA')
key_data.energy = 300
key_data.size = 5.0
key = bpy.data.objects.new('Key', key_data)
scene.collection.objects.link(key)
key.location = (3.8, -4.8, 4.6)
key.rotation_euler = (Vector((0, 0, 1.15)) - key.location).to_track_quat('-Z', 'Y').to_euler()

fill_data = bpy.data.lights.new('Fill', 'AREA')
fill_data.energy = 140
fill_data.size = 5.0
fill = bpy.data.objects.new('Fill', fill_data)
scene.collection.objects.link(fill)
fill.location = (-4.2, -2.5, 3.2)
fill.rotation_euler = (Vector((0, 0, 1.1)) - fill.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Cam')
cam_data.lens = 40
cam = bpy.data.objects.new('Cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

aim = Vector((0.0, 0.0, 1.12))
for shot, loc in [
    ('front', (2.9, -4.9, 1.95)),
    ('side', (5.0, -0.4, 1.4)),
    ('rear', (-2.6, 4.6, 1.95)),
]:
    cam.location = Vector(loc)
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{shot}.png')
    bpy.ops.render.render(write_still=True)

print(f'DeliveryLocker output: {out}')
