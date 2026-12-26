"""Geometry and texture kit for the hillside house (Blender 5, headless)."""

import math
import os
import random

import bpy  # noqa: E402  (must come before bmesh)
import bmesh  # noqa: E402
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw

# Set by export_overte.py before building: fewer triangles, same shapes.
LITE = False

TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tex")
os.makedirs(TEX, exist_ok=True)
RNG = random.Random(7)
NP = np.random.default_rng(7)


# ---------------------------------------------------------------- textures
def noise(n, beta, sx=1.0, sy=1.0):
    """Tileable 1/f noise in 0..1; sx/sy stretch it."""
    fx = np.fft.fftfreq(n)[None, :] * n * sx
    fy = np.fft.fftfreq(n)[:, None] * n * sy
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    spec = (NP.normal(size=(n, n)) + 1j * NP.normal(size=(n, n))) / f**beta
    spec[0, 0] = 0
    a = np.fft.ifft2(spec).real
    lo, hi = np.percentile(a, [1, 99])
    return np.clip((a - lo) / (hi - lo), 0, 1)


def mix(a, b, t):
    return (
        np.asarray(a)[None, None, :] * (1 - t[..., None])
        + np.asarray(b)[None, None, :] * t[..., None]
    )


def save_rgb(name, a, q=88):
    p = f"{TEX}/{name}.jpg"
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(p, quality=q)
    return p


