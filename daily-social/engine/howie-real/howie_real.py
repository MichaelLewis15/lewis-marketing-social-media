"""Hyper-real Howie: same geometry as the site's howie.js (v1.6.0), rendered with Blender Cycles and physical materials.
usage: python howie_real.py '{"out":"howie-real-idle.png","pose":"idle","mouth":"smile","w":1200,"h":1500,"samples":128}'
Run with a Python that has bpy (pip install bpy==4.5.3, Python 3.11)."""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
P = dict(pose="idle", mouth="smile", yaw=.25, headYaw=0, headTilt=0, lean=0, w=1200, h=1500, samples=128, out="howie-real.png", face=None, ground=True, hero=False, outfit="classic", fov=26, cam=None, rot=None)
P.update(json.loads(sys.argv[-1]) if sys.argv[-1].startswith("{") else {})

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = P["samples"]; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 8; sc.cycles.glossy_bounces = 6; sc.cycles.transparent_max_bounces = 8
sc.render.resolution_x, sc.render.resolution_y = P["w"], P["h"]; sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = float(P.get("exposure", -0.6))
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"


def srgb(h):
    c = [((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1,)


def mat(name, color, rough=.35, metal=0., coat=.8, coat_rough=.12, emit=None, emit_str=0., noise=0.0, aniso=0., sss=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(color); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = coat_rough
    if aniso: b.inputs["Anisotropic"].default_value = aniso
    if sss: b.inputs["Subsurface Weight"].default_value = sss; b.inputs["Subsurface Radius"].default_value = (.3, .3, .3)
    if emit is not None: b.inputs["Emission Color"].default_value = srgb(emit); b.inputs["Emission Strength"].default_value = emit_str
    if noise:  # micro surface variation: real plastic and paint are never perfectly smooth
        tex = nt.nodes.new("ShaderNodeTexNoise"); tex.inputs["Scale"].default_value = 180; tex.inputs["Detail"].default_value = 12
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough * .75; mr.inputs["To Max"].default_value = rough * 1.35
        nt.links.new(tex.outputs["Fac"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
        bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = noise; bump.inputs["Distance"].default_value = .002
        tex2 = nt.nodes.new("ShaderNodeTexNoise"); tex2.inputs["Scale"].default_value = 900
        nt.links.new(tex2.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def rrect(w, h, r, n=10):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n); pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def rbox(name, w, h, r, d, b, m, parent=None, loc=(0, 0, 0)):
    """three.js ExtrudeGeometry(rrShape) with bevel: built as a curve (rounded rect profile, extruded, bevelled)."""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"
    sp = cu.splines.new("POLY"); pts = rrect(w - 2 * b, h - 2 * b, max(r - b, .001))
    sp.points.add(len(pts) - 1)
    for i, (x, y) in enumerate(pts): sp.points[i].co = (x, y, 0, 1)
    sp.use_cyclic_u = True; cu.extrude = max(.001, d / 2 - b); cu.bevel_depth = b; cu.bevel_resolution = 6
    ob = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(ob)
    ob.rotation_euler = (math.radians(90), 0, 0)  # profile in X/Z (Blender is Z-up), extruded along Y
    ob.location = loc; ob.data.materials.append(m)
    if parent: ob.parent = parent
    bpy.context.view_layer.objects.active = ob; ob.select_set(True); bpy.ops.object.convert(target="MESH"); ob.select_set(False)
    for f in ob.data.polygons: f.use_smooth = True
    return ob


def T(x, y, z):  # three.js (x right, y up, z toward camera) -> Blender (x right, z up, -y toward camera)
    return (x, -z, y)


def add(prim, m, loc, parent=None, scale=None, **k):
    getattr(bpy.ops.mesh, prim)(location=loc, **k); ob = bpy.context.active_object
    ob.data.materials.append(m)
    for f in ob.data.polygons: f.use_smooth = True
    if scale: ob.scale = scale
    if parent: ob.parent = parent; ob.matrix_parent_inverse.identity(); ob.location = loc
    return ob


def empty(name, loc, parent=None):
    e = bpy.data.objects.new(name, None); bpy.context.collection.objects.link(e); e.location = loc
    if parent: e.parent = parent
    return e


# ---------------------------------------------------------------- materials
M = dict(
    body=mat("body", 0x2f9fe0, rough=.3, coat=.8, coat_rough=.12, noise=.03),
    neck=mat("neck", 0x0a1f44, rough=.45, coat=.2, noise=.04),
    white=mat("white", 0xeef3f8, rough=.22, coat=1., coat_rough=.06, noise=.025, sss=.06),
    ear=mat("ear", 0x2ba2de, rough=.25, coat=.8, coat_rough=.1, noise=.03),
    arm=mat("arm", 0xb8c7d8, rough=.3, metal=.25, coat=.3, noise=.04),
    mitt=mat("mitt", 0xffffff, rough=.3, coat=.6, noise=.03, sss=.05),
    gold=mat("gold", 0xf4c542, rough=.3, metal=.25, coat=.6, noise=.03),
    bezel=mat("bezel", 0x0a1f44, rough=.3, coat=.4),
    ledY=mat("ledY", 0xf4c542, rough=.15, emit=0xf4a800, emit_str=3),
    ledB=mat("ledB", 0x9fe6ff, rough=.15, emit=0x4fc3f0, emit_str=4),
    bulb=mat("bulb", 0xf4c542, rough=.2, metal=.3, emit=0xf4a800, emit_str=1.5),
    stem=mat("stem", 0x9fdcf7, rough=.2, coat=.6),
)
if P["hero"]:  # premium CG look: pearl shell, candy-blue paint, glowing seams
    M["white"] = mat("pearl", 0xf2f5fa, rough=.16, coat=1., coat_rough=.03, noise=.02, sss=.12)
    bw = M["white"].node_tree.nodes["Principled BSDF"]; bw.inputs["Sheen Weight"].default_value = .35; bw.inputs["Sheen Tint"].default_value = (.7, .85, 1, 1)
    M["body"] = mat("candy", 0x1d86e0, rough=.22, metal=.35, coat=1., coat_rough=.03, noise=.03)
    M["ear"] = mat("ear2", 0x1478d2, rough=.2, metal=.3, coat=1., coat_rough=.03)
    M["arm"] = mat("arm2", 0xe8edf4, rough=.18, metal=.0, coat=1., coat_rough=.04, sss=.08)
    M["gold"] = mat("gold2", 0xf6c33c, rough=.18, metal=0., coat=1., coat_rough=.03)
    M["glow"] = mat("glow", 0x37d8ff, rough=.3, emit=0x37d8ff, emit_str=14)
# screen: emissive face texture under a glass cover
face_png = P["face"] or os.path.join(HERE, f"face-{P['mouth']}.png")
if not os.path.exists(face_png):
    sys.path.insert(0, HERE); import face as F; F.face(face_png, P["mouth"])
scr = bpy.data.materials.new("screen"); scr.use_nodes = True; nt = scr.node_tree; b = nt.nodes["Principled BSDF"]
img = nt.nodes.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(face_png); img.extension = "CLIP"
b.inputs["Base Color"].default_value = (0.002, 0.004, 0.01, 1); nt.links.new(img.outputs["Color"], b.inputs["Emission Color"])
b.inputs["Emission Strength"].default_value = 2.6; b.inputs["Roughness"].default_value = .06; b.inputs["Coat Weight"].default_value = 1.; b.inputs["Coat Roughness"].default_value = .02
badge_m = bpy.data.materials.new("emblem"); badge_m.use_nodes = True; nt2 = badge_m.node_tree; b2 = nt2.nodes["Principled BSDF"]
im2 = nt2.nodes.new("ShaderNodeTexImage"); im2.image = bpy.data.images.load(os.path.join(HERE, "emblem-x5.png"))
mix = nt2.nodes.new("ShaderNodeMixRGB"); mix.inputs["Color1"].default_value = (1, 1, 1, 1)
nt2.links.new(im2.outputs["Color"], b2.inputs["Base Color"]); nt2.links.new(im2.outputs["Alpha"], b2.inputs["Alpha"])
b2.inputs["Roughness"].default_value = .4; b2.inputs["Coat Weight"].default_value = .0

# ---------------------------------------------------------------- build (three.js coordinates converted with T)
root = empty("root", (0, 0, 0))
rbox("body", 1.52, 1.0, .32, 1.0, .12, M["body"], root, T(0, -1.0, 0))
add("primitive_cylinder_add", M["neck"], T(0, -.5, 0), root, radius=.4, depth=.2, vertices=64)
disc = add("primitive_cylinder_add", mat("badgewhite", 0xffffff, rough=.3, coat=.5), T(0, -.99, .51), root, radius=.31, depth=.05, vertices=96, rotation=(math.radians(90), 0, 0))
# emblem UVs: planar projection on the front cap
me = disc.data; uv = me.uv_layers.active
for poly in me.polygons:
    for li in poly.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = (v.x / .62 + .5, v.y / .62 * (120 / 89) + .5)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0)); dec = bpy.context.active_object; dec.data.materials.append(badge_m)
dec.scale = (.5, .5 * 89 / 120, 1); dec.rotation_euler = (math.radians(90), 0, 0); dec.parent = root; dec.location = T(0, -.99, .5385)
add("primitive_torus_add", M["neck"], T(0, -.99, .535), root, major_radius=.31, minor_radius=.022, major_segments=96, rotation=(math.radians(90), 0, 0))
add("primitive_uv_sphere_add", M["ledY"], T(-.5, -.72, .5), root, radius=.058, segments=32, ring_count=16)
add("primitive_uv_sphere_add", M["ledB"], T(.5, -.72, .5), root, radius=.058, segments=32, ring_count=16)
for x in (-.34, .34): add("primitive_uv_sphere_add", M["gold"], T(x, -1.62, .14), root, scale=(.22, .27, .1), radius=1, segments=48, ring_count=24)
POSES = dict(fly=(2.3, -.45, .2, -.1), idle=(.26, -.26, 0, 0), wave=(2.45, -.26, .38, 0), cheer=(2.6, -2.6, .38, .38), pointR=(1.45, -.26, .3, 0), pointL=(.26, -1.45, 0, .3), present=(1.0, -.26, .35, 0))
a = POSES.get(P["pose"], POSES["idle"])
for side, rz, zz in ((1, a[0], a[2]), (-1, a[1], a[3])):
    g = empty(f"arm{side}", T(side * .77, -.82, zz), root)
    add("primitive_uv_sphere_add", M["arm"], (0, 0, 0), g, radius=.12, segments=32, ring_count=16)
    add("primitive_cylinder_add", M["arm"], T(0, -.3, 0), g, radius=.09, depth=.5, vertices=48)
    add("primitive_uv_sphere_add", M["arm"], T(0, -.55, 0), g, radius=.09, segments=32, ring_count=16)
    add("primitive_uv_sphere_add", M["mitt"], T(0, -.74, 0), g, scale=(.14, .14, .17), radius=1, segments=48, ring_count=24)
    rx = {"fly": {1: -.55, -1: 1.0}}.get(P["pose"], {}).get(side, 0)  # fly: right arm reaches toward the camera, left sweeps back
    g.rotation_euler = (rx, -rz, 0)  # three.js rotation.z about the shoulder -> Blender -Y axis
screw = mat("screw", 0xb9c4cf, rough=.25, metal=1., coat=0, aniso=.3)
slot = mat("slot", 0x0a1f44, rough=.6, coat=0)
for sx in (-.6, .6):
    for sy in (-.62, -1.38):
        add("primitive_uv_sphere_add", screw, T(sx, sy, .5), root, scale=(.035, .012, .035), radius=1, segments=24, ring_count=12)
# head
head = empty("head", T(0, -.46, 0), root)
H = lambda y: y + .46
rbox("head", 2.44, 1.78, .58, 1.3, .14, M["white"], head, T(0, H(.43), 0))
for s in (-1, 1):
    for k in range(4): add("primitive_cube_add", slot, T(s * 1.42, H(.62) - k * .1, 0), head, scale=(.004, .1, .012), size=1)
for s in (-1, 1): rbox(f"ear{s}", .26, .62, .13, .34, .06, M["ear"], head, T(s * 1.29, H(.47), 0))
rbox("bezel", 2.04, 1.38, .42, .02, .009, M["bezel"], head, T(0, H(.43), .652))
screen = rbox("screen", 1.96, 1.30, .40, .016, .007, scr, head, T(0, H(.43), .662))
me = screen.data; me.uv_layers.new(); uv = me.uv_layers.active
for poly in me.polygons:
    for li in poly.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = (v.x / 1.96 + .5, v.z / 1.30 + .5 if abs(v.z) > 0 else v.y / 1.30 + .5)
if P["outfit"] == "safety":  # scam alerts: hard hat and hi-vis vest (same as the site renderer's safety outfit)
    hv = mat("hivis", 0xf2a900, rough=.32, coat=.7, noise=.03); vest = mat("vest", 0xff5e00, rough=.55, coat=.2, noise=.06)
    strip = mat("strip", 0xe9eef3, rough=.12, metal=.6, coat=1.)
    hat = add("primitive_uv_sphere_add", hv, T(0, H(1.32), 0), head, radius=.78, segments=64, ring_count=32)
    bm = bmesh.new(); bm.from_mesh(hat.data); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -.001], context="VERTS"); bm.to_mesh(hat.data); bm.free()
    add("primitive_cylinder_add", hv, T(0, H(1.34), .06), head, radius=.98, depth=.06, vertices=96, scale=(1, 1.08, 1))
    add("primitive_cylinder_add", hv, T(0, H(1.6), 0), head, radius=.09, depth=.5, vertices=32, rotation=(math.radians(90), 0, 0))  # ridge
    for sx in (-1, 1):
        rbox(f"vest{sx}", .48, .9, .14, .08, .035, vest, root, T(sx * .5, -1.02, .52))
        for yy in (-1.12, -1.3): add("primitive_cube_add", strip, T(sx * .5, yy, .575), root, scale=(.5, .03, .07), size=1)
else:
    add("primitive_cylinder_add", M["stem"], T(0, H(1.47), 0), head, radius=.055, depth=.34, vertices=48)
    add("primitive_uv_sphere_add", M["bulb"], T(0, H(1.62), 0), head, radius=.125, segments=48, ring_count=24)
bl = bpy.data.lights.new("bulbglow", "POINT"); bl.energy = 6; bl.color = (1, .8, .35); bl.shadow_soft_size = .12
bl.energy = 0 if P["outfit"] == "safety" else bl.energy; lo = bpy.data.objects.new("bulbglow", bl); bpy.context.collection.objects.link(lo); lo.parent = head; lo.location = T(0, H(1.62), 0)
def seam(name, w, h, r, parent, loc, thick=.013):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = thick; cu.bevel_resolution = 3
    sp = cu.splines.new("POLY"); pts = rrect(w, h, r, 14); sp.points.add(len(pts) - 1)
    for i, (x, y) in enumerate(pts): sp.points[i].co = (x, y, 0, 1)
    sp.use_cyclic_u = True; ob = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(ob)
    ob.rotation_euler = (math.radians(90), 0, 0); ob.location = loc; ob.parent = parent; ob.data.materials.append(M["glow"]); return ob
if P["hero"]:
    seam("headseam", 2.445, 1.785, .58, head, T(0, H(.43), .38)); seam("headseam2", 2.445, 1.785, .58, head, T(0, H(.43), -.38))
    seam("bodyseam", 1.525, 1.005, .32, root, T(0, -1.0, .22))
    for s_ in (-1, 1): seam(f"earring{s_}", .27, .63, .13, head, T(s_ * 1.29, H(.47), .12), .01)
    add("primitive_torus_add", M["glow"], T(0, -.99, .54), root, major_radius=.335, minor_radius=.012, major_segments=96, rotation=(math.radians(90), 0, 0))
head.rotation_euler = (math.radians(1.2), math.radians(-P["headTilt"] * 57.3), math.radians(P["headYaw"] * 57.3))
if P["pose"] == "cheer": root.location.z = .12
root.rotation_euler = (0, math.radians(-P["lean"] * 57.3), math.radians(P["yaw"] * 57.3))
if P["rot"]: root.rotation_euler = tuple(math.radians(v) for v in P["rot"])

# fix screen UVs from object-space XY of the flat curve before rotation (profile was drawn in X/Y)
# (the curve profile lives in local X/Y, so remap using local coordinates)
for poly in me.polygons:
    for li in poly.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = (v.x / 1.96 + .5, v.y / 1.30 + .5)

# ---------------------------------------------------------------- ground, light, camera
if P["ground"]:
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -1.725)); gp = bpy.context.active_object; gp.is_shadow_catcher = True
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; wn = w.node_tree
env = wn.nodes.new("ShaderNodeTexEnvironment")
import glob
hdr = os.path.join(HERE, P.get("hdri", "studio") + ".exr")
env.image = bpy.data.images.load(hdr); mp = wn.nodes.new("ShaderNodeMapping"); tc = wn.nodes.new("ShaderNodeTexCoord")
mp.inputs["Rotation"].default_value = (0, 0, math.radians(200))
wn.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); wn.links.new(mp.outputs["Vector"], env.inputs["Vector"])
wn.links.new(env.outputs["Color"], wn.nodes["Background"].inputs["Color"]); wn.nodes["Background"].inputs["Strength"].default_value = .6


