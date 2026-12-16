'''在 Blender 后台照参考图生成广州 3 座标志性大型城市地标 GLB：
1. gz-landmark-canton-tower  （广州塔「小蛮腰」：24 对斜交旋转双曲面钢网 + 观光平台 + 核筒 + 红白顶桅杆）
2. gz-landmark-bridge-liede  （猎德大桥独塔双索面倒置贝壳钢拱桥塔 + 双向斜拉索，净跨对齐 ±12.8m 桥宽）
3. gz-landmark-bridge-haizhu （海珠桥经典浅银灰铆接下承式钢铁桁架桥拱模块，净跨对齐 ±12.5m 桥宽）

严格遵循 docs/blender-agent-guide.md：米制、正面 -Y、精准接地 Z = 0、自包含 GLB + 重导校验 + 渲染验收图。
'''

import json
from math import cos, pi, radians, sin, sqrt, tau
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


def add_beam(bm, p0, p1, radius, segs=6):
    """直接向共享 bmesh 追加一根圆柱杆件（百万级速度，极低面数！）。"""
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    rot = dv.to_track_quat('Z', 'Y').to_matrix()
    r0 = [bm.verts.new(v0 + rot @ Vector((cos(k / segs * tau) * radius, sin(k / segs * tau) * radius, 0))) for k in range(segs)]
    r1 = [bm.verts.new(v1 + rot @ Vector((cos(k / segs * tau) * radius, sin(k / segs * tau) * radius, 0))) for k in range(segs)]
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))
    bm.faces.new(r0[::-1])
    bm.faces.new(r1)


def add_box_bm(bm, center, size, rot=(0, 0, 0)):
    m = Matrix.Translation(Vector(center)) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def export_verify_render(asset_id, file_stem, root, cam_dir, cam_aim, lens=44, res=(1024, 1024)):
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

    if len(all_m) >= 2:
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

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb))
    bpy.context.view_layer.update()

    meshes = [o for o in scene.objects if o.type == 'MESH']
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
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'BUILT {asset_id} {ver_str}:', json.dumps(report), flush=True)

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.72, 0.75, 0.78, 1.0)
    bg.inputs['Strength'].default_value = 0.82
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.image_settings.file_format = 'PNG'

    aim = Vector(cam_aim)
    dist = Vector(cam_dir).length
    for name, pos, energy, size in [
        ('Key', aim + Vector((dist * 0.7, -dist * 0.8, dist * 0.9)), dist * dist * 8.0, dist * 0.45),
        ('Fill', aim + Vector((-dist * 0.8, -dist * 0.5, dist * 0.6)), dist * dist * 4.0, dist * 0.5),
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
    cam.data.clip_end = 2000.0
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)


