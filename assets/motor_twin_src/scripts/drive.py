"""Generic book-style variable-frequency drive, about 170 x 330 x 205 mm. Front towards -Y, wall at +Y.
Nodes for the app: `display` (UV 0-1, own material), `led_power`, `led_run`, `led_fault`, anchors U/V/W/PE."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from kit import *

reset()
W, HT, D = 0.170, 0.330, 0.205
grain = normal_map("n_plastic", [(1.0, 110, 11), (0.5, 60, 12)], 1.1)
rgrain = rough_map("r_plastic", 0.56, 0.07, 20, 15)
dark = material("polymer_dark", "#2a2e33", rough=0.56, normal=grain, nstrength=0.4, roughtex=rgrain)
light = material("polymer_light", "#c9cdd0", rough=0.55, normal=grain, nstrength=0.35, roughtex=rgrain)
accent = material("accent", "#1f6f8b", rough=0.4)
black = material("black", "#101113", rough=0.6)
alu = material("aluminium", "#b9bdc1", metallic=1.0, rough=0.34)
zinc = material("zinc_fastener", "#b3b4b0", metallic=1.0, rough=0.36)
sheet = material("galvanised", "#9fa4a8", metallic=1.0, rough=0.42)
rubber = material("rubber", "#0f1011", rough=0.8)
green = material("terminal_green", "#2f7d4a", rough=0.5)
grey = material("terminal_grey", "#8b9196", rough=0.5)
glass = material("key_rubber", "#3a3f45", rough=0.62)
root = empty("drive")
yb, yf = D / 2, -D / 2

# ------------- heatsink and back plate
hs = [box((0.160, 0.008, 0.300), (0, yb - 0.052, HT / 2), alu)]
for i in range(27):
    hs.append(box((0.0018, 0.044, 0.300), (-0.0754 + i * 0.0058, yb - 0.027, HT / 2), alu))
back = [box((W - 0.004, 0.003, HT - 0.012), (0, yb - 0.0015, HT / 2), sheet)]
for s in (-1, 1):  # side cheeks around the fins
    back.append(bevel(box((0.0025, 0.050, 0.306), (s * 0.0805, yb - 0.027, HT / 2), dark), 0.0006, 1))
for z, s in ((0, -1), (HT, 1)):  # mounting lugs
    for x in (-0.055, 0.055):
        lug = prism(rrect(0.030, 0.044, 0.008, 5, x, z + s * 0.006), yb - 0.0062, yb - 0.0031, sheet, "Y")
        cut(lug, cyl(0.0033, 0.02, (x, yb - 0.01, z + s * 0.018), sheet, "Y", 20))
        back.append(lug)

# ------------- main housing: outline in side view (Y, Z), extruded in X, so the front is gently stepped
def side(pts, x0, x1, mat, b, segs=3):
    return bevel(prism(pts, x0, x1, mat, "X"), b, segs, 30)
yh = yb - 0.056
body = [side([(yh, 0.070), (yf + 0.022, 0.070), (yf + 0.016, 0.078), (yf + 0.016, HT - 0.020), (yf + 0.026, HT - 0.008), (yh, HT - 0.008)], -W / 2, W / 2, dark, 0.0045)]
# lower connection compartment (open towards the bottom)
body.append(side([(yh, 0.004), (yh - 0.012, 0.004), (yh - 0.012, 0.074), (yh, 0.074)], -W / 2 + 0.001, W / 2 - 0.001, dark, 0.0012, 1))
for s in (-1, 1):
    body.append(side([(yh, 0.004), (yf + 0.052, 0.004), (yf + 0.026, 0.040), (yf + 0.024, 0.076), (yh, 0.076)], s * (W / 2 - 0.0035), s * (W / 2 - 0.0002), dark, 0.0009, 1))
# side louvres
for s in (-1, 1):
    for r in range(3):
        for i in range(15):
            z = 0.110 + r * 0.066 + i * 0.0036
            if z > 0.292: continue
            v = box((0.0012, 0.064, 0.0017), (s * (W / 2 + 0.0001), -0.012, z), black)
            body.append(v)
# top ventilation slots
for i in range(23):
    body.append(box((0.0036, 0.078, 0.0010), (-0.066 + i * 0.0060, -0.006, HT - 0.0079), black))

# ------------- light front cover with a vertical accent line
cover = [side([(yf + 0.0185, 0.082), (yf + 0.004, 0.082), (yf + 0.0005, 0.088), (yf + 0.0005, HT - 0.034), (yf + 0.010, HT - 0.0185), (yf + 0.0185, HT - 0.0165)], -W / 2 + 0.006, W / 2 - 0.006, light, 0.0040, 4)]
cover.append(bevel(box((0.0030, 0.0012, 0.200), (-W / 2 + 0.0165, yf + 0.0002, 0.190), accent), 0.0004, 1))
for x in (-0.050, 0.050):  # captive screws of the cover
    cover += [move(o, (0, 0, 0)) for o in socket_screw(0.0050, (x, yf + 0.0006, 0.0965), (0, -1, 0), zinc, black)]
# finger grips
for s in (-1, 1):
    for i in range(5):
        cover.append(bevel(box((0.0022, 0.010, 0.0016), (s * (W / 2 - 0.0055), yf + 0.010, 0.150 + i * 0.0042), light), 0.0005, 1))

# ------------- keypad: recessed bezel, display, keys, LEDs
kx, kz = 0.010, 0.232
kp = [bevel(prism(rrect(0.094, 0.132, 0.007, 6, kx, kz), yf - 0.0035, yf + 0.004, dark, "Y"), 0.0014, 3),
      bevel(prism(rrect(0.0800, 0.0470, 0.0030, 4, kx, kz + 0.0315), yf - 0.0042, yf - 0.001, black, "Y"), 0.0005, 2)]
def key(x, z, w, h, mat, r=0.0026):
    return bevel(prism(rrect(w, h, r, 5, kx + x, kz + z), yf - 0.0062, yf - 0.001, mat, "Y"), 0.0008, 2)
grn, red = material("key_green", "#2e8b57", rough=0.55), material("key_red", "#b23a30", rough=0.55)
kp += [key(-0.0285, -0.0440, 0.0225, 0.0140, grn), key(0.0285, -0.0440, 0.0225, 0.0140, red), key(0, -0.0440, 0.0225, 0.0140, glass)]
kp += [key(0, -0.0095, 0.0150, 0.0088, glass), key(0, -0.0270, 0.0150, 0.0088, glass), key(-0.0165, -0.0182, 0.0110, 0.0115, glass), key(0.0165, -0.0182, 0.0110, 0.0115, glass), key(-0.0335, -0.0182, 0.0125, 0.0088, glass),
       key(0.0335, -0.0182, 0.0125, 0.0088, glass)]

def legend():
    """Printed legends of the keypad and the brand-free name, one transparent-looking dark label."""
    S = 14; w, h = 94, 132  # mm
    im = Image.new("RGB", (w * S, h * S), "#2a2e33"); d = ImageDraw.Draw(im)
    cx, cz = w / 2, h / 2
    def t(x, z, s, sz, col="#dfe4e8", bold=True):
        f = font(int(sz * S), bold); b = d.textbbox((0, 0), s, font=f)
        d.text(((cx + x) * S - (b[0] + b[2]) / 2, (cz - z) * S - (b[1] + b[3]) / 2), s, font=f, fill=col)
    t(-24, 60.2, "SPADE DRIVE", 4.0)
    t(-28.5, -54.5, "RUN", 3.0); t(0, -54.5, "LOC/REM", 3.0); t(28.5, -54.5, "STOP", 3.0)
    t(-33.5, -26.6, "ESC", 2.8); t(33.5, -26.6, "OK", 2.8)
    for i, s in enumerate(("POWER", "RUN", "FAULT")):
        t(6 + i * 14.5, 57.4, s, 2.1, "#aeb6bd", False)
    p = os.path.join(TEX, "drive_legend.jpg"); im.save(p, quality=90); return p
lg = material("legend", "#ffffff", rough=0.56, basetex=legend())
def fq(cx, cz, w, h, y, m, nm="label"):
    return quad([(cx - w / 2, y, cz - h / 2), (cx + w / 2, y, cz - h / 2), (cx + w / 2, y, cz + h / 2), (cx - w / 2, y, cz + h / 2)], m, nm)
# UV window: the label covers 90 x 128 of the 94 x 132 mm drawing
lq = fq(kx, kz, 0.0870, 0.1250, yf - 0.00358, lg)
for i, (u, v) in enumerate(((3.5 / 94, 3.5 / 132), (90.5 / 94, 3.5 / 132), (90.5 / 94, 128.5 / 132), (3.5 / 94, 128.5 / 132))):
    lq.data.uv_layers[0].data[i].uv = (u, v)
kp.append(lq)
def glyphs():
    """Arrows and key symbols as thin raised prints."""
    wht = material("print_white", "#e4e8eb", rough=0.5); out = []
    y0, y1 = yf - 0.00645, yf - 0.0060
    def tri(x, z, rot, s=0.0026):
        pts = [(kx + x + s * math.cos(math.radians(rot + a)), kz + z + s * math.sin(math.radians(rot + a))) for a in (0, 120, 240)]
        out.append(prism(pts, y0, y1, wht, "Y"))
    tri(0, -0.0095, 90); tri(0, -0.0270, -90); tri(-0.0165, -0.0182, 180); tri(0.0165, -0.0182, 0); tri(-0.0285, -0.0440, 0, 0.0034)
    out.append(prism([(kx + 0.0285 + a, kz - 0.0440 + b) for a, b in ((-.0024, -.0024), (.0024, -.0024), (.0024, .0024), (-.0024, .0024))], y0, y1, wht, "Y"))
    return out
kp += glyphs()

def screen():
    """Default screen (static). The app replaces this texture with values of the run being replayed."""
    im = Image.new("RGB", (1024, 576), "#0b1a22"); d = ImageDraw.Draw(im)
    c1, c2, c3 = "#d8f3fb", "#6fb7cc", "#1f6f8b"
    d.rectangle((0, 0, 1024, 84), fill="#12303d"); d.text((36, 18), "DRY RUN", font=font(42, True), fill="#f0c35a"); d.text((760, 18), "SIMULATED", font=font(36, True), fill=c2)
    d.text((36, 118), "0", font=font(210, True), fill=c1); d.text((300, 250), "rad/s", font=font(64), fill=c2)
    for i, (k, v) in enumerate((("Vdc", "330 V"), ("Iq", "0 A"), ("Te", "0 N·m"))):
        x = 36 + i * 330; d.line((x, 400, x + 290, 400), fill=c3, width=3); d.text((x, 416), k, font=font(38), fill=c2); d.text((x, 468), v, font=font(62, True), fill=c1)
    p = os.path.join(TEX, "drive_screen.png"); im.save(p); return p
scr = screen()
smat = material("display_screen", "#05090c", rough=0.12, basetex=scr, emit=scr, estrength=1.1)
display = fq(kx, kz + 0.0315, 0.0736, 0.0414, yf - 0.00435, smat, "display")
leds = {}
for i, (n, c, e) in enumerate((("power", "#7fe0a0", 3.0), ("run", "#1d4d30", 0.0), ("fault", "#5a1c18", 0.0))):
    m = material("led_" + n, c, rough=0.2, emit=c, estrength=e)
    leds[n] = lathe([(0, 0), (0.0, 0.00155), (-0.0010, 0.00145), (-0.0016, 0.0008), (-0.0018, 0)], m, "Y", 16, (kx + 0.006 + i * 0.0145, yf - 0.0035, kz + 0.0608))

# ------------- labels: warning and rating plate
def warn():
    im = Image.new("RGB", (1100, 300), "#f3c417"); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1099, 299), outline="#111", width=8)
    d.polygon([(150, 32), (270, 250), (30, 250)], fill="#111"); d.polygon([(150, 68), (240, 234), (60, 234)], fill="#f3c417")
    d.polygon([(160, 95), (122, 170), (148, 170), (134, 222), (182, 150), (154, 150), (172, 95)], fill="#111")
    d.text((305, 36), "WARNING", font=font(72, True), fill="#111")
    d.text((305, 128), "Hazardous voltage. Disconnect mains and", font=font(37), fill="#111"); d.text((305, 176), "wait for the DC link to discharge", font=font(37), fill="#111"); d.text((305, 224), "before opening the cover.", font=font(37), fill="#111")
    p = os.path.join(TEX, "drive_warning.jpg"); im.save(p, quality=90); return p
cover.append(fq(0.006, 0.1235, 0.110, 0.030, yf + 0.0002, material("warning_label", "#ffffff", rough=0.45, basetex=warn())))

# ------------- power terminals, control terminals
def text_strip(items, name, px=120, bg="#e6e9eb"):
    im = Image.new("RGB", (px * len(items), 96), bg); d = ImageDraw.Draw(im)
    for i, s in enumerate(items):
        f = font(58, True); b = d.textbbox((0, 0), s, font=f); d.text((px * i + px / 2 - (b[0] + b[2]) / 2, 48 - (b[1] + b[3]) / 2), s, font=f, fill="#15191c")
        if i: d.line((px * i, 8, px * i, 88), fill="#8a9094", width=3)
    p = os.path.join(TEX, name + ".jpg"); im.save(p, quality=90); return p
names = ["L1", "L2", "L3", "DC+", "DC−", "U", "V", "W", "PE"]
pitch = 0.0166; x0 = -pitch * 4
ty = yh - 0.012
term = [box((pitch * 9 + 0.004, 0.026, 0.030), (0, ty - 0.013, 0.036), black, 0.001, 1)]
for i, n in enumerate(names):
    x = x0 + i * pitch
    if i: term.append(box((0.0014, 0.036, 0.036), (x - pitch / 2, ty - 0.017, 0.037), black, 0.0004, 1))
    term.append(box((0.0125, 0.0075, 0.013), (x, ty - 0.0270, 0.030), green if n == "PE" else sheet, 0.0006, 1))
    term += [move(o, (0, 0, 0)) for o in socket_screw(0.0056, (x, ty - 0.0262, 0.0435), (0, -1, 0), zinc, black)]
    term.append(cyl(0.0032, 0.004, (x, ty - 0.0270, 0.0212), black, "Z", 14))
term.append(fq(0, 0.0575, pitch * 9, pitch * 0.62, ty - 0.0264, material("terminal_marks", "#ffffff", rough=0.5, basetex=text_strip(names, "drive_marks"))))
term.append(box((pitch * 9, 0.004, 0.0115), (0, ty - 0.0243, 0.0575), light, 0.0004, 1))
for i in range(16):  # pluggable control terminals behind
    x = -0.060 + i * 0.0051
    term += [box((0.0047, 0.012, 0.012), (x, ty - 0.046, 0.0660), green, 0.0004, 1), cyl(0.0014, 0.0004, (x, ty - 0.0524, 0.0672), zinc, "Y", 10)]
# ------------- gland plate, motor cable (three phases + PE) leaving downwards
gp = [bevel(prism([(yh, 0.0), (yf + 0.050, 0.0), (yf + 0.050, 0.0022), (yh, 0.0022)], -W / 2 + 0.004, W / 2 - 0.004, sheet, "X"), 0.0004, 1)]
brass = material("brass_nickel", "#b9b2a0", metallic=1.0, rough=0.3)
for x, d in ((-0.050, 0.024), (0.0, 0.017), (0.050, 0.024)):
    yy = -0.018
    for p in (prism(hexagon(d * 1.12), 0, 0.006, brass, "Z", ch=0.0006), prism(hexagon(d * 1.05, rot=30), 0.0062, 0.018, brass, "Z", ch=0.0008),
              lathe([(0.018, d * 0.48), (0.022, d * 0.44), (0.0245, d * 0.33), (0.0245, d * 0.24), (0.019, d * 0.24)], brass, "Z", 28), lathe([(0.0185, 0), (0.0238, 0), (0.0238, d * 0.245), (0.0185, d * 0.245)], rubber, "Z", 20)):
        gp.append(move(p, (x, yy, 0.0), Matrix.Rotation(math.pi, 4, "X")))

# ------------- wires from the terminals to the glands: mains (left), motor (right); u, v, w are own nodes
wires = {}
wc = {"u": "#3b2a22", "v": "#17181a", "w": "#7d8287", "pe": "#4f8a2f"}
for k, i, gx in (("u", 5, 0.046), ("v", 6, 0.050), ("w", 7, 0.054), ("pe", 8, 0.050)):
    x = x0 + i * pitch
    wires[k] = tube([(x, ty - 0.0270, 0.0255), (x, ty - 0.0290, 0.0165), ((x + gx) / 2, (ty - 0.027 - 0.018) / 2 - 0.004, 0.0095), (gx, -0.018 - (0.004 if k == "pe" else 0), 0.0015)], 0.0024, material("wire_" + k, wc[k], rough=0.45), 12, res=6)
mains = [tube([(x0 + i * pitch, ty - 0.0270, 0.0255), (x0 + i * pitch, ty - 0.0290, 0.0165), ((x0 + i * pitch + gx) / 2, (ty - 0.027 - 0.018) / 2 - 0.004, 0.0095), (gx, -0.018, 0.0015)], 0.0024, material("wire_l%d" % (i + 1), c, rough=0.45), 12, res=6)
         for i, gx, c in ((0, -0.054, "#3b2a22"), (1, -0.050, "#17181a"), (2, -0.046, "#7d8287"))]
node("wires_mains", mains, root)
for k, o in wires.items():
    node("wire_" + k, [o], root)
node("heatsink", hs, root); node("back_plate", back, root); node("housing", body, root); node("front_cover", cover, root); node("keypad", kp, root)
node("terminals", term, root); node("gland_plate", gp, root); node("display", [display], root)
bpy.data.objects["display"].data.name = "display"
for n, o in leds.items():
    node("led_" + n, [o], root)
for i, n in enumerate(names):
    if n in ("U", "V", "W", "PE"):
        empty("anchor_" + n.lower(), (x0 + i * pitch, ty - 0.027, 0.0235), root)
empty("anchor_motor_cable", (0.050, -0.018, -0.0245), root)
empty("anchor_control", (-0.022, ty - 0.053, 0.066), root)
export("drive_vfd")
if "--render" in sys.argv:
    render("drive_a", (0, 0, 0.165), 1.25, az=-62, el=14, samples=48, floor=-0.03, size=(1000, 1200), wall=yb, bg="#8f989f", light=0.62)
    render("drive_b", (0.01, -0.09, 0.19), 0.62, az=-84, el=8, samples=32, floor=-0.03, size=(1000, 900), wall=yb, bg="#8f989f", light=0.62)
