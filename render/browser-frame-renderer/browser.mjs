// Shared: find a Chromium and launch it for rendering.
//   default        : SwiftShader (CPU rasteriser). Deterministic, needs no GPU; what the remix shipped with.
//   gpu = true     : ANGLE on the machine's GPU (--gpu 1 on the tools). Much faster; pixels can differ slightly from
//                    SwiftShader, so render a whole film with one or the other, never a mix.
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

export function findChrome() {
  if (process.env.CHROME) return process.env.CHROME;
  try { const p = chromium.executablePath(); if (p && fs.existsSync(p)) return p; } catch (e) { /* not installed for this playwright */ }
  const cache = path.join(os.homedir(), '.cache', 'ms-playwright');
  if (fs.existsSync(cache)) {
    const dirs = fs.readdirSync(cache).filter((d) => /^chromium-\d+$/.test(d)).sort((a, b) => Number(b.split('-')[1]) - Number(a.split('-')[1]));
    for (const d of dirs) for (const sub of ['chrome-linux64/chrome', 'chrome-linux/chrome']) {
      const p = path.join(cache, d, sub); if (fs.existsSync(p)) return p;
    }
  }
  for (const p of ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']) if (fs.existsSync(p)) return p;
  throw new Error('no Chromium found: set CHROME=/path/to/chrome');
}

export function launch({ gpu = false } = {}) {
  const args = gpu
    ? ['--use-gl=angle', '--use-angle=vulkan', '--enable-features=Vulkan', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-web-security']
    : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-web-security'];
  return chromium.launch({ executablePath: findChrome(), args });
}

// the WebGL renderer string the page actually got (says whether a GPU or SwiftShader drew the frames)
export async function glRenderer(page) {
  return page.evaluate(() => {
    const gl = document.getElementById('view').getContext('webgl2');      // the renderer's own context (no second one)
    if (!gl) return 'no webgl2';
    if (gl.isContextLost()) return 'CONTEXT LOST';
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  });
}

// true if the page's WebGL context has been lost (frames would come out black). Seen at start-up with --gpu.
export const glLost = (page) => page.evaluate(() => { const gl = document.getElementById('view').getContext('webgl2'); return !gl || gl.isContextLost(); });
