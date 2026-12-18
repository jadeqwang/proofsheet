# blender -b -P egg_carton_prep.py -- in.glb out.glb : the Smithsonian "Egg Carton From Muslim Farms" scan (CC0) made into
# an open 12-cup moulded-pulp carton BASE with the lid torn off. Then norm.py.
#   1. keep the scan's outer shell (Object_4), cut at the hinge line (z = 0: the cups' rim), keep the base below
#   2. the scan's two end columns are holey: rebuild the carton from its cleanest middle column (cups centred x -0.015,
#      pitch 0.0275 scan units) repeated 6 times, seams welded; the two open ends closed by end_caps (below). Result: 6 x 2 cups on a square pitch (0.05 m once scaled to a 0.30 m carton).
import bpy, sys, bmesh, mathutils
a = sys.argv[sys.argv.index('--') + 1:]
if a[0] == '--pulp':
    import numpy as np
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=a[1])
    for im in bpy.data.images:
        if im.size[0] == 0: continue
        px = np.array(im.pixels[:], dtype=np.float32).reshape(-1, 4); L = px[:, :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        v = np.clip(0.86 + (L - np.median(L)) * 0.9, 0.35, 1.0); px[:, 0] = px[:, 1] = px[:, 2] = v; im.pixels[:] = px.ravel(); im.update()
    bpy.ops.export_scene.gltf(filepath=a[2], export_format='GLB', export_image_format='JPEG', export_jpeg_quality=85)
    print('PULP done'); sys.exit(0)
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=a[0])
src = bpy.data.objects['Object_4']
for o in list(bpy.data.objects):
    if o is not src: bpy.data.objects.remove(o)
P, XC = 0.0275, -0.015                       # cup pitch, centre of the clean column
cols = [(i - 2.5) * P for i in range(6)]     # final column centres
def piece(lo, hi, shift, mirror=False):
    bm = bmesh.new(); bm.from_mesh(src.data); bm.transform(src.matrix_world)
    g = lambda: bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=g(), plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_outer=True)       # lid off
    bmesh.ops.bisect_plane(bm, geom=g(), plane_co=(lo, 0, 0), plane_no=(-1, 0, 0), clear_outer=True)
    if hi is not None: bmesh.ops.bisect_plane(bm, geom=g(), plane_co=(hi, 0, 0), plane_no=(1, 0, 0), clear_outer=True)
    M = mathutils.Matrix.Translation((shift, 0, 0))
    if mirror: M = mathutils.Matrix.Translation((shift, 0, 0)) @ mathutils.Matrix.Scale(-1, 4, (1, 0, 0))
    bm.transform(M)
    if mirror: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    return bm
out = bmesh.new()
parts = [piece(XC - P / 2, XC + P / 2, c - XC) for c in cols]          # the clean column x 6 (its edges are the cup-to-cup junctions)
me = bpy.data.meshes.new('egg_carton')
for bm in parts:
    tmp = bpy.data.meshes.new('t'); bm.to_mesh(tmp); bm.free(); out.from_mesh(tmp); bpy.data.meshes.remove(tmp)
bmesh.ops.remove_doubles(out, verts=out.verts[:], dist=0.0004)
# patch the scan's small holes (boundary loops of up to 60 edges; the cut rim and the open ends are far longer)
nb = len([e for e in out.edges if e.is_boundary]); bmesh.ops.holes_fill(out, edges=[e for e in out.edges if e.is_boundary], sides=60)
print('HOLES boundary edges', nb, '->', len([e for e in out.edges if e.is_boundary]))
out.to_mesh(me); out.free()
me.materials.append(src.data.materials[0])
ob = bpy.data.objects.new('egg_carton', me); bpy.context.scene.collection.objects.link(ob)
bpy.data.objects.remove(src)
ys = [v.co.y for v in me.vertices]; print('CARTON verts', len(me.vertices), 'y', min(ys), max(ys))
bpy.ops.export_scene.gltf(filepath=a[1], export_format='GLB', use_selection=False)

# --- step 3 (run separately after norm.py): blender -b -P egg_carton_prep.py -- --pulp in.glb out.glb
# The scan's brown printed-card texture becomes plain light moulded pulp: luminance only, its local variation kept
# (fibres, dents, soiling), re-levelled to a light mean so the engine's recolor (grey or beige tint) lands at real pulp values.
