'''在 Blender 后台生成广州老小区社区保安岗亭与广式大红塑料凳（gz-guard-booth）。

尺寸与锚点对齐 docs/美术资源需求表.md 与 docs/blender-agent-guide.md：
- 岗亭主体宽 × 深 × 高：3.20m × 2.00m × 2.70m，右侧伴生经典广式大红四脚塑料方凳（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：岗亭底面中心 (0, 0, 0)，最低点 Z = 0
- 结构：蓝灰与米白拼色镀锌钢板岗亭、四面铝合金推拉玻璃窗、白色小檐雨棚、室内办公桌与台灯轮廓、岗亭外右侧大红塑料方凳
'''

import json
from math import radians
from pathlib import Path

import bpy
from mathutils import Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-guard-booth'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, metallic=0.0, roughness=0.45, glow=0.0, alpha=1.0):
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
    if alpha < 1.0:
        shader.inputs['Alpha'].default_value = alpha
        mat.blend_method = 'BLEND'
    return mat


steel_blue = material('Booth blue-grey steel', '3A6178', metallic=0.22, roughness=0.48)
panel_cream = material('Booth warm off-white', 'E4E0D5', metallic=0.08, roughness=0.52)
base_steel = material('Booth dark plinth', '2D343B', metallic=0.40, roughness=0.58)
alum_frame = material('Aluminium window frame', 'BAC3CA', metallic=0.72, roughness=0.30)
glass_pane = material('Booth window glass', '426070', metallic=0.14, roughness=0.08, alpha=0.46)
interior_wall = material('Booth interior wall', 'DDD8CC', metallic=0.0, roughness=0.78)
desk_wood = material('Guard desk wood', 'B48A5A', metallic=0.0, roughness=0.62)
lamp_warm = material('Interior ceiling light', 'FFF1CE', metallic=0.0, roughness=0.20, glow=1.6)
red_stool = material('Canton red plastic stool', 'C92E25', metallic=0.0, roughness=0.36)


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


