"""Hillside house over a stream: an original design in the organic mid-century manner.

Metres, Z up, front (downhill) is -Y, living-room floor at z = 0.
Run:  python house.py --shots hero,living --size 960x540 --samples 48
or inside Blender:  blender -b -P house.py -- --shots hero
"""

import argparse
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (must come before bmesh)
import kit  # noqa: E402
import numpy as np  # noqa: E402
from kit import Mesh, rx, ry, rz  # noqa: E402
from mathutils import Vector  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ terrain
PATH = np.array(
    [
        (40, 12),
        (28, 4),
        (18, -0.5),
        (8, -3.5),
        (2, -5.2),
        (-1, -7),
        (-6, -11),
        (-14, -18),
        (-24, -27),
        (-36, -40),
    ],
    float,
)


def _smooth(p, it=3):
    for _ in range(it):
        q = [p[0]]
        for a, b in zip(p[:-1], p[1:]):
            q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        p = np.array(q + [p[-1]])
    return p


SP = _smooth(PATH)
SEG = np.linalg.norm(np.diff(SP, axis=0), axis=1)
SS = np.concatenate([[0], np.cumsum(SEG)])


def nearest(x, y):
    """(arc length, signed distance; positive = north/house side) for arrays."""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    best, bs, sg = np.full(x.shape, 1e9), np.zeros(x.shape), np.ones(x.shape)
    for i in range(len(SP) - 1):
        a, d, L = SP[i], SP[i + 1] - SP[i], SEG[i]
        t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / L**2, 0, 1)
        px, py = a[0] + t * d[0], a[1] + t * d[1]
        r = np.hypot(x - px, y - py)
        cross = d[0] * (y - a[1]) - d[1] * (x - a[0])
        m = r < best
        best = np.where(m, r, best)
        bs = np.where(m, SS[i] + t * L, bs)
        sg = np.where(m, np.where(cross < 0, 1.0, -1.0), sg)
    return bs, best * sg


S1 = float(nearest(-0.6, -6.7)[0][0])  # first fall, just in front of the terrace
S2 = float(nearest(-6.5, -11.4)[0][0])  # second fall
D1, D2 = 2.5, 1.5


def sstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def level(s, w):
    return -2.9 - 0.02 * (s - S1) - D1 * sstep((s - S1) / w + 0.5) - D2 * sstep((s - S2) / w + 0.5)


def lumps(x, y):
    return (
        0.5 * np.sin(x * 0.31 + 1.3) * np.cos(y * 0.27)
        + 0.28 * np.sin(x * 0.83 + y * 0.61)
        + 0.13 * np.sin(x * 1.9 - y * 1.3)
    )


def ground(x, y):
    s, d = nearest(x, y)
    a = np.abs(d)
    k = sstep((a - 2.5) / 5)
    base = level(s, 0.5) * (1 - k) + level(s, 13.0) * k
    r = np.maximum(a - 2.1, 0)
    north = 0.50 * r + 0.55 * sstep(r / 1.4)
    south = 0.20 * r + 0.45 * sstep(r / 1.2)
    h = base - 0.55 + np.where(d > 0, north, south) + 0.35 * sstep(a / 2.4)
    h = h + lumps(x, y) * sstep((a - 1.5) / 4) * 0.9
    # keep the hill out of the rooms
    inside = (
        sstep((x + 8.2) / 1.2)
        * sstep((7.2 - x) / 1.2)
        * sstep((y + 3) / 1.0)
        * sstep((7.6 - y) / 0.8)
    )
    return h * (1 - inside) + np.minimum(h, -0.5) * inside


def gz(x, y):
    return float(ground(x, y)[0])


def build_terrain():
    n = 170 if kit.LITE else 330
    reach = 78 if kit.LITE else 46
    ax = np.linspace(-1, 1, n)
    cx = reach * (
        (0.28 * ax + 0.72 * ax**3) if kit.LITE else (0.45 * ax + 0.55 * ax**3)
    )  # finer near the house
    X, Y = np.meshgrid(cx, cx + 0.0)
    H = ground(X.ravel(), Y.ravel()).reshape(X.shape)
    s, d = nearest(X.ravel(), Y.ravel())
    d = np.abs(d).reshape(X.shape)
    m = Mesh("Terrain")
    vs = [[m.bm.verts.new((X[j, i], Y[j, i], H[j, i])) for i in range(n)] for j in range(n)]
    lit, moss, st = m.slot("litter"), m.slot("moss"), m.slot("rock")
    rr = random.Random(3)
    for j in range(n - 1):
        for i in range(n - 1):
            f = m.bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
            f.smooth = True
            dd = d[j, i] + 0.5 * math.sin(X[j, i] * 1.7) + rr.uniform(-0.3, 0.3)
            f.material_index = st if dd < 2.3 else (moss if dd < 4.3 else lit)
            t = kit.TILE[m.slots[f.material_index]]
            for lp in f.loops:
                c = lp.vert.co
                lp[m.uv].uv = (c.x / t, (c.y + 0.5 * c.z) / t)
    return m.finish()


