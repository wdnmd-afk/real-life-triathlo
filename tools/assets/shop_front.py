'''在 Blender 后台生成广州石牌东 4m 开间街坊商铺门面母版（gz-shop-front）。

尺寸与锚点对齐 docs/execution/06-ai-semi-realistic-assets.md 与 docs/blender-agent-guide.md：
- 墙体尺寸：宽 4.00m × 高 3.80m × 进深 1.20m（Blender X=宽、Y=深、Z=高，正面朝 -Y）
- 根节点原点：临街墙体最前沿地面中点 (0, 0, 0)，最低点 Z = 0
- 挂点：
  - Sign（旧朱红灯箱正面中心，下挂独立标准 UV 网格 SignFace，供运行时 Canvas 换店名）
  - RackAnchor（门口右侧临街地面锚点，直接对接 gz-pickup-rack 原点）
'''

import json
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-shop-front'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'


def srgb_to_linear(v):
    return (v / 255.0) ** 2.2


def material(name, hex_color, metallic=0.0, roughness=0.55, glow=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple(srgb_to_linear(int(hex_color[i:i + 2], 16)) for i in (0, 2, 4)) + (1.0,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if glow > 0:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


def make_gz_tile_material():
    """生成内嵌式广州骨白小方砖 + 墙脚浅雨水痕纹理材质（pack 进 GLB，零外部文件依赖）。"""
    w, h = 512, 512
    img = bpy.data.images.new('GzBoneTile_Tex', width=w, height=h, alpha=False)
    pixels = [0.0] * (w * h * 4)

    # 骨白主色 #E5DFCF + 清晰细砖缝 + 底部约 20% 区域浅雨水痕（对齐 06 生活痕迹要求）
    base_r, base_g, base_b = 226 / 255.0, 219 / 255.0, 202 / 255.0
    grout_r, grout_g, grout_b = 148 / 255.0, 143 / 255.0, 132 / 255.0

    tile_w, tile_h = 32, 16  # 经典广州街坊横贴小瓷砖比例
    for py in range(h):
        v_norm = py / float(h)
        # 底部墙脚雨水痕（仅集中在底部 0~0.20 高度，避免满墙杂乱污点）
        damp = 0.0
        if v_norm < 0.20:
            wave = 0.018 * sin(py * 0.14)
            damp = max(0.0, 1.0 - (v_norm + wave) / 0.20) * 0.34
        is_row_grout = (py % tile_h) in (0, 1)
        row_idx = py // tile_h

        for px in range(w):
            # 轻微横向波浪水线调制
            damp_local = damp * (0.82 + 0.18 * sin(px * 0.045 + 1.2))
            is_col_grout = (px % tile_w) in (0, 1)
            col_idx = px // tile_w

            if is_row_grout or is_col_grout:
                r, g, b = grout_r, grout_g, grout_b
            else:
                # 单块砖轻微色差（克制自然，避免纯色平板感）
                jitter = (sin(row_idx * 17.3 + col_idx * 43.1) * 0.5) * 0.036
                r = max(0.0, min(1.0, base_r + jitter))
                g = max(0.0, min(1.0, base_g + jitter))
                b = max(0.0, min(1.0, base_b + jitter * 0.9))

            # 叠加底部水痕压暗
            r *= (1.0 - damp_local * 1.08)
            g *= (1.0 - damp_local * 1.00)
            b *= (1.0 - damp_local * 0.92)

            idx = (py * w + px) * 4
            pixels[idx] = r
            pixels[idx + 1] = g
            pixels[idx + 2] = b
            pixels[idx + 3] = 1.0

    img.pixels.foreach_set(pixels)
    img.update()
    # 先落盘为标准 PNG 再 pack 进 .blend 与 GLB，确保 Blender 5.x glTF 导出器稳定编码纹理
    tile_png = out / 'gz-bone-tile.png'
    img.filepath_raw = str(tile_png)
    img.file_format = 'PNG'
    img.save()
    img.pack()

    mat = bpy.data.materials.new('GzBoneTile')
    if mat.node_tree is None:
        mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    shader = nodes.get('Principled BSDF')
    uv_node = nodes.new('ShaderNodeUVMap')
    uv_node.uv_map = 'UVMap'
    tex_node = nodes.new('ShaderNodeTexImage')
    tex_node.image = img
    links.new(uv_node.outputs['UV'], tex_node.inputs['Vector'])
    links.new(tex_node.outputs['Color'], shader.inputs['Base Color'])
    shader.inputs['Roughness'].default_value = 0.64
    shader.inputs['Metallic'].default_value = 0.02
    return mat


wall_tile = make_gz_tile_material()
concrete_base = material('Concrete curb', '74787A', metallic=0.0, roughness=0.88)
frame_dark = material('Charcoal aluminium', '2E3436', metallic=0.58, roughness=0.42)
shutter_alu = material('Aluminium shutter', 'A0A8AE', metallic=0.70, roughness=0.36)
shutter_trim = material('Shutter bottom bar', '5E666C', metallic=0.65, roughness=0.42)
awning_green = material('Awning deep green', '235A4C', metallic=0.0, roughness=0.88)
awning_cream = material('Awning cream', 'E5DEC9', metallic=0.0, roughness=0.88)
sign_red = material('Signbox vermilion', '9E3125', metallic=0.08, roughness=0.45)
sign_face_mat = material('Signbox blank face', 'B53B2C', metallic=0.04, roughness=0.42)
kitchen_wall = material('Kitchen warm tile', 'E6D7BE', metallic=0.0, roughness=0.70)
kitchen_floor = material('Kitchen grey tile', '7E8282', metallic=0.0, roughness=0.74)
kitchen_steel = material('Counter stainless', 'B2BBC2', metallic=0.84, roughness=0.28)
kitchen_light = material('Kitchen warm tube', 'FFE4A8', metallic=0.0, roughness=0.20, glow=3.2)
glass_shield = material('Counter glass', 'B8D4DC', metallic=0.05, roughness=0.08)
glass_shield.node_tree.nodes.get('Principled BSDF').inputs['Alpha'].default_value = 0.30
pvc_pipe = material('PVC drain pipe', '525A5E', metallic=0.05, roughness=0.60)
meter_box = material('Utility box', 'B8BCB6', metallic=0.25, roughness=0.55)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = 0.08
        bpy.context.view_layer.update()
    return ob


def make_mesh(name, verts, faces, mat, parent, pos=(0, 0, 0), smooth=False, box_uv_scale=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    # 必须先 update 计算真实面法线，再按世界朝向投影砖墙 UV，避免法线全零导致 UV 失效
    data.update()
    if box_uv_scale is not None:
        uv_layer = data.uv_layers.new(name='UVMap')
        sx, sz = box_uv_scale
        for poly in data.polygons:
            n = poly.normal
            for li in poly.loop_indices:
                v = data.vertices[data.loops[li].vertex_index].co
                if abs(n.y) >= abs(n.x):
                    u = (v.x + pos[0]) / sx + 0.5
                else:
                    u = (v.y + pos[1]) / sx
                vv = max(0.0, min(1.0, (v.z + pos[2]) / sz))
                uv_layer.data[li].uv = (u, vv)
        data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0.0, parent=None, steps=2, tilt_x=0.0, box_uv_scale=None):
    a, b, c = (d * 0.5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = make_mesh(name, verts, faces, mat, parent, center, box_uv_scale=box_uv_scale)
    if radius > 0:
        bevel = ob.modifiers.new('Bevel', 'BEVEL')
        bevel.width = min(radius, a * 0.9, b * 0.9, c * 0.9)
        bevel.segments = steps
        bevel.harden_normals = True
    ob.rotation_euler.x = tilt_x
    return ob


def cylinder(name, p0, p1, r0, r1, mat, parent, segs=10):
    a, b = Vector(p0), Vector(p1)
    rot = (b - a).to_track_quat('Z', 'Y')
    ring0 = [a + rot @ Vector((r0 * cos(tau * i / segs), r0 * sin(tau * i / segs), 0)) for i in range(segs)]
    ring1 = [b + rot @ Vector((r1 * cos(tau * i / segs), r1 * sin(tau * i / segs), 0)) for i in range(segs)]
    verts = ring0 + ring1
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
    faces.append(tuple(reversed(range(segs))))
    faces.append(tuple(range(segs, segs * 2)))
    ob = make_mesh(name, verts, faces, mat, parent, smooth=True)
    for idx in (-1, -2):
        ob.data.polygons[idx].use_smooth = False
    return ob


# 核心尺寸（米）：宽 4.00 × 高 3.80 × 进深 1.20，临街前沿 Y = 0（正面朝 -Y），向 +Y 退入 1.20m
W, H, D = 4.00, 3.80, 1.20
DOOR_W = 2.64
DOOR_H = 2.66
DOOR_CX = -0.18  # 门洞略偏左，右侧留出整洁砖墙面放置双层不锈钢取餐架

root = link('ShopFront')

# 1. 挂点：RackAnchor（门口右侧地面，匹配 1.20×0.45m 取餐架，不挡门洞、不超开间宽度）
link('RackAnchor', pos=(1.22, -0.26, 0.0), parent=root)

# 2. 地面水泥门槛与踢脚底座（精确落地 Z = 0，门槛与室内地面齐平无缝）
box('BaseCurb_L', (-1.75, D * 0.5, 0.06), (0.50, D, 0.12), concrete_base, radius=0.008, parent=root, steps=1)
box('BaseCurb_R', (1.57, D * 0.5, 0.06), (0.86, D, 0.12), concrete_base, radius=0.008, parent=root, steps=1)
box('ThresholdStep', (DOOR_CX, 0.04, 0.025), (DOOR_W + 0.04, 0.18, 0.05), concrete_base, radius=0.004, parent=root, steps=1)

# 3. 骨白小方砖主外墙体（左侧柱、右侧宽柱、上部楣墙、顶檐与两侧封板）
tile_uv = (2.4, 3.8)
door_left = DOOR_CX - DOOR_W * 0.5   # -1.50
door_right = DOOR_CX + DOOR_W * 0.5  # +1.14
left_w = door_left - (-W * 0.5)      # 0.50
right_w = (W * 0.5) - door_right     # 0.86

box('WallPillar_L', (-W * 0.5 + left_w * 0.5, D * 0.5, (0.12 + DOOR_H) * 0.5),
    (left_w, D, DOOR_H - 0.12), wall_tile, radius=0.006, parent=root, steps=1, box_uv_scale=tile_uv)
box('WallPillar_R', (door_right + right_w * 0.5, D * 0.5, (0.12 + DOOR_H) * 0.5),
    (right_w, D, DOOR_H - 0.12), wall_tile, radius=0.006, parent=root, steps=1, box_uv_scale=tile_uv)
box('WallHeader', (0.0, D * 0.5, (DOOR_H + H - 0.08) * 0.5),
    (W, D, H - DOOR_H - 0.08), wall_tile, radius=0.006, parent=root, steps=1, box_uv_scale=tile_uv)
# 顶部浅灰水泥压顶檐口（落到总高 3.80m）
box('RoofCoping', (0.0, D * 0.5 - 0.03, H - 0.04), (W + 0.06, D + 0.06, 0.08), concrete_base, radius=0.008, parent=root, steps=1)

# 4. 浅景暖色厨房内部（门洞向内凹进 1.12m，与门槛紧密衔接零黑缝）
box('KitchenFloor', (DOOR_CX, D * 0.5 + 0.02, 0.024), (DOOR_W + 0.02, D - 0.04, 0.048), kitchen_floor, parent=root)
box('KitchenBackWall', (DOOR_CX, D - 0.04, DOOR_H * 0.5), (DOOR_W + 0.04, 0.08, DOOR_H), kitchen_wall, parent=root)
box('KitchenCeiling', (DOOR_CX, D * 0.5 + 0.04, DOOR_H - 0.04), (DOOR_W + 0.04, D - 0.08, 0.08), kitchen_wall, parent=root)
# 暖色出餐台与不锈钢台面（靠门洞右侧半开放取餐口，左侧留出入人行通道）
counter_w = 1.68
counter_cx = door_right - counter_w * 0.5 - 0.04
box('CounterBase', (counter_cx, 0.44, 0.43), (counter_w, 0.56, 0.80), kitchen_wall, radius=0.005, parent=root, steps=1)
box('CounterTop', (counter_cx, 0.42, 0.85), (counter_w + 0.04, 0.62, 0.045), kitchen_steel, radius=0.005, parent=root, steps=2)
# 浅景防飞沫玻璃矮挡板 + 内部置物隔板 + 暖色厨房灯管
box('CounterGlass', (counter_cx, 0.16, 1.07), (counter_w - 0.08, 0.014, 0.40), glass_shield, parent=root)
for gx in (counter_cx - counter_w * 0.44, counter_cx + counter_w * 0.44):
    cylinder(f'GlassPost_{gx}', (gx, 0.16, 0.87), (gx, 0.16, 1.28), 0.012, 0.012, kitchen_steel, root, segs=8)
box('KitchenShelf', (DOOR_CX + 0.15, D - 0.22, 1.56), (1.85, 0.28, 0.03), kitchen_steel, radius=0.003, parent=root, steps=1)
box('KitchenLightBar', (DOOR_CX, 0.62, 2.38), (1.55, 0.07, 0.045), kitchen_light, radius=0.004, parent=root, steps=1)

# 5. 炭灰铝合金门框（保留真实门框厚度）+ 半开横向凹槽铝卷帘门
frame_t = 0.075
frame_d = 0.14
box('DoorFrame_L', (door_left + frame_t * 0.5, frame_d * 0.5, DOOR_H * 0.5),
    (frame_t, frame_d, DOOR_H), frame_dark, radius=0.004, parent=root, steps=1)
box('DoorFrame_R', (door_right - frame_t * 0.5, frame_d * 0.5, DOOR_H * 0.5),
    (frame_t, frame_d, DOOR_H), frame_dark, radius=0.004, parent=root, steps=1)
box('DoorFrame_Top', (DOOR_CX, frame_d * 0.5, DOOR_H - frame_t * 0.5),
    (DOOR_W, frame_d, frame_t), frame_dark, radius=0.004, parent=root, steps=1)
# 卷帘罩壳（安装在门洞顶部）
box('ShutterHood', (DOOR_CX, 0.10, DOOR_H - 0.13), (DOOR_W - 0.02, 0.24, 0.24), frame_dark, radius=0.008, parent=root, steps=2)

# 半开铝合金卷帘门：从 Z=2.50 垂降至 Z=1.96，共 9 条带横向凹凸槽纹的卷帘片 + 底部锁条
slat_count = 9
slat_h = 0.056
slat_top_z = DOOR_H - 0.24
for i in range(slat_count):
    sz = slat_top_z - (i + 0.5) * slat_h
    box(f'ShutterSlat_{i}', (DOOR_CX, 0.07, sz), (DOOR_W - frame_t * 2 + 0.02, 0.026, slat_h - 0.005),
        shutter_alu, radius=0.004, parent=root, steps=1)
bottom_bar_z = slat_top_z - slat_count * slat_h - 0.022
box('ShutterBottomBar', (DOOR_CX, 0.07, bottom_bar_z), (DOOR_W - frame_t * 2 + 0.02, 0.042, 0.046),
    shutter_trim, radius=0.005, parent=root, steps=1)
# 底部小不锈钢拉手
for hx in (DOOR_CX - 0.55, DOOR_CX + 0.55):
    box(f'ShutterHandle_{hx}', (hx, 0.042, bottom_bar_z), (0.12, 0.022, 0.018), kitchen_steel, radius=0.003, parent=root, steps=1)

# 6. 标志性墨绿与米白相间条纹布艺斜拉雨棚（宽 3.84m，前挑出 0.92m，高 Z=2.78→2.44m）
awning_w = 3.84
stripes = 12
stripe_w = awning_w / stripes
y_back, z_back = -0.02, 2.78
y_front, z_front = -0.94, 2.44
slope_len = Vector((0, y_front - y_back, z_front - z_back)).length
# 右手系绕 +X 旋转正角度，使面向 -Y 的前沿自然斜向下垂防雨
tilt_ang = 0.354

# 墙面固定轴管与前端滚轴管
cylinder('AwningBackTube', (-awning_w * 0.5, y_back, z_back), (awning_w * 0.5, y_back, z_back), 0.024, 0.024, frame_dark, root, segs=10)
cylinder('AwningFrontBar', (-awning_w * 0.5, y_front, z_front), (awning_w * 0.5, y_front, z_front), 0.022, 0.022, frame_dark, root, segs=10)

# 交替墨绿/米白布条 + 前沿经典波浪垂帘（低面数整洁实体厚度）
for i in range(stripes):
    sx = -awning_w * 0.5 + (i + 0.5) * stripe_w
    mat = awning_green if i % 2 == 0 else awning_cream
    # 斜顶布片（微带弧度厚度）
    box(
        f'AwningStripe_{i}',
        (sx, (y_back + y_front) * 0.5, (z_back + z_front) * 0.5 + 0.012),
        (stripe_w + 0.002, slope_len, 0.018),
        mat,
        radius=0.003,
        parent=root,
        steps=1,
        tilt_x=tilt_ang,
    )
    # 前垂波浪檐布（偶奇微错落高差，营造传统扇贝裙边韵律）
    valance_h = 0.19 if i % 2 == 0 else 0.165
    box(
        f'AwningValance_{i}',
        (sx, y_front - 0.006, z_front - valance_h * 0.5),
        (stripe_w - 0.006, 0.012, valance_h),
        mat,
        radius=0.004,
        parent=root,
        steps=1,
    )

# 两侧炭灰铝合金折叠伸缩支撑臂
for side in (-1, 1):
    ax = side * (awning_w * 0.5 - 0.22)
    elbow = (ax - side * 0.12, -0.46, 2.48)
    cylinder(f'AwningArmBack_{side}', (ax, -0.02, 2.54), elbow, 0.018, 0.016, frame_dark, root, segs=8)
    cylinder(f'AwningArmFront_{side}', elbow, (ax, y_front + 0.04, z_front + 0.01), 0.016, 0.015, frame_dark, root, segs=8)
    box(f'AwningWallBracket_{side}', (ax, -0.02, 2.66), (0.07, 0.06, 0.30), frame_dark, radius=0.005, parent=root, steps=1)

# 7. 旧朱红色无字空白灯箱（宽 3.76m × 高 0.72m × 厚 0.20m，位于雨棚上方 Z=2.94~3.66m）
sign_w, sign_h, sign_d = 3.76, 0.72, 0.20
sign_cz = 3.30
# 铁皮灯箱外框盒体
box('SignBoxBody', (0.0, -sign_d * 0.5, sign_cz), (sign_w, sign_d, sign_h), sign_red, radius=0.010, parent=root, steps=2)
# 四周深炭灰金属压条框（区分灯箱结构层次）
frame_bar = 0.036
box('SignTrimTop', (0.0, -sign_d - 0.006, sign_cz + sign_h * 0.5 - frame_bar * 0.5), (sign_w + 0.01, 0.024, frame_bar), frame_dark, radius=0.004, parent=root, steps=1)
box('SignTrimBot', (0.0, -sign_d - 0.006, sign_cz - sign_h * 0.5 + frame_bar * 0.5), (sign_w + 0.01, 0.024, frame_bar), frame_dark, radius=0.004, parent=root, steps=1)
for sx in (-1, 1):
    box(f'SignTrimSide_{sx}', (sx * (sign_w * 0.5 - frame_bar * 0.5), -sign_d - 0.006, sign_cz), (frame_bar, 0.024, sign_h), frame_dark, radius=0.004, parent=root, steps=1)

# 灯箱上方三盏克制外伸小射灯臂（极具广州老街灯箱辨识度）
for lx in (-1.22, 0.0, 1.22):
    cylinder(f'SignLampArm_{lx}', (lx, -0.04, 3.68), (lx, -0.46, 3.72), 0.010, 0.009, frame_dark, root, segs=8)
    box(f'SignLampHead_{lx}', (lx, -0.48, 3.69), (0.14, 0.08, 0.055), frame_dark, radius=0.006, parent=root, steps=1, tilt_x=-0.45)

# Sign 空挂点 + 独立标准 [0,1]×[0,1] UV 空白灯箱正面 SignFace（供运行时 Canvas 动态换“小满面馆”/“糖水铺”字样）
sign_pos = (0.0, -sign_d - 0.008, sign_cz)
sign_empty = link('Sign', pos=sign_pos, parent=root)
sfw, sfh = sign_w - frame_bar * 2.1, sign_h - frame_bar * 2.1
sf_verts = [
    (-sfw * 0.5, 0.0, -sfh * 0.5),
    (sfw * 0.5, 0.0, -sfh * 0.5),
    (sfw * 0.5, 0.0, sfh * 0.5),
    (-sfw * 0.5, 0.0, sfh * 0.5),
]
sf_data = bpy.data.meshes.new('SignFace')
sf_data.from_pydata(sf_verts, [], [(0, 1, 2, 3)])
sf_data.materials.append(sign_face_mat)
uv_layer = sf_data.uv_layers.new(name='UVMap')
for li, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
    uv_layer.data[li].uv = uv
sf_data.update()
link('SignFace', sf_data, pos=sign_pos, parent=sign_empty)

# 8. 克制的广州街坊墙面生活细节：左侧沿墙 PVC 落水管 + 小型电表箱
cylinder('DrainPipe', (-1.86, -0.055, 0.0), (-1.86, -0.055, 3.72), 0.042, 0.042, pvc_pipe, root, segs=10)
for cz in (0.65, 1.85, 3.05):
    box(f'PipeClamp_{cz}', (-1.86, -0.04, cz), (0.105, 0.09, 0.025), frame_dark, radius=0.003, parent=root, steps=1)
box('MeterBox', (-1.68, -0.055, 1.62), (0.24, 0.11, 0.32), meter_box, radius=0.006, parent=root, steps=1)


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
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (0.60, 0.63, 0.66, 1.0)
    bg.inputs['Strength'].default_value = 0.78
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'

    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'C6C9CD', 0.0, 0.88))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True

    for name, pos, energy, size, color in [
        ('SunKey', (4.8, -6.2, 6.8), 960, 4.5, (1.0, 0.97, 0.92)),
        ('SkyFill', (-5.0, -5.0, 4.5), 420, 5.0, (0.92, 0.96, 1.0)),
        ('Rim', (-3.2, 4.8, 5.2), 340, 4.0, (0.94, 0.97, 1.0)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, 0.2, 1.8)) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    camera = add('Camera', bpy.data.cameras.new('Camera'))
    # 约 5~6 米骑手停靠斜视角，清晰验收骨白砖、雨棚、卷帘、暖色取餐窗与旧红灯箱
    frame(camera, (3.1, -6.2, 0.55), (0.0, 0.15, 1.82), lens=45)
    scene.camera = camera
    return camera


parts = list(scene.objects)
studio()
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'shop-front.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 将门面主体合批为 ShopFront_Mesh（优先以带砖墙 UVMap 的墙体为 active，避免 join 丢失 UV），
# 同时保留独立 Sign 挂点及其 SignFace 子网格与 RackAnchor 挂点
body_meshes = [ob for ob in root.children if ob.type == 'MESH']
body_meshes.sort(key=lambda ob: 0 if ob.name.startswith('Wall') else 1)
select(body_meshes)
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
for ob in body_meshes:
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
select(body_meshes)
bpy.context.view_layer.update()
bpy.ops.object.join()
bpy.context.object.name = 'ShopFront_Mesh'

glb = out / 'shop-front.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format='GLB',
    use_selection=True,
    export_yup=True,
    export_animations=False,
    export_apply=True,
)

