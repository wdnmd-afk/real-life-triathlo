'''在 Blender 后台照参考图批量生成第三批 4 项广州道路景观与街道设施 GLB：
1. gz-prop-ev-supercharger （新能源网约车快充站：双台白绿直流超充桩 + 液冷充电枪线 + 黄黑防撞护栏 + 遮阳雨棚）
2. gz-prop-bus-stop        （广州现代公交候车亭：香槟灰弧顶 + 空白广告灯箱 Sign + 5 连镂空座椅 + 四色分类垃圾箱）
3. gz-prop-road-furniture  （道路隔离护栏 + 双臂弧形 LED 路灯 + 花岗岩防撞石球 + 三角梅街边花箱，同时输出总览包与 4 份零原点独立 GLB）
4. gz-street-props         （带支架空调外机 + 红白注水施工水马 + 橙白反光雪糕筒 + 骑楼拱券廊柱，同时输出总览包与 4 份零原点独立 GLB）

统一遵循 docs/blender-agent-guide.md：米制、正面 -Y、精准接地 Z = 0。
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
    # 当父级是套件内部局部子组（名字以 Prop 开头）时，pos 本身即为子组局部坐标
    if parent and parent.name.startswith('Prop'):
        ob.location = Vector(pos)
    else:
        ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.2
        bpy.context.view_layer.update()
    return ob


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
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
        b = min(bevel, min(size) * 0.36)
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


def tube_chain(scene, name, pts, radius, material, parent, segs=10):
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(pts):
        pv = Vector(p)
        if i == 0:
            t = (Vector(pts[1]) - pv).normalized()
        elif i == len(pts) - 1:
            t = (pv - Vector(pts[-2])).normalized()
        else:
            t = ((pv - Vector(pts[i - 1])).normalized() + (Vector(pts[i + 1]) - pv).normalized()).normalized()
        rm = t.to_track_quat('Z', 'Y').to_matrix()
        rings.append([bm.verts.new(pv + rm @ Vector((cos(k / segs * tau) * radius, sin(k / segs * tau) * radius, 0))) for k in range(segs)])
    for i in range(len(rings) - 1):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return finish_bm(scene, name, bm, material, parent, smooth=True)


def make_uv_plane(scene, name, pos, w, h, material, parent):
    verts = [(-w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, h * 0.5), (-w * 0.5, 0.0, h * 0.5)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], [(0, 1, 2, 3)])
    data.materials.append(material)
    uv = data.uv_layers.new(name='UVMap')
    for li, c in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv.data[li].uv = c
    data.update()
    return link(scene, name, data, pos, parent)


def select(objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def join_children(parent_node):
    pieces = [o for o in parent_node.children if o.type == 'MESH']
    if len(pieces) >= 2:
        for o in pieces:
            o.data.transform(o.matrix_basis)
            o.matrix_basis = Matrix.Identity(4)
        select(pieces)
        bpy.context.view_layer.update()
        bpy.ops.object.join()
        bpy.context.object.name = f'{parent_node.name}_Mesh'
    elif len(pieces) == 1:
        pieces[0].name = f'{parent_node.name}_Mesh'


def export_verify_render(asset_id, file_stem, root, join_roots, cam_dir, cam_aim, lens=44, extra_exports=None):
    """
    extra_exports: 可选 [(node, sub_filename), ...]，将套件中的子构件先临时归零再导出独立 GLB！
    """
    out, ver_str = next_version_dir(asset_id)
    scene = bpy.context.scene

    bpy.context.view_layer.update()
    all_m = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in all_m for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{file_stem}.blend'))

    for jr in join_roots:
        join_children(jr)

    # 先导出总包 GLB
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

    # 如有套件独立子件，逐一临时平移到 (0, 0, 0) 导出零原点单件 GLB
    sub_reports = {}
    if extra_exports:
        for sub_node, sub_stem in extra_exports:
            saved_loc = sub_node.location.copy()
            saved_parent = sub_node.parent
            sub_node.parent = None
            sub_node.location = Vector((0.0, 0.0, 0.0))
            bpy.context.view_layer.update()
            sub_glb = out / f'{sub_stem}.glb'
            select([sub_node, *sub_node.children_recursive])
            bpy.ops.export_scene.gltf(
                filepath=str(sub_glb),
                export_format='GLB',
                use_selection=True,
                export_yup=True,
                export_animations=False,
                export_apply=True,
            )
            sub_m = [o for o in [sub_node, *sub_node.children_recursive] if o.type == 'MESH']
            spts = [o.matrix_world @ v.co for o in sub_m for v in o.data.vertices]
            slo = [min(p[i] for p in spts) for i in range(3)]
            shi = [max(p[i] for p in spts) for i in range(3)]
            sub_reports[sub_stem] = {
                'glb': f'{sub_stem}.glb',
                'bytes': sub_glb.stat().st_size,
                'triangles': sum(len(o.data.loop_triangles) for o in sub_m),
                'dimensions_m': [round(shi[0] - slo[0], 2), round(shi[2] - slo[2], 2), round(shi[1] - slo[1], 2)],
            }
            sub_node.parent = saved_parent
            sub_node.location = saved_loc
            bpy.context.view_layer.update()

    # 重导入总包 GLB 自检并渲染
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
        'sub_assets': sub_reports,
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'BUILT {asset_id} {ver_str}:', json.dumps(report), flush=True)

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.72, 0.74, 0.76, 1.0)
    bg.inputs['Strength'].default_value = 0.80
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = 'PNG'

    floor_m = bpy.data.meshes.new('Backdrop')
    floor_m.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    floor_m.materials.append(mat('Backdrop', 'D2D4D7', 0.0, 0.88))
    fob = bpy.data.objects.new('Backdrop', floor_m)
    scene.collection.objects.link(fob)
    fob.is_shadow_catcher = True

    aim = Vector(cam_aim)
    dist = Vector(cam_dir).length
    for name, pos, energy, size in [
        ('Key', aim + Vector((dist * 0.7, -dist * 0.8, dist * 0.85)), dist * dist * 8.0, dist * 0.45),
        ('Fill', aim + Vector((-dist * 0.8, -dist * 0.5, dist * 0.55)), dist * dist * 4.0, dist * 0.5),
    ]:
        lp = bpy.data.lights.new(name, 'AREA')
        lp.energy, lp.size = energy, size
        ob = bpy.data.objects.new(name, lp)
        scene.collection.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (aim - ob.location).to_track_quat('-Z', 'Y').to_euler()

    cam_d = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cam_d)
    scene.collection.objects.link(cam)
    cam.location = aim + Vector(cam_dir)
    cam.rotation_euler = (-Vector(cam_dir)).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)


# ===========================================================================
# 1. gz-prop-ev-supercharger（新能源网约车快充站：双台白绿直流超充桩 + 雨棚）
# ===========================================================================
def build_ev_supercharger():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_white = mat('ChargerWhite', 'ECEFED', metallic=0.10, roughness=0.32)
    m_green = mat('ChargerEmeraldGreen', '1D9B59', metallic=0.12, roughness=0.34)
    m_screen = mat('ChargerScreenDark', '181C22', metallic=0.15, roughness=0.14)
    m_cable = mat('ChargerCableBlack', '1B1E23', roughness=0.58)
    m_yellow = mat('BollardYellow', 'F0B818', roughness=0.38)
    m_steel = mat('CanopySteelWhite', 'D8DCE0', metallic=0.45, roughness=0.36)
    m_conc = mat('ConcretePad', '9E9F9E', roughness=0.84)

    root = link(scene, 'EvSuperchargerStation')

    # 混凝土防撞地台（宽 4.2m × 深 1.9m）
    box(scene, 'ConcreteBase', (0.0, 0.0, 0.06), (4.30, 1.95, 0.12), m_conc, root)

    # 雨棚左右双钢柱 + 斜撑 + 翠绿包边斜顶棚
    for sx in (-1, 1):
        px = sx * 1.90
        box(scene, f'Post_{sx}', (px, 0.25, 1.56), (0.14, 0.14, 3.00), m_steel, root, bevel=0.01)
        tube_chain(scene, f'BraceF_{sx}', [(px, 0.25, 2.38), (px, -0.58, 2.98)], 0.032, m_steel, root, segs=6)
        tube_chain(scene, f'BraceB_{sx}', [(px, 0.25, 2.45), (px, 0.85, 2.86)], 0.032, m_steel, root, segs=6)
    # 顶棚（轻微前高后低排水坡）
    box(scene, 'CanopyRoofGreen', (0.0, 0.05, 3.02), (4.65, 2.40, 0.18), m_green, root, bevel=0.02, rot=(radians(-6), 0, 0))
    box(scene, 'CanopyUnderWhite', (0.0, 0.05, 2.94), (4.42, 2.20, 0.06), m_steel, root, rot=(radians(-6), 0, 0))

    # 两台并排白绿直流超充桩 + 黑色触屏 + 液冷充电枪与弧线 + 前黄黑 U 型防撞护栏
    for idx, cx in enumerate((-0.88, 0.88)):
        box(scene, f'Plinth_{idx}', (cx, 0.08, 0.20), (0.96, 0.72, 0.18), m_conc, root)
        box(scene, f'BodyWhite_{idx}', (cx, 0.08, 1.15), (0.64, 0.56, 1.72), m_white, root, bevel=0.03)
        box(scene, f'SideGreen_{idx}', (cx, 0.10, 1.16), (0.72, 0.44, 1.76), m_green, root, bevel=0.03)
        box(scene, f'Screen_{idx}', (cx, -0.205, 1.38), (0.42, 0.04, 0.62), m_screen, root, bevel=0.015)
        # 充电枪枪座与黑色弧形粗线缆（右侧悬挂）
        box(scene, f'GunHolster_{idx}', (cx + 0.37, 0.04, 1.24), (0.07, 0.14, 0.24), m_steel, root, bevel=0.01)
        box(scene, f'GunHandle_{idx}', (cx + 0.43, -0.02, 1.30), (0.06, 0.16, 0.22), m_cable, root, bevel=0.01, rot=(radians(-25), 0, 0))
        tube_chain(scene, f'Cable_{idx}', [
            (cx + 0.43, -0.04, 1.18),
            (cx + 0.54, 0.02, 0.72),
            (cx + 0.46, 0.10, 0.42),
            (cx + 0.36, 0.14, 0.62),
        ], 0.024, m_cable, root, segs=8)

        # 前方 U 型黄黑防撞护栏
        tube_chain(scene, f'GuardRail_{idx}', [
            (cx - 0.56, -0.58, 0.12),
            (cx - 0.56, -0.58, 0.62),
            (cx - 0.46, -0.58, 0.70),
            (cx + 0.46, -0.58, 0.70),
            (cx + 0.56, -0.58, 0.62),
            (cx + 0.56, -0.58, 0.12),
        ], 0.036, m_yellow, root, segs=10)
        for bx in (-0.28, 0.0, 0.28):
            cyl(scene, f'Band_{idx}_{bx:.2f}', (cx + bx, -0.58, 0.70), 0.039, 0.039, 0.14, m_cable, root, segs=10, rot=(0, pi * 0.5, 0))

    export_verify_render('gz-prop-ev-supercharger', 'ev-charger', root, [root], (4.2, -5.6, 1.6), (0.0, 0.0, 1.45), lens=44)


# ===========================================================================
# 2. gz-prop-bus-stop（广州现代公交候车亭 + 四色分类垃圾箱）
# ===========================================================================
def build_bus_stop():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_champ = mat('BusStopChampagne', 'ADA394', metallic=0.65, roughness=0.30)
    m_dark = mat('BusStopDarkFrame', '24272D', metallic=0.35, roughness=0.42)
    m_glass = mat('BusStopRoofGlass', 'C4CBD0', metallic=0.08, roughness=0.22, alpha=0.46)
    m_ad = mat('BusStopBlankLightbox', 'E6E9ED', roughness=0.28, glow=0.45)
    m_bin_b = mat('BinBlue', '1B6EC2', roughness=0.36)
    m_bin_g = mat('BinGreen', '228B4E', roughness=0.36)
    m_bin_r = mat('BinRed', 'C9302C', roughness=0.36)
    m_bin_gy = mat('BinGray', '6A6E74', roughness=0.40)

    root = link(scene, 'GzBusStop')

    # 左右香槟灰大立柱 + 优雅弧形悬挑雨棚（宽 5.2m × 高 2.75m）
    for sx in (-1, 1):
        px = sx * 2.15
        box(scene, f'Base_{sx}', (px, 0.28, 0.02), (0.36, 0.40, 0.04), m_champ, root)
        box(scene, f'Col_{sx}', (px, 0.28, 1.32), (0.18, 0.22, 2.58), m_champ, root, bevel=0.025)
        # 优雅斜向弧形承托臂
        box(scene, f'Arm_{sx}', (px, -0.32, 2.58), (0.14, 1.56, 0.14), m_champ, root, bevel=0.025, rot=(radians(-5), 0, 0))
    box(scene, 'RoofFront', (0.0, -1.06, 2.66), (5.05, 0.14, 0.14), m_champ, root, bevel=0.025)
    box(scene, 'RoofBack', (0.0, 0.56, 2.52), (5.05, 0.14, 0.14), m_champ, root, bevel=0.025)
    box(scene, 'RoofGlass', (0.0, -0.25, 2.60), (4.85, 1.52, 0.03), m_glass, root, rot=(radians(-5), 0, 0))

    # 背面超大无字空白广告灯箱橱窗（Sign 挂点供动态贴线路图/广告）
    box(scene, 'LightboxFrame', (0.0, 0.28, 1.62), (3.92, 0.18, 1.34), m_dark, root, bevel=0.02)
    sign_emp = link(scene, 'Sign', pos=(0.0, 0.182, 1.62), parent=root)
    make_uv_plane(scene, 'SignFace', (0.0, 0.182, 1.62), 3.68, 1.12, m_ad, sign_emp)

    # 五连座深炭灰金属弧形座椅
    for lx in (-1.30, 1.30):
        box(scene, f'SeatLeg_{lx:.1f}', (lx, -0.04, 0.22), (0.08, 0.10, 0.44), m_dark, root)
        box(scene, f'SeatFoot_{lx:.1f}', (lx, -0.04, 0.02), (0.20, 0.28, 0.04), m_dark, root)
    box(scene, 'SeatBeam', (0.0, -0.04, 0.42), (3.10, 0.10, 0.07), m_dark, root)
    for si in range(5):
        sx_p = -1.24 + si * 0.62
        box(scene, f'SeatPan_{si}', (sx_p, -0.10, 0.47), (0.54, 0.42, 0.04), m_dark, root, bevel=0.015)
        box(scene, f'SeatBack_{si}', (sx_p, 0.10, 0.68), (0.54, 0.04, 0.38), m_dark, root, bevel=0.015, rot=(radians(-12), 0, 0))

    # 右侧标志性四色分类垃圾箱（蓝可回收/绿厨余/红有害/灰其他）
    bx0 = 2.98
    box(scene, 'TrashOuter', (bx0, 0.18, 0.56), (1.36, 0.44, 1.12), m_champ, root, bevel=0.03)
    for bi, m_bin in enumerate([m_bin_b, m_bin_g, m_bin_r, m_bin_gy]):
        bpx = bx0 - 0.48 + bi * 0.32
        box(scene, f'BinDoor_{bi}', (bpx, -0.045, 0.42), (0.28, 0.03, 0.70), m_bin, root, bevel=0.008)
        box(scene, f'BinSlot_{bi}', (bpx, -0.042, 0.90), (0.24, 0.04, 0.18), m_dark, root)

    export_verify_render('gz-prop-bus-stop', 'bus-stop', root, [root], (4.4, -7.2, 1.4), (0.3, 0.0, 1.35), lens=44)


# ===========================================================================
# 3. gz-prop-road-furniture（隔离护栏 + 双臂 LED 路灯 + 石球 + 三角梅花箱）
# ===========================================================================
def build_road_furniture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_white = mat('FenceWhite', 'EAECEF', metallic=0.20, roughness=0.36)
    m_base = mat('FenceBaseDark', '34383E', roughness=0.72)
    m_amber = mat('ReflectorAmber', 'F0A614', roughness=0.22, glow=0.8)
    m_pole = mat('LampPoleSilver', 'B4BAC2', metallic=0.76, roughness=0.28)
    m_pole_dark = mat('LampBaseDark', '40454C', metallic=0.45, roughness=0.45)
    m_led = mat('LampHeadLED', 'FFF5DF', roughness=0.18, glow=2.4)
    m_granite = mat('GraniteStone', 'B5B3AE', roughness=0.72)
    m_planter = mat('PlanterSandstone', 'CEC4B4', roughness=0.78)
    m_foliage = mat('ShrubGreen', '2D5A2C', roughness=0.86)
    m_boug = mat('BougainvilleaMagenta', 'B8235C', roughness=0.78)

    root = link(scene, 'RoadFurnitureKit')

    # --- 子件 A：3m 银白京式道路隔离护栏（带反光条与黑橡胶底座） ---
    n_fence = link(scene, 'PropFence', pos=(-2.10, 0.0, 0.0), parent=root)
    for sx in (-1.45, 1.45):
        box(scene, f'FBase_{sx}', (sx, 0.0, 0.06), (0.28, 0.38, 0.12), m_base, n_fence, bevel=0.02)
        box(scene, f'FPost_{sx}', (sx, 0.0, 0.56), (0.09, 0.09, 1.02), m_white, n_fence, bevel=0.015)
        box(scene, f'FRefl_{sx}', (sx, -0.048, 0.72), (0.06, 0.012, 0.24), m_amber, n_fence)
    box(scene, 'FRailTop', (0.0, 0.0, 0.94), (2.90, 0.045, 0.045), m_white, n_fence, bevel=0.01)
    box(scene, 'FRailBot', (0.0, 0.0, 0.24), (2.90, 0.045, 0.045), m_white, n_fence, bevel=0.01)
    for bi in range(13):
        bx = -1.20 + bi * 0.20
        cyl(scene, f'FBar_{bi}', (bx, 0.0, 0.59), 0.014, 0.014, 0.68, m_white, n_fence, segs=6)

    # --- 子件 B：现代双臂弧形 LED 城市路灯（高 6.8m） ---
    n_lamp = link(scene, 'PropStreetLamp', pos=(0.25, 0.0, 0.0), parent=root)
    cyl(scene, 'LBaseFlange', (0.0, 0.0, 0.05), 0.22, 0.22, 0.10, m_pole_dark, n_lamp, segs=14)
    cyl(scene, 'LBaseCol', (0.0, 0.0, 0.75), 0.135, 0.115, 1.40, m_pole_dark, n_lamp, segs=12)
    cyl(scene, 'LPoleMain', (0.0, 0.0, 3.85), 0.10, 0.072, 4.90, m_pole, n_lamp, segs=12)
    for sx in (-1, 1):
        tube_chain(scene, f'LArm_{sx}', [
            (0.0, 0.0, 5.85),
            (sx * 0.25, 0.0, 6.28),
            (sx * 0.78, 0.0, 6.56),
            (sx * 1.45, 0.0, 6.72),
        ], 0.040, m_pole, n_lamp, segs=10)
        box(scene, f'LHead_{sx}', (sx * 1.66, 0.0, 6.74), (0.58, 0.24, 0.09), m_pole_dark, n_lamp, bevel=0.03, rot=(0, radians(-sx * 8), 0))
        box(scene, f'LLed_{sx}', (sx * 1.66, 0.0, 6.69), (0.44, 0.18, 0.02), m_led, n_lamp, rot=(0, radians(-sx * 8), 0))

    # --- 子件 C：花岗岩防撞圆石球（直径 0.56m） ---
    n_bol = link(scene, 'PropBollard', pos=(1.25, 0.0, 0.0), parent=root)
    cyl(scene, 'BolBase1', (0.0, 0.0, 0.05), 0.26, 0.26, 0.10, m_granite, n_bol, segs=18)
    cyl(scene, 'BolBase2', (0.0, 0.0, 0.12), 0.20, 0.18, 0.06, m_granite, n_bol, segs=18)
    bm_sp = bmesh.new()
    bmesh.ops.create_uvsphere(bm_sp, u_segments=18, v_segments=12, radius=0.27)
    finish_bm(scene, 'BolSphere', bm_sp, m_granite, n_bol, pos=(0.0, 0.0, 0.40), smooth=True)

    # --- 子件 D：浅米石材方形街边花箱（带绿植与三角梅红花簇） ---
    n_planter = link(scene, 'PropPlanter', pos=(2.75, 0.0, 0.0), parent=root)
    box(scene, 'PlanterBody', (0.0, 0.0, 0.34), (1.42, 0.68, 0.68), m_planter, n_planter, bevel=0.02)
    box(scene, 'PlanterRim', (0.0, 0.0, 0.68), (1.48, 0.74, 0.08), m_planter, n_planter, bevel=0.015)
    for si, (fx, fy, fr, fm) in enumerate([
        (-0.36, 0.0, 0.32, m_foliage), (0.0, 0.02, 0.34, m_foliage), (0.36, -0.02, 0.32, m_foliage),
        (0.28, -0.08, 0.24, m_boug), (0.48, 0.06, 0.22, m_boug), (0.14, 0.08, 0.20, m_boug),
    ]):
        bm_f = bmesh.new()
        bmesh.ops.create_icosphere(bm_f, subdivisions=2, radius=fr)
        for v in bm_f.verts:
            v.co.z *= 0.78
        finish_bm(scene, f'Bush_{si}', bm_f, fm, n_planter, pos=(fx, fy, 0.84), smooth=True)

    export_verify_render(
        'gz-prop-road-furniture', 'road-furniture', root,
        [n_fence, n_lamp, n_bol, n_planter],
        (3.4, -10.2, 2.4), (0.3, 0.0, 2.8), lens=38,
        extra_exports=[
            (n_fence, 'road-fence'),
            (n_lamp, 'street-lamp'),
            (n_bol, 'stone-bollard'),
            (n_planter, 'flower-planter'),
        ],
    )


# ===========================================================================
# 4. gz-street-props（空调外机 + 红白水马 + 交通雪糕筒 + 骑楼拱券廊柱）
# ===========================================================================
def build_street_props():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_ac = mat('AcUnitOffWhite', 'DDD8CC', roughness=0.58)
    m_ac_dark = mat('AcFanDark', '24282E', roughness=0.65)
    m_steel = mat('AcBracketSteel', '8C9096', metallic=0.68, roughness=0.45)
    m_red = mat('BarrierRed', 'D93326', roughness=0.38)
    m_white = mat('ReflectWhite', 'EAECEE', roughness=0.34)
    m_orange = mat('ConeOrange', 'F05A1A', roughness=0.38)
    m_rubber = mat('ConeBaseBlack', '202226', roughness=0.76)
    m_qilou = mat('QilouPlaster', 'DFCFAF', roughness=0.72)

    root = link(scene, 'StreetPropsKit')

    # --- 子件 A：带铁支架空调室外机 ---
    n_ac = link(scene, 'PropAcUnit', pos=(-3.20, 0.0, 0.0), parent=root)
    for sx in (-0.36, 0.36):
        for sy in (-0.16, 0.16):
            box(scene, f'AcLeg_{sx}_{sy}', (sx, sy, 0.16), (0.04, 0.04, 0.32), m_steel, n_ac)
    box(scene, 'AcFrameTop', (0.0, 0.0, 0.32), (0.82, 0.38, 0.04), m_steel, n_ac)
    box(scene, 'AcBody', (0.0, 0.0, 0.64), (0.84, 0.34, 0.60), m_ac, n_ac, bevel=0.025)
    cyl(scene, 'AcFanRecess', (-0.11, -0.165, 0.64), 0.24, 0.24, 0.03, m_ac_dark, n_ac, segs=18, rot=(pi * 0.5, 0, 0))
    for gi in range(5):
        box(scene, f'AcGrill_{gi}', (-0.11, -0.182, 0.48 + gi * 0.08), (0.44, 0.012, 0.014), m_ac, n_ac)

    # --- 子件 B：红白注水施工水马（宽 1.50m × 高 0.90m） ---
    n_bar = link(scene, 'PropWaterBarrier', pos=(-1.25, 0.0, 0.0), parent=root)
    box(scene, 'BarBotWhite', (0.0, 0.0, 0.23), (1.48, 0.44, 0.46), m_white, n_bar, bevel=0.04)
    box(scene, 'BarTopRed', (0.0, 0.0, 0.66), (1.40, 0.26, 0.44), m_red, n_bar, bevel=0.04)
    box(scene, 'BarStripeWhite', (0.0, 0.0, 0.74), (1.42, 0.275, 0.12), m_white, n_bar, bevel=0.01)
    cyl(scene, 'BarCap', (-0.28, 0.0, 0.90), 0.06, 0.06, 0.05, m_red, n_bar, segs=10)

    # --- 子件 C：橙白反光交通雪糕筒（高 0.72m） ---
    n_cone = link(scene, 'PropTrafficCone', pos=(0.25, 0.0, 0.0), parent=root)
    box(scene, 'ConeBase', (0.0, 0.0, 0.025), (0.36, 0.36, 0.05), m_rubber, n_cone, bevel=0.012)
    cyl(scene, 'ConeBody', (0.0, 0.0, 0.38), 0.135, 0.032, 0.68, m_orange, n_cone, segs=16)
    cyl(scene, 'ConeBand1', (0.0, 0.0, 0.28), 0.116, 0.098, 0.11, m_white, n_cone, segs=16)
    cyl(scene, 'ConeBand2', (0.0, 0.0, 0.50), 0.084, 0.066, 0.12, m_white, n_cone, segs=16)

    # --- 子件 D：米黄色岭南老西关骑楼简化拱券廊柱模块（宽 3.6m × 深 2.6m × 高 3.8m） ---
    n_qilou = link(scene, 'PropQilouArch', pos=(2.90, 0.0, 0.0), parent=root)
    for sx in (-1.55, 1.55):
        for sy in (-1.10, 1.10):
            box(scene, f'QBase_{sx}_{sy}', (sx, sy, 0.30), (0.58, 0.58, 0.60), m_qilou, n_qilou, bevel=0.02)
            box(scene, f'QCol_{sx}_{sy}', (sx, sy, 1.48), (0.44, 0.44, 1.80), m_qilou, n_qilou, bevel=0.015)
            box(scene, f'QCap_{sx}_{sy}', (sx, sy, 2.44), (0.56, 0.56, 0.18), m_qilou, n_qilou, bevel=0.02)
    # 顶檐与女儿墙线脚 + 前后真半圆拱券
    box(scene, 'QEntab', (0.0, 0.0, 3.22), (3.80, 2.90, 0.56), m_qilou, n_qilou, bevel=0.03)
    box(scene, 'QCornice', (0.0, 0.0, 3.56), (3.96, 3.06, 0.16), m_qilou, n_qilou, bevel=0.02)
    box(scene, 'QParapet', (0.0, 0.0, 3.78), (3.76, 2.86, 0.32), m_qilou, n_qilou, bevel=0.02)
    # 连续平滑半圆拱券（零重叠黑三角！）
    for sy in (-1.10, 1.10):
        bm_arch = bmesh.new()
        r_in, r_out, half_d = 1.15, 1.48, 0.20
        segs_a = 14
        ring_f, ring_b = [], []
        for ai in range(segs_a + 1):
            a = pi * (1.0 - ai / segs_a)
            xi, zi = cos(a) * r_in, 2.38 + sin(a) * 0.62
            xo, zo = cos(a) * r_out, 2.38 + sin(a) * 0.78
            ring_f.append((bm_arch.verts.new((xi, sy - half_d, zi)), bm_arch.verts.new((xo, sy - half_d, zo))))
            ring_b.append((bm_arch.verts.new((xi, sy + half_d, zi)), bm_arch.verts.new((xo, sy + half_d, zo))))
        for ai in range(segs_a):
            # 前面、后面、内弧底面、外弧顶面
            bm_arch.faces.new((ring_f[ai][0], ring_f[ai + 1][0], ring_f[ai + 1][1], ring_f[ai][1]))
            bm_arch.faces.new((ring_b[ai][0], ring_b[ai][1], ring_b[ai + 1][1], ring_b[ai + 1][0]))
            bm_arch.faces.new((ring_f[ai][0], ring_b[ai][0], ring_b[ai + 1][0], ring_f[ai + 1][0]))
            bm_arch.faces.new((ring_f[ai][1], ring_f[ai + 1][1], ring_b[ai + 1][1], ring_b[ai][1]))
        finish_bm(scene, f'QArchSmooth_{sy}', bm_arch, m_qilou, n_qilou, smooth=False)

    export_verify_render(
        'gz-street-props', 'street-props', root,
        [n_ac, n_bar, n_cone, n_qilou],
        (3.8, -8.5, 2.4), (0.4, 0.0, 1.5), lens=44,
        extra_exports=[
            (n_ac, 'ac-unit'),
            (n_bar, 'water-barrier'),
            (n_cone, 'traffic-cone'),
            (n_qilou, 'qilou-arch'),
        ],
    )


if __name__ == '__main__':
    import sys
    targets = set(sys.argv[sys.argv.index('--') + 1:]) if '--' in sys.argv else None
    for k, fn in [
        ('ev', build_ev_supercharger),
        ('bus-stop', build_bus_stop),
        ('road', build_road_furniture),
        ('street', build_street_props),
    ]:
        if targets is None or k in targets:
            fn()