def build_stream():
    m = Mesh("Water")
    fo = Mesh("Foam")
    rows = []
    for s in np.arange(0.5, SS[-1] - 0.5, 0.35):
        i = min(int(np.searchsorted(SS, s)) - 1, len(SP) - 2)
        t = (s - SS[i]) / SEG[i]
        p = SP[i] + t * (SP[i + 1] - SP[i])
        q = (SP[i + 1] - SP[i]) / SEG[i]
        rows.append((s, p, np.array([-q[1], q[0]])))
    for part in ((0, S1), (S1, S2), (S2, 1e9)):
        prev = None
        for s, p, nrm in rows:
            if not part[0] - 0.15 <= s <= part[1] + 0.15:
                continue
            sc = min(max(s, part[0] + 0.3), part[1] - 0.3)
            z = float(level(sc, 0.5))
            cur = [m.bm.verts.new((*(p + nrm * w), z)) for w in (-2.7, -1.3, 0, 1.3, 2.7)]
            if prev:
                for k in range(4):
                    f = m.bm.faces.new((prev[k], cur[k], cur[k + 1], prev[k + 1]))
                    f.smooth = True
                    f.material_index = m.slot("water")
                    f.normal_update()
                    if f.normal.z < 0:
                        f.normal_flip()
                    for lp in f.loops:
                        lp[m.uv].uv = (lp.vert.co.x / 4, lp.vert.co.y / 4)
            prev = cur
    # falls: several overlapping curtains of uneven width
    rr = random.Random(4)
    for S, D in ((S1, D1), (S2, D2)):
        s, p, nrm = min(rows, key=lambda r: abs(r[0] - S))
        fwd = np.array([nrm[1], -nrm[0]])
        zt = float(level(S - 0.6, 0.5))
        w = -2.3
        while w < 2.3:
            ww = rr.uniform(0.5, 1.3)
            off, push = rr.uniform(-0.12, 0.12), rr.uniform(0.35, 0.6)
            if rr.random() < 0.22:
                w += ww * 0.5
                continue
            n, vo = 10, rr.random()
            ring = []
            for k in range(n + 1):
                t = k / n
                f = off - 0.35 + 0.35 * min(1, t * 4) + push * t**0.55
                z = zt + 0.03 - (D + 0.1) * max(0, t - 0.08) ** 1.5 / 0.92**1.5
                a, b = p + fwd * f + nrm * w, p + fwd * f + nrm * (w + ww)
                ring.append(((*a, z), (*b, z)))
            for k in range(n):
                v0, v1 = vo + k / n * D / 4, vo + (k + 1) / n * D / 4
                fo.quad(
                    [ring[k][0], ring[k][1], ring[k + 1][1], ring[k + 1][0]],
                    "foam",
                    ((0, v0), (1, v0), (1, v1), (0, v1)),
                    True,
                )
            w += ww * rr.uniform(0.28, 0.6)
        zb = float(level(S + 0.6, 0.5))
        for _ in range(16):
            a, b = rr.uniform(-2.2, 2.2), rr.uniform(0.2, 1.7)
            c = p + fwd * b + nrm * a
            r = rr.uniform(0.4, 0.95)
            z = zb + 0.02 + rr.random() * 0.03
            fo.quad(
                [
                    (c[0] - r, c[1] - r, z),
                    (c[0] + r, c[1] - r, z),
                    (c[0] + r, c[1] + r, z),
                    (c[0] - r, c[1] + r, z),
                ],
                "froth",
            )
    return m.finish(), fo.finish()


def build_rocks():
    m = Mesh("Rocks")
    rr = random.Random(11)
    # flat sandstone ledges at both falls and under the terrace
    for S, D in ((S1, D1), (S2, D2)):
        i = min(int(np.searchsorted(SS, S)) - 1, len(SP) - 2)
        q = (SP[i + 1] - SP[i]) / SEG[i]
        p, nrm = SP[i], np.array([-q[1], q[0]])
        ang = math.degrees(math.atan2(nrm[1], nrm[0]))
        zt = float(level(S - 0.6, 0.5))
        for layer in range(int(D / 0.42) + 1):
            z1 = zt - 0.03 - layer * 0.42
            w = -6.5
            while w < 6.0:
                L = rr.uniform(1.0, 2.6)
                out = -0.05 + rr.uniform(-0.2, 0.16) - (0.18 if layer % 2 else 0)
                c = p + nrm * (w + L / 2) + q * (out - 1.0)
                lift = 0.0 if abs(w + L / 2) < 2.4 else rr.uniform(0.1, 0.45)
                m.box(
                    c[0] - L / 2,
                    c[0] + L / 2,
                    c[1] - 1.1,
                    c[1] + 1.1,
                    z1 - 0.40,
                    z1 + lift,
                    "rock",
                    bevel=0.05,
                    seg=1,
                    rot=rz(ang + rr.uniform(-5, 5), (c[0], c[1], 0)),
                )
                w += L * 0.95
        for w0, f0, z0, sz in (
            (-1.55, 0.05, 0.0, 0.55),
            (0.75, -0.1, 0.02, 0.42),
            (2.35, 0.2, 0.05, 0.8),
            (-2.6, 0.2, 0.05, 0.9),
            (-0.7, 0.75, -D + 0.05, 0.6),
            (1.5, 0.9, -D + 0.1, 0.75),
            (-2.2, 1.0, -D + 0.1, 0.8),
            (0.35, 1.5, -D, 0.4),
        ):
            c = p + nrm * w0 + q * f0
            m.rock((c[0], c[1], zt + z0), (sz, sz * 0.85, sz * 0.6), "rock", int(w0 * 100 + D * 7))
    for k in range(170 if kit.LITE else 340):
        s = rr.uniform(4, SS[-1] - 4)
        i = min(int(np.searchsorted(SS, s)) - 1, len(SP) - 2)
        q = (SP[i + 1] - SP[i]) / SEG[i]
        side = rr.choice((-1, 1))
        off = side * (rr.uniform(1.7, 3.6) if k % 5 else rr.uniform(0.2, 1.6))
        p = SP[i] + np.array([-q[1], q[0]]) * off
        r = rr.uniform(0.25, 0.95) if k % 5 else rr.uniform(0.15, 0.4)
        z = gz(*p)
        if -8 < p[0] < 7 and -2.5 < p[1] < 8:
            continue
        m.rock(
            (p[0], p[1], z + r * 0.12),
            (r * rr.uniform(0.9, 1.5), r * rr.uniform(0.8, 1.2), r * rr.uniform(0.5, 0.8)),
            "rock" if rr.random() < 0.85 else "moss",
            k,
        )
    return m.finish()


# ------------------------------------------------------------------ house
def tray(m, x0, x1, y0, y1, top, par="swe", h=0.88, thick=0.42):
    """Cantilevered concrete terrace: slab with a rounded solid parapet, flagstone on top."""
    e = 0.06
    m.box(x0 + e, x1 - e, y0 + e, y1 - e, top - thick + 0.004, top - 0.02, "concrete")
    m.box(x0 + 0.2, x1 - 0.2, y0 + 0.2, y1 - 0.02, top - 0.03, top, "flag")
    t = 0.2
    if "s" in par:
        m.box(x0 + 0.004, x1 - 0.004, y0, y0 + t, top - thick, top + h, "concrete", 0.085, 3)
    if "n" in par:
        m.box(x0, x1, y1 - t, y1, top - thick, top + h, "concrete", 0.085, 3)
    if "w" in par:
        m.box(x0, x0 + t, y0 + 0.004, y1, top - thick, top + h, "concrete", 0.085, 3)
    if "e" in par:
        m.box(x1 - t, x1, y0 + 0.004, y1, top - thick, top + h, "concrete", 0.085, 3)


