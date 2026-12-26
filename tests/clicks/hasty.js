// Somebody with a keyboard who is quicker than the page: types ahead, presses Enter twice, and holds it too long.
// No question may be answered before it can be read.
require('./open')(async ({ page, tab, say, shot }) => {
  const seen = { asked: [], on: [] }, sent = [];
  page.on('request', (r) => { if (r.method() === 'POST') sent.push(new URL(r.url()).pathname); });
  const where = async () => seen.on.push(await page.evaluate(() => {
    const on = document.activeElement, name = on.getAttribute('aria-labelledby');
    return (name ? document.getElementById(name) : on).textContent.trim();
  }));
  const pause = () => page.waitForTimeout(600);
  const hold = async () => {
    for (let i = 0; i < 25; i++) { await page.keyboard.down('Enter'); await page.waitForTimeout(i ? 33 : 400); }      // like a real keyboard
    await page.keyboard.up('Enter');
  };
  const twice = async () => { await page.keyboard.press('Enter'); await page.waitForTimeout(150); await page.keyboard.press('Enter'); };
  const typeAhead = async (digits, line) => {
    await page.focus('#words');
    await say("There's an extra charge on my bill. What is it?");
    await page.keyboard.type(digits);
    await page.keyboard.press('Enter');
    await page.keyboard.type(line, { delay: 60 });
    await pause();
    await where();
  };

  await tab('call');
  await page.focus('#start');
  await twice();                                      // the second one must not switch on the microphone
  await page.waitForSelector('#words', { state: 'visible' });
  await pause();
  seen.microphone = await page.locator('.mic.live').count();
  await typeAhead('1111', 'Oh, sorry, that was the wrong one');       // Rookie passes the call on, and asks how it did
  seen.typing = [...sent];                                            // the space bar has judged nothing and started nothing
  await shot('how-was-it');
  await page.keyboard.press('Tab');
  await hold();                                       // Yes, and not the next button too
  await pause();

  await page.focus('#another');
  await twice();
  await pause();
  await page.focus('#start');
  await hold();
  await page.waitForSelector('#words', { state: 'visible' });
  await typeAhead('3815', 'Yes, thank you so much. Bye');             // Rookie asks for a yes
  seen.changed = await page.locator('#account .changed span').count();
  await shot('it-asks');
  await page.keyboard.press('Tab');
  await where();
  await page.keyboard.press('Enter');
  await page.waitForSelector('#account .changed span');
  await page.waitForSelector('#speak:not(.waiting)');
  await pause();
  await page.focus('#hangup');
  await hold();
  await pause();
  await where();
  await page.keyboard.press('Tab');
  await twice();
  await pause();

  await page.focus('#next');                          // the study
  await hold();
  await page.waitForSelector('#ringing', { state: 'visible' });
  await page.focus('#pick-up');
  await hold();
  for (const press of [hold, twice, () => page.keyboard.press('Enter')]) {
    seen.asked.push(await page.textContent('#q-number'));
    await where();
    await shot(`question-${seen.asked.length}`);
    await page.keyboard.press('Tab');
    await press();
    await pause();
  }
  await page.waitForSelector('#interview', { state: 'hidden' });
  return { ...seen, sent };
});
