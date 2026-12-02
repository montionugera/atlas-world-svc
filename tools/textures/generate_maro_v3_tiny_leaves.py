"""Generate 1024x1024 2x2 asymmetric Genshin leaf-sprig RGBA atlases and 512x512 loam mulch."""

import math
import os
import random
from PIL import Image, ImageChops, ImageDraw, ImageFilter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(
    REPO_ROOT, "game-client", "assets", "models", "env", "maro-bell-v3", "textures"
)


def _almond_poly(
    cx: float,
    cy: float,
    length: float,
    width: float,
    angle: float,
    curl: float = 0.0,
    tip_power: float = 0.68,
) -> list[tuple[float, float]]:
    ca, sa = math.cos(angle), math.sin(angle)
    tx, ty = -sa, ca
    pts = []
    n = 8
    for i in range(n + 1):
        t = i / float(n)
        u = (t - 0.5) * length
        w = (math.sin(t * math.pi) ** tip_power) * (width * 0.5)
        bend = curl * ((t - 0.5) ** 2) * length
        pts.append((cx + ca * u + tx * (w + bend), cy + sa * u + ty * (w + bend)))
    for i in range(n - 1, 0, -1):
        t = i / float(n)
        u = (t - 0.5) * length
        w = -(math.sin(t * math.pi) ** tip_power) * (width * 0.5)
        bend = curl * ((t - 0.5) ** 2) * length
        pts.append((cx + ca * u + tx * (w + bend), cy + sa * u + ty * (w + bend)))
    return pts


def _sakura_petal_poly(
    cx: float, cy: float, length: float, width: float, angle: float
) -> list[tuple[float, float]]:
    ca, sa = math.cos(angle), math.sin(angle)
    tx, ty = -sa, ca
    profile = [
        (0.00, 0.00),
        (0.18, 0.24),
        (0.45, 0.44),
        (0.74, 0.50),
        (0.92, 0.38),
        (1.00, 0.16),
        (0.92, 0.00),
        (1.00, -0.16),
        (0.92, -0.38),
        (0.74, -0.50),
        (0.45, -0.44),
        (0.18, -0.24),
    ]
    pts = []
    for tu, tw in profile:
        u = (tu - 0.35) * length
        w = tw * width
        pts.append((cx + ca * u + tx * w, cy + sa * u + ty * w))
    return pts


def _needle_poly(
    bx: float, by: float, length: float, width: float, angle: float
) -> list[tuple[float, float]]:
    ca, sa = math.cos(angle), math.sin(angle)
    tx, ty = -sa, ca
    return [
        (bx - tx * width * 0.34, by - ty * width * 0.34),
        (bx + ca * length * 0.36 - tx * width * 0.50, by + sa * length * 0.36 - ty * width * 0.50),
        (bx + ca * length * 0.78 - tx * width * 0.24, by + sa * length * 0.78 - ty * width * 0.24),
        (bx + ca * length, by + sa * length),
        (bx + ca * length * 0.78 + tx * width * 0.24, by + sa * length * 0.78 + ty * width * 0.24),
        (bx + ca * length * 0.36 + tx * width * 0.50, by + sa * length * 0.36 + ty * width * 0.50),
        (bx + tx * width * 0.34, by + ty * width * 0.34),
    ]


def _lerp_rgb(
    c0: tuple[int, int, int], c1: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    u = max(0.0, min(1.0, t))
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * u)),
        int(round(c0[1] + (c1[1] - c0[1]) * u)),
        int(round(c0[2] + (c1[2] - c0[2]) * u)),
    )


def _scale_rgb(c: tuple[int, int, int], s: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(round(c[0] * s)))),
        max(0, min(255, int(round(c[1] * s)))),
        max(0, min(255, int(round(c[2] * s)))),
    )


def _sample_sprig_color(
    layer_t: float,
    dir_bias: float,
    rng: random.Random,
    c_inner: tuple[int, int, int],
    c_mid: tuple[int, int, int],
    c_tip: tuple[int, int, int],
) -> tuple[int, int, int]:
    tone = 0.44 * layer_t + 0.16 * dir_bias + 0.36 * rng.random() + rng.uniform(-0.07, 0.07)
    tone = max(0.0, min(1.0, tone))
    if tone < 0.50:
        col = _lerp_rgb(c_inner, c_mid, tone / 0.50)
    else:
        col = _lerp_rgb(c_mid, c_tip, (tone - 0.50) / 0.50)
    return _scale_rgb(col, rng.uniform(0.95, 1.04))


