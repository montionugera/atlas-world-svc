"""Generate seamless 512x512 painterly Genshin silver-white birch bark texture."""

import math
import os
import random
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(
    REPO_ROOT,
    "game-client",
    "assets",
    "models",
    "env",
    "maro-bell-v3",
    "textures",
    "maro_v3_birch_bark.png",
)
SIZE = 512


def _tile_offsets(size: int = SIZE) -> list[tuple[int, int]]:
    return [
        (dx, dy)
        for dx in (-size, 0, size)
        for dy in (-size, 0, size)
    ]


def _draw_wrapped_poly(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    fill: tuple[int, ...],
) -> None:
    for dx, dy in _tile_offsets():
        shifted = [(x + dx, y + dy) for x, y in pts]
        xs = [p[0] for p in shifted]
        ys = [p[1] for p in shifted]
        if max(xs) < -4 or min(xs) > SIZE + 4 or max(ys) < -4 or min(ys) > SIZE + 4:
            continue
        draw.polygon(shifted, fill=fill)


def _tapered_strip(
    cx: float,
    cy: float,
    length: float,
    thickness: float,
    curve: float,
    tilt: float,
    jitter: list[float] | None = None,
    steps: int = 12,
) -> list[tuple[float, float]]:
    top = []
    bot = []
    for i in range(steps + 1):
        t = i / float(steps)
        u = (t - 0.5) * length
        arch = math.sin(t * math.pi)
        j = jitter[i] if jitter is not None else 1.0
        w = max(0.35, thickness * (arch ** 0.72) * j)
        y_mid = cy + u * tilt + curve * ((t - 0.5) ** 2) * length
        x = cx + u
        top.append((x, y_mid - w * 0.5))
        bot.append((x, y_mid + w * 0.5))
    return top + list(reversed(bot))


def _wrapped_blur(img: Image.Image, radius: float) -> Image.Image:
    pad = int(math.ceil(radius * 3)) + 2
    tiled = Image.new(img.mode, (SIZE + pad * 2, SIZE + pad * 2))
    for ox in (-SIZE, 0, SIZE):
        for oy in (-SIZE, 0, SIZE):
            tiled.paste(img, (pad + ox, pad + oy))
    blurred = tiled.filter(ImageFilter.GaussianBlur(radius))
    return blurred.crop((pad, pad, pad + SIZE, pad + SIZE))


def _periodic_bg() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE))
    px = img.load()
    for y in range(SIZE):
        ty = y / float(SIZE) * math.tau
        h_wave = (
            math.sin(ty * 3.0 + 0.4) * 0.40
            + math.sin(ty * 7.0 - 1.1) * 0.30
            + math.sin(ty * 15.0 + 2.2) * 0.18
            + math.sin(ty * 29.0 - 0.6) * 0.12
        )
        for x in range(SIZE):
            tx = x / float(SIZE) * math.tau
            v_band = (
                math.sin(tx * 2.0 + 0.8 + math.sin(ty * 2.0) * 0.45) * 0.48
                + math.sin(tx * 5.0 - 1.4 + math.cos(ty * 3.0) * 0.35) * 0.32
                + math.sin(tx * 11.0 + 0.3) * 0.20
            )
            warm_cool = math.sin(tx * 3.0 - ty * 2.0 + 1.2) * 0.55 + math.cos(tx * 6.0 + ty * 4.0) * 0.45
            luma_shift = v_band * 11.0 + h_wave * 5.5
            r = int(max(155, min(232, 198 + luma_shift + warm_cool * 5.5)))
            g = int(max(162, min(235, 206 + luma_shift + warm_cool * 2.5)))
            b = int(max(160, min(232, 202 + luma_shift - warm_cool * 3.5)))
            px[x, y] = (r, g, b, 255)
    return img


def _draw_bark_scar(
    draw: ImageDraw.ImageDraw,
    rng: random.Random,
    kx: float,
    ky: float,
) -> None:
    span = rng.uniform(22.0, 44.0)
    h = rng.uniform(5.5, 11.0)
    asym = rng.uniform(-0.22, 0.22)
    pts = [
        (kx - span * 0.56, ky + rng.uniform(-1.5, 1.5)),
        (kx - span * 0.26, ky - h * (0.62 + asym)),
        (kx + span * 0.04, ky - h * (0.95 - asym * 0.5)),
        (kx + span * 0.30, ky - h * (0.48 - asym)),
        (kx + span * 0.54, ky + rng.uniform(-1.0, 2.0)),
        (kx + span * 0.22, ky + h * (0.45 + asym * 0.4)),
        (kx - span * 0.08, ky + h * 0.68),
        (kx - span * 0.34, ky + h * 0.34),
    ]
    peel_under = [(x, y + 1.6) for x, y in pts]
    _draw_wrapped_poly(draw, peel_under, (128, 120, 108, 110))
    _draw_wrapped_poly(draw, pts, (36, 42, 47, 232))
    core = [
        (kx + (x - kx) * 0.62, ky + (y - ky) * 0.55)
        for x, y in pts
    ]
    _draw_wrapped_poly(draw, core, (26, 31, 36, 240))
    for side in (-1.0, 1.0):
        tail_len = rng.uniform(14.0, 32.0)
        tail_x = kx + side * (span * 0.42 + tail_len * 0.35)
        tail_y = ky + rng.uniform(-2.0, 2.2)
        _draw_wrapped_poly(
            draw,
            _tapered_strip(tail_x, tail_y, tail_len, rng.uniform(1.4, 2.8), rng.uniform(-0.05, 0.05), rng.uniform(-0.04, 0.04)),
            (40, 46, 52, rng.randint(175, 220)),
        )