def glaze(m, g, a0, a1, fixed, z0, z1, axis="x", n=4, rows=(0.62,), door=None):
    """Red steel window band; `door` = bay index left open."""
    d, w = 0.035, 0.028
    for i in range(n):  # panes block people; the open door bay does not
        if i != door:
            u0, u1 = a0 + i * (a1 - a0) / n, a0 + (i + 1) * (a1 - a0) / n
            g.solids.append(
                (u0, u1, fixed - 0.05, fixed + 0.05, z0, z1)
                if axis == "x"
                else (fixed - 0.05, fixed + 0.05, u0, u1, z0, z1)
            )

    def bar(u0, u1, v0, v1, dd=d):
        if axis == "x":
            m.box(u0, u1, fixed - dd, fixed + dd, v0, v1, "steel")
        else:
            m.box(fixed - dd, fixed + dd, u0, u1, v0, v1, "steel")

    st = (a1 - a0) / n
    bar(a0, a1, z1 - 0.06, z1, 0.05)
    for i in range(n + 1):
        u = a0 + i * st
        bar(u - w, u + w, z0, z1)
    for i in range(n):
        u0, u1 = a0 + i * st, a0 + (i + 1) * st
        if door == i:
            continue
        bar(u0, u1, z0, z0 + 0.06, 0.05)
        for r in rows:
            zz = z0 + (z1 - z0) * r
            bar(u0, u1, zz - 0.016, zz + 0.016, 0.030)
        if axis == "x":
            g.box(u0, u1, fixed - 0.005, fixed + 0.005, z0, z1, "glass")
        else:
            g.box(fixed - 0.005, fixed + 0.005, u0, u1, z0, z1, "glass")


