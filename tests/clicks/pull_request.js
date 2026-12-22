// The scene in the video: a mistake, a pull request, the trainer's yes, the wait for GitHub's
// tests, the merge, and the same call going right.
require('./open')(async ({ page, tab, press, job, say, sayAndAllow, shot }) => {
  const seen = {};
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  await say('3815');
  await say('Can you cancel it? I have been here for years.');
  await press('#hangup', '/hangup');
  await page.click('#wrong');
  await page.check('#choices input[value="waive_late_fee"]');
  await page.fill('#note', 'Five years or more: cancel it, once a year.');
  await press('#mistake-form button', '/review');

  await page.check('#open-pr');
  await job('#run-fix');
  seen.link = await page.getAttribute('#pr-link', 'href');
  await shot('open');

  // Every line the page shows while it waits for GitHub.
  await page.evaluate(() => {
    window.waited = [];
    setInterval(() => {
      const line = document.getElementById('on-github')?.textContent;
      if (line && line !== window.waited.at(-1)) window.waited.push(line);
    }, 20);
  });
  await job('#approve');
  await page.waitForFunction(() => window.waited.at(-1) === 'The tests on GitHub passed');
  seen.waited = await page.evaluate(() => window.waited);
  await shot('merged');

  seen.level = await page.textContent('#again span');       // still only watching, so it may not act
  await job('#again button');
  await tab('call');
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  seen.question = await sayAndAllow('3815');
  seen.lastWords = await page.locator('.bubble.rookie').last().textContent();
  await shot('the-same-call-again');
  return seen;
});