def _tighten_alpha_2px(alpha: Image.Image) -> Image.Image:
    soft = alpha.filter(ImageFilter.GaussianBlur(radius=0.65))
    lut = []
    for a in range(256):
        an = a / 255.0
        if an <= 0.36:
            lut.append(0)
        elif an >= 0.64:
            lut.append(255)
        else:
            t = (an - 0.36) / 0.28
            s = t * t * (3.0 - 2.0 * t)
            lut.append(int(round(255.0 * s)))
    return soft.point(lut)


def _dilate_rgb_iterative(
    img: Image.Image, fallback_rgb: tuple[int, int, int], iterations: int = 16
) -> Image.Image:
    alpha = _tighten_alpha_2px(img.getchannel("A"))
    rgb = img.convert("RGB")
    valid = alpha.point(lambda a: 255 if a >= 115 else 0)
    cur_rgb = rgb.copy()
    cur_valid = valid.copy()

    offsets_even = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)]
    offsets_odd = [(0, -1), (0, 1), (-1, 0), (1, 0), (-1, 1), (1, -1), (-1, -1), (1, 1)]

    for step in range(iterations):
        offs = offsets_even if (step % 2 == 0) else offsets_odd
        next_rgb = cur_rgb.copy()
        next_valid = cur_valid.copy()
        for dx, dy in offs:
            s_valid = ImageChops.offset(cur_valid, dx, dy)
            fill_mask = ImageChops.subtract(s_valid, next_valid)
            s_rgb = ImageChops.offset(cur_rgb, dx, dy)
            next_rgb.paste(s_rgb, (0, 0), fill_mask)
            next_valid = ImageChops.lighter(next_valid, fill_mask)
        cur_rgb = next_rgb
        cur_valid = next_valid

    unfilled = ImageChops.invert(cur_valid)
    bg = Image.new("RGB", img.size, fallback_rgb)
    cur_rgb.paste(bg, (0, 0), unfilled)

    soft_ext = cur_rgb.filter(ImageFilter.GaussianBlur(radius=1.1))
    ext_mask = ImageChops.invert(valid)
    cur_rgb.paste(soft_ext, (0, 0), ext_mask)
    cur_rgb.paste(rgb, (0, 0), valid)

    r, g, b = cur_rgb.split()
    return Image.merge("RGBA", (r, g, b, alpha))


def _clamp_in_tile(
    px: float, py: float, length: float, angle: float, tile_sz: int, margin: float
) -> tuple[float, float, float]:
    ca, sa = math.cos(angle), math.sin(angle)
    half = length * 0.56
    for _ in range(2):
        tx1 = px + ca * half
        ty1 = py + sa * half
        tx2 = px - ca * half
        ty2 = py - sa * half
        if (
            tx1 < margin
            or tx1 > tile_sz - margin
            or ty1 < margin
            or ty1 > tile_sz - margin
            or tx2 < margin
            or tx2 > tile_sz - margin
            or ty2 < margin
            or ty2 > tile_sz - margin
        ):
            length *= 0.72
            half = length * 0.56
            px = max(margin + half * 0.4, min(tile_sz - margin - half * 0.4, px))
            py = max(margin + half * 0.4, min(tile_sz - margin - half * 0.4, py))
    return px, py, length


