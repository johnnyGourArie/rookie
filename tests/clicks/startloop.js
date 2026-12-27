// Repeats the first steps of the typed story: open the page, go to the calls, set every level. If one hangs: for how long, and what does the
// page look like after that? One line per start goes to the file SEEN.
require('./open')(async ({ page, tab, answered }) => {
  const seen = { slowest: 0, hangs: [] }, start = Date.now();
  await page.textContent('#next');
  await tab('call');
  seen.tab = Date.now() - start;
  const levels = page.locator('#levels select');
  for (let i = 0; i < await levels.count(); i++) {
    const redrawn = answered('/state'), begin = Date.now();
    redrawn.catch(() => {});
    try { await levels.nth(i).selectOption('ask_first', { timeout: 8000 }); } catch (error) {
      const look = page.evaluate(() => ({ view: document.querySelector('.view.active').id, open: document.getElementById('trust').open, unread: window.unread,
        selects: [...document.querySelectorAll('#levels select')].map((one) => [one.value, one.checkVisibility(), one.getBoundingClientRect().height]) }));
      const after = await Promise.race([look, new Promise((go) => setTimeout(go, 60000, 'no answer for 60 more seconds'))]);
      seen.hangs.push({ i, error: error.message.slice(0, 1500), answeredAfter: Date.now() - begin, after });
      break;
    }
    await redrawn;
    seen.slowest = Math.max(seen.slowest, Date.now() - begin);
  }
  require('fs').appendFileSync(process.env.SEEN, JSON.stringify(seen) + '\n');
  return seen;
});
