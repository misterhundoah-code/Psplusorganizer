# Our own shopfront, seen from the pavement: the wall, the marquee sign and the paving outside the door.
# Built with the same helpers, lights and exposure as the street opposite (the top part of scene.py), so the two match.
# WORK=<folder> python3 front.py [preview]   needs: pip install bpy svgelements shapely
# x is metres from the middle of the shop's door, y runs from 0 (the glass) towards the street (negative), z is up.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(HERE + "/scene.py").read(); exec(SRC.split("\nS=dict")[0]); exec("def pbr(" + SRC.split("def pbr(")[1].split("\nwalk=")[0])
from svgelements import SVG, Path, Shape, Circle
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
PREVIEW = len(sys.argv) > 1
NAVY = srgb("#2744b4"); DEEP = srgb("#182c80"); GOLD = srgb("#f0b21c")
def bev(o, w=.006, n=2):
    m = o.modifiers.new("b", "BEVEL"); m.width = w; m.segments = n; m.limit_method = "ANGLE"; return o
def gloss(name, c, r=.38, coat=.5):
    m = mat(name, c, r); b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = .2; return m
navy = gloss("navyp", NAVY); deep = gloss("deepp", DEEP); gold = gloss("goldp", GOLD, .35)
# a wall with openings, its texture laid out in metres
def wallmesh(m, x0, x1, z0, z1, holes, thick=.24, scale=1.4, y=0):
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]}); zs = sorted({z0, z1, *[h[2] for h in holes], *[h[3] for h in holes]})
    V = []; F = []; UV = []
    def quad(ps, uv): n = len(V); V.extend(ps); F.append((n, n + 1, n + 2, n + 3)); UV.extend(uv)
    solid = lambda i, k: 0 <= i < len(xs) - 1 and 0 <= k < len(zs) - 1 and not any(h[0] <= xs[i] and xs[i + 1] <= h[1] and h[2] <= zs[k] and zs[k + 1] <= h[3] for h in holes)
    for i in range(len(xs) - 1):
        for k in range(len(zs) - 1):
            if not solid(i, k): continue
            a, b, c, d = xs[i], xs[i + 1], zs[k], zs[k + 1]
            quad([(a, y, c), (b, y, c), (b, y, d), (a, y, d)], [(a, c), (b, c), (b, d), (a, d)])
            for (ii, kk, p) in ((i - 1, k, [(a, y + thick, c), (a, y, c), (a, y, d), (a, y + thick, d)]), (i + 1, k, [(b, y, c), (b, y + thick, c), (b, y + thick, d), (b, y, d)]), (i, k - 1, [(a, y + thick, c), (b, y + thick, c), (b, y, c), (a, y, c)]), (i, k + 1, [(a, y, d), (b, y, d), (b, y + thick, d), (a, y + thick, d)])):
                if 0 <= ii < len(xs) - 1 and 0 <= kk < len(zs) - 1 and not solid(ii, kk): quad(p, [(q[0] + q[1], q[2]) for q in p])
    me = bpy.data.meshes.new("w"); me.from_pydata(V, [], F); me.materials.append(m); uv = me.uv_layers.new(name="UV")
    for i, t in enumerate(UV): uv.data[i].uv = (t[0] / scale, t[1] / scale)
    o = bpy.data.objects.new("w", me); col.objects.link(o); return o
def uvmat(name, tex, val, tint, bump=1.0, sat=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    def im(k, nc): t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f"{WORK}/a/{tex}/{tex}_1K-JPG_{k}.jpg"); t.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"; return t
    h = nt.nodes.new("ShaderNodeHueSaturation"); h.inputs["Value"].default_value = val; h.inputs["Saturation"].default_value = sat
    x = nt.nodes.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; x.inputs[7].default_value = (*tint, 1)
    nt.links.new(im("Color", 0).outputs[0], h.inputs["Color"]); nt.links.new(h.outputs[0], x.inputs[6]); nt.links.new(x.outputs[2], b.inputs["Base Color"]); nt.links.new(im("Roughness", 1).outputs[0], b.inputs["Roughness"])
    n = nt.nodes.new("ShaderNodeNormalMap"); n.inputs["Strength"].default_value = bump; nt.links.new(im("NormalGL", 1).outputs[0], n.inputs["Color"]); nt.links.new(n.outputs[0], b.inputs["Normal"]); return m