# 重新导入 GLB 统计并渲染三视图（停靠斜视、正侧检查进深雨棚、近景取餐窗特写）
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()

objects = list(scene.objects)
meshes = [ob for ob in objects if ob.type == 'MESH']
points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]
report = {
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
print('ShopFront output:', out, flush=True)

camera = studio()
scene.render.filepath = str(out / 'front.png')
bpy.ops.render.render(write_still=True)

frame(camera, (6.5, 0.0, 0.25), (0.0, 0.12, 1.90), width=5.2)
scene.render.filepath = str(out / 'side.png')
bpy.ops.render.render(write_still=True)

frame(camera, (-1.8, -4.6, 0.15), (-0.05, 0.20, 1.48), lens=50)
scene.render.filepath = str(out / 'closeup.png')
bpy.ops.render.render(write_still=True)

# 额外做一张“一店一架两袋”合体比例验证图（仅渲染预览，不影响独立 shop-front.glb 文件）
art_root = Path(__file__).resolve().parents[2] / '.data/art'
rack_versions = sorted((art_root / 'gz-pickup-rack').glob('v*/pickup-rack.glb'))
bag_versions = sorted((art_root / 'gz-soup-bag').glob('v*/soup-bag.glb'))
if rack_versions and bag_versions and 'RackAnchor' in scene.objects:
    rack_anchor = scene.objects['RackAnchor']
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(rack_versions[-1]))
    rack_imported = [ob for ob in scene.objects if ob not in before]
    rack_roots = [ob for ob in rack_imported if ob.parent is None]
    for rr in rack_roots:
        rr.location = rack_anchor.matrix_world.translation
    bpy.context.view_layer.update()

    for slot_name in ('BagLeft', 'BagRight'):
        if slot_name in scene.objects:
            slot_empty = scene.objects[slot_name]
            b_before = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(bag_versions[-1]))
            bag_roots = [ob for ob in scene.objects if ob not in b_before and ob.parent is None]
            for br in bag_roots:
                br.location = slot_empty.matrix_world.translation
    bpy.context.view_layer.update()
    frame(camera, (3.2, -6.6, 0.55), (0.15, 0.0, 1.82), lens=45)
    scene.render.filepath = str(out / 'combo-scene.png')
    bpy.ops.render.render(write_still=True)
