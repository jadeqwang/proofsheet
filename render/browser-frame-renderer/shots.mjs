// Print the edit's shot table (id, t0, t1, scene, section, status, live framing) as JSON.
//   node tools/shots.mjs > shots.json
import { serve } from './serve.mjs';
import { launch } from './browser.mjs';

const PORT = 8900 + Math.floor(Math.random() * 90);
const server = await serve(PORT);
const browser = await launch();
try {
  const page = await browser.newPage({ viewport: { width: 480, height: 270 } });
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') console.error('[page]', m.text()); });
  await page.goto(`http://127.0.0.1:${PORT}/index.html?w=480&h=270`);
  await page.waitForFunction(() => window.__ready !== undefined, null, { timeout: 60000 });
  await page.evaluate(() => window.__ready);
  console.log(JSON.stringify(await page.evaluate(() => window.__shots)));
} finally {
  await browser.close();
  server.close();
}
