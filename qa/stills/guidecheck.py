"""guidecheck: anatomy and physics check of the rigged people in a 3D guide scene (Blender, headless).

    nice blender -b SET.blend -t 4 --python guidecheck.py -- --guide out/hero.png --out faults.json
         [--camera NAME] [--frame N] [--scene NAME] [--no-support] [--quick]

The guide PNG's Blender metadata (Camera, Frame, Scene text chunks) picks the camera, frame and scene, so the faults are
measured on exactly the pose that was rendered. Every fault is projected to that camera: `uv` = (x, y) in 0..1 of the
frame (top-left origin), so it maps onto any painting of the guide whatever its pixel size.

Checks, per rigged human (an armature with a skinned body mesh: MakeHuman/MPFB game-engine or default rig names):
  joint      joint angles against normal human range of motion: shoulder, elbow, wrist, fingers, hip, knee, neck
             (anatomical axes are taken from the rest pose: forward from the eye bones, palm side from the finger curl)
  limb_len   left/right arm and leg length mismatch (> 3 %)
  sleeve     clothing boundary (open mesh edge) near the shoulder standing off the body and other garments (> 15 mm)
  intersect  body or limb passing into a prop or another body (BVH overlap, depth > 10 mm), hand/forearm into own torso
  contact    a hand near a prop: real contact is 0-5 mm with no deep penetration; 5-25 mm reads as touching but hovers,
             > 10 mm inside is a hand through the prop
  support    connected groups of visible objects in frame that touch nothing anchoring them (floor, wall, a large
             structure, a body, or something leaving the frame)
Limits are the usual clinical active ranges plus a tolerance (see LIMITS); `severity` is warn up to 15 deg over, fail beyond.
"""
import bpy, bmesh, sys, json, math, re, time, argparse
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view

T0 = time.time()


def log(*a):
    print(f"[guidecheck {time.time()-T0:6.1f}s]", *a, flush=True)


argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--guide")
ap.add_argument("--out", required=True)
ap.add_argument("--camera")
ap.add_argument("--frame", type=int)
ap.add_argument("--scene")
ap.add_argument("--no-support", action="store_true")
ap.add_argument("--quick", action="store_true", help="skip support graph and prop intersections")
A = ap.parse_args(argv)


def fixs(s):
    try:
        return s.encode("latin-1").decode("utf-8")
    except Exception:
        return s


meta = {}
if A.guide:
    try:  # PNG tEXt chunks, no PIL inside Blender's python
        import zlib, struct
        with open(A.guide, "rb") as fh:
            data = fh.read()
        p = 8
        while p < len(data):
            ln, typ = struct.unpack(">I4s", data[p:p + 8])
            body = data[p + 8:p + 8 + ln]
            if typ == b"tEXt":
                k, v = body.split(b"\0", 1)
                meta[k.decode("latin-1")] = fixs(v.decode("latin-1"))
            elif typ == b"iTXt":
                k, rest = body.split(b"\0", 1)
                meta[k.decode("latin-1")] = rest[4:].split(b"\0", 2)[-1].decode("utf-8", "replace")
            if typ == b"IEND":
                break
            p += 12 + ln
    except Exception as e:
        log("guide metadata unreadable", e)

scene = bpy.data.scenes.get(A.scene or meta.get("Scene", ""))
_camname = A.camera or meta.get("Camera", "")
if scene is None or (_camname and _camname not in scene.objects):
    scene = next((s for s in bpy.data.scenes if _camname in s.objects), None) or scene or bpy.context.scene
if bpy.context.window:
    bpy.context.window.scene = scene
cam = bpy.data.objects.get(A.camera or meta.get("Camera", ""))
if cam is None and (A.camera or meta.get("Camera")):
    log("camera", A.camera or meta.get("Camera"), "not in this blend")
    sys.exit(3)
cam = cam or scene.camera
frame = A.frame if A.frame is not None else int(meta.get("Frame", scene.frame_current))
scene.camera = cam
scene.frame_set(frame)
dg = bpy.context.evaluated_depsgraph_get()
RX = scene.render.resolution_x * scene.render.resolution_percentage / 100
RY = scene.render.resolution_y * scene.render.resolution_percentage / 100
log("scene", scene.name, "camera", cam and cam.name, "frame", frame, "res", RX, RY)


def project(co):
    v = world_to_camera_view(scene, cam, Vector(co))
    return [round(v.x, 4), round(1 - v.y, 4)], v.z


def visible_from_cam(co, owners=()):
    co = Vector(co)
    o = cam.matrix_world.translation
    d = co - o
    dist = d.length
    hit, loc, nor, idx, ob, mx = scene.ray_cast(dg, o, d.normalized(), distance=dist + 0.05)
    if not hit:
        return True
    if ob is not None and ob.original.name in owners:
        return True
    return (loc - o).length >= dist - 0.03


def in_frame(uv, z, margin=0.0):
    return z > 0 and -margin <= uv[0] <= 1 + margin and -margin <= uv[1] <= 1 + margin


