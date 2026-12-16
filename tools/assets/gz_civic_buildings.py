'''在 Blender 后台照参考图生成广州 3 座网约车高客流地标建筑 GLB：
1. gz-bldg-mall-tianhe  （天河城/珠城五层现代商业综合体裙楼：干挂暖米石材+蓝灰幕墙+大入口雨棚+两块空白广告灯箱 SignLeft/SignRight）
2. gz-bldg-village-gate （广州城中村经典四柱三间岭南牌坊：青灰石柱座+米黄柱身+翠绿琉璃筒瓦翘角飞檐+深蓝无字匾额 Sign）
3. gz-bldg-metro-exit   （广州地铁站现代弧形玻璃钢构出入口亭：银灰弧肋+淡青玻璃+深红无字长条指示带 Sign+花岗岩台阶与下行栏杆）

严格遵循 docs/blender-agent-guide.md：米制、正面 -Y、精准接地 Z = 0、动态文字面独立留白挂点。
'''

import json
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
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


def _pack(name, rgb, cs='sRGB'):
    h, w, c = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :c] = rgb
    img = bpy.data.images.new(name, width=w, height=h, alpha=(c == 4))
    img.colorspace_settings.name = cs
    img.pixels.foreach_set(np.flipud(np.clip(rgba, 0, 1)).ravel())
    img.pack()
    return img


