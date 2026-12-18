// Frame-accurate capture of the renderer with headless Chromium.
//   node tools/render.mjs --layout yt   --stills 1,10,65 --outdir ../out/stills
//   node tools/render.mjs --layout live --stills 1,10,65 --outdir ../out/stills
//   node tools/render.mjs --layout yt   --jobs 6 --out ../out/rare_earth_alt_pop_yt.mp4       (whole song, 0-172.4 s)
//   node tools/render.mjs --layout live --jobs 6 --out ../out/rare_earth_alt_pop_live.mp4
// Options: --w 1920 --h 1080 --fps 24 --from 0 --to 172.4 --jobs N (one browser each) --gpu 1 (GPU instead of SwiftShader)
//   --audio FILE (default: the master) --framedir DIR --resume 1 --noenc 1 --safe 1 (draw the hero-safe box) --notype 1
//   --prefix NAME (stills: file name prefix; default the layout)
//   --v5dot 0 (verse 5 without DOT's inset; default 1 = with her, see scenes/v5.js)
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';
import { launch as launchBrowser, glRenderer, glLost } from './browser.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');     // render/
const REPO = path.resolve(ROOT, '..');
const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, arr) => {
  if (a.startsWith('--')) acc.push([a.slice(2), arr[i + 1] && !arr[i + 1].startsWith('--') ? arr[i + 1] : '1']);
  return acc;
}, []));
const W = Number(args.w || 1920), H = Number(args.h || 1080);
const FPS = Number(args.fps || 24);
const JOBS = Number(args.jobs || 1);
const LAYOUT = args.layout || 'yt';
if (!['yt', 'live'].includes(LAYOUT)) { console.error('--layout yt | live'); process.exit(2); }
const PORT = 8800 + Math.floor(Math.random() * 100);
const OLD_MASTER = args.master === 'f5';      // --master f5: the film as cut to the old master (172.4 s)
const SONG_END = OLD_MASTER ? 172.4 : 169.96;     // film length = the M2 master (times given to this tool are film times)

async function openPage(browser) {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on('console', (m) => { if ((m.type() === 'error' || m.type() === 'warning') && !/favicon|Failed to load resource/.test(m.text() + (m.location()?.url || ''))) console.error('[page]', m.text()); });
  page.on('pageerror', (e) => console.error('[pageerror]', e.message));
  page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) console.error('[http]', r.status(), r.url()); });
  const url = `http://127.0.0.1:${PORT}/index.html?w=${W}&h=${H}&layout=${LAYOUT}${args.notype ? '&notype=1' : ''}${args.safe ? '&safe=1' : ''}${args.v5dot === '0' ? '&v5dot=0' : ''}${OLD_MASTER ? '&master=f5' : ''}`;
  for (let attempt = 1; ; attempt++) {
    await page.goto(url);
    await page.waitForFunction(() => window.__ready !== undefined || window.__error !== undefined, null, { timeout: 60000 });
    await page.evaluate(() => window.__ready);
    await page.evaluate(() => window.renderAt(0));
    if (!(await glLost(page))) return page;
    // the GPU process can drop the first context while it starts up (seen with --gpu); a lost context draws black
    if (attempt >= 4) throw new Error('WebGL context lost 4 times in a row');
    console.error(`WebGL context lost while loading: reloading (attempt ${attempt})`);
    await page.waitForTimeout(500);
  }
}

async function shoot(page, t, file) {
  await page.evaluate((tt) => window.renderAt(tt), t);
  if (await glLost(page)) throw new Error(`WebGL context lost at t=${t}: this frame would be black. Re-run (with --resume 1 for a film).`);
  await page.screenshot({ path: file, type: 'jpeg', quality: Number(args.q || 94), clip: { x: 0, y: 0, width: W, height: H } });
}

const server = await serve(PORT);
const launch = () => launchBrowser({ gpu: !!args.gpu });
const browser = await launch();
const extraBrowsers = [];