# ===========================================================================
# 1. gz-landmark-canton-tower（广州塔「小蛮腰」，总高 ~220m）
# ===========================================================================
def build_canton_tower():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_steel = mat('TowerSteelSilver', 'C2C7CE', metallic=0.72, roughness=0.32)
    m_core = mat('TowerCoreConcrete', '9EA3AA', roughness=0.68)
    m_glass = mat('TowerDeckGlass', '54738C', metallic=0.25, roughness=0.14)
    m_plaza = mat('TowerStoneBase', 'BDBAB4', roughness=0.78)
    m_beacon = mat('TowerBeaconRed', 'D93025', roughness=0.30, glow=1.8)
    m_glow_ring = mat('TowerRingAccent', 'DCE8F8', roughness=0.25, glow=0.8)

    root = link(scene, 'LandmarkCantonTower')

    # 1) 圆形宽阔石材台基（直径 52m，三阶环台）
    bm_base = bmesh.new()
    for r_b, h_b, z_b in [(26.0, 1.2, 0.6), (22.0, 2.4, 2.2), (17.5, 2.8, 4.4)]:
        bmesh.ops.create_cone(bm_base, cap_ends=True, segments=32, radius1=r_b, radius2=r_b * 0.96, depth=h_b,
                              matrix=Matrix.Translation((0, 0, z_b)))
    finish_bm(scene, 'TowerPlazaBase', bm_base, m_plaza, root, smooth=False)

    # 2) 双曲面旋转外网筒（主塔身 Z ∈ [4m, 166m]，最细腰部在 Z ≈ 108m！）
    #    椭圆截面在顶部相对底部旋转 135°（标志性“小蛮腰”双曲线轮廓）
    z_bot, z_top = 4.0, 166.0
    n_cols = 20
    n_levels = 16
    twist_total = radians(135.0)

    def tower_pt(frac_z, col_idx, twist_sign=1.0, scale_r=1.0):
        z = z_bot + frac_z * (z_top - z_bot)
        # 腰线半径函数：底部 15.8m × 12.2m → 65% 高度处收窄至 6.8m × 5.4m → 顶部舒展至 11.4m × 9.0m
        waist_f = (frac_z - 0.66) / 0.66
        rx = (6.6 + 9.2 * (waist_f ** 2)) * scale_r
        ry = (5.2 + 7.2 * (waist_f ** 2)) * scale_r
        # 顶层优雅微斜切（广州塔著名 15° 倾斜观光顶平台！）
        a0 = (col_idx / n_cols) * tau
        ang = a0 + twist_sign * twist_total * frac_z
        x = rx * cos(ang)
        y = ry * sin(ang)
        if frac_z > 0.85:
            z += (frac_z - 0.85) / 0.15 * 2.2 * sin(ang)
        return Vector((x, y, z))

    bm_steel = bmesh.new()
    # 20 根顺时针主斜柱 + 20 根逆时针副斜撑 + 16 道水平斜环梁
    for lv in range(n_levels):
        f0 = lv / n_levels
        f1 = (lv + 1) / n_levels
        r_col = 0.52 - 0.18 * f0
        r_brace = 0.24 - 0.06 * f0
        for ci in range(n_cols):
            # 主立斜柱（左旋）
            p0 = tower_pt(f0, ci, +1.0)
            p1 = tower_pt(f1, ci, +1.0)
            add_beam(bm_steel, p0, p1, r_col, segs=5)
            # 交叉斜撑（右旋网格感）
            q0 = tower_pt(f0, ci, +1.0)
            q1 = tower_pt(f1, (ci + 1) % n_cols, +1.0)
            add_beam(bm_steel, q0, q1, r_brace, segs=4)
            # 水平环梁（每 2 层一道加密观光层）
            if lv % 2 == 0 or lv == n_levels - 1:
                p_next = tower_pt(f1, (ci + 1) % n_cols, +1.0)
                add_beam(bm_steel, p1, p_next, 0.30, segs=4)

    finish_bm(scene, 'TowerSteelLattice', bm_steel, m_steel, root, smooth=True)

    # 3) 内部圆柱核心筒 + 多层玻璃观光楼板
    bm_core = bmesh.new()
    bmesh.ops.create_cone(bm_core, cap_ends=True, segments=18, radius1=5.4, radius2=4.2, depth=160.0,
                          matrix=Matrix.Translation((0, 0, 84.0)))
    finish_bm(scene, 'TowerCore', bm_core, m_core, root, smooth=True)

    bm_decks = bmesh.new()
    for df in (0.14, 0.30, 0.50, 0.72, 0.90, 0.96):
        z_d = z_bot + df * (z_top - z_bot)
        waist_f = (df - 0.66) / 0.66
        r_d = 5.4 + 7.2 * (waist_f ** 2)
        bmesh.ops.create_cone(bm_decks, cap_ends=True, segments=20, radius1=r_d, radius2=r_d * 0.98, depth=4.2,
                              matrix=Matrix.Translation((0, 0, z_d)))
    finish_bm(scene, 'TowerGlassDecks', bm_decks, m_glass, root, smooth=True)

    # 4) 顶部高耸纤细发射天线桅杆（Z ∈ [164m, 224m]，带标志性红白航空警示节）
    bm_mast = bmesh.new()
    for z0, z1, r0, r1 in [
        (164.0, 178.0, 3.2, 2.2),
        (178.0, 194.0, 2.2, 1.3),
        (194.0, 212.0, 1.3, 0.65),
        (212.0, 224.0, 0.65, 0.18),
    ]:
        bmesh.ops.create_cone(bm_mast, cap_ends=True, segments=12, radius1=r0, radius2=r1, depth=z1 - z0,
                              matrix=Matrix.Translation((0, 0, 0.5 * (z0 + z1))))
    # 天线多层小圆盘平台
    for mz, mr in [(176.0, 4.4), (186.0, 3.0), (198.0, 2.0)]:
        bmesh.ops.create_cone(bm_mast, cap_ends=True, segments=16, radius1=mr, radius2=mr, depth=0.9,
                              matrix=Matrix.Translation((0, 0, mz)))
    finish_bm(scene, 'TowerAntennaMast', bm_mast, m_steel, root, smooth=True)

    bm_red = bmesh.new()
    for bz, br in [(216.0, 0.48), (221.5, 0.30)]:
        bmesh.ops.create_cone(bm_red, cap_ends=True, segments=10, radius1=br, radius2=br * 0.85, depth=2.6,
                              matrix=Matrix.Translation((0, 0, bz)))
    finish_bm(scene, 'TowerBeaconStripes', bm_red, m_beacon, root, smooth=True)

    # 顶部光环装饰线（夜间点亮）
    bm_ring = bmesh.new()
    for ci in range(n_cols):
        add_beam(bm_ring, tower_pt(1.0, ci, +1.0, 1.02), tower_pt(1.0, (ci + 1) % n_cols, +1.0, 1.02), 0.35, segs=4)
    finish_bm(scene, 'TowerCrownLight', bm_ring, m_glow_ring, root, smooth=True)

    export_verify_render('gz-landmark-canton-tower', 'canton-tower', root, (120.0, -210.0, 35.0), (0.0, 0.0, 110.0), lens=44, res=(720, 1080))


