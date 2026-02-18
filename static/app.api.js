(() => {
  const { state, setParams, setDebug, baseName } = window.App;

  async function apiFloors(tourUrl){
    const r = await fetch('/api/floors', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ tourUrl })
    });
    const d = await r.json();
    if (!r.ok || !d.ok) throw d;
    return d;
  }

  async function apiMapsDownload(tourUrl){
    const r = await fetch('/api/maps_download', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ tourUrl })
    });
    const d = await r.json();
    if (!r.ok || !d.ok) return null;
    const localByName = {};
    (d.local_urls || []).forEach(u => { localByName[baseName(u)] = u; });
    return { d, localByName };
  }
    async function apiDotsPixels(tourUrl, floorId, mapW, mapH){
  const r = await fetch('/api/dots_pixels', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ tourUrl, floorId, mapW, mapH })
  });
  const d = await r.json();
  if (!r.ok || !d.ok) throw d;
  return d;
}

  window.App.api = { apiFloors, apiMapsDownload, apiDotsPixels };

})();