try {
  if (args.stills) {
    const outdir = path.resolve(args.outdir || path.join(REPO, 'out', 'stills'));
    fs.mkdirSync(outdir, { recursive: true });
    const page = await openPage(browser);
    console.log(`layout ${LAYOUT}  ${W}x${H}  GL: ${await glRenderer(page)}`);
    const times = args.stills.split(',').map(Number);
    for (const t of times) {
      const f = path.join(outdir, `${args.prefix ?? LAYOUT}_${t.toFixed(2).padStart(6, '0')}.jpg`);
      const t0 = Date.now();
      await shoot(page, t, f);
      console.log(`still ${t.toFixed(3)} -> ${f} (${Date.now() - t0} ms)`);
    }
  } else {
    const from = Number(args.from || 0), to = Number(args.to || SONG_END);
    const out = path.resolve(args.out || path.join(REPO, 'out', `rare_earth_alt_pop_${LAYOUT}.mp4`));
    const frameDir = path.resolve(args.framedir || path.join(REPO, 'out', `frames_${LAYOUT}`));
    fs.mkdirSync(frameDir, { recursive: true });
    fs.mkdirSync(path.dirname(out), { recursive: true });
    const n = Math.round((to - from) * FPS);
    // one browser process per job: SwiftShader rasterizes in the GPU process, so pages in one browser contend
    const browsers = [browser];
    for (let j = 1; j < JOBS; j++) { const b = await launch(); browsers.push(b); extraBrowsers.push(b); }
    const pages = await Promise.all(browsers.map((b) => openPage(b)));
    console.log(`layout ${LAYOUT}  ${W}x${H}  ${n} frames  ${JOBS} job(s)  GL: ${await glRenderer(pages[0])}`);
    const t0 = Date.now();
    let done = 0;
    await Promise.all(pages.map(async (page, j) => {
      for (let i = j; i < n; i += JOBS) {
        const f = path.join(frameDir, `f_${String(i).padStart(5, '0')}.jpg`);
        if (args.resume && fs.existsSync(f)) { done++; continue; }
        await shoot(page, from + i / FPS, f);
        done++;
        if (done % 48 === 0) {
          const el = (Date.now() - t0) / 1000;
          console.log(`${done}/${n} frames  ${(el / done).toFixed(2)} s/frame  eta ${((n - done) * el / done / 60).toFixed(1)} min`);
        }
      }
    }));
    console.log(`${n} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    // --audio: the mix to mux (default: the master; for the show, pass the backing track instead)
    const audio = args.audio || path.join(REPO, 'audio', OLD_MASTER ? 'Rare_Earth_alt_pop_master_F5.wav' : 'Rare_Earth_alt_pop_master_M2.wav');
    const venc = args.bitrate
      ? ['-b:v', args.bitrate, '-maxrate', args.maxrate || args.bitrate, '-bufsize', args.bufsize || '16M']
      : ['-crf', args.crf || '17'];
    if (args.noenc) console.log(`frames in ${frameDir} (not encoded)`);
    else {
      const enc = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(frameDir, 'f_%05d.jpg'),
        '-ss', String(from), '-t', String(to - from), '-i', audio,
        '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', args.preset || 'medium', ...venc,
        '-pix_fmt', 'yuv420p', ...(OLD_MASTER || to < SONG_END - 0.01 ? [] : ['-af', `afade=t=out:st=${(to - from - 0.6).toFixed(3)}:d=0.6`]),      // the M2 file stops dead at -34 dB re peak: 0.6 s fade on the muxed track
        '-c:a', 'aac', '-b:a', args.abitrate || '256k', '-t', String(to - from), '-movflags', '+faststart', out], { stdio: 'inherit' });
      console.log(enc.status === 0 ? `wrote ${out}` : 'ffmpeg failed');
    }
  }
} finally {
  await browser.close();
  for (const b of extraBrowsers) await b.close();
  server.close();
}