# ------------------------------------------------------------------ bone name mapping (UE game rig / MPFB default)
ALIASES = {
    "pelvis": ["pelvis", "root"], "spine1": ["spine_01", "spine05", "spine04"], "chest": ["spine_03", "spine01", "spine02"],
    "neck": ["neck_01", "neck01"], "head": ["head"],
    "clav_{s}": ["clavicle_{s}", "clavicle.{S}", "shoulder01.{S}"],
    "uarm_{s}": ["upperarm_{s}", "upperarm01.{S}"], "farm_{s}": ["lowerarm_{s}", "lowerarm01.{S}"],
    "hand_{s}": ["hand_{s}", "wrist.{S}"],
    "thigh_{s}": ["thigh_{s}", "upperleg01.{S}", "thigh.{S}"], "calf_{s}": ["calf_{s}", "lowerleg01.{S}", "shin.{S}"],
    "foot_{s}": ["foot_{s}", "foot.{S}"], "eye_{s}": ["eye_{s}", "eye.{S}"],
}
FINGERS = ["thumb", "index", "middle", "ring", "pinky"]
for f_i, f in enumerate(FINGERS):
    for j in (1, 2, 3):
        ALIASES[f"{f}{j}_{{s}}"] = [f"{f}_0{j}_{{s}}", f"finger{f_i+1}-{j}.{{S}}"]


def bmap(arm):
    names = set(b.name for b in arm.pose.bones)
    out = {}
    for key, cands in ALIASES.items():
        sides = ("l", "r") if "{s}" in key else (None,)
        for s in sides:
            k = key.format(s=s) if s else key
            for c in cands:
                n = c.format(s=s, S=(s or "").upper()) if s else c
                if n in names:
                    out[k] = n
                    break
    return out


# ------------------------------------------------------------------ people
def descendants(o):
    out = []
    for c in o.children:
        out.append(c)
        out += descendants(c)
    return out


def is_render_visible(o):
    try:
        return o.visible_get() and not o.hide_render
    except Exception:
        return not o.hide_render


def deforms_with(o, arm):
    return any(m.type == "ARMATURE" and m.object == arm for m in getattr(o, "modifiers", []))


GARMENT_RE = re.compile(r"shirt|sleeve|pullover|trouser|breech|bodice|skirt|dress|coat|jacket|waistcoat|vest|apron|frock|"
                        r"collar|cuff|yoke|hem|seam|stitch|patch|button|sock|boot|shoe|sole|welt|vamp|cap|kerchief|"
                        r"headcloth|scarf|belt|cord|chemise|petticoat|shawl|glove|garment|cloth", re.I)
SKIP_RE = re.compile(r"eye|brow|lash|teeth|tongue|hair|beard|moustache|mustache", re.I)
NONSOLID_RE = re.compile(r"haze|fog|mist|volume|godray|god ray|smoke|steam|glow|light ?cone|shaft of light|dust motes", re.I)
people = []
for arm in [o for o in scene.objects if o.type == "ARMATURE"]:
    bm_ = bmap(arm)
    if not {"uarm_l", "uarm_r", "hand_l", "hand_r", "thigh_l", "thigh_r"} <= set(bm_):
        continue
    skinned = [o for o in scene.objects if o.type == "MESH" and deforms_with(o, arm)]
    bodies = [o for o in skinned if not SKIP_RE.search(o.name) and o.vertex_groups.get(bm_["hand_l"]) and
              o.vertex_groups.get(bm_["thigh_l"])]
    bodies.sort(key=lambda o: ("body" not in o.name.lower(), -len(o.data.vertices)))
    if not bodies:
        continue
    body = bodies[0]
    if not (is_render_visible(arm) or is_render_visible(body)) or not is_render_visible(body):
        continue
    owned = set(o.name for o in descendants(arm)) | set(o.name for o in skinned)
    for coll in arm.users_collection:
        if coll.name not in ("Scene Collection",) and len(coll.objects) < 400:
            owned |= set(o.name for o in coll.objects)
    people.append(dict(arm=arm, body=body, bones=bm_, owned=owned, name=re.sub(r"[_ ]?rig$", "", arm.name)))
log("people:", [p["name"] for p in people])


def W(arm, bname, which="head"):
    pb = arm.pose.bones[bname]
    return arm.matrix_world @ (pb.head if which == "head" else pb.tail)


def Wrest(arm, bname, which="head"):
    b = arm.data.bones[bname]
    return arm.matrix_world @ (b.head_local if which == "head" else b.tail_local)


def rot_pose(arm, bname):
    return (arm.matrix_world @ arm.pose.bones[bname].matrix).to_3x3().normalized()


def rot_rest(arm, bname):
    return (arm.matrix_world @ arm.data.bones[bname].matrix_local).to_3x3().normalized()


def to_local_rest(arm, bname, v):
    return rot_rest(arm, bname).inverted() @ v


def from_local_pose(arm, bname, v):
    return (rot_pose(arm, bname) @ v).normalized()


def perp(v, axis):
    axis = axis.normalized()
    w = v - axis * v.dot(axis)
    return w.normalized() if w.length > 1e-6 else w


def deg(x):
    return math.degrees(x)


# Limits (degrees): clinical active range + ~10 deg tolerance for rig/measurement noise.
LIMITS = {
    "elbow_flex": (-10, 155), "knee_flex": (-10, 155),
    "wrist_flex": (-80, 90), "wrist_dev": (-45, 35),           # +flex = toward palm; +dev = radial (thumb side)
    "mcp_flex": (-40, 100), "pip_flex": (-20, 120), "dip_flex": (-30, 95), "finger_spread": (-35, 35),
    "thumb_flex": (-55, 105),
    "shoulder_ext": 70, "shoulder_cross_behind": 35, "shoulder_cross_front": 60,
    "hip_flex": (-35, 130), "hip_abd": (-40, 60),
    "neck_flex": (-75, 65), "neck_lat": 50, "neck_rot": 90,
}


def sev(over):
    return "fail" if over > 15 else "warn"


