(() => {
  const { dom, fmt, clamp01, copyText, setDebug } = window.App;
  const { getFloorKeys, getSelectedFloorId, getDocTransformForFloor, nearestSkyboxToModelXY } = window.App.transform;
  const { renderSkyboxDots } = window.App.dots;

  // Если пользователь руками менял Z — больше не автообновляем Z от skybox
  let zLockedByUser = false;

  function parseNum(v) {
    const s = String(v ?? '').trim().replace(',', '.');
    const n = Number(s);
    return Number.isFinite(n) ? n : null;
  }

  function enableCopyButtons() {
    const x = parseNum(dom.xOut.value);
    const y = parseNum(dom.yOut.value);
    const z = parseNum(dom.zOut.value);

    dom.copyXBtn.disabled = !(x !== null);
    dom.copyYBtn.disabled = !(y !== null);
    dom.copyZBtn.disabled = !(z !== null);
  }

  // Поставить маркер по модельным координатам (mx,my)
  function placeMarkerByModelXY(mx, my) {
    const keys = getFloorKeys();
    const floorId = getSelectedFloorId(keys);

    const T = getDocTransformForFloor(floorId);
    if (!T) return false;

    // модель -> "нативные" пиксели карты
    const p = T.modelToPixel(mx, my);

    // "нативные" пиксели -> координаты в текущем DOM (учёт масштабирования img)
    const ir = dom.img.getBoundingClientRect();
    const wr = dom.wrap.getBoundingClientRect();

    const cx = ir.left + (p.px / dom.img.naturalWidth) * ir.width;
    const cy = ir.top  + (p.py / dom.img.naturalHeight) * ir.height;

    dom.marker.style.display = 'block';
    dom.marker.style.left = (cx - wr.left) + 'px';
    dom.marker.style.top  = (cy - wr.top) + 'px';

    return true;
  }

  // Применить значения из полей X/Y (и Z) -> двинуть маркер, при необходимости пересчитать Z
  function applyFromXYZInputs(reason = 'manual-input') {
    if (!dom.img.src || !dom.img.naturalWidth) return;

    const x = parseNum(dom.xOut.value);
    const y = parseNum(dom.yOut.value);

    if (x === null || y === null) {
      // если введено не число — просто не трогаем маркер
      enableCopyButtons();
      return;
    }

    const ok = placeMarkerByModelXY(x, y);
    if (!ok) {
      setDebug({ ok: false, error: 'doc-transform недоступен (нет bbox/карты)' });
      enableCopyButtons();
      return;
    }

    // автоподстановка Z (если пользователь сам не менял Z)
    if (!zLockedByUser) {
      const keys = getFloorKeys();
      const floorId = getSelectedFloorId(keys);
      const nearest = nearestSkyboxToModelXY(floorId, x, y);
      const z = nearest ? nearest.z : 0;
      dom.zOut.value = fmt(z);
    }

    enableCopyButtons();

    setDebug({
      ok: true,
      reason,
      overlay_xyz: {
        x: Number(fmt(x)),
        y: Number(fmt(y)),
        z: dom.zOut.value,
      },
      z_mode: zLockedByUser ? 'manual' : 'auto-nearest-skybox',
    });
  }

  function bindCopy() {
    dom.copyXBtn.addEventListener('click', () => copyText(dom.xOut.value));
    dom.copyYBtn.addEventListener('click', () => copyText(dom.yOut.value));
    dom.copyZBtn.addEventListener('click', () => copyText(dom.zOut.value));
  }

  function bindImageClick() {
    dom.img.addEventListener('click', (e) => {
      if (!dom.img.src || !dom.img.naturalWidth) return;

      const r = dom.img.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return;

      const u = clamp01((e.clientX - r.left) / r.width);
      const v = clamp01(1 - (e.clientY - r.top) / r.height);

      const px = u * dom.img.naturalWidth;
      const py = (1 - v) * dom.img.naturalHeight;

      const wr = dom.wrap.getBoundingClientRect();
      dom.marker.style.display = 'block';
      dom.marker.style.left = (e.clientX - wr.left) + 'px';
      dom.marker.style.top = (e.clientY - wr.top) + 'px';

      const keys = getFloorKeys();
      const floorId = getSelectedFloorId(keys);

      const T = getDocTransformForFloor(floorId);
      if (!T) {
        setDebug({ ok: false, error: 'doc-transform недоступен (нет bbox/карты)' });
        return;
      }

      const m = T.pixelToModel(px, py);
      const nearest = nearestSkyboxToModelXY(floorId, m.mx, m.my);
      const z = nearest ? nearest.z : 0;

      // клик всегда ставит Z “авто”
      zLockedByUser = false;

      dom.xOut.value = fmt(m.mx);
      dom.yOut.value = fmt(m.my);
      dom.zOut.value = fmt(z);

      enableCopyButtons();

      setDebug({
        ok: true,
        floorId,
        click: { u: Number(fmt(u)), v: Number(fmt(v)), px: Math.round(px), py: Math.round(py) },
        overlay_xyz: { x: m.mx, y: m.my, z },
        nearest_skybox: nearest ? { id: nearest.id, z: nearest.z, dist_m: nearest.dist_m } : null,
        used_transform: {
          initialScale_px_per_m: T.initialScale_px_per_m,
          offset_percent: T.offset_percent,
          scale_percent: T.scale_percent,
          bbox_n: T.bb.n,
        },
        z_mode: 'auto-nearest-skybox',
      });
    });
  }

  function bindXYZInputs() {
    // X/Y меняем — двигаем маркер (и авто-Z если не залочен)
    const onXY = () => applyFromXYZInputs('manual-input');

    dom.xOut.addEventListener('input', onXY);
    dom.yOut.addEventListener('input', onXY);

    // Enter в X/Y тоже применяет (удобно)
    dom.xOut.addEventListener('keydown', (e) => { if (e.key === 'Enter') applyFromXYZInputs('enter'); });
    dom.yOut.addEventListener('keydown', (e) => { if (e.key === 'Enter') applyFromXYZInputs('enter'); });

    // Z: если пользователь ввёл руками — лочим Z (не трогаем его при смене X/Y)
    dom.zOut.addEventListener('input', () => {
      zLockedByUser = String(dom.zOut.value || '').trim().length > 0;
      enableCopyButtons();
      setDebug({ ok: true, note: zLockedByUser ? 'Z: manual' : 'Z: auto' });
    });

    // На всякий: при фокусе/блюре тоже можно
    dom.zOut.addEventListener('blur', enableCopyButtons);
  }

  function bindRedraw() {
    let raf = 0;
    const request = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        renderSkyboxDots();
        // если уже есть X/Y — пересчитаем позицию маркера под новый offset/scale/resize
        applyFromXYZInputs('redraw');
      });
    };

    dom.offsetXEl.addEventListener('input', request);
    dom.offsetYEl.addEventListener('input', request);
    dom.scaleEl.addEventListener('input', request);
    window.addEventListener('resize', request);
  }

  window.App.events = { bindCopy, bindImageClick, bindXYZInputs, bindRedraw };
})();