def build_house():
    st, co, wo, fr, gl = (
        Mesh("Stonework"),
        Mesh("Concrete"),
        Mesh("Woodwork"),
        Mesh("Windows"),
        Mesh("Glass"),
    )

    co.all_solid = True
    # chimney mass, with the hearth open to the living room
    X0, X1, Y0, Y1 = -2.7, 0.7, 2.6, 4.5
    st.stone(X0, X1, Y0, Y1, -3.2, 0.0, 1)
    st.stone(X0, -1.9, Y0, Y1, 0.0, 1.25, 2)
    st.stone(-0.1, X1, Y0, Y1, 0.0, 1.25, 3)
    st.stone(-1.9, -0.1, 3.7, Y1, 0.0, 1.25, 4, "ns")
    st.stone(X0, X1, Y0, Y1, 1.25, 9.3, 5)
    co.box(X0 - 0.15, X1 + 0.15, Y0 - 0.15, Y1 + 0.15, 9.3, 9.45, "concrete", 0.04, 2)
    fr.box(-1.95, -0.05, Y0 - 0.02, Y0 + 0.25, 1.17, 1.27, "iron")

    # walls that carry the terraces down to the rock
    st.stone(-7.3, -6.6, -1.6, 6.6, -4.6, 2.72, 6)
    st.stone(6.0, 6.6, 2.2, 6.6, -2.6, 2.72, 7)
    st.stone(-6.6, 6.0, 6.0, 6.6, -1.8, 2.72, 8)
    st.stone(-6.6, 6.0, -1.7, -1.2, -4.6, -0.4, 9, "s")
    for x, y0, zb in ((-5.6, -4.9, -5.6), (-1.0, -3.6, -4.6), (3.9, -4.2, -4.2)):
        st.stone(x, x + 0.75, y0, -1.2, zb, -0.42, 10)

    # level 1: living room floor and the big terrace over the water
    co.box(-7.0, 6.4, -1.8, 6.4, -0.42, -0.02, "concrete")
    co.box(-6.6, 6.0, -1.7, 6.0, -0.03, 0.0, "flag")
    tray(co, -7.6, 6.2, -7.1, -1.7, 0.0)
    tray(co, 6.0, 10.4, -3.4, 2.2, 0.0, "se")
    for a, b in ((6.0, 7.5), (9.2, 10.396)):
        co.box(a, b, 2.0, 2.196, -0.42, 0.88, "concrete", 0.085, 3)
    # the way in: a flagged path from the hillside through the gap
    co.box(7.5, 9.2, 2.1, 4.5, -0.9, -0.004, "flag", 0.03, 1)
    top, y = 0.0, 4.5
    for i in range(16):  # stone stair up the hillside, never more than 24 cm a step
        want = max(gz(8.35, y + 0.3) + 0.05, top)
        if want > top + 0.06:
            top += min(0.24, want - top)
        co.box(
            7.6 + 0.06 * (i % 3), 9.1 - 0.05 * (i % 2), y, y + 0.44, top - 0.6, top, "flag", 0.03, 1
        )
        y += 0.36
    # level 2 slab with a stair opening (x 4.4..5.9, y 0.6..5.4)
    for b in (
        (-7.4, 4.4, -2.7, 6.7),
        (5.9, 6.7, -2.7, 6.7),
        (4.4, 5.9, -2.7, 0.6),
        (4.4, 5.9, 5.4, 6.7),
    ):
        co.box(*b, 2.80, 3.08, "concrete")
        wo.box(
            max(b[0], -6.6), min(b[1], 6.0), max(b[2], -1.65), min(b[3], 6.0), 2.75, 2.80, "cypress"
        )
    co.box(-7.45, 2.3, -2.85, -2.65, 2.72, 3.12, "concrete", 0.08, 3)
    # upper terrace runs the other way and out past the west wall
    tray(co, -11.6, 2.4, -4.3, 0.6, 3.1, "sw", 0.82)
    co.box(-11.596, -7.4, 0.4, 0.604, 2.68, 3.916, "concrete", 0.085, 3)
    co.box(2.2, 2.4, -4.296, 0.6, 2.676, 3.916, "concrete", 0.085, 3)
    for b in ((-6.6, 4.4, 0.6, 6.2), (5.9, 6.0, 0.6, 6.2), (4.4, 5.9, 5.4, 6.2)):
        co.box(*b, 3.07, 3.10, "oak")
    co.box(2.4, 6.7, -2.7, 0.6, 3.07, 3.10, "flag")
    co.box(6.504, 6.704, -2.7, 0.6, 2.8, 3.916, "concrete", 0.085, 3)
    co.box(2.4, 6.7, -2.85, -2.65, 2.72, 3.92, "concrete", 0.085, 3)
    # trellis beams over the east terrace
    for y in np.arange(-3.0, 2.0, 0.85):
        co.box(6.5, 10.6, y, y + 0.16, 2.80, 3.04, "concrete", 0.03, 1)
    co.box(10.2, 10.4, -3.4, 2.2, 2.56, 2.80, "concrete", 0.03, 1)
    for y in (-3.25, 1.95):
        co.box(10.22, 10.38, y - 0.08, y + 0.08, 0.86, 2.56, "concrete")

    # upper room walls and roof
    st.stone(-6.6, -6.0, 0.6, 6.6, 3.08, 5.62, 12)
    st.stone(5.7, 6.3, 3.0, 6.6, 3.08, 5.62, 13)
    co.box(-6.0, 5.7, 6.2, 6.5, 3.08, 4.3, "plaster")
    co.box(-6.0, -4.0, 6.2, 6.5, 4.3, 5.62, "plaster")
    co.box(4.4, 5.7, 6.2, 6.5, 4.3, 5.62, "plaster")
    glaze(fr, gl, -4.0, 4.4, 6.35, 4.3, 5.62, "x", 7, ())
    # roof with a lantern around the chimney
    LX0, LX1, LY0, LY1 = -3.6, 2.2, 1.7, 5.4
    for b in (
        (-8.3, LX0, -1.0, 7.4),
        (LX1, 7.3, -1.0, 7.4),
        (LX0, LX1, -1.0, LY0),
        (LX0, LX1, LY1, 7.4),
    ):
        co.box(*b, 5.70, 5.95, "concrete")
        wo.box(b[0] + 0.1, b[1] - 0.0, b[2] + 0.1, b[3] - 0.0, 5.65, 5.70, "cypress")
    for b in (
        (-8.4, 7.4, -1.1, -0.9),
        (-8.4, 7.4, 7.3, 7.5),
        (-8.396, -8.2, -1.096, 7.496),
        (7.2, 7.396, -1.096, 7.496),
    ):
        co.box(*b, 5.62, 6.0, "concrete", 0.07, 3)
    for y, r in ((LY0, ()), (LY1, ())):
        glaze(fr, gl, LX0, LX1, y, 5.95, 6.95, "x", 6, r)
    for x in (LX0, LX1):
        glaze(fr, gl, LY0, LY1, x, 5.95, 6.95, "y", 4, ())
    for b in (
        (LX0 - 0.9, X0, LY0 - 0.9, LY1 + 0.9),
        (X1, LX1 + 0.9, LY0 - 0.9, LY1 + 0.9),
        (X0, X1, LY0 - 0.9, Y0),
        (X0, X1, Y1, LY1 + 0.9),
    ):
        co.box(*b, 7.00, 7.20, "concrete")
        wo.box(*b, 6.95, 7.00, "cypress")
    a, b, c, d = LX0 - 1.0, LX1 + 1.0, LY0 - 1.0, LY1 + 1.0
    for q in (
        (a, b, c, c + 0.2),
        (a, b, d - 0.2, d),
        (a + 0.004, a + 0.2, c + 0.004, d - 0.004),
        (b - 0.2, b - 0.004, c + 0.004, d - 0.004),
    ):
        co.box(*q, 6.93, 7.26, "concrete", 0.06, 3)

    # window walls
    glaze(fr, gl, -6.6, 6.0, -1.65, 0.0, 2.74, "x", 10, (0.36, 0.76), door=6)
    glaze(fr, gl, -1.65, 2.2, 6.0, 0.0, 2.74, "y", 4, (0.36, 0.76), door=1)
    glaze(fr, gl, -6.0, 5.7, 0.62, 3.1, 5.64, "x", 9, (0.36, 0.76), door=4)
    glaze(fr, gl, 0.62, 3.0, 5.72, 3.1, 5.64, "y", 3, (0.36, 0.76))

    # stair: open oak treads hung on thin steel rods
    n = 16
    for i in range(n):
        y = 0.65 + i * 0.29
        z = (i + 1) * 3.1 / n
        wo.box(4.55, 5.75, y, y + 0.31, z - 0.06, z, "oak", 0.012, 1)
        if i % 2 == 0:
            fr.cyl((4.6, y + 0.15, z), (4.6, y + 0.15, min(z + 2.2, 2.9)), 0.008, 0.008, "steel", 6)
    # rail round the opening upstairs
    for y in np.arange(0.7, 5.3, 0.46):
        fr.box(4.33, 4.36, y, y + 0.03, 3.1, 4.0, "steel")
    wo.box(4.30, 4.39, 0.65, 5.4, 4.0, 4.05, "walnut", 0.01, 1)
    return [m.finish() for m in (st, co, wo, fr, gl)]


# ------------------------------------------------------------------ interior
def cushion(m, x0, x1, y0, y1, z0, z1, mat, b=0.05, rot=None):
    m.box(x0, x1, y0, y1, z0, z1, mat, b, 3, rot)


def lounge_chair(m, x, y, yaw, mat):
    r = rz(yaw, (x, y, 0))
    for s in (-1, 1):
        for yy, h in ((-0.32, 0.52), (0.34, 0.46)):
            m.box(
                x + s * 0.36 - 0.022,
                x + s * 0.36 + 0.022,
                y + yy - 0.022,
                y + yy + 0.022,
                0,
                h,
                "walnut",
                0.008,
                1,
                r,
            )
        m.box(
            x + s * 0.36 - 0.045,
            x + s * 0.36 + 0.045,
            y - 0.40,
            y + 0.42,
            0.50,
            0.535,
            "walnut",
            0.012,
            2,
            r,
        )
        m.box(
            x + s * 0.36 - 0.018,
            x + s * 0.36 + 0.018,
            y - 0.34,
            y + 0.38,
            0.24,
            0.29,
            "walnut",
            0.006,
            1,
            r,
        )
    cushion(m, x - 0.31, x + 0.31, y - 0.36, y + 0.32, 0.27, 0.41, mat, 0.055, r)
    cushion(
        m,
        x - 0.31,
        x + 0.31,
        y + 0.24,
        y + 0.38,
        0.38,
        0.95,
        mat,
        0.055,
        r @ rx(-14, (x, y + 0.3, 0.4)),
    )


