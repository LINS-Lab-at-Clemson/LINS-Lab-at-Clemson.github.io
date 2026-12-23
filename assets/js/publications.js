import { createMap } from './gallery-map.js';
import { revealViewer, wireViewer } from './viewer.js';

const section = document.querySelector('.publications-section');
const controls = section.querySelector('.project-view-controls');
const list = section.querySelector('.publication-groups');
const map = section.querySelector('#study-view');
const atlas = map.querySelector('.gallery-map');
const index = map.querySelector('.study-index');
const viewer = map.querySelector('dialog');
const photo = viewer.querySelector('.viewer-photo');
const details = viewer.querySelector('.viewer-details');
const places = new Map();
const papers = [...list.querySelectorAll('[data-publication]')];

// A study can involve multiple places. The original list remains the single
// source for citations, abstracts, links and the current search/year filter.
for (const paper of papers) {
  const labels = [...paper.querySelectorAll('[data-place]')];
  if (!labels.length) labels.push(null);
  for (const label of labels) {
    const name = label?.textContent || 'Other studies';
    if (!places.has(name)) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'album-open';
      button.setAttribute('aria-haspopup', 'dialog');
      const place = document.createElement('div');
      Object.assign(place.dataset, label?.dataset, { name });
      place.papers = [];
      place.append(button);
      button.addEventListener('click', () => openPapers([place], button));
      places.set(name, place);
      index.append(place);
    }
    places.get(name).papers.push(paper);
  }
}

function matching(group) {
  const included = new Set(group.flatMap(place => place.papers));
  return papers.filter(paper => !paper.hidden && included.has(paper));
}

function preview(paper) {
  const image = paper.querySelector('template').content.querySelector('img');
  if (image) return image.cloneNode();
  const cover = document.createElement('span');
  cover.className = 'study-fallback';
  cover.textContent = paper.dataset.year;
  return cover;
}

function stack(button, group) {
  const selected = matching(group);
  const names = group.map(place => place.dataset.name);
  const key = names.join('|') + ':' + selected.map(p => papers.indexOf(p)).join(',');
  if (button.dataset.stack === key) return;
  button.dataset.stack = key;
  const areas = [...new Set(group.map(place => place.dataset.region || place.dataset.name))];
  const name = names.length === 1 ? names[0] : areas.length <= 2 ? areas.join(' & ') : names[0].split(',')[0] + ' + ' + (names.length - 1);
  button.setAttribute('aria-label', names.join('; ') + ' · ' + selected.length + (selected.length === 1 ? ' paper' : ' papers'));
  const label = document.createElement('span');
  label.className = 'album-name';
  label.textContent = name;
  const count = document.createElement('span');
  count.className = 'study-count';
  count.textContent = selected.length;
  const prints = document.createElement('span');
  prints.className = 'prints';
  prints.setAttribute('aria-hidden', 'true');
  prints.append(...selected.slice(0, 3).map(preview), count);
  button.replaceChildren(prints, label);
}

const locations = [...places.values()];
// Countrywide papers get an inset instead of an arbitrary local pin.
const nationwide = locations.filter(place => place.dataset.scope === 'national');
const inset = document.createElement('div');
inset.className = 'study-inset';
for (const place of nationwide) {
  const button = place.firstElementChild.cloneNode();
  button.addEventListener('click', () => openPapers([place], button));
  inset.append(button);
}
if (nationwide.length) atlas.querySelector('.atlas').append(inset);
const chart = createMap(atlas.querySelector('.atlas'), locations, (_, button, group) => openPapers(group, button), stack);
let selection = [], current = 0;

function showPaper(i) {
  current = (i + selection.length) % selection.length;
  const paper = selection[current];
  const figure = paper.querySelector('template').content;
  const image = figure.querySelector('img');
  photo.hidden = !image;
  if (image) {
    photo.src = image.dataset.full;
    photo.alt = image.alt;
  }
  viewer.classList.toggle('text-only', !image);
  viewer.querySelector('.eyebrow').textContent = 'Publication · ' + paper.dataset.year;
  viewer.querySelector('h2').textContent = paper.querySelector('h2').textContent;
  viewer.querySelector('.viewer-position').textContent = (current + 1) + ' / ' + selection.length;
  details.replaceChildren();
  for (const el of paper.querySelectorAll('.study-places, .publication-authors, .publication-venue, .publication-links')) {
    const copy = el.cloneNode(true);
    copy.querySelector('[data-publication-abstract-toggle]')?.remove();
    details.append(copy);
  }
  const abstract = paper.querySelector('.publication-abstract p');
  if (abstract) {
    const text = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = 'Abstract';
    text.append(summary, abstract.cloneNode(true));
    details.append(text);
  }
  const credit = figure.querySelector('.study-credit');
  if (credit) details.append(credit.cloneNode(true));
  for (const [j, thumb] of viewer.querySelectorAll('.album-thumb').entries()) {
    thumb.setAttribute('aria-pressed', j === current);
  }
  viewer.scrollTop = viewer.querySelector('.viewer-info').scrollTop = 0;
}

function openPapers(group, trigger) {
  selection = matching(group);
  const strip = document.createElement('div');
  strip.className = 'album-strip';
  selection.forEach((paper, i) => {
    const thumb = document.createElement('button');
    thumb.type = 'button';
    thumb.className = 'album-thumb';
    thumb.title = paper.querySelector('h2').textContent;
    thumb.setAttribute('aria-label', thumb.title);
    thumb.append(preview(paper));
    thumb.addEventListener('click', () => showPaper(i));
    strip.append(thumb);
  });
  viewer.querySelector('.album-strip')?.remove();
  details.before(strip);
  for (const el of viewer.querySelectorAll('.viewer-prev, .viewer-next, .viewer-position, .album-strip')) {
    el.hidden = selection.length === 1;
  }
  showPaper(0);
  revealViewer(viewer, trigger.getBoundingClientRect());
}

wireViewer(viewer, delta => showPaper(current + delta));

function refresh() {
  for (const place of locations) {
    place.hidden = !place.papers.some(paper => !paper.hidden);
    if (!place.hidden) stack(place.firstElementChild, [place]);
  }
  nationwide.forEach((place, i) => {
    inset.children[i].hidden = place.hidden;
    if (!place.hidden) stack(inset.children[i], [place]);
  });
  inset.hidden = !nationwide.some(place => !place.hidden);
  atlas.hidden = !chart || !locations.some(p => !p.hidden && p.dataset.lat && p.dataset.lon);
  index.hidden = !locations.some(p => !p.hidden);
  chart?.refit?.();
}

function switchView(view) {
  map.hidden = view !== 'map';
  list.hidden = !map.hidden;
  for (const button of controls.children) button.setAttribute('aria-pressed', button.dataset.view === view);
}

controls.hidden = false;
for (const button of controls.children) {
  button.addEventListener('click', () => switchView(button.dataset.view));
}
document.addEventListener('publications-filtered', refresh);
refresh();
switchView(location.hash === '#map' ? 'map' : 'list');
