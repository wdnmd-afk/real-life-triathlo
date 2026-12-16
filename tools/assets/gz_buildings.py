'''在 Blender 后台批量生成广州四大片区半写实通用建筑模块，规范见执行单 13。'''

import json
import sys
from math import cos, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pbr_textures as pbr


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

ROOT_ART = Path(__file__).resolve().parents[2] / '.data/art'
SIDES = (-1, 1)


def parse_only():
    if '--' not in sys.argv:
        return None
    args = sys.argv[sys.argv.index('--') + 1:]
    if '--only' in args:
        idx = args.index('--only')
        if idx + 1 < len(args):
            return {s.strip() for s in args[idx + 1].split(',') if s.strip()}
    return None


def make_material(name, hex_color, metallic=0.0, roughness=0.65, glow=0.0, glow_color=None):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hex_color[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if glow > 0:
        gc = glow_color or hex_color
        g_rgba = tuple((int(gc[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)
        shader.inputs['Emission Color'].default_value = g_rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


def create_palette():
    # 对齐执行单 06、11 与 15 号参考图登记表的广州半写实 PBR 材质库（含内嵌程序化砖缝/旧化/商铺贴图）。
    return {
        'village_tile': pbr.create_village_tile_material(
            'Bone ceramic tile', base_rgb=(0.86, 0.83, 0.77), grout_rgb=(0.43, 0.40, 0.35),
            streak_strength=0.40, tiles_per_uv=20, seed=11,
        ),
        'village_tile_dark': pbr.create_village_tile_material(
            'Weathered grey tile', base_rgb=(0.70, 0.68, 0.63), grout_rgb=(0.36, 0.34, 0.30),
            streak_strength=0.45, tiles_per_uv=20, seed=23,
        ),
        'village_plinth': pbr.create_concrete_material('Weathered plinth', base_rgb=(0.56, 0.54, 0.50), seed=31),
        'trim_cream': pbr.create_concrete_material('Warm plaster trim', base_rgb=(0.82, 0.78, 0.71), seed=37),
        'qilou_ochre': pbr.create_lingnan_plaster_material('Lingnan ochre plaster', base_rgb=(0.79, 0.65, 0.43), seed=121),
        'qilou_stone': pbr.create_stone_block_material('Arcade stone block', base_rgb=(0.77, 0.72, 0.63), rows=8, cols=3, seed=133),
        'qilou_plinth': pbr.create_stone_block_material('Arcade granite plinth', base_rgb=(0.55, 0.55, 0.52), rows=4, cols=3, seed=139, rough_base=0.80),
        'qilou_door': pbr.create_qilou_door_material('Qilou wooden door', seed=151),
        'manchu_glass': pbr.create_manchu_glass_material('Manchu stained glass'),
        'haizhu_mosaic': pbr.create_village_tile_material(
            'Haizhu mosaic tile', base_rgb=(0.82, 0.78, 0.70), grout_rgb=(0.45, 0.41, 0.35),
            streak_strength=0.45, tiles_per_uv=28, seed=131,
        ),
        'haizhu_band': pbr.create_concrete_material('Sage concrete band', base_rgb=(0.48, 0.55, 0.50), seed=137),
        'haizhu_plinth': pbr.create_concrete_material('Haizhu concrete plinth', base_rgb=(0.46, 0.45, 0.43), seed=143),
        'concrete': pbr.create_concrete_material('Roof concrete', base_rgb=(0.54, 0.53, 0.50), seed=41),
        'dark_concrete': pbr.create_concrete_material('Dark concrete', base_rgb=(0.38, 0.37, 0.35), seed=47),
        'granite_cbd': pbr.create_stone_block_material('CBD stone podium', base_rgb=(0.76, 0.74, 0.71), rows=6, cols=4, seed=163, rough_base=0.58),
        'cbd_glass': pbr.create_cbd_curtain_material('Curtain glass', seed=173),
        'cbd_glass_lit': make_material('Office warm glass', '4E6C7E', 0.42, 0.16, glow=0.22, glow_color='FFD9A0'),
        'lobby_glass': pbr.create_cbd_lobby_material('Lobby glass', seed=181),
        'canopy_glass': make_material('Canopy clear glass', '7A99AB', 0.32, 0.10),
        'window_glass': pbr.create_window_curtain_material('Window glass', warm=False, seed=91),
        'window_lit': pbr.create_window_curtain_material('Warm interior glass', warm=True, seed=95),
        'shop_window': pbr.create_shop_interior_material('Shop shelf interior', seed=83),
        'manchu_green': make_material('Manchu emerald glass', '2B6B56', 0.2, 0.22),
        'manchu_amber': make_material('Manchu amber glass', 'B57C2E', 0.2, 0.22),
        'manchu_blue': make_material('Manchu cobalt glass', '32557A', 0.2, 0.22),
        'alum_dark': make_material('Charcoal aluminium', '282C2E', 0.58, 0.42),
        'alum_silver': make_material('Brushed aluminium', 'B5BDC2', 0.78, 0.32),
        'steel': make_material('Stainless steel', 'B4BEC4', 0.90, 0.18),
        'pvc_pipe': make_material('PVC drain pipe', 'DDDAD2', 0.05, 0.48),
        'shutter': make_material('Roller shutter', '7B7E7E', 0.46, 0.52),
        'wood_dark': make_material('Lingnan timber', '4E3626', 0.04, 0.68),
        'awning_striped': pbr.create_striped_awning_material('Awning striped canvas', stripes=11, seed=67),
        'awning_green': make_material('Awning emerald', '2F665B', 0.0, 0.86),
        'awning_cream': make_material('Awning cream', 'E5DEC9', 0.0, 0.86),
        'sign_red': pbr.create_weathered_sign_material('Shop signboard red', seed=53),
        'roof_tin': make_material('Corrugated roof blue', '3A6282', 0.36, 0.48),
        'ac_white': make_material('AC casing', 'DDD9CE', 0.08, 0.54),
        'ac_front': pbr.create_ac_front_material('AC front panel', seed=107),
        'pipe_black': make_material('Insulated pipe', '222325', 0.04, 0.78),
        'iron_green': make_material('Railing teal iron', '2F4D47', 0.42, 0.48),
        'foliage': make_material('Balcony plant', '3A5C32', 0.0, 0.82),
        'pot_clay': make_material('Plant pot', '7A4A36', 0.0, 0.84),
        'crown_glow': make_material('Architectural crown LED', 'FFF1D6', 0.1, 0.22, glow=1.6, glow_color='FFE8BF'),
    }


class Builder:
    '''轻量参数化建筑几何构造器，统一在 Blender 世界米制坐标下建模（Z=0 贴地，-Y 临街正面）。'''

    def __init__(self, root_name, palette):
        self.scene = bpy.context.scene
        self.pal = palette
        self.root = self.empty(root_name, (0, 0, 0), None)
        self.meshes = []

    def empty(self, name, pos=(0, 0, 0), parent='ROOT'):
        p = self.root if parent == 'ROOT' else parent
        ob = bpy.data.objects.new(name, None)
        self.scene.collection.objects.link(ob)
        ob.parent = p
        ob.location = Vector(pos) - (p.matrix_world.translation if p else Vector())
        ob.empty_display_size = 0.5
        bpy.context.view_layer.update()
        return ob

    def _mesh(self, name, verts, faces, mat_key, smooth=False, face_uvs=None):
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], faces)
        data.materials.append(self.pal[mat_key])
        data.update()
        if face_uvs is not None:
            uv_layer = data.uv_layers.new(name='UVMap')
            for poly, uvs in zip(data.polygons, face_uvs):
                for loop_idx, uv in zip(poly.loop_indices, uvs):
                    uv_layer.data[loop_idx].uv = uv
        if smooth:
            for poly in data.polygons:
                poly.use_smooth = True
        ob = bpy.data.objects.new(name, data)
        self.scene.collection.objects.link(ob)
        ob.parent = self.root
        self.meshes.append(ob)
        return ob

    def box(self, name, center, size, mat_key, rot_x=0.0, rot_z=0.0, uv_mode='world', uv_scale=2.5):
        hx, hy, hz = (d * 0.5 for d in size)
        cx, cy, cz = center
        rot = Matrix.Rotation(rot_z, 3, 'Z') @ Matrix.Rotation(rot_x, 3, 'X')
        local = [
            Vector((-hx, -hy, -hz)), Vector((hx, -hy, -hz)), Vector((hx, hy, -hz)), Vector((-hx, hy, -hz)),
            Vector((-hx, -hy, hz)), Vector((hx, -hy, hz)), Vector((hx, hy, hz)), Vector((-hx, hy, hz)),
        ]
        verts = [Vector((cx, cy, cz)) + (rot @ v) for v in local]
        # 6 个面顺序：底、顶、前(-Y)、右(+X)、后(+Y)、左(-X)
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        if uv_mode == 'fit':
            quad = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
            face_uvs = [quad] * 6
        else:
            # 按真实米制坐标做立方体投影，保证不同尺寸墙体的瓷砖大小 1:1 一致且雨水纹竖直向下。
            s = max(uv_scale, 0.1)
            face_uvs = []
            for f_idx, f in enumerate(faces):
                uvs = []
                for vi in f:
                    p = verts[vi]
                    if f_idx in (0, 1):
                        uvs.append((p.x / s, p.y / s))
                    elif f_idx in (2, 4):
                        uvs.append((p.x / s, p.z / s))
                    else:
                        uvs.append((p.y / s, p.z / s))
                face_uvs.append(uvs)
        return self._mesh(name, verts, faces, mat_key, face_uvs=face_uvs)

    def cyl(self, name, p1, p2, r, mat_key, segs=12):
        a, b = Vector(p1), Vector(p2)
        rot = (b - a).to_track_quat('Z', 'Y')
        ring = [rot @ Vector((r * cos(tau * i / segs), r * sin(tau * i / segs), 0.0)) for i in range(segs)]
        verts = [a + v for v in ring] + [b + v for v in ring]
        faces = []
        for i in range(segs):
            nxt = (i + 1) % segs
            faces.append((i, nxt, segs + nxt, segs + i))
        faces.append(tuple(reversed(range(segs))))
        faces.append(tuple(range(segs, 2 * segs)))
        ob = self._mesh(name, verts, faces, mat_key, smooth=True)
        for idx in (-1, -2):
            ob.data.polygons[idx].use_smooth = False
        return ob

    def window(self, center, width, height, face='-Y', lit=False, sill_mat='trim_cream', frame_mat='alum_dark', glass_mat=None):
        '''在指定朝向墙面生成带外凸窗台、窗框、中梃与内凹玻璃的立体窗组件。'''
        cx, cy, cz = center
        # 计算外法线 n 与水平切向 u
        if face == '-Y':
            n, u, rz = Vector((0, -1, 0)), Vector((1, 0, 0)), 0.0
        elif face == '+Y':
            n, u, rz = Vector((0, 1, 0)), Vector((-1, 0, 0)), pi
        elif face == '+X':
            n, u, rz = Vector((1, 0, 0)), Vector((0, 1, 0)), pi / 2
        else:
            n, u, rz = Vector((-1, 0, 0)), Vector((0, -1, 0)), -pi / 2

        c = Vector((cx, cy, cz))
        g_key = glass_mat or ('window_lit' if lit else 'window_glass')
        # 玻璃用 fit UV 显示窗帘与室内纵深，退进外框内部形成真实阴影凹感。
        self.box('Win glass', c + n * 0.03, (width - 0.14, 0.04, height - 0.14), g_key, rot_z=rz, uv_mode='fit')
        ft = 0.075
        fd = 0.14
        # 上下左右铝合金外框
        self.box('Win frame top', c + n * (fd * 0.5) + Vector((0, 0, height * 0.5 - ft * 0.5)), (width, fd, ft), frame_mat, rot_z=rz)
        self.box('Win frame bot', c + n * (fd * 0.5) - Vector((0, 0, height * 0.5 - ft * 0.5)), (width, fd, ft), frame_mat, rot_z=rz)
        for s in SIDES:
            self.box('Win frame side', c + n * (fd * 0.5) + u * (s * (width * 0.5 - ft * 0.5)), (ft, fd, height), frame_mat, rot_z=rz)
        self.box('Win mullion', c + n * (fd * 0.45), (0.045, fd * 0.7, height - ft * 2), frame_mat, rot_z=rz)
        self.box('Win sill', c + n * 0.10 - Vector((0, 0, height * 0.5 + 0.04)), (width + 0.18, 0.22, 0.08), sill_mat, rot_z=rz)
        self.box('Win lintel', c + n * 0.08 + Vector((0, 0, height * 0.5 + 0.045)), (width + 0.16, 0.18, 0.09), sill_mat, rot_z=rz)

    def security_cage(self, center, width, height, face='-Y', depth=0.46, hood=True):
        '''广州城中村常见凸出不锈钢防盗网窗笼（带顶雨棚、横档与密集竖栅）。'''
        cx, cy, cz = center
        if face == '-Y':
            n, u, rz = Vector((0, -1, 0)), Vector((1, 0, 0)), 0.0
        elif face == '+Y':
            n, u, rz = Vector((0, 1, 0)), Vector((-1, 0, 0)), pi
        elif face == '+X':
            n, u, rz = Vector((1, 0, 0)), Vector((0, 1, 0)), pi / 2
        else:
            n, u, rz = Vector((-1, 0, 0)), Vector((0, -1, 0)), -pi / 2

        c = Vector((cx, cy, cz))
        w = width + 0.16
        h = height + 0.12
        if hood:
            self.box('Cage roof', c + n * (depth * 0.58) + Vector((0, 0, h * 0.5 + 0.04)),
                     (w + 0.08, depth + 0.16, 0.035), 'alum_silver', rot_x=0.14, rot_z=rz)
        self.box('Cage tray', c + n * (depth * 0.5) - Vector((0, 0, h * 0.5)), (w, depth, 0.03), 'steel', rot_z=rz)
        for hz in (-h * 0.46, -h * 0.14, h * 0.18, h * 0.46):
            self.box('Cage bar h', c + n * depth + Vector((0, 0, hz)), (w, 0.025, 0.025), 'steel', rot_z=rz)
            for s in SIDES:
                self.box('Cage side h', c + n * (depth * 0.5) + u * (s * w * 0.5) + Vector((0, 0, hz)),
                         (0.024, depth, 0.024), 'steel', rot_z=rz)
        bars = max(5, int(w / 0.28))
        for i in range(bars + 1):
            offset = (i / bars - 0.5) * w
            self.box('Cage bar v', c + n * depth + u * offset, (0.022, 0.022, h), 'steel', rot_z=rz)
        for s in SIDES:
            for d_frac in (0.33, 0.66):
                self.box('Cage side v', c + n * (depth * d_frac) + u * (s * w * 0.5),
                         (0.02, 0.02, h), 'steel', rot_z=rz)

    def ac_unit(self, center, face='-Y', with_pipe=True):
        '''白色空调外机（带独立风扇网罩贴图、金属支架与黑色保温铜管）。'''
        cx, cy, cz = center
        if face == '-Y':
            n, u, rz = Vector((0, -1, 0)), Vector((1, 0, 0)), 0.0
        elif face == '+Y':
            n, u, rz = Vector((0, 1, 0)), Vector((-1, 0, 0)), pi
        elif face == '+X':
            n, u, rz = Vector((1, 0, 0)), Vector((0, 1, 0)), pi / 2
        else:
            n, u, rz = Vector((-1, 0, 0)), Vector((0, -1, 0)), -pi / 2

        c = Vector((cx, cy, cz))
        self.box('AC body', c + n * 0.21, (0.82, 0.30, 0.56), 'ac_white', rot_z=rz)
        self.box('AC face', c + n * 0.365, (0.80, 0.02, 0.54), 'ac_front', rot_z=rz, uv_mode='fit')
        for s in SIDES:
            self.box('AC bracket', c + n * 0.18 + u * (s * 0.27) - Vector((0, 0, 0.31)), (0.04, 0.36, 0.05), 'alum_dark', rot_z=rz)
        if with_pipe:
            p_base = c + n * 0.14 - u * 0.44
            self.cyl('AC pipe 1', p_base - Vector((0, 0, 0.14)), p_base + Vector((0, 0, 0.36)), 0.024, 'pipe_black', 6)
            self.cyl('AC pipe 2', p_base + Vector((0, 0, 0.36)), p_base - n * 0.14 + Vector((0, 0, 0.44)), 0.024, 'pipe_black', 6)

    def railing(self, center, length, height, face='-Y', mat_key='iron_green'):
        '''阳台铁艺竖向栏杆。'''
        cx, cy, cz = center
        if face == '-Y':
            u, rz = Vector((1, 0, 0)), 0.0
        elif face == '+Y':
            u, rz = Vector((-1, 0, 0)), pi
        elif face == '+X':
            u, rz = Vector((0, 1, 0)), pi / 2
        else:
            u, rz = Vector((0, -1, 0)), -pi / 2
        c = Vector((cx, cy, cz))
        self.box('Rail top', c + Vector((0, 0, height * 0.5)), (length, 0.055, 0.045), mat_key, rot_z=rz)
        self.box('Rail bot', c - Vector((0, 0, height * 0.45)), (length, 0.04, 0.035), mat_key, rot_z=rz)
        count = max(4, int(length / 0.36))
        for i in range(count + 1):
            off = (i / count - 0.5) * (length - 0.06)
            self.box('Rail picket', c + u * off, (0.022, 0.022, height), mat_key, rot_z=rz)


    def arch_spandrel(self, name, center_x, y_mid, z_spring, span, rise, top_h, depth, mat_key, segs=12):
        '''生成真实圆拱/扁拱过梁拱肩（供老西关骑楼首层三跨拱廊使用）。'''
        rx = span * 0.5
        rz = rise
        z_top = z_spring + top_h
        y0, y1 = y_mid - depth * 0.5, y_mid + depth * 0.5
        verts, faces, uvs = [], [], []

        def add_quad(p0, p1, p2, p3, uv_s=2.5):
            idx = len(verts)
            verts.extend([p0, p1, p2, p3])
            faces.append((idx, idx + 1, idx + 2, idx + 3))
            n = (p1 - p0).cross(p2 - p0)
            if abs(n.y) >= abs(n.x) and abs(n.y) >= abs(n.z):
                uvs.append([(p.x / uv_s, p.z / uv_s) for p in (p0, p1, p2, p3)])
            elif abs(n.x) >= abs(n.z):
                uvs.append([(p.y / uv_s, p.z / uv_s) for p in (p0, p1, p2, p3)])
            else:
                uvs.append([(p.x / uv_s, p.y / uv_s) for p in (p0, p1, p2, p3)])

        for i in range(segs):
            a0 = pi * (1.0 - i / segs)
            a1 = pi * (1.0 - (i + 1) / segs)
            x0, za0 = center_x + rx * cos(a0), z_spring + rz * sin(a0)
            x1, za1 = center_x + rx * cos(a1), z_spring + rz * sin(a1)
            f0, f1, f2, f3 = Vector((x0, y0, za0)), Vector((x1, y0, za1)), Vector((x1, y0, z_top)), Vector((x0, y0, z_top))
            b0, b1, b2, b3 = Vector((x0, y1, za0)), Vector((x1, y1, za1)), Vector((x1, y1, z_top)), Vector((x0, y1, z_top))
            # 正面(-Y)、背面(+Y)、拱腹底面、顶面
            add_quad(f0, f1, f2, f3)
            add_quad(b1, b0, b3, b2)
            add_quad(b0, b1, f1, f0)
            add_quad(f3, f2, b2, b3)
        return self._mesh(name, verts, faces, mat_key, face_uvs=uvs)


# =============================================================================
# 1. 石牌东城中村握手楼（照参考图 gz-bldg-village-ref-v1.png 1:1 精修，v003）
# =============================================================================
def build_village(b: Builder):
    W, D = 10.6, 9.4
    hx, hy = W * 0.5, D * 0.5
    gf_h = 4.95      # 含首层商铺/入户门 + 夹层暗窗带
    fl_h = 3.40      # 2F / 3F / 4F 标准层高
    floors = 3
    roof_z = gf_h + floors * fl_h  # 15.15m
    parapet_top = roof_z + 1.35    # 16.50m
    bal_depth = 1.45               # 左侧真实内凹阳台进深

    # --- A) 主建筑骨架：区分“左半段退进阳台后的主芯体”与“右半段全进深体块” ---
    # 底部风化水泥墙脚基座（高度 0.62m，四侧包边）
    b.box('Base plinth', (0, 0.04, 0.31), (W + 0.06, D - 0.04, 0.62), 'village_plinth')

    # 右半段全高实体（x ∈ [0.30, +5.30]，从地面到楼顶 15.15m）
    right_w = hx - 0.30
    right_cx = 0.30 + right_w * 0.5
    b.box('Right tower core', (right_cx, 0.0, roof_z * 0.5), (right_w, D, roof_z), 'village_tile')

    # 左半段后部主楼体（x ∈ [-5.30, +0.30]，前墙后退 1.45m 留出 2~4F 真实凹槽阳台！）
    left_w = hx + 0.30
    left_cx = -hx + left_w * 0.5
    b.box('Left upper core', (left_cx, bal_depth * 0.5, (roof_z + gf_h) * 0.5),
          (left_w, D - bal_depth, roof_z - gf_h), 'village_tile')
    # 左半段首层主体（前墙略退 0.45m 留出商铺门洞纵深）
    b.box('Left ground core', (left_cx, 0.22, gf_h * 0.5), (left_w, D - 0.44, gf_h), 'village_tile')
    # 左侧外墙翼柱（包裹阳台左端，从地面贯通至楼顶）
    b.box('Left cheek wall', (-hx + 0.24, -hy + bal_depth * 0.5, roof_z * 0.5),
          (0.48, bal_depth, roof_z), 'village_tile')
    # 中间分隔柱（区分左阳台与右防盗网区，贯穿首层）
    b.box('Center ground pier', (0.30, -hy + 0.24, gf_h * 0.5), (0.62, 0.48, gf_h), 'village_tile')

    # --- B) 首层左侧：卷帘门暖光铺面 + 侧门 + 锯齿边条纹斜布雨棚 + 旧朱红无字灯箱 + 夹层窗 ---
    # 商铺开口（x ∈ [-4.45, -1.05]）
    shop_x = -2.75
    b.box('Shop base step', (shop_x, -hy + 0.14, 0.10), (3.6, 0.55, 0.20), 'village_plinth')
    # 半拉卷帘门：下半段关闭卷帘（z=0.20..0.95）+ 上半段卷帘盒（z=2.35..2.92）
    b.box('Shutter bot', (shop_x, -hy + 0.26, 0.58), (3.25, 0.12, 0.76), 'shutter')
    for k in range(5):
        b.box('Shutter rib b', (shop_x, -hy + 0.19, 0.28 + k * 0.15), (3.18, 0.03, 0.03), 'alum_dark')
    b.box('Shutter top', (shop_x, -hy + 0.24, 2.66), (3.32, 0.16, 0.54), 'shutter')
    # 暖光货架橱窗（位于上下卷帘之间，发光贴图还原街坊小铺烟火气）
    b.box('Shop showcase', (shop_x, -hy + 0.34, 1.66), (3.20, 0.08, 1.44), 'shop_window', uv_mode='fit')
    for sx in (-4.38, -1.12):
        b.box('Shop side frame', (sx, -hy + 0.24, 1.55), (0.10, 0.16, 2.72), 'alum_dark')

    # 商铺右侧玻璃防盗边门（x ≈ -0.45）
    sdoor_x = -0.48
    b.box('Side door step', (sdoor_x, -hy - 0.10, 0.10), (1.35, 0.65, 0.20), 'village_plinth')
    b.box('Side door glass', (sdoor_x, -hy + 0.32, 1.45), (1.02, 0.06, 2.52), 'window_lit', uv_mode='fit')
    b.box('Side door frame t', (sdoor_x, -hy + 0.26, 2.72), (1.12, 0.14, 0.10), 'alum_dark')
    for s in SIDES:
        b.box('Side door frame s', (sdoor_x + s * 0.52, -hy + 0.26, 1.45), (0.09, 0.14, 2.56), 'alum_dark')
    for hz in (0.72, 1.38, 2.04):
        b.box('Side door bar', (sdoor_x, -hy + 0.25, hz), (1.02, 0.04, 0.04), 'alum_dark')

    # 墨绿米白条纹斜布雨棚（宽 5.85m，沿前缘做波浪锯齿裙边）
    awn_cx = -2.42
    awn_w = 5.95
    b.box('Awning canvas', (awn_cx, -hy - 0.88, 2.86), (awn_w, 1.88, 0.07),
          'awning_striped', rot_x=0.32, uv_mode='fit')
    # 雨棚下方金属撑杆
    for ax in (-5.15, -2.42, 0.32):
        b.cyl('Awning arm', (ax, -hy + 0.05, 2.55), (ax, -hy - 1.65, 2.55), 0.025, 'alum_dark', 6)
    # 锯齿波浪前裙边（交替墨绿与米白小布片）
    scallops = 11
    sc_w = awn_w / scallops
    for i in range(scallops):
        sx = awn_cx - awn_w * 0.5 + (i + 0.5) * sc_w
        b.box('Awning scallop', (sx, -hy - 1.76, 2.46), (sc_w - 0.02, 0.04, 0.24),
              'awning_green' if i % 2 == 0 else 'awning_cream')

    # 无字旧朱红灯箱招牌（带风化铁框）
    b.box('Signbox frame', (awn_cx + 0.10, -hy - 0.11, 3.68), (5.55, 0.22, 1.00), 'alum_dark')
    b.box('Signbox face', (awn_cx + 0.10, -hy - 0.20, 3.68), (5.38, 0.08, 0.86), 'sign_red', uv_mode='fit')

    # 灯箱上方首层夹层小窗（还原参考图招牌上方的低矮阁楼暗窗）
    for mx in (-3.65, -1.65):
        b.window((mx, -hy + 0.22, 4.58), 1.48, 0.64, '-Y', lit=False, sill_mat='concrete')

    # --- C) 首层右侧：混凝土斜雨棚 + 不锈钢双开防盗单元铁门 + 台阶 ---
    gate_x = 2.75
    b.box('Gate steps 1', (gate_x, -hy - 0.26, 0.10), (3.15, 0.72, 0.20), 'village_plinth')
    b.box('Gate steps 2', (gate_x, -hy - 0.02, 0.24), (2.90, 0.42, 0.14), 'village_plinth')
    # 凹进门框 + 室内暗背景
    b.box('Gate recess', (gate_x, -hy + 0.04, 1.54), (1.88, 0.12, 2.52), 'alum_dark')
    b.box('Gate inner', (gate_x, -hy + 0.01, 1.54), (1.72, 0.06, 2.38), 'window_glass', uv_mode='fit')
    # 双开不锈钢网格门框、竖条与中段推手板
    b.box('Gate mid plate', (gate_x, -hy - 0.04, 1.24), (1.72, 0.05, 0.34), 'steel')
    b.box('Gate center mullion', (gate_x, -hy - 0.04, 1.52), (0.07, 0.07, 2.38), 'steel')
    for gx in (-0.82, 0.82):
        b.box('Gate outer stile', (gate_x + gx, -hy - 0.04, 1.52), (0.08, 0.07, 2.40), 'steel')
    for gz in (0.36, 2.26, 2.68):
        b.box('Gate rail', (gate_x, -hy - 0.04, gz), (1.72, 0.06, 0.07), 'steel')
    for k in range(10):
        bx = gate_x - 0.72 + k * 0.16
        if abs(bx - gate_x) < 0.05:
            continue
        b.box('Gate bar', (bx, -hy - 0.03, 1.32), (0.026, 0.026, 1.88), 'steel')
    # 混凝土斜挑雨棚 + 右上小空调外机
    b.box('Gate canopy', (2.38, -hy - 0.48, 3.08), (3.55, 1.08, 0.20), 'concrete', rot_x=0.14)
    b.ac_unit((1.15, -hy, 3.92), '-Y', with_pipe=True)

    # --- D) 2F / 3F / 4F 左侧：真正向内凹进的瓷砖阳台 + 不锈钢栏杆 + 盆栽 + 暖光帘窗 ---
    for f in range(floors):
        z0 = gf_h + f * fl_h
        # 阳台底板（向前挑出 0.18m 滴水檐，左端齐平山墙不穿出）
        b.box('Balc floor slab', (left_cx, -hy + bal_depth * 0.5 - 0.09, z0 + 0.10),
              (left_w, bal_depth + 0.18, 0.20), 'concrete')
        # 阳台内侧凹墙窗（真正退进 y = -hy + bal_depth 处，形成深邃真实阴影！）
        back_y = -hy + bal_depth
        b.window((-1.75, back_y, z0 + 1.82), 2.55, 1.88, '-Y', lit=(f != 1), sill_mat='concrete')
        b.window((-3.88, back_y, z0 + 1.82), 1.18, 1.55, '-Y', lit=(f == 0), sill_mat='concrete')

        # 阳台正面错落护墙：左半段高瓷砖实墙（x ∈ [-5.30, -2.05]），右半段矮实墙 + 不锈钢竖栏杆（x ∈ [-2.05, +0.30]）
        b.box('Balc wall left', (-3.68, -hy + 0.09, z0 + 0.66), (3.26, 0.18, 1.04), 'village_tile')
        b.box('Balc wall right', (-0.88, -hy + 0.09, z0 + 0.42), (2.36, 0.18, 0.56), 'village_tile')
        b.box('Balc cope left', (-3.68, -hy + 0.08, z0 + 1.21), (3.30, 0.24, 0.07), 'concrete')
        b.railing((-0.88, -hy + 0.08, z0 + 0.96), 2.28, 0.50, '-Y', 'steel')

        # 2F 与 4F 阳台内缘点缀几盆绿植（还原参考图生活烟火感）
        if f in (0, 2):
            for px in (-4.2, -3.55, -1.55, -0.75):
                b.cyl('Plant pot', (px, -hy + 0.36, z0 + 0.92 if px < -2 else z0 + 0.68),
                      (px, -hy + 0.36, z0 + 1.16 if px < -2 else z0 + 0.92), 0.13, 'pot_clay', 8)
                b.box('Plant leaf', (px, -hy + 0.36, z0 + 1.28 if px < -2 else z0 + 1.05),
                      (0.38, 0.34, 0.32), 'foliage', rot_z=px * 0.7)

        # 4F 阳台右侧加半封闭不锈钢防盗网与轻质斜雨棚
        if f == 2:
            b.security_cage((-1.05, -hy + 0.12, z0 + 2.15), 2.35, 1.95, '-Y', depth=0.22, hood=True)
            b.box('Top balc hood', (left_cx, -hy - 0.16, z0 + fl_h - 0.06), (left_w, 0.65, 0.07),
                  'alum_silver', rot_x=0.18)

        # 左侧远角外挂空调外机（2F & 4F 下方）
        if f in (0, 2):
            b.ac_unit((-4.68, -hy, z0 + 0.30 + (2.35 if f == 0 else 2.20)), '-Y', with_pipe=True)

    # --- E) 2F / 3F / 4F 右侧：全高外凸不锈钢防盗网窗笼 + 深灰旧化瓷砖带 + 空调外机 ---
    for f in range(floors):
        z0 = gf_h + f * fl_h
        # 窗笼下方略暗风化瓷砖横带（精准复刻参考图右半段的双色瓷砖层次）
        b.box('Dark tile band', (right_cx, -hy - 0.015, z0 + 0.56), (right_w - 0.06, 0.04, 1.08), 'village_tile_dark')
        b.box('Right slab edge', (right_cx, -hy - 0.05, z0 + 0.06), (right_w + 0.08, 0.16, 0.12), 'concrete')
        # 宽大内凹窗 + 突出 0.55m 全高防盗网窗笼
        b.window((2.82, -hy, z0 + 2.08), 3.45, 2.05, '-Y', lit=(f == 1), sill_mat='concrete')
        b.security_cage((2.82, -hy, z0 + 2.08), 3.45, 2.05, '-Y', depth=0.56, hood=True)
        # 紧贴窗笼下方挂白色空调外机（带风罩贴图与黑铜管）
        ac_x = 1.95 if f != 1 else 1.75
        b.ac_unit((ac_x, -hy, z0 + 0.66), '-Y', with_pipe=True)

    # --- F) 右侧山墙（+X，前斜视清晰可见）与背面（+Y）完整补全 ---
    # 沿前右阳角与中后部的白色 PVC 排水立管
    b.cyl('PVC pipe front', (hx + 0.07, -hy + 0.16, 0.15), (hx + 0.07, -hy + 0.16, roof_z + 1.0), 0.065, 'pvc_pipe', 8)
    b.cyl('PVC pipe rear', (hx + 0.07, 1.05, 0.15), (hx + 0.07, 1.05, roof_z + 0.2), 0.06, 'pvc_pipe', 8)
    # 右山墙：前排 1F~4F 外凸小防盗网窗笼，后排带混凝土斜遮雨檐的竖窗
    side_zs = (2.75, gf_h + 1.95, gf_h + fl_h + 1.95, gf_h + 2 * fl_h + 1.95)
    for idx, sz in enumerate(side_zs):
        b.window((hx, -2.35, sz), 1.65, 1.68, '+X', lit=(idx == 2), sill_mat='concrete')
        b.security_cage((hx, -2.35, sz), 1.65, 1.68, '+X', depth=0.42, hood=True)
        if idx >= 1:
            b.window((hx, 2.25, sz), 1.25, 1.48, '+X', lit=False, sill_mat='concrete')
            b.box('Side rain hood', (hx + 0.24, 2.25, sz + 0.86), (0.52, 1.56, 0.08), 'concrete', rot_z=pi / 2)
    b.ac_unit((hx, 2.25, 4.95), '+X', with_pipe=True)
    b.ac_unit((hx, 0.45, 1.95), '+X', with_pipe=True)

    # 左山墙（-X）与背面（+Y）简洁开窗，保证 360° 无空白面
    for f in range(floors):
        cz = gf_h + (f + 0.56) * fl_h
        b.window((-hx, 1.4, cz), 1.35, 1.45, '-X', lit=False, sill_mat='concrete')
        for rx in (-2.6, 2.6):
            b.window((rx, hy, cz), 1.75, 1.55, '+Y', lit=((f + int(rx > 0)) % 3 == 0), sill_mat='concrete')
            if f % 2 == 0:
                b.security_cage((rx, hy, cz), 1.75, 1.55, '+Y', depth=0.40, hood=True)

    # --- G) 天台细节：瓷砖女儿墙 + 不锈钢护栏 + 蓝彩钢瓦波纹棚 + 筋纹不锈钢圆柱水塔 + 楼梯间 ---
    b.box('Roof deck', (0, 0, roof_z + 0.10), (W - 0.08, D - 0.08, 0.20), 'concrete')
    # 前左与两侧女儿墙
    b.box('Parapet front L', (left_cx, -hy + 0.14, roof_z + 0.68), (left_w, 0.28, 1.24), 'village_tile')
    b.box('Parapet cope L', (left_cx, -hy + 0.14, roof_z + 1.34), (left_w + 0.12, 0.36, 0.10), 'concrete')
    # 前右矮瓷砖坎 + 不锈钢安全栏杆（露出背后的不锈钢大水塔！）
    b.box('Parapet front R', (right_cx, -hy + 0.14, roof_z + 0.32), (right_w, 0.28, 0.52), 'village_tile')
    b.railing((right_cx, -hy + 0.14, roof_z + 0.90), right_w - 0.16, 0.68, '-Y', 'steel')
    for sx in SIDES:
        b.box('Parapet side', (sx * (hx - 0.14), 0.14, roof_z + 0.58), (0.28, D - 0.56, 1.04), 'village_tile')
        b.box('Parapet side cope', (sx * (hx - 0.14), 0.14, roof_z + 1.14), (0.36, D - 0.52, 0.09), 'concrete')
    b.box('Parapet rear', (0, hy - 0.14, roof_z + 0.58), (W - 0.04, 0.28, 1.04), 'village_tile')

    # 左前/中天台：真实波浪折纹蓝色铁皮棚（彩钢瓦）
    shed_cx, shed_cy = -2.25, -1.25
    shed_w, shed_d = 5.4, 5.2
    for sx in (-4.6, 0.1):
        for sy in (-3.5, 1.0):
            b.cyl('Shed post', (sx, sy, roof_z + 0.15), (sx, sy, roof_z + 2.45), 0.065, 'alum_dark', 6)
    # 用 14 条波纹斜折条模拟真实彩钢瓦棱线
    ribs = 14
    rw = shed_w / ribs
    for i in range(ribs):
        rx = shed_cx - shed_w * 0.5 + (i + 0.5) * rw
        b.box('Corrugated rib', (rx, shed_cy, roof_z + 2.66 + (0.04 if i % 2 == 0 else -0.02)),
              (rw * 0.92, shed_d, 0.08), 'roof_tin', rot_x=0.12)
    b.box('Shed fascia', (shed_cx, shed_cy - shed_d * 0.5 + 0.04, roof_z + 2.34), (shed_w + 0.12, 0.10, 0.24), 'roof_tin')

    # 中右天台：标志性带加强筋的不锈钢大圆柱水塔
    tx, ty = 2.15, -2.05
    b.cyl('Tank body', (tx, ty, roof_z + 0.48), (tx, ty, roof_z + 2.88), 0.96, 'steel', 20)
    b.cyl('Tank dome', (tx, ty, roof_z + 2.88), (tx, ty, roof_z + 3.04), 0.86, 'steel', 18)
    b.cyl('Tank cap', (tx, ty, roof_z + 3.04), (tx, ty, roof_z + 3.22), 0.22, 'steel', 10)
    for rz in (roof_z + 1.05, roof_z + 1.68, roof_z + 2.32):
        b.cyl('Tank rib', (tx, ty, rz - 0.04), (tx, ty, rz + 0.04), 0.995, 'alum_silver', 20)
    for ang in (0, 90, 180, 270):
        a = radians(ang + 45)
        b.cyl('Tank leg', (tx + 0.72 * cos(a), ty + 0.72 * sin(a), roof_z + 0.15),
              (tx + 0.72 * cos(a), ty + 0.72 * sin(a), roof_z + 0.55), 0.05, 'alum_dark', 6)

    # 右后天台：楼梯间出屋面小房（贴骨白瓷砖 + 顶部高窗）
    ph_cx, ph_cy = 3.10, 1.95
    b.box('Penthouse body', (ph_cx, ph_cy, roof_z + 1.55), (4.0, 4.4, 2.95), 'village_tile')
    b.box('Penthouse roof', (ph_cx, ph_cy, roof_z + 3.10), (4.35, 4.75, 0.20), 'concrete')
    b.window((ph_cx - 0.5, ph_cy - 2.20, roof_z + 2.35), 1.35, 0.65, '-Y', lit=False, sill_mat='concrete')
    b.window((ph_cx + 2.00, ph_cy, roof_z + 2.35), 1.25, 0.65, '+X', lit=False, sill_mat='concrete')

    b.empty('Entrance', (gate_x, -hy, 0.0))
    b.empty('SignSlot', (awn_cx + 0.10, -hy - 0.25, 3.68))
    b.empty('RoofCenter', (0, 0, roof_z + 0.20))


# =============================================================================
# 2. 老西关岭南骑楼（照参考图 gz-bldg-qilou-ref-v1.png 1:1 精修，v003）
# =============================================================================
def build_qilou(b: Builder):
    W, D = 12.6, 9.8
    hx, hy = W * 0.5, D * 0.5
    arcade_h = 4.45
    arcade_d = 3.05
    fl_h = 3.80
    roof_z = arcade_h + fl_h * 2  # 12.05m

    # --- A) 首层石砌三跨真圆拱柱廊 + 暖光吊灯 + 后退木框暖光趟栊店门 ---
    # 两级风化石材台阶与骑楼石板廊道地面
    b.box('Arcade step 1', (0, -hy - 0.18, 0.09), (W, arcade_d + 0.36, 0.18), 'qilou_plinth')
    b.box('Arcade floor', (0, -hy + arcade_d * 0.5, 0.25), (W - 0.04, arcade_d, 0.16), 'qilou_stone')
    # 首层后退商铺实体（从 y = -hy + arcade_d 到 +hy）
    shop_d = D - arcade_d
    b.box('Shop rear block', (0, arcade_d * 0.5, arcade_h * 0.5), (W, shop_d, arcade_h), 'qilou_ochre')

    # 后退店面：三跨木框暖光多格店门 + 顶部满洲彩玻横眉
    shop_y = -hy + arcade_d
    bay_xs = (-3.84, 0.0, 3.84)
    for bx in bay_xs:
        bw = 3.25 if bx == 0.0 else 2.85
        b.box('Shop door glass', (bx, shop_y - 0.06, 1.85), (bw, 0.08, 3.04), 'qilou_door', uv_mode='fit')
        b.box('Shop transom', (bx, shop_y - 0.08, 3.68), (bw, 0.08, 0.52), 'manchu_glass', uv_mode='fit')
        b.box('Shop header', (bx, shop_y - 0.11, 3.38), (bw + 0.16, 0.14, 0.10), 'wood_dark')
        for s in SIDES:
            b.box('Shop jamb', (bx + s * (bw * 0.5 + 0.06), shop_y - 0.10, 2.15), (0.14, 0.16, 3.65), 'wood_dark')
        # 骑楼走廊悬垂乳白暖光吊灯
        lamp_y = -hy + arcade_d * 0.52
        b.cyl('Lamp rod', (bx, lamp_y, arcade_h - 0.18), (bx, lamp_y, arcade_h - 1.05), 0.02, 'alum_dark', 6)
        b.cyl('Lamp dome', (bx, lamp_y, arcade_h - 1.05), (bx, lamp_y, arcade_h - 1.24), 0.24, 'crown_glow', 12)
        b.cyl('Lamp cap', (bx, lamp_y, arcade_h - 0.98), (bx, lamp_y, arcade_h - 1.06), 0.18, 'alum_dark', 10)

    # 前排 4 根厚重岭南石砌方柱（青灰粗石柱础 + 米黄砌块石柱身 + 浮雕柱头）
    col_xs = (-5.78, -1.94, 1.94, 5.78)
    col_y = -hy + 0.48
    for cx in col_xs:
        b.box('Col base', (cx, col_y, 0.56), (1.06, 1.06, 1.12), 'qilou_plinth', uv_scale=1.6)
        b.box('Col base cap', (cx, col_y, 1.16), (1.12, 1.12, 0.10), 'trim_cream')
        b.box('Col shaft', (cx, col_y, 2.38), (0.86, 0.86, 2.36), 'qilou_stone', uv_scale=2.0)
        b.box('Col neck', (cx, col_y, 3.60), (1.00, 1.00, 0.14), 'trim_cream')
        # 柱头上方灰塑浮雕饰板
        b.box('Col frieze', (cx, col_y - 0.44, 4.02), (0.72, 0.12, 0.62), 'trim_cream')
        b.box('Col relief', (cx, col_y - 0.52, 4.02), (0.34, 0.08, 0.42), 'qilou_stone')

    # 三跨真圆拱过梁拱肩（跨于 4 根柱之间）+ 拱顶锁石 + 走廊天花
    arch_specs = [(-3.86, 2.98), (0.0, 3.02), (3.86, 2.98)]
    for ax, span in arch_specs:
        b.arch_spandrel('Front arch', ax, col_y, 3.36, span, 0.72, 1.06, 0.84, 'qilou_stone', segs=12)
        b.box('Arch keystone', (ax, col_y - 0.44, 4.14), (0.32, 0.12, 0.42), 'trim_cream')
    # 拱廊顶部装饰檐口与走廊平顶
    b.box('Arcade soffit', (0, -hy + arcade_d * 0.5, arcade_h - 0.10), (W - 0.08, arcade_d - 0.08, 0.18), 'trim_cream')
    b.box('Arcade cornice 1', (0, -0.06, arcade_h + 0.02), (W + 0.34, D + 0.36, 0.22), 'trim_cream')
    b.box('Arcade cornice 2', (0, -0.08, arcade_h + 0.18), (W + 0.46, D + 0.48, 0.12), 'trim_cream')

    # --- B) 2F & 3F 主体：做旧暖赭批荡外墙 + 浮雕壁柱 + 满洲彩玻弧顶木窗 + 黑色铸铁挑阳台 ---
    b.box('Upper qilou body', (0, 0, arcade_h + fl_h), (W, D, fl_h * 2), 'qilou_ochre', uv_scale=3.8)
    # 二三层层间腰线与顶檐大挑檐
    b.box('Mid cornice', (0, -0.04, arcade_h + fl_h), (W + 0.28, D + 0.30, 0.18), 'trim_cream')
    b.box('Top cornice 1', (0, -0.06, roof_z - 0.04), (W + 0.36, D + 0.36, 0.22), 'trim_cream')
    b.box('Top cornice 2', (0, -0.08, roof_z + 0.12), (W + 0.52, D + 0.52, 0.14), 'trim_cream')

    for f in range(2):
        z0 = arcade_h + f * fl_h
        cz = z0 + 2.02
        # 4 条竖向凸出浅石壁柱与浮雕块
        for px in col_xs:
            b.box('Pilaster', (px, -hy - 0.09, z0 + fl_h * 0.5), (0.64, 0.18, fl_h - 0.20), 'trim_cream')
            b.box('Pilaster panel', (px, -hy - 0.19, z0 + fl_h * 0.52), (0.34, 0.06, fl_h * 0.58), 'qilou_stone')

        # 中央宽四扇法式木窗 + 满洲彩玻弧顶横眉 + 黑色铸铁雕花阳台
        cw = 3.12
        b.box('Center win glass', (0, -hy - 0.04, cz - 0.18), (cw - 0.16, 0.05, 1.95), 'qilou_door', uv_mode='fit')
        b.box('Center manchu', (0, -hy - 0.05, cz + 1.04), (cw - 0.14, 0.05, 0.52), 'manchu_glass', uv_mode='fit')
        b.box('Center win top', (0, -hy - 0.09, cz + 1.32), (cw + 0.16, 0.18, 0.14), 'trim_cream')
        b.box('Center win mid', (0, -hy - 0.08, cz + 0.78), (cw, 0.12, 0.09), 'wood_dark')
        for s in SIDES:
            b.box('Center win side', (s * (cw * 0.5), -hy - 0.08, cz + 0.06), (0.12, 0.14, 2.55), 'wood_dark')
        for mx in (-0.78, 0.0, 0.78):
            b.box('Center mullion', (mx, -hy - 0.07, cz + 0.04), (0.07, 0.10, 2.48), 'wood_dark')

        # 阳台（2F 浅法式护栏，3F 深挑出带雕花托架的黑色铸铁阳台）
        bal_d = 0.42 if f == 0 else 0.92
        b.box('Balc slab', (0, -hy - bal_d * 0.5, z0 + 0.24), (3.55, bal_d, 0.18), 'trim_cream')
        if f == 1:
            for bx in (-1.45, -0.48, 0.48, 1.45):
                b.box('Balc corbel', (bx, -hy - 0.42, z0 - 0.06), (0.16, 0.72, 0.46), 'alum_dark')
        b.railing((0, -hy - bal_d + 0.06, z0 + 0.80), 3.46, 0.96, '-Y', 'alum_dark')
        # 铸铁雕花横向装饰双框
        for rz in (z0 + 0.44, z0 + 1.14):
            b.box('Balc scroll rail', (0, -hy - bal_d + 0.06, rz), (3.44, 0.045, 0.045), 'alum_dark')
        for s in SIDES:
            b.railing((s * 1.72, -hy - bal_d * 0.5, z0 + 0.80), bal_d, 0.96, '+X' if s > 0 else '-X', 'alum_dark')

        # 左右两侧对称高挑满洲窗 + 雕花窗台饰板
        for wx in (-3.86, 3.86):
            sw = 1.62
            b.box('Side win glass', (wx, -hy - 0.04, cz - 0.16), (sw - 0.14, 0.05, 1.76), 'qilou_door', uv_mode='fit')
            b.box('Side manchu', (wx, -hy - 0.05, cz + 0.94), (sw - 0.14, 0.05, 0.46), 'manchu_glass', uv_mode='fit')
            b.box('Side win hood', (wx, -hy - 0.10, cz + 1.22), (sw + 0.26, 0.20, 0.14), 'trim_cream')
            b.box('Side win sill', (wx, -hy - 0.10, cz - 1.08), (sw + 0.26, 0.22, 0.12), 'trim_cream')
            b.box('Side sill relief', (wx, -hy - 0.06, cz - 1.38), (sw * 0.72, 0.08, 0.24), 'trim_cream')
            b.box('Side win mid', (wx, -hy - 0.08, cz + 0.72), (sw, 0.12, 0.08), 'wood_dark')
            b.box('Side win vbar', (wx, -hy - 0.07, cz - 0.14), (0.07, 0.10, 1.82), 'wood_dark')
            for s in SIDES:
                b.box('Side win jamb', (wx + s * (sw * 0.5), -hy - 0.08, cz + 0.04), (0.11, 0.14, 2.26), 'wood_dark')

        # 东西山墙后半段（保留前半段平直或柱廊对齐）与背面开窗
        for s in SIDES:
            b.window((s * hx, 1.55, cz - 0.05), 1.35, 1.95, '+X' if s > 0 else '-X',
                     lit=False, sill_mat='trim_cream', frame_mat='wood_dark')
        for rx in (-3.2, 3.2):
            b.window((rx, hy, cz - 0.05), 1.55, 1.85, '+Y', lit=False, sill_mat='trim_cream', frame_mat='wood_dark')
    # 首层侧山墙后部开窗
    for s in SIDES:
        b.window((s * hx, 1.85, 2.35), 1.35, 2.15, '+X' if s > 0 else '-X',
                 lit=False, sill_mat='trim_cream', frame_mat='wood_dark')

    # --- C) 屋顶经典岭南巴洛克山花牌坊与宝瓶栏杆（z = 12.19 .. 15.6m） ---
    par_z0 = roof_z + 0.19
    b.box('Roof deck', (0, 0, roof_z + 0.08), (W - 0.16, D - 0.16, 0.16), 'concrete')
    for sx in SIDES:
        b.box('Side parapet', (sx * (hx - 0.18), 0.12, par_z0 + 0.44), (0.36, D - 0.88, 0.88), 'qilou_ochre')
        b.box('Side parapet cap', (sx * (hx - 0.18), 0.12, par_z0 + 0.92), (0.44, D - 0.84, 0.09), 'trim_cream')
    b.box('Rear parapet', (0, hy - 0.18, par_z0 + 0.44), (W - 0.06, 0.36, 0.88), 'qilou_ochre')

    # 正面 4 根女儿墙方墩 + 顶球饰（与下层 4 根壁柱垂直对齐）
    for idx, px in enumerate(col_xs):
        ph = 1.48 if idx in (1, 2) else 1.24
        b.box('Roof pier', (px, -hy + 0.22, par_z0 + ph * 0.5), (0.76, 0.58, ph), 'trim_cream')
        b.box('Roof pier cap', (px, -hy + 0.22, par_z0 + ph + 0.06), (0.86, 0.68, 0.12), 'trim_cream')
        b.cyl('Pier finial', (px, -hy + 0.22, par_z0 + ph + 0.12), (px, -hy + 0.22, par_z0 + ph + 0.42), 0.20, 'trim_cream', 10)

    # 左右两跨宝瓶栏杆（底座 + 5 根纺锤宝瓶石柱 + 顶扶手）
    for bx in (-3.86, 3.86):
        b.box('Balustrade bot', (bx, -hy + 0.22, par_z0 + 0.18), (3.08, 0.40, 0.36), 'trim_cream')
        b.box('Balustrade top', (bx, -hy + 0.22, par_z0 + 1.06), (3.12, 0.44, 0.16), 'trim_cream')
        for k in range(5):
            kx = bx - 1.12 + k * 0.56
            b.cyl('Baluster', (kx, -hy + 0.22, par_z0 + 0.36), (kx, -hy + 0.22, par_z0 + 0.98), 0.13, 'qilou_plinth', 10)

    # 中央巴洛克岭南弧顶山花牌坊 + 留白横额匾槽 + 雕花冠饰
    b.box('Gable main', (0, -hy + 0.22, par_z0 + 0.92), (3.65, 0.46, 1.84), 'qilou_ochre')
    b.box('Gable plaque frame', (0, -hy - 0.02, par_z0 + 0.88), (3.18, 0.12, 1.08), 'trim_cream')
    b.box('Gable plaque face', (0, -hy - 0.07, par_z0 + 0.88), (2.88, 0.06, 0.84), 'qilou_stone')
    # 山花顶部曲线拱冠与中心灰塑浮雕
    b.cyl('Gable crown outer', (0, -hy + 0.44, par_z0 + 1.84), (0, -hy - 0.02, par_z0 + 1.84), 1.56, 'trim_cream', 16)
    b.cyl('Gable crown inner', (0, -hy + 0.46, par_z0 + 1.84), (0, -hy - 0.05, par_z0 + 1.84), 1.24, 'qilou_ochre', 16)
    b.box('Gable crest', (0, -hy - 0.08, par_z0 + 2.38), (0.72, 0.14, 0.72), 'trim_cream')
    b.cyl('Gable apex', (0, -hy + 0.22, par_z0 + 3.28), (0, -hy + 0.22, par_z0 + 3.62), 0.22, 'trim_cream', 10)

    b.empty('Entrance', (0, shop_y, 0.34))
    b.empty('SignSlot', (0, -hy - 0.12, par_z0 + 0.88))
    b.empty('RoofCenter', (0, 0, roof_z + 0.16))


# =============================================================================
# 3. 海珠客村 90 年代马赛克步梯楼（照参考图 gz-bldg-haizhu-ref-v1.png 1:1 精修，v003）
# =============================================================================
def build_haizhu(b: Builder):
    W, D = 15.8, 10.6
    hx, hy = W * 0.5, D * 0.5
    plinth_h = 1.55
    fl_h = 3.05
    floors = 5
    roof_z = plinth_h + floors * fl_h  # 16.80m
    bal_d = 1.65

    # --- A) 厚重风化水泥底座 + 两侧内凹生活阳台后的主楼体骨架 ---
    b.box('Haizhu plinth', (0, 0, plinth_h * 0.5), (W + 0.06, D + 0.06, plinth_h), 'haizhu_plinth', uv_scale=3.2)

    # 后半主体（从 y = -hy + bal_d 到 +hy，全宽 W，高 roof_z - plinth_h）
    b.box('Main rear body', (0, bal_d * 0.5, plinth_h + (roof_z - plinth_h) * 0.5),
          (W, D - bal_d, roof_z - plinth_h), 'haizhu_mosaic')

    # 正面非阳台区域的实心马赛克翼墙（精准挖出左外、右外两组真正深 1.65m 的内凹遮阴阳台！）
    # 1) 左侧最外角包墙 x ∈ [-7.90, -6.55]
    b.box('Corner pier L', (-7.225, -hy + bal_d * 0.5, plinth_h + (roof_z - plinth_h) * 0.5),
          (1.35, bal_d, roof_z - plinth_h), 'haizhu_mosaic')
    # 2) 左内侧卧室区实墙 x ∈ [-3.55, -1.55]
    b.box('Inner wing L', (-2.55, -hy + bal_d * 0.5, plinth_h + (roof_z - plinth_h) * 0.5),
          (2.00, bal_d, roof_z - plinth_h), 'haizhu_mosaic')
    # 3) 右内侧卧室区实墙 x ∈ [+1.55, +4.35]
    b.box('Inner wing R', (2.95, -hy + bal_d * 0.5, plinth_h + (roof_z - plinth_h) * 0.5),
          (2.80, bal_d, roof_z - plinth_h), 'haizhu_mosaic')
    # 4) 右侧最外角包墙 x ∈ [+7.15, +7.90]
    b.box('Corner pier R', (7.525, -hy + bal_d * 0.5, plinth_h + (roof_z - plinth_h) * 0.5),
          (0.75, bal_d, roof_z - plinth_h), 'haizhu_mosaic')
    # 首层两处阳台区下方为实体墙（装首层老式铁艺防盗窗）
    b.box('Ground bay L', (-5.05, -hy + bal_d * 0.5, plinth_h + fl_h * 0.5), (3.00, bal_d, fl_h), 'haizhu_mosaic')
    b.box('Ground bay R', (5.75, -hy + bal_d * 0.5, plinth_h + fl_h * 0.5), (2.80, bal_d, fl_h), 'haizhu_mosaic')

    # --- B) 中央半凸出公共步梯间塔体（贯穿至屋顶 +3.0m，带 5 级错层长窗、老绿铁门与混凝土挑檐） ---
    st_w = 3.10
    st_proj = 1.15
    st_top = roof_z + 2.95
    b.box('Stair tower', (0, -hy - st_proj * 0.5 + 0.15, st_top * 0.5),
          (st_w, st_proj + 0.30, st_top), 'haizhu_mosaic')
    b.box('Stair penthouse cap', (0, -hy - st_proj * 0.5 + 0.15, st_top + 0.11),
          (st_w + 0.48, st_proj + 0.72, 0.22), 'concrete')

    # 首层入户两级水泥台阶 + 墨绿双开防盗铁门 + 风化混凝土斜雨棚
    st_front_y = -hy - st_proj
    b.box('Entry step 1', (0, st_front_y - 0.38, 0.11), (3.05, 0.82, 0.22), 'concrete')
    b.box('Entry step 2', (0, st_front_y - 0.14, 0.28), (2.82, 0.42, 0.14), 'concrete')
    b.box('Unit gate recess', (0, st_front_y + 0.06, 1.54), (1.76, 0.16, 2.38), 'alum_dark')
    b.box('Unit gate back', (0, st_front_y + 0.02, 1.54), (1.62, 0.06, 2.26), 'window_glass', uv_mode='fit')
    b.box('Unit gate bot', (0, st_front_y - 0.03, 0.82), (1.62, 0.06, 0.88), 'iron_green')
    b.box('Unit gate mid', (0, st_front_y - 0.03, 1.54), (0.07, 0.07, 2.26), 'iron_green')
    for gx in (-0.77, 0.77):
        b.box('Unit gate stile', (gx, st_front_y - 0.03, 1.54), (0.08, 0.07, 2.26), 'iron_green')
    for k in range(9):
        bx = -0.64 + k * 0.16
        if abs(bx) < 0.05:
            continue
        b.box('Unit gate bar', (bx, st_front_y - 0.02, 1.92), (0.026, 0.026, 1.38), 'iron_green')
    b.box('Entry canopy', (0, st_front_y - 0.56, 2.95), (3.55, 1.24, 0.24), 'concrete')

    # 5 级错层竖向公共楼梯间长窗
    for f in range(floors):
        wz = plinth_h + f * fl_h + 2.45
        b.window((0, st_front_y, wz), 1.38, 2.15, '-Y', lit=(f % 2 == 1),
                 sill_mat='concrete', frame_mat='alum_dark')

    # 楼梯间左侧白色 PVC 排水立管
    b.cyl('Stair PVC pipe', (-1.62, -hy - 0.08, 0.10), (-1.62, -hy - 0.08, roof_z + 0.8), 0.065, 'pvc_pipe', 8)

    # --- C) 淡灰绿水平腰线带 + 1F 防盗窗 + 2F~5F 真正内凹遮阴生活阳台与内嵌空调机 ---
    for f in range(floors + 1):
        z = plinth_h + f * fl_h
        # 避开中央楼梯间与阳台开口，沿整楼外框环绕经典 90 年代淡绿灰腰带
        b.box('Sage band rear', (0, hy + 0.02, z), (W + 0.14, 0.08, 0.34), 'haizhu_band')
        for s in SIDES:
            b.box('Sage band side', (s * (hx + 0.02), 0, z), (0.08, D + 0.14, 0.34), 'haizhu_band')
        # 正面左右非楼梯段腰带
        b.box('Sage band front L', (-4.725, -hy - 0.02, z), (6.36, 0.08, 0.34), 'haizhu_band')
        b.box('Sage band front R', (4.725, -hy - 0.02, z), (6.36, 0.08, 0.34), 'haizhu_band')

    # 首层（f = 0）外窗 + 全高老式铁艺防盗网
    z_g = plinth_h + 1.62
    b.window((-5.05, -hy, z_g), 2.55, 1.88, '-Y', lit=False, sill_mat='concrete')
    b.security_cage((-5.05, -hy, z_g), 2.55, 1.88, '-Y', depth=0.22, hood=False)
    b.window((-2.55, -hy, z_g), 1.35, 1.50, '-Y', lit=False, sill_mat='concrete')
    b.window((2.95, -hy, z_g), 1.35, 1.50, '-Y', lit=False, sill_mat='concrete')
    b.window((5.75, -hy, z_g), 2.40, 1.88, '-Y', lit=False, sill_mat='concrete')
    b.security_cage((5.75, -hy, z_g), 2.40, 1.88, '-Y', depth=0.22, hood=False)

    # 2F ~ 5F（f = 1..4）：真正向内凹进 1.65m 的遮阴生活阳台 + 内侧卧室窗 + 空调外机
    for f in range(1, floors):
        z0 = plinth_h + f * fl_h
        cz = z0 + 1.65

        # 左侧内凹生活阳台（x ∈ [-6.55, -3.55]）
        b.box('Balc floor L', (-5.05, -hy + bal_d * 0.5, z0 + 0.10), (3.02, bal_d, 0.20), 'concrete')
        b.box('Balc parapet L', (-5.05, -hy + 0.09, z0 + 0.50), (3.02, 0.18, 0.72), 'haizhu_mosaic')
        b.railing((-5.05, -hy + 0.09, z0 + 1.08), 2.94, 0.44, '-Y', 'iron_green')
        b.window((-5.05, -hy + bal_d, cz - 0.05), 2.35, 1.75, '-Y', lit=(f % 2 == 0), sill_mat='concrete')
        # 阳台内高处悬挂空调外机（还原参考图阳台里藏空调机的生活感）
        b.ac_unit((-5.85, -hy + bal_d - 0.15, z0 + 2.25), '-Y', with_pipe=False)

        # 右侧内凹生活阳台（x ∈ [+4.35, +7.15]）
        b.box('Balc floor R', (5.75, -hy + bal_d * 0.5, z0 + 0.10), (2.82, bal_d, 0.20), 'concrete')
        b.box('Balc parapet R', (5.75, -hy + 0.09, z0 + 0.50), (2.82, 0.18, 0.72), 'haizhu_mosaic')
        b.railing((5.75, -hy + 0.09, z0 + 1.08), 2.74, 0.44, '-Y', 'iron_green')
        b.window((5.75, -hy + bal_d, cz - 0.05), 2.20, 1.75, '-Y', lit=(f == 2), sill_mat='concrete')
        if f in (1, 3):
            b.ac_unit((4.95, -hy + bal_d - 0.15, z0 + 2.22), '-Y', with_pipe=False)

        # 左右内侧卧室窗（带微挑混凝土雨眉）
        b.window((-2.55, -hy, cz), 1.38, 1.52, '-Y', lit=(f == 3), sill_mat='concrete')
        b.box('Win hood L', (-2.55, -hy - 0.18, cz + 0.84), (1.62, 0.40, 0.08), 'concrete')
        b.window((2.95, -hy, cz), 1.38, 1.52, '-Y', lit=(f == 1), sill_mat='concrete')
        b.box('Win hood R', (2.95, -hy - 0.18, cz + 0.84), (1.62, 0.40, 0.08), 'concrete')
        if f in (2, 3):
            b.ac_unit((3.52, -hy, z0 + 0.74), '-Y', with_pipe=True)

    # 两侧山墙（±X）双列竖窗 + 空调外机，背面（+Y）完整四列开窗
    for f in range(floors):
        cz = plinth_h + f * fl_h + 1.65
        for s in SIDES:
            for sy in (-2.4, 2.2):
                b.window((s * hx, sy, cz), 1.18, 1.48, '+X' if s > 0 else '-X', lit=False, sill_mat='concrete')
                b.box('Side hood', (s * (hx + 0.16), sy, cz + 0.82), (0.36, 1.40, 0.08), 'concrete')
            if f in (0, 2):
                b.ac_unit((s * hx, -0.35 if f == 0 else 2.2, cz - 0.95), '+X' if s > 0 else '-X', with_pipe=False)
        for rx in (-5.6, -2.2, 2.2, 5.6):
            b.window((rx, hy, cz), 1.55, 1.48, '+Y', lit=((f + int(rx > 0)) % 3 == 0), sill_mat='concrete')

    # --- D) 屋顶女儿墙 + 不锈钢圆柱水箱 + 排风通气帽 ---
    b.box('Roof slab', (0, 0, roof_z + 0.10), (W - 0.12, D - 0.12, 0.20), 'concrete')
    par_z0 = roof_z + 0.06
    b.box('Parapet front L', (-4.725, -hy + 0.15, par_z0 + 0.56), (6.35, 0.30, 1.12), 'haizhu_mosaic')
    b.box('Parapet front R', (4.725, -hy + 0.15, par_z0 + 0.56), (6.35, 0.30, 1.12), 'haizhu_mosaic')
    b.box('Parapet rear', (0, hy - 0.15, par_z0 + 0.56), (W - 0.06, 0.30, 1.12), 'haizhu_mosaic')
    for sx in SIDES:
        b.box('Parapet side', (sx * (hx - 0.15), 0, par_z0 + 0.56), (0.30, D - 0.66, 1.12), 'haizhu_mosaic')
    # 屋顶女儿墙混凝土压顶
    b.box('Parapet cap L', (-4.725, -hy + 0.15, par_z0 + 1.16), (6.46, 0.38, 0.10), 'concrete')
    b.box('Parapet cap R', (4.725, -hy + 0.15, par_z0 + 1.16), (6.46, 0.38, 0.10), 'concrete')
    b.box('Parapet cap rear', (0, hy - 0.15, par_z0 + 1.16), (W + 0.10, 0.38, 0.10), 'concrete')
    for sx in SIDES:
        b.box('Parapet cap side', (sx * (hx - 0.15), 0, par_z0 + 1.16), (0.38, D - 0.56, 0.10), 'concrete')

    # 天台左侧不锈钢水箱 + 两座金属排风通气帽
    b.cyl('Roof water tank', (-4.6, -0.6, roof_z + 0.35), (-4.6, -0.6, roof_z + 2.35), 0.92, 'steel', 18)
    b.cyl('Roof tank dome', (-4.6, -0.6, roof_z + 2.35), (-4.6, -0.6, roof_z + 2.52), 0.78, 'steel', 16)
    for vx, vy in ((-1.9, 1.2), (3.8, -0.8)):
        b.cyl('Vent pipe', (vx, vy, roof_z + 0.15), (vx, vy, roof_z + 1.85), 0.24, 'alum_silver', 10)
        b.cyl('Vent cap', (vx, vy, roof_z + 1.85), (vx, vy, roof_z + 1.98), 0.34, 'alum_silver', 10)

    b.empty('Entrance', (0, st_front_y, 0.0))
    b.empty('RoofCenter', (0, 0, roof_z + 0.20))


# =============================================================================
# 4. 珠江新城 CBD 现代玻璃幕墙写字楼（照参考图 gz-bldg-cbd-ref-v1.png 1:1 精修，v003）
# =============================================================================
def build_cbd(b: Builder):
    podium_w, podium_d, podium_h = 24.0, 20.0, 10.2
    mid_w, mid_d, mid_z0, mid_z1 = 21.2, 17.6, podium_h, 54.4  # 13 层 × 3.4m
    s1_w, s1_d, s1_z0, s1_z1 = 18.4, 15.2, mid_z1, 58.2
    s2_w, s2_d, s2_z0, s2_z1 = 15.6, 12.8, s1_z1, 62.0
    crown_w, crown_d, crown_h = 12.6, 10.4, 5.5
    total_h = s2_z1 + crown_h  # 67.5m

    # --- A) 双层挑高浅灰干挂石材裙房柱廊 + 通透暖金玻璃大堂 + 斜拉索不锈钢玻璃入口雨棚 ---
    b.box('Podium base', (0, 0, 0.14), (podium_w + 0.4, podium_d + 0.4, 0.28), 'dark_concrete')
    # 内退双层暖光玻璃大堂
    b.box('Lobby glass core', (0, 0.65, podium_h * 0.5), (podium_w - 2.2, podium_d - 2.4, podium_h - 0.5),
          'lobby_glass', uv_mode='fit')
    # 裙房顶部厚重干挂花岗岩过梁与女儿墙
    b.box('Podium crown', (0, 0, podium_h - 0.95), (podium_w, podium_d, 1.90), 'granite_cbd', uv_scale=3.6)
    # 正面左右厚石材柱廊（中间留 14.4m 宽阔大堂跨度）
    for px in (-11.1, -8.3, 8.3, 11.1):
        b.box('Podium front pier', (px, -podium_d * 0.5 + 0.85, (podium_h - 1.8) * 0.5),
              (1.65, 1.70, podium_h - 1.8), 'granite_cbd', uv_scale=3.6)
    # 两侧（±X）对称高挑花岗岩石柱阵列（还原参考图右侧清晰的三跨大堂柱廊）
    for sx in SIDES:
        for py in (-5.6, -1.6, 2.4, 6.4, 9.15):
            b.box('Podium side pier', (sx * (podium_w * 0.5 - 0.85), py, (podium_h - 1.8) * 0.5),
                  (1.70, 1.50, podium_h - 1.8), 'granite_cbd', uv_scale=3.6)
    # 背面裙房石柱
    for px in (-7.2, -2.4, 2.4, 7.2):
        b.box('Podium rear pier', (px, podium_d * 0.5 - 0.85, (podium_h - 1.8) * 0.5),
              (1.60, 1.65, podium_h - 1.8), 'granite_cbd', uv_scale=3.6)

    # 大堂玻璃内侧精细竖向暗金属立柱 + 旋转门横梁
    for gx in (-6.0, -3.6, -1.2, 1.2, 3.6, 6.0):
        b.box('Lobby mullion', (gx, -podium_d * 0.5 + 1.80, (podium_h - 1.8) * 0.5), (0.12, 0.18, podium_h - 1.9), 'alum_dark')
    b.box('Lobby transom', (0, -podium_d * 0.5 + 1.80, 4.95), (14.6, 0.20, 0.16), 'alum_dark')

    # 大跨度悬挑不锈钢+玻璃主入口雨棚（宽 15.2m，前挑 4.6m，配 4 根斜拉不锈钢索）
    can_y = -podium_d * 0.5 - 2.10
    b.box('Canopy frame', (0, can_y, 5.10), (15.2, 4.60, 0.26), 'alum_silver')
    b.box('Canopy glass', (0, can_y, 5.25), (14.7, 4.20, 0.08), 'canopy_glass')
    for rx in (-5.8, -2.0, 2.0, 5.8):
        b.box('Canopy beam', (rx, can_y, 5.02), (0.14, 4.50, 0.18), 'alum_dark')
        b.cyl('Canopy tension rod', (rx, -podium_d * 0.5 + 0.15, 9.20), (rx, -podium_d * 0.5 - 3.95, 5.20),
              0.055, 'steel', 8)

    # --- B) 主塔体（13 层 × 3.4m = 44.2m）：高反射蓝灰幕墙（内嵌楼层办公灯带）+ 石材转角 + 暗金属竖肋 + 避难百叶层 ---
    mid_h = mid_z1 - mid_z0
    # 主幕墙玻璃（uv_scale = 6.8m，纵向每 1 UV 精确对应 2 层 × 3.4m，与外部横梁 1:1 严丝合缝！）
    b.box('Tower mid glass', (0, 0, mid_z0 + mid_h * 0.5), (mid_w, mid_d, mid_h), 'cbd_glass', uv_scale=6.8)

    # 四角干挂花岗岩石材包角柱（参考图最提气质的垂直浅灰收边）
    for sx in SIDES:
        for sy in SIDES:
            b.box('Corner granite mid', (sx * (mid_w * 0.5 - 0.15), sy * (mid_d * 0.5 - 0.15), mid_z0 + mid_h * 0.5),
                  (1.55, 1.55, mid_h), 'granite_cbd', uv_scale=3.6)

    # 水平楼层银灰铝板横梁（每层 3.4m）+ 第 7 层中段深灰百叶避难机电层
    refuge_z0 = mid_z0 + 6 * 3.4
    b.box('Refuge core', (0, 0, refuge_z0 + 1.70), (mid_w - 0.1, mid_d - 0.1, 3.30), 'dark_concrete')
    for k in range(5):
        b.box('Refuge louver', (0, 0, refuge_z0 + 0.42 + k * 0.64), (mid_w + 0.24, mid_d + 0.24, 0.26), 'alum_dark')
    for f in range(1, 13):
        z = mid_z0 + f * 3.4
        if f == 6 or f == 7:
            b.box('Refuge frame', (0, 0, z), (mid_w + 0.34, mid_d + 0.34, 0.34), 'granite_cbd', uv_scale=3.6)
        else:
            b.box('Spandrel mid', (0, 0, z), (mid_w + 0.18, mid_d + 0.18, 0.26), 'alum_silver')

    # 主次竖向炭灰铝合金幕墙立柱（突出玻璃面形成强烈现代立体线条）
    for idx, x in enumerate((-7.8, -5.2, -2.6, 0.0, 2.6, 5.2, 7.8)):
        heavy = idx in (1, 3, 5)
        for sy in SIDES:
            b.box('Mullion mid y', (x, sy * (mid_d * 0.5 + (0.18 if heavy else 0.10)), mid_z0 + mid_h * 0.5),
                  (0.32 if heavy else 0.16, 0.36 if heavy else 0.20, mid_h), 'alum_dark')
    for idx, y in enumerate((-6.0, -3.0, 0.0, 3.0, 6.0)):
        heavy = idx in (1, 3)
        for sx in SIDES:
            b.box('Mullion mid x', (sx * (mid_w * 0.5 + (0.18 if heavy else 0.10)), y, mid_z0 + mid_h * 0.5),
                  (0.36 if heavy else 0.20, 0.32 if heavy else 0.16, mid_h), 'alum_dark')

    # --- C) 高区双级优雅阶梯退台收分（Tier 1: 54.4..58.2m, Tier 2: 58.2..62.0m） ---
    for w_t, d_t, z0_t, z1_t, tag in (
        (s1_w, s1_d, s1_z0, s1_z1, 's1'),
        (s2_w, s2_d, s2_z0, s2_z1, 's2'),
    ):
        h_t = z1_t - z0_t
        b.box(f'Deck {tag}', (0, 0, z0_t + 0.18), (w_t + 2.6, d_t + 2.2, 0.36), 'granite_cbd', uv_scale=3.6)
        b.box(f'Glass {tag}', (0, 0, z0_t + h_t * 0.5), (w_t, d_t, h_t), 'cbd_glass', uv_scale=6.8)
        for sx in SIDES:
            for sy in SIDES:
                b.box(f'Corner {tag}', (sx * (w_t * 0.5 - 0.12), sy * (d_t * 0.5 - 0.12), z0_t + h_t * 0.5),
                      (1.25, 1.25, h_t), 'granite_cbd', uv_scale=3.6)
        for x in (-w_t * 0.26, 0.0, w_t * 0.26):
            for sy in SIDES:
                b.box(f'Mull {tag} y', (x, sy * (d_t * 0.5 + 0.12), z0_t + h_t * 0.5), (0.24, 0.24, h_t), 'alum_dark')
        for y in (-d_t * 0.24, d_t * 0.24):
            for sx in SIDES:
                b.box(f'Mull {tag} x', (sx * (w_t * 0.5 + 0.12), y, z0_t + h_t * 0.5), (0.24, 0.24, h_t), 'alum_dark')
    # 退台顶缘克制暖白建筑轮廓灯槽
    b.box('Setback cap top', (0, 0, s2_z1 + 0.18), (s2_w + 0.36, s2_d + 0.36, 0.36), 'granite_cbd', uv_scale=3.6)
    b.box('Crown LED trim', (0, 0, s2_z1 + 0.42), (s2_w + 0.12, s2_d + 0.12, 0.16), 'crown_glow')

    # --- D) 顶部深灰横百叶机电塔冠（62.0 .. 67.5m） ---
    b.box('Crown core', (0, 0, s2_z1 + crown_h * 0.5), (crown_w - 0.6, crown_d - 0.6, crown_h - 0.3), 'dark_concrete')
    for k in range(8):
        lz = s2_z1 + 0.68 + k * 0.60
        b.box('Crown louver', (0, 0, lz), (crown_w + 0.20, crown_d + 0.20, 0.24), 'alum_dark')
    for sx in SIDES:
        for sy in SIDES:
            b.box('Crown post', (sx * (crown_w * 0.5 + 0.02), sy * (crown_d * 0.5 + 0.02), s2_z1 + crown_h * 0.5),
                  (0.45, 0.45, crown_h), 'alum_dark')
    b.box('Crown roof cap', (0, 0, total_h - 0.18), (crown_w + 0.36, crown_d + 0.36, 0.36), 'alum_dark')

    b.empty('Entrance', (0, -podium_d * 0.5, 0.0))
    b.empty('RoofCenter', (0, 0, total_h))


# =============================================================================
# 通用导出、重导入自检与三视角无缝棚拍渲染
# =============================================================================
def setup_studio(scene, center, radius):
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
    bg.inputs['Color'].default_value = (0.64, 0.67, 0.72, 1.0)
    bg.inputs['Strength'].default_value = 0.95
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    span = max(radius * 12, 120.0)
    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-span, -span, 0), (span, -span, 0), (span, span, 0), (-span, span, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(make_material('Backdrop', 'D6D8DC', 0.0, 0.88))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    # 自然广州午班日光 + 柔和补光，突出立体窗洞、骑楼阴影与玻璃幕墙反光。
    sun_data = bpy.data.lights.new('Sun', 'SUN')
    sun_data.energy = 3.2
    sun_data.angle = radians(2.5)
    sun_data.color = (1.0, 0.96, 0.90)
    sun_ob = add('Sun', sun_data, (0, 0, radius * 4))
    sun_ob.rotation_euler = (radians(52), radians(10), radians(-34))

    fill_data = bpy.data.lights.new('Fill', 'SUN')
    fill_data.energy = 0.9
    fill_data.angle = radians(18)
    fill_data.color = (0.82, 0.90, 1.0)
    fill_ob = add('Fill', fill_data, (0, 0, radius * 3))
    fill_ob.rotation_euler = (radians(62), radians(-12), radians(142))

    cam = add('Camera', bpy.data.cameras.new('Camera'))
    cam.data.clip_start = 0.1
    cam.data.clip_end = max(radius * 40, 600.0)
    scene.camera = cam
    return cam


def aim_camera(cam, aim, direction, lens=46.0):
    cam.data.type = 'PERSP'
    cam.data.lens = lens
    cam.location = Vector(aim) + Vector(direction)
    cam.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()


def export_building(asset_id, root_name, build_fn):
    base = ROOT_ART / asset_id
    version = 1
    while (base / f'v{version:03}').exists():
        version += 1
    out = base / f'v{version:03}'
    out.mkdir(parents=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'

    palette = create_palette()
    builder = Builder(root_name, palette)
    build_fn(builder)
    bpy.context.view_layer.update()

    # 保存可逐件编辑的 .blend 源文件
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{asset_id}.blend'))

    # 合并为一个多材质 Mesh，最大化后续 Three.js 实例化与合批性能
    bpy.ops.object.select_all(action='DESELECT')
    for ob in builder.meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = builder.meshes[0]
    bpy.ops.object.join()
    joined = bpy.context.object
    joined.name = f'{root_name}_Mesh'

    glb = out / f'{asset_id}.glb'
    bpy.ops.object.select_all(action='DESELECT')
    for ob in [builder.root, *builder.root.children_recursive]:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = builder.root
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_apply=True,
    )

    # 重新导入实际 GLB 进行体检与三视角渲染
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(glb))
    bpy.context.view_layer.update()

    objects = list(scene.objects)
    meshes = [ob for ob in objects if ob.type == 'MESH']
    points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    size = [b - a for a, b in zip(lo, hi)]
    center = Vector(((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5))
    radius = Vector(size).length * 0.5

    report = {
        'asset_id': asset_id,
        'blender': bpy.app.version_string,
        'glb_bytes': glb.stat().st_size,
        'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
        'meshes': len(meshes),
        'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
        'width_depth_height_m': [round(v, 4) for v in size],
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
    print(f'Building output: {out} ({report["triangles"]} tris, {report["glb_bytes"]} bytes)', flush=True)

    cam = setup_studio(scene, center, radius)
    dist = max(radius * 3.15, size[2] * 2.18, max(size) * 1.9)
    aim = Vector((center.x, center.y, center.z * 0.98))

    def snap(name, direction, lens=45.0):
        aim_camera(cam, aim, direction, lens=lens)
        scene.render.filepath = str(out / f'{name}.png')
        bpy.ops.render.render(write_still=True)

    snap('front', (dist * 0.62, -dist * 0.78, dist * 0.18), lens=45.0)
    snap('side', (dist * 1.02, -dist * 0.08, dist * 0.10), lens=48.0)
    snap('rear', (-dist * 0.66, dist * 0.76, dist * 0.30), lens=45.0)


SPECS = [
    ('gz-bldg-village', 'GzBldgVillage', build_village),
    ('gz-bldg-qilou', 'GzBldgQilou', build_qilou),
    ('gz-bldg-haizhu', 'GzBldgHaizhu', build_haizhu),
    ('gz-bldg-cbd', 'GzBldgCbd', build_cbd),
]

only = parse_only()
for asset_id, root_name, fn in SPECS:
    short = asset_id.replace('gz-bldg-', '')
    if only and asset_id not in only and short not in only:
        continue
    export_building(asset_id, root_name, fn)
