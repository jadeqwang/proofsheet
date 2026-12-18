// r5 page A/V check (Jade AG: piano fingers "slightly ahead of the audio" on r5): plays song spans in Chrome and records, per
// presented video frame (requestVideoFrameCallback), the frame's media time vs the page's target for the audio clock at that moment.
//   [AV_MS=100] node tools/kf/r5_sync/measure.mjs [t0-t1,...]   -> per span: mean / median / p10 / p90 of (presented - target) in ms (+ = picture leads)
import { chromium } from 'playwright-core';   // toolkit node_modules
const PAGE_URL = process.env.PAGE_URL || 'file:///ABS/PATH/TO/media/keyframes/r5/index.html';   // the built r5 keyframe-player page (per song: set PAGE_URL)
const SPANS = (process.argv[2] || '68.4-74,251.6-257.4,257.6-263.9').split(',').map(s => s.split('-').map(Number));
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--autoplay-policy=no-user-gesture-required'] });
const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
await p.goto(PAGE_URL);
if (process.env.AV_MS) { await p.evaluate(m => localStorage.setItem('r5_av_ms', m), process.env.AV_MS); await p.reload(); }
await p.waitForTimeout(2500);
const info = await p.evaluate(() => { const c = new AudioContext(); const r = { outputLatency: c.outputLatency, baseLatency: c.baseLatency }; c.close(); return r; });
console.log('AudioContext', JSON.stringify(info), 'page offset', await p.evaluate(() => typeof avOffset === 'function' ? avOffset() : null));
for (const [t0, t1] of SPANS) {
  const r = await p.evaluate(async ([t0, t1]) => {
    const au = document.getElementById('au'); au.pause(); seek(t0 - 1.0); await new Promise(r => setTimeout(r, 1500));
    const out = []; let stop = false;
    const watch = (v) => { const cb = (now, md) => { if (stop) return; const t = clock(); const e = E[idxAt(t)];
        if (e.kind === 'video' && curVid === v && t >= t0 && t <= t1) { const lag = typeof avDelay === 'function' ? avDelay() : 0;
          const want = target(e, t - lag - e.t)[0]; out.push([t, (md.mediaTime - want) * 1000, (v.currentTime - want) * 1000, (md.mediaTime - target(e, t - e.t)[0]) * 1000]); }
        v.requestVideoFrameCallback(cb); }; v.requestVideoFrameCallback(cb); };
    const seen = new Set();
    const iv = setInterval(() => { if (curVid && !seen.has(curVid)) { seen.add(curVid); watch(curVid); } }, 5);
    await au.play();
    while (clock() < t1) await new Promise(r => setTimeout(r, 50));
    stop = true; clearInterval(iv); au.pause();
    return out;
  }, [t0, t1]);
  const st = (k) => { const a = r.map(x => x[k]).sort((x, y) => x - y), q = f => a[Math.floor(f * (a.length - 1))];
    return { n: a.length, mean: +(a.reduce((s, x) => s + x, 0) / a.length).toFixed(1), med: +q(0.5).toFixed(1), p10: +q(0.1).toFixed(1), p90: +q(0.9).toFixed(1) }; };
  console.log(`${t0}-${t1}`, 'presented-frame', JSON.stringify(st(1)), 'currentTime', JSON.stringify(st(2)), 'vs undelayed', JSON.stringify(st(3)));
}
await b.close();
