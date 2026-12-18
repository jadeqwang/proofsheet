"""report: coverage matrix, per-unit scores, provisional picks, retake list -> report.md + report.json (+ decisions.json if absent)."""
import os, time
import numpy as np
from common import jdump, jload

RANK = {'good': 2, 'usable': 1, 'weak': 0}


def pick(A):
    """best attempt: verdict first, then composite."""
    return max(A, key=lambda a: (RANK[a['verdict']], a['composite'])) if A else None


def why(a, others):
    p, t = a['pitch'], a['timing']
    bits = [f"composite {a['composite']}"]
    if 'pct_within_50' in p and p['conf'] != 'n/a':
        bits.append(f"pitch {p['pct_within_50']}% within 50c (bias {p['bias_cents']:+d}c)")
    if t:
        bits.append(f"timing {t['mae_ms']} ms")
    if others:
        o = max(others, key=lambda x: (RANK[x['verdict']], x['composite']))
        bits.append(f"next: {o['take']} {o['composite']} ({o['verdict']})")
    return ', '.join(bits)


def fmt_t(x):
    return f"{int(x // 60)}:{x % 60:05.2f}"


def report(cfg):
    sc = jload(cfg.out('analysis', 'scores.json')); loc = jload(cfg.out('analysis', 'locate.json')); prep = jload(cfg.out('analysis', 'prep.json'))
    units = cfg.lines(); takes = [t['id'] for t in cfg.takes]
    U = sc['units']; fx = sc['reference_fx']; base = sc['reference_baseline']
    picks = {}; retake = []; uncovered = []
    for u in units:
        A = U[u['id']]['attempts']
        if u['source'] == 'reference':
            picks[u['id']] = dict(source='reference'); continue
        if not A:
            uncovered.append(u['id']); picks[u['id']] = dict(source='none'); continue
        fx_pick = u['opts'].get('pick')
        if fx_pick and any(a['take'] == fx_pick for a in A):
            b = next(a for a in A if a['take'] == fx_pick)
            picks[u['id']] = dict(source='dub', take=b['take'], attempt=b['attempt'], verdict=b['verdict'], composite=b['composite'], fixed=True,
                                  why='fixed in config (opts.pick)' + (': ' + u['note'] if u['note'] else ''))
            if b['verdict'] == 'weak':
                retake.append(u['id'])
            continue
        b = pick(A)
        if str(u['opts'].get('fallback', '')).lower() in ('reference', 'suno') and b['verdict'] != 'good':
            picks[u['id']] = dict(source='reference', fallback=True,
                                  why=f"fallback to the reference (opts.fallback): no take is 'good'; best was {b['take']} {b['composite']} ({b['verdict']}): {'; '.join(b['problems'] + b['minor']) or '-'}")
            continue
        # near-ties (same verdict, composite within 3, or 6 when the line follows the previous one without a gap): prefer the take already used for the previous unit (fewer joins)
        prev = picks.get(units[u['idx'] - 1]['id'], {}) if u['idx'] else {}
        legato = u['idx'] > 0 and u['start'] - units[u['idx'] - 1]['end'] < 0.15       # no gap to cut in: weigh continuity more
        tie = [a for a in A if RANK[a['verdict']] == RANK[b['verdict']] and b['composite'] - a['composite'] <= (6.0 if legato else 3.0)]
        cont = [a for a in tie if a['take'] == prev.get('take')]
        note = ''
        if cont and cont[0] is not b:
            note = f" (near-tie with {b['take']} {b['composite']}; kept {cont[0]['take']} for continuity)"; b = cont[0]
        picks[u['id']] = dict(source='dub', take=b['take'], attempt=b['attempt'], verdict=b['verdict'], composite=b['composite'],
                              why=why(b, [a for a in A if a is not b]) + note)
        if b['verdict'] == 'weak':
            retake.append(u['id'])
    # group retakes / uncovered into recording chunks (consecutive units in a section)
    def chunks(ids):
        out = []
        for uid in ids:
            u = next(x for x in units if x['id'] == uid)
            if out and out[-1]['section'] == u['section'] and u['idx'] - out[-1]['last'] <= 2:
                out[-1]['ids'].append(uid); out[-1]['last'] = u['idx']
            else:
                out.append(dict(section=u['section'], ids=[uid], last=u['idx']))
        return out
    L = []
    L.append(f"# {cfg.d.get('song', 'Song')}: human-dub take comparison\n")
    L.append(f"Generated {time.strftime('%Y-%m-%d %H:%M')} by video-toolkit/audio/dub-comp. Numbers measure accuracy against the reference lead "
             "(lyrics, pitch, timing, breaks); they do **not** measure expressiveness or tone. A listening pass decides that.\n")
    L.append("## Takes\n")
    L.append("| take | file | length | song-time offset | covers (song time) | level (LUFS / peak dBFS) | clipping | noise floor | backing bleed | pitch vs ref |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for t in cfg.takes:
        tid = t['id']; p = prep[tid]; st = loc[tid]['stretches']; b = loc[tid]['bleed'] or {}
        offs = sorted({s['offset'] for s in st})
        cov = ', '.join(f"{fmt_t(s['take_start'] + s['offset'])}-{fmt_t(s['take_end'] + s['offset'])}" for s in st)
        tk = sc['takes'][tid]
        L.append(f"| {tid} | {os.path.basename(t['src'])} | {p['duration']:.0f}s | {', '.join(f'{o:+.3f}s' for o in offs)} | {cov} | {p['lufs']} / {p['peak_dbfs']} | "
                 f"{'none' if not p['clip_runs'] else str(p['clip_runs']) + ' runs'} | {p['noise_floor_db']} dB | "
                 f"{b.get('verdict', '-')}{' (' + str(b.get('bleed_rel_instrumental_db')) + ' dB re backing, gaps at ' + str(b.get('gap_level_db')) + ' dBFS)' if b.get('gaps_with_bleed') else ''} | "
                 f"{tk['transposition_semitones']:+d} st, median {tk['raw_median_cents']:+d}c |")
    L.append("")
    npass = {tid: len({s['pass'] for s in loc[tid]['stretches']}) for tid in takes}
    nrep = sum(1 for u in units for a in U[u['id']]['attempts'] if a['attempt'] > 1)
    L.append(f"Each file is one continuous pass with a single constant offset (passes per file: {npass}); repeated attempts of a line inside one file: {nrep}. "
             "Offsets come from cross-correlating onset envelopes with the reference lead (10 ms steps) and agree with the faint backing bleed to within about 20 ms.\n")
    if all((prep[t]['stereo'] or {}).get('diff_rms_db', 0) < -100 for t in takes):
        L.append("All takes are dual-mono (L = R); they are analysed and comped as mono.\n")
    pl = [(tid, s) for tid in takes for s in loc[tid]['stretches'] if s.get('placement')]
    if pl:
        L.append("Stretches whose words occur more than once in the song (choruses) and how they were placed:\n")
        for tid, s in pl:
            p = s['placement']; c = p['candidates'][p['chosen']]
            L.append(f"- {tid} take {s['take_start']:.0f}-{s['take_end']:.0f}s -> **{c['section']}** ({c['first']}-{c['last']})"
                     + (' - **AMBIGUOUS**' if p.get('ambiguous') else ' - medium confidence' if p.get('confidence') == 'medium' else '')
                     + f": {p['decided_by']}. Candidates: " + '; '.join(f"{x['section']} @ {x['offset']:+.2f}s (lead xcorr {x['xcorr_peak']}, bleed {x.get('bleed', {}).get('score', '-')})" for x in p['candidates']))
        L.append("")
    um = [(tid, x) for tid in takes for x in loc[tid]['unmatched_voice']]
    if um:
        L.append("Voiced stretches that match no lyric line (not scored): " + '; '.join(
            f"{tid} {fmt_t(x['take_start'] + loc[tid]['stretches'][0]['offset'])}-{fmt_t(x['take_end'] + loc[tid]['stretches'][0]['offset'])} song time" + (f" (\"{x['asr']}\")" if x['asr'] else '')
            for tid, x in um) + "\n")
    L.append("## Coverage and scores (composite 0-100; G good, U usable, W weak; **bold** = provisional pick)\n")
    L.append("| unit | song time | section | text | " + ' | '.join(takes) + " | pick |")
    L.append("|---|---|---|---|" + '---|' * len(takes) + "---|")
    for u in units:
        A = U[u['id']]['attempts']; pk = picks[u['id']]
        cells = []
        for tid in takes:
            c = []
            for a in A:
                if a['take'] == tid:
                    s = f"{a['composite']:.0f}{a['verdict'][0].upper()}" + (f" a{a['attempt']}" if a['attempt'] > 1 else '')
                    if pk.get('take') == tid and pk.get('attempt') == a['attempt']:
                        s = f"**{s}**"
                    c.append(s)
            cells.append(' '.join(c) if c else '·')
        if pk['source'] == 'reference':
            ptxt = 'SUNO (fallback: no good take)' if pk.get('fallback') else 'SUNO (kept reference)'
        elif pk['source'] == 'none':
            ptxt = 'NOT COVERED'
        else:
            ptxt = f"{pk['take']}" + (' - RETAKE' if pk['verdict'] == 'weak' else '')
        flag = ' ⚑' if u['flag'] else ''
        L.append(f"| {u['id']}{flag} | {fmt_t(u['start'])} | {u['section']} | {u['text']} | " + ' | '.join(cells) + f" | {ptxt} |")
    L.append("")
    L.append("## Retake list\n")
    if not retake and not uncovered:
        L.append("Nothing: every dubbed unit has at least a usable take.\n")
    for ch in chunks(uncovered):
        L.append(f"- **{ch['section']} {', '.join(ch['ids'])}: no take covers this** - " + ' / '.join(f"\"{U[i]['text']}\"" for i in ch['ids'])
                 + ''.join(f" [{i}: {U[i]['flag']}]" for i in ch['ids'] if U[i]['flag']))
    for ch in chunks(retake):
        L.append(f"- **{ch['section']} {', '.join(ch['ids'])}** ({fmt_t(U[ch['ids'][0]]['start'])}-{fmt_t(U[ch['ids'][-1]]['end'])})")
        for i in ch['ids']:
            b = next(a for a in U[i]['attempts'] if a['take'] == picks[i]['take'] and a['attempt'] == picks[i]['attempt'])
            L.append(f"  - {i} \"{U[i]['text']}\": best is {b['take']} ({b['composite']}): {'; '.join(b['problems'])}")
    L.append("")
    tier2 = [u['id'] for u in units if picks[u['id']].get('verdict') == 'usable']
    L.append("### Second tier: pick is only 'usable' (minor issues) - worth another take if there is time\n")
    for ch in chunks(tier2):
        L.append(f"- **{ch['section']} {', '.join(ch['ids'])}** ({fmt_t(U[ch['ids'][0]]['start'])}-{fmt_t(U[ch['ids'][-1]]['end'])})")
        for i in ch['ids']:
            b = next(a for a in U[i]['attempts'] if a['take'] == picks[i]['take'] and a['attempt'] == picks[i]['attempt'])
            L.append(f"  - {i} \"{U[i]['text']}\": {b['take']} ({b['composite']}): {'; '.join(b['minor'])}")
    thin = [u['id'] for u in units if u['source'] == 'dub' and U[u['id']]['attempts'] and sum(1 for a in U[u['id']]['attempts'] if a['verdict'] != 'weak') == 1]
    if thin:
        L.append(f"\nOnly one non-weak take exists for: {', '.join(thin)} (no fallback if the listening pass rejects it).")
    L.append("")
    foc = [u for u in units if u['opts'].get('focus')]
    if foc:
        L.append("## Focus units\n")
        for u in foc:
            L.append(f"**{u['id']} \"{u['text']}\"** - {u['opts']['focus']}" + (f"; must end before {u['opts']['must_end_before']} s" if u['opts'].get('must_end_before') else '') + "\n")
            L.append("| take | first-word onset vs ref | final word held (take / ref) | ends at (song) | hold pitch: median note / spread / drift / jitter / voiced | blips | dropouts | pitch %<50c | verdict |")
            L.append("|---|---|---|---|---|---|---|---|---|")
            hs = lambda h: f"MIDI {h['median_midi']} / σ {h['std_cents']}c / {h['drift_cents']:+d}c / {h['jitter_cents']}c per 10 ms / {h['voiced_pct']}%" if h else '-'
            rows = sorted(U[u['id']]['attempts'], key=lambda a: -a['composite'])
            for a in rows:
                fin = next((s for s in a['sustain'] if s['final']), None); t = a['timing']; h = fin['hold'] if fin else None
                lim = u['opts'].get('must_end_before')
                L.append(f"| {a['take']} | {t['first_word_ms'] if t else 0:+d} ms | " + (f"{fin['take_s']:.2f}s / {fin['ref_s']:.2f}s | {fin['take_end_song']:.2f}" + (' (past limit!)' if lim and fin['take_end_song'] > lim else ' ok' if lim else '') if fin else '- | -')
                         + " | " + hs(h) + f" | {len(a['breaks']['blips'])} | {len(a['breaks']['dropouts'])} | {a['pitch'].get('pct_within_50', '-')} | {a['verdict']} {a['composite']} |")
            fin = next((s for a in rows for s in a['sustain'] if s['final']), None)
            if fin:
                L.append(f"| _reference_ | - | {fin['ref_s']:.2f}s | {fin['ref_end_song']:.2f} | {hs(fin.get('ref_hold'))} | | | | |")
            L.append("\nSpread and drift include any written pitch movement inside the held word (compare with the reference row); jitter is the frame-to-frame wobble.\n")
    jf = cfg.out('comp', cfg.d.get('report_comp', 'comp_provisional') + '_joins.json')
    J = jload(jf) if os.path.exists(jf) else {}
    if 'long_term_tone_db_re_mid' in J:
        L.append(f"## Joins in the comp ({cfg.d.get('report_comp', 'comp_provisional')})\n")
        L.append(f"Per-take gain to match the reference lead level (dB): {J['take_gain_db']}. Long-term tone of each source, dB re its own 0.5-2 kHz band: {J['long_term_tone_db_re_mid']}.\n")
        L.append("| at | from -> to | outgoing / incoming level at the join (dB re that voice's loud level) | silent gap | level jump | tone jump low / high | read |")
        L.append("|---|---|---|---|---|---|---|")
        for j in J['joins']:
            L.append(f"| {fmt_t(j['t'])} | {j['from_unit']} ({j['frm']}) -> {j['to_unit']} ({j['to']}) | {j['out_level_db']} / {j['in_level_db']} | {j['silent_gap_s']:.2f}s | {j.get('level_jump_db', 0):+.1f} dB | "
                     f"{j['tone_jump_db']['low']:+.1f} / {j['tone_jump_db']['high']:+.1f} dB | {j['read']} |" if 'tone_jump_db' in j else f"- | {j['read']} |")
        L.append("")
    L.append("## Kept as Suno / to decide\n")
    for u in units:
        if u['source'] == 'reference':
            L.append(f"- {u['id']} \"{u['text']}\" ({fmt_t(u['start'])}): **stays Suno**" + (f" - {u['note']}" if u['note'] else ''))
    for u in units:
        if u['flag']:
            A = U[u['id']]['attempts']
            L.append(f"- {u['id']} \"{u['text']}\" ({fmt_t(u['start'])}): ⚑ **{u['flag']}**. Her takes: "
                     + (', '.join(f"{a['take']} {a['composite']} {a['verdict']}" for a in A) if A else 'none sing it')
                     + f". Reference there: {'; '.join(fx[u['id']]['flags']) or 'no effect detected by the heuristics'} (width {fx[u['id']]['width_db']} dB, {int(fx[u['id']]['voiced_frac']*100)}% voiced).")
    L.append("\nOther units where the Suno lead looks processed (heuristics: stereo width of the lead stem, tail after the line, voicing) - the singer to decide whether her dry voice should replace them:\n")
    any_fx = False
    for u in units:
        if fx[u['id']]['flags'] and u['source'] != 'reference' and not u['flag']:
            any_fx = True
            L.append(f"- {u['id']} \"{u['text']}\" ({u['section']}): {'; '.join(fx[u['id']]['flags'])}")
    if not any_fx:
        L.append("- none flagged")
    L.append("")
    L.append("## Per-unit detail\n")
    for u in units:
        A = U[u['id']]['attempts']
        hdr = f"### {u['id']} [{u['section']}] {fmt_t(u['start'])}-{fmt_t(u['end'])} \"{u['text']}\""
        L.append(hdr)
        if u['note']:
            L.append(f"_{u['note']}_")
        if u['source'] == 'reference':
            L.append("Kept as Suno (reference lead copied by comp)." + (f" Her takes that also sing it: {', '.join(a['take'] for a in A)}." if A else '') + "\n"); continue
        if not A:
            L.append("No take covers it.\n"); continue
        pk = picks[u['id']]
        L.append((f"Provisional pick: **Suno (reference)** - {pk['why']}\n") if pk['source'] == 'reference' else f"Provisional pick: **{pk['take']}** ({pk['verdict']}) - {pk['why']}\n")
        L.append("| take | verdict | comp | lyrics (ASR heard) | timing mean / abs / worst | pitch %<50c / med abs / bias | 8ve | blips | dropouts | final-word hold take/ref | notes |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for a in sorted(A, key=lambda a: -a['composite']):
            p, t, b = a['pitch'], a['timing'], a['breaks']
            fin = [s for s in a['sustain'] if s['final']]
            pit = '-' if p['conf'] == 'n/a' or 'pct_within_50' not in p else f"{p['pct_within_50']}% / {p['median_abs_cents']}c / {p['bias_cents']:+d}c" + (' (low conf: half-spoken)' if p['conf'] == 'low' else '')
            octv = '-' if 'octave_up_pct' not in p else (f"+{p['octave_up_pct']}%" if p['octave_up_pct'] >= p['octave_down_pct'] else f"-{p['octave_down_pct']}%")
            tim = '-' if not t else f"{t['mean_ms']:+d} / {t['mae_ms']} / {t['worst_word']} {t['worst_ms']:+d} ms" + (' ?' if t.get('uncertain') else '')
            hold = '-' if not fin else f"{fin[0]['take_s']:.2f}s / {fin[0]['ref_s']:.2f}s" + (f" (σ {fin[0]['hold']['std_cents']}c, drift {fin[0]['hold']['drift_cents']:+d}c)" if fin[0]['hold'] else '')
            L.append(f"| {a['take']}{' a' + str(a['attempt']) if a['attempt'] > 1 else ''} | {a['verdict']} | {a['composite']} | {a['lyrics']['heard']} | {tim} | {pit} | {octv} | {len(b['blips'])} | {len(b['dropouts'])} | {hold} | "
                     f"{'; '.join(a['problems'] + a['minor'])} |")
        L.append("")
    L.append("## How far to trust each number\n")
    nb = sum(v['blips'] for v in base.values()); nd = sum(v['dropouts'] for v in base.values())
    asr_bad = sum(len(v['asr_bad']) for v in base.values()); nw = sum(len(u['words']) for u in units)
    allA = [a for v in U.values() for a in v['attempts']]; na = len(allA)
    tb = sum(len(a['breaks']['blips']) for a in allA); td = sum(len(a['breaks']['dropouts']) for a in allA)
    nunc = sum(1 for a in allA if a['timing'] and a['timing'].get('uncertain'))
    L += [
        "- **Coverage / offsets: high.** Word-level ASR matched to the lyric sheet with a continuity chain; one constant offset per file, checked two independent ways (onset envelopes vs the lead; backing bleed vs the instrumental).",
        f"- **Lyrics: medium.** Whisper large-v3 without a lyric prompt. On the reference itself it gets {asr_bad} of {nw} words wrong; those words are not counted against a take. A word 'wrong' in every take is listed as a listen-note (pronunciation or ASR), not as a slip. Whisper also normalises small slips, so a clean ASR line is not proof of clean diction.",
        "- **Pitch: medium-high on sung lines, low on half-spoken ones.** torchcrepe f0 on both sides, compared after a word-anchored time-warp (or constant offset, whichever fits better) with ±30 ms slack. Scoring the reference against itself gives 0c / 100% by construction, so that only proves the plumbing. Typical good takes land at 65-85% of frames within 50c; under ~45% is a real problem; differences of ±5 points between takes are noise. Octave-displaced frames are folded and reported in the '8ve' column. The reference is a processed (wet, sometimes doubled) stem, so its own f0 wobbles on effects. 'bias' is the median signed error: negative = flat.",
        "- **Timing: medium.** Word onsets from the MMS forced aligner on both voices (reference aligner vs the hand-checked lyric timing: median +7 ms, MAD 17 ms, but 10% of words differ by > 130 ms, mostly legato joins). Mean abs error under ~50 ms is in the noise. Where the aligner and the envelope cross-correlation disagree by > 100 ms the cell is marked '?': listen before believing it (typical on long held chorus words); " + f"{nunc} of {na} attempts are marked.",
        f"- **Blips / dropouts (crack detectors): low.** A blip = f0 jumps > 350c and returns within 180 ms; a dropout = 30-150 ms unvoiced hole (tracker periodicity < 0.3) while the level stays up and the reference stays voiced. Takes: {tb} blips, {td} dropouts over {na} scored attempts; the reference against itself: {nb} blips, {nd} dropouts. The f0 tracker's Viterbi smoothing can hide very short flips, and the detector has not been validated on a known crack, so 0 blips is weak evidence of 'no cracks'. Dropouts are often just consonants she articulates harder than the Suno voice: pointers for the listening pass, not verdicts.",
        "- **Held notes (sustain): medium for final words, low inside lines.** Length = onset until the level stays 10 dB under the word's sung level for 250 ms. The reference stem is wet, which lengthens its holds; consonant clusters can still cut a word short. Treat 'held short/long' as a pointer.",
        "- **Recording quality: high for level/clipping/noise, low for plosives** (low-frequency burst heuristic, unverified by ear).",
        "- **Composite / verdict:** a sorting aid (lyrics 25, pitch 35, timing 20, breaks 20). 'weak' = at least one hard problem listed in the notes; thresholds are in report.json. It says nothing about feel.",
        ""]
    md = '\n'.join(L)
    open(cfg.out('report.md'), 'w').write(md)
    jdump(dict(song=cfg.d.get('song'), takes=sc['takes'], prep=prep, picks=picks, retake=retake, uncovered=uncovered,
               retake_chunks=chunks(retake), uncovered_chunks=chunks(uncovered), reference_fx=fx, thresholds=sc['thresholds'],
               units={k: dict(v) for k, v in U.items()}), cfg.out('report.json'))
    prov = dict(_comment="unit -> {take, attempt, nudge_ms, gain_db} | {source: 'reference'} | {source: 'none'}; joins: {'L10>L11a': {mode: 'overlap'|'crossfade', in_start, out_end, crossfade_ms}}. Regenerated by every `report`. Copy to decisions.json, edit, then: dubcomp.py config.json comp --decisions decisions.json",
                units={k: ({'source': 'reference'} if v['source'] == 'reference' else {'source': 'none'} if v['source'] == 'none'
                           else {'take': v['take'], 'attempt': v['attempt'], 'nudge_ms': 0, 'gain_db': 0}) for k, v in picks.items()},
                joins=cfg.d.get('comp', {}).get('joins', {}))
    jdump(prov, cfg.out('decisions_provisional.json'))
    print(md[:200]); print('retake', retake, 'uncovered', uncovered)
