"""Bounding boxes and wall-local geometry for derivation rules.

Two layers, both deliberately dependency-free:

  1. Axis-aligned bounding boxes from the mesh side-channel — cheap enough for
     zone containment. Where the bbox approximation cannot decide (L-shaped or
     slanted rooms), `zone_of_point` reports every candidate and refuses to
     choose between them.

  2. Wall-local coordinate projection and distance functions (C4–C6). Every
     computation happens in the horizontal 2D plane and uses only dot products
     and vector arithmetic — still not a geometry kernel.

  3. Whole-mesh measures (C7–C8): enclosed volume, horizontal footprint,
     vertical extent, face area towards a direction, extent along a
     direction. Plain sums over triangles, same dependency-free spirit.
"""

from __future__ import annotations

import json
import math
from collections import namedtuple
from pathlib import Path

BBox = tuple[float, float, float, float, float, float]  # xmin..zmax


Mesh = tuple[list[float], list[int]]  # flat xyz verts, flat triangle indices


def load_meshes(meshes_path: Path) -> dict[str, Mesh]:
    """{guid -> (verts, faces)} from an extract_meshes JSON."""
    data = json.loads(meshes_path.read_text(encoding="utf-8"))
    meshes = data["meshes"]
    if isinstance(meshes, dict):
        meshes = list(meshes.values())
    return {m["guid"]: (m.get("verts") or [], m.get("faces") or [])
            for m in meshes if m.get("verts")}


def bbox_of(verts: list[float]) -> BBox:
    """Axis-aligned bounding box (xmin, ymin, zmin, xmax, ymax, zmax) of a
    flat vertex list [x0, y0, z0, x1, …].
    """
    xs, ys, zs = verts[0::3], verts[1::3], verts[2::3]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def contains(box: BBox, point: list[float], tol: float = 1e-6) -> bool:
    """True when `point` lies in `box`, faces included (± `tol`)."""
    x, y, z = point
    xmin, ymin, zmin, xmax, ymax, zmax = box
    return (xmin - tol <= x <= xmax + tol
            and ymin - tol <= y <= ymax + tol
            and zmin - tol <= z <= zmax + tol)


def centroid(box: BBox) -> list[float]:
    """Centre of a bounding box."""
    xmin, ymin, zmin, xmax, ymax, zmax = box
    return [(xmin + xmax) / 2, (ymin + ymax) / 2, (zmin + zmax) / 2]


def distance(a: list[float], b: list[float]) -> float:
    """Euclidean distance between two points."""
    return math.dist(a, b)


def zone_of_point(point: list[float], zone_boxes: dict[str, BBox]) -> list[str]:
    """Every zone whose bbox contains the point.

    Returns a list, not a single zone, on purpose: 0 = outside the model,
    1 = unambiguous, >1 = the bbox approximation cannot decide and the caller
    must report it rather than guess.
    """
    return sorted(g for g, b in zone_boxes.items() if contains(b, point))


# ---------------------------------------------------------------------------
# Layer 2 – Wall-local geometry (C3.5, C4–C6)
# ---------------------------------------------------------------------------

WallGeom = namedtuple("WallGeom", ["guid", "axis", "normal", "endpoints", "thickness"])
"""Wall geometry record.

* guid       – GlobalId of the IfcWall
* axis       – (ux, uy) unit vector along the wall's IFC axis
* normal     – (nx, ny) unit normal (left-hand of axis)
* endpoints  – ((ax, ay), (bx, by)) world coords of the axis ends: the IFC
               placement, NOT the centreline — in FZK it lies on one face
               of every wall. Faces and ends come from the mesh
               (`wall_extent`, #28/#29)
* thickness  – wall thickness in metres (may be 0.0 if unknown)
"""


def load_wall_geoms(inventory_path: Path) -> dict[str, WallGeom]:
    """Build ``{guid: WallGeom}`` from an inventory JSON produced by *parse_ifc*.

    Only walls that carry full geometry (axis + normal + endpoints) are
    included; walls whose geometry extraction failed are silently skipped.
    """
    data = json.loads(inventory_path.read_text(encoding="utf-8"))
    entities = data.get("entities", [])
    out: dict[str, WallGeom] = {}
    for ent in entities:
        if ent.get("kind") != "wall":
            continue
        wa = ent.get("wall_axis")
        wn = ent.get("wall_normal")
        wep = ent.get("wall_endpoints")
        if wa is None or wn is None or wep is None:
            continue
        out[ent["guid"]] = WallGeom(
            guid=ent["guid"],
            axis=tuple(wa),
            normal=tuple(wn),
            endpoints=(tuple(wep[0]), tuple(wep[1])),
            thickness=ent.get("wall_thickness", 0.0),
        )
    return out


def walls_share_endpoint(
    wall_a: WallGeom, wall_b: WallGeom, tol: float = 0.05
) -> bool:
    """True when any endpoint of *wall_a* is within *tol* m of any endpoint of *wall_b*."""
    for pa in wall_a.endpoints:
        for pb in wall_b.endpoints:
            if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= tol:
                return True
    return False


