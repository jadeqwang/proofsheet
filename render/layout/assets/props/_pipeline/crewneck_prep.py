# blender -b --factory-startup -P crewneck_prep.py -- in.glb out.json '<json opts>'
# The downloaded crewneck ("Sweatshirt Raglan Sleeves Colorway 1" by benski77, CC BY 4.0; see
# layout/assets/props/sweatshirt_crewneck/SOURCE.txt) -> one JSON of its garment pieces for crewneck_flatten.mjs:
# per piece the WORN vertex positions (metres, Blender axes: x = wearer's left, -y = forward, z up), triangles and
# per-vertex UV (its flat sewing pattern, 2.70 m per UV unit). The topstitch strips and the neck label are dropped;
# each piece is decimated (collapse, UV seams kept). Textures are not read.
import bpy, sys, json
a = sys.argv[sys.argv.index('--') + 1:]
src, dst = a[0], a[1]; opt = json.loads(a[2]) if len(a) > 2 else {}
PIECES = {  # glTF object -> (piece, layer); material_0 = the outside of the fabric, material_1 = the inside
  'Object_8': ('front', 'out'), 'Object_10': ('back', 'out'), 'Object_4': ('sleeveL', 'out'), 'Object_6': ('sleeveR', 'out'),
  'Object_12': ('collar', 'out'), 'Object_13': ('collar', 'in'), 'Object_16': ('cuffL', 'out'), 'Object_17': ('cuffL', 'in'),
  'Object_14': ('cuffR', 'out'), 'Object_15': ('cuffR', 'in'), 'Object_21': ('band', 'out'), 'Object_18': ('band', 'in') }
RATIO = opt.get('ratio', {'front': 0.3, 'back': 0.3, 'sleeveL': 0.3, 'sleeveR': 0.3})
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
out = {}
for o in list(bpy.data.objects):
    if o.type != 'MESH' or o.name not in PIECES: continue
    piece, layer = PIECES[o.name]
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    r = RATIO.get(piece, 0.5)
    if r < 1:
        m = o.modifiers.new('dec', 'DECIMATE'); m.ratio = r; m.delimit = {'UV', 'SEAM'}; m.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier='dec')
    m = o.modifiers.new('tri', 'TRIANGULATE'); bpy.ops.object.modifier_apply(modifier='tri')
    me = o.data; uvl = me.uv_layers.active.data; uv = [None] * len(me.vertices)
    for p in me.polygons:
        for li, vi in zip(p.loop_indices, p.vertices): uv[vi] = [round(uvl[li].uv[0], 6), round(uvl[li].uv[1], 6)]
    used = sorted({v for p in me.polygons for v in p.vertices}); ix = {v: i for i, v in enumerate(used)}   # drop loose vertices
    out[piece + ':' + layer] = { 'piece': piece, 'layer': layer, 'src': o.name,
        'V': [[round(c * 0.01, 5) for c in me.vertices[v].co] for v in used], 'F': [[ix[v] for v in p.vertices] for p in me.polygons], 'UV': [uv[v] for v in used] }
    print('piece', piece, layer, len(me.vertices), len(me.polygons))
json.dump(out, open(dst, 'w'))
