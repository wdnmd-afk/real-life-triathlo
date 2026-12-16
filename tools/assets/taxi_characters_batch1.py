'''在 Blender 后台照参考图批量生成第一批 4 项网约车候客与事件人物 GLB（每款 ≤ 2,200 三角面）：
1. gz-pax-aunt-fang   （方姨：砖橘短袖衬衫+深灰七分裤+拎热豆浆帆布袋，带 Arm.L/R & Leg.L/R 摆动枢轴）
2. gz-pax-office-chen （陈先生：浅蓝短袖衬衫+黑西裤+黑双肩包+眼镜，带 Arm.L/R & Leg.L/R 摆动枢轴）
3. gz-npc-scammer     （碰瓷男子：深灰鸭舌帽+酒红拉链夹克+黑运动裤，带 Arm.L/R & Leg.L/R 摆动枢轴）
4. gz-npc-ebike-rider （穿行电瓶车骑手：淡雾蓝轻便电动车含前车篮 + 戴浅灰头盔墨蓝绿外套女骑手一体简模）

统一规范：正面朝 -Y（GLB 导出后 +Z）、最低点 Z = 0 接地、米制、单款 ≤ 2,200 三角面。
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


def mat(name, hex_c, metallic=0.0, roughness=0.65, glow=0.0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_c[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    m.diffuse_color = rgba
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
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


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=True):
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


def loft(scene, name, slices, material, parent, segs=10):
    """轻量放样管体（低面圆润轮廓，适合 ≤ 2,200 面的 NPC 简模人物）。"""
    bm = bmesh.new()
    rings = []
    for pos_xyz, rx, ry in slices:
        c = Vector(pos_xyz)
        ring = [bm.verts.new(c + Vector((cos(k / segs * tau) * rx, sin(k / segs * tau) * ry, 0.0))) for k in range(segs)]
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return finish_bm(scene, name, bm, material, parent, smooth=True)


def limb_seg(scene, name, p0, p1, r0, r1, material, parent, segs=10):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    if dv.length < 1e-4:
        return None
    rot = dv.to_track_quat('Z', 'Y').to_matrix()
    bm = bmesh.new()
    r_a = [bm.verts.new(v0 + rot @ Vector((cos(k / segs * tau) * r0, sin(k / segs * tau) * r0, 0))) for k in range(segs)]
    r_b = [bm.verts.new(v1 + rot @ Vector((cos(k / segs * tau) * r1, sin(k / segs * tau) * r1, 0))) for k in range(segs)]
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((r_a[k], r_a[nk], r_b[nk], r_b[k]))
    bm.faces.new(r_a[::-1])
    bm.faces.new(r_b)
    return finish_bm(scene, name, bm, material, parent, smooth=True)


def sphere(scene, name, center, radii, material, parent, u=12, v=8, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    for vt in bm.verts:
        vt.co.x *= radii[0]
        vt.co.y *= radii[1]
        vt.co.z *= radii[2]
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=True)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def box(scene, name, center, size, material, parent, bevel=0.0, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.36)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES')
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=False)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def export_verify_render(asset_id, file_stem, root, pivot_nodes, cam_dir=(1.4, -3.2, 0.2), lens=54):
    out, ver_str = next_version_dir(asset_id)
    scene = bpy.context.scene

    def select(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    bpy.context.view_layer.update()
    all_m = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in all_m for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{file_stem}.blend'))

    # 按枢轴节点分别合批（保留 Arm.L/R、Leg.L/R 独立可旋转，供招手与步行动画）
    for piv in pivot_nodes:
        pieces = [o for o in piv.children if o.type == 'MESH']
        if len(pieces) >= 2:
            for o in pieces:
                o.data.transform(o.matrix_basis)
                o.matrix_basis = Matrix.Identity(4)
            select(pieces)
            bpy.context.view_layer.update()
            bpy.ops.object.join()
            bpy.context.object.name = f'{piv.name}_Mesh'
        elif len(pieces) == 1:
            pieces[0].name = f'{piv.name}_Mesh'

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

    # 渲染验收图
    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.70, 0.72, 0.75, 1.0)
    bg.inputs['Strength'].default_value = 0.80
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 800
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = 'PNG'

    floor_m = bpy.data.meshes.new('Backdrop')
    floor_m.from_pydata([(-12, -12, 0), (12, -12, 0), (12, 12, 0), (-12, 12, 0)], [], [(0, 1, 2, 3)])
    floor_m.materials.append(mat('Backdrop', 'D2D4D7', 0.0, 0.88))
    fob = bpy.data.objects.new('Backdrop', floor_m)
    scene.collection.objects.link(fob)
    fob.is_shadow_catcher = True

    aim = Vector((0.0, 0.0, mid_z))
    for name, pos, energy, size in [('Key', (2.2, -3.2, 2.8), 240, 2.2), ('Fill', (-2.4, -2.2, 2.0), 120, 2.4)]:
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


def build_standing_npc(asset_id, file_stem, root_name, cfg):
    """通用轻量高辨识度 NPC 站立人物构造器（带 Arm.L/R, Leg.L/R 摆动枢轴，总面数 ~1,500~2,000 面）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    h_scale = cfg['height'] / 1.70
    m_skin = mat('Skin', cfg['skin'], roughness=0.58)
    m_hair = mat('Hair', cfg['hair'], roughness=0.52)
    m_top = mat('TopCloth', cfg['top'], roughness=0.78)
    m_inner = mat('InnerCloth', cfg.get('inner', cfg['top']), roughness=0.82)
    m_pants = mat('PantsCloth', cfg['pants'], roughness=0.82)
    m_shoe = mat('Shoes', cfg['shoe'], roughness=0.68)
    m_acc = mat('Accent', cfg.get('accent', '25282E'), roughness=0.55)
    m_eye = mat('EyesDark', '14161A', roughness=0.30)

    root = link(scene, root_name)
    arm_l = link(scene, 'Arm.L', pos=(-0.185 * h_scale, 0.0, 1.35 * h_scale), parent=root)
    arm_r = link(scene, 'Arm.R', pos=(0.185 * h_scale, 0.0, 1.35 * h_scale), parent=root)
    leg_l = link(scene, 'Leg.L', pos=(-0.095 * h_scale, 0.0, 0.88 * h_scale), parent=root)
    leg_r = link(scene, 'Leg.R', pos=(0.095 * h_scale, 0.0, 0.88 * h_scale), parent=root)

    # 头部、五官简洁眉眼点、颈部
    hc = Vector((0.0, 0.0, 1.56 * h_scale))
    sphere(scene, 'Head', hc, (0.076 * h_scale, 0.090 * h_scale, 0.106 * h_scale), m_skin, root, u=14, v=10)
    loft(scene, 'Neck', [((0, 0.005, 1.37 * h_scale), 0.052 * h_scale, 0.048 * h_scale),
                         ((0, 0.005, 1.48 * h_scale), 0.044 * h_scale, 0.044 * h_scale)], m_skin, root, segs=10)
    for sx in (-1, 1):
        sphere(scene, f'Eye_{sx}', (sx * 0.028 * h_scale, -0.082 * h_scale, 1.57 * h_scale), (0.008, 0.004, 0.006), m_eye, root, u=6, v=4)

    # 发型或鸭舌帽（留足前额露出双眼，造型干净自然）
    hair_style = cfg['hair_style']
    if hair_style == 'bob':
        # 方姨微卷齐耳短发（略偏后包覆颅顶，自然露出微笑五官）
        sphere(scene, 'HairCrown', hc + Vector((0, 0.022, 0.032 * h_scale)), (0.095 * h_scale, 0.102 * h_scale, 0.096 * h_scale), m_hair, root, u=14, v=10)
        for sx in (-1, 1):
            sphere(scene, f'HairCurl_{sx}', hc + Vector((sx * 0.078 * h_scale, 0.024, -0.024 * h_scale)), (0.036 * h_scale, 0.052 * h_scale, 0.056 * h_scale), m_hair, root, u=10, v=8)
    elif hair_style == 'cap':
        # 碰瓷男子深灰鸭舌帽
        m_cap = mat('BaseballCap', '383B40', roughness=0.78)
        sphere(scene, 'CapDome', hc + Vector((0, 0.008, 0.044 * h_scale)), (0.084 * h_scale, 0.098 * h_scale, 0.072 * h_scale), m_cap, root, u=14, v=8)
        box(scene, 'CapBrim', hc + Vector((0, -0.095 * h_scale, 0.030 * h_scale)), (0.146 * h_scale, 0.092 * h_scale, 0.013), m_cap, root, bevel=0.006, rot=(radians(10), 0, 0))
    else:
        # 利落短发 + 可选细框眼镜
        sphere(scene, 'HairTop', hc + Vector((0, 0.014, 0.036 * h_scale)), (0.083 * h_scale, 0.096 * h_scale, 0.082 * h_scale), m_hair, root, u=14, v=8)
        if cfg.get('glasses'):
            for sx in (-1, 1):
                box(scene, f'GlassesRim_{sx}', (sx * 0.030 * h_scale, -0.092 * h_scale, 1.568 * h_scale), (0.038 * h_scale, 0.006, 0.020 * h_scale), m_acc, root)
            box(scene, 'GlassesBridge', (0.0, -0.094 * h_scale, 1.570 * h_scale), (0.018 * h_scale, 0.006, 0.005), m_acc, root)

    # 躯干（支持敞开短袖衬衫露白 T 恤 / 商务衬衫+皮带 / 立领夹克）
    w_m = cfg.get('width_mul', 1.0)
    loft(scene, 'Torso', [
        ((0, 0, 0.90 * h_scale), 0.152 * h_scale * w_m, 0.100 * h_scale * w_m),
        ((0, 0, 1.12 * h_scale), 0.155 * h_scale * w_m, 0.106 * h_scale * w_m),
        ((0, 0, 1.34 * h_scale), 0.178 * h_scale * w_m, 0.108 * h_scale * w_m),
        ((0, 0, 1.40 * h_scale), 0.105 * h_scale, 0.078 * h_scale),
    ], m_top, root, segs=14)
    if cfg.get('open_front'):
        # 中央内搭白 T 恤前片
        box(scene, 'InnerFront', (0.0, -0.098 * h_scale * w_m, 1.14 * h_scale), (0.115 * h_scale, 0.024, 0.44 * h_scale), m_inner, root, bevel=0.008)
    if cfg.get('belt'):
        loft(scene, 'Belt', [((0, 0, 0.895 * h_scale), 0.156 * h_scale, 0.104 * h_scale),
                             ((0, 0, 0.930 * h_scale), 0.156 * h_scale, 0.104 * h_scale)], m_acc, root, segs=14)
    if cfg.get('zipper'):
        box(scene, 'CenterZip', (0.0, -0.108 * h_scale * w_m, 1.14 * h_scale), (0.012, 0.010, 0.46 * h_scale), m_acc, root)
    if cfg.get('backpack'):
        # 黑色双肩商务背包 + 双肩带（陈先生）
        box(scene, 'BackpackBody', (0.0, 0.165 * h_scale, 1.16 * h_scale), (0.28 * h_scale, 0.13 * h_scale, 0.39 * h_scale), m_acc, root, bevel=0.03)
        for sx in (-1, 1):
            box(scene, f'Strap_{sx}', (sx * 0.115 * h_scale, -0.055 * h_scale, 1.24 * h_scale), (0.042, 0.13, 0.28 * h_scale), m_acc, root, bevel=0.008)

    # 骨盆过渡（裤腰）
    loft(scene, 'Pelvis', [
        ((0, 0, 0.78 * h_scale), 0.156 * h_scale * w_m, 0.102 * h_scale * w_m),
        ((0, 0, 0.91 * h_scale), 0.154 * h_scale * w_m, 0.100 * h_scale * w_m),
    ], m_pants, root, segs=14)

    # 双臂（挂在 Arm.L / Arm.R 枢轴下，肩头带圆润肩帽球体过渡，彻底消除方肩截断！）
    short_sleeve = cfg.get('short_sleeve', False)
    for sx, piv in [(-1, arm_l), (1, arm_r)]:
        sh = Vector((sx * 0.172 * h_scale, 0.0, 1.335 * h_scale))
        el = Vector((sx * 0.242 * h_scale, 0.0, 1.10 * h_scale))
        wr = Vector((sx * 0.295 * h_scale, -0.01, 0.86 * h_scale))
        mid_up = sh.lerp(el, 0.65)
        sphere(scene, f'ShoulderCap_{sx}', sh, (0.056 * h_scale, 0.056 * h_scale, 0.056 * h_scale), m_top, piv, u=10, v=6)
        if short_sleeve:
            limb_seg(scene, f'Sleeve_{sx}', sh, mid_up, 0.054 * h_scale, 0.046 * h_scale, m_top, piv, segs=10)
            limb_seg(scene, f'ArmSkinUp_{sx}', mid_up, el, 0.038 * h_scale, 0.034 * h_scale, m_skin, piv, segs=8)
            limb_seg(scene, f'ArmSkinLo_{sx}', el, wr, 0.034 * h_scale, 0.027 * h_scale, m_skin, piv, segs=8)
        else:
            limb_seg(scene, f'SleeveUp_{sx}', sh, el, 0.054 * h_scale, 0.045 * h_scale, m_top, piv, segs=10)
            limb_seg(scene, f'SleeveLo_{sx}', el, wr, 0.044 * h_scale, 0.032 * h_scale, m_top, piv, segs=10)
        sphere(scene, f'Hand_{sx}', wr + Vector((sx * 0.01, 0, -0.045 * h_scale)), (0.023 * h_scale, 0.032 * h_scale, 0.048 * h_scale), m_skin, piv, u=8, v=6)

    # 方姨左手拎着热豆浆奶黄帆布袋（挂在 Arm.R 上随手臂摆动）
    if cfg.get('soymilk_bag'):
        m_bag = mat('SoymilkCanvasBag', 'ECDCA6', roughness=0.86)
        hand_p = Vector((0.305 * h_scale, -0.01, 0.80 * h_scale))
        box(scene, 'BagHandle', hand_p + Vector((0.0, 0.0, -0.07)), (0.02, 0.08, 0.14), m_bag, arm_r, bevel=0.005)
        sphere(scene, 'BagBody', hand_p + Vector((0.0, 0.0, -0.22)), (0.085, 0.095, 0.125), m_bag, arm_r, u=10, v=8)

    # 双腿（挂在 Leg.L / Leg.R 枢轴下，大腿根带球形髋关节圆润过渡入骨盆）
    capri = cfg.get('capri', False)
    for sx, piv in [(-1, leg_l), (1, leg_r)]:
        hip = Vector((sx * 0.086 * h_scale, 0.0, 0.86 * h_scale))
        kn = Vector((sx * 0.100 * h_scale, 0.0, 0.48 * h_scale))
        calf = Vector((sx * 0.105 * h_scale, 0.0, 0.28 * h_scale))
        an = Vector((sx * 0.108 * h_scale, 0.0, 0.075 * h_scale))
        sphere(scene, f'HipJoint_{sx}', hip, (0.078 * h_scale, 0.082 * h_scale, 0.078 * h_scale), m_pants, piv, u=10, v=6)
        limb_seg(scene, f'Thigh_{sx}', hip, kn, 0.076 * h_scale, 0.065 * h_scale, m_pants, piv, segs=10)
        if capri:
            limb_seg(scene, f'Capri_{sx}', kn, calf, 0.064 * h_scale, 0.056 * h_scale, m_pants, piv, segs=10)
            limb_seg(scene, f'CalfSkin_{sx}', calf, an, 0.043 * h_scale, 0.033 * h_scale, m_skin, piv, segs=8)
        else:
            limb_seg(scene, f'Shin_{sx}', kn, an, 0.064 * h_scale, 0.052 * h_scale, m_pants, piv, segs=10)
        box(scene, f'Shoe_{sx}', (sx * 0.110 * h_scale, -0.045 * h_scale, 0.036 * h_scale), (0.090 * h_scale, 0.24 * h_scale, 0.072 * h_scale), m_shoe, piv, bevel=0.022)

    export_verify_render(asset_id, file_stem, root, [root, arm_l, arm_r, leg_l, leg_r])


# 4. gz-npc-ebike-rider（街面穿行电瓶车骑手：车+人一体简模，严格对照参考图与 BODY_DIMENSIONS.ebike）
def build_ebike_rider():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_bike = mat('EbikeFrameMistBlue', '9BB0BE', metallic=0.35, roughness=0.36)
    m_dark = mat('EbikeDarkMetal', '22262C', metallic=0.25, roughness=0.58)
    m_tire = mat('TireRubber', '181A1E', roughness=0.80)
    m_helmet = mat('RiderHelmetIceGray', 'C8D2DC', metallic=0.10, roughness=0.32)
    m_jacket = mat('RiderJacketTeal', '275261', roughness=0.72)
    m_pants = mat('RiderPantsCharcoal', '45494F', roughness=0.82)
    m_shoe = mat('RiderShoeWhite', 'DCDCD8', roughness=0.72)
    m_skin = mat('RiderSkin', 'E5BFA8', roughness=0.55)
    m_hair = mat('RiderHairBlack', '16181C', roughness=0.48)
    m_head = mat('EbikeHeadlight', 'F5FAFF', roughness=0.15, glow=2.0)
    m_tail = mat('EbikeTaillight', 'E02424', roughness=0.20, glow=1.6)

    root = link(scene, 'NpcEbikeRider')

    # --- 电动车主体（车头朝 -Y，总长 ~1.72m，宽 ~0.68m，精准对齐 BODY_DIMENSIONS.ebike） ---
    def wheel(tag, wy, r=0.26):
        segs = 14
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=0.09, matrix=Matrix.Rotation(pi * 0.5, 4, 'Y'))
        finish_bm(scene, f'Wheel_{tag}', bm, m_tire, root, pos=(0.0, wy, r), smooth=True)
        bm2 = bmesh.new()
        bmesh.ops.create_cone(bm2, cap_ends=True, segments=12, radius1=r * 0.58, radius2=r * 0.58, depth=0.10, matrix=Matrix.Rotation(pi * 0.5, 4, 'Y'))
        finish_bm(scene, f'Rim_{tag}', bm2, m_dark, root, pos=(0.0, wy, r), smooth=True)

    wheel('Front', -0.58, 0.25)
    wheel('Rear', 0.54, 0.25)

    # 淡雾蓝 U 型车架、平踏板、前叉、车把与后小座垫
    box(scene, 'Deck', (0.0, -0.04, 0.27), (0.32, 0.56, 0.08), m_bike, root, bevel=0.02)
    box(scene, 'DeckMat', (0.0, -0.04, 0.315), (0.28, 0.46, 0.02), m_dark, root)
    limb_seg(scene, 'StemPipe', (0.0, -0.44, 0.28), (0.0, -0.34, 0.96), 0.046, 0.036, m_bike, root, segs=10)
    limb_seg(scene, 'ForkL', (-0.06, -0.58, 0.25), (-0.05, -0.44, 0.55), 0.018, 0.018, m_dark, root, segs=8)
    limb_seg(scene, 'ForkR', (0.06, -0.58, 0.25), (0.05, -0.44, 0.55), 0.018, 0.018, m_dark, root, segs=8)
    limb_seg(scene, 'Handlebar', (-0.31, -0.32, 0.98), (0.31, -0.32, 0.98), 0.016, 0.016, m_dark, root, segs=8)
    limb_seg(scene, 'SeatPost', (0.0, 0.22, 0.28), (0.0, 0.24, 0.72), 0.038, 0.032, m_bike, root, segs=10)
    box(scene, 'SeatPad', (0.0, 0.24, 0.76), (0.25, 0.30, 0.10), m_dark, root, bevel=0.035)
    box(scene, 'RearRack', (0.0, 0.62, 0.60), (0.22, 0.32, 0.06), m_dark, root, bevel=0.015)
    box(scene, 'TailLed', (0.0, 0.80, 0.46), (0.06, 0.03, 0.08), m_tail, root)

    # 标志性黑色镂空前车篮（四边上框镂空不封顶！）+ 前车灯
    box(scene, 'BasketBot', (0.0, -0.56, 0.62), (0.34, 0.26, 0.024), m_dark, root, bevel=0.006)
    for by in (-0.43, -0.70):
        limb_seg(scene, f'BskRimX_{by:.2f}', (-0.185, by, 0.85), (0.185, by, 0.85), 0.011, 0.011, m_dark, root, segs=6)
    for bx in (-0.185, 0.185):
        limb_seg(scene, f'BskRimY_{bx:.2f}', (bx, -0.43, 0.85), (bx, -0.70, 0.85), 0.011, 0.011, m_dark, root, segs=6)
    for bx in (-0.17, 0.17):
        for by in (-0.44, -0.70):
            limb_seg(scene, f'BskPost_{bx:.1f}_{by:.1f}', (bx, by, 0.62), (bx * 1.08, by, 0.85), 0.010, 0.010, m_dark, root, segs=6)
    box(scene, 'BasketHeadlight', (0.0, -0.71, 0.74), (0.10, 0.04, 0.07), m_head, root, bevel=0.01)

    # --- 骑坐姿态女骑手（浅灰头盔 + 马尾 + 墨蓝绿防晒夹克 + 深灰长裤 + 白运动鞋） ---
    # 臀部与微微前倾的上身
    loft(scene, 'RiderTorso', [
        ((0.0, 0.22, 0.80), 0.145, 0.115),
        ((0.0, 0.16, 1.02), 0.140, 0.105),
        ((0.0, 0.10, 1.24), 0.160, 0.105),
        ((0.0, 0.08, 1.31), 0.082, 0.072),
    ], m_jacket, root, segs=12)
    # 头部、浅灰头盔、低马尾
    hc = Vector((0.0, 0.07, 1.44))
    sphere(scene, 'RiderHead', hc, (0.074, 0.086, 0.098), m_skin, root, u=12, v=8)
    sphere(scene, 'RiderHelmet', hc + Vector((0, 0.004, 0.028)), (0.094, 0.108, 0.086), m_helmet, root, u=14, v=8)
    limb_seg(scene, 'RiderPonytail', (0.0, 0.15, 1.38), (0.0, 0.24, 1.18), 0.032, 0.016, m_hair, root, segs=8)
    # 双臂向前伸展紧握车把（肩头加圆球过渡）
    for sx in (-1, 1):
        sh = Vector((sx * 0.155, 0.10, 1.24))
        el = Vector((sx * 0.21, -0.09, 1.07))
        hd = Vector((sx * 0.24, -0.32, 0.98))
        sphere(scene, f'RiderShoulder_{sx}', sh, (0.052, 0.052, 0.052), m_jacket, root, u=8, v=6)
        limb_seg(scene, f'RiderArmUp_{sx}', sh, el, 0.050, 0.042, m_jacket, root, segs=8)
        limb_seg(scene, f'RiderArmLo_{sx}', el, hd, 0.042, 0.034, m_jacket, root, segs=8)
        sphere(scene, f'RiderHand_{sx}', hd, (0.028, 0.032, 0.028), m_skin, root, u=6, v=4)
        # 屈膝踩在平踏板上的双腿与小白鞋
        hp = Vector((sx * 0.09, 0.20, 0.82))
        kn = Vector((sx * 0.12, -0.08, 0.72))
        an = Vector((sx * 0.11, -0.06, 0.36))
        limb_seg(scene, f'RiderThigh_{sx}', hp, kn, 0.076, 0.066, m_pants, root, segs=8)
        limb_seg(scene, f'RiderShin_{sx}', kn, an, 0.064, 0.054, m_pants, root, segs=8)
        box(scene, f'RiderShoe_{sx}', (sx * 0.11, -0.11, 0.35), (0.095, 0.23, 0.07), m_shoe, root, bevel=0.02)

    export_verify_render('gz-npc-ebike-rider', 'npc-ebike-rider', root, [root], cam_dir=(1.9, -2.5, 0.55), lens=48)


if __name__ == '__main__':
    # 1. 方姨
    build_standing_npc('gz-pax-aunt-fang', 'pax-aunt-fang', 'PaxAuntFang', {
        'height': 1.60, 'width_mul': 1.05, 'skin': 'E5BDA6', 'hair': '30241E', 'hair_style': 'bob',
        'top': 'D4734E', 'inner': 'EEECE8', 'open_front': True, 'short_sleeve': True,
        'pants': '4F5256', 'capri': True, 'shoe': 'E5DFD3', 'soymilk_bag': True,
    })
    # 2. 陈先生
    build_standing_npc('gz-pax-office-chen', 'pax-office-chen', 'PaxOfficeChen', {
        'height': 1.76, 'width_mul': 1.02, 'skin': 'E0B69C', 'hair': '16181C', 'hair_style': 'short',
        'glasses': True, 'top': '8FA9D4', 'short_sleeve': True, 'belt': True, 'backpack': True,
        'pants': '26282C', 'shoe': '472F22', 'accent': '1B1D22',
    })
    # 3. 碰瓷男子
    build_standing_npc('gz-npc-scammer', 'npc-scammer', 'NpcScammer', {
        'height': 1.73, 'width_mul': 1.00, 'skin': 'D9AE91', 'hair': '1A1B1E', 'hair_style': 'cap',
        'top': '7A3034', 'zipper': True, 'pants': '232529', 'shoe': 'B7B3AA', 'accent': '6D7278',
    })
    # 4. 穿行电瓶车骑手
    build_ebike_rider()
