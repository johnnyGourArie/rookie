// The recorded day when something is odd: a strange address, a message in the way, its end, a voice that gets stuck, and no recording.
const pretend = () => {                           // the one player of the page, and a browser that can forget to say that a voice has ended
  const Real = window.Audio;
  window.Audio = function () {
    const audio = window.player = new Real();
    audio.addEventListener('ended', (e) => { if (window.forgets) { window.forgets = false; e.stopImmediatePropagation(); } });
    audio.addEventListener('pause', () => { window.cutOff = !audio.ended; });
    return audio;
  };
};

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

  const first = () => page.click('.parts button:nth-child(1)'), voice = () => page.evaluate(() => window.rookie.sound.line?.url);
  const goesOn = (hint) => page.waitForFunction((hint) => document.querySelector('#hint').textContent !== hint, hint, { timeout: 9000 });
  const speaks = () => page.waitForFunction(() => window.player.currentTime > 0.3 && !window.player.paused);
  await page.evaluate(() => { window.forgets = true; });
  await first();
  await page.waitForFunction(() => !window.forgets);                     // the end of the first voice got lost
  await goesOn(await page.textContent('#hint'));
  await page.evaluate(() => window.rookie.setSpeed(1));
  await first();
  await speaks();
  await page.keyboard.press(' ');                                        // a long pause is something else
  await is('paused');
  const before = await voice();
  await page.waitForTimeout(3700);
  seen.pause = [Boolean(before), await voice() === before];
  await first();
  await speaks();
  await page.evaluate(() => {
    window.cutOff = false;
    Object.defineProperty(window.player, 'currentTime', { configurable: true, get: () => 1 });
  });
  await goesOn(await page.textContent('#hint'));                         // it stood still in the middle, so nobody hears the rest
  seen.cutOff = await page.evaluate(() => { delete window.player.currentTime; return window.cutOff; });
  await page.evaluate(() => { window.player.play = () => Promise.reject(new DOMException('No sound', 'NotAllowedError')); });
  await first();
  await page.waitForFunction(() => window.rookie.sound.line?.url);
  seen.silent = await page.evaluate(async () => {                       // with no sound at all, a line stays as long as it would be heard
    const { sound } = window.rookie, line = sound.line, from = performance.now();
    while (sound.line === line) await new Promise((go) => setTimeout(go, 20));
    return [line.seconds, (performance.now() - from) / 1000];
  });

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
}, { path: '/rookie/', ready: '#begin:not([disabled])', pretend });