def generate_birch_bark(out_path: str = OUT_PATH) -> None:
    rng = random.Random(20261202)
    base = _periodic_bg()

    peel_sheets = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(peel_sheets)
    for _ in range(130):
        cx = rng.uniform(0, SIZE)
        cy = rng.uniform(0, SIZE)
        length = rng.uniform(55.0, 210.0)
        thick = rng.uniform(4.0, 14.0)
        curve = rng.uniform(-0.025, 0.025)
        tilt = rng.uniform(-0.02, 0.02)
        pick = rng.random()
        if pick < 0.48:
            col = (224, 224, 214, rng.randint(36, 72))
        elif pick < 0.85:
            col = (168, 178, 178, rng.randint(32, 66))
        else:
            col = (196, 189, 174, rng.randint(28, 56))
        _draw_wrapped_poly(sdraw, _tapered_strip(cx, cy, length, thick, curve, tilt), col)
    peel_sheets = _wrapped_blur(peel_sheets, 2.4)
    base = Image.alpha_composite(base, peel_sheets)

    peel_edges = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(peel_edges)
    for _ in range(68):
        cx = rng.uniform(0, SIZE)
        cy = rng.uniform(0, SIZE)
        length = rng.uniform(32.0, 118.0)
        thick = rng.uniform(1.4, 3.6)
        curve = rng.uniform(-0.035, 0.035)
        tilt = rng.uniform(-0.03, 0.03)
        _draw_wrapped_poly(
            pdraw,
            _tapered_strip(cx, cy + 1.1, length, thick * 1.15, curve, tilt),
            (138, 130, 118, rng.randint(48, 86)),
        )
        _draw_wrapped_poly(
            pdraw,
            _tapered_strip(cx, cy - 0.7, length * 0.92, thick * 0.65, curve, tilt),
            (232, 234, 228, rng.randint(68, 112)),
        )
    peel_edges = _wrapped_blur(peel_edges, 0.8)
    base = Image.alpha_composite(base, peel_edges)

    lenticels = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(lenticels)

    for _ in range(190):
        cx = rng.uniform(0, SIZE)
        cy = rng.uniform(0, SIZE)
        length = rng.uniform(8.0, 38.0)
        thick = rng.uniform(1.0, 2.4)
        curve = rng.uniform(-0.05, 0.05)
        tilt = rng.uniform(-0.035, 0.035)
        jit = [rng.uniform(0.72, 1.25) for _ in range(13)]
        _draw_wrapped_poly(
            ldraw,
            _tapered_strip(cx, cy, length, thick, curve, tilt, jit),
            (36, 42, 47, rng.randint(145, 220)),
        )

    for _ in range(62):
        cx = rng.uniform(0, SIZE)
        cy = rng.uniform(0, SIZE)
        length = rng.uniform(36.0, 102.0)
        thick = rng.uniform(1.8, 4.0)
        curve = rng.uniform(-0.03, 0.03)
        tilt = rng.uniform(-0.025, 0.025)
        jit = [rng.uniform(0.68, 1.30) for _ in range(13)]
        _draw_wrapped_poly(
            ldraw,
            _tapered_strip(cx, cy + 1.0, length * 1.02, thick * 1.25, curve, tilt, jit),
            (116, 112, 104, rng.randint(52, 88)),
        )
        _draw_wrapped_poly(
            ldraw,
            _tapered_strip(cx, cy, length, thick, curve, tilt, jit),
            (34, 40, 45, rng.randint(185, 235)),
        )

    scar_centers: list[tuple[float, float]] = []
    for _ in range(8):
        for _attempt in range(30):
            kx = rng.uniform(0, SIZE)
            ky = rng.uniform(0, SIZE)
            too_close = False
            for ox, oy in scar_centers:
                dx = min(abs(kx - ox), SIZE - abs(kx - ox))
                dy = min(abs(ky - oy), SIZE - abs(ky - oy))
                if math.hypot(dx, dy) < 105.0:
                    too_close = True
                    break
            if not too_close:
                scar_centers.append((kx, ky))
                break

    for kx, ky in scar_centers:
        _draw_bark_scar(ldraw, rng, kx, ky)

    lenticels_soft = _wrapped_blur(lenticels, 0.5)
    base = Image.alpha_composite(base, lenticels_soft)

    crisp = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(crisp)
    for _ in range(95):
        cx = rng.uniform(0, SIZE)
        cy = rng.uniform(0, SIZE)
        length = rng.uniform(10.0, 34.0)
        thick = rng.uniform(0.85, 1.7)
        curve = rng.uniform(-0.04, 0.04)
        tilt = rng.uniform(-0.03, 0.03)
        _draw_wrapped_poly(
            cdraw,
            _tapered_strip(cx, cy, length, thick, curve, tilt),
            (36, 42, 47, rng.randint(150, 215)),
        )
    base = Image.alpha_composite(base, crisp)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    base.convert("RGB").save(out_path, "PNG", optimize=True)
    print(f"Wrote {out_path} ({SIZE}x{SIZE})")


if __name__ == "__main__":
    generate_birch_bark()
