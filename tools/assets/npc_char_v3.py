'''第一批（上）：高质量轻量化半写实广州 NPC / 乘客 / 市民路人统一建模器（Blender 后台运行）。

全面替代早期积木感 NPC，核心升级：
1. 程序化 256×256 PBR 面部贴图（自然肤色、眉眼瞳孔、鼻影、唇色，精准投射到 -Y 正面）与 128×128 织物微粒贴图；
2. 解剖比例平滑放样躯干/骨盆/斜方肌肩线，双襟外套/翻领/V 领内搭无缝贴合，告别突出白方块与外露肩球；
3. 手掌带拇指轮廓、裤腿有裤脚口、鞋具分鞋底/鞋面，支持拉杆行李箱、雨天撑伞、背包、托特包等广州日常道具；
4. 保留 Head / Arm.L / Arm.R / Leg.L / Leg.R 精确关节枢轴，以及 TopCloth 材质名（供 Three.js 市民批量换色）；
5. 导出后自动重导空场景验证尺寸/落地 Z=0/三角面数，渲染验证图，并自动发布至 client/public/models/。
'''

import json
import shutil
from math import atan2, cos, exp, pi, radians, sin, sqrt, tau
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


def _hex_to_srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _hex_to_linear(h):
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def _pack_image(name, rgb, colorspace='sRGB'):
    h, w, c = rgb.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :c] = rgb
    flipped = np.flipud(np.clip(rgba, 0.0, 1.0))
    img = bpy.data.images.new(name, width=w, height=h, alpha=(c == 4), float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(flipped.ravel())
    img.pack()
    return img


def _height_to_normal(height, strength=0.9):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def make_solid_mat(name, hex_c, metallic=0.0, roughness=0.62, alpha=1.0, glow=0.0):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    rgba = _hex_to_linear(hex_c)
    m.diffuse_color = rgba
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if alpha < 0.99:
        bsdf.inputs['Alpha'].default_value = alpha
        m.blend_method = 'BLEND' if hasattr(m, 'blend_method') else None
    if glow > 0:
        bsdf.inputs['Emission Color'].default_value = rgba
        bsdf.inputs['Emission Strength'].default_value = glow
    return m


def make_fabric_mat(name, hex_c, roughness=0.80, weave=52.0, bump=0.14, neutral_tint=False):
    """生成细腻哑光织物 PBR 材质；neutral_tint=True 时以亮灰为底色以便运行时乘法换色不发暗。"""
    size = 128
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    warp = 0.5 + 0.5 * np.sin(xx * tau * weave)
    weft = 0.5 + 0.5 * np.sin(yy * tau * weave)
    rng = np.random.default_rng(abs(hash(name + hex_c)) % (2 ** 32))
    grain = rng.normal(0.0, 0.028, (size, size)).astype(np.float32)
    # 细微纵横褶皱层次
    fold = 0.03 * np.sin(yy * tau * 3.0 + xx * 2.0)
    height = np.clip(0.40 * warp + 0.40 * weft + 0.20 + grain, 0.0, 1.0)

    base = np.array([0.92, 0.92, 0.92], dtype=np.float32) if neutral_tint else (_hex_to_srgb(hex_c) ** 1.08)
    mod = 0.95 + 0.07 * height + fold
    color = np.clip(base[None, None, :] * mod[:, :, None], 0.0, 1.0)
    normal = _height_to_normal(height, strength=0.65)

    img_c = _pack_image(f'{name}_C', color, 'sRGB')
    img_n = _pack_image(f'{name}_N', normal, 'Non-Color')

    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = roughness
    if neutral_tint:
        # 设为指定初始颜色到 Base Color 乘法（或直接留白让 Three.js color.setHex 乘色）
        pass

    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])

    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = img_n
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = bump
    nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return m


def make_face_pbr_mat(name, skin_hex='E8BEA0', gender='male', age='young', brow_hex='231F1E'):
    """生成 256×256 半写实自然中国南方人脸部贴图（球面 UV，u=0.5 对应 -Y 正脸）。"""
    size = 256
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    # xx=0.5 为正中，yy=0.5 为眼下鼻梁附近（翻转后 yy=0 在顶部，yy=1 在底部）
    skin = _hex_to_srgb(skin_hex)
    img = np.broadcast_to(skin[None, None, :], (size, size, 3)).copy()

    # 柔和立体底妆/光影（颧骨暖颊、眼窝与下颌微阴影）
    rng = np.random.default_rng(abs(hash(name)) % (2 ** 32))
    img += rng.normal(0.0, 0.008, img.shape).astype(np.float32)

    # 脸颊淡淡红润
    cheek_tint = np.array([0.92, 0.56, 0.48], dtype=np.float32) if gender == 'female' else np.array([0.85, 0.55, 0.46], dtype=np.float32)
    cheek_amp = 0.14 if gender == 'female' else 0.07
    for cx in (0.43, 0.57):
        d2 = ((xx - cx) / 0.045) ** 2 + ((yy - 0.56) / 0.040) ** 2
        w = np.exp(-d2) * cheek_amp
        img = img * (1.0 - w[:, :, None]) + cheek_tint[None, None, :] * w[:, :, None]

    # 鼻梁立体微阴影与鼻头高光
    nose_shadow = np.exp(-(((xx - 0.50) / 0.022) ** 2 + ((yy - 0.555) / 0.048) ** 2)) * 0.08
    img *= (1.0 - nose_shadow[:, :, None])
    nose_tip = np.exp(-(((xx - 0.50) / 0.011) ** 2 + ((yy - 0.578) / 0.014) ** 2)) * 0.07
    img = np.clip(img + nose_tip[:, :, None], 0.0, 1.0)

    # 眉毛（自然弓形）
    brow_col = _hex_to_srgb('5A5A5E' if age == 'elder' else brow_hex)
    brow_thick = 0.0068 if gender == 'female' else 0.0092
    for side in (-1, 1):
        bx = 0.50 + side * 0.048
        arch = -0.004 * np.cos((xx - bx) / 0.028 * pi * 0.5)
        d2 = ((xx - bx) / 0.028) ** 2 + ((yy - (0.442 + arch)) / brow_thick) ** 2
        w = np.clip(np.exp(-d2 * 1.8), 0.0, 1.0) * 0.85
        img = img * (1.0 - w[:, :, None]) + brow_col[None, None, :] * w[:, :, None]

    # 双眼（自然杏眼：眼白 + 深褐黑虹膜 + 瞳孔 + 小高光 + 上眼线）
    eye_y = 0.486
    sclera = np.array([0.95, 0.94, 0.92], dtype=np.float32)
    iris_col = np.array([0.13, 0.09, 0.07], dtype=np.float32)
    liner_col = np.array([0.10, 0.08, 0.08], dtype=np.float32)
    for side in (-1, 1):
        ex = 0.50 + side * 0.046
        # 眼白椭圆
        e_d2 = ((xx - ex) / 0.021) ** 2 + ((yy - eye_y) / 0.0115) ** 2
        e_w = np.clip(1.0 - e_d2, 0.0, 1.0)
        e_mask = (e_w > 0.12).astype(np.float32) * np.clip(e_w * 3.0, 0.0, 1.0)
        img = img * (1.0 - e_mask[:, :, None]) + sclera[None, None, :] * e_mask[:, :, None]

        # 虹膜
        i_d2 = ((xx - ex) / 0.0108) ** 2 + ((yy - eye_y) / 0.0108) ** 2
        i_mask = np.clip((1.0 - i_d2) * 3.5, 0.0, 1.0) * e_mask
        img = img * (1.0 - i_mask[:, :, None]) + iris_col[None, None, :] * i_mask[:, :, None]

        # 眼神小高光
        h_d2 = ((xx - (ex - 0.0035)) / 0.0032) ** 2 + ((yy - (eye_y - 0.0032)) / 0.0032) ** 2
        h_mask = np.clip(np.exp(-h_d2 * 2.0), 0.0, 1.0) * i_mask
        img = np.clip(img + h_mask[:, :, None] * 0.85, 0.0, 1.0)

        # 上眼睫毛线
        l_d2 = ((xx - ex) / 0.023) ** 2 + ((yy - (eye_y - 0.010)) / 0.0036) ** 2
        l_mask = np.clip(np.exp(-l_d2 * 1.8), 0.0, 1.0) * 0.85
        img = img * (1.0 - l_mask[:, :, None]) + liner_col[None, None, :] * l_mask[:, :, None]

    # 嘴唇（自然柔和弧度，微笑）
    lip_col = _hex_to_srgb('C86D68' if gender == 'female' else 'B46B5E')
    smile_curve = -0.004 * ((xx - 0.50) / 0.026) ** 2
    lip_d2 = ((xx - 0.50) / 0.025) ** 2 + ((yy - (0.628 + smile_curve)) / 0.0095) ** 2
    lip_w = np.clip(np.exp(-lip_d2 * 1.6), 0.0, 1.0) * (0.78 if gender == 'female' else 0.58)
    img = img * (1.0 - lip_w[:, :, None]) + lip_col[None, None, :] * lip_w[:, :, None]
    # 唇中线
    mouth_line = np.exp(-(((xx - 0.50) / 0.022) ** 2 + ((yy - (0.629 + smile_curve)) / 0.0024) ** 2)) * 0.35
    img *= (1.0 - mouth_line[:, :, None])

    # 年长角色加极淡法令纹，保留亲切感
    if age in ('mid', 'elder'):
        alpha_f = 0.14 if age == 'elder' else 0.08
        for side in (-1, 1):
            fx = 0.50 + side * (0.022 + (yy - 0.56) * 0.35)
            f_d2 = ((xx - fx) / 0.0045) ** 2 + ((yy - 0.60) / 0.036) ** 2
            fw = np.exp(-f_d2) * alpha_f
            img *= (1.0 - fw[:, :, None])

    img_c = _pack_image(f'{name}_FaceC', np.clip(img, 0.0, 1.0), 'sRGB')
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.54
    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
    return m