brick = uvmat("brick", "Bricks090", .62, (.92, .74, .66), 1.1, .92)
L, R, TOP = -9.1, 9.9, 6.7                     # what gets drawn: the neighbour's wall on the left, then our front
END, FL1 = -2.0, 3.28                          # where our shop starts, and where its upstairs begins

# ---- upstairs: weathered brick, sash windows, stone sills ----
wins = [(x0 + 1.0, x0 + 2.0, FL1 + .54, FL1 + 2.34) for x0 in (.9, 3.9, 6.9)]
wallmesh(brick, END, R + .2, FL1, TOP + .5, wins)
for i, h in enumerate(wins):
    put("window_centered_small_02", h[0] - 1.0, FL1 + .1)
    lit = [1, 0, 1][i]; box(rooms[[0, 4, 2][i]] if lit else dark, h[0] - .3, h[1] + .3, .95, 1.0, h[2] - .3, h[3] + .3)
    for a, b in ((h[0] - .32, h[0] - .3), (h[1] + .3, h[1] + .32)): box(dark, a, b, .25, 1, h[2] - .3, h[3] + .3)
    if lit:
        for s in (-1, 1):                       # curtains drawn to the sides
            cx = (h[0] + h[1]) / 2 + s * .44
            for k in range(5): box(curt[0], cx - .13 + k * .055, cx - .13 + k * .055 + .036, .42 + .02 * (k % 2), .45 + .02 * (k % 2), h[2], h[3])
    bev(box(stone, h[0] - .16, h[1] + .16, -.17, .1, h[2] - .2, h[2] - .08), .01); bev(box(stone, h[0] - .12, h[1] + .12, -.1, .1, h[3] + .03, h[3] + .22), .01)
# ---- the shopfront: painted timber ----
def panel(x0, x1, z0, z1, y, m=navy, edge=None):
    bev(box(m, x0, x1, y, y + .1, z0, z1)); e = .045; i = .05
    if x1 - x0 > .2 and z1 - z0 > .2:
        box(deep, x0 + i, x1 - i, y - .002, y, z0 + i, z1 - i)
        for a in ((x0 + i, x1 - i, z0 + i, z0 + i + .018), (x0 + i, x1 - i, z1 - i - .018, z1 - i), (x0 + i, x0 + i + .018, z0 + i, z1 - i), (x1 - i - .018, x1 - i, z0 + i, z1 - i)): bev(box(edge or m, a[0], a[1], y - .016, y, a[2], a[3]), .005)
for a, b in ((END, -1.7), (-.9, -.6), (.6, .9)): panel(a, b, .0, 2.5, -.12); bev(box(navy, a - .02, b + .02, -.15, .0, 0, .2)); bev(box(navy, a - .02, b + .02, -.16, .0, 2.38, 2.5))
panel(-1.7, -.9, .0, .5, -.07); k = .9
while k < R + .1: panel(k, k + 1.125, .0, .5, -.07); k += 1.125
bev(box(deep, -1.7, -.9, -.13, .05, .47, .53)); bev(box(deep, .9, R + .2, -.13, .05, .47, .53))          # window sills
bev(box(navy, -.6, .6, -.05, .05, 2.2, 2.5))                                                               # over the door
text("1994", ARCH, .17, 0, -.06, 2.345, gold, .006)
# the fascia, with gold lines and a cornice
bev(box(navy, END, R + .2, -.16, .05, 2.5, 3.14)); box(deep, END + .1, R + .2, -.163, -.16, 2.6, 3.04)
for z in (2.585, 3.04): bev(box(gold, END + .1, R + .2, -.172, -.16, z, z + .015), .003)
bev(box(navy, END - .05, R + .2, -.22, .05, 3.14, 3.19)); bev(box(navy, END - .08, R + .2, -.27, .05, 3.19, 3.28), .012)
# swan-neck lamps over the fascia
enamel = gloss("enamel", srgb("#1a2a6c"), .25, .8); bulbm = mat("bulbs", (1, 1, 1), .4, emit=srgb("#ffd9a0"), es=9)
def swan(x):
    c = bpy.data.curves.new("arm", "CURVE"); c.dimensions = "3D"; c.bevel_depth = .016; c.bevel_resolution = 4; s = c.splines.new("BEZIER"); s.bezier_points.add(2)
    for p, (co_, l, r) in zip(s.bezier_points, (((x, 0, 3.52), (x, .1, 3.52), (x, -.25, 3.52)), ((x, -.52, 3.95), (x, -.3, 3.95), (x, -.74, 3.95)), ((x, -.82, 3.78), (x, -.82, 3.86), (x, -.82, 3.74)))): p.co = co_; p.handle_left = l; p.handle_right = r
    c.materials.append(steel); o = bpy.data.objects.new("arm", c); col.objects.link(o); bev(box(steel, x - .05, x + .05, -.02, .01, 3.46, 3.58), .01)
    bpy.ops.mesh.primitive_cone_add(vertices=40, radius1=.17, radius2=.05, depth=.16, end_fill_type="NOTHING", location=(x, -.82, 3.68)); o = bpy.context.object; o.data.materials.append(enamel); bpy.ops.object.shade_smooth(); q = o.modifiers.new("s", "SOLIDIFY"); q.thickness = .008
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.045, location=(x, -.82, 3.63)); bpy.context.object.data.materials.append(bulbm)
    l = bpy.data.lights.new("sp", "SPOT"); l.energy = 260; l.color = srgb("#ffdcae"); l.spot_size = math.radians(96); l.spot_blend = .8; l.shadow_soft_size = .05; o = bpy.data.objects.new("sp", l); o.location = (x, -.82, 3.6); o.rotation_euler = (Vector((x, -.1, 2.75)) - o.location).to_track_quat("-Z", "Y").to_euler(); o.visible_camera = False; col.objects.link(o)
