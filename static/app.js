(() => {
  function App() {
    if (!window.App) throw new Error("window.App not initialized (app.state.js not loaded?)");
    return window.App;
  }

  function requireApi() {
    const a = App();
    if (!a.api) throw new Error("window.App.api not initialized (app.api.js not loaded?)");
    return a.api;
  }

  function requireTransform() {
    const a = App();
    if (!a.transform) throw new Error("window.App.transform not initialized (app.transform.js not loaded?)");
    return a.transform;
  }

  function requireUI() {
    const a = App();
    if (!a.ui) throw new Error("window.App.ui not initialized (app.ui.js not loaded?)");
    return a.ui;
  }

  function requireEvents() {
    const a = App();
    if (!a.events) throw new Error("window.App.events not initialized (app.events.js not loaded?)");
    return a.events;
  }

  async function fetchEverything() {
    const { dom, state, setParams, setDebug, setLoading } = App();
    const { apiFloors, apiMapsDownload } = requireApi();
    const { getFloorKeys } = requireTransform();
    const { clearImage, fillFloorSelect, loadMapForCurrentFloor } = requireUI();

    const tourUrl = (dom.tourUrlEl.value || "").trim();
    if (!tourUrl) {
      setParams({ ok: false, error: "Вставь tourUrl" });
      return;
    }

    setLoading(true);
    clearImage();
    setParams({ ok: true, status: "fetching..." });
    setDebug("Загружаю floors/skyboxes...");

    try {
      const d1 = await apiFloors(tourUrl);

      state.floors = d1.floors || {};
      state.skyboxes = d1.skyboxes || {};
      state.footage_id = d1.footage_id || null;

      const md = await apiMapsDownload(tourUrl);
      // ВАЖНО: apiMapsDownload должен вернуть именно localByName
      state.localByName = md?.localByName || {};

      const keys = getFloorKeys();
      fillFloorSelect(keys);
      loadMapForCurrentFloor();
    } catch (e) {
      setParams(e);
      setDebug(e);
    } finally {
      setLoading(false);
    }
  }

  // wire events (после загрузки всех файлов это уже точно ок)
  const { dom } = App();
  dom.btnFetch.addEventListener("click", fetchEverything);
  dom.tourUrlEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter") fetchEverything();
  });

  // floor change
  dom.floorEl.addEventListener("change", () => {
    const { loadMapForCurrentFloor } = requireUI();
    loadMapForCurrentFloor();
  });

  // bind events module
  const ev = requireEvents();
  ev.bindCopy();
  ev.bindImageClick();
  ev.bindRedraw();
  ev.bindXYZInputs();

  // init
  const { clearImage } = requireUI();
  clearImage();
})();
