"""f0: f0 track (10 ms hop) + envelopes for every take and the reference lead, cached as analysis/f0/<id>.npz.
Tracker: torchcrepe 'full' with Viterbi decoding (GPU; robust against the sub-harmonic errors pYIN makes on a processed
lead stem); voiced = periodicity >= cfg f0_periodicity (0.3) and level above the file's gate. Fallback: librosa pYIN."""
import os
import numpy as np
from common import SR, HOP_S, load_mono, rms_env, db

FS = 16000


def track(y, fmin, fmax, pthr):
    import librosa
    y16 = librosa.resample(y, orig_sr=SR, target_sr=FS, res_type='soxr_hq')
    try:
        import torch, torchcrepe
        x = torch.from_numpy(y16 / (np.abs(y16).max() + 1e-9) * 0.7)[None].float()
        f, p = torchcrepe.predict(x, FS, int(FS * HOP_S), fmin, fmax, 'full', batch_size=2048, device='cuda',
                                  return_periodicity=True, decoder=torchcrepe.decode.viterbi)
        p = torchcrepe.filter.median(p, 3)
        f = f[0].cpu().numpy().astype(np.float32); p = p[0].cpu().numpy().astype(np.float32)
        return f, p, 'torchcrepe-full-viterbi'
    except ImportError:
        f0, vflag, vprob = librosa.pyin(y16, fmin=fmin, fmax=fmax, sr=FS, frame_length=1024, hop_length=int(FS * HOP_S), fill_na=np.nan)
        return np.nan_to_num(f0, nan=0).astype(np.float32), np.where(vflag, 1.0, 0.0).astype(np.float32), 'pyin'


def f0_all(cfg, force=False):
    from scipy.signal import butter, sosfiltfilt
    fmin, fmax = cfg.d.get('f0_range', [70, 900]); pthr = cfg.d.get('f0_periodicity', 0.3)
    for tid, wav in [(t['id'], t['wav']) for t in cfg.takes] + [('REF', cfg.ref)]:
        outp = cfg.out('analysis', 'f0', tid + '.npz')
        if not force and os.path.exists(outp) and os.path.getmtime(outp) > os.path.getmtime(wav) and 'period' in np.load(outp).files:
            continue
        y = load_mono(wav)
        f, p, name = track(y, fmin, fmax, pthr)
        env = db(rms_env(y)); n = min(len(f), len(env)); f, p, env = f[:n], p[:n], env[:n]
        gate = max(np.percentile(env, 5) + 15, np.percentile(env, 95) - 38)
        f0 = np.where((p >= pthr) & (env > gate) & (f > 0), f, np.nan).astype(np.float32)
        lf = sosfiltfilt(butter(4, [20, 110], btype='band', fs=SR, output='sos'), y).astype(np.float32)
        np.savez_compressed(outp, f0=f0, f0_raw=f, period=p, env_db=env.astype(np.float32), lf_db=db(rms_env(lf)[:n]).astype(np.float32),
                            gate_db=np.float32(gate), tracker=name)
        print('f0', tid, name, f'voiced {np.mean(~np.isnan(f0))*100:.0f}%', flush=True)


def load(cfg, tid):
    z = np.load(cfg.out('analysis', 'f0', tid + '.npz'))
    return {k: z[k] for k in z.files}
