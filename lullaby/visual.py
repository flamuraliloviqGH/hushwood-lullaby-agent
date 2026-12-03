"""Draws a calm night-sky picture with numpy and saves it as PNG (no Pillow needed).

Each seed gets its own colours, moon position, hills and stars, so videos on the
channel do not all look identical.
"""
import struct
import zlib

import numpy as np

PALETTES = [
    {"top": (14, 17, 39), "bottom": (52, 48, 110), "moon": (255, 238, 200), "glow": (255, 214, 140)},
    {"top": (10, 30, 45), "bottom": (40, 90, 110), "moon": (235, 248, 255), "glow": (150, 210, 235)},
    {"top": (38, 16, 52), "bottom": (120, 60, 110), "moon": (255, 226, 214), "glow": (255, 170, 170)},
    {"top": (12, 22, 52), "bottom": (26, 70, 96), "moon": (255, 244, 214), "glow": (255, 224, 150)},
    {"top": (24, 18, 48), "bottom": (70, 60, 130), "moon": (240, 236, 255), "glow": (190, 170, 255)},
]


def write_png(path, rgb):
    h, w, _ = rgb.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), rgb.reshape(h, w * 3)], axis=1).tobytes()

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(png)


def soft_blob(img, cx, cy, rx, ry, color, strength):
    """Blend a soft gaussian blob of colour into img (a float RGB array) in place."""
    hh, ww, _ = img.shape
    x0, x1 = int(max(0, cx - rx * 3)), int(min(ww, cx + rx * 3))
    y0, y1 = int(max(0, cy - ry * 3)), int(min(hh, cy + ry * 3))
    if x1 <= x0 or y1 <= y0:
        return
    gy, gx = np.mgrid[y0:y1, x0:x1]
    g = np.exp(-(((gx - cx) / rx) ** 2 + ((gy - cy) / ry) ** 2)) * strength
    patch = img[y0:y1, x0:x1]
    patch += (color - patch) * g[..., None]


def draw_pine(img, tx, base_y, height, color):
    """A simple pine tree silhouette made of stacked triangles and a trunk."""
    hh, ww, _ = img.shape
    tiers = 4
    tier_h = height / (tiers + 0.6)
    half = height * 0.22
    for t in range(tiers):
        top = base_y - height + t * tier_h * 0.8
        bottom = top + tier_h * 1.45
        hw = half * (0.45 + 0.55 * (t + 1) / tiers)
        y0, y1 = int(max(0, top)), int(min(hh, bottom))
        x0, x1 = int(max(0, tx - hw)), int(min(ww, tx + hw))
        if y1 <= y0 or x1 <= x0:
            continue
        gy, gx = np.mgrid[y0:y1, x0:x1]
        mask = np.abs(gx - tx) <= (gy - top) / (bottom - top) * hw
        img[y0:y1, x0:x1][mask] = color
    ty0, ty1 = int(max(0, base_y - tier_h * 0.5)), int(min(hh, base_y + tier_h * 0.6))
    tx0, tx1 = int(max(0, tx - 4)), int(min(ww, tx + 5))
    if ty1 > ty0 and tx1 > tx0:
        img[ty0:ty1, tx0:tx1] = color


