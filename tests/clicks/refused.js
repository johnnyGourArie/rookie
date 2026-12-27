// Rookie acts before it has read the rules. The page has to say that it was refused, and must not look as if it was done.
require('./open')(async ({ page, tab, press, say, shot }) => {
  await tab('call');
  await press('#start', '/call');
  await say('Why did my bill go up?');
  await say('3815');
  await shot('refused-and-then-done');
  return { steps: await page.$$eval('#actions .step', (all) => all.map((one) =>
    `${one.className.replace('step ', '')}: ${one.innerText.replace(/\s+/g, ' ').trim()}`)) };
});
