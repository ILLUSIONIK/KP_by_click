from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, request, render_template, send_from_directory
from flask_cors import CORS

from sinap_client import (
    create_session,
    login,
    parse_guid_from_input,
    get_tour_and_footage_by_guid,
    get_floors_and_skyboxes,
    get_footage_meta,
    extract_jpg_urls_from_meta,
    download_files,
    download_floor_maps,
    get_maps_base_url_for_footage,
    ensure_lp_obj_present,   # <-- NEW
)

from floor_uv_pick import parse_obj_uv_tris, pick_model_xy_to_uv

BASE_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = BASE_DIR / "downloads"

app = Flask(__name__, template_folder="templates", static_folder="static", static_url_path="/static")
CORS(app, resources={r"/api/*": {"origins": "*"}})

_TRIS_CACHE: dict[int, list] = {}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/downloads/<path:filename>")
def downloads(filename: str):
    return send_from_directory(DOWNLOADS_DIR, filename)


@app.post("/api/floors")
def api_floors():
    try:
        data = request.get_json(force=True) or {}
        tour_url = (data.get("tourUrl") or "").strip()
        if not tour_url:
            return jsonify({"ok": False, "error": "tourUrl is required"}), 400

        guid = parse_guid_from_input(tour_url)

        session = create_session()
        user_id = login(session)

        tour_id, footage_id = get_tour_and_footage_by_guid(session, guid)
        floors, skyboxes = get_floors_and_skyboxes(session, footage_id)

        return jsonify(
            {
                "ok": True,
                "user_id": user_id,
                "tour_guid": guid,
                "tour_id": tour_id,
                "footage_id": footage_id,
                "floors": floors,
                "skyboxes": skyboxes,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.post("/api/maps_download")
def api_maps_download():
    """
    1) Качаем планы этажей
    2) Доп. jpg из meta
    3) Обеспечиваем наличие LP.obj (maps -> models)
    """
    try:
        data = request.get_json(force=True) or {}
        tour_url = (data.get("tourUrl") or "").strip()
        if not tour_url:
            return jsonify({"ok": False, "error": "tourUrl is required"}), 400

        guid = parse_guid_from_input(tour_url)

        session = create_session()
        login(session)

        tour_id, footage_id = get_tour_and_footage_by_guid(session, guid)

        out_dir = DOWNLOADS_DIR / f"footage_{footage_id}" / "maps"
        out_dir.mkdir(parents=True, exist_ok=True)

        floor_report = download_floor_maps(session, footage_id, str(out_dir))

        meta = get_footage_meta(session, footage_id)
        maps_base = get_maps_base_url_for_footage(footage_id)
        extra_urls = extract_jpg_urls_from_meta(meta, maps_base_url=maps_base)
        extra_report = download_files(session, extra_urls, str(out_dir))

        geo_report = ensure_lp_obj_present(session, footage_id, str(out_dir))

        saved_files: Dict[str, Dict[str, Any]] = {}
        for rep in (floor_report, extra_report):
            for it in rep.get("saved", []):
                name = Path(it["file"]).name
                saved_files[name] = it

        # добавим то, что реально лежит на диске (включая LP.obj/LP.mtl)
        for p in sorted(out_dir.glob("*.*")):
            saved_files.setdefault(p.name, {"file": str(p), "local": True})

        local_urls = [f"/downloads/footage_{footage_id}/maps/{name}" for name in sorted(saved_files.keys())]

        return jsonify(
            {
                "ok": True,
                "tour_guid": guid,
                "tour_id": tour_id,
                "footage_id": footage_id,
                "maps_base": maps_base,
                "download_floor_maps": floor_report,
                "download_extra_from_meta": extra_report,
                "download_geo": geo_report,
                "local_urls": local_urls,
                "local_dir": str(out_dir),
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.post("/api/dots_pixels")
def api_dots_pixels():
    """
    Возвращает точки skybox в пикселях карты через UV.
    Важно: возвращаем ok:true, иначе фронт не нарисует. :contentReference[oaicite:4]{index=4}
    """
    try:
        data = request.get_json(force=True) or {}
        tour_url = (data.get("tourUrl") or "").strip()
        if not tour_url:
            return jsonify({"ok": False, "error": "tourUrl is required"}), 400

        floor_id = str(data.get("floorId") or "").strip()
        map_w = int(data.get("mapW") or 0)
        map_h = int(data.get("mapH") or 0)
        if map_w <= 0 or map_h <= 0:
            return jsonify({"ok": False, "error": "mapW/mapH are required"}), 400

        guid = parse_guid_from_input(tour_url)

        session = create_session()
        login(session)

        _, footage_id = get_tour_and_footage_by_guid(session, guid)
        floors, skyboxes = get_floors_and_skyboxes(session, footage_id)
        if not floors or not isinstance(floors, dict):
            return jsonify({"ok": False, "error": "floors not found"}), 400

        if not floor_id:
            floor_id = sorted(floors.keys(), key=lambda x: int(x) if str(x).isdigit() else 10**9)[0]

        floor = floors.get(str(floor_id)) or {}
        off = floor.get("offset") if isinstance(floor, dict) else None
        sc = floor.get("scale") if isinstance(floor, dict) else None

        off_x = float(off[0]) if isinstance(off, list) and len(off) >= 2 else 0.0
        off_y = float(off[1]) if isinstance(off, list) and len(off) >= 2 else 0.0
        scale_percent = float(sc) if sc is not None else 100.0

        out_dir = DOWNLOADS_DIR / f"footage_{footage_id}" / "maps"
        out_dir.mkdir(parents=True, exist_ok=True)

        geo = ensure_lp_obj_present(session, footage_id, str(out_dir))

        obj_path = out_dir / "LP.obj"
        if not obj_path.exists():
            return jsonify({"ok": False, "error": f"LP.obj not found at {obj_path}", "geo": geo}), 500

        tris = _TRIS_CACHE.get(int(footage_id))
        if tris is None:
            tris = parse_obj_uv_tris(str(obj_path))
            _TRIS_CACHE[int(footage_id)] = tris

        dots = []
        if isinstance(skyboxes, dict):
            for sid, sb in skyboxes.items():
                if not isinstance(sb, dict):
                    continue
                if str(sb.get("floor") or "") != str(floor_id):
                    continue
                pos = sb.get("pos")
                if not (isinstance(pos, list) and len(pos) >= 2):
                    continue

                mx = float(pos[0])
                my = float(pos[1])

                uv = pick_model_xy_to_uv(tris, mx, my)
                if not uv:
                    continue

                u, v, z_model, _tri_idx = uv

                s = scale_percent / 100.0
                u2 = (u - 0.5) * s + 0.5 + (off_x / 100.0)
                v2 = (v - 0.5) * s + 0.5 + (off_y / 100.0)

                px = u2 * map_w
                py = (1.0 - v2) * map_h

                dots.append(
                    {
                        "id": str(sid),
                        "px": px,
                        "py": py,
                        "u": u2,
                        "v": v2,
                        "z": float(pos[2]) if len(pos) >= 3 else float(z_model),
                    }
                )

        return jsonify(
            {
                "ok": True,
                "footage_id": footage_id,
                "floor_id": str(floor_id),
                "offset": [off_x, off_y],
                "scale": scale_percent,
                "mapWH": [map_w, map_h],
                "dots_count": len(dots),
                "dots": dots,
                "geo": geo,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8080, debug=True)