def mat_stone_pbr(name, base_hex, grout_hex, cols=4, rows=6, roughness=0.62):
    """干挂暖米灰石材/花岗岩分缝 PBR 贴图。"""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    rng = np.random.default_rng(abs(hash(name)) % (2 ** 32))
    ci = np.floor(xx * cols).astype(np.int32)
    ri = np.floor(yy * rows).astype(np.int32)
    tile_var = rng.uniform(0.93, 1.05, (rows + 1, cols + 1)).astype(np.float32)[ri, ci]
    gx = np.minimum((xx * cols) % 1.0, 1.0 - ((xx * cols) % 1.0))
    gy = np.minimum((yy * rows) % 1.0, 1.0 - ((yy * rows) % 1.0))
    grout = np.clip((0.018 - np.minimum(gx, gy)) / 0.018, 0.0, 1.0)
    c0 = np.array([int(base_hex[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)
    cg = np.array([int(grout_hex[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)
    col = c0[None, None, :] * tile_var[:, :, None] * (1.0 - grout[:, :, None]) + cg[None, None, :] * grout[:, :, None]

    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Roughness'].default_value = roughness
    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = _pack(f'{name}_C', col, 'sRGB')
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
    return m


def mat(name, hex_c, metallic=0.0, roughness=0.45, alpha=1.0, glow=0.0, clearcoat=0.0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_c[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    m.diffuse_color = (*rgba[:3], alpha)
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if clearcoat > 0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = clearcoat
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
        ob.empty_display_size = 0.4
        bpy.context.view_layer.update()
    return ob


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=False, uv_scale=0.25):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not bm.loops.layers.uv:
        uv_l = bm.loops.layers.uv.new('UVMap')
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * uv_scale, co.y * uv_scale
                elif ax >= ay:
                    u, v = co.y * uv_scale, co.z * uv_scale
                else:
                    u, v = co.x * uv_scale, co.z * uv_scale
                loop[uv_l].uv = (u, v)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(material)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(scene, name, data, pos, parent)


def box(scene, name, center, size, material, parent, bevel=0.0, rot=(0, 0, 0), uv_scale=0.25):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.36)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES')
    ob = finish_bm(scene, name, bm, material, parent, pos=center, uv_scale=uv_scale)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def make_uv_plane(scene, name, pos, w, h, material, parent, rot_z=0.0):
    verts = [(-w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, -h * 0.5), (w * 0.5, 0.0, h * 0.5), (-w * 0.5, 0.0, h * 0.5)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], [(0, 1, 2, 3)])
    data.materials.append(material)
    uv = data.uv_layers.new(name='UVMap')
    for li, c in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv.data[li].uv = c
    data.update()
    ob = link(scene, name, data, pos, parent)
    ob.rotation_euler.z = rot_z
    return ob


def export_verify_render(asset_id, file_stem, root, cam_dir, cam_aim, lens=42):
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

    direct_m = [o for o in root.children if o.type == 'MESH']
    if len(direct_m) >= 2:
        for o in direct_m:
            o.data.transform(o.matrix_basis)
            o.matrix_basis = Matrix.Identity(4)
        select(direct_m)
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

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.72, 0.75, 0.78, 1.0)
    bg.inputs['Strength'].default_value = 0.80
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 18
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.image_settings.file_format = 'PNG'

    aim = Vector(cam_aim)
    dist = Vector(cam_dir).length
    for name, pos, energy, size in [
        ('Key', aim + Vector((dist * 0.7, -dist * 0.8, dist * 0.85)), dist * dist * 7.5, dist * 0.45),
        ('Fill', aim + Vector((-dist * 0.8, -dist * 0.5, dist * 0.55)), dist * dist * 3.8, dist * 0.5),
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
    cam.data.clip_end = 1000.0
    scene.camera = cam

    scene.render.filepath = str(out / 'front.png')
    bpy.ops.render.render(write_still=True)


# ===========================================================================
# 1. gz-bldg-mall-tianhe（天河城/珠城五层商业综合体裙楼：28m × 22m × 22m）
# ===========================================================================
def build_mall_tianhe():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_stone = mat_stone_pbr('MallWarmStone', 'D5CAB8', 'ABA190', cols=4, rows=6, roughness=0.58)
    m_glass = mat('MallCurtainGlass', '55758E', metallic=0.28, roughness=0.09, clearcoat=0.82)
    m_lobby = mat('MallWarmLobby', 'F0CF97', roughness=0.22, glow=0.95)
    m_alu = mat('MallSilverAlu', 'B2B8C0', metallic=0.78, roughness=0.28)
    m_mullion = mat('MallMullionDark', '30363F', metallic=0.55, roughness=0.38)
    m_sign = mat('MallBlankBillboard', 'F0F2F5', roughness=0.30, glow=0.35)

    root = link(scene, 'BldgMallTianhe')

    # 三级宽阔石材入口台阶 + 首层暖光通透商业大堂
    for si in range(3):
        box(scene, f'Step_{si}', (0.0, -10.8 - (2 - si) * 0.45, 0.12 + si * 0.24), (27.6 - si * 0.6, 22.8 - si * 0.6, 0.24), m_stone, root)
    box(scene, 'LobbyCore', (0.0, 0.0, 3.0), (25.4, 19.6, 5.2), m_lobby, root)
    # 首层大堂干挂石柱廊
    for px in (-11.6, -6.2, -1.8, 1.8, 6.2, 11.6):
        box(scene, f'Col_{px:.1f}', (px, -9.8, 3.1), (1.15, 1.15, 5.4), m_stone, root, uv_scale=0.35)
    # 悬挑大尺度银灰圆角入口雨棚（照参考图标志性大挑檐）
    box(scene, 'CanopyFrame', (0.0, -11.4, 5.95), (17.2, 4.4, 0.65), m_alu, root, bevel=0.14)
    box(scene, 'CanopyGlass', (0.0, -11.4, 5.95), (16.4, 3.6, 0.12), m_glass, root)

    # 2~5 层错落现代干挂石材 + 中央挑出全景蓝灰玻璃幕墙塔体
    box(scene, 'MainStoneMass', (0.0, 0.4, 12.6), (26.6, 20.0, 14.0), m_stone, root, uv_scale=0.18)
    box(scene, 'CenterGlassBay', (0.0, -10.2, 13.8), (11.6, 2.2, 15.6), m_glass, root)
    # 玻璃幕墙竖肋与层间横梁
    for mx in (-5.8, -3.5, -1.2, 1.2, 3.5, 5.8):
        box(scene, f'MulV_{mx:.1f}', (mx, -11.32, 13.8), (0.14, 0.16, 15.6), m_mullion, root)
    for mz in (6.4, 10.2, 14.0, 17.8, 21.4):
        box(scene, f'MulH_{mz:.1f}', (0.0, -11.32, mz), (11.7, 0.18, 0.22), m_mullion, root)
    # 左右侧通长玻璃观光带 + 顶层退台玻璃盒子
    for sx in (-1, 1):
        box(scene, f'SideGlass_{sx}', (sx * 13.32, -2.5, 11.8), (0.18, 12.0, 4.2), m_glass, root)
    box(scene, 'TopSetbackBox', (4.5, 2.2, 21.0), (14.5, 12.0, 3.2), m_stone, root, uv_scale=0.2)

    # 左右两块规整空白商业灯箱框（带 SignLeft / SignRight 挂点供动态贴商场名/广告）
    for tag, sx in [('SignLeft', -9.4), ('SignRight', 9.4)]:
        box(scene, f'{tag}_Frame', (sx, -9.75, 12.6), (6.4, 0.36, 4.4), m_mullion, root, bevel=0.05)
        emp = link(scene, tag, pos=(sx, -9.96, 12.6), parent=root)
        make_uv_plane(scene, f'{tag}Face', (sx, -9.96, 12.6), 6.0, 4.0, m_sign, emp)

    export_verify_render('gz-bldg-mall-tianhe', 'bldg-mall', root, (26.0, -34.0, 12.0), (0.0, 0.0, 10.5), lens=42)


# ===========================================================================
# 2. gz-bldg-village-gate（广州城中村经典四柱三间岭南牌坊：宽 14.2m × 高 9.2m）
# ===========================================================================
def build_village_gate():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_pillar = mat_stone_pbr('GateCreamStone', 'DDD1B8', 'B8AC94', cols=2, rows=6, roughness=0.68)
    m_base_granite = mat_stone_pbr('GateGraniteBase', '7C8085', '5A5E63', cols=2, rows=2, roughness=0.72)
    m_roof_jade = mat('LingnanJadeTile', '2B6B56', metallic=0.14, roughness=0.26, clearcoat=0.58)
    m_plaque_blue = mat('GatePlaqueBlue', '15466E', metallic=0.08, roughness=0.34)
    m_gold_trim = mat('GatePlaqueTrim', 'C9B68E', metallic=0.25, roughness=0.45)

    root = link(scene, 'BldgVillageGate')

    # 1) 四根庄重牌坊方柱（中通道净宽 6.2m 可正常通车！两侧行人门净宽 2.6m）
    #    内柱在 X = ±3.45m（高 6.8m），外柱在 X = ±6.60m（高 5.1m）
    pillars = [(-6.60, 5.10, 0.68), (-3.45, 6.85, 0.82), (3.45, 6.85, 0.82), (6.60, 5.10, 0.68)]
    for idx, (px, ph, pw) in enumerate(pillars):
        # 青灰花岗岩底座（两阶收分）
        box(scene, f'BaseLow_{idx}', (px, 0.0, 0.22), (pw + 0.42, pw + 0.42, 0.44), m_base_granite, root, bevel=0.03)
        box(scene, f'BaseHi_{idx}', (px, 0.0, 1.05), (pw + 0.24, pw + 0.24, 1.24), m_base_granite, root, bevel=0.03)
        # 浅米黄石材主柱身
        box(scene, f'Pillar_{idx}', (px, 0.0, 1.65 + (ph - 1.65) * 0.5), (pw, pw, ph - 1.65), m_pillar, root, bevel=0.025)

    # 2) 中门与左右边门额枋、雀替与深蓝无字空白匾额（Sign 挂点）
    # 中门下额枋（底净高 4.75m，卡车公交也能稳稳通过！）+ 上匾额框 + 斗拱层
    box(scene, 'MidBeamLow', (0.0, 0.0, 5.05), (6.20, 0.68, 0.58), m_pillar, root, bevel=0.03)
    box(scene, 'MidPlaqueBox', (0.0, 0.0, 6.10), (6.10, 0.52, 1.56), m_pillar, root, bevel=0.02)
    box(scene, 'MidPlaqueFrame', (0.0, -0.27, 6.10), (5.30, 0.08, 1.28), m_gold_trim, root, bevel=0.02)
    sign_emp = link(scene, 'Sign', pos=(0.0, -0.32, 6.10), parent=root)
    make_uv_plane(scene, 'SignFace', (0.0, -0.32, 6.10), 5.05, 1.08, m_plaque_blue, sign_emp)
    # 中门左右雀替雕饰块
    for sx in (-1, 1):
        box(scene, f'MidBracket_{sx}', (sx * 2.65, 0.0, 4.62), (0.85, 0.46, 0.36), m_pillar, root, bevel=0.04)

    # 左右边门额枋与斗拱
    for sx in (-1, 1):
        cx = sx * 5.025
        box(scene, f'SideBeam_{sx}', (cx, 0.0, 4.45), (2.60, 0.58, 0.85), m_pillar, root, bevel=0.03)
        box(scene, f'SideArch_{sx}', (cx, 0.0, 3.88), (2.40, 0.42, 0.30), m_pillar, root, bevel=0.04)

    # 3) 标志性翠绿琉璃筒瓦飞檐翘角屋顶（中楼高顶 + 左右侧楼低顶，带弯翘翼角与筒瓦楞条！）
    def build_lingnan_roof(tag, cx, z_eave, span_x, depth_y, ridge_h):
        # 斗拱挑檐底座
        for dx in np.linspace(cx - span_x * 0.42, cx + span_x * 0.42, 7):
            box(scene, f'{tag}_Dougong_{dx:.1f}', (float(dx), 0.0, z_eave - 0.22), (0.34, depth_y * 0.72, 0.42), m_pillar, root, bevel=0.03)
        # 反宇曲线琉璃瓦双坡屋面（四角优雅上翘飞檐！）
        bm = bmesh.new()
        nx, ny = 16, 8
        grid = []
        for iy in range(ny + 1):
            fy = (iy / ny) * 2.0 - 1.0  # -1..+1 (前后坡)
            ay = abs(fy)
            row = []
            for ix in range(nx + 1):
                fx = (ix / nx) * 2.0 - 1.0  # -1..+1 (左右)
                ax = abs(fx)
                x = cx + fx * (span_x * 0.5)
                y = fy * (depth_y * 0.5)
                # 经典岭南曲面坡屋顶：脊高檐低，两端及四角优雅向上反翘！
                slope_z = ridge_h * ((1.0 - ay) ** 1.35)
                corner_lift = 0.58 * (ax ** 2.6) * (0.45 + 0.55 * ay)
                z = z_eave + slope_z + corner_lift
                row.append(bm.verts.new((x, y, z)))
            grid.append(row)
        for iy in range(ny):
            for ix in range(nx):
                bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.18)
        finish_bm(scene, f'{tag}_RoofTile', bm, m_roof_jade, root, smooth=True)
        # 屋脊正脊与两端吻兽翘角
        box(scene, f'{tag}_Ridge', (cx, 0.0, z_eave + ridge_h + 0.16), (span_x * 0.88, 0.28, 0.30), m_roof_jade, root, bevel=0.05)
        for s_end in (-1, 1):
            box(scene, f'{tag}_Finial_{s_end}', (cx + s_end * span_x * 0.44, 0.0, z_eave + ridge_h + 0.42), (0.36, 0.32, 0.52), m_roof_jade, root, bevel=0.06)

    build_lingnan_roof('MainRoof', 0.0, 7.15, 9.20, 2.55, 1.55)
    build_lingnan_roof('SideRoofL', -5.45, 5.25, 4.10, 2.05, 1.05)
    build_lingnan_roof('SideRoofR', 5.45, 5.25, 4.10, 2.05, 1.05)

    export_verify_render('gz-bldg-village-gate', 'village-gate', root, (10.5, -18.5, 4.8), (0.0, 0.0, 4.5), lens=44)


# ===========================================================================
# 3. gz-bldg-metro-exit（广州地铁站现代弧形玻璃钢构出入口亭：宽 4.2m × 长 9.0m × 高 3.6m）
# ===========================================================================
def build_metro_exit():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_steel = mat('MetroBrushedSteel', 'B5BCC4', metallic=0.86, roughness=0.24)
    m_glass = mat('MetroTealGlass', '9EC5C8', metallic=0.08, roughness=0.08, alpha=0.42)
    m_red = mat('MetroCrimsonSign', 'A62228', metallic=0.10, roughness=0.32)
    m_granite = mat_stone_pbr('MetroGraniteStep', 'B5B8BC', '8E9196', cols=4, rows=4, roughness=0.66)
    m_dark = mat('MetroStairVoid', '24272C', roughness=0.85)

    root = link(scene, 'BldgMetroExit')

    w_half = 2.05
    length = 8.80
    y_front, y_back = -length * 0.5, length * 0.5

    # 1) 底部两级花岗岩防滑台阶（与 BaseDeck 严密对接不共面重叠！）+ 两侧矮石台墙 + 下行楼梯
    box(scene, 'Step1', (0.0, y_front - 0.62, 0.08), (4.40, 0.44, 0.16), m_granite, root)
    box(scene, 'Step2', (0.0, y_front - 0.22, 0.155), (4.30, 0.42, 0.31), m_granite, root)
    box(scene, 'BaseDeck', (0.0, 0.0, 0.16), (4.20, length, 0.32), m_granite, root)
    for sx in (-1, 1):
        box(scene, f'SidePlinth_{sx}', (sx * (w_half - 0.12), 0.15, 0.56), (0.28, length - 0.30, 0.80), m_granite, root)
    # 背面封闭玻璃钢墙 + 内部下行楼梯梯级轮廓
    box(scene, 'BackPlinth', (0.0, y_back - 0.12, 0.56), (4.20, 0.28, 0.80), m_granite, root)
    for si in range(6):
        box(scene, f'DownStep_{si}', (0.0, -2.6 + si * 0.72, 0.30 - si * 0.04), (3.40, 0.68, 0.08), m_dark, root)

    # 2) 标志性弧形抛物线轻钢骨架拱肋 + 淡青钢化玻璃弧形顶与侧墙（严格复刻参考图！）
    n_arc = 18
    n_ribs = 6
    rib_ys = [y_front + i * (length / (n_ribs - 1)) for i in range(n_ribs)]

    def arch_pt(t, y, expand=0.0):
        # t ∈ [0, 1] 从左侧底墙 (x=-2.05, z=0.85) 拱起过顶 (x=0, z=3.55) 到右侧底墙 (x=+2.05, z=0.85)
        ang = pi * (1.0 - t)
        x = cos(ang) * (w_half + 0.18 * sin(ang) + expand)
        z = 0.85 + 2.70 * (sin(ang) ** 0.72) + expand
        return Vector((x, y, z))

    # 弧形玻璃外壳（单连续曲面）
    bm_gl = bmesh.new()
    gl_rows = []
    for y in rib_ys:
        gl_rows.append([bm_gl.verts.new(arch_pt(i / n_arc, y)) for i in range(n_arc + 1)])
    for j in range(len(gl_rows) - 1):
        for i in range(n_arc):
            bm_gl.faces.new((gl_rows[j][i], gl_rows[j][i + 1], gl_rows[j + 1][i + 1], gl_rows[j + 1][i]))
    # 背面弧形玻璃封端
    c_bk = bm_gl.verts.new((0.0, y_back, 1.2))
    for i in range(n_arc):
        bm_gl.faces.new((c_bk, gl_rows[-1][i + 1], gl_rows[-1][i]))
    bmesh.ops.solidify(bm_gl, geom=list(bm_gl.faces), thickness=0.025)
    finish_bm(scene, 'MetroCurvedGlass', bm_gl, m_glass, root, smooth=True)

    # 6 榀连续平滑弧形银灰不锈钢主拱肋 + 纵向檩条（零节点黑缝）
    bm_rib = bmesh.new()
    for ry in rib_ys:
        rib_rings = []
        for i in range(n_arc + 1):
            p = arch_pt(i / n_arc, ry, 0.04)
            p_prev = arch_pt(max(0.0, (i - 0.5) / n_arc), ry, 0.04)
            p_next = arch_pt(min(1.0, (i + 0.5) / n_arc), ry, 0.04)
            tang = (p_next - p_prev).normalized()
            out_n = Vector((tang.z, 0.0, -tang.x)).normalized()
            if out_n.z < 0 and abs(p.x) < 0.5:
                out_n = -out_n
            ring = [
                bm_rib.verts.new(p + out_n * 0.045 + Vector((0, -0.055, 0))),
                bm_rib.verts.new(p + out_n * 0.045 + Vector((0,  0.055, 0))),
                bm_rib.verts.new(p - out_n * 0.045 + Vector((0,  0.055, 0))),
                bm_rib.verts.new(p - out_n * 0.045 + Vector((0, -0.055, 0))),
            ]
            rib_rings.append(ring)
        for i in range(n_arc):
            for k in range(4):
                nk = (k + 1) % 4
                bm_rib.faces.new((rib_rings[i][k], rib_rings[i][nk], rib_rings[i + 1][nk], rib_rings[i + 1][k]))
    for ti in (3, 6, 9, 12, 15):
        p0 = arch_pt(ti / n_arc, y_front, 0.02)
        p1 = arch_pt(ti / n_arc, y_back, 0.02)
        mid = 0.5 * (p0 + p1)
        m = Matrix.Translation(mid) @ Matrix.Diagonal((0.06, length, 0.06, 1.0))
        bmesh.ops.create_cube(bm_rib, size=1.0, matrix=m)
    finish_bm(scene, 'MetroArchRibs', bm_rib, m_steel, root, smooth=False)

    # 3) 正面宽大拉丝不锈钢门柱 + 标志性深红无字空白长条地铁指示带（Sign 挂点！）+ 入口不锈钢扶手
    for sx in (-1, 1):
        box(scene, f'FrontPillar_{sx}', (sx * 1.82, y_front, 1.62), (0.36, 0.30, 2.65), m_steel, root, bevel=0.02)
        # 入口左右不锈钢下行扶手
        box(scene, f'HandrailTop_{sx}', (sx * 1.56, y_front + 0.80, 1.25), (0.05, 2.20, 0.05), m_steel, root)
        for py in (y_front - 0.15, y_front + 0.80, y_front + 1.75):
            box(scene, f'HandrailPost_{sx}_{py:.1f}', (sx * 1.56, py, 0.78), (0.045, 0.045, 0.94), m_steel, root)

    box(scene, 'MetroSignBack', (0.0, y_front - 0.06, 2.72), (3.44, 0.10, 0.52), m_steel, root, bevel=0.015)
    sign_emp = link(scene, 'Sign', pos=(0.0, y_front - 0.12, 2.72), parent=root)
    make_uv_plane(scene, 'SignFace', (0.0, y_front - 0.12, 2.72), 3.36, 0.46, m_red, sign_emp)

    export_verify_render('gz-bldg-metro-exit', 'metro-exit', root, (5.8, -9.2, 2.2), (0.0, 0.0, 1.7), lens=42)


if __name__ == '__main__':
    import sys
    targets = set(sys.argv[sys.argv.index('--') + 1:]) if '--' in sys.argv else None
    for k, fn in [('mall', build_mall_tianhe), ('gate', build_village_gate), ('metro', build_metro_exit)]:
        if targets is None or k in targets:
            fn()
