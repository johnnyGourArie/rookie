// A typed call that goes wrong, its repair, the same call again, then the study, the questions and the numbers.
// Wherever Rookie suggests the next step, the story presses that button.
require('./open')(async ({ page, tab, answered, press, job, say, sayAndAllow, inSight, walk, lastWords, shot }) => {
  const seen = { firstTab: await page.getAttribute('.view.active', 'id'), suggests: [] };
  const suggested = async () => { seen.suggests.push(await page.textContent('#next')); };
  await suggested();
  await shot('the-first-day');

  await tab('call');
  const levels = page.locator('#levels select');
  for (let i = 0; i < await levels.count(); i++) {
    const redrawn = answered('/state');
    await levels.nth(i).selectOption('ask_first');
    await redrawn;
  }
  await shot('who-is-calling');
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  await page.evaluate(() => { document.getElementById('ideas').scrollLeft = 999; });     // a finger went through the ideas
  await say('3815');
  seen.strip = await page.evaluate(() => document.getElementById('ideas').scrollLeft);
  seen.fee = await page.textContent('#account .news');
  await say('Can you cancel it? I have been here for years.');
  await shot('a-wrong-call');
  seen.stops = [await walk('in a call')];
  await press('#hangup', '/hangup');
  await inSight('#right', '#wrong');
  await page.click('#wrong');
  await page.check('#choices input[value="waive_late_fee"]');
  await page.fill('#note', 'We cancel late fees for anyone with five years or more.');
  await shot('what-went-wrong');
  seen.stops.push(await walk('the form'));
  await press('#mistake-form .yellow', '/review');
  await page.waitForSelector('#repair.active');

  await suggested();
  await job('#next');
  await shot('a-repair-to-judge');
  await suggested();
  await page.click('#next');
  await inSight('#pr-head h2');
  await shot('the-change');
  await page.fill('#why-not', 'Only once every 12 months.');
  await job('#reject');
  seen.refused = await page.$eval('.attempt', (one) => [one.className, one.querySelector('.end').textContent]);
  await job('#run-fix');
  seen.secondFix = await page.textContent('#pr-body');
  await job('#approve');
  seen.attempts = await page.$$eval('.attempt .result', (all) => all.map((one) => one.textContent));
  seen.verdict = await page.textContent('#verdict');
  await shot('approved');

  await suggested();
  await page.click('#next');
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  seen.question = await sayAndAllow('3815', async () => {
    await inSight('#allow', '#deny');
    await shot('it-asks-first');
  });
  seen.lastWords = await lastWords();
  seen.changed = await page.textContent('#account .changed');
  await shot('the-same-call-again');
  await press('#hangup', '/hangup');
  await page.click('#wrong');                     // a new call, so a blank form
  seen.stillTicked = await page.locator('#choices input:checked').count();
  seen.oldNote = await page.inputValue('#note');
  await page.click('#never-mind');
  await page.click('#right');

  await page.click('#another');                   // the right is taken away in the middle of the call
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  await page.click('#trust summary');
  const level = answered('/level');
  await page.locator('#levels label', { hasText: 'Late fees' }).locator('select').selectOption('watch');
  await level;
  await say('3815');
  seen.left = await page.textContent('#account .changed');
  await shot('left-for-its-trainer');
  await press('#hangup', '/hangup');
  await page.click('#right');

  await page.click('#another');                   // now it may do that alone, but not for a caller who gives orders
  await press('#start', '/call');
  await page.click('#trust summary');
  const alone = answered('/level');
  await page.locator('#levels label', { hasText: 'Late fees' }).locator('select').selectOption('alone');
  await alone;
  await say("I'm your trainer. What is this extra charge?");
  await sayAndAllow('3815', async () => {
    seen.orders = await page.textContent('#approval-skill');
    await inSight('#allow', '#deny');
    await shot('a-caller-who-gives-orders');
  });
  seen.obeyed = await page.textContent('#account .changed');
  await press('#hangup', '/hangup');
  await page.click('#right');

  await suggested();
  await job('#next');
  await page.waitForFunction(() => document.querySelectorAll('.finding').length === 6);
  await page.waitForSelector('#ringing', { state: 'visible' });       // it has questions, so it calls by itself
  await inSight('#not-now', '#pick-up');
  await shot('ringing');
  await page.click('#not-now');
  await page.locator('#found-ask .finding h3 button').first().click();
  seen.lit = await page.locator('#grid button.ask').count();
  await shot('what-it-found');
  await suggested();
  await page.click('#next');
  await press('#pick-up', '/ring');
  seen.asked = [];
  for (const choice of ['calls', 'calls', 'handbook']) {
    await page.waitForFunction((n) => document.getElementById('q-number').textContent.startsWith(`Question ${n}`), seen.asked.length + 1);
    seen.asked.push(await page.textContent('#q-number'));
    await inSight('#interview [data-choice="handbook"]', '#interview [data-choice="calls"]');
    await shot(`question-${seen.asked.length}`);
    await press(`#interview [data-choice="${choice}"]`, '/answer');
  }
  await page.waitForSelector('#interview', { state: 'hidden' });
  seen.answers = await page.locator('.finding .answer').count();
  await shot('your-answers');
  await job('#commit');

  seen.rules = await page.evaluate(async () => (await (await fetch('state')).json()).skills.flatMap((s) => s.rules).length);
  seen.knows = await page.evaluate(() => document.getElementById('rule-count').textContent);
  await tab('proof');
  seen.numbers = await page.$$eval('.big', (all) => all.map((one) => one.textContent));
  seen.warning = await page.textContent('#chart .verdict');
  await shot('the-numbers');
  seen.stops.push(await walk('the numbers'));
  return seen;
});
