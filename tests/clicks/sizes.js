// The recorded day on every size of screen, without waiting for it: does each sentence fit, and can each button be reached?
// The page has a scroll bar here, so it is even 15 pixels narrower than these numbers. The last two are what is left of a screen
// when somebody zooms in very far. No call fits in there, so the page has to follow its newest line.
const SIZES = ['320x568', '360x640', '375x553', '390x664', '430x932', '480x320', '568x320', '667x331', '844x340', '768x1024', '1024x768', '1280x720', '1920x1080'];
const TINY = ['360x400', '320x256'];

require('./open')(async ({ page, walk }) => {
  const seen = { cut: [], hidden: [], nameless: [], wide: [] };
  await page.click('#begin-quietly');
  await page.waitForFunction(() => document.body.dataset.tour === 'playing');
  await page.click('.bar-of-tour > button');                    // pause
  await page.evaluate(async () => { window.rookieParts = { ...await import('./core.js'), ...await import('./story.js') }; });
  for (const size of [...SIZES, ...TINY]) {
    const [width, height] = size.split('x').map(Number);
    await page.setViewportSize({ width, height });
    const found = await page.evaluate(() => {
      const { open, close, CHAPTERS } = window.rookieParts, found = { cut: [], hidden: [], nameless: [], wide: [], sentences: 0 };
      const box = (what) => document.querySelector(what).getBoundingClientRect();
      const hint = document.getElementById('hint'), said = CHAPTERS.map(({ play }) => play.toString()).join('\n');
      for (const [, text] of said.matchAll(/say\("(.*?)"[,)]/g)) {
        hint.textContent = text;
        found.sentences += 1;
        const corner = box('#stage'), says = box('.says');
        if (says.top < corner.top - 1 || says.bottom > corner.bottom + 1 || says.right > innerWidth || hint.scrollWidth > hint.clientWidth) found.cut.push(text);
      }
      const canPress = (button) => {                            // what is on top in its middle is the button itself
        const { left, top, width, height } = button.getBoundingClientRect();
        return button.contains(document.elementFromPoint(left + width / 2, top + height / 2));
      };
      const check = (buttons, scroll) => {
        for (const button of buttons) {
          if (!button.getClientRects().length) continue;
          if (scroll) button.scrollIntoView({ block: 'nearest', behavior: 'instant' });
          if (!canPress(button)) found.hidden.push(button.id || button.ariaLabel || button.textContent);
          if (!(button.ariaLabel || button.innerText).trim()) found.nameless.push(button.className);
        }
      };
      check(document.querySelectorAll('.bar-of-tour button, .top button'));
      for (const id of ['ringing', 'interview', 'knowledge', 'ending']) {
        open(id);
        for (const one of document.getAnimations()) if (one.effect.getTiming().iterations !== Infinity) one.finish();
        check(document.querySelectorAll(`#${id} button, #${id} a`), id !== 'ringing' || innerHeight < 300);      // a call has to be seen at once
        close(id);
      }
      if (document.documentElement.scrollWidth > innerWidth) found.wide.push(`${document.documentElement.scrollWidth} pixels`);
      return found;
    });
    seen.sentences = found.sentences;
    for (const what of ['cut', 'hidden', 'nameless', 'wide']) seen[what].push(...found[what].map((one) => `${size}: ${one}`));
  }
  seen.sizes = SIZES.length + TINY.length;

  // While a line is the newest one: how much of it can be seen, between what Rookie says and the bar?
  seen.followed = [];
  await page.evaluate(() => window.rookie.setSpeed(2));         // slow enough for the page to finish its scrolling
  for (const size of TINY) {
    const [width, height] = size.split('x').map(Number);
    await page.setViewportSize({ width, height });
    await page.click('.parts button:nth-child(3)');             // a call in Hebrew, with the English under each line
    const pixels = await page.evaluate(() => new Promise((done) => {
      const most = [], [says, talk, bar] = document.querySelectorAll('#stage, #talk, .bar-of-tour'), box = (one) => one.getBoundingClientRect();
      talk.replaceChildren();
      const look = setInterval(() => {
        const lines = talk.querySelectorAll('.bubble:not(.thinking)'), newest = lines.length && box(lines[lines.length - 1]);
        if (newest) most[lines.length - 1] = Math.max(most[lines.length - 1] || 0,
          Math.min(newest.bottom, box(talk).bottom, box(bar).top) - Math.max(newest.top, box(talk).top, box(says).bottom));
        if (lines.length > 4) { clearInterval(look); done(most); }
      }, 50);
    }));
    seen.followed.push(...pixels.slice(0, 4).map(Math.round));
  }

  // With only a keyboard, in the paused tour: what the Tab key stops at is not behind what Rookie says. The shade reaches the bar.
  seen.stops = [];
  seen.unshaded = [];
  // The pause also stops a scroll that is on its way. After a look around, Play goes back to what Rookie talks about.
  seen.drifted = [];
  seen.back = [];
  const play = async () => {
    await page.click('.bar-of-tour > button');
    seen.back.push(await page.waitForFunction(() => {
      const [lit, says, bar] = ['.light.on i', '#stage', '.bar-of-tour'].map((part) => document.querySelector(part)?.getBoundingClientRect());
      return lit && lit.bottom > says.bottom + 20 && lit.top < bar.top - 20;
    }, null, { timeout: 3000 }).then(() => true, () => false));
  };
  for (const size of TINY) {
    const [width, height] = size.split('x').map(Number);
    await page.setViewportSize({ width, height });
    for (const early of [true, false]) {                        // before the chapter begins, and while the page moves
      seen.drifted.push(await page.evaluate(async (early) => {
        const pictures = async (n) => { for (; n > 0; n -= 1) await new Promise(requestAnimationFrame); };
        const [chapter, pause] = ['.parts button:nth-child(3)', '.bar-of-tour > button'].map((part) => document.querySelector(part));
        pause.click();
        await pictures(3);
        scrollTo(0, 0);                                         // a chapter begins at the top, and here the page is there already
        await pictures(3);
        chapter.click();
        while (!early && scrollY === 0) await pictures(1);
        pause.click();
        await pictures(3);
        const at = scrollY;
        await pictures(60);
        return Math.round(scrollY - at);
      }, early));
      if (early) await play();
    }
    seen.stops.push(await walk(`${size}, paused`));
    seen.unshaded.push(await page.evaluate(() => {
      const [shade, bar] = ['.light', '.bar-of-tour'].map((part) => document.querySelector(part).getBoundingClientRect());
      return Math.round(bar.top - shade.bottom);
    }));
    await play();
  }
  return seen;
}, { path: '/rookie/', ready: '#begin:not([disabled])' });