def _quadrant_sprig_specs(q_idx: int) -> tuple[list[tuple[float, float, float, float]], bool]:
    if q_idx == 0:
        nodes = [
            (0.19, 0.79, 0.125, -0.78),
            (0.35, 0.64, 0.140, -0.68),
            (0.50, 0.50, 0.150, -0.58),
            (0.67, 0.35, 0.138, -0.45),
            (0.83, 0.21, 0.112, -0.35),
            (0.27, 0.28, 0.122, -2.25),
            (0.47, 0.20, 0.110, -1.65),
            (0.72, 0.72, 0.128, 0.62),
            (0.85, 0.57, 0.105, 0.28),
            (0.21, 0.53, 0.108, -2.60),
            (0.42, 0.37, 0.132, -1.25),
            (0.61, 0.58, 0.135, 0.18),
            (0.36, 0.76, 0.115, -0.95),
        ]
        return nodes, True
    if q_idx == 1:
        nodes = [
            (0.32, 0.83, 0.125, -1.75),
            (0.31, 0.61, 0.142, -1.85),
            (0.25, 0.39, 0.138, -2.05),
            (0.26, 0.19, 0.112, -2.18),
            (0.50, 0.27, 0.125, -1.15),
            (0.58, 0.53, 0.148, -0.22),
            (0.76, 0.44, 0.132, -0.18),
            (0.87, 0.33, 0.102, -0.32),
            (0.71, 0.76, 0.128, 0.72),
            (0.52, 0.76, 0.115, 1.35),
            (0.44, 0.43, 0.138, -0.82),
            (0.45, 0.62, 0.134, 0.45),
            (0.67, 0.61, 0.122, 0.28),
        ]
        return nodes, False
    if q_idx == 2:
        nodes = [
            (0.16, 0.59, 0.120, -0.25),
            (0.33, 0.54, 0.148, -0.18),
            (0.51, 0.49, 0.158, -0.15),
            (0.71, 0.43, 0.144, -0.22),
            (0.87, 0.34, 0.112, -0.30),
            (0.43, 0.24, 0.132, -1.48),
            (0.63, 0.19, 0.116, -1.12),
            (0.62, 0.74, 0.135, 1.05),
            (0.79, 0.79, 0.112, 0.78),
            (0.32, 0.76, 0.118, 2.25),
            (0.45, 0.38, 0.142, -0.92),
            (0.57, 0.62, 0.138, 0.62),
            (0.64, 0.32, 0.128, -0.68),
            (0.39, 0.66, 0.128, 1.85),
        ]
        return nodes, False
    nodes = [
        (0.22, 0.47, 0.128, -2.55),
        (0.39, 0.41, 0.142, -2.10),
        (0.29, 0.69, 0.120, 2.35),
        (0.58, 0.30, 0.140, -0.62),
        (0.77, 0.21, 0.122, -0.52),
        (0.86, 0.36, 0.105, 0.15),
        (0.53, 0.60, 0.146, 0.95),
        (0.62, 0.79, 0.126, 1.15),
        (0.80, 0.80, 0.105, 0.58),
        (0.43, 0.20, 0.106, -1.55),
        (0.47, 0.50, 0.140, -0.35),
        (0.68, 0.45, 0.130, -0.10),
        (0.40, 0.65, 0.124, 1.65),
    ]
    return nodes, False


def _pine_sprig_specs(q_idx: int) -> tuple[list[tuple[float, float, float, float]], bool]:
    if q_idx == 0:
        nodes = [
            (0.21, 0.76, 0.15, -0.78),
            (0.36, 0.63, 0.16, -0.68),
            (0.50, 0.50, 0.17, -0.55),
            (0.65, 0.37, 0.16, -0.45),
            (0.80, 0.25, 0.14, -0.35),
            (0.31, 0.33, 0.15, -2.20),
            (0.48, 0.26, 0.14, -1.60),
            (0.68, 0.67, 0.15, 0.58),
            (0.81, 0.54, 0.13, 0.22),
            (0.44, 0.71, 0.14, 2.10),
        ]
        return nodes, True
    if q_idx == 1:
        nodes = [
            (0.33, 0.80, 0.15, -1.75),
            (0.33, 0.60, 0.16, -1.85),
            (0.28, 0.40, 0.16, -2.05),
            (0.30, 0.23, 0.14, -2.18),
            (0.50, 0.31, 0.15, -1.15),
            (0.54, 0.52, 0.17, -0.22),
            (0.73, 0.46, 0.15, -0.18),
            (0.83, 0.35, 0.13, -0.32),
            (0.69, 0.72, 0.15, 0.72),
            (0.50, 0.71, 0.14, 1.45),
        ]
        return nodes, False
    if q_idx == 2:
        nodes = [
            (0.20, 0.58, 0.14, -0.25),
            (0.36, 0.54, 0.16, -0.18),
            (0.51, 0.49, 0.17, -0.15),
            (0.68, 0.44, 0.16, -0.22),
            (0.83, 0.36, 0.13, -0.30),
            (0.45, 0.29, 0.15, -1.48),
            (0.62, 0.25, 0.14, -1.12),
            (0.60, 0.70, 0.15, 1.05),
            (0.76, 0.74, 0.13, 0.78),
            (0.36, 0.71, 0.14, 2.25),
        ]
        return nodes, False
    nodes = [
        (0.25, 0.48, 0.15, -2.55),
        (0.41, 0.43, 0.16, -2.10),
        (0.32, 0.67, 0.14, 2.35),
        (0.57, 0.33, 0.16, -0.62),
        (0.74, 0.25, 0.15, -0.52),
        (0.82, 0.40, 0.13, 0.15),
        (0.53, 0.57, 0.17, 0.95),
        (0.61, 0.75, 0.15, 1.15),
        (0.77, 0.75, 0.13, 0.58),
        (0.43, 0.24, 0.13, -1.55),
    ]
    return nodes, False


