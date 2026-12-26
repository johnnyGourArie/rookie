// By voice, on a private copy: the study, one spoken answer, then a whole call in Hebrew.
// The browser's pretend microphone beeps, and tests/browser.py decides what was "heard".
const pretend = () => {                           // remember every line the page plays, and whether it ended
  window.played = [];
  const Real = window.Audio;
  window.Audio = function () {
    const audio = new Real(), start = audio.play.bind(audio);
    audio.play = () => { if (window.rookie.sound.line) window.played.push({ ended: false }); return start(); };
    audio.addEventListener('ended', () => { if (window.played.length) window.played.at(-1).ended = true; });
    return audio;
  };
};

require('./open')(async ({ page, tab, press, job, bubbles, shot }) => {
  const seen = { firstTab: await page.getAttribute('.view.active', 'id'), suggests: [] };
  let sounds = 0;
  const heardIt = () => {                         // Rookie said one more thing, to the end
    sounds += 1;
    return page.waitForFunction((n) => window.played.length >= n && !rookie.sound.line && window.played.every((s) => s.ended), sounds);
  };
  const letGo = () => page.evaluate(() => document.activeElement?.blur());
  const key = (key) => page.evaluate((key) => {   // held for a moment, so it repeats
    for (const repeat of [false, true, true]) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key, code: 'KeyM', altKey: true, repeat }));
    }
  }, key);
  const speak = async (key_) => {
    await letGo();
    const answer = page.waitForResponse((r) => r.url().includes('/audio'));
    await key(key_);
    await page.waitForFunction(() => rookie.sound.recorder?.state === 'recording');
    await page.waitForTimeout(400);               // something to record
    await key(key_);
    return answer;
  };

  seen.suggests.push(await page.textContent('#next'));
  await job('#next');
  await page.waitForFunction(() => document.querySelectorAll('.finding').length === 6);
  await page.waitForSelector('#ringing', { state: 'visible' });
  await page.click('#not-now');

  await letGo();
  await page.keyboard.press('Alt+r');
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
  await page.waitForFunction((old) => document.getElementById('next').textContent !== old, seen.suggests[0]);
  await page.waitForFunction(() => !document.querySelector('#next').hidden);
  seen.suggests.push(await page.textContent('#next'));
  await shot('answers');

  await page.click('#next');
  await page.check('[name=language][value=he]', { force: true });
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
  seen.bubbles = await bubbles();
  seen.steps = await page.$$eval('#actions .step', (all) => all.map((step) => step.querySelector('b').textContent));
  seen.permission = await page.textContent('#actions .gate');
  seen.learned = await page.locator('.rules .rule.trainer').count();

  // Two quick presses are one, and a voice that arrives late does not talk over the caller.
  await page.evaluate(() => { for (let i = 0; i < 2; i++) rookie.toggleMic(document.getElementById('mic'), false, 'he'); });
  await page.waitForFunction(() => rookie.sound.recorder?.state === 'recording');
  await page.evaluate(() => rookie.play({ url: '/sound/0' }));
  await page.waitForTimeout(400);
  seen.talkedOver = await page.evaluate((before) => window.played.length > before, sounds);
  await page.evaluate(() => { const { sound } = rookie; sound.recorder.onstop = null; sound.recorder.stop(); sound.recorder = null; });
  seen.sounds = await page.evaluate(() => window.played);
  return seen;
}, { mic: true, pretend });
