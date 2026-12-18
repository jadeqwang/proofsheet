#!/usr/bin/env python3
"""Which models made the final cut: the end-card credits for Chaos Monkey (after holdfire's tools/t2/credits.py).

    export TMPDIR=/home/jade/Documents/chaosmonkey-video/work/tmp
    /home/jade/Documents/video-toolkit/.venv/bin/python tools/cut/credits.py            # writes design/text/credits.json, prints the table
    /home/jade/Documents/video-toolkit/.venv/bin/python tools/cut/credits.py --check    # prints only; writes nothing

RULE: name only models whose output reached the final cut or its sound. Bake-off takes, rejected takes, character/reference
sheets, plates that only exist in superseded shot scripts and tools used only as a check are NOT credited.

THE CUT. docs/shots.json (65 shots + END tail) -> each shot is media/comp/<ID>.mp4 (work/cut/preview_v6/sources.txt lists every
file; docs/picks_v6.json only points C5 D2 F3 F6 I2 I3 K2 L3 at media/comp/spliced_v6/ parts and G5/G6 at G5.mp4). Every comp
is rendered by shots/<ID>.py (parts: C5a C5b, D2d, F3a F3b, F4a.., I2page, I3a I3b, K2a K2b, L2b; D4/D5/D6 = D4D5D6.py; F4/F5/F6a =
F4F5F6a.py), which names its input take (media/gen/<tag>_<hash>.mp4, or a tag in a picks json: media/comp/attic{3,4,5,6}/picks.json,
work/bedcar4/picks4.json), plate (design/plates/*) or keyframe (media/kf/**). A file -> model map is authoritative in
media/genlog.jsonl (`out` of every ok result row) and docs/spend_ledger.jsonl (tag -> model).

THE WALK (automatic, below). For every shot id it reads the shot script(s), the non-attic helper modules they import and the
shot's own entry in the picks jsons, and classifies every media/gen file name and every ledger tag it finds by ledger model: this is
the printed `walk` column. It over-reaches (scripts also name alternates behind env switches: D1's Seedance 2.0 takes, C5b's
Seedance 2.0 take, H5's candidate scripts), so the credited set is the HAND-CHECKED table CHAIN below: every row is one closed chain
shot -> comp script (or picks entry) -> take/keyframe/plate -> ledger model (or sidecar .txt model/route), and it is VERIFIED here on
each run (the tag's ledger model must equal the model named in the row and the tag must occur in the file named in `where`). Rows
whose provenance exists only in a log are checked for the quoted log text. A row that fails prints FAIL and the model is not credited
unless another row of the same model passes.

Display names: no vendor slugs. 'GPT Image 2' covers Codex's built-in image_gen (HANDOFF section 8; $0, NOT in the ledger) and
Cloudflare openai/gpt-image-2. Suno (the song) is credited separately on leaf 1 and is not in this cast.
"""
import collections, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
J = lambda *p: os.path.join(ROOT, *p)
CHECK_ONLY = '--check' in sys.argv

# --------------------------------------------------------------------------------------------- display names
NAMES = {
    'klingai/kling-v4': 'Kling 4', 'pruna/p-video-animate': 'P-Video Animate', 'bytedance/seedance-2.5': 'Seedance 2.5',
    'minimax/h3': 'MiniMax H3', 'google/veo-3.1': 'Veo 3.1', 'openai/gpt-image-2': 'GPT Image 2', 'codex': 'GPT Image 2',
    'google/nano-banana-pro': 'Nano Banana Pro', 'elevenlabs/music-v2': 'ElevenLabs Music v2',
}

# --------------------------------------------------------------------------------------------- ledger / genlog maps
def _rows(p):
    for l in open(J(p)):
        l = l.strip()
        if l:
            try: yield json.loads(l)
            except ValueError: pass
TAG, FILE, OUT = {}, {}, {}
for r in list(_rows('docs/spend_ledger.jsonl')) + list(_rows('media/genlog.jsonl')):
    if r.get('ok') in (False, 'False', None) and r.get('event') != 'submit': continue
    if r.get('tag'): TAG.setdefault(r['tag'], set()).add(r['model'])
    o = r.get('out')
    if isinstance(o, str):
        try: o = eval(o, {}, {})
        except Exception: o = [o]
    for p in (o or []):
        FILE[os.path.basename(p)] = r['model']
        if r.get('tag'): OUT.setdefault(r['tag'], []).append(p)

def model_of_tag(tag):
    m = TAG.get(tag)
    return next(iter(m)) if m and len(m) == 1 else None

def sidecar_model(path):
    """media/kf/**.jpg and design/plates/**.png keep a .txt next to them: 'model: ...' or 'route: codex image_gen'"""
    tx = os.path.splitext(J(path))[0] + '.txt'
    if not os.path.exists(tx): return None
    t = open(tx).read()
    m = re.search(r'^model:\s*(\S+)', t, re.M)
    if m: return m.group(1)
    if re.search(r'^route:.*codex', t, re.M): return 'codex'
    return None

