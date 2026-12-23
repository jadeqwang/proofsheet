// Generates the hand-authored SVG logo drafts and the comparison page.
// Run: node logo-drafts/build.mjs   (writes next to this file)
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const OUT = dirname(fileURLToPath(import.meta.url));
const C = {
  bg: '#14110f', card: '#221d19', line: '#3a322b', ink: '#f1e9df', muted: '#b5a898',
  orange: '#e8643a', amber: '#f0b35a', paper: '#efe6d6', clay: '#8f8172',
};
const SERIF = "'Iowan Old Style','Palatino Linotype',Palatino,Georgia,serif";

// Every mark is drawn on a 64-unit square: 4 units = 1 px at 16 px.
// Each concept returns { colour, mono(c) } as inner SVG.
const concepts = [
  {
    id: 'a-best-take',
    name: 'Best take',
    idea: 'A contact sheet of nine frames with one keeper picked in each row: rows are sung lines, columns are takes, which is exactly what the review pages and the scoring robot do. It also reads as a step sequencer, so the music is in the mark. Clay frames are guides; the orange ones are painted.',
    why: 'Every cell is exactly 4 px with a 1 px gutter at 16 px, so it lands on the pixel grid with no blur: nine crisp squares, three of them orange.',
    colour: () => grid((pick) => `fill="${pick ? C.orange : C.clay}"`),
    mono: (c) => grid((pick) => `fill="${c}"${pick ? '' : ' opacity=".38"'}`),
  },
  {
    id: 'b-guide-to-paint',
    name: 'Guide to paint',
    idea: 'The hero slider as a mark: one sphere, the left half a clay contour (the plain 3D guide), the right half painted orange and lit, with the slider handle between them.',
    why: 'Two big shapes: an outlined half and a solid half, split by a vertical bar. Outline versus fill survives in one colour.',
    colour: () => `
  <path d="M28 8A24 24 0 0 0 28 56" fill="none" stroke="${C.clay}" stroke-width="4"/>
  <path d="M32 6A26 26 0 0 1 32 58Z" fill="${C.orange}"/>
  <circle cx="44" cy="22" r="5" fill="${C.amber}"/>
  <rect x="28" y="0" width="4" height="64" rx="2" fill="${C.orange}"/>`,
    mono: (c) => `
  <path d="M28 8A24 24 0 0 0 28 56" fill="none" stroke="${c}" stroke-width="4"/>
  <path d="M32 6A26 26 0 0 1 32 58Z" fill="${c}"/>
  <rect x="28" y="0" width="4" height="64" rx="2" fill="${c}"/>`,
  },
  {
    id: 'c-frame-p',
    name: 'Frame P',
    idea: 'A monogram: a P whose bowl is a 4:3 film frame with a lit window. It keeps the orange tile of the current placeholder, so the swap is quiet, and P stands for both Proofsheet and the song Proof.',
    why: 'One letter on one tile: the most conventional favicon shape there is. The window is a 3 px light dot at 16 px.',
    colour: () => `
  <rect width="64" height="64" rx="14" fill="${C.orange}"/>
  <path d="M16 12h24a8 8 0 0 1 8 8v12a8 8 0 0 1-8 8H28v12H16Z" fill="${C.bg}"/>
  <rect x="28" y="20" width="12" height="12" rx="2" fill="${C.paper}"/>`,
    mono: (c) => `
  <path fill-rule="evenodd" d="M12 4h32a8 8 0 0 1 8 8v24a8 8 0 0 1-8 8H24v16H12ZM24 16v16h16V16Z" fill="${c}"/>`,
  },
  {
    id: 'd-grease-pencil',
    name: 'Grease pencil',
    idea: 'One frame, circled. The loose orange ring is the gesture a photographer makes on a proof sheet to say "this one"; the frame inside is still plain clay.',
    why: 'A solid block inside a single loop. The ring is 1.5 px at 16 px and the frame is a crisp 6 by 4 px rectangle, so neither fills in.',
    colour: () => `
  <rect x="20" y="24" width="24" height="16" rx="3" fill="${C.clay}"/>
  ${ring(C.orange)}`,
    mono: (c) => `
  <rect x="20" y="24" width="24" height="16" rx="3" fill="${c}"/>
  ${ring(c)}`,
  },
];

function grid(attr) {
  const picks = [1, 2, 0]; // picked column in each row
  let s = '';
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++)
    s += `\n  <rect x="${4 + c * 20}" y="${4 + r * 20}" width="16" height="16" rx="3" ${attr(picks[r] === c)}/>`;
  return s;
}
function ring(c) {
  return `<path d="M47 9C28 2 4 13 4 32c0 18 26 27 44 19 17-8 16-30-2-39-8-4-19-4-27-1" fill="none" stroke="${c}" stroke-width="6" stroke-linecap="round"/>`;
}

