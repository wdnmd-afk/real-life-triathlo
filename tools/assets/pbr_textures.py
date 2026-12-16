'''使用 numpy 在 Blender 内程序化生成并打包半写实广州建筑 PBR 贴图（零外部文件依赖）。'''

import bpy
import numpy as np


def _value_noise(h, w, gh, gw, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((gh + 1, gw + 1), dtype=np.float32)
    grid[-1, :] = grid[0, :]
    grid[:, -1] = grid[:, 0]
    y = np.linspace(0, gh, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0, gw, w, endpoint=False, dtype=np.float32)
    yi = np.floor(y).astype(np.int32)
    xi = np.floor(x).astype(np.int32)
    yf = y - yi
    xf = x - xi
    # 平滑插值避免块状噪声
    ys = yf * yf * (3.0 - 2.0 * yf)
    xs = xf * xf * (3.0 - 2.0 * xf)
    v00 = grid[yi[:, None], xi[None, :]]
    v10 = grid[yi[:, None], (xi + 1)[None, :]]
    v01 = grid[(yi + 1)[:, None], xi[None, :]]
    v11 = grid[(yi + 1)[:, None], (xi + 1)[None, :]]
    top = v00 * (1.0 - xs[None, :]) + v10 * xs[None, :]
    bot = v01 * (1.0 - xs[None, :]) + v11 * xs[None, :]
    return top * (1.0 - ys[:, None]) + bot * ys[:, None]


def _fbm(h, w, seed, octaves=((4, 0.5), (10, 0.3), (24, 0.2))):
    acc = np.zeros((h, w), dtype=np.float32)
    for idx, (g, amp) in enumerate(octaves):
        acc += _value_noise(h, w, g, g, seed + idx * 97) * amp
    return np.clip(acc, 0.0, 1.0)


def _pack_image(name, rgb_or_rgba, colorspace='sRGB'):
    h, w, c = rgb_or_rgba.shape
    if c == 3:
        rgba = np.ones((h, w, 4), dtype=np.float32)
        rgba[:, :, :3] = rgb_or_rgba
    else:
        rgba = rgb_or_rgba.astype(np.float32)
    # Blender 图像像素按自底向上存储，这里翻转 Y 使 v=1 对应贴图顶部（雨水从顶部向下流）
    flipped = np.flipud(np.clip(rgba, 0.0, 1.0))
    img = bpy.data.images.new(name, width=w, height=h, alpha=(c == 4), float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(flipped.ravel())
    img.pack()
    return img


def _height_to_normal_rgb(height, strength=2.4):
    '''由高度场计算标准 glTF 切线空间法线贴图（确保导出 GLB 后在 Three.js 与 Cycles 中法线完全正确）。'''
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    nx, ny, nz = -dx, dy, np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([
        nx * inv_len * 0.5 + 0.5,
        ny * inv_len * 0.5 + 0.5,
        nz * inv_len * 0.5 + 0.5,
    ], axis=2).astype(np.float32)


def make_pbr_material(name, color_img, rough_img=None, normal_img=None, emit_img=None,
                      metallic=0.0, roughness=0.65, normal_strength=0.65, emit_strength=0.0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = nodes.get('Principled BSDF')
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness

    tex_c = nodes.new('ShaderNodeTexImage')
    tex_c.image = color_img
    links.new(tex_c.outputs['Color'], bsdf.inputs['Base Color'])

    if rough_img is not None:
        tex_r = nodes.new('ShaderNodeTexImage')
        tex_r.image = rough_img
        links.new(tex_r.outputs['Color'], bsdf.inputs['Roughness'])

    if normal_img is not None:
        tex_n = nodes.new('ShaderNodeTexImage')
        tex_n.image = normal_img
        nmap = nodes.new('ShaderNodeNormalMap')
        nmap.inputs['Strength'].default_value = normal_strength
        links.new(tex_n.outputs['Color'], nmap.inputs['Color'])
        links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

    if emit_img is not None and emit_strength > 0:
        tex_e = nodes.new('ShaderNodeTexImage')
        tex_e.image = emit_img
        links.new(tex_e.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = emit_strength

    return mat


def create_village_tile_material(name, base_rgb=(0.86, 0.83, 0.77), grout_rgb=(0.43, 0.40, 0.35),
                                 streak_strength=0.40, tiles_per_uv=20, seed=11):
    '''生成广州城中村经典骨白/米灰小方瓷砖（含切线空间法线砖缝、单片色差与岭南雨水流痕旧化）。'''
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    ty = (yy * tiles_per_uv).astype(np.int32)
    tx = (xx * tiles_per_uv).astype(np.int32)
    fy = (yy * tiles_per_uv) - ty
    fx = (xx * tiles_per_uv) - tx

    # 砖缝掩码：约 9% 宽度为凹陷水泥灰缝
    grout_w = 0.088
    is_grout = (fx < grout_w) | (fy < grout_w)

    # 每块小瓷砖独立轻微色差（真实批号与旧化差异）
    rng = np.random.default_rng(seed)
    tile_var = rng.uniform(-0.044, 0.038, (tiles_per_uv, tiles_per_uv)).astype(np.float32)
    tile_tint = tile_var[ty % tiles_per_uv, tx % tiles_per_uv]

    # 大尺度岭南潮湿污渍 + 自上而下暖褐垂直雨水流痕
    mottle = _fbm(size, size, seed + 17)
    streak_x = _value_noise(size, size, 3, 28, seed + 43)
    streak_x2 = _value_noise(size, size, 6, 56, seed + 71)
    streaks = np.clip((streak_x * 0.65 + streak_x2 * 0.35 - 0.30) * 1.95, 0.0, 1.0)
    vert_grad = np.clip(1.15 - yy * 0.82, 0.25, 1.0)
    stain = np.clip((streaks * vert_grad * 0.75 + (mottle - 0.36) * 0.42) * streak_strength, 0.0, 0.56)

    col = np.zeros((size, size, 3), dtype=np.float32)
    stain_rgb = np.array([0.42, 0.34, 0.23], dtype=np.float32)
    for ch in range(3):
        c = base_rgb[ch] + tile_tint * (0.9 + ch * 0.08)
        c = np.where(is_grout, grout_rgb[ch] - mottle * 0.05, c)
        col[:, :, ch] = c * (1.0 - stain) + stain_rgb[ch] * stain

    # 粗糙度贴图：釉面砖 0.42~0.52，灰缝与雨水脏渍 0.84~0.94
    rough = np.where(is_grout, 0.90, 0.46 + mottle * 0.10)
    rough = np.clip(rough + stain * 0.52, 0.38, 0.96)
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)

    # 真实切线空间法线贴图（砖面平坦微起伏，砖缝立体凹陷）
    height = np.where(is_grout, 0.20, 0.82 + tile_tint * 0.4 - mottle * 0.06).astype(np.float32)
    normal_rgb = _height_to_normal_rgb(height, strength=2.6)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    r_img = _pack_image(f'{name}_Rough', rough_rgb, 'Non-Color')
    n_img = _pack_image(f'{name}_Normal', normal_rgb, 'Non-Color')
    return make_pbr_material(name, c_img, r_img, n_img, metallic=0.02, normal_strength=0.65)


def create_concrete_material(name, base_rgb=(0.58, 0.56, 0.51), seed=31):
    '''风化水泥基座、雨棚与楼顶混凝土材质（带底部潮痕、雨水斑驳与标准切线法线）。'''
    size = 512
    yy, _ = np.mgrid[0:size, 0:size].astype(np.float32) / size
    fbm = _fbm(size, size, seed, octaves=((4, 0.45), (12, 0.30), (36, 0.25)))
    streaks = _value_noise(size, size, 4, 30, seed + 13)
    damp = np.clip((yy - 0.55) * 0.95, 0.0, 0.34)
    drip = np.clip((1.0 - yy * 1.4) * streaks * 0.30, 0.0, 0.30)
    dark = np.clip(damp + drip + (0.5 - fbm) * 0.24, -0.08, 0.48)

    col = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        col[:, :, ch] = base_rgb[ch] * (1.0 - dark)
    rough = np.clip(0.84 + (fbm - 0.5) * 0.14, 0.72, 0.96)
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)
    normal_rgb = _height_to_normal_rgb(fbm, strength=1.8)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    r_img = _pack_image(f'{name}_Rough', rough_rgb, 'Non-Color')
    n_img = _pack_image(f'{name}_Normal', normal_rgb, 'Non-Color')
    return make_pbr_material(name, c_img, r_img, n_img, metallic=0.0, normal_strength=0.45)


def create_weathered_sign_material(name, seed=53):
    '''无字旧朱红招牌灯箱（边缘风化暗框 + 表面褪色斑驳）。'''
    h, w = 256, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    fbm = _fbm(h, w, seed)
    edge = np.maximum(np.abs(nx - 0.5) * 2.0, np.abs(ny - 0.5) * 2.0)
    vignette = np.clip((edge - 0.76) * 1.8, 0.0, 0.42)
    fade = (fbm - 0.45) * 0.22
    base = np.array([0.66, 0.28, 0.24], dtype=np.float32)
    col = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        col[:, :, ch] = base[ch] * (1.0 - vignette) + fade * 0.5
    # 顶部细雨水深痕
    top_drip = np.clip((0.18 - ny) * 3.0, 0.0, 0.35) * fbm
    col *= (1.0 - top_drip[:, :, None])
    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    return make_pbr_material(name, c_img, metallic=0.05, roughness=0.58)


def create_striped_awning_material(name, stripes=11, seed=67):
    '''墨绿与米白相间的做旧帆布条纹斜雨棚。'''
    h, w = 256, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    band = (np.floor(nx * stripes).astype(np.int32) % 2) == 0
    fbm = _fbm(h, w, seed)
    weave = np.sin(xx * 1.6) * 0.015 + np.sin(yy * 1.6) * 0.015

    green = np.array([0.23, 0.45, 0.41], dtype=np.float32)
    cream = np.array([0.84, 0.80, 0.71], dtype=np.float32)
    dirt_col = np.array([0.36, 0.31, 0.24], dtype=np.float32)
    dirt = np.clip((fbm - 0.30) * 0.42 + ny * 0.22, 0.0, 0.46)

    col = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        base = np.where(band, green[ch], cream[ch]) + weave
        col[:, :, ch] = base * (1.0 - dirt) + dirt_col[ch] * dirt

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    return make_pbr_material(name, c_img, metallic=0.0, roughness=0.86)


def create_shop_interior_material(name, seed=83):
    '''首层暖光街坊铺面货架橱窗贴图（兼具白天清晰度与晚班暖灯发光）。'''
    h, w = 256, 512
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w

    # 暖黄室内灯光背景渐变
    col = np.zeros((h, w, 3), dtype=np.float32)
    glow = np.clip(1.0 - np.abs(ny - 0.35) * 0.9, 0.35, 1.0)
    col[:, :, 0] = 0.72 * glow + 0.16
    col[:, :, 1] = 0.54 * glow + 0.10
    col[:, :, 2] = 0.30 * glow + 0.04

    # 4 层木质货架横板 + 货架上错落彩色瓶罐/商品盒剪影
    shelf_ys = (0.24, 0.46, 0.68, 0.88)
    palette = [
        (0.76, 0.28, 0.22), (0.85, 0.64, 0.24), (0.25, 0.52, 0.42),
        (0.86, 0.80, 0.68), (0.30, 0.46, 0.64), (0.78, 0.44, 0.22),
    ]
    for sy in shelf_ys:
        y0 = int((sy - 0.025) * h)
        y1 = int((sy + 0.025) * h)
        col[max(0, y0):min(h, y1), :, :] = (0.26, 0.18, 0.12)
        # 在每层货架上放 14~18 个大小不一的货品块
        x_cur = 12
        while x_cur < w - 18:
            iw = int(rng.integers(14, 30))
            ih = int(rng.integers(18, 38))
            y_top = max(0, y0 - ih)
            pc = palette[int(rng.integers(0, len(palette)))]
            col[y_top:y0, x_cur:min(w - 8, x_cur + iw), :] = pc
            x_cur += iw + int(rng.integers(4, 12))

    # 顶部阴影与玻璃微反射条纹
    shade = np.clip(ny * 3.5, 0.28, 1.0)
    col *= shade[:, :, None]
    glass_sheen = np.clip(np.sin((nx * 3.0 + ny * 1.4) * np.pi) * 0.08, 0.0, 0.08)
    col = np.clip(col + glass_sheen[:, :, None], 0.0, 1.0)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    return make_pbr_material(name, c_img, emit_img=c_img, metallic=0.1, roughness=0.22, emit_strength=0.65)


def create_window_curtain_material(name, warm=False, seed=91):
    '''住宅内凹玻璃窗贴图（深色室内纵深 + 两侧柔和半透布帘 + 玻璃反射感）。'''
    h, w = 256, 256
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    fbm = _fbm(h, w, seed)

    # 室内暗底色
    base = np.array([0.48, 0.38, 0.25] if warm else [0.10, 0.14, 0.16], dtype=np.float32)
    curtain = np.array([0.74, 0.64, 0.48] if warm else [0.36, 0.34, 0.29], dtype=np.float32)
    folds = 0.5 + 0.5 * np.sin(nx * 42.0 + fbm * 2.0)
    # 两侧垂挂窗帘（中间留出室内深影）
    curtain_mask = np.clip((np.abs(nx - 0.5) - 0.18) * 3.2, 0.0, 0.85) * (0.82 + 0.18 * folds)

    col = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        col[:, :, ch] = base[ch] * (1.0 - curtain_mask) + curtain[ch] * curtain_mask
    # 顶部天花阴影与斜向玻璃高光
    col *= np.clip(0.55 + ny * 0.65, 0.45, 1.0)[:, :, None]
    refl = np.clip(1.0 - np.abs(nx + ny * 0.6 - 0.85) * 4.5, 0.0, 0.14)
    col = np.clip(col + refl[:, :, None], 0.0, 1.0)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    emit_img = c_img if warm else None
    return make_pbr_material(name, c_img, emit_img=emit_img, metallic=0.28, roughness=0.16,
                             emit_strength=0.38 if warm else 0.0)


def create_ac_front_material(name, seed=107):
    '''空调外机正面贴图（左侧深色圆扇网罩 + 右侧横百叶 + 轻微户外积灰）。'''
    h, w = 256, 384
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    fbm = _fbm(h, w, seed)

    col = np.ones((h, w, 3), dtype=np.float32) * np.array([0.84, 0.82, 0.77], dtype=np.float32)
    col *= (0.94 + fbm[:, :, None] * 0.08 - (1.0 - ny)[:, :, None] * 0.08)

    # 左侧圆形出风口风扇网罩
    dx = (nx - 0.34) * (w / h)
    dy = ny - 0.50
    r = np.sqrt(dx * dx + dy * dy)
    in_fan = r < 0.38
    rings = np.abs(np.sin(r * 52.0)) > 0.72
    spokes = (np.abs(dx) < 0.025) | (np.abs(dy) < 0.025)
    hub = r < 0.08
    fan_dark = np.array([0.14, 0.15, 0.16], dtype=np.float32)
    fan_grill = np.array([0.52, 0.52, 0.50], dtype=np.float32)
    for ch in range(3):
        f_val = np.where(rings | spokes | hub, fan_grill[ch], fan_dark[ch])
        col[:, :, ch] = np.where(in_fan, f_val, col[:, :, ch])

    # 右侧检修盖板缝隙与微细横条
    panel_border = (np.abs(nx - 0.76) < 0.008) & (ny > 0.12) & (ny < 0.88)
    col[panel_border] *= 0.65
    # 边缘外框微暗
    border = (nx < 0.03) | (nx > 0.97) | (ny < 0.04) | (ny > 0.96)
    col[border] *= 0.80

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    return make_pbr_material(name, c_img, metallic=0.08, roughness=0.52)


def create_lingnan_plaster_material(name, base_rgb=(0.79, 0.65, 0.43), seed=121):
    '''老西关岭南骑楼做旧暖赭色批荡抹灰墙面（带潮湿斑驳、雨水流痕与细腻抹灰法线）。'''
    size = 512
    yy, _ = np.mgrid[0:size, 0:size].astype(np.float32) / size
    fbm = _fbm(size, size, seed, octaves=((4, 0.48), (11, 0.30), (28, 0.22)))
    fine = _value_noise(size, size, 48, 48, seed + 19)
    streak = _value_noise(size, size, 3, 24, seed + 41)
    damp_bot = np.clip((yy - 0.62) * 1.15, 0.0, 0.42)
    drip_top = np.clip((1.05 - yy * 1.35) * np.clip(streak - 0.28, 0.0, 1.0) * 1.15, 0.0, 0.42)
    age = np.clip(damp_bot + drip_top + (0.48 - fbm) * 0.34, 0.0, 0.56)

    stain_rgb = np.array([0.36, 0.29, 0.20], dtype=np.float32)
    col = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        c = base_rgb[ch] + (fbm - 0.5) * 0.09 + (fine - 0.5) * 0.03
        col[:, :, ch] = c * (1.0 - age) + stain_rgb[ch] * age

    rough = np.clip(0.82 + (fbm - 0.5) * 0.14 + age * 0.12, 0.72, 0.96)
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)
    normal_rgb = _height_to_normal_rgb(fbm * 0.65 + fine * 0.35, strength=1.9)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    r_img = _pack_image(f'{name}_Rough', rough_rgb, 'Non-Color')
    n_img = _pack_image(f'{name}_Normal', normal_rgb, 'Non-Color')
    return make_pbr_material(name, c_img, r_img, n_img, metallic=0.0, normal_strength=0.45)


def create_stone_block_material(name, base_rgb=(0.74, 0.69, 0.60), rows=8, cols=4, seed=133, rough_base=0.72):
    '''石砌骑楼方柱 / 青灰石块柱础 / CBD 干挂花岗岩石材（带错缝砌块线与法线凹缝）。'''
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    ry = (yy * rows).astype(np.int32)
    # 奇数行水平错缝半块砖
    x_shift = (xx * cols + (ry % 2) * 0.5) % cols
    cx = x_shift.astype(np.int32)
    fy = (yy * rows) - ry
    fx = x_shift - cx

    seam = (fy < 0.045) | (fx < 0.035)
    rng = np.random.default_rng(seed)
    blk_var = rng.uniform(-0.045, 0.04, (rows, cols)).astype(np.float32)
    tint = blk_var[ry % rows, cx % cols]
    fbm = _fbm(size, size, seed + 17)
    fine = _value_noise(size, size, 64, 64, seed + 31)

    seam_col = np.array([base_rgb[0] * 0.54, base_rgb[1] * 0.53, base_rgb[2] * 0.50], dtype=np.float32)
    col = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        c = base_rgb[ch] + tint + (fbm - 0.5) * 0.08 + (fine - 0.5) * 0.035
        col[:, :, ch] = np.where(seam, seam_col[ch], c)

    rough = np.where(seam, 0.92, np.clip(rough_base + (fbm - 0.5) * 0.14, 0.42, 0.94))
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)
    height = np.where(seam, 0.22, 0.80 + (fine - 0.5) * 0.12 + tint * 0.5).astype(np.float32)
    normal_rgb = _height_to_normal_rgb(height, strength=2.4)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    r_img = _pack_image(f'{name}_Rough', rough_rgb, 'Non-Color')
    n_img = _pack_image(f'{name}_Normal', normal_rgb, 'Non-Color')
    return make_pbr_material(name, c_img, r_img, n_img, metallic=0.04, normal_strength=0.55)