def box(name, center, size, mat, radius=0.0, parent=None, steps=1, rot_x=0.0, rot_y=0.0, rot_z=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(name, verts, faces, mat, parent, center)
    if radius > 0:
        bevel = ob.modifiers.new('Bevel', 'BEVEL')
        bevel.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bevel.segments = steps
        bevel.harden_normals = True
    ob.rotation_euler = (rot_x, rot_y, rot_z)
    return ob


W, D, H = 3.20, 2.00, 2.70
BASE_H = 0.12
WAINSCOT_H = 0.96
WIN_TOP_Z = 2.18
WALL_T = 0.10

root = link('GuardBooth')

# 1. 底部镀锌钢槽基座与室内地面（精确落地 Z = 0）
box('BasePlatform', (0.0, 0.0, BASE_H * 0.5), (W + 0.06, D + 0.06, BASE_H), base_steel, radius=0.008, parent=root)
box('InteriorFloor', (0.0, 0.0, BASE_H + 0.015), (W - 0.18, D - 0.18, 0.03), interior_wall, parent=root)

# 2. 下半部蓝灰镀锌钢板围裙墙（严丝合缝嵌于四角立柱之间，彻底避免共面 Z-fighting）
wz = BASE_H + WAINSCOT_H * 0.5
box('WallFrontLow', (0.0, -D * 0.5 + WALL_T * 0.5 + 0.004, wz), (W - 0.30, WALL_T, WAINSCOT_H), steel_blue, parent=root)
box('WallBackLow', (0.0, D * 0.5 - WALL_T * 0.5 - 0.004, wz), (W - 0.30, WALL_T, WAINSCOT_H), steel_blue, parent=root)
box('WallLeftLow', (-W * 0.5 + WALL_T * 0.5 + 0.004, 0.0, wz), (WALL_T, D - 0.30, WAINSCOT_H), steel_blue, parent=root)
# 右侧前后短墙 + 门扇 + 门侧玻璃窗与门楣框
box('WallRightFrontLow', (W * 0.5 - WALL_T * 0.5 - 0.004, -0.60, wz), (WALL_T, 0.50, WAINSCOT_H), steel_blue, parent=root)
box('WallRightBackLow', (W * 0.5 - WALL_T * 0.5 - 0.004, 0.68, wz), (WALL_T, 0.34, WAINSCOT_H), steel_blue, parent=root)
box('SideDoorFrame', (W * 0.5 - WALL_T * 0.5, 0.08, BASE_H + (WIN_TOP_Z - BASE_H) * 0.5), (0.09, 0.88, WIN_TOP_Z - BASE_H), alum_frame, parent=root)
box('SideDoorLow', (W * 0.5 - WALL_T * 0.45, 0.08, BASE_H + 0.99), (0.06, 0.80, 1.98), panel_cream, radius=0.005, parent=root)
box('SideDoorGlass', (W * 0.5 - WALL_T * 0.40, 0.08, 1.62), (0.075, 0.54, 0.70), glass_pane, parent=root)
box('SideDoorHandle', (W * 0.5 + 0.015, -0.24, 1.06), (0.04, 0.03, 0.16), alum_frame, parent=root)
box('RightFrontGlass', (W * 0.5 - 0.05, -0.60, BASE_H + WAINSCOT_H + (WIN_TOP_Z - BASE_H - WAINSCOT_H) * 0.5), (0.025, 0.48, WIN_TOP_Z - BASE_H - WAINSCOT_H - 0.04), glass_pane, parent=root)
box('RightBackGlass', (W * 0.5 - 0.05, 0.68, BASE_H + WAINSCOT_H + (WIN_TOP_Z - BASE_H - WAINSCOT_H) * 0.5), (0.025, 0.32, WIN_TOP_Z - BASE_H - WAINSCOT_H - 0.04), glass_pane, parent=root)

# 米白加强腰线与四根拐角结构立柱
box('BeltFront', (0.0, -D * 0.5 - 0.008, BASE_H + WAINSCOT_H), (W + 0.04, 0.04, 0.07), panel_cream, parent=root)
box('BeltBack', (0.0, D * 0.5 + 0.008, BASE_H + WAINSCOT_H), (W + 0.04, 0.04, 0.07), panel_cream, parent=root)
box('BeltLeft', (-W * 0.5 - 0.008, 0.0, BASE_H + WAINSCOT_H), (0.04, D + 0.04, 0.07), panel_cream, parent=root)
for sx in (-1, 1):
    for sy in (-1, 1):
        box(
            f'CornerPost_{sx}_{sy}',
            (sx * (W * 0.5 - 0.075), sy * (D * 0.5 - 0.075), BASE_H + (WIN_TOP_Z - BASE_H) * 0.5),
            (0.15, 0.15, WIN_TOP_Z - BASE_H),
            steel_blue,
            radius=0.010,
            parent=root,
        )

# 3. 四面铝合金推拉玻璃窗框 + 透明玻璃 + 正面服务递物小台面
win_h = WIN_TOP_Z - (BASE_H + WAINSCOT_H)
win_cz = BASE_H + WAINSCOT_H + win_h * 0.5
# 正面全景推拉窗（3 格竖挺 + 外飘服务小窗台）
box('FrontGlass', (0.0, -D * 0.5 + 0.05, win_cz), (W - 0.32, 0.025, win_h - 0.06), glass_pane, parent=root)
for mx in (-1.42, -0.48, 0.48, 1.42):
    box(f'FrontMullion_{mx}', (mx, -D * 0.5 + 0.05, win_cz), (0.048, 0.065, win_h), alum_frame, parent=root)
box('FrontWinTop', (0.0, -D * 0.5 + 0.05, WIN_TOP_Z - 0.025), (W - 0.28, 0.07, 0.05), alum_frame, parent=root)
box('ServiceLedge', (0.0, -D * 0.5 - 0.11, BASE_H + WAINSCOT_H - 0.01), (1.06, 0.22, 0.045), alum_frame, radius=0.006, parent=root)

# 背面与左侧推拉窗
box('BackGlass', (0.0, D * 0.5 - 0.05, win_cz), (W - 0.34, 0.025, win_h - 0.06), glass_pane, parent=root)
for mx in (-1.42, 0.0, 1.42):
    box(f'BackMullion_{mx}', (mx, D * 0.5 - 0.05, win_cz), (0.048, 0.065, win_h), alum_frame, parent=root)
box('LeftGlass', (-W * 0.5 + 0.05, 0.0, win_cz), (0.025, D - 0.34, win_h - 0.06), glass_pane, parent=root)
for my in (-0.82, 0.0, 0.82):
    box(f'LeftMullion_{my}', (-W * 0.5 + 0.05, my, win_cz), (0.065, 0.048, win_h), alum_frame, parent=root)

# 4. 室内简洁办公桌、凳影与顶灯（透过玻璃可见生活气息）
box('InteriorDesk', (-0.12, -0.56, BASE_H + 0.74), (2.46, 0.56, 0.048), desk_wood, radius=0.006, parent=root)
for dx in (-1.22, 0.98):
    box(f'DeskLeg_{dx}', (dx, -0.56, BASE_H + 0.36), (0.05, 0.48, 0.72), base_steel, parent=root)
box('DeskMonitor', (-0.30, -0.62, BASE_H + 0.96), (0.44, 0.04, 0.28), base_steel, parent=root)
box('CeilingLamp', (0.0, 0.0, WIN_TOP_Z + 0.06), (0.92, 0.22, 0.04), lamp_warm, parent=root)

# 5. 米白挑檐屋顶与蓝灰压顶檐口（总高 2.70m）
box('UpperFascia', (0.0, 0.0, WIN_TOP_Z + 0.14), (W + 0.06, D + 0.06, 0.28), panel_cream, radius=0.010, parent=root)
box('RoofEave', (0.0, -0.06, H - 0.17), (W + 0.56, D + 0.60, 0.12), panel_cream, radius=0.014, parent=root)
box('RoofCrown', (0.0, -0.06, H - 0.055), (W + 0.36, D + 0.38, 0.11), steel_blue, radius=0.012, parent=root)

# 6. 岗亭右侧地面：经典广式大红色四脚塑料方凳（一体化微外八梯形凳腿，精确落地 Z = 0）
stool_cx, stool_cy = W * 0.5 + 0.44, -0.34
stool_h = 0.46
stool_top = 0.31
box('RedStool_Seat', (stool_cx, stool_cy, stool_h - 0.022), (stool_top, stool_top, 0.044), red_stool, radius=0.012, parent=root, steps=2)
# 凳面下加强筋裙边
box('RedStool_Apron', (stool_cx, stool_cy, stool_h - 0.070), (stool_top - 0.036, stool_top - 0.036, 0.06), red_stool, radius=0.006, parent=root)
# 四条一体式微外八塑料方凳腿（顶面连裙边，底面严格水平落在 Z = 0）
for sx in (-1, 1):
    for sy in (-1, 1):
        tx, ty, tz = stool_cx + sx * 0.118, stool_cy + sy * 0.118, stool_h - 0.038
        bx, by, bz = stool_cx + sx * 0.152, stool_cy + sy * 0.152, 0.0
        hw_t, hw_b = 0.020, 0.016
        verts = [
            (bx - hw_b, by - hw_b, bz),
            (bx + hw_b, by - hw_b, bz),
            (bx + hw_b, by + hw_b, bz),
            (bx - hw_b, by + hw_b, bz),
            (tx - hw_t, ty - hw_t, tz),
            (tx + hw_t, ty - hw_t, tz),
            (tx + hw_t, ty + hw_t, tz),
            (tx - hw_t, ty + hw_t, tz),
        ]
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        make_mesh(f'RedStool_Leg_{sx}_{sy}', verts, faces, red_stool, root)
# 凳腿中段四向加强横撑
brace_z = 0.16
box('RedStool_BraceF', (stool_cx, stool_cy - 0.138, brace_z), (0.27, 0.018, 0.022), red_stool, parent=root)
box('RedStool_BraceB', (stool_cx, stool_cy + 0.138, brace_z), (0.27, 0.018, 0.022), red_stool, parent=root)
box('RedStool_BraceL', (stool_cx - 0.138, stool_cy, brace_z), (0.018, 0.27, 0.022), red_stool, parent=root)
box('RedStool_BraceR', (stool_cx + 0.138, stool_cy, brace_z), (0.018, 0.27, 0.022), red_stool, parent=root)

# 合并静态网格为单 Mesh（保留完整材质槽）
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
joined.name = 'GuardBoothMesh'

bpy.ops.wm.save_as_mainfile(filepath=str(out / 'guard-booth.blend'))
glb_path = out / 'guard-booth.glb'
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
key_data.energy = 380
key_data.size = 5.5
key = bpy.data.objects.new('Key', key_data)
scene.collection.objects.link(key)
key.location = (4.8, -5.6, 5.4)
key.rotation_euler = (Vector((0.2, 0, 1.3)) - key.location).to_track_quat('-Z', 'Y').to_euler()

fill_data = bpy.data.lights.new('Fill', 'AREA')
fill_data.energy = 160
fill_data.size = 5.5
fill = bpy.data.objects.new('Fill', fill_data)
scene.collection.objects.link(fill)
fill.location = (-4.8, -3.2, 3.6)
fill.rotation_euler = (Vector((0, 0, 1.2)) - fill.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Cam')
cam_data.lens = 38
cam = bpy.data.objects.new('Cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

aim = Vector((0.25, 0.0, 1.28))
for shot, loc in [
    ('front', (3.8, -5.4, 2.25)),
    ('side', (6.2, -0.5, 1.55)),
    ('rear', (-3.4, 5.2, 2.25)),
]:
    cam.location = Vector(loc)
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{shot}.png')
    bpy.ops.render.render(write_still=True)

print(f'GuardBooth output: {out}')
