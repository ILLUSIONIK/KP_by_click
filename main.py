from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, render_template, request, send_from_directory
from flask_cors import CORS

from sinap_client import (
    create_session,
    login,
    parse_guid_from_input,
    get_tour_and_footage_by_guid,
    get_floors_and_skyboxes,
    download_floor_maps,
    ensure_lp_obj_present,  # <-- важно
)

from floor_uv_pick import parse_obj_uv_tris, pick_model_xy_to_uv

BASE_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = BASE_DIR / "downloads"

app = Flask(__name__, template_folder="templates", static_folder="static", static_url_path="/static")
CORS(app, resources={r"/api/*": {"origins": "*"}})

_TRIS_CACHE: dict[str, list] = {}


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
    Качаем:
      - планы этажей (maps)
      - и LP.obj/LP.mtl (сначала maps, потом models) чтобы /api/dots_pixels работал.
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

        # карты этажей (из meta.floors)
        maps_rep = download_floor_maps(session, footage_id, str(out_dir))

        # геометрия (maps -> models -> meta)
        geo_rep = ensure_lp_obj_present(session, footage_id, str(out_dir))

        local_files = sorted([p.name for p in out_dir.glob("*.*")])
        local_urls = [f"/downloads/footage_{footage_id}/maps/{name}" for name in local_files]

        return jsonify(
            {
                "ok": True,
                "tour_guid": guid,
                "tour_id": tour_id,
                "footage_id": footage_id,
                "download_maps": maps_rep,
                "download_geo": geo_rep,
                "local_urls": local_urls,
                "local_dir": str(out_dir),
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.post("/api/dots_pixels")
def api_dots_pixels():
    """
    Возвращает точки skybox в пикселях карты через UV-пикинг LP.obj.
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
        if not floors:
            return jsonify({"ok": False, "error": "floors not found"}), 400

        if not floor_id:
            floor_id = sorted(floors.keys(), key=lambda x: int(x) if str(x).isdigit() else 10**9)[0]

        floor = floors.get(str(floor_id)) or {}
        off = floor.get("offset")
        sc = floor.get("scale")

        off_x = float(off[0]) if isinstance(off, list) and len(off) >= 2 else 0.0
        off_y = float(off[1]) if isinstance(off, list) and len(off) >= 2 else 0.0
        scale_percent = float(sc) if sc is not None else 100.0

        out_dir = DOWNLOADS_DIR / f"footage_{footage_id}" / "maps"
        out_dir.mkdir(parents=True, exist_ok=True)

        geo = ensure_lp_obj_present(session, footage_id, str(out_dir))

        obj_path = out_dir / "LP.obj"
        if not obj_path.exists():
            return jsonify({"ok": False, "error": f"LP.obj not found at {obj_path}", "geo": geo}), 500

        cache_key = f"{footage_id}:{obj_path.name}"
        tris = _TRIS_CACHE.get(cache_key)
        if tris is None:
            tris = parse_obj_uv_tris(str(obj_path))
            _TRIS_CACHE[cache_key] = tris

        dots = []
        for sid, sb in (skyboxes or {}).items():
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
