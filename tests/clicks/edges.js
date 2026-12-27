// The recorded day when something is odd: a strange address, a message in the way, the end of it, and no recording.
require('./open')(async ({ page, shot }) => {
  const seen = {}, is = (what) => page.waitForFunction((what) => document.body.dataset.tour === what, what);
  const focused = () => page.evaluate(() => document.activeElement.id), toast = () => page.locator('#toast').isVisible();
  // What the keyboard can reach although the first screen lies over it.
  const behind = () => page.$$eval('a, button, input, select, summary, textarea', (all) => all.filter((one) =>
    !one.closest('#cover, [inert]') && one.checkVisibility({ visibilityProperty: true })).map((one) => one.id || one.textContent));
  seen.behind = await behind();
  await page.evaluate(() => { location.hash = '#3.5'; });
  await page.click('#begin-quietly');
  await page.waitForFunction(() => location.hash === '#3');              // half a chapter does not exist
  seen.names = await page.$$eval('.bar-of-tour button', (all) => all.map((one) => one.ariaLabel));
  await page.keyboard.press(' ');
  await is('paused');
  await page.click('.speed');
  seen.speed = await page.getAttribute('.speed', 'aria-label');

  await page.click('#knows');                                            // what it knows, while the day stands still
  seen.reading = [await focused(), await page.evaluate(() => document.body.dataset.tour)];
  await page.keyboard.press('Escape');
  await page.click('nav [data-tab=call]');
  const refused = async () => { await page.click('#start'); await page.waitForSelector('#toast', { state: 'visible' }); };
  await refused();
  await shot('a-message');
  await page.click('#toast button');
  seen.toasts = [await toast()];
  await refused();
  await page.keyboard.press('Escape');
  seen.toasts.push(await toast());
  await refused();
  await page.click('.parts button:nth-child(7)');                        // the day goes on, so the message goes away
  await page.waitForFunction(() => location.hash === '#7');
  seen.toasts.push(await toast());

  await page.click('.parts button:nth-child(4)');                        // the hand ticks a box, and the space bar still pauses
  await page.evaluate(() => window.rookie.setSpeed(16));
  await page.waitForFunction(() => document.querySelector('#choices input:checked'), null, { polling: 5 });
  await page.keyboard.press(' ');
  await is('paused');
  seen.ticked = await page.locator('#choices input:checked').count();
  await page.click('.parts button:nth-child(7)');
  await is('over');
  await page.waitForSelector('#ending', { state: 'visible' });
  seen.end = [await focused()];
  await page.keyboard.press('Escape');
  seen.end.push(await page.locator('#ending').isVisible());

  await page.route('**/day.json', (route) => route.fulfill({ contentType: 'text/html', body: '<p>Log in to the Wi-Fi of this hotel</p>' }));
  await page.reload();
  await page.waitForSelector('#begin:not([disabled])');
  seen.missing = [await page.textContent('#begin'), await page.textContent('#cover .lead'), await page.locator('#begin-quietly').isVisible()];
  seen.behind.push(...await behind());
  await shot('no-recording');
  await page.unroute('**/day.json');
  await page.click('#begin');                                            // back online
  await page.waitForSelector('#begin-quietly', { state: 'visible' });
  await page.waitForSelector('#begin:not([disabled])');
  seen.back = await page.textContent('#begin');
  return seen;
}, { path: '/rookie/', ready: '#begin:not([disabled])' });
