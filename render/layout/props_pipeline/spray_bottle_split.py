# blender -b -P spray_bottle_split.py -- in.glb out.glb : after norm.py, split the spray bottle by material into "body" (clear plastic) and "trigger" (green head), so the set can give the body its own look (2026-11-28)
import bpy, sys
a = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=a[0])
ob=[o for o in bpy.data.objects if o.type=='MESH'][0]; bpy.context.view_layer.objects.active=ob; ob.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.separate(type='MATERIAL'); bpy.ops.object.mode_set(mode='OBJECT')
for o in bpy.data.objects:
  if o.type=='MESH':
    m=o.data.materials[0]; o.name=('body' if m.name=='Material' else 'trigger'); o.data.name=o.name; vs=[v.co for v in o.data.vertices]
    print('PART',o.name,m.name,len(o.data.polygons),[round(min(v[i] for v in vs),3) for i in range(3)],[round(max(v[i] for v in vs),3) for i in range(3)], tuple(m.diffuse_color))
bpy.ops.export_scene.gltf(filepath=a[1], export_format='GLB')
