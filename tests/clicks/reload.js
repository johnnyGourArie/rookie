// The page is opened again in the middle of everything: a study, a call, a question to the trainer, a review, a repair.
// tests/browser.py keeps Rookie busy until the page is back and the story has looked at it.
require('./open')(async ({ page, tab, press, bubbles, shot }) => {
  const seen = { errors: [] };
  const reload = async () => { await page.reload(); await page.waitForFunction(() => window.rookie?.app.state.model && document.querySelector('.view.active')); };
  const goOn = () => page.evaluate(async () => { await fetch('state'); });
  const view = () => page.getAttribute('.view.active', 'id');
  const toast = async () => { if (await page.isVisible('#toast')) seen.errors.push(await page.textContent('#toast')); };
  const steps = () => page.$$eval('#actions .step', (all) => all.map((step) => step.textContent));

  await page.click('#next');                          // the study
  await page.waitForSelector('#study.reading');
  await reload();
  seen.study = [await view(), await page.evaluate(() => document.querySelector('#study').classList.contains('reading')), await page.textContent('#grid-key')];
  await goOn();
  await page.waitForFunction(() => document.querySelectorAll('.finding').length === 6);
  await page.click('#not-now');

  await tab('call');                                  // a call, in Hebrew, with another customer than the first
  await page.check('[name=language][value=he]', { force: true });
  await page.check('#customers input[value="050-000-0003"]', { force: true });
  await press('#start', '/call');
  await page.fill('#words', 'Why did I pay more this month?');
  await page.press('#words', 'Enter');
  await page.waitForSelector('.bubble.caller');
  await reload();                                     // while Rookie thinks
  seen.thinking = [await view(), await page.locator('.bubble.thinking').count(), await page.evaluate(() => document.querySelector('#speak').classList.contains('waiting'))];
  await goOn();
  await page.waitForFunction(() => document.querySelectorAll('.bubble.rookie:not(.thinking)').length === 2);
  await page.waitForSelector('#speak:not(.waiting)');
  const before = [await bubbles(), await steps(), await page.textContent('#caller h1')];
  await reload();                                     // and while the caller does
  seen.same = JSON.stringify(before) === JSON.stringify([await bubbles(), await steps(), await page.textContent('#caller h1')]);
  seen.bubbles = await bubbles();
  seen.language = await page.locator('[name=language]:checked').inputValue();
  seen.ideas = await page.textContent('#ideas');
  await shot('the-same-call');

  await page.fill('#words', '5561');
  await page.press('#words', 'Enter');
  await page.waitForSelector('#approval', { state: 'visible' });
  const question = await page.textContent('#approval-text');
  await reload();                                     // while Rookie waits for a yes
  seen.question = [question, await page.textContent('#approval-text'), await page.isVisible('#speak')];
  await page.click('#allow');
  await page.waitForFunction(() => document.querySelector('#account .changed')?.textContent);
  await page.waitForSelector('#speak:not(.waiting)');
  await toast();
  await press('#hangup', '/hangup');
  await reload();                                     // before the trainer has judged the call
  seen.review = [await view(), await page.isVisible('#right'), await page.isVisible('#hangup'), await page.textContent('#hint')];
  await press('#right', '/reviewed');
  await reload();                                     // and after that
  seen.judged = [await page.isVisible('#start'), await page.locator('.bubble').count()];

  const say = async (line) => {
    await page.waitForSelector('#speak:not(.waiting)');
    await page.fill('#words', line);
    await page.press('#words', 'Enter');
  };
  await press('#start', '/call');                     // the program answers this one, and the model still thinks
  await say('Are you a robot?');
  await page.waitForFunction(() => document.querySelectorAll('.bubble.rookie:not(.thinking)').length === 2);
  seen.stillThinking = await page.locator('.bubble.thinking').count();
  await page.click('#hangup');                        // the caller leaves while Rookie is still at work
  seen.leaving = [await page.isDisabled('#hangup').catch(() => true), await page.isVisible('#speak')];
  await page.waitForSelector('#right', { state: 'visible' });
  seen.left = await bubbles();
  await toast();
  await page.click('#another');

  await press('#start', '/call');                     // a call that goes wrong
  for (const line of ['Why is there an extra charge?', "It's 3815. Can you cancel it?"]) {
    await say(line);
    if (line.startsWith('Why')) { await page.waitForSelector('.bubble.thinking'); await reload(); await goOn(); }
  }
  await page.waitForFunction(() => document.querySelectorAll('.bubble.rookie:not(.thinking)').length === 3);
  await page.dblclick('#hangup');
  await page.waitForSelector('#wrong', { state: 'visible' });
  await page.click('#wrong');
  await page.check('#choices input[value="waive_late_fee"]');
  await page.dblclick('#mistake-form .yellow');       // two clicks are one
  await page.waitForSelector('#repair.active');
  await toast();

  await page.click('#run-fix');
  await page.waitForFunction(() => document.querySelector('.attempt .why')?.textContent);
  await reload();                                     // while the change is tested
  seen.repair = [await view(), await page.locator('.attempt[aria-busy]').count(), await page.isVisible('#run-fix'), await page.textContent('#hint')];
  await goOn();
  await page.waitForFunction(() => !window.rookie.app.repairing);
  const attempt = () => page.$eval('.attempt', (one) => [one.querySelector('.result').textContent, one.querySelectorAll('.tests .group i').length]);
  seen.tested = await attempt();
  await tab('repair');
  await shot('the-same-repair');
  await reload();                                     // before the yes, and after it
  seen.waits = await attempt();
  await tab('repair');
  await page.click('#approve');
  await page.waitForSelector('#verdict .yes');
  await reload();
  seen.approved = [...await attempt(), await page.textContent('#verdict'), await page.textContent('#hint')];
  return seen;
});
