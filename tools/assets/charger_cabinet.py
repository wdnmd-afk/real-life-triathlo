'''在 Blender 后台生成广州街边共享换电柜（gz-charger-cabinet）。

尺寸与锚点对齐 docs/美术资源需求表.md 与 docs/blender-agent-guide.md：
- 宽 × 深 × 高：2.80m × 0.90m × 2.20m（不含顶檐前挑，Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：底面中心 (0, 0, 0)，最低点 Z = 0
- 结构：深翠绿与浅灰白拼色烤漆钣金箱体、顶部防雨斜檐、左右共 12 个带观察窗与指示灯的电池仓、中央无字深色触摸屏与扫码区、底部防水金属底座
'''

import json
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-charger-cabinet'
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


body_green = material('Cabinet emerald green', '1F6E4C', metallic=0.14, roughness=0.38)
body_white = material('Cabinet off-white', 'E3E6E2', metallic=0.08, roughness=0.42)
base_dark = material('Waterproof steel base', '2B3137', metallic=0.35, roughness=0.58)
trim_dark = material('Cabinet dark trim', '363E46', metallic=0.28, roughness=0.46)
door_panel = material('Slot door panel', 'D4DAD5', metallic=0.12, roughness=0.40)
glass_win = material('Slot window acrylic', '1A2730', metallic=0.12, roughness=0.12)
screen_dark = material('Touchscreen glass', '14222D', metallic=0.18, roughness=0.10, glow=0.22)
led_green = material('Status LED green', '38E08A', metallic=0.0, roughness=0.20, glow=2.4)
led_amber = material('Status LED amber', 'F2B035', metallic=0.0, roughness=0.20, glow=2.0)
metal_brushed = material('Brushed steel accent', '9CA6AE', metallic=0.78, roughness=0.32)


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


W, D, H = 2.80, 0.90, 2.20
BASE_H = 0.14
BODY_H = H - BASE_H - 0.12

root = link('ChargerCabinet')

# 1. 底部防水深灰金属底座与四个防潮调平脚垫（精确接地 Z = 0）
box('PlinthMain', (0.0, 0.0, BASE_H * 0.5 + 0.01), (W - 0.06, D - 0.06, BASE_H - 0.02), base_dark, radius=0.008, parent=root)
for sx in (-1, 1):
    for sy in (-1, 1):
        box(f'Foot_{sx}_{sy}', (sx * (W * 0.5 - 0.12), sy * (D * 0.5 - 0.10), 0.01), (0.14, 0.12, 0.02), base_dark, parent=root)

# 2. 主箱体拼色结构：外围深翠绿侧板/顶框 + 中央浅灰白面板与深翠绿品牌腰带（无字留白）
body_cz = BASE_H + BODY_H * 0.5
box('CoreHousing', (0.0, 0.02, body_cz), (W - 0.04, D - 0.04, BODY_H), body_white, radius=0.014, parent=root)
# 左右翠绿侧包边壳与后背板
for sx in (-1, 1):
    box(f'SideWrap_{sx}', (sx * (W * 0.5 - 0.055), 0.0, body_cz), (0.11, D, BODY_H + 0.01), body_green, radius=0.012, parent=root)
box('BackPanel', (0.0, D * 0.5 - 0.03, body_cz), (W - 0.08, 0.06, BODY_H), body_green, parent=root)
# 顶部横眉翠绿饰带与两侧散热百叶
box('TopHeaderBand', (0.0, -D * 0.5 + 0.01, H - 0.25), (W - 0.16, 0.05, 0.22), body_green, radius=0.008, parent=root)
for sx in (-1, 1):
    for k in range(5):
        box(f'SideVent_{sx}_{k}', (sx * (W * 0.5 + 0.002), -0.10 + k * 0.08, BASE_H + 0.34), (0.012, 0.045, 0.22), trim_dark, parent=root)

# 3. 顶部防雨斜檐（向前悬挑 0.34m，带两侧斜撑支架）
box('CanopyDeck', (0.0, -0.14, H - 0.055), (W + 0.12, D + 0.36, 0.075), body_green, radius=0.012, parent=root, tilt_x=0.07)
box('CanopyTrim', (0.0, -D * 0.5 - 0.31, H - 0.08), (W + 0.12, 0.035, 0.08), body_white, radius=0.006, parent=root)
for sx in (-1, 1):
    box(f'CanopyBracket_{sx}', (sx * (W * 0.5 - 0.07), -D * 0.5 - 0.12, H - 0.17), (0.04, 0.24, 0.10), trim_dark, parent=root)