def joint_checks(P):
    arm, b = P["arm"], P["bones"]
    res, faults = {}, []
    # rest-pose anatomical axes (world, rest)
    up_rest = Vector((0, 0, 1))
    if "eye_l" in b and "eye_r" in b:
        fwd_rest = ((Wrest(arm, b["eye_l"], "tail") - Wrest(arm, b["eye_l"])) +
                    (Wrest(arm, b["eye_r"], "tail") - Wrest(arm, b["eye_r"]))).normalized()
        fwd_rest = perp(fwd_rest, up_rest)
    else:
        fwd_rest = (arm.matrix_world.to_3x3() @ Vector((0, -1, 0))).normalized()
    left_rest = up_rest.cross(fwd_rest).normalized()          # character's left
    # sanity: left shoulder should be on +left
    if (Wrest(arm, b["uarm_l"]) - Wrest(arm, b["uarm_r"])).dot(left_rest) < 0:
        left_rest = -left_rest

    def add(joint, side, name, val, lo, hi, where):
        res[f"{joint}_{side}_{name}" if side else f"{joint}_{name}"] = round(val, 1)
        over = max(lo - val, val - hi) if lo is not None else val - hi
        if over > 0:
            faults.append(dict(kind="joint", joint=joint, side=side, measure=name, value=round(val, 1),
                               range=[lo, hi], over=round(over, 1), severity=sev(over), world=list(where)))

    chest = b.get("chest") or b.get("spine1")
    for s in ("l", "r"):
        sgn = 1 if s == "l" else -1
        # ---- elbow
        ua, fa, hd = b[f"uarm_{s}"], b[f"farm_{s}"], b[f"hand_{s}"]
        u = (W(arm, ua, "tail") - W(arm, ua)).normalized()
        f = (W(arm, fa, "tail") - W(arm, fa)).normalized()
        ant_l = to_local_rest(arm, ua, perp(fwd_rest, (Wrest(arm, ua, "tail") - Wrest(arm, ua))))
        ant = perp(from_local_pose(arm, ua, ant_l), u)
        ang = deg(u.angle(f)) if u.length and f.length else 0
        val = ang if f.dot(ant) >= 0 or ang < 3 else -ang
        add("elbow", s, "flex", val, *LIMITS["elbow_flex"], W(arm, fa))
        # ---- wrist (forearm frame from rest palm normal)
        mid1 = b.get(f"middle1_{s}")
        if mid1:
            def palm_axes(rest):
                g = Wrest if rest else W
                c = g(arm, hd)
                i1, p1 = g(arm, b[f"index1_{s}"]), g(arm, b[f"pinky1_{s}"])
                n = (i1 - c).cross(p1 - c).normalized()
                tips = sum(((g(arm, b[f"{fn}3_{s}"], "tail") - g(arm, b[f"{fn}1_{s}"])) for fn in
                            ("index", "middle", "ring", "pinky") if f"{fn}3_{s}" in b), Vector())
                thumb = g(arm, b[f"thumb3_{s}"], "tail") - c if f"thumb3_{s}" in b else Vector()
                score = tips.dot(n) + 0.5 * thumb.dot(n)
                if score < 0:
                    n = -n
                r = (i1 - p1).normalized()
                return n, r
            n_rest, r_rest = palm_axes(True)
            n_hand_pose, r_hand_pose = palm_axes(False)
            n_fl = to_local_rest(arm, fa, n_rest)
            r_fl = to_local_rest(arm, fa, r_rest)
            n_f = perp(from_local_pose(arm, fa, n_fl), f)
            r_f = perp(from_local_pose(arm, fa, r_fl), f)
            h = (W(arm, mid1) - W(arm, hd)).normalized()
            h_rest = (Wrest(arm, mid1) - Wrest(arm, hd)).normalized()
            f_rest = (Wrest(arm, fa, "tail") - Wrest(arm, fa)).normalized()
            # neutral offset: the rest hand is not exactly along the forearm
            n0 = perp(n_rest, f_rest)
            r0 = perp(r_rest, f_rest)
            flex0 = deg(math.atan2(h_rest.dot(n0), h_rest.dot(f_rest)))
            dev0 = deg(math.atan2(h_rest.dot(r0), h_rest.dot(f_rest)))
            flex = deg(math.atan2(h.dot(n_f), h.dot(f))) - flex0
            dev = deg(math.atan2(h.dot(r_f), h.dot(f))) - dev0
            add("wrist", s, "flex", flex, *LIMITS["wrist_flex"], W(arm, hd))
            add("wrist", s, "dev", dev, *LIMITS["wrist_dev"], W(arm, hd))
            # ---- fingers: signed bend about the hand's flexion axis a = h x n (positive = toward the palm)
            a_ax = h.cross(n_hand_pose).normalized()
            h_rest2 = h_rest
            a_ax_rest = h_rest2.cross(n_rest).normalized()

            def bend(p_, d_, ax):
                return deg(math.atan2(p_.cross(d_).dot(ax), p_.dot(d_)))
            for fn in FINGERS:
                segs = [b.get(f"{fn}{j}_{s}") for j in (1, 2, 3)]
                if not all(segs):
                    continue
                prev = (W(arm, segs[0]) - W(arm, hd)).normalized()
                prev_rest = (Wrest(arm, segs[0]) - Wrest(arm, hd)).normalized()
                for j, sg in enumerate(segs):
                    d = (W(arm, sg, "tail") - W(arm, sg)).normalized()
                    d_rest = (Wrest(arm, sg, "tail") - Wrest(arm, sg)).normalized()
                    if fn == "thumb":
                        if j > 0:   # thumb plane differs from the fingers': unsigned bend only
                            ub = deg(prev.angle(d)) if prev.length and d.length else 0
                            add(f"{fn}{j+1}", s, "bend", ub, None, 110, W(arm, sg))
                    else:
                        fl = bend(prev, d, a_ax)
                        if j == 0:   # hand->MCP is not along the finger: measure against the rest offset
                            fl -= bend(prev_rest, d_rest, a_ax_rest)
                        key = ("mcp_flex", "pip_flex", "dip_flex")[j]
                        add(f"{fn}{j+1}", s, "flex", fl, *LIMITS[key], W(arm, sg))
                        if j == 0:
                            rr = perp(r_hand_pose, prev)
                            rr_rest = perp(r_rest, prev_rest)
                            sp = deg(math.atan2(d.dot(rr), d.dot(prev))) - deg(math.atan2(d_rest.dot(rr_rest), d_rest.dot(prev_rest)))
                            add(f"{fn}1", s, "spread", sp, *LIMITS["finger_spread"], W(arm, sg))
                    prev, prev_rest = d, d_rest
        # ---- shoulder (upper arm in the chest frame)
        if chest:
            cu = (W(arm, chest, "tail") - W(arm, chest)).normalized()
            cu_rest = (Wrest(arm, chest, "tail") - Wrest(arm, chest)).normalized()
            fwd_l = to_local_rest(arm, chest, perp(fwd_rest, cu_rest))
            fwd = perp(from_local_pose(arm, chest, fwd_l), cu)
            lat = cu.cross(fwd).normalized() * sgn          # toward this arm's own side
            down = -cu
            sag = math.hypot(u.dot(fwd), u.dot(down))
            theta = deg(math.atan2(u.dot(fwd), u.dot(down)))      # 0 hanging, 90 forward, +-180 overhead, <0 behind
            ext = -theta if (sag > 0.5 and -150 < theta < 0) else 0.0
            res[f"shoulder_{s}_ext"] = round(ext, 1)
            if ext > LIMITS["shoulder_ext"]:
                o = ext - LIMITS["shoulder_ext"]
                faults.append(dict(kind="joint", joint="shoulder", side=s, measure="extension (arm behind)", value=round(ext, 1),
                                   range=[None, LIMITS["shoulder_ext"]], over=round(o, 1), severity=sev(o), world=list(W(arm, ua))))
            cross = deg(math.asin(max(-1, min(1, -u.dot(lat)))))   # >0 = toward the other side
            res[f"shoulder_{s}_cross"] = round(cross, 1)
            lim = LIMITS["shoulder_cross_behind"] if u.dot(fwd) < 0 else LIMITS["shoulder_cross_front"]
            if cross > lim:
                o = cross - lim
                faults.append(dict(kind="joint", joint="shoulder", side=s,
                                   measure="adduction across body" + (" behind" if u.dot(fwd) < 0 else ""),
                                   value=round(cross, 1), range=[None, lim], over=round(o, 1), severity=sev(o), world=list(W(arm, ua))))
        # ---- hip (thigh in the pelvis/spine frame) and knee
        th, ca = b[f"thigh_{s}"], b[f"calf_{s}"]
        t = (W(arm, th, "tail") - W(arm, th)).normalized()
        c = (W(arm, ca, "tail") - W(arm, ca)).normalized()
        pref = b.get("spine1") or b.get("pelvis")
        pu_rest = up_rest
        fwd_pl = to_local_rest(arm, pref, fwd_rest)
        up_pl = to_local_rest(arm, pref, pu_rest)
        pf = from_local_pose(arm, pref, fwd_pl)
        pu = from_local_pose(arm, pref, up_pl)
        plat = pu.cross(pf).normalized() * sgn
        flex = deg(math.atan2(t.dot(pf), t.dot(-pu)))
        abd = deg(math.atan2(t.dot(plat), t.dot(-pu)))
        add("hip", s, "flex", flex, *LIMITS["hip_flex"], W(arm, th))
        add("hip", s, "abd", abd, *LIMITS["hip_abd"], W(arm, th))
        post_l = to_local_rest(arm, th, perp(-fwd_rest, (Wrest(arm, th, "tail") - Wrest(arm, th))))
        post = perp(from_local_pose(arm, th, post_l), t)
        ang = deg(t.angle(c)) if t.length and c.length else 0
        val = ang if c.dot(post) >= 0 or ang < 3 else -ang
        add("knee", s, "flex", val, *LIMITS["knee_flex"], W(arm, ca))
    # ---- neck: head relative to chest
    if chest and "head" in b:
        hb = b["head"]
        cu = (W(arm, chest, "tail") - W(arm, chest)).normalized()
        cu_rest = (Wrest(arm, chest, "tail") - Wrest(arm, chest)).normalized()
        fwd = perp(from_local_pose(arm, chest, to_local_rest(arm, chest, perp(fwd_rest, cu_rest))), cu)
        lat = cu.cross(fwd).normalized()
        hup = from_local_pose(arm, hb, to_local_rest(arm, hb, up_rest))
        hfw = from_local_pose(arm, hb, to_local_rest(arm, hb, fwd_rest))
        # rest offsets (rest head is not exactly upright relative to the chest)
        flex = deg(math.atan2(hup.dot(fwd), hup.dot(cu)))
        latv = deg(math.atan2(hup.dot(lat), hup.dot(cu)))
        hf = perp(hfw, cu)
        rot = deg(math.atan2(hf.dot(lat), hf.dot(fwd)))
        where = W(arm, b.get("neck", hb))
        add("neck", None, "flex", flex, *LIMITS["neck_flex"], where)
        add("neck", None, "lateral", latv, -LIMITS["neck_lat"], LIMITS["neck_lat"], where)
        add("neck", None, "rotation", rot, -LIMITS["neck_rot"], LIMITS["neck_rot"], where)
    return res, faults


