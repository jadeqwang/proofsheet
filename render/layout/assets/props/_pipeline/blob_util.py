# shared by polar_bear_meta.py / black_swan_meta.py (Blender): a smooth "slip-cast / carved" form from overlapping
# ellipsoids: their union, fused by a voxel remesh, then smoothed (so separate parts flow into one surface).
import bpy, math
def blob(name, els, voxel=0.12, smooth=12):
    obs = []
    for (x, y, z, rx, ry, rz) in els:   # our frame (x, y up, z) -> Blender (x, -z, y)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=(x, -z, y))
        o = bpy.context.active_object; o.scale = (rx, rz, ry); obs.append(o)
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.join(); bpy.ops.object.transform_apply(scale=True)
    o = bpy.context.active_object; o.name = name; o.data.name = name
    o.data.remesh_voxel_size = voxel; bpy.ops.object.voxel_remesh()
    if smooth:
        m = o.modifiers.new('sm', 'CORRECTIVE_SMOOTH'); m.iterations = smooth; m.smooth_type = 'LENGTH_WEIGHTED'; m.use_only_smooth = True
        bpy.ops.object.modifier_apply(modifier='sm')
        m = o.modifiers.new('lap', 'SMOOTH'); m.factor = 0.6; m.iterations = smooth; bpy.ops.object.modifier_apply(modifier='lap')
    return o
def chain(p0, p1, p2, r0, r1, n=10, squash=(1, 1, 1)):
    # spheres along a quadratic curve p0 -> p2 (control p1), radius r0 -> r1
    out = []
    for i in range(n + 1):
        t = i / n; P = [(1 - t) ** 2 * p0[k] + 2 * (1 - t) * t * p1[k] + t * t * p2[k] for k in range(3)]; r = r0 + (r1 - r0) * t
        out.append((P[0], P[1], P[2], r * squash[0], r * squash[1], r * squash[2]))
    return out