def create_manchu_glass_material(name):
    '''经典广州满洲窗彩色菱格玻璃贴图（钴蓝、翠绿、琥珀金配深木格棂与微暖透光）。'''
    h, w = 256, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    # 菱形彩玻网格
    u = nx * 8.0 + ny * 3.0
    v = nx * 8.0 - ny * 3.0
    fu = u - np.floor(u)
    fv = v - np.floor(v)
    lead = (fu < 0.09) | (fu > 0.91) | (fv < 0.09) | (fv > 0.91)
    cell = (np.floor(u).astype(np.int32) + np.floor(v).astype(np.int32)) % 4

    colors = [
        np.array([0.16, 0.34, 0.62], dtype=np.float32),  # 钴蓝
        np.array([0.18, 0.52, 0.34], dtype=np.float32),  # 翠绿
        np.array([0.82, 0.60, 0.18], dtype=np.float32),  # 琥珀金
        np.array([0.22, 0.44, 0.56], dtype=np.float32),  # 湖蓝
    ]
    col = np.zeros((h, w, 3), dtype=np.float32)
    for idx, c in enumerate(colors):
        mask = cell == idx
        for ch in range(3):
            col[:, :, ch] = np.where(mask, c[ch], col[:, :, ch])
    # 中心亮、边缘略暗的彩玻质感
    sheen = 0.85 + 0.20 * np.sin(nx * np.pi) * np.sin(ny * np.pi)
    col *= sheen[:, :, None]
    wood = np.array([0.18, 0.12, 0.08], dtype=np.float32)
    for ch in range(3):
        col[:, :, ch] = np.where(lead, wood[ch], col[:, :, ch])

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    return make_pbr_material(name, c_img, emit_img=c_img, metallic=0.18, roughness=0.18, emit_strength=0.22)