def limb_lengths(P):
    arm, b = P["arm"], P["bones"]
    out, faults = {}, []

    def L(names):
        return sum((W(arm, b[n], "tail") - W(arm, b[n])).length for n in names if n in b)
    for limb, chain in (("arm", ["uarm_{}", "farm_{}"]), ("leg", ["thigh_{}", "calf_{}"])):
        ll, lr = L([c.format("l") for c in chain]), L([c.format("r") for c in chain])
        out[f"{limb}_l_m"], out[f"{limb}_r_m"] = round(ll, 4), round(lr, 4)
        if min(ll, lr) > 0:
            d = abs(ll - lr) / max(ll, lr)
            if d > 0.03:
                s = "l" if ll < lr else "r"
                faults.append(dict(kind="limb_len", limb=limb, side=s, value=round(100 * d, 1), unit="%",
                                   severity="fail" if d > 0.06 else "warn", world=list(W(arm, b[chain[1].format(s)]))))
    return out, faults


# ------------------------------------------------------------------ mesh helpers
MESHCACHE = {}


def world_mesh(o):
    """Evaluated mesh in world space -> (verts Nx3 np, polys list, bvh, bbox (min,max))."""
    if o.name in MESHCACHE:
        return MESHCACHE[o.name]
    oe = o.evaluated_get(dg)
    try:
        me = oe.to_mesh()
    except Exception:
        MESHCACHE[o.name] = None
        return None
    if me is None or len(me.vertices) == 0:
        oe.to_mesh_clear()
        MESHCACHE[o.name] = None
        return None
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    M = np.array(oe.matrix_world)
    co = co @ M[:3, :3].T + M[:3, 3]
    me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tris)
    tris = tris.reshape(-1, 3)
    # open (boundary) edges
    ne = len(me.edges)
    ev = np.empty(ne * 2, np.int32)
    me.edges.foreach_get("vertices", ev)
    oe.to_mesh_clear()
    if len(tris) == 0:
        MESHCACHE[o.name] = None
        return None
    bvh = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True, epsilon=0.0)
    r = dict(co=co, tris=tris, bvh=bvh, mn=co.min(0), mx=co.max(0), edges=ev.reshape(-1, 2))
    MESHCACHE[o.name] = r
    return r


