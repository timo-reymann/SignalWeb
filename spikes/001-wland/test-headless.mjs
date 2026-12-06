// Spike 001 test harness: connect to the wlandr relay from Node, no browser.
//   node spikes/001-wland/test-headless.mjs ws://127.0.0.1:8080/ws out-dir
//
// 1. lists windows signal-desktop created
// 2. takes a screenshot of the desktop
// 3. types a probe string into the focused app
// 4. screenshots again so the typed text is verifiable in the pixels
import { createHeadless, encodePNG } from 'wland/headless';
import { mkdirSync, writeFileSync } from 'node:fs';

// default output next to the caller's cwd, never a publicly writable dir
const [link = 'ws://127.0.0.1:8080/ws', outDir = './spike-shots'] = process.argv.slice(2);
const hl = await createHeadless({ link });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
mkdirSync(outDir, { recursive: true });

// wait for signal-desktop's window to show up (the app may take a while)
// windows() is sync, so poll on a timer and await exactly one promise
// (S9382: no await inside a loop)
const waitFor = (ready, timeoutMs, stepMs) => new Promise((resolve) => {
  const started = Date.now();
  const timer = setInterval(() => {
    if (ready() || Date.now() - started > timeoutMs) {
      clearInterval(timer);
      resolve(ready());
    }
  }, stepMs);
});
await waitFor(() => hl.windows().length > 0, 60000, 1000);
const wins = hl.windows();
if (!wins) {
  console.error('RESULT: no window appeared within 60s');
  process.exit(1);
}
console.log('WINDOWS:', JSON.stringify(wins.map((w) => ({
  title: w.title, appId: w.appId, size: [w.width ?? w.box?.width, w.height ?? w.box?.height],
}))));

const shot = (name) => encodePNG(hl.screenshot()).then((png) => {
  writeFileSync(`${outDir}/${name}.png`, png);
  console.log(`SHOT: ${outDir}/${name}.png`);
});
await shot('01-initial');

// focus + type probe text (headless sends evdev keys directly)
const w = wins[0];
w.focus?.();
await sleep(500);
hl.type('wland-spike-typing-probe');
await sleep(1500);
await shot('02-typed');
console.log('RESULT: OK');
hl.dispose?.();
process.exit(0);
