# blender -b -P square_table_prep.py -- in.gltf out.glb '{"w":0.97,"d":0.97,"h":0.74,"tex":1024}'
# Poly Haven "Wooden Table 02" (CC0) made into a square kitchen table ("slightly larger than a card table").
# The model is split into loose parts; the four legs keep their own shape (only moved to the new corners, height scaled),
# the top and the aprons are stretched to the square footprint. Origin at the bottom centre, metres, y up (glTF).
import bpy, sys, json, bmesh, mathutils
a = sys.argv[sys.argv.index('--') + 1:]
src, dst, opt = a[0], a[1], json.loads(a[2] if len(a) > 2 else '{}')
W, D, H = opt.get('w', 0.97), opt.get('d', 0.97), opt.get('h', 0.74)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for o in list(bpy.data.objects):
    if o.type != 'MESH': continue
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
for o in list(bpy.data.objects):
    if o.type != 'MESH': bpy.data.objects.remove(o)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = ob.data
# Blender axes: x, y (depth), z up
xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
x0, x1, y0, y1, z0, z1 = min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
W0, D0, H0 = x1 - x0, y1 - y0, z1 - z0
print('source size', W0, D0, H0)
kz = H / H0
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
# loose parts
seen, parts = set(), []
for v in bm.verts:
    if v.index in seen: continue
    st, comp = [v], []
    seen.add(v.index)
    while st:
        u = st.pop(); comp.append(u)
        for e in u.link_edges:
            w = e.other_vert(u)
            if w.index not in seen: seen.add(w.index); st.append(w)
    parts.append(comp)
sx, sy = W / W0, D / D0
nleg = 0
for comp in parts:
    px = [u.co.x for u in comp]; py = [u.co.y for u in comp]; pz = [u.co.z for u in comp]
    w, d, h = max(px) - min(px), max(py) - min(py), max(pz) - min(pz)
    leg = h > 0.5 * H0 and w < 0.2 * W0 and d < 0.3 * D0
    if leg:   # move rigidly (x, y) to the scaled corner position; height scaled
        nleg += 1
        mx, my = (max(px) + min(px)) / 2, (max(py) + min(py)) / 2
        # keep the leg's inset from the table edge (absolute), not scaled
        ex = (x1 - mx) if mx > cx else (mx - x0); ey = (y1 - my) if my > cy else (my - y0)
        tx = (W / 2 - ex) * (1 if mx > cx else -1); ty = (D / 2 - ey) * (1 if my > cy else -1)
        for u in comp: u.co.x = u.co.x - mx + tx; u.co.y = u.co.y - my + ty; u.co.z = (u.co.z - z0) * kz
    else:     # top, aprons, stretchers: stretched; but keep apron inset from the edge absolute
        for u in comp:
            u.co.x = (u.co.x - cx) * sx; u.co.y = (u.co.y - cy) * sy; u.co.z = (u.co.z - z0) * kz
print('parts', len(parts), 'legs', nleg)
bm.to_mesh(me); bm.free()
# glTF export y-up: Blender z -> glTF y
for m in me.materials:
    pass
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_yup=True, export_image_format='JPEG', export_normals=True, export_texcoords=True, export_materials='EXPORT')
xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
print('out size', max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