def boundary_verts(m):
    tris = m["tris"]
    e = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
    key = e[:, 0].astype(np.int64) * (len(m["co"]) + 1) + e[:, 1]
    u, cnt = np.unique(key, return_counts=True)
    b = u[cnt == 1]
    vs = np.unique(np.concatenate([b // (len(m["co"]) + 1), b % (len(m["co"]) + 1)]))
    return vs


def seg_dist(P, A_, B_):
    ab = B_ - A_
    t = np.clip(((P - A_) @ ab) / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(P - (A_ + t[:, None] * ab), axis=1)


def vertex_parts(P, co):
    """Label each body vertex with its nearest deform bone key."""
    arm, b = P["arm"], P["bones"]
    keys = [k for k in b if not k.startswith("eye")]
    D = np.stack([seg_dist(co, np.array(W(arm, b[k])), np.array(W(arm, b[k], "tail"))) for k in keys], 1)
    return np.array(keys)[D.argmin(1)], D.min(1)


def signed_depths(points, target):
    """Signed distance of points to target mesh surface (negative = behind the face normal = inside)."""
    out = np.full(len(points), np.inf)
    bvh = target["bvh"]
    for i, p in enumerate(points):
        loc, nor, idx, d = bvh.find_nearest(Vector(p))
        if loc is None:
            continue
        s = (Vector(p) - loc).dot(nor)
        out[i] = d if s >= 0 else -d
    return out


def bbox_near(m1, m2, tol):
    return np.all(m1["mn"] - tol <= m2["mx"]) and np.all(m2["mn"] - tol <= m1["mx"])


# ------------------------------------------------------------------ candidates: visible meshes/curves near people
def render_objects():
    out = []
    for o in scene.objects:
        if o.type in ("MESH", "CURVE", "SURFACE", "META", "FONT") and is_render_visible(o) and not NONSOLID_RE.search(o.name):
            out.append(o)
    return out


ALLOBJ = render_objects()
owner_of = {}
for P in people:
    for n in P["owned"]:
        owner_of.setdefault(n, P["name"])
log("render-visible geometry objects:", len(ALLOBJ))

faults = []
person_info = []


def add_fault(f, person, owners=()):
    co = f.get("world")
    if co is not None:
        uv, z = project(co)
        f["uv"] = uv
        f["in_frame"] = in_frame(uv, z)
        f["visible"] = bool(f["in_frame"] and visible_from_cam(co, owners))
    f["person"] = person
    faults.append(f)


for P in people:
    arm, b, body = P["arm"], P["bones"], P["body"]
    info = dict(name=P["name"], armature=arm.name, body=body.name)
    jres, jf = joint_checks(P)
    info["joints"] = jres
    lres, lf = limb_lengths(P)
    info["limbs"] = lres
    # projected 2D skeleton for the painted-frame check (person crops, pose drift)
    sk = {}
    for k, bn in b.items():
        uv, z = project(W(arm, bn))
        sk[k] = uv + [round(z, 3)]
    for k in ("head", "hand_l", "hand_r", "foot_l", "foot_r", "middle3_l", "middle3_r"):
        if k in b:
            uv, z = project(W(arm, b[k], "tail"))
            sk[k + "_tip"] = uv + [round(z, 3)]
    info["skeleton_uv"] = sk
    # visibility of the hands and head from the camera (for hand / head crops of the painting)
    vis = {}
    owners_v = set(P["owned"]) | {body.name}
    for k in ("hand_l", "hand_r"):
        s_ = k[-1]
        if k in b and f"middle1_{s_}" in b:
            c = (W(arm, b[k]) + W(arm, b[f"middle1_{s_}"])) / 2
            uv, z = project(c)
            ln = (W(arm, b[f"middle3_{s_}"], "tail") - W(arm, b[k])).length if f"middle3_{s_}" in b else 0.19
            # on-screen hand length (fraction of frame width)
            uv2, _ = project(c + cam.matrix_world.to_3x3() @ Vector((ln, 0, 0)))
            vis[k] = dict(uv=uv, in_frame=in_frame(uv, z), visible=bool(in_frame(uv, z) and visible_from_cam(c, owners_v)),
                          size=round(abs(uv2[0] - uv[0]), 4))
    if "head" in b:
        c = (W(arm, b["head"]) + W(arm, b["head"], "tail")) / 2
        uv, z = project(c)
        vis["head"] = dict(uv=uv, in_frame=in_frame(uv, z), visible=bool(in_frame(uv, z) and visible_from_cam(c, owners_v)))
    info["parts_view"] = vis
    bm = world_mesh(body)
    if bm is not None:
        uvs = []
        step = max(1, len(bm["co"]) // 3000)
        for p in bm["co"][::step]:
            uv, z = project(p)
            if z > 0:
                uvs.append(uv)
        uvs = np.array(uvs) if uvs else np.zeros((0, 2))
        if len(uvs):
            info["bbox_uv"] = [round(float(x), 4) for x in (uvs[:, 0].min(), uvs[:, 1].min(), uvs[:, 0].max(), uvs[:, 1].max())]
            inside = ((uvs[:, 0] >= 0) & (uvs[:, 0] <= 1) & (uvs[:, 1] >= 0) & (uvs[:, 1] <= 1)).mean()
            info["frac_in_frame"] = round(float(inside), 3)
    person_info.append(info)
    owners = set(P["owned"]) | {body.name}
    for f in jf + lf:
        add_fault(f, P["name"], owners)
    if bm is None:
        continue
    parts, _ = vertex_parts(P, bm["co"])
    P["parts"] = parts
    P["bm"] = bm
log("joints done")

# ---- worn vs held: person-owned objects whose surface mostly hugs the skin are worn
for P in people:
    bm = P.get("bm")
    worn, held = [], []
    for n in P["owned"]:
        o = bpy.data.objects.get(n)
        if o is None or o == P["body"] or o.type not in ("MESH", "CURVE") or not is_render_visible(o) or SKIP_RE.search(n):
            continue
        if deforms_with(o, P["arm"]):
            worn.append(o)
            continue
        m = world_mesh(o)
        if m is None or bm is None:
            continue
        smp = m["co"][:: max(1, len(m["co"]) // 300)]
        d = np.array([bm["bvh"].find_nearest(Vector(p), 0.06)[3] or 1.0 for p in smp])
        (worn if (d < 0.05).mean() > 0.6 else held).append(o)
    P["worn"], P["held"] = worn, held
    log(P["name"], "worn", len(worn), "held", [o.name for o in held][:8])

# ---- sleeves / shirts standing off at the shoulder
for P in people:
    bm = P.get("bm")
    if bm is None:
        continue
    arm, b = P["arm"], P["bones"]
    others = [P["body"]] + P["worn"]
    for s in ("l", "r"):
        S = np.array(W(arm, b[f"uarm_{s}"]))
        neck = np.array(W(arm, b.get("neck", b.get("head"))))
        worst = None
        for o in P["worn"]:
            m = world_mesh(o)
            if m is None or not (np.all(m["mn"] - 0.08 <= S) and np.all(S <= m["mx"] + 0.08)):
                continue
            bv = boundary_verts(m)
            if len(bv) == 0:
                continue
            pts = m["co"][bv]
            near = (np.linalg.norm(pts - S, axis=1) < 0.10) & (np.linalg.norm(pts - neck, axis=1) > 0.07)
            pts = pts[near]
            if len(pts) < 4:
                continue
            dmin = np.full(len(pts), 1.0)
            for oo in others:
                if oo == o:
                    continue
                mm = world_mesh(oo)
                if mm is None or not bbox_near(mm, dict(mn=pts.min(0), mx=pts.max(0)), 0.03):
                    continue
                dd = np.array([mm["bvh"].find_nearest(Vector(p), 0.05)[3] or 1.0 for p in pts])
                dmin = np.minimum(dmin, dd)
            bad = dmin > 0.015
            if bad.sum() >= 4 and (worst is None or dmin.max() > worst[1]):
                k = int(np.argmax(dmin))
                worst = (o.name, float(dmin[k]), pts[k], int(bad.sum()), len(pts))
        if worst:
            add_fault(dict(kind="sleeve", side=s, garment=worst[0], value=round(worst[1] * 1000, 1), unit="mm gap",
                           open_verts=worst[3], of=worst[4], severity="fail" if worst[1] > 0.03 else "warn",
                           world=[float(x) for x in worst[2]]), P["name"], set(P["owned"]))
log("sleeves done")

# ---- intersections and hand contact
PART_GROUP = lambda k: ("hand" if (k.startswith("hand") or any(k.startswith(f) for f in FINGERS)) else
                        "forearm" if k.startswith("farm") else "upper arm" if k.startswith("uarm") else
                        "leg" if k[:4] in ("thig", "calf", "foot") else "head" if k in ("head", "neck") else "torso")

if not A.quick:
    for P in people:
        bm = P.get("bm")
        if bm is None:
            continue
        parts = P["parts"]
        mine = set(o.name for o in P["worn"]) | {P["body"].name}
        cands = []
        for o in ALLOBJ:
            if o.name in mine or SKIP_RE.search(o.name):
                continue
            if owner_of.get(o.name) not in (None, P["name"]) and o not in [q["body"] for q in people]:
                # another person's clothing: treat as part of that person (body check covers it)
                continue
            m = world_mesh(o)
            if m is None or not bbox_near(m, bm, 0.06):
                continue
            cands.append((o, m))
        log(P["name"], "nearby objects", len(cands))
        hand_idx = np.where(np.isin(parts, [k for k in set(parts) if PART_GROUP(k) == "hand"]))[0]
        hover = {}
        for o, m in cands:
            is_body = any(o == q["body"] for q in people)
            if not is_body:
                smp = m["co"][:: max(1, len(m["co"]) // 300)]
                dd0 = np.array([bm["bvh"].find_nearest(Vector(p), 0.06)[3] or 1.0 for p in smp])
                if (((dd0 < 0.05).mean() > 0.5 and float(np.max(m["mx"] - m["mn"])) < 1.2) or
                        ((dd0 < 0.08).mean() > 0.3 and GARMENT_RE.search(o.name))):
                    continue     # worn by this person (garment, stitching) even if not parented to the rig
            # 1. overlap -> penetration depth of body verts inside o
            pairs = bm["bvh"].overlap(m["bvh"])
            depth, where, part = 0.0, None, None
            if pairs:
                tri_idx = np.unique(np.array([p[0] for p in pairs]))
                vi = np.unique(bm["tris"][tri_idx].ravel())
                if len(vi) > 4000:
                    vi = vi[:: len(vi) // 4000 + 1]
                sd = signed_depths(bm["co"][vi], m)
                k = int(np.argmin(sd))
                if sd[k] < 0 and -sd[k] < 0.25:
                    depth, where, part = -sd[k], bm["co"][vi[k]], parts[vi[k]]
            # 2. hand contact (props only, not bodies)
            if len(hand_idx) and not is_body:
                hp = bm["co"][hand_idx]
                if bbox_near(dict(mn=hp.min(0), mx=hp.max(0)), m, 0.03):
                    dd = np.array([m["bvh"].find_nearest(Vector(p), 0.03)[3] or 1.0 for p in hp[:: max(1, len(hp) // 1500)]])
                    dmin = float(dd.min())
                    sides = set(parts[hand_idx])
                    side = "l" if any(x.endswith("_l") for x in sides) else "r"
                    hk = int(np.argmin(dd))
                    hwhere = hp[:: max(1, len(hp) // 1500)][hk]
                    hpart = parts[hand_idx][:: max(1, len(hp) // 1500)][hk]
                    small = float(np.max(m["mx"] - m["mn"])) < 2.0
                    hs = "l" if str(hpart).endswith("_l") else "r"
                    cur = hover.get(hs)
                    if cur is None or dmin < cur[0]:
                        hover[hs] = (dmin, o.name, hpart, hwhere, small)
            if depth > 0.010 and where is not None:
                g = PART_GROUP(part)
                kind = "contact" if g == "hand" and not is_body else "intersect"
                f = dict(kind=kind, part=part, group=g, prop=o.name, value=round(depth * 1000, 1), unit="mm deep",
                         severity="fail" if depth > 0.025 else "warn", world=[float(x) for x in where])
                if kind == "contact":
                    f["verdict"] = "through"
                if is_body:
                    f["other_person"] = next(q["name"] for q in people if q["body"] == o)
                add_fault(f, P["name"], {o.name, P["body"].name})
        for hs, (dmin, pname, hpart, hwhere, small) in hover.items():
            if 0.005 < dmin < 0.025 and small:
                add_fault(dict(kind="contact", verdict="hovering", part=hpart, prop=pname, value=round(dmin * 1000, 1),
                               unit="mm gap (nearest prop; touches nothing)", severity="warn",
                               world=[float(x) for x in hwhere]), P["name"], {pname, P["body"].name})
        # 3. own hand/forearm into own torso or thighs
        lim_idx = np.where(np.isin(parts, [k for k in set(parts) if PART_GROUP(k) in ("hand", "forearm")]))[0]
        tor_tri = np.where(np.all(np.isin(parts[bm["tris"]], [k for k in set(parts) if PART_GROUP(k) in ("torso",)]), 1))[0]
        if len(lim_idx) and len(tor_tri):
            tbv = BVHTree.FromPolygons(bm["co"].tolist(), bm["tris"][tor_tri].tolist(), all_triangles=True)
            ltri = np.where(np.all(np.isin(bm["tris"], lim_idx), 1))[0]
            lbv = BVHTree.FromPolygons(bm["co"].tolist(), bm["tris"][ltri].tolist(), all_triangles=True)
            pr = lbv.overlap(tbv)
            if pr:
                vi = np.unique(bm["tris"][ltri][np.unique([p[0] for p in pr])].ravel())
                tm = dict(bvh=tbv)
                sd = signed_depths(bm["co"][vi], tm)
                k = int(np.argmin(sd))
                if sd[k] < -0.015 and sd[k] > -0.25:
                    add_fault(dict(kind="intersect", part=parts[vi[k]], group=PART_GROUP(parts[vi[k]]), prop="own torso",
                                   value=round(-sd[k] * 1000, 1), unit="mm deep", severity="fail" if sd[k] < -0.03 else "warn",
                                   world=[float(x) for x in bm["co"][vi[k]]]), P["name"], {P["body"].name})
    log("intersections done")

# ------------------------------------------------------------------ support graph (objects in frame)
if not (A.no_support or A.quick):
    insts = []
    for o in ALLOBJ:
        m = world_mesh(o)
        if m is None:
            continue
        corners = np.array([[x, y, z] for x in (m["mn"][0], m["mx"][0]) for y in (m["mn"][1], m["mx"][1])
                            for z in (m["mn"][2], m["mx"][2])])
        uvz = [project(c) for c in corners]
        if all(z <= 0 for _, z in uvz):
            continue
        us = np.array([u for u, z in uvz if z > 0])
        if len(us) == 0 or us[:, 0].max() < 0 or us[:, 0].min() > 1 or us[:, 1].max() < 0 or us[:, 1].min() > 1:
            continue
        edge = len(us) < 8 or us[:, 0].min() < 0.002 or us[:, 0].max() > 0.998 or us[:, 1].min() < 0.002 or us[:, 1].max() > 0.998
        size = float(np.max(m["mx"] - m["mn"]))
        area = float((min(us[:, 0].max(), 1) - max(us[:, 0].min(), 0)) * (min(us[:, 1].max(), 1) - max(us[:, 1].min(), 0)))
        anchor = edge or size > 2.5 or re.search(r"floor|ground|terrain|wall|ceiling|roof|grade|plinth|earth|road", o.name, re.I) \
            or any(o == q["body"] for q in people) or owner_of.get(o.name) is not None
        insts.append(dict(o=o, m=m, anchor=bool(anchor), area=area, size=size))
    n = len(insts)
    log("support graph objects in frame:", n)
    mn = np.array([i["m"]["mn"] for i in insts]) if n else np.zeros((0, 3))
    mx = np.array([i["m"]["mx"] for i in insts]) if n else np.zeros((0, 3))
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    tol = 0.005
    for i in range(n):
        ov = np.all(mn[i] - tol <= mx, 1) & np.all(mn - tol <= mx[i], 1)
        ov[: i + 1] = False
        for j in np.where(ov)[0]:
            if find(i) == find(j):
                continue
            a, c = insts[i]["m"], insts[j]["m"]
            touch = bool(a["bvh"].overlap(c["bvh"]))
            if not touch:
                small, big = (a, c) if len(a["co"]) < len(c["co"]) else (c, a)
                smp = small["co"][:: max(1, len(small["co"]) // 400)]
                touch = any(big["bvh"].find_nearest(Vector(p), tol)[0] is not None for p in smp)
            if touch:
                parent[find(i)] = find(j)
    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)
    for root, mem in comps.items():
        if any(insts[i]["anchor"] for i in mem):
            continue
        area = sum(insts[i]["area"] for i in mem)
        if area < 0.0004:
            continue
        big = max(mem, key=lambda i: insts[i]["area"])
        m = insts[big]["m"]
        c = (m["mn"] + m["mx"]) / 2
        memset = set(mem)
        gmn = np.min([insts[i]["m"]["mn"] for i in mem], 0)
        gmx = np.max([insts[i]["m"]["mx"] for i in mem], 0)
        near = [j for j in np.where(np.all(gmn - 0.3 <= mx, 1) & np.all(mn - 0.3 <= gmx, 1))[0] if j not in memset]
        gap, gwhere = 0.3, c
        for i in mem:
            smp = insts[i]["m"]["co"][:: max(1, len(insts[i]["m"]["co"]) // 200)]
            for j in near:
                bv = insts[j]["m"]["bvh"]
                for p in smp:
                    r = bv.find_nearest(Vector(p), gap)
                    if r[0] is not None and r[3] < gap:
                        gap, gwhere = r[3], p
        if gap < 0.012:
            continue          # within 12 mm of something: below what a painting can show
        add_fault(dict(kind="support", objects=[insts[i]["o"].name for i in mem][:12], count=len(mem),
                       severity="fail" if gap > 0.05 else "warn", value=round(gap * 1000, 1),
                       unit="mm to the nearest other object (>=300 = nothing near)", frame_area_pct=round(area * 100, 2),
                       world=[float(x) for x in gwhere]), None, {insts[i]["o"].name for i in mem})
    log("support done; floating groups:", sum(1 for f in faults if f["kind"] == "support"))

for i, f in enumerate(faults):
    f["id"] = i + 1
out = dict(blend=bpy.data.filepath, scene=scene.name, camera=cam.name if cam else None, frame=frame,
           resolution=[RX, RY], guide=A.guide, people=person_info, faults=faults, secs=round(time.time() - T0, 1))
with open(A.out, "w") as fh:
    json.dump(out, fh, indent=1, default=float)
log("wrote", A.out, len(faults), "faults")