# --------------------------------------------------------------------------------------------- the hand-checked chains
# (model id, [shots], kind, ref, where, cite)   kinds:
#   tag     ref = take tag; the ledger model of the tag must be `model id`; `where` (a file) must contain the tag
#   out     ref = tag of an image job; its genlog output path must be named in `where`
#   side    ref = image path (keyframe/plate); its .txt sidecar must say `model id` ('codex' = route: codex image_gen); `where` must contain the path
#   log     ref = literal text that must occur in `where` (a log/doc); nothing else is machine-checkable (Codex is not in the ledger)
K, A, S25, H3, VEO, GPT, NBP, EL = ('klingai/kling-v4', 'pruna/p-video-animate', 'bytedance/seedance-2.5', 'minimax/h3',
                                    'google/veo-3.1', 'openai/gpt-image-2', 'google/nano-banana-pro', 'elevenlabs/music-v2')
CHAIN = [
    # ---- Kling 4 (silent acting / flights / stage / swarm / room shots)
    (K, ['A1'], 'tag', 'v5at_A1s_k4_t1', 'media/comp/attic5/picks.json', 'A1 pick; LOG_v5_attic'),
    (K, ['A2'], 'tag', 'v5at_A2_k4_t2', 'shots/A2.py', 'A2.py docstring: "Kling v5at_A2_k4_t2"'),
    (K, ['A3'], 'tag', 'v5at_A3b3_k4_t2', 'shots/A3.py', 'A3b pick'),
    (K, ['A4'], 'tag', 'v6at_A4_k4_t1', 'shots/A4.py', 'QA_PREVIEW_V6 s3: A4 v6 = Codex paintover + Kling v6at_A4_k4_t1 (v7 re-take v7rm_A4_k4_t1..3 pending, LOG_v7_rooms)'),
    (K, ['B2'], 'tag', 'at4_B2_ots_k4_t1', 'shots/B2.py', 'B2 OTS part (f from 24.6 s) = Kling plate'),
    (K, ['C2'], 'tag', 'at4_C2_k4_t2', 'media/comp/attic4/picks.json', 'C2 pick'),
    (K, ['C3', 'E1', 'E3', 'G1', 'G4', 'G5', 'F1', 'I4'], 'tag', 'ls4w_C3_act2', 'shots/C3.py', 'two-pass sung shots: Kling v4 acts silently, p-video-animate re-renders to the vocal stem (HANDOFF s7; ledger: ls4w_*_act*, ls4_*_kact_*, v6ls_G1_act2 are all kling-v4)'),
    (K, ['C5'], 'tag', 'at4_C5a_k4_t1', 'media/comp/attic4/picks.json', 'C5a part of spliced C5'),
    (K, ['D2'], 'tag', 's4_d2_k4a', 'tools/stage/stage4.py', 'stage4.D2_TAKE default = s4_d2_k4a (D2.py)'),
    (K, ['D4', 'D5', 'D6'], 'tag', 'v5fl_d6_R2b_t1', 'shots/D4D5D6.py', 'D4D5D6.py docstring: Kling take v5fl_d6_R2b_t1 + sw4_df_kling_t3 (s<=124)'),
    (K, ['D7'], 'tag', 's4_d7_k4a', 'shots/D7.py', 'D7 = Kling first+last, LOG_v4_stage'),
    (K, ['D8'], 'tag', 's4_d8_k4a', 'shots/D8.py', 'D8 pick k4a, LOG_v4_stage table'),
    (K, ['D9'], 'tag', 'at4_D9_k4_t1', 'shots/D9.py', 'D9.py docstring: ONE Kling v4 take at4_D9_k4_t1'),
    (K, ['E3'], 'tag', 'v6at_E3bfl_k4_t1', 'shots/E3.py', 'E3b palm fix, Kling first+last (E3.py docstring)'),
    (K, ['E4'], 'log', 'animated by kling-v4', 'shots/E4.py', 'E4.py docstring: take_kling4_t3 from the gpt-image-2 repaint'),
    (K, ['E5'], 'log', 'Kling v4 take on media/kf/v3/E5.jpg', 'shots/E5.py', 'E5.py docstring'),
    (K, ['E6'], 'log', 'Kling v4', 'shots/E6.py', 'E6.py docstring: v3 acted Kling take, room replaced'),
    (K, ['F3'], 'tag', 'at4_F3b_k4_t1', 'shots/F3b.py', 'F3b part'),
    (K, ['F3'], 'tag', 'v4bc_F3a_t2', 'work/bedcar4/picks4.json', 'F3a part'),
    (K, ['F4', 'F5', 'F6'], 'tag', 'sw4_K_kling_t2', 'work/swarm/V6/cfg.json' if os.path.exists(J('work/swarm/V6/cfg.json')) else 'docs/logs/LOG_v4_swarm.md', 'swarm plate: Kling takes sw4_K_kling_t2 / sw4_C_ext_t2 (F4F5F6a.py, LOG_v4_swarm)'),
    (K, ['G2'], 'tag', 'bk4_G2_kling4_t3', 'shots/G2.py', 'G2.py'),
    (K, ['G3'], 'tag', 'at4_G3_k4_t2', 'media/comp/attic4/picks.json', 'G3 pick'),
    (K, ['H6'], 'log', 'kling-v4 multi-keyframe take t4', 'docs/logs/LOG_v4_book.md', 'H6 = A3: Kling opening + multi-keyframe t4 + exit out_t2 (installed media/comp/H6.mp4 = v5 hold of it, LOG_v5_book)'),
    (K, ['J1'], 'tag', 'v4bc_J1_t1', 'work/bedcar4/picks4.json', 'J1 pick'),
    (K, ['J3'], 'tag', 's4_j3_k4a', 'shots/J3.py', 'J3.py stage clip'),
    (K, ['K1'], 'tag', 'v4bc_K1_t1', 'work/bedcar4/picks4.json', 'K1 room part'),
    (K, ['I1', 'K2'], 'tag', 'v4bc_I1act_t4', 'docs/spend_ledger.jsonl', 'acts for ls4w_I1_a4b / v5bk_K2a_a4b (specs notes: "two-pass: source ...I1act_t4 / K2aact_t4")'),
    (K, ['L1'], 'tag', 'v4bc_L1_t4', 'work/bedcar4/picks4.json', 'L1 pick'),
    (K, ['L2'], 'tag', 'v3bc_L2_t1', 'docs/logs/LOG_v7_rooms.md', 'L2.py (v3bc L2 t1)'),
    (K, ['L3'], 'tag', 'at4_L3_k4_t1', 'media/comp/attic4/picks.json', 'L3 pick'),
    # ---- P-Video Animate (the sung picture: re-render of the acted take to the vocal stem)
    (A, ['C3'], 'tag', 'ls4w_C3_a2s2', 'shots/C3.py', 'C3.py'),
    (A, ['D3'], 'tag', 'ls4w_D3_asrc1s1', 'shots/D3.py', 'D3.py'),
    (A, ['E1'], 'tag', 'ls4w_E1_asrc1s1', 'shots/E1.py', 'E1 pick'),
    (A, ['E3'], 'tag', 'ls4w_E3_asrc1s1', 'media/comp/lipsync6/E3a_mama_m1.mp4', 'E3a (LOG_v6_lipsync) - the sung take'),
    (A, ['F1'], 'tag', 'ls4w_F1_ahold1s1', 'work/bedcar4/picks4.json', 'F1 pick'),
    (A, ['F6'], 'tag', 'ls4w_F6b_am2r3104', 'work/bedcar4/picks4.json', 'F6b mirror shot'),
    (A, ['G1'], 'tag', 'v6ls_G1_a2s2', 'shots/G1.py', 'G1 v6 re-make'),
    (A, ['G4', 'G5'], 'tag', 'ls4w_G5_a1s2', 'media/comp/attic4/picks.json', 'G5 (Yes) + G4 Mama (pasted animate take, G4.py docstring)'),
    (A, ['I1'], 'tag', 'ls4w_I1_a4b', 'work/bedcar4/picks4.json', 'I1 pick'),
    (A, ['I3'], 'tag', 'ls4w_I3a_a2b', 'work/bedcar4/picks4.json', 'I3a part'),
    (A, ['I4'], 'tag', 'ls4w_I4_a1', 'work/bedcar4/picks4.json', 'I4 pick'),
    (A, ['J4'], 'tag', 'ls4w_J4R_a6b', 'work/bedcar4/picks4.json', 'J4 right half'),
    (A, ['K2'], 'tag', 'ls4w_K2a_a1', 'work/bedcar4/picks4.json', 'K2a part (BOOK v5 re-make v5bk_K2a_a4b)'),
    # ---- Seedance 2.5 (sung acting in one pass)
    (S25, ['B1'], 'tag', 'at4ls_B1_4', 'media/comp/attic4/picks.json', 'B1.py docstring: ONE Seedance 2.5 take'),
    (S25, ['B2'], 'tag', 'at4ls_B2_4', 'shots/B2.py', 'B2 lap part (to 24.6 s)'),
    (S25, ['D3'], 'tag', 'at4ls_D3_1', 'shots/D3.py', 'D3 act, then animate'),
    (S25, ['G5'], 'tag', 'at4ls_G5_5', 'shots/G5.py', 'G5 acting source of the animate take (actsrc5; LIPSYNC_V4)'),
    (S25, ['J4'], 'tag', 'at4ls_J4L_1', 'media/comp/attic4/picks.json', 'J4 left half (J4_1988.py)'),
    # ---- MiniMax H3
    (H3, ['D1'], 'tag', 's4_d1_h3', 'shots/D1.py', 'D1.py TAKE default s4_d1_h3 (the pick; Seedance 2.0 takes there are alternates)'),
    (H3, ['E2'], 'tag', 'bk3_E2_h3_t1', 'shots/E2.py', 'E2 troop alive'),
    (H3, ['C5'], 'tag', 'bk4_C5b_h3_t2', 'shots/C5b.py', 'C5b wind layer'),
    (H3, ['H5'], 'tag', 'bk4_H5_h3_t2', 'work/book4/H56/final_h5.py', 'H5 = h3 take t2 + RAFT interpolation (LOG_v4_book row H5)'),
    (H3, ['I2'], 'tag', 'bk3_alive_I2_h3_t1', 'shots/I2page.py', 'I2 page moves'),
    (H3, ['I3'], 'tag', 'bk3_alive_I3b_h3_t1', 'shots/I3b.py', 'I3b page moves'),
    (H3, ['K1'], 'tag', 'bk3_alive_K1_h3_t1', 'shots/K1page.py', 'K1 page moves'),
    (H3, ['K2'], 'tag', 'bk4_K2b_h3_t2', 'shots/K2b.py', 'K2b pick take 2'),
    # ---- Veo 3.1
    (VEO, ['B3'], 'tag', 'v5wd_b3_veo_r2f1', 'work/world5/b3/cfg/r2fcp.json', 'B3 = Veo take r2f1 + continuation r2c1 (LOG_v5_world l.107; cfg r2fcp = the install)'),
    # ---- images: GPT Image 2 (Codex image_gen, $0 / Cloudflare gpt-image-2)
    (GPT, ['A1'], 'side', 'media/kf/v5/A1.jpg', '', 'keyframe of the Kling take; sidecar route: codex image_gen'),
    (GPT, ['A2'], 'side', 'media/kf/v5/A2.jpg', 'shots/A2.py', 'A2 keyframe (Codex)'),
    (GPT, ['A4', 'E3'], 'side', 'media/kf/v6/E3b_ext.jpg', 'shots/E3.py', 'E3b first/last frames (Codex)'),
    (GPT, ['B1'], 'side', 'media/kf/v4/B1.jpg', 'shots/B1.py', 'B1 keyframe'),
    (GPT, ['B2'], 'side', 'media/kf/v4/B2_ots.jpg', 'shots/B2.py', 'B2 OTS keyframe'),
    (GPT, ['C2', 'C3', 'D3', 'D9', 'G3', 'G4'], 'side', 'media/kf/v4/D3.jpg', 'shots/D3.py', 'attic keyframes v4 (sidecar model: openai/gpt-image-2)'),
    (GPT, ['E4'], 'out', 'bk4_E4_repaint_c', 'shots/E4.py', 'E4 plate repainted with costume-B monkey'),
    (GPT, ['F2'], 'out', 'v3bc_kf_F2', 'shots/F2.py', 'F2 v3 keyframe (F2.py uses media/kf/v3/F2.jpg when present)'),
    (GPT, ['K2'], 'out', 'v4bc_kf_K2a_r_t1', 'shots/K2a.py', 'K2a keyframe'),
    (GPT, ['L2'], 'out', 'v3bc_kf_L2', 'shots/L2.py', 'L2 keyframe'),
    (GPT, ['B4', 'H5'], 'log', 'gpt-image-2, 3840x1280', 'design/plates/B_huaguoshan/B_cliff_run.txt', 'B_cliff_run plate (B4 slabs, H5 gorge; shots/B4.py, shots/H5.py)'),
    (GPT, ['D1', 'D2', 'D7', 'D8'], 'log', 'gpt-image-2 at 3840x2160', 'docs/logs/LOG_v4_stage.md', 'costume-B pose sheets/keyframes of the stage figure (LOG_v4_stage l.8-17)'),
    (GPT, ['D4', 'D5', 'D6'], 'log', 'all 14 images via Codex', 'docs/logs/LOG_v4_swarm.md', 'D-flight keys KD0..KD6 (Codex); v5 dolly keys repainted by Codex (LOG_v5_flight)'),
    (GPT, ['F4', 'F5', 'F6'], 'log', 'gpt-image-2 paints', 'docs/logs/LOG_v4_swarm.md', 'swarm keyframes/sprites (ledger tags sw4_*, gpt-image-2)'),
    (GPT, ['B3'], 'log', 'ONE Codex painting', 'docs/logs/LOG_v5_world.md', 'B3 Veo take starts from one Codex painting'),
    (GPT, ['H6'], 'log', 'all 9 H6R keys via Codex', 'docs/logs/LOG_v4_book.md', 'H6 multi-keyframe keys (Codex)'),
    # ---- images: Nano Banana Pro (plates and pages)
    (NBP, ['C4', 'C6', 'C5'], 'side', 'design/plates/B_huaguoshan/B_egg.png', 'shots/C4.py', 'the egg plate (C4 egg alone, C6, C5b)'),
    (NBP, ['C1', 'C2'], 'side', 'design/plates/B_huaguoshan/B_stone.png', 'shots/C1.py', 'the stone plate'),
    (NBP, ['E2'], 'side', 'design/plates/C_elements/C_troop_plate.png', '', 'troop plate = first frame of the H3 take'),
    (NBP, ['J2', 'J3', 'J5'], 'side', 'design/plates/D_heaven/D_heaven_mid.png', 'shots/J2.py', 'blue-green heaven plate (J2, J3; the range of J5)'),
    (NBP, ['I2'], 'side', 'media/kf/I2.jpg', 'shots/I2.py', 'I2 page painting'),
    # ---- sound: ElevenLabs Music v2 (foley sources); checked against docs/sound_cues_v3d.json below
]
BEHIND_TXT = {   # name -> (shots/uses, evidence file that must contain `needle`, needle, source note)
    'BS-RoFormer': ('every sung shot (vocal stem cued the lip-sync); lyric/cue timing', 'tools/audio/stems.py', 'BS-RoFormer ep_317', 'tools/audio/stems.py; work/stems/vocals_v4.wav (yes_shift_v4.py: song = vocals + instrumental) feeds tools/gen/lipsync_v4.py'),
    'MMS-FA': ('word timing of the lyric layer, roomcal and sound cues', 'tools/audio/build_timing.py', 'MMS', 'tools/audio/align.py -> fuse.py -> analysis/timing.json -> tools/cut/lyrics.py; Whisper large-v3 is "cross-check only" (asr_whisper.py)'),
    'Beat This!': ('beat grid the cuts and cues sit on', 'tools/audio/build_timing.py', 'beat_this', 'tools/audio/beat_this_run.py; build_timing.py "Beats: beat_this + snap to drum onsets"'),
    'Demucs': ('drums/bass/other stems for the onset and event map', 'tools/audio/stems.py', 'htdemucs_ft', 'tools/audio/stems.py -> onsets.py/events.py -> timing.json'),
    'Depth Anything V2': ('B4 (relief cards), D4-D6 flight (depth-reprojected guide keys)', 'tools/flight5/dolly.py', 'Depth-Anything-V2-Large', 'tools/world/prep.py (B4), tools/flight5/dolly.py (D6; HANDOFF s7)'),
    'RAFT': ('H5 (flow interpolation of the H3 take, 72 -> 84 f)', 'work/book4/H56/interp.py', 'raft_large', 'work/book4/H56/final_h5.py imports interp.py; LOG_v4_book row H5'),
    'BiRefNet': ('E6 (figure matte over the swapped room)', 'work/attic4/e6_birefnet.py', 'ZhengPeng7/BiRefNet', 'shots/E6.py docstring; media/comp/attic4/E6_bgswap.mp4'),
    'SAM 2': ('J3 (the Monkey King\'s body matte: SAM 2.1 video on the keyed store\'s frames)', 'work/book7/j3r2/sam.py', 'sam2.1-hiera-large', 'LOG_v7_book "ROUND 2" (J3 hem): body matte -> work/ink_clips/s4_j3_k4a_body -> shots/J3.py; master J3 uses it (LOG_v7_master)'),
    'Topaz Gigapixel': ('J4 (upscales the source take in the 1080p master)', 'docs/spend_ledger.jsonl', 'topaz/gigapixel-high-fidelity-3', 'ledger tags v7ms_J4R_gigapx, v7ms_J4L_gigapx, v7ms_J4*seq*_gp (LOG_v7_master "Gigapixel"); route approved by the lead 20 Nov for the master'),
    'MediaPipe': ('lip-sync offsets (C3 picture delayed 2 f from the landmark pass)', 'tools/review/ls6_offset.py', 'mediapipe', 'LOG_v6_lipsync "Offset-only pass" table; also tools/review/lipsync_gate.py (v4 gate)'),
}
SUNG = ['B1', 'B2', 'C3', 'D3', 'E1', 'E3', 'F1', 'F6', 'G1', 'G4', 'G5', 'I1', 'I3', 'I4', 'J4', 'K2']   # the 16 singing shots (QA_PREVIEW_V6)
BEHIND_SHOTS = {'BS-RoFormer': SUNG, 'Depth Anything V2': ['B4', 'D4', 'D5', 'D6'], 'RAFT': ['H5'], 'BiRefNet': ['E6'], 'SAM 2': ['J3'], 'Topaz Gigapixel': ['J4'], 'MediaPipe': ['C3']}   # MMS-FA, Beat This!, Demucs: timing map, all shots
HAND = {
    'GPT Image 2': 'most of the film: room keyframes (Codex image_gen and Cloudflare gpt-image-2), costume-B stage figure, swarm, D-flight keys, B_cliff_run cliff plate',
    'Nano Banana Pro': 'plates: the egg (C4 C5b C6), the stone (C1 C2), the troop (E2), the blue-green heaven (J2 J3 J5), I2 page',
}

