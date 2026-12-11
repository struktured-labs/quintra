#!/usr/bin/env node
// Issue #70: the ?audiodebug=1 overlay is the in-car audio probe. In a real
// headless Chromium on the built bundle (no COOP/COEP, like the car), check:
// no overlay without the parameter; with it, the overlay names the output
// path (AudioWorklet normally; scheduled buffers when WasmBoy's data: worklet
// module is refused) and shows the AudioContext rate and a running emulator.
//
// Usage: node tools/test_itch_audio_debug.mjs [package-dir]
// Needs playwright (PLAYWRIGHT_MODULE overrides the module path).
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const dir = path.resolve(process.argv[2] || 'builds/itch-web');
const pw = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const types = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.png': 'image/png', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const rel = decodeURIComponent(req.url.split('?')[0]);
  const file = path.join(dir, rel === '/' ? 'index.html' : rel);
  if (!file.startsWith(dir) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    res.writeHead(404);
    res.end();
    return;
  }
  res.writeHead(200, { 'Content-Type': types[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}/`;

// Refuse data: worklet modules only, so WasmBoy falls back to scheduled
// buffers while the browser still has AudioWorklet.
const refuseDataWorklets = () => {
  const addModule = AudioWorklet.prototype.addModule;
  AudioWorklet.prototype.addModule = function(url, ...rest) {
    if (String(url).startsWith('data:')) return Promise.reject(new DOMException('refused', 'AbortError'));
    return addModule.call(this, url, ...rest);
  };
};

const browser = await pw.chromium.launch({ headless: true, args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'] });

async function run({ search, refuse }) {
  const page = await browser.newPage();
  if (refuse) await page.addInitScript(refuseDataWorklets);
  await page.goto(base + search);
  await page.waitForFunction(() => !document.getElementById('launch').disabled, null, { timeout: 60000 });
  await page.click('#launch');
  await page.waitForTimeout(3500);
  const text = await page.evaluate(() => {
    const el = document.getElementById('audio-debug');
    return el ? el.textContent : null;
  });
  await page.close();
  return text;
}

let failed = false;
try {
  const quiet = await run({ search: '', refuse: false });
  assert.equal(quiet, null, 'no audio overlay without ?audiodebug=1');

  const worklet = await run({ search: '?audiodebug=1', refuse: false });
  assert.ok(worklet, '?audiodebug=1 adds the overlay');
  assert.match(worklet, /audio path=worklet /);
  assert.match(worklet, /ctx0 running \d+Hz/);
  assert.match(worklet, /underruns=\d+ \(\+\d+\/5s\)/);
  const fps = Number((worklet.match(/emu fps=([\d.]+)/) || [])[1]);
  assert.ok(fps > 30, `emulator should be running, fps=${fps}`);

  const scheduled = await run({ search: '?audiodebug=1', refuse: true });
  assert.match(scheduled, /audio path=scheduled \(worklet failed\)/);
  assert.match(scheduled, /resyncs=\d+/);

  console.log('[itch-audio-debug] PASS');
  console.log(worklet.split('\n').map(l => '  worklet | ' + l).join('\n'));
  console.log(scheduled.split('\n').map(l => '  sched   | ' + l).join('\n'));
} catch (error) {
  failed = true;
  console.error('[itch-audio-debug] FAIL', error.message);
} finally {
  await browser.close();
  server.close();
}
process.exit(failed ? 1 : 0);