for x in (2.75, 5.0, 7.25, 9.5): swan(x)
# ---- next door: a rendered front with a street door, and its downpipe ----
skin = ((.72, .74, .78), .3, .82)
for g, n in (((-5.1), "door"), ((-8.1), "win"), ((-11.1), "win")):
    if n == "door":
        put("wall_door_centered_small_01", g, 0, skin); put("door_centered_small_01", g, 0); box(rooms[1], g + .6, g + 2.4, .9, .95, 0, 2.9)
        box(mat("pl2", (1, 1, 1), .4, emit=srgb("#ffd9a0"), es=9), g + 1.42, g + 1.58, -.22, -.08, 2.86, 2.96); area(g + 1.5, -.35, 2.8, .2, .2, srgb("#ffd09a"), 9)
    else: put("wall_window_centered_small_02", g, 0, skin); put("window_centered_small_02", g, 0); window_room(g, 0, False)
    put("wall_window_centered_small_01", g, FL1, skin); put("window_centered_small_01", g, FL1); window_room(g, FL1, n == "win"); put("wall_standard_standard_01", g, FL1 + 3, skin)
    box(stone, g, g + 3, -.14, .1, 3.0, 3.28)
box(tinted(K["wall_standard_standard_01"].material_slots[0].material, *skin), -2.1, END, -.01, .2, 0, TOP + .5)
bpy.ops.mesh.primitive_cylinder_add(radius=.05, depth=TOP + .6, location=(-2.2, -.08, (TOP + .6) / 2), vertices=20); bpy.context.object.data.materials.append(steel); bpy.ops.object.shade_smooth()
for z in (.5, 2.2, 3.9, 5.6): box(steel, -2.28, -2.12, -.14, -.02, z, z + .05)
box(dark, L - 4, R + 1, 2.4, 2.5, FL1, TOP + .5)

# ---- the sign: the site's own logo, as a marquee board with real bulbs ----
PX = 3.4 / 660; CX, CY, CZ = 350, 150, 3.31; SIGN = []
def rings(sh):
    p = Path(sh); p.reify(); out = []
    for sub in p.as_subpaths():
        q = Path(sub); pts = []
        for seg in q:
            n = 1 if type(seg).__name__ in ("Move", "Close", "Line") else 10
            for t in range(1, n + 1):
                z = seg.point(t / n) if type(seg).__name__ != "Move" else seg.end
                if z is not None and (not pts or abs(z.x - pts[-1][0]) + abs(z.y - pts[-1][1]) > .02): pts.append((z.x, z.y))
        if len(pts) > 2: out.append(Polygon(pts).buffer(0))
    return out