def where_has(where, needle):
    p = J(where)
    if not os.path.exists(p): return False
    if os.path.isdir(p): return False
    if p.endswith('.mp4'): return True      # comp files cannot be grepped; presence is the evidence
    return needle in open(p, errors='ignore').read()

def verify(row):
    m, shots, kind, ref, where, cite = row
    if kind == 'tag':
        got = model_of_tag(ref)
        if got != m: return f'ledger model of {ref} = {got}, expected {m}'
        if not where_has(where, ref): return f'{ref} not found in {where}'
    elif kind == 'out':        # tag's model must match and one of its output paths must be named in `where`
        if model_of_tag(ref) != m: return f'ledger model of {ref} = {model_of_tag(ref)}, expected {m}'
        if not any(where_has(where, o) or where_has(where, os.path.basename(o)) for o in OUT.get(ref, [])): return f'no output of {ref} {OUT.get(ref)} named in {where}'
    elif kind == 'side':
        if not os.path.exists(J(ref)): return f'{ref} missing'
        got = sidecar_model(ref)
        want = 'codex' if m == GPT and got == 'codex' else m
        if got not in (m, 'codex') or (m != GPT and got != m): return f'sidecar of {ref} says {got}, expected {m}'
        if where and not where_has(where, os.path.basename(ref)) and not where_has(where, ref): return f'{ref} not named in {where}'
    elif kind == 'log':
        if not where_has(where, ref): return f'text {ref!r} not found in {where}'
    return None

