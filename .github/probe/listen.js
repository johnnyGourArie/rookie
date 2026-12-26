const engine = process.env.BROWSER, maker = require('playwright')[engine], { devices } = require('playwright');
(async () => {
  const browser = await maker.launch(engine === 'chromium' ? { ignoreDefaultArgs: ['--mute-audio'] } : {});
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  page.on('console', (m) => console.log('console', m.type(), m.text().slice(0, 200)));
  page.on('pageerror', (e) => console.log('error', e.message));
  await page.goto('http://127.0.0.1:8400/');
  await page.waitForFunction(() => window.rookie);
  await page.waitForTimeout(1500);
  await page.getByText('Start my first day').click();
  const began = Date.now(); let last = '';
  while (Date.now() - began < 15000) {
    const now = await page.evaluate(() => { const l = window.rookie.sound.line; return l ? `${(l.url || '').split('/').pop()} lasts ${l.seconds} s: ${(l.text || '').slice(0, 60)}` : '(nobody speaks)'; });
    if (now !== last) { console.log('LINE', ((Date.now() - began) / 1000).toFixed(2), now); last = now; }
    await page.waitForTimeout(50);
  }
  await page.close();
  // the drop-downs, as an iPhone has them
  const phone = await browser.newPage({ ...(engine === 'firefox' ? { viewport: { width: 393, height: 659 }, deviceScaleFactor: 3 } : devices['iPhone 15']) });
  await phone.goto('http://127.0.0.1:8401/');
  await phone.waitForSelector('#levels select', { state: 'attached' });
  await phone.click('nav button[data-tab="call"]');
  await phone.evaluate(() => { for (const d of document.querySelectorAll('details')) d.open = true; });
  await phone.waitForTimeout(500);
  await phone.locator('#levels').screenshot({ path: 'shots/levels.png' });
  await phone.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
  await phone.waitForTimeout(300);
  await phone.locator('#levels').screenshot({ path: 'shots/levels-dark.png' });
  await browser.close();
})().catch((e) => { console.log('FAILED', e.message); process.exit(1); });
