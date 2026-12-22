// With no speech keys the browser speaks and listens itself. Pretend ones stand in for that here.
const pretend = () => {
  window.spoken = [];
  window.toHear = [];                             // what the ears write down next
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  Object.defineProperty(window, 'speechSynthesis', { value: {
    getVoices: () => [{ lang: 'en-US' }, { lang: 'he-IL' }],
    speak(line) { spoken.push({ text: line.text, lang: line.lang }); setTimeout(() => line.onend(), 30); },
    cancel() {},
  } });
  window.SpeechRecognition = class {
    start() {}
    stop() {
      const heard = Object.assign([{ transcript: toHear.shift() }], { isFinal: true });
      this.onresult({ resultIndex: 0, results: [heard] });
      this.onend();
    }
  };
};

require('./open')(async ({ page, tab, press, job, shot }) => {
  const seen = {};
  const quiet = () => page.waitForFunction(() => !audio);
  const talk = async (line, path) => {
    await page.evaluate((line) => { document.activeElement?.blur(); toHear.push(line); }, line);
    const answer = page.waitForResponse((r) => new URL(r.url()).pathname === path);
    await page.keyboard.press('m');
    seen.listensIn = await page.evaluate(() => recorder.lang);
    await page.keyboard.press('m');
    await answer;
    await quiet();
  };

  await tab('study');
  await job('#run-study');
  await press('#pick-up', '/ring');               // it calls by itself
  await quiet();
  seen.question = await page.textContent('#q-text');
  await talk('Do what the representatives do.', '/answer');
  await page.waitForFunction(() => document.getElementById('q-number').textContent === 'Question 2 of 3');
  await page.click('#q-close');

  await tab('call');
  await press('#start', '/call');
  await quiet();
  for (const line of ['Why did my bill go up?', "It's 3815."]) await talk(line, '/say');
  seen.bubbles = await page.$$eval('.bubble', (all) => all.map((b) => ({ who: b.classList[1], text: b.firstChild.data })));
  seen.listensInEnglish = seen.listensIn;
  await page.selectOption('#language', 'he');
  seen.talkedOver = await page.evaluate((before) => {              // it keeps quiet while someone speaks
    toggleMic(document.getElementById('mic'), '');
    play(null, 'Too late.');
    const more = spoken.length > before, language = recorder.lang;
    recorder.onend = null; recorder = null;
    play(null, 'שלום');
    return [more, language];
  }, await page.evaluate(() => spoken.length));
  await quiet();
  seen.spoken = await page.evaluate(() => spoken);
  await shot('own-voice');
  return seen;
}, { pretend });