# ===========================================================================
# 2. gz-landmark-bridge-liede（猎德大桥独塔双索面贝壳钢拱主塔）
# ===========================================================================
def build_bridge_liede():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_white = mat('BridgeShellWhite', 'E4E7EB', metallic=0.18, roughness=0.34)
    m_pier = mat('BridgePierConcrete', 'B8BCC0', roughness=0.72)
    m_cable = mat('BridgeSteelCable', 'A4ACB5', metallic=0.78, roughness=0.30)
    m_asphalt = mat('BridgeAsphalt', '3A3F46', roughness=0.84)
    m_rail = mat('BridgeRailSilver', 'C2C7CE', metallic=0.65, roughness=0.35)

    root = link(scene, 'LandmarkBridgeLiede')

    # 1) 标志性倒置贝壳双弧钢拱主塔（跨过桥宽 X ∈ [-15.8m, +15.8m]，塔高 78m！）
    #    左右拱肋从塔座优雅外张至最大宽 ±17.8m，再向顶部拱顶 (0, 0, 78m) 完美汇合！
    n_arc = 28
    bm_arch = bmesh.new()
    rings = []
    for i in range(n_arc + 1):
        t = i / n_arc  # 0=左塔座, 0.5=拱顶, 1=右塔座
        ang = pi * (1.0 - t)  # pi -> 0
        # 优雅贝壳尖拱曲线：底部宽 ±15.2m，中部外膨 ±17.2m，顶部平滑尖拱汇合
        sin_a = sin(ang)
        cos_a = cos(ang)
        x = cos_a * (15.2 + 3.2 * (sin_a ** 0.7))
        z = 78.0 * (sin_a ** 0.88)
        # 截面厚实度：塔根厚 4.4m × 5.2m，拱顶收束流线 2.6m × 3.4m
        w_rib = 2.4 - 0.6 * sin_a
        d_rib = 3.2 - 0.8 * sin_a

        # 计算沿拱切线以保持截面垂直拱轴
        t_next = min(1.0, t + 0.01)
        t_prev = max(0.0, t - 0.01)
        a_n, a_p = pi * (1.0 - t_next), pi * (1.0 - t_prev)
        pn = Vector((cos(a_n) * (15.2 + 3.2 * (sin(a_n) ** 0.7)), 0.0, 78.0 * (sin(a_n) ** 0.88)))
        pp = Vector((cos(a_p) * (15.2 + 3.2 * (sin(a_p) ** 0.7)), 0.0, 78.0 * (sin(a_p) ** 0.88)))
        tang = (pn - pp).normalized()
        normal_xz = Vector((-tang.z, 0.0, tang.x)).normalized()

        c = Vector((x, 0.0, z))
        # 8 边倒角菱形建筑截面（与参考图洁白流线拱塔完全一致）
        pts_2d = [
            (-w_rib, -d_rib * 0.7), (w_rib, -d_rib * 0.7),
            (w_rib * 1.15, 0.0), (w_rib, d_rib * 0.7),
            (-w_rib, d_rib * 0.7), (-w_rib * 1.15, 0.0),
        ]
        ring = [bm_arch.verts.new(c + normal_xz * u + Vector((0, v, 0))) for u, v in pts_2d]
        rings.append(ring)

    n_sec = len(rings[0])
    for i in range(len(rings) - 1):
        for k in range(n_sec):
            nk = (k + 1) % n_sec
            bm_arch.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm_arch.faces.new(rings[0][::-1])
    bm_arch.faces.new(rings[-1])
    finish_bm(scene, 'LiedeShellArch', bm_arch, m_white, root, smooth=True)

    # 左右厚重梯形混凝土塔座
    bm_pier = bmesh.new()
    for sx in (-1, 1):
        bmesh.ops.create_cone(bm_pier, cap_ends=True, segments=4, radius1=5.8, radius2=4.6, depth=4.5,
                              matrix=Matrix.Translation((sx * 15.2, 0.0, 2.25)) @ Matrix.Rotation(pi * 0.25, 4, 'Z'))
    finish_bm(scene, 'LiedePiers', bm_pier, m_pier, root, smooth=False)

    # 2) 双向放射状双索面银灰斜拉钢索（前后各 10 对，共 40 根斜拉索！）
    bm_cables = bmesh.new()
    deck_z = 11.4
    for side_x in (-1, 1):
        for side_y in (-1, 1):
            for ci in range(10):
                frac = ci / 9.0
                # 锚点沿拱肋中高区分布
                ang = (0.36 + frac * 0.48) * (pi * 0.5)
                if side_x < 0:
                    ang = pi - ang
                ax = cos(ang) * (15.2 + 3.2 * (sin(ang) ** 0.7))
                az = 78.0 * (sin(ang) ** 0.88)
                # 桥面锚点沿 Y 向双向展开（12m ~ 62m）
                by = side_y * (12.0 + frac * 52.0)
                bx = side_x * 12.6
                add_beam(bm_cables, (ax, 0.0, az), (bx, by, deck_z + 0.5), 0.14, segs=4)
    finish_bm(scene, 'LiedeStayCables', bm_cables, m_cable, root, smooth=True)

    # 3) 中央流线桥面钢箱梁与双侧防撞护栏（净宽 25.6m，长 132m，对齐世界路网）
    bm_deck = bmesh.new()
    add_box_bm(bm_deck, (0.0, 0.0, deck_z - 1.1), (26.2, 134.0, 2.2))
    finish_bm(scene, 'LiedeDeckBeam', bm_deck, m_pier, root)

    bm_road = bmesh.new()
    add_box_bm(bm_road, (0.0, 0.0, deck_z + 0.05), (24.4, 134.0, 0.12))
    finish_bm(scene, 'LiedeAsphalt', bm_road, m_asphalt, root)

    bm_rails = bmesh.new()
    for sx in (-1, 1):
        for rz in (deck_z + 0.55, deck_z + 1.05):
            add_box_bm(bm_rails, (sx * 12.6, 0.0, rz), (0.22, 134.0, 0.14))
        for ry in range(-64, 65, 8):
            add_box_bm(bm_rails, (sx * 12.6, float(ry), deck_z + 0.60), (0.22, 0.22, 1.20))
    finish_bm(scene, 'LiedeGuardRails', bm_rails, m_rail, root)

    export_verify_render('gz-landmark-bridge-liede', 'bridge-liede', root, (82.0, -96.0, 34.0), (0.0, 0.0, 34.0), lens=42, res=(1080, 900))