const svg = (inner, w = 64, h = 64) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${inner}\n</svg>\n`;

// Lockup: mark at left, lowercase wordmark in the page's serif stack.
function lockup(markInner, text) {
  return svg(`
  <g>${markInner}</g>
  <text x="84" y="46" font-family="${SERIF}" font-size="42" font-weight="600" letter-spacing="-.5" fill="${text}">proof<tspan font-style="italic" font-weight="400" dx="1">sheet</tspan></text>`, 300, 64);
}

for (const k of concepts) {
  const d = join(OUT, k.id);
  mkdirSync(d, { recursive: true });
  writeFileSync(join(d, 'mark.svg'), svg(k.colour()));
  writeFileSync(join(d, 'mark-mono-light.svg'), svg(k.mono(C.ink)));
  writeFileSync(join(d, 'mark-mono-dark.svg'), svg(k.mono(C.bg)));
  writeFileSync(join(d, 'lockup.svg'), lockup(k.colour(), C.ink));
  writeFileSync(join(d, 'lockup-on-paper.svg'), lockup(k.colour(), C.bg));
}

// og:image / GitHub social preview for the recommended concept.
const REC = concepts[0];
writeFileSync(join(OUT, 'og-recommended.svg'), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640" width="1280" height="640">
  <rect width="1280" height="640" fill="${C.bg}"/>
  <g transform="translate(120 208) scale(3.5)">${REC.colour()}</g>
  <text x="400" y="340" font-family="${SERIF}" font-size="132" font-weight="600" letter-spacing="-2" fill="${C.ink}">proof<tspan font-style="italic" font-weight="400" dx="3">sheet</tspan></text>
  <text x="404" y="408" font-family="${SERIF}" font-size="29" fill="${C.muted}">Tools for making music videos with AI models and coding agents</text>
  <text x="404" y="470" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="24" fill="${C.amber}">github.com/jadeqwang/proofsheet</text>
</svg>
`);

const sizes = [16, 32, 64, 256];
const panel = (k, cls, mono, lock) => `
    <div class="panel ${cls}">
      <div class="row">${sizes.map((s) => `<figure><img src="${k.id}/mark.svg" width="${s}" height="${s}" alt=""><figcaption>${s}</figcaption></figure>`).join('')}</div>
      <div class="row small">
        <figure><span class="nav"><img src="${k.id}/mark.svg" width="18" height="18" alt="">proofsheet</span><figcaption>18 px in the nav</figcaption></figure>
        ${[16, 32, 64].map((s) => `<figure><img src="${k.id}/${mono}" width="${s}" height="${s}" alt=""><figcaption>one colour ${s}</figcaption></figure>`).join('')}
      </div>
      <div class="row"><img class="lock" src="${k.id}/${lock}" height="56" alt="${k.name} lockup"></div>
    </div>`;

writeFileSync(join(OUT, 'index.html'), `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Proofsheet logo drafts</title>
<style>
  body{margin:0;background:${C.bg};color:${C.ink};font:16px/1.5 ${SERIF}}
  main{width:1320px;margin:0 auto;padding:40px 0 60px}
  h1{font-size:40px;margin:0 0 6px} h2{font-size:28px;margin:0 0 6px}
  p{margin:0 0 10px;max-width:980px} .muted{color:${C.muted}}
  .rec{border:1px solid ${C.orange};border-radius:12px;padding:18px 22px;margin:22px 0 34px;background:${C.card}}
  .rec b{color:${C.amber}}
  section{border-top:1px solid ${C.line};padding:30px 0}
  .tag{font:600 12px ui-monospace,Menlo,monospace;color:${C.bg};background:${C.amber};border-radius:4px;padding:2px 7px;vertical-align:middle;margin-left:10px}
  .panels{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:18px}
  .panel{border-radius:12px;padding:26px 28px;border:1px solid ${C.line}}
  .panel.dark{background:${C.bg};color:${C.ink}} .panel.paper{background:${C.paper};color:${C.bg};border-color:${C.paper}}
  .row{display:flex;align-items:flex-end;gap:34px;margin-bottom:26px} .row:last-child{margin-bottom:0}
  figure{margin:0;display:flex;flex-direction:column;align-items:flex-start;gap:8px}
  figcaption{font:11px ui-monospace,Menlo,monospace;opacity:.6}
  img{display:block} .lock{height:56px;width:auto}
  .nav{font:600 15px ui-monospace,Menlo,monospace;display:flex;align-items:center;gap:9px}
  .og{width:640px;height:320px;border:1px solid ${C.line};border-radius:8px;margin-top:14px}
</style></head><body><main>
<h1>Proofsheet logo drafts</h1>
<p class="muted">Four concepts, each on the dark page and on paper at 16, 32, 64 and 256 px, with a one-colour version and a lockup. All hand-written SVG; the wordmark uses the page's serif stack.</p>
<div class="rec"><p><b>Recommendation: A, Best take.</b> It is the only one that is literally a proof sheet and literally what the toolkit does (takes side by side, one keeper per sung line), and it doubles as a step sequencer, so it says "music" without a note or a play button. It is also the sharpest at 16 px, because it was drawn on the 16 px pixel grid.</p>
<p class="muted" style="margin:0">Runner-up: D, Grease pencil, if a warmer, hand-made mark is wanted. B tells the guide-to-paint story best but looks like a contrast icon or a Greek phi out of context. C is the safest favicon and the least specific.</p></div>
${concepts.map((k, i) => `<section>
  <h2>${'ABCD'[i]}. ${k.name}${i === 0 ? '<span class="tag">recommended</span>' : ''}</h2>
  <p>${k.idea}</p>
  <p class="muted"><b>At 16 px:</b> ${k.why}</p>
  <div class="panels">${panel(k, 'dark', 'mark-mono-light.svg', 'lockup.svg')}${panel(k, 'paper', 'mark-mono-dark.svg', 'lockup-on-paper.svg')}</div>
</section>`).join('\n')}
<section><h2>Social preview, recommended concept</h2><p class="muted">1280 by 640, shown at half size (og-recommended.svg).</p><img class="og" src="og-recommended.svg" alt=""></section>
</main></body></html>
`);
console.log('wrote', OUT);
