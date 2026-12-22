// By voice, on a private copy: the study, one spoken answer, then a whole call in Hebrew.
// The browser's pretend microphone beeps, and tests/browser.py decides what was "heard".
require('./open')(async ({ page, tab, press, job, shot }) => {
  const seen = { hints: [] };
  await page.evaluate(() => {                     // remember every sound the page plays
    window.played = [];
    const Real = window.Audio;
    window.Audio = function (url) {
      const audio = new Real(url), entry = { url, ended: false };
      window.played.push(entry);
      audio.addEventListener('ended', () => { entry.ended = true; });
      return audio;
    };
  });
  let sounds = 0;
  const heardIt = () => {                         // Rookie said one more thing, to the end
    sounds += 1;
    return page.waitForFunction((n) => window.played.length >= n && !audio && window.played.every((s) => s.ended), sounds);
  };
  const letGo = () => page.evaluate(() => document.activeElement?.blur());
  const key = (key) => page.evaluate((key) => {   // held for a moment, so it repeats
    for (const repeat of [false, true, true]) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key, code: 'KeyM', repeat }));
    }
  }, key);
  const speak = async (key_) => {
    await letGo();
    const answer = page.waitForResponse((r) => r.url().includes('/audio'));
    await key(key_);
    await page.waitForFunction(() => recorder?.state === 'recording');
    await page.waitForTimeout(400);               // something to record
    await key(key_);
    return answer;
  };

  seen.firstTab = await page.getAttribute('.view.active', 'id');
  seen.hints.push(await page.textContent('#hint'));
  await job('#run-study');
  await page.waitForFunction(() => document.querySelectorAll('.finding').length === 6);

  await letGo();
  await page.keyboard.press('r');
  await page.waitForSelector('#ringing', { state: 'visible' });
  await press('#pick-up', '/ring');
  await heardIt();
  await speak('m');
  await page.waitForFunction(() => document.getElementById('q-number').textContent === 'Question 2 of 3');
  await heardIt();
  for (const choice of ['calls', 'handbook']) {
    await press(`#interview [data-choice="${choice}"]`, '/answer');
    await heardIt();
  }
  await page.waitForSelector('#interview', { state: 'hidden' });
  await page.waitForFunction((old) => document.getElementById('hint').textContent !== old, seen.hints[0]);
  seen.hints.push(await page.textContent('#hint'));
  await shot('answers');

  await tab('call');
  await page.selectOption('#language', 'he');
  await press('#start', '/call');
  await heardIt();
  for (let line = 1; line <= 4; line++) {
    const answer = speak('צ');                    // what M types on a Hebrew keyboard
    if (line === 2) {                             // the digits: now Rookie can act, and asks first
      await page.waitForSelector('#approval', { state: 'visible' });
      await shot('it-asks-first');
      await page.click('#allow');
    }
    await answer;
    await heardIt();
  }
  await page.waitForFunction(() => [...document.querySelectorAll('.bubble')].every((b) => b.querySelector('.english')));
  await shot('a-call-in-hebrew');
  seen.bubbles = await page.$$eval('.bubble', (all) => all.map((b) => ({
    who: b.classList[1], text: b.firstChild.data, english: b.querySelector('.english').textContent,
    direction: getComputedStyle(b).direction })));
  seen.steps = await page.$$eval('#actions li', (all) => all.map((b) => b.textContent));
  seen.learned = await page.locator('.rule.learned').count();

  // Two quick presses are one, and a voice that arrives late does not talk over the caller.
  await page.evaluate(() => { for (let i = 0; i < 2; i++) toggleMic(document.getElementById('mic'), ''); });
  await page.waitForFunction(() => recorder?.state === 'recording');
  seen.talkedOver = await page.evaluate((before) => { play('/sound/0'); return window.played.length > before; }, sounds);
  await page.evaluate(() => { recorder.onstop = null; recorder.stop(); recorder = null; });
  seen.sounds = await page.evaluate(() => window.played);
  return seen;
}, { mic: true });