# --------------------------------------------------------------------------------------------- automatic walk
SPL = {'C5': ['C5a', 'C5b'], 'D2': ['D2', 'D2d'], 'F3': ['F3a', 'F3b'], 'F4': ['F4', 'F4a', 'F4b', 'F4F5F6a'], 'F5': ['F5', 'F4F5F6a'],
       'F6': ['F6a', 'F6b', 'F4F5F6a'], 'I2': ['I2page', 'I2'], 'I3': ['I3a', 'I3b'], 'K2': ['K2a', 'K2b'], 'L3': ['L2b', 'L3'],
       'D4': ['D4', 'D4D5D6'], 'D5': ['D5', 'D4D5D6'], 'D6': ['D6', 'D4D5D6'], 'G6': ['G5'], 'K1': ['K1', 'K1page']}
FPAT = re.compile(r'[\w./\-]*[\w\-]+\.(?:mp4|jpg|png)')
WPAT = re.compile(r'[A-Za-z0-9_]{5,}')
def _toks(txt):
    out = set()
    for m in FPAT.finditer(txt):
        b = os.path.basename(m.group(0))
        if b in FILE: out.add(FILE[b])
    for w in set(WPAT.findall(txt)):
        mm = TAG.get(w)
        if mm and len(mm) == 1: out |= mm
    return out