def _render_broadleaf_tile(
    q_idx: int,
    seed: int,
    c_inner: tuple[int, int, int],
    c_mid: tuple[int, int, int],
    c_tip: tuple[int, int, int],
    density_scale: float = 0.90,
) -> Image.Image:
    sz = 1024
    margin = 38.0
    img = Image.new("RGBA", (sz, sz), c_mid + (0,))
    draw = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(seed)

    nodes, anchor_center = _quadrant_sprig_specs(q_idx)
    sun_ang = rng.uniform(0.0, 2.0 * math.pi)
    sun_dx, sun_dy = math.cos(sun_ang), math.sin(sun_ang)

    strokes: list[tuple[float, float, float, float, float, float, float, float]] = []

    if anchor_center:
        cx, cy = sz * 0.5, sz * 0.5
        for k in range(12):
            a = (2.0 * math.pi * k) / 12.0 + rng.uniform(-0.22, 0.22)
            r = sz * rng.uniform(0.008, 0.042)
            px = cx + math.cos(a) * r
            py = cy + math.sin(a) * r
            length = rng.uniform(58.0, 82.0)
            width = length * rng.uniform(0.44, 0.55)
            ang = a + rng.uniform(-0.65, 0.65)
            strokes.append((0.35 + 0.30 * rng.random(), px, py, length, width, ang, rng.uniform(-0.14, 0.14), 0.5))

    inner_n = max(24, int(round(44 * density_scale)))
    size_mul = 0.94 + 0.06 * density_scale
    for nx, ny, nr, flow_ang in nodes:
        lx, ly, lr = nx * sz, ny * sz, nr * sz * (0.94 + 0.06 * density_scale)
        for _ in range(inner_n):
            a = rng.uniform(0.0, 2.0 * math.pi)
            r = lr * (rng.random() ** 0.62)
            px = lx + math.cos(a) * r
            py = ly + math.sin(a) * r
            layer_t = rng.random()
            length = rng.uniform(62.0, 94.0) * size_mul * (1.06 - 0.16 * layer_t)
            width = length * rng.uniform(0.43, 0.58)
            ang = flow_ang + rng.uniform(-1.40, 1.40)
            px, py, length = _clamp_in_tile(px, py, length, ang, sz, margin)
            dir_bias = 0.5 + 0.5 * (((px - sz * 0.5) * sun_dx + (py - sz * 0.5) * sun_dy) / (sz * 0.45))
            strokes.append((layer_t, px, py, length, width, ang, rng.uniform(-0.18, 0.18), max(0.0, min(1.0, dir_bias))))

        n_rim = rng.randint(8, 10)
        for ri in range(n_rim):
            ra = flow_ang + (ri - (n_rim - 1) * 0.5) * 0.46 + rng.uniform(-0.20, 0.20)
            px = lx + math.cos(ra) * lr * rng.uniform(0.86, 1.24)
            py = ly + math.sin(ra) * lr * rng.uniform(0.86, 1.24)
            length = rng.uniform(52.0, 82.0) * size_mul
            width = length * rng.uniform(0.38, 0.52)
            ang = ra + rng.uniform(-0.24, 0.24)
            px, py, length = _clamp_in_tile(px, py, length, ang, sz, margin)
            dir_bias = 0.5 + 0.5 * (((px - sz * 0.5) * sun_dx + (py - sz * 0.5) * sun_dy) / (sz * 0.45))
            strokes.append((0.30 + 0.70 * rng.random(), px, py, length, width, ang, rng.uniform(-0.16, 0.16), max(0.0, min(1.0, dir_bias))))

    strokes.sort(key=lambda s: s[0])
    for layer_t, px, py, length, width, ang, curl, dir_bias in strokes:
        col = _sample_sprig_color(layer_t, dir_bias, rng, c_inner, c_mid, c_tip)
        poly = _almond_poly(px, py, length, width, ang, curl, tip_power=0.68)
        draw.polygon(poly, fill=col + (255,))

    if anchor_center:
        cx, cy = sz * 0.5, sz * 0.5
        for k in range(6):
            a = (2.0 * math.pi * k) / 6.0 + rng.uniform(-0.25, 0.25)
            px = cx + math.cos(a) * rng.uniform(2.0, 14.0)
            py = cy + math.sin(a) * rng.uniform(2.0, 14.0)
            col = _lerp_rgb(c_mid, c_inner if k % 2 == 0 else c_tip, rng.uniform(0.05, 0.25))
            poly = _almond_poly(px, py, rng.uniform(68.0, 88.0), rng.uniform(36.0, 48.0), a + 0.4, 0.04, 0.68)
            draw.polygon(poly, fill=col + (255,))

    small = img.resize((512, 512), Image.Resampling.BOX)
    return _dilate_rgb_iterative(small, c_mid, iterations=16)


