#!/usr/bin/env node
/*
 * render.js: video.html → MP4 vertikal 1080x1920 @30fps (H.264 + AAC, siap Shorts/Reels/TikTok)
 *
 *   node render.js part1                    → out/homelab_part1.mp4 + out/cover_part1.png
 *   node render.js part1 --stills 2,15.5,40 → build/part1/stills/*.png (QA cepat tanpa render penuh)
 *
 * Cara kerja: Chromium headless menjalankan renderFrame(t) per frame, kanvas di-encode JPEG q95,
 * lalu dipipakan ke ffmpeg (tanpa file frame sementara di disk), dan audio mix.wav di-mux.
 * Env opsional: CHROMIUM_PATH=/path/ke/chromium bila Playwright tidak menemukan browser.
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const args = process.argv.slice(2);
const ep = args.find(a => !a.startsWith('--')) || 'part1';
const stillsArg = args.includes('--stills') ? args[args.indexOf('--stills') + 1] : null;
const ROOT = __dirname;
const BUILD = path.join(ROOT, 'build', ep);
const OUT = path.join(ROOT, 'out');

(async () => {
  if (!fs.existsSync(path.join(BUILD, 'timeline.js'))) throw new Error(`build/${ep}/timeline.js belum ada. Jalankan build_audio.py dulu.`);
  const launch = process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {};
  const browser = await chromium.launch(launch);
  const page = await browser.newPage({ viewport: { width: 560, height: 1000 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('[pageerror]', e.message); process.exitCode = 1; });
  page.on('console', m => { if (m.type() === 'error') console.error('[console]', m.text()); });
  await page.goto('file://' + path.join(ROOT, 'video.html') + `?render=1&ep=${ep}`);
  await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
  const { duration, fps } = await page.evaluate(() => ({ duration: TIMELINE.duration, fps: TIMELINE.fps }));

  if (stillsArg) {
    const dir = path.join(BUILD, 'stills');
    fs.mkdirSync(dir, { recursive: true });
    for (const t of stillsArg.split(',').map(Number)) {
      const b64 = await page.evaluate(t => window.renderStillPNG(t), t);
      fs.writeFileSync(path.join(dir, `t${t.toFixed(2).padStart(6, '0')}.png`), Buffer.from(b64, 'base64'));
    }
    console.log(`✔ stills → ${dir}`);
    await browser.close();
    return;
  }

  fs.mkdirSync(OUT, { recursive: true });
  fs.writeFileSync(path.join(OUT, `cover_${ep}.png`), Buffer.from(await page.evaluate(() => window.renderCoverPNG()), 'base64'));

  const N = Math.ceil(duration * fps);
  const mp4 = path.join(OUT, `homelab_${ep}.mp4`);
  const ff = spawn('ffmpeg', [
    '-hide_banner', '-loglevel', 'error', '-y',
    '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
    '-i', path.join(BUILD, 'mix.wav'),
    '-map', '0:v', '-map', '1:a',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
    '-r', String(fps), '-g', String(fps * 2), '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
    '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
    '-movflags', '+faststart', '-shortest', mp4,
  ], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', code => (code ? rej(new Error('ffmpeg exit ' + code)) : res())));

  const t0 = Date.now();
  for (let i = 0; i < N; i++) {
    const buf = Buffer.from(await page.evaluate(i => window.renderFrameJPEG(i), i), 'base64');
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (i % 90 === 0) process.stdout.write(`\r  frame ${i}/${N}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  ff.stdin.end();
  await done;
  await browser.close();
  console.log(`\n✔ ${mp4}  (${N} frame, ${((Date.now() - t0) / 1000).toFixed(0)}s)`);
})().catch(e => { console.error(e); process.exit(1); });
