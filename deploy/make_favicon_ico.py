"""Render static/favicon.ico from the candlestick favicon design.

Why an .ico at all, when static/img/favicon.svg already exists: non-HTML
responses carry no <link rel="icon">, so when a browser lands on a bare file
URL — /algo-t.apk being the one people actually get sent — it falls back to
/favicon.ico at the origin root. Without this file that request 404s and the
tab keeps whatever icon it had cached.

Geometry is the same 64-unit grid as static/img/favicon.svg and as the launcher
icons in /home/ubuntu/algo-t-apk/make_icons.py. All three are synced by hand; if
the favicon changes, change all three.

Usage:  python3 deploy/make_favicon_ico.py
"""
from PIL import Image, ImageDraw

SS = 8  # supersample, then LANCZOS down — matters most for the 16px frame
SIZES = [(16, 16), (32, 32), (48, 48), (64, 64)]
OUT = "/var/www/Algo-t/static/favicon.ico"

# Favicon geometry, in its 64-unit viewBox.
#   body: (x, y, w, h) rects with rx=2      wick: (cx, y0, y1) strokes
BODIES = [(14, 38, 9, 11), (28, 28, 9, 14), (42, 16, 9, 16)]
WICKS = [(18.5, 34, 52), (32.5, 24, 46), (46.5, 12, 36)]
BODY_R = 2
WICK_W = 3

BG = (10, 15, 26, 255)            # #0a0f1a
STOPS = [(0.00, (96, 165, 250)),  # #60a5fa
         (0.50, (34, 211, 238)),  # #22d3ee
         (1.00, (167, 139, 250))] # #a78bfa


def grad_color(t):
    for i in range(len(STOPS) - 1):
        t0, c0 = STOPS[i]
        t1, c1 = STOPS[i + 1]
        if t <= t1:
            f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            return tuple(round(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
    return STOPS[-1][1]


def gradient(size):
    """Bottom-left -> top-right, matching the SVG's x1=0 y1=64 x2=64 y2=0.

    Projecting onto that axis reduces to t = (x - y + 64) / 128 in grid units,
    which in pixels is ((x - y) / (size - 1) + 1) / 2.
    """
    img = Image.new("RGB", (size, size))
    px = img.load()
    span = max(1, size - 1)
    for y in range(size):
        for x in range(size):
            px[x, y] = grad_color(((x - y) / span + 1) / 2)
    return img


def render(size):
    S = size * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, S - 1, S - 1], radius=int(14 / 64 * S), fill=BG)

    def at(v):
        return (v / 64.0) * S

    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)

    # Wicks. stroke-linecap="round" extends a stroke half its width past each
    # endpoint, so the rounded rect runs from y0 - w/2 to y1 + w/2.
    w = at(WICK_W)
    for cx, y0, y1 in WICKS:
        md.rounded_rectangle([at(cx) - w / 2, at(y0) - w / 2,
                              at(cx) + w / 2, at(y1) + w / 2],
                             radius=w / 2, fill=255)

    for x, y, bw, bh in BODIES:
        md.rounded_rectangle([at(x), at(y), at(x + bw), at(y + bh)],
                             radius=at(BODY_R), fill=255)

    img.paste(gradient(S).convert("RGBA"), (0, 0), mask)
    return img.resize((size, size), Image.LANCZOS)


# Pillow's ICO writer resamples a single source image; rendering each frame at
# its own supersampled size instead keeps the 16px wicks from disappearing.
frames = [render(w) for w, _ in SIZES]
frames[-1].save(OUT, format="ICO", sizes=SIZES,
                append_images=frames[:-1])
print(f"wrote {OUT}: " + ", ".join(f"{w}x{h}" for w, h in SIZES))
