"""Registry-driven spatial relations and their three-state query API.

`query()` answers a relation from the graph alone (a status query);
`compute()` and `derive()` produce the base facts it reads, at build time;
`load_registry()` reads the registry. Results are a value, None (provably
none) or `Undeterminable(reason)`. See spo.relations.templates.
"""

from .registry import Registry, load_registry
from .results import Undeterminable
from .templates import compute, derive, query

# 0.10.0: occupancy_zones, distance attributes, exact-decimal numeric
#         comparison; schema 1.7 (#26)
# 0.9.0: user registries (#27): load_registry(user=), Param filters,
#        composed relations as nested filters; schema 1.6
# 0.8.0: three-valued pattern filters on any node, nested exists, subject
#        filter, result self; ORM names (#23)
# 0.7.0: pattern vocabulary (#22): node types, `pattern` blocks, node_requires,
#        in_storey, bounded_by, on_site
# 0.6.0: numeric `value` filters, `where` chains, hop `observes` (§16.7)
# 0.5.0: declared relations (hops + attribute filters, §15); farthest_*
# 0.4.0: every relation answered from the graph; query() has no fallback
# 0.3.0: status queries (same_zone, same_room/storey/building, room_has_opening)
# 0.2.0: boundary_complete (LA9) read from the graph, not the inventory
RELATIONS_VERSION = "0.10.0"

__all__ = ["Registry", "Undeterminable", "compute", "derive", "load_registry", "query"]