def _render_pine_tile(
    q_idx: int,
    seed: int,
    c_inner: tuple[int, int, int],
    c_mid: tuple[int, int, int],
    c_tip: tuple[int, int, int],
) -> Image.Image:
    sz = 1024
    margin = 32.0
    img = Image.new("RGBA", (sz, sz), c_mid + (0,))
    draw = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(seed)

    nodes, anchor_center = _pine_sprig_specs(q_idx)
    sun_ang = rng.uniform(0.0, 2.0 * math.pi)
    sun_dx, sun_dy = math.cos(sun_ang), math.sin(sun_ang)

    fans: list[tuple[float, float, float, float, float, int, float]] = []

    cx, cy = sz * 0.5, sz * 0.5
    for k in range(11):
        a = (2.0 * math.pi * k) / 11.0 + rng.uniform(-0.18, 0.18)
        r = rng.uniform(8.0, 92.0)
        bx = cx + math.cos(a) * r
        by = cy + math.sin(a) * r
        fans.append((0.15 + 0.35 * rng.random(), bx, by, a, rng.uniform(102.0, 140.0), 10, 0.42))

    for nx, ny, nr, flow_ang in nodes:
        lx, ly, lr = nx * sz, ny * sz, nr * sz
        for _ in range(11):
            a = rng.uniform(0.0, 2.0 * math.pi)
            r = lr * (rng.random() ** 0.62)
            bx = lx + math.cos(a) * r
            by = ly + math.sin(a) * r
            bx = max(margin + 36.0, min(sz - margin - 36.0, bx))
            by = max(margin + 36.0, min(sz - margin - 36.0, by))
            base_ang = flow_ang + rng.uniform(-1.55, 1.55)
            dir_bias = 0.5 + 0.5 * (((bx - sz * 0.5) * sun_dx + (by - sz * 0.5) * sun_dy) / (sz * 0.45))
            fans.append((rng.random(), bx, by, base_ang, rng.uniform(98.0, 138.0), rng.randint(8, 10), max(0.0, min(1.0, dir_bias))))

        for ri in range(4):
            ra = flow_ang + (ri - 1.5) * 0.56 + rng.uniform(-0.18, 0.18)
            bx = lx + math.cos(ra) * lr * rng.uniform(0.55, 0.87)
            by = ly + math.sin(ra) * lr * rng.uniform(0.55, 0.87)
            bx = max(margin + 36.0, min(sz - margin - 36.0, bx))
            by = max(margin + 36.0, min(sz - margin - 36.0, by))
            dir_bias = 0.5 + 0.5 * (((bx - sz * 0.5) * sun_dx + (by - sz * 0.5) * sun_dy) / (sz * 0.45))
            fans.append((0.30 + 0.70 * rng.random(), bx, by, ra, rng.uniform(104.0, 144.0), rng.randint(8, 10), max(0.0, min(1.0, dir_bias))))

    fans.sort(key=lambda item: item[0])
    for layer_t, bx, by, base_ang, n_len, n_needles, dir_bias in fans:
        for ni in range(n_needles):
            frac = (ni / float(max(1, n_needles - 1))) - 0.5
            na = base_ang + frac * 1.30 + rng.uniform(-0.06, 0.06)
            nl = n_len * (1.0 - 0.18 * abs(frac)) * rng.uniform(0.86, 1.08)
            ca, sa = math.cos(na), math.sin(na)
            if bx + ca * nl < margin and ca < -1e-4:
                nl = max(30.0, (margin - bx) / ca)
            elif bx + ca * nl > sz - margin and ca > 1e-4:
                nl = max(30.0, (sz - margin - bx) / ca)
            if by + sa * nl < margin and sa < -1e-4:
                nl = max(30.0, (margin - by) / sa)
            elif by + sa * nl > sz - margin and sa > 1e-4:
                nl = max(30.0, (sz - margin - by) / sa)
            nw = rng.uniform(12.8, 18.2)
            col = _sample_sprig_color(layer_t, dir_bias, rng, c_inner, c_mid, c_tip)
            poly = _needle_poly(bx, by, nl, nw, na)
            draw.polygon(poly, fill=col + (255,))

    if anchor_center:
        for k in range(14):
            na = (2.0 * math.pi * k) / 14.0 + rng.uniform(-0.1, 0.1)
            bx = cx - math.cos(na) * 20.0
            by = cy - math.sin(na) * 20.0
            col = _lerp_rgb(c_mid, c_inner if k % 2 == 0 else c_tip, rng.uniform(0.05, 0.24))
            draw.polygon(_needle_poly(bx, by, 92.0, 22.0, na), fill=col + (255,))

    small = img.resize((512, 512), Image.Resampling.BOX)
    return _dilate_rgb_iterative(small, c_mid, iterations=16)


