'''在 Blender 后台生成广州街坊商铺双层不锈钢外卖取餐架（gz-pickup-rack）。

尺寸与锚点对齐 docs/execution/06-ai-semi-realistic-assets.md 与 docs/blender-agent-guide.md：
- 宽 × 高 × 深：1.20m × 0.95m × 0.45m（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：底面中心 (0, 0, 0)，脚垫最低点 Z = 0
- 挂点：BagLeft、BagRight（位于上层置物板表面，供独立挂载两份外卖餐袋）
'''

import json
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-pickup-rack'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, metallic=0.0, roughness=0.45):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return mat


steel_frame = material('Brushed steel tube', '9FA8B0', metallic=0.86, roughness=0.34)
steel_tray = material('Brushed steel tray', 'B2BBC2', metallic=0.84, roughness=0.28)
steel_weld = material('Steel bracket', '808A92', metallic=0.80, roughness=0.44)
rubber_foot = material('Rubber foot', '202226', metallic=0.0, roughness=0.78)
label_plate = material('Blank acrylic plate', 'DDD9CE', metallic=0.04, roughness=0.48)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.04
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


def box(name, center, size, mat, radius=0.0, parent=None, steps=2):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(name, verts, faces, mat, parent, center)
    if radius > 0:
        bevel = ob.modifiers.new('Bevel', 'BEVEL')
        bevel.width = min(radius, a * 0.9, b * 0.9, c * 0.9)
        bevel.segments = steps
        bevel.harden_normals = True
    return ob


def cylinder(name, p0, p1, r0, r1, mat, parent, segs=12):
    a, b = Vector(p0), Vector(p1)
    rot = (b - a).to_track_quat('Z', 'Y')
    ring0 = [a + rot @ Vector((r0 * cos(tau * i / segs), r0 * sin(tau * i / segs), 0)) for i in range(segs)]
    ring1 = [b + rot @ Vector((r1 * cos(tau * i / segs), r1 * sin(tau * i / segs), 0)) for i in range(segs)]
    verts = ring0 + ring1
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
    faces.append(tuple(reversed(range(segs))))
    faces.append(tuple(range(segs, segs * 2)))
    ob = make_mesh(name, verts, faces, mat, parent, smooth=True)
    for idx in (-1, -2):
        ob.data.polygons[idx].use_smooth = False
    return ob


# 核心尺寸（米）：宽 1.20 × 深 0.45 × 高 0.95
W, D, H = 1.20, 0.45, 0.95
TUBE = 0.032
FOOT_H = 0.028
LOWER_Z = 0.24   # 下层台面高度
UPPER_Z = 0.88   # 上层台面高度（顶部保留 0.07m 轻防落护栏，总高严格 0.95m）

root = link('PickupRack')
# 挂点位于上层不锈钢台面正表面（UPPER_Z + 台面板厚一半），方便餐袋底面直接对齐
bag_z = UPPER_Z + 0.012
link('BagLeft', pos=(-0.28, 0.0, bag_z), parent=root)
link('BagRight', pos=(0.28, 0.0, bag_z), parent=root)

leg_x = W * 0.5 - TUBE * 0.5
leg_y = D * 0.5 - TUBE * 0.5

# 四根不锈钢方管立柱 + 防滑橡胶底脚 + 顶帽
for sx in (-1, 1):
    for sy in (-1, 1):
        lx, ly = sx * leg_x, sy * leg_y
        # 橡胶脚垫精确落地 Z = 0
        cylinder(
            f'Foot_{sx}_{sy}',
            (lx, ly, 0.0),
            (lx, ly, FOOT_H),
            0.022,
            0.019,
            rubber_foot,
            root,
            segs=12,
        )
        # 脚垫上方调平螺杆颈
        cylinder(
            f'FootNeck_{sx}_{sy}',
            (lx, ly, FOOT_H),
            (lx, ly, FOOT_H + 0.012),
            0.012,
            0.012,
            steel_weld,
            root,
            segs=10,
        )
        # 立柱主体（从脚垫上方升至顶部 0.946m）
        col_z0 = FOOT_H + 0.010
        col_z1 = H - 0.004
        box(
            f'Leg_{sx}_{sy}',
            (lx, ly, (col_z0 + col_z1) * 0.5),
            (TUBE, TUBE, col_z1 - col_z0),
            steel_frame,
            radius=0.004,
            parent=root,
            steps=2,
        )
        # 立柱顶部黑色防尘塞帽（总高落到 0.950m）
        box(
            f'LegCap_{sx}_{sy}',
            (lx, ly, H - 0.002),
            (TUBE + 0.002, TUBE + 0.002, 0.004),
            rubber_foot,
            radius=0.001,
            parent=root,
            steps=1,
        )


