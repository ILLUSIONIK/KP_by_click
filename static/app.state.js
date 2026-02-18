(() => {
  const clamp01 = (x)=> Math.max(0, Math.min(1, x));
  const isIntStr = (s)=> /^\d+$/.test(String(s||''));
  const toNum = (v, def=null) => {
    const n = Number(v);
    return Number.isFinite(n) ? n : def;
  };
  const fmt = (x)=> (Math.round(x * 100000) / 100000).toFixed(5);
  const baseName = (p)=>{
    const s = String(p || '').split('?',1)[0];
    const parts = s.split('/');
    return parts[parts.length-1] || '';
  };

  async function copyText(txt){
    const s = String(txt ?? '');
    if (!s) return;
    try{ await navigator.clipboard.writeText(s); }
    catch(_){
      const ta = document.createElement('textarea');
      ta.value = s;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
  }

  const dom = {
    tourUrlEl: document.getElementById('tourUrl'),
    floorEl: document.getElementById('floorId'),
    btnFetch: document.getElementById('btnFetch'),
    outParams: document.getElementById('outParams'),
    outDebug: document.getElementById('outDebug'),

    offsetXEl: document.getElementById('offsetX'),
    offsetYEl: document.getElementById('offsetY'),
    scaleEl: document.getElementById('scale'),
    bigEl: document.getElementById('big'),

    xOut: document.getElementById('xOut'),
    yOut: document.getElementById('yOut'),
    zOut: document.getElementById('zOut'),
    copyXBtn: document.getElementById('copyX'),
    copyYBtn: document.getElementById('copyY'),
    copyZBtn: document.getElementById('copyZ'),

    img: document.getElementById('plan'),
    wrap: document.getElementById('wrap'),
    marker: document.getElementById('marker'),
    placeholder: document.getElementById('placeholder'),
    imgInfo: document.getElementById('imgInfo'),
    imgSrcInfo: document.getElementById('imgSrcInfo'),
  };

  const state = {
    floors: {},
    skyboxes: {},
    footage_id: null,
    localByName: {},
  };

  function setParams(obj){ dom.outParams.textContent = JSON.stringify(obj, null, 2); }
  function setDebug(obj){ dom.outDebug.textContent = (typeof obj === 'string') ? obj : JSON.stringify(obj, null, 2); }

  function setLoading(v){
    dom.btnFetch.disabled = v;
    dom.btnFetch.textContent = v ? 'Запрос...' : 'Получить';
  }

  window.App = {
    dom, state,
    clamp01, isIntStr, toNum, fmt, baseName,
    copyText,
    setParams, setDebug, setLoading,
  };
})();
