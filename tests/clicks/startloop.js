// Repeats the first steps of the typed story: open the page, go to the calls, set every level. Says what the page looked like if one hangs.
require('./open')(async ({ page, tab, answered }) => {
  const seen = { rounds: 0, slowest: 0, hangs: [] }, end = Date.now() + 1000 * (process.env.SECONDS_LONG || 60);
  page.on('crash', () => seen.hangs.push('the page crashed'));
  while (Date.now() < end && seen.hangs.length < 3) {
    if (seen.rounds) {
      await page.evaluate(async () => {
        for (const skill of Object.keys((await (await fetch('state')).json()).levels))
          await fetch('level', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ skill, level: 'watch' }) });
      });
      await page.reload();
      await page.waitForSelector('#levels select', { state: 'attached' });
    }
    const start = Date.now();
    await page.textContent('#next');
    await tab('call');
    const levels = page.locator('#levels select');
    for (let i = 0; i < await levels.count(); i++) {
      const redrawn = answered('/state');
      redrawn.catch(() => {});
      try { await levels.nth(i).selectOption('ask_first', { timeout: 6000 }); } catch (error) {
        seen.hangs.push({ round: seen.rounds, i, error: error.message.slice(0, 1500), page: await page.evaluate(() => ({
          view: document.querySelector('.view.active').id, open: document.getElementById('trust').open, unread: window.unread,
          selects: [...document.querySelectorAll('#levels select')].map((one) => [one.value, one.checkVisibility(), one.getBoundingClientRect().height]) })) });
        break;
      }
      await redrawn;
    }
    seen.slowest = Math.max(seen.slowest, Date.now() - start);
    seen.rounds++;
  }
  return seen;
});