def _render_blossom_tile(
    q_idx: int,
    seed: int,
    c_inner: tuple[int, int, int],
    c_mid: tuple[int, int, int],
    c_tip: tuple[int, int, int],
) -> Image.Image:
    sz = 1024
    margin = 36.0
    img = Image.new("RGBA", (sz, sz), c_mid + (0,))
    draw = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(seed)

    nodes, anchor_center = _quadrant_sprig_specs(q_idx)
    sun_ang = rng.uniform(0.0, 2.0 * math.pi)
    sun_dx, sun_dy = math.cos(sun_ang), math.sin(sun_ang)

    blossoms: list[tuple[float, float, float, float, float, float, bool]] = []

    if anchor_center:
        cx, cy = sz * 0.5, sz * 0.5
        for k in range(8):
            a = (2.0 * math.pi * k) / 8.0 + rng.uniform(-0.2, 0.2)
            r = rng.uniform(4.0, 34.0)
            blossoms.append((0.35 + 0.30 * rng.random(), cx + math.cos(a) * r, cy + math.sin(a) * r, rng.uniform(54.0, 74.0), rng.uniform(0.0, 2.0 * math.pi), 0.5, False))

    for nx, ny, nr, flow_ang in nodes:
        lx, ly, lr = nx * sz, ny * sz, nr * sz
        for _ in range(21):
            a = rng.uniform(0.0, 2.0 * math.pi)
            r = lr * (rng.random() ** 0.62)
            px = lx + math.cos(a) * r
            py = ly + math.sin(a) * r
            px = max(margin + 36.0, min(sz - margin - 36.0, px))
            py = max(margin + 36.0, min(sz - margin - 36.0, py))
            dir_bias = 0.5 + 0.5 * (((px - sz * 0.5) * sun_dx + (py - sz * 0.5) * sun_dy) / (sz * 0.45))
            blossoms.append((rng.random(), px, py, rng.uniform(50.0, 78.0), rng.uniform(0.0, 2.0 * math.pi), max(0.0, min(1.0, dir_bias)), False))

        for ri in range(6):
            ra = flow_ang + (ri - 2.5) * 0.48 + rng.uniform(-0.2, 0.2)
            px = lx + math.cos(ra) * lr * rng.uniform(0.82, 1.20)
            py = ly + math.sin(ra) * lr * rng.uniform(0.82, 1.20)
            px = max(margin + 36.0, min(sz - margin - 36.0, px))
            py = max(margin + 36.0, min(sz - margin - 36.0, py))
            dir_bias = 0.5 + 0.5 * (((px - sz * 0.5) * sun_dx + (py - sz * 0.5) * sun_dy) / (sz * 0.45))
            blossoms.append((0.28 + 0.72 * rng.random(), px, py, rng.uniform(42.0, 64.0), ra, max(0.0, min(1.0, dir_bias)), True))

    blossoms.sort(key=lambda item: item[0])
    for layer_t, px, py, size, base_ang, dir_bias, is_rim in blossoms:
        for pi in range(5):
            pa = base_ang + (2.0 * math.pi * pi) / 5.0 + rng.uniform(-0.16, 0.16)
            plen = size * rng.uniform(0.58, 0.74)
            pwid = plen * rng.uniform(0.66, 0.82)
            ox = px + math.cos(pa) * size * 0.19
            oy = py + math.sin(pa) * size * 0.19
            ox, oy, plen = _clamp_in_tile(ox, oy, plen, pa, sz, margin)
            col = _sample_sprig_color(layer_t, dir_bias, rng, c_inner, c_mid, c_tip)
            draw.polygon(_sakura_petal_poly(ox, oy, plen, pwid, pa), fill=col + (255,))
        if is_rim or rng.random() < 0.36:
            cr = max(3, int(size * 0.10))
            draw.ellipse((px - cr, py - cr, px + cr, py + cr), fill=(250, 224, 206, 255))

    if anchor_center:
        cx, cy = sz * 0.5, sz * 0.5
        for pi in range(5):
            pa = (2.0 * math.pi * pi) / 5.0 + 0.3
            ox = cx + math.cos(pa) * 13.0
            oy = cy + math.sin(pa) * 13.0
            col = _lerp_rgb(c_mid, c_tip if pi % 2 == 0 else c_inner, 0.18)
            draw.polygon(_sakura_petal_poly(ox, oy, 56.0, 44.0, pa), fill=col + (255,))
        draw.ellipse((cx - 15, cy - 15, cx + 15, cy + 15), fill=c_mid + (255,))

    small = img.resize((512, 512), Image.Resampling.BOX)
    return _dilate_rgb_iterative(small, c_mid, iterations=16)


