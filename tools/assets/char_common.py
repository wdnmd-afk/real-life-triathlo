'''男女主角共享的半写实人体建模、一体化无缝服装拓扑、PBR 面部/织物纹理、统一骨骼绑定与多角度渲染模块。

严格遵循 docs/blender-agent-guide.md 与 docs/execution/09-third-person-home.md：
- 坐标系：正面朝 -Y，顶部朝 +Z，双脚底精准落地 Z = 0
- 统一骨骼命名：Hips / Spine / Chest / Neck / Head / Shoulder.L|R / UpperArm.L|R / LowerArm.L|R / Hand.L|R / UpperLeg.L|R / LowerLeg.L|R / Foot.L|R
- 必配挂点：HelmetSocket（绑定至 Head 骨）、HandProp.R（绑定至 Hand.R 骨）
- 导出自包含 SkinnedMesh GLB（所有 PBR 纹理内嵌，无外部依赖）
'''

import json
from math import atan2, cos, exp, pi, radians, sin, sqrt, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# 程序化 PBR 纹理（面部自然中国青年贴图 + 细腻织物/尼龙 PBR 贴图）
# ---------------------------------------------------------------------------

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


def _height_to_normal(height, strength=1.2):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def _hex_to_srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _hex_to_linear(h):
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def make_solid_material(name, hex_color, metallic=0.0, roughness=0.55):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    rgba = _hex_to_linear(hex_color)
    mat.diffuse_color = rgba
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    return mat


def make_fabric_material(name, hex_color, roughness=0.80, weave_scale=120.0, bump_strength=0.14, sheen=0.08):
    """生成细腻真实的哑光织物/防晒尼龙 PBR 材质（无粗网格马赛克，色准自然）。"""
    size = 256
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    warp = 0.5 + 0.5 * np.sin(xx * tau * weave_scale)
    weft = 0.5 + 0.5 * np.sin(yy * tau * weave_scale)
    rng = np.random.default_rng(abs(hash(name)) % (2 ** 32))
    grain = rng.normal(0.0, 0.03, (size, size)).astype(np.float32)
    height = np.clip(0.42 * warp + 0.42 * weft + 0.16 + grain, 0.0, 1.0)

    base = _hex_to_srgb(hex_color) ** 1.15
    mod = 0.97 + 0.045 * height
    color = np.clip(base[None, None, :] * mod[:, :, None], 0.0, 1.0)
    normal = _height_to_normal(height, strength=0.75)

    img_c = _pack_image(f'{name}_Color', color, 'sRGB')
    img_n = _pack_image(f'{name}_Normal', normal, 'Non-Color')

    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = roughness
    if 'Sheen Weight' in bsdf.inputs:
        bsdf.inputs['Sheen Weight'].default_value = sheen

    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])

    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = img_n
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = bump_strength
    nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def make_face_material(name, skin_hex, gender='male'):
    """
    生成比例舒展、立体干净的半写实东亚青年面部贴图（UV: u=0.5 正前 -Y，v=0..1 下巴到头顶）。
    放大五官占比以精确匹配球柱面投影，并带柔和鼻梁立影、自然眼神光与温润唇色。
    """
    w, h = 512, 512
    vv, uu = np.mgrid[0:h, 0:w].astype(np.float32)
    u = uu / (w - 1)
    v = 1.0 - vv / (h - 1)

    skin = _hex_to_srgb(skin_hex)
    img = np.broadcast_to(skin[None, None, :], (h, w, 3)).copy()
    du = u - 0.5

    # 柔和面部立体明暗（下颌两侧微收影、鼻梁柔和提亮与鼻翼两侧轻影、自然颊晕）
    jaw_shade = np.exp(-(((np.abs(du) - 0.16) / 0.06) ** 2 + ((v - 0.30) / 0.22) ** 2)) * 0.07
    img *= (1.0 - jaw_shade[:, :, None])

    cheek_col = np.array([0.88, 0.58, 0.52], dtype=np.float32)
    cheek_a = 0.18 if gender == 'female' else 0.08
    for sx in (-1.0, 1.0):
        m = np.exp(-(((du - sx * 0.092) / 0.055) ** 2 + ((v - 0.425) / 0.048) ** 2) * 1.4) * cheek_a
        img = img * (1.0 - m[:, :, None]) + cheek_col[None, None, :] * m[:, :, None]

    # 鼻梁高光 + 鼻侧微影 + 柔和鼻底影
    nose_hi = np.exp(-((du / 0.014) ** 2 + ((v - 0.475) / 0.072) ** 2)) * 0.055
    img = np.clip(img + nose_hi[:, :, None], 0.0, 1.0)
    for sx in (-1.0, 1.0):
        ns = np.exp(-(((du - sx * 0.025) / 0.012) ** 2 + ((v - 0.47) / 0.065) ** 2)) * 0.07
        img *= (1.0 - ns[:, :, None])
        nd = np.exp(-(((du - sx * 0.016) / 0.010) ** 2 + ((v - 0.398) / 0.007) ** 2) * 2.2) * 0.24
        img *= (1.0 - nd[:, :, None])
    nose_under = np.exp(-((du / 0.028) ** 2 + ((v - 0.388) / 0.010) ** 2)) * 0.12
    img *= (1.0 - nose_under[:, :, None])

    # 眉毛（更舒展自然）
    brow_col = np.array([0.09, 0.08, 0.08], dtype=np.float32)
    for sx in (-1.0, 1.0):
        bx = du * sx - 0.070
        arch = -0.008 * (bx / 0.048) ** 2 + (0.006 if gender == 'female' else 0.002) * (bx / 0.048)
        by = v - (0.588 + arch)
        thick = 0.0105 if gender == 'male' else 0.0075
        length = 0.052 if gender == 'male' else 0.048
        taper = np.clip(1.0 - (bx / length) ** 2, 0.0, 1.0)
        bm = np.exp(-((by / (thick * (0.45 + 0.65 * taper))) ** 2)) * taper
        bm = np.clip(bm * (0.85 if gender == 'male' else 0.74), 0.0, 0.88)
        img = img * (1.0 - bm[:, :, None]) + brow_col[None, None, :] * bm[:, :, None]

    # 双眼（舒展清秀比例，虹膜饱圆自然，带明显眼神光与上睫线）
    sclera = np.array([0.93, 0.92, 0.91], dtype=np.float32)
    iris_col = np.array([0.13, 0.09, 0.07], dtype=np.float32)
    pupil_col = np.array([0.02, 0.02, 0.02], dtype=np.float32)
    lash_col = np.array([0.07, 0.06, 0.06], dtype=np.float32)
    ey_h = 0.0205 if gender == 'female' else 0.0168
    ey_w = 0.038 if gender == 'female' else 0.036

    for sx in (-1.0, 1.0):
        ex = du - sx * 0.068
        ey = v - 0.520
        # 眼窝柔影
        sock = np.exp(-((ex / (ey_w * 1.3)) ** 2 + ((ey - 0.008) / (ey_h * 1.8)) ** 2)) * 0.08
        img *= (1.0 - sock[:, :, None])

        eye_r = (ex / ey_w) ** 2 + (ey / ey_h) ** 2
        eye_mask = np.clip((1.0 - eye_r) * 7.0, 0.0, 1.0)
        img = img * (1.0 - eye_mask[:, :, None]) + sclera[None, None, :] * eye_mask[:, :, None]

        ir_rad = 0.0195 if gender == 'female' else 0.0175
        ir_r = np.sqrt((ex / ir_rad) ** 2 + ((ey + 0.001) / (ir_rad * 1.02)) ** 2)
        iris_mask = np.clip((1.0 - ir_r) * 8.0, 0.0, 1.0) * eye_mask
        img = img * (1.0 - iris_mask[:, :, None]) + iris_col[None, None, :] * iris_mask[:, :, None]

        pu_r = np.sqrt((ex / (ir_rad * 0.48)) ** 2 + ((ey + 0.001) / (ir_rad * 0.48)) ** 2)
        pu_mask = np.clip((1.0 - pu_r) * 10.0, 0.0, 1.0) * eye_mask
        img = img * (1.0 - pu_mask[:, :, None]) + pupil_col[None, None, :] * pu_mask[:, :, None]

        # 眼中明亮高光点
        sp_r = ((ex - 0.0055) / 0.0046) ** 2 + ((ey - 0.0055) / 0.0046) ** 2
        sp_m = np.exp(-sp_r * 2.0) * 0.85 * eye_mask
        img = np.clip(img + sp_m[:, :, None], 0.0, 1.0)

        # 上睫线
        up_curve = ey_h * np.sqrt(np.clip(1.0 - (ex / (ey_w * 1.06)) ** 2, 0.0, 1.0))
        lash_d = np.abs(ey - up_curve)
        lash_m = np.exp(-((lash_d / 0.0046) ** 2)) * np.clip(1.0 - (ex / (ey_w * 1.08)) ** 2, 0.0, 1.0)
        lash_w = 0.86 if gender == 'female' else 0.74
        img = img * (1.0 - (lash_m * lash_w)[:, :, None]) + lash_col[None, None, :] * (lash_m * lash_w)[:, :, None]

        # 双眼皮柔线
        fold_d = np.abs(ey - (up_curve + 0.011))
        fold_m = np.exp(-((fold_d / 0.0034) ** 2)) * np.clip(1.0 - (ex / (ey_w * 0.90)) ** 2, 0.0, 1.0) * 0.20
        img *= (1.0 - fold_m[:, :, None])

    # 嘴唇（舒展自然微笑）
    lip_col = np.array([0.80, 0.40, 0.38], dtype=np.float32) if gender == 'female' else np.array([0.74, 0.45, 0.41], dtype=np.float32)
    lip_line = np.array([0.42, 0.20, 0.19], dtype=np.float32)
    lx = du
    ly = v - 0.312
    lw = 0.044 if gender == 'female' else 0.048
    smile = 0.006 * (lx / lw) ** 2
    cupid = 0.0032 * np.cos(np.clip(lx / 0.018, -1.0, 1.0) * pi)
    up_lip = 0.013 * np.sqrt(np.clip(1.0 - (lx / lw) ** 2, 0.0, 1.0)) - cupid
    lo_lip = -0.016 * np.sqrt(np.clip(1.0 - (lx / (lw * 0.94)) ** 2, 0.0, 1.0))
    inside_lip = (ly - smile < up_lip) & (ly - smile > lo_lip) & (np.abs(lx) < lw)
    lip_soft = np.exp(-(((ly - smile - 0.5 * (up_lip + lo_lip)) / np.maximum(0.0035, 0.55 * (up_lip - lo_lip))) ** 2))
    lip_m = np.where(inside_lip, np.clip(lip_soft * 0.88, 0.0, 0.88), 0.0) * np.clip(1.0 - (lx / lw) ** 4, 0.0, 1.0)
    img = img * (1.0 - lip_m[:, :, None]) + lip_col[None, None, :] * lip_m[:, :, None]

    mid_d = np.abs(ly - smile)
    mid_m = np.exp(-((mid_d / 0.0026) ** 2)) * np.clip(1.0 - (lx / (lw * 0.96)) ** 2, 0.0, 1.0) * 0.58
    img = img * (1.0 - mid_m[:, :, None]) + lip_line[None, None, :] * mid_m[:, :, None]

    # 下唇下方轻微下巴阴影
    chin_sh = np.exp(-((lx / 0.032) ** 2 + ((v - 0.278) / 0.012) ** 2)) * 0.12
    img *= (1.0 - chin_sh[:, :, None])

    img_c = _pack_image(f'{name}_FaceColor', img, 'sRGB')
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.52
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.08
    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