def shape(sh):
    g = Polygon()
    for r in rings(sh): g = g.symmetric_difference(r)      # holes in letters
    return g
def flat(g, m, y, depth):                                    # a cut-out standing proud of the board
    c = bpy.data.curves.new("s", "CURVE"); c.dimensions = "2D"; c.fill_mode = "BOTH"; c.extrude = depth / 2; c.materials.append(m)
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        if p.is_empty: continue
        for r in [p.exterior, *p.interiors]:
            pts = list(r.coords)[:-1]; s = c.splines.new("POLY"); s.points.add(len(pts) - 1); s.use_cyclic_u = True
            for a, (x, yy) in zip(s.points, pts): a.co = ((x - CX) * PX, (CY - yy) * PX, 0, 1)
    o = bpy.data.objects.new("s", c); o.rotation_euler = (math.pi / 2, 0, 0); o.location = (0, y - depth / 2, CZ); col.objects.link(o); SIGN.append(o); return o
MM = {}
def paintm(h, glow):
    if (h, glow) not in MM: MM[h, glow] = mat("sg" + h + str(glow), srgb(h), .35, emit=srgb(h), es=glow)
    return MM[h, glow]
svg = SVG.parse(HERE + "/../../../logo.svg"); bulbs = []; cut = 0
OFF = svg.elements(lambda e: isinstance(e, Shape)); shapes = [e for e in OFF]
b0 = next(Path(e) for e in shapes if type(e).__name__ == "Rect"); b0.reify(); bb = b0.bbox(); CX, CY = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
ctrl = False
for e in shapes:
    q = Path(e); q.reify(); bx = q.bbox(); st = e.stroke.hexrgb if e.stroke is not None and e.stroke.value is not None else None; fl = e.fill.hexrgb if e.fill is not None and e.fill.value is not None else None
    w = (e.implicit_stroke_width or 0) if st else 0; kind = type(e).__name__
    if kind == "Rect" and bx[2] - bx[0] > 400:
        g = shape(e); flat(g.buffer(w / 2), paintm("#0c1440", .05), -.2, .22); flat(g.buffer(-w / 2), paintm("#1e3a9e", .55), -.418, .006); continue
    if kind == "Circle" and fl == "#ffc925" and bx[3] - bx[1] < 20: bulbs.append(((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)); continue
    if not ctrl and kind == "Path" and fl in ("#ffffff", "#ffc925") and not st: flat(shape(e), paintm(fl, .95), -.424, .05); continue
    ctrl = True; g = shape(e); y = -.50 - cut * .004; cut += 1
    if w > 10 and st == "#ffffff": flat(g.buffer(w / 2), paintm("#ffffff", .75), -.47, .03); continue     # the white edge round the controller and star
    if st: flat(g.buffer(w / 2), paintm(st, .05 if st == "#0e1636" else .8), y, .012)
    if fl and fl != "none": flat(g.buffer(-w / 2), paintm(fl, {"#1e3a9e": .6, "#ffc925": .95, "#ffffff": .9}.get(fl, .5)), y - .014, .006)
bm = mat("blb", (1, .8, .35), .3, emit=srgb("#ffdf7a"), es=3.2); sock = gloss("sock", GOLD, .3)
for (x, yy) in bulbs:
    X, Z = (x - CX) * PX, CZ + (CY - yy) * PX
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.03, location=(X, -.45, Z), segments=16, ring_count=10); o = bpy.context.object; o.data.materials.append(bm); bpy.ops.object.shade_smooth(); SIGN.append(o)
    bpy.ops.mesh.primitive_cylinder_add(radius=.036, depth=.02, location=(X, -.43, Z), rotation=(math.pi / 2, 0, 0), vertices=18); o = bpy.context.object; o.data.materials.append(sock); SIGN.append(o)
for x in (-1.2, 1.2):                                        # brackets back to the wall
    SIGN.append(box(steel, x - .03, x + .03, -.22, .0, CZ + .3, CZ + .36)); SIGN.append(box(steel, x - .03, x + .03, -.22, .0, CZ - .36, CZ - .3))
def glowlamp(x, y, z, e, c="#ffcf70", r=.15):
    l = bpy.data.lights.new("g", "POINT"); l.energy = e; l.color = srgb(c); l.shadow_soft_size = r; o = bpy.data.objects.new("g", l); o.location = (x, y, z); o.visible_camera = False; col.objects.link(o)
