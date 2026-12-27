// What a person sees at a glance and no browser complains about. This runs in the page, and returns it as sentences:
// the page is wider than the screen or goes on under its end, words or pills are cut, words don't fit on their button,
// something sticks out of its card.
module.exports = () => {
  const found = [], page = document.documentElement, range = document.createRange();
  const wide = page.scrollWidth - page.clientWidth, end = document.querySelector('.shell').getBoundingClientRect().bottom + scrollY;
  const deep = Math.floor(page.scrollHeight - Math.max(end, innerHeight));
  if (wide > 0) found.push(`${wide} pixels wider than the screen`);
  if (deep > 1) found.push(`${deep} empty pixels under the page`);

  // Is something cut at the side, by a box around it that nobody can scroll?
  const isCut = ({ left, right }, box) => {
    for (; box !== document.body; box = box.parentElement) {
      const { overflowX } = getComputedStyle(box), its = box.getBoundingClientRect();
      if (overflowX === 'visible') continue;
      const scrolls = /auto|scroll/.test(overflowX) && box.scrollWidth > box.clientWidth, forScreenReaders = its.width < 2;
      return !scrolls && !forScreenReaders && (left < its.left - 1 || right > its.right + 1);
    }
    return false;
  };

  // Does it leave its card, or cover one of the card's round corners?
  const isOut = (mine, look, one) => {
    const card = one.parentElement.closest('.card');
    if (!card) return false;
    for (let box = one.parentElement; ; box = box.parentElement) {
      if (getComputedStyle(box).overflowX !== 'visible') return false;               // cut off there, so nobody sees it
      if (box === card) break;
    }
    const its = card.getBoundingClientRect(), round = parseFloat(getComputedStyle(card).borderRadius);
    const far = (at, from, to) => at - Math.min(Math.max(at, from + round), to - round);
    const covers = (y, x) => {
      const own = Math.min(parseFloat(look.getPropertyValue(`border-${y}-${x}-radius`)), mine.width / 2, mine.height / 2) * 0.3;
      return Math.hypot(far(mine[x] + (x === 'left' ? own : -own), its.left, its.right),
        far(mine[y] + (y === 'top' ? own : -own), its.top, its.bottom)) > round - 0.5;
    };
    return mine.left < its.left || mine.right > its.right || mine.top < its.top || mine.bottom > its.bottom
      || ['top', 'bottom'].some((y) => covers(y, 'left') || covers(y, 'right'));
  };

  for (const one of document.querySelectorAll('body *')) {
    if (one.closest('svg, option, [inert]') || !one.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    const mine = one.getBoundingClientRect(), look = getComputedStyle(one), name = `“${one.textContent.trim().slice(0, 40) || one.className}”`;
    range.selectNodeContents(one);
    const words = range.getBoundingClientRect(), edge = one.clientLeft - 1;
    if ([...one.childNodes].some((part) => part.nodeType === Node.TEXT_NODE && part.nodeValue.trim()) && isCut(words, one)) found.push(`${name} is cut`);
    if (one.matches('button') && (words.left < mine.left + edge || words.right > mine.right - edge)) found.push(`${name} does not fit on its button`);
    if (/, 0\)$/.test(look.backgroundColor)) continue;                               // nothing to see but its words
    if (one.textContent.trim() && isCut(mine, one.parentElement)) found.push(`${name} is cut, with the box around it`);
    if (isOut(mine, look, one)) found.push(`${name} sticks out of its card`);
  }
  return [...new Set(found)];
};
