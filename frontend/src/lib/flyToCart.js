const SIZE = 72;

/** The dish jumps from the button that was pressed into the cart in the header. */
export const flyToCart = (from) => {
  const cart = document.querySelector('.cart-btn');
  if (!from || !cart || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const start = from.getBoundingClientRect();
  const end = cart.querySelector('svg').getBoundingClientRect();
  const x = start.left + start.width / 2 - SIZE / 2;
  const y = start.top + start.height / 2 - SIZE / 2;
  const toX = end.left + end.width / 2 - SIZE / 2 - x;
  const toY = end.top + end.height / 2 - SIZE / 2 - y;
  const peak = Math.min(0, toY) - 60;

  const dish = Object.assign(document.createElement('div'), { className: 'flying-dish' });
  // The picture next to the button is already loaded
  const card = from.closest('article, .dish-sheet, .hero');
  const photo = card?.querySelector('[aria-pressed="true"] img') || card?.querySelector('img');
  if (photo) dish.style.backgroundImage = `url("${photo.currentSrc}")`;
  Object.assign(dish.style, { left: `${x}px`, top: `${y}px` });
  document.body.append(dish);

  // Two movements at once, steady sideways and up then down, make a curve.
  const time = { duration: 650, fill: 'forwards' };
  dish.animate([{ translate: '0 0' }, { translate: `${toX}px 0` }], { ...time, easing: 'ease-in' });
  dish.animate([
    { transform: 'translateY(0) scale(0.4)', easing: 'ease-out' },
    { transform: `translateY(${toY > 0 ? -60 : Math.max(peak, -y + 8)}px) scale(1.1)`, offset: 0.45, easing: 'ease-in' },
    { transform: `translateY(${toY}px) scale(0.3) rotate(200deg)` },
  ], time).finished.then(() => {
    dish.remove();
    cart.animate([{ scale: 1 }, { scale: 1.14 }, { scale: 0.95 }, { scale: 1 }], { duration: 380, easing: 'ease-out' });
  }).catch(() => dish.remove());
};
