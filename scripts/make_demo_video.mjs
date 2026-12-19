#!/usr/bin/env node
/**
 * Longhand 2.0 — 41s walkthrough demo generator (zero npm dependencies).
 *
 * Drives headless Chrome over raw CDP with Node 24's built-in WebSocket,
 * renders every frame deterministically at 1600x900 CSS px @ DPR 1.2 (1920x1080),
 * assembles a 30fps sequence with hardlinks, and encodes docs/demo-walkthrough.mp4.
 *
 * Usage:  node scripts/make_demo_video.mjs
 */
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..');
const DOCS = path.join(REPO, 'docs');
const PAGE_HTML = path.join(DOCS, 'index.html');
const OUT_MP4 = path.join(DOCS, 'demo-walkthrough.mp4');
const CHECK_DIR = path.join(REPO, 'runs', 'video_check');

const unquote = (s) => String(s || '').trim().replace(/^"+|"+$/g, '');
const CHROME = unquote(process.env.CHROME_PATH) || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const FFMPEG = unquote(process.env.FFMPEG_PATH) || 'ffmpeg';
const FFPROBE = unquote(process.env.FFPROBE_PATH) || 'ffprobe';

const FPS = 30;
const VW = 1600;
const VH = 900;
const DPR = 1.2;

// Absolute base dir for temp artifacts (Chrome needs real Windows paths for file:// URLs).
const TMP_BASE = process.platform === 'win32'
  ? path.join(process.env.LOCALAPPDATA || os.homedir(), 'Temp')
  : os.tmpdir();
const BUILD = path.join(TMP_BASE, 'longhand-video-build');
const PROFILE = path.join(BUILD, 'profile');
const UNIQ = path.join(BUILD, 'unique');
const SEQ = path.join(BUILD, 'seq');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log('[video]', ...a);
const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);
const fileUrl = (p) => pathToFileURL(p).href;

/* ------------------------------------------------------------------ */
/* Intro / outro cards                                                 */
/* ------------------------------------------------------------------ */

const FONT_LINK = `<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Newsreader:ital,opsz,wght@0,6..72,400..600;1,6..72,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />`;

const CARD_BASE_CSS = `
  * { box-sizing: border-box; }
  html, body { margin: 0; width: 100%; height: 100%; overflow: hidden; }
  body {
    background: #141D2F;
    color: #EAF0FA;
    font-family: 'Plus Jakarta Sans', sans-serif;
    position: relative;
  }
  .glow {
    position: absolute; inset: 0;
    background:
      radial-gradient(880px 560px at 10% -10%, rgba(30,78,216,.50), transparent 62%),
      radial-gradient(760px 560px at 100% 112%, rgba(14,124,91,.26), transparent 60%);
  }
  .grid {
    position: absolute; inset: 0;
    background-image:
      linear-gradient(rgba(190,210,255,.055) 1px, transparent 1px),
      linear-gradient(90deg, rgba(190,210,255,.055) 1px, transparent 1px);
    background-size: 64px 64px;
    -webkit-mask-image: radial-gradient(1050px 620px at 38% 44%, rgba(0,0,0,.9), transparent 88%);
    mask-image: radial-gradient(1050px 620px at 38% 44%, rgba(0,0,0,.9), transparent 88%);
  }
  .vignette {
    position: absolute; inset: 0;
    background: radial-gradient(1200px 760px at 50% 40%, transparent 45%, rgba(8,12,22,.55) 100%);
  }
  .eyebrow {
    display: inline-flex; align-items: center; gap: 10px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px; font-weight: 500; letter-spacing: .16em; text-transform: uppercase;
    color: #A9BCDD;
  }
  .eyebrow .dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: #34D399;
    box-shadow: 0 0 0 4px rgba(52,211,153,.16);
  }
  .pill {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 12.5px; font-weight: 600; letter-spacing: .01em;
    color: #B7CBFF; background: rgba(30,78,216,.28);
    border: 1px solid rgba(120,155,255,.30);
    padding: 3px 10px; border-radius: 999px;
  }
`;

