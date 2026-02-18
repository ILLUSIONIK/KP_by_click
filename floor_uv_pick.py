# floor_uv_pick.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class Tri:
    # uv coords
    u1: float
    v1: float
    u2: float
    v2: float
    u3: float
    v3: float

    # xyz coords
    x1: float
    y1: float
    z1: float
    x2: float
    y2: float
    z2: float
    x3: float
    y3: float
    z3: float

    # uv aabb
    umin: float
    umax: float
    vmin: float
    vmax: float


def _resolve_index(idx: int, n_items_1based: int) -> int:
    """
    OBJ indices are 1-based, can be negative (relative to end).
    Here n_items_1based is len(list) - 1 if list has dummy at [0].
    Returns resolved 1-based positive index.
    """
    if idx == 0:
        return 0
    if idx > 0:
        return idx
    # negative: -1 means last item
    return n_items_1based + 1 + idx  # because idx is negative


def _parse_face_token(tok: str) -> Tuple[int, int]:
    """
    Supports:
      v/vt
      v/vt/vn
      v//vn
      v
    Returns (vi, vti) where vti can be 0 if absent.
    """
    parts = tok.split("/")
    vi = int(parts[0]) if parts[0] else 0
    vti = 0
    if len(parts) >= 2 and parts[1] != "":
        vti = int(parts[1])
    return vi, vti


def _barycentric_uv(u: float, v: float, t: Tri) -> Optional[Tuple[float, float, float]]:
    ax, ay = t.u1, t.v1
    bx, by = t.u2, t.v2
    cx, cy = t.u3, t.v3

    v0x, v0y = bx - ax, by - ay
    v1x, v1y = cx - ax, cy - ay
    v2x, v2y = u - ax, v - ay

    d00 = v0x * v0x + v0y * v0y
    d01 = v0x * v1x + v0y * v1y
    d11 = v1x * v1x + v1y * v1y
    d20 = v2x * v0x + v2y * v0y
    d21 = v2x * v1x + v2y * v1y

    denom = d00 * d11 - d01 * d01
    if abs(denom) < 1e-14:
        return None

    vv = (d11 * d20 - d01 * d21) / denom
    ww = (d00 * d21 - d01 * d20) / denom
    uu = 1.0 - vv - ww

    eps = -1e-9
    if uu >= eps and vv >= eps and ww >= eps:
        return uu, vv, ww
    return None


def parse_obj_uv_tris(obj_path: str) -> List[Tri]:
    """
    Parses OBJ and returns list of UV-mapped triangles.
    Requires vt and faces referencing vt (v/vt or v/vt/vn).
    """
    p = Path(obj_path)
    if not p.exists():
        raise FileNotFoundError(obj_path)

    # 1-based storage with dummy at index 0
    V: List[Tuple[float, float, float] | None] = [None]
    VT: List[Tuple[float, float] | None] = [None]
    tris: List[Tri] = []

    with p.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            if line.startswith("v "):
                parts = line.split()
                if len(parts) < 4:
                    continue
                V.append((float(parts[1]), float(parts[2]), float(parts[3])))

            elif line.startswith("vt "):
                parts = line.split()
                if len(parts) < 3:
                    continue
                VT.append((float(parts[1]), float(parts[2])))

            elif line.startswith("f "):
                parts = line.split()[1:]
                if len(parts) < 3:
                    continue

                idx = [_parse_face_token(t) for t in parts]

                # triangulate polygon by fan: (0, k, k+1)
                for k in range(1, len(idx) - 1):
                    a = idx[0]
                    b = idx[k]
                    c = idx[k + 1]

                    vi1, vti1 = a
                    vi2, vti2 = b
                    vi3, vti3 = c

                    if vti1 == 0 or vti2 == 0 or vti3 == 0:
                        continue  # no UV => cannot pick by UV

                    vi1 = _resolve_index(vi1, len(V) - 1)
                    vi2 = _resolve_index(vi2, len(V) - 1)
                    vi3 = _resolve_index(vi3, len(V) - 1)

                    vti1 = _resolve_index(vti1, len(VT) - 1)
                    vti2 = _resolve_index(vti2, len(VT) - 1)
                    vti3 = _resolve_index(vti3, len(VT) - 1)

                    if vi1 <= 0 or vi2 <= 0 or vi3 <= 0:
                        continue
                    if vti1 <= 0 or vti2 <= 0 or vti3 <= 0:
                        continue

                    V1 = V[vi1]
                    V2 = V[vi2]
                    V3 = V[vi3]
                    T1 = VT[vti1]
                    T2 = VT[vti2]
                    T3 = VT[vti3]
                    if V1 is None or V2 is None or V3 is None or T1 is None or T2 is None or T3 is None:
                        continue

                    (x1, y1, z1) = V1
                    (x2, y2, z2) = V2
                    (x3, y3, z3) = V3
                    (u1, v1) = T1
                    (u2, v2) = T2
                    (u3, v3) = T3

                    umin = min(u1, u2, u3)
                    umax = max(u1, u2, u3)
                    vmin = min(v1, v2, v3)
                    vmax = max(v1, v2, v3)

                    tris.append(
                        Tri(
                            u1=u1,
                            v1=v1,
                            u2=u2,
                            v2=v2,
                            u3=u3,
                            v3=v3,
                            x1=x1,
                            y1=y1,
                            z1=z1,
                            x2=x2,
                            y2=y2,
                            z2=z2,
                            x3=x3,
                            y3=y3,
                            z3=z3,
                            umin=umin,
                            umax=umax,
                            vmin=vmin,
                            vmax=vmax,
                        )
                    )

    if not tris:
        raise RuntimeError(f"No UV triangles parsed from {obj_path}. (Maybe OBJ has no vt or faces don't reference vt.)")

    return tris