def _periodic_value_noise(size: int, grid: int, seed: int) -> list[list[float]]:
    rng = random.Random(seed)
    vals = [[rng.random() for _ in range(grid)] for _ in range(grid)]
    out = [[0.0] * size for _ in range(size)]
    scale = grid / float(size)
    for y in range(size):
        fy = y * scale
        y0 = int(math.floor(fy)) % grid
        y1 = (y0 + 1) % grid
        ty = fy - math.floor(fy)
        sy = ty * ty * (3.0 - 2.0 * ty)
        row0 = vals[y0]
        row1 = vals[y1]
        out_row = out[y]
        for x in range(size):
            fx = x * scale
            x0 = int(math.floor(fx)) % grid
            x1 = (x0 + 1) % grid
            tx = fx - math.floor(fx)
            sx = tx * tx * (3.0 - 2.0 * tx)
            a = row0[x0] + (row0[x1] - row0[x0]) * sx
            b = row1[x0] + (row1[x1] - row1[x0]) * sx
            out_row[x] = a + (b - a) * sy
    return out


def _draw_wrapped_poly(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    sz: int,
    fill: tuple[int, int, int],
) -> None:
    min_x = min(p[0] for p in pts)
    max_x = max(p[0] for p in pts)
    min_y = min(p[1] for p in pts)
    max_y = max(p[1] for p in pts)
    oxs = [0]
    if min_x < 0:
        oxs.append(sz)
    if max_x >= sz:
        oxs.append(-sz)
    oys = [0]
    if min_y < 0:
        oys.append(sz)
    if max_y >= sz:
        oys.append(-sz)
    for ox in oxs:
        for oy in oys:
            draw.polygon([(p[0] + ox, p[1] + oy) for p in pts], fill=fill)