def project_to_wall_local(
    point_2d: tuple[float, float], wall: WallGeom
) -> tuple[float, float]:
    """Project a 2-D world point onto a wall's local coordinate frame.

    Returns ``(u, v)`` where *u* is the signed distance along the wall axis
    from endpoint-A and *v* is the signed distance along the outward normal.
    """
    ox, oy = wall.endpoints[0]
    dx, dy = point_2d[0] - ox, point_2d[1] - oy
    u = dx * wall.axis[0] + dy * wall.axis[1]
    v = dx * wall.normal[0] + dy * wall.normal[1]
    return (u, v)


def point_to_wall_normal_dist(
    point_2d: tuple[float, float], wall: WallGeom
) -> float:
    """Absolute perpendicular distance from *point_2d* to the wall's IFC
    axis — the placement line, which may lie on a face, not the centreline
    (#29). For distances to the wall itself use the face functions."""
    _, v = project_to_wall_local(point_2d, wall)
    return abs(v)


def wall_extent(mesh: Mesh, wall: WallGeom) -> tuple[float, float, float, float] | None:
    """(u_min, u_max, v_min, v_max) of a wall's mesh in the wall's local
    frame (u along the axis from endpoint A, v along the normal): its two
    faces and its two ends as the geometry has them. The IFC axis is the
    wall's placement, often on one face rather than the centre (FZK: every
    wall), so the thickness alone cannot place the faces. None for an
    empty mesh."""
    verts = mesh[0]
    if not verts:
        return None
    loc = [project_to_wall_local((verts[i], verts[i + 1]), wall)
           for i in range(0, len(verts), 3)]
    us = [u for u, _ in loc]
    vs = [v for _, v in loc]
    return min(us), max(us), min(vs), max(vs)


def face_line_intersection(
    first: WallGeom, first_extent: tuple[float, float, float, float], v1: float,
    second: WallGeom, second_extent: tuple[float, float, float, float], v2: float,
    tol: float = 0.3,
) -> tuple[float, float] | None:
    """Local u on both face lines at a shared corner: the faces at local v
    *v1* and *v2*, each wall's room-side face (`room_faces.room_side_face`,
    #51).

    Both finite faces must reach the intersection within *tol*. At least one
    wall must end there; two walls merely crossing are not a room corner.
    """
    a = (first.endpoints[0][0] + v1 * first.normal[0],
         first.endpoints[0][1] + v1 * first.normal[1])
    b = (second.endpoints[0][0] + v2 * second.normal[0],
         second.endpoints[0][1] + v2 * second.normal[1])
    cross = first.axis[0] * second.axis[1] - first.axis[1] * second.axis[0]
    if abs(cross) < 1e-6:
        return None
    dx, dy = b[0] - a[0], b[1] - a[1]
    u1 = (dx * second.axis[1] - dy * second.axis[0]) / cross
    u2 = (dx * first.axis[1] - dy * first.axis[0]) / cross
    u1 += project_to_wall_local(a, first)[0]
    u2 += project_to_wall_local(b, second)[0]
    def near_span(u, extent):
        return extent[0] - tol <= u <= extent[1] + tol
    def near_end(u, extent):
        return min(abs(u - extent[0]), abs(u - extent[1])) <= tol
    if (near_span(u1, first_extent) and near_span(u2, second_extent)
            and (near_end(u1, first_extent) or near_end(u2, second_extent))):
        return u1, u2
    return None


def point_to_face_dist(
    point_2d: tuple[float, float], wall: WallGeom,
    extent: tuple[float, float, float, float], v_face: float,
    span: tuple[float, float] | None = None,
) -> float | None:
    """Horizontal distance from *point_2d* to the wall's face at local v
    *v_face* (the room-side face, #51), limited along the wall to *span*
    clipped to the wall's ends (default the whole wall). Not 0 inside the
    wall's thickness: the distance is to that face. None when the span
    misses the wall."""
    u_min, u_max, _, _ = extent
    lo, hi = (u_min, u_max) if span is None else (
        max(min(span), u_min), min(max(span), u_max))
    if hi < lo:
        return None
    u, v = project_to_wall_local(point_2d, wall)
    return math.hypot(u - min(max(u, lo), hi), v - v_face)


def point_to_wall_face_dist(
    point_2d: tuple[float, float], wall: WallGeom,
    extent: tuple[float, float, float, float] | None,
    span: tuple[float, float] | None = None,
) -> float | None:
    """Horizontal distance from *point_2d* to the nearest point of the wall's
    face on the point's side (rule C10, #28), from the wall's mesh extent
    (`wall_extent`), limited along the wall to *span* (an opening's edge
    positions, clipped to the wall's ends; default the whole wall). 0 when
    the point lies in the wall; None without an extent."""
    if extent is None:
        return None
    u_min, u_max, v_min, v_max = extent
    lo, hi = (u_min, u_max) if span is None else (
        max(min(span), u_min), min(max(span), u_max))
    if hi < lo:
        return None                      # the span misses the wall
    u, v = project_to_wall_local(point_2d, wall)
    along = u - min(max(u, lo), hi)
    perp = v - v_max if v > v_max else (v_min - v if v < v_min else 0.0)
    return math.hypot(along, perp)


