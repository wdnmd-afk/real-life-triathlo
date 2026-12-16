'''在 Blender 后台照参考图批量生成第三批最后 5 组乘客与市民 NPC 人物 GLB（每款 ≤ 2,200 三角面）：
1. gz-pax-lady-lin   （林小姐：披肩黑发 + 干枯玫瑰粉七分袖西装 + 白内搭 + 浅卡其长裤 + 米白托特包）
2. gz-pax-uncle-wang （王伯：花白短发 + 浅青灰 POLO 衫 + 藏青长裤 + 棕凉鞋 + 深咖帆布手提袋）
3. gz-pax-youth-qiang（阿强：黑短碎发 + 芥末黄宽松 T 恤 + 深蓝工装短裤 + 白灰板鞋 + 深蓝斜挎胸包）
4. gz-pax-mom-su     （苏女士：低丸子头 + 淡薰衣草紫针织开衫 + 白内搭 + 牛仔蓝长裤 + 浅灰粉妈咪托特包）
5. gz-npc-pedestrian （广州日常市民三款剪影：npc-ped-01 蓝衬衫男 / npc-ped-02 米色针织女 / npc-ped-03 灰 POLO 街坊男，保留 TopCloth 换色材质）

统一规范：正面 -Y、Z=0 接地、Arm.L/Arm.R/Leg.L/Leg.R 独立摆动枢轴。
'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taxi_characters_batch1 import (
    box,
    export_verify_render,
    limb_seg,
    link,
    loft,
    mat,
    next_version_dir,
    sphere,
)


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

REPO = Path(__file__).resolve().parents[2]


def build_npc_v2(asset_id, file_stem, root_name, cfg, out_override=None):
    """增强版轻量高辨识 NPC 构造器：支持披肩发/丸子头/花白发、西装开衫、短裤、托特包、斜挎胸包。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    h = cfg['height'] / 1.70
    m_skin = mat('Skin', cfg['skin'], roughness=0.56)
    m_hair = mat('Hair', cfg['hair'], roughness=0.50)
    m_top = mat('TopCloth', cfg['top'], roughness=0.78)
    m_inner = mat('InnerCloth', cfg.get('inner', 'F0EEEA'), roughness=0.82)
    m_pants = mat('PantsCloth', cfg['pants'], roughness=0.82)
    m_shoe = mat('Shoes', cfg['shoe'], roughness=0.66)
    m_bag = mat('BagProp', cfg.get('bag_color', 'DDD7CC'), roughness=0.76)
    m_eye = mat('EyesDark', '14161A', roughness=0.30)

    root = link(scene, root_name)
    arm_l = link(scene, 'Arm.L', pos=(-0.172 * h, 0.0, 1.335 * h), parent=root)
    arm_r = link(scene, 'Arm.R', pos=(0.172 * h, 0.0, 1.335 * h), parent=root)
    leg_l = link(scene, 'Leg.L', pos=(-0.088 * h, 0.0, 0.875 * h), parent=root)
    leg_r = link(scene, 'Leg.R', pos=(0.088 * h, 0.0, 0.875 * h), parent=root)

    # 头部 + 颈部
    hc = Vector((0.0, 0.0, 1.555 * h))
    sphere(scene, 'Head', hc, (0.075 * h, 0.088 * h, 0.104 * h), m_skin, root, u=14, v=10)
    loft(scene, 'Neck', [((0, 0.005, 1.365 * h), 0.048 * h, 0.045 * h),
                         ((0, 0.005, 1.475 * h), 0.042 * h, 0.042 * h)], m_skin, root, segs=10)
    for sx in (-1, 1):
        sphere(scene, f'Eye_{sx}', (sx * 0.027 * h, -0.080 * h, 1.565 * h), (0.007, 0.004, 0.006), m_eye, root, u=6, v=4)

    # 发型分支（披肩发 / 丸子头 / 短发）
    hs = cfg['hair_style']
    if hs == 'shoulder_long':
        sphere(scene, 'HairCrown', hc + Vector((0, 0.018, 0.024 * h)), (0.090 * h, 0.098 * h, 0.092 * h), m_hair, root, u=14, v=8)
        for sx in (-1, 1):
            limb_seg(scene, f'HairSide_{sx}', hc + Vector((sx * 0.074 * h, 0.015, 0.01)),
                     hc + Vector((sx * 0.082 * h, 0.022, -0.17 * h)), 0.030 * h, 0.024 * h, m_hair, root, segs=8)
        box(scene, 'HairBack', hc + Vector((0.0, 0.075 * h, -0.08 * h)), (0.15 * h, 0.05 * h, 0.22 * h), m_hair, root, bevel=0.02)
    elif hs == 'bun':
        sphere(scene, 'HairCrown', hc + Vector((0, 0.015, 0.028 * h)), (0.084 * h, 0.094 * h, 0.084 * h), m_hair, root, u=14, v=8)
        sphere(scene, 'HairBun', hc + Vector((0, 0.105 * h, -0.018 * h)), (0.044 * h, 0.044 * h, 0.044 * h), m_hair, root, u=10, v=8)
    else:
        sphere(scene, 'HairShort', hc + Vector((0, 0.014, 0.036 * h)), (0.083 * h, 0.096 * h, 0.082 * h), m_hair, root, u=14, v=8)

    # 躯干
    wm = cfg.get('width_mul', 1.0)
    loft(scene, 'Torso', [
        ((0, 0, 0.895 * h), 0.148 * h * wm, 0.098 * h * wm),
        ((0, 0, 1.120 * h), 0.150 * h * wm, 0.102 * h * wm),
        ((0, 0, 1.335 * h), 0.172 * h * wm, 0.104 * h * wm),
        ((0, 0, 1.395 * h), 0.098 * h, 0.074 * h),
    ], m_top, root, segs=14)
    if cfg.get('open_front'):
        box(scene, 'InnerFront', (0.0, -0.096 * h * wm, 1.14 * h), (0.110 * h, 0.024, 0.43 * h), m_inner, root, bevel=0.008)
    if cfg.get('crossbody_bag'):
        # 阿强/通勤女标志性斜挎包带 + 包身
        limb_seg(scene, 'CrossStrap', (-0.09 * h, -0.095 * h, 1.36 * h), (0.11 * h, -0.105 * h, 1.05 * h), 0.018 * h, 0.018 * h, m_bag, root, segs=6)
        box(scene, 'ChestBag', (0.09 * h, -0.125 * h, 1.09 * h), (0.13 * h, 0.065 * h, 0.17 * h), m_bag, root, bevel=0.025, rot=(0, radians(-32), 0))
    if cfg.get('shoulder_tote'):
        # 林小姐/苏女士右侧单肩托特包（贴挂躯干外侧）
        limb_seg(scene, 'ToteStrapF', (0.12 * h, -0.04 * h, 1.36 * h), (0.18 * h, -0.02 * h, 1.12 * h), 0.010, 0.010, m_bag, root, segs=6)
        limb_seg(scene, 'ToteStrapB', (0.12 * h, 0.04 * h, 1.36 * h), (0.18 * h, 0.02 * h, 1.12 * h), 0.010, 0.010, m_bag, root, segs=6)
        box(scene, 'ToteBody', (0.20 * h, 0.01 * h, 0.99 * h), (0.10 * h, 0.24 * h, 0.26 * h), m_bag, root, bevel=0.025)

    # 骨盆裤腰
    loft(scene, 'Pelvis', [
        ((0, 0, 0.785 * h), 0.150 * h * wm, 0.098 * h * wm),
        ((0, 0, 0.905 * h), 0.148 * h * wm, 0.096 * h * wm),
    ], m_pants, root, segs=14)

    # 双臂（圆肩帽 + 短袖/七分袖/长袖）
    sleeve_len = cfg.get('sleeve', 'short')  # short / three_quarter / long
    for sx, piv in [(-1, arm_l), (1, arm_r)]:
        sh = Vector((sx * 0.172 * h, 0.0, 1.335 * h))
        el = Vector((sx * 0.240 * h, 0.0, 1.100 * h))
        wr = Vector((sx * 0.292 * h, -0.01, 0.865 * h))
        sphere(scene, f'ShCap_{sx}', sh, (0.054 * h, 0.054 * h, 0.054 * h), m_top, piv, u=10, v=6)
        if sleeve_len == 'short':
            mid = sh.lerp(el, 0.65)
            limb_seg(scene, f'Slv_{sx}', sh, mid, 0.052 * h, 0.045 * h, m_top, piv, segs=10)
            limb_seg(scene, f'Arm1_{sx}', mid, el, 0.036 * h, 0.032 * h, m_skin, piv, segs=8)
            limb_seg(scene, f'Arm2_{sx}', el, wr, 0.032 * h, 0.026 * h, m_skin, piv, segs=8)
        elif sleeve_len == 'three_quarter':
            mid_lo = el.lerp(wr, 0.45)
            limb_seg(scene, f'Slv1_{sx}', sh, el, 0.050 * h, 0.042 * h, m_top, piv, segs=10)
            limb_seg(scene, f'Slv2_{sx}', el, mid_lo, 0.041 * h, 0.035 * h, m_top, piv, segs=10)
            limb_seg(scene, f'Arm2_{sx}', mid_lo, wr, 0.030 * h, 0.025 * h, m_skin, piv, segs=8)
        else:
            limb_seg(scene, f'Slv1_{sx}', sh, el, 0.052 * h, 0.044 * h, m_top, piv, segs=10)
            limb_seg(scene, f'Slv2_{sx}', el, wr, 0.042 * h, 0.031 * h, m_top, piv, segs=10)
        sphere(scene, f'Hand_{sx}', wr + Vector((sx * 0.01, 0, -0.044 * h)), (0.022 * h, 0.030 * h, 0.046 * h), m_skin, piv, u=8, v=6)

    # 王伯手提深咖帆布手提袋（挂在 Arm.R）
    if cfg.get('hand_tote'):
        hp = Vector((0.30 * h, -0.01, 0.80 * h))
        box(scene, 'HandBagHandle', hp + Vector((0, 0, -0.07)), (0.02, 0.09, 0.14), m_bag, arm_r, bevel=0.005)
        box(scene, 'HandBagBody', hp + Vector((0, 0, -0.25)), (0.11, 0.24, 0.26), m_bag, arm_r, bevel=0.025)

    # 双腿（长裤或短裤，带髋球过渡）
    is_shorts = cfg.get('shorts', False)
    for sx, piv in [(-1, leg_l), (1, leg_r)]:
        hip = Vector((sx * 0.086 * h, 0.0, 0.860 * h))
        kn = Vector((sx * 0.098 * h, 0.0, 0.480 * h))
        an = Vector((sx * 0.105 * h, 0.0, 0.075 * h))
        sphere(scene, f'HipJ_{sx}', hip, (0.076 * h, 0.080 * h, 0.076 * h), m_pants, piv, u=10, v=6)
        if is_shorts:
            mid_k = hip.lerp(kn, 0.85)
            limb_seg(scene, f'Shorts_{sx}', hip, mid_k, 0.078 * h, 0.070 * h, m_pants, piv, segs=10)
            limb_seg(scene, f'BareLeg1_{sx}', mid_k, kn, 0.056 * h, 0.050 * h, m_skin, piv, segs=8)
            limb_seg(scene, f'BareLeg2_{sx}', kn, an, 0.050 * h, 0.036 * h, m_skin, piv, segs=8)
        else:
            limb_seg(scene, f'Thigh_{sx}', hip, kn, 0.074 * h, 0.064 * h, m_pants, piv, segs=10)
            limb_seg(scene, f'Shin_{sx}', kn, an, 0.063 * h, 0.053 * h, m_pants, piv, segs=10)
        box(scene, f'Shoe_{sx}', (sx * 0.108 * h, -0.044 * h, 0.036 * h), (0.088 * h, 0.235 * h, 0.070 * h), m_shoe, piv, bevel=0.022)

    if out_override is None:
        export_verify_render(asset_id, file_stem, root, [root, arm_l, arm_r, leg_l, leg_r])
    else:
        # 导出到指定版本目录（用于 gz-npc-pedestrian 三款同包）
        def select_l(objs):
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
        for piv in [root, arm_l, arm_r, leg_l, leg_r]:
            pieces = [o for o in piv.children if o.type == 'MESH']
            if len(pieces) >= 2:
                for o in pieces:
                    o.data.transform(o.matrix_basis)
                    o.matrix_basis = Matrix.Identity(4)
                select_l(pieces)
                bpy.context.view_layer.update()
                bpy.ops.object.join()
                bpy.context.object.name = f'{piv.name}_Mesh'
            elif len(pieces) == 1:
                pieces[0].name = f'{piv.name}_Mesh'
        glb = out_override / f'{file_stem}.glb'
        select_l([root, *root.children_recursive])
        bpy.ops.export_scene.gltf(
            filepath=str(glb),
            export_format='GLB',
            use_selection=True,
            export_yup=True,
            export_animations=False,
            export_apply=True,
        )
        all_m2 = [o for o in root.children_recursive if o.type == 'MESH']
        tris = sum(len(o.data.loop_triangles) for o in all_m2)
        print(f'BUILT {asset_id}/{file_stem}.glb: {tris} tris, {glb.stat().st_size} bytes', flush=True)
        return {'glb': f'{file_stem}.glb', 'bytes': glb.stat().st_size, 'triangles': tris}


if __name__ == '__main__':
    # 1. 林小姐
    build_npc_v2('gz-pax-lady-lin', 'pax-lady-lin', 'PaxLadyLin', {
        'height': 1.65, 'width_mul': 0.94, 'skin': 'E8C4AE', 'hair': '1E1B1A', 'hair_style': 'shoulder_long',
        'top': 'D4A0A0', 'inner': 'F2F0EC', 'open_front': True, 'sleeve': 'three_quarter',
        'pants': 'C9B9A2', 'shoe': 'E8E2D6', 'shoulder_tote': True, 'bag_color': 'E2DDD3',
    })
    # 2. 王伯
    build_npc_v2('gz-pax-uncle-wang', 'pax-uncle-wang', 'PaxUncleWang', {
        'height': 1.68, 'width_mul': 0.98, 'skin': 'D9AE90', 'hair': 'A8AAAC', 'hair_style': 'short',
        'top': '88A4AC', 'sleeve': 'short', 'pants': '2D3445', 'shoe': '5C3C2A',
        'hand_tote': True, 'bag_color': '4D3E35',
    })
    # 3. 阿强
    build_npc_v2('gz-pax-youth-qiang', 'pax-youth-qiang', 'PaxYouthQiang', {
        'height': 1.75, 'width_mul': 1.00, 'skin': 'E4BC9F', 'hair': '16181C', 'hair_style': 'short',
        'top': 'D9AE42', 'sleeve': 'short', 'pants': '243046', 'shorts': True, 'shoe': 'DCDEE0',
        'crossbody_bag': True, 'bag_color': '25344E',
    })
    # 4. 苏女士
    build_npc_v2('gz-pax-mom-su', 'pax-mom-su', 'PaxMomSu', {
        'height': 1.63, 'width_mul': 0.95, 'skin': 'E8C2AC', 'hair': '1D1B1C', 'hair_style': 'bun',
        'top': 'B8A3C9', 'inner': 'F2F2F0', 'open_front': True, 'sleeve': 'three_quarter',
        'pants': '324A6E', 'shoe': 'E6E2D8', 'shoulder_tote': True, 'bag_color': 'D6C3C0',
    })
    # 5. gz-npc-pedestrian（三款日常广州市民简模路人组）
    ped_out, ped_ver = next_version_dir('gz-npc-pedestrian')
    ped_reports = {}
    ped_reports['npc-ped-01'] = build_npc_v2('gz-npc-pedestrian', 'npc-ped-01', 'NpcPed01', {
        'height': 1.75, 'width_mul': 1.00, 'skin': 'E2B99E', 'hair': '16181C', 'hair_style': 'short',
        'top': '9AB4DE', 'sleeve': 'short', 'pants': '45494F', 'shoe': '1D1F22',
    }, out_override=ped_out)
    ped_reports['npc-ped-02'] = build_npc_v2('gz-npc-pedestrian', 'npc-ped-02', 'NpcPed02', {
        'height': 1.64, 'width_mul': 0.93, 'skin': 'E8C4AE', 'hair': '1B1919', 'hair_style': 'shoulder_long',
        'top': 'E6DAC2', 'sleeve': 'short', 'pants': 'B2A282', 'shoe': 'E8E7E4',
        'crossbody_bag': True, 'bag_color': 'E8E4DA',
    }, out_override=ped_out)
    ped_reports['npc-ped-03'] = build_npc_v2('gz-npc-pedestrian', 'npc-ped-03', 'NpcPed03', {
        'height': 1.72, 'width_mul': 1.04, 'skin': 'DBB094', 'hair': '202124', 'hair_style': 'short',
        'top': 'A6AAB0', 'sleeve': 'short', 'pants': '2D3852', 'shoe': 'C8C6C0',
    }, out_override=ped_out)
    (ped_out / 'asset.json').write_text(json.dumps({
        'asset_id': 'gz-npc-pedestrian',
        'version': ped_ver,
        'blender': bpy.app.version_string,
        'width_length_height_m': [0.68, 0.28, 1.73],
        'lowest_z_m': 0.0,
        'variants': ped_reports,
    }, indent=2) + '\n', encoding='utf-8')
