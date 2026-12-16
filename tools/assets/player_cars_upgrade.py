'''在 Blender 后台照参考图生成玩家可购 3 款商店升级网约车 GLB：
1. gz-car-econ    （自有经济型纯电三厢，淡钛灰，对齐 BODY_DIMENSIONS.sedan）
2. gz-car-comfort （自有舒适型纯电专车，深曜石蓝灰，贯穿细灯带+镀铬窗线+多辐银毂）
3. gz-car-gt      （珠城顶配纯电轿跑 GT，海湾冰蓝+亮黄刹车卡钳+五辐花瓣轮毂，对齐 BODY_DIMENSIONS.coupe）

严格对齐 gz-car-aion-y 几何与运行时挂点契约：
- 车头朝 -Y（GLB 导出后 +Z），四轮最低点精准 Z = 0
- 运动枢轴：Steer.FL -> Wheel.FL、Steer.FR -> Wheel.FR、Wheel.RL、Wheel.RR（卡钳独立不随轮转）
- 业务挂点：PlateFront/PlateFrontFace、PlateRear/PlateRearFace（0..1 UV 绿牌面）、CamFirstPerson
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
    if data is None:
        ob.empty_display_size = 0.08
        bpy.context.view_layer.update()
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


def box(scene, name, center, size, material, parent, radius=0.0, steps=2, tilt_x=0.0, tilt_z=0.0):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(scene, name, verts, faces, material, parent, center)
    if radius > 0:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = min(radius, a * 0.85, b * 0.85, c * 0.85)
        bv.segments = steps
        bv.harden_normals = True
    ob.rotation_euler.x = tilt_x
    ob.rotation_euler.z = tilt_z
    return ob


def loft_section(scene, name, slices, material, parent, bevel_w=0.055, segs=3):
    rings = []
    for y, zb, zm, zt, hwb, hwm, hwt in slices:
        rings.append([
            (-hwb * 0.88, y, zb),
            (hwb * 0.88, y, zb),
            (hwm, y, zm),
            (hwt, y, zt - 0.015),
            (hwt * 0.65, y, zt),
            (-hwt * 0.65, y, zt),
            (-hwt, y, zt - 0.015),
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
        bv.segments = segs
        bv.limit_method = 'ANGLE'
        bv.angle_limit = radians(22)
        bv.harden_normals = True
    return ob


def wheel_assembly(scene, prefix, wx, wy, radius, width, parent_node, mats, spoke_count=5):
    wheel_pivot = link(scene, prefix, pos=(wx, wy, radius), parent=parent_node)
    side_sign = 1.0 if wx > 0 else -1.0
    hw = width * 0.5
    rim_r = radius * 0.64
    segs = 28

    # 胎面圆环（带胎肩圆角）
    profile = [
        (-hw, rim_r), (-hw, radius * 0.94), (-hw * 0.80, radius),
        (hw * 0.80, radius), (hw, radius * 0.94), (hw, rim_r),
    ]
    verts, faces = [], []
    p_len = len(profile)
    for i in range(segs):
        a = tau * i / segs
        ca, sa = cos(a), sin(a)
        for px, pr in profile:
            verts.append((px, pr * ca, pr * sa))
    for i in range(segs):
        ni = (i + 1) % segs
        for j in range(p_len - 1):
            faces.append((i * p_len + j, ni * p_len + j, ni * p_len + j + 1, i * p_len + j + 1))
    make_mesh(scene, f'{prefix}_Tire', verts, faces, mats['tire'], wheel_pivot, (wx, wy, radius), smooth=True)

    # 内轮辋暗筒 + 刹车盘
    for suffix, r_c, w_c, m_c in [
        ('Barrel', rim_r * 0.98, width * 0.72, mats['rim_dark']),
        ('Disc', rim_r * 0.78, width * 0.16, mats['chrome']),
    ]:
        rv = [(s * w_c * 0.5, r_c * cos(tau * i / 20), r_c * sin(tau * i / 20)) for s in (-1, 1) for i in range(20)]
        rf = [tuple(reversed(range(20))), tuple(range(20, 40))]
        for i in range(20):
            ni = (i + 1) % 20
            rf.append((i, ni, 20 + ni, 20 + i))
        make_mesh(scene, f'{prefix}_{suffix}', rv, rf, m_c, wheel_pivot, (wx, wy, radius), smooth=True)

    # 轮毂中心与辐条（支持五辐花瓣 / 多辐行政轮毂）
    out_x = side_sign * (hw - 0.024)
    for k in range(spoke_count):
        ang = tau * k / spoke_count
        sp_y = cos(ang) * rim_r * 0.48
        sp_z = sin(ang) * rim_r * 0.48
        w_sp = 0.052 if spoke_count <= 5 else 0.026
        ob = box(scene, f'{prefix}_Spoke_{k}', (wx + out_x, wy + sp_y, radius + sp_z), (0.028, rim_r * 0.82, w_sp),
                 mats['rim'], wheel_pivot, radius=0.006, steps=1)
        ob.rotation_euler.x = ang

    # 刹车卡钳（挂在 parent_node 上，不随轮转！略微靠外可见亮黄色高性能卡钳）
    cal_x = wx + side_sign * (hw - 0.072)
    cal_y = wy + (0.115 if wy < 0 else -0.115)
    box(scene, f'{prefix}_Caliper', (cal_x, cal_y, radius + 0.018), (0.056, 0.095, 0.145),
        mats['caliper'], parent_node, radius=0.012, steps=1)
    return wheel_pivot


def make_plate(scene, empty_name, face_name, pos, facing_front, plate_mat, root):
    emp = link(scene, empty_name, pos=pos, parent=root)
    pw, ph = 0.48, 0.14
    if facing_front:
        verts = [(-pw * 0.5, 0.0, -ph * 0.5), (pw * 0.5, 0.0, -ph * 0.5), (pw * 0.5, 0.0, ph * 0.5), (-pw * 0.5, 0.0, ph * 0.5)]
    else:
        verts = [(pw * 0.5, 0.0, -ph * 0.5), (-pw * 0.5, 0.0, -ph * 0.5), (-pw * 0.5, 0.0, ph * 0.5), (pw * 0.5, 0.0, ph * 0.5)]
    data = bpy.data.meshes.new(face_name)
    data.from_pydata(verts, [], [(0, 1, 2, 3)])
    data.materials.append(plate_mat)
    uv_l = data.uv_layers.new(name='UVMap')
    for li, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv_l.data[li].uv = uv
    data.update()
    link(scene, face_name, data, pos=pos, parent=emp)
    return emp


def build_player_car(asset_id, file_stem, root_name, cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    mats = {
        'body': mat('BodyPaint', cfg['paint'], metallic=cfg['metallic'], roughness=cfg['roughness'], clearcoat=0.78),
        'roof': mat('RoofDark', cfg.get('roof', '161B22'), metallic=0.25, roughness=0.16, clearcoat=0.80),
        'glass': mat('TintedCarGlass', '162432', metallic=0.18, roughness=0.06, clearcoat=0.88),
        'trim': mat('CarTrimBlack', '191D23', metallic=0.10, roughness=0.52),
        'chrome': mat('SatinChrome', 'C8D2DC', metallic=0.90, roughness=0.18),
        'tire': mat('TireRubber', '181A1E', roughness=0.78),
        'rim': mat('AlloyRim', cfg.get('rim', 'C8D0D8'), metallic=0.88, roughness=0.20),
        'rim_dark': mat('AlloyRimDark', '242932', metallic=0.70, roughness=0.32),
        'caliper': mat('BrakeCaliper', cfg['caliper'], metallic=0.25, roughness=0.30, clearcoat=0.45),
        'head': mat('HeadlightLED', 'F2F9FF', roughness=0.12, glow=2.6),
        'tail': mat('TaillightLED', 'E52222', roughness=0.16, glow=1.8),
        'plate': mat('BlankGreenPlate', '38CE7B', metallic=0.06, roughness=0.42),
    }

    root = link(scene, root_name)
    wr = cfg['wheel_r']
    ww = cfg['wheel_w']
    tx = cfg['track_x']
    fy, ry = cfg['front_y'], cfg['rear_y']

    steer_fl = link(scene, 'Steer.FL', pos=(-tx, fy, wr), parent=root)
    steer_fr = link(scene, 'Steer.FR', pos=(tx, fy, wr), parent=root)
    wheel_fl = wheel_assembly(scene, 'Wheel.FL', -tx, fy, wr, ww, steer_fl, mats, cfg['spokes'])
    wheel_fr = wheel_assembly(scene, 'Wheel.FR', tx, fy, wr, ww, steer_fr, mats, cfg['spokes'])
    wheel_rl = wheel_assembly(scene, 'Wheel.RL', -tx, ry, wr, ww, root, mats, cfg['spokes'])
    wheel_rr = wheel_assembly(scene, 'Wheel.RR', tx, ry, wr, ww, root, mats, cfg['spokes'])
    link(scene, 'CamFirstPerson', pos=(-0.38, -0.10, cfg['cam_z']), parent=root)

    # 下车身主壳体 + 下包围裙边
    loft_section(scene, 'LowerBody', cfg['body_slices'], mats['body'], root, bevel_w=0.055, segs=3)
    loft_section(scene, 'LowerSkirt', cfg['skirt_slices'], mats['trim'], root, bevel_w=0.02, segs=2)

    # 乘员舱玻璃温室 + 车顶（支持全景黑顶或同色顶）
    loft_section(scene, 'CabinGlass', cfg['cabin_slices'], mats['glass'], root, bevel_w=0.032, segs=2)
    roof_mat = mats['roof'] if cfg.get('black_roof') else mats['body']
    loft_section(scene, 'RoofCap', cfg['roof_slices'], roof_mat, root, bevel_w=0.018, segs=2)

    # 前格栅、大灯、日行灯带、尾灯、后视镜、镀铬窗线/隐藏门把手
    front_y = cfg['front_end_y']
    rear_y = cfg['rear_end_y']
    box(scene, 'LowerGrille', (0.0, front_y + 0.03, cfg['grille_z']), (1.28, 0.08, 0.14), mats['trim'], root, radius=0.018, steps=1)

    if cfg.get('front_light_bar'):
        box(scene, 'FrontLightBar', (0.0, front_y + 0.01, cfg['head_z']), (1.56, 0.045, 0.035), mats['head'], root, radius=0.008, steps=1)

    for sx in (-1, 1):
        box(scene, f'HeadHousing_{sx}', (sx * 0.65, front_y + 0.07, cfg['head_z']), (0.40, 0.12, 0.085), mats['trim'], root, radius=0.014, steps=1, tilt_z=-sx * 0.15)
        box(scene, f'HeadLED_{sx}', (sx * 0.65, front_y + 0.02, cfg['head_z'] + 0.005), (0.36, 0.05, 0.050), mats['head'], root, radius=0.008, steps=1, tilt_z=-sx * 0.15)
        # 侧进气风刃
        box(scene, f'FrontVent_{sx}', (sx * 0.74, front_y + 0.06, cfg['grille_z'] + 0.08), (0.07, 0.08, 0.22), mats['trim'], root, radius=0.01, steps=1, tilt_z=-sx * 0.12)
        # 外后视镜
        box(scene, f'MirrorArm_{sx}', (sx * (cfg['hw'] - 0.02), -0.72, cfg['mirror_z'] - 0.03), (0.14, 0.05, 0.04), mats['trim'], root, radius=0.008, steps=1)
        box(scene, f'MirrorCap_{sx}', (sx * (cfg['hw'] + 0.08), -0.69, cfg['mirror_z']), (0.16, 0.11, 0.08), mats['body'], root, radius=0.024, steps=2)
        # 隐藏式门把手
        for hy in (-0.20, 0.68):
            box(scene, f'Handle_{sx}_{hy}', (sx * (cfg['hw'] + 0.005), hy, cfg['handle_z']), (0.022, 0.17, 0.030), mats['chrome'], root, radius=0.006, steps=1)
        if cfg.get('chrome_window_trim'):
            box(scene, f'ChromeSill_{sx}', (sx * (cfg['hw'] - 0.03), 0.16, cfg['handle_z'] + 0.08), (0.025, 2.25, 0.022), mats['chrome'], root)
            box(scene, f'ChromeSkirt_{sx}', (sx * (cfg['hw'] - 0.01), 0.0, 0.24), (0.025, 2.15, 0.022), mats['chrome'], root)

    # 贯穿式尾灯 + 高位刹车灯
    box(scene, 'TailHousing', (0.0, rear_y - 0.03, cfg['tail_z']), (1.60, 0.09, 0.095), mats['trim'], root, radius=0.016, steps=1)
    box(scene, 'TailLightBar', (0.0, rear_y + 0.005, cfg['tail_z']), (1.54, 0.045, 0.055), mats['tail'], root, radius=0.008, steps=1)

    # 独立绿牌挂点（PlateFront / PlateRear）
    make_plate(scene, 'PlateFront', 'PlateFrontFace', (0.0, front_y - 0.012, cfg['plate_f_z']), True, mats['plate'], root)
    make_plate(scene, 'PlateRear', 'PlateRearFace', (0.0, rear_y + 0.018, cfg['plate_r_z']), False, mats['plate'], root)

    # 转换修改器、落地校准、合批、导出、重导入自检与渲染
    out, ver_str = next_version_dir(asset_id)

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

    min_z = min((o.matrix_world @ v.co).z for o in all_m for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{file_stem}.blend'))

    for piv in [root, steer_fl, steer_fr, wheel_fl, wheel_fr, wheel_rl, wheel_rr]:
        pieces = [o for o in piv.children if o.type == 'MESH']
        if len(pieces) >= 2:
            for o in pieces:
                o.data.transform(o.matrix_basis)
                o.matrix_basis = Matrix.Identity(4)
            select(pieces)
            bpy.context.view_layer.update()
            bpy.ops.object.join()
            bpy.context.object.name = piv.name + '_Mesh'
        elif len(pieces) == 1:
            pieces[0].name = piv.name + '_Mesh'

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

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb))
    bpy.context.view_layer.update()

    objects = list(scene.objects)
    meshes = [o for o in objects if o.type == 'MESH']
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
        'pivots_blender_world_m': {
            o.name: {'parent': o.parent.name if o.parent else None, 'xyz': [round(v, 5) for v in o.matrix_world.translation]}
            for o in objects if o.type == 'EMPTY'
        },
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'BUILT {asset_id} {ver_str}:', json.dumps(report), flush=True)

    # 渲染棚
    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.65, 0.68, 0.72, 1.0)
    bg.inputs['Strength'].default_value = 0.82
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = 'PNG'

    floor_m = bpy.data.meshes.new('Backdrop')
    floor_m.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    floor_m.materials.append(mat('Backdrop', 'CFD2D6', 0.0, 0.86))
    fob = bpy.data.objects.new('Backdrop', floor_m)
    scene.collection.objects.link(fob)
    fob.is_shadow_catcher = True

    aim = Vector((0.0, 0.0, mid_z))
    for name, pos, energy, size in [('Key', (5.0, -5.8, 5.2), 1100, 4.8), ('Fill', (-4.8, -4.6, 3.6), 520, 4.5), ('Rim', (-3.5, 5.4, 4.4), 720, 4.0)]:
        lp = bpy.data.lights.new(name, 'AREA')
        lp.energy, lp.size = energy, size
        ob = bpy.data.objects.new(name, lp)
        scene.collection.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (aim - ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam_d = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cam_d)
    scene.collection.objects.link(cam)
    cam_dir = Vector((4.6, -5.5, 1.15))
    cam.location = aim + cam_dir
    cam.rotation_euler = (-cam_dir).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 54
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    import sys
    targets = set(sys.argv[sys.argv.index('--') + 1:]) if '--' in sys.argv else None
    # 1. gz-car-econ（淡钛灰经济型纯电三厢，4.60 × 1.92 × 1.50m）
    if targets is None or 'econ' in targets:
        build_player_car('gz-car-econ', 'car-econ', 'CarEcon', {
        'paint': '9DA6B3', 'metallic': 0.48, 'roughness': 0.24, 'caliper': '5A626C',
        'wheel_r': 0.335, 'wheel_w': 0.215, 'track_x': 0.83, 'front_y': -1.39, 'rear_y': 1.39, 'spokes': 5,
        'hw': 0.94, 'cam_z': 1.24, 'front_end_y': -2.28, 'rear_end_y': 2.28,
        'grille_z': 0.32, 'head_z': 0.65, 'tail_z': 0.84, 'mirror_z': 0.99, 'handle_z': 0.86,
        'plate_f_z': 0.48, 'plate_r_z': 0.58, 'black_roof': False,
        'body_slices': [
            (-2.28, 0.24, 0.50, 0.68, 0.76, 0.85, 0.80),
            (-1.90, 0.21, 0.56, 0.82, 0.88, 0.94, 0.89),
            (-1.10, 0.21, 0.60, 0.93, 0.92, 0.95, 0.90),
            (0.20,  0.21, 0.62, 0.95, 0.92, 0.95, 0.90),
            (1.42,  0.22, 0.64, 0.97, 0.90, 0.94, 0.88),
            (2.08,  0.26, 0.66, 0.96, 0.84, 0.88, 0.82),
            (2.28,  0.34, 0.66, 0.89, 0.74, 0.80, 0.74),
        ],
        'skirt_slices': [(-2.26, 0.19, 0.25, 0.30, 0.76, 0.80, 0.79), (2.26, 0.22, 0.28, 0.34, 0.76, 0.80, 0.79)],
        'cabin_slices': [
            (-1.16, 0.88, 0.92, 0.95, 0.82, 0.82, 0.80),
            (-0.42, 0.90, 1.22, 1.46, 0.84, 0.78, 0.66),
            (0.84,  0.92, 1.24, 1.47, 0.83, 0.77, 0.65),
            (1.78,  0.91, 0.96, 0.99, 0.78, 0.76, 0.71),
        ],
        'roof_slices': [(-0.42, 1.43, 1.47, 1.49, 0.68, 0.68, 0.64), (0.84, 1.44, 1.47, 1.50, 0.67, 0.67, 0.63)],
    })

    # 2. gz-car-comfort（深曜石蓝灰商务专车，4.86 × 1.96 × 1.49m，贯穿前灯+镀铬窗线+多辐银毂）
    if targets is None or 'comfort' in targets:
        build_player_car('gz-car-comfort', 'car-comfort', 'CarComfort', {
        'paint': '2A3B52', 'metallic': 0.56, 'roughness': 0.20, 'caliper': '707882',
        'wheel_r': 0.35, 'wheel_w': 0.23, 'track_x': 0.85, 'front_y': -1.48, 'rear_y': 1.48, 'spokes': 10,
        'hw': 0.96, 'cam_z': 1.25, 'front_end_y': -2.42, 'rear_end_y': 2.40,
        'grille_z': 0.29, 'head_z': 0.65, 'tail_z': 0.84, 'mirror_z': 0.99, 'handle_z': 0.86,
        'plate_f_z': 0.47, 'plate_r_z': 0.58, 'front_light_bar': True, 'chrome_window_trim': True, 'black_roof': False,
        'body_slices': [
            (-2.42, 0.22, 0.48, 0.67, 0.78, 0.88, 0.82),
            (-1.98, 0.20, 0.56, 0.82, 0.90, 0.96, 0.92),
            (-1.05, 0.20, 0.60, 0.93, 0.94, 0.97, 0.92),
            (0.30,  0.20, 0.62, 0.94, 0.94, 0.97, 0.92),
            (1.56,  0.22, 0.64, 0.96, 0.92, 0.95, 0.90),
            (2.20,  0.26, 0.66, 0.94, 0.85, 0.89, 0.84),
            (2.40,  0.34, 0.66, 0.88, 0.76, 0.82, 0.76),
        ],
        'skirt_slices': [(-2.40, 0.18, 0.24, 0.29, 0.78, 0.82, 0.81), (2.38, 0.22, 0.28, 0.33, 0.78, 0.82, 0.81)],
        'cabin_slices': [
            (-1.08, 0.88, 0.92, 0.95, 0.84, 0.84, 0.81),
            (-0.34, 0.90, 1.21, 1.45, 0.86, 0.80, 0.68),
            (0.96,  0.91, 1.22, 1.46, 0.85, 0.79, 0.67),
            (1.92,  0.90, 0.95, 0.98, 0.80, 0.78, 0.73),
        ],
        'roof_slices': [(-0.34, 1.42, 1.45, 1.48, 0.70, 0.70, 0.65), (0.96, 1.43, 1.46, 1.49, 0.69, 0.69, 0.64)],
    })

    # 3. gz-car-gt（海湾冰蓝珠城顶配纯电轿跑 GT，4.66 × 1.98 × 1.38m，低趴+黑顶+亮黄卡钳！）
    if targets is None or 'gt' in targets:
        build_player_car('gz-car-gt', 'car-gt', 'CarGt', {
        'paint': '78A4C8', 'metallic': 0.52, 'roughness': 0.18, 'caliper': 'F2C418', 'rim': 'D2DAE2',
        'wheel_r': 0.35, 'wheel_w': 0.245, 'track_x': 0.86, 'front_y': -1.44, 'rear_y': 1.44, 'spokes': 5,
        'hw': 0.97, 'cam_z': 1.15, 'front_end_y': -2.33, 'rear_end_y': 2.32,
        'grille_z': 0.26, 'head_z': 0.59, 'tail_z': 0.78, 'mirror_z': 0.92, 'handle_z': 0.80,
        'plate_f_z': 0.44, 'plate_r_z': 0.54, 'black_roof': True,
        'body_slices': [
            (-2.33, 0.20, 0.44, 0.60, 0.82, 0.90, 0.84),
            (-1.92, 0.18, 0.52, 0.74, 0.92, 0.98, 0.94),
            (-1.02, 0.18, 0.56, 0.86, 0.95, 0.99, 0.94),
            (0.25,  0.18, 0.58, 0.88, 0.95, 0.99, 0.94),
            (1.50,  0.20, 0.62, 0.92, 0.93, 0.97, 0.91),
            (2.14,  0.24, 0.64, 0.90, 0.86, 0.91, 0.85),
            (2.32,  0.30, 0.62, 0.82, 0.76, 0.82, 0.76),
        ],
        'skirt_slices': [(-2.30, 0.16, 0.22, 0.27, 0.82, 0.86, 0.85), (2.28, 0.19, 0.25, 0.30, 0.82, 0.86, 0.85)],
        'cabin_slices': [
            (-1.08, 0.82, 0.86, 0.90, 0.84, 0.84, 0.80),
            (-0.30, 0.85, 1.15, 1.35, 0.86, 0.78, 0.64),
            (0.76,  0.87, 1.15, 1.34, 0.85, 0.77, 0.63),
            (1.90,  0.86, 0.91, 0.94, 0.78, 0.76, 0.70),
        ],
        'roof_slices': [(-0.30, 1.32, 1.35, 1.38, 0.66, 0.66, 0.61), (0.76, 1.31, 1.34, 1.37, 0.65, 0.65, 0.60)],
    })
