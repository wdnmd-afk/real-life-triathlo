'''在 Blender 后台生成广州全城通用 NPC 简化街面车组（gz-npc-cars）。

尺寸严格对齐 client/drive3d/collision3d.ts（BODY_DIMENSIONS.sedan / suv / truck）：
- npc-sedan.glb：家用三厢轿车（4.60 × 1.92 × 1.50m）
- npc-suv.glb：城市紧凑 SUV（4.90 × 2.08 × 1.76m）
- npc-truck.glb：城市厢式小货车（6.20 × 2.30 × 2.38m）
统一规范：车头朝 -Y（GLB 导出后 +Z）、最低点 Z = 0、单车 <= 2,200 三角面、主漆材质名统一为 BodyPaint 便于运行时换色。
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-npc-cars'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)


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


def make_mesh(scene, name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    return ob


def box(scene, name, center, size, mat, parent, radius=0.0, tilt_x=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(scene, name, verts, faces, mat, parent, center)
    if radius > 0:
        bevel = ob.modifiers.new('Bevel', 'BEVEL')
        bevel.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bevel.segments = 1
        bevel.harden_normals = True
    ob.rotation_euler.x = tilt_x
    return ob


def extruded_car_section(scene, name, slices, mat, parent, bevel_w=0.045):
    """规整 8 点汽车横断剖面放样 + 角度限位倒角，造型干净硬朗无鼓包。"""
    rings = []
    for y, zb, zm, zt, hwb, hwm, hwt in slices:
        ring = [
            (-hwb * 0.88, y, zb),
            (hwb * 0.88, y, zb),
            (hwm, y, zm),
            (hwt, y, zt - 0.012),
            (hwt * 0.65, y, zt),
            (-hwt * 0.65, y, zt),
            (-hwt, y, zt - 0.012),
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
            faces.append((a + i, a + ni, b + ni, b + i))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))

    ob = make_mesh(scene, name, verts, faces, mat, parent, smooth=False)
    if bevel_w > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel_w
        bv.segments = 2
        bv.limit_method = 'ANGLE'
        bv.angle_limit = radians(22)
        bv.harden_normals = True
    return ob


def add_lowpoly_wheel(scene, name, wx, wy, radius, width, tire_mat, rim_mat, parent):
    segs = 16
    hw = width * 0.5
    verts = []
    for s in (-1, 1):
        for i in range(segs):
            a = tau * i / segs
            verts.append((s * hw, radius * cos(a), radius * sin(a)))
    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        faces.append((i, ni, segs + ni, segs + i))
    faces.append(tuple(reversed(range(segs))))
    faces.append(tuple(range(segs, segs * 2)))
    make_mesh(scene, f'{name}_Tire', verts, faces, tire_mat, parent, pos=(wx, wy, radius), smooth=True)

    side = 1.0 if wx > 0 else -1.0
    r_rim = radius * 0.60
    r_verts = [(side * (hw + 0.010), r_rim * cos(tau * i / 12), r_rim * sin(tau * i / 12)) for i in range(12)]
    r_face = tuple(range(12)) if side > 0 else tuple(reversed(range(12)))
    make_mesh(scene, f'{name}_Rim', r_verts, [r_face], rim_mat, parent, pos=(wx, wy, radius), smooth=False)


def build_sedan(scene, root, mats):
    """三厢家用轿车（4.60 × 1.92 × 1.50m）。"""
    extruded_car_section(scene, 'SedanBody', [
        (-2.27, 0.28, 0.54, 0.72, 0.76, 0.84, 0.80),
        (-2.02, 0.24, 0.60, 0.86, 0.88, 0.94, 0.90),
        (-1.12, 0.24, 0.64, 0.94, 0.92, 0.95, 0.90),
        (1.22,  0.24, 0.66, 0.96, 0.92, 0.95, 0.90),
        (2.08,  0.28, 0.68, 0.93, 0.88, 0.91, 0.86),
        (2.28,  0.34, 0.66, 0.84, 0.78, 0.82, 0.78),
    ], mats['body'], root, bevel_w=0.045)
    extruded_car_section(scene, 'SedanCabin', [
        (-1.10, 0.90, 0.94, 0.96, 0.84, 0.84, 0.82),
        (-0.42, 0.92, 1.22, 1.44, 0.86, 0.80, 0.70),
        (0.62,  0.92, 1.23, 1.44, 0.85, 0.79, 0.69),
        (1.52,  0.92, 0.96, 0.98, 0.82, 0.80, 0.77),
    ], mats['glass'], root, bevel_w=0.025)
    extruded_car_section(scene, 'SedanRoof', [
        (-0.44, 1.41, 1.45, 1.48, 0.71, 0.71, 0.67),
        (0.64,  1.41, 1.45, 1.48, 0.70, 0.70, 0.66),
    ], mats['body'], root, bevel_w=0.018)
    box(scene, 'FrontGrille', (0.0, -2.26, 0.44), (1.06, 0.06, 0.16), mats['dark'], root, radius=0.015)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.62, -2.24, 0.66), (0.30, 0.08, 0.10), mats['head'], root, radius=0.012)
        box(scene, f'Tail_{sx}', (sx * 0.64, 2.26, 0.76), (0.34, 0.07, 0.10), mats['tail'], root, radius=0.012)
        for wy in (-1.42, 1.40):
            add_lowpoly_wheel(scene, f'W_{sx}_{wy}', sx * 0.83, wy, 0.33, 0.22, mats['tire'], mats['rim'], root)


def build_suv(scene, root, mats):
    """城市紧凑 SUV（4.90 × 2.08 × 1.76m）。"""
    extruded_car_section(scene, 'SuvBody', [
        (-2.42, 0.34, 0.66, 0.84, 0.82, 0.90, 0.86),
        (-2.12, 0.29, 0.72, 1.00, 0.96, 1.02, 0.96),
        (-1.18, 0.29, 0.74, 1.08, 1.00, 1.03, 0.98),
        (1.38,  0.29, 0.76, 1.10, 1.00, 1.03, 0.98),
        (2.22,  0.34, 0.78, 1.08, 0.94, 0.98, 0.92),
        (2.42,  0.40, 0.78, 1.00, 0.84, 0.88, 0.84),
    ], mats['body'], root, bevel_w=0.05)
    extruded_car_section(scene, 'SuvCabin', [
        (-1.14, 1.04, 1.07, 1.09, 0.90, 0.90, 0.88),
        (-0.46, 1.05, 1.38, 1.68, 0.92, 0.86, 0.77),
        (1.52,  1.05, 1.39, 1.67, 0.91, 0.85, 0.76),
        (2.26,  1.04, 1.08, 1.11, 0.85, 0.84, 0.80),
    ], mats['glass'], root, bevel_w=0.028)
    extruded_car_section(scene, 'SuvRoof', [
        (-0.48, 1.65, 1.70, 1.73, 0.78, 0.78, 0.74),
        (1.56,  1.64, 1.69, 1.72, 0.77, 0.77, 0.73),
    ], mats['dark'], root, bevel_w=0.02)
    box(scene, 'SuvGrille', (0.0, -2.41, 0.56), (1.22, 0.07, 0.24), mats['dark'], root, radius=0.018)
    for sx in (-1, 1):
        box(scene, f'SuvHead_{sx}', (sx * 0.70, -2.38, 0.80), (0.32, 0.08, 0.11), mats['head'], root, radius=0.012)
        box(scene, f'SuvTail_{sx}', (sx * 0.70, 2.40, 0.90), (0.36, 0.07, 0.12), mats['tail'], root, radius=0.012)
        for wy in (-1.52, 1.50):
            add_lowpoly_wheel(scene, f'W_{sx}_{wy}', sx * 0.90, wy, 0.38, 0.25, mats['tire'], mats['rim'], root)


def build_truck(scene, root, mats):
    """广州常见蓝头白厢城市小货车（6.20 × 2.30 × 2.38m）。"""
    # 平头轻卡驾驶室（前脸微倾 + 清晰车顶弧度）
    extruded_car_section(scene, 'TruckCab', [
        (-3.04, 0.52, 0.95, 1.30, 0.94, 0.98, 0.96),
        (-2.86, 0.50, 1.32, 2.02, 0.98, 1.00, 0.92),
        (-1.42, 0.50, 1.32, 2.08, 1.00, 1.02, 0.94),
        (-1.28, 0.52, 1.30, 2.04, 0.98, 1.00, 0.92),
    ], mats['body'], root, bevel_w=0.045)
    # 嵌入驾驶室前脸中上部的宽大前挡风玻璃 + 两侧车门窗 + 黑色前格栅
    box(scene, 'TruckWindshield', (0.0, -2.93, 1.56), (1.76, 0.10, 0.58), mats['glass'], root, radius=0.015, tilt_x=0.22)
    box(scene, 'TruckSideGlass', (0.0, -2.08, 1.56), (2.02, 1.12, 0.54), mats['glass'], root, radius=0.012)
    box(scene, 'TruckGrille', (0.0, -3.04, 0.96), (1.52, 0.06, 0.24), mats['dark'], root, radius=0.015)
    # 后部白色货厢 + 铝合金压条感底部边框
    box(scene, 'TruckCargo', (0.0, 0.95, 1.56), (2.24, 4.22, 1.62), mats['cargo'], root, radius=0.04)
    box(scene, 'TruckChassis', (0.0, 0.35, 0.56), (1.68, 5.45, 0.36), mats['dark'], root, radius=0.02)
    box(scene, 'TruckBumperF', (0.0, -3.05, 0.54), (2.02, 0.16, 0.22), mats['dark'], root, radius=0.02)
    for sx in (-1, 1):
        # 轻卡外伸竖向反光镜
        box(scene, f'TruckMirror_{sx}', (sx * 1.10, -2.68, 1.54), (0.09, 0.08, 0.30), mats['dark'], root, radius=0.012)
        box(scene, f'TruckSideGuard_{sx}', (sx * 1.02, 0.30, 0.46), (0.06, 1.95, 0.18), mats['dark'], root, radius=0.01)
        box(scene, f'TruckHead_{sx}', (sx * 0.74, -3.04, 0.78), (0.30, 0.08, 0.14), mats['head'], root, radius=0.012)
        box(scene, f'TruckTail_{sx}', (sx * 0.86, 3.07, 0.66), (0.34, 0.06, 0.14), mats['tail'], root, radius=0.012)
        for wy in (-2.05, 1.72):
            add_lowpoly_wheel(scene, f'W_{sx}_{wy}', sx * 0.96, wy, 0.41, 0.27, mats['tire'], mats['rim'], root)


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def export_vehicle(root_name, filename, default_hex, builder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    mats = {
        'body': material('BodyPaint', default_hex, metallic=0.35, roughness=0.30),
        'cargo': material('Truck cargo white', 'E4DFD4', metallic=0.06, roughness=0.62),
        'glass': material('Tinted glass', '1B2C3B', metallic=0.16, roughness=0.10),
        'dark': material('Trim dark', '242932', metallic=0.10, roughness=0.68),
        'tire': material('Tire rubber', '1B1D21', metallic=0.0, roughness=0.80),
        'rim': material('Alloy rim', 'B8C2CC', metallic=0.80, roughness=0.28),
        'head': material('Headlight', 'FFF7DE', metallic=0.05, roughness=0.18, glow=1.8),
        'tail': material('Taillight', 'E02828', metallic=0.05, roughness=0.22, glow=1.4),
    }

    root = bpy.data.objects.new(root_name, None)
    scene.collection.objects.link(root)
    builder(scene, root, mats)
    bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{filename}.blend'))

    pieces = [ob for ob in root.children if ob.type == 'MESH']
    select(pieces)
    bpy.ops.object.convert(target='MESH')
    bpy.context.view_layer.update()
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = root_name + '_Mesh'

    glb_path = out / f'{filename}.glb'
    select([root, *root.children_recursive])
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_apply=True,
    )

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    bpy.context.view_layer.update()
    meshes = [ob for ob in scene.objects if ob.type == 'MESH']
    points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return {
        'file': f'{filename}.glb',
        'glb_bytes': glb_path.stat().st_size,
        'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
        'meshes': len(meshes),
        'width_length_height_m': [round(b - a, 3) for a, b in zip(lo, hi)],
        'lowest_z_m': round(lo[2], 5),
    }


stats = {
    'blender': bpy.app.version_string,
    'vehicles': {
        'sedan': export_vehicle('NpcSedan', 'npc-sedan', 'CFD6DC', build_sedan),
        'suv': export_vehicle('NpcSuv', 'npc-suv', '6F859B', build_suv),
        'truck': export_vehicle('NpcTruck', 'npc-truck', '3B6D96', build_truck),
    },
}
(out / 'asset.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
print('NpcCars output:', out, flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

for fname, tx in [('npc-sedan.glb', -3.5), ('npc-suv.glb', 0.0), ('npc-truck.glb', 3.8)]:
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(out / fname))
    roots = [ob for ob in scene.objects if ob not in before and ob.parent is None]
    for r in roots:
        r.location.x = tx
bpy.context.view_layer.update()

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
scene.cycles.max_bounces = 4
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'

floor = bpy.data.meshes.new('Backdrop')
floor.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
floor.materials.append(material('Backdrop', 'CFD2D6', roughness=0.88))
floor_ob = bpy.data.objects.new('Backdrop', floor)
scene.collection.objects.link(floor_ob)
floor_ob.is_shadow_catcher = True

for name, pos, energy, size, color in [
    ('SunKey', (7.5, -10.0, 9.5), 2600, 6.5, (1.0, 0.98, 0.95)),
    ('SkyFill', (-8.0, -8.0, 6.5), 1150, 7.0, (0.92, 0.96, 1.0)),
    ('Rim', (-5.0, 10.0, 8.0), 1450, 5.5, (0.92, 0.96, 1.0)),
]:
    lamp = bpy.data.lights.new(name, 'AREA')
    lamp.energy, lamp.size, lamp.color = energy, size, color
    ob = bpy.data.objects.new(name, lamp)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector((0, 0, 1.0)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Camera')
cam_data.type = 'PERSP'
cam_data.lens = 48
cam = bpy.data.objects.new('Camera', cam_data)
scene.collection.objects.link(cam)
cam.location = Vector((7.6, -13.2, 3.1))
cam.rotation_euler = (Vector((0.2, 0.0, 1.05)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam

scene.render.filepath = str(out / 'lineup.png')
bpy.ops.render.render(write_still=True)

cam.location = Vector((-7.4, 13.0, 3.2))
cam.rotation_euler = (Vector((0.2, 0.0, 1.05)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = str(out / 'rear.png')
bpy.ops.render.render(write_still=True)