def dining_chair(m, x, y, yaw):
    r = rz(yaw, (x, y, 0))
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.box(
                x + sx * 0.19 - 0.016,
                x + sx * 0.19 + 0.016,
                y + sy * 0.19 - 0.016,
                y + sy * 0.19 + 0.016,
                0,
                0.44 if sy < 0 else 0.86,
                "walnut",
                rot=r,
            )
    cushion(m, x - 0.22, x + 0.22, y - 0.22, y + 0.21, 0.42, 0.48, "ochre", 0.02, r)
    m.box(x - 0.21, x + 0.21, y + 0.175, y + 0.205, 0.64, 0.84, "walnut", 0.01, 1, r)


def books(m, x0, x1, y0, z, hmax, rr):
    x = x0
    while x < x1 - 0.05:
        if rr.random() < 0.12:
            x += rr.uniform(0.08, 0.3)
            continue
        w, h = rr.uniform(0.018, 0.05), rr.uniform(0.6, 0.95) * hmax
        m.box(
            x,
            x + w,
            y0,
            y0 + rr.uniform(0.15, 0.2),
            z,
            z + h,
            rr.choice(("wine", "teal", "olive", "cream", "rust", "char", "ochre", "paper")),
        )
        x += w + 0.002


def plant(m, x, y, z, h, rr, pot="rust", mat="leafG"):
    m.cyl((x, y, z), (x, y, z + 0.32), 0.15, 0.2, pot, 16)
    for _ in range(int(16 * h)):
        a, el = rr.random() * 6.28, rr.uniform(0.3, 1.3)
        L = h * rr.uniform(0.5, 1.0)
        c = (
            Vector((x, y, z + 0.32))
            + Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
            * L
            * 0.6
        )
        card(m, c, 0.28 * h + 0.12, rr, mat)


def card(m, c, r, rr, mat, up=0.0):
    n = Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 1) + up)).normalized()
    t = n.orthogonal().normalized()
    b = n.cross(t)
    c = Vector(c)
    m.quad([c - t * r - b * r, c + t * r - b * r, c + t * r + b * r, c - t * r + b * r], mat)


