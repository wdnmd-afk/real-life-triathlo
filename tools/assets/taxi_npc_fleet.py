'''在 Blender 后台照参考图批量生成第一批 7 款广州街头多品牌车流 GLB（均 ≤ 2,200 三角面）：
1. gz-npc-car-byd        （比亚迪秦 PLUS 风格珠光白三厢，4.60×1.92×1.50m）
2. gz-npc-car-gztaxi     （广州经典蓝白双色巡游出租车 + 车顶灯，4.60×1.92×1.50m）
3. gz-npc-car-suv-luxury （理想/问界风格暖香槟银大 SUV + 星环贯穿日行灯，4.90×2.08×1.76m）
4. gz-npc-car-tesla      （特斯拉 Model 3 风格星际灰极简溜背，4.60×1.92×1.50m）
5. gz-npc-car-bba        （奔驰 E/宝马 5 风格曜石黑商务轿车 + 镀铬格栅，4.72×1.94×1.48m）
6. gz-npc-car-van        （五菱/依维柯风格白色高顶城配微面，4.55×1.78×2.05m）
7. gz-npc-bus-gz         （广州薄荷绿白黑三段涂装纯电单层公交，9.60×2.48×3.05m）

统一遵循 docs/blender-agent-guide.md 与 collision3d.ts：
- 车头朝 -Y（GLB 导出后 +Z），四轮精准接地 Z = 0
- 主车身漆统一保留 BodyPaint 材质名便于运行时动态换色（巡游车/公交保留标志涂装色）
- 每车导出独立 GLB + asset.json + front.png 验收图
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def next_version_dir(asset_id):
    base = REPO / '.data/art' / asset_id
    ver = 1
    while (base / f'v{ver:03}').exists():
        ver += 1
    out = base / f'v{ver:03}'
    out.mkdir(parents=True)
    return out, f'v{ver:03}'


def mat(name, hex_c, metallic=0.0, roughness=0.45, clearcoat=0.0, glow=0.0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_c[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    m.diffuse_color = rgba
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if clearcoat > 0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = clearcoat
        bsdf.inputs['Coat Roughness'].default_value = 0.08
    if glow > 0:
        bsdf.inputs['Emission Color'].default_value = rgba
        bsdf.inputs['Emission Strength'].default_value = glow
    return m


def link(scene, name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    return ob


def make_mesh(scene, name, verts, faces, material, parent, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(material)
    data.update()
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    return link(scene, name, data, pos, parent)


def box(scene, name, center, size, material, parent, radius=0.0, tilt_x=0.0, tilt_z=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(scene, name, verts, faces, material, parent, center)
    if radius > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bv.segments = 1
        bv.harden_normals = True
    ob.rotation_euler.x = tilt_x
    ob.rotation_euler.z = tilt_z
    return ob


def loft_body(scene, name, slices, material, parent, bevel_w=0.045):
    """8 点规整汽车横截面放样 + 角度倒角（利落现代工业造型，面数极省）。"""
    rings = []
    for y, zb, zm, zt, hwb, hwm, hwt in slices:
        rings.append([
            (-hwb * 0.88, y, zb),
            (hwb * 0.88, y, zb),
            (hwm, y, zm),
            (hwt, y, zt - 0.014),
            (hwt * 0.65, y, zt),
            (-hwt * 0.65, y, zt),
            (-hwt, y, zt - 0.014),
            (-hwm, y, zm),
        ])
    n = 8
    verts = [v for r in rings for v in r]
    faces = []
    for j in range(len(rings) - 1):
        a, b = j * n, (j + 1) * n
        for i in range(n):
            ni = (i + 1) % n
            faces.append((a + i, a + ni, b + ni, b + i))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))

    ob = make_mesh(scene, name, verts, faces, material, parent, smooth=False)
    if bevel_w > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel_w
        bv.segments = 1
        bv.limit_method = 'ANGLE'
        bv.angle_limit = radians(24)
        bv.harden_normals = True
    return ob


def add_wheel(scene, name, wx, wy, radius, width, tire_mat, rim_mat, parent):
    segs = 14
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

    # 简洁立体金属轮毂圆盘
    rr = radius * 0.63
    rhw = hw + 0.008
    rv = [(s * rhw, rr * cos(tau * i / segs), rr * sin(tau * i / segs)) for s in (-1, 1) for i in range(segs)]
    rf = [tuple(reversed(range(segs))), tuple(range(segs, segs * 2))]
    for i in range(segs):
        ni = (i + 1) % segs
        rf.append((i, ni, segs + ni, segs + i))
    make_mesh(scene, f'{name}_Rim', rv, rf, rim_mat, parent, pos=(wx, wy, radius), smooth=True)


def add_four_wheels(scene, track_x, front_y, rear_y, r, w, tire_mat, rim_mat, parent):
    for sx in (-1, 1):
        add_wheel(scene, f'W_F_{sx}', sx * track_x, front_y, r, w, tire_mat, rim_mat, parent)
        add_wheel(scene, f'W_R_{sx}', sx * track_x, rear_y, r, w, tire_mat, rim_mat, parent)


def add_mirrors(scene, x_off, y_pos, z_pos, paint_mat, dark_mat, parent):
    for sx in (-1, 1):
        box(scene, f'Mirror_{sx}', (sx * x_off, y_pos, z_pos), (0.15, 0.10, 0.08), paint_mat, parent, radius=0.02)
        box(scene, f'MirrorArm_{sx}', (sx * (x_off - 0.08), y_pos + 0.01, z_pos - 0.02), (0.09, 0.04, 0.04), dark_mat, parent)


def export_verify_render(asset_id, file_stem, root, cam_dist=6.2):
    out, ver_str = next_version_dir(asset_id)
    scene = bpy.context.scene

    def select(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    bpy.context.view_layer.update()
    all_m = [o for o in root.children_recursive if o.type == 'MESH']
    select(all_m)
    bpy.ops.object.convert(target='MESH')
    bpy.context.view_layer.update()

    # 落地校准 Z = 0
    min_z = min((o.matrix_world @ v.co).z for o in all_m for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{file_stem}.blend'))

    # 单网格合批（供 InstancedMesh / 高性能动态车流）
    for o in all_m:
        o.data.transform(o.matrix_basis)
        o.matrix_basis = Matrix.Identity(4)
    select(all_m)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = f'{root.name}_Mesh'

    glb = out / f'{file_stem}.glb'
    select([root, *root.children_recursive])
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_apply=True,
    )

    # 重导入自检
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb))
    bpy.context.view_layer.update()

    meshes = [o for o in scene.objects if o.type == 'MESH']
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    mid_z = 0.5 * (lo[2] + hi[2])

    report = {
        'asset_id': asset_id,
        'version': ver_str,
        'blender': bpy.app.version_string,
        'glb_bytes': glb.stat().st_size,
        'triangles': sum(len(o.data.loop_triangles) for o in meshes),
        'meshes': len(meshes),
        'materials': sorted({m.name for o in meshes for m in o.data.materials if m}),
        'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
        'lowest_z_m': round(lo[2], 5),
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'BUILT {asset_id} {ver_str}:', json.dumps(report), flush=True)

    # 渲染验收图（左前 45° 低机位，对齐参考图）
    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.68, 0.70, 0.73, 1.0)
    bg.inputs['Strength'].default_value = 0.80
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'

    floor_m = bpy.data.meshes.new('Backdrop')
    floor_m.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    floor_m.materials.append(mat('Backdrop', 'D2D4D7', 0.0, 0.88))
    fob = bpy.data.objects.new('Backdrop', floor_m)
    scene.collection.objects.link(fob)
    fob.is_shadow_catcher = True

    aim = Vector((0.0, 0.0, mid_z))
    for name, pos, energy, size in [('Key', (6.5, -7.5, 7.2), 1400, 5.2), ('Fill', (-6.5, -5.5, 5.0), 720, 5.2)]:
        lp = bpy.data.lights.new(name, 'AREA')
        lp.energy, lp.size = energy, size
        ob = bpy.data.objects.new(name, lp)
        scene.collection.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (aim - ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam_d = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cam_d)
    scene.collection.objects.link(cam)
    cam_dir = Vector((cam_dist * 0.72, -cam_dist * 0.84, cam_dist * 0.22))
    cam.location = aim + cam_dir
    cam.rotation_euler = (-cam_dir).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 52
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)


def common_mats():
    return {
        'glass': mat('CarGlassDark', '182430', metallic=0.16, roughness=0.07, clearcoat=0.80),
        'trim': mat('CarTrimDark', '1B1F25', metallic=0.06, roughness=0.62),
        'chrome': mat('CarChrome', 'CCD3DA', metallic=0.90, roughness=0.18),
        'tire': mat('TireRubber', '17191D', roughness=0.80),
        'rim': mat('RimAlloy', 'BAC3CC', metallic=0.85, roughness=0.22),
        'rim_dark': mat('RimAeroDark', '2B3038', metallic=0.65, roughness=0.30),
        'head': mat('HeadlightLED', 'F4FAFF', roughness=0.12, glow=2.4),
        'tail': mat('TaillightLED', 'E02424', roughness=0.16, glow=1.6),
        'plate': mat('PlateBlank', 'E4E7EB', roughness=0.45),
    }


# 1. gz-npc-car-byd（比亚迪秦 PLUS 珠光白三厢，4.60×1.92×1.50m）
def build_byd():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    paint = mat('BodyPaint', 'E6E9EC', metallic=0.28, roughness=0.24, clearcoat=0.65)
    root = link(scene, 'NpcCarByd')

    loft_body(scene, 'Body', [
        (-2.28, 0.26, 0.48, 0.66, 0.78, 0.86, 0.80),
        (-1.92, 0.22, 0.56, 0.80, 0.88, 0.94, 0.90),
        (-1.12, 0.22, 0.60, 0.92, 0.92, 0.95, 0.91),
        (0.10,  0.22, 0.62, 0.94, 0.92, 0.95, 0.91),
        (1.38,  0.23, 0.64, 0.96, 0.91, 0.94, 0.89),
        (2.05,  0.26, 0.66, 0.95, 0.84, 0.88, 0.83),
        (2.28,  0.34, 0.66, 0.88, 0.74, 0.80, 0.74),
    ], paint, root, bevel_w=0.05)

    loft_body(scene, 'Cabin', [
        (-1.18, 0.88, 0.92, 0.95, 0.82, 0.82, 0.80),
        (-0.45, 0.90, 1.22, 1.46, 0.84, 0.78, 0.67),
        (0.82,  0.92, 1.24, 1.47, 0.83, 0.77, 0.66),
        (1.72,  0.91, 0.96, 0.99, 0.78, 0.76, 0.72),
    ], cm['glass'], root, bevel_w=0.03)
    # 车顶白色顶盖
    loft_body(scene, 'Roof', [
        (-0.44, 1.43, 1.46, 1.48, 0.68, 0.68, 0.64),
        (0.80,  1.44, 1.47, 1.49, 0.67, 0.67, 0.63),
    ], paint, root, bevel_w=0.015)

    # 标志性贯通镀铬前眉条 + 细长犀利 LED 大灯 + 下进气格栅
    box(scene, 'FrontChromeBar', (0.0, -2.28, 0.62), (1.42, 0.04, 0.045), cm['chrome'], root, radius=0.008)
    box(scene, 'LowerGrille', (0.0, -2.26, 0.34), (1.16, 0.06, 0.14), cm['trim'], root, radius=0.015)
    box(scene, 'PlateF', (0.0, -2.29, 0.48), (0.44, 0.02, 0.12), cm['plate'], root)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.62, -2.24, 0.62), (0.36, 0.08, 0.075), cm['head'], root, radius=0.012, tilt_z=-sx * 0.12)
    box(scene, 'TailBar', (0.0, 2.27, 0.80), (1.48, 0.05, 0.07), cm['tail'], root, radius=0.01)
    add_mirrors(scene, 0.97, -0.78, 0.98, paint, cm['trim'], root)
    add_four_wheels(scene, 0.84, -1.38, 1.38, 0.33, 0.21, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-car-byd', 'npc-car-byd', root, 6.2)


# 2. gz-npc-car-gztaxi（广州经典蓝白双色巡游出租车 + 顶灯）
def build_gztaxi():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    taxi_blue = mat('BodyPaint', '18A0F0', metallic=0.22, roughness=0.26, clearcoat=0.60)
    taxi_silver = mat('TaxiLowerSilver', 'D2D8DE', metallic=0.42, roughness=0.28, clearcoat=0.45)
    lamp_white = mat('TaxiRoofLamp', 'F8FAFC', roughness=0.18, glow=1.6)
    root = link(scene, 'NpcCarGzTaxi')

    # 下半银灰车身（Z ∈ [0.22, 0.62]）+ 上半天蓝车身（Z ∈ [0.60, 0.94]）复刻广州经典双色涂装
    loft_body(scene, 'LowerSilver', [
        (-2.26, 0.25, 0.44, 0.62, 0.78, 0.86, 0.84),
        (-1.90, 0.22, 0.44, 0.62, 0.88, 0.94, 0.94),
        (1.90,  0.22, 0.45, 0.64, 0.88, 0.94, 0.94),
        (2.26,  0.32, 0.48, 0.66, 0.74, 0.81, 0.80),
    ], taxi_silver, root, bevel_w=0.035)
    loft_body(scene, 'UpperBlue', [
        (-2.24, 0.60, 0.66, 0.72, 0.81, 0.83, 0.78),
        (-1.86, 0.60, 0.72, 0.82, 0.92, 0.93, 0.89),
        (-1.08, 0.60, 0.78, 0.93, 0.93, 0.94, 0.90),
        (1.42,  0.62, 0.80, 0.96, 0.92, 0.93, 0.88),
        (2.22,  0.64, 0.78, 0.89, 0.78, 0.80, 0.74),
    ], taxi_blue, root, bevel_w=0.04)

    loft_body(scene, 'Cabin', [
        (-1.14, 0.89, 0.93, 0.96, 0.82, 0.82, 0.80),
        (-0.42, 0.91, 1.22, 1.46, 0.84, 0.78, 0.67),
        (0.84,  0.93, 1.24, 1.47, 0.83, 0.77, 0.66),
        (1.68,  0.92, 0.96, 0.99, 0.78, 0.76, 0.72),
    ], cm['glass'], root, bevel_w=0.028)
    loft_body(scene, 'RoofBlue', [
        (-0.42, 1.43, 1.46, 1.49, 0.68, 0.68, 0.64),
        (0.82,  1.44, 1.47, 1.50, 0.67, 0.67, 0.63),
    ], taxi_blue, root, bevel_w=0.015)

    # 经典白色梯形无字出租车顶灯
    box(scene, 'RoofLampBase', (0.0, 0.05, 1.51), (0.48, 0.22, 0.04), cm['trim'], root)
    box(scene, 'RoofLamp', (0.0, 0.05, 1.59), (0.44, 0.18, 0.14), lamp_white, root, radius=0.025)

    box(scene, 'Grille', (0.0, -2.26, 0.36), (1.14, 0.06, 0.14), cm['trim'], root, radius=0.015)
    box(scene, 'PlateF', (0.0, -2.28, 0.49), (0.44, 0.02, 0.12), cm['plate'], root)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.62, -2.22, 0.66), (0.36, 0.08, 0.08), cm['head'], root, radius=0.012, tilt_z=-sx * 0.10)
        box(scene, f'Tail_{sx}', (sx * 0.64, 2.24, 0.82), (0.34, 0.06, 0.09), cm['tail'], root, radius=0.01)
    add_mirrors(scene, 0.97, -0.74, 0.98, taxi_blue, cm['trim'], root)
    add_four_wheels(scene, 0.84, -1.36, 1.36, 0.33, 0.21, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-car-gztaxi', 'npc-car-gztaxi', root, 6.2)


# 3. gz-npc-car-suv-luxury（理想/问界风格暖香槟银大 SUV，4.90×2.08×1.76m）
def build_suv_luxury():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    paint = mat('BodyPaint', 'B8B0A4', metallic=0.45, roughness=0.25, clearcoat=0.65)
    root = link(scene, 'NpcCarSuvLuxury')

    loft_body(scene, 'Body', [
        (-2.42, 0.34, 0.68, 0.94, 0.88, 0.96, 0.92),
        (-2.08, 0.30, 0.72, 1.06, 0.98, 1.02, 0.98),
        (-1.18, 0.29, 0.74, 1.12, 1.00, 1.03, 0.99),
        (1.60,  0.30, 0.76, 1.14, 1.00, 1.03, 0.98),
        (2.26,  0.34, 0.78, 1.12, 0.94, 0.98, 0.93),
        (2.43,  0.40, 0.80, 1.08, 0.86, 0.92, 0.87),
    ], paint, root, bevel_w=0.05)

    # 宽大方正大三排温室玻璃 + 同色悬浮顶
    loft_body(scene, 'Cabin', [
        (-1.24, 1.06, 1.10, 1.13, 0.92, 0.92, 0.89),
        (-0.52, 1.08, 1.44, 1.72, 0.94, 0.88, 0.78),
        (1.88,  1.10, 1.44, 1.71, 0.92, 0.86, 0.77),
        (2.34,  1.08, 1.14, 1.18, 0.86, 0.84, 0.80),
    ], cm['glass'], root, bevel_w=0.03)
    loft_body(scene, 'Roof', [
        (-0.52, 1.69, 1.73, 1.76, 0.80, 0.80, 0.75),
        (1.92,  1.68, 1.72, 1.75, 0.79, 0.79, 0.74),
    ], paint, root, bevel_w=0.018)

    # 理想标志性“星环”贯穿 LED 日行灯 + 分体下大灯 + 贯穿细尾灯
    box(scene, 'HaloDRL', (0.0, -2.42, 0.96), (1.76, 0.045, 0.048), cm['head'], root, radius=0.01)
    box(scene, 'LowerGrille', (0.0, -2.41, 0.42), (1.36, 0.06, 0.16), cm['trim'], root, radius=0.015)
    box(scene, 'PlateF', (0.0, -2.43, 0.59), (0.46, 0.02, 0.13), cm['plate'], root)
    for sx in (-1, 1):
        box(scene, f'LowerHead_{sx}', (sx * 0.76, -2.38, 0.68), (0.24, 0.08, 0.10), cm['head'], root, radius=0.01)
    box(scene, 'TailHalo', (0.0, 2.43, 1.02), (1.72, 0.045, 0.055), cm['tail'], root, radius=0.01)
    add_mirrors(scene, 1.06, -0.78, 1.16, paint, cm['trim'], root)
    add_four_wheels(scene, 0.92, -1.52, 1.52, 0.39, 0.25, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-car-suv-luxury', 'npc-car-suv-luxury', root, 6.8)


# 4. gz-npc-car-tesla（特斯拉 Model 3 星际灰极简溜背纯电）
def build_tesla():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    paint = mat('BodyPaint', '596068', metallic=0.58, roughness=0.22, clearcoat=0.72)
    root = link(scene, 'NpcCarTesla')

    loft_body(scene, 'Body', [
        (-2.28, 0.22, 0.44, 0.60, 0.80, 0.88, 0.82),
        (-1.88, 0.20, 0.54, 0.78, 0.90, 0.95, 0.91),
        (-1.05, 0.20, 0.58, 0.90, 0.93, 0.96, 0.92),
        (0.20,  0.20, 0.60, 0.92, 0.93, 0.96, 0.92),
        (1.45,  0.22, 0.64, 0.95, 0.91, 0.94, 0.88),
        (2.12,  0.26, 0.66, 0.94, 0.84, 0.88, 0.82),
        (2.28,  0.34, 0.66, 0.88, 0.74, 0.80, 0.74),
    ], paint, root, bevel_w=0.055)

    # 全景大弧顶熏黑玻璃溜背（标志性极简水滴轮廓）
    loft_body(scene, 'Cabin', [
        (-1.14, 0.86, 0.90, 0.94, 0.83, 0.83, 0.80),
        (-0.36, 0.89, 1.22, 1.44, 0.85, 0.78, 0.65),
        (0.76,  0.91, 1.22, 1.43, 0.84, 0.76, 0.64),
        (1.88,  0.90, 0.95, 0.98, 0.77, 0.75, 0.70),
    ], cm['glass'], root, bevel_w=0.032)

    # 极简封闭无格栅前脸 + 细长犀利白眉日行灯 + 熏黑封闭气动轮毂
    box(scene, 'NoseSlot', (0.0, -2.27, 0.58), (1.38, 0.04, 0.03), cm['trim'], root)
    box(scene, 'LowerAir', (0.0, -2.26, 0.28), (1.12, 0.05, 0.10), cm['trim'], root, radius=0.01)
    box(scene, 'PlateF', (0.0, -2.28, 0.43), (0.44, 0.02, 0.12), cm['plate'], root)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.64, -2.23, 0.59), (0.34, 0.06, 0.042), cm['head'], root, radius=0.008, tilt_z=-sx * 0.14)
        box(scene, f'Tail_{sx}', (sx * 0.68, 2.25, 0.80), (0.34, 0.05, 0.075), cm['tail'], root, radius=0.01)
    add_mirrors(scene, 0.98, -0.74, 0.96, paint, cm['trim'], root)
    add_four_wheels(scene, 0.85, -1.42, 1.42, 0.34, 0.22, cm['tire'], cm['rim_dark'], root)
    export_verify_render('gz-npc-car-tesla', 'npc-car-tesla', root, 6.2)


# 5. gz-npc-car-bba（奔驰 E/宝马 5 曜石黑行政商务轿车）
def build_bba():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    paint = mat('BodyPaint', '16191F', metallic=0.52, roughness=0.18, clearcoat=0.82)
    root = link(scene, 'NpcCarBba')

    loft_body(scene, 'Body', [
        (-2.36, 0.23, 0.48, 0.68, 0.80, 0.89, 0.84),
        (-1.96, 0.20, 0.56, 0.82, 0.90, 0.96, 0.92),
        (-1.02, 0.20, 0.60, 0.92, 0.93, 0.97, 0.93),
        (0.30,  0.20, 0.62, 0.93, 0.93, 0.97, 0.93),
        (1.52,  0.22, 0.64, 0.94, 0.91, 0.95, 0.90),
        (2.16,  0.25, 0.66, 0.92, 0.84, 0.89, 0.84),
        (2.34,  0.32, 0.66, 0.86, 0.74, 0.80, 0.75),
    ], paint, root, bevel_w=0.048)

    loft_body(scene, 'Cabin', [
        (-1.04, 0.88, 0.92, 0.95, 0.84, 0.84, 0.81),
        (-0.32, 0.90, 1.21, 1.44, 0.86, 0.80, 0.69),
        (0.95,  0.91, 1.22, 1.45, 0.85, 0.79, 0.68),
        (1.74,  0.90, 0.95, 0.98, 0.80, 0.78, 0.74),
    ], cm['glass'], root, bevel_w=0.028)
    loft_body(scene, 'Roof', [
        (-0.32, 1.41, 1.44, 1.47, 0.70, 0.70, 0.66),
        (0.94,  1.42, 1.45, 1.48, 0.69, 0.69, 0.65),
    ], paint, root, bevel_w=0.015)

    # 标志性大面积镀铬多横幅行政中网 + 下杠镀铬饰条 + 亮银多辐轮毂
    box(scene, 'GrilleFrame', (0.0, -2.35, 0.56), (0.86, 0.06, 0.30), cm['chrome'], root, radius=0.02)
    box(scene, 'GrilleInner', (0.0, -2.365, 0.56), (0.78, 0.04, 0.24), cm['trim'], root)
    for gz in (0.49, 0.56, 0.63):
        box(scene, f'GrilleBar_{gz:.2f}', (0.0, -2.385, gz), (0.76, 0.02, 0.018), cm['chrome'], root)
    box(scene, 'LowerChromeLip', (0.0, -2.35, 0.28), (1.42, 0.05, 0.032), cm['chrome'], root)
    box(scene, 'PlateF', (0.0, -2.37, 0.36), (0.44, 0.02, 0.12), cm['trim'], root)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.68, -2.30, 0.60), (0.34, 0.08, 0.11), cm['head'], root, radius=0.015, tilt_z=-sx * 0.14)
        box(scene, f'Tail_{sx}', (sx * 0.66, 2.33, 0.78), (0.36, 0.06, 0.11), cm['tail'], root, radius=0.015)
        # 镀铬侧窗底边亮条
        box(scene, f'ChromeWindowLine_{sx}', (sx * 0.92, 0.25, 0.93), (0.025, 2.20, 0.025), cm['chrome'], root)
    add_mirrors(scene, 0.99, -0.68, 0.98, paint, cm['trim'], root)
    add_four_wheels(scene, 0.86, -1.46, 1.46, 0.34, 0.22, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-car-bba', 'npc-car-bba', root, 6.4)


# 6. gz-npc-car-van（五菱宏光/依维柯风格白色高顶城配微面，4.55×1.78×2.05m）
def build_van():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    paint = mat('BodyPaint', 'E5E7E8', metallic=0.08, roughness=0.38)
    bumper = mat('VanBumperBlack', '23262B', roughness=0.76)
    root = link(scene, 'NpcCarVan')

    # 高顶厢式微面一体化方正车身
    loft_body(scene, 'VanBody', [
        (-2.22, 0.32, 0.68, 0.96, 0.78, 0.84, 0.80),   # 短前鼻
        (-1.84, 0.28, 0.76, 1.14, 0.84, 0.88, 0.84),   # 挡风底
        (-1.28, 0.28, 1.10, 1.98, 0.86, 0.88, 0.74),   # 高顶前额
        (1.88,  0.29, 1.12, 2.02, 0.86, 0.88, 0.75),   # 宽大货厢
        (2.22,  0.34, 1.10, 1.94, 0.82, 0.85, 0.74),   # 平直尾门
    ], paint, root, bevel_w=0.045)

    # 前挡风与前排双侧深色车窗（紧贴并微凸 1.5cm 于高顶前斜坡）
    box(scene, 'FrontWindshield', (0.0, -1.56, 1.54), (1.46, 0.05, 0.80), cm['glass'], root, radius=0.015, tilt_x=radians(-33))
    for sx in (-1, 1):
        box(scene, f'SideCabGlass_{sx}', (sx * 0.865, -0.96, 1.48), (0.04, 0.86, 0.64), cm['glass'], root, radius=0.01)

    # 厚实未喷漆黑色塑料前后防撞杠 + 黑色进气格栅 + 经典大方灯 + 侧滑门滑轨
    box(scene, 'FrontBumper', (0.0, -2.23, 0.44), (1.72, 0.16, 0.32), bumper, root, radius=0.03)
    box(scene, 'FrontGrille', (0.0, -2.22, 0.74), (0.86, 0.06, 0.22), bumper, root, radius=0.01)
    box(scene, 'RearBumper', (0.0, 2.23, 0.44), (1.70, 0.14, 0.26), bumper, root, radius=0.025)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.62, -2.20, 0.76), (0.30, 0.08, 0.22), cm['head'], root, radius=0.015)
        box(scene, f'Tail_{sx}', (sx * 0.72, 2.22, 0.86), (0.18, 0.06, 0.36), cm['tail'], root, radius=0.01)
        box(scene, f'SlideTrack_{sx}', (sx * 0.885, 1.12, 0.86), (0.02, 1.35, 0.032), bumper, root)
    add_mirrors(scene, 0.96, -1.35, 1.24, bumper, bumper, root)
    add_four_wheels(scene, 0.78, -1.42, 1.44, 0.32, 0.19, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-car-van', 'npc-car-van', root, 6.4)


# 7. gz-npc-bus-gz（广州纯电动城市公交单层：薄荷绿 + 白腰线 + 黑窗带 + 顶空调包）
def build_bus_gz():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    cm = common_mats()
    mint_green = mat('BodyPaint', '9FD5B6', metallic=0.14, roughness=0.34, clearcoat=0.40)
    bus_white = mat('BusMiddleWhite', 'ECEFED', roughness=0.34, clearcoat=0.35)
    roof_ac = mat('BusRoofAcWhite', 'DFE3E6', roughness=0.42)
    root = link(scene, 'NpcBusGz')

    # 三段经典广州电动公交涂装：下裙薄荷绿 + 中腰素白 + 上部黑玻璃窗带 + 顶沿薄荷绿
    loft_body(scene, 'BusLowerMint', [
        (-4.78, 0.36, 0.64, 0.92, 1.14, 1.22, 1.22),
        (-4.52, 0.34, 0.64, 0.92, 1.21, 1.23, 1.23),
        (4.56,  0.34, 0.64, 0.92, 1.21, 1.23, 1.23),
        (4.78,  0.38, 0.66, 0.92, 1.14, 1.20, 1.20),
    ], mint_green, root, bevel_w=0.04)

    loft_body(scene, 'BusMidWhite', [
        (-4.76, 0.90, 1.14, 1.38, 1.16, 1.21, 1.20),
        (-4.52, 0.90, 1.14, 1.38, 1.22, 1.23, 1.22),
        (4.58,  0.90, 1.14, 1.38, 1.22, 1.23, 1.22),
        (4.76,  0.90, 1.14, 1.38, 1.16, 1.20, 1.18),
    ], bus_white, root, bevel_w=0.025)

    # 通长黑色大玻璃温室窗带（前大挡风 + 两侧全景窗）
    loft_body(scene, 'BusGlassBand', [
        (-4.72, 1.36, 2.02, 2.66, 1.14, 1.18, 1.12),
        (-4.46, 1.36, 2.02, 2.68, 1.21, 1.21, 1.16),
        (4.52,  1.36, 2.02, 2.68, 1.21, 1.21, 1.16),
        (4.72,  1.36, 2.02, 2.66, 1.14, 1.18, 1.12),
    ], cm['glass'], root, bevel_w=0.04)

    # 薄荷绿顶部框缘 + 车顶流线型白色电动电池/空调大鼓包
    loft_body(scene, 'BusRoofMint', [
        (-4.64, 2.64, 2.74, 2.82, 1.10, 1.12, 1.04),
        (4.64,  2.64, 2.74, 2.82, 1.10, 1.12, 1.04),
    ], mint_green, root, bevel_w=0.03)
    loft_body(scene, 'BusRoofBatteryPack', [
        (-2.85, 2.80, 2.94, 3.04, 0.84, 0.80, 0.68),
        (2.45,  2.80, 2.94, 3.04, 0.84, 0.80, 0.68),
    ], roof_ac, root, bevel_w=0.05)

    # 双开上下客门框线 + 车头犀利大灯 + 标志性长悬臂“大耳朵”公交后视镜 + 尾灯
    for door_y in (-0.35, 3.65):
        box(scene, f'BusDoorFrame_{door_y:.1f}', (-1.225, door_y, 1.56), (0.04, 1.18, 2.16), cm['trim'], root)
    for sx in (-1, 1):
        box(scene, f'Head_{sx}', (sx * 0.86, -4.77, 0.88), (0.48, 0.08, 0.14), cm['head'], root, radius=0.015)
        box(scene, f'Tail_{sx}', (sx * 0.94, 4.77, 1.12), (0.24, 0.06, 0.42), cm['tail'], root, radius=0.012)
        # 长臂大后视镜
        box(scene, f'BusMirrorArm_{sx}', (sx * 1.32, -4.72, 2.46), (0.34, 0.05, 0.05), cm['trim'], root)
        box(scene, f'BusMirrorHead_{sx}', (sx * 1.48, -4.74, 2.22), (0.14, 0.12, 0.42), cm['trim'], root, radius=0.02)

    add_four_wheels(scene, 1.08, -2.95, 2.75, 0.43, 0.26, cm['tire'], cm['rim'], root)
    export_verify_render('gz-npc-bus-gz', 'npc-bus-gz', root, 12.2)


if __name__ == '__main__':
    import sys
    targets = set(sys.argv[sys.argv.index('--') + 1:]) if '--' in sys.argv else None
    builders = {
        'byd': build_byd,
        'gztaxi': build_gztaxi,
        'suv-luxury': build_suv_luxury,
        'tesla': build_tesla,
        'bba': build_bba,
        'van': build_van,
        'bus-gz': build_bus_gz,
    }
    for key, fn in builders.items():
        if targets is None or key in targets:
            fn()
