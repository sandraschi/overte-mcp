"""Export the hillside house for Overte: a few GLB models, a collision file and scene.json.

    python export_overte.py [output folder]      (default: <repo>/models/hillside-house)

scene.json is a plain Overte export ({"Entities": [...]}) that overte_scene_import accepts.
Coordinates change here from Blender (Z up, front -Y) to Overte (Y up, front +Z).
"""

import json
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import house
import kit
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "models", "hillside-house")
BASE_URL = "http://127.0.0.1:11110/models/hillside-house"


def to_overte(p):
    return {"x": round(p[0], 4), "y": round(p[2], 4), "z": round(-p[1], 4)}


# ------------------------------------------------------------------ geometry
def realise(objects, name):
    """One mesh with identity transform from many objects (instances included)."""
    mats, verts, faces, uvs, fm, smooth = [], [], [], [], [], []
    base = 0
    for o in objects:
        me = o.data
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        m = np.array(o.matrix_world)
        co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
        verts.append(co)
        idx = []
        for s in me.materials:
            if s not in mats:
                mats.append(s)
            idx.append(mats.index(s))
        uv = np.empty(len(me.loops) * 2)
        me.uv_layers[0].data.foreach_get("uv", uv)
        uvs.append(uv)
        for p in me.polygons:
            faces.append([v + base for v in p.vertices])
            fm.append(idx[p.material_index])
            smooth.append(p.use_smooth)
        base += n
    out = bpy.data.meshes.new(name)
    out.from_pydata(np.concatenate(verts).tolist(), [], faces)
    for s in mats:
        out.materials.append(s)
    out.polygons.foreach_set("material_index", fm)
    out.polygons.foreach_set("use_smooth", smooth)
    out.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(uvs))
    out.update()
    ob = bpy.data.objects.new(name, out)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def shade(ob, tree, reach, rays=40, floor=0.38):
    """Store ambient occlusion as vertex colours. Overte multiplies them into the surface
    colour, which gives rooms and undersides depth that its flat ambient light does not."""
    me = ob.data
    g = (1 + 5**0.5) / 2
    dirs = [
        Vector(
            (
                math.cos(math.tau * i / g) * math.sqrt(1 - z * z),
                math.sin(math.tau * i / g) * math.sqrt(1 - z * z),
                z,
            )
        )
        for i in range(rays)
        for z in [1 - (i + 0.5) / rays]
    ]
    cache = {}
    col = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    data = np.ones((len(me.loops), 4))
    for p in me.polygons:
        n = p.normal
        q = n.to_track_quat("Z", "Y")
        for li in p.loop_indices:
            v = me.loops[li].vertex_index
            key = (v, round(n.x, 1), round(n.y, 1), round(n.z, 1))
            if key not in cache:
                o = me.vertices[v].co.lerp(p.center, 0.04) + n * 0.02
                hit = 0.0
                for d in dirs:
                    h = tree.ray_cast(o, q @ d, reach)
                    if h[0] is not None:
                        hit += (1 - h[3] / reach) * d.z
                cache[key] = 1 - hit / (rays / 2)
            a = floor + (1 - floor) * max(0.0, cache[key]) ** 1.3
            data[li, :3] = a
    col.data.foreach_set("color", data.ravel())
    me.color_attributes.active_color = col


