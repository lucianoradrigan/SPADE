"""Two control boards of SPADE's own layout (not replicas of any product):
control_c2000  130 x 59 mm, TMS320F28379D-class MCU in a 176-pin LQFP, four 2x10 stacking headers, isolated debug side
control_esp32s3  26 x 66 mm, ESP32-S3-class module with PCB antenna, two USB-C, 2x22 pins
Board in the XY plane, top face at z = 0.0016."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from kit import *
T = 0.0016
mm = 0.001


class Pcb:
    """Board texture drawn in mm; the same coordinates place the parts, so silkscreen and parts agree."""
    def __init__(s, w, h, S, mask, trace):
        s.w, s.h, s.S, s.mask, s.trace = w, h, S, mask, trace
        s.im = Image.new("RGB", (int(w * S), int(h * S)), mask); s.d = ImageDraw.Draw(s.im)
        s.rng = np.random.default_rng(7)
    def p(s, x, y): return ((x + s.w / 2) * s.S, (s.h / 2 - y) * s.S)
    def line(s, pts, wd=0.2, col=None): s.d.line([s.p(*q) for q in pts], fill=col or s.trace, width=max(1, int(wd * s.S)), joint="curve")
    def rect(s, x, y, w, h, col, r=0.0, outline=None, wd=0.15):
        a, b = s.p(x - w / 2, y + h / 2), s.p(x + w / 2, y - h / 2)
        s.d.rounded_rectangle((*a, *b), r * s.S, fill=col, outline=outline, width=max(1, int(wd * s.S)))
    def disc(s, x, y, r, col):
        a, b = s.p(x - r, y + r), s.p(x + r, y - r); s.d.ellipse((*a, *b), fill=col)
    def via(s, x, y): s.disc(x, y, 0.28, "#b99b56"); s.disc(x, y, 0.13, "#1a1d20")
    def text(s, x, y, t, sz, col="#e9edf0", rot=0, bold=True, anchor="mm"):
        f = font(max(6, int(sz * s.S)), bold); b = s.d.textbbox((0, 0), t, font=f); g = Image.new("L", (b[2] - b[0] + 6, b[3] - b[1] + 6), 0)
        ImageDraw.Draw(g).text((3 - b[0], 3 - b[1]), t, font=f, fill=255); g = g.rotate(rot, expand=True)
        cx, cy = s.p(x, y)
        if anchor == "lm": cx += g.width / 2
        s.im.paste(Image.new("RGB", g.size, col), (int(cx - g.width / 2), int(cy - g.height / 2)), g)
    def bundle(s, pts, n, pitch=0.42, wd=0.17, vias=True):
        """n parallel traces along a polyline of 45/90-degree segments."""
        P = np.array(pts, float); seg = np.diff(P, axis=0); seg /= np.linalg.norm(seg, axis=1)[:, None]
        nrm = np.column_stack([-seg[:, 1], seg[:, 0]])
        for k in range(n):
            o = (k - (n - 1) / 2) * pitch; q = [P[0] + o * nrm[0]]
            for i in range(1, len(P) - 1):
                m = nrm[i - 1] + nrm[i]; m /= np.dot(m, nrm[i]); q.append(P[i] + o * m)
            q.append(P[-1] + o * nrm[-1]); s.line(q, wd)
            if vias: s.via(*q[0]); s.via(*q[-1])
    def pours(s, k=0.035):
        a = np.asarray(s.im).astype(np.int16); n = tile_noise(256, 5, 21); n = np.asarray(Image.fromarray(((n + 1) * 127).astype(np.uint8)).resize(s.im.size, Image.BICUBIC)).astype(float) / 127 - 1
        s.im = Image.fromarray(np.clip(a + (n[..., None] * 255 * k), 0, 255).astype(np.uint8)); s.d = ImageDraw.Draw(s.im)
    def save(s, name): p = os.path.join(TEX, name + ".jpg"); s.im.save(p, quality=91); return p


def mats():
    g = globals()
    g["blk"] = material("epoxy_black", "#1b1c1e", rough=0.62); g["tin"] = material("tin", "#cfd1d0", metallic=1.0, rough=0.28)
    g["gold"] = material("gold", "#d6b25a", metallic=1.0, rough=0.25); g["hdr"] = material("header_plastic", "#141517", rough=0.5)
    g["cer"] = material("ceramic", "#a98d6c", rough=0.5); g["res"] = material("resistor", "#202225", rough=0.4); g["fr4"] = material("fr4_edge", "#a89a63", rough=0.7)
    g["shield"] = material("shield_can", "#c3c6c7", metallic=1.0, rough=0.33); g["led_off"] = material("led_body", "#e8e4d4", rough=0.25)
    g["btn"] = material("button_cap", "#c8a13a", rough=0.4); g["solder"] = material("solder", "#bfc3c5", metallic=1.0, rough=0.35)


def substrate(w, h, r, tex, holes=()):
    core = prism(rrect(w * mm, h * mm, r * mm, 6), 0, T, fr4, "Z")
    if holes:
        cut(core, *[cyl(q * mm, 0.01, (x * mm, y * mm, -0.004), fr4, "Z", 28) for x, y, q in holes])
    me = core.data
    me.materials.append(tex); me.materials.append(material("pcb_back", BACK, rough=0.4, coat=0.3))
    uv = me.uv_layers.new(name="UVMap")
    for f in me.polygons:
        if f.normal.z > 0.9: f.material_index = 1
        elif f.normal.z < -0.9: f.material_index = 2
        for li in f.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (v.x / (w * mm) + 0.5, v.y / (h * mm) + 0.5)
    core["keep_uv"] = True
    return core


def qfp(cx, cy, body, n_side, pitch, hgt=1.4, lead=1.0, label=None, mat=None):
    """Gull-wing quad package; every lead is one 3-segment strip."""
    parts = [bevel(box((body * mm, body * mm, hgt * mm), (cx * mm, cy * mm, T + (0.1 + hgt / 2) * mm), blk), 0.00018, 1)]
    prof = [(body / 2 - 0.1, 0.80), (body / 2 + 0.25, 0.80), (body / 2 + 0.45, 0.10), (body / 2 + lead, 0.06)]
    v, f = [], []
    for side in range(4):
        c, s_ = [(1, 0), (0, 1), (-1, 0), (0, -1)][side]
        for k in range(n_side):
            u = (k - (n_side - 1) / 2) * pitch; b = len(v)
            for r, z in prof:
                for du in (-pitch * 0.26, pitch * 0.26):
                    for dz in (0, 0.13):
                        x, y = r * c - (u + du) * s_, r * s_ + (u + du) * c
                        v.append(((cx + x) * mm, (cy + y) * mm, T + (z + dz) * mm))
            for i in range(3):
                o = b + 4 * i
                f += [(o, o + 4, o + 5, o + 1), (o + 2, o + 3, o + 7, o + 6), (o + 1, o + 5, o + 7, o + 3)]
            o = b + 12; f.append((o, o + 2, o + 3, o + 1))
    parts.append(obj("leads", v, f, tin, 20))
    if label:
        z = T + (hgt + 0.1) * mm + 2e-5; h = body * 0.46
        parts.append(quad([((cx + a * h) * mm, (cy + b * h) * mm, z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], label))
    return parts


def chip_label(name, lines, dot=True, n=512, bg="#1b1c1e"):
    im = Image.new("RGB", (n, n), bg); d = ImageDraw.Draw(im)
    for i, (t, sz) in enumerate(lines):
        f = font(sz, True); b = d.textbbox((0, 0), t, font=f); d.text((n / 2 - (b[0] + b[2]) / 2, n * 0.30 + i * n * 0.17 - (b[1] + b[3]) / 2), t, font=f, fill="#a9adb0")
    if dot: d.ellipse((n * 0.05, n * 0.88, n * 0.11, n * 0.94), fill="#3a3c3f")
    p = os.path.join(TEX, name + ".jpg"); im.save(p, quality=90); return material(name, "#ffffff", rough=0.6, basetex=p)


def soic(cx, cy, w, l, n, pitch=1.27, rot=0, hgt=1.35):
    parts = [bevel(box((w * mm, l * mm, hgt * mm), (0, 0, (0.15 + hgt / 2) * mm), blk), 0.0002, 1)]
    for s in (-1, 1):
        for k in range(n):
            y = (k - (n - 1) / 2) * pitch
            parts += [box((0.55 * mm, 0.4 * mm, 0.18 * mm), (s * (w / 2 + 0.2) * mm, y * mm, 0.75 * mm), tin), box((0.18 * mm, 0.4 * mm, 0.8 * mm), (s * (w / 2 + 0.45) * mm, y * mm, 0.45 * mm), tin),
                      box((0.75 * mm, 0.4 * mm, 0.18 * mm), (s * (w / 2 + 0.75) * mm, y * mm, 0.12 * mm), tin)]
    return [move(p, (cx * mm, cy * mm, T), Matrix.Rotation(math.radians(rot), 4, "Z")) for p in parts]


def passive(pc, x, y, rot, kind, sz=(1.6, 0.8)):
    l, w = sz; h = 0.75 if kind == "c" else 0.45
    pc.rect(x, y, *((l + 1.1, w + 0.15) if rot == 0 else (w + 0.15, l + 1.1)), "#b9bcbb")
    parts = [box((l * 0.56 * mm, w * mm, h * mm), (0, 0, h / 2 * mm), cer if kind == "c" else res)]
    parts += [box((l * 0.22 * mm, (w + 0.02) * mm, (h + 0.02) * mm), (s * l * 0.39 * mm, 0, (h / 2 + 0.01) * mm), tin) for s in (-1, 1)]
    return [move(p, (x * mm, y * mm, T), Matrix.Rotation(math.radians(rot), 4, "Z")) for p in parts]


def socket(pc, cx, cy, cols, rows, pitch=2.54, hgt=8.5, names=None):
    """Stacking female header with a square opening per contact."""
    W, L = cols * pitch, rows * pitch
    parts = [bevel(box((W * mm, L * mm, hgt * mm), (cx * mm, cy * mm, T + hgt / 2 * mm), hdr), 0.00025, 1)]
    v, f = [], []
    for i in range(cols):
        for j in range(rows):
            x, y = cx + (i - (cols - 1) / 2) * pitch, cy + (j - (rows - 1) / 2) * pitch
            pc.disc(x, y, 0.85, "#c9a95a")
            parts.append(box((1.10 * mm, 1.10 * mm, 0.05 * mm), (x * mm, y * mm, T + hgt * mm), DARKHOLE))
            parts.append(box((0.62 * mm, 0.16 * mm, 0.05 * mm), (x * mm, (y + 0.30) * mm, T + (hgt + 0.015) * mm), gold))
            parts.append(box((0.62 * mm, 0.16 * mm, 0.05 * mm), (x * mm, (y - 0.30) * mm, T + (hgt + 0.015) * mm), gold))
            parts.append(cyl(0.32 * mm, 3.0 * mm, (x * mm, y * mm, -3.0 * mm), gold, "Z", 6))
    return parts


def button(pc, x, y, s=6.0, cap=None):
    pc.rect(x, y, s + 0.6, s + 0.6, None, 0.3, "#e9edf0")
    p = [bevel(box((s * mm, s * mm, 3.2 * mm), (x * mm, y * mm, T + 1.6 * mm), hdr), 0.0002, 1), bevel(box(((s - 0.2) * mm, (s - 0.2) * mm, 0.3 * mm), (x * mm, y * mm, T + 3.35 * mm), tin), 0.0001, 1),
         cyl(s * 0.28 * mm, 1.5 * mm, (x * mm, y * mm, T + 3.4 * mm), cap or hdr, "Z", 28, 0.15 * mm)]
    for a in (-1, 1):
        for b in (-1, 1): p.append(box((1.4 * mm, 0.7 * mm, 0.2 * mm), (x * mm + a * (s / 2 + 0.5) * mm, y * mm + b * s * 0.37 * mm, T + 0.1 * mm), tin))
    return p


def usb_c(x, y, rot):
    """Receptacle opening towards local -Y."""
    outer = prism(rrect(8.94 * mm, 3.16 * mm, 1.5 * mm, 7, 0, 1.63 * mm), -4.4 * mm, 3.0 * mm, shield, "Y")
    cut(outer, prism(rrect(8.34 * mm, 2.56 * mm, 1.25 * mm, 7, 0, 1.63 * mm), -5 * mm, 1.8 * mm, shield, "Y"))
    tongue = box((6.7 * mm, 4.6 * mm, 0.7 * mm), (0, -0.9 * mm, 1.63 * mm), blk)
    pads = [box((0.28 * mm, 3.2 * mm, 0.02 * mm), ((k - 5.5) * 0.5 * mm, -1.4 * mm, 1.99 * mm), gold) for k in range(12)]
    legs = [box((1.0 * mm, 1.8 * mm, 0.9 * mm), (a * 4.4 * mm, b * mm, 0.4 * mm), shield) for a in (-1, 1) for b in (-1.6, 2.0)]
    return [move(p, (x * mm, y * mm, T), Matrix.Rotation(math.radians(rot), 4, "Z")) for p in [outer, tongue] + pads + legs]


def led(pc, x, y, name, on, col, rot=0):
    pc.rect(x, y, *((2.9, 1.0) if rot == 0 else (1.0, 2.9)), "#b9bcbb")
    b = [box((1.6 * mm, 0.8 * mm, 0.35 * mm), (0, 0, 0.18 * mm), led_off)]
    m = material(name, col, rough=0.2, emit=col, estrength=3.0 if on else 0.0)
    lens = bevel(box((1.0 * mm, 0.8 * mm, 0.4 * mm), (0, 0, 0.55 * mm), m), 0.0001, 1)
    M = Matrix.Rotation(math.radians(rot), 4, "Z")
    return [move(p, (x * mm, y * mm, T), M) for p in b], move(lens, (x * mm, y * mm, T), M)


def c2000():
    global BACK, DARKHOLE
    reset(); BACK = "#0f2f3d"; mats(); DARKHOLE = material("socket_hole", "#050506", rough=0.9)
    root = empty("control_c2000")
    pc = Pcb(130, 59, 20, "#123c4d", "#1d5266")
    parts, smd = [], []
    mx, my = 6.0, 0.0
    # routing first, everything else is printed over it
    B = pc.bundle
    for sy in (-1, 1):
        B([(mx - 8, sy * 13.6), (mx - 8, sy * 16), (mx - 14, sy * 22), (-17, sy * 22)], 14); B([(mx + 8, sy * 13.6), (mx + 8, sy * 16), (mx + 14, sy * 22), (33, sy * 22)], 14)
        B([(mx + 13.6, sy * 7), (mx + 20, sy * 7), (mx + 27, sy * 14), (47, sy * 14)], 10); B([(mx - 13.6, sy * 7), (mx - 18, sy * 7), (mx - 25, sy * 14), (-31, sy * 14)], 10)
    B([(mx + 13.6, 0), (38, 0), (42, 4), (58, 4)], 9); B([(mx - 13.6, 0), (-24, 0), (-28, -4), (-40, -4)], 8); B([(-46, 12), (-46, 2), (-42, -2), (-42, -14)], 6); B([(50, -8), (56, -14), (56, -24)], 5)
    for _ in range(150):
        x, y = pc.rng.uniform(-63, 63), pc.rng.uniform(-28, 28); pc.via(x, y)
    pc.pours()
    pc.line([(-36.5, 28), (-36.5, -28)], 0.35, "#e9edf0"); pc.text(-38.2, -2, "DEBUG SIDE · ISOLATED", 1.2, rot=90)
    # stacking headers: 2x10 blocks, two per side pair
    hd = []
    for bx, tag in ((-15.0, ("J1/J3", "J2/J4")), (43.0, ("J5/J7", "J6/J8"))):
        for k, sy in enumerate((1, -1)):
            yy = sy * 24.6
            pc.rect(bx + 3.0, yy, 25.4 + 1.0, 5.08 + 1.0, None, 0.3, "#e9edf0", 0.2)
            for o in socket(pc, 0, 0, 10, 2):
                hd.append(move(o, ((bx + 3.0) * mm, yy * mm, 0)))
            pc.text(bx - 12.4, yy, tag[k], 1.7, rot=90)
            for j in range(20):
                pc.disc(bx + 3.0 + (j % 10 - 4.5) * 2.54, yy + (0.5 - j // 10) * 2.54, 0.85, "#c9a95a")
    parts += hd
    # MCU
    pc.rect(mx, my, 27.6, 27.6, None, 0.2, "#e9edf0", 0.2); pc.disc(mx - 14.6, my - 14.6, 0.5, "#e9edf0")
    for side in range(4):
        for k in range(44):
            u = (k - 21.5) * 0.5; c, s_ = [(1, 0), (0, 1), (-1, 0), (0, -1)][side]
            pc.rect(mx + 12.95 * c - u * s_, my + 12.95 * s_ + u * c, *((1.5, 0.28) if side % 2 == 0 else (0.28, 1.5)), "#b9bcbb")
    mcu = qfp(mx, my, 24.0, 44, 0.5, 1.4, 1.0, chip_label("mcu_label", [("C2000 REAL-TIME MCU", 40), ("TMS320F28379D", 58), ("2 x 200 MHz · FPU · TMU", 32)]))
    # debug probe chip, power, crystal
    smd += qfp(-49.0, -4.0, 10.0, 16, 0.5, 1.2, 1.0, chip_label("probe_label", [("DEBUG", 80), ("PROBE", 80)]))
    smd += soic(-49.0, 9.5, 3.9, 9.9, 8) + soic(-41.0, 9.0, 3.9, 4.9, 4) + soic(29.0, -11.0, 3.9, 4.9, 4) + soic(29.5, 9.8, 3.9, 8.6, 7) + soic(52.5, -3.5, 3.9, 4.9, 4, rot=90)
    for x, y in ((mx - 20.0, -9.0), (-55.5, 2.0)):
        smd.append(bevel(prism(rrect(3.2 * mm, 2.5 * mm, 0.4 * mm, 4, x * mm, y * mm), T, T + 0.8 * mm, shield, "Z"), 0.0001, 1)); pc.rect(x, y, 4.2, 3.5, None, 0.2, "#e9edf0")
    for x, y in ((-28.5, 7.5), (51.8, 9.6)):  # power inductor
        smd.append(bevel(box((6.6 * mm, 6.6 * mm, 3.0 * mm), (x * mm, y * mm, T + 1.5 * mm), blk), 0.0007, 2)); pc.rect(x, y, 7.8, 7.8, None, 0.3, "#e9edf0")
        smd.append(cyl(2.2 * mm, 0.1 * mm, (x * mm, y * mm, T + 2.98 * mm), res, "Z", 28))
    for x, y in ((-31.0, 18.0), (54.0, 18.0)):  # electrolytic cans
        smd += [bevel(box((6.6 * mm, 6.6 * mm, 1.2 * mm), (x * mm, y * mm, T + 0.6 * mm), hdr), 0.0008, 1), lathe([(1.1 * mm, 0), (1.1 * mm, 3.1 * mm), (1.6 * mm, 2.95 * mm), (6.6 * mm, 3.1 * mm), (7.0 * mm, 2.8 * mm), (7.0 * mm, 0)], tin, "Z", 32, (x * mm, y * mm, T))]
    # passives in orderly groups
    def grp(x, y, nx, ny, dx, dy, rot, kinds="cr"):
        out = []
        for i in range(nx):
            for j in range(ny): out += passive(pc, x + i * dx, y + j * dy, rot, kinds[(i + j) % len(kinds)])
        return out
    smd += grp(mx - 9, 16.2, 9, 1, 2.25, 0, 90, "c") + grp(mx - 9, -16.2, 9, 1, 2.25, 0, 90, "c") + grp(mx + 16.6, -8, 1, 7, 0, 2.6, 0, "crc") + grp(mx - 16.6, -4.2, 1, 5, 0, 2.6, 0, "cr")
    smd += grp(36, -13, 5, 2, 2.4, 3.2, 90) + grp(36.5, 9.0, 4, 2, 2.4, 3.4, 90, "rc") + grp(-58, -10, 1, 5, 0, 1.9, 0) + grp(-55, -12.0, 5, 1, 2.3, 0, 90, "rrc") + grp(-33.0, -9.5, 1, 6, 0, 1.9, 0, "rc") + grp(45.5, 3.8, 1, 4, 0, 1.9, 0)
    smd += grp(-26.0, -13.5, 5, 1, 2.3, 0, 90, "cr")
    # user parts
    btns = button(pc, 24.0, -2.2 + 0.0, 4.5, btn); pc.text(28.6, -2.2, "RESET", 1.2, rot=90)
    leds = {}
    for i, (n, c, on, x, y) in enumerate((("power", "#7fe0a0", True, -58.5, 9.0), ("status", "#4f9ff0", False, 47.0, -11.5), ("fault", "#f0604c", False, 51.0, -11.5))):
        b, l = led(pc, x, y, "led_" + n, on, c); smd += b; leds[n] = l; pc.text(x, y - 1.7, n.upper(), 1.1)
    # USB-C, pin strips with jumpers, 5-pin encoder and analogue connectors
    conn = usb_c(-61.0, -4.0, 90 + 180); pc.text(-57.6, -10.5 - 5, "USB", 1.4)
    for x, y, n in ((-36.5, 14.0, 5), (-36.5, -18.0, 5)):  # isolation jumpers bridge the line
        for k in range(n):
            yy = y + (k - (n - 1) / 2) * 2.54
            conn.append(bevel(box((5.0 * mm, 2.3 * mm, 6.0 * mm), (x * mm, yy * mm, T + 3.2 * mm), hdr), 0.0002, 1))
            for s in (-1, 1): conn.append(box((0.64 * mm, 0.64 * mm, 1.2 * mm), ((x + s * 1.27) * mm, yy * mm, T + 6.6 * mm), gold))
    for x, y, tag in ((60.8, -9.5, "ENCODER"), (60.8, 7.0, "CURRENT SENSE")):
        y0 = y
        w = 2.5 * 5 + 2.4
        shell = box((6.2 * mm, w * mm, 6.8 * mm), (x * mm, y0 * mm, T + 3.4 * mm), LIGHT := material("jst_" + tag[0], "#e7e4d8", rough=0.5), 0.0002, 1)
        cut(shell, box((4.6 * mm, (w - 1.4) * mm, 7 * mm), (x * mm, y0 * mm, T + 5.0 * mm), LIGHT))
        conn.append(shell)
        for k in range(5): conn.append(box((0.6 * mm, 0.6 * mm, 4.6 * mm), (x * mm, (y0 + (k - 2) * 2.5) * mm, T + 3.4 * mm), tin))
        pc.text(x - 4.4, y0, tag, 1.2, rot=90)
    holes = [(-61.5, 25.8, 1.6), (-61.5, -25.8, 1.6), (61.5, 25.8, 1.6), (61.5, -25.8, 1.6)]
    for x, y, r in holes: pc.disc(x, y, 2.9, "#c9a95a")
    pc.text(-50.0, 24.6, "SPADE", 4.0); pc.text(-51.5, 20.4, "CONTROL BOARD", 1.7); pc.text(-52.5, 17.8, "C2000 · ILLUSTRATIVE", 1.1, bold=False)
    pc.text(-49.5, -24.5, "LOGIC 3.3 V ONLY", 1.6); pc.text(-49.5, -21.7, "DO NOT CONNECT TO MAINS", 1.2, bold=False)
    tex = material("pcb_top", "#ffffff", rough=0.36, basetex=pc.save("pcb_c2000"), coat=0.35)
    sub = substrate(130, 59, 2.5, tex, holes)
    node("pcb", [sub], root); node("mcu", mcu, root); node("components", smd + btns, root); node("headers", hd, root); node("connectors", conn, root)
    for n, l in leds.items(): node("led_" + n, [l], root)
    empty("anchor_pwm", (0.046, 0.0246, 0.0102), root); empty("anchor_usb", (-0.0654, -0.004, 0.0032), root); empty("anchor_encoder", (0.0608, -0.0095, 0.008), root)
    export("control_c2000")
    if "--render" in sys.argv:
        render("c2000_a", (0, 0, 0.002), 0.30, az=-68, el=38, samples=40, floor=-0.0035, size=(1400, 860), bg="#aab1b7", light=0.8)


def esp32():
    global BACK, DARKHOLE
    reset(); BACK = "#0b0c0e"; mats(); DARKHOLE = material("socket_hole", "#050506", rough=0.9)
    root = empty("control_esp32s3")
    W, L = 27.0, 68.0
    pc = Pcb(W, L, 34, "#131518", "#23272c")
    y0 = L / 2
    pc.bundle([(-6, 6), (-6, 0), (-3, -3), (-3, -14)], 7, 0.5); pc.bundle([(6, 6), (6, 2), (4, 0), (4, -12)], 6, 0.5); pc.bundle([(-9.5, 20), (-9.5, -20)], 3, 0.6); pc.bundle([(9.5, 20), (9.5, -20)], 3, 0.6)
    for _ in range(55): pc.via(pc.rng.uniform(-10, 10), pc.rng.uniform(-31, 6))
    pc.pours(0.02)
    left = "3V3 RST 4 5 6 7 15 16 17 18 8 3 46 9 10 11 12 13 14 5V GND GND".split(); right = "GND TX RX 1 2 42 41 40 39 38 37 36 35 0 45 48 47 21 20 19 GND GND".split()
    pins = []
    for sx, names in ((-1, left), (1, right)):
        for k, n in enumerate(names):
            x, y = sx * 11.43, (10.5 - k) * 2.54
            pc.disc(x, y, 0.95, "#c9a95a"); pc.text(sx * 9.1, y, n, 1.15)
            pins.append(lathe([(0, 0.85 * mm), (0.35 * mm, 0.62 * mm), (0.9 * mm, 0.34 * mm), (0.95 * mm, 0)], solder, "Z", 12, (x * mm, y * mm, T)))
            pins.append(box((0.64 * mm, 0.64 * mm, 10.2 * mm), (x * mm, y * mm, -4.0 * mm), gold))
        pins.append(bevel(box((2.5 * mm, 22 * 2.54 * mm, 2.5 * mm), (sx * 11.43 * mm, -0.0, -1.27 * mm), hdr), 0.0002, 1))
    # module: carrier, antenna, shield
    my = y0 - 12.0
    ant = Pcb(18, 25.5, 34, "#111315", "#c99a4a")
    zig, x, up = [(-7.6, 7.2)], -7.6, True
    for i in range(7):
        zig.append((x, 11.6 if up else 8.0)); x += 2.0; zig.append((x, 11.6 if up else 8.0)); up = not up
    ant.line(zig, 0.55); ant.line([(-7.6, 7.2), (-5.4, 7.2)], 0.55)
    modt = material("module_top", "#ffffff", rough=0.45, basetex=ant.save("module_top"))
    carrier = prism(rrect(18 * mm, 25.5 * mm, 0.2 * mm, 2, 0, my * mm), T + 0.05 * mm, T + 0.85 * mm, blk, "Z")
    mod = [carrier, quad([(-9 * mm, (my - 12.75) * mm, T + 0.87 * mm), (9 * mm, (my - 12.75) * mm, T + 0.87 * mm), (9 * mm, (my + 12.75) * mm, T + 0.87 * mm), (-9 * mm, (my + 12.75) * mm, T + 0.87 * mm)], modt)]
    can = bevel(prism(rrect(15.8 * mm, 17.4 * mm, 0.7 * mm, 4, 0, (my - 3.2) * mm), T + 0.85 * mm, T + 3.1 * mm, shield, "Z"), 0.00028, 3)
    mod.append(can)
    lab = Image.new("RGB", (640, 700), "#b9bcbd"); d = ImageDraw.Draw(lab)
    for t, s, yy in (("ESP32-S3", 92, 170), ("Wi-Fi · Bluetooth LE", 44, 285), ("dual core 240 MHz", 44, 345), ("SPADE · ILLUSTRATIVE", 36, 560)):
        f = font(s, True); b = d.textbbox((0, 0), t, font=f); d.text((320 - (b[0] + b[2]) / 2, yy), t, font=f, fill="#3b3f42")
    p = os.path.join(TEX, "module_label.jpg"); lab.save(p, quality=90)
    lm = material("module_label", "#ffffff", metallic=0.85, rough=0.36, basetex=p)
    cy, a, b = my - 3.2, 7.0, 7.7
    mod.append(quad([(-a * mm, (cy - b) * mm, T + 3.12 * mm), (a * mm, (cy - b) * mm, T + 3.12 * mm), (a * mm, (cy + b) * mm, T + 3.12 * mm), (-a * mm, (cy + b) * mm, T + 3.12 * mm)], lm))
    for sx in (-1, 1):
        for k in range(14): mod.append(cyl(0.45 * mm, 0.5 * mm, (sx * 9.0 * mm, (my - 10.2 + k * 1.27) * mm, T + 0.0 * mm), gold, "Z", 10))
    smd = []
    smd += qfp(-3.4, -12.0, 5.0, 7, 0.5, 0.85, 0.5) + soic(4.6, -11.0, 3.5, 6.5, 2, 4.6, 0, 1.6)
    def P(x, y, r, k): return passive(pc, x, y, r, k, (1.0, 0.5))
    for i in range(6): smd += P(-5.5 + i * 2.1, -5.4, 90, "cr"[i % 2])
    for i in range(5): smd += P(-5.2 + i * 2.6, -17.6, 90, "rc"[i % 2])
    for i in range(3): smd += P(0.6, -9.5 - i * 1.8, 0, "crc"[i])
    btns = button(pc, -5.0, -22.8, 3.8, btn) + button(pc, 5.0, -22.8, 3.8, btn); pc.text(-5.0, -19.9, "BOOT", 1.15); pc.text(5.0, -19.9, "RST", 1.15)
    con = usb_c(-5.2, -30.2, 0) + usb_c(5.2, -30.2, 0); pc.text(-5.2, -26.3, "UART", 1.1); pc.text(5.2, -26.3, "USB", 1.1)
    leds = {}
    for n, c, on, x, y in (("power", "#f0604c", True, 0.0, -20.4), ("status", "#4f9ff0", False, 0.0, -24.0)):
        bb, l = led(pc, x, y, "led_" + n, on, c, 90); smd += bb; leds[n] = l
    pc.text(0, -2.6, "SPADE NODE", 1.7)
    tex = material("pcb_top", "#ffffff", rough=0.36, basetex=pc.save("pcb_esp32s3"), coat=0.35)
    sub = substrate(W, L, 1.0, tex)
    node("pcb", [sub], root); node("module", mod, root); node("components", smd + btns, root); node("pins", pins, root); node("connectors", con, root)
    for n, l in leds.items(): node("led_" + n, [l], root)
    empty("anchor_usb", (-0.0052, -0.0350, 0.0032), root); empty("anchor_link", (0.01143, 0.0241, 0.002), root)
    export("control_esp32s3")
    if "--render" in sys.argv:
        render("esp32_a", (0, 0, 0.0), 0.19, az=-58, el=36, samples=40, floor=-0.0092, size=(1100, 900), bg="#aab1b7", light=0.8)


if "--esp32" not in sys.argv: c2000()
if "--c2000" not in sys.argv: esp32()