def build_interior():
    f, so, li = Mesh("Furniture"), Mesh("Soft"), Mesh("Lamps")
    rr = random.Random(21)
    # hearth: raised slab, logs, embers, flames, natural boulder
    f.box(-3.0, 1.0, 1.55, 2.75, 0.0, 0.14, "flag", 0.03, 2)
    f.rock((0.72, 1.95, 0.16), (0.5, 0.42, 0.34), "rock", 3)
    li.box(-1.6, -0.4, 2.8, 3.4, 0.0, 0.05, "ember")
    for i, (x, y, z, a) in enumerate(
        ((-1.0, 2.95, 0.15, 8), (-1.0, 3.25, 0.15, -10), (-1.05, 3.1, 0.29, 28))
    ):
        d = Vector((math.cos(math.radians(a)), math.sin(math.radians(a)), 0)) * 0.48
        f.cyl(Vector((x, y, z)) - d, Vector((x, y, z)) + d, 0.075, 0.065, "bark", 10)
    for i in range(0 if kit.LITE else 9):  # Overte gets a live fire instead
        x, y, h = -1.38 + i * 0.095, 3.1 + rr.uniform(-0.12, 0.12), rr.uniform(0.25, 0.55)
        w = 0.07
        li.quad(
            [
                (x - w, y, 0.22),
                (x + w, y, 0.22),
                (x + w * 0.5, y, 0.22 + h * 0.6),
                (x - w * 0.5, y, 0.22 + h * 0.6),
            ],
            "flame",
        )
        li.quad(
            [
                (x - w * 0.5, y, 0.22 + h * 0.6),
                (x + w * 0.5, y, 0.22 + h * 0.6),
                (x + 0.02, y, 0.22 + h),
                (x, y, 0.22 + h),
            ],
            "flame",
        )
    f.cyl((-2.35, 2.2, 0.14), (-2.35, 2.2, 0.55), 0.17, 0.2, "iron", 16)  # log basket
    for i in range(6):
        f.cyl(
            (-2.45 + 0.05 * i, 2.12 + 0.06 * (i % 3), 0.2),
            (-2.42 + 0.045 * i, 2.1 + 0.08 * (i % 3), 0.85),
            0.045,
            0.045,
            "bark",
            8,
        )
    # built-in sofa along the west wall, turning under the south windows
    f.box(-6.6, -5.65, -1.5, 5.0, 0.06, 0.22, "walnut", 0.01, 1)
    f.box(-5.7, -2.6, -1.5, -0.6, 0.06, 0.22, "walnut", 0.01, 1)
    for i in range(6):
        y = -1.45 + i * 1.07
        cushion(so, -6.5, -5.62, y, y + 1.05, 0.22, 0.44, "cream", 0.06)
        cushion(
            so, -6.58, -6.36, y + 0.02, y + 1.03, 0.42, 0.84, "cream", 0.07, ry(-8, (-6.5, 0, 0.42))
        )
    for i in range(3):
        x = -5.6 + i * 1.0
        cushion(so, x, x + 0.98, -1.45, -0.58, 0.22, 0.44, "cream", 0.06)
        cushion(so, x + 0.02, x + 0.96, -1.52, -1.30, 0.42, 0.84, "cream", 0.07)
    for x, y, c, a in (
        (-6.2, 4.6, "rust", 80),
        (-6.2, 3.95, "ochre", 100),
        (-6.2, 1.6, "teal", 95),
        (-6.15, -0.9, "rust", 50),
        (-5.2, -1.15, "ochre", 8),
        (-3.3, -1.15, "wine", -10),
        (-3.85, -1.12, "teal", 6),
    ):
        cushion(
            so,
            x - 0.22,
            x + 0.22,
            y - 0.07,
            y + 0.07,
            0.46,
            0.88,
            c,
            0.065,
            rz(a, (x, y, 0)) @ rx(-14, (x, y, 0.46)),
        )
    f.box(-6.6, -6.42, -1.5, 5.0, 0.88, 0.93, "walnut", 0.01, 1)
    # throw
    so.box(-6.45, -5.58, 2.3, 2.95, 0.435, 0.455, "rust", 0.008, 1)
    so.box(-5.62, -5.59, 2.3, 2.95, 0.1, 0.45, "rust", 0.008, 1)
    # rug
    rug_pts = [(-5.2, -0.3), (-1.4, -0.3), (-1.4, 1.45), (-5.2, 1.45)]
    so.box(-5.2, -0.6, -0.35, 1.5, 0.0, 0.012, "char")
    so.quad(
        [(-5.2, -0.35, 0.014), (-0.6, -0.35, 0.014), (-0.6, 1.5, 0.014), (-5.2, 1.5, 0.014)], "rug"
    )
    del rug_pts
    # low tables, stools
    f.box(-4.2, -2.6, 0.15, 0.85, 0.33, 0.38, "walnut", 0.015, 2)
    for x in (-4.0, -2.85):
        f.box(x, x + 0.05, 0.22, 0.78, 0.014, 0.33, "walnut")
    f.box(-3.95, -2.85, 0.45, 0.55, 0.12, 0.16, "walnut")
    f.cyl((-3.8, 0.5, 0.38), (-3.8, 0.5, 0.44), 0.13, 0.17, "teal", 20)
    for i in range(3):
        f.box(
            -3.25 + 0.01 * i,
            -2.95,
            0.36 + 0.015 * i,
            0.60,
            0.38 + 0.03 * i,
            0.41 + 0.03 * i,
            ("wine", "cream", "teal")[i],
        )
    f.cyl((-2.75, 0.32, 0.38), (-2.75, 0.32, 0.46), 0.035, 0.04, "paper", 14)
    for x, y, c in ((-4.75, 1.15, "rust"), (-1.05, 0.0, "ochre")):
        cushion(so, x - 0.26, x + 0.26, y - 0.26, y + 0.26, 0.10, 0.36, c, 0.09)
    lounge_chair(so, 0.35, 0.95, 68, "teal")
    lounge_chair(so, -0.2, -0.55, 128, "rust")
    # shelves on the rear wall
    f.box(-6.55, -3.0, 5.62, 5.98, 0.0, 0.42, "walnut", 0.008, 1)
    for x in (-6.55, -5.4, -4.2, -3.05):
        f.box(x, x + 0.04, 5.68, 5.98, 0.42, 2.45, "walnut")
    for z in (0.92, 1.42, 1.92, 2.42):
        f.box(-6.55, -3.0, 5.68, 5.98, z, z + 0.035, "walnut")
    for x0, x1 in ((-6.5, -5.42), (-5.35, -4.22), (-4.15, -3.07)):
        for z in (0.42, 0.955, 1.455, 1.955):
            if rr.random() < 0.86:
                books(f, x0, x1, 5.74, z, 0.44, rr)
    # dining corner by the east windows
    f.box(1.9, 3.9, 0.9, 1.85, 0.70, 0.745, "walnut", 0.015, 2)
    for x in (2.1, 3.62):
        f.box(x, x + 0.07, 1.0, 1.75, 0.0, 0.70, "walnut")
    for x in (2.35, 2.9, 3.45):
        dining_chair(f, x, 0.55, 180)
        dining_chair(f, x, 2.2, 0)
    f.cyl((2.9, 1.38, 0.745), (2.9, 1.38, 0.80), 0.16, 0.22, "rust", 24)
    for k in range(5):
        f.ball(
            (2.9 + 0.09 * math.cos(k * 1.26), 1.38 + 0.09 * math.sin(k * 1.26), 0.85),
            0.045,
            "ochre" if k % 2 else "wine",
            2,
        )
    # kitchen run behind the chimney
    f.box(1.3, 4.2, 5.35, 5.98, 0.08, 0.86, "walnut", 0.006, 1)
    f.box(1.25, 4.25, 5.30, 5.98, 0.86, 0.90, "stoneB", 0.008, 1)
    f.box(1.3, 4.2, 5.62, 5.98, 1.5, 2.2, "walnut", 0.006, 1)
    for i in range(1, 5):
        f.box(1.3 + i * 0.58 - 0.004, 1.3 + i * 0.58 + 0.004, 5.34, 5.36, 0.1, 0.84, "iron")
    f.cyl((3.6, 5.6, 0.9), (3.6, 5.6, 1.08), 0.09, 0.08, "teal", 18)
    # art above the hearth would fight the stone; it hangs by the stair
    f.box(3.0, 4.3, 5.90, 5.96, 1.0, 1.02, "walnut")
    f.box(-5.98, -5.93, 2.0, 3.5, 3.9, 5.0, "walnut", 0.01, 1)
    f.quad(
        [(-5.925, 2.05, 3.95), (-5.925, 3.45, 3.95), (-5.925, 3.45, 4.95), (-5.925, 2.05, 4.95)],
        "art",
    )
    # lamps: slatted wood towers with a glowing core, and pendants
    for x, y, z, h in ((-6.1, 5.3, 0.0, 1.5), (1.35, 2.35, 0.0, 1.7), (-5.5, 5.6, 3.1, 1.4)):
        f.box(x - 0.14, x + 0.14, y - 0.14, y + 0.14, z, z + 0.05, "walnut", 0.01, 1)
        li.box(x - 0.055, x + 0.055, y - 0.055, y + 0.055, z + 0.08, z + h - 0.05, "lamp")
        for k in range(int(h / 0.17)):
            zz = z + 0.12 + k * 0.17
            s = 0.13 if k % 2 else 0.17
            f.box(x - s, x + s, y - s, y + s, zz, zz + 0.012, "cypress")
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.box(
                    x + sx * 0.115 - 0.008,
                    x + sx * 0.115 + 0.008,
                    y + sy * 0.115 - 0.008,
                    y + sy * 0.115 + 0.008,
                    z,
                    z + h,
                    "walnut",
                )
    for x in (2.4, 3.4):
        f.cyl((x, 1.38, 1.75), (x, 1.38, 2.75), 0.006, 0.006, "iron", 6)
        f.cyl((x, 1.38, 1.55), (x, 1.38, 1.76), 0.19, 0.06, "brass", 24, cap=False)
        li.ball((x, 1.38, 1.6), 0.06, "lamp", 2)
    # recessed ceiling light panels behind a wood grid
    for x, y in ((-4.4, 0.4), (-1.0, 0.4), (-4.4, 3.4)):
        li.box(x - 0.6, x + 0.6, y - 0.35, y + 0.35, 2.735, 2.748, "lamp")
        for k in range(7):
            f.box(x - 0.66 + k * 0.2, x - 0.63 + k * 0.2, y - 0.4, y + 0.4, 2.69, 2.75, "cypress")
        for yy in (-0.4, 0.0, 0.4):
            f.box(x - 0.66, x + 0.6, y + yy - 0.015, y + yy + 0.015, 2.69, 2.75, "cypress")
    plant(f, -2.9, -1.1, 0.0, 1.1, rr)
    plant(f, 5.4, -1.0, 0.0, 1.4, rr, "teal")
    plant(f, 1.4, 5.0, 3.1, 1.1, rr, "ochre")
    # upstairs: bed, side tables, desk
    f.box(-4.6, -2.8, 0.0 + 3.6, 5.9, 3.1, 3.32, "walnut", 0.015, 2)
    cushion(so, -4.55, -2.85, 3.68, 5.75, 3.32, 3.56, "cream", 0.07)
    cushion(so, -4.6, -2.8, 3.62, 4.95, 3.50, 3.62, "rust", 0.05)
    for x in (-4.4, -3.6):
        cushion(so, x, x + 0.7, 5.2, 5.6, 3.55, 3.70, "cream", 0.06)
    f.box(-4.8, -2.6, 5.95, 6.05, 3.1, 4.2, "walnut", 0.01, 1)
    f.box(1.0, 2.8, 5.45, 6.1, 3.80, 3.84, "walnut", 0.01, 1)
    f.box(1.0, 1.05, 5.45, 6.1, 3.1, 3.80, "walnut")
    f.box(2.3, 2.8, 5.45, 6.1, 3.2, 3.80, "walnut", 0.006, 1)
    # terrace furniture
    lounge_chair(so, -5.6, -4.6, 205, "ochre")
    lounge_chair(so, -4.4, -5.0, 165, "ochre")
    f.cyl((-5.0, -5.6, 0.40), (-5.0, -5.6, 0.44), 0.3, 0.3, "walnut", 24)
    f.cyl((-5.0, -5.6, 0.0), (-5.0, -5.6, 0.40), 0.03, 0.03, "iron", 10)
    for x, y, z in ((-6.7, -6.2, 0.0), (5.0, -6.0, 0.0), (-10.8, -3.5, 3.1), (9.8, 1.6, 0.0)):
        plant(f, x, y, z, 1.0, rr, "rust", "leafG")
    return [m.finish() for m in (f, so, li)]