def _walk(path, seen, depth=0):
    base = os.path.basename(path)
    if path in seen or not os.path.isfile(J(path)) or depth > 3 or base.startswith(('_attic', 'faces_lib', 'puppet_lib')): return set()
    seen.add(path); txt = open(J(path), errors='ignore').read(); out = _toks(txt)
    for m in re.finditer(r'from (shots(?:\.\w+)?|tools\.stage\.\w+) import ([\w, *]+)|from (shots\.\w+) import', txt):
        mod = m.group(3) or (m.group(1) if m.group(1).startswith('tools') else None)
        if mod: out |= _walk(mod.replace('.', '/') + '.py', seen, depth + 1)
        elif m.group(1) == 'shots':
            for n in m.group(2).replace(' ', '').split(','): out |= _walk(f'shots/{n}.py', seen, depth + 1)
    return out
def walk_shot(i):
    seen, o = set(), set()
    parts = SPL.get(i, [i])
    for s in parts: o |= _walk(f'shots/{s}.py', seen)
    for pf in ['media/comp/attic3/picks.json', 'media/comp/attic4/picks.json', 'media/comp/attic5/picks.json', 'media/comp/attic6/picks.json', 'work/bedcar4/picks4.json']:
        if os.path.exists(J(pf)):
            d = json.load(open(J(pf)))
            for k in parts + [i]:
                for kk in (k, 'ots_' + k):
                    if kk in d: o |= _toks(json.dumps(d[kk]))
    return o

