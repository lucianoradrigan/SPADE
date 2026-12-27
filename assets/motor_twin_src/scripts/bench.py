"""Test bench around the generic 132M motor: bed, shaft line, load machine and instruments. Metres, Z up.
Origin of every file: the motor's own origin (centre of its feet, top of the bed), so all of them are placed at the
same point. Shaft along +X, height 0.132. Generic designs, no brand and no real product."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from kit import *
H = 0.132
R90 = lambda k, ax: Matrix.Rotation(math.radians(90 * k), 4, ax)


def mats():
    cast, rcast = normal_map("n_cast", [(1.0, 60, 1), (0.6, 130, 2)], 1.6), rough_map("r_cast", 0.52, 0.10, 14, 5)
    return dict(
        steel=material("steel_machined", "#c4c7ca", metallic=1.0, rough=0.24), ground=material("bed_ground", "#8f959a", metallic=0.9, rough=0.38, roughtex=rough_map("r_bed", 0.40, 0.12, 9, 21)),
        iron=material("bed_iron", "#4b545b", rough=0.6, normal=cast, nstrength=0.6, roughtex=rcast), frame=material("frame_paint", "#30383f", rough=0.5), zinc=material("zinc_fastener", "#b3b4b0", metallic=1.0, rough=0.38),
        black=material("black_polymer", "#17181a", rough=0.55), rubber=material("rubber", "#0f1011", rough=0.8), panel=material("panel_paint", "#8b949a", rough=0.48, normal=cast, nstrength=0.12),
        load=material("load_paint", "#8d9498", rough=0.5, normal=cast, nstrength=0.45, roughtex=rcast), load2=material("load_dark", "#3b444b", rough=0.45), accent=material("accent_teal", "#1f6f8b", rough=0.4),
        elast=material("elastomer", "#b5402f", rough=0.6), alu=material("aluminium", "#b9bdc1", metallic=1.0, rough=0.34), brass=material("brass_nickel", "#b9b2a0", metallic=1.0, rough=0.3),
        yellow=material("safety_yellow", "#e2b021", rough=0.45), grey=material("trunking", "#9aa1a6", rough=0.6))


def text_png(name, lines, size=(1024, 256), bg="#c9ccce", ink="#16222b"):
    im = Image.new("RGB", size, bg); d = ImageDraw.Draw(im); d.rounded_rectangle((10, 10, size[0] - 10, size[1] - 10), 18, outline=ink, width=5)
    y = 34
    for t, s, b in lines:
        d.text((44, y), t, font=font(s, b), fill=ink); y += int(s * 1.32)
    p = os.path.join(TEX, name + ".jpg"); im.save(p, quality=90); return p


# ===================================================================== bed, frame and panel
def bed():
    reset(); M = mats(); root = empty("bench_frame")
    x0, x1, W, T = -0.34, 1.16, 0.46, 0.060
    # T-slot profile (Y, Z) extruded along X
    pts, slots = [(-W / 2, -T), (W / 2, -T), (W / 2, 0)], [0.165, 0.055, -0.055, -0.165]
    for y in slots:
        pts += [(y + 0.007, 0), (y + 0.007, -0.014), (y + 0.0125, -0.014), (y + 0.0125, -0.024), (y - 0.0125, -0.024), (y - 0.0125, -0.014), (y - 0.007, -0.014), (y - 0.007, 0)]
    pts += [(-W / 2, 0)]
    b = prism(pts, x0, x1, M["iron"], "X", smooth=20)
    top = []
    edges = [W / 2 - 0.002] + [v for y in slots for v in (y + 0.0072, y - 0.0072)] + [-W / 2 + 0.002]
    for a, c in zip(edges[::2], edges[1::2]):
        top.append(box((x1 - x0 - 0.004, a - c, 0.0006), ((x0 + x1) / 2, (a + c) / 2, 0.0001), M["ground"]))
    node("bed", [b] + top, root)
    fr = []; zt, zb = -T, -T - 0.40
    for x in (x0 + 0.05, x1 - 0.05):
        for y in (-0.19, 0.19):
            fr.append(bevel(box((0.06, 0.06, zt - zb - 0.045), (x, y, (zt + zb + 0.045) / 2), M["frame"]), 0.004, 2))
            fr += [cyl(0.032, 0.014, (x, y, zb), M["rubber"], "Z", 32, 0.003), cyl(0.027, 0.010, (x, y, zb + 0.013), M["zinc"], "Z", 32, 0.002), cyl(0.008, 0.030, (x, y, zb + 0.02), M["zinc"], "Z", 20)]
        for z in (zt - 0.03, zb + 0.12):
            fr.append(bevel(box((0.05, 0.32, 0.05), (x, 0, z), M["frame"]), 0.004, 2))
    for y in (-0.19, 0.19):
        for z in (zt - 0.03, zb + 0.12):
            fr.append(bevel(box((x1 - x0 - 0.16, 0.05, 0.05), ((x0 + x1) / 2, y, z), M["frame"]), 0.004, 2))
    node("frame_steel", fr, root)
    # packing plates under the motor (0..) are not needed: both machines have the same shaft height
    # back panel on two posts, front face at y = 0.40
    pn = [bevel(box((1.46, 0.022, 0.98), (0.41, 0.411, 0.56), M["panel"]), 0.004, 2)]
    for x in (-0.24, 1.06):
        pn.append(bevel(box((0.05, 0.05, 1.52), (x, 0.449, 0.29), M["frame"]), 0.004, 2)); pn.append(bevel(box((0.16, 0.16, 0.012), (x, 0.449, zb + 0.006), M["frame"]), 0.003, 1))
        for z in (0.16, 0.96):
            pn += hexbolt(0.008, (x, 0.400, z), (0, -1, 0), M["zinc"])
    for z, a, c in ((0.215, -0.28, 1.10),):       # cable trunking with fingers
        pn.append(bevel(box((c - a, 0.055, 0.050), ((a + c) / 2, 0.373, z), M["grey"]), 0.003, 2))
        for i in range(int((c - a) / 0.012)):
            pn.append(box((0.0035, 0.0565, 0.030), (a + 0.008 + i * 0.012, 0.3730, z - 0.006), M["black"]))
    plate = material("bench_plate", "#ffffff", metallic=0.4, rough=0.4, basetex=text_png("bench_plate", [("SPADE TEST BENCH", 74, True), ("ILLUSTRATIVE MODEL · SIMULATED", 46, False)], (1024, 224)))
    pn.append(quad([(0.28, 0.3995, 0.995), (0.54, 0.3995, 0.995), (0.54, 0.3995, 0.995 + 0.0569), (0.28, 0.3995, 0.995 + 0.0569)], plate))
    node("panel", pn, root)
    export("bench_frame")


# ===================================================================== couplings, torque transducer, guard
def shaftline():
    reset(); M = mats(); root = empty("bench_shaftline"); rot = []
    def hub(xa, xb):
        rot.append(lathe([(xa, 0.0195), (xa, 0.036), (xa + 0.002, 0.038), (xb - 0.002, 0.038), (xb, 0.036), (xb, 0.0195)], M["alu"], "X", 64, (0, 0, H), closed=True))
    def coupling(c):                              # jaw coupling with an elastomer spider, 100 mm long
        hub(c - 0.050, c - 0.012); hub(c + 0.012, c + 0.050)
        for i in range(8):
            a = math.radians(45 * i); s = -1 if i % 2 else 1
            jaw = box((0.021, 0.0125, 0.013), (c + s * 0.0025, 0, 0.0305), M["alu"], 0.0015, 1); rot.append(move(jaw, (0, 0, H), Matrix.Rotation(a, 4, "X")))
            pad = box((0.018, 0.0085, 0.0135), (c, 0, 0.0305), M["elast"], 0.0012, 1); rot.append(move(pad, (0, 0, H), Matrix.Rotation(a + math.radians(22.5), 4, "X")))
        for s in (-1, 1):                         # clamp screw: makes the rotation visible
            sc = socket_screw(0.008, (0, 0, 0), (0, 0, 1), M["black"], M["black"])
            for o in sc:
                rot.append(move(o, (0, 0, H), Matrix.Rotation(math.radians(40 if s < 0 else 220), 4, "X") @ Matrix.Translation((c + s * 0.031, 0, 0.0365))))
            mark = box((0.030, 0.0050, 0.0006), (c + s * 0.031, 0, 0.0382), M["yellow"]); rot.append(move(mark, (0, 0, H), Matrix.Rotation(math.radians(130), 4, "X")))
    coupling(0.258); coupling(0.506)
    rot.append(lathe([(0.262, 0), (0.262, 0.019), (0.502, 0.019), (0.502, 0)], M["steel"], "X", 64, (0, 0, H)))
    piv = empty("shaftline", (0, 0, H), root); node("shaftline_mesh", rot, piv); bpy.data.objects["shaftline_mesh"].location = (0, 0, -H)
    # torque transducer: block body with a round housing, connector and a small display
    c = 0.382; body = [bevel(box((0.092, 0.110, 0.070), (c, 0, 0.035), M["load2"]), 0.003, 2), lathe([(c - 0.046, 0.0205), (c - 0.046, 0.054), (c - 0.043, 0.057), (c + 0.043, 0.057), (c + 0.046, 0.054), (c + 0.046, 0.0205)], M["alu"], "X", 72, (0, 0, H), closed=True),
        bevel(box((0.080, 0.104, 0.080), (c, 0, 0.092), M["load2"]), 0.004, 2), bevel(box((0.066, 0.060, 0.040), (c, 0, H + 0.070), M["load2"]), 0.004, 2)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            body += hexbolt(0.008, (c + sx * 0.032, sy * 0.0455, 0.070), (0, 0, 1), M["zinc"])
        for k in range(6):
            a = math.radians(60 * k + 30); body += [move(o, (0, 0, 0)) for o in socket_screw(0.005, (c + sx * 0.046, 0.046 * math.cos(a), H + 0.046 * math.sin(a)), (sx, 0, 0), M["zinc"], M["black"])]
    body.append(cyl(0.009, 0.020, (c + 0.018, 0.029, H + 0.072), M["brass"], "Y", 24, 0.002))
    node("torque_body", body, root)
    disp = material("torque_display", "#0b1a22", rough=0.3, emit="#0b1a22")
    node("torque_display", [quad([(c - 0.028, -0.0305, H + 0.056), (c + 0.028, -0.0305, H + 0.056), (c + 0.028, -0.0305, H + 0.084), (c - 0.028, -0.0305, H + 0.084)], disp)], root)
    # guard: clear hood in a yellow frame; the app fades it
    glass = material("guard_clear", "#dfeaf0", rough=0.08); glass.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.16
    glass.surface_render_method = "BLENDED"
    g, fr = [], []; ga, gb, gy, gz = 0.196, 0.566, 0.098, 0.262
    g += [box((gb - ga, 0.004, gz - 0.02), ((ga + gb) / 2, s * gy, gz / 2 + 0.01), glass) for s in (-1, 1)] + [box((gb - ga, 2 * gy, 0.004), ((ga + gb) / 2, 0, gz), glass)]
    for x in (ga, gb):
        for s in (-1, 1):
            fr.append(bevel(box((0.012, 0.012, gz), (x, s * gy, gz / 2), M["yellow"]), 0.0015, 1)); fr.append(bevel(box((0.034, 0.030, 0.006), (x, s * (gy + 0.012), 0.003), M["yellow"]), 0.001, 1)); fr += hexbolt(0.006, (x, s * (gy + 0.018), 0.006), (0, 0, 1), M["zinc"])
        fr.append(bevel(box((0.012, 2 * gy, 0.012), (x, 0, gz), M["yellow"]), 0.0015, 1))
    for s in (-1, 1):
        fr.append(bevel(box((gb - ga, 0.012, 0.012), ((ga + gb) / 2, s * gy, gz), M["yellow"]), 0.0015, 1))
    node("guard_glass", g, root); node("guard_frame", fr, root)
    empty("anchor_torque_cable", (c + 0.018, 0.049, H + 0.072), root)
    export("bench_shaftline")


# ===================================================================== load machine
def load_machine():
    reset(); M = mats(); root = empty("load_machine"); c = 0.764
    X = lambda x: c - x                            # built with the drive end towards -X
    fr = []
    # square laminated frame with cooling ribs on the sides
    prof = rrect(0.226, 0.226, 0.030, 6, 0, H)
    fr.append(bevel(prism(prof, X(0.135), X(-0.190), M["load"], "X"), 0.002, 1))
    for s in (-1, 1):
        for i in range(11):
            fr.append(bevel(box((0.300, 0.0085, 0.0046), (c + 0.028, s * 0.1165, H - 0.075 + i * 0.015), M["load"]), 0.0012, 1))
    for i in range(9):
        fr.append(bevel(box((0.120, 0.0046, 0.0080), (c + 0.118, -0.060 + i * 0.015, H + 0.1165), M["load"]), 0.0012, 1))
    for xa, xb in ((X(0.158), X(0.134)), (X(-0.189), X(-0.212))):      # cast end shields
        e = bevel(prism(rrect(0.238, 0.238, 0.034, 6, 0, H), min(xa, xb), max(xa, xb), M["load2"], "X"), 0.004, 3); fr.append(e)
        for sy in (-1, 1):
            for sz in (-1, 1):
                xs, d = (min(xa, xb), -1) if xa < c else (max(xa, xb), 1)
                fr += hexbolt(0.008, (xs, sy * 0.095, H + sz * 0.095), (d, 0, 0), M["zinc"])
    fr.append(lathe([(X(0.158) - 0.0165, 0.0215), (X(0.158) - 0.0165, 0.044), (X(0.158) - 0.013, 0.050), (X(0.158) + 0.001, 0.056), (X(0.158) + 0.001, 0.0215)], M["load2"], "X", 64, (0, 0, H), closed=True))
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = bevel(box((0.060, 0.062, 0.020), (c + 0.025 + sx * 0.115, sy * 0.120, 0.010), M["load2"]), 0.003, 2); fr.append(p)
            fr.append(bevel(box((0.050, 0.030, 0.034), (c + 0.025 + sx * 0.115, sy * 0.096, 0.024), M["load2"]), 0.004, 2)); fr += hexbolt(0.012, (c + 0.025 + sx * 0.115, sy * 0.130, 0.020), (0, 0, 1), M["zinc"])
    # forced-ventilation box at the back
    fan = [bevel(prism(rrect(0.214, 0.214, 0.026, 6, 0, H), X(-0.211), X(-0.300), M["load2"], "X"), 0.004, 2)]
    for r in np.arange(0.018, 0.084, 0.0088):
        fan.append(torus(r, 0.0015, (X(-0.3015), 0, H), M["zinc"], "X", 56, 6))
    for k in range(4):
        w = box((0.0016, 0.0032, 0.166), (X(-0.3015), 0, 0), M["zinc"]); fan.append(move(w, (0, 0, H), Matrix.Rotation(math.radians(45 * k), 4, "X")))
    tb = [bevel(prism(rrect(0.110, 0.120, 0.012, 5, c - 0.020, 0), H + 0.108, H + 0.176, M["load2"], "Z"), 0.003, 2), bevel(prism(rrect(0.116, 0.126, 0.013, 5, c - 0.020, 0), H + 0.176, H + 0.188, M["load2"], "Z"), 0.003, 2)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            tb += socket_screw(0.006, (c - 0.020 + sx * 0.048, sy * 0.053, H + 0.188), (0, 0, 1), M["zinc"], M["black"])
    gl = [prism(hexagon(0.030), 0, 0.008, M["brass"], "Z", ch=0.0006), cyl(0.0125, 0.022, (0, 0, 0.007), M["brass"], "Z", 28, 0.003)]
    tb += [move(o, (c - 0.020, 0.060, H + 0.142), Matrix.Rotation(math.radians(-90), 4, "X")) for o in gl]
    pl = material("load_plate", "#ffffff", metallic=0.5, rough=0.38, basetex=text_png("load_plate", [("LOAD MACHINE", 84, True), ("ILLUSTRATIVE MODEL", 50, False), ("TORQUE: SEE THE RUN", 50, False)], (1024, 330)))
    y = -0.1225; fr += [box((0.100, 0.0040, 0.040), (c + 0.028, y + 0.001, H + 0.000), M["load"], 0.001), quad([(c - 0.020, y - 0.0012, H - 0.0170), (c + 0.076, y - 0.0012, H - 0.0170), (c + 0.076, y - 0.0012, H + 0.0140), (c - 0.020, y - 0.0012, H + 0.0140)], pl)]
    node("load_frame", fr, root); node("load_fan", fan, root); node("load_terminal_box", tb, root)
    sh = lathe([(X(0.266), 0), (X(0.266), 0.0175), (X(0.2645), 0.019), (X(0.176), 0.019), (X(0.174), 0.0208), (X(0.140), 0.0208), (X(0.140), 0)], M["steel"], "X", 64, (0, 0, H))
    key = move(prism(rrect(0.050, 0.0098, 0.0048, 6, X(0.2265), 0), 0.0140, 0.0220, M["zinc"], "Z", ch=0.0003), (0, 0, H))
    piv = empty("load_rotor", (0, 0, H), root); node("load_rotor_mesh", [sh, key], piv); bpy.data.objects["load_rotor_mesh"].location = (0, 0, -H)
    empty("anchor_load_cable", (c - 0.020, 0.090, H + 0.142), root); empty("anchor_load", (c, 0, H), root)
    export("load_machine")


# ===================================================================== instruments
def aux():
    reset(); M = mats(); root = empty("bench_aux"); yp = 0.400      # front face of the panel
    screen = lambda n: material(n, "#0b1a22", rough=0.35, emit="#0b1a22")
    # DC supply on the panel, left
    sx, sz = -0.115, 0.520; w, h, d = 0.250, 0.300, 0.130
    s = [bevel(box((w, d, h), (sx, yp - d / 2, sz), M["load2"]), 0.004, 2), bevel(box((w - 0.014, 0.006, h - 0.014), (sx, yp - d - 0.001, sz), M["panel"]), 0.0025, 2), bevel(box((0.150, 0.004, 0.066), (sx - 0.022, yp - d - 0.005, sz + 0.080), M["black"]), 0.001, 1)]
    for i in range(12):
        for sd in (-1, 1): s.append(box((0.0012, 0.080, 0.0042), (sx + sd * (w / 2 + 0.0002), yp - d / 2, sz - 0.090 + i * 0.015), M["black"]))
    s += [cyl(0.017, 0.016, (sx + 0.085, yp - d - 0.020, sz + 0.080), M["black"], "Y", 40, 0.003), box((0.003, 0.002, 0.012), (sx + 0.085, yp - d - 0.0205, sz + 0.088), M["yellow"])]
    for x, m in ((-0.060, M["elast"]), (-0.015, M["black"])):
        s += [cyl(0.011, 0.022, (sx + x, yp - d - 0.026, sz - 0.085), m, "Y", 32, 0.003), cyl(0.0045, 0.006, (sx + x, yp - d - 0.031, sz - 0.085), M["brass"], "Y", 20)]
    warn = material("bus_label", "#ffffff", rough=0.5, basetex=text_png("bus_label", [("DC BUS", 84, True), ("SIMULATED", 56, False)], (640, 236), "#e2b021"))
    s.append(quad([(sx + 0.020, yp - d - 0.0045, sz - 0.108), (sx + 0.104, yp - d - 0.0045, sz - 0.108), (sx + 0.104, yp - d - 0.0045, sz - 0.077), (sx + 0.020, yp - d - 0.0045, sz - 0.077)], warn))
    node("supply", s, root); node("supply_display", [quad([(sx - 0.092, yp - d - 0.0076, sz + 0.050), (sx + 0.048, yp - d - 0.0076, sz + 0.050), (sx + 0.048, yp - d - 0.0076, sz + 0.110), (sx - 0.092, yp - d - 0.0076, sz + 0.110)], screen("supply_display"))], root)
    empty("anchor_bus", (sx - 0.037, yp - d - 0.030, sz - 0.085), root)
    # braking resistor in a ventilated cage, on the panel above the supply
    rx, rz = -0.115, 0.800; cage = [bevel(box((0.250, 0.012, 0.150), (rx, yp - 0.006, rz), M["alu"]), 0.002, 1)]
    for a in (-1, 1):
        cage.append(bevel(box((0.006, 0.090, 0.150), (rx + a * 0.122, yp - 0.050, rz), M["alu"]), 0.0015, 1))
    for i in range(15):
        cage.append(box((0.240, 0.0016, 0.0042), (rx, yp - 0.0945, rz - 0.070 + i * 0.010), M["alu"]))
    elem = []; hot = material("resistor_element", "#6b625a", metallic=0.6, rough=0.5)
    for k, z in enumerate((-0.042, 0.0, 0.042)):
        elem.append(cyl(0.0125, 0.216, (rx - 0.108, yp - 0.050, rz + z), hot, "X", 28))
        for i in range(34): elem.append(torus(0.0138, 0.0019, (rx - 0.102 + i * 0.0062, yp - 0.050, rz + z), hot, "X", 24, 6))
    node("brake_resistor", cage, root); node("resistor_element", elem, root); empty("anchor_resistor", (rx + 0.090, yp - 0.050, rz - 0.075), root)
    # board plate: where the three control boards sit (standoffs), right of the drive
    bx, bz = 0.590, 0.600; bp = [bevel(box((0.330, 0.006, 0.420), (bx, yp - 0.003, bz), M["black"]), 0.003, 2)]
    node("board_plate", bp, root)
    for n, z in (("c2000", 0.135), ("esp32s3", 0.0), ("rpi5", -0.135)): empty("anchor_board_" + n, (bx, yp - 0.0065, bz + z), root)
    # HMI on an arm, right
    hx, hy, hz = 0.955, 0.250, 0.640
    a = [tube([(hx, yp, hz - 0.02), (hx, yp - 0.05, hz - 0.02), (hx, hy + 0.030, hz)], 0.014, M["frame"], 14), bevel(prism(rrect(0.330, 0.212, 0.012, 6, hx, hz), hy, hy + 0.030, M["black"], "Y"), 0.004, 3)]
    node("hmi", a, root); node("hmi_screen", [quad([(hx - 0.152, hy - 0.0006, hz - 0.0935), (hx + 0.152, hy - 0.0006, hz - 0.0935), (hx + 0.152, hy - 0.0006, hz + 0.0935), (hx - 0.152, hy - 0.0006, hz + 0.0935)], screen("hmi_screen"))], root)
    # emergency stop on the front of the bed, at the right
    ex, ey, ez = 1.075, -0.262, 0.035
    e = [bevel(box((0.074, 0.060, 0.090), (ex, ey, ez - 0.045 + 0.045), M["yellow"]), 0.006, 3), box((0.05, 0.012, 0.06), (ex, -0.236, ez - 0.02), M["frame"])]
    node("estop_box", e, root); red = material("estop_red", "#c0271c", rough=0.35)
    b = [lathe([(0, 0), (0, 0.0225), (-0.006, 0.0232), (-0.012, 0.0205), (-0.0150, 0.0135), (-0.0160, 0)], red, "Y", 48), cyl(0.011, 0.012, (0, 0.0, 0), M["black"], "Y", 24)]
    node("estop_button", [move(o, (ex, ey - 0.041, ez)) for o in b], root, (ex, ey - 0.030, ez))
    # signal tower on the panel
    tx, tz = 1.03, 1.052; t = [cyl(0.010, 0.060, (tx, 0.411, tz), M["alu"], "Z", 24), cyl(0.026, 0.010, (tx, 0.411, tz - 0.002), M["black"], "Z", 36, 0.002)]
    for i, (n, col) in enumerate((("green", "#1f8a4c"), ("amber", "#d9930f"), ("red", "#c0271c"))):
        node("tower_" + n, [cyl(0.0265, 0.040, (tx, 0.411, tz + 0.062 + i * 0.045), material("tower_" + n, col, rough=0.25), "Z", 40, 0.002)], root)
        t.append(cyl(0.0275, 0.005, (tx, 0.411, tz + 0.057 + i * 0.045), M["black"], "Z", 40))
    t.append(cyl(0.0275, 0.010, (tx, 0.411, tz + 0.057 + 3 * 0.045), M["black"], "Z", 40, 0.004)); node("signal_tower", t, root)
    # encoder behind the fan cowl of the motor
    enc = [lathe([(-0.2400, 0), (-0.2400, 0.030), (-0.2430, 0.032), (-0.2780, 0.032), (-0.2830, 0.029), (-0.2830, 0)], M["black"], "X", 56, (0, 0, H)), cyl(0.007, 0.016, (-0.262, 0, H + 0.030), M["brass"], "Z", 24, 0.002)]
    for k in range(3):
        an = math.radians(30 + 120 * k); enc += socket_screw(0.004, (-0.283, 0.022 * math.cos(an), H + 0.022 * math.sin(an)), (-1, 0, 0), M["zinc"], M["black"])
    node("encoder", enc, root); empty("anchor_encoder_cable", (-0.262, 0, H + 0.046), root)
    # triaxial accelerometer on the drive-end shield
    acc = [bevel(box((0.018, 0.018, 0.016), (0.128, 0, H + 0.1325), M["accent"]), 0.0015, 2), cyl(0.004, 0.009, (0.128, 0.009, H + 0.1330), M["brass"], "Y", 20)]
    node("accelerometer", acc, root); empty("anchor_accelerometer_cable", (0.128, 0.020, H + 0.133), root)
    export("bench_aux")


for f in (bed, shaftline, load_machine, aux):
    if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]: f()
