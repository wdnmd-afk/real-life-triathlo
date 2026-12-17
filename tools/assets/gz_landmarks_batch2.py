'''第二批（上）：广州珠江新城双子塔、广州大桥与珠江双层观光游轮（Blender 后台运行）。

彻底消灭地图中最大的程序化方块/圆柱占位：
1. gz-landmark-west-tower      （珠江新城西塔 IFC：流线圆角三角超高层 + 斜交菱格钢网 + 幕墙 PBR + 大堂裙楼）
2. gz-landmark-east-tower      （珠江新城东塔 CTF：四级阶梯错落收分 + 暖银竖向陶土肋条 + 避难机电层 + 现代裙楼）
3. gz-landmark-bridge-guangzhou（广州大桥：双幅预应力箱梁 + V 型桥墩 + 银灰弧形栏杆 + 中分带双臂高杆路灯）
4. gz-prop-pearl-boat          （珠江夜游双层观光游轮：流线船体 + 双层全景玻璃舱 + 暖金檐口灯带 + 露天顶层甲板）

统一规范：米制、正面朝 -Y（GLB 后 +Z）、最低点 Z = 0 接地、自包含内嵌 PBR 贴图。
'''

import json
import shutil
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbr_textures import create_cbd_curtain_material, create_stone_block_material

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


def mat(name, hex_c, metallic=0.0, roughness=0.52, glow=0.0, alpha=1.0):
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
    if alpha < 0.99:
        bsdf.inputs['Alpha'].default_value = alpha
    return m


def link(scene, name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos)
    return ob


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=False, uv_scale=0.08):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            elif ay >= ax:
                loop[uv_layer].uv = (co.x * uv_scale, co.z * uv_scale)
            else:
                loop[uv_layer].uv = (co.y * uv_scale, co.z * uv_scale)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(material)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(scene, name, data, pos, parent)


def add_box(scene, name, center, size, material, parent, bevel=0.0, rot=(0, 0, 0), uv_scale=0.08):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.35)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES')
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=False, uv_scale=uv_scale)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def add_strut(bm, p0, p1, radius, segs=6):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    if dv.length < 1e-4:
        return
    t = dv.normalized()
    ref = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
    u = ref.cross(t).normalized()
    v = t.cross(u).normalized()
    r0 = [bm.verts.new(v0 + u * (cos(k / segs * tau) * radius) + v * (sin(k / segs * tau) * radius)) for k in range(segs)]
    r1 = [bm.verts.new(v1 + u * (cos(k / segs * tau) * radius) + v * (sin(k / segs * tau) * radius)) for k in range(segs)]
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))


