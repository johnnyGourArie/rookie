// A typed call that goes wrong, its repair, the same call again, then the study and the questions.
require('./open')(async ({ page, tab, press, job, say, sayAndAllow, shot }) => {
  const seen = {};
  const levels = page.locator('#levels select');
  for (let i = 0; i < await levels.count(); i++) {
    const redrawn = page.waitForResponse((r) => r.url().endsWith('/state'));
    await levels.nth(i).selectOption('ask_first');
    await redrawn;
  }

  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  await say('3815');
  await say('Can you cancel it? I have been here for years.');
  await shot('a-wrong-call');
  await press('#hangup', '/hangup');
  await page.click('#wrong');
  await page.check('#choices input[value="waive_late_fee"]');
  await page.fill('#note', 'We cancel late fees for anyone with five years or more.');
  await press('#mistake-form button', '/review');
  await page.waitForSelector('#repair.active');

  await job('#run-fix');
  await shot('a-fix-to-judge');
  await page.fill('#why-not', 'Only once every 12 months.');
  await job('#reject');
  await job('#run-fix');
  seen.secondFix = await page.textContent('#pr-body');
  await job('#approve');
  seen.verdict = await page.textContent('#verdict');
  await shot('approved');

  await tab('call');
  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  seen.question = await sayAndAllow('3815', () => shot('it-asks-first'));
  seen.lastWords = await page.locator('.bubble.rookie').last().textContent();
  await shot('the-same-call-again');
  await press('#hangup', '/hangup');
  await page.click('#wrong');                     // a new call, so a blank form
  seen.stillTicked = await page.locator('#choices input:checked').count();
  seen.oldNote = await page.inputValue('#note');

  await tab('study');
  await job('#run-study');
  await page.waitForFunction(() => document.querySelectorAll('.finding').length === 6);
  await page.waitForSelector('#ringing', { state: 'visible' });       // it has questions, so it calls by itself
  await page.click('#not-now');
  await page.locator('#found-ask .finding').first().click();
  seen.lit = await page.locator('#grid button.ask').count();
  await shot('what-it-found');
  await page.click('#call-me');
  await page.waitForSelector('#ringing', { state: 'visible' });
  await shot('ringing');
  await press('#pick-up', '/ring');
  seen.asked = [];
  for (const choice of ['calls', 'calls', 'handbook']) {
    seen.asked.push(await page.textContent('#q-number'));
    await shot(`question-${seen.asked.length}`);
    await press(`#interview [data-choice="${choice}"]`, '/answer');
  }
  await page.waitForSelector('#interview', { state: 'hidden' });
  seen.answers = await page.locator('#answers pre').count();
  await shot('your-answers');
  await job('#commit');

  await tab('proof');
  await page.waitForFunction(() => document.getElementById('chart').naturalWidth > 0);
  await shot('the-chart');
  return seen;
});
