#!/usr/bin/env python3
"""Feature-track continuity check (rigid-world / no re-placement).
usage: flowtrack.py VIDEO [VIDEO ...] --out DIR [--name X] [--mask PNG] [--start N --end N] [--viz]
--mask: PNG at any size, WHITE pixels are excluded (e.g. typeset overlay). --name only valid with one video.
Python: /home/jade/Documents/video-toolkit/.venv/bin/python"""
import argparse, json, os, sys
import numpy as np, cv2
from scipy.spatial import cKDTree

W, H = 960, 540
BORDER = 6
CELL = 32
FB_MAX = 1.0
LK = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
# thresholds (calibrated, see notes)
JUMP_ACC_ABS, JUMP_ACC_REL, JUMP_RES, JUMP_REL = 2.0, 0.35, 2.0, 2.0
SPIKE_X, LOST_FLOOR, PHOTO_FLOOR = 3.0, 0.25, 8.0
JUMP_RATE, JUMP_MIN, F_DIP, MIN_LIVE = 0.05, 15, 0.40, 150
PAIR_GAP = 6

def read_frames(path, start, end):
    cap = cv2.VideoCapture(path); out = []; i = 0
    while True:
        ok, f = cap.read()
        if not ok: break
        if i >= start and (end is None or i <= end):
            if f.shape[1] != W or f.shape[0] != H: f = cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA)
            out.append(f)
        i += 1
    cap.release(); return out

def load_mask(p):
    if not p: return None
    m = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    m = cv2.resize(m, (W, H), interpolation=cv2.INTER_NEAREST)
    return (m < 128).astype(np.uint8) * 255  # 255 = valid

