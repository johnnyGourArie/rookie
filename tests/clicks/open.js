// Opens Rookie's page, lets a story click through it, and prints what the story saw as JSON.
// Whatever the browser complained about is in `problems`. tests/browser.py starts this.
const { chromium } = require('playwright');

module.exports = async (story, { mic = false, pretend = null } = {}) => {
  const [port, shots] = process.argv.slice(2);
  const browser = await chromium.launch({
    args: mic ? ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] : [] });
  const page = await browser.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: shots ? 2 : 1 });
  page.setDefaultTimeout(20000);
  if (pretend) await page.addInitScript(pretend);               // runs in the page before its own code
  const problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) problems.push(m.text()); });

  const answered = (path) => page.waitForResponse((r) => new URL(r.url()).pathname === path, { timeout: 60000 });
  const tools = {
    page,
    tab: (name) => page.click(`nav button[data-tab="${name}"]`),
    // Presses a button and waits for the answer to the request behind it.
    async press(selector, path) { const done = answered(path); await page.click(selector); await done; },
    // The same for a long job. When it has ended, the page asks for the state again.
    async job(selector) { const done = answered('/state'); await page.click(selector); await done; },
    async say(line) {
      await page.fill('#words', line);
      const done = answered('/say');
      await page.press('#words', 'Enter');
      await done;
    },
    // Says something that makes Rookie ask the trainer first, and lets it.
    async sayAndAllow(line, before = async () => {}) {
      const done = tools.say(line);
      await page.waitForSelector('#approval', { state: 'visible' });
      const question = await page.textContent('#approval-text');
      await before();
      await page.click('#allow');
      await done;
      return question;
    },
    count: 0,
    async shot(name) {
      tools.count += 1;
      if (shots) await page.screenshot({ path: `${shots}/${String(tools.count).padStart(2, '0')}-${name}.png` });
    },
  };
  try {
    await page.goto(`http://127.0.0.1:${port}/`);
    await page.waitForSelector('#levels select', { state: 'attached' });
    const seen = await story(tools);
    console.log(JSON.stringify({ ...seen, problems }));
  } finally {
    await browser.close();
  }
};
