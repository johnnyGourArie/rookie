// The repair is proved, but GitHub does not answer. It must not be lost: the page says so, and takes the trainer's yes.
require('./open')(async ({ page, tab, job, shot }) => {
  const seen = {}, words = (selector) => page.locator(selector).last().innerText();
  await tab('repair');
  seen.clock = await words('#mistake .clock');
  await page.check('#open-pr');
  await job('#run-fix');
  await page.waitForSelector('#toast:not([hidden])');
  seen.message = await words('#toast');
  seen.result = await words('.attempt .result');
  seen.where = await words('#pr-head .where');
  await shot('github-does-not-answer');
  await job('#approve');
  seen.state = await words('#pr-head .state');
  seen.verdict = await words('#verdict');
  seen.over = await page.locator('#toast').isHidden();
  seen.sources = await words('#source-key');
  await shot('approved-here');
  return seen;
});