def track(grays, valid):
    """returns P (ntrack,nf,2) NaN-filled, end_frame (last alive frame), reason (0 end,1 fb,2 border)"""
    nf = len(grays)
    tracks = []  # dict start, pts list
    live = []    # indices into tracks
    cur = np.zeros((0, 2), np.float32)
    reason = []; 
    lost_fb_frame = []  # (frame, track)
    for t in range(nf):
        g = grays[t]
        if t > 0 and len(live):
            p1, st, _ = cv2.calcOpticalFlowPyrLK(grays[t-1], g, cur.reshape(-1,1,2), None, **LK)
            p0, st2, _ = cv2.calcOpticalFlowPyrLK(g, grays[t-1], p1, None, **LK)
            p1 = p1.reshape(-1,2); p0 = p0.reshape(-1,2)
            fb = np.linalg.norm(p0 - cur, axis=1)
            ok = (st.ravel() == 1) & (st2.ravel() == 1) & (fb <= FB_MAX)
            inb = (p1[:,0] >= BORDER) & (p1[:,0] < W-BORDER) & (p1[:,1] >= BORDER) & (p1[:,1] < H-BORDER)
            if valid is not None:
                xi = np.clip(p1[:,0].astype(int),0,W-1); yi = np.clip(p1[:,1].astype(int),0,H-1)
                inb &= valid[yi, xi] > 0
            newlive = []; newcur = []
            for k, ti in enumerate(live):
                if ok[k] and inb[k]:
                    tracks[ti]['pts'].append(p1[k]); newlive.append(ti); newcur.append(p1[k])
                else:
                    tracks[ti]['reason'] = 2 if (ok[k] and not inb[k]) else 1
                    # a track whose last-frame position is near border and failed also counts as border exit
                    q = cur[k]
                    if not ok[k] and (q[0] < BORDER+20 or q[0] > W-BORDER-20 or q[1] < BORDER+20 or q[1] > H-BORDER-20):
                        tracks[ti]['reason'] = 2
            live = newlive; cur = np.array(newcur, np.float32).reshape(-1,2)
        # seed
        occ = np.zeros((H, W), np.uint8)
        occ[:] = 255 if valid is None else valid
        occ[:BORDER] = 0; occ[-BORDER:] = 0; occ[:, :BORDER] = 0; occ[:, -BORDER:] = 0
        cellfull = np.zeros((H//CELL+1, W//CELL+1), bool)
        for q in cur:
            cellfull[int(q[1])//CELL, int(q[0])//CELL] = True
            cv2.circle(occ, (int(q[0]), int(q[1])), 8, 0, -1)
        for cy in range(cellfull.shape[0]):
            for cx in range(cellfull.shape[1]):
                if cellfull[cy, cx]: occ[cy*CELL:(cy+1)*CELL, cx*CELL:(cx+1)*CELL] = 0
        c = cv2.goodFeaturesToTrack(g, 800, 0.01, 8, mask=occ, blockSize=5)
        if c is not None:
            for q in c.reshape(-1,2):
                tracks.append(dict(start=t, pts=[q.astype(np.float32)], reason=0))
                live.append(len(tracks)-1)
            cur = np.array([tracks[i]['pts'][-1] for i in live], np.float32).reshape(-1,2)
    nt = len(tracks)
    P = np.full((nt, nf, 2), np.nan, np.float32)
    end = np.zeros(nt, int); rs = np.zeros(nt, int)
    for i, tr in enumerate(tracks):
        n = len(tr['pts']); P[i, tr['start']:tr['start']+n] = np.array(tr['pts'])
        end[i] = tr['start']+n-1; rs[i] = tr['reason']
    return P, end, rs

def analyse(P, end, rs, grays, valid):
    nt, nf, _ = P.shape
    start = np.array([np.argmax(~np.isnan(P[i,:,0])) for i in range(nt)])
    length = end - start + 1
    # drop single-point tracks (useless) from stats
    # screen-fixed (grain) tracks
    D = np.diff(P, axis=1)  # (nt, nf-1, 2): D[:,t-1] = p_t - p_{t-1}
    sp = np.linalg.norm(D, axis=2)
    scene_med = float(np.nanmedian(sp)) if np.isfinite(sp).any() else 0.0
    static = np.zeros(nt, bool)
    if scene_med > 1.0:
        for i in range(nt):
            if length[i] >= 8:
                static[i] = np.nanmedian(sp[i]) < 0.05
    keep = ~static & (length >= 2)
    n_static = int(static.sum())
    P = P[keep]; end = end[keep]; rs = rs[keep]; start = start[keep]; length = length[keep]
    nt = len(P); D = np.diff(P, axis=1)
    live = np.sum(~np.isnan(P[:,:,0]), axis=0)
    # lost fraction at frame t: tracks alive t-1, ended at t-1 by fb
    lost = np.zeros(nf); 
    for t in range(1, nf):
        alive_prev = live[t-1]
        n_fb = np.sum((end == t-1) & (rs == 1))
        lost[t] = n_fb / alive_prev if alive_prev > 0 else 0
    # jumps
    jumps = np.zeros(nf, int); jmask = []  # list (track, frame)
    medacc = np.zeros(nf)
    for t in range(2, nf):
        d1 = D[:, t-1]; d0 = D[:, t-2]
        v = ~np.isnan(d1[:,0])
        idx = np.where(v)[0]
        if len(idx) < 12: continue
        pos = P[idx, t]; dd = d1[idx]
        tree = cKDTree(pos)
        k = min(9, len(idx))
        _, nn = tree.query(pos, k=k)
        nn = nn[:, 1:]
        med = np.median(dd[nn], axis=1)  # neighbour median displacement
        resid = np.linalg.norm(dd - med, axis=1)
        have0 = ~np.isnan(d0[idx,0])
        acc = np.linalg.norm(dd - d0[idx], axis=1)
        speed = np.linalg.norm(dd, axis=1)
        medacc[t] = np.median(acc[have0]) if have0.any() else 0
        # neighbour-relative change of motion between t-1 and t (cancels steady parallax at depth edges)
        dd0 = d0[idx]; nb0 = dd0[nn]
        med0 = np.nanmedian(np.where(np.isnan(nb0), np.nan, nb0), axis=1) if True else None
        rel = np.linalg.norm((dd - med) - (dd0 - med0), axis=1)
        rel = np.where(np.isnan(rel), 0, rel)
        isj = have0 & (acc > np.maximum(JUMP_ACC_ABS, JUMP_ACC_REL*speed)) & (resid > JUMP_RES) & (rel > JUMP_REL)
        jumps[t] = int(isj.sum())
        for i in idx[isj]: jmask.append((int(i), t))
    # photometric residual
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    photo = np.zeros(nf); M = 40
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    for t in range(nf-1):
        fl = dis.calc(grays[t], grays[t+1], None)
        wrp = cv2.remap(grays[t+1], gx+fl[...,0], gy+fl[...,1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        r = np.abs(wrp.astype(np.float32) - grays[t].astype(np.float32))[M:-M, M:-M]
        if valid is not None:
            vv = valid[M:-M, M:-M] > 0; r = r[vv] if vv.any() else r
        photo[t+1] = float(r.mean())   # residual of transition (t -> t+1) stored at t+1
    # F inlier
    finl = np.full(nf, np.nan)
    for t in range(0, nf-PAIR_GAP):
        a = P[:, t]; b = P[:, t+PAIR_GAP]
        c = ~np.isnan(a[:,0]) & ~np.isnan(b[:,0])
        if c.sum() < 30: continue
        pa = a[c]; pb = b[c]
        if np.median(np.linalg.norm(pb-pa, axis=1)) < 0.5: continue
        F, m = cv2.findFundamentalMat(pa, pb, cv2.FM_RANSAC, 1.0, 0.999, 2000)
        if m is None: continue
        finl[t+PAIR_GAP] = float(m.sum()) / c.sum()   # stored at frame t+6
    # flags
    def spike(x, floor, skip0=1):
        v = x[skip0:]; med = np.median(v[v > 0]) if (v > 0).any() else 0
        return [int(i) for i in range(skip0, len(x)) if x[i] > SPIKE_X*med and x[i] > floor], med
    lostg = np.where(np.concatenate([[0], live[:-1]]) >= MIN_LIVE, lost, 0.0)  # ignore when texture vanished (fade/mist)
    fl_lost, med_lost = spike(lostg, LOST_FLOOR)
    low_live = [int(i) for i in range(nf) if live[i] < MIN_LIVE]
    fl_photo, med_photo = spike(photo, PHOTO_FLOOR)
    rate = jumps / np.maximum(live, 1)
    fl_jump = [int(i) for i in range(nf) if rate[i] > JUMP_RATE and jumps[i] >= JUMP_MIN and live[i] >= MIN_LIVE]
    fl_F = [int(i) for i in range(nf) if not np.isnan(finl[i]) and finl[i] < F_DIP]
    tf = int(length.sum())
    fv = finl[~np.isnan(finl)]
    s = dict(n_frames=nf, n_tracks=nt, n_static_dropped=n_static, scene_motion_px=scene_med,
             median_track_len=float(np.median(length)), track_frames=tf,
             jumps_total=int(jumps.sum()), jumps_per_1000=1000.0*float(jumps.sum())/max(tf,1),
             max_lost=float(lost.max()), median_lost=float(np.median(lost[1:])),
             median_photo=float(med_photo), max_photo=float(photo.max()),
             flagged_lost=fl_lost, flagged_photo=fl_photo, flagged_jump=fl_jump, low_live_frames=low_live, flagged_Fdip=fl_F,
             max_jump_rate=float(rate.max()), mean_live=float(live.mean()), low_texture_warning=bool(live.mean() < MIN_LIVE),
             flagged_frames=sorted(set(fl_lost+fl_photo+fl_jump)),
             median_F=float(np.median(fv)) if len(fv) else None, min_F=float(fv.min()) if len(fv) else None,
             jump_frames_top=[int(i) for i in np.argsort(-jumps)[:8] if jumps[i] > 0])
    arrays = dict(live=live.tolist(), lost=lost.tolist(), photo=photo.tolist(), F=[None if np.isnan(x) else float(x) for x in finl],
                  jumps=jumps.tolist(), median_acc=medacc.tolist())
    return s, arrays, P, jmask

def plot(s, a, path, name, f0):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    x = np.arange(s['n_frames']) + f0
    fig, ax = plt.subplots(5, 1, figsize=(11, 10), sharex=True)
    ax[0].plot(x, a['live']); ax[0].set_ylabel('live tracks')
    ax[1].plot(x, a['lost']); ax[1].set_ylabel('FB-lost fraction')
    ax[2].plot(x, a['photo']); ax[2].set_ylabel('photometric resid')
    F = np.array([np.nan if v is None else v for v in a['F']]); ax[3].plot(x, F, '.-'); ax[3].set_ylabel('F inlier (t-6,t)'); ax[3].set_ylim(0, 1.02)
    ax[4].bar(x, a['jumps'], color='crimson'); ax[4].set_ylabel('jumps/frame')
    for fr in s['flagged_lost']: ax[1].axvline(fr+f0, color='orange', alpha=.6)
    for fr in s['flagged_jump']: ax[4].axvline(fr+f0, color='orange', alpha=.6)
    for fr in s['flagged_photo']: ax[2].axvline(fr+f0, color='orange', alpha=.6)
    ax[4].set_xlabel('frame')
    fig.suptitle('%s  jumps/1000=%.2f  flagged=%s  F med/min=%s/%s' % (name, s['jumps_per_1000'], s['flagged_frames'],
        None if s['median_F'] is None else round(s['median_F'],2), None if s['min_F'] is None else round(s['min_F'],2)), fontsize=9)
    fig.tight_layout(); fig.savefig(path, dpi=90); plt.close(fig)

def viz(frames, P, jmask, path):
    import av
    nf = len(frames); jm = {}
    for i, t in jmask: jm.setdefault(t, []).append(i)
    c = av.open(path, 'w'); st = c.add_stream('libx264', rate=24); st.width = W; st.height = H; st.pix_fmt = 'yuv420p'
    for t in range(nf):
        im = frames[t].copy(); js = set(jm.get(t, []))
        for i in range(len(P)):
            if np.isnan(P[i, t, 0]): continue
            t0 = max(0, t-6); seg = P[i, t0:t+1]; seg = seg[~np.isnan(seg[:,0])]
            col = (0, 0, 255) if i in js else (0, 255, 0)
            if len(seg) > 1: cv2.polylines(im, [seg.astype(np.int32).reshape(-1,1,2)], False, col, 1)
            if i in js: cv2.circle(im, (int(P[i,t,0]), int(P[i,t,1])), 6, (0,0,255), 2)
        for pk in st.encode(av.VideoFrame.from_ndarray(im, format="bgr24")): c.mux(pk)
    for pk in st.encode(): c.mux(pk)
    c.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('videos', nargs='+'); ap.add_argument('--out', required=True); ap.add_argument('--name')
    ap.add_argument('--mask'); ap.add_argument('--start', type=int, default=0); ap.add_argument('--end', type=int)
    ap.add_argument('--viz', action='store_true')
    o = ap.parse_args(); os.makedirs(o.out, exist_ok=True)
    valid = load_mask(o.mask)
    for v in o.videos:
        name = o.name if (o.name and len(o.videos) == 1) else os.path.splitext(os.path.basename(v))[0]
        frames = read_frames(v, o.start, o.end)
        if len(frames) < 10: print(name, 'too few frames'); continue
        grays = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in frames]
        P, end, rs = track(grays, valid)
        s, a, P2, jm = analyse(P, end, rs, grays, valid)
        s.update(name=name, video=v, start=o.start)
        base = os.path.join(o.out, name + '_flow')
        json.dump(dict(summary=s, per_frame=a), open(base + '.json', 'w'))
        plot(s, a, base + '.png', name, o.start)
        if o.viz: viz(frames, P2, jm, base + '_viz.mp4')
        print('%s: %df tracks=%d medlen=%.0f static_dropped=%d jumps=%d (%.2f/1000) lostmax=%.3f photo_max=%.2f(med %.2f) jumprate_max=%.3f flagged=%s Fdip=%s F med=%s min=%s%s' % (
            name, s['n_frames'], s['n_tracks'], s['median_track_len'], s['n_static_dropped'], s['jumps_total'], s['jumps_per_1000'],
            s['max_lost'], s['max_photo'], s['median_photo'], s['max_jump_rate'], s['flagged_frames'], s['flagged_Fdip'],
            None if s['median_F'] is None else round(s['median_F'],3), None if s['min_F'] is None else round(s['min_F'],3), '  [LOW TEXTURE: unreliable]' if s['low_texture_warning'] else ''))

if __name__ == '__main__': main()
