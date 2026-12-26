// Two customers who are new: one has had a single bill, the other none. Their cards, their calls and their accounts.
require('./open')(async ({ page, tab, press, say, lastWords, shot }) => {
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
  return seen;
});