def area(name, loc, energy, size, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size; l.color = color
    o = bpy.data.objects.new(name, l); bpy.context.collection.objects.link(o); o.location = loc
    d = Vector((0, 0, -.2)) - o.location; o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); return o


area("key", T(3.2, 4.5, 6.0), 520, 4.5)                    # big soft key, upper right
area("fill", T(-5, 1.5, 4), 260, 5.0, (.9, .95, 1))       # cool fill
area("rim", T(-4, 3, -4.5), 600, 2.5, (.45, .85, 1))
area("rim2", T(4, 2, -4.5), 320, 2.5, (.45, .85, 1))       # sky-blue rim like the site
area("top", T(0, 7, 0), 160, 5.0)
cam_d = bpy.data.cameras.new("cam"); cam_d.lens_unit = "FOV"; cam_d.sensor_fit = "VERTICAL"; cam_d.angle = math.radians(P["fov"])
cam_d.dof.use_dof = True; cam_d.dof.aperture_fstop = 5.6
cam = bpy.data.objects.new("cam", cam_d); bpy.context.collection.objects.link(cam); sc.camera = cam
asp = P["w"] / P["h"]; th = math.tan(math.radians(13)); dist = max((4.9 / 2) / th, (3.6 / 2) / (th * asp))
cam.location = T(0, .12, dist); cam.rotation_euler = (math.radians(90), 0, 0)
cam_d.dof.focus_distance = dist - .65
if P["cam"]:  # {"loc": [x,y,z] in three.js coords, "look": [x,y,z]}
    cam.location = T(*P["cam"]["loc"]); dvec = Vector(T(*P["cam"]["look"])) - cam.location
    cam.rotation_euler = dvec.to_track_quat("-Z", "Y").to_euler(); cam_d.dof.focus_distance = dvec.length - .3; cam_d.dof.aperture_fstop = 4
sc.render.filepath = os.path.abspath(P["out"])
bpy.ops.render.render(write_still=True)
print("wrote", sc.render.filepath)