# ---------------------------------------------------------------------------
# 基础几何与无缝一体化服装构造器
# ---------------------------------------------------------------------------

def link(scene, name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.05
        bpy.context.view_layer.update()
    return ob


def finish_bm(scene, name, bm, mats, parent, pos=(0, 0, 0), smooth=True, uv_scale=3.0):
    """支持单材质或材质列表（配合 face.material_index 做零接缝拼色衣片）。"""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not bm.loops.layers.uv:
        uv_layer = bm.loops.layers.uv.new('UVMap')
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
                loop[uv_layer].uv = (u, v)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    mat_list = mats if isinstance(mats, (list, tuple)) else [mats]
    for m in mat_list:
        data.materials.append(m)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(scene, name, data, pos, parent)


def loft_tube(scene, name, slices, mats, parent, segs=24, cap_start=True, cap_end=True,
              shape_fn=None, ring_mat_fn=None, uv_scale=3.0):
    """
    沿中心线放样平滑管体；支持按环段索引分配不同材质（如插肩袖拼色零接缝）。
    slices: list of (center_xyz, rx, ry[, rot_mat3])
    """
    bm = bmesh.new()
    rings = []
    for si, sl in enumerate(slices):
        c = Vector(sl[0])
        rx, ry = sl[1], sl[2]
        rot = sl[3] if len(sl) > 3 else Matrix.Identity(3)
        ring = []
        for k in range(segs):
            a = (k / segs) * tau
            sx_m, sy_m, dz_m = shape_fn(a, si) if shape_fn else (1.0, 1.0, 0.0)
            local = Vector((cos(a) * rx * sx_m, sin(a) * ry * sy_m, dz_m))
            ring.append(bm.verts.new(c + (rot @ local)))
        rings.append(ring)

    for i in range(len(rings) - 1):
        mi = ring_mat_fn(i) if ring_mat_fn else 0
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
            f.material_index = mi

    if cap_start:
        c0 = bm.verts.new(Vector(slices[0][0]))
        m0 = ring_mat_fn(0) if ring_mat_fn else 0
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((c0, rings[0][nk], rings[0][k]))
            f.material_index = m0
    if cap_end:
        c1 = bm.verts.new(Vector(slices[-1][0]))
        m1 = ring_mat_fn(len(rings) - 2) if ring_mat_fn else 0
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((c1, rings[-1][k], rings[-1][nk]))
            f.material_index = m1

    return finish_bm(scene, name, bm, mats, parent, uv_scale=uv_scale)


def build_rounded_sleeve(scene, name, shoulder_in, shoulder_pt, elbow_pt, wrist_pt,
                         r_shoulder, r_elbow, r_wrist, mats, parent,
                         color_split_ratio=None):
    """
    构建带自然圆肩三角肌弧拱的一体化长袖（绝无尖角垫肩！），
    如果提供 color_split_ratio（如 0.42）则上半段赋 mats[1]、下半段赋 mats[0]，完全无缝无锯齿。
    """
    # 从躯干肩窝内侧起，经过圆润圆肩弧顶，再沿上臂-肘-前臂延伸到袖口前缘
    dir_up = (elbow_pt - shoulder_pt).normalized()
    dir_lo = (wrist_pt - elbow_pt).normalized()
    side_sign = 1.0 if shoulder_pt.x > 0 else -1.0

    # 在肩窝内侧顺着自然溜肩斜度平滑过渡到上臂（绝不高于外套肩线，零耸肩山包！）
    sh_drop = shoulder_pt + Vector((-side_sign * 0.014, 0.0, -0.024))
    pts_spec = [
        (shoulder_in + Vector((0, 0, -0.022)), r_shoulder * 0.65, r_shoulder * 0.68, Vector((side_sign * 0.90, 0.0, -0.44)).normalized(), 0.00),
        (shoulder_in.lerp(sh_drop, 0.52) + Vector((0, 0, -0.004)), r_shoulder * 0.88, r_shoulder * 0.90, Vector((side_sign * 0.78, 0.0, -0.62)).normalized(), 0.06),
        (sh_drop, r_shoulder * 0.94, r_shoulder * 0.96, (dir_up + Vector((side_sign * 0.22, 0.0, -0.18))).normalized(), 0.14),
        (shoulder_pt.lerp(elbow_pt, 0.22), r_shoulder * 0.90, r_shoulder * 0.92, dir_up, 0.24),
        (shoulder_pt.lerp(elbow_pt, 0.46), r_shoulder * 0.84, r_shoulder * 0.86, dir_up, 0.36),
        (shoulder_pt.lerp(elbow_pt, 0.72), (r_shoulder * 0.5 + r_elbow * 0.5), (r_shoulder * 0.5 + r_elbow * 0.5) * 1.02, dir_up, 0.48),
        (elbow_pt, r_elbow, r_elbow * 1.02, (dir_up + dir_lo).normalized(), 0.60),
        (elbow_pt.lerp(wrist_pt, 0.35), r_elbow * 0.92 + r_wrist * 0.08, (r_elbow * 0.92 + r_wrist * 0.08) * 1.02, dir_lo, 0.74),
        (elbow_pt.lerp(wrist_pt, 0.70), r_elbow * 0.45 + r_wrist * 0.55, (r_elbow * 0.45 + r_wrist * 0.55) * 1.02, dir_lo, 0.88),
        (wrist_pt - dir_lo * 0.032, r_wrist, r_wrist * 1.02, dir_lo, 1.00),
    ]

    slices = []
    ratios = []
    for pt, rx, ry, tang, frac in pts_spec:
        rot_m = tang.to_track_quat('Z', 'Y').to_matrix()
        slices.append((pt, rx, ry, rot_m))
        ratios.append(frac)

    def ring_mat(i):
        if color_split_ratio is None:
            return 0
        return 1 if ratios[i] < color_split_ratio else 0

    return loft_tube(
        scene, name, slices, mats, parent, segs=22,
        shape_fn=lambda a, si: (
            1.0 + (0.018 * sin(a * 4.0 + si * 1.1) if si >= 3 else 0.0),
            1.0 + (0.015 * cos(a * 3.0 + si) if si >= 3 else 0.0),
            0.0,
        ),
        ring_mat_fn=ring_mat,
        uv_scale=4.0,
    )


def loft_open_jacket(scene, name, slices, mats, parent, gap_angle_fn, thick=0.0055, segs=30,
                     side_panel_fn=None):
    """
    构建真实正面敞开厚壁外套；支持可选 side_panel_fn(si, a) 返回材质索引，
    让女主角腋下侧拼色零重叠零穿模直接做在同一张平滑曲面上！
    """
    bm = bmesh.new()
    out_rings = []
    in_rings = []
    ring_angles = []

    for si, (cx, cy, cz, rx, ry) in enumerate(slices):
        gap = gap_angle_fn(si)
        a_start = -pi * 0.5 + gap
        a_end = 1.5 * pi - gap
        o_ring = []
        i_ring = []
        angs = []
        for k in range(segs + 1):
            t = k / segs
            a = a_start + t * (a_end - a_start)
            angs.append(a)
            fold = 1.0 + 0.012 * sin(a * 5.0 + si * 0.8) * (0.25 + 0.75 * (1.0 - abs(t - 0.5) * 2.0))
            ox = cx + cos(a) * rx * fold
            oy = cy + sin(a) * ry * fold
            ix = cx + cos(a) * (rx * fold - thick)
            iy = cy + sin(a) * (ry * fold - thick)
            o_ring.append(bm.verts.new((ox, oy, cz)))
            i_ring.append(bm.verts.new((ix, iy, cz)))
        out_rings.append(o_ring)
        in_rings.append(i_ring)
        ring_angles.append(angs)

    n_s = len(slices)
    for i in range(n_s - 1):
        for k in range(segs):
            a_mid = 0.5 * (ring_angles[i][k] + ring_angles[i][k + 1])
            mi = side_panel_fn(i, a_mid) if side_panel_fn else 0
            f1 = bm.faces.new((out_rings[i][k], out_rings[i][k + 1], out_rings[i + 1][k + 1], out_rings[i + 1][k]))
            f2 = bm.faces.new((in_rings[i][k], in_rings[i + 1][k], in_rings[i + 1][k + 1], in_rings[i][k + 1]))
            f1.material_index = mi
            f2.material_index = mi

    for i in range(n_s - 1):
        bm.faces.new((out_rings[i][0], in_rings[i][0], in_rings[i + 1][0], out_rings[i + 1][0]))
        bm.faces.new((out_rings[i][-1], out_rings[i + 1][-1], in_rings[i + 1][-1], in_rings[i][-1]))
    for k in range(segs):
        bm.faces.new((out_rings[0][k], in_rings[0][k], in_rings[0][k + 1], out_rings[0][k + 1]))
        bm.faces.new((out_rings[-1][k], out_rings[-1][k + 1], in_rings[-1][k + 1], in_rings[-1][k]))

    return finish_bm(scene, name, bm, mats, parent, uv_scale=4.0)


def build_seamless_pants(scene, waist_z, hip_z, crotch_z, leg_l_pts, leg_r_pts,
                         waist_rx, waist_ry, hip_rx, hip_ry, pants_mat, parent):
    """
    构建真正单连通、零接缝、平滑法线的完整一体化长裤网格（Single Manifold Pants Mesh）！
    拓扑原理：
      - 左右腿各 16 个顶点环（k=0 在外侧，顺时针/逆时针排布），顶环到达 crotch_z；
      - 在裆部将左腿内侧点与右腿内侧点在 X=0 中缝处前后桥接，自动汇合成一条 28 点连续骨盆大环；
      - 向上平滑放样过胯部、臀部直达裤腰，全程共享顶点无任何接缝暗影线！
    """
    bm = bmesh.new()
    n_leg = 16  # 必须是 4 的倍数

    def leg_ring_verts(side, center, rx, ry, fold_amp=0.014, si=0):
        """
        统一角度索引：
          对于左腿 (side=-1)：0=正前(-Y), 4=外侧(-X), 8=正后(+Y), 12=内侧(+X)
          对于右腿 (side=+1)：0=正前(-Y), 4=内侧(-X), 8=正后(+Y), 12=外侧(+X)
        即所有点统一按标准数学角 a = -pi/2 + k*tau/n_leg（-pi/2=正前, 0=+X, +pi/2=正后, pi=-X）。
        """
        verts = []
        for k in range(n_leg):
            a = -pi * 0.5 + (k / n_leg) * tau
            fold = 1.0 + fold_amp * sin(a * 3.0 + si * 1.1)
            x = center.x + cos(a) * rx * fold
            y = center.y + sin(a) * ry * fold
            verts.append(bm.verts.new((x, y, center.z)))
        return verts

    # 1) 生成左右两条裤腿（从脚踝索引 0 往上到裆下顶环索引 -1）
    # 传入的 leg_*_pts 是从大腿根(高)到脚踝(低)，这里反转成从下到上
    l_pts_up = list(reversed(leg_l_pts))
    r_pts_up = list(reversed(leg_r_pts))

    l_rings = [leg_ring_verts(-1, c, rx, ry, 0.015 * (1.0 - i / len(l_pts_up)), i) for i, (c, rx, ry) in enumerate(l_pts_up)]
    r_rings = [leg_ring_verts(1, c, rx, ry, 0.015 * (1.0 - i / len(r_pts_up)), i) for i, (c, rx, ry) in enumerate(r_pts_up)]

    for rings in (l_rings, r_rings):
        for i in range(len(rings) - 1):
            for k in range(n_leg):
                nk = (k + 1) % n_leg
                bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
        # 脚踝底封口
        c_bot = bm.verts.new(rings[0][0].co.lerp(rings[0][n_leg // 2].co, 0.5))
        for k in range(n_leg):
            nk = (k + 1) % n_leg
            bm.faces.new((c_bot, rings[0][nk], rings[0][k]))

    # 2) 无缝裤裆桥接：
    # 左腿顶环 L：k=0(前), 1..3(内前), 4(内侧+X), 5..7(内后), 8(后), 9..15(外侧-X)
    # 右腿顶环 R：k=0(前), 1..7(外侧+X), 8(后), 9..11(内后), 12(内侧-X), 13..15(内前)
    lt = l_rings[-1]
    rt = r_rings[-1]

    # 内侧裆底直接由左腿内弧 (k=2,3,4,5,6) 与右腿对应内弧 (k=14,13,12,11,10) 两两桥接成平滑马鞍面！
    # 创建 3 个中线裆底顶点（前裆点、裆底中点、后裆点）使裆弧圆润饱满不扁平
    crotch_front = bm.verts.new((0.0, 0.5 * (lt[2].co.y + rt[14].co.y) - 0.008, crotch_z + 0.010))
    crotch_mid = bm.verts.new((0.0, 0.004, crotch_z - 0.006))
    crotch_back = bm.verts.new((0.0, 0.5 * (lt[6].co.y + rt[10].co.y) + 0.010, crotch_z + 0.012))

    # 桥接裆底左右两侧（完全水密闭合）
    bm.faces.new((lt[2], lt[3], crotch_mid, crotch_front))
    bm.faces.new((lt[3], lt[4], lt[5], crotch_mid))
    bm.faces.new((lt[5], lt[6], crotch_back, crotch_mid))

    bm.faces.new((rt[14], crotch_front, crotch_mid, rt[13]))
    bm.faces.new((rt[13], crotch_mid, rt[11], rt[12]))
    bm.faces.new((rt[11], crotch_mid, crotch_back, rt[10]))

    # 3) 收集外围连续的 26 点骨盆起始大环（按逆时针方向绕一圈：从前裆 crotch_front 出发 → 右腿前外后 → 后裆 crotch_back → 左腿后外前 → 回到前裆）
    # 检查顶点顺序：
    # crotch_front -> rt[14], rt[15], rt[0], rt[1], rt[2], rt[3], rt[4], rt[5], rt[6], rt[7], rt[8], rt[9], rt[10]
    # -> crotch_back -> lt[6], lt[7], lt[8], lt[9], lt[10], lt[11], lt[12], lt[13], lt[14], lt[15], lt[0], lt[1], lt[2]
    # 共 1 + 13 + 1 + 13 = 28 个顶点！完美对称！
    pelvis_ring_0 = (
        [crotch_front]
        + [rt[k] for k in (14, 15, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)]
        + [crotch_back]
        + [lt[k] for k in (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0, 1, 2)]
    )
    n_p = len(pelvis_ring_0)  # 28

    # 向上平滑放样 4 圈（胯下 → 臀围 → 腹下 → 裤腰）
    p_levels = [
        (crotch_z * 0.45 + hip_z * 0.55, hip_rx * 1.00, hip_ry * 1.02, 0.25),
        (hip_z, hip_rx * 1.01, hip_ry * 1.04, 0.08),
        (hip_z * 0.45 + waist_z * 0.55, waist_rx * 1.03, waist_ry * 1.02, 0.02),
        (waist_z, waist_rx, waist_ry, 0.00),
    ]

    p_rings = [pelvis_ring_0]
    for pz, prx, pry, blend_lower in p_levels:
        ring = []
        for idx in range(n_p):
            # idx=0 为正前 (-pi/2)，idx=7 为正右 (0)，idx=14 为正后 (+pi/2)，idx=21 为正左 (pi)
            a = -pi * 0.5 + (idx / n_p) * tau
            ca, sa = cos(a), sin(a)
            back_boost = 1.0 + (0.09 if sa > 0 else 0.0) * (sa ** 2)
            tx = ca * prx
            ty = 0.004 + sa * pry * back_boost
            # 略微混合下一圈的水平轮廓，过渡极度柔和
            prev_co = p_rings[-1][idx].co
            x = tx * (1.0 - blend_lower * 0.35) + prev_co.x * (blend_lower * 0.35)
            y = ty * (1.0 - blend_lower * 0.35) + prev_co.y * (blend_lower * 0.35)
            ring.append(bm.verts.new((x, y, pz)))
        p_rings.append(ring)

    for i in range(len(p_rings) - 1):
        for k in range(n_p):
            nk = (k + 1) % n_p
            bm.faces.new((p_rings[i][k], p_rings[i][nk], p_rings[i + 1][nk], p_rings[i + 1][k]))

    # 裤腰顶封口
    c_top = bm.verts.new((0.0, 0.004, waist_z))
    for k in range(n_p):
        nk = (k + 1) % n_p
        bm.faces.new((c_top, p_rings[-1][k], p_rings[-1][nk]))

    # 对裆部过渡区做一次轻量拉普拉斯平滑，确保曲面如真布料般流畅
    crotch_verts = [v for v in bm.verts if crotch_z - 0.03 <= v.co.z <= hip_z + 0.02]
    bmesh.ops.smooth_vert(bm, verts=crotch_verts, factor=0.38, use_axis_x=True, use_axis_y=True, use_axis_z=True)

    return finish_bm(scene, 'SeamlessCargoPants', bm, pants_mat, parent, uv_scale=4.0)


def build_head_and_neck(scene, head_center, rx, ry, rz, neck_base_z, neck_r, face_mat, body_skin_mat, parent):
    """
    构建解剖顺畅的一体颈肩过渡 + 柔和瓜子/方圆真实亚洲脸型头部 + 双耳，
    脖子平滑伸入颅底（消除“圆柱插头”断层感）。
    """
    obs = []

    # 1) 颈部与锁骨斜方肌底座（顶部略收并深插进下颌后侧，绝不在下巴底下露平切圆口！）
    neck_top_z = head_center.z - rz * 0.18
    neck_ob = loft_tube(scene, 'Neck', [
        ((0.0, 0.008, neck_base_z - 0.035), neck_r * 2.15, neck_r * 1.45),
        ((0.0, 0.008, neck_base_z + 0.008), neck_r * 1.24, neck_r * 1.12),
        ((0.0, 0.008, neck_base_z + 0.055), neck_r * 1.00, neck_r * 0.98),
        ((0.0, 0.010, neck_top_z - 0.020), neck_r * 0.96, neck_r * 0.96),
        ((0.0, 0.012, neck_top_z + 0.018), neck_r * 0.88, neck_r * 0.88),
    ], body_skin_mat, parent, segs=22)
    obs.append(neck_ob)

    # 头部（圆润柔和的真实亚洲青年下颌与瓜子/方圆脸型，杜绝尖锥下巴）
    bm = bmesh.new()
    n_u = 36
    n_v = 24
    rings = []
    z_min = head_center.z - rz
    z_max = head_center.z + rz

    for iv in range(1, n_v):
        fv = iv / n_v
        theta = -pi * 0.5 + fv * pi
        ct = cos(theta)
        st = sin(theta)
        ring = []
        for iu in range(n_u):
            a = -pi + (iu / n_u) * tau
            sx = sin(a)
            sy = -cos(a)

            # 柔和圆润下颌线（保留下颌角饱满度，只在最底端顺滑收圆）
            jaw_taper = 1.0 if st > -0.22 else (1.0 - 0.17 * ((-0.22 - st) / 0.78) ** 1.45)
            # 略向前舒展且圆润的下巴
            chin_fwd = 0.009 * exp(-((a / 0.52) ** 2)) * exp(-(((fv - 0.14) / 0.12) ** 2))
            nose = 0.0165 * exp(-((a / 0.15) ** 2)) * exp(-(((fv - 0.43) / 0.070) ** 2))
            nose += 0.009 * exp(-((a / 0.11) ** 2)) * exp(-(((fv - 0.50) / 0.062) ** 2))
            eye_sock = 0.0
            for es in (-1.0, 1.0):
                eye_sock -= 0.0046 * exp(-(((a - es * 0.40) / 0.20) ** 2 + ((fv - 0.52) / 0.068) ** 2))
            brow_r = 0.0036 * exp(-((a / 0.58) ** 2 + ((fv - 0.59) / 0.042) ** 2))
            lip_bump = 0.006 * exp(-((a / 0.26) ** 2 + ((fv - 0.31) / 0.055) ** 2))
            occiput = 0.010 * max(0.0, sy) * exp(-(((fv - 0.56) / 0.28) ** 2))

            x = head_center.x + rx * jaw_taper * ct * sx
            y = head_center.y + (ry * jaw_taper * ct + occiput) * sy - (chin_fwd + nose + eye_sock + brow_r + lip_bump)
            # 下巴底端略微圆平不尖
            z_mod = st if st > -0.82 else (-0.82 + (st + 0.82) * 0.72)
            z = head_center.z + rz * z_mod
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    bot_v = bm.verts.new((head_center.x, head_center.y - 0.006, head_center.z - rz * 0.948))
    top_v = bm.verts.new((head_center.x, head_center.y + 0.004, z_max))

    for iu in range(n_u):
        ni = (iu + 1) % n_u
        bm.faces.new((bot_v, rings[0][ni], rings[0][iu]))
        bm.faces.new((top_v, rings[-1][iu], rings[-1][ni]))
    for iv in range(len(rings) - 1):
        for iu in range(n_u):
            ni = (iu + 1) % n_u
            bm.faces.new((rings[iv][iu], rings[iv][ni], rings[iv + 1][ni], rings[iv + 1][iu]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        for loop in f.loops:
            rel = loop.vert.co - head_center
            ang = atan2(rel.x, -rel.y)
            u = 0.5 + ang / tau
            v = (loop.vert.co.z - z_min) / max(1e-5, (z_max - z_min))
            loop[uv_layer].uv = (max(0.002, min(0.998, u)), max(0.002, min(0.998, v)))

    data = bpy.data.meshes.new('Head')
    bm.to_mesh(data)
    bm.free()
    data.materials.append(face_mat)
    for p in data.polygons:
        p.use_smooth = True
    data.update()
    obs.append(link(scene, 'Head', data, (0, 0, 0), parent))

    # 双耳
    for sx in (-1, 1):
        bm_e = bmesh.new()
        bmesh.ops.create_uvsphere(bm_e, u_segments=12, v_segments=10, radius=1.0)
        for v in bm_e.verts:
            v.co.x *= 0.010
            v.co.y *= 0.016
            v.co.z *= 0.026
            v.co.x += sx * 0.0025 * (v.co.y / 0.016)
        ear = finish_bm(scene, f'Ear_{sx}', bm_e, body_skin_mat, parent,
                        pos=(head_center.x + sx * (rx * 0.95), head_center.y + 0.008, head_center.z - 0.006))
        ear.rotation_euler = Euler((0, radians(sx * 10), radians(-sx * 18)), 'XYZ')
        obs.append(ear)

    return obs


def build_hand(scene, side, wrist_pos, arm_dir, skin_mat, parent, scale=1.0):
    """构建自然 A-Pose 五指手掌（掌心微扣、手指自然微曲）。"""
    bm = bmesh.new()
    down = arm_dir.normalized()
    y_ax = Vector((0.0, -1.0, 0.0))
    x_ax = y_ax.cross(down).normalized()
    if x_ax.x * side < 0:
        x_ax = -x_ax
    y_ax = down.cross(x_ax).normalized()
    if y_ax.y > 0:
        y_ax = -y_ax
    rot_m = Matrix((x_ax, y_ax, down)).transposed().to_4x4()

    def add_capsule(p0, p1, r0, r1, segs=10):
        vec = p1 - p0
        length = vec.length
        if length < 1e-5:
            return
        z_dir = vec / length
        tmp = Vector((1, 0, 0)) if abs(z_dir.x) < 0.8 else Vector((0, 1, 0))
        x_dir = z_dir.cross(tmp).normalized()
        y_dir = z_dir.cross(x_dir).normalized()
        rings = []
        for frac, rad in [(0.0, r0 * 0.65), (0.15, r0), (0.85, r1), (1.0, r1 * 0.62)]:
            c = p0 + vec * frac
            ring = []
            for k in range(segs):
                a = (k / segs) * tau
                ring.append(bm.verts.new(c + x_dir * (cos(a) * rad) + y_dir * (sin(a) * rad)))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for k in range(segs):
                nk = (k + 1) % segs
                bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
        c_s = bm.verts.new(p0)
        c_e = bm.verts.new(p1)
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((c_s, rings[0][nk], rings[0][k]))
            bm.faces.new((c_e, rings[-1][k], rings[-1][nk]))

    palm_slices = [
        (Vector((0.0, 0.0, 0.000)) * scale, 0.016 * scale, 0.024 * scale),
        (Vector((0.0, 0.0, 0.036)) * scale, 0.014 * scale, 0.035 * scale),
        (Vector((-0.004, 0.0, 0.074)) * scale, 0.012 * scale, 0.038 * scale),
        (Vector((-0.008, 0.0, 0.088)) * scale, 0.009 * scale, 0.033 * scale),
    ]
    p_rings = []
    for c, rx, ry in palm_slices:
        ring = []
        for k in range(14):
            a = (k / 14) * tau
            ring.append(bm.verts.new(c + Vector((cos(a) * rx, sin(a) * ry, 0.0))))
        p_rings.append(ring)
    for i in range(len(p_rings) - 1):
        for k in range(14):
            nk = (k + 1) % 14
            bm.faces.new((p_rings[i][k], p_rings[i][nk], p_rings[i + 1][nk], p_rings[i + 1][k]))
    bm.faces.new(p_rings[0][::-1])
    bm.faces.new(p_rings[-1])

    t0 = Vector((-0.004, 0.027, 0.024)) * scale
    t1 = Vector((-0.014, 0.050, 0.056)) * scale
    t2 = Vector((-0.024, 0.058, 0.084)) * scale
    add_capsule(t0, t1, 0.0090 * scale, 0.0078 * scale, 8)
    add_capsule(t1, t2, 0.0076 * scale, 0.0064 * scale, 8)

    for fy, flen, frad in [(0.025, 0.066, 0.0072), (0.008, 0.074, 0.0075), (-0.010, 0.068, 0.0070), (-0.026, 0.054, 0.0061)]:
        f0 = Vector((-0.007, fy, 0.082)) * scale
        f1 = Vector((-0.016, fy, 0.082 + flen * 0.55)) * scale
        f2 = Vector((-0.032, fy, 0.082 + flen)) * scale
        add_capsule(f0, f1, frad * scale, frad * 0.88 * scale, 8)
        add_capsule(f1, f2, frad * 0.86 * scale, frad * 0.72 * scale, 8)

    bmesh.ops.transform(bm, matrix=Matrix.Translation(wrist_pos) @ rot_m, verts=bm.verts)
    return finish_bm(scene, f'HandMesh_{side}', bm, skin_mat, parent, uv_scale=8.0)


def build_sneaker(scene, side, ankle_x, shoe_mat, sole_mat, lace_mat, parent,
                  length=0.275, width=0.102, height=0.095, toe_out_deg=9.0):
    """构建现代流线网面运动鞋（雕塑感厚中底 + 流线鞋面 + 交错鞋带），精确接地 Z=0。"""
    rot_z = Matrix.Rotation(radians(-side * toe_out_deg), 4, 'Z')
    base_pos = Vector((ankle_x, -0.048, 0.0))

    def make_shoe_part(part_name, y_slices, mat, flat_bottom=False):
        bm = bmesh.new()
        rings = []
        segs = 22
        for y, zb, zt, hw in y_slices:
            cz = 0.5 * (zb + zt)
            hz = 0.5 * (zt - zb)
            ring = []
            for k in range(segs):
                a = (k / segs) * tau
                ca, sa = cos(a), sin(a)
                if sa < 0:
                    z_v = zb if flat_bottom else (zb + (1.0 + sa) * hz * 0.16)
                    x_v = ca * hw * (0.96 if flat_bottom else (0.92 + 0.08 * (1.0 + sa)))
                else:
                    z_v = cz + (sa ** 0.76) * hz
                    x_v = ca * hw * (1.0 - 0.18 * (sa ** 1.35))
                ring.append(bm.verts.new(base_pos + (rot_z @ Vector((x_v, y, z_v)))))
            rings.append(ring)

        for i in range(len(rings) - 1):
            for k in range(segs):
                nk = (k + 1) % segs
                bm.faces.new((rings[i][k], rings[i][nk], rings[i + 1][nk], rings[i + 1][k]))
        c_front = bm.verts.new(base_pos + (rot_z @ Vector((0.0, y_slices[0][0] - 0.010, 0.5 * (y_slices[0][1] + y_slices[0][2])))))
        c_back = bm.verts.new(base_pos + (rot_z @ Vector((0.0, y_slices[-1][0] + 0.010, 0.5 * (y_slices[-1][1] + y_slices[-1][2])))))
        for k in range(segs):
            nk = (k + 1) % segs
            bm.faces.new((c_front, rings[0][nk], rings[0][k]))
            bm.faces.new((c_back, rings[-1][k], rings[-1][nk]))
        return finish_bm(scene, part_name, bm, mat, parent, uv_scale=8.0)

    hl = length * 0.5
    hw = width * 0.5
    obs = []
    obs.append(make_shoe_part(f'ShoeSole_{side}', [
        (-hl * 0.98, 0.007, 0.022, hw * 0.62),
        (-hl * 0.68, 0.000, 0.024, hw * 0.98),
        (-hl * 0.12, 0.000, 0.026, hw * 0.88),
        (hl * 0.42,  0.000, 0.032, hw * 0.96),
        (hl * 0.95,  0.004, 0.034, hw * 0.82),
    ], sole_mat, flat_bottom=True))

    obs.append(make_shoe_part(f'ShoeUpper_{side}', [
        (-hl * 0.92, 0.017, 0.042, hw * 0.58),
        (-hl * 0.58, 0.019, 0.058, hw * 0.90),
        (-hl * 0.14, 0.022, 0.082, hw * 0.84),
        (hl * 0.25,  0.025, height * 0.98, hw * 0.80),
        (hl * 0.64,  0.027, height * 0.94, hw * 0.78),
        (hl * 0.88,  0.027, height * 0.84, hw * 0.68),
    ], shoe_mat, flat_bottom=False))

    bm_l = bmesh.new()
    for li in range(5):
        frac = li / 4.0
        ly = -hl * 0.48 + frac * (hl * 0.48)
        lz = 0.054 + frac * 0.030
        lw = hw * (0.64 - 0.10 * frac)
        for sign_c in (-1, 1):
            p0 = base_pos + (rot_z @ Vector((-lw, ly - 0.007 * sign_c, lz - 0.001)))
            p1 = base_pos + (rot_z @ Vector((lw, ly + 0.007 * sign_c, lz + 0.001)))
            vec = p1 - p0
            mid = 0.5 * (p0 + p1)
            q = vec.to_track_quat('Z', 'Y').to_matrix().to_4x4()
            bmesh.ops.create_cone(
                bm_l, cap_ends=True, segments=6, radius1=0.0028, radius2=0.0028,
                depth=vec.length, matrix=Matrix.Translation(mid) @ q,
            )
    obs.append(finish_bm(scene, f'ShoeLaces_{side}', bm_l, lace_mat, parent, uv_scale=12.0))
    return obs


# ---------------------------------------------------------------------------
# 统一标准人形骨架创建与平滑蒙皮权重绑定
# ---------------------------------------------------------------------------

def create_humanoid_armature(scene, root_name, joints):
    arm_data = bpy.data.armatures.new(f'{root_name}_ArmatureData')
    arm_ob = bpy.data.objects.new(root_name, arm_data)
    scene.collection.objects.link(arm_ob)
    bpy.context.view_layer.objects.active = arm_ob
    bpy.ops.object.mode_set(mode='EDIT')

    eb = arm_data.edit_bones

    def add_bone(bname, head_pt, tail_pt, parent_name=None, connected=False):
        b = eb.new(bname)
        b.head = Vector(head_pt)
        b.tail = Vector(tail_pt)
        if parent_name:
            b.parent = eb[parent_name]
            b.use_connect = connected
        return b

    add_bone('Hips', joints['hips'], joints['spine'])
    add_bone('Spine', joints['spine'], joints['chest'], 'Hips', True)
    add_bone('Chest', joints['chest'], joints['neck'], 'Spine', True)
    add_bone('Neck', joints['neck'], joints['head_base'], 'Chest', True)
    add_bone('Head', joints['head_base'], joints['head_top'], 'Neck', True)

    for suffix in ('L', 'R'):
        add_bone(f'Shoulder.{suffix}', joints[f'clav_{suffix}'], joints[f'shoulder_{suffix}'], 'Chest', False)
        add_bone(f'UpperArm.{suffix}', joints[f'shoulder_{suffix}'], joints[f'elbow_{suffix}'], f'Shoulder.{suffix}', True)
        add_bone(f'LowerArm.{suffix}', joints[f'elbow_{suffix}'], joints[f'wrist_{suffix}'], f'UpperArm.{suffix}', True)
        add_bone(f'Hand.{suffix}', joints[f'wrist_{suffix}'], joints[f'hand_tip_{suffix}'], f'LowerArm.{suffix}', True)

        add_bone(f'UpperLeg.{suffix}', joints[f'hip_{suffix}'], joints[f'knee_{suffix}'], 'Hips', False)
        add_bone(f'LowerLeg.{suffix}', joints[f'knee_{suffix}'], joints[f'ankle_{suffix}'], f'UpperLeg.{suffix}', True)
        add_bone(f'Foot.{suffix}', joints[f'ankle_{suffix}'], joints[f'toe_{suffix}'], f'LowerLeg.{suffix}', True)

    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()

    def add_bone_socket(sock_name, bone_name, world_pos):
        emp = bpy.data.objects.new(sock_name, None)
        emp.empty_display_size = 0.05
        scene.collection.objects.link(emp)
        emp.parent = arm_ob
        emp.parent_type = 'BONE'
        emp.parent_bone = bone_name
        bone = arm_ob.data.bones[bone_name]
        bone_world_tail = arm_ob.matrix_world @ bone.tail_local
        bone_rot = (arm_ob.matrix_world.to_3x3() @ bone.matrix_local.to_3x3()).inverted()
        emp.location = bone_rot @ (Vector(world_pos) - bone_world_tail)
        return emp

    add_bone_socket('HelmetSocket', 'Head', joints['helmet_socket'])
    add_bone_socket('HandProp.R', 'Hand.R', joints['hand_prop_r'])
    bpy.context.view_layer.update()
    return arm_ob


def assign_smooth_skin_weights(mesh_ob, arm_ob, joints):
    arm_ob.select_set(False)
    mesh_ob.parent = arm_ob
    mod = mesh_ob.modifiers.new('Armature', 'ARMATURE')
    mod.object = arm_ob

    bone_segs = []
    for b in arm_ob.data.bones:
        bone_segs.append((b.name, b.head_local.copy(), b.tail_local.copy()))
        if b.name not in mesh_ob.vertex_groups:
            mesh_ob.vertex_groups.new(name=b.name)

    def dist_to_seg(pt, a, b):
        ab = b - a
        l2 = ab.length_squared
        if l2 < 1e-8:
            return (pt - a).length
        t = max(0.0, min(1.0, (pt - a).dot(ab) / l2))
        return (pt - (a + ab * t)).length

    hips_z = joints['hips'][2]
    shoulder_z = joints['shoulder_L'][2]
    shoulder_x = abs(joints['shoulder_L'][0])
    neck_z = joints['neck'][2]

    for v in mesh_ob.data.vertices:
        p = v.co
        cands = []
        for bname, a, b in bone_segs:
            if 'Leg.L' in bname or bname == 'Foot.L':
                if p.x > 0.015 or p.z > hips_z + 0.05:
                    continue
            if 'Leg.R' in bname or bname == 'Foot.R':
                if p.x < -0.015 or p.z > hips_z + 0.05:
                    continue
            if any(k in bname for k in ('UpperArm.L', 'LowerArm.L', 'Hand.L')):
                if p.x > -shoulder_x * 0.50:
                    continue
            if any(k in bname for k in ('UpperArm.R', 'LowerArm.R', 'Hand.R')):
                if p.x < shoulder_x * 0.50:
                    continue
            if bname == 'Head' and p.z < neck_z - 0.01:
                continue
            if bname in ('Spine', 'Chest', 'Hips') and abs(p.x) > shoulder_x + 0.055 and p.z < shoulder_z + 0.02:
                continue

            d = dist_to_seg(p, a, b)
            sigma = 0.075 if bname in ('Hips', 'Spine', 'Chest') else (0.058 if bname == 'Head' else 0.050)
            w = exp(-((d / sigma) ** 2.1))
            if w > 1e-4:
                cands.append((bname, w))

        if not cands:
            cands = [('Hips', 1.0)]
        cands.sort(key=lambda item: item[1], reverse=True)
        cands = cands[:3]
        total = sum(w for _, w in cands)
        for bname, w in cands:
            mesh_ob.vertex_groups[bname].add([v.index], w / total, 'REPLACE')


# ---------------------------------------------------------------------------
# 通用渲染棚、导出 GLB、重导入校验与四视图渲染
# ---------------------------------------------------------------------------

def frame(camera, direction, aim, width=None, lens=None):
    camera.location = Vector(aim) + Vector(direction)
    camera.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()
    if lens is not None:
        camera.data.type = 'PERSP'
        camera.data.lens = lens
    else:
        camera.data.type = 'ORTHO'
        camera.data.ortho_scale = width


def setup_studio(scene, target_z=0.90):
    studio_group = bpy.data.collections.new('Studio')
    scene.collection.children.link(studio_group)

    def add(name, data, pos=(0, 0, 0)):
        ob = bpy.data.objects.new(name, data)
        studio_group.objects.link(ob)
        ob.location = pos
        return ob

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.58, 0.60, 0.63, 1.0)
    bg.inputs['Strength'].default_value = 0.62
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 28
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1440
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-12, -12, 0), (12, -12, 0), (12, 12, 0), (-12, 12, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(make_solid_material('Backdrop', 'C8CACF', 0.0, 0.88))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('Key', (1.8, -2.7, 2.5), 145, 2.2, (1.0, 0.99, 0.97)),
        ('Fill', (-2.1, -2.0, 1.8), 75, 2.4, (0.94, 0.97, 1.0)),
        ('Rim', (-1.4, 2.4, 2.2), 110, 1.9, (0.96, 0.98, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0, target_z)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (0.0, -3.55, 0.05), (0.0, 0.0, target_z), lens=54)
    scene.camera = camera
    return camera


def export_verify_and_render(scene, asset_id, file_stem, out_dir, arm_ob, mesh_parts, joints):
    def select(objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    bpy.context.view_layer.update()
    min_z = min((ob.matrix_world @ v.co).z for ob in mesh_parts for v in ob.data.vertices)
    if abs(min_z) > 1e-5:
        for ob in mesh_parts:
            ob.location.z -= min_z
        arm_ob.location.z -= min_z
        bpy.context.view_layer.update()

    for ob in mesh_parts:
        ob.parent = None
        ob.data.transform(ob.matrix_world)
        ob.matrix_world = Matrix.Identity(4)
    select(mesh_parts)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    body_mesh = bpy.context.object
    body_mesh.name = f'{arm_ob.name}_Body'

    if abs(arm_ob.location.z) > 1e-5:
        dz = arm_ob.location.z
        arm_ob.location.z = 0.0
        bpy.context.view_layer.objects.active = arm_ob
        bpy.ops.object.mode_set(mode='EDIT')
        for eb in arm_ob.data.edit_bones:
            eb.head.z += dz
            eb.tail.z += dz
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.update()

    assign_smooth_skin_weights(body_mesh, arm_ob, joints)

    height_est = max(v.co.z for v in body_mesh.data.vertices)
    setup_studio(scene, target_z=height_est * 0.52)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / f'{file_stem}.blend'))

    glb = out_dir / f'{file_stem}.glb'
    select([arm_ob, *arm_ob.children_recursive])
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_skins=True,
        export_all_influences=False,
        export_animations=False,
        export_apply=False,
    )

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb))
    bpy.context.view_layer.update()

    objects = list(scene.objects)
    armatures = [o for o in objects if o.type == 'ARMATURE']
    meshes = [o for o in objects if o.type == 'MESH' and not o.name.lower().startswith('icosphere') and len(o.data.materials) > 0]
    points = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    mid_z = 0.5 * (lo[2] + hi[2])

    bones_list = [b.name for a in armatures for b in a.data.bones]
    report = {
        'asset_id': asset_id,
        'blender': bpy.app.version_string,
        'glb_bytes': glb.stat().st_size,
        'triangles': sum(len(o.data.loop_triangles) for o in meshes),
        'meshes': len(meshes),
        'bones': bones_list,
        'materials': sorted({m.name for o in meshes for m in o.data.materials if m}),
        'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
        'lowest_z_m': round(lo[2], 5),
        'pivots_blender_world_m': {
            o.name: {
                'parent': o.parent.name if o.parent else None,
                'xyz': [round(v, 5) for v in o.matrix_world.translation],
            }
            for o in objects if o.type in ('EMPTY', 'ARMATURE')
        },
    }
    (out_dir / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'{asset_id} output:', out_dir, json.dumps(report), flush=True)

    cam = setup_studio(scene, target_z=mid_z)
    frame(cam, (0.0, -3.55, 0.05), (0.0, 0.0, mid_z + 0.01), lens=54)
    scene.render.filepath = str(out_dir / 'front.png')
    bpy.ops.render.render(write_still=True)

    frame(cam, (1.85, -3.05, 0.20), (0.0, 0.0, mid_z + 0.01), lens=54)
    scene.render.filepath = str(out_dir / 'three-quarter.png')
    bpy.ops.render.render(write_still=True)

    frame(cam, (0.35, -1.25, 0.04), (0.0, 0.0, hi[2] - 0.28), lens=65)
    scene.render.filepath = str(out_dir / 'closeup-head.png')
    bpy.ops.render.render(write_still=True)

    frame(cam, (3.40, 0.0, 0.04), (0.0, 0.0, mid_z + 0.01), width=2.05)
    scene.render.filepath = str(out_dir / 'side.png')
    bpy.ops.render.render(write_still=True)
