(() => {
  const { dom, state, setDebug } = window.App;
  const { getFloorKeys, getSelectedFloorId } = window.App.transform;
  const { apiDotsPixels } = window.App.api;

  function ensureDotsLayer(){
    let layer = document.getElementById('dotsLayer');
    if (!layer){
      layer = document.createElement('div');
      layer.id = 'dotsLayer';
      layer.style.position = 'absolute';
      layer.style.pointerEvents = 'none';
      layer.style.zIndex = '3';
      dom.wrap.appendChild(layer);
    }
    return layer;
  }

  function clearSkyboxDots(){
    const layer = document.getElementById('dotsLayer');
    if (layer) layer.innerHTML = '';
  }

  async function renderSkyboxDots(){
    clearSkyboxDots();

    const img = dom.img;
    if (!img.src || !img.naturalWidth) return;

    const keys = getFloorKeys();
    const floorId = getSelectedFloorId(keys);
    const tourUrl = (dom.tourUrlEl.value || '').trim();
    if (!tourUrl) return;

    try{
      const d = await apiDotsPixels(tourUrl, floorId, img.naturalWidth, img.naturalHeight);

      const layer = ensureDotsLayer();

      const wr = dom.wrap.getBoundingClientRect();
      const ir = img.getBoundingClientRect();

      layer.style.left = `${ir.left - wr.left}px`;
      layer.style.top  = `${ir.top  - wr.top}px`;
      layer.style.width  = `${ir.width}px`;
      layer.style.height = `${ir.height}px`;

      for (const it of (d.dots || [])){
        const x = (it.px / img.naturalWidth) * ir.width;
        const y = (it.py / img.naturalHeight) * ir.height;

        const dot = document.createElement('div');
        dot.className = 'dot';
        dot.style.position = 'absolute';
        dot.style.left = `${x}px`;
        dot.style.top  = `${y}px`;
        dot.style.width = '9px';
        dot.style.height = '9px';
        dot.style.border = '2px solid rgba(255,255,255,0.95)';
        dot.style.borderRadius = '50%';
        dot.style.transform = 'translate(-50%, -50%)';
        dot.style.boxShadow = '0 0 0 2px rgba(0,0,0,0.35)';
        dot.style.opacity = '0.95';
        layer.appendChild(dot);
      }

      setDebug({ ok:true, dots: d.dots_count, mode:'uv->pixels (server)' });

    }catch(e){
      // если не получилось — просто не рисуем (чтобы не шуметь)
      setDebug(e);
    }
  }

  window.App.dots = { renderSkyboxDots, clearSkyboxDots };
})();
