from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Set, Tuple
from urllib.parse import urljoin

import requests

BASE_URL = "https://lk.sinap.ru"
ASSETS_BASE = "https://synapse-production-assets.storage.yandexcloud.net"


def _load_env_from_file() -> Dict[str, str]:
    script_dir = Path(__file__).resolve().parent
    env_file = script_dir / "env" / ".env"
    if not env_file.exists():
        raise RuntimeError(f"Файл env/.env не найден: {env_file}")

    env: Dict[str, str] = {}
    with env_file.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


_ENV = _load_env_from_file()
SINAP_EMAIL = _ENV.get("SINAP_EMAIL")
SINAP_PASSWORD = _ENV.get("SINAP_PASSWORD")
if not SINAP_EMAIL or not SINAP_PASSWORD:
    raise RuntimeError("В env/.env должны быть SINAP_EMAIL и SINAP_PASSWORD")


def create_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/140.0.0.0 YaBrowser/25.10.0.0 Safari/537.36"
            )
        }
    )
    return s


def login(session: requests.Session) -> int:
    url = f"{BASE_URL}/api/v3/users/login"
    params = {"client": "browser", "client_version": "1.0", "mode": "cookie"}
    payload = {"email": SINAP_EMAIL, "password": SINAP_PASSWORD}
    headers = {"Accept": "application/json", "Origin": BASE_URL, "Referer": f"{BASE_URL}/my/devcon/"}

    r = session.post(url, params=params, json=payload, headers=headers)
    if not r.ok:
        raise RuntimeError(f"Login failed: {r.status_code} {r.text}")

    data = r.json()
    return int(data["result"]["user"]["id"])


def parse_guid_from_input(tour_input: str) -> str:
    s = (tour_input or "").strip()

    if "tour/" in s:
        after = s.split("tour/", 1)[1]
        for sep in ["#", "?", "/"]:
            if sep in after:
                after = after.split(sep, 1)[0]
        return after

    if "#" in s:
        s = s.split("#", 1)[0]

    return s


def get_tour_and_footage_by_guid(session: requests.Session, guid: str) -> Tuple[int, int]:
    url = f"{BASE_URL}/api/v3/tours/{guid}"
    params = {"fields": "id,footage.id,footage_id,updated", "client": "site.inside", "client_version": "1.0"}
    headers = {"Accept": "application/json", "Referer": f"{BASE_URL}/tour/{guid}/edit/"}

    r = session.get(url, params=params, headers=headers)
    if not r.ok:
        raise RuntimeError(f"Get tour failed: {r.status_code} {r.text}")

    result = (r.json() or {}).get("result") or {}
    tour_id = int(result.get("id") or 0)

    footage_id = None
    if isinstance(result.get("footage"), dict):
        footage_id = result["footage"].get("id")
    if not footage_id:
        footage_id = result.get("footage_id")

    if not tour_id or not footage_id:
        raise RuntimeError(f"Не нашли tour_id/footage_id в ответе: {result}")

    return tour_id, int(footage_id)


def get_footage_meta(session: requests.Session, footage_id: int) -> dict:
    url = f"{BASE_URL}/api/v3/footages/{footage_id}"
    params = {"fields": "meta,type,user_id", "client": "site.inside", "client_version": "1.0"}
    headers = {"Accept": "application/json, text/plain, */*"}

    r = session.get(url, params=params, headers=headers)
    if not r.ok:
        raise RuntimeError(f"Get footage failed: {r.status_code} {r.text}")

    meta = ((r.json() or {}).get("result") or {}).get("meta") or {}
    return meta if isinstance(meta, dict) else {}


def get_floors_and_skyboxes(session: requests.Session, footage_id: int) -> Tuple[dict, dict]:
    meta = get_footage_meta(session, footage_id)
    floors = meta.get("floors") if isinstance(meta.get("floors"), dict) else {}
    skyboxes = meta.get("skyboxes") if isinstance(meta.get("skyboxes"), dict) else {}
    return floors, skyboxes


def _iter_strings(obj: Any) -> Iterable[str]:
    if obj is None:
        return
    if isinstance(obj, str):
        yield obj
        return
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_strings(v)
        return