# ------------------------------------------------------------------ plants
def tree_mesh(name, leaf, h, seed):
    m = Mesh(name)
    r = random.Random(seed)
    lean = Vector((r.uniform(-0.05, 0.05), r.uniform(-0.05, 0.05), 1))
    pts = [
        lean * (h * t) + Vector((r.uniform(-1, 1), r.uniform(-1, 1), 0)) * 0.18 * t
        for t in (0, 0.15, 0.35, 0.55, 0.75, 0.95)
    ]
    pts[0].z = -0.6
    rad = [0.024 * h * k for k in (1.35, 0.95, 0.8, 0.6, 0.38, 0.12)]
    for a, b, ra, rb in zip(pts[:-1], pts[1:], rad[:-1], rad[1:]):
        m.cyl(a, b, ra, rb, "bark", 9, cap=False)
    for k in range(17):
        t = r.uniform(0.38, 0.97)
        i = min(int(np.searchsorted((0, 0.15, 0.35, 0.55, 0.75, 0.95), t)) - 1, 4)
        base = pts[i].lerp(pts[i + 1], (t - (0, 0.15, 0.35, 0.55, 0.75, 0.95)[i]) / 0.2)
        a = k * 2.4 + r.uniform(-0.4, 0.4)
        L = h * 0.27 * (1.15 - t * 0.75) * r.uniform(0.7, 1.2)
        tip = base + Vector((math.cos(a), math.sin(a), r.uniform(0.25, 0.7))) * L
        m.cyl(base, tip, 0.008 * h * (1.1 - t), 0.02, "bark", 5, cap=False)
        for _ in range(17):
            q = (
                base.lerp(tip, r.uniform(0.45, 1.1))
                + Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 0.8))) * h * 0.05
            )
            card(m, q, r.uniform(0.42, 0.72) * h / 13, r, leaf, 0.3)
    return m.finish()


def conifer_mesh(name, h, seed):
    m = Mesh(name)
    r = random.Random(seed)
    m.cyl((0, 0, -0.6), (0, 0, h), 0.021 * h, 0.02, "bark", 8, cap=False)
    z = h * 0.14
    while z < h * 0.985:
        t = z / h
        L = h * 0.23 * (1 - t) ** 0.8 + 0.25
        for k in range(9):
            a = k * math.tau / 9 + r.uniform(-0.3, 0.3) + z
            d = Vector((math.cos(a), math.sin(a), 0))
            s = (Vector((-d.y, d.x, 0)) + Vector((0, 0, r.uniform(-0.8, 0.8)))) * L * 0.36
            droop = Vector((0, 0, -0.28 * L * r.uniform(0.6, 1.3)))
            o = Vector((0, 0, z))
            tip = o + d * L * r.uniform(0.85, 1.1) + droop
            m.quad([o - s, tip - s, tip + s, o + s], "needle")
        z += max(0.22, L * 0.24)
    return m.finish()


def shrub_mesh(name, leaf, seed):
    m = Mesh(name)
    r = random.Random(seed)
    for _ in range(26):
        a, q = r.random() * 6.28, r.random() ** 0.5
        card(
            m,
            (math.cos(a) * q * 0.75, math.sin(a) * q * 0.75, 0.15 + r.random() * 0.75 * (1.1 - q)),
            r.uniform(0.22, 0.36),
            r,
            leaf,
            1.0,
        )
    return m.finish()


