(() => {
  // НЕ деструктурируем window.App.transform / window.App.dots на старте,
  // потому что файлы могут быть подключены в другом порядке.
  // Берём зависимости "лениво" — внутри функций.

  function getApp() {
    if (!window.App) throw new Error("window.App is not initialized (app.state.js not loaded?)");
    return window.App;
  }

  function getTransform() {
    const App = getApp();
    if (!App.transform) throw new Error("window.App.transform is not initialized (app.transform.js not loaded?)");
    return App.transform;
  }

  function getDots() {
    const App = getApp();
    if (!App.dots) throw new Error("window.App.dots is not initialized (app.dots.js not loaded?)");
    return App.dots;
  }

  function clearOutputs() {
    const { dom } = getApp();
    dom.xOut.value = "";
    dom.yOut.value = "";
    dom.zOut.value = "";
    dom.copyXBtn.disabled = true;
    dom.copyYBtn.disabled = true;
    dom.copyZBtn.disabled = true;
  }

  function clearImage() {
    const { dom, setParams } = getApp();
    const { clearSkyboxDots } = getDots();

    dom.img.src = "";
    dom.img.style.display = "none";
    dom.placeholder.style.display = "block";
    dom.imgInfo.textContent = "Карта не загружена";
    dom.imgSrcInfo.textContent = "";
    dom.marker.style.display = "none";

    clearSkyboxDots();
    clearOutputs();

    // необязательно, но удобно чтобы UI не "врал"
    if (setParams) setParams({});
  }

  function fillFloorSelect(keys) {
    const { dom } = getApp();

    while (dom.floorEl.options.length > 1) dom.floorEl.remove(1);
    keys.forEach((k) => {
      const opt = document.createElement("option");
      opt.value = String(k);
      opt.textContent = String(k);
      dom.floorEl.appendChild(opt);
    });
  }

  function chooseMapUrlForFloor(floor) {
    const App = getApp();
    const { state } = App;

    const baseName = App.baseName || ((p) => String(p || "").split("?", 1)[0].split("/").pop() || "");

    const pick = floor?.big || floor?.small || "";
    const name = baseName(pick);

    if (!name) return { url: "", note: "нет big/small у этажа" };
    if (state.localByName && state.localByName[name]) return { url: state.localByName[name], note: "local" };

    if (state.footage_id) {
      return {
        url: `https://synapse-production-assets.storage.yandexcloud.net/footages/${state.footage_id}/maps/${name}`,
        note: "assets-fallback",
      };
    }
    return { url: "", note: "нет footage_id" };
  }

  function loadMapForCurrentFloor() {
    const App = getApp();
    const { dom, state, setParams, setDebug } = App;

    const { getSelectedFloorId } = getTransform();
    const { renderSkyboxDots } = getDots();

    const floors = state.floors || {};
    const keys = Object.keys(floors);
    if (!keys.length) return;

    const floorId = getSelectedFloorId(keys);
    dom.floorEl.value = floorId;

    const floor = floors[String(floorId)] || {};
    dom.bigEl.value = floor.big || "";

    // prefill manual inputs (optional)
    if (Array.isArray(floor.offset)) {
      dom.offsetXEl.value = floor.offset[0] ?? "";
      dom.offsetYEl.value = floor.offset[1] ?? "";
    } else {
      dom.offsetXEl.value = "";
      dom.offsetYEl.value = "";
    }
    dom.scaleEl.value = floor.scale ?? "";

    const { url, note } = chooseMapUrlForFloor(floor);
    if (!url) {
      clearImage();
      setParams?.({ ok: true, note: "floor выбран, но карта не найдена", floor_id: floorId, floor });
      return;
    }

    dom.marker.style.display = "none";
    clearOutputs();

    dom.placeholder.style.display = "none";
    dom.img.style.display = "block";
    dom.imgSrcInfo.textContent = `${note}: ${url}`;

    dom.img.onload = () => {
      dom.imgInfo.textContent = `natural: ${dom.img.naturalWidth}×${dom.img.naturalHeight}`;
      renderSkyboxDots();
      setDebug?.({ ok: true, floorId, hint: "Кликни по карте — получишь x/y/z." });
    };

    dom.img.onerror = () => {
      clearImage();
      dom.imgSrcInfo.textContent = `ошибка загрузки: ${url}`;
    };

    dom.img.src = url;

    setParams?.({
      ok: true,
      footage_id: state.footage_id,
      selected_floor: floorId,
      offset: floor.offset ?? null,
      scale: floor.scale ?? null,
      big: floor.big ?? null,
      small: floor.small ?? null,
      map_src: { url, note },
    });
  }

  window.App = window.App || {};
  window.App.ui = { clearImage, clearOutputs, fillFloorSelect, loadMapForCurrentFloor };
})();