# ---- ASSETS BASE URLS ----

def get_maps_base_url_for_footage(footage_id: int) -> str:
    return f"{ASSETS_BASE}/footages/{int(footage_id)}/maps/"


def get_models_base_url_for_footage(footage_id: int) -> str:
    return f"{ASSETS_BASE}/footages/{int(footage_id)}/models/"


def _normalize_assets_url(base: str, val: str) -> str:
    """
    val может быть:
      - полный https://...
      - "LP.obj"
      - "maps/LP.obj" / "models/LP.obj"
      - "/footages/7/models/LP.obj"
    base = .../maps/ или .../models/
    """
    s = (val or "").strip()
    if not s:
        return ""
    low = s.lower()

    if low.startswith("http://") or low.startswith("https://"):
        return s

    if s.startswith("/"):
        return urljoin(ASSETS_BASE, s)

    # если пришло "maps/..." или "models/..." — подцепим от корня footages
    if s.startswith("maps/") or s.startswith("models/"):
        # base уже содержит /footages/<id>/..., но тут у нас нет id
        # поэтому оставляем как относительное к base:
        return urljoin(base.rstrip("/") + "/", s.split("/", 1)[1])

    return urljoin(base.rstrip("/") + "/", s)


# ---- DOWNLOAD UTILS ----

