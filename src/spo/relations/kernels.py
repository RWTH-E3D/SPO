"""Dataset independent geometry kernels used by registry templates."""

from __future__ import annotations

import math

from spo.enrich import geometry as geom
from spo.enrich.derive_computed import PRISM_TOL


def horizontal_centroid_distance(point: list[float], box: geom.BBox) -> float:
    """Horizontal (x-y) distance from a point to the centre of a box."""
    centre = geom.centroid(box)
    return math.hypot(point[0] - centre[0], point[1] - centre[1])


def is_prismatic(mesh: geom.Mesh) -> bool:
    """True when a mesh is a vertical prism: its volume equals footprint area
    times height within PRISM_TOL, so a bounding box describes its ceiling.
    """
    volume = geom.mesh_volume(mesh)
    footprint = geom.mesh_footprint_area(mesh)
    height = geom.mesh_z_extent(mesh)
    return volume > 0 and footprint > 0 and abs(volume - footprint * height) / volume < PRISM_TOL


def room_ceiling_bbox(point: list[float], mesh: geom.Mesh) -> float | None:
    """Vertical distance from a point up to the top of the room's bounding
    box; None for a room that is not prismatic (sloped or stepped ceiling),
    where the box top is not the ceiling.
    """
    if not is_prismatic(mesh):
        return None
    return geom.bbox_of(mesh[0])[5] - point[2]


def outward_wall_azimuth(normal: tuple[float, float], wall_box: geom.BBox,
                         room_box: geom.BBox, true_north_deg: float) -> float:
    """Compass azimuth, clockwise from true north in [0, 360), of the wall
    normal that points away from the room. `true_north_deg` is the
    model's rotation of true north from +y, clockwise.
    """
    wall = geom.centroid(wall_box)
    room = geom.centroid(room_box)
    nx, ny = normal
    # A positive dot product points toward the room, so reverse it.
    if nx * (room[0] - wall[0]) + ny * (room[1] - wall[1]) > 0:
        nx, ny = -nx, -ny
    return (math.degrees(math.atan2(nx, ny)) - true_north_deg) % 360


def shared_boundary_pairs(graph, element_classes) -> set[tuple]:
    """(space, space) pairs that share an element of the given classes through
    two distinct bot:Interfaces — the Python evaluation of the registry's
    adjacent_rooms CONSTRUCT (rdflib evaluates that pattern as a Space x Space
    product; this walks from the shared elements instead)."""
    from rdflib.namespace import RDF
    from spo.graph.namespaces import BOT
    elements = {e for cls in element_classes
                for e in graph.subjects(RDF.type, cls)}
    pairs = set()
    for e in elements:
        sides = [(i, s) for i in graph.subjects(BOT.interfaceOf, e)
                 if (i, RDF.type, BOT.Interface) in graph
                 for s in graph.objects(i, BOT.interfaceOf)
                 if (s, RDF.type, BOT.Space) in graph]
        for i1, s1 in sides:
            for i2, s2 in sides:
                if s1 != s2 and i1 != i2:
                    pairs.add((s1, s2))
    return pairs
