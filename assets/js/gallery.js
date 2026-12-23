import { revealViewer, wireViewer } from './viewer.js';
import { createMap } from './gallery-map.js';

const gallery = document.querySelector('.gallery');
const albums = [...gallery.querySelectorAll('.album')];
const viewer = gallery.querySelector('.album-viewer');
const details = viewer.querySelector('.viewer-details');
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
  revealViewer(viewer, origin);
  if (!reducedMotion.matches) {
    thumbs.slice(0, 8).forEach((thumb, i) => thumb.animate([
      { transform: 'translate(-32px, 15px) rotate(-12deg)', opacity: 0 },
      { transform: 'none', opacity: 1 }
    ], { duration: 240, delay: 140 + i * 40, fill: 'backwards' }));
  }
}

wireViewer(viewer, delta => showPhoto(current + delta));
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
