'''第二批（下）：修车补胎档、广州塔蓝棚、30m 跨路指路大龙门架与路口单臂电子警察杆（Blender 后台运行）。

生成并发布 4 款广州道路与 POI 设施精模：
1. gz-facility-repair-shop （电动车维修补胎档：斜拉雨棚 + 工具铁网墙 + 红工作台 + 蓝空压气泵 + 轮胎堆 + SignFace）
2. gz-prop-canton-awning   （阅江西路广州塔蓝棚：银灰桁架 + 海蓝防雨篷布 + 便民长凳 + 暂存架 + SignFace）
3. gz-prop-overhead-gantry （30m 跨路空间三角桁架大型指路龙门架 + 双面 SignFace + 顶排投光灯）
4. gz-prop-redlight-camera （路口 L 型八角镀锌悬臂电子警察抓拍杆 + 双高清枪机 + LED 补光灯）
'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gz_landmarks_batch2 import add_box, add_strut, export_publish, finish_bm, link, mat
from pbr_textures import create_village_tile_material

if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def add_cylinder(scene, name, center, r, h, material, parent, segs=12, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=h)
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=True)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def add_torus_tire(scene, name, center, r_major, r_minor, material, parent, rot=(0, 0, 0)):
    bm = bmesh.new()
    u_seg, v_seg = 16, 8
    rings = []
    for i in range(u_seg):
        a = i / u_seg * tau
        ca, sa = cos(a), sin(a)
        ring = []
        for j in range(v_seg):
            b = j / v_seg * tau
            rr = r_major + cos(b) * r_minor
            ring.append(bm.verts.new(Vector((ca * rr, sa * rr, sin(b) * r_minor))))
        rings.append(ring)
    for i in range(u_seg):
        ni = (i + 1) % u_seg
        for j in range(v_seg):
            nj = (j + 1) % v_seg
            bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=True)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def export_with_named_nodes(asset_id, file_stem, root, keep_names, cam_offset=(4, -6, 2.5), lens=44):
    """导出并保留指定命名节点（如 SignFace），其余静态件合并减 DrawCall。"""
    import shutil
    from gz_landmarks_batch2 import next_version_dir

    out, ver_str = next_version_dir(asset_id)
    bpy.context.view_layer.update()
    all_meshes = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in all_meshes for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    keep_set = set(keep_names)
    merge_list = [o for o in all_meshes if o.name not in keep_set]
    if len(merge_list) >= 2:
        bpy.ops.object.select_all(action='DESELECT')
        for o in merge_list:
            o.data.transform(o.matrix_basis)
            o.matrix_basis.identity()
            o.select_set(True)
        bpy.context.view_layer.objects.active = merge_list[0]
        bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = f'{root.name}_Body'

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
    tris = sum(len(p.vertices) - 2 for o in ims for p in o.data.polygons)
    pts = [o.matrix_world @ v.co for o in ims for v in o.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    dim = hi - lo

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 700
    scene.render.resolution_y = 600
    scene.view_settings.view_transform = 'AgX'
    w = bpy.data.worlds.new('Studio')
    w.use_nodes = True
    w.node_tree.nodes.get('Background').inputs['Color'].default_value = (0.42, 0.44, 0.48, 1.0)
    scene.world = w
    sun_d = bpy.data.lights.new('Sun', 'SUN')
    sun_d.energy = 3.0
    sun = bpy.data.objects.new('Sun', sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Euler((radians(45), radians(12), radians(-32)))
    cd = bpy.data.cameras.new('Cam')
    cd.lens = lens
    cd.clip_end = 800.0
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
        'dimensions_m': [round(dim.x, 2), round(dim.y, 2), round(dim.z, 2)],
        'three_dimensions_m': [round(dim.x, 2), round(dim.z, 2), round(dim.y, 2)],
        'lowest_z_m': round(lo.z, 4),
    }
    (out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'DONE {asset_id} {ver_str}: {tris} tris, {glb.stat().st_size // 1024}KB, dim={report["dimensions_m"]}, lo_z={lo.z:.4f}')
    return report


def make_sign_plane(scene, name, center, width, height, material, parent, facing_neg_y=True):
    """建立平整 UV 0..1 的空白招牌平面（供 Three.js CanvasTexture 精准替换）。"""
    bm = bmesh.new()
    hw, hh = width * 0.5, height * 0.5
    if facing_neg_y:
        v0 = bm.verts.new(Vector((-hw, 0, -hh)))
        v1 = bm.verts.new(Vector((hw, 0, -hh)))
        v2 = bm.verts.new(Vector((hw, 0, hh)))
        v3 = bm.verts.new(Vector((-hw, 0, hh)))
    else:
        v0 = bm.verts.new(Vector((hw, 0, -hh)))
        v1 = bm.verts.new(Vector((-hw, 0, -hh)))
        v2 = bm.verts.new(Vector((-hw, 0, hh)))
        v3 = bm.verts.new(Vector((hw, 0, hh)))
    f = bm.faces.new((v0, v1, v2, v3))
    uv_layer = bm.loops.layers.uv.verify()
    uvs = [(0, 1), (1, 1), (1, 0), (0, 0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(material)
    data.update()
    return link(scene, name, data, pos=center, parent=parent)


def build_repair_shop():
    """广州街边电动车维修补胎档（替换 2 处 repair 蓝色方块）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_wall = create_village_tile_material('RepairWall', base_rgb=(0.82, 0.84, 0.85), seed=601)
    m_frame = mat('RepairSteel', '4C5866', metallic=0.58, roughness=0.42)
    m_awning_b = mat('RepairAwningBlue', '245E99', roughness=0.72)
    m_awning_w = mat('RepairAwningWhite', 'ECEAE4', roughness=0.76)
    m_sign_bg = mat('RepairSignBlank', '16477A', roughness=0.38)
    m_bench = mat('RepairBenchRed', 'B5372E', metallic=0.25, roughness=0.48)
    m_comp = mat('AirCompressorBlue', '2268A8', metallic=0.40, roughness=0.36)
    m_tire = mat('SpareTireRubber', '1E2126', roughness=0.86)
    m_tool = mat('ToolMetal', 'B8C2CC', metallic=0.80, roughness=0.30)

    root = link(scene, 'GuangzhouRepairShop')

    # 后墙与侧围挡 + 水泥地台
    add_box(scene, 'FloorSlab', (0, 0.8, 0.06), (4.2, 2.2, 0.12), m_frame, root)
    add_box(scene, 'BackWall', (0, 1.82, 1.75), (4.1, 0.22, 3.50), m_wall, root, uv_scale=0.35)
    for sx in (-1.98, 1.98):
        add_box(scene, f'SideWall_{sx:.1f}', (sx, 1.15, 1.75), (0.16, 1.4, 3.50), m_wall, root, uv_scale=0.35)
        add_box(scene, f'FrontPost_{sx:.1f}', (sx, -0.20, 1.45), (0.10, 0.10, 2.90), m_frame, root)

    # 招牌框 + 独立 SignFace 空白灯箱面
    add_box(scene, 'SignBox', (0, 0.08, 3.22), (4.05, 0.28, 0.78), m_frame, root, bevel=0.04)
    make_sign_plane(scene, 'SignFace', (0, -0.07, 3.22), 3.85, 0.66, m_sign_bg, root)

    # 蓝白条纹防雨斜檐雨棚
    for i in range(8):
        ax = -1.75 + i * 0.50
        add_box(scene, f'AwningStrip_{i}', (ax, -0.45, 2.66), (0.50, 1.55, 0.07),
                m_awning_b if i % 2 == 0 else m_awning_w, root, rot=(radians(14), 0, 0))

    # 档口内部：红色维修工作台 + 工具洞洞板 + 立式蓝色空压打气机 + 备用轮胎堆
    add_box(scene, 'WorkBench', (-0.65, 1.32, 0.48), (1.75, 0.68, 0.84), m_bench, root, bevel=0.02)
    add_box(scene, 'BenchTop', (-0.65, 1.32, 0.92), (1.82, 0.74, 0.06), m_tool, root, bevel=0.01)
    add_box(scene, 'ToolBoard', (-0.65, 1.68, 1.55), (1.65, 0.06, 0.95), m_frame, root)
    for tx in (-1.2, -0.9, -0.6, -0.3, 0.0):
        add_box(scene, f'Wrench_{tx:.1f}', (tx, 1.63, 1.55), (0.04, 0.03, 0.36), m_tool, root)

    # 工业蓝空压打气机
    add_cylinder(scene, 'CompressorTank', (0.72, 1.25, 0.42), 0.22, 0.78, m_comp, root, rot=(0, pi / 2, 0))
    add_cylinder(scene, 'CompressorMotor', (0.72, 1.25, 0.72), 0.14, 0.28, m_frame, root)

    # 右侧一摞 4 条备用电动车外胎 + 1 条靠墙斜放轮胎
    for idx in range(4):
        add_torus_tire(scene, f'TireStack_{idx}', (1.42, 0.72, 0.22 + idx * 0.14), 0.24, 0.072, m_tire, root)
    add_torus_tire(scene, 'TireLean', (1.58, 0.15, 0.34), 0.26, 0.075, m_tire, root, rot=(radians(82), 0, radians(20)))

    return export_with_named_nodes('gz-facility-repair-shop', 'repair-shop', root, ['SignFace'], cam_offset=(2.8, -5.2, 2.2))


def build_canton_awning():
    """阅江西路广州塔蓝棚（drop.canton_awning 专属遮阳防雨棚）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_steel = mat('AwningSteel', 'C8D0D8', metallic=0.68, roughness=0.34)
    m_blue = mat('CantonBlueTarp', '1E6CB8', roughness=0.58)
    m_bench = mat('BenchSteel', '8C96A2', metallic=0.60, roughness=0.38)
    m_sign = mat('CantonSignBlank', '16528E', roughness=0.36)

    root = link(scene, 'CantonTowerBlueAwning')

    # 四角镀锌钢柱与斜撑桁架
    for sx in (-2.3, 2.3):
        for sy in (-1.25, 1.25):
            h_col = 2.95 if sy < 0 else 2.65
            add_cylinder(scene, f'Col_{sx:.1f}_{sy:.1f}', (sx, sy, h_col * 0.5), 0.065, h_col, m_steel, root)
            add_box(scene, f'ColFoot_{sx:.1f}_{sy:.1f}', (sx, sy, 0.04), (0.28, 0.28, 0.08), m_steel, root)
    # 顶框与海蓝色防雨斜篷布
    add_box(scene, 'RoofFrame', (0, 0, 2.86), (4.85, 2.75, 0.12), m_steel, root, rot=(radians(-6.5), 0, 0))
    add_box(scene, 'BlueCanopy', (0, 0, 2.96), (5.15, 3.05, 0.10), m_blue, root, bevel=0.04, rot=(radians(-6.5), 0, 0))
    # 四周檐口蓝围裙
    add_box(scene, 'ValanceF', (0, -1.50, 2.96), (5.16, 0.05, 0.34), m_blue, root)
    add_box(scene, 'ValanceB', (0, 1.50, 2.62), (5.16, 0.05, 0.34), m_blue, root)

    # 正面空白指示牌
    add_box(scene, 'SignBorder', (0, -1.53, 2.96), (3.4, 0.08, 0.56), m_steel, root)
    make_sign_plane(scene, 'SignFace', (0, -1.58, 2.96), 3.24, 0.46, m_sign, root)

    # 棚下便民长凳与双层暂存货架
    add_box(scene, 'BenchSeat', (-0.75, 0.45, 0.48), (2.2, 0.46, 0.07), m_bench, root, bevel=0.02)
    for bx in (-1.6, 0.1):
        add_box(scene, f'BenchLeg_{bx:.1f}', (bx, 0.45, 0.24), (0.08, 0.42, 0.48), m_steel, root)
    for lz in (0.45, 0.95):
        add_box(scene, f'Shelf_{lz:.2f}', (1.35, 0.45, lz), (1.25, 0.48, 0.05), m_bench, root)
    for sx in (0.76, 1.94):
        for sy in (0.24, 0.66):
            add_box(scene, f'ShelfLeg_{sx:.2f}_{sy:.2f}', (sx, sy, 0.52), (0.04, 0.04, 1.04), m_steel, root)

    return export_with_named_nodes('gz-prop-canton-awning', 'canton-awning', root, ['SignFace'], cam_offset=(3.6, -5.8, 2.2))


def build_overhead_gantry():
    """30m 跨路空间三角钢桁架大型道路指路龙门架（替换 buildGuangzhouGantries 5 处程序化门架）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_steel = mat('GantryGalvSteel', 'C6CFD8', metallic=0.72, roughness=0.34)
    m_base = mat('GantryConcrete', '7A8088', roughness=0.82)
    m_sign_bg = mat('GantrySignBlue', '0E58A3', roughness=0.36)
    m_lamp = mat('GantryFloodLamp', 'FFF4D6', roughness=0.20, glow=1.4)

    root = link(scene, 'GuangzhouOverheadGantry')
    half_span = 15.2
    beam_z = 8.8

    bm = bmesh.new()
    # 左右双拼立柱 + 斜撑腹杆 + 混凝土防撞基座
    for sx in (-half_span, half_span):
        add_box(scene, f'Plinth_{sx:.1f}', (sx, 0, 0.55), (1.1, 1.6, 1.1), m_base, root, bevel=0.06)
        add_strut(bm, (sx, -0.42, 1.0), (sx, -0.42, beam_z + 1.2), 0.18, segs=8)
        add_strut(bm, (sx, 0.42, 1.0), (sx, 0.42, beam_z + 1.2), 0.18, segs=8)
        for k in range(7):
            z0 = 1.4 + k * 1.15
            z1 = z0 + 1.15
            add_strut(bm, (sx, -0.42, z0), (sx, 0.42, z1), 0.06, segs=5)
            add_strut(bm, (sx, 0.42, z0), (sx, -0.42, z1), 0.06, segs=5)

    # 横向空间三角形钢桁架主梁（上下三根弦杆 + Z 字腹杆）
    add_strut(bm, (-half_span, -0.42, beam_z), (half_span, -0.42, beam_z), 0.14, segs=8)
    add_strut(bm, (-half_span, 0.42, beam_z), (half_span, 0.42, beam_z), 0.14, segs=8)
    add_strut(bm, (-half_span, 0.0, beam_z + 1.15), (half_span, 0.0, beam_z + 1.15), 0.15, segs=8)
    steps = 20
    for i in range(steps):
        x0 = -half_span + (i / steps) * (half_span * 2)
        x1 = -half_span + ((i + 1) / steps) * (half_span * 2)
        xm = (x0 + x1) * 0.5
        add_strut(bm, (x0, -0.42, beam_z), (xm, 0.0, beam_z + 1.15), 0.055, segs=5)
        add_strut(bm, (x1, -0.42, beam_z), (xm, 0.0, beam_z + 1.15), 0.055, segs=5)
        add_strut(bm, (x0, 0.42, beam_z), (xm, 0.0, beam_z + 1.15), 0.055, segs=5)
        add_strut(bm, (x1, 0.42, beam_z), (xm, 0.0, beam_z + 1.15), 0.055, segs=5)
    finish_bm(scene, 'GantryTruss', bm, m_steel, root, smooth=True)

    # 中央大尺寸空白道路指路牌框 + 前后双面独立 SignFace / SignFaceBack
    add_box(scene, 'SignBacking', (0, 0, beam_z + 0.35), (13.4, 0.24, 3.55), m_steel, root, bevel=0.05)
    make_sign_plane(scene, 'SignFace', (0, -0.14, beam_z + 0.35), 13.1, 3.35, m_sign_bg, root, facing_neg_y=True)
    make_sign_plane(scene, 'SignFaceBack', (0, 0.14, beam_z + 0.35), 13.1, 3.35, m_sign_bg, root, facing_neg_y=False)

    # 顶部 4 盏招牌照明投光灯
    for lx in (-4.8, -1.6, 1.6, 4.8):
        add_box(scene, f'LampArm_{lx:.1f}', (lx, -0.75, beam_z + 2.28), (0.08, 1.2, 0.08), m_steel, root)
        add_box(scene, f'FloodLamp_{lx:.1f}', (lx, -1.32, beam_z + 2.18), (0.42, 0.22, 0.14), m_lamp, root, rot=(radians(25), 0, 0))

    return export_with_named_nodes('gz-prop-overhead-gantry', 'overhead-gantry', root, ['SignFace', 'SignFaceBack'], cam_offset=(12, -26, 5), lens=38)


def build_redlight_camera():
    """路口 L 型八角镀锌悬臂电子警察抓拍杆（替换 taxiVisuals.ts 中 intersection 类型程序化杆）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    m_pole = mat('CamPoleSteel', 'CED6DE', metallic=0.68, roughness=0.35)
    m_dark = mat('CamHousingDark', '242B35', metallic=0.35, roughness=0.38)
    m_hood = mat('CamHoodWhite', 'E8ECF0', roughness=0.40)
    m_lens = mat('CamLensGlass', '101822', metallic=0.30, roughness=0.10)
    m_flash = mat('CameraFlashLed', 'FF4D4F', roughness=0.20, glow=2.0)

    root = link(scene, 'IntersectionRedlightCamera')

    # 八角镀锌立柱（底部在原点 (0,0,0)，悬臂向 -X 伸出 5.2m）
    add_box(scene, 'BaseFlange', (0, 0, 0.06), (0.64, 0.64, 0.12), m_pole, root, bevel=0.02)
    bm_p = bmesh.new()
    bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=False, segments=8, radius1=0.17, radius2=0.12, depth=6.6)
    finish_bm(scene, 'MainPole', bm_p, m_pole, root, pos=(0, 0, 3.35), smooth=False)
    # 检修控制箱
    add_box(scene, 'ControlBox', (0.24, 0, 1.55), (0.32, 0.42, 0.62), m_hood, root, bevel=0.02)

    # 悬臂横梁 + 斜加劲撑杆
    bm_a = bmesh.new()
    add_strut(bm_a, (0, 0, 6.25), (-5.2, 0, 6.32), 0.10, segs=8)
    add_strut(bm_a, (0, 0, 5.45), (-1.4, 0, 6.26), 0.06, segs=6)
    finish_bm(scene, 'CantileverArm', bm_a, m_pole, root, smooth=True)

    # 悬臂上挂 2 组高清枪式违章抓拍摄像头 + 2 组方形 LED 补光灯
    for cx in (-2.4, -4.4):
        add_box(scene, f'Bracket_{cx:.1f}', (cx, 0, 6.08), (0.10, 0.10, 0.36), m_dark, root)
        add_box(scene, f'CamBody_{cx:.1f}', (cx, -0.08, 5.90), (0.24, 0.56, 0.22), m_hood, root, bevel=0.02, rot=(radians(-12), 0, 0))
        add_box(scene, f'CamLens_{cx:.1f}', (cx, -0.35, 5.84), (0.18, 0.06, 0.16), m_lens, root, rot=(radians(-12), 0, 0))
        # 一旁方形 LED 爆闪补光灯
        add_box(scene, f'FlashBox_{cx:.1f}', (cx + 0.42, -0.05, 5.95), (0.32, 0.16, 0.28), m_dark, root, bevel=0.02, rot=(radians(-10), 0, 0))
        add_box(scene, f'FlashFace_{cx:.1f}', (cx + 0.42, -0.14, 5.93), (0.26, 0.04, 0.22), m_flash, root, rot=(radians(-10), 0, 0))

    return export_with_named_nodes('gz-prop-redlight-camera', 'redlight-camera', root, [], cam_offset=(4.5, -8.5, 2.5), lens=42)


def main():
    results = [
        build_repair_shop(),
        build_canton_awning(),
        build_overhead_gantry(),
        build_redlight_camera(),
    ]
    (REPO / '.data/art/_batch2b_summary.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 2B COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