# 4. 正面 12 个电池仓（左侧 2 列 × 3 行 + 右侧 2 列 × 3 行），带凹框、观察小窗与状态指示灯
slot_cols = (-1.03, -0.60, 0.60, 1.03)
slot_rows = (0.48, 0.96, 1.44)
front_y = -D * 0.5
slot_w, slot_h = 0.39, 0.43

slot_idx = 0
for col_i, cx in enumerate(slot_cols):
    for row_i, cz in enumerate(slot_rows):
        slot_idx += 1
        # 仓门外框与门板
        box(f'SlotFrame_{slot_idx}', (cx, front_y + 0.006, cz), (slot_w, 0.022, slot_h), trim_dark, radius=0.004, parent=root)
        box(f'SlotDoor_{slot_idx}', (cx, front_y - 0.004, cz), (slot_w - 0.024, 0.022, slot_h - 0.024), door_panel, radius=0.004, parent=root)
        # 透明深色观察小窗
        box(f'SlotWin_{slot_idx}', (cx - 0.03, front_y - 0.016, cz + 0.01), (0.21, 0.012, 0.18), glass_win, radius=0.003, parent=root)
        # 仓门右侧状态灯（绿=满电可用，琥珀=充电中）与金属拉手槽
        led_mat = led_amber if (slot_idx in (2, 7, 11)) else led_green
        box(f'SlotLed_{slot_idx}', (cx + 0.125, front_y - 0.017, cz + 0.09), (0.026, 0.010, 0.055), led_mat, parent=root)
        box(f'SlotGrip_{slot_idx}', (cx + 0.125, front_y - 0.016, cz - 0.05), (0.022, 0.012, 0.085), metal_brushed, parent=root)

# 5. 中央控制台列：无字深色触摸屏 + 扫码感应区 + 底部急停与散热面板
box('CenterBezel', (0.0, front_y + 0.004, 1.06), (0.64, 0.030, 1.46), body_green, radius=0.008, parent=root)
box('TouchScreenFrame', (0.0, front_y - 0.012, 1.38), (0.46, 0.020, 0.42), trim_dark, radius=0.006, parent=root)
box('TouchScreen', (0.0, front_y - 0.022, 1.38), (0.41, 0.010, 0.36), screen_dark, parent=root)
# 扫码区与状态横灯条
box('ScanPad', (0.0, front_y - 0.014, 0.96), (0.32, 0.022, 0.22), body_white, radius=0.006, parent=root)
box('ScanLens', (0.0, front_y - 0.026, 0.96), (0.14, 0.010, 0.10), glass_win, parent=root)
box('CenterLedBar', (0.0, front_y - 0.018, 1.66), (0.44, 0.012, 0.026), led_green, parent=root)
box('LowerServiceDoor', (0.0, front_y - 0.010, 0.56), (0.50, 0.018, 0.40), door_panel, radius=0.005, parent=root)

# 合并静态网格为单 Mesh，保留清晰多材质槽位，便于直接实例化或场景克隆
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
joined.name = 'ChargerCabinetMesh'

bpy.ops.wm.save_as_mainfile(filepath=str(out / 'charger-cabinet.blend'))
glb_path = out / 'charger-cabinet.glb'
bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format='GLB', use_selection=False, export_apply=True)

# 重导入 GLB 校验指标与三视角 Cycles 棚拍渲染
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
key_data.energy = 260
key_data.size = 4.5
key = bpy.data.objects.new('Key', key_data)
scene.collection.objects.link(key)
key.location = (3.6, -4.4, 4.6)
key.rotation_euler = (Vector((0, 0, 1.1)) - key.location).to_track_quat('-Z', 'Y').to_euler()

fill_data = bpy.data.lights.new('Fill', 'AREA')
fill_data.energy = 120
fill_data.size = 5.0
fill = bpy.data.objects.new('Fill', fill_data)
scene.collection.objects.link(fill)
fill.location = (-4.0, -2.5, 3.2)
fill.rotation_euler = (Vector((0, 0, 1.0)) - fill.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Cam')
cam_data.lens = 42
cam = bpy.data.objects.new('Cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

aim = Vector((0.0, 0.0, 1.08))
for shot, loc in [
    ('front', (2.6, -4.4, 1.85)),
    ('side', (4.6, -0.4, 1.35)),
    ('rear', (-2.4, 4.2, 1.85)),
]:
    cam.location = Vector(loc)
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{shot}.png')
    bpy.ops.render.render(write_still=True)

print(f'ChargerCabinet output: {out}')