def save_normal(name, h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-dx, dy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return save_rgb(name, n * 0.5 + 0.5, 90)


def voronoi(n, k, aspect=1.0):
    """Tileable cells: (cell id, distance to nearest border)."""
    pts = NP.random((k, 2)) * n
    yy, xx = np.mgrid[0:n, 0:n]
    d = np.full((k * 1, n, n), 1e9, dtype=np.float32)
    for i, (px, py) in enumerate(pts):
        ddx = np.abs(xx - px)
        ddy = np.abs(yy - py)
        ddx = np.minimum(ddx, n - ddx)
        ddy = np.minimum(ddy, n - ddy) * aspect
        d[i] = np.sqrt(ddx**2 + ddy**2)
    s = np.sort(d, axis=0)
    return np.argmin(d, axis=0), s[1] - s[0]


def make_textures():
    out = {}
    n = 512
    for k, (a, b) in {
        "stoneA": ((0.42, 0.37, 0.30), (0.63, 0.56, 0.45)),
        "stoneB": ((0.33, 0.31, 0.27), (0.50, 0.46, 0.39)),
        "stoneC": ((0.50, 0.42, 0.31), (0.70, 0.61, 0.46)),
    }.items():
        h = 0.6 * noise(n, 1.3, 0.5, 1.6) + 0.4 * noise(n, 0.7)
        out[k] = save_rgb(k, mix(a, b, h))
    hr = 0.6 * noise(n, 1.3, 0.6, 1.8) + 0.4 * noise(n, 0.6)
    out["rock"] = save_rgb("rock", mix((0.13, 0.125, 0.105), (0.37, 0.34, 0.28), hr))
    out["stoneN"] = save_normal("stoneN", 0.6 * noise(n, 1.4, 0.5, 1.8) + 0.4 * noise(n, 0.9), 3.0)

    n = 1024
    ids, edge = voronoi(n, 26, 1.35)
    tone = NP.random(26)[ids]
    g = noise(n, 1.2)
    base = mix((0.24, 0.21, 0.18), (0.44, 0.38, 0.30), 0.65 * tone + 0.35 * g)
    grout = np.clip(edge / 9, 0, 1)
    out["flag"] = save_rgb(
        "flag",
        mix((0.12, 0.11, 0.10), (0.12, 0.11, 0.10), g) * (1 - grout[..., None])
        + base * grout[..., None],
    )
    out["flagN"] = save_normal("flagN", np.clip(edge / 14, 0, 1) * 0.8 + g * 0.25, 4.0)

    n = 512
    for k, (a, b) in {
        "walnut": ((0.13, 0.065, 0.035), (0.33, 0.18, 0.095)),
        "cypress": ((0.42, 0.24, 0.115), (0.64, 0.41, 0.22)),
        "oak": ((0.45, 0.30, 0.17), (0.62, 0.45, 0.27)),
    }.items():
        gr = noise(n, 1.1, 6.0, 0.35)
        rings = 0.5 + 0.5 * np.sin(30 * noise(n, 2.2, 5.0, 0.6))
        out[k] = save_rgb(k, mix(a, b, 0.7 * gr + 0.3 * rings))
    c = 0.7 * noise(n, 1.6) + 0.3 * noise(n, 0.5)
    out["concrete"] = save_rgb("concrete", mix((0.70, 0.56, 0.40), (0.82, 0.69, 0.52), c))
    out["plaster"] = save_rgb("plaster", mix((0.80, 0.74, 0.63), (0.88, 0.83, 0.73), c))

    # forest floor: litter over soil, with leaves painted on (wrapped)
    n = 1024
    s = noise(n, 1.2)
    im = Image.fromarray((mix((0.13, 0.10, 0.06), (0.27, 0.22, 0.12), s) * 255).astype(np.uint8))
    dr = ImageDraw.Draw(im)
    pal = [
        (150, 84, 30),
        (120, 66, 28),
        (170, 116, 40),
        (92, 74, 34),
        (76, 88, 36),
        (134, 48, 24),
        (104, 84, 48),
    ]
    for _ in range(5200):
        x, y = RNG.random() * n, RNG.random() * n
        r, an = RNG.uniform(5, 12), RNG.random() * 6.28
        sh = RNG.uniform(0.55, 1.05)
        col = tuple(int(v * sh) for v in RNG.choice(pal))
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                if -20 < x + ox < n + 20 and -20 < y + oy < n + 20:
                    p = [
                        (x + ox + math.cos(an + t) * r * k, y + oy + math.sin(an + t) * r * k)
                        for t, k in ((0, 1.1), (0.9, 0.5), (3.14, 0.9), (5.4, 0.5))
                    ]
                    dr.polygon(p, fill=col)
    im.save(f"{TEX}/litter.jpg", quality=86)
    out["litter"] = f"{TEX}/litter.jpg"
    m = noise(n, 0.9)
    out["moss"] = save_rgb("moss", mix((0.07, 0.10, 0.03), (0.22, 0.27, 0.08), m), 82)

    n = 512
    b = noise(n, 1.1, 0.5, 4.0)
    out["bark"] = save_rgb("bark", mix((0.12, 0.10, 0.08), (0.36, 0.31, 0.26), b))
    # woven fabrics
    yy, xx = np.mgrid[0:256, 0:256]
    weave = (
        0.5 + 0.25 * np.sin(xx * math.tau / 8) * np.sin(yy * math.tau / 8) + 0.25 * noise(256, 0.4)
    )
    out["weaveN"] = save_normal("weaveN", weave, 1.5)
    for k, c0 in {
        "rust": (0.62, 0.22, 0.09),
        "ochre": (0.76, 0.50, 0.13),
        "cream": (0.83, 0.76, 0.62),
        "teal": (0.09, 0.29, 0.30),
        "olive": (0.29, 0.31, 0.12),
        "wine": (0.32, 0.06, 0.06),
        "char": (0.10, 0.10, 0.11),
    }.items():
        c0 = np.array(c0)
        out[k] = save_rgb(k, mix(c0 * 0.62, np.minimum(c0 * 1.12, 1), np.clip(weave, 0, 1)))

    out["rug"] = rug()
    out["art"] = art()
    for k, pals in {
        "leafG": [(70, 104, 34), (92, 126, 42), (54, 84, 30), (116, 138, 48)],
        "leafY": [(206, 150, 38), (188, 118, 28), (222, 176, 62), (150, 126, 44)],
        "leafR": [(172, 66, 24), (196, 92, 30), (146, 44, 22), (206, 122, 40)],
    }.items():
        out[k] = leaves(k, pals)
    out["needle"] = needles()
    h = noise(512, 1.5, 1.0, 1.0)
    out["waterN"] = save_normal("waterN", h, 5.0)
    f = noise(512, 0.75, 1.0, 14.0)
    f2 = noise(512, 1.0)
    u = np.linspace(0, 1, 512)[None, :]
    a = np.clip((0.75 * f + 0.25 * f2 - 0.34) * 2.6, 0, 1) * np.clip(np.minimum(u, 1 - u) * 6, 0, 1)
    yy, xx = np.mgrid[-1:1:512j, -1:1:512j]
    b = np.clip((f2 - 0.35) * 2.2, 0, 1) * np.clip(1.15 - np.hypot(xx, yy) * 1.15, 0, 1)
    Image.fromarray(
        (
            np.dstack([np.full_like(b, 0.93), np.full_like(b, 0.96), np.ones_like(b), b]) * 255
        ).astype(np.uint8),
        "RGBA",
    ).save(f"{TEX}/froth_foam.png")
    out["froth"] = f"{TEX}/froth_foam.png"
    rgba = np.dstack([np.full_like(a, 0.93), np.full_like(a, 0.96), np.ones_like(a), 0.9 * a])
    Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").save(f"{TEX}/foam.png")
    out["foam"] = f"{TEX}/foam.png"
    return out


def rug():
    W, H = 1024, 720
    im = Image.new("RGB", (W, H), (196, 172, 132))
    d = ImageDraw.Draw(im)
    cols = [(150, 52, 26), (188, 128, 40), (40, 74, 72), (66, 44, 30), (222, 204, 168)]
    r = random.Random(5)
    x = 30
    while x < W - 40:
        w = r.choice([18, 30, 46, 74, 96])
        y = 30
        while y < H - 40:
            h = r.choice([40, 80, 130, 210])
            c = r.choice(cols)
            if r.random() < 0.62:
                d.rectangle([x, y, min(x + w - 7, W - 34), min(y + h - 7, H - 34)], fill=c)
            y += h
        x += w
    for cx, cy, rad in ((300, 260, 118), (690, 470, 150), (800, 180, 62)):
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=cols[(cx // 100) % 3])
        d.ellipse(
            [cx - rad * 0.62, cy - rad * 0.62, cx + rad * 0.62, cy + rad * 0.62],
            fill=(222, 204, 168),
        )
        d.ellipse(
            [cx - rad * 0.3, cy - rad * 0.3, cx + rad * 0.3, cy + rad * 0.3], fill=(66, 44, 30)
        )
    a = np.asarray(im).astype(float) / 255
    g = NP.normal(0, 0.035, a.shape[:2])
    return save_rgb("rug", a + g[..., None])


def art():
    im = Image.new("RGB", (640, 480), (226, 212, 184))
    d = ImageDraw.Draw(im)
    for i, (y, c) in enumerate(
        [(300, (120, 132, 92)), (340, (84, 104, 78)), (385, (176, 118, 52)), (430, (92, 54, 34))]
    ):
        pts = (
            [(0, 480)]
            + [
                (x, y + 34 * math.sin(x / 90 + i * 1.9) + 14 * math.sin(x / 31 + i))
                for x in range(0, 641, 8)
            ]
            + [(640, 480)]
        )
        d.polygon(pts, fill=c)
    d.ellipse([400, 70, 540, 210], fill=(190, 72, 34))
    p = f"{TEX}/art.jpg"
    im.save(p, quality=90)
    return p


def leaves(name, pal):
    n = 512
    im = Image.new(
        "RGBA", (n * 2, n * 2), (*[int(np.mean([p[i] for p in pal])) for i in range(3)], 0)
    )
    d = ImageDraw.Draw(im)
    twigs = [(RNG.random() * 6.28, RNG.uniform(0.45, 0.9)) for _ in range(11)]
    for _ in range(430):
        # leaves gather along twigs, so the outline is ragged instead of a disc
        ta, tl = RNG.choice(twigs)
        r = RNG.random() ** 0.8 * n * tl
        a = ta + RNG.gauss(0, 0.16)
        x, y = n + math.cos(a) * r, n + math.sin(a) * r
        s, an, sh = RNG.uniform(24, 44), RNG.random() * 6.28, RNG.uniform(0.6, 1.1)
        c = tuple(min(255, int(v * sh)) for v in RNG.choice(pal))
        shape = [
            (1.0, 0),
            (0.45, 0.42),
            (0, 0.5),
            (-0.5, 0.3),
            (-0.8, 0),
            (-0.5, -0.3),
            (0, -0.5),
            (0.45, -0.42),
        ]
        d.polygon(
            [
                (
                    x + s * (u * math.cos(an) - v * math.sin(an)),
                    y + s * (u * math.sin(an) + v * math.cos(an)),
                )
                for u, v in shape
            ],
            fill=(*c, 255),
        )
    im = im.resize((n, n), Image.LANCZOS)
    p = f"{TEX}/{name}.png"
    im.save(p)
    return p


def needles():
    n = 512
    im = Image.new("RGBA", (n, n), (40, 62, 34, 0))
    d = ImageDraw.Draw(im)
    d.line([(6, n / 2), (n - 6, n / 2)], fill=(70, 54, 36, 255), width=7)
    for i in range(15):
        x = 14 + i * 32
        L = (n * 0.46) * (1 - (i / 15.5) ** 1.6)
        for s in (-1, 1):
            ex, ey = x + L * 0.55, n / 2 + s * L
            d.line([(x, n / 2), (ex, ey)], fill=(66, 54, 34, 255), width=3)
            for k in range(int(L / 9)):
                t = k * 9 / max(L, 1)
                px, py = x + (ex - x) * t, n / 2 + (ey - n / 2) * t
                c = RNG.choice([(44, 74, 38), (34, 60, 32), (60, 90, 44)])
                for q in (-1, 1):
                    d.line([(px, py), (px + 13, py + q * 11)], fill=(*c, 255), width=5)
    p = f"{TEX}/needle.png"
    im.save(p)
    return p


# ---------------------------------------------------------------- materials
SOLIDS: dict[str, list[tuple[float, ...]]] = {}
MATS: dict[str, bpy.types.Material] = {}
TILE: dict[str, float] = {}
GRAIN = {"walnut", "cypress", "oak"}


def material(
    name,
    color=None,
    tex=None,
    normal=None,
    rough=0.8,
    metal=0.0,
    tile=1.0,
    alpha=None,
    emit=0.0,
    nstr=1.0,
    cutout=False,
    double=False,
):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if color:
        b.inputs["Base Color"].default_value = (*color, 1)
    if tex:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(tex, check_existing=True)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if cutout:
            # round() is what the glTF exporter reads as alphaMode MASK
            r = nt.nodes.new("ShaderNodeMath")
            r.operation = "ROUND"
            nt.links.new(t.outputs["Alpha"], r.inputs[0])
            nt.links.new(r.outputs[0], b.inputs["Alpha"])
        elif tex.endswith("foam.png"):
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if normal:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(normal, check_existing=True)
        t.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstr
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
    if emit:
        b.inputs["Emission Color"].default_value = (*(color or (1, 1, 1)), 1)
        b.inputs["Emission Strength"].default_value = emit
    m.use_backface_culling = not (cutout or double or alpha is not None)
    MATS[name] = m
    TILE[name] = tile
    return m


def make_materials(T):
    for k in "ABC":
        material(f"stone{k}", tex=T[f"stone{k}"], normal=T["stoneN"], rough=0.92, tile=0.9)
    material("rock", tex=T["rock"], normal=T["stoneN"], rough=0.8, tile=1.6)
    material("flag", tex=T["flag"], normal=T["flagN"], rough=0.38, tile=3.2, nstr=0.6)
    material("walnut", tex=T["walnut"], rough=0.42, tile=1.3)
    material("cypress", tex=T["cypress"], rough=0.5, tile=1.5)
    material("oak", tex=T["oak"], rough=0.45, tile=1.4)
    material("concrete", tex=T["concrete"], rough=0.85, tile=3.0)
    material("plaster", tex=T["plaster"], rough=0.9, tile=3.0)
    material("steel", color=(0.30, 0.045, 0.025), rough=0.45)
    material("iron", color=(0.03, 0.03, 0.03), rough=0.55, metal=0.6)
    material("brass", color=(0.72, 0.50, 0.20), rough=0.3, metal=1.0)
    material("glass", color=(0.75, 0.86, 0.84), rough=0.03, alpha=0.14)
    material("litter", tex=T["litter"], rough=1.0, tile=3.5)
    material("moss", tex=T["moss"], rough=1.0, tile=2.5)
    material("bark", tex=T["bark"], rough=1.0, tile=1.2)
    for k in ("rust", "ochre", "cream", "teal", "olive", "wine", "char"):
        material(k, tex=T[k], normal=T["weaveN"], rough=0.95, tile=0.35, nstr=0.6)
    material("rug", tex=T["rug"], normal=T["weaveN"], rough=1.0, nstr=0.3)
    material("art", tex=T["art"], rough=0.7)
    material("paper", color=(0.86, 0.82, 0.72), rough=0.9)
    material("lamp", color=(1.0, 0.78, 0.48), rough=0.8, emit=5.0)
    material("ember", color=(1.0, 0.30, 0.05), rough=0.9, emit=9.0)
    material("flame", color=(1.0, 0.48, 0.10), rough=0.9, emit=14.0, double=True)
    for k in ("leafG", "leafY", "leafR", "needle"):
        material(k, tex=T[k], rough=0.85, cutout=True)
    material(
        "water",
        color=(0.045, 0.085, 0.075),
        normal=T["waterN"],
        rough=0.06,
        tile=4.0,
        alpha=0.82,
        nstr=0.5,
    )
    material("froth", tex=T["froth"], rough=0.6, double=True)
    material("foam", tex=T["foam"], rough=0.6, tile=2.2, double=True)


# ---------------------------------------------------------------- mesh builder
class Mesh:
    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.slots: list[str] = []
        # Convex blocks (x0, x1, y0, y1, z0, z1) people should bump into; used for collision.
        self.solids: list[tuple[float, ...]] = []
        self.all_solid = False

    def slot(self, mat):
        if mat not in self.slots:
            self.slots.append(mat)
        return self.slots.index(mat)

    def _box_uv(self, faces, mat, grain=None, jitter=(0.0, 0.0)):
        t = TILE[mat]
        for f in faces:
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            u, v = [(1, 2), (0, 2), (0, 1)][ax]
            if grain is not None and v == grain:
                u, v = v, u
            for lp in f.loops:
                c = lp.vert.co
                lp[self.uv].uv = (c[u] / t + jitter[0], c[v] / t + jitter[1])

    def box(self, x0, x1, y0, y1, z0, z1, mat, bevel=0.0, seg=2, rot=None, skip=()):
        """Axis-aligned box in metres. rot = Matrix applied after the UVs."""
        if self.all_solid:
            self.solids.append((x0, x1, y0, y1, z0, z1))
        s = self.slot(mat)
        cs = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        vs = [self.bm.verts.new(c) for c in cs]
        quads = {
            "-x": (0, 1, 3, 2),
            "+x": (4, 6, 7, 5),
            "-y": (0, 4, 5, 1),
            "+y": (2, 3, 7, 6),
            "-z": (0, 2, 6, 4),
            "+z": (1, 5, 7, 3),
        }
        fs = [self.bm.faces.new([vs[i] for i in q]) for k, q in quads.items() if k not in skip]
        for f in fs:
            f.material_index = s
        if bevel:
            es = list({e for f in fs for e in f.edges})
            r = bmesh.ops.bevel(
                self.bm,
                geom=es,
                offset=bevel,
                segments=seg,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            fs = list(
                {f for v in r["verts"] if v.is_valid for f in v.link_faces}
                | {f for f in fs if f.is_valid}
            )
            vs = list({v for f in fs for v in f.verts})
        for f in fs:
            f.normal_update()
            f.material_index = s
            f.smooth = bool(bevel)
        g = None
        j = (0.0, 0.0)
        if mat in GRAIN:
            d = (x1 - x0, y1 - y0, z1 - z0)
            g = max(range(3), key=lambda i: d[i])
            j = (RNG.random(), RNG.random())
        self._box_uv(fs, mat, g, j)
        if rot is not None:
            for v in vs:
                v.co = rot @ v.co
        return vs

    def cyl(self, p0, p1, r0, r1, mat, seg=12, cap=True, smooth=True):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        L = d.length
        q = d.to_track_quat("Z", "Y").to_matrix()
        s = self.slot(mat)
        t = TILE[mat]
        rings = [
            [
                self.bm.verts.new(p + q @ Vector((math.cos(a) * r, math.sin(a) * r, 0)))
                for a in [i * math.tau / seg for i in range(seg)]
            ]
            for p, r in ((p0, r0), (p1, r1))
        ]
        rep = max(1, round(math.tau * max(r0, r1) / t))
        for i in range(seg):
            k = (i + 1) % seg
            f = self.bm.faces.new((rings[0][i], rings[0][k], rings[1][k], rings[1][i]))
            f.material_index = s
            f.smooth = smooth
            for lp, uv in zip(
                f.loops,
                (
                    (i / seg * rep, 0),
                    ((i + 1) / seg * rep, 0),
                    ((i + 1) / seg * rep, L / t),
                    (i / seg * rep, L / t),
                ),
            ):
                lp[self.uv].uv = uv
        if cap:
            for ring, flip in ((rings[0], True), (rings[1], False)):
                f = self.bm.faces.new(ring[::-1] if flip else ring)
                f.material_index = s
                f.normal_update()
                self._box_uv([f], mat)

    def ball(self, c, r, mat, sub=2, noise_amp=0.0, seed=0, flat=False):
        r = Vector(r if hasattr(r, "__len__") else (r, r, r))
        geo = bmesh.ops.create_icosphere(self.bm, subdivisions=sub, radius=1)
        vs = geo["verts"]
        rr = random.Random(seed)
        ph = [
            (
                Vector((rr.uniform(-1, 1), rr.uniform(-1, 1), rr.uniform(-1, 1)))
                * rr.uniform(1.2, 3.4),
                rr.random() * 6,
            )
            for _ in range(7)
        ]
        for v in vs:
            k = 1 + noise_amp * sum(math.sin(v.co.dot(a) + b) for a, b in ph) / 3
            v.co = Vector(c) + Vector((v.co.x * r.x, v.co.y * r.y, v.co.z * r.z)) * k
        fs = list({f for v in vs for f in v.link_faces})
        s = self.slot(mat)
        for f in fs:
            f.normal_update()
            f.material_index = s
            f.smooth = not flat
        self._box_uv(fs, mat)
        return vs

    def rock(self, c, r, mat, seed=0):
        """Broken, slabby boulder: a sphere cut by random planes."""
        rr = random.Random(seed)
        vs = bmesh.ops.create_icosphere(self.bm, subdivisions=2 if LITE else 3, radius=1)["verts"]
        pl = [
            (
                Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 0.8))).normalized(),
                rr.uniform(0.5, 0.85),
            )
            for _ in range(11)
        ] + [
            (
                Vector((rr.uniform(-0.2, 0.2), rr.uniform(-0.2, 0.2), 1)).normalized(),
                rr.uniform(0.4, 0.65),
            )
        ]
        ang = Matrix.Rotation(rr.random() * 6.28, 3, "Z")
        for v in vs:
            p = v.co.copy()
            for n, d in pl:
                e = p.dot(n) - d
                if e > 0:
                    p -= n * e
            p *= 1 + 0.03 * math.sin(v.co.x * 9 + seed) * math.cos(v.co.y * 8)
            v.co = Vector(c) + ang @ Vector((p.x * r[0], p.y * r[1], p.z * r[2]))
        fs = list({f for v in vs for f in v.link_faces})
        for f in fs:
            f.normal_update()
            f.material_index = self.slot(mat)
        for e in {e for f in fs for e in f.edges}:
            e.smooth = e.calc_face_angle(0) < 0.35
        for f in fs:
            f.smooth = True
        self._box_uv(fs, mat)

    def quad(self, pts, mat, uvs=((0, 0), (1, 0), (1, 1), (0, 1)), smooth=False):
        f = self.bm.faces.new([self.bm.verts.new(p) for p in pts])
        f.material_index = self.slot(mat)
        f.smooth = smooth
        for lp, uv in zip(f.loops, uvs):
            lp[self.uv].uv = uv
        return f

    def stone(self, x0, x1, y0, y1, z0, z1, seed=0, sides="nesw", out=0.05, inset=0.08):
        """Rubble-ledge masonry: a core box faced with courses of thin, uneven stones."""
        self.solids.append((x0, x1, y0, y1, z0, z1))
        r = random.Random(f"{x0},{y0},{z0},{seed}")
        self.box(x0 + inset, x1 - inset, y0 + inset, y1 - inset, z0, z1, "stoneB")
        z = z0
        while z < z1 - 0.01:
            h = min(r.choice((0.07, 0.09, 0.11, 0.13, 0.17)), z1 - z)
            if z1 - z - h < 0.05:
                h = z1 - z
            for side in sides:
                along_x = side in "ns"
                a, b = (x0, x1) if along_x else (y0, y1)
                p = a - r.uniform(0, 0.03)
                while p < b - 0.01:
                    L = min(r.uniform(0.28, 1.05), b - p)
                    if b - p - L < 0.2:
                        L = b - p
                    o = r.choice((0.0, 0.01, 0.02, 0.03, out)) if h < 0.15 else 0.01
                    m = r.choice(("stoneA", "stoneA", "stoneB", "stoneC"))
                    g = 0.006
                    lo, hi, zz0, zz1 = p + g, p + L - g, z + g, z + h - g
                    if side == "s":
                        self.box(lo, hi, y0 - o, y0 + inset + 0.02, zz0, zz1, m, skip=("+y",))
                    elif side == "n":
                        self.box(lo, hi, y1 - inset - 0.02, y1 + o, zz0, zz1, m, skip=("-y",))
                    elif side == "w":
                        self.box(x0 - o, x0 + inset + 0.02, lo, hi, zz0, zz1, m, skip=("+x",))
                    else:
                        self.box(x1 - inset - 0.02, x1 + o, lo, hi, zz0, zz1, m, skip=("-x",))
                    p += L
            z += h

    def finish(self, coll=None):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for s in self.slots:
            me.materials.append(MATS[s])
        ob = bpy.data.objects.new(self.name, me)
        SOLIDS[self.name] = self.solids
        (coll or bpy.context.scene.collection).objects.link(ob)
        return ob


def rz(deg, at=(0, 0, 0)):
    return (
        Matrix.Translation(Vector(at))
        @ Matrix.Rotation(math.radians(deg), 4, "Z")
        @ Matrix.Translation(-Vector(at))
    )


def rx(deg, at=(0, 0, 0)):
    return (
        Matrix.Translation(Vector(at))
        @ Matrix.Rotation(math.radians(deg), 4, "X")
        @ Matrix.Translation(-Vector(at))
    )


def ry(deg, at=(0, 0, 0)):
    return (
        Matrix.Translation(Vector(at))
        @ Matrix.Rotation(math.radians(deg), 4, "Y")
        @ Matrix.Translation(-Vector(at))
    )
