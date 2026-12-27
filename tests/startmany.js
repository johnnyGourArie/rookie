// node startmany.js PORT SECONDS WORKERS [SIZE] : a fresh Firefox again and again. Opens the page, clicks the second tab as soon as the page is drawn, and
// looks if it is there. Everything that happened in the page is written down, and printed for the starts where it isn't.
const { firefox } = require('playwright');
const [port, seconds, workers, size = '390x664'] = process.argv.slice(2), [width, height] = size.split('x').map(Number), end = Date.now() + 1000 * seconds;
const spy = () => {
  const log = window.log = [], note = (...what) => log.push([Math.round(performance.now()), ...what]);
  for (const kind of ['pointerdown', 'mousedown', 'mouseup', 'click'])
    addEventListener(kind, (e) => note(kind, e.target.closest?.('button')?.dataset.tab || e.target.id || e.target.tagName, Math.round(e.clientX), Math.round(e.clientY)), true);
  const ask = window.fetch; window.fetch = (...a) => { note('asks', String(a[0])); return ask(...a); };
  const Source = window.EventSource;
  window.EventSource = class extends Source {
    constructor(...a) { super(...a); note('opens the events'); this.addEventListener('message', (m) => note('event', m.data.slice(0, 90))); this.addEventListener('error', () => note('events lost', this.readyState)); }
  };
  new MutationObserver((all) => { for (const one of all) if (one.target.matches?.('.view')) note('view', one.target.id, one.target.className); })
    .observe(document, { subtree: true, attributes: true, attributeFilter: ['class'] });
  for (const kind of ['focus', 'blur', 'visibilitychange', 'load', 'DOMContentLoaded']) addEventListener(kind, () => note(kind), true);
};
const starts = [];
async function work() {
  while (Date.now() < end) {
    const browser = await firefox.launch(process.env.FF ? { channel: 'moz-firefox', executablePath: process.env.FF } : {});
    try {
      const page = await browser.newPage({ viewport: { width, height }, hasTouch: width < 800 });
      await page.addInitScript(spy);
      await page.goto(`http://127.0.0.1:${port}/`);
      await page.waitForSelector('#levels select', { state: 'attached' });
      const drawn = await page.evaluate(() => Math.round(performance.now()));
      await page.click('nav button[data-tab="call"]');
      await page.waitForTimeout(500);
      const view = await page.getAttribute('.view.active', 'id'), log = await page.evaluate(() => window.log);
      starts.push({ view, drawn, clicks: log.filter((one) => one[1] === 'click').length, missed: log.some((one) => one[1] === 'pointerdown' && one[2] !== 'call') });
      if (view !== 'call') console.log('LOST', JSON.stringify({ view, drawn, log }));
    } catch (error) { console.log('BROKE', error.message.slice(0, 200)); } finally { await browser.close(); }
  }
}
Promise.all(Array.from({ length: Number(workers) }, work)).then(() => {
  const lost = starts.filter((one) => one.view !== 'call'), drawn = starts.map((one) => one.drawn).sort((a, b) => a - b);
  console.log(`FIRST CLICK MISSED ${starts.filter((one) => one.missed).length}, and there all the same ${starts.filter((one) => one.missed && one.view === 'call').length}`);
  console.log(`STARTS ${starts.length} LOST ${lost.length}, of these without any click in the page ${lost.filter((one) => !one.clicks).length}; drawn after ${drawn[0]} to ${drawn.at(-1)} ms`);
});
