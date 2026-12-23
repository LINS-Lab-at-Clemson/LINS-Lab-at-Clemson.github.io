// The boundary drawing uses Web Mercator, at 100 units per degree.
const world = 36000;
const clamp = (n, min, max) => Math.max(min, Math.min(n, max));

function project({ lat, lon }) {
  if (!lat || !lon || !(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) return null;
  const radians = clamp(+lat, -85.051129, 85.051129) * Math.PI / 180;
  return {
    x: (+lon + 180) * 100,
    y: world / 2 - Math.asinh(Math.tan(radians)) * world / (2 * Math.PI)
  };
}

// Keep nearby albums separate, including repeat visits to the same location.
// The dot stays at the true coordinates even if the print needs to move.
function place(pin, x, y, width, height, occupied, points) {
  const w = pin.width;
  const h = pin.height;
  const left = x - w / 2;
  const top = y - h - 14;
  let best, score = Infinity;
  for (const dx of [0, -0.25, 0.25, -0.6, 0.6, -1, 1, -1.5, 1.5, -2, 2]) {
    for (const dy of [0, -0.15, 0.15, -0.3, 0.3, -0.6, 0.6, 1, -1, 1.5, -1.5, 2, -2]) {
      const l = clamp(left + dx * (w + 4), 6, width - w - 6);
      const t = clamp(top + dy * (h + 36), 25, height - h - 10);
      const r = l + w;
      const b = t + h;
      let cost = Math.hypot(l - left, t - top) + Math.hypot(l - left, t + h / 2 - y);
      if (cost >= score) continue;
      for (const point of points) {
        if (point.x > l - 3 && point.x < r + 3 && point.y > t - 22 && point.y < b + 10) cost += 480;
      }
      for (const box of occupied) {
        const overlapX = Math.min(box.r, r) - Math.max(box.l, l) + 3;
        const overlapY = Math.min(box.b, b) - Math.max(box.t, t) + 22;
        if (overlapX > 0 && overlapY > 0) cost += 1000 + overlapX * overlapY;
      }
      if (cost < score) {
        best = { l, t, r, b };
        score = cost;
      }
    }
  }
  occupied.push(best);
  return best;
}

export function createMap(atlas, albums, openAlbum) {
  const land = atlas.querySelector('.atlas-land');
  const lines = atlas.querySelector('.atlas-lines');
  const layer = atlas.querySelector('.atlas-pins');
  const pins = [];
  for (const album of albums) {
    const point = project(album.dataset);
    if (!point) continue;
    const button = album.querySelector('.album-open').cloneNode(true);
    button.addEventListener('click', () => openAlbum(album, button));
    layer.append(button);
    const line = document.createElementNS(lines.namespaceURI, 'line');
    const dot = document.createElementNS(lines.namespaceURI, 'circle');
    dot.setAttribute('r', pins.length ? 5 : 7);
    lines.prepend(line);
    lines.append(dot);
    pins.push({ ...point, button, dot, line });
  }
  if (!pins.length) return false;

  let width, height, center, scale, minScale, tools, frame;
  let camera = 'latest';

  function draw() {
    frame = null;
    // Center the drawing along any axis where the entire world is in view.
    const halfWidth = width / (2 * scale);
    const halfHeight = height / (2 * scale);
    center.x = halfWidth > world / 2 ? world / 2 : clamp(center.x, halfWidth, world - halfWidth);
    center.y = halfHeight > world / 2 ? world / 2 : clamp(center.y, halfHeight, world - halfHeight);
    land.setAttribute('viewBox', [center.x - halfWidth, center.y - halfHeight, halfWidth * 2, halfHeight * 2].join(' '));

    const occupied = [...tools];
    const points = [];
    for (const pin of pins) {
      const x = (pin.x - center.x) * scale + width / 2;
      const y = (pin.y - center.y) * scale + height / 2;
      const visible = x >= 0 && x <= width && y >= 0 && y <= height;
      pin.button.style.visibility = pin.line.style.visibility = pin.dot.style.visibility = visible ? '' : 'hidden';
      if (visible) points.push({ pin, x, y });
    }
    for (const { pin, x, y } of points) {
      const box = place(pin, x, y, width, height, occupied, points);
      pin.button.style.transform = `translate(${Math.round(box.l)}px, ${Math.round(box.t)}px)`;
      pin.line.setAttribute('x1', x);
      pin.line.setAttribute('y1', y);
      pin.line.setAttribute('x2', box.l + pin.width / 2);
      pin.line.setAttribute('y2', box.t + pin.height / 2);
      pin.dot.setAttribute('cx', x);
      pin.dot.setAttribute('cy', y);
    }
  }

  function update() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function fit(mode) {
    camera = mode;
    const all = mode === 'all';
    const xs = pins.map(pin => pin.x);
    const ys = pins.map(pin => pin.y);
    const left = Math.min(...xs), right = Math.max(...xs);
    const top = Math.min(...ys), bottom = Math.max(...ys);
    const x = all ? (left + right) / 2 : pins[0].x;
    const y = all ? (top + bottom) / 2 : pins[0].y;
    const initial = Math.min((width - 28) / 1480, (height - 180) / 1100);
    const fitScale = Math.min((width - 40) / (right - left), (height - 180) / (bottom - top));
    scale = clamp(all ? fitScale : initial, minScale, 0.65);
    center = { x, y: y - (width < 600 ? 30 : 62) / scale };
    update();
  }

  new ResizeObserver(() => {
    if (!atlas.clientWidth) return;
    width = atlas.clientWidth;
    height = atlas.clientHeight;
    minScale = Math.min(width - 40, height - 180) / world;
    tools = [...atlas.querySelectorAll('.atlas-tools, .atlas-latest')].map(el => ({
      l: el.offsetLeft - 4, t: el.offsetTop, r: el.offsetLeft + el.offsetWidth + 4, b: el.offsetTop + el.offsetHeight
    }));
    for (const pin of pins) {
      pin.width = pin.button.offsetWidth;
      pin.height = pin.button.offsetHeight;
    }
    if (camera !== 'manual') fit(camera);
    else {
      scale = Math.max(scale, minScale);
      update();
    }
  }).observe(atlas);

  function zoom(factor, x = width / 2, y = height / 2) {
    camera = 'manual';
    const nextScale = clamp(scale * factor, minScale, 3);
    center.x += (x - width / 2) * (1 / scale - 1 / nextScale);
    center.y += (y - height / 2) * (1 / scale - 1 / nextScale);
    scale = nextScale;
    update();
  }

  for (const button of atlas.querySelectorAll('[data-map-action]')) {
    button.addEventListener('click', () => {
      const action = button.dataset.mapAction;
      if (action === 'all' || action === 'latest') fit(action);
      else zoom(action === 'in' ? 1.5 : 1 / 1.5);
    });
  }
  atlas.addEventListener('wheel', (event) => {
    event.preventDefault();
    const rect = atlas.getBoundingClientRect();
    const delta = event.deltaY * (event.deltaMode ? 16 : 1);
    zoom(Math.exp(-clamp(delta, -160, 160) / 400), event.clientX - rect.left, event.clientY - rect.top);
  }, { passive: false });
  atlas.addEventListener('keydown', (event) => {
    switch (event.key) {
      case '+': case '=': zoom(1.5); break;
      case '-': zoom(1 / 1.5); break;
      case 'ArrowLeft': center.x -= 56 / scale; break;
      case 'ArrowRight': center.x += 56 / scale; break;
      case 'ArrowUp': center.y -= 56 / scale; break;
      case 'ArrowDown': center.y += 56 / scale; break;
      default: return;
    }
    event.preventDefault();
    camera = 'manual';
    update();
  });

  const pointers = new Map();
  const distance = ([a, b]) => Math.hypot(a.x - b.x, a.y - b.y);
  atlas.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || event.target.closest('[data-map-action]')) return;
    pointers.set(event.pointerId, event);
  });
  atlas.addEventListener('pointermove', (event) => {
    const last = pointers.get(event.pointerId);
    if (!last) return;
    const dx = event.x - last.x, dy = event.y - last.y;
    if (!atlas.hasPointerCapture(event.pointerId)) {
      if (Math.hypot(dx, dy) < 5) return;
      atlas.setPointerCapture(event.pointerId);
    }
    const before = pointers.size === 2 && distance(pointers.values());
    pointers.set(event.pointerId, event);
    if (before) {
      const [a, b] = pointers.values();
      const rect = atlas.getBoundingClientRect();
      zoom(distance([a, b]) / before, (a.x + b.x) / 2 - rect.left, (a.y + b.y) / 2 - rect.top);
    }
    camera = 'manual';
    center.x -= dx / pointers.size / scale;
    center.y -= dy / pointers.size / scale;
    update();
  });
  const release = (event) => pointers.delete(event.pointerId);
  window.addEventListener('pointerup', release);
  window.addEventListener('pointercancel', release);
  return true;
}
