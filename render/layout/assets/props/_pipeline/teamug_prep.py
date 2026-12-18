# blender -b -P teamug_prep.py -- in.glb out_body.glb out_lid.glb
# "Chinese Vintage Iron Cup" (tejay21, CC BY 4.0) -> tea_mug_lidded body + separate lid, metres, origin = bottom centre of the cup axis, +y up, handle +x.
# Uniform scale so the rim is 8.2 cm across, then the BODY only is stretched in height so it is 10.0 cm tall (porcelain office-mug proportions);
# the lid keeps uniform scale and is lifted to sit on the stretched rim (same frame as the body: place both at one transform).
import bpy, sys, mathutils
a = sys.argv[sys.argv.index('--') + 1:]; src, dst_body, dst_lid = a[0], a[1], a[2]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=src)
for o in list(bpy.data.objects):
    if o.type == 'MESH': mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
for o in list(bpy.data.objects):
    if o.type != 'MESH': bpy.data.objects.remove(o)
ms = [o for o in bpy.data.objects]
bpy.ops.object.select_all(action='DESELECT')
for o in ms: o.select_set(True)
bpy.context.view_layer.objects.active = ms[0]
if len(ms) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
# native frame (Blender, z up): cup axis at x=0,y=0, bottom z~0.0008, body rim top 0.1201, lid parts all start at z >= 0.1178, handle on +x
Z0 = min(v.co.z for v in ob.data.vertices)
RIM_D = 0.1267; BODY_TOP = 0.1201; LID_MIN = 0.117
k = 0.082 / RIM_D
stretch = 0.100 / ((BODY_TOP - Z0) * k)
# split loose, classify
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.separate(type='LOOSE'); bpy.ops.object.mode_set(mode='OBJECT')
body, lid = [], []
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    zmin = min(v.co.z for v in o.data.vertices)
    (lid if zmin > LID_MIN else body).append(o)
lid_bottom = min(min(v.co.z for v in o.data.vertices) for o in lid)
def join(obs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1: bpy.ops.object.join()
    j = bpy.context.view_layer.objects.active; j.name = name; j.data.name = name; return j
B = join(body, 'tea_mug_lidded'); L = join(lid, 'tea_mug_lidded_lid')
T = mathutils.Matrix.Translation((0, 0, -Z0))
B.data.transform(mathutils.Matrix.Diagonal((k, k, k * stretch, 1)) @ T)
# lid: uniform scale, then lift by the extra body height so its seat stays on the rim
lift = (BODY_TOP - Z0) * k * (stretch - 1)
L.data.transform(mathutils.Matrix.Translation((0, 0, lift)) @ mathutils.Matrix.Scale(k, 4) @ T)
# base colour only, textures <= 1024
for mat in bpy.data.materials:
    if not mat.use_nodes: continue
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type == 'BSDF_PRINCIPLED':
            for inp in n.inputs:
                if inp.name != 'Base Color':
                    for l in list(inp.links): nt.links.remove(l)
        if n.type == 'NORMAL_MAP': nt.nodes.remove(n)
    used = {l.from_node.name for l in nt.links}
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE' and n.name not in used: nt.nodes.remove(n)
for im in list(bpy.data.images):
    if im.users == 0: bpy.data.images.remove(im)
for im in bpy.data.images:
    if max(im.size) > 1024: s = 1024 / max(im.size); im.scale(max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s)))
def stats(o):
    vs = [v.co for v in o.data.vertices]
    mn = [min(v[i] for v in vs) for i in range(3)]; mx = [max(v[i] for v in vs) for i in range(3)]
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    return f'tris {tris} x {mn[0]:.4f}..{mx[0]:.4f}  y(up) {mn[2]:.4f}..{mx[2]:.4f}  z {-mx[1]:.4f}..{-mn[1]:.4f}'
for o, dst in ((B, dst_body), (L, dst_lid)):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', use_selection=True, export_image_format='JPEG', export_jpeg_quality=85,
                              export_apply=True, export_yup=True, export_animations=False, export_skins=False, export_morph=False)
    print('OUT', o.name, stats(o))
print('K', k, 'stretch', stretch, 'lift', lift, 'lid seat y', (lid_bottom - Z0) * k + lift, 'imgs', [(i.name, tuple(i.size)) for i in bpy.data.images])
