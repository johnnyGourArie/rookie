// The recorded first day, as a visitor sees it: listen, pause, jump to every chapter, watch it all, look around.
const pretend = () => {                           // measure every voice that is played to its end, and count the tones
  window.heard = [];
  window.players = [];
  window.tones = 0;
  const Real = window.Audio, tone = AudioContext.prototype.createOscillator;
  AudioContext.prototype.createOscillator = function () { window.tones += 1; return tone.call(this); };
  window.Audio = function () {
    const audio = new Real();
    window.players.push(audio);
    audio.addEventListener('ended', () => { if (window.rookie?.sound.line) window.heard.push([window.rookie.sound.line.seconds, audio.duration]); });
    return audio;
  };
};

require('./open')(async ({ page, walk, shot }) => {
  const seen = { rules: [], views: [], chapters: await page.$$eval('.parts button', (all) => all.map((one) => one.textContent)) };
  const is = (what) => page.waitForFunction((what) => document.body.dataset.tour === what, what);
  const chapter = (n) => page.waitForFunction((n) => location.hash === `#${n}`, n);
  await shot('cover');
  seen.covered = await page.evaluate(() => {
    const [text, head] = ['#cover .words', '#cover-figure'].map((part) => document.querySelector(part).getBoundingClientRect());
    return head.top < text.bottom - 1 && head.left < text.right - 1;
  });
  await page.evaluate(() => {                     // all along: does what Rookie says fit in its corner?
    window.cut = new Set();
    setInterval(() => {
      const [corner, date, says] = ['#stage', '#status', '.says'].map((part) => document.querySelector(part).getBoundingClientRect());
      if (says.top < Math.max(corner.top, date.bottom) - 1 || says.bottom > corner.bottom + 1) window.cut.add(document.querySelector('.says').innerText);
    }, 20);
  });

  await page.click('#begin');
  await is('playing');
  await page.waitForFunction(() => window.heard.length >= 2, null, { timeout: 30000 });
  seen.heard = await page.evaluate(() => window.heard);

  await page.keyboard.press(' ');                 // the space bar pauses, and nothing moves on
  await is('paused');
  const hint = () => page.textContent('#hint'), before = await hint();
  await page.waitForTimeout(1500);
  seen.stoodStill = await hint() === before;
  await page.click('.parts button:nth-child(2)');
  await page.waitForSelector('#pick-up', { state: 'visible' });
  seen.inThePause = await page.evaluate(async () => {
    const pause = document.querySelector('.bar-of-tour > button'), wait = (ms) => new Promise((go) => setTimeout(go, ms));
    pause.click();                                // while the phone rings
    const before = window.tones;
    await wait(3000);
    document.querySelector('.parts button:nth-child(4)').click();
    pause.click();                                // before Rookie has said a word
    await wait(1000);
    return [window.tones - before, window.players.filter((one) => !one.paused).length, document.querySelector('#hint').textContent.length > 0];
  });
  await page.click('.parts button:nth-child(3)');
  await chapter(3);
  await page.keyboard.press(' ');
  await is('paused');
  seen.stops = await walk('paused before a call');

  await page.click('.bar-of-tour [aria-label=Sound]');
  await page.evaluate(() => window.rookie.setSpeed(16));
  for (let n = 1; n <= 7; n++) {                  // what the page knows at the start of each chapter
    await page.click(`.parts button:nth-child(${n})`);
    await chapter(n);
    await page.waitForFunction(() => document.querySelector('.view.active'));
    seen.rules.push(await page.textContent('#rule-count'));
    seen.views.push(await page.getAttribute('.view.active', 'id'));
  }

  await page.click('.parts button:nth-child(1)');
  for (let n = 1; n <= 7; n++) {
    await chapter(n);
    await shot(`chapter-${n}`);
  }
  await is('over');
  await page.waitForSelector('#ending', { state: 'visible' });
  await shot('the-end');
  seen.took = await page.evaluate(() => window.rookie.took);
  await page.click('#look-around');
  seen.numbers = await page.$$eval('.big', (all) => all.map((one) => one.textContent));

  await page.click('nav [data-tab=call]');
  await page.click('#caller button:has-text("New call")');
  await page.click('#start');                     // it is a recording, so nobody picks up
  await page.waitForSelector('#toast', { state: 'visible' });
  seen.toast = await page.textContent('#toast');
  await shot('look-around');
  seen.cut = await page.evaluate(() => [...window.cut]);
  return seen;
}, { ready: '#begin:not([disabled])', path: '/rookie/', pretend });
