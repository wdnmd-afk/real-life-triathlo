'''在 Blender 后台照参考图批量生成第一批 3 项广州网约车道路设施 GLB：
1. gz-prop-camera-gantry   （电子监控测速龙门架，对接 taxiVisuals.ts 13 处测速点）
2. gz-prop-taxi-bay-shelter（网约车规范港湾候车亭与电子上车牌）
3. gz-prop-traffic-signal  （广州双排悬臂式交通信号灯杆）

统一遵循 docs/blender-agent-guide.md：
- 米制，正面朝 -Y，顶部朝 +Z，最低点精准落地 Z = 0
- 每项独立保存 .blend、导出自包含 GLB、重导入校验并输出 asset.json 与预览 PNG
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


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


def mat(name, hex_c, metallic=0.0, roughness=0.45, alpha=1.0, glow=0.0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_c[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    m.diffuse_color = (*rgba[:3], alpha)
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs['Alpha'].default_value = alpha
        if hasattr(m, 'blend_method'):
            m.blend_method = 'BLEND'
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
        ob.empty_display_size = 0.25
        bpy.context.view_layer.update()
    return ob


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not bm.loops.layers.uv:
        uv_l = bm.loops.layers.uv.new('UVMap')
        for f in bm.faces:
            for loop in f.loops:
                co = loop.vert.co
                loop[uv_l].uv = (co.x, co.z)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(material)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(scene, name, data, pos, parent)


def box(scene, name, center, size, material, parent, bevel=0.0, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.38)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES')
    ob = finish_bm(scene, name, bm, material, parent, pos=center)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def cyl(scene, name, center, r1, r2, depth, material, parent, segs=14, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r1, radius2=r2, depth=depth)
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=True)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def tube_between(scene, name, p0, p1, radius, material, parent, segs=10):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return None
    mid = 0.5 * (v0 + v1)
    q = dv.to_track_quat('Z', 'Y').to_euler()
    return cyl(scene, name, mid, radius, radius, length, material, parent, segs=segs, rot=q)


def make_uv_plane(scene, name, pos, w, h, material, parent):
    """生成面向 -Y 的标准 0..1 UV 平面（供运行时 CanvasTexture 动态贴牌）。"""
    verts = [(-w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, h * 0.5), (-w * 0.5, 0.0, h * 0.5)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], [(0, 1, 2, 3)])
    data.materials.append(material)
    uv = data.uv_layers.new(name='UVMap')
    for li, coord in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv.data[li].uv = coord
    data.update()
    return link(scene, name, data, pos, parent)


def export_verify_render(asset_id, file_stem, root, cam_dir, cam_aim, lens=46):
    out, ver_str = next_version_dir(asset_id)
    scene = bpy.context.scene

    def select(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    # 落地校准 Z = 0
    bpy.context.view_layer.update()
    meshes_pre = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in meshes_pre for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{file_stem}.blend'))

    # 合并挂在 root 下的静态件（保留 SignFace 等挂点子节点独立）
    direct_meshes = [o for o in root.children if o.type == 'MESH']
    if len(direct_meshes) >= 2:
        for o in direct_meshes:
            o.data.transform(o.matrix_basis)
            o.matrix_basis = Matrix.Identity(4)
        select(direct_meshes)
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

    objects = list(scene.objects)
    meshes = [o for o in objects if o.type == 'MESH']
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]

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

    # 渲染棚（快速高质验收图）
    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.72, 0.74, 0.76, 1.0)
    bg.inputs['Strength'].default_value = 0.78
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.image_settings.file_format = 'PNG'

    floor_m = bpy.data.meshes.new('Backdrop')
    floor_m.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    floor_m.materials.append(mat('Backdrop', 'D0D2D5', 0.0, 0.88))
    fob = bpy.data.objects.new('Backdrop', floor_m)
    scene.collection.objects.link(fob)
    fob.is_shadow_catcher = True

    aim_v = Vector(cam_aim)
    for name, pos, energy, size in [('Key', (9, -11, 12), 2400, 6.0), ('Fill', (-9, -7, 8), 1100, 6.5)]:
        lp = bpy.data.lights.new(name, 'AREA')
        lp.energy, lp.size = energy, size
        lo_ob = bpy.data.objects.new(name, lp)
        scene.collection.objects.link(lo_ob)
        lo_ob.location = pos
        lo_ob.rotation_euler = (aim_v - lo_ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam_d = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cam_d)
    scene.collection.objects.link(cam)
    cam.location = aim_v + Vector(cam_dir)
    cam.rotation_euler = (-Vector(cam_dir)).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)
    return out, report


# ===========================================================================
# 1. gz-prop-camera-gantry（电子监控测速龙门架，严格对照参考图）
# ===========================================================================
def build_camera_gantry():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_galv = mat('GalvanizedSteel', 'AEB4BC', metallic=0.82, roughness=0.34)
    m_dark = mat('CameraDarkMetal', '22262C', metallic=0.35, roughness=0.42)
    m_cam_white = mat('CameraShellWhite', 'E4E6E8', metallic=0.05, roughness=0.36)
    m_lens = mat('CameraLensGlass', '10141C', metallic=0.2, roughness=0.08)
    m_led_arr = mat('StrobeLedMatrix', 'E6F2FF', metallic=0.1, roughness=0.20, glow=1.4)
    m_sign_blue = mat('GantrySignBlue', '0B66C2', metallic=0.05, roughness=0.32)
    m_sign_border = mat('GantrySignBorder', 'E8EDF2', metallic=0.1, roughness=0.38)
    m_conc = mat('BaseConcrete', '8E9296', roughness=0.82)

    root = link(scene, 'CameraGantry')

    # 左右镀锌钢立柱（跨距 8.2m，高 5.75m，带法兰底盘+加强肋+中段法兰接头）
    span_x = 4.10
    col_h = 5.75
    for sx in (-1, 1):
        px = sx * span_x
        cyl(scene, f'BasePad_{sx}', (px, 0.0, 0.06), 0.56, 0.54, 0.12, m_conc, root, segs=8)
        cyl(scene, f'BaseCone_{sx}', (px, 0.0, 0.48), 0.42, 0.21, 0.72, m_galv, root, segs=12)
        cyl(scene, f'ColMain_{sx}', (px, 0.0, col_h * 0.5 + 0.10), 0.20, 0.18, col_h - 0.10, m_galv, root, segs=14)
        # 中段与顶部圆法兰盘
        for fz in (2.85, 4.68):
            cyl(scene, f'Flange_{sx}_{fz:.1f}', (px, 0.0, fz), 0.29, 0.29, 0.08, m_galv, root, segs=14)
        # 底部 4 片加强筋板
        for ai in range(4):
            ang = ai * pi * 0.5 + pi * 0.25
            box(scene, f'Gusset_{sx}_{ai}', (px + cos(ang) * 0.28, sin(ang) * 0.28, 0.45), (0.28, 0.04, 0.65),
                m_galv, root, rot=(0, 0, ang))

    # 立体空间三角桁架横梁（Z ∈ [4.78, 5.58]，Y ∈ [-0.36, +0.36]）
    z_lo, z_hi = 4.78, 5.58
    y_f, y_b = -0.34, 0.34
    for ch_name, y0, z0 in [('ChordFL', y_f, z_lo), ('ChordFU', y_f, z_hi), ('ChordBL', y_b, z_lo), ('ChordBU', y_b, z_hi)]:
        tube_between(scene, ch_name, (-span_x, y0, z0), (span_x, y0, z0), 0.062, m_galv, root, segs=10)

    n_bays = 10
    xs = [-span_x + i * (2 * span_x / n_bays) for i in range(n_bays + 1)]
    for i in range(n_bays):
        x0, x1 = xs[i], xs[i + 1]
        # 竖腹杆与斜腹杆（前后双面）
        for yf in (y_f, y_b):
            tube_between(scene, f'Vert_{i}_{yf:.1f}', (x0, yf, z_lo), (x0, yf, z_hi), 0.032, m_galv, root, segs=6)
            if i % 2 == 0:
                tube_between(scene, f'Diag_{i}_{yf:.1f}', (x0, yf, z_lo), (x1, yf, z_hi), 0.028, m_galv, root, segs=6)
            else:
                tube_between(scene, f'Diag_{i}_{yf:.1f}', (x0, yf, z_hi), (x1, yf, z_lo), 0.028, m_galv, root, segs=6)
        # 顶底横向联系杆
        tube_between(scene, f'CrossT_{i}', (x0, y_f, z_hi), (x0, y_b, z_hi), 0.028, m_galv, root, segs=6)
        tube_between(scene, f'CrossB_{i}', (x0, y_f, z_lo), (x0, y_b, z_lo), 0.028, m_galv, root, segs=6)

    # 中央无字蓝底白边交通提示牌（带独立 Sign 挂点供运行时 Canvas 贴字）
    box(scene, 'SignBackPlate', (0.0, y_f - 0.09, 5.18), (3.10, 0.06, 0.96), m_sign_border, root, bevel=0.02)
    sign_emp = link(scene, 'Sign', pos=(0.0, y_f - 0.128, 5.18), parent=root)
    make_uv_plane(scene, 'SignFace', (0.0, y_f - 0.128, 5.18), 2.96, 0.84, m_sign_blue, sign_emp)

    # 3 组枪机监控摄像头 + 方形 LED 补光闪光灯（均朝向 -Y 迎车抓拍）
    def add_camera_pair(tag, cx, cy, cz):
        # 枪机支架 + 白色外壳 + 黑色遮阳檐与镜头
        cyl(scene, f'CamPost_{tag}', (cx - 0.36, cy, cz + 0.16), 0.04, 0.04, 0.32, m_galv, root, segs=8)
        box(scene, f'CamBody_{tag}', (cx - 0.36, cy - 0.04, cz + 0.38), (0.24, 0.48, 0.20), m_cam_white, root, bevel=0.03, rot=(radians(-12), 0, 0))
        box(scene, f'CamHood_{tag}', (cx - 0.36, cy - 0.26, cz + 0.44), (0.27, 0.16, 0.04), m_cam_white, root, rot=(radians(-12), 0, 0))
        cyl(scene, f'CamLens_{tag}', (cx - 0.36, cy - 0.28, cz + 0.33), 0.068, 0.068, 0.05, m_lens, root, segs=12, rot=(radians(78), 0, 0))
        # 右侧补光灯（黑框 + LED 阵面）
        cyl(scene, f'FlashPost_{tag}', (cx + 0.32, cy, cz + 0.14), 0.032, 0.032, 0.28, m_galv, root, segs=8)
        box(scene, f'FlashBox_{tag}', (cx + 0.32, cy - 0.02, cz + 0.36), (0.34, 0.12, 0.36), m_dark, root, bevel=0.015, rot=(radians(-10), 0, 0))
        box(scene, f'FlashLed_{tag}', (cx + 0.32, cy - 0.085, cz + 0.35), (0.28, 0.02, 0.30), m_led_arr, root, rot=(radians(-10), 0, 0))

    for idx, cx in enumerate((-2.85, -0.55, 2.05)):
        add_camera_pair(f'Main_{idx}', cx, y_f + 0.06, z_hi)

    # 右侧附杆高挑摄像头（照参考图右侧标志性高杆电子眼！）
    rx = span_x + 0.92
    tube_between(scene, 'SideArmTie', (span_x, 0.0, 2.85), (rx, 0.0, 2.85), 0.048, m_galv, root, segs=8)
    cyl(scene, 'SidePole', (rx, 0.0, 4.72), 0.068, 0.060, 3.85, m_galv, root, segs=10)
    tube_between(scene, 'SideTopArm', (rx, 0.0, 6.48), (rx - 1.30, 0.0, 6.48), 0.046, m_galv, root, segs=8)
    tube_between(scene, 'SideBrace', (rx, 0.0, 6.12), (rx - 0.45, 0.0, 6.48), 0.028, m_galv, root, segs=6)
    add_camera_pair('HighSide', rx - 0.85, 0.0, 6.50)

    return export_verify_render('gz-prop-camera-gantry', 'camera-gantry', root, (6.8, -11.5, 2.4), (0.2, 0.0, 3.2), lens=40)


# ===========================================================================
# 2. gz-prop-taxi-bay-shelter（网约车规范港湾候车亭与电子上车牌）
# ===========================================================================
def build_taxi_bay_shelter():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_frame = mat('ShelterCharcoalMetal', '30343A', metallic=0.68, roughness=0.34)
    m_bench = mat('BenchBrushedSteel', 'BFC5CC', metallic=0.88, roughness=0.22)
    m_glass = mat('ShelterFrostedGlass', 'B6C5C4', metallic=0.06, roughness=0.24, alpha=0.45)
    m_kiosk_green = mat('TaxiBayGreenScreen', '14B87A', metallic=0.05, roughness=0.24, glow=0.85)
    m_dark_trim = mat('KioskScreenBorder', '1B1F24', metallic=0.2, roughness=0.42)

    root = link(scene, 'TaxiBayShelter')

    # 左右主立柱 + 中间座椅支腿（宽 3.60m，深 1.65m，高 2.58m，面向 -Y 候车）
    for sx in (-1, 1):
        px = sx * 1.62
        box(scene, f'PostBase_{sx}', (px, 0.32, 0.02), (0.34, 0.42, 0.04), m_frame, root)
        box(scene, f'MainPost_{sx}', (px, 0.32, 1.24), (0.20, 0.24, 2.44), m_frame, root, bevel=0.015)

    # 悬挑深炭灰圆角顶棚框 + 3 格半透磨砂采光顶玻璃
    box(scene, 'RoofFrontFascia', (0.0, -0.82, 2.50), (4.20, 0.14, 0.16), m_frame, root, bevel=0.02)
    box(scene, 'RoofBackFascia', (0.0, 0.72, 2.50), (4.20, 0.14, 0.16), m_frame, root, bevel=0.02)
    for sx in (-1, 1):
        box(scene, f'RoofSideFascia_{sx}', (sx * 2.04, -0.05, 2.50), (0.12, 1.66, 0.16), m_frame, root, bevel=0.02)
    for rx in (-0.68, 0.68):
        box(scene, f'RoofRib_{rx:.1f}', (rx, -0.05, 2.48), (0.06, 1.48, 0.08), m_frame, root)
    box(scene, 'RoofGlass', (0.0, -0.05, 2.51), (3.98, 1.46, 0.025), m_glass, root)

    # 后背三跨玻璃风挡 + 上下横梁
    box(scene, 'BackTopBeam', (0.0, 0.32, 2.28), (3.10, 0.09, 0.08), m_frame, root)
    box(scene, 'BackBotBeam', (0.0, 0.32, 0.56), (3.10, 0.09, 0.08), m_frame, root)
    for mx in (-0.52, 0.52):
        box(scene, f'BackMullion_{mx:.1f}', (mx, 0.32, 1.42), (0.05, 0.06, 1.72), m_frame, root)
    box(scene, 'BackGlassPanel', (0.0, 0.32, 1.42), (3.06, 0.018, 1.68), m_glass, root)

    # 拉丝不锈钢候车长椅 + 中腿 + 两侧优雅圆角扶手
    box(scene, 'BenchMidLeg', (0.0, 0.04, 0.24), (0.20, 0.32, 0.48), m_frame, root, bevel=0.01)
    box(scene, 'BenchSupport', (0.0, 0.04, 0.46), (3.12, 0.36, 0.06), m_frame, root)
    box(scene, 'BenchSeat', (0.0, -0.02, 0.52), (3.08, 0.44, 0.055), m_bench, root, bevel=0.02)
    box(scene, 'BenchBack', (0.0, 0.22, 0.72), (3.08, 0.045, 0.34), m_bench, root, bevel=0.016, rot=(radians(-10), 0, 0))
    for sx in (-1, 1):
        ax = sx * 1.50
        box(scene, f'ArmRestTop_{sx}', (ax, 0.00, 0.70), (0.045, 0.42, 0.038), m_frame, root, bevel=0.01)
        box(scene, f'ArmRestFront_{sx}', (ax, -0.19, 0.60), (0.045, 0.04, 0.20), m_frame, root, bevel=0.008)

    # 右侧独立网约车电子上车立牌（翠绿发光无字屏，挂 Sign 锚点供动态文字）
    kx = 2.28
    box(scene, 'KioskBase', (kx, 0.22, 0.03), (0.64, 0.34, 0.06), m_frame, root, bevel=0.01)
    box(scene, 'KioskBody', (kx, 0.22, 1.15), (0.58, 0.20, 2.20), m_frame, root, bevel=0.035)
    box(scene, 'KioskBezel', (kx, 0.115, 1.50), (0.48, 0.02, 1.38), m_dark_trim, root, bevel=0.015)
    sign_emp = link(scene, 'Sign', pos=(kx, 0.102, 1.50), parent=root)
    make_uv_plane(scene, 'SignFace', (kx, 0.102, 1.50), 0.43, 1.30, m_kiosk_green, sign_emp)

    return export_verify_render('gz-prop-taxi-bay-shelter', 'taxi-bay-shelter', root, (3.6, -5.8, 1.2), (0.2, 0.0, 1.25), lens=44)


# ===========================================================================
# 3. gz-prop-traffic-signal（广州双排悬臂式交通信号灯杆）
# ===========================================================================
def build_traffic_signal():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_pole = mat('SignalWhitePole', 'E4E7EA', metallic=0.18, roughness=0.38)
    m_housing = mat('SignalHousingBlack', '1F2227', metallic=0.12, roughness=0.45)
    m_red = mat('SignalRed', 'F02424', roughness=0.18, glow=3.2)
    m_amber = mat('SignalAmber', 'F5A814', roughness=0.18, glow=2.8)
    m_green = mat('SignalGreen', '18D65A', roughness=0.18, glow=3.0)
    m_count = mat('CountdownDarkScreen', '14171C', roughness=0.22)
    m_box_gray = mat('ControlBoxSilver', 'CFD3D8', metallic=0.35, roughness=0.42)

    root = link(scene, 'TrafficSignal')

    # 白色圆锥主立柱（高 6.10m，带法兰底板与 4 片筋板 + 顶圆球装饰帽）
    box(scene, 'PoleBasePlate', (0.0, 0.0, 0.03), (0.68, 0.68, 0.06), m_pole, root, bevel=0.008)
    cyl(scene, 'MainPole', (0.0, 0.0, 3.05), 0.145, 0.105, 6.02, m_pole, root, segs=16)
    bm_cap = bmesh.new()
    bmesh.ops.create_uvsphere(bm_cap, u_segments=14, v_segments=10, radius=0.12)
    finish_bm(scene, 'PoleTopCap', bm_cap, m_pole, root, pos=(0.0, 0.0, 6.12), smooth=True)
    for ai in range(4):
        ang = ai * pi * 0.5
        box(scene, f'PoleFin_{ai}', (cos(ang) * 0.20, sin(ang) * 0.20, 0.24), (0.22, 0.04, 0.40), m_pole, root, rot=(0, 0, ang))

    # 水平悬臂（向 -X 伸出 4.45m，带法兰箍与斜加劲肋）
    arm_z = 5.65
    cyl(scene, 'ArmCollar', (0.0, 0.0, arm_z), 0.135, 0.135, 0.36, m_pole, root, segs=14)
    cyl(scene, 'CantileverArm', (-2.22, 0.0, arm_z), 0.095, 0.065, 4.45, m_pole, root, segs=12, rot=(0, -pi * 0.5, 0))
    box(scene, 'ArmGusset', (-0.30, 0.0, arm_z - 0.18), (0.48, 0.05, 0.26), m_pole, root, rot=(0, radians(-28), 0))

    # 悬臂端横排红/黄/绿三灯箱（朝向 -Y 迎车，每灯带独立深遮阳帽檐）
    box(scene, 'MainLightHousing', (-3.85, -0.14, arm_z), (1.42, 0.24, 0.48), m_housing, root, bevel=0.025)
    for lx, lname, lmat in [(-4.28, 'Red', m_red), (-3.85, 'Amber', m_amber), (-3.42, 'Green', m_green)]:
        cyl(scene, f'Lens_{lname}', (lx, -0.265, arm_z), 0.165, 0.165, 0.04, lmat, root, segs=16, rot=(pi * 0.5, 0, 0))
        # 半圆遮阳帽檐
        bm_v = bmesh.new()
        segs_v = 12
        for k in range(segs_v):
            a0 = pi * (k / segs_v)
            a1 = pi * ((k + 1) / segs_v)
            r = 0.182
            v0 = bm_v.verts.new((cos(a0) * r, 0.0, sin(a0) * r))
            v1 = bm_v.verts.new((cos(a1) * r, 0.0, sin(a1) * r))
            v2 = bm_v.verts.new((cos(a1) * r, -0.22 - 0.05 * sin(a1), sin(a1) * r))
            v3 = bm_v.verts.new((cos(a0) * r, -0.22 - 0.05 * sin(a0), sin(a0) * r))
            bm_v.faces.new((v0, v1, v2, v3))
        bmesh.ops.solidify(bm_v, geom=list(bm_v.faces), thickness=0.015)
        finish_bm(scene, f'Visor_{lname}', bm_v, m_housing, root, pos=(lx, -0.25, arm_z), smooth=True)

    # 悬臂中段黑色 LED 倒计时屏箱（带独立 CountdownFace 挂点）
    box(scene, 'CountdownHousing', (-2.15, -0.14, arm_z + 0.02), (1.02, 0.20, 0.68), m_housing, root, bevel=0.02)
    box(scene, 'CountdownHood', (-2.15, -0.28, arm_z + 0.35), (1.04, 0.18, 0.035), m_housing, root)
    cd_emp = link(scene, 'Countdown', pos=(-2.15, -0.246, arm_z + 0.02), parent=root)
    make_uv_plane(scene, 'CountdownFace', (-2.15, -0.246, arm_z + 0.02), 0.90, 0.56, m_count, cd_emp)

    # 立柱中段行人信号灯（上红下灰人像位）+ 底部银灰电控箱
    box(scene, 'PedSignalHousing', (-0.18, -0.14, 3.05), (0.36, 0.22, 0.72), m_housing, root, bevel=0.02)
    cyl(scene, 'PedRedLens', (-0.18, -0.255, 3.22), 0.115, 0.115, 0.035, m_red, root, segs=14, rot=(pi * 0.5, 0, 0))
    cyl(scene, 'PedGreenLens', (-0.18, -0.255, 2.88), 0.115, 0.115, 0.035, m_count, root, segs=14, rot=(pi * 0.5, 0, 0))
    box(scene, 'ControlBox', (-0.22, -0.02, 1.55), (0.38, 0.28, 0.68), m_box_gray, root, bevel=0.015)

    return export_verify_render('gz-prop-traffic-signal', 'traffic-signal', root, (4.2, -9.8, 1.4), (-1.8, 0.0, 3.1), lens=42)


if __name__ == '__main__':
    build_camera_gantry()
    build_taxi_bay_shelter()
    build_traffic_signal()
