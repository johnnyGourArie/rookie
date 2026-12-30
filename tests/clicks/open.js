// Opens Rookie's page, lets a story click through it, and prints what the story saw as JSON.
// `problems` lists what the browser complained about, and what a person would see at a glance (look.js).
// tests/browser.py starts this:   node typed.js PORT [390x664] [FOLDER FOR PICTURES]
// BROWSER=webkit runs the story in what Safari is made of, and BROWSER=firefox in Firefox.
const look = require('./look');
const engine = process.env.BROWSER || 'chromium';
const LAUNCH = {
  chromium: (width, mic) => ({
    ignoreDefaultArgs: width < 800 ? [] : ['--hide-scrollbars'],                    // a computer may show them all the time
    args: mic ? ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] : [] }),
  firefox: (width, mic) => ({ firefoxUserPrefs: mic ? { 'media.navigator.streams.fake': true, 'media.navigator.permission.disabled': true } : {} }),
  webkit: () => ({}),                                             // it has no microphone, not even a pretend one
};

module.exports = async (story, { mic = false, pretend = null, path = '/', ready = '#levels select' } = {}) => {
  const [port, size = '1280x860', shots] = process.argv.slice(2);
  const [width, height] = size.split('x').map(Number);
  const browser = await require('playwright')[engine].launch(LAUNCH[engine](width, mic));
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: shots ? 2 : 1, hasTouch: width < 800 });
  page.setDefaultTimeout(20000);
  if (pretend) await page.addInitScript(pretend);               // runs in the page before its own code
  // An answer of the server is seen here before the page has read it. So the page counts what it is still waiting for.
  await page.addInitScript(() => {
    const ask = window.fetch;
    window.unread = {};
    window.fetch = async (address, ...rest) => {
      const { pathname } = new URL(address, location.href), count = (by) => { window.unread[pathname] = (window.unread[pathname] || 0) + by; };
      count(1);
      const answer = await ask(address, ...rest).catch((error) => { count(-1); throw error; }), json = answer.json.bind(answer);
      answer.json = () => json().finally(() => setTimeout(count, 0, -1));       // after what the page does with it
      return answer;
    };
  });
  const problems = [];
  page.on('pageerror', (e) => problems.push(e.message));
  page.on('console', (m) => {
    const mine = engine === 'webkit' && shots && m.text().startsWith('Refused to apply a stylesheet');     // for the picture
    if (['error', 'warning'].includes(m.type()) && !mine) problems.push(m.text());
  });

  const answered = (path) => {
    const done = page.waitForResponse((r) => new URL(r.url()).pathname === path, { timeout: 60000 })
      .then(() => page.waitForFunction((path) => !window.unread[path], path));
    done.catch(() => {});                                       // when a story breaks off before this, its own error is the one to read
    return done;
  };
  const tools = {
    page, answered,
    tab: (name) => page.click(`nav button[data-tab="${name}"]`),
    // Presses a button and waits for the answer to the request behind it.
    async press(selector, path) { const done = answered(path); await page.click(selector); await done; },
    // The same for a long job. When it has ended, the page asks for the state again.
    async job(selector) { const done = answered('/state'); await page.click(selector); await done; },
    async say(line) {
      await page.waitForSelector('#speak:not(.waiting)');       // Rookie has finished its answer
      await page.fill('#words', line);
      const done = answered('/say'), said = await page.locator('.bubble.caller').count();
      await page.press('#words', 'Enter');
      await done;                                               // the bubbles come by another way, and may be a little later
      await page.waitForFunction((said) => document.querySelectorAll('.bubble.caller').length > said
        && [...document.querySelectorAll('.bubble')].at(-1).matches('.rookie:not(.thinking)'), said);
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
    // What Rookie waits for has to be in sight where the page has scrolled to by itself, and nothing may lie over it.
    async inSight(...buttons) {
      const { width, height } = page.viewportSize();
      await page.waitForTimeout(700);                           // it scrolls smoothly
      for (const button of buttons) {
        const free = await page.$eval(button, (b) => {
          const { x, width, top, bottom } = b.getBoundingClientRect();
          return [top + 3, bottom - 3].every((y) => b.contains(document.elementFromPoint(x + width / 2, y)));
        });
        if (!free) problems.push(`${width}x${height}: ${button} is not in sight`);
      }
    },
    // Somebody with only a keyboard: the Tab key goes from the first thing on the page to the last. Wherever it stops, that has to
    // be seen. Returns the number of stops.
    async walk(where) {
      await page.evaluate(() => {
        window.walked = new Set();
        [...document.querySelectorAll('a, button')].find((one) => !one.closest('[inert]') && one.checkVisibility()).focus();
      });
      for (let stops = 0; ; stops += 1) {
        await page.keyboard.press('Tab');
        const stop = await page.evaluate(async () => {
          const one = document.activeElement, box = one.matches('[type=radio], [type=checkbox]') ? one.closest('label') : one;
          if (one === document.body || window.walked.has(one)) return null;
          window.walked.add(one);
          const place = () => JSON.stringify(box.getBoundingClientRect());
          for (let was; was !== place(); await new Promise((go) => setTimeout(go, 50))) was = place();          // it may scroll
          const { x, y, width, height } = box.getBoundingClientRect(), parts = [0.2, 0.5, 0.8];
          box.style.pointerEvents = 'auto';                       // it can be seen, even if nobody can press it right now
          const isSeen = parts.some((far) => parts.some((deep) => box.contains(document.elementFromPoint(x + width * far, y + height * deep))));
          box.style.pointerEvents = '';
          return { name: one.ariaLabel || one.id || (one.labels?.[0] || one).textContent.trim().slice(0, 30), isSeen };
        });
        if (!stop) return stops;
        if (!stop.isSeen) problems.push(`${where}: the keyboard is on “${stop.name}”, and nobody can see that`);
      }
    },
    lastWords: () => page.locator('.bubble.rookie:not(.thinking)').last().textContent(),
    bubbles: () => page.$$eval('.bubble', (all) => all.map((b) => ({
      who: b.classList[1], text: b.querySelector('p').textContent, english: b.querySelector('.english')?.textContent,
      direction: getComputedStyle(b).direction }))),
    count: 0,
    async shot(name) {
      tools.count += 1;
      for (const flaw of await page.evaluate(look)) problems.push(`${name}: ${flaw}`);
      if (!shots) return;
      await page.waitForTimeout(700);                           // things have moved into place
      await page.screenshot({ path: `${shots}/${String(tools.count).padStart(2, '0')}-${name}.png` });
    },
  };
  try {
    await page.goto(`http://127.0.0.1:${port}${path}`);
    await page.waitForSelector(ready, { state: 'attached' });
    const seen = await story(tools);
    console.log(JSON.stringify({ ...seen, problems }));
  } catch (error) {                                             // where did it stop?
    console.error(await page.evaluate(() => JSON.stringify({
      at: location.hash, tour: document.body.dataset.tour, hint: document.querySelector('#hint')?.textContent, line: window.rookie?.sound?.line,
      players: (window.players || []).map((one) => [one.currentTime, one.duration, one.paused, one.ended, one.readyState]),
    })).catch(String));
    throw error;
  } finally {
    await browser.close();
  }
};
