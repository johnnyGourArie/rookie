// The live page on small screens. Wherever Rookie waits for an answer, every answer has to be in sight without scrolling.
// The last size is what is left of a screen when somebody zooms in to 400 %. There, scrolling is fine, but nothing may be stuck.
const SIZES = [[390, 664], [375, 553], [320, 568], [844, 340], [667, 331], [568, 320], [480, 320], [320, 256]];

require('./open')(async ({ page, tab, press, job, say, inSight, shot }) => {
  let sizes = 0;
  await job('#next');                                           // the study, once for all of them
  await page.waitForSelector('#ringing', { state: 'visible', timeout: 60000 });
  await page.click('#not-now');

  for (const [width, height] of SIZES) {
    const waits = async (name, ...answers) => {
      for (const some of height > 300 ? [answers] : answers.map((one) => [one])) {
        if (height < 300) await page.locator(some[0]).scrollIntoViewIfNeeded();
        await inSight(...some);
      }
      await shot(`${name}-${width}x${height}`);
    };
    await page.setViewportSize({ width, height });
    await page.reload();
    await page.waitForSelector('#levels select', { state: 'attached' });
    await tab('call');
    await shot(`who-is-calling-${width}x${height}`);
    await press('#start', '/call');
    await say("I can't pay this bill right now.");
    const answer = say('3815');
    await page.waitForSelector('#approval', { state: 'visible' });
    await waits('may-i', '#allow', '#deny');
    await page.click('#allow');
    await answer;
    await press('#hangup', '/hangup');
    await waits('was-it-right', '#right', '#wrong');
    await press('#right', '/reviewed');
    await page.click('#next');                                  // Answer my questions
    await waits('ringing', '#not-now', '#pick-up');
    await press('#pick-up', '/ring');
    await page.waitForFunction(() => document.getElementById('q-number').textContent.startsWith('Question'));
    await waits('which-one', '#interview [data-choice="handbook"]', '#interview [data-choice="calls"]');
    await page.click('#q-close');
    sizes += 1;
  }
  return { sizes };
});