def create_qilou_door_material(name, seed=151):
    '''骑楼首层深木多格暖光玻璃店门贴图（呈现老西关店铺内部温暖灯光与木棂剪影）。'''
    h, w = 512, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    fbm = _fbm(h, w, seed)

    # 底部实木裙板（底 24%）+ 上部多格暖光玻璃门
    kick = ny > 0.76
    gx = (nx * 4.0) % 1.0
    gy = (ny * 6.0) % 1.0
    mullion = (gx < 0.08) | (gx > 0.92) | (gy < 0.07) | (gy > 0.93)

    glow = np.clip(1.05 - np.abs(ny - 0.42) * 1.15, 0.35, 1.0)
    col = np.zeros((h, w, 3), dtype=np.float32)
    col[:, :, 0] = (0.76 * glow + 0.14) * (0.90 + fbm * 0.16)
    col[:, :, 1] = (0.52 * glow + 0.08) * (0.90 + fbm * 0.16)
    col[:, :, 2] = (0.22 * glow + 0.03) * (0.90 + fbm * 0.16)

    wood = np.array([0.24, 0.14, 0.09], dtype=np.float32)
    is_wood = kick | mullion
    for ch in range(3):
        col[:, :, ch] = np.where(is_wood, wood[ch] * (0.88 + fbm * 0.22), col[:, :, ch])

    emit = np.where(is_wood[:, :, None], 0.0, col)
    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    e_img = _pack_image(f'{name}_Emit', emit, 'sRGB')
    return make_pbr_material(name, c_img, emit_img=e_img, metallic=0.14, roughness=0.26, emit_strength=0.62)


