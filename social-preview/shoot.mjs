// Renders card.html to site/img/social-preview.png (1280x640, GitHub's social preview size; keep it under 1 MB).
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(join(here, '../package.json'))('playwright-core');
const b = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome' });
const p = await b.newPage({ viewport: { width: 1280, height: 640 } });
p.on('pageerror', e => { console.error(e); process.exitCode = 1; });
await p.goto('file://' + join(here, 'card.html'), { waitUntil: 'networkidle' });
await p.screenshot({ path: join(here, '../site/img/social-preview.png') });
await b.close();
