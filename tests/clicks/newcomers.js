// Two customers who are new: one has had a single bill, the other none. Their cards, their calls and their accounts.
// Then a caller in a language that nobody can check: Rookie may work alone, and asks its trainer all the same.
require('./open')(async ({ page, tab, press, say, sayAndAllow, lastWords, shot }) => {
  const seen = { answers: [], accounts: [], ideas: [] }, words = (node) => node.innerText.replace(/\s+/g, ' ').trim();
  await tab('call');
  seen.cards = (await page.locator('.customer').evaluateAll((all) => all.map((one) => one.innerText.replace(/\s+/g, ' ').trim()))).slice(0, 2);
  await shot('new-customers');
  for (const [i, id] of [[0, '3815'], [1, '7204']]) {
    await page.locator('.customer').nth(i).click();
    await press('#start', '/call');
    seen.ideas.push(await page.locator('.idea').count());
    await say('What do I have to pay?');
    await say(id);
    seen.answers.push(await lastWords());
    seen.accounts.push(await page.$eval('#account', words));
    await shot(`account-${i + 1}`);
    await press('#hangup', '/hangup');
    await page.click('#right');
    await page.click('#another');
  }
  await page.locator('.customer').first().click();
  await press('#start', '/call');
  await say("Не могу заплатить. I can't pay my bill this month.");
  await sayAndAllow('3815', async () => {
    seen.why = await page.textContent('#approval-skill');
    await shot('another-language');
  });
  seen.done = await page.textContent('#account .changed');
  await press('#hangup', '/hangup');
  return seen;
});