def export_publish(asset_id, file_stem, root, cam_offset=(80, -140, 60), lens=38):
    out, ver_str = next_version_dir(asset_id)
    bpy.context.view_layer.update()
    meshes = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    # 合并静态网格成单网格多材质，降低 Three.js DrawCall
    if len(meshes) >= 2:
        bpy.ops.object.select_all(action='DESELECT')
        for o in meshes:
            o.data.transform(o.matrix_basis)
            o.matrix_basis.identity()
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = f'{root.name}_Mesh'

    glb = out / f'{file_stem}.glb'
    bpy.ops.object.select_all(action='DESELECT')
    for o in [root, *root.children_recursive]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format='GLB',
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_normals=True,
        export_materials='EXPORT',
    )

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    ims = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    mats = sorted({m.name for o in ims for m in o.data.materials if m})
    tris = sum(len(p.vertices) - 2 for o in ims for p in o.data.polygons)
    pts = [o.matrix_world @ v.co for o in ims for v in o.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    dim = hi - lo

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.view_settings.view_transform = 'AgX'
    w = bpy.data.worlds.new('Studio')
    w.use_nodes = True
    bg = w.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.44, 0.48, 0.54, 1.0)
    bg.inputs['Strength'].default_value = 0.95
    scene.world = w

    sun_d = bpy.data.lights.new('Sun', 'SUN')
    sun_d.energy = 3.2
    sun = bpy.data.objects.new('Sun', sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Euler((radians(48), radians(15), radians(-35)))

    cd = bpy.data.cameras.new('Cam')
    cd.lens = lens
    cd.clip_end = 2500.0
    cam = bpy.data.objects.new('Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    mid = (lo + hi) * 0.5
    cam.location = mid + Vector(cam_offset)
    cam.rotation_euler = (mid - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{file_stem}-front.png')
    bpy.ops.render.render(write_still=True)

    pub_dir = REPO / 'client/public/models' / asset_id / ver_str
    pub_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb, pub_dir / 'near.glb')

    report = {
        'asset_id': asset_id,
        'version': ver_str,
        'published_path': f'/models/{asset_id}/{ver_str}/near.glb',
        'bytes': glb.stat().st_size,
        'triangles': tris,
        'meshes': len(ims),
        'materials': mats,
        'dimensions_m': [round(dim.x, 2), round(dim.y, 2), round(dim.z, 2)],
        'three_dimensions_m': [round(dim.x, 2), round(dim.z, 2), round(dim.y, 2)],
        'lowest_z_m': round(lo.z, 4),
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'DONE {asset_id} {ver_str}: {tris} tris, {glb.stat().st_size // 1024}KB, dim={report["dimensions_m"]}, lo_z={lo.z:.4f}')
    return report


def build_west_tower():
    """珠江新城西塔 IFC：流线圆角三角形超高层 + 标志性银白斜交菱形钢网骨架。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_glass = create_cbd_curtain_material('WestTowerGlass', seed=301)
    m_stone = create_stone_block_material('WestTowerStone', base_rgb=(0.76, 0.77, 0.79), seed=302)
    m_steel = mat('WestDiagridSteel', 'DCE4EC', metallic=0.68, roughness=0.30)
    m_dark = mat('WestCrownDark', '28323F', metallic=0.50, roughness=0.42)
    m_glow = mat('TowerCrownAccent', 'F6E8C8', roughness=0.25, glow=1.6)

    root = link(scene, 'WestTowerIFC')
    total_h = 192.0
    levels = 16
    segs = 18

    def tri_point(angle, radius, z):
        # 圆角等边三角形截面（IFC 标志性柔美流线轮廓），随高度先微鼓后柔和收分
        t = z / total_h
        bulge = 1.0 + 0.08 * sin(t * pi) - 0.34 * (t ** 1.45)
        r = radius * bulge * (1.0 + 0.145 * cos(3.0 * angle))
        return Vector((cos(angle) * r, sin(angle) * r, z))

    # 主幕墙塔身
    bm = bmesh.new()
    rings = []
    for i in range(levels + 1):
        z = 12.0 + (i / levels) * (total_h - 16.0)
        ring = [bm.verts.new(tri_point(k / segs * tau, 23.5, z)) for k in range(segs)]
        rings.append(ring)
    for i in range(levels):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm.faces.new(rings[-1])
    finish_bm(scene, 'WestBody', bm, m_glass, root, smooth=True, uv_scale=0.05)

    # 标志性外露银白斜交菱形钢网骨架（Diagrid）
    bm_d = bmesh.new()
    diag_levels = 8
    d_segs = 18
    for i in range(diag_levels):
        z0 = 12.0 + (i / diag_levels) * (total_h - 18.0)
        z1 = 12.0 + ((i + 1) / diag_levels) * (total_h - 18.0)
        for k in range(0, d_segs, 2):
            a0 = (k / d_segs) * tau
            a_l = ((k - 1) / d_segs) * tau
            a_r = ((k + 1) / d_segs) * tau
            p_bot = tri_point(a0, 24.0, z0)
            p_tl = tri_point(a_l, 24.0, z1)
            p_tr = tri_point(a_r, 24.0, z1)
            add_strut(bm_d, p_bot, p_tl, 0.42, segs=5)
            add_strut(bm_d, p_bot, p_tr, 0.42, segs=5)
        # 水平钢环梁
        for k in range(d_segs):
            p0 = tri_point(k / d_segs * tau, 24.0, z1)
            p1 = tri_point((k + 1) / d_segs * tau, 24.0, z1)
            add_strut(bm_d, p0, p1, 0.34, segs=5)
    finish_bm(scene, 'WestDiagrid', bm_d, m_steel, root, smooth=True)

    # 顶部斜切金属塔冠 + 夜景发光轮廓环 + 停机坪
    add_box(scene, 'CrownCore', (0, 0, total_h - 3.5), (21.0, 21.0, 7.5), m_dark, root, bevel=1.4)
    bm_g = bmesh.new()
    for k in range(segs):
        p0 = tri_point(k / segs * tau, 23.6, total_h - 4.0)
        p1 = tri_point((k + 1) / segs * tau, 23.6, total_h - 4.0)
        add_strut(bm_g, p0, p1, 0.52, segs=5)
    finish_bm(scene, 'WestCrownGlow', bm_g, m_glow, root, smooth=True)

    # 挑高 12m 干挂石材大堂裙楼与入口雨棚
    add_box(scene, 'WestPodium', (0, 0, 6.0), (54.0, 48.0, 12.0), m_stone, root, bevel=0.5, uv_scale=0.12)
    add_box(scene, 'WestLobbyGlass', (0, -24.1, 5.4), (30.0, 0.5, 9.6), m_glass, root)
    add_box(scene, 'WestCanopy', (0, -27.5, 6.6), (26.0, 7.0, 0.48), m_steel, root, bevel=0.08)

    return export_publish('gz-landmark-west-tower', 'west-tower', root, cam_offset=(145, -240, 85), lens=38)


def build_east_tower():
    """珠江新城东塔 CTF（周大福金融中心）：经典四级阶梯错落收分 + 暖银竖向陶土肋条。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_glass = create_cbd_curtain_material('EastTowerGlass', seed=401)
    m_stone = create_stone_block_material('EastTowerStone', base_rgb=(0.82, 0.80, 0.77), seed=402)
    m_fin = mat('EastCeramicFin', 'DFDBD2', metallic=0.18, roughness=0.44)
    m_louver = mat('EastMechLouver', '303844', metallic=0.45, roughness=0.50)
    m_glow = mat('TowerCrownAccent', 'FFE8BE', roughness=0.22, glow=1.6)

    root = link(scene, 'EastTowerCTF')

    # 四级经典阶梯收分塔体（总高 212m，每级错落偏心退台）
    tiers = [
        # (cx, cy, w, d, z0, z1)
        (0.0, 0.0, 42.0, 42.0, 14.0, 118.0),
        (-3.0, 2.0, 35.0, 36.0, 118.0, 156.0),
        (2.5, -2.5, 29.0, 30.0, 156.0, 188.0),
        (5.5, 1.5, 22.0, 23.0, 188.0, 212.0),
    ]
    for idx, (cx, cy, w, d, z0, z1) in enumerate(tiers):
        h = z1 - z0
        zc = (z0 + z1) * 0.5
        add_box(scene, f'EastTier_{idx}', (cx, cy, zc), (w, d, h), m_glass, root, bevel=0.35, uv_scale=0.05)
        # 避难机电百叶带
        add_box(scene, f'EastMech_{idx}', (cx, cy, z0 + 2.2), (w + 0.25, d + 0.25, 3.8), m_louver, root)
        # 退台顶部发光轮廓与玻璃护栏
        add_box(scene, f'EastGlow_{idx}', (cx, cy, z1 - 0.6), (w + 0.5, d + 0.5, 1.0), m_glow, root)

        # 东塔标志性竖向陶土金属肋条（四面等距排布）
        rib_step = 4.6
        nx = max(3, int(w // rib_step))
        for k in range(nx + 1):
            rx = cx - w * 0.5 + (k / nx) * w
            add_box(scene, f'RibF_{idx}_{k}', (rx, cy - d * 0.5 - 0.22, zc), (0.55, 0.55, h), m_fin, root)
            add_box(scene, f'RibB_{idx}_{k}', (rx, cy + d * 0.5 + 0.22, zc), (0.55, 0.55, h), m_fin, root)
        ny = max(3, int(d // rib_step))
        for k in range(1, ny):
            ry = cy - d * 0.5 + (k / ny) * d
            add_box(scene, f'RibL_{idx}_{k}', (cx - w * 0.5 - 0.22, ry, zc), (0.55, 0.55, h), m_fin, root)
            add_box(scene, f'RibR_{idx}_{k}', (cx + w * 0.5 + 0.22, ry, zc), (0.55, 0.55, h), m_fin, root)

    # 挑高 14m 现代商业裙楼与雨棚
    add_box(scene, 'EastPodium', (0, 0, 7.0), (56.0, 52.0, 14.0), m_stone, root, bevel=0.5, uv_scale=0.12)
    add_box(scene, 'EastLobbyGlass', (0, -26.1, 6.2), (34.0, 0.5, 10.6), m_glass, root)
    add_box(scene, 'EastCanopy', (0, -29.6, 7.2), (28.0, 7.2, 0.52), m_fin, root, bevel=0.08)

    return export_publish('gz-landmark-east-tower', 'east-tower', root, cam_offset=(155, -265, 95), lens=38)


def build_guangzhou_bridge():
    """广州大桥（中桥）：宽阔双幅预应力连续箱梁结构、经典 V 型桥墩与中分带双臂花瓣高杆路灯。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_conc = create_stone_block_material('GzBridgeConcrete', base_rgb=(0.74, 0.75, 0.76), seed=501)
    m_rail = mat('GzBridgeRailSilver', 'D2D9E0', metallic=0.62, roughness=0.34)
    m_lamp_pole = mat('GzBridgeLampPole', '5A6674', metallic=0.55, roughness=0.40)
    m_lamp_glow = mat('GzBridgeLampGlow', 'FFF0C8', roughness=0.20, glow=2.0)
    m_accent = mat('GzBridgeArchBlue', '3A6C8F', metallic=0.35, roughness=0.42)

    root = link(scene, 'GuangzhouBridgeMain')
    span_len = 220.0
    width = 24.6
    # 按 bridgeDeckY(z, 9.2) 同款平滑拱形曲线生成主梁侧腹板、V 型桥墩与中分带灯柱（不盖住程序化沥青路面）
    peak = 9.2

    def deck_y(ly):
        # ly in [-126, 126]
        t = (ly + 126.0) / 252.0
        if t <= 0.0 or t >= 1.0:
            return 0.0
        return (sin(t * pi) ** 1.35) * peak

    # 1. 左右两侧预应力弧形箱梁边缘裙板 + 特色装饰蓝灰腰带 + 银灰防撞金属栏杆
    segs = 28
    for side in (-1, 1):
        sx = side * (width * 0.5 + 0.45)
        for i in range(segs):
            y0 = -span_len * 0.5 + (i / segs) * span_len
            y1 = -span_len * 0.5 + ((i + 1) / segs) * span_len
            ym = (y0 + y1) * 0.5
            z0, z1 = deck_y(y0), deck_y(y1)
            zm = (z0 + z1) * 0.5
            sl = y1 - y0 + 0.15
            pitch = radians(0) if abs(y1 - y0) < 1e-4 else (z1 - z0) / (y1 - y0)
            # 箱梁外侧混凝土腹板（位于桥面下方）
            add_box(scene, f'Girder_{side}_{i}', (sx - side * 0.4, ym, zm - 1.35), (1.1, sl, 2.3), m_conc, root, rot=(pitch, 0, 0))
            # 外侧特色蓝灰饰条
            add_box(scene, f'Trim_{side}_{i}', (sx + side * 0.18, ym, zm - 0.55), (0.16, sl, 0.42), m_accent, root, rot=(pitch, 0, 0))
            # 顶部两道金属防撞护栏横杆
            add_box(scene, f'RailTop_{side}_{i}', (sx, ym, zm + 1.18), (0.18, sl, 0.14), m_rail, root, rot=(pitch, 0, 0))
            add_box(scene, f'RailMid_{side}_{i}', (sx, ym, zm + 0.68), (0.14, sl, 0.12), m_rail, root, rot=(pitch, 0, 0))
            if i % 2 == 0:
                add_box(scene, f'Post_{side}_{i}', (sx, ym, zm + 0.62), (0.20, 0.20, 1.24), m_rail, root)

    # 2. 4 座经典 V 型分叉大跨江桥墩（精准扎入江底，Z=0 落地基准在江面 -3.2m 以上由外部坐标定位）
    for py in (-78.0, -26.0, 26.0, 78.0):
        zy = deck_y(py)
        pier_top = zy - 2.3
        # 底部承台
        add_box(scene, f'PierBase_{py:.0f}', (0, py, -2.6), (22.0, 5.2, 2.4), m_conc, root, bevel=0.25)
        # V 型双斜腿（三组横向排布）
        bm_p = bmesh.new()
        for px in (-8.2, 0.0, 8.2):
            add_strut(bm_p, (px, py, -1.6), (px, py - 3.6, pier_top), 1.05, segs=8)
            add_strut(bm_p, (px, py, -1.6), (px, py + 3.6, pier_top), 1.05, segs=8)
        finish_bm(scene, f'PierV_{py:.0f}', bm_p, m_conc, root, smooth=True)
        # 顶帽横梁
        add_box(scene, f'PierCap_{py:.0f}', (0, py, pier_top), (23.6, 8.2, 1.3), m_conc, root, bevel=0.18)

    # 3. 桥面中分带双臂花瓣造型路灯（每 28m 一座）
    for ly in (-84.0, -56.0, -28.0, 0.0, 28.0, 56.0, 84.0):
        zy = deck_y(ly)
        add_box(scene, f'MedCurb_{ly:.0f}', (0, ly, zy + 0.28), (0.55, 2.2, 0.56), m_conc, root, bevel=0.08)
        bm_l = bmesh.new()
        add_strut(bm_l, (0, ly, zy + 0.5), (0, ly, zy + 7.6), 0.14, segs=8)
        for sx in (-1, 1):
            add_strut(bm_l, (0, ly, zy + 7.1), (sx * 1.4, ly, zy + 8.1), 0.08, segs=6)
            add_strut(bm_l, (sx * 1.4, ly, zy + 8.1), (sx * 2.5, ly, zy + 8.3), 0.07, segs=6)
        finish_bm(scene, f'LampPole_{ly:.0f}', bm_l, m_lamp_pole, root, smooth=True)
        for sx in (-1, 1):
            add_box(scene, f'LampHead_{ly:.0f}_{sx}', (sx * 2.55, ly, zy + 8.18), (0.78, 0.34, 0.16), m_lamp_glow, root, bevel=0.03)

    return export_publish('gz-landmark-bridge-guangzhou', 'bridge-guangzhou', root, cam_offset=(95, -135, 38), lens=36)


def build_pearl_boat():
    """珠江夜游双层观光游轮（沿 +X 航向建模或按标准 -Y，这里按 -Y 船艏方便统一朝向旋转）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_hull = mat('BoatHullWhite', 'ECEAE3', roughness=0.38)
    m_stripe = mat('BoatStripeNavy', '1C3E66', roughness=0.40)
    m_deck = mat('BoatDeckWood', '8A6B4F', roughness=0.72)
    m_glass = mat('BoatGlassDark', '1B2A38', metallic=0.25, roughness=0.14)
    m_rail = mat('BoatRailChrome', 'D8DFE6', metallic=0.80, roughness=0.25)
    m_glow = mat('BoatNightGold', 'FFD88A', roughness=0.22, glow=2.4)

    root = link(scene, 'PearlRiverCruiseBoat')

    # 流线船体（长 24m，宽 6.8m，船艏朝 -Y）
    bm = bmesh.new()
    # 沿 Y 轴放样船体断面
    stations = [
        # (y, half_w_bot, half_w_top, z_bot, z_top)
        (-12.2, 0.12, 0.30, 0.45, 2.35),
        (-9.6, 1.55, 2.25, 0.0, 2.25),
        (-5.0, 2.85, 3.35, 0.0, 2.15),
        (5.5, 2.95, 3.40, 0.0, 2.15),
        (10.8, 2.55, 3.05, 0.15, 2.20),
        (12.0, 2.10, 2.65, 0.35, 2.25),
    ]
    rings = []
    for y, wb, wt, zb, zt in stations:
        ring = [
            bm.verts.new(Vector((-wb, y, zb))),
            bm.verts.new(Vector((wb, y, zb))),
            bm.verts.new(Vector((wt, y, zt))),
            bm.verts.new(Vector((-wt, y, zt))),
        ]
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    finish_bm(scene, 'BoatHull', bm, m_hull, root, smooth=True)

    # 水线深蓝腰带与船舷金光灯带（严丝合缝贴合船体中段，不伸出流线船艏）
    add_box(scene, 'WaterStripe', (0, 2.0, 0.55), (5.92, 16.4, 0.44), m_stripe, root, bevel=0.06)
    add_box(scene, 'MainDeck', (0, 1.8, 2.18), (5.85, 16.8, 0.14), m_deck, root)
    add_box(scene, 'HullGlowL', (-3.28, 1.8, 2.08), (0.10, 15.8, 0.14), m_glow, root)
    add_box(scene, 'HullGlowR', (3.28, 1.8, 2.08), (0.10, 15.8, 0.14), m_glow, root)

    # 一层全景玻璃客舱
    add_box(scene, 'Cabin1Glass', (0, 0.6, 3.35), (5.5, 14.8, 2.15), m_glass, root, bevel=0.14)
    add_box(scene, 'Cabin1Roof', (0, 0.4, 4.52), (6.0, 16.4, 0.28), m_hull, root, bevel=0.08)
    add_box(scene, 'Cabin1Glow', (0, 0.4, 4.52), (6.12, 16.52, 0.12), m_glow, root)

    # 二层贵宾观景舱 + 船艏流线驾驶室
    add_box(scene, 'Cabin2Glass', (0, 1.8, 5.60), (4.6, 10.6, 1.95), m_glass, root, bevel=0.14)
    add_box(scene, 'BridgeHouse', (0, -4.4, 5.45), (3.8, 3.2, 1.65), m_hull, root, bevel=0.22)
    add_box(scene, 'BridgeWindow', (0, -5.95, 5.65), (3.1, 0.25, 0.85), m_glass, root)
    add_box(scene, 'Cabin2Roof', (0, 1.6, 6.68), (5.0, 11.4, 0.24), m_hull, root, bevel=0.08)
    add_box(scene, 'Cabin2Glow', (0, 1.6, 6.68), (5.12, 11.52, 0.12), m_glow, root)

    # 顶层观景甲板围栏与灯柱
    for sx in (-2.35, 2.35):
        add_box(scene, f'TopRail_{sx:.1f}', (sx, 1.6, 7.45), (0.08, 10.8, 0.08), m_rail, root)
        for ry in (-3.6, -1.0, 1.6, 4.2, 6.8):
            add_box(scene, f'TopPost_{sx:.1f}_{ry:.1f}', (sx, ry, 7.12), (0.08, 0.08, 0.72), m_rail, root)

    return export_publish('gz-prop-pearl-boat', 'pearl-boat', root, cam_offset=(-18, -22, 9), lens=42)


def main():
    results = [
        build_west_tower(),
        build_east_tower(),
        build_guangzhou_bridge(),
        build_pearl_boat(),
    ]
    (REPO / '.data/art/_batch2a_summary.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 2A COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