def create_cbd_curtain_material(name, seed=173):
    '''珠江新城 CBD 高反射蓝灰玻璃幕墙（含室内楼层天花灯带、办公隔断纵深与柔和天空云影）。'''
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    fbm = _fbm(size, size, seed, octaves=((3, 0.55), (8, 0.30), (20, 0.15)))

    # 1 块 UV 贴图纵向对应 2 层办公楼（每层 3.4m -> uv_scale=6.8m），横向对应 4 个幕墙分格
    fl_y = (yy * 2.0) % 1.0
    bay_x = (xx * 4.0) % 1.0

    # 楼板暗带（每层顶部 20%）+ 天花暖白条灯（fl_y ∈ [0.22, 0.30]）+ 室内办公玻璃区
    is_spandrel = fl_y < 0.20
    is_ceil_light = (fl_y >= 0.22) & (fl_y <= 0.31) & (bay_x > 0.12) & (bay_x < 0.88)
    is_mullion = (bay_x < 0.035) | (bay_x > 0.965) | (fl_y < 0.03)

    # 蓝灰天空反射渐变 + 微弱云层起伏
    sky_r = 0.22 + (1.0 - yy) * 0.12 + fbm * 0.16
    sky_g = 0.35 + (1.0 - yy) * 0.16 + fbm * 0.18
    sky_b = 0.48 + (1.0 - yy) * 0.18 + fbm * 0.16

    col = np.stack([sky_r, sky_g, sky_b], axis=2)
    # 室内楼板处偏深炭蓝灰
    spandrel_col = np.array([0.14, 0.20, 0.26], dtype=np.float32)
    mullion_col = np.array([0.15, 0.17, 0.19], dtype=np.float32)
    light_col = np.array([0.82, 0.78, 0.68], dtype=np.float32)

    for ch in range(3):
        col[:, :, ch] = np.where(is_spandrel, spandrel_col[ch], col[:, :, ch])
        col[:, :, ch] = np.where(is_ceil_light, col[:, :, ch] * 0.45 + light_col[ch] * 0.55, col[:, :, ch])
        col[:, :, ch] = np.where(is_mullion, mullion_col[ch], col[:, :, ch])

    # 局部柔和室内自发光（仅天花灯带，让晚班自动呈现克制写字楼办公灯感）
    emit = np.where(is_ceil_light[:, :, None], np.array([0.95, 0.86, 0.68], dtype=np.float32), 0.0)
    rough = np.where(is_mullion, 0.42, np.where(is_spandrel, 0.26, 0.11))
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)

    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    r_img = _pack_image(f'{name}_Rough', rough_rgb, 'Non-Color')
    e_img = _pack_image(f'{name}_Emit', emit, 'sRGB')
    return make_pbr_material(name, c_img, r_img, emit_img=e_img, metallic=0.52, emit_strength=0.45)


