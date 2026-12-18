# Build layout/assets/props/chess_set/chess_set.glb from Poly Haven "Chess Set" (Riley Queen, CC0): the six WHITE piece
# meshes only (no board, no textures, no materials), set out in the correct STARTING POSITION on 45 mm squares (the
# the glass board), scaled 45/58 (Poly Haven's squares are 58 mm). Frame: x = files a..h (a at -x), z = ranks
# (rank 1 at +z, the frosted / "white" side), y up, origin = the board's top surface centre. Node names:
# "<frosted|clear>_<K|Q|B|N|R|P>_<square>" so the set code can give each side its look.
import json, struct, sys
src_gltf, src_bin, out = sys.argv[1], sys.argv[2], sys.argv[3]
g = json.load(open(src_gltf)); binb = open(src_bin, 'rb').read()
by = {n['name']: n['mesh'] for n in g['nodes']}
MESH = {'K': by['piece_king_white'], 'Q': by['piece_queen_white'], 'B': by['piece_bishop_white_01'],
        'N': by['piece_knight_white_01'], 'R': by['piece_rook_white_01'], 'P': by['piece_pawn_white_01']}
S = 0.045; K = S / 0.058
meshes, mapm = [], {}
for t, mi in MESH.items():
    m = g['meshes'][mi]; prims = [{'attributes': {k: v for k, v in p['attributes'].items() if k in ('POSITION', 'NORMAL')}, 'indices': p['indices'], 'mode': p.get('mode', 4)} for p in m['primitives']]
    mapm[t] = len(meshes); meshes.append({'name': 'piece_' + t, 'primitives': prims})
back = ['R', 'N', 'B', 'Q', 'K', 'B', 'N', 'R']; files = 'abcdefgh'
nodes = []
for side in ('frosted', 'clear'):
    r1, r2 = (0, 1) if side == 'frosted' else (7, 6)
    # Poly Haven's white knight faces +z (its muzzle); the frosted side faces -z (toward clear), the clear side +z
    yaw = [0, 1, 0, 0] if side == 'frosted' else [0, 0, 0, 1]
    for f in range(8):
        for r, t in ((r1, back[f]), (r2, 'P')):
            nodes.append({'name': f'{side}_{t}_{files[f]}{r + 1}', 'mesh': mapm[t], 'translation': [(f - 3.5) * S, 0, (3.5 - r) * S],
                          'rotation': yaw, 'scale': [K, K, K]})
# sanity: kings on e, queens on d; queen on her own colour (a1 dark -> d1 light, d8 dark)
for n in nodes:
    if '_Q_' in n['name'] or '_K_' in n['name']: print(n['name'], n['translation'])
used_acc = set()
for m in meshes:
    for p in m['primitives']: used_acc |= set(p['attributes'].values()) | {p['indices']}
nodes_root = {'name': 'chess_set_pieces', 'children': list(range(1, len(nodes) + 1))}
out_g = {'asset': {'version': '2.0', 'generator': 'proof chess_prep.py (from Poly Haven chess_set, CC0)'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
         'nodes': [nodes_root] + nodes, 'meshes': meshes, 'accessors': g['accessors'], 'bufferViews': g['bufferViews'],
         'buffers': [{'byteLength': len(binb)}]}
js = json.dumps(out_g, separators=(',', ':')).encode()
js += b' ' * ((4 - len(js) % 4) % 4); bb = binb + b'\0' * ((4 - len(binb) % 4) % 4)
with open(out, 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bb)))
    f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II', len(bb), 0x004E4942)); f.write(bb)
print('wrote', out, len(nodes), 'pieces')