def scatter(cams):
    rr = random.Random(77)
    kinds = [
        tree_mesh("TreeY", "leafY", 15, 1),
        tree_mesh("TreeG", "leafG", 17, 2),
        tree_mesh("TreeR", "leafR", 13, 3),
        tree_mesh("TreeY2", "leafY", 18, 4),
        conifer_mesh("ConiferA", 17, 5),
        conifer_mesh("ConiferB", 12, 6),
    ]
    shr = [
        shrub_mesh("ShrubG", "leafG", 7),
        shrub_mesh("ShrubR", "leafR", 8),
        shrub_mesh("ShrubY", "leafY", 9),
    ]
    protos = kinds + shr
    col = bpy.data.collections.new("Forest")
    bpy.context.scene.collection.children.link(col)
    placed = []

    def blocked(x, y, pad):
        if -12.5 - pad < x < 11.5 + pad and -8.0 - pad < y < 8.0 + pad:
            return True
        for c, t in cams:
            ab = Vector((t[0] - c[0], t[1] - c[1]))
            L = ab.length
            ap = Vector((x - c[0], y - c[1]))
            u = ap.dot(ab) / L
            if -1.0 < u < L and (ap - ab / L * u).length < 3.0 + 0.62 * max(0, u):
                return True
        return False

    def put(proto, x, y, s):
        ob = bpy.data.objects.new(proto.name + "_i", proto.data)
        ob.location = (x, y, gz(x, y) - 0.05)
        ob.rotation_euler = (0, 0, rr.random() * 6.28)
        ob.scale = (s, s, s * rr.uniform(0.92, 1.12))
        col.objects.link(ob)

    tries = 0
    while len(placed) < (120 if kit.LITE else 230) and tries < 20000:
        tries += 1
        x, y = rr.uniform(-42, 42), rr.uniform(-40, 42)
        _, d = nearest(x, y)
        if abs(d[0]) < 3.4 or blocked(x, y, 1.6):
            continue
        if (y < -6 or x < -16) and rr.random() < (0.93 if x + y < -14 else 0.7):
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < 8 for a, b in placed):
            continue
        placed.append((x, y))
        put(rr.choices(kinds, (3, 4, 2, 3, 4, 3))[0], x, y, rr.uniform(0.75, 1.2))
    n = 0
    while n < (300 if kit.LITE else 700):
        x, y = rr.uniform(-28, 28), rr.uniform(-28, 26)
        _, d = nearest(x, y)
        if abs(d[0]) < 2.6 or (-8.0 < x < 11 and -6 < y < 7.4):
            continue
        if any((Vector((x, y)) - Vector(c[:2])).length < 2.4 for c, _ in cams):
            continue
        n += 1
        put(rr.choices(shr, (6, 2, 1))[0], x, y, rr.uniform(0.5, 1.25))
    for p in protos:
        bpy.data.objects.remove(p)
    return col


# ------------------------------------------------------------------ shots
SHOTS = {
    # name: camera, target, lens, exposure, dusk
    "hero": ((-13.5, -22.5, -1.2), (-1.6, -3.0, -0.9), 27, 0.75, False),
    "east": ((15.5, -15.5, 1.5), (0.0, -1.5, 1.2), 27, 0.75, False),
    "living": ((3.3, -0.9, 1.5), (-4.2, 2.4, 1.05), 20, 0.6, False),
    "window": ((-5.2, 5.0, 1.6), (-0.6, -3.0, 0.85), 19, 0.9, False),
    "terrace": ((5.6, -6.4, 1.65), (-4.5, 0.6, 1.6), 20, 0.5, False),
    "dusk": ((-13.5, -22.5, -1.2), (-1.6, -3.0, -0.9), 27, 1.6, True),
}


def lights():
    def pt(x, y, z, w, r=0.15, col=(1, 0.72, 0.42)):
        d = bpy.data.lights.new("Warm", "POINT")
        d.energy, d.color, d.shadow_soft_size = w, col, r
        o = bpy.data.objects.new("Warm", d)
        o.location = (x, y, z)
        bpy.context.scene.collection.objects.link(o)

    pt(-1.0, 2.5, 0.7, 60, 0.25, (1, 0.45, 0.14))
    for p in (
        (-4.4, 0.4, 2.0),
        (-1.0, 0.4, 2.0),
        (-4.4, 3.4, 2.45),
        (2.9, 1.4, 1.45),
        (2.8, 4.6, 2.4),
        (5.0, -0.6, 2.4),
    ):
        pt(*p, 55)
    for p in ((-3.5, 2.6, 5.0), (3.0, 3.2, 5.0), (-0.9, 1.4, 5.3)):
        pt(*p, 70)


def sky(dusk):
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    t = nt.nodes.new("ShaderNodeTexSky")
    t.sky_type = "MULTIPLE_SCATTERING"
    t.sun_elevation = math.radians(-1.5 if dusk else 33)
    t.sun_rotation = math.radians(222)
    t.sun_size = math.radians(1.2)
    t.sun_disc = not dusk
    nt.links.new(t.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 1.7 if dusk else 0.17


def render(shot, size, samples):
    cam, tgt, lens, ev, dusk = SHOTS[shot]
    sc = bpy.context.scene
    sky(dusk)
    cd = bpy.data.cameras.new(shot)
    cd.lens, cd.clip_end = lens, 400
    o = bpy.data.objects.new(shot, cd)
    o.location = cam
    o.rotation_euler = (Vector(tgt) - Vector(cam)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(o)
    sc.camera = o
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.samples, cy.use_adaptive_sampling, cy.adaptive_threshold = samples, True, 0.03
    cy.use_denoising, cy.denoiser = True, "OPENIMAGEDENOISE"
    cy.max_bounces, cy.transparent_max_bounces = 7, 24
    cy.sample_clamp_indirect = 4
    cy.caustics_reflective = cy.caustics_refractive = False
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):  # GPU when there is one (Goliath), else CPU
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                cy.device = "GPU"
                break
        except TypeError:
            continue
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Base Contrast"
    sc.view_settings.exposure = ev
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.filepath = f"{OUT}/{shot}.png"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", shot, flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="hero")
    ap.add_argument("--size", default="960x540")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--save", action="store_true", help="also save house.blend")
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kit.make_materials(kit.make_textures())
    build_terrain()
    build_stream()
    build_rocks()
    build_house()
    build_interior()
    scatter([(SHOTS[k][0], SHOTS[k][1]) for k in ("hero", "east")])
    lights()
    tris = {
        o.name: sum(len(p.vertices) - 2 for p in o.data.polygons)
        for o in bpy.context.scene.objects
        if o.type == "MESH" and not o.name.endswith("_i") and "_i." not in o.name
    }
    print("TRIS", tris, flush=True)
    if a.save:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/house.blend")
    size = tuple(int(v) for v in a.size.split("x"))
    for s in filter(None, a.shots.split(",")):
        render(s, size, a.samples)


if __name__ == "__main__":
    main()
