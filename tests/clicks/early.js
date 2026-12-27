// Somebody is quicker than the page. They press a button of the menu before the server has said anything, and the page has to stay there.
// And they press "Yes" when the question has only just come up. That doesn't count, but when they press again right away, that has to.
const late = () => {                                  // the server's first answer waits until the story lets it go
  const ask = window.fetch;
  window.fetch = (address, ...rest) => (address !== 'state' || window.letGo ? ask(address, ...rest)
    : new Promise((go) => { window.letGo = () => go(ask(address, ...rest)); }));
};
require('./open')(async ({ page, tab, press, say, shot }) => {
  const look = async () => [await page.getAttribute('.view.active', 'id'), await page.isVisible('#start'), await page.isVisible('#run-fix')];
  await page.waitForFunction(() => window.letGo);
  await tab('repair');
  const seen = { early: [await look()] };
  await tab('call');
  seen.early.push(await look());
  await page.evaluate(() => window.letGo());
  await page.waitForSelector('#levels select', { state: 'attached' });
  seen.after = await look();
  seen.says = await page.textContent('#hint');
  await shot('the-list-of-callers');

  await press('#start', '/call');
  await say("There's an extra charge on my bill. What is it?");
  const done = say('3815');
  await page.waitForSelector('#approval', { state: 'visible' });
  const { x, y, width, height } = await page.locator('#allow').boundingBox();
  const click = async () => { await page.mouse.click(x + width / 2, y + height / 2); await page.waitForTimeout(50); return page.isVisible('#approval'); };
  seen.asks = [await click()];
  await page.waitForFunction(() => !document.getElementById('allow').inert);
  seen.asks.push(await click());
  if (seen.asks[1]) await page.click('#allow', { delay: 600 });       // so that the call comes to its end
  await done;
  seen.changed = await page.textContent('#account .changed');
  return seen;
}, { pretend: late, ready: 'nav button' });