def point_to_wall_face_normal_dist(
    point_2d: tuple[float, float], wall: WallGeom,
    extent: tuple[float, float, float, float] | None,
) -> float | None:
    """The normal component only of the distance to the wall's face on the
    point's side (rule C6, #29): 0 inside the wall; None without an extent."""
    if extent is None:
        return None
    _, _, v_min, v_max = extent
    _, v = project_to_wall_local(point_2d, wall)
    return v - v_max if v > v_max else (v_min - v if v < v_min else 0.0)


def along_wall_to_edge(
    sensor_u: float, opening_edges: tuple[float, float]
) -> float:
    """Minimum along-wall distance from a sensor to the nearest opening edge.

    *sensor_u* is the sensor's *u* coordinate on the wall, *opening_edges* is
    ``(left_u, right_u)`` — the two edge positions of the opening projected
    onto the same wall axis.

    Returns 0.0 when the sensor sits between the two edges (i.e. it is
    *inside* the opening span).
    """
    left, right = sorted(opening_edges)
    if left <= sensor_u <= right:
        return 0.0
    return min(abs(sensor_u - left), abs(sensor_u - right))


def along_wall_to_corner(sensor_u: float, wall_length: float) -> float:
    """Minimum along-wall distance from a sensor to the nearest wall corner.

    *sensor_u* is the sensor's *u* coordinate; the wall runs from ``u = 0``
    to ``u = wall_length``.
    """
    return min(abs(sensor_u), abs(sensor_u - wall_length))


# ---------------------------------------------------------------------------
# Layer 3 – Whole-mesh measures (C7, C8)
# ---------------------------------------------------------------------------

def _triangles(mesh: Mesh):
    verts, faces = mesh
    for i in range(0, len(faces) - 2, 3):
        yield tuple(verts[3 * faces[i + k]:3 * faces[i + k] + 3]
                    for k in range(3))


def mesh_volume(mesh: Mesh) -> float:
    """Enclosed volume by the divergence theorem (sum of signed tetrahedra
    against the origin). Exact for a closed, consistently oriented mesh,
    sloped ceilings included; the sign only reflects face orientation, so
    the absolute value is returned."""
    total = 0.0
    for a, b, c in _triangles(mesh):
        total += (a[0] * (b[1] * c[2] - b[2] * c[1])
                  - a[1] * (b[0] * c[2] - b[2] * c[0])
                  + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return abs(total) / 6.0


def mesh_footprint_area(mesh: Mesh) -> float:
    """Horizontal footprint: the summed xy-projected area of the faces whose
    projection is positively oriented. For a closed surface the positive and
    negative projections cancel, so this equals the footprint of a prism
    whatever the face orientation convention is."""
    total = 0.0
    for a, b, c in _triangles(mesh):
        pa = ((b[0] - a[0]) * (c[1] - a[1])
              - (c[0] - a[0]) * (b[1] - a[1])) / 2.0
        if pa > 0:
            total += pa
    return total


def mesh_z_extent(mesh: Mesh) -> float:
    """Height of a mesh: its largest minus its smallest z."""
    zs = mesh[0][2::3]
    return max(zs) - min(zs)


def mesh_area_facing(mesh: Mesh, normal_2d: tuple[float, float],
                     cos_tol: float = 0.99) -> tuple[float, float]:
    """Area of the faces whose normal lies within ``acos(cos_tol)`` of
    +normal_2d and of -normal_2d, as ``(front, back)``.

    For a wall mesh these are its two side faces. Reveals inside openings
    and the top/bottom/end faces point elsewhere and drop out, and the
    openings themselves are already holes in the mesh — so each side is a
    net side area."""
    nx, ny = normal_2d
    front = back = 0.0
    for a, b, c in _triangles(mesh):
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        w = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        cx = u[1] * w[2] - u[2] * w[1]
        cy = u[2] * w[0] - u[0] * w[2]
        cz = u[0] * w[1] - u[1] * w[0]
        norm = math.sqrt(cx * cx + cy * cy + cz * cz)
        if norm == 0.0:
            continue
        d = (cx * nx + cy * ny) / norm
        if d >= cos_tol:
            front += norm / 2.0
        elif d <= -cos_tol:
            back += norm / 2.0
    return front, back


def mesh_extent_along(mesh: Mesh, normal_2d: tuple[float, float]) -> float:
    """Extent of the vertices along a horizontal direction — a straight
    wall's thickness when the direction is its normal."""
    verts = mesh[0]
    proj = [verts[i] * normal_2d[0] + verts[i + 1] * normal_2d[1]
            for i in range(0, len(verts), 3)]
    return max(proj) - min(proj)
