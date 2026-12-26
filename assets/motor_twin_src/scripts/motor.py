"""Generic TEFC foot-mounted industrial motor, IEC 60072 frame 132M main dimensions
(H 132, A 216, B 178, D 38, E 80 mm). Shaft along +X (drive end). `rotor` spins about its local X axis."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from kit import *

reset()
H = 0.132
cast = normal_map("n_cast", [(1.0, 60, 1), (0.6, 130, 2)], 1.6)
rcast = rough_map("r_cast", 0.52, 0.10, 14, 5)
paint = material("paint_body", "#2f4f63", rough=0.52, normal=cast, nstrength=0.55, roughtex=rcast)
paint2 = material("paint_cowl", "#2b4759", rough=0.42)
steel = material("steel_machined", "#c4c7ca", metallic=1.0, rough=0.24)
zinc = material("zinc_fastener", "#b3b4b0", metallic=1.0, rough=0.38)
blackp = material("black_polymer", "#17181a", rough=0.55)
rubber = material("rubber", "#0f1011", rough=0.8)
brass = material("brass_nickel", "#b9b2a0", metallic=1.0, rough=0.3)
lam = material("lamination_steel", "#6d7074", metallic=0.9, rough=0.45)
magnet = material("magnet", "#8d9196", metallic=1.0, rough=0.2)

root = empty("motor")

# ---------------- frame: finned shell from one extruded outline
def fins(n=44, r0=0.1085, r1=0.1265, wb=0.0056, wt=0.0030):
    pts = []
    pitch = 2 * math.pi / n
    for i in range(n):
        a = (i + 0.5) * pitch
        hb, ht = wb / 2 / r0, wt / 2 / r1
        # valley arc, root fillet, flank, rounded tip
        pts += [((r0) * math.cos(a - pitch / 2), r0 * math.sin(a - pitch / 2))]
        for da, r in ((-hb * 1.75, r0 + 0.0002), (-hb * 1.18, r0 + 0.0014), (-hb, r0 + 0.0038), (-ht * 1.05, r1 - 0.0011), (-ht * 0.6, r1 - 0.0002),
                      (ht * 0.6, r1 - 0.0002), (ht * 1.05, r1 - 0.0011), (hb, r0 + 0.0038), (hb * 1.18, r0 + 0.0014), (hb * 1.75, r0 + 0.0002)):
            pts.append((r * math.cos(a + da), r * math.sin(a + da)))
    return pts

frame = []
f = prism([(y, z + H) for y, z in fins()], -0.128, 0.128, paint, "X", ch=0.0022, smooth=40)
# hollow it, so the x-ray view shows the inside
cut(f, cyl(0.1015, 0.30, (-0.15, 0, H), paint, "X", 96))
frame.append(f)
# end collars (machined spigot seats)
for x0, x1 in ((0.1275, 0.140), (-0.140, -0.1275)):
    frame.append(lathe([(x0, 0.1015), (x0, 0.1215), (x0 + 0.0015, 0.123), (x1 - 0.0015, 0.123), (x1, 0.1215), (x1, 0.1015)], paint, "X", 96, (0, 0, H), closed=True))
# bolt bosses on the collars
for x, s in ((0.140, 1), (-0.140, -1)):
    for k in range(4):
        a = math.radians(45 + 90 * k)
        y, z = 0.1175 * math.cos(a), 0.1175 * math.sin(a)
        frame.append(bevel(cyl(0.0125, 0.026, (x - 0.026 if s > 0 else x, y, z + H), paint, "X", 24), 0.0015))

# ---------------- feet, IEC hole pattern
feet = []
for sx in (-1, 1):
    for sy in (-1, 1):
        plate = box((0.056, 0.058, 0.016), (sx * 0.089, sy * 0.105, 0.008), paint, 0.0035, 3)
        cut(plate, cyl(0.006, 0.05, (sx * 0.089, sy * 0.108, -0.01), paint, "Z", 28))
        feet.append(plate)
        spot = lathe([(0.0160, 0.0062), (0.0163, 0.0062), (0.0163, 0.0135), (0.0158, 0.0137)], steel, "Z", 28, (sx * 0.089, sy * 0.108, 0))
        feet.append(spot)
        # gussets: a sloped web each side of the hole
        for dx in (-0.0235, 0.0235):
            w = [(sy * 0.130, 0.013), (sy * 0.076, 0.013), (sy * 0.060, 0.050), (sy * 0.074, 0.058), (sy * 0.092, 0.050)]
            feet.append(bevel(prism(w, sx * 0.089 + dx - 0.0042, sx * 0.089 + dx + 0.0042, paint, "X"), 0.0016))
        feet.append(bevel(prism([(sy * 0.084, 0.010), (sy * 0.070, 0.010), (sy * 0.058, 0.046), (sy * 0.076, 0.054)], sx * 0.089 - 0.026, sx * 0.089 + 0.026, paint, "X"), 0.0012))
for sy in (-1, 1):  # longitudinal rail between the feet
    feet.append(bevel(prism([(sy * 0.092, 0.002), (sy * 0.076, 0.002), (sy * 0.062, 0.044), (sy * 0.074, 0.050)], -0.066, 0.066, paint, "X"), 0.002))
frame += feet

# ---------------- end shields
def shield(sgn):
    p = [(0.1385, 0.100), (0.1385, 0.1235), (0.1465, 0.1235), (0.1495, 0.1205), (0.1520, 0.109), (0.1580, 0.094), (0.1625, 0.076), (0.1650, 0.058), (0.1665, 0.0545),
         (0.1735, 0.0530), (0.1755, 0.0510), (0.1755, 0.0305), (0.1500, 0.0305), (0.1450, 0.060), (0.1420, 0.100)]
    if sgn < 0:
        p = [(-a * 0.985 - 0.002, r) for a, r in p]
    return lathe(p, paint, "X", 96, (0, 0, H), closed=True)

de = [shield(1)]
for k in range(8):  # stiffening ribs
    a = math.radians(22.5 + 45 * k)
    rib = prism([(0.150, 0.054), (0.1705, 0.054), (0.1545, 0.112), (0.146, 0.112)], -0.0028, 0.0028, paint, "Y")
    # prism on Y gives (x, y, z) with u = x, v = z
    bevel(rib, 0.0011)
    move(rib, (0, 0, H), Matrix.Rotation(a, 4, "X"))
    de.append(rib)
for k in range(4):
    a = math.radians(45 + 90 * k)
    y, z = 0.1175 * math.cos(a), 0.1175 * math.sin(a)
    de.append(bevel(cyl(0.0125, 0.0105, (0.1385, y, z + H), paint, "X", 24), 0.0012))
    de += hexbolt(0.008, (0.1490, y, z + H), (1, 0, 0), zinc)
de.append(lathe([(0.1750, 0.0305), (0.1750, 0.0440), (0.1790, 0.0440), (0.1800, 0.0430), (0.1800, 0.0215), (0.1750, 0.0215)], paint, "X", 64, (0, 0, H), closed=True))  # bearing cap
for k in range(3):
    a = math.radians(90 + 120 * k)
    de += hexbolt(0.005, (0.1797, 0.0368 * math.cos(a), 0.0368 * math.sin(a) + H), (1, 0, 0), zinc)
de.append(lathe([(0.1796, 0.0195), (0.1796, 0.0262), (0.1822, 0.0258), (0.1836, 0.0215), (0.1836, 0.0195)], rubber, "X", 48, (0, 0, H), closed=True))  # V-ring seal
# grease nipple
de += [prism(hexagon(0.009, 0, 0), 0, 0.005, zinc, "Z")]
move(de[-1], (0.1690, 0, H + 0.0525)); de.append(lathe([(0, 0.0030), (0.004, 0.0030), (0.0055, 0.0018), (0.0075, 0.0026), (0.009, 0.0014), (0.009, 0)], zinc, "Z", 16, (0.1690, 0, H + 0.0575)))
nde = [shield(-1)]

# ---------------- rotor node: shaft, key, slinger, fan, core with six buried-magnet poles (p = 3)
shaft = lathe([(-0.206, 0), (-0.206, 0.0115), (-0.2045, 0.013), (-0.168, 0.013), (-0.168, 0.0195), (-0.120, 0.0195), (-0.120, 0.024), (0.120, 0.024), (0.120, 0.0213), (0.1845, 0.0213),
               (0.1845, 0.0205), (0.1860, 0.0190), (0.2645, 0.0190), (0.2660, 0.0175), (0.2660, 0.0062), (0.2635, 0.0052), (0.2560, 0.0042), (0.2530, 0)], steel, "X", 72, (0, 0, H), smooth=25)
slot = prism(rrect(0.063, 0.010, 0.0049, 6, 0.2265, 0), 0.0140, 0.030, steel, "Z")
move(slot, (0, 0, H)); cut(shaft, slot)
key = prism(rrect(0.0628, 0.0098, 0.0048, 6, 0.2265, 0), 0.0140, 0.0220, zinc, "Z", ch=0.0003)
move(key, (0, 0, H))
rotor = [shaft, key]
hub = lathe([(-0.200, 0.013), (-0.200, 0.024), (-0.178, 0.027), (-0.176, 0.040), (-0.1735, 0.040), (-0.1735, 0.013)], blackp, "X", 40, (0, 0, H), closed=True)
rotor.append(hub)
for k in range(9):
    blade = bevel(prism([(-0.2005, 0.022), (-0.1745, 0.022), (-0.1745, 0.094), (-0.2030, 0.094)], -0.0013, 0.0013, blackp, "Y"), 0.0007, 1)
    rotor.append(move(blade, (0, 0, H), Matrix.Rotation(math.radians(40 * k), 4, "X")))
core = lathe([(-0.080, 0.024), (-0.080, 0.0640), (0.080, 0.0640), (0.080, 0.024)], lam, "X", 96, (0, 0, H), closed=True)
rotor.append(core)
for s in (-1, 1):
    for k in range(6):
        for t in (-1, 1):
            m = box((0.0010, 0.0215, 0.0052), (s * 0.0803, 0, 0), magnet)
            M = Matrix.Rotation(math.radians(60 * k), 4, "X") @ Matrix.Translation((0, t * 0.0118, 0.0495)) @ Matrix.Rotation(math.radians(t * 20), 4, "X")
            rotor.append(move(m, (0, 0, H), M))

# ---------------- stator core and the three phase windings (own nodes: x-ray view, phase current colour)
def stator_outline(ro=0.1010, ri=0.0650, slots=36):
    inner = []
    for i in range(slots):
        a = 2 * math.pi * i / slots
        p = 2 * math.pi / slots
        for da, r in ((-0.50, ri), (-0.12, ri), (-0.12, ri + 0.0012), (-0.24, ri + 0.003), (-0.27, ri + 0.018), (-0.15, ri + 0.0205), (0.15, ri + 0.0205), (0.27, ri + 0.018), (0.24, ri + 0.003), (0.12, ri + 0.0012), (0.12, ri)):
            inner.append((r * math.cos(a + da * p), r * math.sin(a + da * p)))
    return inner
out_ = cyl(0.1010, 0.160, (-0.080, 0, H), lam, "X", 96)
bore = prism([(y, z + H) for y, z in stator_outline()], -0.09, 0.09, lam, "X")
stator = cut(out_, bore)
coil = {k: material("winding_" + k, c, metallic=0.55, rough=0.35) for k, c in (("u", "#b5672c"), ("v", "#b5672c"), ("w", "#b5672c"))}
wind = {"u": [], "v": [], "w": []}
for i in range(36):  # 36 slots, 6 poles: q = 2, phase belts u, -w, v, -u, w, -v
    ph = "uwv"[(i // 2) % 3]
    a = math.radians(10 * i)
    r = 0.0762
    wind[ph].append(move(box((0.172, 0.0052, 0.0165), (0, 0, r), coil[ph], 0.0012, 1), (0, 0, H), Matrix.Rotation(a, 4, "X")))
for s in (-1, 1):  # end turns: 36 diamond coils, outer layer out, inner layer back, pitch 5 slots
    for i in range(36):
        ph = "uwv"[(i // 2) % 3]
        pts = []
        for t, dx, rr in ((0.0, 0.0, 0.0820), (0.08, 0.006, 0.0825), (0.46, 0.0225, 0.0815), (0.50, 0.0245, 0.0775), (0.54, 0.0225, 0.0735), (0.92, 0.006, 0.0722), (1.0, 0.0, 0.0725)):
            a = math.radians(90 + 10 * i + 50 * t)
            pts.append((s * (0.081 + dx), rr * math.cos(a), rr * math.sin(a) + H))
        wind[ph].append(tube(pts, 0.0029, coil[ph], 8, res=2))

# ---------------- fan cowl with a ring grille
cowl = [lathe([(-0.1320, 0.1255), (-0.1320, 0.1272), (-0.2290, 0.1272), (-0.2350, 0.1255), (-0.2385, 0.1215), (-0.2400, 0.1160), (-0.2400, 0.1010), (-0.2385, 0.1010), (-0.2385, 0.1155), (-0.2370, 0.1205),
               (-0.2340, 0.1238), (-0.2285, 0.1255)], paint2, "X", 96, (0, 0, H), closed=True)]
for r in np.arange(0.026, 0.100, 0.0092):
    cowl.append(torus(r, 0.00165, (-0.2392, 0, H), paint2, "X", 64, 6))
cowl.append(lathe([(-0.2405, 0), (-0.2405, 0.0165), (-0.2385, 0.0180), (-0.2380, 0)], paint2, "X", 40, (0, 0, H)))
for k in range(8):
    w = box((0.0020, 0.0040, 0.088), (-0.2392, 0, 0.0585), paint2)
    cowl.append(move(w, (0, 0, H), Matrix.Rotation(math.radians(45 * k + 22.5), 4, "X")))
for k in range(4):
    a = math.radians(45 + 90 * k)
    d = (0, math.cos(a), math.sin(a))
    cowl += hexbolt(0.005, (-0.1385, 0.1268 * d[1], 0.1268 * d[2] + H), d, zinc)

# ---------------- terminal box on top, cable glands to the -Y side
zt = H + 0.108
tb = [bevel(prism(rrect(0.112, 0.104, 0.012, 5, 0.025, 0), zt, zt + 0.030, paint, "Z"), 0.002),
      bevel(prism(rrect(0.146, 0.134, 0.014, 6, 0.025, 0), zt + 0.026, zt + 0.072, paint, "Z"), 0.003, 3),
      prism(rrect(0.144, 0.132, 0.0135, 6, 0.025, 0), zt + 0.072, zt + 0.0738, rubber, "Z"),
      bevel(prism(rrect(0.150, 0.138, 0.015, 6, 0.025, 0), zt + 0.0738, zt + 0.087, paint, "Z"), 0.0042, 4),
      bevel(prism(rrect(0.104, 0.092, 0.010, 6, 0.025, 0), zt + 0.0865, zt + 0.0892, paint, "Z"), 0.0012)]
for sx in (-1, 1):
    for sy in (-1, 1):
        tb += socket_screw(0.0062, (0.025 + sx * 0.0635, sy * 0.0575, zt + 0.0868), (0, 0, 1), zinc, blackp)
for i, (x, d) in enumerate(((0.052, 0.0290), (0.004, 0.0215))):
    y0, zc = -0.0665, zt + 0.048
    g = [move(prism(hexagon(d * 1.12), 0, 0.007, brass, "Z", ch=0.0006), (0, 0, 0)), cyl(d * 0.50, 0.012, (0, 0, 0.006), brass, "Z", 32),
         move(prism(hexagon(d * 1.05, rot=30), 0, 0.014, brass, "Z", ch=0.0008), (0, 0, 0.0125)),
         lathe([(0.0255, d * 0.50), (0.0300, d * 0.44), (0.0325, d * 0.33), (0.0325, d * 0.24), (0.026, d * 0.24)], brass, "Z", 32),
         lathe([(0.0265, 0), (0.0315, 0), (0.0315, d * 0.245), (0.0265, d * 0.245)], rubber, "Z", 24)]
    for p in g:
        tb.append(move(p, (x, y0, zc), Matrix.Rotation(math.radians(90), 4, "X")))
# ---------------- eyebolt, earth stud, drain plugs
eye = [torus(0.0165, 0.0050, (-0.082, 0, zt + 0.048), zinc, "X", 40, 12), lathe([(0.012, 0), (0.012, 0.0145), (0.017, 0.0150), (0.021, 0.0105), (0.030, 0.0070), (0.034, 0.0060)], zinc, "Z", 28, (-0.082, 0, zt)),
       bevel(cyl(0.018, 0.016, (-0.082, 0, zt - 0.003), paint, "Z", 32), 0.002)]
stud = [bevel(cyl(0.0095, 0.012, (0.066, -0.092, 0.034), paint, "Z", 24), 0.001)]
# the stud points outwards on the -Y side of the foot web
bpy.data.objects.remove(stud.pop())
stud += hexbolt(0.006, (0.118, -0.0890, 0.018), (0, -1, 0), brass)

# ---------------- nameplate and warning label, wrapped on a flat pad on the -Y side
def plate_png():
    W, Hh = 1024, 560
    im = Image.new("RGB", (W, Hh), "#c9ccce"); d = ImageDraw.Draw(im)
    rng = np.random.default_rng(3)
    a = np.asarray(im).astype(np.int16) + (rng.normal(0, 5, (Hh, 1, 1)) + rng.normal(0, 1.5, (Hh, W, 1))).astype(np.int16)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    ink = "#16222b"
    d.rounded_rectangle((14, 14, W - 14, Hh - 14), 22, outline=ink, width=4)
    d.rectangle((14, 70, W - 14, 150), fill=ink)
    d.text((44, 82), "SPADE MOTOR TWIN", font=font(50, True), fill="#e9edf0")
    d.text((W - 210, 90), "3 ~", font=font(44, True), fill="#e9edf0")
    d.text((44, 26), "ILLUSTRATIVE MODEL", font=font(30, True), fill=ink)
    rows = [("FRAME", "132M (IEC)"), ("MOUNTING", "IM B3"), ("COOLING", "IC 411"), ("RATINGS", "SEE PROFILE")]
    for i, (k, v) in enumerate(rows):
        y = 178 + i * 84
        d.line((14, y + 70, W - 14, y + 70), fill=ink, width=2)
        d.text((44, y + 14), k, font=font(32), fill=ink); d.text((420, y + 10), v, font=font(40, True), fill=ink)
    d.line((390, 150, 390, Hh - 62), fill=ink, width=2)
    p = os.path.join(TEX, "motor_plate.jpg"); im.save(p, quality=90); return p
mplate = material("nameplate", "#ffffff", metallic=0.55, rough=0.35, basetex=plate_png())
y = -0.1290
plate = [box((0.098, 0.0040, 0.0560), (0.030, y + 0.0022, H + 0.004), paint, 0.001), box((0.0880, 0.0010, 0.0482), (0.030, y - 0.0002, H + 0.004), zinc),
         quad([(-0.0135, y - 0.0009, H - 0.0195), (0.0735, y - 0.0009, H - 0.0195), (0.0735, y - 0.0009, H + 0.0275), (-0.0135, y - 0.0009, H + 0.0275)], mplate)]

node("frame", frame + eye + stud + plate, root)
node("end_shield_de", de, root)
node("end_shield_nde", nde, root)
node("terminal_box", tb, root)
node("fan_cowl", cowl, root)
node("stator_core", [stator], root)
for k, v in wind.items():
    node("winding_" + k, v, root)
pivot = empty("rotor", (0, 0, H), root)  # spin this one about its local X axis; quantization may re-centre the mesh below it
node("rotor_mesh", rotor, pivot)
bpy.data.objects["rotor_mesh"].location = (0, 0, -H)
empty("anchor_cable", (0.052, -0.099, zt + 0.048), root)
empty("anchor_shaft_end", (0.266, 0, H), root)
export("motor_industrial")
if "--xray" in sys.argv:  # preview of the x-ray view, windings tinted by phase
    for n in ("frame", "end_shield_de", "end_shield_nde", "terminal_box", "fan_cowl"):
        bpy.data.objects[n].hide_render = True
    for k, c in (("u", "#c8452f"), ("v", "#d9a21b"), ("w", "#2f6fb5")):
        coil[k].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = srgb(c)
    render("motor_xray", (0.01, 0, 0.132), 1.15, az=-48, el=20, size=(1000, 760), samples=32)
if "--render" in sys.argv:
    render("motor_a", (0.0, 0, 0.135), 1.55, az=-52, el=20)
    render("motor_b", (0.0, 0, 0.135), 1.55, az=-140, el=16, size=(1000, 760), samples=32)
