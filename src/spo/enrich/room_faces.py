"""Which face of a wall bounds a room (#51) — from the room's boundary,
never from a point.

A wall's two faces are the v_min / v_max of its mesh in the wall-local frame
(`geometry.wall_extent`, LA45). Picking the one on a point's side assumes the
room lies wholly on one side of the wall's plane, which fails at a
re-entrant corner of a non-convex room. The question is topological — which
face is part of the room's boundary — so it is answered from the boundary:

  1. the IFC space-boundary surfaces of (room, wall), when they lie on one
     face (2nd level 2a/2b, or a 1st level with geometry);
  2. otherwise the room's body mesh where it coincides with one face;
  3. otherwise undecidable — no face, never a guess.

Both sources deciding on different faces is a conflict, reported and
undecidable. A room bounded by both faces (space boundaries on both) is
undecidable too: the single-face answer does not exist.
"""

from __future__ import annotations

import math
from collections import namedtuple
from collections.abc import Sequence

from spo.enrich import geometry as geom

FaceDecision = namedtuple("FaceDecision", ["v", "source", "reason", "conflict"])
"""v: local v of the room-side face (exactly the extent's v_min or v_max),
None when undecidable; source: "space-boundary" | "room-mesh" | None;
reason: "" when decided; conflict: both sources decided, differently."""

Patch = namedtuple("Patch", ["outer", "holes"])
"""A space-boundary surface: `outer` and each of `holes` are sequences of
world (x, y, z) points in metres."""

PLANE_TOL = 0.05     # m: a point lies on a face plane
COS_TOL = 0.99       # a normal is parallel to the wall normal
MIN_AREA = 0.25      # m²: room-mesh area that counts as evidence
DOMINANCE = 0.1      # the other face's area may be at most this share
MIN_OVERLAP = 1e-6   # m²: a patch overlaps the wall's face


def _undecided(reason: str, conflict: bool = False) -> FaceDecision:
    return FaceDecision(None, None, reason, conflict)


def _unit_normal(points) -> tuple[float, float, float] | None:
    """Newell's normal of a polygon (or triangle), normalised; None when
    degenerate."""
    nx = ny = nz = 0.0
    for i, a in enumerate(points):
        b = points[(i + 1) % len(points)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    norm = math.sqrt(nx * nx + ny * ny + nz * nz)
    return None if norm == 0.0 else (nx / norm, ny / norm, nz / norm)


def _parallel(normal, wall: geom.WallGeom, cos_tol: float) -> bool:
    """The full 3D normal is parallel to the wall's horizontal normal: a
    sloped ceiling or a floor is not."""
    return normal is not None and abs(normal[0] * wall.normal[0]
                                      + normal[1] * wall.normal[1]) >= cos_tol


def _local(point, wall) -> tuple[float, float, float]:
    u, v = geom.project_to_wall_local((point[0], point[1]), wall)
    return u, v, point[2]


def _clip(poly: list[tuple[float, float]], rect) -> list[tuple[float, float]]:
    """Sutherland–Hodgman: a (u, z) polygon clipped to the rectangle
    (u0, u1, z0, z1)."""
    u0, u1, z0, z1 = rect
    edges = ((0, u0, 1), (0, u1, -1), (1, z0, 1), (1, z1, -1))
    for axis, bound, sign in edges:
        if not poly:
            break
        inside = [sign * (p[axis] - bound) >= 0 for p in poly]
        out = []
        for i, p in enumerate(poly):
            q, q_in = poly[i - 1], inside[i - 1]
            if inside[i] != q_in:
                t = (bound - q[axis]) / (p[axis] - q[axis])
                out.append((q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1])))
            if inside[i]:
                out.append(p)
        poly = out
    return poly


def _area(poly: list[tuple[float, float]]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(poly, poly[1:] + poly[:1]))) / 2.0


def _clipped_area(points, wall, rect) -> float:
    return _area(_clip([(u, z) for u, _, z in (_local(p, wall) for p in points)], rect))


def _side_triangles(mesh: geom.Mesh, wall, cos_tol: float):
    for tri in geom._triangles(mesh):
        if _parallel(_unit_normal(tri), wall, cos_tol):
            yield tri


