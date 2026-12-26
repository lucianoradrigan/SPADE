"""Shared helpers for SPADE's 3D models (Blender as a Python module, bpy). Units: metres, Z up."""
import math, os
import bpy, bmesh, numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEX, OUT = os.path.join(ROOT, "tex"), os.path.join(ROOT, "out")
UV_TILE_M = 0.08  # one texture tile covers 8 cm


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------- textures
def font(size, bold=False, mono=False):
    base = "/usr/share/fonts/opentype/inter/"
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf" if mono else base + ("Inter-SemiBold.otf" if bold else "Inter-Medium.otf")
    return ImageFont.truetype(path, size)


def tile_noise(n, cells, seed):
    """Periodic smooth noise in [-1, 1] by filtering white noise in the Fourier domain."""
    r = np.random.default_rng(seed).normal(size=(n, n))
    k = np.fft.fftfreq(n) * n
    kr = np.hypot(*np.meshgrid(k, k))
    f = np.fft.ifft2(np.fft.fft2(r) * np.exp(-((kr - cells) / (0.45 * cells)) ** 2)).real
    return f / np.abs(f).max()


def normal_map(name, layers, strength, n=512):
    h = sum(a * tile_noise(n, c, s) for a, c, s in layers)
    gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    nrm = np.dstack([-gx, gy, np.ones_like(h)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    p = os.path.join(TEX, name + ".jpg")
    Image.fromarray(((nrm * 0.5 + 0.5) * 255).astype(np.uint8)).save(p, quality=88)
    return p


def rough_map(name, base, amp, cells, seed, n=512):
    h = 0.6 * tile_noise(n, cells, seed) + 0.4 * tile_noise(n, cells * 6, seed + 1)
    v = np.clip((base + amp * h) * 255, 0, 255).astype(np.uint8)
    p = os.path.join(TEX, name + ".jpg")
    Image.fromarray(np.dstack([np.full_like(v, 255), v, np.zeros_like(v)])).save(p, quality=88)  # glTF: G = roughness
    return p


# ---------- materials
def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def material(name, color="#808080", metallic=0.0, rough=0.5, normal=None, nstrength=1.0, roughtex=None, basetex=None, emit=None, estrength=1.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, b = m.node_tree, m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(color)
    b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = metallic, rough
    if coat:
        b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value = coat, 0.25

    def img(path, data):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(path, check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        return t

    if basetex:
        nt.links.new(img(basetex, False).outputs[0], b.inputs["Base Color"])
    if roughtex:
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(img(roughtex, True).outputs[0], sep.inputs[0])
        nt.links.new(sep.outputs[1], b.inputs["Roughness"])
    if normal:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs[0].default_value = nstrength
        nt.links.new(img(normal, True).outputs[0], nm.inputs[1])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    if emit:
        b.inputs["Emission Strength"].default_value = estrength
        if emit.startswith("#"):
            b.inputs["Emission Color"].default_value = srgb(emit)
        else:
            nt.links.new(img(emit, False).outputs[0], b.inputs["Emission Color"])
    return m


# ---------- geometry
def obj(name, verts, faces, mat, smooth=35):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    finish(o, smooth)
    return o


def finish(o, angle=35):
    o.data.shade_smooth()
    o.data.set_sharp_from_angle(angle=math.radians(angle))


def apply_mods(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    old, o.data = o.data, me
    bpy.data.meshes.remove(old)


def bevel(o, w, segs=2, angle=40):
    m = o.modifiers.new("b", "BEVEL")
    m.width, m.segments, m.limit_method, m.angle_limit = w, segs, "ANGLE", math.radians(angle)
    m.use_clamp_overlap = True
    apply_mods(o); finish(o)
    return o


def cut(o, *tools):
    for t in tools:
        m = o.modifiers.new("c", "BOOLEAN")
        m.object, m.operation, m.solver = t, "DIFFERENCE", "EXACT"
        apply_mods(o)
        bpy.data.objects.remove(t)
    finish(o)
    return o


def box(size, loc, mat, bev=0.0, segs=2, name="box"):
    x, y, z = (s / 2 for s in size)
    v = [(sx * x + loc[0], sy * y + loc[1], sz * z + loc[2]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = obj(name, v, f, mat)
    return bevel(o, bev, segs) if bev else o


def _axis(axis):
    return {"X": lambda a, u, v: (a, u, v), "Y": lambda a, u, v: (u, a, v), "Z": lambda a, u, v: (u, v, a)}[axis]


def lathe(profile, mat, axis="X", segs=64, center=(0, 0, 0), name="lathe", closed=False, smooth=30):
    """profile: (axial, radius) points; radius 0 closes the end."""
    P, verts, rings = _axis(axis), [], []
    for a, r in profile:
        if r <= 1e-9:
            rings.append([len(verts)]); verts.append(P(a, 0, 0)); continue
        rings.append(list(range(len(verts), len(verts) + segs)))
        verts += [P(a, r * math.cos(2 * math.pi * i / segs), r * math.sin(2 * math.pi * i / segs)) for i in range(segs)]
    faces = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for A, B in pairs:
        for i in range(segs):
            j = (i + 1) % segs
            if len(A) == 1 and len(B) == 1: continue
            if len(A) == 1: faces.append((A[0], B[i], B[j]))
            elif len(B) == 1: faces.append((A[i], B[0], A[j]))
            else: faces.append((A[i], B[i], B[j], A[j]))
    o = obj(name, [(v[0] + center[0], v[1] + center[1], v[2] + center[2]) for v in verts], faces, mat, smooth)
    return o


def cyl(r, h, loc, mat, axis="Z", segs=24, ch=0.0, name="cyl"):
    """Cylinder with its base at loc, growing along +axis, optional chamfer at the top."""
    p = [(0, 0), (0, r), (h - ch, r), (h, r - ch), (h, 0)] if ch else [(0, 0), (0, r), (h, r), (h, 0)]
    return lathe(p, mat, axis, segs, loc, name)


def prism(pts, a0, a1, mat, axis="X", ch=0.0, name="prism", smooth=35):
    """2D outline extruded from a0 to a1 along axis; ch insets both ends (uniform scale)."""
    P, n = _axis(axis), len(pts)
    c = np.mean(pts, axis=0)
    ext = np.max(np.linalg.norm(np.asarray(pts) - c, axis=1))
    s = 1 - ch / ext if ch else 1
    levels = [(a0, s), (a0 + ch, 1), (a1 - ch, 1), (a1, s)] if ch else [(a0, 1), (a1, 1)]
    verts = [P(a, c[0] + (u - c[0]) * k, c[1] + (v - c[1]) * k) for a, k in levels for u, v in pts]
    faces = [tuple(range(n)), tuple(range((len(levels) - 1) * n, len(levels) * n))]
    faces += [(l * n + i, l * n + (i + 1) % n, (l + 1) * n + (i + 1) % n, (l + 1) * n + i) for l in range(len(levels) - 1) for i in range(n)]
    return obj(name, verts, faces, mat, smooth)


def rrect(w, h, r, n=5, cx=0, cy=0):
    out = []
    for qx, qy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            out.append((cx + qx * (w / 2 - r) + r * math.cos(a), cy + qy * (h / 2 - r) + r * math.sin(a)))
    return out


def hexagon(af, cx=0, cy=0, rot=0):
    r = af / math.sqrt(3)
    return [(cx + r * math.cos(math.radians(60 * i + rot)), cy + r * math.sin(math.radians(60 * i + rot))) for i in range(6)]


def move(o, loc=(0, 0, 0), rot=None):
    M = Matrix.Translation(loc)
    if rot is not None:
        M = M @ rot
    o.data.transform(M)
    return o


def hexbolt(d, loc, direction, mat, washer=None):
    """Hex head (ISO proportions) with washer; the head grows along `direction` from loc."""
    af, k = 1.6 * d, 0.65 * d
    parts = [lathe([(0, 0), (0, 1.05 * d), (0.13 * d, 1.05 * d), (0.13 * d, 0)], washer or mat, "Z", 20),
             prism(hexagon(af), 0.13 * d, 0.13 * d + k, mat, "Z", ch=0.05 * d)]
    q = Vector((0, 0, 1)).rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
    return [move(p, loc, q) for p in parts]


def socket_screw(d, loc, direction, mat, dark):
    head = lathe([(0, 0), (0, 0.8 * d), (0.75 * d, 0.8 * d), (0.85 * d, 0.7 * d), (0.85 * d, 0.45 * d), (0.4 * d, 0.45 * d), (0.4 * d, 0)], mat, "Z", 20)
    q = Vector((0, 0, 1)).rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
    return [move(head, loc, q)]


def torus(R, r, loc, mat, axis="X", segs=64, ring=10, a0=0.0, a1=360.0, name="torus"):
    P, full = _axis(axis), abs(a1 - a0) >= 360
    n = segs if full else segs + 1
    verts = []
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / segs)
        for j in range(ring):
            b = 2 * math.pi * j / ring
            rr = R + r * math.cos(b)
            x, y, z = P(r * math.sin(b), rr * math.cos(a), rr * math.sin(a))
            verts.append((x + loc[0], y + loc[1], z + loc[2]))
    faces = [(i * ring + j, i * ring + (j + 1) % ring, ((i + 1) % n) * ring + (j + 1) % ring, ((i + 1) % n) * ring + j) for i in range(segs) for j in range(ring)]
    if not full:
        faces += [tuple(range(ring)), tuple(range((n - 1) * ring, n * ring))]
    return obj(name, verts, faces, mat)


def tube(points, r, mat, ring=10, name="tube", res=8):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u, cu.use_fill_caps = "3D", r, max(1, ring // 4), res, True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co, bp.handle_left_type, bp.handle_right_type = p, "AUTO", "AUTO"
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o)
    n = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(n)
    me.materials.clear(); me.materials.append(mat)
    finish(n)
    return n


def quad(corners, mat, name="label"):
    """corners: bottom-left, bottom-right, top-right, top-left as seen by the reader; UV 0-1."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(c) for c in corners], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o["keep_uv"] = True
    return o


def box_uv(o):
    me = o.data
    uv = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    n = len(me.loops)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    vi = np.empty(n, dtype=np.int32); me.loops.foreach_get("vertex_index", vi)
    pn = np.empty(len(me.polygons) * 3); me.polygons.foreach_get("normal", pn); pn = np.abs(pn.reshape(-1, 3))
    cnt = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get("loop_total", cnt)
    ax = np.repeat(pn.argmax(1), cnt)
    c = co[vi] / UV_TILE_M
    u = np.where(ax == 0, c[:, 1], c[:, 0]); v = np.where(ax == 2, c[:, 1], c[:, 2])
    uv.data.foreach_set("uv", np.column_stack([u, v]).ravel())


def node(name, objs, parent=None, origin=(0, 0, 0)):
    """Join objs in one named node whose origin is `origin`."""
    flat = []
    for o in objs:
        flat += o if isinstance(o, (list, tuple)) else [o]
    for o in flat:
        if not o.get("keep_uv"):
            box_uv(o)
    if len(flat) > 1:
        with bpy.context.temp_override(active_object=flat[0], selected_editable_objects=flat, selected_objects=flat, object=flat[0]):
            bpy.ops.object.join()
    o = flat[0]
    o.name = o.data.name = name
    if "keep_uv" in o:
        del o["keep_uv"]
    o.data.transform(Matrix.Translation(-Vector(origin)))
    o.location = origin
    if parent:
        o.parent = parent
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.02
    e.location = loc
    bpy.context.scene.collection.objects.link(e)
    if parent:
        e.parent = parent
    return e


def export(name):
    p = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=p, export_format="GLB", export_yup=True, export_apply=True, export_animations=False, export_extras=True,
                              export_copyright="(c) 2026 Luciano Radrigan. MIT License. Generic design for SPADE; not a replica of any product.")
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, name + ".blend"), compress=True)
    dg = bpy.context.evaluated_depsgraph_get()
    t = 0
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.calc_loop_triangles(); t += len(o.data.loop_triangles)
    print(f"{name}: {t} triangles, {os.path.getsize(p) / 1e6:.2f} MB, nodes: {[o.name for o in bpy.data.objects]}")


# ---------- preview render (never exported)
def render(name, target, dist, az=-50, el=18, lens=70, size=(1400, 1000), samples=48, floor=0.0, bg="#d9dde2", wall=None, light=1.0):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.max_bounces = samples, True, 6
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    tmp = []
    if not sc.world:
        sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = srgb("#c9d3de")
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
    T = Vector(target)

    def area(d, a, e, sz, power):
        l = bpy.data.lights.new("l", "AREA"); l.size, l.energy = sz * dist, light * power * dist * dist
        o = bpy.data.objects.new("l", l); sc.collection.objects.link(o); tmp.append(o)
        aa, ee = math.radians(a), math.radians(e)
        o.location = T + d * dist * Vector((math.cos(ee) * math.cos(aa), math.cos(ee) * math.sin(aa), math.sin(ee)))
        o.rotation_euler = (T - o.location).to_track_quat("-Z", "Y").to_euler()

    area(1.1, az - 45, 50, 0.7, 26); area(1.2, az + 60, 25, 0.9, 9); area(1.2, az + 180, 45, 0.6, 22); area(1.0, az, 85, 0.5, 8)
    fm = material("floor_preview", bg, rough=0.6)
    fl = box((40 * dist, 40 * dist, 0.001), (0, 0, floor - 0.0006), fm); tmp.append(fl)
    if wall is not None:
        tmp.append(box((40 * dist, 0.001, 40 * dist), (0, wall + 0.0006, 0), fm))
    cam = bpy.data.cameras.new("c"); cam.lens = lens; cam.clip_start = 0.001
    co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); tmp.append(co)
    a, e = math.radians(az), math.radians(el)
    co.location = T + dist * Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
    co.rotation_euler = (T - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = co
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    for o in tmp:
        bpy.data.objects.remove(o)