def pick_uv_to_model(tris: List[Tri], u: float, v: float) -> Optional[Tuple[float, float, float, int]]:
    """
    Returns (x,y,z, tri_index) for the first triangle hit in UV space.
    """
    for i, t in enumerate(tris):
        if u < t.umin or u > t.umax or v < t.vmin or v > t.vmax:
            continue
        w = _barycentric_uv(u, v, t)
        if not w:
            continue
        w1, w2, w3 = w
        x = w1 * t.x1 + w2 * t.x2 + w3 * t.x3
        y = w1 * t.y1 + w2 * t.y2 + w3 * t.y3
        z = w1 * t.z1 + w2 * t.z2 + w3 * t.z3
        return x, y, z, i
    return None

def _barycentric_xy(x: float, y: float, t: Tri) -> Optional[Tuple[float, float, float]]:
    ax, ay = t.x1, t.y1
    bx, by = t.x2, t.y2
    cx, cy = t.x3, t.y3

    v0x, v0y = bx - ax, by - ay
    v1x, v1y = cx - ax, cy - ay
    v2x, v2y = x - ax, y - ay

    d00 = v0x * v0x + v0y * v0y
    d01 = v0x * v1x + v0y * v1y
    d11 = v1x * v1x + v1y * v1y
    d20 = v2x * v0x + v2y * v0y
    d21 = v2x * v1x + v2y * v1y

    denom = d00 * d11 - d01 * d01
    if abs(denom) < 1e-14:
        return None

    vv = (d11 * d20 - d01 * d21) / denom
    ww = (d00 * d21 - d01 * d20) / denom
    uu = 1.0 - vv - ww

    eps = -1e-9
    if uu >= eps and vv >= eps and ww >= eps:
        return uu, vv, ww
    return None


def pick_model_xy_to_uv(tris: List[Tri], x: float, y: float) -> Optional[Tuple[float, float, float, int]]:
    """
    Returns (u,v,z, tri_index) for first triangle hit in model XY.
    u/v are OBJ vt coords (usually 0..1).
    """
    for i, t in enumerate(tris):
        w = _barycentric_xy(x, y, t)
        if not w:
            continue
        w1, w2, w3 = w
        u = w1 * t.u1 + w2 * t.u2 + w3 * t.u3
        v = w1 * t.v1 + w2 * t.v2 + w3 * t.v3
        z = w1 * t.z1 + w2 * t.z2 + w3 * t.z3
        return u, v, z, i
    return None