const INTRO_HTML = `<!doctype html>
<html lang="en"><head><meta charset="utf-8" />${FONT_LINK}
<style>
${CARD_BASE_CSS}
  .wrap {
    position: absolute; inset: 0;
    display: flex; flex-direction: column; justify-content: center;
    padding: 0 132px 172px 132px;
    z-index: 3;
  }
  h1 {
    font-family: 'Newsreader', Georgia, serif;
    font-weight: 500;
    font-size: 128px;
    line-height: 1.0;
    letter-spacing: -0.028em;
    margin: 30px 0 0;
    color: #FFFFFF;
  }
  h1 .dim { display: block; font-size: 76px; line-height: 1.1; letter-spacing: -0.02em; color: #9DB3DA; margin-top: 10px; }
  .sub {
    margin: 30px 0 0;
    font-size: 30px;
    font-weight: 500;
    line-height: 1.38;
    letter-spacing: -0.012em;
    color: #C4D1E7;
    max-width: 1280px;
  }
  .sub b { color: #5FE3B0; font-weight: 700; }
  .sub .num { color: #FFFFFF; font-weight: 700; }
  .term {
    margin-top: 46px;
    display: inline-flex; align-items: center; gap: 14px;
    align-self: flex-start;
    font-family: 'JetBrains Mono', monospace;
    font-size: 22px; font-weight: 400;
    padding: 18px 26px 18px 24px;
    border-radius: 11px;
    background: rgba(255,255,255,.055);
    border: 1px solid rgba(160,185,235,.24);
    box-shadow: 0 22px 50px rgba(0,0,0,.32), inset 0 1px 0 rgba(255,255,255,.07);
    color: #E9EFFA;
  }
  .term .prompt { color: #5FE3B0; font-weight: 600; }
  .term .cmd { letter-spacing: -0.01em; }
  .bars {
    position: absolute; left: 0; right: 0; bottom: 0; height: 248px;
    display: flex; align-items: flex-end; gap: 16px;
    padding: 0 132px;
    z-index: 1;
  }
  .bars i {
    flex: 1;
    display: block;
    border-radius: 5px 5px 0 0;
    background: linear-gradient(180deg, rgba(108,142,255,.30), rgba(108,142,255,.05));
  }
  .bars i:last-child { background: linear-gradient(180deg, rgba(52,211,153,.30), rgba(52,211,153,.04)); }
</style></head>
<body>
  <div class="glow"></div>
  <div class="grid"></div>
  <div class="bars">
    <i style="height:82%"></i><i style="height:79%"></i><i style="height:67%"></i><i style="height:67%"></i>
    <i style="height:74%"></i><i style="height:76%"></i><i style="height:67%"></i><i style="height:35%"></i>
  </div>
  <div class="vignette"></div>
  <div class="wrap">
    <div class="eyebrow"><span class="dot"></span>Longhand 2.0 · Agent Autopsy Report</div>
    <h1><span>Longhand</span><span class="dim">— Agent Autopsy</span></h1>
    <p class="sub"><span class="num">1.2M tokens</span> across 4 coding agents in <b>ONE</b> SubQ Savant call</p>
    <div class="term"><span class="prompt">$</span><span class="cmd">python -m longhand autopsy --source all</span></div>
  </div>
</body></html>`;

const OUTRO_HTML = `<!doctype html>
<html lang="en"><head><meta charset="utf-8" />${FONT_LINK}
<style>
${CARD_BASE_CSS}
  .brandbar {
    position: absolute; top: 62px; left: 0; right: 0;
    display: flex; justify-content: center; align-items: center; gap: 14px;
    z-index: 3;
  }
  .brandbar .word {
    font-family: 'Newsreader', Georgia, serif;
    font-size: 28px; font-weight: 600; letter-spacing: -0.02em; color: #EAF0FA;
  }
  .wrap {
    position: absolute; inset: 0;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    padding: 0 100px 40px 100px;
    text-align: center;
    z-index: 3;
  }
  .rule { width: 76px; height: 3px; border-radius: 2px; background: #1E4ED8; margin-bottom: 34px; }
  h1 {
    font-family: 'Newsreader', Georgia, serif;
    font-weight: 500;
    font-size: 68px;
    line-height: 1.06;
    letter-spacing: -0.022em;
    margin: 0;
    color: #FFFFFF;
  }
  .site {
    margin-top: 20px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 27px;
    font-weight: 400;
    letter-spacing: -0.01em;
    color: #9DB8FF;
  }
  .divider {
    width: 520px; height: 1px; margin: 44px 0 34px;
    background: linear-gradient(90deg, transparent, rgba(170,195,240,.34), transparent);
  }
  .foot {
    font-size: 21px;
    font-weight: 500;
    color: #A7B8D4;
    letter-spacing: -0.005em;
  }
  .foot .sep { color: #4B5F82; margin: 0 12px; }
  .foot .tag { color: #5FE3B0; font-weight: 600; }
  .bars {
    position: absolute; left: 0; right: 0; bottom: 0; height: 190px;
    display: flex; align-items: flex-end; gap: 16px;
    padding: 0 132px;
    z-index: 1;
  }
  .bars i { flex: 1; display: block; border-radius: 5px 5px 0 0;
    background: linear-gradient(180deg, rgba(108,142,255,.22), rgba(108,142,255,.03)); }
  .bars i:last-child { background: linear-gradient(180deg, rgba(52,211,153,.22), rgba(52,211,153,.03)); }
</style></head>
<body>
  <div class="glow"></div>
  <div class="grid"></div>
  <div class="bars">
    <i style="height:82%"></i><i style="height:79%"></i><i style="height:67%"></i><i style="height:67%"></i>
    <i style="height:74%"></i><i style="height:76%"></i><i style="height:67%"></i><i style="height:35%"></i>
  </div>
  <div class="vignette"></div>
  <div class="brandbar"><span class="word">Longhand</span><span class="pill">Agent Autopsy</span></div>
  <div class="wrap">
    <div class="rule"></div>
    <h1>github.com/karmsheel/longhand</h1>
    <div class="site">karmsheel.github.io/longhand</div>
    <div class="divider"></div>
    <div class="foot">Python stdlib only<span class="sep">·</span>Built with SubQ Savant<span class="sep">·</span><span class="tag">#BuiltWithSavant</span></div>
  </div>
</body></html>`;