def _on_plane(points, wall, v_face: float, plane_tol: float) -> bool:
    return all(abs(_local(p, wall)[1] - v_face) <= plane_tol for p in points)


def _patch_vote(patch: Patch, wall, faces, rect, plane_tol, cos_tol) -> int | None:
    """The index (0 = v_min, 1 = v_max) of the face this patch lies on and
    overlaps, net of its holes; None when it votes for neither."""
    outer = list(patch.outer)
    if len(outer) > 1 and tuple(outer[0]) == tuple(outer[-1]):
        outer = outer[:-1]
    if len(outer) < 3 or not _parallel(_unit_normal(outer), wall, cos_tol):
        return None
    on = [k for k, v_face in enumerate(faces) if _on_plane(outer, wall, v_face, plane_tol)]
    if len(on) != 1:
        return None
    net = _clipped_area(outer, wall, rect) - sum(
        _clipped_area(list(hole), wall, rect) for hole in patch.holes)
    return on[0] if net > MIN_OVERLAP else None


def _mesh_areas(room_mesh, wall, faces, rect, plane_tol, cos_tol) -> list[float]:
    """Room-mesh area coincident with each face, clipped to the wall."""
    areas = [0.0, 0.0]
    for tri in _side_triangles(room_mesh, wall, cos_tol):
        for k, v_face in enumerate(faces):
            if _on_plane(tri, wall, v_face, plane_tol):
                areas[k] += _clipped_area(tri, wall, rect)
    return areas


def room_side_face(wall: geom.WallGeom, wall_mesh: geom.Mesh | None,
                   room_mesh: geom.Mesh | None,
                   patches: Sequence[Patch] = (), *,
                   plane_tol: float = PLANE_TOL, cos_tol: float = COS_TOL,
                   min_area: float = MIN_AREA,
                   dominance: float = DOMINANCE) -> FaceDecision:
    """The face of `wall` that is part of the room's boundary, from the
    room's space-boundary `patches` first and its body mesh second (see the
    module docstring)."""
    extent = geom.wall_extent(wall_mesh, wall) if wall_mesh else None
    if extent is None:
        return _undecided("no wall mesh")
    u_min, u_max, v_min, v_max = extent
    if v_max - v_min <= 2 * plane_tol:
        return _undecided("wall thinner than 2·plane_tol")
    faces = (v_min, v_max)
    # straight-wall model: every side triangle on one of the two planes
    on_face = [False, False]
    for tri in _side_triangles(wall_mesh, wall, cos_tol):
        hit = [k for k, v_face in enumerate(faces) if _on_plane(tri, wall, v_face, plane_tol)]
        if not hit:
            return _undecided("wall faces are not two parallel planes")
        on_face[hit[0]] = True
    if not all(on_face):
        return _undecided("wall faces are not two parallel planes")
    zs = wall_mesh[0][2::3]
    rect = (u_min, u_max, min(zs), max(zs))

    votes = {k for k in (_patch_vote(p, wall, faces, rect, plane_tol, cos_tol)
                         for p in patches) if k is not None}
    if len(votes) == 2:
        return _undecided("R is bounded by both faces of W (space boundaries)")
    first = votes.pop() if votes else None

    second = None
    if room_mesh is not None:
        areas = _mesh_areas(room_mesh, wall, faces, rect, plane_tol, cos_tol)
        big = [k for k in (0, 1) if areas[k] >= min_area]
        if len(big) == 1 and areas[1 - big[0]] <= dominance * areas[big[0]]:
            second = big[0]
        elif len(big) == 2 and first is None:
            return _undecided("the room mesh lies on both faces of the wall")

    if first is not None:
        if second is not None and second != first:
            return _undecided("space boundary and room mesh name different "
                              "faces", conflict=True)
        return FaceDecision(faces[first], "space-boundary", "", False)
    if second is not None:
        return FaceDecision(faces[second], "room-mesh", "", False)
    return _undecided("no space boundary or room mesh on either face"
                      if room_mesh is not None else
                      "no space boundary on either face and no room mesh")
