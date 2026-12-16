'''在 Blender 后台照参考图生成广州外卖骑手安全头盔（gz-helmet-rider）。

严格对照 .data/art/references/characters/gz-helmet-rider-ref-v1.png 与 docs/blender-agent-guide.md：
- 真实成人半覆式安全头盔比例：宽 ~0.25m × 长 ~0.29m × 总高 ~0.26m（含下巴绑带）
- 坐标系：正面朝 -Y，顶部朝 +Z，最低点精准落地 Z = 0
- 活动枢轴：VisorPivot（可绕 X 轴向上掀起浅熏黑防风面镜）
- 穿戴锚点：HeadFitAnchor（对应角色头部 HelmetSocket 球心，便于挂载对齐）
'''

import json
from math import atan2, cos, pi, radians, sin, sqrt, tau
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-helmet-rider'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


# ---------------------------------------------------------------------------
# 材质与程序化纹理（全部打包进 GLB，零外部文件依赖）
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


def _height_to_normal(height, strength=3.0):
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=2)


def make_honeycomb_material(name, base_hex='1A1D21', cells=14, hole_depth=0.82):
    """生成高清晰蜂窝透气网/护耳网眼 PBR 材质（内嵌 Color + Normal）。"""
    size = 256
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    # 六边形点阵
    sx = xx * cells
    sy = yy * cells * 1.1547
    row = np.floor(sy)
    fx = (sx + 0.5 * (row % 2)) % 1.0 - 0.5
    fy = (sy % 1.0 - 0.5) / 1.1547
    dist = np.sqrt(fx * fx + fy * fy)
    rim = np.clip((dist - 0.28) / 0.10, 0.0, 1.0)
    height = rim * 0.85 + 0.15

    r0, g0, b0 = [(int(base_hex[i:i + 2], 16) / 255.0) for i in (0, 2, 4)]
    shade = (1.0 - hole_depth) + hole_depth * rim
    color = np.stack([shade * r0, shade * g0, shade * b0], axis=2)
    normal = _height_to_normal(height, strength=4.2)

    img_c = _pack_image(f'{name}_Color', color, 'sRGB')
    img_n = _pack_image(f'{name}_Normal', normal, 'Non-Color')

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.08
    bsdf.inputs['Roughness'].default_value = 0.62

    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])

    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = img_n
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = 0.9
    nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def make_webbing_material(name):
    """生成黑色尼龙编织绑带纹理材质。"""
    size = 128
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    rib_v = 0.5 + 0.5 * np.sin(xx * tau * 14.0)
    rib_h = 0.5 + 0.5 * np.sin((yy * 26.0 + xx * 6.0) * tau)
    height = 0.55 * rib_v + 0.45 * rib_h
    shade = 0.065 + 0.038 * height
    color = np.stack([shade, shade * 1.02, shade * 1.05], axis=2)
    normal = _height_to_normal(height, strength=2.6)

    img_c = _pack_image(f'{name}_Color', color, 'sRGB')
    img_n = _pack_image(f'{name}_Normal', normal, 'Non-Color')

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.84

    tc = nt.nodes.new('ShaderNodeTexImage')
    tc.image = img_c
    nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])

    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = img_n
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = 0.75
    nt.links.new(tn.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def material(name, hex_color, metallic=0.0, roughness=0.45, clearcoat=0.0, alpha=1.0, transmission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = (*rgba[:3], alpha)
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if clearcoat > 0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = clearcoat
        bsdf.inputs['Coat Roughness'].default_value = 0.14
    if alpha < 1.0:
        bsdf.inputs['Alpha'].default_value = alpha
        if hasattr(mat, 'blend_method'):
            mat.blend_method = 'BLEND'
    if transmission > 0 and 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = transmission
        bsdf.inputs['IOR'].default_value = 1.49
    return mat


# 对照参考图 3 精确调色（高饱和明黄哑光 ABS + 深黑精密件 + 通透浅熏黑镜片）
shell_yellow = material('HelmetShellYellow', 'F5B500', metallic=0.02, roughness=0.35, clearcoat=0.14)
rubber_trim = material('RubberTrim', '111317', metallic=0.02, roughness=0.68)
vent_frame = material('VentFrameDark', '15181E', metallic=0.12, roughness=0.42)
vent_mesh = make_honeycomb_material('VentHoneycomb', '0E1014', cells=28, hole_depth=0.90)
ear_mesh = make_honeycomb_material('EarPadMesh', '0C0E12', cells=34, hole_depth=0.72)
eps_liner = material('EPSLinerBlack', '0B0D10', metallic=0.0, roughness=0.88)
visor_smoke = material('VisorSmokePC', '232830', metallic=0.06, roughness=0.03, clearcoat=0.92, alpha=0.34, transmission=0.35)
pivot_dark = material('PivotHardware', '16191F', metallic=0.32, roughness=0.34)
pivot_cap = material('PivotCenterCap', '242932', metallic=0.62, roughness=0.26)
strap_webbing = make_webbing_material('ChinStrapWebbing')
chin_pad = material('ChinPadLeather', '101216', metallic=0.02, roughness=0.64)
buckle_plastic = material('BucklePlastic', '14171D', metallic=0.08, roughness=0.40)


# ---------------------------------------------------------------------------
# 几何构建辅助函数
# ---------------------------------------------------------------------------

def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.03
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, bm, mat, parent, pos=(0, 0, 0), smooth=True, auto_uv=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if auto_uv and not bm.loops.layers.uv:
        uv_layer = bm.loops.layers.uv.new('UVMap')
        for f in bm.faces:
            n = f.normal
            ax = abs(n.x)
            ay = abs(n.y)
            az = abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * 6.0, co.y * 6.0
                elif ax >= ay:
                    u, v = co.y * 6.0, co.z * 6.0
                else:
                    u, v = co.x * 6.0, co.z * 6.0
                loop[uv_layer].uv = (u, v)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(mat)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    data.update()
    return link(name, data, pos, parent)


# ---------------------------------------------------------------------------
# 1. 参数化头盔外壳曲面方程（精确匹配图 3 轮廓）
#    所有曲面先在以头颅中心 (0, 0, Z_CENTER) 为原点的局部坐标构建，
#    最后统一落地平移，保证全件最低点 Z = 0.000。
# ---------------------------------------------------------------------------

Z_CENTER = 0.148   # 初始头盔球心高度，最终按全局 bbox 精准归零
RX = 0.118         # 半宽 (~23.6cm 宽，加耳转轴 ~25.4cm)
RY_FRONT = 0.140   # 前伸半长
RY_REAR = 0.142    # 后脑半长
RZ_TOP = 0.116     # 顶高


def bottom_rim_angle(phi):
    """
    沿水平方位角 phi（0=正前 -Y，pi/2=右侧 +X，pi=正后 +Y，-pi/2=左侧 -X）
    返回头盔外壳下边缘的仰角 theta（0=赤道面，负值向下延伸）。
    精准还原参考图 3：
      - 前额平顺弧形眉缘
      - 太阳穴转轴下方平滑下探至护颊角
      - 耳际避耳轻拱后在耳后/后脑深深包覆
    """
    a = abs(phi)
    if a < 0.82:
        # 前额（正前 theta = +0.11，向两侧太阳穴降到 -0.22）
        t = 0.5 - 0.5 * cos(a / 0.82 * pi)
        return 0.11 * (1.0 - t) + (-0.22) * t
    elif a < 1.62:
        # 转轴下方护颊尖角 (-0.36) → 轻拱避耳 (-0.28)
        t = (a - 0.82) / (1.62 - 0.82)
        bump = -0.14 * sin(t * pi)
        base_v = -0.22 * (1.0 - t) + (-0.42) * t
        return base_v + bump
    elif a < 2.35:
        # 耳后向下深包覆到后脑 (-0.54)
        t = 0.5 - 0.5 * cos((a - 1.62) / (2.35 - 1.62) * pi)
        return -0.42 * (1.0 - t) + (-0.54) * t
    else:
        # 后脑底部圆润微收 (-0.48)
        t = 0.5 - 0.5 * cos((a - 2.35) / (pi - 2.35) * pi)
        return -0.54 * (1.0 - t) + (-0.48) * t


def shell_point(phi, theta, radial_offset=0.0):
    """
    根据方位角 phi（0=正前 -Y）和仰角 theta（pi/2=头顶）生成真实头盔外表面三维点。
    带轻微气动脊线凹槽（参考图头顶双流线槽）。
    """
    ct = cos(theta)
    st = sin(theta)
    sx = sin(phi)
    sy = -cos(phi)  # 正前朝 -Y

    # 前后半径平滑过渡（前额饱满微尖、后脑圆润）
    ry = RY_FRONT if sy <= 0 else RY_REAR
    # 轻微卵形轮廓：前额稍窄，太阳穴略收，后部略饱满
    oval_x = 1.0 - 0.045 * max(0.0, -sy) + 0.03 * max(0.0, sy)
    # 下缘微向外收紧的贴合感
    lower_taper = 1.0 - 0.055 * max(0.0, -st)

    # 头顶左右双气动流线凹槽（参考图特征：从前额上方沿两侧向后延伸的浅折痕）
    groove = 0.0
    if 0.35 < theta < 1.28:
        abs_p = abs(phi)
        # 凹槽轨道随仰角微向内收
        target_phi = 0.52 + 0.25 * (1.28 - theta)
        d_phi = abs(abs_p - target_phi)
        if d_phi < 0.14:
            g = 0.5 + 0.5 * cos(d_phi / 0.14 * pi)
            fade = sin((theta - 0.35) / (1.28 - 0.35) * pi)
            groove = -0.0032 * g * fade

    r_add = radial_offset + groove
    x = (RX * oval_x * lower_taper + r_add) * ct * sx
    y = (ry * lower_taper + r_add) * ct * sy
    # 顶拱略微平顺饱圆（非尖蛋形）
    z_pow = st if st >= 0 else st * 0.92
    z = Z_CENTER + (RZ_TOP + r_add) * z_pow
    return Vector((x, y, z))


def build_shell_and_liner(parent):
    """构建亮黄外盔壳（含真实壁厚）、底部黑色橡胶包边条、以及黑色内部 EPS 缓冲衬层。"""
    n_phi = 72
    n_ring = 22
    shell_thick = 0.0055

    # --- 1A. 亮黄色外壳（外表面 + 内表面 + 封口边） ---
    bm = bmesh.new()
    outer_rings = []
    inner_rings = []

    top_out = bm.verts.new(shell_point(0.0, pi * 0.5, 0.0))
    top_in = bm.verts.new(shell_point(0.0, pi * 0.5, -shell_thick))

    for j in range(1, n_ring + 1):
        frac = j / n_ring  # 0=顶极, 1=下边缘
        # 余弦分布让顶部与边缘加密
        u = frac
        o_ring = []
        i_ring = []
        for i in range(n_phi):
            phi = -pi + (i / n_phi) * tau
            t_bot = bottom_rim_angle(phi)
            theta = (pi * 0.5) * (1.0 - u) + t_bot * u
            o_ring.append(bm.verts.new(shell_point(phi, theta, 0.0)))
            i_ring.append(bm.verts.new(shell_point(phi, theta, -shell_thick)))
        outer_rings.append(o_ring)
        inner_rings.append(i_ring)

    # 顶盖扇面
    for i in range(n_phi):
        ni = (i + 1) % n_phi
        bm.faces.new((top_out, outer_rings[0][ni], outer_rings[0][i]))
        bm.faces.new((top_in, inner_rings[0][i], inner_rings[0][ni]))

    # 侧面网格
    for j in range(n_ring - 1):
        for i in range(n_phi):
            ni = (i + 1) % n_phi
            bm.faces.new((outer_rings[j][i], outer_rings[j][ni], outer_rings[j + 1][ni], outer_rings[j + 1][i]))
            bm.faces.new((inner_rings[j][i], inner_rings[j + 1][i], inner_rings[j + 1][ni], inner_rings[j][ni]))

    # 下边缘封口
    for i in range(n_phi):
        ni = (i + 1) % n_phi
        bm.faces.new((outer_rings[-1][i], outer_rings[-1][ni], inner_rings[-1][ni], inner_rings[-1][i]))

    make_mesh('HelmetShell', bm, shell_yellow, parent)

    # --- 1B. 底部黑色橡胶缓冲包边条（紧包外壳下缘一圈，截面圆润饱满） ---
    bm_trim = bmesh.new()
    tube_segs = 10
    r_tube_w = 0.0052
    r_tube_h = 0.0068
    trim_rings = []
    for i in range(n_phi):
        phi = -pi + (i / n_phi) * tau
        t_bot = bottom_rim_angle(phi)
        p_out = shell_point(phi, t_bot, 0.0005)
        p_in = shell_point(phi, t_bot, -shell_thick - 0.001)
        center = (p_out + p_in) * 0.5
        out_dir = (p_out - p_in).normalized()
        # 切线沿边缘走向
        phi_next = -pi + (((i + 1) % n_phi) / n_phi) * tau
        p_next = shell_point(phi_next, bottom_rim_angle(phi_next), 0.0)
        tang = (p_next - p_out).normalized()
        down_dir = out_dir.cross(tang).normalized()
        if down_dir.z > 0:
            down_dir = -down_dir

        ring = []
        for k in range(tube_segs):
            ang = (k / tube_segs) * tau
            pt = center + out_dir * (cos(ang) * r_tube_w) + down_dir * (sin(ang) * r_tube_h)
            ring.append(bm_trim.verts.new(pt))
        trim_rings.append(ring)

    for i in range(n_phi):
        ni = (i + 1) % n_phi
        for k in range(tube_segs):
            nk = (k + 1) % tube_segs
            bm_trim.faces.new((trim_rings[i][k], trim_rings[ni][k], trim_rings[ni][nk], trim_rings[i][nk]))
    make_mesh('BottomRubberTrim', bm_trim, rubber_trim, parent)

    # --- 1C. 内部黑色 EPS 缓冲衬层（略缩进于外壳内部） ---
    bm_eps = bmesh.new()
    eps_rings = []
    eps_top = bm_eps.verts.new(shell_point(0.0, pi * 0.5, -shell_thick - 0.003))
    for j in range(1, 13):
        u = j / 12.0
        ring = []
        for i in range(48):
            phi = -pi + (i / 48.0) * tau
            t_bot = bottom_rim_angle(phi) + 0.05
            theta = (pi * 0.5) * (1.0 - u) + t_bot * u
            ring.append(bm_eps.verts.new(shell_point(phi, theta, -shell_thick - 0.005)))
        eps_rings.append(ring)
    for i in range(48):
        ni = (i + 1) % 48
        bm_eps.faces.new((eps_top, eps_rings[0][i], eps_rings[0][ni]))
    for j in range(11):
        for i in range(48):
            ni = (i + 1) % 48
            bm_eps.faces.new((eps_rings[j][i], eps_rings[j + 1][i], eps_rings[j + 1][ni], eps_rings[j][ni]))
    make_mesh('EPSLiner', bm_eps, eps_liner, parent)


def build_vent_slot(name, side, phi0, theta0, phi1, theta1, half_width, parent):
    """沿外壳曲面贴合生成深炭灰透气框与嵌入式蜂窝孔网片（完全贴合球面不浮空）。"""
    steps = 12
    # 1) 外框环
    bm_frame = bmesh.new()
    bm_mesh = bmesh.new()

    outer_loop = []
    inner_loop = []
    outer_base = []
    inner_base = []
    mesh_top = []

    # 沿轮廓参数化绘制流线泪滴形透气窗
    n_contour = 24
    c_phi = 0.5 * (phi0 + phi1)
    c_th = 0.5 * (theta0 + theta1)
    d_phi = (phi1 - phi0) * 0.5
    d_th = (theta1 - theta0) * 0.5
    seg_len = sqrt(d_phi * d_phi + d_th * d_th) + 1e-6
    n_phi_dir = -d_th / seg_len
    n_th_dir = d_phi / seg_len

    for k in range(n_contour):
        a = (k / n_contour) * tau
        # 沿主轴方向略尖、中部饱满的流线跑道/泪滴形
        u = cos(a)
        v = sin(a) * (0.85 + 0.25 * u)
        for scale, lift, target_list in [
            (1.12, 0.0016, outer_loop),
            (0.90, 0.0017, inner_loop),
            (1.16, -0.0018, outer_base),
            (0.86, 0.0004, inner_base),
            (0.88, 0.0011, mesh_top),
        ]:
            p = (c_phi + d_phi * u * scale + n_phi_dir * v * half_width * scale) * side
            th = c_th + d_th * u * scale + n_th_dir * v * half_width * scale
            pt = shell_point(p, th, lift)
            target_list.append(pt)

    ov_top = [bm_frame.verts.new(p) for p in outer_loop]
    iv_top = [bm_frame.verts.new(p) for p in inner_loop]
    ov_bot = [bm_frame.verts.new(p) for p in outer_base]
    iv_bot = [bm_frame.verts.new(p) for p in inner_base]

    for k in range(n_contour):
        nk = (k + 1) % n_contour
        bm_frame.faces.new((ov_top[k], ov_top[nk], iv_top[nk], iv_top[k]))
        bm_frame.faces.new((ov_bot[k], ov_bot[nk], ov_top[nk], ov_top[k]))
        bm_frame.faces.new((iv_top[k], iv_top[nk], iv_bot[nk], iv_bot[k]))
    make_mesh(f'{name}_Frame', bm_frame, vent_frame, parent)

    # 2) 内嵌蜂窝网面（略拱起 1.8mm 避免与凸壳弦穿插）
    center_pt = shell_point(c_phi * side, c_th, 0.0018)
    cv = bm_mesh.verts.new(center_pt)
    mv = [bm_mesh.verts.new(p) for p in mesh_top]
    for k in range(n_contour):
        nk = (k + 1) % n_contour
        bm_mesh.faces.new((cv, mv[k], mv[nk]))
    make_mesh(f'{name}_Honeycomb', bm_mesh, vent_mesh, parent)


def build_visor_assembly(root):
    """
    构建可掀起透明浅熏黑防风面镜（挂在 VisorPivot 枢轴下）+ 两侧圆形转轴旋钮与小铆钉。
    """
    pivot_y = -0.012
    pivot_z = Z_CENTER - 0.004
    visor_pivot = link('VisorPivot', pos=(0.0, pivot_y, pivot_z), parent=root)

    # --- 2A. 透明浅熏黑弧形面镜本体（含鼻梁居中弧形切口与两侧耳片） ---
    bm = bmesh.new()
    n_phi = 52
    n_v = 14
    thick = 0.0028

    out_grid = []
    in_grid = []
    for iv in range(n_v + 1):
        fv = iv / n_v  # 0=面镜上缘, 1=面镜下缘
        o_row = []
        i_row = []
        for ip in range(n_phi + 1):
            # 从左侧转轴 (-1.62 rad) 到右侧转轴 (+1.62 rad)
            fp = ip / n_phi
            phi = -1.60 + fp * 3.20
            ap = abs(phi)

            # 上边缘：前额居中略高，向两侧转轴顺滑向下收束成耳片
            t_top = 0.34 - 0.14 * (ap / 1.60) ** 1.6
            if ap > 1.32:
                # 两侧耳片收圆过渡到转轴中心
                e_t = (ap - 1.32) / (1.60 - 1.32)
                t_top = t_top * (1.0 - e_t) + 0.08 * e_t

            # 下边缘：参考图标志性鼻梁居中弧形上凹切口 + 两侧护颊饱满下垂 + 向转轴收拢
            nose_arch = 0.135 * max(0.0, cos(min(ap / 0.42, 1.0) * pi * 0.5)) ** 1.8
            cheek_drop = -0.44 + nose_arch
            if ap > 0.85:
                s_t = (ap - 0.85) / (1.60 - 0.85)
                t_bot = cheek_drop * (1.0 - s_t ** 1.45) + (-0.12) * (s_t ** 1.45)
            else:
                t_bot = cheek_drop

            theta = t_top * (1.0 - fv) + t_bot * fv

            # 半径：紧贴前额平滑向下微扩，与头盔浑然一体
            front_clear = 0.0085 * max(0.0, cos(min(ap / 1.55, 1.0) * pi * 0.5)) ** 0.70 + 0.0042
            lower_flare = 0.0095 * fv * max(0.0, cos(min(ap / 1.35, 1.0) * pi * 0.5))
            r_x = RX + front_clear * 0.58
            r_y = RY_FRONT + front_clear + lower_flare
            r_z = RZ_TOP + 0.005

            ct = cos(theta)
            st = sin(theta)
            x = r_x * ct * sin(phi)
            y = -r_y * ct * cos(phi)
            z = Z_CENTER + r_z * st

            # 相对 VisorPivot 的局部坐标
            p_out = Vector((x, y - pivot_y, z - pivot_z))
            norm_est = Vector((x / r_x, y / r_y, (z - Z_CENTER) / r_z)).normalized()
            p_in = p_out - norm_est * thick

            o_row.append(bm.verts.new(p_out))
            i_row.append(bm.verts.new(p_in))
        out_grid.append(o_row)
        in_grid.append(i_row)

    for iv in range(n_v):
        for ip in range(n_phi):
            bm.faces.new((out_grid[iv][ip], out_grid[iv][ip + 1], out_grid[iv + 1][ip + 1], out_grid[iv + 1][ip]))
            bm.faces.new((in_grid[iv][ip], in_grid[iv + 1][ip], in_grid[iv + 1][ip + 1], in_grid[iv][ip + 1]))

    # 上下左右四边封口
    for ip in range(n_phi):
        bm.faces.new((out_grid[0][ip], in_grid[0][ip], in_grid[0][ip + 1], out_grid[0][ip + 1]))
        bm.faces.new((out_grid[-1][ip], out_grid[-1][ip + 1], in_grid[-1][ip + 1], in_grid[-1][ip]))
    for iv in range(n_v):
        bm.faces.new((out_grid[iv][0], out_grid[iv + 1][0], in_grid[iv + 1][0], in_grid[iv][0]))
        bm.faces.new((out_grid[iv][-1], in_grid[iv][-1], in_grid[iv + 1][-1], out_grid[iv + 1][-1]))

    make_mesh('VisorShield', bm, visor_smoke, visor_pivot, pos=(0.0, pivot_y, pivot_z))

    # --- 2B. 左右圆形转轴底座 + 凹心金属旋钮 + 下方黑色小铆钉 ---
    for sx in (-1, 1):
        # 外环圆盘（固定在外壳左右耳侧，与面镜耳片咬合）
        bx = sx * (RX + 0.0085)
        bm_ring = bmesh.new()
        bmesh.ops.create_cone(
            bm_ring, cap_ends=True, cap_tris=False, segments=28,
            radius1=0.022, radius2=0.020, depth=0.011,
            matrix=Matrix.Rotation(sx * pi * 0.5, 4, 'Y'),
        )
        make_mesh(f'VisorPivotBase_{sx}', bm_ring, pivot_dark, root, pos=(bx, pivot_y, pivot_z))

        # 中心微凸阶梯盖帽（挂在 VisorPivot 随面镜视觉一体）
        bm_cap = bmesh.new()
        bmesh.ops.create_cone(
            bm_cap, cap_ends=True, cap_tris=False, segments=28,
            radius1=0.0145, radius2=0.013, depth=0.007,
            matrix=Matrix.Rotation(sx * pi * 0.5, 4, 'Y'),
        )
        make_mesh(f'VisorPivotCap_{sx}', bm_cap, pivot_cap, visor_pivot, pos=(bx + sx * 0.004, pivot_y, pivot_z))

        # 下方标志性小圆头黑色铆钉（参考图转轴正下方偏后一点）
        bm_rivet = bmesh.new()
        bmesh.ops.create_uvsphere(bm_rivet, u_segments=14, v_segments=10, radius=0.0048)
        make_mesh(
            f'SideRivet_{sx}', bm_rivet, pivot_dark, root,
            pos=(sx * (RX + 0.001), pivot_y - 0.003, pivot_z - 0.032),
        )

    return visor_pivot


def build_earpads_and_chinstrap(root):
    """构建两侧透气网布护耳垫 + 黑色编织下巴绑带 + 调节扣 + 下巴护垫 + 插扣。"""
    # --- 3A. 左右饱满蜂窝网布护耳垫（半藏于外壳耳后内侧，贴合真实头盔结构） ---
    for sx in (-1, 1):
        bm_ear = bmesh.new()
        bmesh.ops.create_uvsphere(bm_ear, u_segments=20, v_segments=14, radius=1.0)
        for v in bm_ear.verts:
            v.co.x *= 0.018
            v.co.y *= 0.040
            v.co.z *= 0.032
            v.co.x -= sx * 0.007 * (v.co.z / 0.032) ** 2
        ear_ob = make_mesh(
            f'EarPad_{sx}', bm_ear, ear_mesh, root,
            pos=(sx * 0.088, 0.008, Z_CENTER - 0.060),
        )
        ear_ob.rotation_euler = Euler((radians(12), radians(sx * 16), radians(-sx * 8)), 'XYZ')

    # --- 3B. 黑色尼龙编织下巴绑带（沿左耳 → 下巴底 → 右耳连续扁带放样） ---
    strap_pts = [
        Vector((-0.095, 0.006, Z_CENTER - 0.045)),
        Vector((-0.090, -0.012, Z_CENTER - 0.072)),
        Vector((-0.076, -0.034, Z_CENTER - 0.104)),
        Vector((-0.052, -0.052, Z_CENTER - 0.130)),
        Vector((-0.022, -0.062, Z_CENTER - 0.144)),
        Vector((0.000,  -0.065, Z_CENTER - 0.146)),
        Vector((0.022,  -0.062, Z_CENTER - 0.144)),
        Vector((0.052,  -0.052, Z_CENTER - 0.130)),
        Vector((0.076,  -0.034, Z_CENTER - 0.104)),
        Vector((0.090,  -0.012, Z_CENTER - 0.072)),
        Vector((0.095,  0.006,  Z_CENTER - 0.045)),
    ]

    # 细分平滑样条点
    def catmull_chain(pts, sub=4):
        out_pts = []
        n = len(pts)
        for i in range(n - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(n - 1, i + 2)]
            for s in range(sub):
                t = s / sub
                t2 = t * t
                t3 = t2 * t
                pt = 0.5 * (
                    (2 * p1)
                    + (-p0 + p2) * t
                    + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
                )
                out_pts.append(pt)
        out_pts.append(pts[-1])
        return out_pts

    smooth_pts = catmull_chain(strap_pts, sub=4)
    bm_strap = bmesh.new()
    rings = []
    half_w = 0.0105   # 织带宽度 ~2.1cm
    half_t = 0.0020   # 织带厚度 ~4mm
    n_sec = 8

    for idx, p in enumerate(smooth_pts):
        if idx == 0:
            tang = (smooth_pts[1] - smooth_pts[0]).normalized()
        elif idx == len(smooth_pts) - 1:
            tang = (smooth_pts[-1] - smooth_pts[-2]).normalized()
        else:
            tang = (smooth_pts[idx + 1] - smooth_pts[idx - 1]).normalized()
        # 织带扁面法线朝外（背离下巴中心）
        out_n = Vector((p.x, p.y + 0.015, (p.z - (Z_CENTER - 0.07)) * 0.65)).normalized()
        width_dir = tang.cross(out_n).normalized()
        out_n = width_dir.cross(tang).normalized()

        ring = []
        for k in range(n_sec):
            a = (k / n_sec) * tau
            # 圆角矩形截面
            cw = cos(a)
            st = sin(a)
            cw = (1 if cw >= 0 else -1) * (abs(cw) ** 0.55)
            st = (1 if st >= 0 else -1) * (abs(st) ** 0.55)
            pt = p + width_dir * (cw * half_w) + out_n * (st * half_t)
            ring.append(bm_strap.verts.new(pt))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for k in range(n_sec):
            nk = (k + 1) % n_sec
            bm_strap.faces.new((rings[i][k], rings[i + 1][k], rings[i + 1][nk], rings[i][nk]))
    bm_strap.faces.new(rings[0][::-1])
    bm_strap.faces.new(rings[-1])
    make_mesh('ChinStrap', bm_strap, strap_webbing, root)

    # --- 3C. 底部加厚黑色皮革下巴护垫（包在绑带最底段） ---
    bm_pad = bmesh.new()
    pad_pts = smooth_pts[len(smooth_pts) // 2 - 5 : len(smooth_pts) // 2 + 6]
    pad_rings = []
    for idx, p in enumerate(pad_pts):
        f_end = sin((idx / (len(pad_pts) - 1)) * pi)
        r_w = 0.0135 + 0.002 * f_end
        r_t = 0.0068 + 0.0018 * f_end
        tang = (pad_pts[min(idx + 1, len(pad_pts) - 1)] - pad_pts[max(idx - 1, 0)]).normalized()
        out_n = Vector((0.0, -0.45, -0.89)).normalized()
        w_dir = tang.cross(out_n).normalized()
        out_n = w_dir.cross(tang).normalized()
        ring = []
        for k in range(10):
            a = (k / 10.0) * tau
            ring.append(bm_pad.verts.new(p + w_dir * (cos(a) * r_w) + out_n * (sin(a) * r_t)))
        pad_rings.append(ring)
    for i in range(len(pad_rings) - 1):
        for k in range(10):
            nk = (k + 1) % 10
            bm_pad.faces.new((pad_rings[i][k], pad_rings[i + 1][k], pad_rings[i + 1][nk], pad_rings[i][nk]))
    bm_pad.faces.new(pad_rings[0][::-1])
    bm_pad.faces.new(pad_rings[-1])
    make_mesh('ChinPad', bm_pad, chin_pad, root)

    # --- 3D. 左侧日字调节扣 + 右侧快拆插扣 ---
    def add_buckle(name, idx_pos, size_xyz):
        p = smooth_pts[idx_pos]
        tang = (smooth_pts[idx_pos + 1] - smooth_pts[idx_pos - 1]).normalized()
        out_n = Vector((p.x, p.y + 0.01, (p.z - Z_CENTER) * 0.5)).normalized()
        w_dir = tang.cross(out_n).normalized()
        out_n = w_dir.cross(tang).normalized()

        bm_b = bmesh.new()
        bmesh.ops.create_cube(bm_b, size=1.0)
        bmesh.ops.scale(bm_b, vec=size_xyz, verts=bm_b.verts)
        bmesh.ops.bevel(bm_b, geom=list(bm_b.edges), offset=0.0022, segments=2, affect='EDGES')
        rot_m = Matrix((w_dir, tang, out_n)).transposed().to_4x4()
        bmesh.ops.transform(bm_b, matrix=rot_m, verts=bm_b.verts)
        make_mesh(name, bm_b, buckle_plastic, root, pos=p)

    # 左侧日字调节扣（对应参考图左下）
    add_buckle('StrapAdjuster_L', 11, (0.028, 0.022, 0.009))
    # 右侧快拆插扣（两段母扣+公扣组合，对应参考图右下）
    add_buckle('QuickBuckleBody_R', len(smooth_pts) - 12, (0.029, 0.032, 0.011))
    add_buckle('QuickBuckleClip_R', len(smooth_pts) - 14, (0.025, 0.016, 0.010))


# ---------------------------------------------------------------------------
# 组装完整头盔并精准落地 Z = 0
# ---------------------------------------------------------------------------

root = link('HelmetRider')
build_shell_and_liner(root)

# 顶部与后部蜂窝透气槽（对照参考图：前侧修长斜角风口、顶后导流口、后脑小排风口）
for sx in (-1, 1):
    build_vent_slot(f'VentFront_{sx}', sx, 0.36, 0.88, 0.92, 1.14, 0.095, root)
    build_vent_slot(f'VentTopRear_{sx}', sx, 1.72, 1.04, 2.34, 0.76, 0.072, root)
    build_vent_slot(f'VentRearSide_{sx}', sx, 2.30, 0.24, 2.70, 0.36, 0.055, root)

visor_pivot = build_visor_assembly(root)
build_earpads_and_chinstrap(root)

# 穿戴球心锚点（对应角色头部 HelmetSocket）
head_fit = link('HeadFitAnchor', pos=(0.0, 0.0, Z_CENTER), parent=root)

# 计算全部网格最低 Z，并将所有直接子对象统一平移使最低可见点严格落地 Z = 0
bpy.context.view_layer.update()
all_meshes_pre = [ob for ob in root.children_recursive if ob.type == 'MESH']
min_z = min((ob.matrix_world @ v.co).z for ob in all_meshes_pre for v in ob.data.vertices)
z_shift = -min_z
for child in root.children:
    child.location.z += z_shift
bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 渲染棚设置、保存 .blend、合并静态网格、导出 GLB、重导验证与三视图输出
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


def studio():
    studio_group = bpy.data.collections.new('Studio')
    scene.collection.children.link(studio_group)

    def add(name, data, pos=(0, 0, 0)):
        ob = bpy.data.objects.new(name, data)
        studio_group.objects.link(ob)
        ob.location = pos
        return ob

    world = bpy.data.worlds.new('Sky')
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.72, 0.74, 0.77, 1.0)
    bg.inputs['Strength'].default_value = 0.90
    scene.world = world

    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'D6D8DC', 0.0, 0.88))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('Key', (0.75, -0.85, 0.95), 42, 0.85, (1.0, 0.99, 0.96)),
        ('Fill', (-0.85, -0.55, 0.65), 24, 0.95, (0.94, 0.97, 1.0)),
        ('Rim', (-0.45, 0.85, 0.80), 28, 0.75, (0.96, 0.98, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0, 0.15)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    frame(camera, (0.58, -0.64, 0.18), (0.0, -0.01, 0.145), lens=65)
    scene.camera = camera
    return camera


parts = list(scene.objects)
studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'helmet-rider.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 按枢轴合批网格（保留 VisorPivot 独立活动）
for pivot in [root, visor_pivot]:
    pieces = [ob for ob in pivot.children if ob.type == 'MESH']
    if len(pieces) < 2:
        if len(pieces) == 1:
            pieces[0].name = pivot.name + '_Mesh'
        continue
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = pivot.name + '_Mesh'

glb = out / 'helmet-rider.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 强制清空并重新导入 GLB 自检（严防导出材质/法线/层级异常）
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()

objects = list(scene.objects)
meshes = [ob for ob in objects if ob.type == 'MESH']
points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]
center_z = 0.5 * (lo[2] + hi[2])

