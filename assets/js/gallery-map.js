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

// Use the same side of the date line when measuring and drawing a pin.
function longitudeOffset(x, origin) {
  const delta = x - origin;
  return delta - world * Math.round(delta / world);
}

// Center a collection spanning the international date line on its shortest arc.
function longitudeBounds(xs) {
  xs.sort((a, b) => a - b);
  const gaps = xs.map((x, i) => (xs[i + 1] ?? xs[0] + world) - x);
  const gap = gaps.indexOf(Math.max(...gaps));
  const left = xs[(gap + 1) % xs.length];
  return [left, left + world - gaps[gap]];
}

export function createMap(atlas, albums, openAlbum, groupStudies) {
  const land = atlas.querySelector('.atlas-land');
  const lines = atlas.querySelector('.atlas-lines');
  const layer = atlas.querySelector('.atlas-pins');
  const pins = [];
  for (const album of albums) {
    const point = project(album.dataset);
    if (!point) continue;
    const button = album.querySelector('.album-open').cloneNode(true);
    const pin = { ...point, album, button, members: [album] };
    button.addEventListener('click', () => openAlbum(album, button, pin.members));
    layer.append(button);
    const line = document.createElementNS(lines.namespaceURI, 'line');
    const dot = document.createElementNS(lines.namespaceURI, 'circle');
    dot.setAttribute('r', pins.length || groupStudies ? 5 : 7);
    lines.prepend(line);
    lines.append(dot);
    pin.dot = dot;
    pin.line = line;
    pins.push(pin);
  }
  if (!pins.length) return false;

  let width, height, center, scale, minScale, frame;
  const tools = [...atlas.querySelectorAll('.atlas-tools, .atlas-latest, .study-inset')];
  let camera = groupStudies ? 'all' : 'latest';
  const active = () => pins.filter(pin => !pin.album.hidden);

  function draw() {
    frame = null;
    const halfWidth = width / (2 * scale);
    const halfHeight = height / (2 * scale);
    center.x = ((center.x % world) + world) % world;
    if (camera !== 'latest') {
      center.y = halfHeight > world / 2 ? world / 2 : clamp(center.y, halfHeight, world - halfHeight);
    }
    land.setAttribute('viewBox', [center.x - halfWidth, center.y - halfHeight, halfWidth * 2, halfHeight * 2].join(' '));

    const occupied = tools.filter(el => !el.hidden).map(el => ({
      l: el.offsetLeft - 4, t: el.offsetTop, r: el.offsetLeft + el.offsetWidth + 4, b: el.offsetTop + el.offsetHeight
    }));
    const points = [];
    for (const pin of pins) {
      const x = longitudeOffset(pin.x, center.x) * scale + width / 2;
      const y = (pin.y - center.y) * scale + height / 2;
      const visible = !pin.album.hidden && x >= 0 && x <= width && y >= 0 && y <= height;
      pin.button.style.visibility = pin.line.style.visibility = pin.dot.style.visibility = visible ? '' : 'hidden';
      if (!visible) continue;
      const cluster = groupStudies && points.find(p => Math.hypot(p.x - x, p.y - y) < clamp(width * 0.05, 14, 62));
      if (cluster) {
        cluster.members.push(pin.album);
        pin.button.style.visibility = pin.line.style.visibility = 'hidden';
        pin.dot.setAttribute('cx', x);
        pin.dot.setAttribute('cy', y);
      } else {
        points.push({ pin, x, y, members: [pin.album] });
      }
    }
    for (const { pin, x, y, members } of points) {
      if (groupStudies) {
        pin.members = members;
        groupStudies(pin.button, members);
        pin.width = pin.button.offsetWidth;
        pin.height = pin.button.offsetHeight;
      }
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
    const visible = active();
    if (!atlas.clientWidth || !visible.length) return;
    if (mode === 'latest') {
      // Albums are newest first. Keep the latest dot centered and reserve space
      // for each photo stack, even if all the other events are on one side.
      const { x, y } = visible[0];
      center = { x, y };
      scale = Math.min((width - 28) / 1480, (height - 180) / 1100, 0.65);
      for (const pin of visible) {
        const dx = Math.abs(longitudeOffset(pin.x, x));
        const dy = pin.y - y;
        const roomX = Math.max(20, (width - pin.width) / 2 - 12);
        const roomY = height / 2 - (dy < 0 ? pin.height + 40 : 36);
        if (dx) scale = Math.min(scale, roomX / dx);
        if (dy) scale = Math.min(scale, roomY / Math.abs(dy));
      }
      minScale = Math.min(minScale, scale);
      update();
      return;
    }
    const [left, right] = longitudeBounds(visible.map(pin => pin.x));
    const ys = visible.map(pin => pin.y);
    const top = Math.min(...ys), bottom = Math.max(...ys);
    const x = (left + right) / 2;
    const y = (top + bottom) / 2;
    const padding = groupStudies ? Math.min(width * 0.34, 284) : 40;
    const fitScale = Math.min((width - padding) / (right - left), (height - 180) / (bottom - top));
    scale = clamp(fitScale, minScale, groupStudies ? 0.38 : 0.65);
    center = { x, y: y - (width < 600 ? 30 : 62) / scale };
    update();
  }

  new ResizeObserver(() => {
    if (!atlas.clientWidth) return;
    width = atlas.clientWidth;
    height = atlas.clientHeight;
    minScale = (groupStudies ? width : Math.min(width - 40, height - 180)) / world;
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
  return { refit: () => fit('all') };
}