/* ------------------------------------------------------------------ */
/* Page overlay (injected into docs/index.html at runtime only)        */
/* ------------------------------------------------------------------ */

const OVERLAY_JS = `(() => {
  if (window.__lhOverlay) return true;
  const st = document.createElement('style');
  st.id = 'lh-video-style';
  st.textContent = 'html{scroll-behavior:auto !important} *,*::before,*::after{transition:none !important;animation:none !important}';
  document.head.appendChild(st);

  const cur = document.createElement('div');
  cur.id = 'lh-cursor';
  cur.style.cssText = 'position:fixed;left:0;top:0;width:26px;height:28px;z-index:2147483646;pointer-events:none;will-change:transform;filter:drop-shadow(0 2px 3px rgba(10,16,28,.38));';
  cur.innerHTML = '<svg width="26" height="28" viewBox="0 0 26 28"><path d="M4 2.5 L4 22.5 L9.6 17.4 L13.2 25.2 L17 23.6 L13.5 15.9 L21.4 15.9 Z" fill="#141D2F" stroke="#FFFFFF" stroke-width="1.9" stroke-linejoin="round"/></svg>';
  document.body.appendChild(cur);

  const rip = document.createElement('div');
  rip.id = 'lh-ripple';
  rip.style.cssText = 'position:fixed;left:0;top:0;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:2.5px solid #1E4ED8;background:rgba(30,78,216,.14);z-index:2147483645;pointer-events:none;opacity:0;will-change:transform,opacity;';
  document.body.appendChild(rip);

  // Opaque caption band. It reserves the bottom 50 CSS px of the frame, so it can
  // never cover page content (page effectively gets a 1600x850 stage).
  const band = document.createElement('div');
  band.id = 'lh-band';
  band.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:50px;z-index:2147483647;display:none;align-items:center;justify-content:center;background:#141D2F;border-top:1px solid rgba(150,175,225,.22);box-shadow:0 -10px 26px rgba(20,29,47,.16);font-family:"Plus Jakarta Sans",system-ui,sans-serif;font-size:15px;font-weight:600;color:#EAF0FA;white-space:nowrap;letter-spacing:-0.005em;';
  band.innerHTML = '<div id="lh-band-main" style="display:flex;align-items:center;gap:11px"></div>' +
    '<div style="position:absolute;right:26px;top:0;height:50px;display:flex;align-items:center;font-family:\\'JetBrains Mono\\',monospace;font-size:11.5px;font-weight:400;color:#8CA1C4;letter-spacing:-0.01em">github.com/karmsheel/longhand</div>';
  document.body.appendChild(band);

  window.__lhCursor = (x, y) => {
    const c = document.getElementById('lh-cursor');
    if (c) c.style.transform = 'translate3d(' + (x - 4) + 'px,' + (y - 2.5) + 'px,0)';
  };
  window.__lhRipple = (x, y, s, o) => {
    const r = document.getElementById('lh-ripple');
    if (!r) return;
    r.style.opacity = o;
    r.style.transform = 'translate3d(' + x + 'px,' + y + 'px,0) scale(' + s + ')';
  };
  window.__lhCaption = (num, text) => {
    const c = document.getElementById('lh-band');
    const main = document.getElementById('lh-band-main');
    if (!c || !main) return;
    if (!text) { c.style.display = 'none'; return; }
    c.style.display = 'flex';
    main.innerHTML = '<span style="font-family:\\'JetBrains Mono\\',monospace;font-size:11.5px;font-weight:600;color:#FFFFFF;background:#1E4ED8;padding:3px 9px 3px 10px;border-radius:999px;letter-spacing:.06em">' + num + '</span><span>' + text + '</span>';
  };
  window.__lhOverlay = true;
  return true;
})()`;