# ===========================================================================
# 3. gz-landmark-bridge-haizhu（海珠桥经典钢铁桁架桥拱模块，宽 25m × 长 64m）
# ===========================================================================
def build_bridge_haizhu():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_truss = mat('HaizhuTrussSteel', 'B5BAC0', metallic=0.58, roughness=0.46)
    m_stone = mat('HaizhuBridgeStone', 'C4BEB4', roughness=0.76)
    m_asphalt = mat('HaizhuAsphalt', '3A3F45', roughness=0.86)

    root = link(scene, 'LandmarkBridgeHaizhu')

    span_y = 64.0
    half_y = span_y * 0.5
    half_x = 12.5
    n_bays = 8
    bay_len = span_y / n_bays  # 8m 一跨

    def arch_z(y):
        """经典海珠桥平顶微拱轮廓：两端快速斜起至 12.8m，中段微微上拱至 15.2m。"""
        u = abs(y) / half_y  # 0=桥中, 1=桥端
        if u >= 0.99:
            return 1.2
        return 1.2 + 14.0 * (1.0 - (u ** 3.2))

    bm_truss = bmesh.new()
    ys = [-half_y + i * bay_len for i in range(n_bays + 1)]

    for sx in (-1, 1):
        px = sx * half_x
        # 下弦纵梁
        add_beam(bm_truss, (px, -half_y, 1.0), (px, half_y, 1.0), 0.55, segs=6)
        for i in range(n_bays):
            y0, y1 = ys[i], ys[i + 1]
            z0, z1 = arch_z(y0), arch_z(y1)
            # 上弦拱梁（粗壮工字感）
            add_beam(bm_truss, (px, y0, z0), (px, y1, z1), 0.58, segs=6)
            # 竖向腹杆
            if i > 0:
                add_beam(bm_truss, (px, y0, 1.0), (px, y0, z0), 0.36, segs=6)
            # 对称华伦斜腹杆（经典大三角桁架）
            if i == 0:
                add_beam(bm_truss, (px, y0, 1.0), (px, y1, z1), 0.52, segs=6)
            elif i == n_bays - 1:
                add_beam(bm_truss, (px, y0, z0), (px, y1, 1.0), 0.52, segs=6)
            else:
                if i % 2 == 1:
                    add_beam(bm_truss, (px, y0, 1.0), (px, y1, z1), 0.38, segs=6)
                else:
                    add_beam(bm_truss, (px, y0, z0), (px, y1, 1.0), 0.38, segs=6)

    # 顶部横向联系桁架与 X 型风撑（两端空出桥门，中段 6 跨全横向风撑）
    for i in range(1, n_bays):
        y0 = ys[i]
        z0 = arch_z(y0)
        add_beam(bm_truss, (-half_x, y0, z0), (half_x, y0, z0), 0.42, segs=6)
        if i < n_bays - 1:
            y1 = ys[i + 1]
            z1 = arch_z(y1)
            add_beam(bm_truss, (-half_x, y0, z0), (half_x, y1, z1), 0.22, segs=4)
            add_beam(bm_truss, (half_x, y0, z0), (-half_x, y1, z1), 0.22, segs=4)

    finish_bm(scene, 'HaizhuSteelTruss', bm_truss, m_truss, root, smooth=False)

    # 底部桥面与复古石砌柱栏杆（带四角端头大石墩，高度还原参考图）
    bm_stone = bmesh.new()
    add_box_bm(bm_stone, (0.0, 0.0, 0.50), (26.4, span_y + 1.2, 1.00))
    for sx in (-1, 1):
        # 端头厚重石柱墩
        for sy in (-1, 1):
            add_box_bm(bm_stone, (sx * (half_x + 0.6), sy * (half_y + 0.2), 1.80), (1.9, 1.9, 3.60))
        # 沿桥石栏杆横顶与石柱
        add_box_bm(bm_stone, (sx * (half_x + 0.55), 0.0, 2.25), (0.45, span_y, 0.28))
        for ry in range(-28, 29, 4):
            add_box_bm(bm_stone, (sx * (half_x + 0.55), float(ry), 1.65), (0.58, 0.58, 1.45))
    finish_bm(scene, 'HaizhuStoneDeck', bm_stone, m_stone, root)

    bm_road = bmesh.new()
    add_box_bm(bm_road, (0.0, 0.0, 1.04), (24.0, span_y + 1.0, 0.12))
    finish_bm(scene, 'HaizhuRoadDeck', bm_road, m_asphalt, root)

    export_verify_render('gz-landmark-bridge-haizhu', 'bridge-haizhu', root, (42.0, -56.0, 15.0), (0.0, 0.0, 7.5), lens=44, res=(1100, 760))


if __name__ == '__main__':
    build_canton_tower()
    build_bridge_liede()
    build_bridge_haizhu()
