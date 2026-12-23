import { createMap } from './gallery-map.js';

const gallery = document.querySelector('.gallery');
const albums = [...gallery.querySelectorAll('.album')];
const viewer = gallery.querySelector('.album-viewer');
const details = viewer.querySelector('.viewer-details');
const stage = viewer.querySelector('.viewer-stage');
const photo = viewer.querySelector('.viewer-photo');
const previous = viewer.querySelector('.viewer-prev');
const next = viewer.querySelector('.viewer-next');
const position = viewer.querySelector('.viewer-position');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
let thumbs, credits, current;

function showPhoto(index) {
  current = (index + thumbs.length) % thumbs.length;
  const thumb = thumbs[current];
  photo.src = thumb.dataset.full;
  photo.alt = thumb.querySelector('img').alt;
  position.textContent = (current + 1) + ' / ' + thumbs.length;
  thumbs.forEach((button, i) => {
    button.setAttribute('aria-pressed', i === current);
    credits[i].hidden = i !== current || !credits[i].textContent.trim();
  });
}

function openAlbum(album, trigger) {
  const origin = trigger.querySelector('.prints').getBoundingClientRect();
  viewer.querySelector('h2').textContent = album.querySelector('.album-name').textContent;
  details.replaceChildren(
    album.querySelector('.album-meta').cloneNode(true),
    album.querySelector('template').content.cloneNode(true)
  );
  thumbs = [...details.querySelectorAll('.album-thumb')];
  credits = details.querySelectorAll('.photo-credit');
  thumbs.forEach((button, i) => button.addEventListener('click', () => showPhoto(i)));
  previous.hidden = next.hidden = position.hidden = thumbs.length < 2;
  details.querySelector('.album-strip').hidden = thumbs.length < 2;
  showPhoto(0);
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
    thumbs.slice(0, 8).forEach((thumb, i) => thumb.animate([
      { transform: 'translate(-32px, 15px) rotate(-12deg)', opacity: 0 },
      { transform: 'none', opacity: 1 }
    ], { duration: 240, delay: 140 + i * 40, fill: 'backwards' }));
  }
}

previous.addEventListener('click', () => showPhoto(current - 1));
next.addEventListener('click', () => showPhoto(current + 1));
viewer.addEventListener('keydown', (event) => {
  if (event.key === 'ArrowLeft') showPhoto(current - 1);
  if (event.key === 'ArrowRight') showPhoto(current + 1);
});
let touchStart;
stage.addEventListener('touchstart', (event) => {
  touchStart = event.touches.length === 1 ? event.touches[0] : null;
}, { passive: true });
stage.addEventListener('touchend', (event) => {
  if (!touchStart) return;
  const dx = event.changedTouches[0].clientX - touchStart.clientX;
  const dy = event.changedTouches[0].clientY - touchStart.clientY;
  if (Math.abs(dx) > Math.max(45, Math.abs(dy))) showPhoto(current - Math.sign(dx));
});
viewer.querySelector('.viewer-close').addEventListener('click', () => viewer.close());
viewer.addEventListener('click', (event) => {
  if (event.target === viewer) viewer.close();
});
viewer.addEventListener('close', () => photo.removeAttribute('src'));

for (const album of albums) {
  const button = album.querySelector('.album-open');
  button.addEventListener('click', () => openAlbum(album, button));
}

// Keep the chronological view available without JS or mapped events.
const map = gallery.querySelector('.gallery-map');
const dates = gallery.querySelector('.gallery-dates');
const controls = gallery.querySelector('.project-view-controls');
function switchView(view) {
  map.hidden = view !== 'map';
  dates.hidden = view !== 'date';
  for (const button of controls.children) {
    button.setAttribute('aria-pressed', button.dataset.view === view);
  }
}

if (createMap(map.querySelector('.atlas'), albums, openAlbum)) {
  controls.hidden = false;
  for (const button of controls.children) {
    button.addEventListener('click', () => switchView(button.dataset.view));
  }
  switchView('map');
}