for x in (-1.5, -.5, .5, 1.5): glowlamp(x, -.75, CZ + .95, 9); glowlamp(x, -.75, CZ - .95, 9)
glowlamp(-2.1, -.7, CZ, 7); glowlamp(2.1, -.7, CZ, 7)

# ---- outside: paving, kerb, the edge of the road, and the light of the street ----
walk = pbr("walk", "Tiles040", 4.5, .55, tint=(1, .97, .92)); road = pbr("road", "Road012A", 4.5, .75); kerb = mat("kerb", srgb("#8b887f"), .8)
box(walk, L - 3, R + 3, -3.4, 0, -.2, 0); box(road, L - 3, R + 3, -9, -3.4, -.3, -.13); k = L - 3
while k < R + 3: bev(box(kerb, k, k + 1.49, -3.58, -3.4, -.2, .012), .012); k += 1.5
bev(box(stone, -.72, .72, -.14, .0, -.02, .03), .008)        # the doorstep
area(-1.3, .45, 1.5, .8, 2.0, srgb("#fff2de"), 26, (math.pi / 2, 0, math.pi)); area(0, .45, 1.15, 1.1, 2.1, srgb("#fff2de"), 42, (math.pi / 2, 0, math.pi)); area(5.5, .45, 1.5, 9.1, 2.0, srgb("#fff2de"), 250, (math.pi / 2, 0, math.pi))
for x in (-8, 10): glowlamp(x, -3.0, 3.95, 420, "#ffc27a", .12)
area(0, -13, 3, 40, 4, srgb("#ffce9a"), 300, (-math.pi / 2, 0, math.pi))     # the shops over the road
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.10, .16, .42, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .2
sc.render.engine = "CYCLES"; c = sc.cycles; c.device = "CPU"; c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"; c.max_bounces = 4; c.transparent_max_bounces = 6; c.caustics_reflective = c.caustics_refractive = False; c.sample_clamp_indirect = 3
sc.render.film_transparent = True; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Punchy"; sc.view_settings.exposure = .9
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); col.objects.link(co); sc.camera = co; cam.clip_end = 200; cam.type = "ORTHO"
OUT = os.environ.get("OUT", WORK)
def shoot(out, x0, x1, a0, a1, ppm, spp, top=False, plain=False):
    sc.view_settings.view_transform = "Standard" if plain else "AgX"; sc.view_settings.look = "None" if plain else "AgX - Punchy"; sc.view_settings.exposure = 0 if plain else .9
    cam.ortho_scale = max(x1 - x0, a1 - a0); sc.render.resolution_x = round((x1 - x0) * ppm); sc.render.resolution_y = round((a1 - a0) * ppm); c.samples = spp
    co.location = ((x0 + x1) / 2, (a0 + a1) / 2, 30) if top else ((x0 + x1) / 2, -12, (a0 + a1) / 2); co.rotation_euler = (0, 0, 0) if top else (math.pi / 2, 0, 0)
    sc.render.filepath = f"{OUT}/{out}.png"; bpy.ops.render.render(write_still=True)
import time; t = time.time(); every = [o for o in col.objects if o.type in ("MESH", "FONT", "CURVE")]; signs = set(SIGN); q = .3 if PREVIEW else 1; s_ = .25 if PREVIEW else 1
def only(keep):
    for o in every: o.visible_camera = keep(o)
ground = lambda o: max((o.matrix_world @ Vector(v)).z for v in o.bound_box) < .05
bpy.context.view_layer.update()
want = os.environ.get("ONLY", "wall sign apron").split()
if "wall" in want: only(lambda o: o not in signs and not ground(o)); shoot("o_front", L, R, 0, TOP, 140 * q, int(96 * s_)); print("T wall", time.time() - t, flush=True)
if "sign" in want: only(lambda o: o in signs); shoot("o_sign", -2.1, 2.3, 2.5, 4.5, 280 * q, int(160 * s_), plain=True); print("T sign", time.time() - t, flush=True)
if "apron" in want: only(ground); shoot("o_apron", -9, 9, -4.6, 0, 160 * q, int(96 * s_), True); print("T apron", time.time() - t, flush=True)
