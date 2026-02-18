(() => {
  const { state, dom, isIntStr, toNum } = window.App;

  function getFloorKeys(){ return Object.keys(state.floors || {}); }

  function getSelectedFloorId(keys){
    const chosen = (dom.floorEl.value || '').trim();
    if (chosen) return chosen;
    const sorted = keys.slice().sort((a,b)=>{
      const na = isIntStr(a) ? Number(a) : Infinity;
      const nb = isIntStr(b) ? Number(b) : Infinity;
      return na - nb;
    });
    return sorted[0] || '';
  }

  function listSkyboxesForFloor(floorId){
    const sbKeys = Object.keys(state.skyboxes || {});
    return sbKeys
      .filter(id=>{
        const sb = state.skyboxes[String(id)];
        return sb && String(sb.floor || '') === String(floorId);
      })
      .sort((a,b)=>{
        const na = isIntStr(a) ? Number(a) : Infinity;
        const nb = isIntStr(b) ? Number(b) : Infinity;
        return na - nb;
      });
  }

  function bboxForFloor(floorId){
    const ids = listSkyboxesForFloor(floorId);
    let minX=Infinity, minY=Infinity, maxX=-Infinity, maxY=-Infinity;
    let n=0;
    for (const id of ids){
      const sb = state.skyboxes[String(id)];
      const pos = sb?.pos;
      if (!Array.isArray(pos) || pos.length < 2) continue;
      const x = Number(pos[0]);
      const y = Number(pos[1]);
      if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
      n++;
    }
    if (n < 2) return null;
    return {minX, minY, maxX, maxY, n};
  }

  function getFloorParamsFromUIOrMeta(floorId){
    const floor = (state.floors || {})[String(floorId)] || {};
    const offMeta = Array.isArray(floor.offset) ? floor.offset : [0,0];
    const scMeta  = (floor.scale !== undefined && floor.scale !== null) ? floor.scale : 100;

    const offX = toNum(dom.offsetXEl.value, toNum(offMeta[0], 0)) ?? 0;
    const offY = toNum(dom.offsetYEl.value, toNum(offMeta[1], 0)) ?? 0;
    const scP  = toNum(dom.scaleEl.value,  toNum(scMeta, 100)) ?? 100;

    return { offX, offY, scPercent: scP };
  }

  function getDocTransformForFloor(floorId){
    const img = dom.img;
    if (!img.naturalWidth || !img.naturalHeight) return null;

    const bb = bboxForFloor(floorId);
    if (!bb) return null;

    const W = img.naturalWidth, H = img.naturalHeight;

    const pad = 1.0;
    const minX2 = bb.minX - pad, maxX2 = bb.maxX + pad;
    const minY2 = bb.minY - pad, maxY2 = bb.maxY + pad;

    const spanX = maxX2 - minX2;
    const spanY = maxY2 - minY2;
    if (!(spanX > 1e-9) || !(spanY > 1e-9)) return null;

    const initialScale = Math.min(W / spanX, H / spanY);

    const cx = (minX2 + maxX2) / 2;
    const cy = (minY2 + maxY2) / 2;

    const {offX, offY, scPercent} = getFloorParamsFromUIOrMeta(floorId);

    // ✅ ключевая правка: одна база для X/Y
    // На прямоугольных картах (700×373) иначе "уезжает" Y.
    const base = Math.min(W, H);
    const dx = (offX / 100) * base;
    const dy = (offY / 100) * base;

    const s = (scPercent / 100);
    if (!Number.isFinite(s) || Math.abs(s) < 1e-12) return null;

    function pixelToModel(px, py){
      const px0 = ((px - dx) - W/2) / s + W/2;
      const py0 = ((py - dy) - H/2) / s + H/2;
      const mx = (px0 - W/2) / initialScale + cx;
      const my = cy - (py0 - H/2) / initialScale;
      return {mx, my};
    }

    function modelToPixel(mx, my){
      const px0 = (mx - cx) * initialScale + (W / 2);
      const py0 = (cy - my) * initialScale + (H / 2);
      const px = (px0 - W/2) * s + W/2 + dx;
      const py = (py0 - H/2) * s + H/2 + dy;
      return {px, py};
    }

    return {
      floorId, W, H, bb,
      initialScale_px_per_m: initialScale,
      offset_percent:[offX,offY],
      scale_percent:scPercent,
      pixelToModel,
      modelToPixel
    };
  }

  function nearestSkyboxToModelXY(floorId, mx, my){
    const ids = listSkyboxesForFloor(floorId);
    let best = null;
    let bestD2 = Infinity;

    for (const id of ids){
      const sb = state.skyboxes[String(id)];
      const pos = sb?.pos;
      if (!Array.isArray(pos) || pos.length < 2) continue;

      const sx = Number(pos[0]);
      const sy = Number(pos[1]);
      if (!Number.isFinite(sx) || !Number.isFinite(sy)) continue;

      const dx = mx - sx;
      const dy = my - sy;
      const d2 = dx*dx + dy*dy;

      if (d2 < bestD2){
        bestD2 = d2;
        best = { id: String(id), pos };
      }
    }

    if (!best) return null;
    const z = (best.pos.length >= 3 && Number.isFinite(Number(best.pos[2]))) ? Number(best.pos[2]) : 0;
    return { id: best.id, z, dist_m: Math.sqrt(bestD2) };
  }

  window.App.transform = {
    getFloorKeys,
    getSelectedFloorId,
    listSkyboxesForFloor,
    getDocTransformForFloor,
    nearestSkyboxToModelXY,
  };
})();
