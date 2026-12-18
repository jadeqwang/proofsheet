"""prep: takes -> 48 kHz mono wav + recording stats.   asr: faster-whisper large-v3 word timestamps per take (no lyric prompt)."""
import os
import numpy as np, soundfile as sf
from common import SR, HOP_S, ffmpeg, db, rms_env, jdump, jload, load_mono


def prep(cfg):
    sp = cfg.out('analysis', 'prep.json')
    old = jload(sp) if os.path.exists(sp) else {}
    stats = {}
    for t in cfg.takes:
        src = cfg.p(t['src']); wav = t['wav']
        if t['id'] in old and os.path.exists(wav) and os.path.getmtime(wav) > os.path.getmtime(src) and old[t['id']].get('src') == t['src']:
            stats[t['id']] = old[t['id']]; print(t['id'], 'up to date', flush=True)       # incremental: only new/changed takes are converted
            continue
        os.makedirs(os.path.dirname(wav), exist_ok=True)
        st_wav = wav.replace('.wav', '.src48.wav')
        ffmpeg('-i', src, '-ar', str(SR), '-c:a', 'pcm_f32le', st_wav)       # native channels, for L/R check
        y, _ = sf.read(st_wav, dtype='float32', always_2d=True)
        os.remove(st_wav)
        ch = y.shape[1]
        lr = None
        if ch >= 2:
            l, r = y[:, 0], y[:, 1]
            lr = dict(corr=float(np.corrcoef(l, r)[0, 1]) if l.std() > 0 and r.std() > 0 else None,
                      l_rms_db=float(db(np.sqrt(np.mean(l ** 2)))), r_rms_db=float(db(np.sqrt(np.mean(r ** 2)))),
                      diff_rms_db=float(db(np.sqrt(np.mean((l - r) ** 2)))))
        m = y.mean(1)
        sf.write(wav, m, SR, subtype='PCM_24')
        e = db(rms_env(m))
        peak = float(np.abs(y).max())
        near = np.abs(y).max(1) >= 0.985
        # clipped runs: >=3 consecutive samples at (near) full scale
        runs = np.flatnonzero(np.diff(np.concatenate([[0], near.astype(np.int8), [0]])))
        clip_runs = int(sum(1 for a, b in zip(runs[::2], runs[1::2]) if b - a >= 3))
        act = e[e > np.percentile(e, 5) + 20] if (e > np.percentile(e, 5) + 20).any() else e
        try:
            import pyloudnorm
            lufs = float(pyloudnorm.Meter(SR).integrated_loudness(m.astype(np.float64)))
        except Exception:
            lufs = None
        stats[t['id']] = dict(src=t['src'], duration=round(len(m) / SR, 3), channels=ch, stereo=lr, peak_dbfs=round(float(db(peak)), 2),
                              clip_runs=clip_runs, noise_floor_db=round(float(np.percentile(e, 5)), 1),
                              quiet_p20_db=round(float(np.percentile(e, 20)), 1), active_median_db=round(float(np.median(act)), 1),
                              active_p95_db=round(float(np.percentile(e, 95)), 1), lufs=None if lufs is None else round(lufs, 1),
                              active_fraction=round(float((e > np.percentile(e, 5) + 20).mean()), 3))
        print(t['id'], stats[t['id']], flush=True)
    jdump(stats, cfg.out('analysis', 'prep.json'))


def asr(cfg):
    import torch  # noqa: F401  (CUDA libs for CTranslate2)
    import librosa
    from faster_whisper import WhisperModel
    model = WhisperModel('large-v3', device='cuda', compute_type='float16')
    todo = [(t['id'], t['wav']) for t in cfg.takes] + [('REF', cfg.ref)]
    for tid, wav in todo:
        outp = cfg.out('analysis', 'asr', tid + '.json')
        if os.path.exists(outp) and os.path.getmtime(outp) > os.path.getmtime(wav):
            continue
        y = load_mono(wav)
        y16 = librosa.resample(y, orig_sr=SR, target_sr=16000, res_type='soxr_hq').astype(np.float32)
        y16 = y16 / (np.abs(y16).max() + 1e-9) * 0.7
        segs, _ = model.transcribe(y16, language='en', word_timestamps=True, initial_prompt=None, beam_size=5,
                                   vad_filter=False, condition_on_previous_text=False, temperature=0.0)
        words = []
        for s in segs:
            print(f'{tid} {s.start:7.2f}-{s.end:7.2f} {s.text.strip()}', flush=True)
            for w in s.words:
                words.append(dict(w=w.word.strip(), s=round(w.start, 3), e=round(w.end, 3), p=round(w.probability, 3)))
        jdump(dict(words=words), outp)
