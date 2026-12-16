'''在 Blender 后台生成广州岭南通用行道树三件套（gz-trees-lingnan）。

产出三款独立低多边形半写实 GLB（专供 client/drive3d InstancedMesh 全城合批复用，单棵 <= 1,800 面）：
- tree-banyan.glb：细叶榕（老西关 / 石牌东浓荫老树，带板根、分支、气根与分层叶簇）
- tree-kapok.glb：红花木棉（广州市花，挺拔直干、轮生水平枝、深绿枝叶点缀克制朱红花簇）
- tree-palm.glb：大王椰棕榈（珠江新城 / 花城广场 / 滨江大道，灰白鼓腹树干、翠绿叶鞘与 12 片羽状弯叶）
所有树种原点均位于树干底面中心 (0, 0, 0)，最低点 Z = 0。
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-trees-lingnan'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def material(name, hex_color, roughness=0.88):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = 0.0
    shader.inputs['Roughness'].default_value = roughness
    return mat


bark_banyan = material('Banyan bark', '594D43', roughness=0.92)
bark_kapok = material('Kapok bark', '6B655D', roughness=0.90)
bark_palm = material('Palm trunk grey', '9D9B93', roughness=0.88)
palm_sheath = material('Palm crownshaft', '467848', roughness=0.68)
leaf_deep = material('Lingnan deep green', '2A583E', roughness=0.84)
leaf_mid = material('Lingnan mid green', '386D4B', roughness=0.82)
leaf_palm = material('Palm frond green', '346B43', roughness=0.76)
kapok_red = material('Kapok blossom red', 'B83E2F', roughness=0.78)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.15
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent)


def tapered_tube(name, pts_radii, mat, parent, segs=8):
    """沿 (Vector, radius) 路径生成平滑树干或树枝。"""
    rings = []
    pts = [Vector(p) for p, _ in pts_radii]
    for i, (p, r) in enumerate(pts_radii):
        pv = Vector(p)
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((1.0, 0.0, 0.0)) if abs(t.x) < 0.85 else Vector((0.0, 1.0, 0.0))
        u = (ref - ref.dot(t) * t).normalized()
        v = t.cross(u).normalized()
        ring = []
        for j in range(segs):
            a = tau * j / segs
            ring.append(tuple(pv + r * (cos(a) * u + sin(a) * v)))
        rings.append(ring)

    verts = [v for r in rings for v in r]
    faces = []
    for k in range(len(rings) - 1):
        a, b = k * segs, (k + 1) * segs
        for i in range(segs):
            ni = (i + 1) % segs
            faces.append((a + i, a + ni, b + ni, b + i))
    # 顶底封口
    faces.append(tuple(reversed(range(segs))))
    faces.append(tuple(range((len(rings) - 1) * segs, len(rings) * segs)))
    return make_mesh(name, verts, faces, mat, parent, smooth=True)


def organic_cluster(name, center, radii, seed, mat, parent, lat=6, lon=10):
    """构建带柔和凹凸起伏的自然蓬松叶簇（避免扁平飞碟棱角）。"""
    cx, cy, cz = center
    rx, ry, rz = radii
    verts = [(cx, cy, cz - rz * 0.92)]
    for j in range(1, lat):
        phi = pi * j / lat - pi * 0.5
        cp, sp = cos(phi), sin(phi)
        for i in range(lon):
            th = tau * i / lon
            ct, st = cos(th), sin(th)
            n = 1.0 + 0.14 * sin(th * 3.0 + seed) * cp + 0.08 * cos(phi * 3.0 + seed * 1.7)
            verts.append((cx + rx * cp * ct * n, cy + ry * cp * st * n, cz + rz * sp * n))
    verts.append((cx, cy, cz + rz * 0.96))

    faces = []
    for i in range(lon):
        ni = (i + 1) % lon
        faces.append((0, 1 + ni, 1 + i))
    for j in range(lat - 2):
        r0 = 1 + j * lon
        r1 = 1 + (j + 1) * lon
        for i in range(lon):
            ni = (i + 1) % lon
            faces.append((r0 + i, r0 + ni, r1 + ni, r1 + i))
    top_idx = len(verts) - 1
    top_ring = 1 + (lat - 2) * lon
    for i in range(lon):
        ni = (i + 1) % lon
        faces.append((top_idx, top_ring + i, top_ring + ni))
    return make_mesh(name, verts, faces, mat, parent, smooth=True)


def build_banyan(parent):
    """1. 细叶榕：粗壮树干 + 精准落地板根 + 斜伸主枝 + 垂落气根 + 14 团错落浓荫叶簇（高 ~8.6m）。"""
    tapered_tube('Banyan_Trunk', [
        ((0.0, 0.0, 0.0), 0.54),
        ((0.04, -0.02, 1.3), 0.44),
        ((0.08, 0.05, 2.7), 0.39),
        ((0.02, 0.08, 4.1), 0.32),
    ], bark_banyan, parent, segs=8)

    # 三条支撑板根（起点抬高半半径保证最低点严格 >= 0）
    for k in range(3):
        a = radians(k * 120 + 25)
        tapered_tube(f'Banyan_Root_{k}', [
            ((0.68 * cos(a), 0.68 * sin(a), 0.14), 0.13),
            ((0.40 * cos(a), 0.40 * sin(a), 0.50), 0.18),
            ((0.14 * cos(a), 0.14 * sin(a), 1.10), 0.22),
        ], bark_banyan, parent, segs=6)

    branches = [
        (0, (0.04, 0.06, 3.3), (1.35, 0.65, 4.7), (2.25, 1.05, 5.65)),
        (1, (0.04, 0.06, 3.5), (-1.25, 0.85, 4.85), (-2.15, 1.30, 5.85)),
        (2, (0.04, 0.06, 3.4), (-1.10, -1.15, 4.75), (-1.85, -1.90, 5.70)),
        (3, (0.04, 0.06, 3.6), (1.15, -1.05, 4.95), (1.95, -1.75, 5.95)),
    ]
    for idx, p0, p1, p2 in branches:
        tapered_tube(f'Banyan_Branch_{idx}', [(p0, 0.24), (p1, 0.16), (p2, 0.09)], bark_banyan, parent, segs=6)
        rx, ry, rz = p1
        tapered_tube(f'Banyan_AerialRoot_{idx}', [
            ((rx, ry, rz), 0.032),
            ((rx * 0.94, ry * 0.94, rz - 1.35), 0.022),
            ((rx * 0.90, ry * 0.90, rz - 2.65), 0.015),
        ], bark_banyan, parent, segs=5)

    # 13 团大小错落的浓荫蓬松圆叶簇，自然融合出宽大岭南老榕树华盖
    clusters = [
        ((0.0, 0.0, 7.25), (1.95, 1.90, 1.45), 0.4, leaf_mid),
        ((1.55, 0.55, 6.75), (1.55, 1.45, 1.25), 1.1, leaf_mid),
        ((-1.45, 0.75, 6.85), (1.60, 1.50, 1.30), 2.0, leaf_mid),
        ((2.35, 1.05, 5.85), (1.45, 1.40, 1.15), 2.8, leaf_deep),
        ((-2.30, 1.25, 5.95), (1.50, 1.45, 1.20), 3.6, leaf_deep),
        ((-1.95, -1.75, 5.85), (1.55, 1.50, 1.20), 4.4, leaf_deep),
        ((1.95, -1.65, 6.00), (1.50, 1.45, 1.20), 5.2, leaf_deep),
        ((0.20, 2.05, 6.20), (1.45, 1.40, 1.15), 6.0, leaf_mid),
        ((-0.20, -1.95, 6.25), (1.45, 1.40, 1.15), 6.8, leaf_mid),
        ((0.95, -0.85, 6.95), (1.35, 1.30, 1.15), 7.5, leaf_mid),
        ((-0.95, -0.95, 6.90), (1.35, 1.30, 1.15), 8.2, leaf_deep),
        ((2.65, -0.45, 5.55), (1.20, 1.15, 0.98), 9.0, leaf_deep),
        ((-2.55, -0.35, 5.65), (1.20, 1.15, 0.98), 9.7, leaf_deep),
    ]
    for i, (c, rad, sd, m) in enumerate(clusters):
        organic_cluster(f'Banyan_Canopy_{i}', c, rad, sd, m, parent, lat=5, lon=8)


def build_kapok(parent):
    """2. 红花木棉：挺拔笔直主干 + 两层轮生水平枝 + 蓬松错落叶簇与枝头分散朱红木棉花（高 ~10.4m）。"""
    tapered_tube('Kapok_Trunk', [
        ((0.0, 0.0, 0.0), 0.44),
        ((0.0, 0.0, 2.2), 0.34),
        ((0.0, 0.0, 5.2), 0.27),
        ((0.0, 0.0, 7.8), 0.19),
        ((0.0, 0.0, 9.4), 0.10),
    ], bark_kapok, parent, segs=8)

    tiers = [
        (5.4, 2.65, 4, 18),
        (7.5, 2.05, 4, 62),
    ]
    c_idx = 0
    for tz, reach, count, offset_deg in tiers:
        for k in range(count):
            a = radians(offset_deg + k * (360.0 / count))
            ca, sa = cos(a), sin(a)
            p1 = (reach * 0.55 * ca, reach * 0.55 * sa, tz + 0.25)
            p2 = (reach * ca, reach * sa, tz + 0.65)
            tapered_tube(f'Kapok_Branch_{c_idx}', [
                ((0.0, 0.0, tz), 0.13),
                (p1, 0.095),
                (p2, 0.052),
            ], bark_kapok, parent, segs=5)
            # 每根枝上错落两组圆润叶簇 + 外缘多朵分散朱红木棉花
            organic_cluster(
                f'Kapok_LeafA_{c_idx}',
                (p2[0] * 0.88, p2[1] * 0.88, p2[2] + 0.32),
                (1.15, 1.10, 0.88),
                c_idx * 1.4,
                leaf_mid if c_idx % 2 == 0 else leaf_deep,
                parent,
                lat=5,
                lon=8,
            )
            organic_cluster(
                f'Kapok_LeafB_{c_idx}',
                (p2[0] * 1.12 - sa * 0.45, p2[1] * 1.12 + ca * 0.45, p2[2] + 0.18),
                (0.88, 0.85, 0.72),
                c_idx * 2.3,
                leaf_deep,
                parent,
                lat=4,
                lon=7,
            )
            for f_off, dz, r_fl in [((0.28 * ca, 0.28 * sa), 0.68, 0.34), ((-0.45 * sa, 0.45 * ca), 0.48, 0.28)]:
                organic_cluster(
                    f'Kapok_Flower_{c_idx}_{r_fl}',
                    (p2[0] + f_off[0], p2[1] + f_off[1], p2[2] + dz),
                    (r_fl, r_fl, r_fl * 0.82),
                    c_idx * 3.1 + dz,
                    kapok_red,
                    parent,
                    lat=4,
                    lon=6,
                )
            c_idx += 1

    organic_cluster('Kapok_CrownTopA', (0.0, 0.0, 9.35), (1.38, 1.32, 1.05), 9.1, leaf_mid, parent, lat=5, lon=8)
    organic_cluster('Kapok_CrownTopB', (-0.65, 0.45, 9.05), (1.05, 1.00, 0.85), 9.8, leaf_deep, parent, lat=5, lon=8)
    for fx, fy, fz in [(0.55, -0.45, 9.85), (-0.52, -0.35, 9.75), (0.12, 0.62, 9.92)]:
        organic_cluster(f'Kapok_TopFl_{fx}', (fx, fy, fz), (0.34, 0.32, 0.28), fx * 10.0, kapok_red, parent, lat=4, lon=6)


def build_palm(parent):
    """3. 大王椰棕榈：经典鼓腹灰白环纹笔直树干 + 翠绿叶鞘颈 + 12 片羽状弧弯棕榈叶（高 ~10.8m）。"""
    # 大王椰标志性瓶状鼓腹灰白树干（Z = 0 ~ 7.6m）
    tapered_tube('Palm_Trunk', [
        ((0.0, 0.0, 0.0), 0.42),
        ((0.0, 0.0, 1.2), 0.34),
        ((0.0, 0.0, 3.0), 0.37),  # 经典中段微鼓腹轮廓
        ((0.0, 0.0, 5.4), 0.30),
        ((0.0, 0.0, 7.6), 0.22),
    ], bark_palm, parent, segs=9)

    # 顶部光滑翠绿叶鞘颈（Z = 7.55 ~ 9.15m）
    tapered_tube('Palm_Sheath', [
        ((0.0, 0.0, 7.55), 0.24),
        ((0.0, 0.0, 8.35), 0.25),
        ((0.0, 0.0, 9.15), 0.21),
    ], palm_sheath, parent, segs=9)

    # 12 片分层拱弯的羽状大棕榈叶（上层 5 片微扬，下层 7 片优雅弧垂）
    frond_layers = [
        (9.05, 7, 0.0, 2.75, 0.72, -0.58),   # 外层舒展下垂大叶
        (9.18, 5, 36.0, 2.25, 1.35, 0.25),   # 上层挺拔微扬新叶
    ]
    f_idx = 0
    for fz, count, phase_deg, span, peak_dz, end_dz in frond_layers:
        for k in range(count):
            a = radians(phase_deg + k * (360.0 / count))
            ca, sa = cos(a), sin(a)
            # 沿叶轴 6 段构造 V 型折面羽毛叶片（低面数却极其舒展飘逸）
            verts = []
            faces = []
            steps = 6
            for s in range(steps + 1):
                t = s / float(steps)
                dist = t * span
                # 抛物弧形拱起后自然垂落
                z_cur = fz + 4.0 * peak_dz * t * (1.0 - t) + end_dz * (t ** 1.6)
                # 叶片宽度两端窄、中段饱满
                hw = 0.46 * sin(pi * (t ** 0.75)) + 0.04 * (1.0 - t)
                droop = 0.14 * sin(pi * t)
                cx_p, cy_p = dist * ca, dist * sa
                # 横向垂直向量 (-sa, ca)
                lx, ly = -sa * hw, ca * hw
                # 三点形成 V 型折面（左缘、叶脊、右缘），受光自然立体
                verts.append((cx_p + lx, cy_p + ly, z_cur - droop))
                verts.append((cx_p, cy_p, z_cur + 0.03))
                verts.append((cx_p - lx, cy_p - ly, z_cur - droop))
                if s > 0:
                    p = (s - 1) * 3
                    c = s * 3
                    faces.append((p + 0, p + 1, c + 1, c + 0))
                    faces.append((p + 1, p + 2, c + 2, c + 1))
            # 双面加微底面或保留清晰折面
            ob = make_mesh(f'Palm_Frond_{f_idx}', verts, faces, leaf_palm, parent, smooth=False)
            # 同时补背面三角形避免仰视看穿（Three.js 默认背面剔除）
            back_faces = [tuple(reversed(f)) for f in faces]
            ob_back = make_mesh(f'Palm_FrondBack_{f_idx}', verts, back_faces, leaf_deep, parent, smooth=False)
            f_idx += 1


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def export_single_tree(root_name, filename, builder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    # 重建材质（因为清空了场景）
    global bark_banyan, bark_kapok, bark_palm, palm_sheath, leaf_deep, leaf_mid, leaf_palm, kapok_red
    bark_banyan = material('Banyan bark', '594D43', roughness=0.92)
    bark_kapok = material('Kapok bark', '6B655D', roughness=0.90)
    bark_palm = material('Palm trunk grey', '9D9B93', roughness=0.88)
    palm_sheath = material('Palm crownshaft', '467848', roughness=0.68)
    leaf_deep = material('Lingnan deep green', '2A583E', roughness=0.84)
    leaf_mid = material('Lingnan mid green', '386D4B', roughness=0.82)
    leaf_palm = material('Palm frond green', '346B43', roughness=0.76)
    kapok_red = material('Kapok blossom red', 'B83E2F', roughness=0.78)

    root = link(root_name)
    builder(root)
    bpy.context.view_layer.update()

    # 保存独立可编辑源件
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{filename}.blend'))

    # 合并成单个 Mesh 供游戏 InstancedMesh 单 Draw Call 批量渲染
    mesh_parts = [ob for ob in root.children if ob.type == 'MESH']
    for ob in mesh_parts:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(mesh_parts)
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

    # 重导入 GLB 收集准确指标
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
    'trees': {
        'banyan': export_single_tree('TreeBanyan', 'tree-banyan', build_banyan),
        'kapok': export_single_tree('TreeKapok', 'tree-kapok', build_kapok),
        'palm': export_single_tree('TreePalm', 'tree-palm', build_palm),
    },
}
(out / 'asset.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
print('LingnanTrees output:', out, flush=True)

# 重新导入三个 GLB 并排摆放渲染岭南三树对照图 lineup.png
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'

for fname, tx in [('tree-banyan.glb', -7.2), ('tree-kapok.glb', 0.0), ('tree-palm.glb', 7.2)]:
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
bg.inputs['Color'].default_value = (0.64, 0.68, 0.72, 1.0)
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
floor.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
floor.materials.append(material('Backdrop', 'C8CCD0', roughness=0.90))
floor_ob = bpy.data.objects.new('Backdrop', floor)
scene.collection.objects.link(floor_ob)
floor_ob.is_shadow_catcher = True

for name, pos, energy, size, color in [
    ('SunKey', (14.0, -18.0, 22.0), 12000, 10.0, (1.0, 0.97, 0.92)),
    ('SkyFill', (-15.0, -14.0, 14.0), 5000, 12.0, (0.90, 0.95, 1.0)),
    ('Rim', (-8.0, 18.0, 16.0), 4200, 10.0, (0.93, 0.96, 1.0)),
]:
    lamp = bpy.data.lights.new(name, 'AREA')
    lamp.energy, lamp.size, lamp.color = energy, size, color
    ob = bpy.data.objects.new(name, lamp)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector((0, 0, 5.2)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

cam_data = bpy.data.cameras.new('Camera')
cam_data.type = 'PERSP'
cam_data.lens = 48
cam = bpy.data.objects.new('Camera', cam_data)
scene.collection.objects.link(cam)
# 拉远机位确保三棵树（含 10.6m 大王椰顶叶）完整居中出镜无裁切
cam.location = Vector((0.0, -31.5, 6.2))
cam.rotation_euler = (Vector((0.0, 0.0, 5.4)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam

scene.render.filepath = str(out / 'lineup.png')
bpy.ops.render.render(write_still=True)

cam.location = Vector((14.5, -27.0, 15.5))
cam.rotation_euler = (Vector((0.0, 0.0, 5.2)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = str(out / 'angle.png')
bpy.ops.render.render(write_still=True)