def build_shelf(tag, z_surface):
    """构建带四周加强方管、折边不锈钢台面与底部加强筋的一层置物架。"""
    rail_h = 0.026
    rail_t = 0.022
    rail_z = z_surface - 0.012 - rail_h * 0.5

    # 前后横梁方管
    for sy in (-1, 1):
        box(
            f'{tag}_BeamFB_{sy}',
            (0.0, sy * leg_y, rail_z),
            (W - TUBE * 2 + 0.004, rail_t, rail_h),
            steel_frame,
            radius=0.003,
            parent=root,
            steps=2,
        )
    # 左右侧梁方管
    for sx in (-1, 1):
        box(
            f'{tag}_BeamLR_{sx}',
            (sx * leg_x, 0.0, rail_z),
            (rail_t, D - TUBE * 2 + 0.004, rail_h),
            steel_frame,
            radius=0.003,
            parent=root,
            steps=2,
        )
    # 底部两根中间防塌加强肋
    for rx in (-0.28, 0.28):
        box(
            f'{tag}_Rib_{rx}',
            (rx, 0.0, rail_z + 0.002),
            (0.018, D - TUBE * 2, 0.018),
            steel_weld,
            radius=0.002,
            parent=root,
            steps=1,
        )

    # 主不锈钢折边台面板（略微内收避让立柱角）
    tray_w = W - 0.016
    tray_d = D - 0.016
    box(
        f'{tag}_TrayPlate',
        (0.0, 0.0, z_surface),
        (tray_w, tray_d, 0.024),
        steel_tray,
        radius=0.004,
        parent=root,
        steps=2,
    )
    # 四角焊接角码，增加近景金属机械结构可信度
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(
                f'{tag}_Gusset_{sx}_{sy}',
                (sx * (leg_x - 0.022), sy * (leg_y - 0.022), rail_z - 0.012),
                (0.026, 0.026, 0.022),
                steel_weld,
                radius=0.002,
                parent=root,
                steps=1,
            )


build_shelf('Lower', LOWER_Z)
build_shelf('Upper', UPPER_Z)

# 上层后侧及左右侧细不锈钢防滑落护栏（正面留空，方便骑手快速取餐）
guard_z = H - 0.018
cylinder('GuardBack', (-leg_x, leg_y, guard_z), (leg_x, leg_y, guard_z), 0.008, 0.008, steel_frame, root, segs=10)
for sx in (-1, 1):
    cylinder(f'GuardSide_{sx}', (sx * leg_x, -leg_y, guard_z), (sx * leg_x, leg_y, guard_z), 0.008, 0.008, steel_frame, root, segs=10)
# 后护栏中间立柱支撑
for mx in (-0.34, 0.34):
    cylinder(f'GuardPost_{mx}', (mx, leg_y, UPPER_Z + 0.008), (mx, leg_y, guard_z), 0.007, 0.007, steel_weld, root, segs=8)

# 正面上沿留一块小型无字编号区分牌托（不写死文字，区分左右取餐格）
box('FrontLabelFrame', (0.0, -D * 0.5 - 0.004, UPPER_Z - 0.002), (0.34, 0.008, 0.042), steel_weld, radius=0.002, parent=root, steps=1)
box('FrontLabelFace', (0.0, -D * 0.5 - 0.007, UPPER_Z - 0.002), (0.31, 0.004, 0.032), label_plate, radius=0.001, parent=root, steps=1)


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
    bg.inputs['Color'].default_value = (0.64, 0.66, 0.68, 1.0)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'D6D8DC', 0.0, 0.86))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('Softbox', (2.1, -2.3, 2.7), 190, 2.8, (1.0, 0.98, 0.95)),
        ('Fill', (-1.9, -1.8, 1.9), 105, 2.5, (0.94, 0.96, 1.0)),
        ('Rim', (-1.5, 1.9, 2.2), 185, 2.0, (0.92, 0.96, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0, 0.48)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    # 拉远机位确保四只防滑橡胶底脚与顶护栏完整出镜无裁切
    frame(camera, (1.88, -2.42, 1.02), (0, 0, 0.47), lens=55)
    scene.camera = camera
    return camera


parts = list(scene.objects)
studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'pickup-rack.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 导出前合批静态网格，同时完整保留 BagLeft / BagRight 空挂点
mesh_parts = [ob for ob in parts if ob.type == 'MESH']
select(mesh_parts)
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
for ob in mesh_parts:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
select(mesh_parts)
bpy.context.view_layer.update()
bpy.ops.object.join()
bpy.context.object.name = 'PickupRack_Mesh'

glb = out / 'pickup-rack.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 重新导入导出的 GLB 校验结构并渲染三视图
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
print('PickupRack output:', out, flush=True)

camera = studio()
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)

frame(camera, (2.6, 0.0, 0.08), (0, 0, 0.48), width=1.45)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)

frame(camera, (-1.6, 1.9, 1.15), (0, 0, 0.48), lens=55)
scene.render.filepath = str(out / 'rear.png')
bpy.ops.render.render(write_still=True)