def make_background(seed, path, w=1920, h=1080):
    rng = np.random.default_rng(seed)
    pal = PALETTES[int(rng.integers(len(PALETTES)))]
    top, bot = np.array(pal["top"], float), np.array(pal["bottom"], float)

    y = np.linspace(0, 1, h)[:, None]
    s = (y * y * (3 - 2 * y))[..., None]
    img = np.repeat(top[None, None, :] * (1 - s) + bot[None, None, :] * s, w, axis=1)

    yy, xx = np.mgrid[0:h, 0:w]

    # stars
    for _ in range(160):
        x, yv = int(rng.integers(0, w)), int(rng.integers(0, int(h * 0.7)))
        r, b = rng.uniform(0.8, 2.2), rng.uniform(0.4, 1.0)
        ys, xs = slice(max(0, yv - 7), min(h, yv + 8)), slice(max(0, x - 7), min(w, x + 8))
        gy, gx = np.mgrid[ys, xs]
        g = np.exp(-((gx - x) ** 2 + (gy - yv) ** 2) / (2 * r * r)) * b
        patch = img[ys, xs]
        patch += g[..., None] * (np.array([255, 250, 235]) - patch) * 0.9

    # moon with glow and craters
    cx, cy = rng.uniform(0.6, 0.8) * w, rng.uniform(0.25, 0.38) * h
    R = rng.uniform(105, 140)
    d = np.hypot(xx - cx, yy - cy)
    glow = (np.exp(-(np.maximum(d - R, 0) / (R * 0.9)) ** 1.3) * 0.6)[..., None]
    img = img * (1 - glow) + np.array(pal["glow"], float) * glow
    alpha = np.clip(R - d + 0.5, 0, 1)
    light = np.clip(1 - np.hypot(xx - (cx - 0.3 * R), yy - (cy - 0.3 * R)) / (1.7 * R), 0, 1)
    moon = np.array(pal["moon"], float)[None, None, :] * (0.86 + 0.14 * light[..., None])
    for _ in range(4):
        ox, oy = cx + rng.uniform(-0.5, 0.5) * R, cy + rng.uniform(-0.5, 0.5) * R
        cr = rng.uniform(0.1, 0.22) * R
        crater = np.clip(cr - np.hypot(xx - ox, yy - oy) + 0.5, 0, 1)[..., None]
        moon = moon * (1 - 0.12 * crater)
    img = img * (1 - alpha[..., None]) + moon * alpha[..., None]

    # soft clouds drifting across the sky, some passing in front of the moon
    cloud_col = np.array(pal["moon"], float) * 0.3 + np.array(pal["bottom"], float) * 0.7 + 35
    cloud_col = np.clip(cloud_col, 0, 255)
    for _ in range(int(rng.integers(5, 8))):
        ccx, ccy = rng.uniform(0.04, 0.96) * w, rng.uniform(0.16, 0.6) * h
        width = rng.uniform(300, 600)
        for _p in range(int(rng.integers(6, 10))):
            soft_blob(
                img, ccx + rng.uniform(-0.5, 0.5) * width, ccy + rng.uniform(-0.1, 0.07) * width,
                rng.uniform(0.14, 0.26) * width, rng.uniform(0.05, 0.12) * width * 1.4,
                cloud_col, rng.uniform(0.2, 0.34),
            )

    # two layers of soft hills
    xn = np.arange(w) / w
    for base, amp, shade, phase in ((0.80, 0.04, 0.35, rng.uniform(0, 6.28)), (0.89, 0.03, 0.2, rng.uniform(0, 6.28))):
        edge = h * (base + amp * np.sin(xn * 2 * np.pi * 1.3 + phase) + 0.5 * amp * np.sin(xn * 2 * np.pi * 3.1 + phase * 2))
        a = np.clip(yy - edge[None, :] + 0.5, 0, 1)[..., None]
        img = img * (1 - a) + bot[None, None, :] * shade * a

    # pine trees along the hills, thicker at the sides so the middle stays open
    tree_col = bot * 0.1
    for _ in range(int(rng.integers(8, 13))):
        side = rng.random()
        tx = (rng.uniform(0.0, 0.3) if side < 0.5 else rng.uniform(0.7, 1.0)) * w
        th = rng.uniform(110, 240)
        base_y = h * rng.uniform(0.9, 0.97)
        draw_pine(img, tx, base_y, th, tree_col)

    # fireflies
    for _ in range(int(rng.integers(14, 22))):
        fx, fy = rng.uniform(0.04, 0.96) * w, rng.uniform(0.5, 0.86) * h
        soft_blob(img, fx, fy, 22, 22, np.array((255, 226, 130), float), 0.22)
        soft_blob(img, fx, fy, rng.uniform(2.2, 3.6), rng.uniform(2.2, 3.6), np.array((255, 244, 190), float), 0.95)

    # soft vignette
    v = 1 - 0.28 * (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 2
    img = img * v[..., None]

    write_png(path, np.clip(img, 0, 255).astype(np.uint8))