/* ------------------------------------------------------------------ */
/* CDP plumbing                                                        */
/* ------------------------------------------------------------------ */

class CDP {
  constructor(ws) {
    this.ws = ws;
    this.nextId = 0;
    this.pending = new Map();
    this.listeners = new Map();
    ws.addEventListener('message', (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && this.pending.has(m.id)) {
        const p = this.pending.get(m.id);
        this.pending.delete(m.id);
        if (m.error) p.reject(new Error(`${p.method}: ${m.error.message}`));
        else p.resolve(m.result);
      } else if (m.method) {
        (this.listeners.get(m.method) || []).forEach((fn) => fn(m.params));
      }
    });
  }
  send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++this.nextId;
      this.pending.set(id, { resolve, reject, method });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }
}

let chromeProc = null;
let cdp = null;

async function launchChrome() {
  fs.rmSync(BUILD, { recursive: true, force: true });
  fs.mkdirSync(PROFILE, { recursive: true });
  fs.mkdirSync(UNIQ, { recursive: true });

  const args = [
    '--headless=new',
    '--remote-debugging-port=0',
    `--user-data-dir=${PROFILE}`,
    `--window-size=${VW},${VH}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-sync',
    '--disable-background-networking',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows',
    '--hide-scrollbars',
    '--force-color-profile=srgb',
    '--allow-file-access-from-files',
    'about:blank',
  ];
  chromeProc = spawn(CHROME, args, { stdio: ['ignore', 'ignore', 'pipe'] });
  let stderr = '';
  chromeProc.stderr.on('data', (d) => { stderr += d.toString(); });
  chromeProc.on('error', (e) => { log('chrome spawn error', e.message); });

  let port = null;
  for (let i = 0; i < 200; i++) {
    await sleep(100);
    try {
      const first = fs.readFileSync(path.join(PROFILE, 'DevToolsActivePort'), 'utf8').split('\n')[0];
      port = Number(first);
      if (port) break;
    } catch { /* not ready */ }
    if (chromeProc.exitCode !== null) break;
  }
  if (!port) throw new Error('Chrome did not expose a DevTools port.\n' + stderr.slice(-800));
  log(`chrome pid ${chromeProc.pid} on port ${port}`);

  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const page = targets.find((t) => t.type === 'page');
  if (!page) throw new Error('No page target found');

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
  cdp = new CDP(ws);

  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: VW, height: VH, deviceScaleFactor: DPR, mobile: false });
  await cdp.send('Emulation.setFocusEmulationEnabled', { enabled: true });
  try {
    await cdp.send('Browser.grantPermissions', { permissions: ['clipboardReadWrite', 'clipboardSanitizedWrite'] });
  } catch (e) {
    log('grantPermissions warn:', e.message);
  }
}

async function killChrome() {
  if (!chromeProc || chromeProc.exitCode !== null) return;
  try { await Promise.race([cdp.send('Browser.close'), sleep(3000)]); } catch { /* ignore */ }
  for (let i = 0; i < 30 && chromeProc.exitCode === null; i++) await sleep(100);
  if (chromeProc.exitCode === null) {
    log('chrome still alive, terminating own PID tree', chromeProc.pid);
    spawnSync('taskkill', ['/PID', String(chromeProc.pid), '/T', '/F'], { stdio: 'ignore' });
  } else {
    log('chrome closed');
  }
}

async function evaluate(expression) {
  const res = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (res.exceptionDetails) {
    throw new Error('evaluate failed: ' + (res.exceptionDetails.exception?.description || res.exceptionDetails.text));
  }
  return res.result.value;
}

async function navigate(url) {
  await cdp.send('Page.navigate', { url });
  for (let i = 0; i < 100; i++) {
    await sleep(100);
    try {
      const state = await evaluate('({ ready: document.readyState, href: String(location.href), text: (document.body ? document.body.innerText : "").trim().slice(0, 60) })');
      if (state.ready === 'complete') {
        if (state.href.startsWith('chrome-error') || !state.text) {
          throw new Error('navigation landed on an error page: ' + JSON.stringify(state));
        }
        return state;
      }
    } catch (e) {
      if (String(e.message).includes('error page')) throw e;
      /* context swapping during navigation */
    }
  }
  throw new Error('navigation did not complete: ' + url);
}

async function waitFonts(checks) {
  for (let i = 0; i < 60; i++) {
    try {
      const ok = await evaluate(`(async () => {
        await document.fonts.ready;
        const list = ${JSON.stringify(checks)};
        return list.every((f) => document.fonts.check(f));
      })()`);
      if (ok) return true;
    } catch { /* retry */ }
    await sleep(250);
  }
  log('WARN: some webfonts did not report loaded, falling back to system fonts');
  return false;
}

async function waitReportReady() {
  await waitFonts(['16px Newsreader', '16px "Plus Jakarta Sans"', '16px "JetBrains Mono"']);
  for (let i = 0; i < 80; i++) {
    try {
      const ok = await evaluate(`(() => !!document.querySelector('#sec-patch') && document.querySelectorAll('.finding').length > 0 && !!document.querySelector('#btn-copy-patch'))()`);
      if (ok) {
        await evaluate('new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))');
        return;
      }
    } catch { /* retry */ }
    await sleep(150);
  }
  throw new Error('report page did not render');
}

/* ------------------------------------------------------------------ */
/* Frame recorder                                                      */
/* ------------------------------------------------------------------ */

const clips = [];
let uniqueCount = 0;
let frameTotal = 0;

async function capture(frames = 1) {
  let lastErr;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const { data } = await cdp.send('Page.captureScreenshot', { format: 'png', optimizeForSpeed: true, fromSurface: true });
      const buf = Buffer.from(data, 'base64');
      if (buf.length < 5000) throw new Error('suspiciously small screenshot');
      if (uniqueCount === 0) {
        const w = buf.readUInt32BE(16);
        const h = buf.readUInt32BE(20);
        log(`first frame ${w}x${h} (${buf.length} bytes)`);
        if (w !== 1920 || h !== 1080) throw new Error(`expected 1920x1080, got ${w}x${h}`);
      }
      const file = `u_${String(uniqueCount++).padStart(4, '0')}.png`;
      fs.writeFileSync(path.join(UNIQ, file), buf);
      clips.push({ file, frames });
      frameTotal += frames;
      process.stdout.write('.');
      if (uniqueCount % 40 === 0) process.stdout.write(` [${uniqueCount} frames, ${(frameTotal / FPS).toFixed(1)}s]\n`);
      return;
    } catch (e) { lastErr = e; await sleep(250); }
  }
  throw new Error('capture failed: ' + lastErr.message);
}

/* ------------------------------------------------------------------ */
/* Interaction helpers                                                 */
/* ------------------------------------------------------------------ */

let cursorPos = [1512, 700];

async function setCursor(x, y) {
  cursorPos = [x, y];
  await evaluate(`window.__lhCursor(${x}, ${y})`);
}

async function realMove(x, y) {
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
}

async function glide(to, frames) {
  const from = cursorPos.slice();
  for (let i = 1; i <= frames; i++) {
    const e = easeOutCubic(i / frames);
    await setCursor(from[0] + (to[0] - from[0]) * e, from[1] + (to[1] - from[1]) * e);
    await capture(1);
  }
  await realMove(to[0], to[1]);
  await sleep(60);
}

async function clickAt(x, y) {
  await realMove(x, y);
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
}

async function clickWithRipple(x, y, steps = 12) {
  await clickAt(x, y);
  await sleep(120);
  for (let i = 0; i < steps; i++) {
    const p = i / (steps - 1);
    await evaluate(`window.__lhRipple(${x}, ${y}, ${(0.30 + p * 0.95).toFixed(3)}, ${(1 - p * 0.96).toFixed(3)})`);
    await capture(1);
  }
  await evaluate(`window.__lhRipple(${x}, ${y}, 0, 0)`);
}

async function setScroll(y) {
  await evaluate(`window.scrollTo(0, ${Math.round(y)})`);
}

async function scrollToY(fromY, toY, frames) {
  for (let i = 1; i <= frames; i++) {
    await setScroll(fromY + (toY - fromY) * easeInOutCubic(i / frames));
    await capture(1);
  }
  await setScroll(toY);
}

async function caption(num, text) {
  await evaluate(`window.__lhCaption(${JSON.stringify(num)}, ${JSON.stringify(text)})`);
}

async function centerOf(selector, index = 0, dx = 0, dy = 0) {
  const r = await evaluate(`(() => {
    const el = document.querySelectorAll(${JSON.stringify(selector)})[${index}];
    if (!el) return null;
    const b = el.getBoundingClientRect();
    return { x: b.left + b.width / 2, y: b.top + b.height / 2, top: b.top, left: b.left, w: b.width, h: b.height };
  })()`);
  if (!r) throw new Error(`element not found: ${selector}[${index}]`);
  return { x: Math.round(r.x + dx), y: Math.round(r.y + dy), top: r.top, left: r.left, w: r.width, h: r.height };
}

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

async function main() {
  if (!fs.existsSync(PAGE_HTML)) throw new Error('missing ' + PAGE_HTML);
  const introPath = path.join(BUILD, 'intro.html');
  const outroPath = path.join(BUILD, 'outro.html');

  const t0 = Date.now();
  await launchChrome(); // wipes BUILD, so card files are written after it
  fs.writeFileSync(introPath, INTRO_HTML, 'utf8');
  fs.writeFileSync(outroPath, OUTRO_HTML, 'utf8');

  if (process.env.LH_CARDS_ONLY) {
    fs.mkdirSync(CHECK_DIR, { recursive: true });
    await navigate(fileUrl(introPath));
    await waitFonts(['600 128px Newsreader', '500 30px "Plus Jakarta Sans"', '400 22px "JetBrains Mono"']);
    await sleep(250);
    const a = await cdp.send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(CHECK_DIR, 'preview_intro.png'), Buffer.from(a.data, 'base64'));
    await navigate(fileUrl(outroPath));
    await waitFonts(['500 68px Newsreader', '400 27px "JetBrains Mono"', '500 21px "Plus Jakarta Sans"']);
    await sleep(250);
    const b = await cdp.send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(CHECK_DIR, 'preview_outro.png'), Buffer.from(b.data, 'base64'));
    await killChrome();
    log('cards-only preview written');
    return;
  }

  // ---------- Scene 1: intro card (0:00 – 0:04) ----------
  log('scene 1: intro card');
  await navigate(fileUrl(introPath));
  await waitFonts(['600 112px Newsreader', '500 30px "Plus Jakarta Sans"', '400 22px "JetBrains Mono"']);
  await sleep(250);
  await capture(120); // 4.0s

  // ---------- Scene 2: hero + ledger + ablation (0:04 – 0:12) ----------
  log('scene 2: report hero');
  await navigate(fileUrl(PAGE_HTML));
  await waitReportReady();
  await evaluate(OVERLAY_JS);
  await evaluate('window.__lhCaption("01", "360 sessions · 4 coding agents · 1.2M tokens in one Savant call")');
  await setCursor(1512, 700);
  await setScroll(0);
  await sleep(150);
  await capture(60); // 2.0s at y=0

  const geom = await evaluate(`(() => {
    const pos = (sel) => { const b = document.querySelector(sel).getBoundingClientRect(); return { top: b.top + window.scrollY, h: b.height, left: b.left }; };
    return { timeline: pos('.timeline-box'), ablation: pos('#sec-ablation'), loops: pos('#sec-loops'), patch: pos('#sec-patch'), finding: pos('.finding'), receipt: pos('.finding [data-receipt]') };
  })()`);
  // Frame the 8-month timeline, the mode toggle and the whole comparison card together.
  const ABL = Math.round(geom.timeline.top) - 2;
  log('geometry', JSON.stringify(geom), 'ABL', ABL);

  await scrollToY(0, ABL, 42); // 1.4s eased
  await capture(60); // 2.0s hold on comparison card

  // cursor -> BM25 button
  const bm25 = await centerOf('[data-mode="retrieval"]');
  const full = await centerOf('[data-mode="full"]');
  log('bm25 at', bm25, 'full at', full);
  await glide([bm25.x, bm25.y], 11);
  await capture(68); // settle / read

  // ---------- Scene 3: live BM25 vs Savant toggle (0:12 – 0:20) ----------
  log('scene 3: BM25 / full toggle');
  await caption('02', 'BM25 baseline: 10,161 tokens · 2 multi-session loops');
  await clickWithRipple(bm25.x, bm25.y, 12);
  await capture(93); // hold retrieval ~3.5s
  const ledgerRet = await evaluate(`document.getElementById('rail-ledger').innerText.replace(/\\n+/g, ' | ')`);
  log('ledger (retrieval):', ledgerRet);

  await glide([full.x, full.y], 11);
  await capture(11);
  await caption('02', 'Full context: 1,201,703 tokens · 5 multi-session loops');
  await clickWithRipple(full.x, full.y, 12);
  await capture(92); // hold full ~3.1s
  const ledgerFull = await evaluate(`document.getElementById('rail-ledger').innerText.replace(/\\n+/g, ' | ')`);
  log('ledger (full):', ledgerFull);

  // ---------- Scene 4: friction loops + verbatim receipt (0:20 – 0:30) ----------
  log('scene 4: friction loops');
  const g2 = await evaluate(`(() => {
    const pos = (sel) => { const b = document.querySelector(sel).getBoundingClientRect(); return { top: b.top + window.scrollY, h: b.height, left: b.left }; };
    return { loops: pos('#sec-loops'), patch: pos('#sec-patch'), finding: pos('.finding'), receipt: pos('.finding [data-receipt]') };
  })()`);
  const LOOPS = Math.round(g2.finding.top - 196);
  log('loops geometry', JSON.stringify(g2), 'LOOPS', LOOPS);
  await scrollToY(ABL, LOOPS, 42); // 1.4s eased scroll
  await caption('03', 'Every finding cites quotes verified verbatim against the raw transcripts');
  await capture(15);

  // hover the first finding
  const findHover = await evaluate(`(() => { const b = document.querySelector('.finding').getBoundingClientRect(); return { x: b.left + 236, y: b.top + 42 }; })()`);
  await glide([findHover.x, findHover.y], 21);
  await capture(15);

  // cursor -> "Show transcript context"
  const toggle0 = await centerOf('.finding [data-toggle-snippet]');
  await glide([toggle0.x, toggle0.y], 11);
  await capture(16);
  await clickWithRipple(toggle0.x, toggle0.y, 12);
  const expanded = await evaluate(`(() => { const r = document.querySelector('.finding [data-receipt]'); const b = r.getBoundingClientRect(); const s = r.querySelector('.receipt-snippet'); const sb = s ? s.getBoundingClientRect() : null; return { receiptTop: Math.round(b.top + scrollY), receiptH: Math.round(b.height), snippetH: sb ? Math.round(sb.height) : 0, open: r.classList.contains('open') }; })()`);
  log('expanded receipt:', JSON.stringify(expanded));
  await capture(78); // hold ~2.6s

  // slow follow scroll to frame the receipt + snippet
  const receiptDocTop = expanded.receiptTop;
  const target2 = Math.round(receiptDocTop - 168);
  await scrollToY(LOOPS, target2, 27); // 0.9s
  const toggle2 = await centerOf('.finding [data-toggle-snippet]');
  await glide([toggle2.x, toggle2.y], 10); // keep the pointer on the button as the page slides
  await capture(62); // 2.4s hold

  // ---------- Scene 5: compiled AGENTS.md patch (0:30 – 0:37) ----------
  log('scene 5: AGENTS.md patch');
  const PATCH = Math.round(g2.patch.top - 24);
  await scrollToY(target2, PATCH, 42); // 1.4s eased scroll
  await caption('04', 'Friction loops compiled into a drop-in AGENTS.md patch');
  await capture(18);

  // freeze the 1800ms "Copied" reset so the confirmation stays on screen
  await evaluate(`(() => { if (!window.__lhST) { window.__lhST = window.setTimeout; window.setTimeout = function (fn, ms) { if (ms === 1800) return 0; return window.__lhST.apply(window, arguments); }; } return true; })()`);

  const copyBtn = await centerOf('#btn-copy-patch');
  await glide([copyBtn.x, copyBtn.y], 18);
  await capture(18);
  await clickWithRipple(copyBtn.x, copyBtn.y, 12);
  await sleep(200);
  const copyState = await evaluate(`(() => { const b = document.getElementById('btn-copy-patch'); if (b.textContent.trim() !== 'Copied') { b.textContent = 'Copied'; return 'patched-visual'; } return 'real-copied'; })()`);
  log('copy button state:', copyState);
  await capture(113); // hold ~3.8s

  const summary = await evaluate(`(() => ({
    mode: document.querySelector('.seg-btn.active')?.textContent.trim(),
    openReceipts: document.querySelectorAll('.receipt.open').length,
    copyLabel: document.getElementById('btn-copy-patch')?.textContent.trim(),
    scrollY: Math.round(window.scrollY)
  }))()`);
  log('end-of-page state:', JSON.stringify(summary));

  // ---------- Scene 6: outro card (0:37 – 0:41) ----------
  log('scene 6: outro card');
  await navigate(fileUrl(outroPath));
  await waitFonts(['500 68px Newsreader', '400 27px "JetBrains Mono"', '500 21px "Plus Jakarta Sans"']);
  await sleep(250);
  await capture(120); // 4.0s

  const durationSec = frameTotal / FPS;
  log(`captured ${uniqueCount} unique frames -> ${frameTotal} frames = ${durationSec.toFixed(2)}s`);

  await killChrome();
  cdp = null;

  if (durationSec < 38 || durationSec > 42) log(`WARN: duration ${durationSec.toFixed(2)}s outside 38–42s target`);
  if (uniqueCount < 100) throw new Error('too few frames captured');

  // ---------- Assemble 30fps sequence via hardlinks ----------
  fs.mkdirSync(SEQ, { recursive: true });
  let n = 0;
  let linked = 0;
  for (const clip of clips) {
    const src = path.join(UNIQ, clip.file);
    for (let k = 0; k < clip.frames; k++) {
      const dst = path.join(SEQ, `f_${String(n).padStart(5, '0')}.png`);
      try { fs.linkSync(src, dst); linked++; }
      catch { fs.copyFileSync(src, dst); }
      n++;
    }
  }
  if (n !== frameTotal) throw new Error(`sequence mismatch ${n} != ${frameTotal}`);
  log(`linked ${linked}/${n} frames into sequence`);

  // ---------- Encode ----------
  fs.mkdirSync(DOCS, { recursive: true });
  fs.rmSync(OUT_MP4, { force: true });

  let crf = 20;
  let encoded = false;
  for (let attempt = 0; attempt < 4; attempt++) {
    const args = [
      '-y', '-hide_banner', '-loglevel', 'error', '-stats',
      '-framerate', String(FPS),
      '-start_number', '0',
      '-i', path.join(SEQ, 'f_%05d.png'),
      '-c:v', 'libx264',
      '-preset', attempt === 0 ? 'medium' : 'slow',
      '-crf', String(crf),
      '-pix_fmt', 'yuv420p',
      '-r', String(FPS),
      '-g', '60',
      '-profile:v', 'high',
      '-level', '4.1',
      '-movflags', '+faststart',
      '-an',
      OUT_MP4,
    ];
    log(`ffmpeg encode: crf ${crf}, preset ${attempt === 0 ? 'medium' : 'slow'}`);
    const res = spawnSync(FFMPEG, args, { stdio: ['ignore', 'inherit', 'inherit'] });
    if (res.status !== 0) throw new Error('ffmpeg failed with status ' + res.status);
    const size = fs.statSync(OUT_MP4).size;
    log(`encoded: ${(size / 1024 / 1024).toFixed(2)} MB at crf ${crf}`);
    if (size <= 15 * 1024 * 1024) { encoded = true; break; }
    crf += 1;
  }
  if (!encoded) log('WARN: output still above 15 MB after crf bumps');

  // ---------- Verify ----------
  const probe = spawnSync(FFPROBE, [
    '-v', 'error', '-select_streams', 'v:0',
    '-show_entries', 'stream=codec_name,profile,width,height,pix_fmt,r_frame_rate,nb_frames,bit_rate:format=duration,size,format_name',
    '-of', 'json', OUT_MP4,
  ], { encoding: 'utf8' });
  if (probe.status !== 0) throw new Error('ffprobe failed: ' + probe.stderr);
  log('ffprobe:\n' + probe.stdout.trim());

  fs.rmSync(CHECK_DIR, { recursive: true, force: true });
  fs.mkdirSync(CHECK_DIR, { recursive: true });
  const marks = [
    ['check_02s_intro.png', 2],
    ['check_15s_bm25.png', 15],
    ['check_26s_loops.png', 26],
    ['check_34s_patch.png', 34],
  ];
  for (const [name, sec] of marks) {
    const out = path.join(CHECK_DIR, name);
    const r = spawnSync(FFMPEG, ['-y', '-hide_banner', '-loglevel', 'error', '-ss', String(sec), '-i', OUT_MP4, '-frames:v', '1', '-q:v', '1', out], { stdio: 'inherit' });
    if (r.status !== 0) throw new Error('frame extract failed at ' + sec + 's');
    log('check frame', name, `${(fs.statSync(out).size / 1024).toFixed(0)} KB`);
  }

  // ---------- Cleanup temp build dir ----------
  await sleep(400);
  try { fs.rmSync(BUILD, { recursive: true, force: true, maxRetries: 8, retryDelay: 300 }); } catch (e) { log('cleanup warn:', e.message); }

  log(`DONE in ${((Date.now() - t0) / 1000).toFixed(1)}s -> ${OUT_MP4}`);
}

main().catch(async (err) => {
  console.error('[video] FAILED:', err.stack || err.message);
  try { await killChrome(); } catch { /* ignore */ }
  process.exitCode = 1;
});
