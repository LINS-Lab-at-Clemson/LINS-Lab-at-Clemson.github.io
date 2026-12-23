// Shared keyboard, touch and focus behavior for gallery albums and study figures.
export function wireViewer(viewer, step) {
  const stage = viewer.querySelector('.viewer-stage');
  const previous = viewer.querySelector('.viewer-prev');
  const next = viewer.querySelector('.viewer-next');
  previous.addEventListener('click', () => step(-1));
  next.addEventListener('click', () => step(1));
  viewer.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft') step(-1);
    if (event.key === 'ArrowRight') step(1);
  });
  let touchStart;
  stage.addEventListener('touchstart', (event) => {
    touchStart = event.touches.length === 1 ? event.touches[0] : null;
  }, { passive: true });
  stage.addEventListener('touchend', (event) => {
    if (!touchStart) return;
    const dx = event.changedTouches[0].clientX - touchStart.clientX;
    const dy = event.changedTouches[0].clientY - touchStart.clientY;
    if (Math.abs(dx) > Math.max(45, Math.abs(dy))) step(-Math.sign(dx));
  });
  viewer.querySelector('.viewer-close').addEventListener('click', () => viewer.close());
  viewer.addEventListener('click', (event) => {
    if (event.target === viewer) viewer.close();
  });
}

export function revealViewer(viewer, origin) {
  viewer.showModal();
  viewer.scrollTop = viewer.querySelector('.viewer-info').scrollTop = 0;

  if (!reducedMotion.matches) {
    const target = viewer.getBoundingClientRect();
    const x = origin.left + origin.width / 2 - target.left - target.width / 2;
    const y = origin.top + origin.height / 2 - target.top - target.height / 2;
    viewer.animate([
      { transform: `translate(${x}px, ${y}px) scale(${origin.width / target.width}) rotate(-3deg)`, opacity: 0.6 },
      { transform: 'none', opacity: 1 }
    ], { duration: 370, easing: 'cubic-bezier(.16, .85, .25, 1)' });
  }
}

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