report = {
    'asset_id': 'gz-helmet-rider',
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'meshes': len(meshes),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'pivots_blender_world_m': {
        ob.name: {
            'parent': ob.parent.name if ob.parent else None,
            'xyz': [round(v, 5) for v in ob.matrix_world.translation],
        }
        for ob in objects if ob.type == 'EMPTY'
    },
}
(out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('HelmetRider output:', out, json.dumps(report), flush=True)

camera = studio()
# 图 1：与参考图同机位（正面偏右 45° 平视）
frame(camera, (0.56, -0.58, 0.14), (0.0, -0.01, center_z), lens=65)
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)

# 图 2：正侧视图
frame(camera, (0.95, 0.0, 0.02), (0.0, 0.0, center_z), width=0.40)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)

# 图 3：验证 VisorPivot 面镜向上掀起 42° 状态 + 俯偏视展示顶部蜂窝透气孔
vp = next((ob for ob in objects if ob.name == 'VisorPivot'), None)
if vp is not None:
    vp.rotation_mode = 'XYZ'
    vp.rotation_euler.x = radians(-42.0)
    bpy.context.view_layer.update()
frame(camera, (-0.52, -0.56, 0.30), (0.0, -0.01, center_z + 0.01), lens=62)
scene.render.filepath = str(out / 'visor-open.png')
bpy.ops.render.render(write_still=True)