def link(scene, name, data=None, pos=(0, 0, 0), parent=None, local=False):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    if local:
        ob.location = Vector(pos)
    else:
        ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.08
        bpy.context.view_layer.update()
    return ob


def finish_bm(scene, name, bm, material, parent, pos=(0, 0, 0), smooth=True, auto_uv=True, local=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if auto_uv:
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            n = f.normal
            ax = abs(n.x)
            ay = abs(n.y)
            az = abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    loop[uv_layer].uv = (co.x * 1.4 + 0.5, co.y * 1.4 + 0.5)
                elif ay >= ax:
                    loop[uv_layer].uv = (co.x * 1.4 + 0.5, co.z * 1.4 + 0.5)
                else:
                    loop[uv_layer].uv = (co.y * 1.4 + 0.5, co.z * 1.4 + 0.5)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(material)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(scene, name, data, pos, parent, local=local)


def build_head_mesh(scene, name, center, radii, material, parent, u=18, v=12):
    """创建自然微尖下颌的球面 UV 头部，正面 -Y 严格对齐 u=0.5。"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    uv_layer = bm.loops.layers.uv.verify()
    for vt in bm.verts:
        x, y, z = vt.co.x, vt.co.y, vt.co.z
        # 温和收窄下颌、略微塑出下巴曲线
        if z < 0:
            t = min(1.0, -z)
            taper_x = 1.0 - 0.24 * (t ** 1.35)
            taper_y = 1.0 - 0.14 * (t ** 1.4)
            x *= taper_x
            y *= taper_y
            if y < 0:
                y -= 0.06 * exp(-((x / 0.35) ** 2 + ((z + 0.65) / 0.35) ** 2))
        # 鼻梁微微前突
        if y < -0.5 and abs(x) < 0.22 and -0.25 < z < 0.20:
            nose_bump = 0.095 * exp(-((x / 0.11) ** 2 + ((z + 0.04) / 0.18) ** 2))
            y -= nose_bump
        vt.co.x = x * radii[0]
        vt.co.y = y * radii[1]
        vt.co.z = z * radii[2]

    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            nx = co.x / max(radii[0], 1e-4)
            ny = co.y / max(radii[1], 1e-4)
            nz = co.z / max(radii[2], 1e-4)
            # 方位角以 -Y 为 0（对应 u = 0.5）
            ang = atan2(nx, -ny)  # [-pi, pi]
            u_coord = 0.5 + ang / tau
            # 仰角：顶部 +Z -> v=1.0（对应贴图顶部 yy=0）
            r_xy = max(1e-5, sqrt(nx * nx + ny * ny))
            elev = atan2(nz, r_xy)  # [-pi/2, pi/2]
            v_coord = 0.5 + elev / pi
            loop[uv_layer].uv = (u_coord, v_coord)

    # 修复背面接缝 UV 跨界拉扯
    for f in bm.faces:
        us = [loop[uv_layer].uv.x for loop in f.loops]
        if max(us) - min(us) > 0.5:
            for loop in f.loops:
                if loop[uv_layer].uv.x < 0.5:
                    loop[uv_layer].uv.x += 1.0

    return finish_bm(scene, name, bm, material, parent, pos=center, smooth=True, auto_uv=False)


def loft(scene, name, slices, material, parent, segs=12, cap_bottom=True, cap_top=True):
    """平滑放样体，支持 (pos, rx, ry) 或 (pos, rx, ry, y_shift)。"""
    bm = bmesh.new()
    rings = []
    for sl in slices:
        pos_xyz, rx, ry = sl[0], sl[1], sl[2]
        c = Vector(pos_xyz)
        ring = [bm.verts.new(c + Vector((cos(k / segs * tau) * rx, sin(k / segs * tau) * ry, 0.0))) for k in range(segs)]
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    if cap_bottom:
        bm.faces.new(rings[0][::-1])
    if cap_top:
        bm.faces.new(rings[-1])
    return finish_bm(scene, name, bm, material, parent, smooth=True)


def tube_chain(scene, name, points_r, material, parent, segs=10):
    """多段连续管体（采用平行传输稳健标架，杜绝竖直肢体跨 -Z 时圆环扭曲成麻花）。"""
    bm = bmesh.new()
    rings = []
    n = len(points_r)
    prev_t = None
    u_vec = None
    v_vec = None
    for idx, (pt, rx, ry) in enumerate(points_r):
        p = Vector(pt)
        if idx == 0:
            t = (Vector(points_r[1][0]) - p).normalized()
            ref = Vector((0.0, -1.0, 0.0)) if abs(t.y) < 0.92 else Vector((1.0, 0.0, 0.0))
            u_vec = ref.cross(t).normalized()
            v_vec = t.cross(u_vec).normalized()
        else:
            t = (p - Vector(points_r[idx - 1][0])).normalized() if idx == n - 1 else (Vector(points_r[idx + 1][0]) - Vector(points_r[idx - 1][0])).normalized()
            # 平行传输：将前一个正交基投影到新切面，确保零 180° 翻转
            u_proj = u_vec - t * u_vec.dot(t)
            if u_proj.length < 1e-5:
                ref = Vector((0.0, -1.0, 0.0)) if abs(t.y) < 0.92 else Vector((1.0, 0.0, 0.0))
                u_vec = ref.cross(t).normalized()
            else:
                u_vec = u_proj.normalized()
            v_vec = t.cross(u_vec).normalized()
        prev_t = t
        ring = [bm.verts.new(p + u_vec * (cos(k / segs * tau) * rx) + v_vec * (sin(k / segs * tau) * ry)) for k in range(segs)]
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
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


def hemi_dome(scene, name, center, radii, material, parent, u=16, v=8, z_cut=-0.12):
    """半覆式圆顶壳体（用于自然发冠与半覆安全头盔，绝不遮挡眼睛和脸部）。"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    kill = [vt for vt in bm.verts if vt.co.z < z_cut]
    if kill:
        bmesh.ops.delete(bm, geom=kill, context='VERTS')
    for vt in bm.verts:
        vt.co.x *= radii[0]
        vt.co.y *= radii[1]
        vt.co.z *= radii[2]
    return finish_bm(scene, name, bm, material, parent, pos=center, smooth=True)


def box(scene, name, center, size, material, parent, bevel=0.0, rot=(0, 0, 0), smooth=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.36)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES')
    ob = finish_bm(scene, name, bm, material, parent, pos=center, smooth=smooth)
    if rot != (0, 0, 0):
        ob.rotation_euler = Euler(rot, 'XYZ')
    return ob


def build_shoe(scene, name, foot_x, h, m_shoe, m_sole, parent, sandal=False):
    """有鞋底、鞋帮、圆润鞋头轮廓的现代鞋履（鞋底与鞋帮同坐标中心严丝合缝）。"""
    # 鞋底（脚跟在 y=+0.065h，脚尖在 y=-0.145h，中心 y=-0.038h）
    loft(scene, f'{name}_Sole', [
        ((foot_x, -0.038 * h, 0.002 * h), 0.048 * h, 0.112 * h),
        ((foot_x, -0.038 * h, 0.026 * h), 0.049 * h, 0.114 * h),
    ], m_sole, parent, segs=12)
    if sandal:
        box(scene, f'{name}_Strap1', (foot_x, -0.075 * h, 0.048 * h), (0.088 * h, 0.046 * h, 0.026 * h), m_shoe, parent, bevel=0.008, smooth=True)
        box(scene, f'{name}_Strap2', (foot_x, 0.000 * h, 0.056 * h), (0.084 * h, 0.044 * h, 0.030 * h), m_shoe, parent, bevel=0.008, smooth=True)
    else:
        loft(scene, f'{name}_Upper', [
            ((foot_x, -0.036 * h, 0.022 * h), 0.046 * h, 0.108 * h),
            ((foot_x, -0.024 * h, 0.056 * h), 0.043 * h, 0.094 * h),
            ((foot_x, 0.008 * h, 0.092 * h), 0.039 * h, 0.054 * h),
        ], m_shoe, parent, segs=12)


def build_hand(scene, name, wrist_pos, side, h, m_skin, parent):
    """带手掌与拇指分型轮廓的自然手部（告别圆球手）。"""
    wx, wy, wz = wrist_pos
    # 手掌扁弧块
    box(scene, f'{name}_Palm', (wx, wy - 0.006 * h, wz - 0.046 * h),
        (0.032 * h, 0.064 * h, 0.082 * h), m_skin, parent, bevel=0.012, smooth=True)
    # 合并自然微弯四指尖
    box(scene, f'{name}_Fingers', (wx - side * 0.006 * h, wy - 0.010 * h, wz - 0.098 * h),
        (0.024 * h, 0.054 * h, 0.052 * h), m_skin, parent, bevel=0.009, rot=(0.0, side * 0.16, 0.0), smooth=True)
    # 拇指
    tube_chain(scene, f'{name}_Thumb', [
        ((wx - side * 0.008 * h, wy - 0.028 * h, wz - 0.032 * h), 0.012 * h, 0.011 * h),
        ((wx - side * 0.014 * h, wy - 0.050 * h, wz - 0.068 * h), 0.010 * h, 0.009 * h),
    ], m_skin, parent, segs=7)


def export_verify_and_publish(asset_id, file_stem, root, pivot_nodes, publish_filename='near.glb',
                              cam_dir=(1.1, -3.1, 0.18), lens=54, out_override=None, ver_override=None,
                              render_preview=True):
    if out_override is not None:
        out, ver_str = out_override, ver_override
    else:
        out, ver_str = next_version_dir(asset_id)

    scene = bpy.context.scene
    bpy.context.view_layer.update()
    all_m = [o for o in root.children_recursive if o.type == 'MESH']
    min_z = min((o.matrix_world @ v.co).z for o in all_m for v in o.data.vertices)
    if abs(min_z) > 1e-5:
        for ch in root.children:
            ch.location.z -= min_z
        bpy.context.view_layer.update()

    # 按枢轴节点分别合批（确保 Head / Arm.L / Arm.R / Leg.L / Leg.R 独立可旋转且 DrawCall 极低）
    def select(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    for piv in pivot_nodes:
        pieces = [o for o in piv.children if o.type == 'MESH']
        if len(pieces) >= 2:
            for o in pieces:
                o.data.transform(o.matrix_basis)
                o.matrix_basis.identity()
            select(pieces)
            bpy.ops.object.join()
            joined = bpy.context.view_layer.objects.active
            joined.name = f'{piv.name}_Mesh'

    glb = out / f'{file_stem}.glb'
    select([root, *root.children_recursive])
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format='GLB',
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_normals=True,
        export_materials='EXPORT',
    )

    # 重导至空白场景进行严格几何检验并渲染预览图
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    mats = sorted({m.name for o in meshes for m in o.data.materials if m})
    tris = sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons)
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    dim = hi - lo

    if render_preview:
        scene = bpy.context.scene
        scene.render.engine = 'BLENDER_EEVEE'
        scene.render.resolution_x = 640
        scene.render.resolution_y = 800
        scene.view_settings.view_transform = 'AgX'
        w = bpy.data.worlds.new('Studio')
        w.use_nodes = True
        bg = w.node_tree.nodes.get('Background')
        bg.inputs['Color'].default_value = (0.34, 0.36, 0.39, 1.0)
        bg.inputs['Strength'].default_value = 0.92
        scene.world = w

        for nm, loc, energy, sz in [
            ('Key', (2.6, -3.2, 3.6), 240, 2.2),
            ('Fill', (-2.4, -2.0, 2.2), 100, 2.6),
            ('Rim', (0.4, 3.0, 2.8), 110, 2.0),
        ]:
            ld = bpy.data.lights.new(nm, 'AREA')
            ld.energy = energy
            ld.size = sz
            lo_ob = bpy.data.objects.new(nm, ld)
            scene.collection.objects.link(lo_ob)
            lo_ob.location = loc
            lo_ob.rotation_euler = (Vector((0, 0, 0.9)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()

        cd = bpy.data.cameras.new('Cam')
        cd.lens = lens
        cam = bpy.data.objects.new('Cam', cd)
        scene.collection.objects.link(cam)
        scene.camera = cam
        mid = (lo + hi) * 0.5
        cam.location = mid + Vector(cam_dir)
        cam.rotation_euler = (mid - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(out / f'{file_stem}-front.png')
        bpy.ops.render.render(write_still=True)

    # 同步发布自包含 GLB 到 client/public/models/<asset_id>/<ver_str>/<publish_filename>
    pub_dir = REPO / 'client/public/models' / asset_id / ver_str
    pub_dir.mkdir(parents=True, exist_ok=True)
    pub_glb = pub_dir / publish_filename
    shutil.copy2(glb, pub_glb)

    report = {
        'asset_id': asset_id,
        'version': ver_str,
        'glb_file': str(glb.relative_to(REPO)),
        'published_path': f'/models/{asset_id}/{ver_str}/{publish_filename}',
        'bytes': glb.stat().st_size,
        'triangles': tris,
        'meshes': len(meshes),
        'materials': mats,
        'dimensions_m': [round(dim.x, 3), round(dim.y, 3), round(dim.z, 3)],
        'three_dimensions_m': [round(dim.x, 3), round(dim.z, 3), round(dim.y, 3)],
        'lowest_z_m': round(lo.z, 4),
    }
    if out_override is None:
        (out / 'asset.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'DONE {asset_id} ({file_stem}) {ver_str}: {tris} tris, {glb.stat().st_size // 1024}KB, dim={report["dimensions_m"]}, lo_z={lo.z:.4f}')
    return report


def build_human_v3(asset_id, file_stem, root_name, cfg, publish_filename='near.glb',
                   out_override=None, ver_override=None, render_preview=True):
    """半写实高辨识 NPC 构造器 v3：自然 PBR 面部与织物 + 解剖曲线 + 丰富广州生活道具。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    h = cfg['height'] / 1.70
    gender = cfg.get('gender', 'male')
    age = cfg.get('age', 'young')
    is_fem = (gender == 'female')

    m_face = make_face_pbr_mat('FacePBR', cfg.get('skin', 'EBC2A4'), gender=gender, age=age, brow_hex=cfg.get('hair', '221E1D'))
    m_skin = make_solid_mat('Skin', cfg.get('skin', 'EBC2A4'), roughness=0.54)
    m_hair = make_solid_mat('Hair', cfg.get('hair', '1F1C1B'), roughness=0.46)
    m_top = make_fabric_mat('TopCloth', cfg['top'], roughness=0.78, neutral_tint=cfg.get('tintable_top', False))
    m_inner = make_fabric_mat('InnerCloth', cfg.get('inner', 'F0EEEA'), roughness=0.82)
    m_pants = make_fabric_mat('PantsCloth', cfg['pants'], roughness=0.82)
    m_shoe = make_solid_mat('Shoes', cfg.get('shoe', '30353E'), roughness=0.58)
    m_sole = make_solid_mat('ShoeSole', cfg.get('sole', 'E2E4E8'), roughness=0.72)
    m_bag = make_fabric_mat('BagProp', cfg.get('bag_color', 'D8D0C4'), roughness=0.74)
    m_metal = make_solid_mat('MetalAcc', '9EA6B0', metallic=0.82, roughness=0.28)
    m_belt = make_solid_mat('BeltDark', '282422', roughness=0.50)

    root = link(scene, root_name)
    head_piv = link(scene, 'Head', pos=(0.0, 0.0, 1.44 * h), parent=root)
    sh_x = (0.168 if is_fem else 0.192) * h
    arm_l = link(scene, 'Arm.L', pos=(-sh_x, 0.008 * h, 1.355 * h), parent=root)
    arm_r = link(scene, 'Arm.R', pos=(sh_x, 0.008 * h, 1.355 * h), parent=root)
    hip_x = (0.088 if is_fem else 0.094) * h
    leg_l = link(scene, 'Leg.L', pos=(-hip_x, 0.0, 0.875 * h), parent=root)
    leg_r = link(scene, 'Leg.R', pos=(hip_x, 0.0, 0.875 * h), parent=root)

    # === 1. 头部 + 颈部 + 耳朵 + 发型/帽子 ===
    hc = Vector((0.0, -0.006 * h, 1.568 * h))
    build_head_mesh(scene, 'HeadMesh', hc, (0.076 * h, 0.088 * h, 0.104 * h), m_face, head_piv)
    for sx in (-1, 1):
        sphere(scene, f'Ear_{sx}', hc + Vector((sx * 0.074 * h, 0.006 * h, -0.008 * h)),
               (0.013 * h, 0.018 * h, 0.025 * h), m_skin, head_piv, u=8, v=6)
    loft(scene, 'Neck', [
        ((0, 0.005 * h, 1.365 * h), (0.048 if is_fem else 0.056) * h, 0.048 * h),
        ((0, 0.002 * h, 1.435 * h), (0.042 if is_fem else 0.049) * h, 0.044 * h),
        ((0, -0.002 * h, 1.495 * h), (0.040 if is_fem else 0.046) * h, 0.044 * h),
    ], m_skin, head_piv, segs=12)

    hs = cfg.get('hair_style', 'short')
    if hs == 'shoulder_long':
        hemi_dome(scene, 'HairCrown', hc + Vector((0, 0.012 * h, 0.016 * h)), (0.084 * h, 0.096 * h, 0.098 * h), m_hair, head_piv, z_cut=-0.05)
        for sx in (-1, 1):
            tube_chain(scene, f'HairSide_{sx}', [
                (hc + Vector((sx * 0.072 * h, 0.012 * h, 0.02 * h)), 0.026 * h, 0.038 * h),
                (hc + Vector((sx * 0.080 * h, 0.026 * h, -0.08 * h)), 0.025 * h, 0.032 * h),
                (hc + Vector((sx * 0.082 * h, 0.030 * h, -0.17 * h)), 0.020 * h, 0.024 * h),
            ], m_hair, head_piv, segs=8)
        loft(scene, 'HairBack', [
            (hc + Vector((0, 0.064 * h, -0.175 * h)), 0.078 * h, 0.026 * h),
            (hc + Vector((0, 0.072 * h, -0.06 * h)), 0.084 * h, 0.034 * h),
            (hc + Vector((0, 0.056 * h, 0.04 * h)), 0.078 * h, 0.040 * h),
        ], m_hair, head_piv, segs=10)
    elif hs == 'bob':
        hemi_dome(scene, 'HairCrown', hc + Vector((0, 0.012 * h, 0.016 * h)), (0.086 * h, 0.097 * h, 0.098 * h), m_hair, head_piv, z_cut=-0.08)
        for sx in (-1, 1):
            tube_chain(scene, f'HairBob_{sx}', [
                (hc + Vector((sx * 0.072 * h, 0.014 * h, 0.02 * h)), 0.028 * h, 0.038 * h),
                (hc + Vector((sx * 0.078 * h, 0.024 * h, -0.055 * h)), 0.028 * h, 0.034 * h),
            ], m_hair, head_piv, segs=9)
        loft(scene, 'HairBackBob', [
            (hc + Vector((0, 0.062 * h, -0.065 * h)), 0.082 * h, 0.034 * h),
            (hc + Vector((0, 0.054 * h, 0.035 * h)), 0.080 * h, 0.040 * h),
        ], m_hair, head_piv, segs=10)
    elif hs == 'bun':
        hemi_dome(scene, 'HairCrown', hc + Vector((0, 0.010 * h, 0.016 * h)), (0.083 * h, 0.095 * h, 0.096 * h), m_hair, head_piv, z_cut=-0.05)
        sphere(scene, 'HairBun', hc + Vector((0, 0.104 * h, -0.018 * h)), (0.044 * h, 0.040 * h, 0.042 * h), m_hair, head_piv, u=12, v=8)
    elif hs == 'cap':
        m_cap = make_fabric_mat('CapCloth', cfg.get('cap_color', '333840'), roughness=0.72)
        hemi_dome(scene, 'HairBack', hc + Vector((0, 0.018 * h, 0.008 * h)), (0.080 * h, 0.088 * h, 0.086 * h), m_hair, head_piv, z_cut=-0.10)
        hemi_dome(scene, 'CapDome', hc + Vector((0, 0.004 * h, 0.034 * h)), (0.086 * h, 0.096 * h, 0.082 * h), m_cap, head_piv, z_cut=0.05)
        box(scene, 'CapBrim', hc + Vector((0, -0.092 * h, 0.046 * h)), (0.140 * h, 0.085 * h, 0.010 * h),
            m_cap, head_piv, bevel=0.004, rot=(radians(10), 0, 0), smooth=True)
    else:
        # 利落男士/中年短发（半覆自然贴合发冠 + 两侧鬓角，绝不出现“额头黑香肠”）
        hemi_dome(scene, 'HairCrown', hc + Vector((0, 0.010 * h, 0.018 * h)), (0.083 * h, 0.094 * h, 0.094 * h), m_hair, head_piv, z_cut=0.02)
        for sx in (-1, 1):
            box(scene, f'Sideburn_{sx}', hc + Vector((sx * 0.072 * h, 0.004 * h, 0.004 * h)),
                (0.014 * h, 0.034 * h, 0.048 * h), m_hair, head_piv, bevel=0.005, smooth=True)

    if cfg.get('glasses'):
        m_gl = make_solid_mat('GlassesFrame', '1E2228', metallic=0.3, roughness=0.35)
        for sx in (-1, 1):
            box(scene, f'GlassRim_{sx}', hc + Vector((sx * 0.031 * h, -0.088 * h, 0.012 * h)),
                (0.040 * h, 0.008 * h, 0.026 * h), m_gl, head_piv, bevel=0.003)
        box(scene, 'GlassBridge', hc + Vector((0, -0.089 * h, 0.014 * h)), (0.024 * h, 0.008 * h, 0.006 * h), m_gl, head_piv)

    # === 2. 自然解剖曲线躯干（斜方肌→胸廓→腰→衣摆 + 无缝开衫/内搭/领口） ===
    chest_rx = (0.145 if is_fem else 0.168) * h
    waist_rx = (0.118 if is_fem else 0.142) * h
    hip_rx = (0.148 if is_fem else 0.152) * h
    chest_ry = (0.096 if is_fem else 0.106) * h
    waist_ry = (0.082 if is_fem else 0.092) * h

    # 外衣/上衣主躯干（自然斜肩过渡，绝无硬方边）
    loft(scene, 'Torso', [
        ((0, 0.005 * h, 0.875 * h), hip_rx, 0.098 * h),
        ((0, 0.002 * h, 0.990 * h), waist_rx, waist_ry),
        ((0, -0.004 * h, 1.165 * h), chest_rx * 0.96, chest_ry),
        ((0, 0.002 * h, 1.320 * h), chest_rx * 1.04, chest_ry * 0.94),
        ((0, 0.006 * h, 1.385 * h), (0.125 if is_fem else 0.145) * h, 0.072 * h),
        ((0, 0.005 * h, 1.418 * h), 0.068 * h, 0.056 * h),
    ], m_top, root, segs=16)

    # 领口/内搭：使用自然曲面小 V 领/翻领，而非突兀白方块
    if cfg.get('open_jacket'):
        # 曲面贴合的内搭胸口（平滑贴服无突出块）
        loft(scene, 'InnerFront', [
            ((0, -0.044 * h, 0.900 * h), 0.048 * h, 0.056 * h),
            ((0, -0.046 * h, 1.150 * h), 0.052 * h, 0.068 * h),
            ((0, -0.036 * h, 1.335 * h), 0.048 * h, 0.062 * h),
            ((0, -0.016 * h, 1.385 * h), 0.044 * h, 0.048 * h),
        ], m_inner, root, segs=12)
        # 两侧翻领顺滑饰条
        for sx in (-1, 1):
            tube_chain(scene, f'Lapel_{sx}', [
                ((sx * 0.052 * h, -0.092 * h, 0.92 * h), 0.014 * h, 0.010 * h),
                ((sx * 0.056 * h, -0.104 * h, 1.16 * h), 0.016 * h, 0.011 * h),
                ((sx * 0.054 * h, -0.078 * h, 1.37 * h), 0.018 * h, 0.012 * h),
                ((sx * 0.022 * h, 0.038 * h, 1.42 * h), 0.014 * h, 0.012 * h),
            ], m_top, root, segs=7)
    elif cfg.get('zipper'):
        # 细拉链条 + 立体小立领
        loft(scene, 'Collar', [
            ((0, 0.004 * h, 1.385 * h), 0.066 * h, 0.060 * h),
            ((0, 0.004 * h, 1.432 * h), 0.062 * h, 0.056 * h),
        ], m_top, root, segs=12)
        box(scene, 'ZipLine', (0, -chest_ry - 0.003 * h, 1.15 * h), (0.010 * h, 0.008 * h, 0.45 * h), m_metal, root)
    else:
        # 衬衫/POLO 翻领或圆领口
        loft(scene, 'CollarTrim', [
            ((0, 0.002 * h, 1.382 * h), 0.066 * h, 0.060 * h),
            ((0, 0.002 * h, 1.418 * h), 0.060 * h, 0.055 * h),
        ], m_top, root, segs=12)

    # 骨盆与腰带过渡（圆润贴合，连接双腿无方盒感）
    loft(scene, 'Pelvis', [
        ((0, 0.004 * h, 0.785 * h), hip_rx * 0.86, 0.088 * h),
        ((0, 0.005 * h, 0.860 * h), hip_rx * 1.01, 0.098 * h),
        ((0, 0.004 * h, 0.905 * h), hip_rx * 0.98, 0.096 * h),
    ], m_pants, root, segs=14)
    if cfg.get('belt', True):
        loft(scene, 'WaistBelt', [
            ((0, 0.004 * h, 0.872 * h), hip_rx * 1.02, 0.100 * h),
            ((0, 0.004 * h, 0.902 * h), hip_rx * 1.01, 0.099 * h),
        ], m_belt, root, segs=14)

    # === 3. 自然连续手臂（无外露肩球，带袖口与自然手掌） ===
    short_sleeve = cfg.get('short_sleeve', True)
    mid_sleeve = cfg.get('mid_sleeve', False)
    r_sh = (0.044 if is_fem else 0.050) * h
    r_elb = (0.036 if is_fem else 0.041) * h
    r_wri = (0.028 if is_fem else 0.032) * h

    for sx, piv, nm in ((-1, arm_l, 'L'), (1, arm_r, 'R')):
        p_sh = (sx * sh_x, 0.006 * h, 1.352 * h)
        p_mid_up = (sx * (sh_x + 0.046 * h), 0.004 * h, 1.210 * h)
        p_elb = (sx * (sh_x + 0.072 * h), 0.012 * h, 1.095 * h)
        p_mid_lo = (sx * (sh_x + 0.092 * h), -0.008 * h, 0.975 * h)
        p_wri = (sx * (sh_x + 0.106 * h), -0.024 * h, 0.855 * h)

        # 圆滑肩头（略嵌入躯干外缘，摆动不露缝）
        sphere(scene, f'ShoulderCap_{nm}', (sx * (sh_x - 0.010 * h), 0.006 * h, 1.350 * h),
               (r_sh * 1.02, r_sh * 0.96, r_sh * 0.98), m_top, piv, u=10, v=8)

        if short_sleeve:
            tube_chain(scene, f'Sleeve_{nm}', [
                (p_sh, r_sh, r_sh * 0.95),
                (p_mid_up, r_elb * 1.12, r_elb * 1.08),
            ], m_top, piv, segs=10)
            tube_chain(scene, f'ForearmSkin_{nm}', [
                (p_mid_up, r_elb * 0.92, r_elb * 0.90),
                (p_elb, r_elb * 0.88, r_elb * 0.86),
                (p_wri, r_wri, r_wri * 0.94),
            ], m_skin, piv, segs=10)
        elif mid_sleeve:
            tube_chain(scene, f'Sleeve_{nm}', [
                (p_sh, r_sh, r_sh * 0.95),
                (p_elb, r_elb * 1.05, r_elb * 1.02),
                (p_mid_lo, r_wri * 1.16, r_wri * 1.12),
            ], m_top, piv, segs=10)
            tube_chain(scene, f'ForearmSkin_{nm}', [
                (p_mid_lo, r_wri * 1.04, r_wri * 1.00),
                (p_wri, r_wri, r_wri * 0.94),
            ], m_skin, piv, segs=10)
        else:
            tube_chain(scene, f'LongSleeve_{nm}', [
                (p_sh, r_sh, r_sh * 0.95),
                (p_elb, r_elb * 1.08, r_elb * 1.04),
                (p_wri, r_wri * 1.14, r_wri * 1.10),
            ], m_top, piv, segs=10)

        build_hand(scene, f'Hand_{nm}', p_wri, sx, h, m_skin, piv)

    # === 4. 自然连续腿部 + 裤脚 + 鞋履 ===
    shorts = cfg.get('shorts', False)
    capri = cfg.get('capri', False)
    r_th = (0.064 if is_fem else 0.068) * h
    r_kn = (0.050 if is_fem else 0.053) * h
    r_ank = (0.036 if is_fem else 0.039) * h

    for sx, piv, nm in ((-1, leg_l, 'L'), (1, leg_r, 'R')):
        lx = sx * hip_x
        p_hip = (lx, 0.004 * h, 0.870 * h)
        p_kn = (lx, -0.004 * h, 0.490 * h)
        p_mid_calf = (lx, 0.006 * h, 0.300 * h)
        p_ank = (lx, 0.010 * h, 0.088 * h)

        if shorts:
            tube_chain(scene, f'ShortsLeg_{nm}', [
                (p_hip, r_th * 1.06, r_th * 1.04),
                (p_kn, r_kn * 1.14, r_kn * 1.12),
            ], m_pants, piv, segs=10)
            tube_chain(scene, f'BareCalf_{nm}', [
                (p_kn, r_kn * 0.86, r_kn * 0.86),
                (p_mid_calf, r_kn * 0.88, r_kn * 0.92),
                (p_ank, r_ank * 0.88, r_ank * 0.92),
            ], m_skin, piv, segs=10)
        elif capri:
            tube_chain(scene, f'CapriLeg_{nm}', [
                (p_hip, r_th * 1.06, r_th * 1.04),
                (p_kn, r_kn * 1.10, r_kn * 1.08),
                (p_mid_calf, r_kn * 1.00, r_kn * 1.00),
            ], m_pants, piv, segs=10)
            tube_chain(scene, f'BareAnkle_{nm}', [
                (p_mid_calf, r_ank * 1.02, r_ank * 1.02),
                (p_ank, r_ank * 0.88, r_ank * 0.92),
            ], m_skin, piv, segs=10)
        else:
            tube_chain(scene, f'PantsLeg_{nm}', [
                (p_hip, r_th * 1.05, r_th * 1.04),
                (p_kn, r_kn * 1.08, r_kn * 1.06),
                (p_ank, r_ank * 1.24, r_ank * 1.20),
            ], m_pants, piv, segs=10)

        build_shoe(scene, f'Shoe_{nm}', lx, h, m_shoe, m_sole, piv, sandal=cfg.get('sandal', False))

    # === 5. 广州生活专属道具（提袋/背包/胸包/托特包/拉杆箱/雨伞） ===
    prop = cfg.get('prop', 'none')
    if prop == 'hand_bag':
        bx = -(sh_x + 0.115 * h)
        # 帆布/豆浆早餐手提袋挂在左手
        box(scene, 'HandBagBody', (bx, -0.025 * h, 0.56 * h), (0.095 * h, 0.20 * h, 0.24 * h), m_bag, arm_l, bevel=0.022, smooth=True)
        for dy in (-0.055 * h, 0.055 * h):
            box(scene, f'Handle_{dy:.2f}', (bx, -0.025 * h + dy, 0.72 * h), (0.016 * h, 0.018 * h, 0.12 * h), m_bag, arm_l)
    elif prop == 'tote_r':
        tx = sh_x + 0.088 * h
        box(scene, 'ToteBody', (tx, 0.020 * h, 0.88 * h), (0.090 * h, 0.24 * h, 0.28 * h), m_bag, root, bevel=0.020, smooth=True)
        for dy in (-0.065 * h, 0.065 * h):
            tube_chain(scene, f'ToteStrap_{dy:.2f}', [
                ((tx, 0.020 * h + dy, 1.00 * h), 0.010 * h, 0.008 * h),
                ((sh_x - 0.025 * h, 0.008 * h + dy * 0.4, 1.38 * h), 0.010 * h, 0.008 * h),
            ], m_bag, root, segs=6)
    elif prop == 'backpack':
        box(scene, 'BackpackBody', (0, 0.155 * h, 1.15 * h), (0.28 * h, 0.14 * h, 0.39 * h), m_bag, root, bevel=0.032, smooth=True)
        box(scene, 'BackpackPocket', (0, 0.228 * h, 1.04 * h), (0.22 * h, 0.036 * h, 0.15 * h), m_bag, root, bevel=0.012, smooth=True)
        for sx in (-1, 1):
            tube_chain(scene, f'PackStrap_{sx}', [
                ((sx * 0.105 * h, 0.105 * h, 1.34 * h), 0.018 * h, 0.008 * h),
                ((sx * 0.115 * h, -0.095 * h, 1.24 * h), 0.018 * h, 0.008 * h),
                ((sx * 0.118 * h, -0.085 * h, 1.02 * h), 0.018 * h, 0.008 * h),
            ], m_bag, root, segs=6)
    elif prop == 'chest_bag':
        box(scene, 'ChestBag', (0.045 * h, -0.115 * h, 1.14 * h), (0.14 * h, 0.055 * h, 0.19 * h),
            m_bag, root, bevel=0.016, rot=(0, radians(-22), 0), smooth=True)
        tube_chain(scene, 'ChestStrap', [
            ((-0.115 * h, -0.075 * h, 1.36 * h), 0.014 * h, 0.006 * h),
            ((0.045 * h, -0.118 * h, 1.14 * h), 0.014 * h, 0.006 * h),
            ((0.145 * h, -0.030 * h, 0.96 * h), 0.014 * h, 0.006 * h),
        ], m_bag, root, segs=6)
    elif prop == 'luggage':
        # 旅客拉杆登机箱（挂在右手旁）
        m_case = make_solid_mat('LuggageShell', cfg.get('bag_color', '33485E'), metallic=0.18, roughness=0.36)
        m_wheel = make_solid_mat('LuggageWheel', '1B1E24', roughness=0.75)
        lx = sh_x + 0.155 * h
        box(scene, 'Suitcase', (lx, 0.055 * h, 0.34 * h), (0.21 * h, 0.34 * h, 0.50 * h), m_case, root, bevel=0.025, smooth=True)
        for wx in (-0.07 * h, 0.07 * h):
            for wy in (-0.11 * h, 0.11 * h):
                sphere(scene, f'CaseWheel_{wx:.2f}_{wy:.2f}', (lx + wx, 0.055 * h + wy, 0.045 * h),
                       (0.032 * h, 0.032 * h, 0.032 * h), m_wheel, root, u=8, v=6)
        for rx in (-0.048 * h, 0.048 * h):
            tube_chain(scene, f'CaseRod_{rx:.2f}', [
                ((lx + rx, 0.055 * h, 0.58 * h), 0.009 * h, 0.009 * h),
                ((lx + rx * 0.85, -0.015 * h, 0.84 * h), 0.009 * h, 0.009 * h),
            ], m_metal, root, segs=6)
        box(scene, 'CaseHandle', (lx, -0.015 * h, 0.85 * h), (0.11 * h, 0.022 * h, 0.024 * h), m_wheel, root, bevel=0.006)
    elif prop == 'umbrella':
        # 雨天撑伞路人（高举简洁深海蓝雨伞）
        m_umb = make_fabric_mat('UmbrellaCloth', cfg.get('bag_color', '244B73'), roughness=0.45)
        ux = sh_x + 0.095 * h
        uy = -0.030 * h
        tube_chain(scene, 'UmbShaft', [
            ((ux, uy, 0.86 * h), 0.008 * h, 0.008 * h),
            ((ux * 0.65, uy - 0.02 * h, 1.96 * h), 0.008 * h, 0.008 * h),
        ], m_metal, root, segs=8)
        # 撑开的八角圆润伞面（居中覆盖头顶）
        bm = bmesh.new()
        segs = 12
        apex = bm.verts.new(Vector((ux * 0.55, uy - 0.02 * h, 2.02 * h)))
        mid_r = [bm.verts.new(Vector((ux * 0.55 + cos(k / segs * tau) * 0.34 * h,
                                      uy - 0.02 * h + sin(k / segs * tau) * 0.34 * h, 1.94 * h))) for k in range(segs)]
        out_r = [bm.verts.new(Vector((ux * 0.55 + cos(k / segs * tau) * 0.54 * h,
                                      uy - 0.02 * h + sin(k / segs * tau) * 0.54 * h, 1.79 * h))) for k in range(segs)]
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((apex, mid_r[k], mid_r[nk]))
            bm.faces.new((mid_r[k], out_r[k], out_r[nk], mid_r[nk]))
        finish_bm(scene, 'UmbrellaCanopy', bm, m_umb, root, smooth=True)

    return export_verify_and_publish(
        asset_id, file_stem, root, [root, head_piv, arm_l, arm_r, leg_l, leg_r],
        publish_filename=publish_filename,
        out_override=out_override,
        ver_override=ver_override,
        render_preview=render_preview,
    )


def main():
    results = []

    # 1. 重构升级 6 位网约车具名乘客 + 1 位碰瓷男子（全量升级 PBR 面部/织物/手掌/发型）
    named_chars = [
        ('gz-pax-aunt-fang', 'pax-aunt-fang', 'PaxAuntFang', {
            'height': 1.60, 'gender': 'female', 'age': 'mid', 'skin': 'E8BEA2', 'hair': '262120',
            'hair_style': 'bob', 'top': 'E07C48', 'inner': 'F4F1EA', 'pants': '49505C',
            'shoe': 'E2E0DC', 'open_jacket': True, 'short_sleeve': True, 'capri': True,
            'prop': 'hand_bag', 'bag_color': 'EFE2B8',
        }),
        ('gz-pax-office-chen', 'pax-office-chen', 'PaxOfficeChen', {
            'height': 1.75, 'gender': 'male', 'age': 'young', 'skin': 'E8C2A4', 'hair': '1C1B1E',
            'hair_style': 'short', 'glasses': True, 'top': '88A8C8', 'pants': '262B34',
            'shoe': '4E3629', 'sole': '2C221D', 'short_sleeve': True,
            'prop': 'backpack', 'bag_color': '252A32',
        }),
        ('gz-pax-lady-lin', 'pax-lady-lin', 'PaxLadyLin', {
            'height': 1.63, 'gender': 'female', 'age': 'young', 'skin': 'F0CAB0', 'hair': '1D1B1C',
            'hair_style': 'shoulder_long', 'top': 'D89EA5', 'inner': 'F6F4F0', 'pants': 'C9BFA8',
            'shoe': 'EAE4D8', 'open_jacket': True, 'short_sleeve': False, 'mid_sleeve': True,
            'prop': 'tote_r', 'bag_color': 'ECE6DA',
        }),
        ('gz-pax-uncle-wang', 'pax-uncle-wang', 'PaxUncleWang', {
            'height': 1.66, 'gender': 'male', 'age': 'elder', 'skin': 'DFB594', 'hair': '9EA3AA',
            'hair_style': 'short', 'top': 'A6B8B8', 'pants': '253348', 'shoe': '6B4A34', 'sole': '38291F',
            'short_sleeve': True, 'sandal': True, 'prop': 'hand_bag', 'bag_color': '5C4636',
        }),
        ('gz-pax-youth-qiang', 'pax-youth-qiang', 'PaxYouthQiang', {
            'height': 1.73, 'gender': 'male', 'age': 'young', 'skin': 'E5BB9B', 'hair': '1C1C20',
            'hair_style': 'short', 'top': 'D4A646', 'pants': '2A425E', 'shoe': 'E4E6EA',
            'short_sleeve': True, 'shorts': True, 'belt': False,
            'prop': 'chest_bag', 'bag_color': '23364D',
        }),
        ('gz-pax-mom-su', 'pax-mom-su', 'PaxMomSu', {
            'height': 1.61, 'gender': 'female', 'age': 'young', 'skin': 'EFC9B0', 'hair': '201D1E',
            'hair_style': 'bun', 'top': 'B8A5C8', 'inner': 'F7F5F2', 'pants': '354B6B',
            'shoe': 'E4DFD4', 'open_jacket': True, 'short_sleeve': False, 'mid_sleeve': True,
            'prop': 'tote_r', 'bag_color': 'DFC8CC',
        }),
        ('gz-npc-scammer', 'npc-scammer', 'NpcScammer', {
            'height': 1.72, 'gender': 'male', 'age': 'mid', 'skin': 'DCAF8E', 'hair': '242224',
            'hair_style': 'cap', 'cap_color': '343942', 'top': '943D3D', 'pants': '242830',
            'shoe': 'CFD2D6', 'zipper': True, 'short_sleeve': False, 'belt': False,
        }),
    ]

    for asset_id, stem, root_name, cfg in named_chars:
        results.append(build_human_v3(asset_id, stem, root_name, cfg))

    # 2. 升级并扩充全城街边通用市民路人组 gz-npc-pedestrian（6 款剪影，均支持 TopCloth 换色）
    ped_out, ped_ver = next_version_dir('gz-npc-pedestrian')
    ped_variants = [
        ('npc-ped-01', 'NpcPed01', {
            'height': 1.74, 'gender': 'male', 'age': 'young', 'skin': 'E8C0A2', 'hair': '1E1D20',
            'hair_style': 'short', 'top': '88AACB', 'pants': '3A414D', 'shoe': '32363E',
            'short_sleeve': True, 'tintable_top': True,
        }),
        ('npc-ped-02', 'NpcPed02', {
            'height': 1.63, 'gender': 'female', 'age': 'young', 'skin': 'F0CBB2', 'hair': '211D1E',
            'hair_style': 'shoulder_long', 'top': 'DFD4C4', 'pants': 'A69882', 'shoe': 'E4E0D8',
            'short_sleeve': True, 'prop': 'tote_r', 'bag_color': '8E7968', 'tintable_top': True,
        }),
        ('npc-ped-03', 'NpcPed03', {
            'height': 1.69, 'gender': 'male', 'age': 'mid', 'skin': 'DFB596', 'hair': '383A40',
            'hair_style': 'short', 'top': 'AAB2BC', 'pants': '29384D', 'shoe': '383A40',
            'short_sleeve': True, 'tintable_top': True,
        }),
        ('npc-ped-04', 'NpcPed04_Traveler', {
            'height': 1.72, 'gender': 'male', 'age': 'young', 'skin': 'E9C3A6', 'hair': '1E1E22',
            'hair_style': 'short', 'top': 'C8D2DC', 'pants': '2E3540', 'shoe': 'E2E4E8',
            'short_sleeve': False, 'zipper': True, 'prop': 'luggage', 'bag_color': '344D67', 'tintable_top': True,
        }),
        ('npc-ped-05', 'NpcPed05_Umbrella', {
            'height': 1.64, 'gender': 'female', 'age': 'young', 'skin': 'EEC9AE', 'hair': '221E1F',
            'hair_style': 'bun', 'top': 'C8D6DF', 'pants': '384658', 'shoe': 'D8D6D0',
            'short_sleeve': False, 'mid_sleeve': True, 'prop': 'umbrella', 'bag_color': '254E7A', 'tintable_top': True,
        }),
        ('npc-ped-06', 'NpcPed06_Local', {
            'height': 1.61, 'gender': 'female', 'age': 'mid', 'skin': 'E4BA9C', 'hair': '332E2D',
            'hair_style': 'bob', 'top': 'D4C2B0', 'pants': '3D4652', 'shoe': '4A4540',
            'short_sleeve': True, 'capri': True, 'prop': 'hand_bag', 'bag_color': 'D68A4C', 'tintable_top': True,
        }),
    ]
    ped_reports = []
    for idx, (stem, root_name, cfg) in enumerate(ped_variants):
        r = build_human_v3(
            'gz-npc-pedestrian', stem, root_name, cfg,
            publish_filename=f'{stem}.glb',
            out_override=ped_out,
            ver_override=ped_ver,
            render_preview=(idx < 5),
        )
        ped_reports.append(r)
        if idx == 0:
            shutil.copy2(ped_out / f'{stem}.glb', REPO / 'client/public/models/gz-npc-pedestrian' / ped_ver / 'near.glb')
    (ped_out / 'asset.json').write_text(json.dumps(ped_reports, indent=2, ensure_ascii=False), encoding='utf-8')
    results.extend(ped_reports)

    summary_path = REPO / '.data/art/_batch1a_summary.json'
    summary_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'BATCH 1A COMPLETE: {len(results)} GLBs published.')


if __name__ == '__main__':
    main()