def create_cbd_lobby_material(name, seed=181):
    '''CBD 挑高双层玻璃大堂暖光室内贴图（透过玻璃可见大堂暖金石材立柱与柔和顶灯）。'''
    h, w = 512, 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny, nx = yy / h, xx / w
    fbm = _fbm(h, w, seed)

    # 暖金通透大堂背景 + 竖向金属细框 + 顶部柔和灯槽
    mullion = ((nx * 8.0) % 1.0 < 0.05) | (np.abs(ny - 0.48) < 0.018)
    warmth = np.clip(1.10 - np.abs(ny - 0.58) * 0.85, 0.45, 1.0)
    col = np.zeros((h, w, 3), dtype=np.float32)
    col[:, :, 0] = (0.76 * warmth + 0.12) * (0.92 + fbm * 0.12)
    col[:, :, 1] = (0.58 * warmth + 0.09) * (0.92 + fbm * 0.12)
    col[:, :, 2] = (0.36 * warmth + 0.06) * (0.92 + fbm * 0.12)

    frame_col = np.array([0.20, 0.19, 0.18], dtype=np.float32)
    for ch in range(3):
        col[:, :, ch] = np.where(mullion, frame_col[ch], col[:, :, ch])

    emit = np.where(mullion[:, :, None], 0.0, col * 0.85)
    c_img = _pack_image(f'{name}_Color', col, 'sRGB')
    e_img = _pack_image(f'{name}_Emit', emit, 'sRGB')
    return make_pbr_material(name, c_img, emit_img=e_img, metallic=0.22, roughness=0.14, emit_strength=0.52)