def subdivide_long(ob, limit):
    """Split big flat faces so per-vertex shading has somewhere to live."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(5):
        es = [e for e in bm.edges if e.calc_length() > limit]
        if not es:
            break
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(ob.data)
    bm.free()


def bvh(objects):
    vs, ps = [], []
    for o in objects:
        b = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        ps += [[i + b for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(vs, ps)


def bounds(ob):
    a = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", a)
    a = a.reshape(-1, 3)
    used = np.unique([i for p in ob.data.polygons for i in p.vertices])
    return a[used].min(0), a[used].max(0)


def export_glb(ob, out):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(out, ob.name + ".glb"),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_image_format="AUTO",
        export_vertex_color="ACTIVE",
        export_animations=False,
        export_lights=False,
        export_cameras=False,
    )


# ------------------------------------------------------------------ collision
def hull_boxes():
    """Every block people should bump into, in Blender coordinates."""
    s = kit.SOLIDS
    boxes = [b for n in ("Stonework", "Concrete", "Glass") for b in s[n]]
    boxes += [
        (-6.6, -5.62, -1.5, 5.0, 0.0, 0.44), (-6.6, -6.36, -1.5, 5.0, 0.44, 0.93),  # sofa
        (-5.62, -2.6, -1.55, -0.58, 0.0, 0.44), (-4.2, -2.6, 0.15, 0.85, 0.0, 0.38),
        (-6.55, -3.0, 5.62, 5.98, 0.0, 2.45), (1.9, 3.9, 0.9, 1.85, 0.0, 0.745),  # shelves, dining
        (1.25, 4.25, 5.30, 5.98, 0.0, 0.90), (-3.0, 1.0, 1.55, 2.75, 0.0, 0.14),  # kitchen, hearth
        (-4.6, -2.8, 3.6, 6.05, 3.1, 3.60), (1.0, 2.8, 5.45, 6.1, 3.1, 3.84),  # bed, desk
        (4.30, 4.39, 0.65, 5.4, 3.1, 4.05),  # stair rail
    ]  # fmt: skip
    return [b for b in boxes if min(b[1] - b[0], b[3] - b[2], b[5] - b[4]) > 0.001]


STAIR = [
    (4.55, 0.45, 0),
    (5.75, 0.45, 0),
    (4.55, 5.42, 0),
    (5.75, 5.42, 0),
    (4.55, 5.42, 3.1),
    (5.75, 5.42, 3.1),
]


def write_collision(path):
    """One `g` group per convex block: Overte turns each group into one hull. No comments:
    Overte reads some of them as unit hints."""
    lines, n = [], 0
    quads = ((1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4))
    for i, (x0, x1, y0, y1, z0, z1) in enumerate(hull_boxes()):
        lines.append(f"g block{i}")
        lines += [
            f"v {x:.4f} {z:.4f} {-y:.4f}" for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)
        ]
        lines += ["f " + " ".join(str(k + n) for k in q) for q in quads]
        n += 8
    lines.append("g stair")
    lines += [f"v {x:.4f} {z:.4f} {-y:.4f}" for x, y, z in STAIR]
    lines += [
        "f " + " ".join(str(k + n) for k in q)
        for q in ((1, 2, 4, 3), (1, 5, 6, 2), (3, 4, 6, 5), (1, 3, 5), (2, 6, 4))
    ]
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


# ------------------------------------------------------------------ sky picture
def render_sky(path):
    sc = bpy.context.scene
    house.sky(False)
    for n in sc.world.node_tree.nodes:
        if n.type == "TEX_SKY":
            n.sun_disc = False  # the sun is Overte's key light
    hidden = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
    for o in hidden:
        o.hide_render = True
    m = kit.Mesh("Hills")
    rr = kit.random.Random(8)
    for ring, (rad, hgt, mat) in enumerate(((900, 95, "olive"), (600, 58, "moss"))):
        ph = [rr.random() * 6.28 for _ in range(6)]

        def top(a, ph=ph, hgt=hgt):
            return hgt * (
                0.55
                + 0.2 * math.sin(3 * a + ph[0])
                + 0.13 * math.sin(7 * a + ph[1])
                + 0.06 * math.sin(17 * a + ph[2])
                + 0.025 * math.sin(83 * a + ph[3])
                + 0.02 * math.sin(151 * a + ph[4])
            )

        for k in range(720):
            a, b = k * math.tau / 720, (k + 1) * math.tau / 720
            r2 = rad * (1 + 0.1 * ring)
            m.quad(
                [
                    (rad * math.cos(a), rad * math.sin(a), -60),
                    (rad * math.cos(b), rad * math.sin(b), -60),
                    (r2 * math.cos(b), r2 * math.sin(b), top(b)),
                    (r2 * math.cos(a), r2 * math.sin(a), top(a)),
                ],
                mat,
            )
    # warm forest floor below, so light bouncing up is not black
    m.quad([(-900, -900, -60), (900, -900, -60), (900, 900, -60), (-900, 900, -60)], "litter")
    hills = m.finish()
    cd = bpy.data.cameras.new("sky")
    cd.type = "PANO"
    cd.panorama_type = "EQUIRECTANGULAR"
    cd.clip_end = 5000
    o = bpy.data.objects.new("sky", cd)
    o.rotation_euler = (math.pi / 2, 0, 0)  # centre of the picture looks along +Y = Overte -Z
    o.location = (0, 0, 4)
    sc.collection.objects.link(o)
    sc.camera = o
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising = 32, True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    sc.view_settings.exposure = -0.1
    sc.render.resolution_x, sc.render.resolution_y = 2048, 1024
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(hills)
    for o in hidden:
        o.hide_render = False


# ------------------------------------------------------------------ entities
def vec(x, y, z):
    return {"x": x, "y": y, "z": z}


def rgb(r, g, b):
    return {"red": r, "green": g, "blue": b}


def model_entity(ob, label, **extra):
    lo, hi = bounds(ob)
    c, d = (lo + hi) / 2, hi - lo
    e = {
        "id": f"{{{ob.name}}}",
        "type": "Model",
        "name": f"House: {label}",
        "modelURL": f"{BASE_URL}/{ob.name}.glb",
        "position": to_overte(c),
        "dimensions": vec(round(float(d[0]), 4), round(float(d[2]), 4), round(float(d[1]), 4)),
        "shapeType": "none",
        "canCastShadow": True,
        "grab": {"grabbable": False},
    }
    e.update(extra)
    return e


def light(label, p, radius, intensity, color=(255, 196, 128)):
    return {
        "id": f"{{light-{label}}}",
        "type": "Light",
        "name": f"House: light {label}",
        "position": to_overte(p),
        "dimensions": vec(2 * radius, 2 * radius, 2 * radius),
        "color": rgb(*color),
        "intensity": intensity,
        "falloffRadius": round(radius / 4, 2),
        "isSpotlight": False,
    }


def effects():
    out = [
        {
            "id": "{fire}", "type": "ParticleEffect", "name": "House: fire",
            "position": to_overte((-1.0, 3.1, 0.3)), "dimensions": vec(1.2, 1.2, 1.2),
            "isEmitting": True, "maxParticles": 160, "lifespan": 0.8, "emitRate": 90,
            "emitSpeed": 0.45, "speedSpread": 0.2, "emitDimensions": vec(0.9, 0.05, 0.3),
            "emitOrientation": {"x": -0.7071, "y": 0, "z": 0, "w": 0.7071}, "polarFinish": 0.25,
            "emitAcceleration": vec(0, 0.35, 0), "accelerationSpread": vec(0.15, 0.1, 0.1),
            "particleRadius": 0.07, "radiusStart": 0.09, "radiusFinish": 0.015,
            "color": rgb(255, 120, 30), "colorStart": rgb(255, 190, 80), "colorFinish": rgb(190, 40, 10),
            "alpha": 0.55, "alphaStart": 0.7, "alphaFinish": 0.0,
        },
        light("fire", (-1.0, 2.35, 0.75), 5.0, 6, (255, 130, 50)),
    ]  # fmt: skip
    for i, (S, zoff) in enumerate(((house.S1, 0.25), (house.S2, 0.25)), 1):
        k = min(int(np.searchsorted(house.SS, S + 0.9)) - 1, len(house.SP) - 2)
        p = house.SP[k]
        z = float(house.level(S + 0.8, 0.5)) + zoff
        out.append({
            "id": f"{{mist{i}}}", "type": "ParticleEffect", "name": f"House: mist {i}",
            "position": to_overte((p[0], p[1], z)), "dimensions": vec(6, 4, 6),
            "isEmitting": True, "maxParticles": 150, "lifespan": 1.8, "emitRate": 60,
            "emitSpeed": 0.5, "speedSpread": 0.3, "emitDimensions": vec(3.6, 0.1, 3.0),
            "emitOrientation": {"x": -0.7071, "y": 0, "z": 0, "w": 0.7071}, "polarFinish": 1.0,
            "emitAcceleration": vec(0, -0.25, 0), "particleRadius": 0.22,
            "radiusStart": 0.1, "radiusFinish": 0.4, "color": rgb(225, 235, 240),
            "alpha": 0.12, "alphaStart": 0.2, "alphaFinish": 0.0,
        })  # fmt: skip
    rooms = {
        "sofa": (-4.4, 0.4, 2.3), "hearth": (-1.0, 0.4, 2.3), "shelves": (-4.4, 4.2, 2.3),
        "dining": (2.9, 1.4, 1.5), "kitchen": (2.8, 4.7, 2.3), "bedroom": (-3.7, 2.4, 5.0),
        "study": (2.6, 3.8, 5.0),
    }  # fmt: skip
    out += [light(n, p, 6.0, 5) for n, p in rooms.items()]
    d = Vector((0.55, 0.62, -0.58)).normalized()
    out.append({
        "id": "{zone}", "type": "Zone", "name": "House: sky and sun",
        "position": to_overte((0, 0, 15)), "dimensions": vec(170, 110, 170), "shapeType": "box",
        "collisionless": True,
        "skyboxMode": "enabled", "skybox": {"color": rgb(255, 255, 255), "url": f"{BASE_URL}/sky.jpg"},
        "keyLightMode": "enabled",
        "keyLight": {"color": rgb(255, 236, 205), "intensity": 3.2, "direction": to_overte(d), "castShadows": True},
        "ambientLightMode": "enabled",
        "ambientLight": {"ambientIntensity": 0.9, "ambientURL": f"{BASE_URL}/sky.jpg"},
        "bloomMode": "enabled", "bloom": {"bloomIntensity": 0.18, "bloomThreshold": 0.75, "bloomSize": 0.7},
    })  # fmt: skip
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    out = os.path.abspath(argv[0] if argv else OUT)
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kit.LITE = True
    kit.make_materials(kit.make_textures())
    terrain = house.build_terrain()
    water, foam = house.build_stream()
    rocks = house.build_rocks()
    st, co, wo, fr, gl = house.build_house()
    furn, soft, lamps = house.build_interior()
    house.scatter([(house.SHOTS[k][0], house.SHOTS[k][1]) for k in ("hero", "east")])
    bpy.context.view_layer.update()
    render_sky(os.path.join(out, "sky.jpg"))

    plants = [o for o in bpy.data.collections["Forest"].objects]
    is_shrub = {o: o.name.startswith("Shrub") for o in plants}
    parts = {
        "structure": realise([st, co, wo, fr], "structure"),
        "interior": realise([furn, soft, lamps], "interior"),
        "terrain": realise([terrain], "terrain"),
        "rocks": realise([rocks], "rocks"),
        "glass": realise([gl], "glass"),
        "water": realise([water], "water"),
        "falls": realise([foam], "falls"),
        "shrubs": realise([o for o in plants if is_shrub[o]], "shrubs"),
    }
    trees = [o for o in plants if not is_shrub[o]]
    for name, test in (
        ("trees-nw", (-1, 1)),
        ("trees-ne", (1, 1)),
        ("trees-sw", (-1, -1)),
        ("trees-se", (1, -1)),
    ):
        sel = [
            o
            for o in trees
            if (o.location.x < 0) == (test[0] < 0) and (o.location.y < 0) == (test[1] < 0)
        ]
        parts[name] = realise(sel, name)
    subdivide_long(parts["structure"], 0.9)
    tree = bvh([parts["structure"], parts["terrain"], parts["rocks"]])
    shade(parts["structure"], tree, 3.0)
    shade(parts["interior"], bvh([parts["structure"], parts["interior"]]), 1.2, 24, 0.45)
    shade(parts["terrain"], tree, 4.0, 24, 0.45)
    shade(parts["rocks"], tree, 2.0, 24, 0.5)

    for ob in parts.values():
        export_glb(ob, out)
    write_collision(os.path.join(out, "structure-collision.obj"))
    still = {"canCastShadow": False}
    ents = [
        model_entity(
            parts["structure"],
            "structure",
            shapeType="compound",
            compoundShapeURL=f"{BASE_URL}/structure-collision.obj",
        ),
        model_entity(parts["interior"], "furniture"),
        model_entity(parts["terrain"], "hillside", shapeType="static-mesh"),
        model_entity(parts["rocks"], "rocks", shapeType="static-mesh"),
        model_entity(parts["glass"], "glass", **still),
        model_entity(parts["water"], "stream", **still),
        model_entity(parts["falls"], "waterfalls", **still),
        model_entity(parts["shrubs"], "shrubs", **still),
        *[model_entity(parts[n], n.replace("-", " ")) for n in parts if n.startswith("trees")],
        *effects(),
    ]
    with open(os.path.join(out, "scene.json"), "w", newline="\n") as f:
        json.dump({"Entities": ents}, f, indent=1)
        f.write("\n")
    for n, ob in parts.items():
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        print(
            "PART",
            n,
            tris,
            "tris",
            os.path.getsize(os.path.join(out, n + ".glb")) // 1024,
            "KiB",
            flush=True,
        )
    print("DONE", len(ents), "entities,", len(hull_boxes()) + 1, "hulls", flush=True)
    shutil.rmtree(os.path.join(HERE, "__pycache__"), ignore_errors=True)


if __name__ == "__main__":
    main()