def _generate_loam_mulch(path: str, seed: int = 20261226) -> None:
    sz = 512
    rng = random.Random(seed)

    n_low = _periodic_value_noise(sz, 8, seed + 1)
    n_mid = _periodic_value_noise(sz, 24, seed + 2)
    n_hi = _periodic_value_noise(sz, 64, seed + 3)

    c_deep = (46, 36, 27)
    c_mid = (67, 53, 39)
    c_dry = (86, 70, 52)

    img = Image.new("RGB", (sz, sz), c_mid)
    px = img.load()
    for y in range(sz):
        r0 = n_low[y]
        r1 = n_mid[y]
        r2 = n_hi[y]
        for x in range(sz):
            v = 0.45 * r0[x] + 0.35 * r1[x] + 0.20 * r2[x]
            if v < 0.5:
                col = _lerp_rgb(c_deep, c_mid, v * 2.0)
            else:
                col = _lerp_rgb(c_mid, c_dry, (v - 0.5) * 2.0)
            jitter = rng.uniform(0.95, 1.05)
            px[x, y] = _scale_rgb(col, jitter)

    draw = ImageDraw.Draw(img, "RGB")

    for _ in range(950):
        cx = rng.uniform(0.0, sz)
        cy = rng.uniform(0.0, sz)
        rad = rng.uniform(3.0, 11.5)
        n_v = rng.randint(5, 7)
        ang0 = rng.uniform(0.0, 2.0 * math.pi)
        elong = rng.uniform(0.65, 1.45)
        pts = []
        for vi in range(n_v):
            a = ang0 + (2.0 * math.pi * vi) / n_v + rng.uniform(-0.22, 0.22)
            rr = rad * rng.uniform(0.72, 1.18)
            pts.append((cx + math.cos(a) * rr * elong, cy + math.sin(a) * rr))
        t = rng.random()
        if t < 0.44:
            col = _scale_rgb((44, 34, 25), rng.uniform(0.90, 1.12))
        elif t < 0.80:
            col = _scale_rgb((70, 56, 41), rng.uniform(0.92, 1.10))
        else:
            col = _scale_rgb((92, 75, 56), rng.uniform(0.92, 1.08))
        _draw_wrapped_poly(draw, pts, sz, col)

    for _ in range(380):
        cx = rng.uniform(0.0, sz)
        cy = rng.uniform(0.0, sz)
        length = rng.uniform(7.0, 18.0)
        width = rng.uniform(2.2, 5.2)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        pts = _almond_poly(cx, cy, length, width, ang, rng.uniform(-0.15, 0.15), tip_power=0.55)
        col = _scale_rgb(rng.choice([(56, 44, 32), (82, 66, 48), (48, 38, 28)]), rng.uniform(0.92, 1.08))
        _draw_wrapped_poly(draw, pts, sz, col)

    for _ in range(130):
        cx = rng.uniform(0.0, sz)
        cy = rng.uniform(0.0, sz)
        rad = rng.uniform(2.0, 4.8)
        n_v = 6
        pts = [
            (
                cx + math.cos((2.0 * math.pi * vi) / n_v) * rad * rng.uniform(0.8, 1.15),
                cy + math.sin((2.0 * math.pi * vi) / n_v) * rad * rng.uniform(0.8, 1.15),
            )
            for vi in range(n_v)
        ]
        col = _scale_rgb(rng.choice([(98, 91, 80), (84, 78, 69), (112, 102, 88)]), rng.uniform(0.92, 1.08))
        _draw_wrapped_poly(draw, pts, sz, col)

    for _ in range(75):
        cx = rng.uniform(0.0, sz)
        cy = rng.uniform(0.0, sz)
        length = rng.uniform(6.5, 13.5)
        width = length * rng.uniform(0.42, 0.58)
        ang = rng.uniform(0.0, 2.0 * math.pi)
        pts = _almond_poly(cx, cy, length, width, ang, rng.uniform(-0.2, 0.2), tip_power=0.68)
        col = _scale_rgb(rng.choice([(84, 88, 50), (104, 84, 46), (72, 78, 46)]), rng.uniform(0.90, 1.10))
        _draw_wrapped_poly(draw, pts, sz, col)

    pad = 8
    tiled = Image.new("RGB", (sz + 2 * pad, sz + 2 * pad))
    for ox in (-sz, 0, sz):
        for oy in (-sz, 0, sz):
            tiled.paste(img, (ox + pad, oy + pad))
    tiled = tiled.filter(ImageFilter.GaussianBlur(radius=0.55))
    img = tiled.crop((pad, pad, pad + sz, pad + sz))

    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, format="PNG", optimize=True)


def _assemble_2x2_atlas(
    path: str,
    tile_fn,
    seed: int,
    c_inner: tuple[int, int, int],
    c_mid: tuple[int, int, int],
    c_tip: tuple[int, int, int],
) -> None:
    atlas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    offsets = [(0, 0), (512, 0), (0, 512), (512, 512)]
    for q_idx, (ox, oy) in enumerate(offsets):
        tile = tile_fn(q_idx, seed + q_idx * 977, c_inner, c_mid, c_tip)
        atlas.paste(tile, (ox, oy))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    atlas.save(path, format="PNG", optimize=True)


def main() -> None:
    _assemble_2x2_atlas(
        os.path.join(OUT_DIR, "maro_v3_genshin_leaves_emerald.png"),
        _render_broadleaf_tile,
        seed=20261202,
        c_inner=(52, 102, 88),
        c_mid=(112, 162, 92),
        c_tip=(180, 206, 112),
    )
    _assemble_2x2_atlas(
        os.path.join(OUT_DIR, "maro_v3_genshin_leaves_apricot.png"),
        _render_broadleaf_tile,
        seed=20261229,
        c_inner=(168, 108, 66),
        c_mid=(220, 168, 96),
        c_tip=(246, 224, 168),
    )
    _assemble_2x2_atlas(
        os.path.join(OUT_DIR, "maro_v3_genshin_leaves_pine.png"),
        _render_pine_tile,
        seed=20261215,
        c_inner=(38, 82, 74),
        c_mid=(76, 128, 92),
        c_tip=(126, 174, 110),
    )
    _assemble_2x2_atlas(
        os.path.join(OUT_DIR, "maro_v3_genshin_leaves_blossom.png"),
        _render_blossom_tile,
        seed=20261209,
        c_inner=(174, 126, 166),
        c_mid=(234, 184, 204),
        c_tip=(254, 242, 238),
    )
    _generate_loam_mulch(
        os.path.join(OUT_DIR, "maro_v3_loam_mulch.png"),
        seed=20261226,
    )


if __name__ == "__main__":
    main()
