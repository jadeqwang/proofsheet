// Screenshots index.html to comparison.png, plus an 8x nearest-neighbour blow-up of the 16 px icons.
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(here, '../package.json'));
const { chromium } = require('playwright-core');

const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome' });
const page = await browser.newPage({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
await page.goto('file://' + join(here, 'index.html'));
await page.screenshot({ path: join(here, 'comparison.png'), fullPage: true });

// Blow-up page: every 16 px render (colour + mono, dark + paper) drawn to canvas and scaled 10x without smoothing.
const ids = ['a-best-take', 'b-guide-to-paint', 'c-frame-p', 'd-grease-pencil'];
await page.setContent(`<body style="margin:0;background:#333"><canvas id="c"></canvas></body>`);
await page.evaluate(async ({ ids, base }) => {
  const Z = 10, S = [16, 18, 32], cv = document.getElementById('c');
  const colW = S.reduce((a, s) => a + s * Z + 20, 0);
  cv.width = colW * 4; cv.height = ids.length * (32 * Z + 20);
  const g = cv.getContext('2d'); g.imageSmoothingEnabled = false;
  const variants = [['mark.svg', '#14110f'], ['mark.svg', '#efe6d6'], ['mark-mono-light.svg', '#14110f'], ['mark-mono-dark.svg', '#efe6d6']];
  for (let r = 0; r < ids.length; r++) for (let v = 0; v < 4; v++) {
    const img = new Image(); img.src = base + ids[r] + '/' + variants[v][0]; await img.decode();
    let x = v * colW; const y = r * (32 * Z + 20);
    g.fillStyle = variants[v][1]; g.fillRect(x, y, colW, 32 * Z + 20);
    for (const s of S) {
      const t = new OffscreenCanvas(s, s); t.getContext('2d').drawImage(img, 0, 0, s, s);
      g.drawImage(t, x + 10, y + 10, s * Z, s * Z); x += s * Z + 20;
    }
  }
}, { ids, base: 'file://' + here + '/' });
await page.locator('#c').screenshot({ path: join(here, 'zoom-16px.png') });
await browser.close();
