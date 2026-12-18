// Baseline for measure.mjs: the same rVFC measure on a muxed file (picture + song in one <video>, as the decision page's clips),
// presented frame media time minus the element's own clock at the callback, in ms.
//   node tools/kf/r5_sync/measure_muxed.mjs FILE t0 t1
import { chromium } from 'playwright-core';   // toolkit node_modules
const PAGE_URL = process.env.PAGE_URL || 'file:///etc/hostname';   // any file:// page (the video is loaded into it)
const [F, t0, t1] = [process.argv[2], +process.argv[3], +process.argv[4]];
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--autoplay-policy=no-user-gesture-required'] });
const p = await b.newPage();
await p.goto(PAGE_URL); await p.evaluate(f => { document.body.innerHTML = `<video id=v src="file://${f}" preload=auto></video>`; }, F); await p.waitForTimeout(1500);
const r = await p.evaluate(async ([t0, t1]) => {
  const v = document.getElementById('v'); v.currentTime = t0 - 1; await new Promise(r => setTimeout(r, 1000));
  const out = []; let stop = false;
  const cb = (now, md) => { if (stop) return; const t = v.currentTime; if (t >= t0 && t <= t1) out.push((md.mediaTime - t) * 1000); v.requestVideoFrameCallback(cb); };
  v.requestVideoFrameCallback(cb); await v.play();
  while (v.currentTime < t1) await new Promise(r => setTimeout(r, 50)); stop = true; v.pause(); return out;
}, [t0, t1]);
const a = r.sort((x, y) => x - y), q = f => a[Math.floor(f * (a.length - 1))];
console.log(F.split('/').pop(), `${t0}-${t1}`, JSON.stringify({ n: a.length, mean: +(a.reduce((s, x) => s + x, 0) / a.length).toFixed(1), med: +q(0.5).toFixed(1), p10: +q(0.1).toFixed(1), p90: +q(0.9).toFixed(1) }));
await b.close();
