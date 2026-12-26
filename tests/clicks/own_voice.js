// With no speech keys the browser speaks and listens itself. Pretend ones stand in for that here.
const pretend = () => {
  window.spoken = [];
  window.toHear = [];                             // what the ears write down next
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  Object.defineProperty(window, 'speechSynthesis', { value: {
    getVoices: () => [{ lang: 'en-US', name: 'Zarvox' }, { lang: 'en-US', name: 'Samantha' }, { lang: 'he-IL', name: 'Carmit' }],
    speak(line) { spoken.push({ text: line.text, lang: line.lang, voice: line.voice.name }); setTimeout(() => line.onend(), 30); },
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

require('./open')(async ({ page, tab, press, job, bubbles, shot }) => {
  const seen = {};
  const quiet = () => page.waitForFunction(() => !rookie.sound.line);
  const talk = async (line, path) => {
    await page.evaluate((line) => { document.activeElement?.blur(); toHear.push(line); }, line);
    const answer = page.waitForResponse((r) => new URL(r.url()).pathname === path);
    await page.keyboard.press('Alt+m');
    seen.listensIn = await page.evaluate(() => rookie.sound.recorder.lang);
    await page.keyboard.press('Alt+m');
    await answer;
    await quiet();
  };

  await job('#next');                             // the study
  await press('#pick-up', '/ring');               // it calls by itself
  await quiet();
  await talk('Do what the representatives do.', '/answer');
  await page.waitForFunction(() => document.getElementById('q-number').textContent === 'Question 2 of 3');
  await page.click('#q-close');

  await tab('call');
  await press('#start', '/call');
  await quiet();
  for (const line of ['Why did my bill go up?', "It's 3815."]) await talk(line, '/say');
  seen.bubbles = await bubbles();
  seen.listensInEnglish = seen.listensIn;
  seen.talkedOver = await page.evaluate((before) => {              // it keeps quiet while someone speaks
    const { sound, toggleMic, play } = rookie;
    toggleMic(document.getElementById('mic'), false, 'he');
    play({ text: 'Too late.' });
    const more = spoken.length > before, language = sound.recorder.lang;
    sound.recorder.onend = null; sound.recorder = null;
    play({ text: 'שלום' });
    return [more, language];
  }, await page.evaluate(() => spoken.length));
  await quiet();
  seen.spoken = await page.evaluate(() => spoken);
  await shot('own-voice');
  return seen;
}, { pretend });
