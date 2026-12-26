// Somebody who clicks everything twice, as slowly as people do. The second click has to do nothing.
require('./open')(async ({ page, tab, say, shot }) => {
  const seen = { asked: [] }, sent = [];
  page.on('request', (r) => { if (r.method() === 'POST') sent.push(new URL(r.url()).pathname); });
  const twice = async (selector) => {
    const button = page.locator(selector).first();
    await button.waitFor();
    await button.evaluate((node) => node.scrollIntoView({ block: 'center' }));
    await page.waitForTimeout(550);                   // looked at it
    const { x, y, width, height } = await button.boundingBox();
    for (const pause of [180, 250]) {
      await page.mouse.click(x + width / 2, y + height / 2);
      await page.waitForTimeout(pause);
    }
  };

  await twice('#next');                               // the study
  await twice('#pick-up');
  for (const n of [1, 2, 3]) {
    await page.waitForFunction((n) => document.getElementById('q-number').textContent.startsWith(`Question ${n}`), n);
    await twice(`#interview [data-choice="${n === 1 ? 'handbook' : 'calls'}"]`);
    seen.asked.push(await page.textContent('#q-number'));
  }
  await page.waitForSelector('#interview', { state: 'hidden' });
  seen.answers = await page.$$eval('.finding .answer', (all) => all.map((one) => one.textContent));
  await twice('#commit');                             // a repair starts from rules that are safe in git
  await page.waitForSelector('#commit', { state: 'hidden' });

  await tab('call');
  await twice('#start');
  await say("There's an extra charge on my bill. What is it?");
  await say('3815');
  await twice('#hangup');
  await shot('still-to-judge');
  await twice('#wrong');
  await page.check('#choices input[value="waive_late_fee"]');
  await twice('#mistake-form .yellow');
  await page.waitForSelector('#repair.active');
  await twice('#run-fix');
  await twice('#approve');
  await page.waitForSelector('#verdict .yes');
  return { ...seen, sent };
});
