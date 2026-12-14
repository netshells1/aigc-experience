(() => {
  const canvas = document.getElementById('pointerWave');
  const ctx = canvas?.getContext('2d');
  if (!ctx) return;

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const step = 1000 / 60;
  const lifetime = 1050;
  let columns, rows, cellSize, surface, previous, pixels;
  let pointer;
  let lastMove = 0;
  let lastStep = 0;
  let frame = null;

  function disturb(x, y, strength) {
    const radius = 3.5;
    const cx = x / cellSize;
    const cy = y / cellSize;
    const left = Math.max(1, Math.floor(cx - radius));
    const right = Math.min(columns - 2, Math.ceil(cx + radius));
    const top = Math.max(1, Math.floor(cy - radius));
    const bottom = Math.min(rows - 2, Math.ceil(cy + radius));
    for (let row = top; row <= bottom; row++) {
      for (let col = left; col <= right; col++) {
        const distance = Math.hypot(col - cx, row - cy) / radius;
        const lift = strength * Math.max(0, 1 - distance * distance) ** 2;
        const index = row * columns + col;
        surface[index] += lift;
        previous[index] += lift;
      }
    }
  }

  function propagate() {
    for (let y = 1; y < rows - 1; y++) {
      const end = (y + 1) * columns - 1;
      for (let i = y * columns + 1; i < end; i++) {
        const height = surface[i];
        const neighbors = surface[i - 1] + surface[i + 1] + surface[i - columns] + surface[i + columns];
        previous[i] = (height + (height - previous[i]) * 0.94 + (neighbors - 4 * height) * 0.28) * 0.992;
      }
    }
    [surface, previous] = [previous, surface];
  }

  function draw(fade) {
    const rgba = pixels.data;
    for (let y = 1; y < rows - 1; y++) {
      const end = (y + 1) * columns - 1;
      for (let i = y * columns + 1; i < end; i++) {
        const slope = surface[i - columns] - surface[i + columns] + (surface[i - 1] - surface[i + 1]) * 0.45;
        const highlight = Math.max(0, slope);
        const pixel = i * 4;
        rgba[pixel] = 24 + Math.min(35, highlight * 120);
        rgba[pixel + 1] = 105 + Math.min(120, highlight * 380);
        rgba[pixel + 2] = 238;
        rgba[pixel + 3] = Math.min(66, Math.abs(slope) * 260) * fade;
      }
    }
    ctx.putImageData(pixels, 0, 0);
  }

  function reset() {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    pointer = undefined;
    lastStep = 0;
    surface.fill(0);
    previous.fill(0);
    ctx.clearRect(0, 0, columns, rows);
  }

  function render(now) {
    if (now - lastMove >= lifetime) {
      frame = null;
      reset();
      return;
    }
    if (!lastStep) lastStep = now - step;
    const elapsed = Math.floor((now - lastStep + 0.1) / step);
    const steps = Math.min(3, elapsed);
    if (steps > 0) {
      for (let i = 0; i < steps; i++) propagate();
      lastStep = elapsed > 3 ? now : lastStep + steps * step;
      draw(Math.min(1, (lifetime - (now - lastMove)) / 400));
    }
    frame = requestAnimationFrame(render);
  }

  function resize() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    cellSize = Math.max(4, Math.max(width, height) / 360);
    columns = Math.max(3, Math.ceil(width / cellSize));
    rows = Math.max(3, Math.ceil(height / cellSize));
    canvas.width = columns;
    canvas.height = rows;
    surface = new Float32Array(columns * rows);
    previous = new Float32Array(surface.length);
    pixels = ctx.createImageData(columns, rows);
    reset();
  }

  window.addEventListener('pointermove', (event) => {
    if (document.hidden || reducedMotion.matches || event.pointerType === 'touch') return;
    const now = performance.now();
    const x = event.clientX;
    const y = event.clientY;

    if (pointer && now - pointer.time < 100) {
      const dx = x - pointer.x;
      const dy = y - pointer.y;
      const distance = Math.hypot(dx, dy);
      if (distance < cellSize) return;
      const samples = Math.min(18, Math.ceil(distance / cellSize));
      const strength = Math.min(0.24, 0.09 + distance / Math.max(8, now - pointer.time) * 0.08);
      for (let i = 1; i <= samples; i++) {
        const t = i / samples;
        disturb(pointer.x + dx * t, pointer.y + dy * t, strength);
      }
    } else {
      disturb(x, y, 0.24);
    }

    pointer = { x, y, time: now };
    lastMove = now;
    if (frame === null) frame = requestAnimationFrame(render);
  }, { passive: true });

  window.addEventListener('resize', resize);
  window.addEventListener('blur', reset);
  document.addEventListener('visibilitychange', reset);
  reducedMotion.addEventListener('change', reset);
  resize();
})();