# --------------------------------------------------------------------------------------------- sound
def sound_chain():
    cues = json.load(open(J('docs/sound_cues_v3d.json')))['cues']
    used = collections.defaultdict(set)
    for c in cues: used[c['src']].add(c['shot'])
    gen, syn = {}, []
    for src in used:
        tx = J('media/sound/sfx', src + '.txt')
        t = open(tx).read() if os.path.exists(tx) else ''
        (gen.__setitem__(src, sorted(used[src])) if 'elevenlabs/music-v2' in t else syn.append(src))
    return gen, sorted(syn)

# --------------------------------------------------------------------------------------------- main
def main():
    ids = [s['id'] for s in json.load(open(J('docs/shots.json')))['shots']]
    walkd = {i: sorted({NAMES.get(m, m) for m in walk_shot(i)}) for i in ids}
    ev = collections.OrderedDict(); fails = []
    for row in CHAIN:
        m, shots, kind, ref, where, cite = row
        err = verify(row)
        disp = NAMES[m]
        if err: fails.append((disp, shots, ref, err)); continue
        e = ev.setdefault(disp, {'shots': set(), 'uses': HAND.get(disp, ''), 'source': []})
        e['shots'].update(shots); e['source'].append(f'{ref} in {where} ({cite})')
    gen, syn = sound_chain()
    gshots = sorted({s for v in gen.values() for s in v})
    ev['ElevenLabs Music v2'] = {'shots': set(gshots), 'uses': 'generated foley sources (elevenlabs/music-v2, prompts "sound effects only"): ' + ', '.join(sorted(gen)) + f' = {len(gen)} of {len(gen)+len(syn)} cue sources in mix_v3d; the other {len(syn)} are synthesised in numpy (tools/audio/sfx/sounds.py), no model',
                                 'source': ['docs/sound_cues_v3d.json (cue -> src) + media/sound/sfx/<src>.txt ("elevenlabs/music-v2") + tools/audio/sfx/gen_sources.py; ledger tags cm_sfx_* (29 rows); docs/SOUND.md']}
    for name, (uses, where, needle, src) in BEHIND_TXT.items():
        if where_has(where, needle): ev[name] = {'shots': set(BEHIND_SHOTS.get(name, ids)), 'uses': uses, 'source': [src]}
        else: fails.append((name, [], needle, f'{needle!r} not in {where}'))
    ev['Sonnet 5.5'] = {'shots': {'F3', 'K1', 'J1', 'I4', 'I3', 'F1', 'K2', 'J4', 'L1', 'F6', 'I1', 'F4', 'F5', 'B2', 'B4', 'J5', 'C3'},
        'uses': 'subagents wrote comps and tools that are in the cut: BED+CAR v4 COMP_A/COMP_J1/COMP_B/COMP_C/COMP_I1 (F3a K1 J1 I4 I3a F1 F1_alt K2a J4 split L1 F6b I1); SWARM VCOMP (tools/swarm4/vcomp.py: F4-F6a comp), KEEP/FIRSTBATCH (tools/flight5/keep.py: F4 batch); WORLD B2_PAGE (shots/_b2page.py), B4_EDGES, J5_RANGE; BOOK J4PAGE/K1PAGE (J4, K1 page prints); LANDMARK (C3 offset); CUT-prep (build scripts, LOG_v5_cut/v6_cut)',
        'source': ['docs/logs/LOG_v4_bedcar.md l.73-80', 'docs/logs/LOG_v4_swarm.md l.136', 'docs/logs/LOG_v5_flight.md l.33', 'docs/logs/LOG_v6_flight.md l.39', 'docs/logs/LOG_v5_world.md l.26-32', 'docs/logs/LOG_v6_book.md l.32-38', 'docs/logs/LOG_v6_lipsync.md l.74-80', 'docs/logs/LOG_v6_cut.md']}
    ev['Opus 5.5'] = {'shots': set(ids), 'uses': 'team leads of every pass (LOG_v4..v7 "Team lead: Claude (Opus 5.5)"); engines and comps for the procedural/ink shots (B4 B5 C1 C4 C6 D1 D4 D5 H5 H6 K3 K4 K5 ...)', 'source': ['docs/logs/LOG_v6_lipsync.md', 'docs/logs/LOG_v7_book.md', 'docs/logs/LOG_v7_rooms.md', 'docs/logs/LOG_v7_flight.md', 'docs/logs/LOG_v7_master.md']}
    for k in ev: ev[k]['shots'] = sorted(ev[k]['shots'], key=lambda s: ids.index(s) if s in ids else 999)

    def amount(name): return sum(s['frames'] for s in json.load(open(J('docs/shots.json')))['shots'] if s['id'] in set(ev[name]['shots']))
    order = lambda names: sorted(names, key=lambda n: -amount(n))
    groups = [
        {'key': 'claude', 'label': '', 'names': [n for n in ['Opus 5.5', 'Sonnet 5.5'] if n in ev]},
        {'key': 'video', 'label': 'video', 'names': order([n for n in ['Kling 4', 'P-Video Animate', 'Seedance 2.5', 'MiniMax H3', 'Veo 3.1'] if n in ev])},
        {'key': 'image', 'label': 'image', 'names': order([n for n in ['GPT Image 2', 'Nano Banana Pro'] if n in ev])},
        {'key': 'sound', 'label': 'sound', 'names': [n for n in ['ElevenLabs Music v2'] if n in ev]},
        {'key': 'behind', 'label': 'behind the picture', 'names': [n for n in ['BS-RoFormer', 'MMS-FA', 'Beat This!', 'Demucs', 'Depth Anything V2', 'RAFT', 'BiRefNet', 'SAM 2', 'Topaz Gigapixel', 'MediaPipe'] if n in ev]},
    ]
    not_credited = {
        'Seedance 2.0': 'bake-off/alternate only: D1 (s4_d1_sd20a/b/c), D2 (s3_d2_sd20), C5b, H5/H6, E4 takes lost to H3 / Kling / procedural; no pick reaches a comp',
        'P-Video Avatar': 'lip-sync bake-off (0/6 as picture, LIPSYNC_V4); only face-lag gate files',
        'Seedance 2.0 Mini, Veed Fabric, Gemini Omni': 'lip-sync bake-off (ls3_*), not picked',
        'Runway Aleph 2': 'swarm candidate B, failed 3x (7005 billing), nothing rendered (LOG_v4_swarm l.145)',
        'Veo 3.1 (other takes)': 'only B3 reaches the cut',
        'Kling v3 / v3 Omni / Image, Vidu Q3, Wan 2.7, HappyHorse, Hailuo 2.3, LTX 2.5, PixVerse v6, MiniMax H3 Lite/Highspeed/Max': 'VIDEO_BAKEOFF.md and LOOK_BAKEOFF.md only (tags vb_, look_)',
        'Seedream 5, Qwen Image 3, Krea 3, Recraft V4, FLUX 2 Max, Grok Imagine': 'look bake-off (look_*) and plates/sheets: Seedream D6_palm plate and v3 monkey pose sheets only in superseded v3 stage scripts (D6 is now the Kling flight); Qwen B_cliff_mid_v3_bare only via shots/_tong.py (old D4, replaced by the flight) and B_master as style reference. See uncertain',
        'Whisper large-v3, Parakeet etc.': 'Whisper is a cross-check only ("never as timing authority", asr_whisper.py); not credited, unlike holdfire',
        'OpenCV DIS / Lucas-Kanade optical flow': 'algorithms, not models; used for B2 page, B3 retime, D5 anchoring (flow tracking)',
        'Haiku 5.5': 'no log shows a Haiku agent producing anything in the cut (only generic "Sonnet/Haiku" in plans)',
        'Codex (GPT, the coding model)': 'only ran image_gen (credited as GPT Image 2); no log shows it writing code or comps that are in the cut',
        'Suno': 'the song, credited separately on leaf 1',
    }
    uncertain = [
        'Sonnet 5.5: the logs say "Sonnet" without a version number; the agents of v4-v6 may have been an earlier Sonnet. Lead decides whether to print 5.5.',
        'MediaPipe: its measurements chose C3\'s 2-frame delay (LANDMARK pass) and gated the v4 lip-sync takes, but no pixel of the cut comes from it. The holdfire precedent credits the same role.',
        'Demucs / Beat This! / MMS-FA / BS-RoFormer feed analysis/timing_v4.json (lyric layer, roomcal, cue times, cut beats) and the vocal stem cued the lip-sync; their output is timing, not pixels or audio. Trim the list if it is too long.',
        'Pending (v7, unfinished): A4 re-take v7rm_A4_k4_t1..3 (Kling 4, already credited); white-cat inpaint = Codex image edits (GPT Image 2, already credited) composited by shots/_cat7.py; MASTER upscaler: LOG_v7_master plans one hosted FLUX Video Upscale job (<= $3, tag v7ms_) and a local GPU super-resolution A/B: NOT decided, docs/MASTER.md does not exist yet. If a 1080p master uses an upscaler model, add it to "behind" (holdfire credited FLUX Video Upscale and P-Image Upscale).',
        'P-Image Upscale: ledger tag char_upscale (8 rows) upscaled character sheets incl. mama_B_expressions.jpg, whose head J2 keys as a pale-ink head for ~10 frames; not traced to a comp pixel, left out.',
        'Qwen Image 3: design/plates/B_huaguoshan/B_master.png (qwen) is the "hand" reference of tools/world/plates.py and the plate of tools/stage/stage.py; B_cliff_mid_v3_bare (qwen) feeds shots/_tong.py (old D4). Not closed to a shot in the cut; left out.',
        'GPT Image 2 vs Codex: Codex built-in image_gen is not in the ledger; the sidecars say "route: codex image_gen". The task brief equates it with gpt-image-2; confirm the name Codex actually reports.',
        'H5: shots/H5.py is the procedural candidate A; media/comp/H5.mp4 (md5 not equal to any _cand) was installed by work/book4/H56/final_h5.py = MiniMax H3 take + RAFT (LOG_v4_book row H5, 20:28). If H5 is re-installed from H5.py the H3/RAFT credit for H5 falls away (H3 and RAFT remain credited via D1/E2/C5b/I2/I3/K1/K2b ... only H3).',
        'Per-shot Kling/Animate/Seedance act-source of E1, F1, I3a, I4, J4R ("actsrc"/"a1"): the acted first pass is inferred Kling v4 from the ls4w_*_act* ledger rows and LIPSYNC_V4; Seedance 2.5 as acting source is certain for B1, B2 lap, D3, G5, J4L.',
        'F4-F6: the Kling swarm plate is certain (F4F5F6a.py, sw4 takes); keyframe model of the swarm (GPT Image 2 via Codex/Cloudflare) is from LOG_v4_swarm text, not a sidecar.',
    ]
    # the page's words-and-music block, the director's wording (REVISION_V7 §3.3; her 19 Nov notes: one page, and
    # "Chinese subtitles proofread by: ..."), *...* = italic title, one entry per logical line. ARTIST / PROOFREADERS: env.
    # shots/CREDITS.py typesets these and refuses to render if its rows differ from this list.
    page_words = ['CHAOS MONKEY', '混沌猴', 'Music and lyrics by ' + os.environ.get('ARTIST', 'ARTIST'),
                  'adapted from poems in her *Spaces Left Blank* trilogy: *Chaos Monkey*, *一通百通*, and *Gather*',
                  'with assistance from Fable 5.2', 'Arrangement by Suno',
                  'Chinese subtitles proofread by: ' + os.environ.get('PROOFREADERS', 'PROOFREADER A, PROOFREADER B')]
    out = {'page_words': page_words, 'animated_by': 'Fable 5.2', 'groups': groups,
           'evidence': {k: {'shots': v['shots'], 'uses': v['uses'], 'source': '; '.join(v['source'])[:1500]} for k, v in ev.items()},
           'not_credited': not_credited, 'uncertain': uncertain, 'walk': walkd}
    # print
    print(f'{"model":22s} {"shots":>5s} {"frames":>6s}  uses')
    for g in groups:
        for n in g['names']:
            print(f'{n:22s} {len(ev[n]["shots"]):5d} {amount(n):6d}  {ev[n]["uses"][:90]}')
    print('\nwalk vs table (models the automatic walk found in a shot that the table does not carry for that shot):')
    byshot = collections.defaultdict(set)
    for n, v in ev.items():
        for s in v['shots']: byshot[s].add(n)
    for i in ids:
        extra = [m for m in walkd[i] if m not in byshot[i] and m in NAMES.values()]
        if extra: print(f'  {i}: walk also names {extra}')
    for f in fails: print('FAIL', f)
    if not CHECK_ONLY:
        os.makedirs(J('design/text'), exist_ok=True)
        json.dump(out, open(J('design/text/credits.json'), 'w'), indent=1, ensure_ascii=False)
        print('\nwrote design/text/credits.json')
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