def download_files(session: requests.Session, urls: List[str], out_dir: str) -> Dict[str, Any]:
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    ok, failed = [], []

    for url in urls:
        try:
            filename = url.split("?", 1)[0].rstrip("/").split("/")[-1]
            if not filename:
                raise RuntimeError("empty filename")

            out_path = Path(out_dir) / filename
            if out_path.exists() and out_path.stat().st_size > 0:
                ok.append({"url": url, "file": str(out_path), "skipped": True})
                continue

            r = session.get(url, stream=True, timeout=60)
            if not r.ok:
                raise RuntimeError(f"HTTP {r.status_code}")

            with open(out_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

            ok.append({"url": url, "file": str(out_path)})
        except Exception as e:
            failed.append({"url": url, "error": str(e)})

    return {"saved": ok, "failed": failed, "saved_count": len(ok), "failed_count": len(failed)}


# ---- MAPS (FLOORS) DOWNLOAD ----

def download_floor_maps(session: requests.Session, footage_id: int, out_dir: str) -> Dict[str, Any]:
    meta = get_footage_meta(session, footage_id)
    floors = meta.get("floors") or {}
    floors = floors if isinstance(floors, dict) else {}

    maps_base = get_maps_base_url_for_footage(footage_id)

    urls: List[str] = []
    for f in floors.values():
        if not isinstance(f, dict):
            continue
        big = f.get("big")
        small = f.get("small")
        if isinstance(big, str) and big.strip():
            u = _normalize_assets_url(maps_base, big)
            if u:
                urls.append(u)
        if isinstance(small, str) and small.strip():
            u = _normalize_assets_url(maps_base, small)
            if u:
                urls.append(u)

    return download_files(session, sorted(set(urls)), out_dir)


# ---- GEOMETRY DOWNLOAD ----

def download_known_geometry(
    session: requests.Session,
    footage_id: int,
    out_dir: str,
    base: str,
    names: Tuple[str, ...] = ("LP.obj", "LP.mtl"),
) -> Dict[str, Any]:
    urls = [urljoin(base.rstrip("/") + "/", n) for n in names]
    return download_files(session, urls, out_dir)


def extract_obj_mtl_urls_from_meta(meta: dict, *, maps_base_url: str, models_base_url: str) -> Tuple[List[str], List[str]]:
    """
    Вытаскивает любые .obj/.mtl, которые встречаются в meta.
    Если строка содержит 'models/' — нормализуем относительно models_base_url,
    если 'maps/' — относительно maps_base_url,
    иначе пробуем обе базы (через ensure_lp_obj_present).
    """
    if not isinstance(meta, dict):
        return [], []

    objs: Set[str] = set()
    mtls: Set[str] = set()

    def _add(s: str):
        s2 = (s or "").strip()
        if not s2:
            return
        low = s2.lower()
        if not (low.endswith(".obj") or low.endswith(".mtl")):
            return

        if low.startswith("http://") or low.startswith("https://"):
            url = s2
        else:
            # если явно models/...
            if "models/" in low:
                url = _normalize_assets_url(models_base_url, s2)
            elif "maps/" in low:
                url = _normalize_assets_url(maps_base_url, s2)
            else:
                # неизвестно куда относится — попробуем как относительное к models_base (чаще правда там)
                url = _normalize_assets_url(models_base_url, s2)

        if low.endswith(".obj"):
            objs.add(url)
        else:
            mtls.add(url)

    for s in _iter_strings(meta):
        _add(s)

    def _sort_key(u: str):
        name = u.split("?", 1)[0].split("/")[-1].lower()
        return (0 if "lp" in name else 1, name)

    return sorted(objs, key=_sort_key), sorted(mtls, key=_sort_key)


def ensure_lp_obj_present(session: requests.Session, footage_id: int, out_dir: str) -> Dict[str, Any]:
    """
    Гарантирует LP.obj в out_dir.

    Логика:
    1) пробуем /maps/LP.obj
    2) пробуем /models/LP.obj   <-- ВАЖНО (у тебя именно так)
    3) если не вышло — ищем obj/mtl в meta и качаем
    4) если скачался obj с другим именем — копируем его в LP.obj
    """
    outp = Path(out_dir)
    outp.mkdir(parents=True, exist_ok=True)

    report: Dict[str, Any] = {"steps": []}

    maps_base = get_maps_base_url_for_footage(footage_id)
    models_base = get_models_base_url_for_footage(footage_id)

    lp_obj = outp / "LP.obj"
    lp_mtl = outp / "LP.mtl"

    # step 1: maps
    rep1 = download_known_geometry(session, footage_id, out_dir, maps_base, names=("LP.obj", "LP.mtl"))
    report["steps"].append({"kind": "known_names_maps", **rep1})
    if lp_obj.exists() and lp_obj.stat().st_size > 0:
        report["ok"] = True
        report["lp_obj"] = str(lp_obj)
        report["lp_mtl_exists"] = lp_mtl.exists()
        report["picked_base"] = "maps"
        return report

    # step 2: models
    rep2 = download_known_geometry(session, footage_id, out_dir, models_base, names=("LP.obj", "LP.mtl"))
    report["steps"].append({"kind": "known_names_models", **rep2})
    if lp_obj.exists() and lp_obj.stat().st_size > 0:
        report["ok"] = True
        report["lp_obj"] = str(lp_obj)
        report["lp_mtl_exists"] = lp_mtl.exists()
        report["picked_base"] = "models"
        return report

    # step 3: search in meta for any obj/mtl
    meta = get_footage_meta(session, footage_id)
    obj_urls, mtl_urls = extract_obj_mtl_urls_from_meta(meta, maps_base_url=maps_base, models_base_url=models_base)
    rep3 = download_files(session, obj_urls + mtl_urls, out_dir)
    report["steps"].append(
        {
            "kind": "from_meta_any_obj_mtl",
            "obj_urls_count": len(obj_urls),
            "mtl_urls_count": len(mtl_urls),
            **rep3,
        }
    )

    # step 4: if any obj downloaded under another name -> copy to LP.obj
    any_obj = None
    for p in sorted(outp.glob("*.obj")):
        if p.stat().st_size > 0:
            any_obj = p
            break

    if any_obj is not None:
        try:
            if not lp_obj.exists() or lp_obj.stat().st_size == 0:
                lp_obj.write_bytes(any_obj.read_bytes())
        except Exception as e:
            report["ok"] = False
            report["error"] = f"downloaded obj exists ({any_obj.name}) but failed to copy to LP.obj: {e}"
            return report

    report["ok"] = bool(lp_obj.exists() and lp_obj.stat().st_size > 0)
    report["lp_obj"] = str(lp_obj)
    report["lp_mtl_exists"] = lp_mtl.exists()
    if not report["ok"]:
        report["error"] = "LP.obj still not present after attempts"
    return report
